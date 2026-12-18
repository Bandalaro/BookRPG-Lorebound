"""GUI end-test round (docs/features/gui-tests.md): a .steps file played in the desktop GUI, the window recorded.

    py -3.12 tests\\live\\gui_run.py --gui py --steps tests\\live\\gui-ten.steps --tag ds-ten --provider bedrock --model deepseek.v3.2 --region us-east-1
    py -3.12 tests\\live\\gui_run.py --gui py --fake --steps tests\\live\\gui-ten.steps --tag fake-check
    py -3.12 tests\\live\\gui_run.py --exe gui\\python\\build\\lorebound.dist\\lorebound.exe --fake --tag fake-standalone

A fresh run folder (build_test_world.py prepare: its own home + games + a COPY of the owner's config, never the real
~/.rpgtui), the GUI in script mode (lorebound_gui/script.py; the Rust twin takes the same args; its window off the
desktop unless --visible), the window captured by PrintWindow at 60 Hz (covered or off-screen is fine; never the
desktop; ffmpeg's gfxcapture stops delivering frames for an off-screen window, so it is not used), one raw frame per
1/60 s tick piped to one ffmpeg -> shots/<run>/demo.mp4 at a constant 60 fps (a tick the capture missed repeats the
last frame, so video time = wall time), a PNG per `shot` step, then summary.md. Exit 1 on a crash, a
stall or a timed-out step. No key value is ever printed or logged, and the run's copied config has its keys blanked
when the run ends (scrub).
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import subprocess
import sys
import time
from ctypes import wintypes as W
from datetime import datetime
from pathlib import Path

LIVE = Path(__file__).resolve().parent
ROOT = LIVE.parent.parent
GUI = {"py": ([str(ROOT / "gui/python/.venv/Scripts/python.exe"), "-m", "lorebound_gui"], ROOT / "gui/python"),
       "rs": ([str(ROOT / "gui/rust/target-gnu/release/lorebound-gui.exe")], ROOT / "gui/rust/target-gnu/release")}
FFMPEG = r"C:\Users\User\scoop\shims\ffmpeg.exe"
FPS = 60                # capture ticks a second = the video's constant frame rate
TICK = 1 / FPS
EVENTS_EVERY = 0.25     # events.jsonl is read this often, not every tick
GRACE = 300             # a stall = no step logged for turn timeout + this many s -> the GUI is killed
DEAD = "http://127.0.0.1:9"   # --base-url runs: any cloud call goes to a dead local port
CLOUD_URLS = ("AWS_ENDPOINT_URL", "AWS_ENDPOINT_URL_BEDROCK_RUNTIME", "ANTHROPIC_BASE_URL", "ANTHROPIC_BEDROCK_BASE_URL")
# every child without a console window: a console the system makes for one pops up and takes the foreground
NO_WINDOW = subprocess.CREATE_NO_WINDOW
CLOUD_KEYS = ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "ANTHROPIC_API_KEY")
SECRETS = ("anthropic_api_key", "aws_access_key_id", "aws_secret_access_key", "openai_api_key")   # config.json fields


# ------------------------------------------------------------------ run folder + config
def prepare(gui: str, tag: str, mode: str) -> tuple[Path, Path]:
    # the pid keeps parallel runs started in the same second apart (research pilot runs 3 at once)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    run = LIVE / "runs" / f"{stamp}-{os.getpid()}-{gui}-gui{'-' + tag if tag else ''}"
    shots = LIVE / "shots" / run.name
    shots.mkdir(parents=True, exist_ok=True)
    # a subprocess: build_test_world imports rpgtui, whose config paths are fixed at import; it copies the REAL config
    r = subprocess.run([sys.executable, str(LIVE / "build_test_world.py"), "prepare", str(run), mode],
                       cwd=ROOT / "python", capture_output=True, text=True, creationflags=NO_WINDOW)
    print(r.stdout + r.stderr, end="", flush=True)
    r.check_returncode()
    (shots / "run.txt").write_text(str(run), encoding="utf-8")   # the scorers find metrics.log + the save from here
    return run, shots


def override(run: Path, a) -> None:
    """--provider / --model / --region / --base-url / --set: the run's COPIED config only, never the owner's."""
    f = run / "home" / ".rpgtui" / "config.json"
    cfg = json.loads(f.read_text(encoding="utf-8"))
    if a.fake or a.base_url:   # offline / local: no cloud key in this copy; --base-url = the app's "openai" provider
        cfg.update({k: "" for k in SECRETS}, provider="openai", base_url=a.base_url or DEAD, openai_api_key="local")
    cfg.update({k: v for k, v in (("model", a.model), ("provider", a.provider), ("aws_region", a.region)) if v})
    cfg.update(dict(s.split("=", 1) for s in a.set))
    f.write_text(json.dumps(cfg, indent=2), encoding="utf-8", newline="\n")
    print(f"run config: provider={cfg.get('provider')} model={cfg.get('model')} region={cfg.get('aws_region')}"
          f"{' base_url=' + cfg['base_url'] if a.base_url else ''}{' (offline fake GM)' if a.fake else ''}", flush=True)


def scrub(run: Path) -> None:
    """Once the run ends, however it ends: the run's COPY of the owner's config with every key field blanked, so no
    key (DPAPI-sealed, still openable by this user) outlives a run on disk. The owner's own config is never touched."""
    f = run / "home" / ".rpgtui" / "config.json"
    assert LIVE / "runs" in f.parents, f   # only ever a run folder's copy
    if f.is_file():
        try:
            cfg = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:   # half-written by a killed run: nothing in it worth keeping
            cfg = {}
        f.write_text(json.dumps(cfg | dict.fromkeys(SECRETS, ""), indent=2), encoding="utf-8", newline="\n")
        assert not any(json.loads(f.read_text(encoding="utf-8")).get(k) for k in SECRETS), f"a key is left in {f}"


