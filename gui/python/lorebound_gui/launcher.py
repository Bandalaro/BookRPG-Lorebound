"""The launcher splash: a borderless popup centred on screen (gui/ui/launcher.png, shown 1:1) with a status strip under
it drawn in the shared 5x7 font: CHECKING FOR UPDATES -> (a newer GitHub release: VERSION X IS OUT. UPDATE NOW?
[UPDATE] [LATER] -> DOWNLOADING UPDATE + bar + "x MB / y MB (z MB/s)" -> run the setup .exe, quit) -> STARTING -> the
main window. No network, a timeout, a 404, a rate limit or any error: straight on to the game, never more than ~5 s.
Twin: gui/rust/src/launcher.rs (same pixels for the same state)."""
import io
import json
import os
import subprocess
import tempfile
import threading
import time
import urllib.request

import wx

from . import set_icon, title, ui_bytes

VERSION = "2.0.1"   # this build's release (installer/RPGDungeon.iss AppVer, tag v2.0.1); twin: rust launcher::VERSION
API = "https://api.github.com/repos/Bandalaro/BookRPG-Lorebound/releases/latest"
DL = "https://github.com/Bandalaro/BookRPG-Lorebound/releases/download/"   # the only place a setup is fetched from
UA = "Lorebound-launcher"
STRIP, DEADLINE_MS = 56, 5000
_PAL = json.loads(ui_bytes("skin.json"))["palette"]
INK, WELL, BRASS_D, BRASS_L, PARCH = (tuple(int(_PAL[k][i:i + 2], 16) for i in (1, 3, 5))
                                      for k in ("ink", "panel2", "brass_d", "brass_l", "parch"))


def semver(tag: str):
    """'v1.2.3-rc1' -> (1, 2, 3); None if it is not a version."""
    core = tag.strip().lstrip("vV").split("-")[0].split("+")[0]
    try:
        return tuple(int(p) for p in (core.split(".") + ["0", "0"])[:3])
    except ValueError:
        return None


def newer(tag: str, cur: str = VERSION) -> bool:
    t = semver(tag)
    return t is not None and t > semver(cur)


