"""Corner loader art: the flipping book (GM reading rules / the save) and the quill writing on a
scroll (GM writing). Spec: docs/features/corner-loader.md, "HD redraw contract (2026-11-24)".
LPC style, two native sizes drawn separately: HD 96x48 (Sixel) and SB 24x12 (half-block); LPAL only.

INTEGER MATH ONLY -- rust/src/ui/loader_book.rs ports this line for line and must match the pixels.
"""
from __future__ import annotations

import json
import os
import sys

from ..art.loaderart import HH, HW, LP, SH, SW, Canvas, Lcg, T, div, icos, isin

BOOK_LOOP = 36

# ---------------------------------------------------------------- book
# Geometry per size: left page column d (px from the spine) sits at x = S - d, right page at S + 1 + d.
# TOP[d] = the page's top outline row, BOT[d] = the first row under the page face (the page-stack edge).
_BG = {
    True: dict(w=HW, h=HH, S=47, ND=40,
               TOP=[12, 10, 9, 8, 8] + [7] * 30 + [8, 8, 9, 10, 11],
               BOT=[39, 38, 37, 37] + [36] * 36,
               th0=3, thn=3, cov=(13, 43, 5),          # cover top row, bottom outline row, side margin
               gut=(1, 4, 8),                          # gutter shade bands: PA3 <= a, PA2 <= b, PA1 <= c
               toff=5, tsp=3, lines=7, min_=5, mout=4, cap=5,
               rib=(3, 15, 47), fore=5),               # ribbon width, first row, tail end row; lift 5/32
    False: dict(w=SW, h=SH, S=11, ND=10,
                TOP=[3, 2, 1, 1, 1, 1, 1, 1, 1, 2],
                BOT=[8, 8, 7, 7, 7, 7, 7, 7, 7, 7],
                th0=1, thn=2, cov=(4, 10, 1),
                gut=(0, 1, 1),
                toff=2, tsp=2, lines=2, min_=2, mout=1, cap=2,
                rib=(2, 8, 11), fore=4),
}


def _px(g: dict, side: int, d: int) -> int:
    return g["S"] - d if side == 0 else g["S"] + 1 + d


def _words(g: dict, seed: int) -> list[list[int]]:
    """Per page line (left 0..lines-1, right after): per reading column 1 ink / 0 gap. Each page's last
    line ends short (a paragraph end); the first left lines leave room for the drop capital."""
    r = Lcg(seed * 7919 + 17)
    tw = g["ND"] - g["min_"] - g["mout"]
    big = 1 if g["w"] == HW else 0
    out = []
    for i in range(2 * g["lines"]):
        last = i % g["lines"] == g["lines"] - 1
        n = tw - r.below(3) if not last else div(tw, 3) + r.below(div(tw, 3))
        row, w, lim = [], 0, 2 + big * 2 + r.below(3 + big * 3)
        for k in range(tw):
            if k >= n or (i < 2 and k < g["cap"] + 1):
                row.append(0)
            elif w >= lim and k < n - 3:
                row.append(0)
                if big:
                    row.append(0)                              # HD: two-column word gaps
                w, lim = -1, 2 + big * 2 + r.below(3 + big * 3)
            else:
                row.append(1)
            w += 1
        out.append(row[:tw])
    return out


def _ink(g: dict, words: list[list[int]], side: int, yr: int, d: int) -> int:
    """Text pixel on page side at yr rows below the page's top outline, column d: an LPAL index or T."""
    if side == 0:
        k = g["ND"] - 1 - g["mout"] - d                           # reading column, left to right
    else:
        k = d - g["min_"]
    tw = g["ND"] - g["min_"] - g["mout"]
    if k < 0 or k >= tw:
        return T
    cap, toff, tsp = g["cap"], g["toff"], g["tsp"]
    if side == 0 and k < cap and toff - 1 <= yr < toff - 1 + cap:  # illuminated drop capital
        if g["w"] != HW:
            return LP["RD1"] if k == 0 and yr == toff - 1 else LP["RD2"]
        e, f = k, yr - toff + 1
        if e in (0, cap - 1) or f in (0, cap - 1):
            return LP["AU1"] if e == 0 or f == 0 else LP["AU3"]   # gilt frame, lit upper-left
        return LP["RD0"] if e + f <= 3 else LP["RD1"] if e + f <= 4 else LP["RD2"]
    yy = yr - toff
    if yy < 0 or yy % tsp != 0 or div(yy, tsp) >= g["lines"]:
        return T
    j = div(yy, tsp)
    if not words[side * g["lines"] + j][k]:
        return T
    if side == 1 and j == 0 and g["w"] == HW:
        return LP["RD2"]                                          # a rubric heading
    return LP["INK1"]