def scrub_leftovers() -> None:
    """At the start of every run: the copies earlier runs left behind (a killed run never reaches its own scrub). A run
    still playing in parallel keeps its keys: its driver's pid (the run folder's third field) is alive."""
    for f in (LIVE / "runs").glob("*/home/.rpgtui/config.json"):
        run = f.parents[2]
        pid = (run.name.split("-") + ["", "", ""])[2]
        if not (pid.isdigit() and alive(int(pid))):
            try:
                scrub(run)
            except OSError as e:
                print(f"scrub: {run.name}: {e}", flush=True)


def alive(pid: int) -> bool:
    h = kernel32.OpenProcess(0x1000, False, pid)       # PROCESS_QUERY_LIMITED_INFORMATION
    code = W.DWORD()
    ok = bool(h) and kernel32.GetExitCodeProcess(h, ctypes.byref(code))
    if h:
        kernel32.CloseHandle(h)
    return bool(ok) and code.value == 259               # STILL_ACTIVE


def dotenv(path: Path) -> dict:
    """python/.env as rpgtui config._load_dotenv reads it (values never printed)."""
    out = {}
    for line in (path.read_text(encoding="utf-8").splitlines() if path.is_file() else []):
        k, eq, v = line.strip().partition("=")
        if eq and k.strip() and not k.startswith("#"):
            v = v.strip()
            out[k.strip()] = v.strip("'\"") if v[:1] in ("'", '"') else v.split(" #")[0].split("\t#")[0].strip()
    return out


