"""Release check for the BUILT desktop apps (no Python on the child's PATH, temp home, offline):
  1. the exe's icon resource == assets/icons/app-icon.ico (every size, pixel for pixel)
  2. the exe starts and reaches the title screen (window found by pid, title-bar icon read back via WM_GETICON,
     a PrintWindow screenshot saved), then it is closed.

    py -3.12 tests\\live\\release_check.py <exe> <out-dir> [--launcher]
"""
import ctypes
import io
import os
import struct
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes as W
from pathlib import Path

from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parents[2]
ICO = ROOT / "assets" / "icons" / "app-icon.ico"
k32, u32, gdi = ctypes.WinDLL("kernel32", use_last_error=True), ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
k32.LoadLibraryExW.restype = W.HMODULE
k32.FindResourceW.restype = ctypes.c_void_p
k32.FindResourceW.argtypes = (W.HMODULE, ctypes.c_void_p, ctypes.c_void_p)
k32.LoadResource.restype = ctypes.c_void_p
k32.LoadResource.argtypes = (W.HMODULE, ctypes.c_void_p)
k32.LockResource.restype = ctypes.c_void_p
k32.LockResource.argtypes = (ctypes.c_void_p,)
k32.SizeofResource.argtypes = (W.HMODULE, ctypes.c_void_p)
ENUMNAME = ctypes.WINFUNCTYPE(W.BOOL, W.HMODULE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)
k32.EnumResourceNamesW.argtypes = (W.HMODULE, ctypes.c_void_p, ENUMNAME, ctypes.c_void_p)
RT_ICON, RT_GROUP_ICON = 3, 14
u32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))   # per-monitor v2: real pixels for window + work-area rects


def res(mod, typ, name) -> bytes:
    h = k32.FindResourceW(mod, name, typ)
    return ctypes.string_at(k32.LockResource(k32.LoadResource(mod, h)), k32.SizeofResource(mod, h))


def exe_ico(exe: str) -> bytes:
    """The exe's FIRST icon group (what Explorer, shortcuts and the taskbar show) rebuilt as .ico bytes."""
    mod = k32.LoadLibraryExW(exe, None, 0x2)   # LOAD_LIBRARY_AS_DATAFILE
    names = []
    k32.EnumResourceNamesW(mod, RT_GROUP_ICON, ENUMNAME(lambda m, t, n, l: names.append(n) or False), 0)
    grp = res(mod, RT_GROUP_ICON, names[0])
    _, _, count = struct.unpack_from("<HHH", grp)
    ents, imgs = [], []
    for i in range(count):
        w, h, cc, r, pl, bc, size, nid = struct.unpack_from("<BBBBHHIH", grp, 6 + i * 14)
        imgs.append(res(mod, RT_ICON, nid))
        ents.append((w, h, cc, r, pl, bc))
    out, off = bytearray(struct.pack("<HHH", 0, 1, count)), 6 + 16 * count
    for (w, h, cc, r, pl, bc), img in zip(ents, imgs):
        out += struct.pack("<BBBBHHII", w, h, cc, r, pl, bc, len(img), off)
        off += len(img)
    for img in imgs:
        out += img
    return bytes(out)


def frames(ico: bytes) -> dict:
    im = Image.open(io.BytesIO(ico))
    return {s: im.ico.getimage(s).convert("RGBA") for s in im.ico.sizes()}


def icon_check(exe: str) -> str:
    want, got = frames(ICO.read_bytes()), frames(exe_ico(exe))
    bad = [s for s in want if s not in got or ImageChops.difference(want[s], got[s]).getbbox()]
    return f"icon {'OK' if not bad and set(got) == set(want) else 'MISMATCH'}: exe sizes {sorted(got)}" + (
        f", differ {bad}" if bad else "")


ENUMWIN = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)


def windows(pid: int) -> list:
    out = []

    def cb(h, _):
        p = W.DWORD()
        u32.GetWindowThreadProcessId(h, ctypes.byref(p))
        if p.value == pid and u32.IsWindowVisible(h):
            n = u32.GetWindowTextLengthW(h)
            b = ctypes.create_unicode_buffer(n + 1)
            u32.GetWindowTextW(h, b, n + 1)
            out.append((h, b.value))
        return True
    u32.EnumWindows(ENUMWIN(cb), 0)
    return out


def shot(h, path: Path) -> None:
    r = W.RECT()
    u32.GetWindowRect(h, ctypes.byref(r))
    w, hh = r.right - r.left, r.bottom - r.top
    dc = u32.GetWindowDC(h)
    mdc = gdi.CreateCompatibleDC(dc)
    bmp = gdi.CreateCompatibleBitmap(dc, w, hh)
    gdi.SelectObject(mdc, bmp)
    u32.PrintWindow(h, mdc, 2)   # PW_RENDERFULLCONTENT
    buf = ctypes.create_string_buffer(w * hh * 4)
    bi = struct.pack("<IiiHHIIiiII", 40, w, -hh, 1, 32, 0, 0, 0, 0, 0, 0)
    gdi.GetDIBits(mdc, bmp, 0, hh, buf, ctypes.c_char_p(bi), 0)
    Image.frombuffer("RGBA", (w, hh), buf, "raw", "BGRA", 0, 1).convert("RGB").save(path)
    gdi.DeleteObject(bmp), gdi.DeleteDC(mdc), u32.ReleaseDC(h, dc)