def _face(g: dict, side: int, d: int) -> int:
    a, b, c = g["gut"]
    if d <= a:
        return LP["PA3"]
    if d <= b:
        return LP["PA2"]
    if d <= c or side == 1 or d == g["ND"] - 1:
        return LP["PA1"]
    return LP["PA0"]


def _cover(c: Canvas, g: dict) -> None:
    """The leather boards behind the pages: lit from the upper left, a dark front band, gilt corner caps."""
    top, bot, m = g["cov"]
    x0, x1 = _px(g, 0, g["ND"] - 1) - m, _px(g, 1, g["ND"] - 1) + m
    hd = g["w"] == HW
    for y in range(top, bot + 1):
        for x in range(x0, x1 + 1):
            edge = x in (x0, x1) or y in (top, bot)
            corner = (x in (x0, x1)) and (y in (top, bot))
            if corner:
                continue
            if edge:
                c.set(x, y, LP["OUT"])
            elif y >= bot - (2 if hd else 1):
                c.set(x, y, LP["LE3"] if y == bot - 1 else LP["LE2"])   # the boards' front edge
            elif x <= g["S"]:
                c.set(x, y, LP["LE0"] if (x == x0 + 1 or y == top + 1) else LP["LE1"])
            else:
                c.set(x, y, LP["LE1"] if y == top + 1 else LP["LE2"])
    if hd:
        for dx in range(-3, 5):                                   # the rounded spine bulges under the book
            c.set(g["S"] + dx, bot, LP["LE3"] if -2 <= dx <= 3 else LP["OUT"])
            c.set(g["S"] + dx, bot + 1, LP["OUT"] if -2 <= dx <= 3 else T)
        # gilt corner caps: lit legs AU0, body AU1, shade AU2, rim AU3
        caps = (
            (x0 + 1, top + 1, ["aaaad", "abbd.", "abd..", "ad...", "d...."]),
            (x1 - 5, top + 1, ["daaaa", ".dbbc", "..dbc", "...dc", "....d"]),
            (x0 + 1, bot - 5, ["d....", "ad...", "abd..", "abbd.", "acccd"]),
            (x1 - 5, bot - 5, ["....d", "...dc", "..dbc", ".dbbc", "dcccc"]),
        )
        key = {"a": LP["AU0"], "b": LP["AU1"], "c": LP["AU2"], "d": LP["AU3"]}
        for cx, cy, rows in caps:
            c.stamp(cx, cy, rows, key)
    else:
        c.stamp(x0 + 1, bot - 2, ["a.", "bb"], {"a": LP["AU1"], "b": LP["AU2"]})
        c.stamp(x1 - 2, bot - 2, [".a", "bb"], {"a": LP["AU2"], "b": LP["AU3"]})


def _ribbon(c: Canvas, g: dict, tick: int) -> None:
    """A silk bookmark lying in the gutter and hanging out under the book, the tail swaying, forked end."""
    rw, r0, r1 = g["rib"]
    hd = g["w"] == HW
    bot = g["cov"][1]
    sway = div(isin(div(tick * 64, BOOK_LOOP)) * 3, 256) if hd else 0     # -2..2 px, loops with the book
    ramp = [LP["RD0"], LP["RD1"], LP["RD2"]] if hd else [LP["RD1"], LP["RD2"]]
    for y in range(r0, r1 + 1):
        off = 0
        if y > bot and hd:
            off = div(sway * (y - bot), r1 - bot)                     # the tail bends more toward its end
        x = g["S"] - div(rw - 1, 2) + off
        fork = hd and y >= r1 - 1
        for i in range(rw):
            if fork and i == 1:
                continue
            c.set(x + i, y, ramp[i])
        if y > bot:
            if c.get(x - 1, y) == T:
                c.set(x - 1, y, LP["OUT"])
            if c.get(x + rw, y) == T:
                c.set(x + rw, y, LP["OUT"])
            if fork:
                c.set(x + 1, y, LP["OUT"] if y == r1 - 1 else T)


