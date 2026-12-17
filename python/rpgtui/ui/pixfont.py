"""5x7 pixel font, the BOOKRPG: LOREBOUND logo, the drop cap and the parchment page (game-ui-v2 §2.1, §2.3).

Reusable by the title (stage 2), the Hall of Saves delete-confirm and the Forge summary (stage 3).
`Canvas` is a tiny cell grid: paste half-block pixel grids, write text over them, render to rich Text.
Mirror of rust/src/ui/pixfont.rs.  Self-check: `python -m rpgtui.ui.pixfont`.
"""
from __future__ import annotations

import math

from rich.color import Color
from rich.style import Style
from rich.text import Span, Text
from textual.geometry import Region
from textual.strip import Strip
from textual.widgets import Static

FONT = {   # 5x7, rows top->bottom, "1" = pixel (lpc-everywhere.md: the 3x5 font could not draw N / B / D cleanly)
    "L": "10000/10000/10000/10000/10000/10000/11111", "O": "01110/10001/10001/10001/10001/10001/01110",
    "R": "11110/10001/10001/11110/10100/10010/10001", "E": "11111/10000/10000/11110/10000/10000/11111",
    "B": "11110/10001/10001/11110/10001/10001/11110", "U": "10001/10001/10001/10001/10001/10001/01110",
    "N": "10001/11001/10101/10011/10001/10001/10001", "D": "11100/10010/10001/10001/10001/10010/11100",
    "K": "10001/10010/10100/11000/10100/10010/10001", "P": "11110/10001/10001/11110/10000/10000/10000",
    "G": "01110/10001/10000/10111/10001/10001/01111", ":": "00000/01100/01100/00000/01100/01100/00000",
    " ": "00000/00000/00000/00000/00000/00000/00000",
}
GW, GH = 5, 7             # glyph size in font px
SHADOW = (0x12, 0x0b, 0x10)
LOGO = ("BOOKRPG:", "LOREBOUND")   # two lines (one would be 107 px at 1x: wider than the HD title's ~100 px art)
CREAM, SHIMMER = (0xf3, 0xe9, 0xd2), (0xff, 0xf7, 0xe0)

PARCH, SPINE, INK = (0xef, 0xe3, 0xc2), (0xd8, 0xc9, 0xa2), (0x3a, 0x26, 0x16)
RED, RED_DK, GOLD, ORN = (0xc0, 0x39, 0x2b), (0x8e, 0x2b, 0x20), (0xc9, 0xa2, 0x27), (0x8a, 0x6a, 0x3a)
MUTED_INK = (0x8a, 0x6a, 0x3a)
CHAPTERS = [("new", "I.   Begin a New Tale"), ("load", "II.  Continue the Story"),
            ("settings", "III. The Workshop"), ("quit", "IV.  Close the Book")]
PAGE_W, BAND_H = 26, 7


def hx(h: str) -> tuple[int, int, int]:
    return int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)


def lerp(a, b, t: float):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def glyph(ch: str) -> list[str]:
    return FONT[ch].split("/")


# --- logo (drawn into a pixel grid) ---------------------------------------------
def logo_size(scale: int) -> tuple[int, int]:
    n = max(len(ln) for ln in LOGO)   # the widest line; lines 2 px x scale apart, + the 1-px drop shadow
    return n * GW * scale + max(n - 1, 0) * scale, len(LOGO) * (GH + 2) * scale - 2 * scale + 1


PLAQUE = (0x14, 0x0e, 0x1c)   # the logo's backing (lpc-everywhere.md: busy LPC places garbled the bare letters)