def child_env(run: Path, a) -> dict:
    env = dict(os.environ, USERPROFILE=str(run / "home"), RPGTUI_GAMES_DIR=str(run / "games"), PYTHONIOENCODING="utf-8")
    provider = "openai" if a.fake or a.base_url else a.provider
    if provider:      # python/.env's RPGTUI_PROVIDER beats config.json (Config.load): pin the run's own
        env["RPGTUI_PROVIDER"] = provider
    if a.region:
        env["AWS_REGION"] = a.region
    env["LOREBOUND_VISIBLE"] = "1" if a.visible else "0"   # script mode: on screen (--visible) or off the desktop
    if a.fake or a.base_url:   # set keys stop python/.env from filling them; SDK endpoint envs -> a dead port
        env.update({k: DEAD for k in CLOUD_URLS} | {k: "disabled" for k in CLOUD_KEYS})
    if a.exe:   # a built Python app must need no Python: none on its PATH, no PYTHONHOME / PYTHONPATH
        env["PATH"] = os.pathsep.join(d for d in env.get("PATH", "").split(os.pathsep)
                                      if d and "python" not in d.lower() and not (Path(d) / "python.exe").exists())
        for k in ("PYTHONHOME", "PYTHONPATH"):
            env.pop(k, None)
    if a.gui == "rs":   # the Rust exe reads only a .env beside itself: hand it python/.env's AWS keys (unless set)
        de = dotenv(ROOT / "python" / ".env")
        env.update({k: de[k] for k in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_REGION")
                    if de.get(k) and not env.get(k)})
    return env


# ------------------------------------------------------------------ the window: PrintWindow by pid (as gui/shot.ps1)
user32, gdi32, kernel32, dwmapi = (ctypes.WinDLL(n) for n in ("user32", "gdi32", "kernel32", "dwmapi"))
ENUM = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
PTR, INT = ctypes.c_void_p, ctypes.c_int
for fn, res, args in (       # 64-bit handles: every handle typed, never ctypes' default int
        (user32.EnumWindows, W.BOOL, (ENUM, W.LPARAM)),
        (user32.GetWindowThreadProcessId, W.DWORD, (W.HWND, ctypes.POINTER(W.DWORD))),
        (user32.IsWindowVisible, W.BOOL, (W.HWND,)),
        (user32.GetWindow, W.HWND, (W.HWND, W.UINT)),
        (user32.GetWindowRect, W.BOOL, (W.HWND, ctypes.POINTER(W.RECT))),
        (user32.GetDC, W.HDC, (W.HWND,)),
        (user32.ReleaseDC, INT, (W.HWND, W.HDC)),
        (user32.PrintWindow, W.BOOL, (W.HWND, W.HDC, W.UINT)),
        (user32.GetForegroundWindow, W.HWND, ()),
        (gdi32.CreateCompatibleDC, W.HDC, (W.HDC,)),
        (gdi32.CreateCompatibleBitmap, W.HBITMAP, (W.HDC, INT, INT)),
        (gdi32.SelectObject, W.HGDIOBJ, (W.HDC, W.HGDIOBJ)),
        (gdi32.DeleteObject, W.BOOL, (W.HGDIOBJ,)),
        (gdi32.DeleteDC, W.BOOL, (W.HDC,)),
        (gdi32.GetDIBits, INT, (W.HDC, W.HBITMAP, W.UINT, W.UINT, PTR, PTR, W.UINT)),
        (gdi32.CreateDIBSection, W.HBITMAP, (W.HDC, PTR, W.UINT, ctypes.POINTER(PTR), W.HANDLE, W.DWORD)),
        (gdi32.GdiFlush, W.BOOL, ()),
        (dwmapi.DwmGetWindowAttribute, ctypes.c_long, (W.HWND, W.DWORD, PTR, W.DWORD)),
        (kernel32.CreateToolhelp32Snapshot, W.HANDLE, (W.DWORD, W.DWORD)),
        (kernel32.OpenProcess, W.HANDLE, (W.DWORD, W.BOOL, W.DWORD)),
        (kernel32.GetExitCodeProcess, W.BOOL, (W.HANDLE, ctypes.POINTER(W.DWORD))),
        (kernel32.CloseHandle, W.BOOL, (W.HANDLE,))):
    fn.restype, fn.argtypes = res, args