# per flip tick: (theta, curl) in 64ths of a turn; theta 0 = flat right, 32 = flat left.
# curl bends the free edge ahead (+) or behind (-) the spine end -> the page reads as curved paper.
_FLIP = [
    (0, 3), (0, 5), (0, 6),            # anticipation: the outer corner peels up
    (2, 7), (5, 8), (9, 8), (13, 6), (16, 3), (19, -2), (22, -6), (25, -8), (28, -8), (30, -7),
    (32, -5), (32, -3),                # lands spine first, the free edge floats down
]
_FLIP_AT = 12


def _shade(phi: int) -> int:
    """Turning page brightness by angle: the front tilts toward the upper-left light, the back away."""
    if phi <= 5:
        return LP["PA1"]
    if phi <= 13:
        return LP["PA0"]
    if phi <= 17:
        return LP["PA1"]
    if phi <= 26:
        return LP["PA2"]
    if phi <= 29:
        return LP["PA1"]
    return LP["PA0"]


def book(tick: int, seed: int = 0, hd: bool = True) -> Canvas:
    t = tick % BOOK_LOOP
    g = _BG[hd]
    w, h, nd = g["w"], g["h"], g["ND"]
    c = Canvas(w, h)
    thick = g["th0"] + Lcg(seed * 31 + 3).below(g["thn"])       # page count -> stack thickness
    words = _words(g, seed)
    _cover(c, g)
    for side in range(2):
        for d in range(nd):
            x, top, bot = _px(g, side, d), g["TOP"][d], g["BOT"][d]
            c.set(x, top, LP["OUT"])
            for y in range(top + 1, bot):
                v = _ink(g, words, side, y - top, d)
                c.set(x, y, v if v != T else _face(g, side, d))
            for y in range(bot, bot + thick):                     # page edges: thin light/dark leaves
                c.set(x, y, LP["PA3"] if (y - bot) % 2 == 1 or d == nd - 1 else LP["PA2"])
            c.set(x, bot + thick, LP["OUT"])
        xo = _px(g, side, nd)                                     # outer page edge outline
        for y in range(g["TOP"][nd - 1], g["BOT"][nd - 1] + thick + 1):
            c.set(xo, y, LP["OUT"])
    _ribbon(c, g, t)
    if hd and t in (2, 3, 4):                                     # a glint runs over the top-left gilt cap
        x0 = _px(g, 0, nd - 1) - g["cov"][2]
        k = t - 2
        c.set(x0 + 1 + k, g["cov"][0] + 1, LP["GL0"])
        c.set(x0 + 2 + k, g["cov"][0] + 1, LP["GL0"])
    k = t - _FLIP_AT
    if k < 0 or k >= len(_FLIP):
        return c
    theta, curl = _FLIP[k]
    # walk the page from the spine in half-pixel steps (offset, lift in 1/256 px), filling columns
    mask = [[T] * w for _ in range(h)]
    x_fp, y_fp = 0, 0
    n = 2 * nd
    for i in range(n):
        d = div(i, 2)
        phi = theta + div(curl * i, n - 1)
        if phi < 0:
            phi = 0
        if phi > 32:
            phi = 32
        s = x_fp + div(icos(phi), 4)                              # sample midpoint
        sx = g["S"] + 1 + div(s, 256)                             # floor: s < 0 lands on the left page
        x_fp += div(icos(phi), 2)
        y_fp += div(isin(phi) * g["fore"], 64)                    # height foreshortened: seen from above
        lift = div(y_fp + 128, 256)
        top = g["TOP"][d] - lift
        col = _shade(phi)
        if i >= n - 2 and col != LP["PA0"]:
            col = col - 1                                         # free edge catches the light
        flat = icos(phi) >= 180 or icos(phi) <= -180
        for y in range(top + 1, g["BOT"][d] - lift):
            if 0 <= sx < w and 0 <= y < h:
                v = T
                if flat:                                          # text rides on the page while it is flat
                    v = _ink(g, words, 1, y - top, d) if icos(phi) > 0 else _ink(g, words, 0, y - top, d)
                mask[y][sx] = v if v != T else col
    # drop shadow to the lower right (light from the upper left), outline, then the page itself
    sh = 2 if hd else 1
    paper = (LP["PA0"], LP["PA1"], LP["PA2"])
    for y in range(h):
        for x in range(w):
            if y >= 1 and x >= sh and mask[y][x] == T and mask[y - 1][x - sh] != T:
                v = c.get(x, y)
                if v in paper:
                    c.set(x, y, v + 1)
                elif v == LP["INK1"]:
                    c.set(x, y, LP["INK"])
    for y in range(h):
        for x in range(w):
            if mask[y][x] == T:
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    if 0 <= x + dx < w and 0 <= y + dy < h and mask[y + dy][x + dx] != T:
                        if c.get(x, y) not in (LP["RD0"], LP["RD1"], LP["RD2"]):
                            c.set(x, y, LP["OUT"])
                        break
    for y in range(h):
        for x in range(w):
            if mask[y][x] != T:
                c.set(x, y, mask[y][x])
    return c