def draw_logo(px: list[list], x0: int, y0: int, scale: int, accent, frame: int) -> None:
    """The logo (LOGO) at (x0, y0) in the 5x7 font on a dark plaque (85% ink over the scene, 2 px margin, 1-px border in
    accent at 40%) so it reads on any place: per-letter gradient accent->cream, a 1-px drop shadow (+1, +1; scale > 1) and a
    3-px shimmer band (half-way to SHIMMER) sweeping left->right 1 px/frame (restarts every 80 frames)."""
    h, w = len(px), len(px[0])
    lw, lh = logo_size(scale)
    edge = lerp(PLAQUE, accent, .4)
    for y in range(max(0, y0 - 2), min(h, y0 + lh + 2)):
        for x in range(max(0, x0 - 3), min(w, x0 + lw + 3)):
            b = y in (y0 - 2, y0 + lh + 1) or x in (x0 - 3, x0 + lw + 2)
            px[y][x] = edge if b else (lerp(px[y][x], PLAQUE, .85) if px[y][x] else PLAQUE)
    shim = frame % 80
    lit = {}
    glyphs = [(ch, (lw - (len(ln) * (GW + 1) * scale - scale)) // 2 + i * (GW + 1) * scale, li * (GH + 2) * scale,
               lerp(accent, CREAM, i / (len(ln) - 1)))   # each line centred, its own accent->cream gradient
              for li, ln in enumerate(LOGO) for i, ch in enumerate(ln)]
    for ch, lx, ly, col in glyphs:
        for r, row in enumerate(glyph(ch)):
            for c, bit in enumerate(row):
                if bit == "1":
                    for dy in range(scale):
                        for dx in range(scale):
                            ox = lx + c * scale + dx
                            lit[(x0 + ox, y0 + ly + r * scale + dy)] = lerp(col, SHIMMER, .5) if shim <= ox < shim + 3                                 else col
    for (x, y) in lit if scale > 1 else ():   # 1-px strokes: the plaque is the contrast, a shadow only smears
        if (x + 1, y + 1) not in lit and 0 <= x + 1 < w and 0 <= y + 1 < h:
            px[y + 1][x + 1] = SHADOW
    for (x, y), c in lit.items():
        if 0 <= x < w and 0 <= y < h:
            px[y][x] = c


def drop_cap(scale: int) -> list[list]:
    """The drop cap: the 5x7 "L" at `scale` in red straight on the parchment (None = page), height padded to even.
    Its foot is the last cell row, where "OREBOUND" continues the word (the old boxed L read as "[L] OREBOUND")."""
    g = [[RED if bit == "1" else None for bit in row for _ in range(scale)] for row in glyph("L") for _ in range(scale)]
    if len(g) % 2:
        g.insert(0, [None] * len(g[0]))
    return g


# --- cell canvas --------------------------------------------------------------------
class Canvas:
    """cells[y][x] = [char, fg, bg, style] with fg/bg as rgb tuples (or None)."""

    def __init__(self, w: int, h: int, bg=None):
        self.w, self.h = w, h
        self.cells = [[[" ", None, bg, ""] for _ in range(w)] for _ in range(h)]

    def pixels(self, x0: int, y0: int, px: list[list]) -> None:
        """Paste a pixel grid (2 px per cell row, None = transparent) with its top-left at cell (x0, y0)."""
        for ry in range(0, len(px) - 1, 2):
            y = y0 + ry // 2
            if not 0 <= y < self.h:
                continue
            for rx, (t, b) in enumerate(zip(px[ry], px[ry + 1])):
                x = x0 + rx
                if not 0 <= x < self.w or (t is None and b is None):
                    continue
                c = self.cells[y][x]
                under = c[2]
                if t is None:
                    self.cells[y][x] = ["▄", b, under, ""]
                elif b is None:
                    self.cells[y][x] = ["▀", t, under, ""]
                else:
                    self.cells[y][x] = ["▀", t, b, ""]

    def under(self, x: int, y: int):
        """Background for text laid over pixels: the cell's two pixels averaged, darkened to 45%."""
        c = self.cells[y][x]
        cols = [v for v in (c[1] if c[0] in "▀▄" else None, c[2]) if v is not None]
        if not cols:
            return None
        return tuple(round(sum(v[i] for v in cols) / len(cols) * .45) for i in range(3))

    def text(self, x: int, y: int, s: str, fg, bg=None, style: str = "", shade: bool = False) -> None:
        """Write `s` at (x, y); bg None keeps the cell's bg (shade=True: darkened pixels under it)."""
        if not 0 <= y < self.h:
            return
        for i, ch in enumerate(s):
            if 0 <= x + i < self.w:
                c = self.cells[y][x + i]
                b = bg if bg is not None else (self.under(x + i, y) if shade else c[2])
                self.cells[y][x + i] = [ch, fg, b, style]

    def fill(self, x: int, y: int, w: int, h: int, bg) -> None:
        for yy in range(max(0, y), min(self.h, y + h)):
            for xx in range(max(0, x), min(self.w, x + w)):
                self.cells[yy][xx] = [" ", None, bg, ""]

    def rich(self) -> Text:
        plain, spans, pos = [], [], 0
        for y, row in enumerate(self.cells):
            start, key = pos, None
            for ch, fg, bg, st in row:
                k = (fg, bg, st)
                if k != key:
                    if key is not None and pos > start:
                        spans.append(Span(start, pos, _style(key)))
                    start, key = pos, k
                plain.append(ch)
                pos += 1
            if key is not None and pos > start:
                spans.append(Span(start, pos, _style(key)))
            if y < self.h - 1:
                plain.append("\n")
                pos += 1
        return Text("".join(plain), spans=spans, no_wrap=True, overflow="crop")


