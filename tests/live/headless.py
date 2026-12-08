"""Headless end-test round for the Python app (docs/features/headless-tests.md).

    cd D:\\TUI_Based\\python
    python ..\\tests\\live\\headless.py --steps ..\\tests\\live\\round1.steps [--model <id>] [--provider <p>] [--region <r>]

Plays a .steps file (format: the header of autoplay.ps1) against the real app through Textual's run_test pilot:
no window, no keyboard, no desktop screenshots. A fresh run folder (tests/live/runs/<stamp>-py-headless: its own
home + games + a copy of the owner's config, made by build_test_world.py prepare) so real API turns work and the
real ~/.rpgtui is never touched. Each `shot` -> tests/live/shots/<run>/NN-name.svg + .txt (+ .png via Pillow).
headless.log = every step with its time; summary.md = per-step results, the story after each turn, notices, errors.
"""
from __future__ import annotations

import argparse
import asyncio
import io
import json
import os
import subprocess
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

LIVE = Path(__file__).resolve().parent
ROOT = LIVE.parent.parent
SIZE = (160, 48)
TURN_TIMEOUT = 300
KEYS = {"{ENTER}": "enter", "{TAB}": "tab", "{ESC}": "escape", "{RIGHT}": "right", "{LEFT}": "left", "{UP}": "up",
        "{DOWN}": "down", "{BACKSPACE}": "backspace", "{BS}": "backspace", "{PGUP}": "pageup", "{PGDN}": "pagedown",
        "{F1}": "f1", "{F2}": "f2", "{HOME}": "home", "{END}": "end", " ": "space"}


def key_name(k: str) -> str:
    """A SendKeys key (autoplay.ps1) -> a Textual key name: {ENTER} -> enter, ^n -> ctrl+n, a -> a."""
    if k in KEYS:
        return KEYS[k]
    if k.startswith("^") and len(k) == 2:
        return f"ctrl+{k[1].lower()}"
    return k


def parse(path: Path) -> list[tuple[str, str]]:
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            op, _, arg = line.partition(" ")
            out.append((op, arg))
    return out


class Round:
    def __init__(self, steps, shots: Path):
        self.steps, self.i, self.shots, self.n = steps, 0, shots, 0
        self.log_f = (shots / "headless.log").open("a", encoding="utf-8")
        self.rows: list[dict] = []          # one per step: op, arg, secs, result
        self.notes: list[str] = []          # notify() calls (warnings / errors)
        self.errors: list[str] = []
        self.t0 = time.monotonic()
        self.app = None                     # the app being driven (for the demo-video recorder)
        self.frames: list[float] = []       # recorder frame times

    def log(self, m: str) -> None:
        line = f"{datetime.now():%H:%M:%S} {m}"
        self.log_f.write(line + "\n")
        self.log_f.flush()
        print(line, file=sys.__stdout__, flush=True)   # Textual captures print() inside an app

    # --- screenshots: SVG (Textual's own export) + plain text + a PNG drawn from the cells with Pillow
    def shot(self, app, name: str) -> str:
        self.n += 1
        base = self.shots / f"{self.n:02d}-{name}"
        con, segs, w, h = render(app)
        base.with_suffix(".svg").write_text(con.export_svg(title=name, clear=False), encoding="utf-8")
        text = con.export_text(clear=False)
        base.with_suffix(".txt").write_text(text, encoding="utf-8")
        try:
            png(segs, w, h, base.with_suffix(".png"))
        except Exception as e:  # noqa: BLE001 - the svg + txt are the shot; the png is a convenience
            self.log(f"  (png skipped: {e})")
        return text


def render(app):
    from rich.console import Console
    w, h = app.size
    con = Console(width=w, height=h, file=io.StringIO(), force_terminal=True, color_system="truecolor",
                  record=True, legacy_windows=False, safe_box=False)
    con.print(app.screen._compositor.render_update(full=True, screen_stack=app._background_screens))
    return con, list(con._record_buffer), w, h


async def record(r: "Round", frames: Path) -> None:
    """Demo video: a PNG of the current app every 0.5 s when the screen changed (r.app = the app being driven)."""
    frames.mkdir(exist_ok=True)
    last = None
    while True:
        await asyncio.sleep(0.5)
        app = r.app
        if app is None or app._exit:
            continue
        try:
            _, segs, w, h = render(app)
            key = hash(tuple((s.text, str(s.style)) for s in segs if not s.control))
            if key == last:
                continue
            last = key
            png(segs, w, h, frames / f"{len(r.frames):06d}.png")
            r.frames.append(time.monotonic())
        except Exception:  # noqa: BLE001 - a frame mid-switch between screens; the next tick retries
            pass