class PROC(ctypes.Structure):   # PROCESSENTRY32W
    _fields_ = [("dwSize", W.DWORD), ("cntUsage", W.DWORD), ("th32ProcessID", W.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", W.DWORD), ("cntThreads", W.DWORD),
                ("th32ParentProcessID", W.DWORD), ("pcPriClassBase", ctypes.c_long), ("dwFlags", W.DWORD),
                ("szExeFile", ctypes.c_wchar * 260)]


class BMI(ctypes.Structure):   # BITMAPINFOHEADER (32 bpp BI_RGB needs no colour table)
    _fields_ = [("biSize", W.DWORD), ("biWidth", ctypes.c_long), ("biHeight", ctypes.c_long), ("biPlanes", W.WORD),
                ("biBitCount", W.WORD), ("biCompression", W.DWORD), ("biSizeImage", W.DWORD),
                ("biXPelsPerMeter", ctypes.c_long), ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", W.DWORD),
                ("biClrImportant", W.DWORD)]


for fn in (kernel32.Process32FirstW, kernel32.Process32NextW):
    fn.restype, fn.argtypes = W.BOOL, (W.HANDLE, ctypes.POINTER(PROC))


def family(pid: int) -> set[int]:
    """pid and its children: a venv python.exe is a launcher, the window belongs to its child."""
    out, e = {pid}, PROC()
    e.dwSize = ctypes.sizeof(PROC)
    snap = kernel32.CreateToolhelp32Snapshot(2, 0)    # TH32CS_SNAPPROCESS
    ok = kernel32.Process32FirstW(snap, ctypes.byref(e))
    while ok:
        if e.th32ParentProcessID == pid:
            out.add(e.th32ProcessID)
        ok = kernel32.Process32NextW(snap, ctypes.byref(e))
    kernel32.CloseHandle(snap)
    return out


def windows(pids: set[int]) -> list[int]:
    """The visible top-level windows of these processes, topmost first."""
    out = []

    def cb(h, _l):
        p = W.DWORD()
        user32.GetWindowThreadProcessId(h, ctypes.byref(p))
        if p.value in pids and user32.IsWindowVisible(h):
            out.append(h)
        return True
    user32.EnumWindows(ENUM(cb), 0)
    return out


def grab(h) -> tuple | None:
    """(x, y, w, h, BGRX bytes) of a window's visible frame (the DWM bounds: no invisible resize border)."""
    wr, r = W.RECT(), W.RECT()
    user32.GetWindowRect(h, ctypes.byref(wr))
    if dwmapi.DwmGetWindowAttribute(h, 9, ctypes.byref(r), ctypes.sizeof(r)):   # DWMWA_EXTENDED_FRAME_BOUNDS
        r = wr
    fw, fh = wr.right - wr.left, wr.bottom - wr.top
    if fw <= 0 or fh <= 0:
        return None
    screen = user32.GetDC(None)
    dc, bmp = gdi32.CreateCompatibleDC(screen), gdi32.CreateCompatibleBitmap(screen, fw, fh)
    old = gdi32.SelectObject(dc, bmp)
    user32.PrintWindow(h, dc, 2)                      # PW_RENDERFULLCONTENT: works when covered
    gdi32.SelectObject(dc, old)
    buf = ctypes.create_string_buffer(fw * fh * 4)
    bi = BMI(ctypes.sizeof(BMI), fw, -fh, 1, 32, 0, 0, 0, 0, 0, 0)   # top-down
    n = gdi32.GetDIBits(dc, bmp, 0, fh, buf, ctypes.byref(bi), 0)
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(dc)
    user32.ReleaseDC(None, screen)
    if n != fh:
        return None
    x0, y0, w, hh = r.left - wr.left, r.top - wr.top, r.right - r.left, r.bottom - r.top
    raw = buf.raw
    return r.left, r.top, w, hh, b"".join(raw[((y0 + y) * fw + x0) * 4:((y0 + y) * fw + x0 + w) * 4] for y in range(hh))


def paste(dst: bytearray, dw: int, dh: int, src: bytes, sw: int, sh: int, dx: int, dy: int) -> None:
    a, b = max(0, -dx), min(sw, dw - dx)
    if b > a:
        for y in range(max(0, -dy), min(sh, dh - dy)):
            o = ((y + dy) * dw + dx + a) * 4
            dst[o:o + (b - a) * 4] = src[(y * sw + a) * 4:(y * sw + b) * 4]


class Recorder:
    """The GUI's main window (+ its dialogs pasted where they stand) every TICK s -> ffmpeg -> demo.mp4. The first
    frame fixes the video size; a later frame of another size is cut / padded to it (top left)."""

    def __init__(self, pid: int, out: Path):
        self.pid, self.out, self.pids, self.ff, self.size, self.last = pid, out, {pid}, None, None, None
        self.frames, self.focus, self.err, self.t0 = 0, [], "", None

    def capture(self) -> tuple | None:
        wins = windows(self.pids)
        if not wins:
            self.pids = family(self.pid)
            wins = windows(self.pids)
        main = [h for h in wins if not user32.GetWindow(h, 4)]    # GW_OWNER: none = the frame, not a dialog
        g = max((g for g in map(grab, main) if g), key=lambda g: g[2] * g[3], default=None)
        if g is None:
            return None
        x, y, w, h, img = g
        img = bytearray(img)
        for o in reversed([h for h in wins if user32.GetWindow(h, 4)]):    # dialogs / popups, topmost pasted last
            d = grab(o)
            if d:
                paste(img, w, h, d[4], d[2], d[3], d[0] - x, d[1] - y)
        if user32.GetForegroundWindow() in wins:
            self.focus.append(self.frames)
        return w, h, img

    def step(self) -> None:
        """The frames owed since the first one (one per TICK of wall time): a fresh capture, else the last one again,
        written as often as ticks were missed, so the video keeps real time at a constant FPS."""
        if self.err:
            return
        now = time.monotonic()
        owed = 1 if self.t0 is None else int((now - self.t0) / TICK) + 1 - self.frames
        if owed <= 0:
            return
        f = self.capture() or self.last
        if f is None:
            return
        if self.t0 is None:
            self.t0 = now
        if self.ff is None:
            self.size = (f[0] - f[0] % 2, f[1] - f[1] % 2)
            self.ff = subprocess.Popen(
                [FFMPEG if Path(FFMPEG).is_file() else "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                 "-f", "rawvideo", "-pix_fmt", "bgr0", "-s", "%dx%d" % self.size, "-framerate", str(FPS),
                 "-i", "-", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23", "-pix_fmt", "yuv420p",
                 "-movflags", "+faststart", str(self.out / "demo.mp4")],
                stdin=subprocess.PIPE, stderr=(self.out / "ffmpeg.log").open("wb"), creationflags=NO_WINDOW)
        w, h = self.size
        img = f[2] if (f[0], f[1]) == (w, h) else bytearray(w * h * 4)
        if img is not f[2]:
            paste(img, w, h, f[2], f[0], f[1], 0, 0)
        try:
            for _ in range(owed):
                self.ff.stdin.write(img)
            self.frames, self.last = self.frames + owed, f
        except OSError as e:
            self.err = f"ffmpeg stopped: {e} (see ffmpeg.log)"

    def now(self) -> int:
        """The video frame of this wall-clock moment (video time = wall time from the first frame)."""
        return 0 if self.t0 is None else int((time.monotonic() - self.t0) / TICK)

    def png(self, path: Path) -> bool:
        from PIL import Image
        f = self.capture() or self.last
        if f:
            Image.frombuffer("RGB", (f[0], f[1]), bytes(f[2]), "raw", "BGRX", 0, 1).save(path)
        return bool(f)

    def close(self) -> None:
        if self.ff is not None:
            self.ff.stdin.close()
            self.ff.wait()


# ------------------------------------------------------------------ the round
def kill(proc) -> None:
    """The GUI and its children (a venv python.exe is a launcher)."""
    subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, creationflags=NO_WINDOW)
    proc.wait()


