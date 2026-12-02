"""Shared base for the corner loading animations (loader.py): one palette, integer trig, a seeded
LCG, a 48x24 pixel canvas, a box-mean downscale for the half-block view and a frame digest for the
Python <-> Rust parity vectors.

INTEGER MATH ONLY (no floats, no math.sin): the Rust twin rust/src/art/loaderart.rs must produce the
same pixels. Art modules: loader_dice.py, loader_book.py (book + quill), loader_tree.py.
A pixel is a palette index (int) or T (-1, transparent -> the panel background shows).
"""
from __future__ import annotations

import hashlib

W, H = 48, 24      # pixels (HD art 2). Half-block slot = shrink(k=2): 24 cols x 6 rows
FPS = 12           # ticks per second; every art frame() takes an integer tick
T = -1             # transparent

# name -> index; PAL[index] = "#rrggbb". Light from the upper left; OUT is the 1px outline.
# bagart.py appends its colours after these: keep the order (append only).
_P = [
    ("OUT", "#1a1220"),
    ("IV0", "#fffdf8"), ("IV1", "#f2e8dc"), ("IV2", "#d8c8b8"), ("IV3", "#a89080"),     # die ivory
    ("PIP", "#b01c2c"), ("PIPHI", "#e65a64"), ("PIPLO", "#6e101e"),                      # pips / numerals
    ("GLOW0", "#ffdc78"), ("GLOW1", "#ff8a3c"),                                          # crit glow
    ("G0", "#9a9aa6"), ("G1", "#6a6a78"), ("G2", "#45454f"),                             # fumble greys / smoke
    ("PA0", "#fbf0d0"), ("PA1", "#efd9a8"), ("PA2", "#d2b27a"), ("PA3", "#9c7a48"),     # parchment
    ("LE0", "#a0522d"), ("LE1", "#7a3a1e"), ("LE2", "#4e2412"),                          # leather
    ("AU0", "#ffe8a0"), ("AU1", "#d4a83c"), ("AU2", "#8a6420"),                          # gold trim
    ("INK", "#1c2440"),
    ("FE0", "#ffffff"), ("FE1", "#d8dcec"), ("FE2", "#9aa2c0"),                          # feather / sparkle
    ("BK0", "#8a5a34"), ("BK1", "#5e3a20"), ("BK2", "#3a2414"),                          # bark / seed
    ("LF0", "#9be06a"), ("LF1", "#5cb840"), ("LF2", "#2e7a2c"), ("LF3", "#1a4a22"),     # leaves
    ("WI0", "#e8c060"), ("WI1", "#c07a30"), ("WI2", "#7a4a24"),                          # withered
    ("SO0", "#6a4a34"), ("SO1", "#3e2a1e"),                                              # soil
    ("WN0", "#e8f4ff"), ("WN1", "#a8c4dc"),                                              # wind streaks
]
PAL = [c for _, c in _P]
P = {n: i for i, (n, _) in enumerate(_P)}