# ---------------------------------------------------------------- quill
# A horizontal scroll: parchment rolls (with wooden knobs) at both ends, the sheet between. The quill writes
# _NL lines, a drop of ink falls at the end, then the sheet rolls left into the left roll and fresh parchment
# comes off the right one; the quill swoops back to the first line. Same ticks at both sizes.
_SLOT = 24                        # ticks per line: writing, then the quill rests
_HOP = 4
_NL = 2
_ROLL_AT = _NL * (_SLOT + _HOP)                   # 56
_ROLL_N = 12                                      # roll ticks
QUILL_LOOP = _ROLL_AT + _ROLL_N + 4               # + the swoop back = 72

_QG = {
    True: dict(w=HW, h=HH, rl=(3, 12), rr=(64, 73), r0=16, r1=43, s0=18, s1=41, rows=(27, 36), x0=17, cpt=4,
               park=(58, 26), swoop=((50, 40, 28, 19), (24, 21, 24, 27)), drop=1,
               roll=(0, 1, 3, 6, 11, 17, 24, 31, 38, 44, 48, 50), seam=5),
    False: dict(w=SW, h=SH, rl=(0, 3), rr=(16, 19), r0=3, r1=10, s0=3, s1=10, rows=(6, 8), x0=5, cpt=1,
                park=(14, 6), swoop=((13, 10, 7, 5), (5, 5, 5, 6)), drop=0,
                roll=(0, 0, 1, 2, 3, 5, 7, 9, 10, 11, 12, 12), seam=4),
}

_QKEY = {"o": LP["OUT"], "0": LP["FE0"], "1": LP["FE1"], "2": LP["FE2"], "3": LP["FE3"], "s": LP["IV1"],
         "S": LP["IV2"], "n": LP["INK"], "i": LP["INK1"]}
_QUILL_HD = [  # nib at (1, 21): a swan quill lit from the upper left, barbs sweeping to the tip
    "......................oooooo....oo...",
    "...................ooo000000oooo0so..",
    ".................oo00000000000000sso.",
    "...............oo000000011000ssss3o..",
    "..............o000001111011sss233o...",
    ".............o0000111112sss223333o...",
    "............o000111121sss2223333o....",
    "...........o00011211sss22233333o.....",
    "..........o00111211sss222333oo.......",
    "..........o0111211sss22333oo.........",
    ".........o0011121sss233333o..........",
    ".........o011211sss23333oo...........",
    "........o00121sss233ooo..............",
    "........o0111sss2333o................",
    ".......o0o1sss2333oo.................",
    ".......oo.sss233oo...................",
    ".........oSSoooo.....................",
    ".......ooSSo.........................",
    ".....ooSSoo..........................",
    "...ooSSoo............................",
    ".oiSSoo..............................",
    "ono.o................................",
]
_QUILL_SB = [  # nib at (0, 5)
    "....ooo.",
    "..oo001o",
    ".o0012o.",
    ".o12oo..",
    ".soo....",
    "no......",
]
_QNIB = {True: (1, 21), False: (0, 5)}


