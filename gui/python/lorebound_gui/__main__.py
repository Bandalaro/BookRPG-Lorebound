"""python -m lorebound_gui [--fake] [--games DIR] [--open SLUG] [--move TEXT] [--world ID] [--ng SPEC] [--still]
(run from gui/python). Without --open / --ng the app opens on the title.

--fake   offline GM (gui/ui/fake_gm.json through a local OpenAI-compatible server): no AI call, config.json untouched
--games  play from this games folder instead of the configured one (tests: a copy of a save)
--open   open this save at start; --move: then send this move once the resume turn is done
--world  the title's world (default: random, as the TUI)
--ng     open New Game scripted: "world=wuxia;camp-name=...;hero-name=...;step=2;roll=pitch;begin=1"
--still  hold every animation on its first frame (side-by-side screenshots)
--view   once --open's save is open: inventory | skills | grimoire | look | wardrobe | settings | import (screenshots)
--tick   with --still: the hosted TUI screens' animation clock held at this tick (bag open / idle, skill cast)
--no-launcher    skip the launcher popup (update check); --fake, --still and --script skip it too
--launcher-shot  show the launcher frozen in a state ("ask" | "download"): no network (screenshots)
--script FILE --out DIR [--turn-timeout S]   play a steps file (script.py; the end tests, tests/live/gui_run.py):
                 the window shows without taking the focus; events.jsonl + turns.jsonl go to DIR
--bind-install   a BUILT app only (gui/python/make_standalone.py), run once by the installer: machine-lock the sealed
                 blobs (securepack.bind_install) and exit, no window"""
import argparse
import ctypes


def main() -> None:
    ap = argparse.ArgumentParser(prog="lorebound_gui")
    ap.add_argument("--fake", action="store_true")
    ap.add_argument("--games")
    ap.add_argument("--open")
    ap.add_argument("--move")
    ap.add_argument("--world")
    ap.add_argument("--ng")
    ap.add_argument("--still", action="store_true")
    ap.add_argument("--view")
    ap.add_argument("--tick", type=int, default=0)
    ap.add_argument("--no-launcher", action="store_true")
    ap.add_argument("--launcher-shot", choices=("ask", "download"))
    ap.add_argument("--script")
    ap.add_argument("--out", default=".")
    ap.add_argument("--turn-timeout", type=float, default=600)
    ap.add_argument("--bind-install", action="store_true")
    args = ap.parse_args()
    if args.bind_install:   # before wx and the app load: the installer's step needs neither
        return bind_install()
    import wx

    from .app import MainWindow
    from .launcher import Launcher
    try:   # Per-Monitor V2, as the Rust exe's manifest (gui/rust/ui/app.manifest): same pixels on a scaled display
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except (AttributeError, OSError):
        pass
    app = wx.App(False)
    app.SetAppearance(wx.App.Appearance.Dark)   # wx 3.3: dark menus, title bar, scrollbars, common controls
    start = lambda: setattr(app, "win", MainWindow(args))  # noqa: E731
    if args.launcher_shot or not (args.no_launcher or args.fake or args.still or args.script):
        app.launcher = Launcher(start, args.launcher_shot)
    else:
        start()
    app.MainLoop()


def bind_install() -> None:
    """The installed blobs' folder (<dist>/rpgtui: skillpack + prompts): rewrapped to this machine's key,
    .install_salt written next to them (idempotent). Refused from source: it would rewrite the repo's blobs."""
    if "__compiled__" not in globals():
        raise SystemExit("--bind-install: only in a built app (gui/python/make_standalone.py)")
    from rpgtui.pack import securepack
    securepack.bind_install()


if __name__ == "__main__":
    main()