def fits(h) -> str:
    """The window's rect against its monitor's work area (taskbar excluded): top must not sit above it."""
    r, mi = W.RECT(), (ctypes.c_long * 10)()
    u32.GetWindowRect(h, ctypes.byref(r))
    mi[0] = 40
    u32.GetMonitorInfoW(u32.MonitorFromWindow(h, 2), mi)
    wl, wt, wr, wb = mi[5:9]
    ok = r.top >= wt and r.left >= wl and r.right <= wr and r.bottom <= wb
    return (f"FIT {'OK' if ok else 'FAIL'}: window ({r.left},{r.top})-({r.right},{r.bottom}) "
            f"work area ({wl},{wt})-({wr},{wb}); top {r.top} >= {wt}: {r.top >= wt}")


def title_bar_icon(h, path: Path) -> str:
    """WM_GETICON small/big: the icon the frame really set (title bar + taskbar), drawn to a PNG."""
    u32.SendMessageW.restype = ctypes.c_void_p
    u32.SendMessageW.argtypes = (W.HWND, W.UINT, ctypes.c_void_p, ctypes.c_void_p)
    res_ = []
    for kind, size in ((0, 16), (1, 32)):   # ICON_SMALL, ICON_BIG
        hi = u32.SendMessageW(h, 0x7F, kind, 0)
        if not hi:
            res_.append(f"{'small' if kind == 0 else 'big'}=none")
            continue
        info = (ctypes.c_byte * 32)()   # ICONINFO: fIcon, x, y, hbmMask, hbmColor -> draw at the icon's own size
        u32.GetIconInfo(ctypes.c_void_p(hi), info)
        bm = (ctypes.c_byte * 32)()
        gdi.GetObjectW(ctypes.c_void_p(struct.unpack_from("<Q", bytes(info), 24)[0]), 32, bm)
        size = struct.unpack_from("<i", bytes(bm), 4)[0] or size
        dc = u32.GetDC(None)
        mdc = gdi.CreateCompatibleDC(dc)
        bmp = gdi.CreateCompatibleBitmap(dc, size, size)
        gdi.SelectObject(mdc, bmp)
        u32.DrawIconEx(mdc, 0, 0, ctypes.c_void_p(hi), size, size, 0, None, 3)
        buf = ctypes.create_string_buffer(size * size * 4)
        bi = struct.pack("<IiiHHIIiiII", 40, size, -size, 1, 32, 0, 0, 0, 0, 0, 0)
        gdi.GetDIBits(mdc, bmp, 0, size, buf, ctypes.c_char_p(bi), 0)
        got = Image.frombuffer("RGBA", (size, size), buf, "raw", "BGRA", 0, 1).convert("RGB")
        got.resize((size * 8, size * 8), Image.NEAREST).save(path.with_name(f"{path.stem}-{size}.png"))
        want = Image.alpha_composite(Image.new("RGBA", (size, size), (0, 0, 0, 255)),
                                     frames(ICO.read_bytes())[(size, size)]).convert("RGB")
        diff = ImageChops.difference(want, got).getbbox()
        res_.append(f"{'small' if kind == 0 else 'big'}={size}px {'app-icon' if not diff else 'DIFFERENT'}")
        gdi.DeleteObject(bmp), gdi.DeleteDC(mdc), u32.ReleaseDC(None, dc)
    return "window icon " + ", ".join(res_)


def run(exe: str, out: Path, launcher: bool) -> bool:
    out.mkdir(parents=True, exist_ok=True)
    home = Path(tempfile.mkdtemp(prefix="lb-release-home-"))
    env = dict(os.environ, USERPROFILE=str(home), RPGTUI_GAMES_DIR=str(home / "games"), LOREBOUND_VISIBLE="1")
    env["PATH"] = os.pathsep.join(d for d in env["PATH"].split(os.pathsep)
                                  if d and "python" not in d.lower() and not (Path(d) / "python.exe").exists())
    for k in ("PYTHONHOME", "PYTHONPATH"):
        env.pop(k, None)
    args = [exe] + ([] if launcher else ["--no-launcher"])
    si = subprocess.STARTUPINFO(dwFlags=subprocess.STARTF_USESHOWWINDOW, wShowWindow=4)   # SW_SHOWNOACTIVATE: no focus steal
    p = subprocess.Popen(args, cwd=str(Path(exe).parent), env=env, startupinfo=si)
    name = Path(exe).stem
    print(icon_check(exe))
    ok, t0, seen = False, time.time(), []
    while time.time() - t0 < 120 and p.poll() is None:
        seen = windows(p.pid)
        if seen and time.time() - t0 > 8:   # let the title draw its first frames
            break
        time.sleep(1)
    print(f"{name}: exit={p.poll()} alive={p.poll() is None} after {time.time() - t0:.0f} s, windows={[t for _, t in seen]}")
    if seen:
        h = max(seen, key=lambda x: len(x[1]))[0]
        shot(h, out / f"{name}-title.png")
        print(title_bar_icon(h, out / f"{name}-wicon.png"))
        f = fits(h)
        print(f)
        ok = p.poll() is None and "FIT OK" in f
    p.kill()
    p.wait(10)
    return ok


if __name__ == "__main__":
    good = run(sys.argv[1], Path(sys.argv[2]), "--launcher" in sys.argv)
    print("START", "PASS" if good else "FAIL")
    sys.exit(0 if good else 1)