def new_events(path: Path, seen: int) -> list[dict]:
    """The events after the first `seen`; a line still being written (no newline yet) waits for the next look."""
    lines = path.read_text(encoding="utf-8").split("\n")[:-1] if path.is_file() else []
    return [json.loads(x) for x in lines[seen:]]


def mmss(frames: int) -> str:
    s = int(frames * TICK)
    return f"{s // 60}:{s % 60:02d}"


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--gui", choices=("py", "rs"), default="py")
    ap.add_argument("--steps", default=str(LIVE / "gui-ten.steps"))
    ap.add_argument("--tag", default="", help="run folder suffix (score_game.py <tag> finds it)")
    ap.add_argument("--provider", default="", help="this run only: bedrock | anthropic | openai")
    ap.add_argument("--model", default="", help="this run only, e.g. deepseek.v3.2")
    ap.add_argument("--region", default="", help="this run only: AWS region (also AWS_REGION for the GUI)")
    ap.add_argument("--base-url", default="", help="this run only: an OpenAI-compatible endpoint, e.g. a llama.cpp "
                    "server at http://127.0.0.1:8191/v1 (provider openai; cloud keys + endpoints blanked)")
    ap.add_argument("--set", action="extend", nargs="+", default=[], metavar="KEY=VALUE",
                    help="any other config key for this run only, e.g. --set memory=off turn_mode=pipeline")
    ap.add_argument("--exe", default="", help="a built app instead of --gui's command, same args, run with no Python "
                    "on its PATH (gui/python/make_standalone.py: gui/python/build/lorebound.dist/lorebound.exe)")
    ap.add_argument("--fake", action="store_true", help="the GUI's offline fake GM (no AI call at all)")
    ap.add_argument("--visible", action="store_true", help="a round the owner watches live: the window stays on "
                    "screen (LOREBOUND_VISIBLE=1); else script mode puts it fully left of the desktop")
    ap.add_argument("--prepare", choices=("pack", "hero", "cyber"), default="pack",
                    help="hero / cyber: also a ready campaign to `open lorebound-test-world-the-ninefold-reach`")
    ap.add_argument("--turn-timeout", type=float, default=600, help="s per turn / open / New Game (local models: 1500)")
    a = ap.parse_args()
    steps = Path(a.steps).resolve()
    cmd, cwd = ([str(Path(a.exe).resolve())], Path(a.exe).resolve().parent) if a.exe else GUI[a.gui]
    if not Path(cmd[0]).is_file():
        sys.exit(f"no {a.gui} GUI at {cmd[0]}")
    scrub_leftovers()
    run, shots = prepare(a.gui, a.tag, a.prepare)
    try:
        return play(a, steps, cmd, cwd, run, shots)
    finally:
        scrub(run)