def _letters(g: dict, seed: int, line: int, n_t: int) -> list[int]:
    """Handwriting for one line: per column a bitmask of ink rows, bit r + 5 for row r of the baseline
    (rows -5..2). HD letters are 3 columns + a 1-column joint, words split by 3-column gaps; SB writes
    1-column letters in 2..4-letter words."""
    r = Lcg(seed * 131 + line * 17 + 5)
    n = div(n_t * g["cpt"], 2)
    out: list[int] = []
    if g["w"] != HW:
        w, lim = 0, 2 + r.below(3)
        while len(out) < n:
            if w >= lim and len(out) < n - 2:
                out.append(0)
                w, lim = 0, 2 + r.below(3)
            else:
                out.append(1 << 5 | (1 << 4 if r.below(4) == 0 else 0))   # baseline, sometimes a tall stroke
                w += 1
        return out
    xh = 0b00111000                                   # rows -2..0
    # letter shapes as 3 column masks: n, o, e, l, d, p, t, a
    shapes = ((xh, 1 << 3, xh), (xh, 1 << 3 | 1 << 5, xh), (xh, 1 << 3 | 1 << 4 | 1 << 5, 1 << 3 | 1 << 4),
              (0b00111111, 1 << 5, 0), (xh, 1 << 3 | 1 << 5, 0b00111111), (0b11111000, 1 << 3 | 1 << 5, xh),
              (0b00111100, 1 << 3 | 1 << 5, 0), (1 << 4 | 1 << 5, 1 << 3 | 1 << 5, xh))
    w, lim = 0, 2 + r.below(4)
    while len(out) < n:
        if w >= lim and len(out) < n - 6:
            out.extend((0, 0, 0))
            w, lim = 0, 2 + r.below(4)
        else:
            if w > 0:
                out.append(1 << 5)                    # the joint along the baseline
            out.extend(shapes[r.below(8)])
            w += 1
    return out[:n]


def _span(m: int) -> tuple[int, int]:
    """(top row, bottom row) of a column mask, relative to the baseline."""
    lo, hi = 9, -9
    for b in range(8):
        if m >> b & 1:
            lo = min(lo, b - 5)
            hi = max(hi, b - 5)
    return lo, hi


def _n_t(seed: int, line: int) -> int:
    """Ticks spent writing a line (the same at both sizes); the last line of the sheet ends short."""
    r = Lcg(seed * 977 + line * 31 + 11)
    return 15 + r.below(6) if line < _NL - 1 else 9 + r.below(6)


def _nib(g: dict, t: int, seed: int) -> tuple[int, int, int, int, int]:
    """(nib x, nib y, line being written or _NL = rolling, columns written on it, ticks into the pause or -1)."""
    li = div(t, _SLOT + _HOP)
    if li < _NL:
        k = t - li * (_SLOT + _HOP)
        nt = _n_t(seed, li)
        cols = _letters(g, seed, li, nt)
        row = g["rows"][li]
        lift = 2 if g["w"] == HW else 1
        if k < nt:
            done = div((k + 1) * g["cpt"], 2)
            lo, hi = _span(cols[done - 1]) if done > 0 else (0, 0)
            dy = -1 if g["w"] == HW else 0
            if lo <= -3:
                dy = -3 if g["w"] == HW else -1                  # riding up an ascender
            elif hi >= 1:
                dy = 1 if g["w"] == HW else 0
            return g["x0"] + done - 1, row + dy, li, done, -1
        ex = g["x0"] + len(cols)
        if k < _SLOT:                                          # pause at the line end: lifted, a slow bob
            return ex, row - lift - (div(k - nt, 3) % 2), li, len(cols), k - nt
        hh = k - _SLOT                                         # 0..3: arc to the next line start / the park
        tx, ty = (g["x0"], g["rows"][li + 1] - lift) if li < _NL - 1 else g["park"]
        x = ex + div((tx - ex) * (hh + 1), _HOP)
        y = row - lift + div((ty - row + lift) * (hh + 1), _HOP) - (0, lift, lift, 0)[hh]
        return x, y, li, len(cols), -1
    k = t - _ROLL_AT                                           # roll on with the quill parked, then swoop back
    if k < _ROLL_N:
        return g["park"][0], g["park"][1] - (div(k, 3) % 2), _NL, 0, -1
    hh = k - _ROLL_N                                           # anticipation (rise) then touch down at line 0
    return g["swoop"][0][hh], g["swoop"][1][hh], _NL, 0, -1


