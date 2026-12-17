"""Terminal cells -> pixels: the TUI's screens (hosted by tuihost) drawn in a wx panel, same pixels in both twins.
A cell is CW x CH px. Box lines, block / quadrant / shade characters are drawn by code (crisp, joined, pixel art);
every other character is drawn by wx (glyph: Consolas, pixel height FONT_PX, centred in its 1 or 2 cells); a char
Consolas lacks comes from the first FALLBACK font that has it (face), made smaller when wider than its cells.
A cell = (char, fg, bg, bold, dim, width) with fg / bg (r,g,b); a wide char's next cell is None.
Twin: gui/rust/src/cells.rs (+ lb_glyph in skin.cpp: the same wx calls)."""
import sys

import wx

CW, CH, FONT_PX = 8, 16, 15
CX, CY = 3, 7                 # the light line's column / row in a cell
BOX = {}                       # char -> (n, e, s, w) weights: 1 light, 2 heavy, 3 double
_ARMS = "0101 1010 0110 0011 1100 1001 1110 1011 0111 1101 1111".split()
for chars, wt in (("─│┌┐└┘├┤┬┴┼", 1), ("━┃┏┓┗┛┣┫┳┻╋", 2), ("═║╔╗╚╝╠╣╦╩╬", 3)):
    for c, a in zip(chars, _ARMS):
        BOX[c] = tuple(wt * int(d) for d in a)
for c, a in zip("╭╮╰╯╴╵╶╷", "0110 0011 1100 1001 0001 1000 0100 0010".split()):
    BOX[c] = tuple(int(d) for d in a)
QUAD = {"▘": "1000", "▝": "0100", "▖": "0010", "▗": "0001", "▚": "1001", "▞": "0110", "▛": "1110", "▜": "1101",
        "▙": "1011", "▟": "0111", "▀": "1100", "▄": "0011", "▌": "1010", "▐": "0101", "█": "1111"}
LOWER = "▁▂▃▄▅▆▇"      # bottom k/8
LEFT = "▏▎▍▌▋▊▉"       # left k/8


