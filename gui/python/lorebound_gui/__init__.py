"""Lorebound native desktop GUI (wxPython). Twin of gui/rust (wxDragon); both load gui/ui/main.xrc + skin.json.
The gui/ui files are package data: read through ui_bytes (a frozen build ships them as lorebound_gui/ui, e.g. Nuitka
--include-data-dir=gui/ui=lorebound_gui/ui; from source they come from the repo's gui/ui). The XRC and its icons load
from wx's memory file system, so nothing reads gui/ui by path after start.

Uses python/rpgtui as a library (the engine, saves, HUD, sheet, LPC hero) and never edits it.
Run: python -m lorebound_gui [--fake] [--games DIR] [--open SLUG] [--move TEXT] [--shot PNG]  (from gui/python)
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]          # D:/TUI_Based
UI = ROOT / "gui" / "ui"
if str(ROOT / "python") not in sys.path:
    sys.path.insert(0, str(ROOT / "python"))


def ui_bytes(name: str) -> bytes:
    """A gui/ui file (name relative to gui/ui, e.g. "icons/bag.png"): the package's own copy, else the repo's."""
    own = Path(__file__).resolve().parent / "ui" / name
    return (own if own.is_file() else UI / name).read_bytes()


def set_icon(win) -> None:
    """The app icon (assets/icons/app-icon.ico, every size in it) on a top-level window's title bar + taskbar button.
    Found as rpgtui finds assets/lpc (lpc._art_found): app-icon.ico beside the exe, else assets/icons/ beside the exe
    or a folder above it (an install root), else the repo's. No icon file = wx's default, never an error."""
    import wx
    exe, rel = Path(sys.executable).resolve().parent, Path("assets") / "icons" / "app-icon.ico"
    p = next((x for x in (exe / rel.name, *(d / rel for d in (exe, *exe.parents, ROOT))) if x.is_file()), None)
    if p:
        _quiet = wx.LogNull()   # a broken .ico must not pop a wx error box (script runs are unattended)
        icons = wx.IconBundle(str(p))
        if not icons.IsEmpty():
            win.SetIcons(icons)