def _roll(c: Canvas, g: dict, x0: int, x1: int, turn: int) -> None:
    """A rolled parchment cylinder standing up, lit from the left, its seams sliding as it turns, with
    turned wooden knobs and brass collars above and below."""
    hd = g["w"] == HW
    r0, r1 = g["r0"], g["r1"]
    n = x1 - x0 - 1                                            # inner width
    ramp = [LP["PA0"], LP["PA0"], LP["PA1"], LP["PA1"], LP["PA2"], LP["PA3"]] if hd else [LP["PA1"], LP["PA3"]]
    for y in range(r0, r1 + 1):
        c.set(x0, y, LP["OUT"])
        c.set(x1, y, LP["OUT"])
        for i in range(n):
            v = ramp[i * len(ramp) // n]
            if (i + turn) % g["seam"] == 0 and 0 < i < n - 1 and hd:
                v = v + 1 if v != LP["PA3"] else v                 # the edge of the rolled sheet
            c.set(x0 + 1 + i, y, v)
    # knobs: wood cap (BK ramp) + brass collar next to the roll
    if hd:
        for top in (True, False):
            yc = r0 - 1 if top else r1 + 1                     # brass collar row
            yw = r0 - 2 if top else r1 + 2                     # wood row
            ye = r0 - 3 if top else r1 + 3                     # outline row
            for x in range(x0 - 1, x1 + 2):
                i = x - x0
                c.set(x, yc, LP["OUT"] if x in (x0 - 1, x1 + 1) else
                      LP["AU0"] if i <= 1 else LP["AU1"] if i <= n - 2 else LP["AU2"])
                c.set(x, yw, LP["OUT"] if x in (x0 - 1, x1 + 1) else
                      LP["BK0"] if i <= 2 else LP["BK1"] if i <= n - 1 else LP["BK2"])
                if x0 <= x <= x1:
                    c.set(x, ye, LP["OUT"])
            for x in range(x0 + 2, x1 - 1):                    # the finial
                c.set(x, ye + (-1 if top else 1), LP["OUT"])
                c.set(x, ye, LP["BK1"] if x > x0 + 3 else LP["BK0"])
    else:
        for y in (r0 - 1, r1 + 1):
            c.set(x0, y, LP["OUT"])
            c.set(x1, y, LP["OUT"])
            c.set(x0 + 1, y, LP["BK0"])
            c.set(x0 + 2, y, LP["BK1"])


def quill(tick: int, seed: int = 0, hd: bool = True) -> Canvas:
    t = tick % QUILL_LOOP
    g = _QG[hd]
    c = Canvas(g["w"], g["h"])
    nx, ny, li, done, pause = _nib(g, t, seed)
    k = t - _ROLL_AT
    off = g["roll"][k] if li == _NL and k < _ROLL_N else 0
    xl, xr = g["rl"][1], g["rr"][0]                          # the sheet runs between the rolls
    s0, s1 = g["s0"], g["s1"]
    for x in range(xl + 1, xr):                               # sheet: lit from the upper left
        c.set(x, s0, LP["OUT"])
        c.set(x, s1, LP["OUT"])
        for y in range(s0 + 1, s1):
            v = LP["PA1"]
            if y == s0 + 1 and hd:
                v = LP["PA0"]
            if y >= s1 - (2 if hd else 1) or x >= xr - (2 if hd else 1):
                v = LP["PA2"]                                  # the far roll's shade, the curling bottom edge
            c.set(x, y, v)
    # ink: written lines, scrolled left by the roll and swallowed by the left roll
    if li < _NL or k < _ROLL_N:
        for i in range(_NL):
            if li < i:
                break
            cols = _letters(g, seed, i, _n_t(seed, i))
            n = done if li == i else len(cols)
            y = g["rows"][i]
            for x in range(n):
                sx = g["x0"] + x - off
                if sx <= xl:
                    continue
                for b in range(8):
                    if cols[x] >> b & 1:
                        wet = li == i and pause < 0 and x >= n - g["cpt"]
                        c.set(sx, y + b - 5, LP["INK1"] if wet else LP["INK"])
            blot = (li > i or (li == i and pause >= 3 + g["drop"])) and i == _NL - 1
            if blot:                                           # the fallen ink drop: a full stop
                bx = g["x0"] + len(cols) - off
                for dx in range(3 if hd else 2):
                    if bx + dx > xl:
                        c.set(bx + dx, y, LP["INK"])
                        if hd and dx < 2:
                            c.set(bx + dx, y - 1, LP["INK"] if dx else LP["INK1"])
    _roll(c, g, g["rl"][0], g["rl"][1], off)
    _roll(c, g, g["rr"][0], g["rr"][1], off)
    if li == _NL - 1 and 0 <= pause < 3 + g["drop"]:             # an ink drop gathers at the nib and falls
        if hd:
            fy = ny + 1 + (0, 0, 2, 4)[pause]
            c.stamp(nx, fy, ["io", "nn", "nn"][: 2 + (pause > 0)], {"i": LP["INK1"], "n": LP["INK"],
                                                                   "o": LP["INK"]})
        else:
            c.set(nx, ny + 1 + pause, LP["INK"])
            c.set(nx, ny + 2 + pause, LP["INK"])
    if li == _NL and k in (10, 11):                            # the fresh parchment glints
        gx, gy = (40, 30) if hd else (10, 7)
        c.set(gx, gy, LP["FE0"])
        for dx, dy in (((1, 0), (-1, 0), (0, 1), (0, -1), (2, 0), (-2, 0)) if k == 10 else ((1, 0), (-1, 0))):
            c.set(gx + dx, gy + dy, LP["FE1"])
    qx, qy = _QNIB[hd]
    ny = max(ny, qy)                                           # the feather tip never leaves the canvas
    c.stamp(nx - qx, ny - qy, _QUILL_HD if hd else _QUILL_SB, _QKEY)
    return c


# ---------------------------------------------------------------- vectors
_VEC = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "loader_book_vectors.json")