_STYLES: dict = {}


def _style(k) -> Style:
    st = _STYLES.get(k)
    if st is None:
        fg, bg, s = k
        if len(_STYLES) > 20000:   # ponytail: crude bound on the cache, an LRU if it ever matters
            _STYLES.clear()
        st = _STYLES[k] = Style(color=Color.from_rgb(*fg) if fg else None,
                                bgcolor=Color.from_rgb(*bg) if bg else None,
                                bold="bold" in s, italic="italic" in s)
    return st


class CellStatic(Static):
    """A Static for art redrawn every frame (render-performance.md). update(Text) keeps one Strip per line and
    rebuilds + repaints only the lines that changed: no layout pass and no whole-picture Text -> Content conversion
    per frame, and an unchanged frame costs nothing. Same segments as Static (rich renders both). The first frame /
    a new shape takes Static's full path, which also sizes the widget."""

    _cs_lines: list | None = None
    _cs_strips: list = []

    def update(self, content="", *, layout: bool = True) -> None:
        if not isinstance(content, Text):
            self._cs_lines = None
            return super().update(content, layout=layout)
        lines = content.split("\n", allow_blank=True)
        old = self._cs_lines
        if old is None or len(old) != len(lines) or any(a.cell_len != b.cell_len for a, b in zip(old, lines)):
            super().update(content, layout=layout)
            self._cs_lines, self._cs_strips = lines, [self._cs_strip(ln) for ln in lines]
            return
        w = self.size.width
        for y, (a, b) in enumerate(zip(old, lines)):
            if a != b:
                self._cs_strips[y] = self._cs_strip(b)
                self.refresh(Region(0, y, w, 1))
        self._cs_lines = lines

    def _cs_strip(self, line: Text) -> Strip:
        return Strip(list(line.render(self.app.console)), line.cell_len)

    def render_line(self, y: int) -> Strip:
        if self._cs_lines is not None and y < len(self._cs_strips):
            return self._cs_strips[y]
        return super().render_line(y)