def make_video(r: "Round", frames: Path, out: Path, cap: float = 2.5) -> None:
    """Frames -> one mp4; each frame holds until the next one, idle waits (AI thinking) capped at `cap` s."""
    t = r.frames
    if not t:
        return
    lines = []
    for i, t0 in enumerate(t):
        lines += [f"file '{i:06d}.png'", f"duration {min((t[i + 1] if i + 1 < len(t) else t0 + 3) - t0, cap):.3f}"]
    lines.append(f"file '{len(t) - 1:06d}.png'")
    (frames / "list.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    import subprocess
    res = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0",
                          "-i", "list.txt", "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2:flags=neighbor,format=yuv420p",
                          "-r", "30", "-c:v", "libx264", "-crf", "20", str(out)], cwd=frames)
    if res.returncode == 0:
        import shutil
        shutil.rmtree(frames, ignore_errors=True)
        r.log(f"video: {out}")
    else:
        r.log(f"video failed (frames kept in {frames})")


def png(segs, w: int, h: int, out: Path) -> None:
    from PIL import Image, ImageDraw, ImageFont
    from rich.cells import cell_len
    from rich.segment import ControlType
    font = ImageFont.truetype("C:/Windows/Fonts/CascadiaMono.ttf", 15)
    alt = ImageFont.truetype("C:/Windows/Fonts/seguisym.ttf", 14)    # glyphs Cascadia lacks (emoji-ish symbols)
    cw, ch = 9, 18
    img = Image.new("RGB", (w * cw, h * ch), (18, 12, 8))
    d = ImageDraw.Draw(img)
    x = y = 0
    blocks = {"▀": (0, 0, 1, .5), "▄": (0, .5, 1, 1), "█": (0, 0, 1, 1), "▌": (0, 0, .5, 1), "▐": (.5, 0, 1, 1)}
    for s in segs:
        if s.control:   # Textual's update moves the cursor to each line instead of writing newlines
            for c in s.control:
                if c[0] == ControlType.CURSOR_MOVE_TO:
                    x, y = c[1], c[2]
            continue
        st = s.style
        fg = st.color.get_truecolor() if st and st.color else (243, 233, 220)
        bg = st.bgcolor.get_truecolor() if st and st.bgcolor else (18, 12, 8)
        if st and st.reverse:
            fg, bg = bg, fg
        for c in s.text:
            if c == "\n":
                x, y = 0, y + 1
                continue
            n = cell_len(c)
            if x < w and y < h:
                x0, y0 = x * cw, y * ch
                d.rectangle((x0, y0, x0 + cw * n - 1, y0 + ch - 1), fill=tuple(bg))
                if c in blocks:
                    a, b, e, f = blocks[c]
                    d.rectangle((x0 + a * cw, y0 + b * ch, x0 + e * cw - 1, y0 + f * ch - 1), fill=tuple(fg))
                elif c != " ":
                    fnt = font if font.getmask(c).getbbox() or ord(c) < 0x2500 else alt
                    d.text((x0, y0), c, font=fnt, fill=tuple(fg))
            x += n
    img.save(out)


def busy(app) -> str:
    """Why the game is not ready for the next move ('' = idle). The title app is never 'busy'."""
    if not hasattr(app, "busy"):
        return ""
    if app.busy:
        return "busy"
    try:
        if app.query_one("#prompt").disabled:
            return "prompt disabled"
    except Exception:  # noqa: BLE001 - a modal screen on top
        pass
    running = [w.name for w in app.workers if w.is_running and w.name in ("_worker", "_home_ask", "_export")]
    return ", ".join(running)


async def wait_idle(r: Round, app, pilot, timeout: float = TURN_TIMEOUT, start: float = 3.0) -> str:
    """After a move: give the turn `start` s to begin, then wait until the game has been idle for 3 s."""
    t0 = time.monotonic()
    await pilot.pause(start)
    quiet = None
    while time.monotonic() - t0 < timeout:
        if app._exit:
            return "app exited"
        why = busy(app)
        if why:
            quiet = None
        elif quiet is None:
            quiet = time.monotonic()
        elif time.monotonic() - quiet >= 3:
            return f"idle after {time.monotonic() - t0:.0f}s"
        await pilot.pause(0.5)
    return f"TIMEOUT after {timeout}s ({busy(app)})"


def story(app) -> str:
    buf = getattr(app, "_gm_buf", "") or ""
    return buf[getattr(app, "_gm_mark", 0):].strip() or buf.strip()