def _cases() -> list[dict]:
    out = []
    for hd in (True, False):
        for fn, loop, f in (("book", BOOK_LOOP, book), ("quill", QUILL_LOOP, quill)):
            ticks = sorted({0, 1, div(loop, 4), div(loop, 3), div(loop, 2), loop - 1, loop, loop + 5})
            if fn == "book":
                ticks = sorted(set(ticks) | {_FLIP_AT + 4, _FLIP_AT + 8, _FLIP_AT + 12})
            else:
                ticks = sorted(set(ticks) | {_ROLL_AT - 2, _ROLL_AT + 5, _ROLL_AT + 10, _ROLL_AT + 13, 20, 40})
            for seed in (0, 7):
                for tk in ticks:
                    out.append({"fn": fn, "tick": tk, "seed": seed, "face": None, "mood": "", "hd": hd,
                                "digest": f(tk, seed, hd).digest()})
    return out


if __name__ == "__main__":
    for hd in (True, False):
        w, h = (HW, HH) if hd else (SW, SH)
        for f, loop in ((book, BOOK_LOOP), (quill, QUILL_LOOP)):
            for s in (0, 7, 3, 12):
                for tk in range(loop):
                    c = f(tk, s, hd)
                    assert c.w == w and c.h == h and len(c.px) == h and all(len(r) == w for r in c.px)
                    assert all(v == T or 0 <= v < len(LP) for r in c.px for v in r)
                assert f(loop, s, hd).digest() == f(0, s, hd).digest(), (f.__name__, s, hd, "loop seam")
        for s in range(20):                                    # the old bug: the feather tip clipped the top
            for tk in range(QUILL_LOOP):
                nx, ny, *_ = _nib(_QG[hd], tk, s)
                qx, qy = _QNIB[hd]
                assert nx - qx >= 0 and nx - qx + len((_QUILL_HD if hd else _QUILL_SB)[0]) <= w, (hd, s, tk, nx)
    assert len({len(r) for r in _QUILL_HD}) == 1 and len({len(r) for r in _QUILL_SB}) == 1
    cases = _cases()
    if "--write" in sys.argv:
        with open(_VEC, "w", encoding="utf-8") as fh:
            json.dump({"cases": cases}, fh, indent=1)
            fh.write("\n")
        print(f"wrote {len(cases)} cases")
    with open(_VEC, encoding="utf-8") as fh:
        want = json.load(fh)["cases"]
    assert want == cases, "vectors differ (run with --write after an intended art change)"
    print(f"loader_book ok ({len(cases)} cases)")