# --- the parchment page (chapter menu) ---------------------------------------------
def page_layout(w: int, h: int, band: bool) -> dict:
    """Where things go on the page. Full page: content block vertically centred, drop cap scale 3
    (scale 2 when the page is < 22 rows). Band (7 rows): cap scale 2 at left, chapters to the right."""
    if band:
        cap = drop_cap(1)
        cx, cy = 2, 0
        tx = cx + len(cap[0])
        chx = 26 + max(0, (w - 2 - 26 - 23) // 2)
        rows = len(cap) // 2
        return {"cap": cap, "cx": cx, "cy": cy, "word": (tx, cy + rows - 1), "sub": (tx, cy + rows),
                "orn": (tx, cy + 1), "chx": chx, "chy": [0, 2, 4, 6]}
    cap = drop_cap(2 if h >= 22 else 1)
    rows = len(cap) // 2
    n = rows + 1 + 1 + 7 + 1 + 1            # cap, subtitle, gap, chapters, gap, ornament
    top = max(0, (h - n) // 2)
    cy = top
    chy0 = cy + rows + 2
    return {"cap": cap, "cx": 1, "cy": cy, "word": (1 + len(cap[0]), cy + rows - 1),
            "sub": (1 + len(cap[0]), cy + rows), "orn": None, "chx": 1,
            "chy": [chy0, chy0 + 2, chy0 + 4, chy0 + 6], "orn_y": max(chy0 + 7, min(chy0 + 8, h - 1))}


def page(w: int, h: int, sel: int, band: bool = False) -> Text:
    cv = Canvas(w, h, PARCH)
    for y in range(h):
        cv.cells[y][0] = [" ", None, SPINE, ""]
    L = page_layout(w, h, band)
    cv.pixels(L["cx"], L["cy"], L["cap"])
    cv.text(*L["word"], "OREBOUND", RED_DK, style="bold")
    cv.text(*L["sub"], "a text RPG", MUTED_INK, style="italic")
    for i, ((_, label), y) in enumerate(zip(CHAPTERS, L["chy"])):
        cv.text(L["chx"], y, label, RED_DK if i == sel else INK, style="bold" if i == sel else "")
    y = L["chy"][sel]
    for yy in (y, y + 1):
        cv.text(w - 2, yy, "  ", None, bg=RED)
    if band:
        cv.text(*L["orn"], "~ ❦ ~", ORN)
    else:
        cv.text(L["chx"] + (23 - 5) // 2, L["orn_y"], "~ ❦ ~", ORN)
    return cv.rich()


def chapter_at(w: int, h: int, band: bool, y: int) -> int | None:
    """Mouse row -> chapter index (its row or the blank row under it)."""
    for i, cy in enumerate(page_layout(w, h, band)["chy"]):
        if cy <= y <= cy + 1:
            return i
    return None


def demo() -> None:
    assert logo_size(2) == (106, 33) and logo_size(1) == (53, 17)
    px = [[None] * 112 for _ in range(40)]
    draw_logo(px, 2, 1, 2, (255, 0, 0), 200)
    lit = sum(p not in (None, SHADOW, PLAQUE, lerp(PLAQUE, (255, 0, 0), .4)) for row in px for p in row)
    assert lit == 4 * sum(FONT[c].count("1") for c in "".join(LOGO)) and any(SHADOW in row for row in px)
    cap = drop_cap(2)
    assert (len(cap[0]), len(cap)) == (10, 14) and cap[0][0] == RED and cap[0][2] is None and cap[13][9] == RED
    assert (len(drop_cap(1)[0]), len(drop_cap(1))) == (5, 8) and drop_cap(1)[7][4] == RED   # foot on the last row
    edge = [[(9, 9, 9)] * 120 for _ in range(20)]
    draw_logo(edge, 6, 3, 2, (255, 0, 0), 200)
    assert edge[1][3] == lerp(PLAQUE, (255, 0, 0), .4) and edge[2][4] == lerp((9, 9, 9), PLAQUE, .85)
    for (w, h, band) in ((26, 36, False), (26, 16, False), (80, 7, True), (60, 7, True)):
        t = page(w, h, 1, band)
        lines = t.plain.split("\n")
        assert len(lines) == h and all(len(ln) == w for ln in lines), (w, h, band)
        assert "II.  Continue the Story" in t.plain and "OREBOUND" in t.plain and "~ ❦ ~" in t.plain
        assert chapter_at(w, h, band, page_layout(w, h, band)["chy"][2]) == 2
        L = page_layout(w, h, band)
        assert L["word"] == (L["cx"] + len(L["cap"][0]), L["cy"] + len(L["cap"]) // 2 - 1)   # OREBOUND on the L's foot
    print("pixfont ok — logo, drop cap, page at 4 sizes")


if __name__ == "__main__":
    demo()