def _mask(ch: str):
    """Per-pixel predicate for a code-drawn char, else None."""
    if ch in QUAD:
        q = QUAD[ch]
        return lambda x, y: q[(2 if y >= CH // 2 else 0) + (1 if x >= CW // 2 else 0)] == "1"
    if ch in LOWER:
        k = LOWER.index(ch) + 1
        return lambda x, y: y >= CH - k * CH // 8
    if ch in LEFT:
        k = LEFT.index(ch) + 1
        return lambda x, y: x < k * CW // 8
    if ch == "▔":
        return lambda x, y: y < CH // 8
    if ch == "▕":
        return lambda x, y: x >= CW - CW // 8
    if ch == "░":
        return lambda x, y: x % 2 == 0 and y % 2 == 0
    if ch == "▒":
        return lambda x, y: (x + y) % 2 == 0
    if ch == "▓":
        return lambda x, y: not (x % 2 == 1 and y % 2 == 1)
    if ch in BOX:
        n, e, s, w = BOX[ch]

        def on(x, y, n=n, e=e, s=s, w=w):
            for wt, horiz, lo, hi in ((w, True, 0, CX), (e, True, CX, CW - 1), (n, False, 0, CY), (s, False, CY, CH - 1)):
                if not wt:
                    continue
                a, b = (x, y) if horiz else (y, x)     # a = along the arm, b = across it
                c = CY if horiz else CX
                if wt == 3:
                    hit = b in (c - 2, c + 2) and lo - 2 <= a <= hi + 2
                else:
                    hit = c <= b < c + wt and lo <= a <= hi + (wt - 1)
                if hit:
                    return True
            return False
        return on
    return None


FONT = "Consolas"
# A wx MemoryDC draws with GDI: no font fallback (only the few fonts the registry links in), so a char Consolas lacks
# drew as an empty box ("tofu"). That is 47 of the 89 non-ASCII chars in the TUI's strings (hud's "◈ in hand",
# ◆ ★ ✓ ✗ ⚠ ⏎ ▰ ♔ ⚀ ...); all are in Segoe UI Symbol (U+FFFD: Segoe UI), the emoji past U+FFFF (🎲 📌) in Segoe UI Emoji.
FALLBACK = ("Segoe UI Symbol", "Segoe UI Emoji", "Segoe UI")
_font = {}


def font(bold: bool, face: str = FONT, px: int = FONT_PX) -> wx.Font:
    k = (bold, face, px)
    if k not in _font:
        _font[k] = wx.Font(wx.FontInfo(wx.Size(0, px)).Family(wx.FONTFAMILY_TELETYPE).FaceName(face).Bold(bold))
    return _font[k]


def _has(face: str, ch: str) -> bool:
    """Win32: does this font (as wx selects it) have a glyph for ch? GetGlyphIndicesW, GGI_MARK_NONEXISTING_GLYPHS."""
    import ctypes
    dc = wx.MemoryDC(wx.Bitmap(1, 1, 24))
    dc.SetFont(font(False, face))
    out = (ctypes.c_ushort * 1)()
    n = ctypes.windll.gdi32.GetGlyphIndicesW(ctypes.c_void_p(dc.GetHandle()), ch, 1, out, 1)   # the HDC
    dc.SelectObject(wx.NullBitmap)
    return n == 1 and out[0] != 0xFFFF


_faces: dict = {}


def face(ch: str) -> str:
    """The font that draws ch: FONT when it has the glyph, else the first FALLBACK that has it (a char past U+FFFF,
    which GetGlyphIndicesW cannot test and Consolas never has: Segoe UI Emoji), else FONT as before. Not Win32: FONT
    (the platform's text stack falls back by itself)."""
    f = _faces.get(ch)
    if f is None:
        f = FONT
        if sys.platform == "win32" and not ch.isascii() and ch.isprintable():
            f = "Segoe UI Emoji" if ord(ch) > 0xFFFF else next((x for x in (FONT, *FALLBACK) if _has(x, ch)), FONT)
        _faces[ch] = f
    return f


_glyphs: dict = {}


def glyph(ch: str, fg: tuple, bg: tuple, bold: bool, n: int) -> list[bytes]:
    """CH rows of RGB bytes, n cells wide."""
    k = (ch, fg, bg, bold, n)
    g = _glyphs.get(k)
    if g is not None:
        return g
    if len(_glyphs) > 20000:
        _glyphs.clear()
    w = n * CW
    m = None if ch == " " else _mask(ch)
    if ch == " " or m is not None:
        f, b = bytes(fg), bytes(bg)
        g = [b"".join(f if m and m(x, y) else b for x in range(w)) for y in range(CH)]
    else:
        bmp = wx.Bitmap(w, CH, 24)
        dc = wx.MemoryDC(bmp)
        dc.SetBackground(wx.Brush(wx.Colour(*bg)))
        dc.Clear()
        f = face(ch)
        dc.SetFont(font(bold, f))
        dc.SetTextForeground(wx.Colour(*fg))
        dc.SetBackgroundMode(wx.TRANSPARENT)
        tw, th = dc.GetTextExtent(ch)
        if f != FONT and tw > w:   # a fallback glyph wider than its cells: smaller, never cut (as a terminal fits it)
            dc.SetFont(font(bold, f, max(8, FONT_PX * w // tw)))
            tw, th = dc.GetTextExtent(ch)
        dc.DrawText(ch, (w - tw) // 2, (CH - th) // 2)
        dc.SelectObject(wx.NullBitmap)
        d = bytes(bmp.ConvertToImage().GetData())
        g = [d[y * w * 3:(y + 1) * w * 3] for y in range(CH)]
    _glyphs[k] = g
    return g


def style(c: tuple) -> tuple:
    """(char, fg, bg, bold, dim, width) -> glyph key: dim = fg half way to bg."""
    ch, fg, bg, bold, dim, n = c
    if dim:
        fg = tuple((a + b) // 2 for a, b in zip(fg, bg))
    return ch, fg, bg, bold, n


_rows: dict = {}


def render(cells: list[list]) -> tuple[bytes, int, int]:
    """Rows of cells -> (RGB bytes, w px, h px)."""
    cols = len(cells[0]) if cells else 0
    out = []
    for row in cells:
        key = tuple(row)
        px = _rows.get(key)
        if px is None:
            if len(_rows) > 4000:
                _rows.clear()
            gs = []
            for c in row:
                if c is None:
                    continue
                ch, fg, bg, bold, n = style(c)
                gs.append(glyph(ch, fg, bg, bold, n))
            px = _rows[key] = b"".join(b"".join(g[y] for g in gs) for y in range(CH))
        out.append(px)
    return b"".join(out), cols * CW, len(cells) * CH


if __name__ == "__main__":   # from gui/python: python -m lorebound_gui.cells (Windows: the font fallback, no tofu)
    _app = wx.App(False)
    assert face("a") == face("é") == FONT and face("◈") == "Segoe UI Symbol" and face("📌") == "Segoe UI Emoji", _faces
    ink = lambda g: sum(sum(r) for r in g)  # noqa: E731
    new = glyph("◈", (255, 255, 255), (0, 0, 0), False, 1)
    _faces["◈"] = FONT   # as before the fix: Consolas draws its empty box
    _glyphs.clear()
    assert glyph("◈", (255, 255, 255), (0, 0, 0), False, 1) != new and ink(new), "◈ is still Consolas's box"
    print("cells ok")