def check():
    """The newer release's Windows setup: {tag, name, url, size}, else None. Raises on any network error."""
    req = urllib.request.Request(API, headers={"User-Agent": UA, "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=4) as r:
        rel = json.load(r)
    tag = str(rel.get("tag_name", ""))
    exes = sorted((a for a in rel.get("assets", []) if str(a.get("name", "")).lower().endswith(".exe")
                   and str(a.get("browser_download_url", "")).startswith(DL)),
                  key=lambda a: "setup" not in a["name"].lower())
    if not newer(tag) or not exes:
        return None
    a = exes[0]
    return {"tag": tag, "name": os.path.basename(a["name"]), "url": a["browser_download_url"], "size": int(a.get("size") or 0)}


def mb(n: float) -> str:
    return f"{n / 1048576:.1f}"


def buttons(w: int) -> list[tuple[str, int, int, int, int]]:
    """The ask state's [UPDATE] [LATER] boxes in strip px: (action, x0, y0, x1, y1), right-aligned."""
    out, x1 = [], w - 16
    for act, label in (("later", "LATER"), ("update", "UPDATE")):
        x0 = x1 - (len(label) * 12 - 2 + 20)
        out.insert(0, (act, x0, 6, x1, 34))
        x1 = x0 - 12
    return out


def strip(w: int, state: dict, sel: int) -> list[list]:
    """The status strip, STRIP x w px: a brass rule, the status line (scale 2), and the bar or the two buttons."""
    img = [[BRASS_D] * w] + [[INK] * w for _ in range(STRIP - 1)]
    kind = state["kind"]
    if kind == "ask":
        title.text(img, 16, 13, f"VERSION {state['tag'].lstrip('vV')} IS OUT. UPDATE NOW?", BRASS_L, 2)
        for i, (_act, x0, y0, x1, y1) in enumerate(buttons(w)):
            for y in range(y0, y1):
                for x in range(x0, x1):
                    edge = y in (y0, y1 - 1) or x in (x0, x1 - 1)
                    img[y][x] = BRASS_L if edge and i == sel else BRASS_D if edge or i == sel else WELL
            title.text(img, x0 + 10, y0 + 7, ("UPDATE", "LATER")[i], PARCH if i == sel else BRASS_L, 2)
        return img
    label = {"check": "CHECKING FOR UPDATES", "download": "DOWNLOADING UPDATE", "start": "STARTING"}[kind]
    title.text(img, 16, 12, label, BRASS_L, 2)
    frac = 1.0 if kind == "start" else 0.0
    if kind == "download":
        got, total, rate = state["got"], state["total"], state["rate"]
        info = f"{mb(got)} MB / {mb(total)} MB ({mb(rate)} MB/s)"
        title.text(img, w - 16 - len(info) * 12 + 2, 12, info, PARCH, 2)
        frac = min(1.0, got / total) if total else 0.0
    x0, x1, y0, y1 = 16, w - 16, 38, 46
    fill = x0 + 1 + int((x1 - x0 - 2) * frac)
    for y in range(y0, y1):
        for x in range(x0, x1):
            edge = y in (y0, y1 - 1) or x in (x0, x1 - 1)
            img[y][x] = BRASS_D if edge else BRASS_L if x < fill else WELL
    return img


class Launcher:
    """shot: a frozen state for screenshots ("ask" | "download"): no network, no auto-continue."""

    def __init__(self, on_done, shot: str | None = None):
        self.on_done, self.sel, self.done = on_done, 0, False
        im = wx.Image(io.BytesIO(ui_bytes("launcher.png")), wx.BITMAP_TYPE_PNG)
        self.w, self.h, self.pic = im.GetWidth(), im.GetHeight(), bytes(im.GetData())
        self.state = {"check": {"kind": "check"}, "ask": {"kind": "ask", "tag": "v9.9.9", "rel": {"tag": "v9.9.9", "name": "", "url": "", "size": 0}},
                      "download": {"kind": "download", "got": 126353408, "total": 237460106, "rate": 8808038}}[shot or "check"]
        self.frame = wx.Frame(None, title="Lorebound", style=wx.BORDER_NONE)
        set_icon(self.frame)   # its own taskbar button
        self.panel = wx.Panel(self.frame, size=(self.w, self.h + STRIP))
        self.frame.SetClientSize(self.w, self.h + STRIP)
        self.panel.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        self.panel.Bind(wx.EVT_PAINT, self.paint)
        self.panel.Bind(wx.EVT_KEY_DOWN, self.key)
        self.panel.Bind(wx.EVT_LEFT_DOWN, lambda e: self.click(e.GetX(), e.GetY()))
        self.frame.CentreOnScreen()
        self.frame.Show()
        self.panel.SetFocus()
        if shot:
            return
        threading.Thread(target=self._check, daemon=True).start()
        wx.CallLater(DEADLINE_MS, lambda: self.state["kind"] == "check" and self.start())

    # -------------------------------------------------------------- drawing + input
    def paint(self, _e) -> None:
        dc = wx.AutoBufferedPaintDC(self.panel)
        rows = strip(self.w, self.state, self.sel)
        data = self.pic + b"".join(bytes(p) for row in rows for p in row)
        dc.DrawBitmap(wx.Bitmap(wx.Image(self.w, self.h + STRIP, data)), 0, 0)

    def set(self, **state) -> None:
        self.state = state
        self.panel.Refresh(False)

    def key(self, e) -> None:
        if self.state["kind"] != "ask":
            return
        k = e.GetKeyCode()
        if k in (wx.WXK_LEFT, wx.WXK_RIGHT, wx.WXK_TAB):
            self.sel = 1 - self.sel
            self.panel.Refresh(False)
        elif k in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER, wx.WXK_SPACE):
            self.act(("update", "later")[self.sel])
        elif k == wx.WXK_ESCAPE:
            self.act("later")

    def click(self, x: int, y: int) -> None:
        if self.state["kind"] != "ask":
            return
        for act, x0, y0, x1, y1 in buttons(self.w):
            if x0 <= x < x1 and y0 <= y - self.h < y1:
                self.act(act)

    def act(self, act: str) -> None:
        if act == "later":
            self.start()
            return
        rel = self.state["rel"]
        self.set(kind="download", got=0, total=rel["size"], rate=0)
        threading.Thread(target=self._download, args=(rel,), daemon=True).start()

    # -------------------------------------------------------------- the flow
    def _check(self) -> None:
        try:
            rel = check()
        except Exception:   # noqa: BLE001 - no network, timeout, 404, rate limit, bad JSON: just play
            rel = None
        wx.CallAfter(self.checked, rel)

    def checked(self, rel) -> None:
        if self.done or self.state["kind"] != "check":
            return   # the 5 s deadline already moved on
        if rel is None:
            self.start()
        else:
            self.set(kind="ask", tag=rel["tag"], rel=rel)

    def _download(self, rel: dict) -> None:
        path = os.path.join(tempfile.gettempdir(), rel["name"])
        try:
            req = urllib.request.Request(rel["url"], headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=15) as r, open(path, "wb") as f:
                total = int(r.headers.get("Content-Length") or rel["size"] or 0)
                got, t0, last = 0, time.monotonic(), 0.0
                while chunk := r.read(1 << 16):
                    f.write(chunk)
                    got += len(chunk)
                    now = time.monotonic()
                    if now - last >= 0.1:
                        last = now
                        wx.CallAfter(self.set, kind="download", got=got, total=total, rate=got / max(now - t0, 1e-3))
            if total and got != total:
                raise OSError("short download")
            subprocess.Popen([path], close_fds=True)
        except Exception:   # noqa: BLE001 - a failed update never blocks the game
            wx.CallAfter(self.start)
            return
        wx.CallAfter(self.frame.Destroy)   # the setup runs; the game quits (no main window was made)

    def start(self) -> None:
        """STARTING, then the main window, then the popup goes (the main window exists first: wx keeps running)."""
        if self.done:
            return
        self.done = True
        self.set(kind="start")
        self.panel.Update()
        wx.CallAfter(self._finish)

    def _finish(self) -> None:
        self.on_done()
        self.frame.Destroy()


if __name__ == "__main__":   # self-check (no window): python -m lorebound_gui.launcher
    assert semver("v1.10.0") == (1, 10, 0) and semver("1.2") == (1, 2, 0) and semver("v2.0.0-rc1") == (2, 0, 0)
    assert newer("v2.0.2") and newer("v2.1") and not newer("v2.0.1") and not newer("v1.0.2") and not newer("v0.9.9") and not newer("nightly")
    assert [b[0] for b in buttons(836)] == ["update", "later"] and buttons(836)[-1][3] == 820
    s = strip(836, {"kind": "download", "got": 5, "total": 10, "rate": 1}, 0)
    assert len(s) == STRIP and all(len(r) == 836 for r in s) and s[40][17] == BRASS_L and s[40][818] == WELL
    print("launcher ok")