async def drive(r: Round, app, pilot) -> None:
    """Play steps into this app until it exits (the title hands over to the game and back) or the steps run out."""
    r.app = app
    while r.i < len(r.steps):
        if app._exit:
            return
        op, arg = r.steps[r.i]
        game = hasattr(app, "busy")
        if op == "settle" and not game:
            # Begin / Load: the title is sealing; the game app picks this settle up once it opens
            for _ in range(int(TURN_TIMEOUT / 0.5)):
                if app._exit:
                    return
                await pilot.pause(0.5)
            r.log("  settle: the title never handed over")
        t = time.monotonic()
        r.log(f"{op} {arg}")
        res = "ok"
        if op == "key":
            await pilot.press(key_name(arg))
            await pilot.pause(0.6)
        elif op == "keyn":
            c, k = arg.split(" ", 1)
            for _ in range(int(c)):
                await pilot.press(key_name(k))
                await pilot.pause(0.15)
        elif op == "type":
            await pilot.press(*[key_name(c) for c in arg])
            await pilot.pause(0.3)
        elif op == "turn":
            before = story(app)
            await pilot.press(*[key_name(c) for c in arg], "enter")
            res = await wait_idle(r, app, pilot)
            after = story(app)
            res += "" if after != before else " (no new story text)"
            r.rows.append({"op": "story", "arg": arg, "secs": 0, "res": after[-6000:]})   # the whole turn: the story is not kept anywhere else
            with (r.shots / "turns.jsonl").open("a", encoding="utf-8") as f:   # research scorer input (docs/features/research-pilot.md)
                f.write(json.dumps({"step": r.i + 1, "player": arg, "res": res, "secs": round(time.monotonic() - t, 2),
                                    "story": after[-6000:]}, ensure_ascii=False) + "\n")
            if "⚠" in after[-2000:]:
                r.errors.append(f"turn '{arg}': " + after[after.rfind("⚠"):][:300])
        elif op == "wait":
            await pilot.pause(float(arg))
        elif op == "settle":
            res = await wait_idle(r, app, pilot, TURN_TIMEOUT + 100, 10)
            r.rows.append({"op": "story", "arg": "(settle)", "secs": 0, "res": story(app)[-6000:]})
        elif op == "shot":
            text = r.shot(app, arg)
            first = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
            res = f"{r.n:02d}-{arg} · {type(app.screen).__name__} · {first[:70]}"
        else:
            res = "unknown step"
        secs = time.monotonic() - t
        r.rows.append({"op": op, "arg": arg, "secs": secs, "res": res})
        if res != "ok":
            r.log(f"  -> {res} ({secs:.1f}s)")
        r.i += 1
    if not app._exit:
        app.exit()


def override(run: Path, model: str = "", provider: str = "", region: str = "", extra: dict | None = None) -> None:
    """--model / --provider / --region / --set k=v: change the run's COPIED config only (run/home/.rpgtui/config.json),
    never the owner's. The region also goes into this process's AWS_REGION, which Config.load lets win over config.json."""
    if not (model or provider or region or extra):
        return
    f = run / "home" / ".rpgtui" / "config.json"
    cfg = json.loads(f.read_text(encoding="utf-8"))
    cfg.update({k: v for k, v in (("model", model), ("provider", provider), ("aws_region", region)) if v})
    cfg.update(extra or {})
    f.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    if region:
        os.environ["AWS_REGION"] = region
    print(f"run config: provider={cfg.get('provider')} model={cfg.get('model')} region={cfg.get('aws_region')}",
          file=sys.__stdout__, flush=True)


def prepare(tag: str = "") -> tuple[Path, Path]:
    # the pid keeps parallel runs started in the same second apart (research pilot runs 3 at once)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    run = LIVE / "runs" / f"{stamp}-{os.getpid()}-py-headless{'-' + tag if tag else ''}"
    shots = LIVE / "shots" / run.name
    shots.mkdir(parents=True, exist_ok=True)
    # a subprocess: build_test_world imports rpgtui, whose config paths are fixed at import (this process must import
    # rpgtui only AFTER USERPROFILE points at the run's home); prepare copies the REAL config into the run
    subprocess.run([sys.executable, str(LIVE / "build_test_world.py"), "prepare", str(run), "pack"],
                   cwd=ROOT / "python", check=True)
    return run, shots