# ---- LPC-style corner loaders (lpc-ui.md §4, 2026-11-24). Two native sizes, never a shrink of each other:
# HD 96x48 (Sixel, shown 1:1 on the slot's device px) and SB 24x12 (half-block slot, 24 cols x 6 rows).
# Their own palette so bagart's indices (appended after PAL) never move. Append only; same order in Rust.
HW, HH = 96, 48
SW, SH = 24, 12
_L = [
    ("OUT", "#22140e"), ("SH", "#3b2418"),                                                 # outline, deep shadow
    ("IV0", "#fff8e8"), ("IV1", "#f0dcc0"), ("IV2", "#d4b894"), ("IV3", "#a8835e"), ("IV4", "#6e5038"),   # ivory / bone
    ("RD0", "#f06a5a"), ("RD1", "#c8323c"), ("RD2", "#8a1c2c"), ("RD3", "#521020"),        # red: pips, numerals, fumble
    ("AU0", "#fff0b0"), ("AU1", "#f2c75c"), ("AU2", "#c88c2c"), ("AU3", "#8a5418"),        # gold / brass
    ("PA0", "#fff4d8"), ("PA1", "#f2deb0"), ("PA2", "#d9b77e"), ("PA3", "#a98252"),        # parchment
    ("LE0", "#c06a3c"), ("LE1", "#8e4628"), ("LE2", "#5e2c1a"), ("LE3", "#3a1a10"),        # leather
    ("INK", "#1e1a2e"), ("INK1", "#3c3458"),                                               # ink
    ("FE0", "#ffffff"), ("FE1", "#dfe4f0"), ("FE2", "#a6aec8"), ("FE3", "#6c7294"),        # feather / sparkle
    ("BK0", "#b07848"), ("BK1", "#84542e"), ("BK2", "#5a361c"),                            # wood / bark / seed
    ("LF0", "#b8e86a"), ("LF1", "#74c044"), ("LF2", "#3a8a34"), ("LF3", "#1e5428"),        # leaves
    ("WI0", "#f0c868"), ("WI1", "#cc8838"), ("WI2", "#8a5228"),                            # withered leaves
    ("SO0", "#7a5236"), ("SO1", "#4e3220"), ("SO2", "#2e1c12"),                            # soil
    ("WN0", "#f4faff"), ("WN1", "#b4d0e8"), ("WN2", "#7896b8"),                            # wind / sky
    ("G0", "#c4bcb4"), ("G1", "#8e8680"), ("G2", "#5c5654"), ("G3", "#36322f"),            # greys / smoke
    ("GR0", "#c8f5a0"), ("GR1", "#6ed47a"), ("GR2", "#2e8a50"),                            # success green
    ("AM0", "#ffd27a"), ("AM1", "#f09a3a"),                                                # partial amber
    ("GL0", "#fff6c8"), ("GL1", "#ffc850"),                                                # crit glow
    ("BL0", "#9ad8ff"), ("BL1", "#4a90d8"), ("BL2", "#2a4e94"),                            # magic blue
]
LPAL = [c for _, c in _L]
LP = {n: i for i, (n, _) in enumerate(_L)}

# round(256 * sin(2*pi*i/64)); cos(i) = SIN64[(i + 16) % 64]
SIN64 = [0, 25, 50, 74, 98, 121, 142, 162, 181, 198, 213, 226, 237, 245, 251, 255, 256, 255, 251, 245, 237, 226,
         213, 198, 181, 162, 142, 121, 98, 74, 50, 25, 0, -25, -50, -74, -98, -121, -142, -162, -181, -198, -213,
         -226, -237, -245, -251, -255, -256, -255, -251, -245, -237, -226, -213, -198, -181, -162, -142, -121, -98,
         -74, -50, -25]


def isin(i: int) -> int:
    return SIN64[i % 64]


def icos(i: int) -> int:
    return SIN64[(i + 16) % 64]


def div(a: int, b: int) -> int:
    """Floor division (b > 0), spelled out so the Rust twin (div_euclid) matches on negatives."""
    return a // b


class Lcg:
    """Seeded generator; next() -> 0..2^31-1. Same sequence in Rust."""

    def __init__(self, seed: int):
        self.x = seed & 0x7FFFFFFF

    def next(self) -> int:
        self.x = (self.x * 1103515245 + 12345) & 0x7FFFFFFF
        return self.x

    def below(self, n: int) -> int:
        return (self.next() >> 8) % n


class Canvas:
    """W x H pixels; px[y][x] = palette index or T. Drawing clips at the edges."""

    def __init__(self, w: int = W, h: int = H):
        self.w, self.h = w, h
        self.px = [[T] * w for _ in range(h)]

    def set(self, x: int, y: int, c: int) -> None:
        if 0 <= x < self.w and 0 <= y < self.h:
            self.px[y][x] = c

    def get(self, x: int, y: int) -> int:
        return self.px[y][x] if 0 <= x < self.w and 0 <= y < self.h else T

    def rect(self, x: int, y: int, w: int, h: int, c: int) -> None:
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                self.set(xx, yy, c)

    def line(self, x0: int, y0: int, x1: int, y1: int, c: int) -> None:
        """Bresenham, both ends inclusive."""
        dx, dy = abs(x1 - x0), -abs(y1 - y0)
        sx, sy = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
        err = dx + dy
        while True:
            self.set(x0, y0, c)
            if x0 == x1 and y0 == y1:
                return
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def stamp(self, x: int, y: int, rows: list[str], key: dict[str, int]) -> None:
        """Hand-pixeled sprite: one char per pixel, '.' = transparent, others via key (char -> index)."""
        for dy, row in enumerate(rows):
            for dx, ch in enumerate(row):
                if ch != ".":
                    self.set(x + dx, y + dy, key[ch])

    def ball(self, cx: int, cy: int, r: int, ramp: list[int]) -> None:
        """A lit disc of radius r, shaded by distance from a highlight up-left of the centre. ramp runs
        light -> dark; its last entry is left for the outline (ring())."""
        n = len(ramp) - 1
        for y in range(cy - r, cy + r + 1):
            for x in range(cx - r, cx + r + 1):
                dx, dy = x - cx, y - cy
                if dx * dx + dy * dy <= r * r + r:
                    hx, hy = dx + div(r, 2), dy + div(r, 2)
                    k = div((hx * hx + hy * hy) * n, 4 * r * r + 1)
                    self.set(x, y, ramp[k if k < n - 1 else n - 1])

    def over(self, src: "Canvas") -> None:
        """Paste every opaque pixel of src."""
        for y in range(self.h):
            for x in range(self.w):
                if src.px[y][x] != T:
                    self.px[y][x] = src.px[y][x]

    def digest(self) -> str:
        """Parity hash: sha256 of rows of comma-joined indices joined by '/', first 16 hex chars."""
        s = "/".join(",".join(str(v) for v in row) for row in self.px)
        return hashlib.sha256(s.encode()).hexdigest()[:16]