def play(a, steps: Path, cmd: list, cwd: Path, run: Path, shots: Path) -> int:
    override(run, a)
    args = cmd + ["--script", str(steps), "--out", str(shots), "--turn-timeout", str(a.turn_timeout)] + \
        (["--fake"] if a.fake else [])
    log = (shots / "gui.log").open("wb")
    t0 = time.monotonic()
    proc = subprocess.Popen(args, cwd=cwd, env=child_env(run, a), stdout=log, stderr=subprocess.STDOUT,
                            creationflags=NO_WINDOW)
    print(f"run {run.name}: {a.gui} GUI pid {proc.pid}, steps {steps.name}", flush=True)
    ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))   # physical px, as the GUI (Per-Monitor V2)
    rec, events, shot_n, last_ev, why = Recorder(proc.pid, shots), [], 0, time.monotonic(), ""
    next_look = 0.0
    try:
        while True:
            rec.step()
            if time.monotonic() < next_look:   # between looks at events.jsonl: sleep to the next frame tick
                nxt = rec.t0 + rec.frames * TICK if rec.t0 is not None else time.monotonic() + TICK
                time.sleep(max(0.0, min(nxt, next_look) - time.monotonic()))
                continue
            next_look = time.monotonic() + EVENTS_EVERY
            alive = proc.poll() is None
            for ev in new_events(shots / "events.jsonl", len(events)):
                ev["video"], last_ev = mmss(rec.now()), time.monotonic()   # wall time: frames may lag a slow encode
                events.append(ev)
                print(f"{ev['video']:>6} {ev['i']:>3} {ev['op']} {ev['arg'][:60]} -> {ev['res'][:90]}", flush=True)
                if ev["op"] == "shot":
                    shot_n += 1
                    ev["png"] = f"{shot_n:02d}-{ev['arg']}.png"
                    if not rec.png(shots / ev["png"]):
                        ev["png"] = "(no window to capture)"
            if not alive:
                break
            if time.monotonic() - last_ev > a.turn_timeout + GRACE:
                why = f"STALL: no step finished for {a.turn_timeout + GRACE:.0f}s: the GUI was killed"
                kill(proc)
                break
    except KeyboardInterrupt:
        why = "interrupted (ctrl+c): the GUI was killed"
        kill(proc)
    rec.close()
    log.close()
    code = proc.returncode
    quit_seen = any(e["op"] == "quit" for e in events)
    crash = why or ("" if code == 0 and quit_seen else f"CRASH: the GUI exited with code {code}"
                    f"{'' if quit_seen else ' before the steps ended'} (see gui.log)")
    timeouts = [e for e in events if "TIMEOUT" in e["res"]]
    summary(shots, run, steps, a, events, rec, time.monotonic() - t0, crash, code)
    print(f"video:   {shots / 'demo.mp4'}\nsummary: {shots / 'summary.md'}", flush=True)
    return 1 if crash or timeouts else 0