async def main_async(steps: Path, model: str = "", provider: str = "", region: str = "", extra: dict | None = None,
                     tag: str = "") -> Path:
    run, shots = prepare(tag)
    (shots / "run.txt").write_text(str(run), encoding="utf-8")   # the scorer finds metrics.log + the save from here
    override(run, model, provider, region, extra)
    os.environ["USERPROFILE"] = str(run / "home")
    os.environ["RPGTUI_GAMES_DIR"] = str(run / "games")
    os.environ["COLORTERM"] = "truecolor"
    sys.path.insert(0, str(ROOT / "python"))
    from rpgtui.art import pixelup, sixel
    from rpgtui.core import store
    from rpgtui.core.config import HOME, Config
    from rpgtui.ui.app import RPGApp
    from rpgtui.ui.title import TitleApp
    from textual.app import App
    assert str(HOME).startswith(str(run)), f"config home {HOME} is not the run's"

    r = Round(parse(steps), shots)
    if os.environ.get("LB_STACKS"):   # debugging a stuck round: every thread's stack into stacks.log every N s
        import faulthandler
        faulthandler.dump_traceback_later(float(os.environ["LB_STACKS"]), repeat=True,
                                          file=(shots / "stacks.log").open("w", encoding="utf-8"))

        async def tasks():
            while True:
                await asyncio.sleep(float(os.environ["LB_STACKS"]))
                for t in asyncio.all_tasks():
                    st = t.get_stack(limit=12)
                    r.log(f"  task {t.get_name()}: " + " <- ".join(
                        f"{Path(f.f_code.co_filename).name}:{f.f_lineno} {f.f_code.co_name}" for f in st))
        asyncio.get_running_loop().create_task(tasks())
    r.log(f"run {run.name} steps={steps} size={SIZE}")
    real_notify = App.notify

    def notify(self, message, *a, **kw):
        sev = kw.get("severity", "information")
        r.notes.append(f"[step {r.i + 1} {sev}] {message}")
        r.log(f"  notify[{sev}]: {message}")
        return real_notify(self, message, *a, **kw)
    App.notify = notify
    sixel.setup(Config.load().pixels)     # no terminal probe: half-block cells, as a terminal without Sixel
    pixelup.setup(Config.load().pixel_detail)
    rec = asyncio.get_running_loop().create_task(record(r, shots / "frames"))
    while r.i < len(r.steps):
        title = TitleApp()
        try:
            async with title.run_test(size=SIZE) as pilot:
                await drive(r, title, pilot)
        except Exception:  # noqa: BLE001 - logged, the round stops
            r.errors.append("title app crashed:\n" + traceback.format_exc())
            r.log(r.errors[-1])
            break
        choice = title.return_value
        r.log(f"  title -> {choice if not isinstance(choice, tuple) else (choice[0], '...')}")
        if not isinstance(choice, tuple):
            break
        game = RPGApp(start=choice)
        try:
            async with game.run_test(size=SIZE) as pilot:
                await drive(r, game, pilot)
        except Exception:  # noqa: BLE001
            r.errors.append("game app crashed:\n" + traceback.format_exc())
            r.log(r.errors[-1])
            break
        finally:
            for e in store.export_all():
                r.errors.append(f"could not refresh the .md folder of {e}")
            store.close_all()
    rec.cancel()
    make_video(r, shots / "frames", shots / "demo.mp4")
    summary(r, run, steps)
    return shots


def summary(r: Round, run: Path, steps: Path) -> None:
    total = time.monotonic() - r.t0
    out = [f"# Headless round (py) — {run.name}", "", f"steps: {steps.name} · {len(r.steps)} steps, "
           f"{r.i} played · {total / 60:.1f} min · run folder: {run}", "", "| # | step | result | secs |",
           "|---|---|---|---|"]
    n = 0
    for row in r.rows:
        if row["op"] == "story":
            continue
        n += 1
        out.append(f"| {n} | {row['op']} {row['arg'][:60]} | {str(row['res']).replace('|', '/')[:110]} | "
                   f"{row['secs']:.1f} |")
    out += ["", "## Story after each turn", ""]
    for row in r.rows:
        if row["op"] == "story":
            out += [f"### {row['arg']}", "", "```", row["res"] or "(no story text)", "```", ""]
    out += ["## Notices", ""] + [f"- {x}" for x in r.notes] + ["", "## Errors", ""] + \
        ([f"```\n{e}\n```" for e in r.errors] or ["none"])
    (r.shots / "summary.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    r.log(f"done: {r.shots / 'summary.md'}")


def main() -> None:
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8", errors="replace")   # story text + box glyphs on a cp1252 console
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--steps", default=str(LIVE / "round1.steps"))
    ap.add_argument("--model", default="", help="model id for this run only (the copied config)")
    ap.add_argument("--provider", default="", help="provider for this run only (bedrock|anthropic|openai)")
    ap.add_argument("--region", default="", help="AWS region for this run only (a model offered in another region)")
    ap.add_argument("--patch", metavar="RUN", help="only apply --model/--provider to RUN's copied config (Rust round)")
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                    help="any other config key for this run only, e.g. --set memory=off (repeatable)")
    ap.add_argument("--tag", default="", help="suffix for the run folder name (research pilot condition)")
    a = ap.parse_args()
    extra = dict(s.split("=", 1) for s in a.set)
    if a.patch:
        return override(Path(a.patch), a.model, a.provider, a.region, extra)
    shots = asyncio.run(main_async(Path(a.steps).resolve(), a.model, a.provider, a.region, extra, a.tag))
    print(f"shots + logs: {shots}")


if __name__ == "__main__":
    main()