def ring(src: Canvas, dst: Canvas, col: int) -> None:
    """Outline: paint col on every transparent dst pixel 4-adjacent to an opaque src pixel."""
    hit = []
    for y in range(src.h):
        for x in range(src.w):
            if dst.get(x, y) == T and src.get(x, y) == T and (
                    src.get(x - 1, y) != T or src.get(x + 1, y) != T
                    or src.get(x, y - 1) != T or src.get(x, y + 1) != T):
                hit.append((x, y))
    for x, y in hit:
        dst.set(x, y, col)


def shrink(c: Canvas, k: int, pal: list[str], bg: tuple[int, int, int]) -> list[list]:
    """Downscale for the half-block view by PICKING (docs/ART-STANDARD.md §4, never averaged; was a box mean until
    2026-12-01): (w // k) x (h // k) cells of (r, g, b), each the first opaque px of its k x k block (row-major),
    or None when the whole block is transparent. k = 1 is the plain palette lookup. bg is unused (kept for callers).
    rust loaderart::shrink matches."""
    def px(i):
        h = pal[i]
        return int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)
    return [[next((px(c.px[y][x]) for y in range(by * k, by * k + k) for x in range(bx * k, bx * k + k)
                   if c.px[y][x] != T), None) for bx in range(c.w // k)] for by in range(c.h // k)]


def demo_canvas() -> Canvas:
    """The base self-check picture (rust loaderart tests draw the same)."""
    c = Canvas()
    c.line(0, 0, 23, 11, P["INK"])
    c.stamp(2, 2, ["ab", ".a"], {"a": P["OUT"], "b": P["FE0"]})
    b, d = Canvas(), Canvas()
    b.ball(36, 12, 6, [P["LF0"], P["LF1"], P["LF2"], P["LF3"], P["LF3"]])
    ring(b, d, P["LF3"])
    c.over(b)
    c.over(d)
    return c


if __name__ == "__main__":
    c = demo_canvas()
    r = Lcg(7)
    assert [r.next() for _ in range(3)] == [1282168116, 642666333, 712265938], "lcg (rust twin pins the same)"
    s = shrink(c, 2, PAL, (0, 0, 0))
    assert (len(s), len(s[0])) == (H // 2, W // 2) and s[0][20] is None and s[11][23] is None
    assert shrink(c, 1, PAL, (0, 0, 0))[11][23] == (0x1c, 0x24, 0x40)
    assert isin(16) == 256 and icos(0) == 256 and isin(48) == -256 and div(-7, 2) == -4
    assert c.get(23, 11) == P["INK"] and c.get(3, 2) == P["FE0"] and c.get(2, 3) == T
    assert c.get(29, 12) == P["LF3"] and c.get(33, 9) == P["LF0"], (c.get(29, 12), c.get(33, 9))
    assert len(LPAL) == len(LP) == 59 and LP["OUT"] == 0 and LP["BL2"] == 58
    assert "|".join(LPAL)[:15] == "#22140e|#3b2418", "rust loaderart::LPAL pins the same order"
    print(c.digest(), s[0][0], s[6][17])
    print("loaderart ok")