def summary(shots: Path, run: Path, steps: Path, a, events: list, rec: Recorder, secs: float, crash: str, code) -> None:
    turns = [json.loads(x) for x in (shots / "turns.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()] \
        if (shots / "turns.jsonl").is_file() else []
    out = [f"# GUI test round ({a.gui}) — {run.name}", "",
           f"steps: {steps.name} · {len(events)} played · {secs / 60:.1f} min · GUI exit code {code}",
           f"run folder: {run}",
           f"video: demo.mp4 · {rec.frames} frames = {mmss(rec.frames)} ({FPS} fps constant, real time)"
           + (f" · {rec.err}" if rec.err else ""), "",
           "| # | video | step | result | secs |", "|---|---|---|---|---|"]
    out += [f"| {e['i']} | {e['video']} | {e['op']} {e['arg'][:70]} | "
            f"{(e.get('png') or e['res']).replace('|', '/')[:140]} | {e['secs']:.1f} |" for e in events]
    out += ["", "## Story after each turn", ""]
    for e in events:
        story = e.get("story")
        if story is None and e["op"] == "turn":
            story = next((t["story"] for t in turns if t["step"] == e["i"]), "")
        if story is not None:
            out += [f"### {e['i']}. {e['op']} {e['arg'][:100]}  ({e['res'][:80]})", "", "```text",
                    story or "(no story text)", "```", ""]
    errs = ([crash] if crash else []) + [f"step {e['i']} {e['op']} {e['arg'][:60]}: {e['res']}" for e in events
                                         if any(k in e["res"] for k in ("TIMEOUT", "⚠", "error:", "unknown step"))]
    if rec.focus:
        errs.append(f"the GUI window was the foreground window in {len(rec.focus)} frames (first at "
                    f"{mmss(rec.focus[0])}): it took the owner's keyboard")
    log = (shots / "gui.log").read_text(encoding="utf-8", errors="replace") if (shots / "gui.log").is_file() else ""
    if "Traceback" in log:
        errs.append("gui.log has tracebacks:\n```text\n" + log[log.find("Traceback"):][-4000:] + "\n```")
    out += ["## Errors", ""] + ([f"- {x}" for x in errs] or ["none"])
    (shots / "summary.md").write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    sys.exit(main())
