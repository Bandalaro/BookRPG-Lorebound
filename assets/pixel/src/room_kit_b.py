"""Parts kit, part 2: back-wall pieces, written in 192x96 coordinates on a Hi surface (baked at 384x192, see room_kit) - big (x 0..71, drawn left), tall (x 72..121, y 4..75),
high (x 76..117, y 6..55) and low (x 72..121, y 54..75) centre pieces. Ground line of every piece = y 75."""
import math, random
from lib import ramp, mix
from room_kit import (BW, BH, NW, NH, Hi, native, C, dmix, grad, ridge, glow, stars, bricks, window_grid, n2, vn2, gcol, tint, tint_rect, beam, flame, torch, candle, smoke, persp_floor, rock_tex, arch_window, rect_window, shelf, lamp_post, PP, SW,
                      P, PV, K1, K2, K3, flipped, ring, hi, dk, box)

GOLD, IRON, STEEL = (220, 180, 70), (60, 60, 70), (190, 196, 206)
BOOKS = ('#7a2a3a', '#2a4a7a', '#3a6a4a', '#8a6a2a', '#5a3a6a', '#2a5a6a', '#9a4a2a', '#6a6a30')


# ======================================================================= detail toolkit (192-space)
def rt(rp, v, x, y, hard=False):
    """Ramp tone v (0 darkest .. 4 lightest) with a short Bayer seam between neighbouring tones (hard: clean bands)."""
    v = max(0., min(4., v))
    if hard:
        return rp[int(v + .5)]
    i = min(3, int(v)); f = max(0., min(1., (v - i - .5) * 3.2 + .5))
    return dmix(x, y, rp[i], rp[i + 1], f)


@native('x0:x y0:x x1:X y1:X bulge:L')
def cyl(c, x0, y0, x1, y1, col, horiz=False, lit=.3, bulge=0., top=3.6):
    """Cylinder shaded across its width, lit from the upper left; bulge > 0 rounds the ends (barrels)."""
    rp = ramp(col)
    w, ln = ((y1 - y0), (x1 - x0)) if horiz else ((x1 - x0), (y1 - y0))
    for y in range(int(y0), int(y1) + 1):
        for x in range(int(x0), int(x1) + 1):
            a, b = ((y - y0), (x - x0)) if horiz else ((x - x0), (y - y0))
            if bulge:
                g = b / max(1, ln) * 2 - 1
                ins = bulge * g ** 4
                if a < ins or a > w - ins:
                    continue
            c.set(x, y, rt(rp, top - abs(a / max(1, w) - lit) * 4.2, x, y, True))


@native('cx:c cy:c rx:L ry:L cond:C')
def ball(c, cx, cy, rx, ry, col, cond=None, amb=.5):
    """Lit ellipse (sphere / dome / disc face) - ramp tones, light from the upper left."""
    rp = ramp(col)
    for y in range(int(cy - ry) - 1, int(cy + ry) + 2):
        for x in range(int(cx - rx) - 1, int(cx + rx) + 2):
            dx, dy = (x - cx) / rx, (y - cy) / ry
            d = dx * dx + dy * dy
            if d <= 1 and (cond is None or cond(x, y)):
                lam = max(0., -dx * .5 - dy * .6 + math.sqrt(1 - d) * .62)
                c.set(x, y, rt(rp, amb + lam * 3.6 - (.6 if d > .8 else 0), x, y, True))


@native('x0:x y0:x x1:X y1:X')
def grain(c, x0, y0, x1, y1, col, seed=0, horiz=True, k=.2):
    """Wood: base tone with posterised grain streaks running along the board."""
    col = C(col); d, h = dk(col, k), hi(col, k * .7)
    sx, sy = (.22, 1.) if horiz else (1., .22)
    for y in range(int(y0), int(y1) + 1):
        for x in range(int(x0), int(x1) + 1):
            v = vn2(x * sx + seed * 13, y * sy, 2.6, seed)
            c.set(x, y, d if v < .28 else h if v > .76 else col)


@native('x0:x y0:x x1:X y1:X')
def bevel(c, x0, y0, x1, y1, col, k=.3):
    """Raised panel: lit top + left edge, shaded bottom + right edge."""
    col = C(col)
    c.rect(x0, y0, x1, y1, col); c.rect(x0, y0, x1, y0, hi(col, k)); c.rect(x0, y0 + 1, x0, y1, hi(col, k * .5))
    c.rect(x1, y0 + 1, x1, y1, dk(col, k)); c.rect(x0 + 1, y1, x1, y1, dk(col, k))


@native('x0:x y0:x x1:X y1:X')
def inset(c, x0, y0, x1, y1, col, k=.3):
    """Recessed panel: shadow top + left, light bottom + right."""
    col = C(col)
    c.rect(x0, y0, x1, y1, col); c.rect(x0, y0, x1, y0, dk(col, k)); c.rect(x0, y0, x0, y1, dk(col, k * .7))
    c.rect(x1, y0 + 1, x1, y1, hi(col, k * .6)); c.rect(x0 + 1, y1, x1, y1, hi(col, k * .6))


@native('x0:x y0:x x1:X y1:X')
def frame_(c, x0, y0, x1, y1, col):
    col = C(col)
    c.rect(x0, y0, x1, y0, col); c.rect(x0, y1, x1, y1, col); c.rect(x0, y0, x0, y1, col); c.rect(x1, y0, x1, y1, col)


def rivet(c, x, y, col):
    c.set(x, y, hi(col, .5)); c.set(x + 1, y + 1, dk(col, .45))


@native('x0:x x1:X y:X h:L')
def shade_floor(c, x0, x1, y, col=(10, 8, 24), k=.35, h=2):
    """Contact shadow under a piece standing on the floor line."""
    for yy in range(y - h + 1, y + 1):
        for x in range(int(x0), int(x1) + 1):
            tint(c, x, yy, col, k * (1 - (y - yy) / (h + 1)))


def mug(c, x, y, col=(200, 170, 110)):
    """Tankard, top-left (x, y): foam head, banded body, handle on the right - 8 x 7."""
    rp = ramp(col)
    c.rect(x, y + 1, x + 5, y + 6, rp[2]); c.rect(x, y + 1, x, y + 6, rp[3]); c.rect(x + 5, y + 1, x + 5, y + 6, rp[1])
    c.rect(x + 1, y + 2, x + 4, y + 2, rp[1]); c.rect(x + 1, y + 5, x + 4, y + 5, rp[1])
    c.rect(x, y, x + 5, y + 1, (250, 245, 230)); c.set(x + 1, y - 1, (250, 245, 230)); c.set(x + 5, y + 1, (214, 206, 186))
    c.rect(x + 6, y + 2, x + 7, y + 2, rp[1]); c.rect(x + 7, y + 3, x + 7, y + 4, rp[1]); c.rect(x + 6, y + 5, x + 7, y + 5, rp[1])


def barrel(c, t, x=6, y=75, w=14, h=14, wood=(110, 70, 40)):
    """Upright cask, bottom-left (x, y): bulged staves, two iron hoops, lid rim."""
    y0 = y - h + 1
    cyl(c, x, y0, x + w - 1, y, wood, bulge=1.2)
    for sx in range(x + 3, x + w - 2, 3):
        c.rect(sx, y0 + 2, sx, y - 2, dk(wood, .25))
    for hy in (y0 + 3, y - 3):
        cyl(c, x, hy, x + w - 1, hy + 1, (78, 76, 84), bulge=.0)
        c.rect(x + 1, hy, x + w - 3, hy, (130, 128, 138))
    c.rect(x + 1, y0, x + w - 2, y0, hi(wood, .35)); c.rect(x + 2, y0 + 1, x + w - 3, y0 + 1, dk(wood, .35))


def crate(c, t, x, y, s, wood=(150, 110, 64)):
    """Slatted crate, bottom-left (x, y), side s+1: framed edges, diagonal brace, nail heads."""
    y0 = y - s + 1; d, h = dk(wood, .28), hi(wood, .25)
    grain(c, x, y0, x + s, y, wood, x + y)
    for yy in range(y0 + 4, y - 1, 4):
        c.rect(x + 1, yy, x + s - 1, yy, dk(wood, .16))
    c.line(x + 2, y0 + 2, x + s - 2, y - 2, d); c.line(x + 3, y0 + 2, x + s - 2, y - 3, h)
    c.rect(x, y0, x + s, y0 + 1, h); c.rect(x, y - 1, x + s, y, d); c.rect(x, y0, x + 1, y, h); c.rect(x + s - 1, y0, x + s, y, d)
    for nx, ny in ((x + 1, y0 + 1), (x + s - 1, y0 + 1), (x + 1, y - 1), (x + s - 1, y - 1)):
        c.set(nx, ny, (70, 66, 70))


def bottles(c, x0, x1, y, seed, cols=((60, 120, 70), (140, 50, 40), (180, 140, 60), (70, 80, 140), (220, 220, 210)), glow_=False):
    """Row of bottles standing on y: body, shoulder, neck, cork, glass glint."""
    r = random.Random(seed)
    x = x0
    while x < x1 - 2:
        col = r.choice(cols); h = r.randint(5, 8); w = r.choice((2, 3, 3))
        c.rect(x, y - h, x + w - 1, y - 1, col); c.rect(x + w - 1, y - h, x + w - 1, y - 1, dk(col, .3))
        c.set(x, y - h + 1, hi(col, .6)); c.set(x, y - h + 2, hi(col, .4))
        nx = x + (w - 1) // 2
        c.rect(nx, y - h - 3, nx, y - h - 1, dk(col, .1)); c.set(nx, y - h - 3, (170, 130, 90))
        if r.random() < .4:
            c.rect(x, y - h // 2 - 1, x + w - 1, y - h // 2, (230, 220, 190))
        x += w + r.choice((1, 2, 2))


@native('x0:x y0:x x1:X y1:X')
def screen(c, t, x0, y0, x1, y1, col=(40, 70, 110), fg=(150, 200, 240), frame=(30, 32, 38), seed=0):
    """Monitor face: 2-px bezel, scrolling text rows, scanlines, a glare corner."""
    fr = C(frame)
    c.rect(x0 - 2, y0 - 2, x1 + 2, y1 + 2, fr); c.rect(x0 - 2, y0 - 2, x1 + 2, y0 - 2, hi(fr, .25)); c.rect(x0 - 2, y1 + 2, x1 + 2, y1 + 2, dk(fr, .3))
    c.rect(x0, y0, x1, y1, col)
    for y in range(y0 + 1, y1 + 1, 2):
        c.rect(x0, y, x1, y, dk(col, .18))
    n = max(1, (y1 - y0 - 1) // 3)
    for i in range(n):
        y = y0 + 1 + (i * 3 + t * 3 + seed) % max(1, y1 - y0 - 1)
        ln = 2 + (i * 5 + t * 2 + seed * 3) % max(3, x1 - x0 - 3)
        c.rect(x0 + 2, y, min(x1 - 1, x0 + 1 + ln), y, fg)
    c.set(x0 + 1, y0 + 1, hi(col, .6)); c.set(x0 + 2, y0 + 1, hi(col, .35)); c.set(x0 + 1, y0 + 2, hi(col, .35))


@native('x0:x y0:x x1:X y1:X row:L')
def books(c, x0, y0, x1, y1, seed, wood='#5a3a24', dark=0., row=24):
    """Bookcase (native): carcass with a lit front edge, shelf boards every `row` px with a shadow under each,
    books of mixed height / width / lean: rounded spines (lit left, shaded right), gilt or pale title bands,
    the odd gap, leaning book or a small stack lying flat."""
    r = random.Random(seed); wd = ramp(wood); dd = (10, 8, 18)
    m = lambda col: mix(col, dd, dark)
    c.rect(x0, y0, x1, y1, m(wd[0]))
    sy = y0 + 4
    while sy + row - 5 <= y1 - 2:
        base = sy + row - 6
        for yy in range(sy, base + 1):                                 # shelf back: darker toward the top
            c.rect(x0 + 4, yy, x1 - 4, yy, m(mix(wd[0], dd, .35 * (1 - (yy - sy) / max(1, row)))))
        bx = x0 + 5
        while bx < x1 - 5:
            q = r.random()
            if q < .07:
                bx += 5; continue
            bc = ramp(r.choice(BOOKS))
            if q < .11 and bx < x1 - 22:                               # a small stack lying flat
                hh = 0
                for k in range(r.randint(2, 4)):
                    sc = ramp(r.choice(BOOKS)); th = r.randint(3, 4); ww = r.randint(12, 16)
                    c.rect(bx, base - hh - th + 1, bx + ww, base - hh, m(sc[2])); c.rect(bx, base - hh - th + 1, bx + ww, base - hh - th + 1, m(sc[3]))
                    c.rect(bx + ww, base - hh - th + 1, bx + ww, base - hh, m(sc[1])); c.rect(bx + 1, base - hh - 1, bx + ww - 1, base - hh - 1, m((230, 222, 200)))
                    hh += th
                bx += 20; continue
            bw = r.choice((4, 5, 5, 6, 6, 7)); h = r.randint(row - 11, row - 7)
            if bx + bw > x1 - 5:
                break
            for k in range(bw):
                L = 2 + 1.6 * math.cos((k / max(1, bw - 1) - .3) * math.pi * .9)
                c.rect(bx + k, base - h + 1, bx + k, base, m(bc[max(0, min(4, int(L + .5)))]))
            c.rect(bx + bw - 1, base - h + 1, bx + bw - 1, base, m(bc[0]))
            c.rect(bx, base - h + 1, bx + bw - 2, base - h + 1, m(bc[3]))
            if r.random() < .55:
                band = GOLD if r.random() < .5 else (230, 222, 200)
                by = base - h + 4
                c.rect(bx + 1, by, bx + bw - 2, by, m(band)); c.rect(bx + 1, base - 4, bx + bw - 2, base - 4, m(mix(band, bc[1], .4)))
                if bw >= 6 and r.random() < .5:
                    c.rect(bx + 2, by + 3, bx + bw - 3, by + 6, m(mix(bc[2], band, .35)))
            bx += bw
            if r.random() < .05 and bx < x1 - 16:                     # a leaning book
                lc = ramp(r.choice(BOOKS))
                for i in range(h - 1):
                    c.rect(bx + i // 3, base - i, bx + i // 3 + 4, base - i, m(lc[1] if i % 7 == 0 else lc[2]))
                    c.set(bx + i // 3, base - i, m(lc[3]))
                bx += h // 3 + 7
        c.rect(x0, base + 1, x1, base + 4, m(wd[2])); c.rect(x0, base + 1, x1, base + 1, m(wd[4])); c.rect(x0, base + 2, x1, base + 2, m(wd[3]))
        c.rect(x0, base + 4, x1, base + 4, m(wd[1])); c.rect(x0 + 4, base + 5, x1 - 4, base + 6, m(mix(wd[0], dd, .5)))
        sy += row
    c.rect(x0, y0, x0 + 3, y1, m(wd[2])); c.rect(x0, y0, x0, y1, m(wd[4])); c.rect(x0 + 1, y0, x0 + 1, y1, m(wd[3]))
    c.rect(x1 - 3, y0, x1, y1, m(wd[1])); c.rect(x1, y0, x1, y1, m(wd[0]))
    c.rect(x0, y0, x1, y0 + 3, m(wd[3])); c.rect(x0, y0, x1, y0, m(wd[4])); c.rect(x0 + 4, y0 + 4, x1 - 4, y0 + 4, m(wd[0]))


# ======================================================================= BIG: tavern / rustic
@native('cx:c cy:c r0:L r1:L')
def voussoirs(c, cx, cy, r0, r1, col, n=9, mortar=(30, 24, 26)):
    """Stone arch ring (upper half): n wedge stones between radii r0..r1, mortar joints, lit faces."""
    rp = ramp(col)
    for y in range(int(cy - r1) - 1, int(cy) + 1):
        for x in range(int(cx - r1) - 1, int(cx + r1) + 2):
            d = math.hypot(x - cx, y - cy)
            if r0 <= d <= r1:
                a = math.atan2(cy - y, x - cx) / math.pi * n
                k = a - math.floor(a)
                if k < .12 or d > r1 - .7:
                    c.set(x, y, C(mortar))
                else:
                    c.set(x, y, rp[3] if d < r0 + 1.2 else rp[2 + (int(a) % 2)] if k < .8 else rp[1])


def b_fireplace(c, t, stone='#7a7078', seed=21, mantel=(70, 50, 36), over=None):
    rock_tex(c, 2, 24, 47, 75, stone, seed, 8)
    voussoirs(c, 24.5, 54, 15, 19, stone, 7)
    c.ellipse(24.5, 54, 14.6, 11, (24, 16, 14), cond=lambda x, y: y >= 43); c.rect(10, 54, 39, 75, (24, 16, 14))
    bricks(c, 12, 50, 37, 69, '#3e2a24', '#160e0c', bw=8, bh=4, seed=seed)
    c.ellipse(24.5, 54, 12.6, 9, (24, 16, 14), cond=lambda x, y: y < 50)
    glow(c, 24, 66, 40 + t % 2 * 2, '#ff8a30', .6, 28)
    for lx0, ly in ((12, 69), (16, 66)):                         # two logs, cut ends to the left
        cyl(c, lx0, ly, lx0 + 22, ly + 3, (96, 58, 34), horiz=True)
        c.ellipse(lx0 + 1, ly + 1.5, 1.8, 2, (176, 130, 84)); c.set(lx0 + 1, ly + 1, (110, 70, 40))
    for x in range(12, 38):
        c.rect(x, 73, x, 75, ((255, 150, 50), (200, 70, 30), (120, 40, 24))[(x * 5 + t + (x // 3)) % 3])
    for i, fx_ in enumerate((16, 22, 27, 32)):
        flame(c, fx_, 66, t, i * 3, big=i in (1, 2))
    for ax in (11, 37):                                           # andirons
        c.rect(ax, 64, ax + 1, 75, (40, 38, 44)); c.rect(ax - 1, 62, ax + 2, 63, (70, 66, 74)); c.set(ax - 1, 62, (130, 124, 134))
    smoke(c, 24, 44, t, 4, (90, 80, 76), .35, 2.4, 6)
    grain(c, 0, 22, 49, 25, mantel, seed)
    c.rect(0, 22, 49, 22, hi(mantel, .4)); c.rect(0, 25, 49, 25, dk(mantel, .4)); c.rect(0, 26, 49, 26, dk(stone, .5))
    for cx in (3, 44):                                            # carved corbels
        bevel(c, cx, 26, cx + 2, 30, mantel); c.set(cx + 1, 31, dk(mantel, .3))
    if over == 'portrait':
        bevel(c, 12, 2, 37, 19, GOLD, .35); frame_(c, 14, 4, 35, 17, dk(GOLD, .35))
        c.rect(15, 5, 34, 16, (50, 40, 50)); glow(c, 24.5, 9, 9, '#8a6a70', .3)
        c.rect(19, 13, 30, 16, (90, 30, 40)); c.rect(19, 13, 30, 13, (130, 50, 60)); c.rect(23, 13, 26, 14, (230, 220, 200))
        ball(c, 24.5, 9, 3.4, 3.8, (220, 180, 150)); c.rect(21, 5, 28, 7, (60, 40, 30)); c.rect(21, 7, 21, 10, (60, 40, 30))
        c.set(23, 9, (40, 26, 26)); c.set(26, 9, (40, 26, 26))
    elif over == 'clock':
        bevel(c, 18, 11, 31, 21, (96, 62, 40)); c.poly([(17, 11), (24.5, 6), (32, 11)], (110, 74, 46)); c.line(17, 11, 24.5, 6, (150, 104, 66))
        ball(c, 24.5, 15.5, 4.2, 4.2, (240, 236, 220)); ring(c, 24.5, 15.5, 4.6, GOLD)
        for k in range(4):
            c.set(24.5 + math.cos(k * math.pi / 2) * 3.4, 15.5 + math.sin(k * math.pi / 2) * 3.4, (60, 50, 50))
        c.line(24.5, 15.5, 24.5 + math.sin(t * 1.57) * 3, 15.5 - math.cos(t * 1.57) * 3, (20, 20, 24)); c.line(24.5, 15.5, 26.5, 15.5, (20, 20, 24))
        for cx in (8, 40):
            c.rect(cx - 2, 20, cx + 2, 21, (160, 124, 44)); candle(c, cx, 15, t, cx, 8)
    elif over == 'pots':
        for i, x in enumerate((8, 18, 30, 40)):
            col = ((150, 100, 50), (120, 124, 130), (170, 90, 60), (110, 90, 70))[i]
            ball(c, x, 18, 3.6, 3.2, col); c.rect(x - 2, 14, x + 2, 15, dk(col, .2)); c.rect(x - 3, 14, x + 3, 14, hi(col, .3))
            c.set(x + 3, 13, dk(col, .4)); c.rect(x, 12, x, 13, (60, 50, 44))


def b_stove(c, t):
    cyl(c, 22, 0, 27, 43, (52, 52, 62))
    for y in (6, 30):
        cyl(c, 21, y, 28, y + 1, (70, 70, 82))
    c.rect(20, 16, 29, 17, (34, 34, 42)); c.rect(20, 16, 29, 16, (86, 86, 100))
    glow(c, 24, 62, 30 + t % 2 * 2, '#ff8a30', .5, 22)
    bevel(c, 10, 44, 39, 73, (48, 48, 58)); c.rect(10, 44, 39, 45, (64, 64, 76))
    for x in range(14, 37, 6):
        c.set(x, 47, (90, 90, 106)); c.set(x, 71, (90, 90, 106))
    bevel(c, 8, 40, 41, 43, (80, 80, 94), .35); c.rect(9, 40, 40, 40, (126, 126, 142))
    c.rect(15, 51, 34, 68, (34, 34, 42)); c.rect(16, 52, 33, 67, (20, 12, 12))
    for i, fx_ in enumerate((20, 24, 29)):
        flame(c, fx_, 66, t, i * 3, big=i == 1)
    c.rect(17, 66, 32, 67, (255, 140, 50) if t % 2 else (230, 100, 40))
    for x in range(18, 33, 4):
        c.rect(x, 52, x, 67, (44, 44, 54)); c.set(x, 52, (96, 96, 110))
    c.rect(15, 51, 34, 51, (110, 110, 126)); c.rect(15, 68, 34, 69, (110, 110, 126)); c.set(35, 59, STEEL); c.set(35, 60, (90, 90, 100))
    for lx in (10, 36):
        c.rect(lx, 74, lx + 3, 75, (30, 30, 36)); c.set(lx + (0 if lx < 20 else 3), 75, (60, 60, 70))
    ball(c, 32.5, 36, 5, 3.6, (170, 110, 58), cond=lambda x, y: y <= 39)       # copper kettle
    c.rect(29, 39, 36, 39, (110, 70, 40)); c.line(37, 36, 40, 33, (150, 98, 52)); c.set(40, 32, (150, 98, 52))
    ring(c, 32.5, 33, 3, (90, 60, 40), math.pi, 2 * math.pi); smoke(c, 41, 30, t, 3, (240, 240, 240), .35, 2, 4)
    for x, y in ((2, 72), (7, 72), (4.5, 68), (45, 72), (48, 68)):
        ball(c, x, y, 2.6, 2.6, (120, 84, 52)); ring(c, x, y, 1.3, (190, 150, 100))


def b_kegs(c, t):
    c.rect(0, 22, 47, 75, (36, 24, 20))
    for y in range(26, 74, 4):
        c.rect(0, y, 47, y, (30, 20, 16))
    for cx, cy in ((12.5, 36), (34.5, 36), (12.5, 60), (34.5, 60)):
        c.ellipse(cx + 1, cy + 1, 10.4, 10.4, (20, 14, 12))
        ball(c, cx, cy, 10, 10, (130, 86, 50))
        for r_ in (3, 6):
            ring(c, cx, cy, r_, (104, 68, 40))
        ring(c, cx, cy, 9.4, (70, 70, 76)); ring(c, cx, cy, 10, (50, 50, 56)); ring(c, cx, cy, 9.4, (150, 150, 160), math.pi * 1.1, math.pi * 1.5)
        c.rect(cx - 1, cy + 4, cx + 1, cy + 5, (190, 150, 70)); c.rect(cx, cy + 6, cx, cy + 7, (220, 190, 100)); c.set(cx - 1, cy + 4, (250, 220, 140))
    for y0 in (22, 48, 72):
        grain(c, 0, y0, 47, y0 + 3, (104, 70, 44), y0); c.rect(0, y0, 47, y0, (140, 98, 62))
    c.rect(46, 22, 47, 75, (70, 46, 30))
    if t % 2:
        c.set(12, 69 + t // 2, (230, 190, 90)); c.set(12, 70, (200, 150, 60))


def b_stairs(c, t, wood=(96, 62, 40), stone=False):
    for i in range(9):
        x1, y = 51 - i * 6, 75 - i * 6
        if stone:
            for bx in range(0, x1 + 1, 12):
                bevel(c, bx + (i % 2) * 6 - 6 if bx else 0, y - 5, min(x1, bx + (i % 2) * 6 + 5), y, wood, .25)
            c.rect(0, y - 5, x1, y - 5, hi(wood, .4))
        else:
            grain(c, 0, y - 5, x1, y, wood, i, k=.16)
            c.rect(0, y - 5, x1, y - 4, hi(wood, .35)); c.rect(0, y - 3, x1, y - 3, dk(wood, .3))
        c.rect(x1 - 1, y - 4, x1, y, dk(wood, .4)); c.set(x1, y - 5, hi(wood, .5))
    if not stone:
        for i in range(0, 9, 2):                                  # balusters
            x = 53 - i * 6
            c.rect(x, 56 - i * 6, x + 1, 71 - i * 6, dk(wood, .2)); c.set(x, 56 - i * 6, hi(wood, .2))
            c.rect(x - 1, 63 - i * 6, x + 2, 63 - i * 6, dk(wood, .3))
        c.line(55, 54, 4, 3, dk(wood, .3), 2); c.line(55, 53, 4, 2, hi(wood, .2))
        cyl(c, 52, 54, 56, 75, wood); c.rect(51, 52, 57, 53, hi(wood, .35)); ball(c, 54, 50, 2.4, 2, hi(wood, .1))


def b_bar(c, t, wood=(78, 50, 32), top=(130, 86, 50), neon=None):
    inset(c, 124, 22, 191, 54, (40, 28, 22))
    for x in range(126, 191, 2):
        if (x // 2) % 5 == 0:
            c.rect(x, 24, x, 52, (48, 34, 26))
    for sy in (36, 50):
        bottles(c, 128, 190, sy, sy, glow_=bool(neon))
        c.rect(124, sy, 191, sy + 1, (120, 80, 50) if not neon else neon); c.rect(124, sy, 191, sy, hi((120, 80, 50), .3) if not neon else hi(neon, .4))
        c.rect(124, sy + 2, 191, sy + 2, (40, 26, 18))
        if neon:
            tint_rect(c, 124, sy - 10, 191, sy - 1, neon, .2)
    grain(c, 120, 58, 191, 61, top, 3); c.rect(120, 58, 191, 58, hi(top, .45)); c.rect(120, 61, 191, 61, dk(top, .35))
    grain(c, 122, 62, 191, 75, wood, 5, horiz=False)
    for x in range(128, 192, 16):
        inset(c, x, 64, x + 11, 72, dk(wood, .1), .35)
    c.rect(122, 62, 191, 62, dk(wood, .5))
    c.rect(122, 73, 191, 73, (180, 140, 60)); c.rect(122, 74, 191, 74, (110, 80, 34))
    if neon:
        c.rect(122, 63, 191, 63, neon if t % 2 else dk(neon, .3))
    for mx in (132, 148, 172):
        mug(c, mx, 51)
    c.rect(160, 56, 167, 57, (230, 226, 210)); c.rect(160, 56, 167, 56, (250, 248, 240))


def b_longtable(c, t):
    grain(c, 126, 34, 187, 35, (120, 80, 50), 2); c.rect(126, 36, 187, 37, (50, 32, 22))
    for x in range(132, 186, 12):
        ball(c, x, 29.5, 4.2, 3.4, (214, 204, 186)); ring(c, x, 29.5, 2.2, (170, 160, 150)); c.set(x - 2, 28, (250, 248, 240))
    grain(c, 120, 56, 191, 59, (130, 86, 50), 4); c.rect(120, 56, 191, 56, (190, 138, 84)); c.rect(120, 59, 191, 59, (80, 52, 32))
    for x in (124, 156, 186):
        cyl(c, x, 60, x + 3, 75, (78, 50, 32))
    grain(c, 128, 66, 191, 69, (110, 72, 44), 6); c.rect(128, 66, 191, 66, (160, 112, 70)); c.rect(128, 69, 191, 69, (70, 46, 30))
    for x in (132, 162, 188):
        c.rect(x, 70, x + 1, 75, (70, 46, 30))
    for mx in (128, 146, 178):
        mug(c, mx, 49)
    c.rect(160, 54, 165, 55, (160, 124, 44)); candle(c, 162, 48, t, 1, 12)
    c.ellipse(139, 54, 5, 2.4, (190, 140, 80)); c.ellipse(139, 53, 3, 1.4, (226, 180, 110))
    c.rect(168, 54, 175, 55, (214, 204, 186)); c.rect(169, 52, 174, 53, (180, 110, 60)); c.set(170, 52, (220, 150, 90))


def b_kitchen(c, t):
    c.rect(124, 10, 189, 11, (50, 36, 26)); c.rect(124, 10, 189, 10, (90, 66, 46))
    for i, x in enumerate(range(130, 188, 10)):
        c.rect(x, 12, x, 16, (40, 30, 24))
        if i % 3 == 0:                                            # cured ham
            ball(c, x, 23, 3.4, 5.4, (156, 74, 64)); c.rect(x - 1, 17, x + 1, 18, (236, 226, 206)); c.set(x - 1, 21, (200, 120, 100))
        elif i % 3 == 1:                                          # copper pan
            ball(c, x, 21, 4.4, 3, (176, 112, 58)); c.rect(x - 4, 18, x + 4, 18, (220, 160, 90)); c.rect(x + 5, 18, x + 7, 18, (120, 80, 44))
        else:                                                     # herb bunch
            for k in range(-2, 3):
                c.line(x, 17, x + k * 1.2, 27 - abs(k), (84, 134, 74) if k % 2 else (110, 160, 90))
            c.rect(x - 1, 17, x + 1, 18, (190, 160, 100))
    bricks(c, 122, 58, 191, 75, '#8a7a70', '#3a3030', bw=12, bh=6, seed=5)
    grain(c, 120, 54, 191, 57, (150, 140, 130), 1); c.rect(120, 54, 191, 54, (206, 196, 186)); c.rect(120, 57, 191, 57, (100, 94, 90))
    c.rect(134, 62, 155, 72, (24, 16, 14)); glow(c, 144, 70, 12, '#ff7030', .5)
    for i, fx_ in enumerate((139, 144, 149)):
        flame(c, fx_, 72, t, i, big=False)
    glow(c, 144, 50, 14, '#ff9040', .3)
    ball(c, 144, 47, 9, 6, (52, 52, 62), cond=lambda x, y: y >= 42); c.rect(134, 40, 154, 41, (96, 96, 110)); c.rect(134, 40, 154, 40, (140, 140, 156))
    c.ellipse(144, 42, 8, 1.4, (190, 140, 80))
    smoke(c, 144, 36, t, 3, (230, 230, 236), .4, 2, 4)
    bevel(c, 162, 50, 173, 53, (204, 176, 116)); c.rect(163, 49, 172, 49, (226, 200, 140))
    c.poly([(176, 53), (187, 53), (187, 46)], (236, 196, 84)); c.line(177, 52, 186, 47, (255, 230, 140))
    c.rect(158, 47, 158, 53, STEEL); c.rect(157, 52, 159, 53, (90, 70, 50))


def b_stage(c, t, a=(124, 38, 50), b=(98, 28, 40), inst='lute'):
    for x in range(124, 192):
        f = (x % 8) / 8
        col = a if f < .5 else b
        c.rect(x, 8, x, 59, mix(col, (255, 230, 220), .12) if x % 8 == 1 else mix(col, (10, 6, 20), .25) if x % 8 == 7 else col)
    for x in range(124, 192, 2):                                  # swag of the drape top
        c.rect(x, 10, x, 11 + int(2 * abs(math.sin(x / 8 * math.pi))), dk(a, .25))
    c.rect(122, 6, 191, 9, (186, 146, 64)); c.rect(122, 6, 191, 6, (236, 200, 110)); c.rect(122, 9, 191, 9, (120, 90, 40))
    grain(c, 120, 60, 191, 75, (96, 62, 40), 2); c.rect(120, 60, 191, 61, (166, 116, 72))
    for x in range(124, 192, 12):
        c.rect(x, 62, x, 75, (66, 42, 28))
    bevel(c, 138, 48, 149, 49, (140, 96, 60)); cyl(c, 139, 50, 140, 59, (96, 64, 40)); cyl(c, 146, 50, 147, 59, (96, 64, 40))
    if inst == 'lute':
        ball(c, 170, 50, 6, 7.2, (176, 116, 62)); ball(c, 170, 50, 2, 2, (50, 30, 20)); c.rect(166, 55, 174, 55, (90, 56, 30))
        c.line(171, 43, 178, 22, (116, 74, 42), 2); c.rect(176, 19, 181, 22, (70, 44, 28)); c.line(170, 54, 178, 21, (230, 220, 190))
    else:                                                         # mic stand + amp
        c.rect(168, 28, 168, 59, (70, 70, 80)); c.rect(165, 59, 171, 59, (50, 50, 60)); ball(c, 168, 26, 2.4, 3.2, (60, 60, 70))
        bevel(c, 176, 44, 189, 59, (40, 40, 48)); inset(c, 178, 48, 187, 57, (30, 30, 36)); ball(c, 182.5, 52.5, 3.6, 3.6, (66, 66, 76))
        c.rect(177, 45, 179, 45, (230, 200, 90))
    candle(c, 128, 54, t, 0, 10); candle(c, 186, 54, t, 2, 10)


def b_hay(c, t):
    for x, y, w in ((2, 75, 24), (28, 75, 22), (12, 59, 24)):
        y0 = y - 15
        for yy in range(y0, y + 1):
            for xx in range(x, x + w + 1):
                v = n2(xx, yy // 2, 7)
                c.set(xx, yy, (226, 192, 100) if v > .6 else (200, 164, 78) if v > .2 else (176, 140, 62))
        c.rect(x, y0, x + w, y0, (244, 222, 140)); c.rect(x + w, y0 + 1, x + w, y, (160, 126, 56)); c.rect(x, y, x + w, y, (140, 108, 50))
        for k in (6, w - 6):
            c.rect(x + k, y0, x + k + 1, y, (130, 92, 50)); c.set(x + k, y0, (170, 124, 70))
        for i in range(4):
            c.set(x + 3 + i * w / 4, y0 - 1, (240, 214, 130)); c.set(x + 5 + i * w / 4, y + 1 - (i % 2), (200, 164, 78))
    c.line(54, 75, 61, 28, (110, 78, 50), 2); c.line(55, 75, 62, 28, (150, 110, 70))
    c.rect(56, 26, 65, 27, STEEL)
    for dx in (-4, 0, 4):
        c.line(60.5 + dx, 26, 60.5 + dx * 1.2, 16, STEEL); c.set(60.5 + dx * 1.2, 16, (240, 244, 250))


def b_forge(c, t):
    bricks(c, 0, 20, 41, 75, '#6a5a58', '#2a2224', bw=10, bh=5, seed=2)
    c.poly([(0, 20), (41, 20), (33, 4), (8, 4)], (60, 52, 54)); c.poly([(2, 18), (8, 6), (12, 6), (8, 18)], (84, 74, 76))
    c.rect(14, 0, 27, 4, (50, 44, 46)); c.rect(14, 0, 15, 4, (76, 68, 70)); c.rect(0, 19, 41, 21, (90, 80, 82)); c.rect(0, 19, 41, 19, (130, 118, 120))
    c.ellipse(20.5, 46, 13, 6, (20, 12, 12), cond=lambda x, y: y >= 44); c.rect(8, 46, 33, 63, (20, 12, 12))
    glow(c, 20, 56, 40 + t % 2 * 2, '#ff7a20', .65, 28)
    for i, x in enumerate((12, 18, 24, 29)):
        flame(c, x, 62, t, i * 2, big=i in (1, 2))
    for x in range(8, 34):
        c.rect(x, 62, x, 65, ((255, 170, 60), (255, 120, 40), (200, 70, 30))[(x * 3 + t) % 3])
    c.rect(6, 66, 35, 67, (110, 96, 96)); c.rect(6, 66, 35, 66, (160, 146, 146))
    # anvil
    c.rect(48, 60, 69, 64, (70, 72, 82)); c.rect(48, 60, 69, 60, (150, 154, 166)); c.poly([(40, 60), (48, 60), (48, 63)], (70, 72, 82)); c.line(40, 60, 48, 60, (150, 154, 166))
    c.rect(54, 65, 63, 70, (56, 58, 66)); c.rect(50, 71, 67, 75, (60, 62, 70)); c.rect(50, 71, 67, 71, (100, 102, 114))
    if t % 2 == 0:
        for sx, sy, col in ((60, 56, (255, 220, 120)), (64, 54, (255, 160, 60)), (56, 52, (255, 220, 120)), (67, 57, (255, 200, 90)), (53, 55, (255, 160, 60))):
            c.set(sx, sy, col)
    hy = 46 + (t % 2) * 6
    c.rect(58, hy + 3, 59, hy + 13, (110, 78, 50)); c.rect(54, hy, 63, hy + 3, (80, 82, 92)); c.rect(54, hy, 63, hy, (150, 154, 166))
    c.rect(56, 58, 65, 59, (255, 150, 60) if t % 2 == 0 else (220, 90, 40))      # the work piece


def b_toolwall(c, t, board=(120, 90, 60)):
    grain(c, 4, 16, 61, 49, board, 3, horiz=False); c.rect(4, 16, 61, 17, hi(board, .35)); c.rect(4, 48, 61, 49, dk(board, .35))
    for x in range(8, 60, 4):
        for y in range(20, 47, 4):
            c.set(x, y, dk(board, .4))
    for i, x in enumerate(range(10, 58, 8)):
        k = i % 4
        if k == 0:                                                # hammer
            cyl(c, x - 1, 22, x + 1, 41, (130, 92, 58)); c.rect(x - 3, 20, x + 3, 24, STEEL); c.rect(x - 3, 20, x + 3, 20, (240, 244, 250)); c.set(x + 3, 24, (120, 126, 136))
        elif k == 1:                                              # screwdriver
            c.rect(x, 22, x, 34, STEEL); c.set(x, 22, (240, 244, 250)); cyl(c, x - 2, 35, x + 2, 43, (170, 40, 40))
        elif k == 2:                                              # wrench
            ring(c, x, 27, 3.4, STEEL); ring(c, x, 27, 2.4, (120, 126, 136)); c.rect(x - 1, 23, x + 1, 25, board); c.rect(x - 1, 31, x + 1, 43, STEEL); c.rect(x - 1, 31, x - 1, 43, (240, 244, 250))
        else:                                                     # saw
            c.poly([(x - 3, 21), (x + 3, 21), (x + 3, 42), (x - 3, 36)], (170, 176, 186)); c.rect(x - 3, 21, x - 3, 36, (230, 234, 240))
            for y in range(23, 41, 2):
                c.set(x + 3, y, (110, 116, 126))
            c.rect(x - 2, 17, x + 3, 21, (130, 92, 58))
    grain(c, 2, 56, 63, 61, (130, 96, 64), 7); c.rect(2, 56, 63, 56, (176, 136, 96)); c.rect(62, 57, 63, 61, (90, 66, 44))
    cyl(c, 6, 62, 9, 75, (84, 60, 40)); cyl(c, 56, 62, 59, 75, (84, 60, 40))
    bevel(c, 12, 50, 21, 55, (170, 44, 44)); c.rect(14, 49, 19, 49, (60, 60, 66))
    c.rect(28, 52, 44, 55, STEEL); c.rect(28, 52, 44, 52, (240, 244, 250)); c.rect(40, 50, 44, 51, (60, 60, 66))
    grain(c, 16, 64, 52, 73, (70, 50, 36), 9); c.rect(16, 64, 52, 64, (100, 74, 52))
    for x in (22, 34, 46):
        c.rect(x, 68, x + 3, 69, (150, 120, 60))


def b_shopshelf(c, t, wood='#6a4a30', kind='goods', seed=4):
    rp = ramp(wood)
    c.rect(2, 6, 63, 75, rp[0])
    for y in range(8, 75, 3):
        c.rect(4, y, 61, y, mix(rp[0], (10, 8, 18), .2))
    r = random.Random(seed)
    for sy in range(8, 68, 16):
        x = 6
        while x < 58:
            if kind == 'goods':
                col = r.choice(((180, 60, 50), (60, 110, 150), (200, 170, 80), (90, 140, 90), (160, 110, 170), (220, 210, 190)))
                w = r.choice((4, 6, 8)); h = r.randint(6, 12)
                if x + w > 59:
                    break
                bevel(c, x, sy + 14 - h, x + w - 1, sy + 13, col, .3)
                if r.random() < .5:
                    c.rect(x + 1, sy + 14 - h + h // 2, x + w - 2, sy + 14 - h + h // 2 + 1, (240, 234, 214))
                x += w + 2
            elif kind == 'cloth':
                col = r.choice(((170, 50, 60), (50, 90, 150), (210, 180, 90), (70, 130, 100), (140, 80, 160)))
                for k in range(3):                                # folded bolts stacked
                    bevel(c, x, sy + 10 - k * 3, x + 9, sy + 12 - k * 3, col if k % 2 == 0 else dk(col, .15), .3)
                c.rect(x + 9, sy + 4, x + 10, sy + 13, dk(col, .35))
                x += 12
            else:                                                 # jars (apothecary / lab)
                col = r.choice(((120, 200, 150), (200, 150, 90), (150, 120, 200), (200, 90, 90), (220, 220, 200)))
                c.rect(x, sy + 6, x + 5, sy + 13, col); c.rect(x + 5, sy + 6, x + 5, sy + 13, dk(col, .3)); c.rect(x + 1, sy + 7, x + 1, sy + 11, hi(col, .5))
                c.rect(x, sy + 4, x + 5, sy + 5, (120, 90, 60)); c.rect(x, sy + 4, x + 5, sy + 4, (170, 130, 90))
                c.rect(x + 1, sy + 9, x + 4, sy + 11, (236, 228, 200))
                x += 8
        grain(c, 2, sy + 14, 63, sy + 16, rp[2], sy); c.rect(2, sy + 14, 63, sy + 14, rp[3]); c.rect(2, sy + 17, 63, sy + 17, mix(rp[0], (10, 8, 18), .4))
    c.rect(2, 6, 3, 75, rp[2]); c.rect(62, 6, 63, 75, rp[1]); c.rect(2, 6, 63, 7, rp[3]); c.rect(2, 4, 63, 5, rp[4]); c.rect(4, 6, 61, 6, rp[1])


def b_counter(c, t, wood=(120, 84, 54), goods=True):
    grain(c, 0, 54, 67, 59, hi(wood, .15), 2); c.rect(0, 54, 67, 54, hi(wood, .45)); c.rect(0, 59, 67, 59, dk(wood, .3)); c.rect(66, 55, 67, 59, dk(wood, .3))
    grain(c, 2, 60, 65, 75, wood, 4, horiz=False); c.rect(2, 60, 65, 60, dk(wood, .5))
    for x in range(6, 64, 20):
        inset(c, x, 62, x + 15, 73, dk(wood, .12), .35)
    if goods:
        bevel(c, 6, 44, 19, 53, (60, 60, 70)); c.rect(8, 46, 17, 47, (236, 230, 210)); c.rect(8, 50, 11, 51, (120, 220, 140)); c.rect(13, 50, 17, 51, (200, 200, 210))   # till
        c.rect(6, 41, 12, 43, (60, 60, 70)); c.rect(7, 42, 11, 42, (255, 240, 200))
        c.ellipse(36, 51, 6, 2.8, (150, 104, 60)); c.ellipse(36, 50, 5, 1.6, (180, 130, 80))
        ball(c, 34, 48, 2.6, 2.6, (220, 80, 60)); ball(c, 39, 48, 2.6, 2.6, (240, 190, 70)); ball(c, 36.5, 46, 2.4, 2.4, (120, 180, 70))
        c.rect(52, 42, 53, 53, (110, 78, 50)); c.poly([(44, 42), (61, 42), (52.5, 38)], (110, 78, 50)); c.line(44, 42, 52.5, 38, (150, 110, 70))   # scales
        c.line(46, 42, 46, 45, (180, 150, 70)); c.line(59, 42, 59, 46 + t % 2 * 2, (180, 150, 70))
        c.rect(44, 45, 48, 46, (200, 160, 70)); c.rect(57, 46 + t % 2 * 2, 61, 47 + t % 2 * 2, (200, 160, 70))
        c.rect(48, 53, 57, 53, (90, 64, 40))


# ======================================================================= BIG: castle / noble / temple
def b_colonnade(c, t, col='#d8c8a8', cap=GOLD, base_=(200, 160, 60), light='torch'):
    rp = ramp(col)
    for x0 in (4, 32):
        cyl(c, x0, 10, x0 + 11, 69, col)
        for fx_ in (x0 + 3, x0 + 6, x0 + 9):                      # flutes
            c.rect(fx_, 13, fx_, 66, rp[1] if fx_ > x0 + 4 else rp[2])
        for cy_, h_ in ((6, cap), (70, base_)):
            cyl(c, x0 - 2, cy_, x0 + 13, cy_ + 3, h_, lit=.25)
            c.rect(x0 - 2, cy_, x0 + 13, cy_, hi(h_, .45))
        c.rect(x0 - 1, 10, x0 + 12, 11, dk(cap, .2)); c.rect(x0 - 3, 74, x0 + 14, 75, dk(base_, .3)); c.rect(x0 - 3, 74, x0 + 14, 74, base_)
        c.rect(x0 - 2, 5, x0 + 13, 5, dk(cap, .35))
    if light == 'torch':
        c.rect(19, 40, 26, 41, (60, 50, 44)); torch(c, 22.5, 36, t, 11, 24)
    elif light == 'candle':
        cyl(c, 22, 44, 23, 73, GOLD); c.rect(18, 74, 27, 75, (160, 124, 44)); c.rect(16, 44, 29, 45, GOLD); c.rect(16, 44, 29, 44, (255, 230, 140))
        for x in (16, 29):
            c.rect(x, 40, x, 44, GOLD)
        for i, dx in enumerate((-6, 0, 6)):
            candle(c, 22.5 + dx, 34 - (dx == 0) * 4, t, i, 10)
    elif light == 'red':                                          # wuxia: red columns keep a hanging lantern
        s = SW[t] * .8
        c.line(22.5, 8, 22.5 + s, 23, (40, 30, 26)); glow(c, 22.5 + s, 30, 18, '#ff7050', .4)
        ball(c, 22.5 + s, 30, 5.2, 6, (220, 50, 40))
        for k in (-3, 0, 3):
            c.line(22.5 + s + k * .6, 25, 22.5 + s + k, 35, (170, 30, 30))
        c.rect(19.5 + s, 23, 25.5 + s, 24, (60, 40, 30)); c.rect(19.5 + s, 36, 25.5 + s, 37, (60, 40, 30))
        c.set(21.5 + s, 28, (255, 200, 130)); c.set(21.5 + s, 29, (255, 170, 100)); c.rect(22.5 + s, 38, 22.5 + s, 43, GOLD)


def b_statue_niche(c, t, col=(186, 180, 170), dark=(30, 22, 30), kind='knight'):
    rp = ramp(col)
    c.rect(8, 16, 45, 75, dark); c.ellipse(26.5, 16, 19, 10, dark)
    c.ellipse(26.5, 16, 17, 8.6, mix(dark, (0, 0, 0), .3), cond=lambda x, y: y < 18)
    for x in range(10, 44):                                       # niche shading: darker towards the back-left
        for y in range(14, 66):
            if c.get(x, y) == dark and x < 16:
                c.set(x, y, dk(dark, .25))
    d, h = rp[1], rp[3]
    bevel(c, 14, 66, 39, 75, d, .3); c.rect(14, 66, 39, 66, col); c.rect(16, 69, 37, 69, rp[0])
    if kind == 'knight':
        cyl(c, 20, 38, 33, 65, col)                               # body / tabard
        c.rect(20, 46, 33, 47, d); c.rect(25, 48, 28, 65, d); c.rect(22, 38, 31, 39, h)
        ball(c, 26.5, 32, 5.2, 5.6, col); c.rect(22, 32, 31, 33, rp[0]); c.rect(26, 27, 27, 37, d)   # helm, visor slit
        c.rect(36, 20, 37, 65, d); c.rect(36, 20, 36, 65, h); c.poly([(34, 22), (39, 22), (36.5, 14)], h)   # spear
        c.poly([(12, 42), (20, 42), (20, 54), (16, 58), (12, 54)], d); c.line(12, 42, 12, 54, h); c.rect(15, 44, 17, 52, rp[0])   # shield
    elif kind == 'robed':
        c.poly([(18, 65), (35, 65), (31, 38), (22, 38)], col)
        for k in range(4):
            c.line(23 + k * 2.5, 42, 21 + k * 3.5, 64, d if k % 2 else h)
        ball(c, 26.5, 32, 4.8, 5.2, col); c.poly([(19, 32), (34, 32), (31, 27), (26.5, 21), (22, 27)], d); c.line(22, 27, 26.5, 21, h)
        cyl(c, 16, 44, 19, 49, col); cyl(c, 34, 44, 37, 49, col); c.rect(24, 46, 29, 50, h)
    elif kind == 'winged':
        c.poly([(22, 40), (8, 26), (10, 36), (12, 52)], h); c.poly([(31, 40), (45, 26), (43, 36), (41, 52)], d)
        for k in range(4):
            c.line(21 - k * 2, 42 + k * 2, 10 + k, 30 + k * 5, rp[2]); c.line(32 + k * 2, 42 + k * 2, 43 - k, 30 + k * 5, rp[0])
        cyl(c, 22, 38, 31, 65, col); c.rect(22, 50, 31, 50, d)
        ball(c, 26.5, 32, 4.4, 4.8, col); ring(c, 26.5, 26, 4, (240, 220, 140), math.pi, 2 * math.pi)


def b_armor(c, t):
    for x0 in (8, 38):
        bevel(c, x0 + 5, 68, x0 + 15, 75, (70, 50, 40))
        cyl(c, x0 + 4, 40, x0 + 16, 61, (150, 156, 170))          # cuirass
        c.rect(x0 + 10, 42, x0 + 10, 58, (110, 116, 130)); c.rect(x0 + 4, 50, x0 + 16, 51, (100, 106, 120)); c.rect(x0 + 4, 60, x0 + 16, 61, (120, 90, 50))
        cyl(c, x0 + 6, 62, x0 + 9, 69, (130, 136, 150)); cyl(c, x0 + 11, 62, x0 + 14, 69, (130, 136, 150))
        ball(c, x0 + 10, 33, 5.2, 5.6, (170, 176, 190)); c.rect(x0 + 7, 33, x0 + 13, 34, (30, 30, 40)); c.rect(x0 + 10, 35, x0 + 10, 37, (30, 30, 40))
        for k in range(6):                                        # plume
            c.line(x0 + 10, 28, x0 + 9 - k * .6, 20 + k, (190, 40, 50) if k % 2 else (230, 70, 80))
        ball(c, x0 + 3, 42, 3, 2.6, (160, 166, 180)); ball(c, x0 + 17, 42, 3, 2.6, (130, 136, 150))   # pauldrons
        cyl(c, x0, 44, x0 + 2, 56, (130, 136, 150)); cyl(c, x0 + 18, 44, x0 + 20, 56, (130, 136, 150))
        cyl(c, x0 + 22, 20, x0 + 23, 73, (120, 90, 60))
        c.poly([(x0 + 20, 20), (x0 + 26, 20), (x0 + 23, 11)], STEEL); c.line(x0 + 23, 12, x0 + 23, 19, (240, 244, 250)); c.rect(x0 + 21, 21, x0 + 25, 22, GOLD)


def b_weaponwall(c, t, east=False):
    for y0 in (18, 54):
        grain(c, 4, y0, 63, y0 + 3, (96, 64, 44), y0); c.rect(4, y0, 63, y0, (140, 98, 66))
        for x in (6, 61):
            c.set(x, y0 + 1, (60, 60, 70))
    for i, x in enumerate(range(10, 60, 10)):
        if east and i % 2 == 0:                                   # jian: straight sword with tassel
            c.rect(x, 12, x + 1, 44, STEEL); c.rect(x, 12, x, 44, (240, 244, 250)); c.set(x, 11, (240, 244, 250))
            c.rect(x - 3, 44, x + 4, 45, GOLD); cyl(c, x - 1, 46, x + 2, 53, (120, 30, 40)); ball(c, x + .5, 55, 1.6, 1.6, GOLD)
            for k in range(4):
                c.line(x + 1, 56, x + k - 1, 64, (200, 40, 50))
        elif i % 3 == 0:                                          # spear
            cyl(c, x, 8, x + 1, 69, (140, 108, 76)); c.poly([(x - 2, 10), (x + 3, 10), (x + .5, 1)], STEEL); c.line(x, 2, x, 9, (240, 244, 250))
            c.rect(x - 1, 11, x + 2, 12, (180, 40, 50))
        elif i % 3 == 1:                                          # halberd
            cyl(c, x, 10, x + 1, 67, (140, 108, 76))
            c.poly([(x - 5, 10), (x - 1, 10), (x - 1, 21), (x - 5, 18)], STEEL); c.line(x - 5, 10, x - 5, 18, (240, 244, 250))
            c.poly([(x + 2, 12), (x + 5, 14), (x + 2, 18)], STEEL); c.poly([(x - 1, 9), (x + 2, 9), (x + .5, 3)], STEEL)
        else:                                                     # sword
            c.rect(x, 16, x + 1, 43, STEEL); c.rect(x, 16, x, 43, (240, 244, 250)); c.poly([(x, 16), (x + 1, 16), (x + .5, 13)], STEEL)
            c.rect(x - 4, 44, x + 5, 45, (150, 120, 60)); c.rect(x - 4, 44, x + 5, 44, (200, 170, 90)); cyl(c, x, 46, x + 1, 52, (80, 56, 40)); ball(c, x + .5, 54, 1.6, 1.6, (150, 120, 60))
    if not east:                                                  # heraldic shield
        c.poly([(24, 28), (44, 28), (44, 40), (34, 51), (24, 40)], (150, 30, 40))
        c.poly([(34, 28), (44, 28), (44, 40), (34, 51)], (120, 22, 32))
        c.rect(24, 28, 43, 29, GOLD); c.line(24, 28, 24, 40, GOLD); c.line(24, 40, 34, 51, dk(GOLD, .3)); c.line(44, 28, 44, 40, dk(GOLD, .3)); c.line(44, 40, 34, 51, dk(GOLD, .4))
        c.rect(33, 30, 35, 47, GOLD); c.rect(26, 35, 42, 37, GOLD); c.set(33, 30, (255, 240, 170))


def b_archwin(c, t, stops=('#e8f0ff', '#a8c8ec', '#7aa0d0'), frame=(52, 46, 60), sill=(150, 144, 160), n=2):
    for cx in ((19, 51) if n == 2 else (33,)):
        x0, x1 = cx - 11, cx + 11
        for y in range(8, 56):                                    # stone reveal around the opening
            for x in range(x0 - 3, x1 + 4):
                w = (x1 - x0) / 2 + 3
                if y >= 8 + w or ((x - cx) / w) ** 2 + ((y - (8 + w)) / w) ** 2 <= 1:
                    c.set(x, y, dk(frame, .15) if x < cx else frame)
        arch_window(c, x0, 10, x1, 53, list(stops), frame)
        for y in range(24, 53, 6):                                # lead cames
            c.rect(x0, y, x1, y, mix(C(frame), C(stops[-1]), .5))
        bevel(c, cx - 13, 54, cx + 13, 57, sill, .35); c.rect(cx - 12, 58, cx + 12, 58, dk(sill, .5))


def b_bookshelf(c, t, seed=21, wood='#5a3a24', ladder=False, dark=0.):
    books(c, 0, 2, 67, 75, seed, wood, dark)
    if ladder:
        lc = mix((150, 110, 70), (10, 8, 18), dark)
        c.line(40, 2, 48, 75, lc, 2); c.line(50, 2, 58, 75, lc, 2)
        c.line(41, 2, 49, 75, hi(lc, .3)); c.line(51, 2, 59, 75, hi(lc, .3))
        for y in range(8, 75, 8):
            c.line(41 + y * 8 / 73, y, 51 + y * 8 / 73, y, dk(lc, .15)); c.line(41 + y * 8 / 73, y - 1, 51 + y * 8 / 73, y - 1, hi(lc, .2))
        c.rect(38, 0, 62, 1, (110, 110, 120))


def b_desk_study(c, t, lampc=(40, 110, 70)):
    c.rect(4, 8, 61, 37, (56, 38, 28)); books(c, 6, 8, 59, 35, 5, '#5a3a24', 0, 13)
    grain(c, 4, 56, 61, 61, (130, 90, 56), 2); c.rect(4, 56, 61, 56, (180, 130, 84)); c.rect(4, 61, 61, 61, (84, 56, 34)); c.rect(60, 57, 61, 61, (90, 60, 38))
    cyl(c, 6, 62, 9, 75, (80, 52, 32)); cyl(c, 56, 62, 59, 75, (80, 52, 32))
    grain(c, 12, 62, 52, 69, (96, 62, 40), 4); c.rect(12, 69, 52, 69, (60, 40, 26))
    for x in (20, 42):
        inset(c, x - 6, 63, x + 6, 67, (110, 72, 46)); c.rect(x - 1, 65, x + 1, 65, GOLD)
    glow(c, 16, 50, 20 + t % 2, '#ffd890', .45, 14)
    c.rect(14, 54, 19, 55, (150, 120, 50)); c.rect(16, 48, 17, 53, (180, 150, 70))
    c.poly([(10, 48), (23, 48), (21, 43), (12, 43)], lampc); c.line(12, 43, 10, 48, hi(lampc, .4)); c.rect(11, 48, 22, 48, (255, 236, 170))
    c.rect(28, 53, 43, 55, (236, 228, 206)); c.rect(30, 54, 41, 54, (180, 170, 150)); c.rect(28, 55, 43, 55, (200, 190, 168))
    c.line(48, 54, 53, 43, (240, 240, 240)); c.line(49, 54, 54, 44, (210, 210, 220))
    ball(c, 48, 54, 2.6, 2, (30, 30, 50))


def b_alchemy(c, t):
    grain(c, 0, 54, 67, 59, (110, 76, 50), 1); c.rect(0, 54, 67, 54, (160, 116, 76)); c.rect(66, 55, 67, 59, (70, 46, 30))
    cyl(c, 4, 60, 7, 75, (80, 52, 32)); cyl(c, 60, 60, 63, 75, (80, 52, 32)); grain(c, 2, 68, 65, 69, (80, 52, 32), 3)
    for sy, sd in ((20, 3), (36, 7)):
        grain(c, 4, sy, 63, sy + 1, (110, 76, 50), sy); c.rect(4, sy, 63, sy, (160, 116, 76))
        for bx in (6, 60):
            c.rect(bx, sy + 2, bx + 1, sy + 4, (80, 52, 32))
        r = random.Random(sd)
        for x in range(8, 60, 8):
            col = r.choice(((120, 200, 150), (200, 120, 200), (230, 180, 80), (110, 160, 230), (220, 90, 90)))
            if r.random() < .5:
                ball(c, x + 2, sy - 3, 2.8, 2.8, col); c.rect(x + 1, sy - 9, x + 3, sy - 6, (210, 220, 220)); c.set(x + 1, sy - 4, (255, 255, 255))
            else:
                c.rect(x, sy - 8, x + 3, sy - 1, col); c.rect(x + 3, sy - 8, x + 3, sy - 1, dk(col, .3)); c.set(x, sy - 7, hi(col, .6))
            c.rect(x + 1, sy - 10, x + 2, sy - 9, (150, 110, 70))
    glow(c, 20, 46, 16, '#70ffb0', (.35, .5, .6, .5)[t])
    ball(c, 20, 47, 6, 5.2, (90, 220, 150)); c.rect(18, 38, 22, 42, (200, 220, 220)); c.rect(17, 38, 23, 38, (230, 240, 240))
    c.set(17, 44, (230, 255, 240)); c.set(18, 45, (230, 255, 240))
    for i in range(3):
        c.set(16 + (t * 2 + i * 3) % 8, 48 - (t + i) % 3, (220, 255, 230))
    c.rect(14, 53, 26, 53, (70, 70, 80)); c.line(16, 53, 14, 50, (70, 70, 80)); c.line(24, 53, 26, 50, (70, 70, 80))
    c.line(24, 40, 40, 45, (200, 220, 220)); c.line(24, 41, 40, 46, (170, 190, 200))
    ball(c, 44, 48, 4, 3.6, (200, 120, 200)); c.rect(43, 43, 45, 44, (200, 220, 220))
    flame(c, 44, 54, t, 1); c.rect(41, 54, 47, 54, (60, 60, 70))
    bevel(c, 52, 42, 59, 52, (236, 226, 200)); c.rect(52, 52, 60, 53, (150, 110, 70)); c.rect(54, 45, 57, 45, (130, 110, 90)); c.rect(54, 48, 58, 48, (130, 110, 90))
    smoke(c, 20, 34, t, 3, (150, 255, 200), .3, 2, 4)


def b_cauldron(c, t, col='#70ff90'):
    glow(c, 28, 52, 32, col, (.4, .55, .65, .55)[t], 24)
    for dx in (-17, 17):
        c.line(28 + dx, 75, 28, 28, (60, 44, 36), 2); c.line(28 + dx + (1 if dx < 0 else -1), 75, 28, 29, (90, 66, 50))
    c.rect(26, 26, 30, 28, (70, 50, 40)); c.rect(27, 29, 28, 44, (50, 50, 56))
    ball(c, 28, 58, 17, 12.5, (52, 52, 62)); c.rect(11, 46, 45, 47, (86, 86, 100)); c.rect(11, 46, 45, 46, (130, 130, 146))
    for hx in (9, 46):
        ring(c, hx, 52, 2, (70, 70, 80))
    c.ellipse(28, 48.5, 16, 3.6, hi(C(col), .1)); c.ellipse(28, 48, 13, 2.2, hi(C(col), .35))
    for i in range(5):
        x = 17 + (i * 8 + t * 2) % 22
        ring(c, x, 48 - (t + i) % 3, 1.2, (240, 255, 240))
    for i, x in enumerate((16, 24, 32, 40)):
        flame(c, x, 75, t, i)
    smoke(c, 28, 40, t, 4, C(col), .35, 3.2, 6)


def b_pews(c, t, wood=(110, 72, 46)):
    for i, y in enumerate((75, 67, 59)):
        x1 = 61 - i * 8
        grain(c, 0, y - 15, x1, y - 11, wood, i); c.rect(0, y - 15, x1, y - 15, hi(wood, .35))      # backrest
        c.rect(0, y - 11, x1, y - 11, dk(wood, .35))
        grain(c, 0, y - 9, x1, y - 5, dk(wood, .15), i + 4); c.rect(0, y - 9, x1, y - 9, hi(wood, .2)); c.rect(0, y - 5, x1, y - 4, dk(wood, .4))
        bevel(c, x1 - 3, y - 17, x1, y, dk(wood, .1), .35); ball(c, x1 - 1.5, y - 18, 2, 1.6, hi(wood, .1))       # pew end
    candle(c, 66, 52, t, 1, 12); cyl(c, 65, 58, 67, 74, GOLD); c.rect(62, 74, 70, 75, (160, 124, 44)); c.rect(63, 56, 69, 57, GOLD)


def b_offering(c, t):
    """Shrine side table: incense, fruit, candles (wuxia / sacred)."""
    bevel(c, 4, 52, 57, 57, (120, 40, 36), .35); c.rect(5, 52, 56, 52, (180, 70, 60))
    cyl(c, 8, 58, 11, 75, (90, 30, 30)); cyl(c, 50, 58, 53, 75, (90, 30, 30)); c.rect(6, 60, 55, 63, (150, 50, 44)); c.rect(6, 60, 55, 60, (190, 80, 70))
    for x in range(12, 50, 8):
        c.rect(x, 61, x + 4, 62, GOLD)
    cyl(c, 22, 42, 39, 51, (150, 116, 60)); c.rect(20, 40, 41, 41, (190, 150, 80)); c.rect(20, 40, 41, 40, (230, 196, 120))
    for x in range(24, 38, 4):
        c.set(x, 46, (110, 80, 40))
    for i, x in enumerate((26, 30, 34)):
        c.rect(x, 29, x, 39, (150, 70, 60)); c.set(x, 28, (255, 150, 70) if (t + i) % 2 else (255, 90, 40)); c.set(x, 27, (255, 220, 160) if (t + i) % 2 else (200, 90, 50))
    smoke(c, 30, 24, t, 5, (230, 226, 222), .4, 2.8, 6)
    for x in (10, 46):
        c.ellipse(x + 1, 50, 4.6, 1.8, (220, 210, 200)); c.ellipse(x + 1, 49.5, 3.6, 1, (240, 234, 226))
        ball(c, x - 1, 46.5, 2.4, 2.4, (240, 150, 60)); ball(c, x + 3, 46.5, 2.4, 2.4, (240, 190, 80)); ball(c, x + 1, 43.5, 2.2, 2.2, (230, 90, 60))
    bevel(c, 12, 12, 49, 25, (40, 30, 30)); c.rect(14, 14, 47, 23, (190, 40, 40)); c.rect(14, 14, 47, 14, (220, 70, 60))
    for x in range(18, 44, 6):
        c.rect(x, 16, x + 2, 21, GOLD); c.set(x, 16, (255, 240, 170))


# ======================================================================= BIG: wuxia / east
def b_medcabinet(c, t, wood=(110, 60, 40)):
    grain(c, 2, 8, 63, 75, wood, 2, horiz=False); c.rect(2, 8, 63, 9, hi(wood, .4)); c.rect(62, 10, 63, 75, dk(wood, .35))
    for y in range(12, 68, 10):
        for x in range(6, 60, 10):
            inset(c, x, y, x + 7, y + 7, dk(wood, .18), .4)
            c.rect(x + 2, y + 2, x + 5, y + 2, (236, 220, 180)); c.set(x + 3, y + 3, (60, 40, 30)); c.set(x + 4, y + 3, (60, 40, 30))   # paper label
            ring(c, x + 3.5, y + 5.5, 1, GOLD); c.set(x + 3, y + 5, (255, 236, 150))
    grain(c, 2, 70, 63, 75, dk(wood, .4), 5); c.rect(2, 70, 63, 70, dk(wood, .2))
    for x in (12, 32, 52):                                        # porcelain jars on top
        ball(c, x, 4.5, 4, 3.4, (100, 140, 160)); c.rect(x - 2, 0, x + 2, 1, (180, 60, 50)); c.rect(x - 1, 2, x + 1, 2, (60, 90, 110))
        c.rect(x - 3, 4, x + 3, 4, (220, 236, 240))


def b_teatable(c, t):
    grain(c, 8, 62, 57, 65, (96, 50, 40), 3); c.rect(8, 62, 57, 62, (150, 86, 66)); c.rect(8, 65, 57, 65, (60, 30, 24))
    for lx in (12, 50):
        cyl(c, lx, 66, lx + 3, 73, (70, 36, 30)); c.rect(lx - 1, 72, lx + 4, 73, (70, 36, 30)); c.rect(lx - 1, 72, lx + 4, 72, (110, 60, 46))
    ball(c, 30, 57, 6, 4.4, (120, 90, 70)); c.rect(26, 52, 34, 52, (150, 116, 90)); c.rect(28, 51, 32, 51, (170, 136, 100)); c.set(30, 50, (190, 150, 110))
    c.line(36, 56, 41, 54, (120, 90, 70), 2); ring(c, 23, 57, 2.6, (100, 72, 56), math.pi * .5, math.pi * 1.5)
    smoke(c, 41, 52, t, 3, (240, 240, 240), .4, 2, 4)
    for x in (16, 46):
        c.rect(x, 58, x + 3, 61, (220, 226, 220)); c.rect(x, 58, x + 3, 58, (250, 252, 250)); c.rect(x + 3, 59, x + 3, 61, (180, 186, 180)); c.set(x + 1, 59, (120, 160, 110))
    for x in (0, 52):
        ball(c, x + 6, 72, 7.6, 3.4, (150, 50, 50)); c.ellipse(x + 6, 70.5, 5, 1.4, (190, 80, 70)); c.set(x + 6, 72, (110, 34, 34))
    c.rect(14, 6, 45, 7, (60, 40, 30)); c.rect(14, 46, 45, 47, (60, 40, 30)); c.rect(13, 6, 14, 7, (90, 60, 40)); c.rect(45, 46, 46, 47, (90, 60, 40))
    c.rect(16, 8, 43, 45, (236, 226, 200))
    for y in range(8, 46, 2):
        c.rect(43, y, 43, y, (214, 202, 176))
    c.ellipse(16.5, 6.5, 2, 1.6, (90, 60, 40)); c.ellipse(43.5, 6.5, 2, 1.6, (90, 60, 40))
    for i, (x, y, h) in enumerate(((22, 12, 12), (30, 14, 18), (38, 12, 10), (24, 30, 10), (34, 36, 6))):   # calligraphy
        c.rect(x, y, x + 1, y + h, (30, 26, 30)); c.rect(x - 2, y + 2, x + 3, y + 2, (30, 26, 30)); c.set(x + 2, y + h // 2, (30, 26, 30))
        c.line(x - 1, y + h - 2, x - 3, y + h, (30, 26, 30)); c.set(x + 3, y + h - 1, (60, 50, 54))
    c.rect(38, 38, 41, 41, (190, 40, 40)); c.set(39, 39, (240, 120, 110))


def b_screen(c, t, frame=(60, 36, 30), paper=(226, 214, 180), kind='mountain'):
    for i in range(4):
        x0 = 2 + i * 16; off = (i % 2) * 4
        lit = i % 2 == 0
        c.rect(x0, 16 + off, x0 + 15, 75, frame); c.rect(x0, 16 + off, x0 + 15, 16 + off, hi(frame, .35))
        c.rect(x0 + 15, 16 + off, x0 + 15, 75, dk(frame, .35))
        pp = paper if lit else dk(paper, .1)
        c.rect(x0 + 2, 18 + off, x0 + 13, 68, pp)
        c.rect(x0 + 2, 69, x0 + 13, 73, dk(frame, .15)); c.rect(x0 + 2, 69, x0 + 13, 69, hi(frame, .2))
        if kind == 'mountain':
            c.poly([(x0 + 2, 60), (x0 + 7, 36 + off * 2), (x0 + 13, 60)], (120, 140, 140) if lit else (108, 126, 126))
            c.poly([(x0 + 7, 36 + off * 2), (x0 + 13, 60), (x0 + 9, 60)], (96, 116, 116))
            c.poly([(x0 + 5.5, 41 + off * 2), (x0 + 7, 36 + off * 2), (x0 + 9, 41 + off * 2)], (240, 240, 236))
            for y in range(62, 68):
                c.rect(x0 + 2, y, x0 + 13, y, (150, 170, 170) if y % 2 else (170, 188, 186))
            if i == 2:
                ball(c, x0 + 9, 27 + off, 2.4, 2.4, (200, 70, 60))
            c.line(x0 + 3, 30 + off, x0 + 6, 29 + off, (60, 60, 70)); c.line(x0 + 6, 29 + off, x0 + 8, 30 + off, (60, 60, 70))
        elif kind == 'crane':
            c.line(x0 + 4, 64, x0 + 8, 34 + off, (60, 90, 60), 2)
            for k in range(3):
                c.line(x0 + 8, 34 + off + k * 8, x0 + 12, 31 + off + k * 8, (80, 120, 80))
            ball(c, x0 + 8, 40 + i * 2, 3.4, 2.2, (250, 250, 250)); c.line(x0 + 5, 40 + i * 2, x0 + 11, 38 + i * 2, (60, 60, 70))
            c.rect(x0 + 10, 37 + i * 2, x0 + 11, 37 + i * 2, (200, 40, 40)); c.line(x0 + 7, 42 + i * 2, x0 + 7, 48 + i * 2, (60, 60, 70))
        else:
            for y in range(24 + off, 66, 8):
                c.rect(x0 + 4, y, x0 + 11, y + 1, K1)
            c.rect(x0 + 6, 20 + off, x0 + 9, 66, K3); c.rect(x0 + 7, 22 + off, x0 + 8, 64, K1)
        for hy in (30, 60):                                       # hinges
            c.rect(x0 + 15, hy, x0 + 16, hy + 2, GOLD)


def b_drum(c, t):
    for px_ in (8, 52):
        cyl(c, px_, 24, px_ + 5, 75, (110, 40, 36))
    grain(c, 6, 22, 59, 27, (140, 56, 46), 1); c.rect(6, 22, 59, 22, (190, 90, 70)); c.rect(4, 74, 61, 75, (80, 30, 28))
    cyl(c, 10, 28, 55, 67, (150, 40, 40), lit=.35)                 # drum body seen from the side behind the head
    ball(c, 32.5, 48, 20, 20, (150, 40, 40)); c.ellipse(32.5, 48, 16.4, 16.4, (226, 212, 180))
    c.ellipse(32.5, 48, 16.4, 16.4, (206, 190, 156), cond=lambda x, y: (x - 30) ** 2 + (y - 45) ** 2 > 230)
    c.ellipse(29, 44, 7, 6, (240, 232, 206))
    ring(c, 32.5, 48, 20, GOLD); ring(c, 32.5, 48, 19.4, dk(GOLD, .3)); ring(c, 32.5, 48, 16.6, (120, 30, 30))
    k = t % 2
    c.ellipse(32.5, 48, 4 + k, 4 + k, (214, 200, 168)); ring(c, 32.5, 48, 4 + k, (196, 180, 150))
    for a in range(0, 360, 20):                                   # brass tacks
        c.set(32.5 + math.cos(math.radians(a)) * 18, 48 + math.sin(math.radians(a)) * 18, (255, 230, 150))
    for a in (-45, 45, 135, 225):
        ring(c, 32.5 + math.cos(math.radians(a)) * 21, 48 + math.sin(math.radians(a)) * 21, 1.6, GOLD)


def b_gong(c, t):
    for px_ in (6, 54):
        cyl(c, px_, 12, px_ + 5, 75, (70, 44, 34))
    grain(c, 4, 12, 61, 17, (96, 60, 44), 2); c.rect(4, 12, 61, 12, (140, 92, 66)); c.rect(2, 74, 63, 75, (56, 36, 28))
    c.poly([(2, 10), (8, 10), (8, 15), (2, 15)], (110, 70, 50)); c.poly([(57, 10), (63, 10), (63, 15), (57, 15)], (110, 70, 50))
    c.rect(1, 9, 9, 10, (150, 100, 66)); c.rect(56, 9, 64, 10, (150, 100, 66))
    s = SW[t] * 1
    c.line(22, 17, 22 + s, 25, (60, 50, 40)); c.line(43, 17, 43 + s, 25, (60, 50, 40))
    ball(c, 32.5 + s, 43, 18, 18, (200, 160, 66), amb=1.)
    ring(c, 32.5 + s, 43, 18, (130, 100, 40)); ring(c, 32.5 + s, 43, 17.3, (160, 124, 50)); ring(c, 32.5 + s, 43, 14, (226, 190, 90))
    ball(c, 32.5 + s, 43, 6, 6, (170, 132, 50)); ring(c, 32.5 + s, 43, 6, (120, 90, 34))
    for a in (200, 215, 230):
        c.set(32.5 + s + math.cos(math.radians(a)) * 11, 43 + math.sin(math.radians(a)) * 11, (255, 240, 180))
    c.set(30 + s, 40, (255, 236, 160)); c.set(31 + s, 40, (255, 236, 160))


def b_dummy(c, t):
    """Training dummies + staff rack (sect training hall / barracks)."""
    for x0 in (12, 44):
        cyl(c, x0, 28, x0 + 5, 75, (130, 96, 64)); c.rect(x0 - 4, 74, x0 + 9, 75, (90, 64, 44)); c.rect(x0 - 4, 74, x0 + 9, 74, (130, 96, 64))
        for y in (40, 52):
            c.rect(x0 - 1, y, x0 + 6, y + 1, (100, 72, 46))         # rope wraps
        for y, s in ((36, -1), (46, 1), (56, -1)):
            cyl(c, x0 + (-11 if s < 0 else 5), y, x0 + (0 if s < 0 else 16), y + 2, (150, 112, 76), horiz=True)
            c.set(x0 + (-11 if s < 0 else 16), y + 1, (110, 80, 54))
        ball(c, x0 + 2.5, 23, 5, 5, (190, 160, 110)); c.rect(x0 - 1, 21, x0 + 6, 22, (180, 40, 40)); c.rect(x0 + 6, 22, x0 + 8, 24, (180, 40, 40))
    for i, x in enumerate((25, 31, 37)):
        cyl(c, x, 12, x + 1, 73, (150, 120, 84)); c.rect(x, 12, x + 1, 16, (200, 40, 50)); c.set(x, 12, (240, 90, 90))
    for y in (32, 60):
        grain(c, 21, y, 41, y + 1, (96, 64, 44), y); c.rect(21, y, 41, y, (140, 98, 66))


def b_masterseats(c, t, wood=(96, 50, 40)):
    for x0 in (4, 40):
        grain(c, x0, 36, x0 + 19, 60, wood, x0, horiz=False); c.rect(x0, 36, x0 + 19, 37, hi(wood, .4)); c.rect(x0 + 18, 38, x0 + 19, 60, dk(wood, .35))
        inset(c, x0 + 4, 40, x0 + 15, 54, dk(wood, .3), .35)
        for k in range(3):                                        # carved lattice in the back panel
            c.rect(x0 + 6, 43 + k * 4, x0 + 13, 43 + k * 4, dk(wood, .45))
        c.rect(x0 + 9, 41, x0 + 10, 53, dk(wood, .45))
        bevel(c, x0 - 2, 56, x0 + 21, 61, hi(wood, .2), .35)
        cyl(c, x0, 62, x0 + 3, 75, wood); cyl(c, x0 + 16, 62, x0 + 19, 75, wood)
        c.rect(x0 + 4, 52, x0 + 15, 55, K1); c.rect(x0 + 4, 52, x0 + 15, 52, K2)
        c.rect(x0 - 2, 34, x0 + 1, 35, hi(wood, .3)); c.rect(x0 + 18, 34, x0 + 21, 35, hi(wood, .3))
    bevel(c, 26, 54, 37, 57, hi(wood, .15)); cyl(c, 30, 58, 33, 75, wood); c.rect(27, 74, 36, 75, dk(wood, .2))
    c.rect(28, 48, 35, 53, (220, 226, 220)); c.rect(28, 48, 35, 48, (250, 252, 250)); c.rect(35, 49, 35, 53, (180, 186, 180)); c.set(31, 47, (120, 160, 120)); c.set(32, 46, (120, 160, 120))


# ======================================================================= BIG: modern
def chair(c, x0, col=(40, 44, 56)):
    """Office chair seen from behind-left: back, seat, gas lift, five-star base on the floor line."""
    bevel(c, x0 + 2, 50, x0 + 9, 61, mix(col, (255, 255, 255), .08), .3); c.rect(x0 + 3, 51, x0 + 3, 59, hi(col, .25))
    bevel(c, x0, 60, x0 + 11, 63, col, .3); c.rect(x0 + 5, 64, x0 + 6, 71, (90, 92, 100)); c.rect(x0 + 5, 64, x0 + 5, 71, (150, 152, 160))
    c.rect(x0, 72, x0 + 11, 73, (30, 30, 36)); c.set(x0, 74, (20, 20, 24)); c.set(x0 + 11, 74, (20, 20, 24)); c.set(x0 + 5, 74, (20, 20, 24))


def b_officedesk(c, t, kind='monitor'):
    bevel(c, 2, 56, 41, 59, (210, 200, 180), .3); c.rect(2, 56, 41, 56, (236, 230, 214))
    c.rect(2, 60, 41, 75, (150, 140, 124)); c.rect(40, 60, 41, 75, (120, 112, 98))
    for y in (61, 66, 71):
        inset(c, 4, y, 19, y + 4, (140, 130, 114), .3); c.rect(10, y + 2, 13, y + 2, (90, 86, 80))
    c.rect(20, 60, 39, 75, (90, 84, 74)); c.rect(20, 60, 39, 61, (70, 66, 58))
    if kind == 'monitor':
        screen(c, t, 14, 40, 31, 50)
        c.rect(21, 53, 24, 55, (30, 32, 38)); c.rect(18, 55, 27, 55, (44, 46, 54))
        c.rect(8, 54, 19, 55, (60, 60, 70)); c.rect(8, 54, 19, 54, (100, 100, 112))
        for x in range(9, 19, 2):
            c.set(x, 55, (90, 90, 100))
        c.rect(30, 52, 33, 55, (240, 240, 240)); c.rect(33, 53, 34, 54, (240, 240, 240)); c.rect(31, 53, 32, 53, (110, 70, 40))   # coffee mug
    else:                                                         # paper stacks + desk lamp + phone
        for x, h in ((6, 8), (16, 12), (28, 6)):
            c.rect(x, 56 - h, x + 8, 55, (236, 232, 220))
            for y in range(56 - h, 56, 2):
                c.rect(x, y, x + 8, y, (196, 192, 182))
            c.rect(x + 8, 56 - h, x + 8, 55, (180, 176, 166))
        glow(c, 34, 46, 12, '#ffe0a0', .3); c.poly([(29, 44), (39, 44), (37, 40), (31, 40)], (50, 110, 70)); c.rect(30, 44, 38, 44, (255, 236, 170))
        c.rect(34, 45, 34, 55, (60, 60, 60)); c.rect(32, 55, 36, 55, (40, 40, 40))
    chair(c, 46, (40, 44, 56))


def b_cabinets(c, t, cooler=True):
    for x0 in (2, 22):
        bevel(c, x0, 44, x0 + 17, 75, (120, 130, 140), .3)
        for y in (46, 56, 66):
            inset(c, x0 + 2, y, x0 + 15, y + 7, (112, 122, 132), .3)
            c.rect(x0 + 6, y + 2, x0 + 11, y + 3, (60, 64, 70)); c.rect(x0 + 6, y + 2, x0 + 11, y + 2, (170, 176, 186))
            c.rect(x0 + 7, y + 5, x0 + 10, y + 5, (236, 232, 220))
    c.rect(6, 37, 11, 43, (240, 240, 236)); c.rect(11, 38, 13, 41, (240, 240, 236)); c.rect(6, 37, 11, 37, (255, 255, 255)); c.rect(7, 38, 10, 38, (110, 70, 40))
    smoke(c, 8, 34, t, 3, (240, 240, 245), .45, 2, 4)
    if cooler:
        bevel(c, 46, 48, 57, 75, (220, 222, 226), .25); c.rect(48, 58, 55, 62, (60, 64, 70)); c.rect(49, 59, 50, 60, (60, 120, 200)); c.rect(53, 59, 54, 60, (200, 60, 60))
        cyl(c, 47, 32, 56, 47, (150, 200, 240)); c.rect(48, 31, 55, 31, (190, 226, 250)); c.rect(50, 30, 53, 30, (120, 170, 210))
        c.set(51, 46 - t * 3, (230, 245, 255)); c.set(53, 44 - (t + 2) % 4 * 3, (230, 245, 255)); c.set(50, 45 - (t + 1) % 4 * 3, (200, 230, 250))
    else:
        bevel(c, 44, 12, 67, 39, (230, 232, 236), .2); c.rect(44, 12, 67, 13, (150, 154, 162)); c.rect(46, 14, 65, 37, (244, 246, 248))
        for i, y in enumerate(range(18, 36, 5)):
            c.rect(48, y, 48 + (y * 5) % 14 + 2, y + 1, (60, 110, 200) if i % 2 else (200, 70, 70))
            c.rect(48, y + 2, 48 + (y * 3) % 10 + 1, y + 2, (150, 150, 160))
        c.line(56, 28, 62, 22, (200, 70, 70)); ring(c, 60, 32, 2, (60, 110, 200))
        c.rect(44, 40, 67, 40, (150, 154, 162)); c.rect(48, 39, 54, 39, (60, 60, 70))


def b_sofa(c, t, col=(110, 90, 140), pic=(120, 160, 140)):
    bevel(c, 16, 16, 37, 31, (60, 50, 40), .3); c.rect(18, 18, 35, 29, pic)
    grad(c, 18, 24, [pic, hi(pic, .3)], 18, 35); c.rect(18, 25, 35, 29, dk(pic, .2)); ball(c, 26, 23, 3, 2.4, (240, 210, 120))
    c.poly([(18, 29), (24, 24), (30, 29)], dk(pic, .35))
    rp = ramp(col)
    c.rect(4, 50, 48, 64, rp[2]); c.rect(4, 50, 48, 51, rp[3])
    for x in (18, 34):
        c.rect(x, 52, x, 63, rp[1])
    for bx in (11, 26, 41):                                       # tufted buttons
        c.set(bx, 56, rp[0])
    bevel(c, 2, 62, 50, 72, rp[2], .3); c.rect(8, 62, 24, 62, rp[4]); c.rect(28, 62, 44, 62, rp[4]); c.rect(26, 63, 26, 70, rp[1])
    for ax in (0, 46):
        cyl(c, ax, 56, ax + 5, 72, col); c.rect(ax, 56, ax + 5, 56, rp[4])
    c.rect(4, 73, 6, 75, (60, 44, 30)); c.rect(46, 73, 48, 75, (60, 44, 30))
    bevel(c, 12, 54, 19, 61, (230, 180, 90), .3); c.set(15, 57, (200, 150, 70))
    glow(c, 58, 32, 24 + t % 2, '#ffd890', .5)
    c.poly([(52, 36), (65, 36), (62, 28), (55, 28)], (240, 220, 180)); c.line(55, 28, 52, 36, (255, 244, 220)); c.rect(52, 36, 65, 36, (210, 190, 150))
    c.rect(58, 37, 59, 73, (60, 56, 50)); c.rect(58, 37, 58, 73, (100, 96, 90)); c.rect(54, 74, 63, 75, (60, 56, 50))


def b_tv(c, t):
    tvc = ((80, 140, 200), (110, 170, 220), (70, 120, 190), (130, 120, 200))[t]
    grain(c, 6, 64, 55, 75, (90, 66, 46), 2); c.rect(6, 64, 55, 64, (136, 104, 74)); c.rect(54, 65, 55, 75, (60, 44, 30))
    for x in (10, 32):
        inset(c, x, 67, x + 17, 73, (76, 56, 40), .35); c.rect(x + 8, 69, x + 9, 69, (160, 130, 80))
    glow(c, 30, 50, 28, tvc, .2)
    c.rect(12, 38, 49, 61, (20, 20, 24)); c.rect(12, 38, 49, 38, (50, 50, 58))
    c.rect(14, 40, 47, 59, tvc)
    c.rect(14, 52, 47, 59, mix(tvc, (40, 60, 40), .5)); c.poly([(14, 52), (24, 46), (34, 52)], mix(tvc, (60, 50, 90), .45))
    for y in range(41, 59, 2):
        c.rect(14, y, 47, y, mix(tvc, (0, 0, 0), .08))
    c.rect(15, 41, 17, 41, hi(tvc, .5)); c.set(15, 42, hi(tvc, .5))
    c.rect(26, 62, 35, 63, (20, 20, 24))
    c.rect(26, 34, 26, 37, (60, 60, 66)); c.line(26, 34, 21, 28, (90, 90, 96)); c.line(26, 34, 32, 27, (90, 90, 96))
    bevel(c, 58, 64, 65, 75, (170, 90, 60), .3)                   # potted plant
    for dx, dy, r in ((0, -6, 3), (-4, -10, 2.6), (4, -12, 2.8), (0, -16, 2.4), (-2, -20, 2)):
        ball(c, 61.5 + dx, 64 + dy, r * 1.4, r, (70, 140, 80))


def b_bed(c, t, kind='single', sheet=(110, 160, 210)):
    if kind == 'hospital':
        c.rect(0, 6, 63, 7, (160, 170, 176)); c.rect(0, 6, 63, 6, (200, 206, 212))
        for x in range(52, 64):                                   # privacy curtain
            c.rect(x, 8, x, 67, (150, 200, 216) if x % 4 < 2 else (120, 170, 196))
        for x in range(52, 64, 4):
            c.set(x, 8, (90, 96, 104))
        c.rect(2, 56, 50, 61, (240, 244, 246)); c.rect(2, 60, 50, 64, sheet); c.rect(2, 60, 50, 60, hi(sheet, .3)); c.rect(2, 65, 50, 68, (170, 176, 184))
        c.rect(46, 44, 50, 68, (170, 176, 184)); c.rect(46, 44, 50, 44, (220, 224, 230)); bevel(c, 30, 52, 42, 56, (255, 255, 255), .15)
        c.rect(4, 69, 5, 75, (90, 96, 104)); c.rect(47, 69, 48, 75, (90, 96, 104)); c.rect(2, 74, 7, 75, (40, 40, 46)); c.rect(45, 74, 50, 75, (40, 40, 46))
        bevel(c, 2, 24, 23, 41, (40, 44, 50), .3); c.rect(4, 26, 21, 39, (16, 30, 26))
        for y in range(27, 39, 3):
            c.rect(4, y, 21, y, (24, 44, 38))
        beat = [0, 0, 0, 0, -2, 4, -6, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
        for i in range(17):
            yy = 32 + beat[(i - t * 4) % 18]
            c.set(4 + i, yy, (90, 255, 140) if i == (t * 4 + 8) % 18 else (40, 180, 90))
            if i and abs(beat[(i - t * 4) % 18] - beat[(i - 1 - t * 4) % 18]) > 1:
                c.line(4 + i, yy, 3 + i, 32 + beat[(i - 1 - t * 4) % 18], (40, 180, 90))
        c.rect(5, 37, 9, 37, (255, 200, 80)); c.rect(14, 37, 18, 37, (90, 200, 255))
        c.rect(12, 42, 13, 55, (90, 96, 104))
        c.rect(58, 16, 59, 75, (150, 156, 164)); c.rect(54, 16, 63, 16, (150, 156, 164)); c.rect(55, 74, 62, 75, (90, 96, 104))   # IV stand
        cyl(c, 60, 18, 63, 27, (220, 236, 240)); c.rect(61, 22, 62, 26, (190, 220, 236)); c.set(61, 28 + t * 2, (180, 220, 240))
    elif kind == 'poster':                                        # four-poster (mansion / noble)
        for x in (2, 60):
            cyl(c, x, 8, x + 3, 75, (80, 50, 36)); ball(c, x + 1.5, 7, 2.4, 2, (110, 74, 50))
        c.rect(0, 6, 65, 10, (120, 30, 50)); c.rect(0, 10, 65, 11, GOLD); c.rect(0, 6, 65, 6, (160, 50, 70))
        for x in range(4, 60):                                    # valance scallops + side drapes
            c.rect(x, 12, x, 16 + (3 if x % 8 < 4 else 0), (140, 40, 60) if x % 8 < 6 else (110, 28, 46))
        for x in range(6, 10):
            c.rect(x, 12, x, 60 - (x - 6) * 3, (130, 36, 56) if x % 2 else (100, 26, 44))
        bevel(c, 4, 40, 11, 63, (96, 60, 42), .35); inset(c, 6, 44, 9, 58, (80, 48, 32), .3)
        c.rect(4, 52, 59, 62, (230, 224, 214)); c.rect(4, 52, 59, 52, (250, 248, 240))
        c.rect(20, 54, 59, 64, (140, 40, 60)); c.rect(20, 54, 59, 55, (180, 60, 80))
        for x in range(24, 59, 8):
            c.set(x, 59, GOLD)
        ball(c, 15, 52, 5, 2.6, (250, 250, 246)); grain(c, 4, 64, 59, 68, (96, 60, 42), 2); c.rect(4, 64, 59, 64, (140, 92, 64))
    elif kind == 'bunk':
        for x in (4, 56):
            cyl(c, x, 16, x + 3, 75, (90, 80, 70))
        for y in (32, 60):
            bevel(c, 4, y, 59, y + 3, (110, 96, 80), .3)
            c.rect(8, y - 6, 55, y - 1, sheet); c.rect(8, y - 6, 55, y - 6, hi(sheet, .3))
            for x in range(14, 54, 10):
                c.set(x, y - 3, dk(sheet, .2)); c.set(x + 1, y - 2, dk(sheet, .2))
            bevel(c, 8, y - 9, 19, y - 5, (230, 226, 214), .2); c.rect(8, y - 2, 55, y - 1, dk(sheet, .3))
        for y in range(38, 60, 6):
            c.rect(52, y, 59, y + 1, (90, 80, 70)); c.rect(52, y, 59, y, (130, 118, 104))
    else:
        grain(c, 2, 40, 9, 75, (120, 84, 56), 1, horiz=False); c.rect(2, 40, 9, 41, hi((120, 84, 56), .35)); inset(c, 4, 44, 7, 60, (100, 68, 44), .3)
        c.rect(8, 56, 61, 63, (236, 232, 222)); c.rect(8, 56, 61, 56, (250, 248, 244))
        c.rect(22, 58, 61, 66, sheet); c.rect(22, 58, 61, 59, hi(sheet, .3)); c.rect(22, 66, 61, 66, dk(sheet, .3))
        for x in range(28, 60, 8):
            c.line(x, 60, x + 4, 65, dk(sheet, .14))
        ball(c, 15, 53.5, 6, 3, (250, 250, 246)); c.rect(10, 56, 20, 56, (220, 220, 214))
        grain(c, 8, 67, 61, 71, (96, 66, 44), 4); c.rect(8, 67, 61, 67, (140, 100, 70))
        cyl(c, 10, 72, 11, 75, (70, 48, 32)); cyl(c, 58, 72, 59, 75, (70, 48, 32))
        bevel(c, 52, 48, 67, 55, (130, 92, 60), .3); inset(c, 54, 51, 65, 54, (110, 76, 50), .3); c.rect(59, 52, 60, 52, GOLD)
        glow(c, 59, 40, 14, '#ffd890', .35); c.rect(58, 42, 59, 47, (90, 80, 70)); c.rect(56, 47, 61, 47, (90, 80, 70))
        c.poly([(54, 41), (63, 41), (61, 34), (56, 34)], (240, 220, 180)); c.line(56, 34, 54, 41, (255, 246, 226))


def b_door(c, t, col=(196, 214, 222), frame=(170, 190, 200), win=(150, 190, 220), sign=(60, 140, 120)):
    c.rect(8, 12, 37, 75, frame); c.rect(8, 12, 37, 12, hi(frame, .3)); c.rect(36, 13, 37, 75, dk(frame, .3)); c.rect(8, 13, 9, 75, hi(frame, .15))
    c.rect(10, 14, 35, 75, col); c.rect(10, 14, 10, 75, hi(col, .3)); c.rect(35, 14, 35, 75, dk(col, .2))
    inset(c, 13, 44, 32, 70, col, .2)
    if win:
        c.rect(15, 19, 30, 34, dk(frame, .2)); grad(c, 20, 33, [hi(win, .3), win], 16, 29)
        c.line(17, 31, 22, 21, hi(win, .5)); c.rect(16, 26, 29, 26, dk(frame, .2))
    c.rect(30, 44, 33, 45, (120, 130, 140)); c.rect(30, 44, 33, 44, (200, 206, 214)); c.rect(31, 46, 32, 48, (90, 96, 104))
    c.rect(10, 74, 35, 75, dk(col, .35))
    if sign:
        bevel(c, 44, 12, 65, 25, sign, .3); c.rect(52, 14, 57, 23, (255, 255, 255)); c.rect(48, 16, 61, 21, (255, 255, 255))
        c.rect(53, 15, 56, 22, sign if sign == (60, 140, 120) else (255, 255, 255))
        if sign == (60, 140, 120):
            c.rect(52, 14, 57, 23, (255, 255, 255)); c.rect(48, 16, 61, 21, (255, 255, 255))
        c.rect(53, 10, 54, 11, (120, 126, 136)); c.rect(57, 10, 58, 11, (120, 126, 136))


def b_cell(c, t, back=(60, 64, 72), bar=(140, 146, 156), cot=True):
    c.rect(148, 6, 191, 75, back)
    for y in range(10, 74, 8):                                    # block wall inside the cell
        c.rect(148, y, 191, y, dk(back, .2))
        for x in range(150 + (y // 8 % 2) * 8, 192, 16):
            c.rect(x, y + 1, x, y + 7, dk(back, .2))
    if cot:
        c.rect(160, 28, 185, 41, hi(back, .12)); c.rect(160, 28, 185, 28, hi(back, .25)); c.rect(162, 30, 183, 39, dk(back, .1))   # high window slot
        for x in range(164, 182, 4):
            c.rect(x, 30, x, 39, dk(back, .4))
        bevel(c, 156, 58, 187, 62, (110, 100, 90), .3); c.rect(158, 56, 168, 58, (200, 196, 186)); c.rect(156, 63, 187, 64, (70, 64, 60))
        for x in (158, 185):
            c.rect(x, 65, x + 1, 75, (70, 64, 60))
        c.rect(172, 68, 179, 75, (150, 150, 156)); c.rect(172, 68, 179, 68, (190, 190, 196))
    for x in range(148, 192, 6):
        cyl(c, x, 6, x + 1, 75, bar); c.set(x, 6, hi(bar, .5))
    for y in (6, 40):
        c.rect(148, y, 191, y + 2, dk(bar, .12)); c.rect(148, y, 191, y, hi(bar, .3))
    c.rect(146, 6, 147, 75, dk(back, .3)); bevel(c, 152, 42, 157, 49, dk(bar, .4), .3); c.rect(154, 45, 155, 46, (20, 20, 24))


def b_policedesk(c, t):
    bevel(c, 2, 54, 41, 59, (120, 96, 70), .3); grain(c, 4, 60, 39, 75, (100, 80, 60), 1, horiz=False); c.rect(38, 60, 39, 75, (76, 60, 44))
    for y in (61, 68):
        inset(c, 6, y, 19, y + 5, (90, 72, 54), .3); c.rect(11, y + 2, 14, y + 2, (150, 130, 90))
    screen(c, t, 10, 38, 23, 48, (60, 110, 120), (170, 220, 220), (40, 40, 46)); c.rect(15, 51, 18, 53, (40, 40, 46)); c.rect(12, 53, 21, 53, (50, 50, 58))
    bevel(c, 28, 49, 37, 53, (30, 30, 34)); c.rect(30, 48, 35, 48, (50, 50, 58)); c.set(36, 48, (255, 60, 60) if t in (0, 1) else (90, 30, 30)); c.set(36, 47, (255, 140, 140) if t in (0, 1) else (90, 30, 30))
    glow(c, 32, 44, 12, '#ffe0a0', .3); c.poly([(27, 44), (37, 44), (35, 40), (29, 40)], (50, 110, 70)); c.rect(32, 45, 32, 48, (60, 60, 60))
    bevel(c, 44, 10, 69, 39, (160, 120, 80), .3)                  # cork board with suspects
    for y in range(13, 38, 3):
        for x in range(46, 68, 3):
            c.set(x + (y % 2), y, (146, 108, 70))
    for i, (px_, py) in enumerate(((46, 14), (58, 16), (50, 26))):
        c.rect(px_, py, px_ + 8, py + 9, (236, 230, 210)); c.rect(px_ + 8, py + 1, px_ + 8, py + 9, (200, 194, 176))
        ball(c, px_ + 4, py + 3.6, 2, 2.2, (70, 70, 80)); c.rect(px_ + 2, py + 6, px_ + 6, py + 8, (70, 70, 80))
        c.set(px_ + 4, py, (200, 40, 40))
    c.line(50, 14, 62, 16, (200, 40, 40)); c.line(62, 16, 54, 26, (200, 40, 40))
    c.rect(62, 30, 67, 36, (250, 226, 150))


def b_speakers(c, t):
    for x0, y0, w in ((2, 36, 24), (30, 48, 20)):
        bevel(c, x0, y0, x0 + w, 75, (24, 22, 30), .35); c.rect(x0 + 1, y0 + 1, x0 + w - 1, y0 + 1, (50, 48, 60))
        for cy, rr in ((y0 + 9, w * .22), (y0 + 25, w * .34)):
            if cy + rr < 74:
                k = (t % 2) * .6
                ball(c, x0 + w / 2, cy, rr + 1.5 + k, rr + 1.5 + k, (56, 54, 66))
                c.ellipse(x0 + w / 2, cy, rr * .9 + k, rr * .9 + k, (30, 28, 38)); ball(c, x0 + w / 2, cy, rr * .35, rr * .35, (70, 68, 80))
        for k in range(3):
            c.set(x0 + 2 + k * 2, 74, (60, 58, 70))
    for i in range(6):
        h = 4 + (i * 7 + t * 5) % 12
        col = ((255, 47, 160), (0, 220, 255))[i % 2]
        c.rect(54 + i * 2, 74 - h, 54 + i * 2, 74, col); c.set(54 + i * 2, 74 - h, hi(col, .5))
    c.rect(52, 75, 66, 75, (30, 28, 36))


def b_booth(c, t, col=(150, 40, 60)):
    rp = ramp(col)
    c.rect(0, 44, 61, 63, rp[2]); c.rect(0, 44, 61, 45, rp[3]); c.rect(0, 43, 61, 43, rp[4])
    for x in range(6, 60, 12):
        c.rect(x, 47, x, 61, rp[1]); c.rect(x + 1, 47, x + 1, 61, rp[3])
        c.set(x + 6, 54, rp[0])
    bevel(c, 0, 62, 61, 67, rp[3], .25); c.rect(0, 68, 61, 75, rp[0]); c.rect(0, 68, 61, 68, dk(col, .5))
    bevel(c, 16, 58, 45, 61, (60, 50, 60), .3); c.rect(16, 58, 45, 58, (120, 110, 120)); cyl(c, 29, 62, 32, 75, (40, 36, 44)); c.rect(24, 74, 37, 75, (40, 36, 44))
    glow(c, 30, 50, 12, '#ffb060', .35); c.rect(29, 52, 31, 57, (200, 190, 170)); c.set(30, 51, (255, 220, 140)); c.set(30, 50, (255, 250, 220))
    c.rect(20, 54, 23, 57, (120, 200, 220)); c.rect(20, 54, 23, 54, (190, 240, 250)); c.rect(38, 54, 41, 57, (220, 120, 160)); c.rect(38, 54, 41, 54, (250, 190, 210))
    c.line(22, 54, 24, 50, (240, 240, 240))


def b_ticket(c, t):
    bevel(c, 4, 16, 61, 75, (70, 90, 84), .3); c.rect(4, 16, 61, 19, (110, 136, 124)); c.rect(4, 16, 61, 16, (150, 176, 164))
    bevel(c, 8, 4, 57, 14, (30, 30, 36), .25)
    for x in range(12, 54, 2):
        if (x * 3 + t) % 5:
            c.set(x, 8, (255, 180, 60)); c.set(x, 10, (255, 180, 60) if x % 4 else (30, 30, 36))
    c.rect(12, 26, 53, 48, (40, 50, 48)); c.rect(13, 27, 52, 47, (190, 220, 226))
    c.line(15, 45, 22, 29, (230, 244, 248)); c.rect(32, 27, 33, 47, (70, 90, 84))
    ball(c, 22, 35, 3.6, 4.2, (60, 60, 80)); c.rect(17, 41, 27, 47, (60, 60, 80)); c.rect(19, 40, 25, 41, (70, 70, 92))
    for x in range(36, 51, 4):
        c.rect(x, 30, x + 2, 32, (150, 176, 180))
    bevel(c, 8, 50, 57, 53, (150, 150, 140), .3); c.rect(26, 52, 39, 53, (40, 40, 44))
    c.rect(40, 42, 47, 48, (230, 200, 60)); c.rect(40, 42, 47, 42, (255, 236, 140)); c.rect(41, 44, 46, 44, (160, 130, 40))
    for y in range(56, 74, 6):
        c.rect(8, y, 57, y, (60, 78, 72))
    cyl(c, 64, 40, 66, 75, (150, 40, 40)); c.rect(62, 38, 68, 39, GOLD); c.rect(62, 38, 68, 38, (255, 230, 140))


def b_fridge(c, t):
    bevel(c, 2, 16, 25, 75, (220, 224, 228), .2); c.rect(2, 40, 25, 41, (170, 176, 184)); c.rect(3, 17, 3, 74, (250, 252, 254))
    cyl(c, 20, 24, 21, 35, (150, 156, 164)); cyl(c, 20, 46, 21, 61, (150, 156, 164))
    c.rect(6, 20, 11, 25, (230, 200, 80)); c.rect(12, 26, 15, 29, (200, 80, 80)); c.rect(6, 30, 10, 33, (110, 170, 230))
    c.rect(4, 74, 24, 75, (90, 94, 100))
    bevel(c, 28, 54, 67, 59, (190, 186, 176), .25); c.rect(28, 54, 67, 54, (230, 226, 216))
    grain(c, 28, 60, 67, 75, (150, 110, 80), 2, horiz=False)
    for x in (30, 48):
        inset(c, x, 62, x + 15, 73, (130, 94, 66), .3); c.rect(x + 12, 66, x + 12, 68, STEEL)
    grain(c, 28, 16, 67, 33, (150, 110, 80), 4, horiz=False); c.rect(28, 33, 67, 33, (100, 72, 50))
    for x in (30, 48):
        inset(c, x, 18, x + 15, 31, (138, 100, 70), .3); c.rect(x + 12, 28, x + 12, 30, STEEL)
    c.rect(46, 16, 47, 33, (110, 80, 56))
    bevel(c, 34, 41, 45, 52, (60, 60, 66), .3); c.rect(36, 43, 43, 49, (255, 150, 60) if t % 2 else (200, 110, 50)); c.rect(36, 43, 43, 43, (60, 60, 66))
    for k in range(3):
        c.set(46, 44 + k * 2, (160, 160, 170))
    c.rect(54, 46, 61, 53, (236, 232, 220)); c.rect(54, 46, 61, 46, (255, 255, 250)); c.rect(56, 42, 59, 45, STEEL); c.rect(56, 42, 59, 42, (240, 244, 250))


def b_lockers(c, t, col=(90, 120, 150), n=5):
    w = 60 // n
    for i in range(n):
        x0 = 2 + i * w
        bevel(c, x0, 16, x0 + w - 1, 75, col if i % 2 else dk(col, .08), .3)
        for y in (21, 24, 27):
            c.rect(x0 + 2, y, x0 + w - 4, y, dk(col, .4)); c.rect(x0 + 2, y + 1, x0 + w - 4, y + 1, hi(col, .1))
        c.rect(x0 + w - 4, 44, x0 + w - 3, 51, STEEL); c.set(x0 + w - 4, 44, (240, 244, 250))
        c.rect(x0 + 2, 34, x0 + 6, 36, (236, 232, 220))
        c.rect(x0 + 1, 74, x0 + w - 2, 75, dk(col, .45))
    c.rect(2, 14, 1 + n * w, 15, hi(col, .3)); c.rect(2, 14, 1 + n * w, 14, hi(col, .5))


def b_blackboard(c, t, col=(40, 80, 60)):
    bevel(c, 2, 14, 67, 47, (150, 110, 70), .3); c.rect(4, 16, 65, 45, col)
    for y in range(16, 46):
        for x in range(4, 66):
            if n2(x, y, 3) < .07:
                c.set(x, y, hi(col, .08))
    for y, w in ((22, 40), (28, 28), (34, 48)):
        for x in range(8, 8 + w):
            if (x * 7 + y) % 5 and (x // 6) % 4 != 3:
                c.set(x, y, (220, 226, 220))
                if (x * 3) % 7 == 0:
                    c.set(x, y + 1, (220, 226, 220))
    ring(c, 52, 26, 6, hi(col, .3)); c.line(46, 26, 58, 26, hi(col, .3)); c.line(52, 20, 52, 32, hi(col, .3))
    bevel(c, 4, 46, 65, 47, (190, 150, 100)); c.rect(12, 45, 17, 45, (240, 240, 240)); c.rect(24, 45, 29, 45, (200, 90, 90))
    grain(c, 8, 58, 53, 61, (150, 110, 70), 3); c.rect(8, 58, 53, 58, (200, 160, 110)); cyl(c, 10, 62, 13, 75, (110, 80, 50)); cyl(c, 48, 62, 51, 75, (110, 80, 50))
    grain(c, 14, 62, 47, 68, (130, 96, 60), 6)
    ball(c, 42, 53, 4, 4, (70, 120, 150)); c.rect(42, 49, 42, 57, (150, 110, 70)); c.rect(40, 57, 44, 57, (150, 110, 70))
    c.rect(18, 54, 29, 57, (200, 60, 60)); c.rect(18, 54, 29, 54, (240, 110, 100)); c.rect(19, 52, 28, 53, (60, 120, 200))


def b_jukebox(c, t):
    arc = ((255, 200, 60), (0, 220, 255), (255, 47, 160), (140, 255, 120))
    cyl(c, 8, 28, 41, 75, (120, 40, 50)); ball(c, 24.5, 28, 16.5, 12, (120, 40, 50), cond=lambda x, y: y <= 28)
    for k, r_ in enumerate((16, 14.6)):
        ring(c, 24.5, 28, r_, arc[(t + k) % 4], math.pi, 2 * math.pi)
    for x in (10, 39):
        c.rect(x, 28, x + 1, 72, arc[t]); c.rect(x, 28, x, 72, hi(arc[t], .5))
    c.rect(13, 28, 36, 44, (240, 220, 150)); c.rect(13, 36, 36, 36, (150, 110, 60))
    for k in range(4):
        c.rect(15, 30 + k * 2 if k < 3 else 38, 23, 30 + k * 2 if k < 3 else 38, (200, 170, 100))
    ball(c, 30, 32, 4, 2.8, (30, 30, 36)); ring(c, 30, 32, 1, (200, 60, 60))
    c.rect(13, 50, 36, 66, (60, 20, 26))
    for y in range(52, 66, 3):
        c.rect(14, y, 35, y, GOLD); c.rect(14, y + 1, 35, y + 1, dk(GOLD, .4))
    c.rect(12, 72, 37, 75, (90, 30, 38)); c.rect(14, 46, 35, 47, (200, 190, 170))
    glow(c, 24, 36, 24, '#ffd080', .3)
    for x in (50, 62):                                            # bar stools
        c.ellipse(x, 60, 5.4, 2.4, (200, 50, 60)); c.ellipse(x, 59.5, 4, 1.2, (240, 100, 110)); cyl(c, x - 1, 62, x, 74, STEEL)
        c.rect(x - 4, 75, x + 4, 75, (120, 126, 136)); c.rect(x - 3, 68, x + 2, 68, (150, 156, 166))


def b_workbench(c, t):
    bevel(c, 4, 12, 65, 41, (190, 170, 130), .25)                 # pegboard
    for x in range(8, 64, 4):
        for y in range(15, 40, 4):
            c.set(x, y, (150, 132, 98))
    for i, x in enumerate(range(10, 62, 8)):
        y0 = 16 + i % 2 * 4
        if i % 2:
            c.rect(x, y0, x, 33, STEEL); c.rect(x, y0, x, y0 + 4, (240, 244, 250)); cyl(c, x - 2, y0 - 2, x + 2, y0 + 3, (60, 60, 70))
        else:
            c.rect(x - 1, y0 + 2, x + 1, 33, (200, 60, 50)); c.rect(x - 2, y0, x + 2, y0 + 2, (60, 60, 70)); c.set(x - 1, y0 + 2, (240, 110, 100))
    bevel(c, 2, 54, 67, 59, (150, 120, 84), .3); grain(c, 3, 55, 66, 58, (150, 120, 84), 2)
    c.rect(4, 60, 65, 75, (60, 90, 130)); c.rect(34, 60, 35, 75, (40, 60, 96)); c.rect(4, 60, 65, 60, (40, 60, 96))
    for y in (64, 70):
        c.rect(8, y, 30, y + 1, (90, 120, 160)); c.rect(38, y, 61, y + 1, (90, 120, 160)); c.rect(17, y + 2, 22, y + 2, (170, 176, 186)); c.rect(47, y + 2, 52, y + 2, (170, 176, 186))
    bevel(c, 8, 46, 23, 53, (200, 50, 50), .3); c.rect(12, 44, 19, 45, (60, 60, 66)); c.rect(8, 49, 23, 49, (150, 30, 30))
    bevel(c, 44, 44, 49, 53, (240, 200, 50), .3); c.rect(45, 42, 48, 43, (60, 60, 66))
    ball(c, 57, 49, 4.4, 4.4, (40, 40, 46)); ring(c, 57, 49, 2, (90, 90, 100))


def b_tires(c, t):
    for i, y in enumerate((70, 60, 50, 40)):
        cx = 19 + (i % 2) * 2
        c.ellipse(cx, y + 1, 16, 6, (20, 20, 24)); c.ellipse(cx, y, 16, 6, (34, 34, 40))
        c.ellipse(cx, y - .5, 15, 5, (44, 44, 52), cond=lambda x, yy: yy < y - 2)
        for k in range(-14, 15, 3):
            c.set(cx + k, y + 4 - abs(k) // 6, (22, 22, 26))
        c.ellipse(cx, y - 1, 8, 2.8, (70, 70, 80)); c.ellipse(cx, y - 1, 6, 2, (16, 16, 20))
    bevel(c, 40, 44, 65, 75, (200, 60, 50), .3); c.rect(42, 48, 63, 56, (150, 40, 40)); c.rect(44, 60, 61, 61, (240, 230, 220))
    for y in (64, 68):
        c.rect(44, y, 61, y, (170, 46, 40))
    bevel(c, 44, 36, 61, 43, (60, 60, 66), .3); c.rect(48, 30, 57, 35, (240, 200, 50)); c.rect(48, 30, 57, 30, (255, 236, 140)); c.rect(50, 32, 55, 33, (60, 60, 66))


def b_morgue(c, t):
    c.rect(2, 12, 67, 75, (150, 160, 166)); c.rect(2, 12, 67, 12, (190, 198, 204))
    for y in range(16, 72, 20):
        for x in range(6, 64, 20):
            bevel(c, x, y, x + 16, y + 16, (176, 186, 192), .25)
            c.rect(x + 5, y + 8, x + 11, y + 9, (90, 96, 104)); c.rect(x + 5, y + 8, x + 11, y + 8, (220, 226, 232))
            c.rect(x + 2, y + 2, x + 6, y + 4, (236, 232, 220)); c.rect(x + 3, y + 3, x + 5, y + 3, (120, 120, 130))
            for hy in (y + 3, y + 13):
                c.rect(x + 15, hy, x + 16, hy + 1, (110, 116, 124))
    c.set(52, 44, (255, 60, 60) if t % 2 else (110, 40, 40)); c.set(53, 44, (255, 60, 60) if t % 2 else (110, 40, 40))


def b_vending(c, t, cols=((200, 50, 60), (50, 110, 190))):
    for i, x0 in enumerate((4, 34)):
        col = cols[i]
        glow(c, x0 + 11, 38, 20, hi(col, .5), .25)
        bevel(c, x0, 18, x0 + 25, 75, col, .3); c.rect(x0, 18, x0 + 25, 21, dk(col, .2)); c.rect(x0 + 3, 19, x0 + 17, 20, (255, 255, 255))
        c.rect(x0 + 2, 22, x0 + 17, 55, (20, 24, 34))
        for y in range(24, 54, 8):
            for x in range(x0 + 4, x0 + 17, 4):
                k = (x // 4 + y // 8 + i) % 4
                cc = ((240, 200, 60), (120, 220, 140), (240, 240, 240), (255, 120, 60))[k]
                c.rect(x, y, x + 2, y + 5, cc); c.rect(x, y, x + 2, y, hi(cc, .5)); c.rect(x + 2, y + 1, x + 2, y + 5, dk(cc, .3))
            c.rect(x0 + 3, y + 6, x0 + 16, y + 6, (70, 76, 90))
        c.line(x0 + 4, 52, x0 + 8, 24, (60, 70, 96))
        bevel(c, x0 + 19, 26, x0 + 23, 41, (30, 30, 36), .3); c.set(x0 + 21, 28, (120, 255, 140) if (t + i) % 2 else (40, 90, 50))
        for y in range(31, 40, 3):
            c.rect(x0 + 20, y, x0 + 22, y + 1, (150, 150, 160))
        c.rect(x0 + 4, 60, x0 + 19, 68, (20, 20, 26)); c.rect(x0 + 4, 60, x0 + 19, 60, (60, 60, 70))
        c.rect(x0 + 1, 74, x0 + 24, 75, dk(col, .5))


# ======================================================================= BIG: cyber / scifi / lab
def b_racks(c, t, base=(34, 38, 52), led=((0, 220, 255), (60, 255, 140), (255, 180, 60))):
    glow(c, 33, 40, 36, led[0], .12)
    for x0 in (2, 24, 46):
        bevel(c, x0, 12, x0 + 19, 75, base, .35); c.rect(x0 + 1, 13, x0 + 18, 13, hi(base, .5))
        for y in range(16, 72, 6):
            inset(c, x0 + 2, y, x0 + 17, y + 4, dk(base, .25), .4)
            for x in range(x0 + 10, x0 + 17, 2):                   # vent slots
                c.rect(x, y + 1, x, y + 3, dk(base, .55))
            for k in range(3):
                h = (x0 * 7 + y * 13 + k * 5 + t * (3 + k)) % 11
                if h < 7:
                    c.set(x0 + 3 + k * 2, y + 2, led[(x0 + y + k) % 3] if h < 4 else dk(led[k % 3], .6))
        c.rect(x0 + 2, 73, x0 + 17, 75, dk(base, .5))
    for x in (21, 43):
        c.line(x, 12, x + 2, 0, (60, 60, 70)); c.line(x + 1, 12, x + 3, 0, (90, 70, 60))


def b_console(c, t, col=(60, 70, 90), fg=(0, 220, 255)):
    glow(c, 34, 36, 32, fg, .15)
    c.poly([(2, 60), (67, 60), (67, 75), (2, 75)], dk(col, .2)); c.rect(2, 60, 67, 61, dk(col, .4))
    for x in range(8, 64, 14):
        inset(c, x, 64, x + 10, 72, dk(col, .25), .3)
    c.poly([(4, 52), (65, 52), (67, 60), (2, 60)], col); c.rect(4, 52, 65, 52, hi(col, .45)); c.rect(2, 59, 67, 59, dk(col, .3))
    for i, x in enumerate(range(8, 62, 3)):
        on = (i * 3 + t) % 5
        c.rect(x, 55, x + 1, 56, (fg, (255, 180, 60), (255, 60, 80), (120, 255, 140))[(i + t) % 4] if on else dk(col, .4))
    for x in range(10, 60, 6):
        c.rect(x, 58, x + 3, 58, dk(col, .35))
    for i, (x0, w) in enumerate(((6, 16), (26, 16), (46, 16))):
        screen(c, t, x0, 24 + i % 2 * 4, x0 + w, 42 + i % 2 * 4, mix(fg, (8, 12, 24), .82), fg, (24, 26, 36), i * 2)
        c.rect(x0 + w // 2 - 1, 45 + i % 2 * 4, x0 + w // 2 + 1, 51, (30, 32, 44))


def b_cryo(c, t, col='#70e0ff'):
    for x0 in (6, 36):
        bevel(c, x0 - 1, 68, x0 + 23, 75, (70, 76, 90), .3); bevel(c, x0 - 1, 12, x0 + 23, 19, (70, 76, 90), .3)
        c.rect(x0 + 2, 70, x0 + 6, 71, (40, 44, 54)); c.set(x0 + 20, 71, (120, 255, 140) if (t + x0) % 2 else (40, 90, 50))
        lq = [mix(C(col), (10, 20, 40), k) for k in (.74, .64, .54, .44, .34)]
        for y in range(20, 68):
            for x in range(x0 + 1, x0 + 22):
                c.set(x, y, rt(lq, .8 + (y - 20) / 48 * 2.6, x, y))
        ball(c, x0 + 11, 32, 3.6, 4.2, (40, 70, 96)); c.rect(x0 + 6, 38, x0 + 16, 62, (40, 70, 96)); c.rect(x0 + 4, 40, x0 + 5, 54, (40, 70, 96)); c.rect(x0 + 17, 40, x0 + 18, 54, (40, 70, 96))
        c.rect(x0 + 8, 63, x0 + 10, 66, (40, 70, 96)); c.rect(x0 + 12, 63, x0 + 14, 66, (40, 70, 96))
        tint_rect(c, x0 + 1, 20, x0 + 21, 67, C(col), .2)
        c.rect(x0 + 2, 20, x0 + 4, 66, hi(C(col), .45)); c.rect(x0 + 3, 20, x0 + 3, 66, hi(C(col), .7))
        for i in range(3):
            ring(c, x0 + 7 + i * 5, 63 - (t * 6 + i * 10) % 40, 1, (230, 250, 255))
        frame_(c, x0, 20, x0 + 22, 67, (110, 116, 130)); c.rect(x0 + 22, 20, x0 + 23, 67, (60, 64, 76))
        glow(c, x0 + 11, 44, 20, col, (.2, .28, .34, .28)[t])


def b_tank(c, t, col='#70ff90'):
    bevel(c, 6, 64, 59, 75, (60, 66, 76), .35); c.rect(10, 67, 20, 68, (40, 44, 54)); c.rect(48, 67, 54, 70, (90, 96, 110))
    bevel(c, 6, 6, 59, 15, (60, 66, 76), .35)
    for x in range(10, 57, 6):
        rivet(c, x, 9, (60, 66, 76)); rivet(c, x, 70, (60, 66, 76))
    lq = [mix(C(col), (6, 20, 14), k) for k in (.8, .7, .6, .5, .4)]
    for y in range(16, 64):
        for x in range(10, 55):
            c.set(x, y, rt(lq, 1 + abs(x - 32) / 23 * 2.2 + (y - 16) / 48 * .6, x, y))
    body = mix(C(col), (0, 30, 10), .78)
    ball(c, 32, 33, 7, 9, body); c.ellipse(29.5, 28, 1.6, 1.4, (255, 255, 200)); c.ellipse(35, 28, 1.6, 1.4, (255, 255, 200))
    for k, (x, y) in enumerate(((22, 48), (40, 50), (32, 55), (26, 44), (38, 44))):
        c.line(32, 41, x, y + PP[(t + k) % 4] * 2, body, 2)
    for i in range(6):
        ring(c, 14 + i * 7, 60 - (t * 6 + i * 13) % 40, 1, (220, 255, 230))
    c.rect(12, 16, 14, 63, hi(C(col), .5)); c.rect(13, 16, 13, 63, hi(C(col), .75)); glow(c, 32, 40, 36, col, (.3, .38, .45, .38)[t])
    frame_(c, 9, 16, 55, 63, (100, 106, 120))
    for x in (2, 60):
        cyl(c, x, 40, x + 3, 75, (50, 54, 64))
    cyl(c, 54, 4, 57, 6, (50, 54, 64)); c.line(56, 6, 68, 0, (50, 54, 64), 2)


def b_labbench(c, t, hood=True):
    bevel(c, 0, 54, 67, 57, (220, 224, 228), .2); c.rect(0, 54, 67, 54, (250, 252, 254))
    c.rect(2, 58, 65, 75, (150, 160, 170))
    for x in (4, 24, 44):
        bevel(c, x, 60, x + 17, 73, (170, 180, 190), .25); c.rect(x + 13, 66, x + 15, 66, (90, 96, 104))
    for i, (x, col) in enumerate(((6, (120, 200, 230)), (14, (230, 120, 160)), (22, (150, 230, 140)))):
        c.rect(x, 44, x + 3, 53, (230, 236, 240)); c.rect(x, 48, x + 3, 53, col); c.rect(x + 3, 44, x + 3, 53, (190, 196, 200))
        c.set(x + 1, 48 + (t + i) % 4, hi(col, .6)); c.rect(x - 1, 43, x + 4, 43, (200, 206, 210))
    c.rect(4, 53, 27, 53, (110, 116, 126))
    c.rect(34, 40, 37, 53, (60, 64, 76)); c.rect(32, 38, 43, 40, (60, 64, 76)); c.rect(32, 38, 43, 38, (100, 106, 120))   # microscope
    cyl(c, 38, 41, 41, 48, (150, 156, 170)); c.rect(32, 52, 44, 53, (90, 96, 110)); c.rect(36, 47, 42, 48, (60, 64, 76))
    screen(c, t, 50, 40, 63, 50, (20, 40, 50), (120, 255, 200), (60, 64, 76)); c.rect(55, 52, 58, 53, (60, 64, 76))
    if hood:
        bevel(c, 4, 8, 61, 33, (196, 204, 214), .25); c.rect(8, 12, 57, 30, (150, 190, 210)); c.rect(4, 32, 61, 35, (150, 160, 170))
        c.rect(28, 0, 37, 7, (150, 160, 170)); c.rect(28, 0, 29, 7, (190, 196, 206))
        c.line(10, 28, 18, 14, (200, 230, 244)); c.line(12, 28, 19, 15, (180, 216, 232))
        for x in range(12, 54, 10):
            col = (230, 200, 120) if x % 4 else (200, 120, 200)
            c.rect(x, 22, x + 3, 30, col); c.rect(x, 22, x + 3, 22, (230, 236, 240)); c.set(x, 24, hi(col, .5))


def b_pipes(c, t, col=(110, 116, 126), hot=None):
    for i, x in enumerate((6, 18, 32)):
        w = (6, 4, 8)[i]
        cyl(c, x, 0, x + w, 75, col if i != 1 else (150, 90, 60))
        for y in (16 + i * 10, 52 + i * 4):
            cyl(c, x - 2, y, x + w + 2, y + 3, dk(col, .2)); c.rect(x - 2, y, x + w + 2, y, hi(col, .2))
            rivet(c, x - 1, y + 1, col); rivet(c, x + w, y + 1, col)
    cyl(c, 32, 36, 68, 43, col, horiz=True); cyl(c, 60, 34, 64, 45, dk(col, .25))
    c.rect(48, 26, 51, 35, (120, 126, 136)); ring(c, 50, 25, 5, (190, 50, 50)); ring(c, 50, 25, 4.4, (150, 36, 36))
    c.line(44, 25, 56, 25, (190, 50, 50)); c.line(50, 19, 50, 31, (190, 50, 50)); ball(c, 50, 25, 1.4, 1.4, (220, 220, 220))
    bevel(c, 44, 52, 61, 67, (60, 64, 72), .3); ball(c, 52.5, 59.5, 5.6, 5.6, (230, 230, 220), amb=2.4); ring(c, 52.5, 59.5, 5.6, (40, 40, 46))
    for k in range(6):
        c.set(52.5 + math.cos(k * .9 + 2.4) * 4.4, 59.5 - math.sin(k * .9 + 2.4) * 4.4, (60, 60, 70))
    c.line(52.5, 59.5, 52.5 + math.cos(t * .8 + 1) * 4, 59.5 - math.sin(t * .8 + 1) * 4, (220, 60, 50))
    c.rect(52, 67, 53, 72, (90, 96, 104))
    smoke(c, 62, 32, t, 4, hot or (220, 220, 226), .4, 2.8, 6)


def b_generator(c, t):
    bevel(c, 4, 36, 61, 75, (90, 100, 80), .3); c.rect(4, 36, 61, 37, (130, 142, 116))
    for y in (40, 71):
        for x in range(8, 60, 8):
            rivet(c, x, y, (90, 100, 80))
    inset(c, 8, 40, 29, 61, (50, 56, 46), .3)
    for y in range(42, 60, 3):
        c.rect(10, y, 27, y + 1, (110, 120, 96)); c.rect(10, y + 1, 27, y + 1, (70, 78, 62))
    ball(c, 44, 50, 9, 9, (70, 76, 70)); ring(c, 44, 50, 8.6, (200, 200, 190)); ring(c, 44, 50, 7.6, (150, 150, 140))
    a = t * 1.57
    for k in range(3):
        c.line(44, 50, 44 + math.cos(a + k * 2.09) * 7, 50 + math.sin(a + k * 2.09) * 7, (220, 60, 50) if k == 0 else (110, 116, 110))
    ball(c, 44, 50, 1.6, 1.6, (200, 200, 190))
    c.rect(34, 64, 57, 69, (236, 190, 50))
    for x in range(34, 57, 6):
        c.poly([(x, 69), (x + 3, 64), (x + 6, 64), (x + 3, 69)], (30, 30, 34))
    c.set(56, 42, (120, 255, 140) if t % 2 else (40, 90, 50)); c.set(56, 44, (255, 80, 60) if t % 2 == 0 else (90, 30, 30))
    cyl(c, 16, 20, 21, 36, (70, 76, 64)); c.rect(15, 20, 22, 21, (110, 120, 100)); smoke(c, 18, 16, t, 4, (120, 120, 126), .4, 2.4, 6)
    for i in range(3):
        c.line(61, 60 + i * 4, 70, 68 + i * 2, (30, 30, 36), 2)


def b_holo(c, t, col=(0, 220, 255)):
    """Holo-ad wall panel + street terminal (cyber)."""
    bevel(c, 5, 7, 55, 45, (40, 42, 56), .3); c.rect(7, 9, 53, 43, (16, 18, 30))
    for y in range(10, 43):
        for x in range(8, 53):
            v = (math.sin(x * .25 + t * 1.57) + math.cos(y * .35)) / 2
            if v > .3:
                c.set(x, y, mix(col, (16, 18, 30), .35 + (y % 2) * .3))
    pk = (255, 47, 160)
    ball(c, 30, 22, 6, 6.8, mix(pk, (16, 18, 30), .15 + (t % 2) * .15)); c.rect(22, 30, 38, 42, mix(pk, (16, 18, 30), .3)); c.rect(26, 29, 34, 30, mix(pk, (16, 18, 30), .2))
    for y in range(10, 43, 3):
        c.rect(8, y, 52, y, mix(col, (16, 18, 30), .75))
    if t == 2:
        c.rect(8, 26, 52, 27, mix(col, (255, 255, 255), .3))
    glow(c, 30, 26, 32, col, .2)
    bevel(c, 16, 54, 41, 75, (50, 54, 70), .3); screen(c, t, 20, 58, 36, 66, (20, 30, 50), col, (30, 32, 44))
    c.set(38, 70, (255, 60, 80)); c.rect(20, 70, 32, 71, (30, 32, 44))
    for x in range(21, 32, 3):
        c.set(x, 72, (120, 126, 140))
    for i in range(3):
        c.line(42, 64 + i * 3, 67, 72 + (i % 2) * 2, (24, 24, 32)); c.line(42, 63 + i * 3, 67, 71 + (i % 2) * 2, (56, 56, 70))


def b_lift(c, t, col=(150, 156, 166)):
    bevel(c, 8, 12, 61, 75, dk(col, .3), .3)
    for x0 in (12, 36):
        c.rect(x0, 16, x0 + 21, 75, col); c.rect(x0, 16, x0, 75, hi(col, .5)); c.rect(x0 + 21, 16, x0 + 21, 75, dk(col, .25))
        for y in range(20, 74, 6):
            c.rect(x0 + 2, y, x0 + 19, y, hi(col, .08))
    c.rect(34, 16, 35, 75, dk(col, .5))
    bevel(c, 20, 4, 49, 10, (20, 20, 26), .2)
    for i in range(5):
        c.rect(24 + i * 4, 6, 25 + i * 4, 8, (255, 180, 60) if i == t or i == t + 1 else (70, 60, 40))
    bevel(c, 64, 38, 67, 50, (60, 64, 72), .3); c.rect(65, 41, 66, 42, (120, 255, 140) if t % 2 else (255, 255, 255)); c.rect(65, 45, 66, 46, (200, 200, 210))


# ======================================================================= BIG: dungeon / horror / ship / camp / mine
def chain(c, x, y0, n, lit=(150, 156, 166), dark=(90, 96, 106)):
    """Hanging chain of n links from (x, y0): alternating face-on rings and edge-on bars."""
    for i in range(n):
        y = y0 + i * 3
        if i % 2:
            c.rect(x, y, x, y + 3, lit); c.rect(x + 1, y, x + 1, y + 3, dark)
        else:
            c.rect(x - 1, y, x + 2, y, lit); c.rect(x - 1, y + 3, x + 2, y + 3, dark); c.set(x - 1, y + 1, lit); c.set(x - 1, y + 2, dark); c.set(x + 2, y + 1, lit); c.set(x + 2, y + 2, dark)
    return y0 + n * 3


def bone(c, x0, y0, x1, y1, col=(206, 200, 182)):
    c.line(x0, y0, x1, y1, col, 2); c.line(x0, y0 + 1, x1, y1 + 1, dk(col, .25))
    for x, y in ((x0, y0), (x1, y1)):
        c.rect(x - 1, y - 1, x, y - 1, hi(col, .2)); c.set(x + 1, y - 1, col); c.rect(x - 1, y + 2, x + 1, y + 2, dk(col, .2))


def skull(c, x, y, col=(220, 214, 196), eye=(30, 26, 36)):
    ball(c, x, y, 5, 4.4, col); c.rect(x - 3, y + 3, x + 3, y + 5, col); c.rect(x - 3, y + 5, x + 3, y + 5, dk(col, .25))
    c.rect(x - 3, y, x - 2, y + 1, eye); c.rect(x + 1, y, x + 2, y + 1, eye); c.set(x, y + 2, eye)
    for k in (-2, 0, 2):
        c.set(x + k, y + 4, dk(col, .4))


def b_chains(c, t, bone_=True):
    bevel(c, 8, 4, 57, 7, (60, 60, 70), .35)
    for x in (12, 52):
        rivet(c, x, 5, (60, 60, 70))
    for x, n in ((12, 9), (28, 12), (48, 8)):
        y = chain(c, x, 8, n)
        bevel(c, x - 3, y, x + 4, y + 3, (70, 76, 86), .35); ring(c, x + .5, y + 6, 2.6, (90, 96, 106), 0, math.pi)   # shackle
    if bone_:
        skull(c, 20, 68)
        for x0, y0, x1, y1 in ((28, 72, 44, 74), (34, 68, 52, 71), (4, 74, 14, 75), (48, 74, 60, 73)):
            bone(c, x0, y0, x1, y1)
    else:
        for y in range(60, 76):
            for x in range(4, 61):
                v = n2(x, y // 2, 4)
                c.set(x, y, (200, 176, 110) if v > .7 else (150, 128, 76) if v > .3 else (110, 92, 56))
        for x in range(4, 60, 3):
            c.line(x, 60 - (x * 7) % 5, x + 2, 58 - (x * 7) % 5, (220, 196, 130))


def b_rack(c, t):
    """Torture rack + iron maiden."""
    grain(c, 2, 60, 45, 64, (90, 60, 44), 2); c.rect(2, 60, 45, 60, (140, 98, 70)); c.rect(2, 64, 45, 64, (60, 40, 28))
    for lx in (4, 40):
        cyl(c, lx, 65, lx + 3, 75, (70, 46, 34))
    for wx in (7, 40):
        ball(c, wx, 56, 5, 5, (110, 80, 56)); ring(c, wx, 56, 5, (70, 50, 36))
        for k in range(4):
            a = k * math.pi / 4 + t * .2
            c.line(wx - math.cos(a) * 4.6, 56 - math.sin(a) * 4.6, wx + math.cos(a) * 4.6, 56 + math.sin(a) * 4.6, (80, 56, 40))
    c.line(11, 56, 36, 56, (150, 156, 166)); c.line(11, 57, 36, 57, (90, 96, 106))
    c.poly([(50, 75), (68, 75), (68, 28), (59, 16), (50, 28)], (60, 60, 72))
    c.poly([(50, 75), (58, 75), (58, 17), (50, 28)], (76, 76, 90)); c.line(50, 28, 59, 16, (130, 130, 146)); c.rect(50, 28, 50, 75, (110, 110, 126))
    c.rect(58, 28, 60, 75, (30, 30, 40))
    ball(c, 55, 25, 3.6, 3.8, (100, 100, 116)); c.rect(53, 25, 54, 25, (30, 30, 40)); c.rect(56, 25, 57, 25, (30, 30, 40))
    c.set(54, 25, (200, 40, 40) if t % 2 else (90, 30, 30))
    for y in range(34, 72, 8):
        for x in (54, 64):
            c.set(x, y, STEEL); c.set(x + 1, y + 1, (90, 90, 100))
    c.rect(49, 44, 51, 46, (90, 90, 104)); c.rect(49, 60, 51, 62, (90, 90, 104))


def b_coffins(c, t, wood=(70, 50, 44), open_=True):
    for i, x0 in enumerate((4, 36)):
        shape = [(x0 + 4, 12), (x0 + 20, 12), (x0 + 24, 28), (x0 + 18, 75), (x0 + 6, 75), (x0, 28)]
        c.poly(shape, wood)
        c.poly([(x0 + 12, 12), (x0 + 20, 12), (x0 + 24, 28), (x0 + 18, 75), (x0 + 12, 75)], dk(wood, .18))
        c.line(x0 + 4, 12, x0, 28, hi(wood, .35)); c.line(x0, 28, x0 + 6, 75, hi(wood, .3)); c.line(x0 + 4, 12, x0 + 20, 12, hi(wood, .4))
        c.line(x0 + 24, 28, x0 + 18, 75, dk(wood, .4))
        if i == 1 and open_:
            c.poly([(x0 + 6, 17), (x0 + 18, 17), (x0 + 21, 28), (x0 + 16, 69), (x0 + 8, 69), (x0 + 3, 28)], (20, 16, 24))
            c.poly([(x0 + 6, 17), (x0 + 18, 17), (x0 + 19, 21), (x0 + 5, 21)], (60, 20, 30))
            skull(c, x0 + 12, 27, (200, 196, 180), (255, 60, 60) if t == 2 else (20, 16, 24))
            c.rect(x0 + 8, 34, x0 + 16, 60, (60, 56, 70)); c.rect(x0 + 8, 34, x0 + 8, 60, (80, 76, 92))
            for y in range(37, 46, 3):
                c.rect(x0 + 9, y, x0 + 15, y, (200, 196, 180))
            c.rect(x0 + 10, 50, x0 + 14, 51, (150, 130, 60))
        else:
            c.rect(x0 + 11, 22, x0 + 13, 44, hi(wood, .5)); c.rect(x0 + 6, 28, x0 + 18, 30, hi(wood, .5)); c.rect(x0 + 13, 22, x0 + 13, 44, hi(wood, .25))
            for nx, ny in ((x0 + 5, 30), (x0 + 19, 30), (x0 + 8, 70), (x0 + 16, 70)):
                c.set(nx, ny, (150, 140, 110))


def b_web(c, t):
    w = (190, 190, 204)
    for a in range(0, 91, 15):
        c.line(0, 0, math.cos(math.radians(a)) * 60, math.sin(math.radians(a)) * 52, w)
    for r_ in (12, 20, 29, 38, 46):
        for k in range(6):                                        # sagging spiral threads between spokes
            a0, a1 = math.radians(k * 15), math.radians(k * 15 + 15)
            for s in range(9):
                f = s / 8; a = a0 + (a1 - a0) * f; rr = r_ - math.sin(f * math.pi) * 1.6
                c.set(math.cos(a) * rr, math.sin(a) * rr * .87, (170, 170, 186))
    y = 26 + PP[t] * 2
    c.rect(28, 22, 28, y, (170, 170, 186)); ball(c, 28, y + 4, 3, 2.8, (30, 24, 36)); ball(c, 28, y + 1, 2, 1.8, (40, 32, 46))
    for s in (-1, 1):
        for k in range(3):
            c.line(28 + s * 2, y + 3 + k, 28 + s * 5, y + 1 + k * 2, (24, 20, 30))
    c.set(27, y + 3, (255, 60, 60)); c.set(29, y + 3, (255, 60, 60))
    bevel(c, 6, 52, 53, 75, (60, 48, 44), .3); c.rect(6, 52, 53, 54, (96, 78, 70)); c.rect(6, 52, 53, 52, (126, 104, 94))   # dusty chest
    c.rect(8, 63, 51, 63, (40, 32, 30)); c.rect(26, 55, 31, 62, (150, 120, 60)); c.rect(27, 57, 30, 58, (60, 48, 30))
    c.line(36, 54, 60, 44, (170, 170, 186)); c.line(44, 52, 60, 48, (150, 150, 166)); c.line(53, 58, 60, 52, (150, 150, 166))


def b_darkaltar(c, t):
    bevel(c, 8, 50, 57, 54, (70, 64, 80), .35); c.rect(12, 55, 53, 75, (50, 46, 60)); c.rect(12, 55, 53, 56, (36, 32, 44))
    inset(c, 20, 60, 45, 70, (36, 32, 44), .3); ring(c, 32.5, 65, 4, (170, 30, 40)); c.set(32, 65, (220, 60, 60))
    c.rect(8, 54, 57, 55, (120, 20, 30))
    for x in range(10, 56, 4):
        c.rect(x, 56, x + 1, 56 + (x * 7) % 5, (120, 20, 30))      # drips
    for i, x in enumerate((12, 20, 45, 53)):
        c.rect(x - 1, 49 - i % 2 * 2, x + 1, 49, (60, 50, 50)); candle(c, x, 43 - i % 2 * 2, t, i, 10)
    skull(c, 32.5, 43, (214, 208, 190), (20, 16, 26))
    glow(c, 32.5, 24, 20, '#c040ff', (.3, .45, .55, .45)[t])
    for k in range(5):
        a = k * 2 * math.pi / 5 - math.pi / 2; a2 = (k + 2) * 2 * math.pi / 5 - math.pi / 2
        c.line(32.5 + math.cos(a) * 12, 24 + math.sin(a) * 12, 32.5 + math.cos(a2) * 12, 24 + math.sin(a2) * 12, (190, 60, 220))
    ring(c, 32.5, 24, 13, (150, 40, 180)); ring(c, 32.5, 24, 14, (100, 24, 130))
    for k in range(5):
        a = k * 2 * math.pi / 5 - math.pi / 2
        c.set(32.5 + math.cos(a) * 13.5, 24 + math.sin(a) * 13.5, (255, 180, 255) if (k + t) % 3 == 0 else (190, 60, 220))


def b_hammocks(c, t):
    for i, y in enumerate((28, 52)):
        s = SW[(t + i) % 4]
        for x in range(4, 61):
            f = (x - 4) / 56
            yy = y + math.sin(f * math.pi) * 10 + s * math.sin(f * math.pi)
            c.rect(x, yy, x, yy + 2, (190, 176, 150) if (x // 3) % 2 else (176, 162, 136)); c.set(x, yy + 3, (130, 116, 94))
            if x % 6 == 0:
                c.set(x, yy - 1, (220, 210, 186))
        for px_ in (2, 62):
            cyl(c, px_ - 1, y - 8, px_ + 1, y + 3, (96, 66, 44)); c.line(px_, y, 4 if px_ < 30 else 60, y + 1, (150, 136, 112))
    crate(c, t, 8, 75, 11); barrel(c, t, 44, 75, 14, 13)


def b_cannon(c, t):
    bevel(c, 2, 22, 27, 47, (120, 84, 54), .3); c.rect(4, 24, 25, 45, (20, 30, 50))       # gun port
    grad(c, 26, 44, ['#5a90c8', '#9ac0e4'], 6, 23); c.rect(6, 37, 23, 43, (60, 100, 150))
    for x in range(6, 24):
        if (x + t * 2) % 7 == 0:
            c.set(x, 38, (200, 220, 240)); c.set(x + 1, 38, (170, 200, 230))
    c.rect(4, 24, 25, 25, (60, 44, 30))
    cyl(c, 16, 54, 57, 62, (54, 54, 62), horiz=True); c.rect(12, 52, 17, 64, (50, 50, 58)); c.rect(12, 52, 13, 64, (90, 90, 104))
    cyl(c, 54, 56, 61, 60, (70, 70, 80), horiz=True)
    for x in (26, 40):
        c.rect(x, 54, x + 1, 62, (80, 80, 92))
    bevel(c, 24, 64, 53, 69, (110, 74, 46), .3)
    for wx in (28, 48):
        ball(c, wx, 71, 4, 4, (90, 60, 38)); ring(c, wx, 71, 4, (60, 40, 26)); ball(c, wx, 71, 1.2, 1.2, (60, 60, 70))
    for x, y in ((60, 72), (66, 72), (63, 68)):
        ball(c, x, y, 3, 3, (44, 44, 54))
    c.line(10, 64, 12, 75, (130, 110, 80)); c.rect(9, 62, 12, 63, (90, 70, 50))


def b_maptable(c, t):
    grain(c, 4, 54, 61, 58, (120, 80, 50), 2); c.rect(4, 54, 61, 54, (170, 120, 80)); c.rect(4, 58, 61, 58, (70, 46, 30))
    cyl(c, 8, 59, 11, 75, (84, 54, 34)); cyl(c, 54, 59, 57, 75, (84, 54, 34)); c.rect(10, 68, 55, 69, (70, 46, 30))
    c.rect(10, 50, 49, 53, (226, 210, 170)); c.rect(10, 50, 49, 50, (244, 232, 200)); c.rect(10, 53, 49, 53, (190, 172, 130))
    ball(c, 8, 52, 1.6, 2.2, (200, 184, 140)); ball(c, 51, 52, 1.6, 2.2, (200, 184, 140))
    c.set(20, 51, (60, 100, 140)); c.set(32, 51, (150, 60, 50)); c.set(40, 52, (60, 100, 140)); c.line(20, 51, 32, 51, (150, 60, 50))
    c.rect(50, 52, 54, 53, (160, 124, 44)); candle(c, 52, 46, t, 0, 10)
    c.rect(12, 44, 13, 49, (150, 156, 166)); c.line(12, 44, 16, 49, (150, 156, 166))                # dividers
    cyl(c, 26, 46, 29, 49, (200, 160, 60), horiz=True); c.rect(30, 47, 33, 48, (110, 90, 60))       # spyglass
    bevel(c, 8, 12, 57, 39, (96, 64, 44), .3); c.rect(11, 15, 54, 36, (210, 196, 156))
    for y in range(15, 37):
        for x in range(11, 55):
            if n2(x, y, 9) < .06:
                c.set(x, y, (190, 174, 132))
    c.poly([(16, 32), (22, 18), (32, 24), (40, 16), (48, 30)], (150, 170, 130)); c.poly([(22, 18), (26, 22), (20, 26)], (130, 150, 110))
    c.line(18, 34, 50, 32, (90, 130, 170)); c.line(18, 35, 50, 33, (120, 160, 196))
    ring(c, 36, 24, 2.4, (200, 40, 40)); c.line(34, 22, 38, 26, (200, 40, 40)); c.line(38, 22, 34, 26, (200, 40, 40))
    for k in range(4):                                            # compass rose
        a = k * math.pi / 2
        c.line(48, 21, 48 + math.cos(a) * 3, 21 + math.sin(a) * 3, (110, 80, 60))


def b_minecart(c, t):
    for x in (8, 52):
        cyl(c, x, 4, x + 5, 75, (96, 70, 50)); c.rect(x, 4, x, 75, (140, 108, 80))
    grain(c, 4, 4, 61, 9, (110, 82, 58), 1); c.rect(4, 4, 61, 4, (160, 124, 90)); c.rect(4, 9, 61, 9, (70, 50, 36))
    c.line(13, 24, 24, 10, (96, 70, 50), 2); c.line(52, 24, 41, 10, (96, 70, 50), 2)
    c.rect(0, 74, 67, 75, (120, 110, 104)); c.rect(0, 74, 67, 74, (170, 160, 150))
    for x in range(2, 66, 8):
        c.rect(x, 75, x + 4, 75, (80, 60, 44))
    c.poly([(16, 52), (48, 52), (46, 67), (18, 67)], (80, 70, 70)); c.rect(16, 52, 48, 53, (130, 120, 120)); c.rect(15, 50, 49, 51, (60, 52, 52))
    for x in (22, 32, 42):
        c.rect(x, 54, x, 66, (60, 52, 52)); rivet(c, x - 2, 56, (80, 70, 70))
    for i, x in enumerate(range(20, 46, 5)):
        col = ((90, 84, 96), (120, 220, 250), (200, 170, 70))[i % 3]
        ball(c, x + 1, 48, 3.4, 3, col)
        if i % 3:
            c.set(x, 47, (255, 255, 240))
    for wx in (24, 40):
        ball(c, wx, 70, 4, 4, (50, 46, 50)); ring(c, wx, 70, 4, (80, 76, 80)); c.set(wx, 70, (120, 116, 120))
    c.line(30, 16, 30, 28, (40, 30, 24)); glow(c, 30, 32, 16, '#ffb050', .4)
    c.rect(27, 28, 33, 35, (60, 50, 40)); c.rect(28, 29, 32, 34, (255, 200, 110)); c.rect(28, 29, 32, 29, (255, 240, 190)); c.rect(27, 27, 33, 27, (80, 66, 50))


def b_bedroll(c, t):
    cyl(c, 4, 66, 45, 73, (130, 60, 50), horiz=True); c.rect(4, 66, 45, 66, (180, 96, 76))
    for x in (14, 34):
        c.rect(x, 66, x + 1, 73, (80, 60, 40))
    ball(c, 8, 69, 4.6, 3.6, (190, 170, 130)); ring(c, 8, 69, 2, (160, 140, 100))
    bevel(c, 48, 60, 67, 75, (110, 74, 46), .3); c.rect(48, 66, 67, 67, GOLD); c.rect(56, 66, 59, 70, GOLD); c.set(57, 68, (60, 40, 20))
    c.rect(48, 60, 67, 61, (150, 104, 66))
    cyl(c, 12, 24, 16, 65, (96, 66, 44))
    for i, dx in enumerate((-8, 0, 8)):                           # stacked spears
        c.line(14 + dx, 60, 14 - dx * .6, 20, (140, 108, 76), 2)
        c.poly([(13 - dx * .6, 20), (16 - dx * .6, 20), (14.5 - dx * .6, 13)], STEEL)
    c.rect(10, 34, 18, 35, (90, 64, 40))
    c.poly([(28, 44), (40, 44), (40, 54), (34, 60), (28, 54)], K1); c.rect(28, 44, 39, 45, K2); c.rect(33, 46, 35, 57, K2)


def b_outflow(c, t, water=(70, 120, 90), glint=(170, 220, 170)):
    for y in range(12, 60):                                       # brick ring around the mouth
        for x in range(6, 56):
            d = math.hypot(x - 30.5, y - 36)
            if 17 <= d <= 23:
                a = math.atan2(y - 36, x - 30.5) / math.pi * 12
                k = a - math.floor(a)
                c.set(x, y, (54, 58, 62) if k < .14 else (96, 102, 104) if d < 18.4 else (80, 86, 90))
    ring(c, 30.5, 36, 23, (120, 126, 126), math.pi, 2 * math.pi)
    c.ellipse(30.5, 36, 17, 17, (14, 16, 18)); c.ellipse(30.5, 37, 14, 14, (8, 10, 12), cond=lambda x, y: y > 30)
    for x in range(18, 44, 6):
        cyl(c, x, 20, x + 1, 52, (90, 96, 100)); c.set(x, 20, (150, 156, 160))
    c.rect(14, 36, 47, 37, (80, 86, 90)); c.rect(14, 36, 47, 36, (130, 136, 140))
    for y in range(44, 76):
        for x in range(22, 40):
            c.set(x, y, glint if (x * 3 + y - t * 6) % 13 == 0 or (x * 5 - y * 2 - t * 6) % 17 == 0 else water if (x + y // 3) % 5 else dk(water, .12))
    c.rect(22, 44, 22, 75, hi(water, .25)); c.rect(39, 44, 39, 75, dk(water, .3))
    c.ellipse(30.5, 74, 16, 3, glint); c.ellipse(30.5, 74, 12, 1.6, hi(glint, .3))
    for x, h in ((8, 10), (52, 14), (12, 6)):
        c.line(x, 58, x - 1, 58 + h, (110, 170, 80)); c.set(x, 58, (150, 210, 110))


def b_pilecrates(c, t, wood=(150, 110, 64), mark=None):
    for x, y, s in ((2, 75, 22), (28, 75, 18), (50, 75, 16), (10, 51, 18), (34, 55, 16)):
        crate(c, t, x, y, s, wood if (x + y) % 2 else dk(wood, .12))
        if mark:
            c.rect(x + 5, y - s + 6, x + 9, y - s + 10, mark); c.rect(x + 6, y - s + 7, x + 8, y - s + 9, dk(mark, .3))


def b_containers(c, t):
    for x0, y0, col in ((0, 52, (170, 60, 50)), (0, 28, (50, 100, 150)), (36, 52, (200, 160, 50))):
        c.rect(x0, y0, x0 + 33, y0 + 23, col); c.rect(x0, y0, x0 + 33, y0 + 1, hi(col, .35))
        for x in range(x0 + 2, x0 + 32, 4):
            c.rect(x, y0 + 2, x + 1, y0 + 21, dk(col, .2)); c.rect(x + 1, y0 + 2, x + 1, y0 + 21, hi(col, .1))
        c.rect(x0 + 32, y0, x0 + 33, y0 + 23, dk(col, .4)); c.rect(x0, y0 + 22, x0 + 33, y0 + 23, dk(col, .45))
        for cx in (x0, x0 + 31):                                  # corner castings
            c.rect(cx, y0, cx + 2, y0 + 2, (60, 60, 66)); c.rect(cx, y0 + 21, cx + 2, y0 + 23, (60, 60, 66))
        c.rect(x0 + 6, y0 + 6, x0 + 15, y0 + 10, (236, 232, 220)); c.rect(x0 + 7, y0 + 8, x0 + 13, y0 + 8, (120, 120, 130))
        for k in range(4):
            c.set(x0 + 20 + k * 3, y0 + 14 + (k * 5) % 6, dk(col, .35))


BG = lambda n, cat, tags, fn, *a, **k: P('big.' + n, cat, 'big', tags, fn, *a, **k)
BG('fireplace', 'furn', 'tavern rustic fantasy home', b_fireplace)
BG('fireplace.brick', 'furn', 'tavern rustic home cabin', b_fireplace, '#8a5648', 5, (60, 60, 68), 'pots')
BG('fireplace.marble', 'furn', 'mansion noble study', b_fireplace, '#b8b4b8', 9, (200, 196, 200), 'portrait')
BG('fireplace.clock', 'furn', 'mansion home study cabin', b_fireplace, '#6a5a58', 13, (90, 60, 44), 'clock')
BG('stove', 'furn', 'tavern rustic cabin home camp', b_stove)
BG('kegs', 'furn', 'tavern rustic ship cellar', b_kegs)
BG('stairs', 'arch', 'tavern rustic home mansion', b_stairs)
BG('stairs.stone', 'arch', 'castle dungeon crypt temple under', b_stairs, (110, 106, 118), True)
BG('bar', 'furn', 'tavern rustic', flipped(b_bar))
BG('bar.dark', 'furn', 'tavern modern club', flipped(b_bar), (52, 40, 44), (96, 100, 110))
BG('bar.neon', 'furn', 'club cyber', flipped(b_bar), (30, 24, 44), (60, 50, 80), (255, 47, 160))
BG('longtable', 'furn', 'tavern rustic castle military', flipped(b_longtable))
BG('kitchen', 'furn', 'tavern rustic home kitchen', flipped(b_kitchen))
BG('stage', 'furn', 'tavern rustic noble', flipped(b_stage))
BG('stage.club', 'furn', 'club modern', flipped(b_stage), (60, 30, 90), (44, 20, 70), 'mic')
BG('hay', 'prop', 'farm rustic', b_hay)
BG('forge', 'furn', 'forge rustic fantasy military', b_forge)
BG('toolwall', 'furn', 'forge rustic garage mine', b_toolwall)
BG('shelf.goods', 'furn', 'shop rustic fantasy modern', b_shopshelf)
BG('shelf.cloth', 'furn', 'shop rustic wuxia noble', b_shopshelf, '#7a4a34', 'cloth', 9)
BG('shelf.jars', 'furn', 'shop magic lab medical wuxia', b_shopshelf, '#4a4040', 'jars', 2)
BG('counter', 'furn', 'shop rustic tavern modern', b_counter)
BG('counter.bare', 'furn', 'shop office modern police medical', b_counter, (150, 150, 160), False)
BG('colonnade', 'arch', 'noble castle temple', b_colonnade)
BG('colonnade.dark', 'arch', 'noble castle horror crypt', b_colonnade, '#4a4658', (150, 30, 40), (120, 24, 34))
BG('colonnade.jade', 'arch', 'noble temple wuxia', b_colonnade, '#8ab09a', GOLD, (200, 160, 60), 'candle')
BG('colonnade.rose', 'arch', 'noble temple', b_colonnade, '#c8a0a0', (230, 230, 236), (200, 200, 210), 'candle')
BG('colonnade.red', 'arch', 'wuxia sect temple', b_colonnade, '#a83a34', (40, 80, 76), (60, 44, 40), 'red')
BG('colonnade.faction', 'arch', 'wuxia sect noble faction', b_colonnade, K1, K2, K3, 'red')
BG('niche.knight', 'decor', 'castle noble crypt', b_statue_niche)
BG('niche.robed', 'decor', 'temple sacred crypt horror', b_statue_niche, (150, 150, 166), (20, 18, 30), 'robed')
BG('niche.winged', 'decor', 'temple sacred noble', b_statue_niche, (220, 214, 200), (60, 46, 44), 'winged')
BG('armor', 'decor', 'castle noble military mansion', b_armor)
BG('weaponwall', 'decor', 'castle military forge', b_weaponwall)
BG('weaponwall.east', 'decor', 'wuxia sect training', b_weaponwall, True)
BG('archwin', 'arch', 'castle noble temple', b_archwin)
BG('archwin.eve', 'arch', 'castle noble temple mansion', b_archwin, ('#3a4a7a', '#a87890', '#f0a870'))
BG('archwin.night', 'arch', 'castle horror crypt mansion', b_archwin, ('#141a40', '#2a3464', '#4a5a8a'), (30, 28, 40), (70, 70, 86))
BG('archwin.one', 'arch', 'castle temple study', b_archwin, ('#f4f8ff', '#cfe0f2', '#a8c6e6'), (70, 48, 34), (160, 120, 80), 1)
BG('bookshelf', 'furn', 'study noble mansion magic', b_bookshelf)
BG('bookshelf.b', 'furn', 'study noble mansion office', b_bookshelf, 22)
BG('bookshelf.ladder', 'furn', 'study noble magic', b_bookshelf, 23, '#5a3a24', True)
BG('bookshelf.dark', 'furn', 'study horror magic crypt', b_bookshelf, 31, '#3a2e34', False, .35)
BG('desk.study', 'furn', 'study noble mansion office magic', b_desk_study)
BG('alchemy', 'furn', 'magic lab study', b_alchemy)
BG('cauldron', 'furn', 'magic horror rustic', b_cauldron)
BG('cauldron.red', 'furn', 'magic horror kitchen', b_cauldron, '#ff8050')
BG('pews', 'furn', 'temple sacred', b_pews)
BG('offering', 'furn', 'wuxia sacred temple sect', b_offering)
BG('medcabinet', 'furn', 'wuxia medical shop', b_medcabinet)
BG('teatable', 'furn', 'wuxia tea home', b_teatable)
BG('screen.mountain', 'decor', 'wuxia tea home noble', b_screen)
BG('screen.crane', 'decor', 'wuxia tea noble', b_screen, (40, 30, 34), (236, 226, 200), 'crane')
BG('screen.faction', 'decor', 'wuxia sect faction', b_screen, (40, 30, 34), (236, 226, 200), 'faction')
BG('drum', 'prop', 'wuxia sect training military', b_drum)
BG('gong', 'prop', 'wuxia sect temple sacred', b_gong)
BG('dummy', 'prop', 'wuxia training military', b_dummy)
BG('masterseats', 'furn', 'wuxia sect noble', b_masterseats)
BG('officedesk', 'furn', 'office modern corp police', b_officedesk)
BG('officedesk.paper', 'furn', 'office modern police study', b_officedesk, 'paper')
BG('cabinets', 'furn', 'office modern police', b_cabinets)
BG('cabinets.board', 'furn', 'office modern corp school', b_cabinets, False)


def b_questboard(c, t):
    """A guild's job board: cork in a wooden frame under the guild's colours, pinned notices, a bench below."""
    wood = (112, 74, 44)
    grain(c, 6, 12, 65, 53, wood, 3); c.rect(6, 12, 65, 13, hi(wood, .35)); c.rect(64, 14, 65, 53, dk(wood, .35)); c.rect(6, 52, 65, 53, dk(wood, .3))
    c.rect(10, 20, 61, 49, (178, 138, 94))
    for y in range(20, 50):
        for x in range(10, 62):
            v = n2(x, y, 5)
            if v < .1:
                c.set(x, y, (156, 118, 78))
            elif v > .94:
                c.set(x, y, (196, 158, 112))
    c.rect(10, 14, 61, 18, K1); c.rect(10, 19, 61, 19, K3); c.rect(32, 14, 39, 17, K2)                  # header in faction colours
    for x in (12, 59):
        c.rect(x, 15, x + 1, 16, K2)
    for i, (x, y, w, h, col) in enumerate(((12, 22, 10, 12, (240, 234, 214)), (24, 24, 8, 10, (250, 226, 150)), (34, 22, 12, 14, (236, 230, 220)),
                                           (48, 24, 10, 10, (214, 228, 240)), (16, 36, 12, 10, (244, 238, 222)), (30, 38, 8, 8, (240, 190, 170)),
                                           (40, 38, 10, 10, (240, 234, 214)), (52, 36, 8, 12, (250, 226, 150)))):
        c.rect(x + 1, y + 1, x + w, y + h, (130, 96, 60))                                                   # drop shadow
        c.rect(x, y, x + w - 1, y + h - 1, col); c.rect(x + w - 1, y + 1, x + w - 1, y + h - 1, dk(col, .18))
        if i % 3 == 0:
            c.poly([(x + w - 4, y + h - 1), (x + w - 1, y + h - 1), (x + w - 1, y + h - 4)], dk(col, .25))   # curled corner
        for yy in range(y + 3, y + h - 2, 2):
            c.rect(x + 2, yy, x + w - 3 - (yy + i) % 3, yy, (96, 86, 96))
        if i == 2:
            ball(c, x + 6, y + 5, 2.4, 2.6, (96, 86, 96)); c.rect(x + 3, y + 9, x + 8, y + 12, (96, 86, 96))  # wanted face
        pc = (200, 50, 50) if i % 3 else (60, 110, 200)
        c.set(x + w // 2, y, pc); c.set(x + w // 2, y - 1, hi(pc, .4))
    c.rect(40, 46 + (t in (1, 2)) * 2, 43, 47 + (t in (1, 2)) * 2, (240, 234, 214))                     # a loose corner stirs
    ball(c, 45, 31, 2, 2, (176, 42, 52)); c.set(44, 30, (230, 100, 100))                                  # wax seal
    grain(c, 10, 64, 61, 67, (130, 86, 50), 4); c.rect(10, 64, 61, 64, (186, 132, 80)); c.rect(10, 67, 61, 67, (80, 52, 32))   # bench
    for x in (14, 56):
        cyl(c, x, 68, x + 2, 75, (78, 50, 32))


BG('questboard', 'furn', 'guild fantasy modern', b_questboard)
BG('sofa', 'furn', 'home modern', b_sofa)
BG('sofa.green', 'furn', 'home modern office mansion', b_sofa, (70, 110, 90), (200, 120, 100))
BG('sofa.leather', 'furn', 'home corp club mansion office', b_sofa, (90, 56, 44), (60, 80, 120))
BG('tv', 'furn', 'home modern', b_tv)
BG('bed', 'furn', 'home modern rustic', b_bed)
BG('bed.red', 'furn', 'home rustic tavern wuxia', b_bed, 'single', (170, 60, 60))
BG('bed.hospital', 'furn', 'medical modern', b_bed, 'hospital')
BG('bed.poster', 'furn', 'mansion noble', b_bed, 'poster')
BG('bed.bunk', 'furn', 'military ship prison camp', b_bed, 'bunk', (110, 120, 90))
BG('door.ward', 'arch', 'medical modern', b_door)
BG('door.office', 'arch', 'office modern police school', b_door, (150, 110, 80), (110, 80, 56), (190, 210, 220), (60, 90, 150))
BG('door.steel', 'arch', 'industrial under modern prison garage', b_door, (110, 116, 126), (70, 76, 86), None, (236, 190, 50))
BG('cell', 'arch', 'police prison modern', flipped(b_cell))
BG('cell.dungeon', 'arch', 'dungeon prison horror castle', flipped(b_cell), (30, 26, 36), (90, 90, 100), False)
BG('policedesk', 'furn', 'police office modern', b_policedesk)
BG('speakers', 'furn', 'club modern', b_speakers)
BG('booth', 'furn', 'club modern diner', b_booth)
BG('booth.teal', 'furn', 'diner modern', b_booth, (50, 130, 130))
BG('ticket', 'furn', 'transit modern', b_ticket)
BG('fridge', 'furn', 'home modern kitchen diner', b_fridge)
BG('lockers', 'furn', 'school police modern transit', b_lockers)
BG('lockers.grey', 'furn', 'industrial military garage tech', b_lockers, (110, 116, 120), 4)
BG('blackboard', 'furn', 'school modern study', b_blackboard)
BG('jukebox', 'furn', 'diner club modern', b_jukebox)
BG('workbench', 'furn', 'garage industrial tech', b_workbench)
BG('tires', 'prop', 'garage industrial', b_tires)
BG('morgue', 'furn', 'medical horror lab', b_morgue)
BG('vending', 'furn', 'transit modern street', b_vending)
BG('vending.neon', 'furn', 'cyber street club', b_vending, ((255, 47, 160), (0, 190, 220)))
BG('racks', 'furn', 'tech cyber server lab', b_racks)
BG('racks.red', 'furn', 'tech cyber server horror', b_racks, (44, 30, 38), ((255, 60, 80), (255, 180, 60), (255, 255, 255)))
BG('console', 'furn', 'tech cyber ship-scifi lab', b_console)
BG('console.amber', 'furn', 'tech industrial ship-scifi military', b_console, (70, 66, 60), (255, 180, 60))
BG('cryo', 'furn', 'tech lab ship-scifi cyber', b_cryo)
BG('tank', 'furn', 'tech lab horror cyber', b_tank)
BG('tank.violet', 'furn', 'tech lab magic horror', b_tank, '#c080ff')
BG('labbench', 'furn', 'lab medical tech', b_labbench)
BG('labbench.open', 'furn', 'lab medical school tech', b_labbench, False)
BG('pipes', 'arch', 'industrial under sewer tech', b_pipes)
BG('pipes.green', 'arch', 'sewer under cyber horror', b_pipes, (90, 110, 96), (150, 230, 140))
BG('generator', 'furn', 'industrial under garage camp tech', b_generator)
BG('holo', 'decor', 'cyber street corp', b_holo)
BG('holo.pink', 'decor', 'cyber street club', b_holo, (255, 80, 180))
BG('lift', 'arch', 'corp office modern transit', b_lift)
BG('lift.dark', 'arch', 'cyber tech industrial under', b_lift, (70, 76, 96))
BG('chains', 'decor', 'dungeon horror prison', b_chains)
BG('chains.straw', 'decor', 'dungeon prison rustic', b_chains, False)
BG('rack', 'furn', 'dungeon horror', b_rack)
BG('coffins', 'furn', 'crypt horror', b_coffins)
BG('coffins.shut', 'furn', 'crypt horror sacred', b_coffins, (96, 70, 50), False)
BG('web', 'decor', 'horror crypt dungeon mansion ruin', b_web)
BG('darkaltar', 'furn', 'horror crypt magic', b_darkaltar)
BG('hammocks', 'furn', 'ship nautical camp', b_hammocks)
BG('cannon', 'furn', 'ship nautical military', b_cannon)
BG('maptable', 'furn', 'ship military castle study camp', b_maptable)
BG('minecart', 'prop', 'mine under cave', b_minecart)
BG('bedroll', 'furn', 'camp military', b_bedroll)
BG('outflow', 'arch', 'sewer under', b_outflow)
BG('outflow.toxic', 'arch', 'sewer cyber under', b_outflow, (70, 150, 50), (190, 255, 120))
BG('outflow.rust', 'arch', 'sewer under', b_outflow, (130, 96, 60), (220, 176, 120))
BG('outflow.blue', 'arch', 'sewer under', b_outflow, (60, 110, 150), (170, 210, 240))
BG('crates', 'prop', 'storage ship nautical rustic mine military', b_pilecrates)
BG('crates.marked', 'prop', 'storage industrial military garage', b_pilecrates, (120, 124, 110), (200, 50, 50))
BG('containers', 'prop', 'storage industrial nautical cyber', b_containers)


# ======================================================================= TALL centre (x 72..121, y 4..75; centre line x 96.5)
def dais(c, steps, cols):
    """Stepped dais on the floor line: steps = ((half-width, top y), ...) bottom first; cols = (face, alt face, lip)."""
    for i, (w, y) in enumerate(steps):
        c.rect(96.5 - w, y, 96.5 + w, y + 3, cols[0] if i % 2 == 0 else cols[1]); c.rect(96.5 - w, y, 96.5 + w, y, cols[2])
        c.rect(96.5 + w - 1, y + 1, 96.5 + w, y + 3, dk(cols[0], .25))


def t_throne(c, t, kind='gold', dais_=((190, 176, 160), (170, 156, 140), (220, 208, 190))):
    dais(c, ((24, 72), (20, 68), (16, 64)), dais_)
    if kind in ('gold', 'silver', 'faction'):
        g, g2, g3, cu, cu2, gem = {'gold': ((200, 160, 50), (220, 180, 60), (170, 130, 40), (130, 24, 36), (170, 40, 54), (90, 200, 255)),
                                   'silver': ((170, 176, 190), (210, 216, 228), (120, 126, 144), (40, 50, 120), (60, 76, 160), (255, 90, 110)),
                                   'faction': ((70, 60, 64), K2, (50, 42, 46), K3, K1, K2)}[kind]
        fac = kind == 'faction'
        c.rect(82, 20, 111, 63, g); c.rect(82, 20, 83, 63, g2 if fac else hi(g, .3)); c.rect(110, 20, 111, 63, g3)
        c.poly([(82, 21), (88, 12), (96.5, 18), (105, 12), (111, 21)], g2)
        if not fac:
            c.line(82, 21, 88, 12, hi(g2, .4)); c.line(88, 12, 96.5, 18, hi(g2, .2))
        for x in (88, 105):
            c.set(x, 12, (255, 240, 160)); c.set(x, 11, (255, 240, 160))
        c.rect(86, 24, 107, 51, cu); c.rect(88, 26, 105, 27, cu2)
        if not fac:
            for y in range(30, 50, 6):                            # tufted buttons in the cushion
                for x in range(90, 104, 6):
                    c.set(x + (y // 6 % 2) * 3, y, dk(cu, .3))
            c.rect(86, 24, 86, 51, dk(cu, .35))
        c.rect(80, 48, 113, 55, g2); c.rect(80, 48, 113, 48, hi(g2, .4) if not fac else g2); c.rect(80, 55, 113, 55, g3)
        for ax in (80, 112):                                      # armrest finials
            c.rect(ax - 1, 45, ax + 2, 47, g2); c.set(ax, 44, (255, 240, 160))
        c.rect(82, 56, 85, 63, g3); c.rect(108, 56, 111, 63, g3)
        c.rect(95, 16, 98, 19, gem); c.set(95, 16, (255, 255, 255) if not fac else gem)
    elif kind == 'stone':
        s = ramp('#8a8694')
        c.rect(84, 8, 109, 63, s[2]); c.rect(84, 8, 87, 63, s[3]); c.rect(108, 8, 109, 63, s[1]); c.rect(82, 6, 111, 9, s[4]); c.rect(82, 9, 111, 9, s[1])
        for y in range(14, 44, 8):
            c.rect(90, y, 103, y, s[1]); c.rect(90, y + 1, 103, y + 1, s[3])
        for y in range(10, 62):
            for x in range(84, 110):
                if n2(x, y, 2) < .04:
                    c.set(x, y, s[1])
        c.rect(78, 44, 115, 55, s[2]); c.rect(78, 44, 115, 45, s[4]); c.rect(78, 55, 115, 55, s[0]); c.rect(78, 56, 83, 63, s[1]); c.rect(110, 56, 115, 63, s[1])
        bevel(c, 88, 46, 105, 53, (60, 70, 120), .3); c.rect(90, 48, 103, 48, (90, 100, 150))
    elif kind == 'iron':
        d, h = (44, 44, 54), (96, 100, 116)
        c.rect(84, 24, 109, 63, d); c.rect(84, 24, 85, 63, (70, 70, 84))
        bevel(c, 80, 48, 113, 55, (60, 60, 72), .35); c.rect(80, 48, 113, 48, h)
        for i, x in enumerate(range(80, 114, 3)):                 # crown of blades
            hh = 18 - abs(i - 5.5) * 2.6
            tip = (96.5 + (x - 96.5) * 1.3, 24 - hh)
            c.poly([(x, 26), (x + 2, 26), tip], h if i % 2 else (70, 72, 86)); c.set(tip[0], tip[1] - 1, (200, 206, 220))
        c.rect(88, 28, 105, 47, (90, 20, 28)); c.rect(88, 28, 105, 29, (130, 36, 44)); c.rect(82, 56, 85, 63, d); c.rect(108, 56, 111, 63, d)
        for x in (86, 107):
            for y in range(30, 62, 8):
                rivet(c, x, y, d)
    elif kind == 'bone':
        b_, d = (214, 208, 190), (150, 144, 130)
        c.rect(84, 24, 109, 63, d); bevel(c, 80, 48, 113, 55, b_, .25)
        for x in range(84, 111, 6):                               # ribs / long bones
            cyl(c, x, 16, x + 2, 48, b_); c.rect(x - 1, 14, x + 3, 15, b_); c.set(x - 1, 13, hi(b_, .3)); c.set(x + 3, 13, hi(b_, .3))
        skull(c, 96.5, 14, b_, (20, 16, 26)); c.set(98, 14, (255, 60, 60) if t % 2 else (20, 16, 26)); c.set(99, 14, (255, 60, 60) if t % 2 else (20, 16, 26))
        c.rect(82, 56, 85, 63, d); c.rect(108, 56, 111, 63, d)
        for x in (80, 112):
            skull(c, x + .5, 44, b_, (20, 16, 26))
    else:                                                         # wooden seat under a canopy
        w, wh = (110, 70, 44), (160, 110, 70)
        c.poly([(74, 8), (119, 8), (113, 19), (80, 19)], (120, 30, 50)); c.rect(74, 6, 119, 9, GOLD); c.rect(74, 6, 119, 6, (255, 230, 140))
        for x in range(80, 114, 4):
            c.rect(x, 10, x, 18, (140, 40, 62))
        for x in range(80, 114, 8):
            c.poly([(x, 19), (x + 8, 19), (x + 4, 23)], GOLD); c.set(x + 4, 22, (255, 230, 140))
        cyl(c, 76, 10, 78, 63, w); cyl(c, 116, 10, 118, 63, w)
        grain(c, 84, 24, 109, 63, w, 3, horiz=False); c.rect(84, 24, 109, 25, wh); inset(c, 88, 28, 105, 49, (60, 90, 60), .3)
        for k in range(3):
            c.line(90, 47 - k * 6, 103, 41 - k * 6, (80, 120, 80))
        bevel(c, 80, 48, 113, 55, wh, .3); c.rect(82, 56, 85, 63, w); c.rect(108, 56, 111, 63, w)


def t_altar(c, t, apse=(60, 46, 44), em='#ffd070', stone=(190, 176, 160), kind='sun'):
    c.rect(74, 12, 119, 75, apse); c.ellipse(96.5, 12, 22.5, 11, apse)
    c.ellipse(96.5, 12, 20, 9, dk(apse, .15), cond=lambda x, y: y < 14)
    for x in (74, 75, 118, 119):
        c.rect(x, 12, x, 75, dk(apse, .3) if x in (74, 119) else hi(apse, .1))
    glow(c, 96.5, 30, 26, em, (.5, .6, .55, .65)[t])
    if kind == 'sun':
        ball(c, 96.5, 30, 8, 8, (230, 190, 80), amb=1.4); c.ellipse(96.5, 30, 4.6, 4.6, (255, 230, 150)); c.ellipse(95, 28.5, 2, 2, (255, 248, 210))
        for k in range(12):
            a = k * math.pi / 6
            r0, r1 = (10, 15) if k % 2 == 0 else (10, 12.5)
            c.line(96.5 + math.cos(a) * r0, 30 + math.sin(a) * r0, 96.5 + math.cos(a) * r1, 30 + math.sin(a) * r1, (220, 170, 70))
    elif kind == 'moon':
        ball(c, 96.5, 30, 10, 10, (220, 230, 250), amb=1.4); c.ellipse(100.5, 28, 8.4, 8.4, apse)
        c.set(91, 30, (190, 200, 226)); c.set(93, 34, (190, 200, 226)); c.set(90, 26, (190, 200, 226))
    elif kind == 'eye':
        c.ellipse(96.5, 30, 12, 6.8, (230, 226, 220)); c.ellipse(96.5, 30, 12, 6.8, (200, 190, 186), cond=lambda x, y: y > 33)
        ball(c, 96.5, 30, 5, 5.6, (150, 30, 40)); c.ellipse(96.5, 30, 1.6, 3.8, (20, 10, 14) if t != 2 else (255, 200, 200))
        c.set(94, 27, (255, 220, 220))
        for k in range(-2, 3):
            c.line(96.5 + k * 5, 22, 96.5 + k * 6, 19, (150, 30, 40))
    else:                                                         # faction emblem disc
        c.ellipse(96.5, 30, 11, 11, K1); ring(c, 96.5, 30, 11, K2); ring(c, 96.5, 30, 10.4, K2)
        c.rect(95, 22, 98, 39, K2); c.rect(88, 29, 105, 31, K2); c.ellipse(96.5, 30, 3, 3, K3)
    c.rect(78, 56, 115, 71, stone); c.rect(76, 54, 117, 57, hi(stone, .4)); c.rect(76, 54, 117, 54, hi(stone, .6)); c.rect(76, 57, 117, 57, dk(stone, .3))
    inset(c, 82, 60, 111, 67, dk(stone, .15), .3)
    for x in range(86, 108, 6):
        c.rect(x, 62, x + 2, 65, dk(stone, .35))
    c.rect(78, 72, 115, 75, dk(stone, .2)); c.rect(78, 72, 115, 72, stone)
    c.rect(88, 58, 105, 59, (150, 40, 40)); c.rect(88, 58, 105, 58, (190, 70, 60)); c.rect(94, 60, 99, 65, (150, 40, 40))
    for i, x in enumerate((80, 86, 107, 113)):
        c.rect(x - 1, 52, x + 1, 53, (160, 124, 44)); candle(c, x, 47, t, i, 10)


def t_idol(c, t, col=(200, 170, 80), back=(50, 40, 44)):
    """Seated idol in a niche (temple / wuxia / desert tomb)."""
    c.rect(76, 10, 117, 75, back); c.ellipse(96.5, 10, 20.5, 8, back)
    for x in (76, 117):
        c.rect(x, 10, x + (1 if x < 100 else -1), 75, dk(back, .3))
    glow(c, 96.5, 24, 22, '#ffe090', (.3, .4, .35, .45)[t])
    ring(c, 96.5, 24, 10, hi(col, .3)); ring(c, 96.5, 24, 10.6, hi(col, .5))
    ball(c, 96.5, 25, 6, 6.4, col); c.rect(93, 17, 100, 18, hi(col)); c.ellipse(96.5, 17, 3, 2, hi(col, .2))
    c.rect(93, 25, 94, 25, dk(col, .5)); c.rect(99, 25, 100, 25, dk(col, .5)); c.rect(95, 28, 98, 28, dk(col, .35)); c.set(96, 22, (230, 60, 60))
    c.poly([(84, 61), (109, 61), (105, 35), (88, 35)], col); c.poly([(97, 35), (105, 35), (109, 61), (97, 61)], dk(col, .15))
    c.rect(88, 35, 91, 59, hi(col)); c.ellipse(96.5, 59, 16, 5, col); c.ellipse(96.5, 59, 16, 5, dk(col, .2), cond=lambda x, y: y > 60)
    c.ellipse(96.5, 47, 5, 3, dk(col, .25)); c.ellipse(96.5, 46, 3, 1.6, hi(col, .2))   # hands in the lap
    for k in range(3):
        c.line(90 + k * 3, 52, 88 + k * 4, 60, dk(col, .2))
    bevel(c, 78, 63, 115, 75, dk(col, .45), .3); c.rect(80, 66, 113, 66, hi(col, .1)); c.rect(80, 70, 113, 70, dk(col, .55))
    for x in (82, 111):
        c.rect(x, 52, x + 1, 61, (150, 70, 60)); c.set(x, 51, (255, 150, 70) if t % 2 else (255, 90, 40)); c.set(x + 1, 50, (255, 220, 160) if t % 2 else (200, 90, 40))
        smoke(c, x, 47, t, 3, (230, 226, 222), .3, 2, 5)


def t_door(c, t, kind='wood'):
    if kind == 'wood':                                            # arched plank door
        c.rect(80, 24, 113, 75, (60, 44, 36)); c.ellipse(96.5, 24, 17, 12, (60, 44, 36))
        voussoirs(c, 96.5, 26, 15, 19, '#7a7078', 9)
        c.rect(84, 26, 109, 75, (110, 74, 46)); c.ellipse(96.5, 26, 13, 9, (110, 74, 46))
        for x in range(84, 110, 6):
            c.rect(x, 18, x, 75, (84, 54, 34)); c.rect(x + 1, 18, x + 1, 75, (136, 96, 62))
        for y in (36, 62):
            c.rect(84, y, 109, y + 1, (60, 60, 68)); c.rect(84, y, 109, y, (110, 110, 120))
            for x in range(86, 108, 6):
                c.set(x, y, (150, 150, 160))
        ring(c, 104, 50, 2.6, (190, 160, 80)); c.rect(103, 47, 105, 48, (60, 60, 68)); c.rect(91, 46, 93, 50, (60, 60, 68))
    elif kind == 'double':                                        # noble double doors
        c.poly([(76, 12), (96.5, 4), (117, 12)], GOLD); c.line(76, 12, 96.5, 4, (255, 230, 140))
        c.rect(76, 12, 117, 75, GOLD); c.rect(76, 12, 117, 12, (255, 230, 140)); c.rect(78, 14, 115, 75, (96, 40, 40))
        c.rect(96, 14, 97, 75, (50, 20, 24))
        for x0 in (80, 100):
            for y0, y1 in ((18, 39), (44, 71)):
                inset(c, x0, y0, x0 + 13, y1, (120, 54, 50), .3); c.rect(x0 + 3, y0 + 3, x0 + 10, y1 - 3, (110, 48, 46))
        for x in (93, 100):
            ring(c, x, 47, 2, GOLD); c.set(x, 45, (255, 240, 170))
    elif kind == 'gate':                                          # portcullis
        c.rect(76, 16, 117, 75, (40, 36, 46)); c.ellipse(96.5, 16, 21, 10, (40, 36, 46))
        voussoirs(c, 96.5, 18, 17, 21, '#5a5666', 9)
        c.rect(80, 18, 113, 75, (14, 12, 20)); c.ellipse(96.5, 18, 17, 8, (14, 12, 20))
        for x in range(82, 112, 6):
            cyl(c, x, 12, x + 1, 67, (96, 96, 108)); c.poly([(x - 1, 67), (x + 2, 67), (x + .5, 71)], (150, 150, 162))
        for y in range(20, 66, 10):
            c.rect(80, y, 113, y + 1, (80, 80, 92)); c.rect(80, y, 113, y, (120, 120, 132))
    elif kind == 'moon':                                          # wuxia moon gate
        c.rect(72, 8, 121, 75, (226, 220, 206)); c.rect(72, 4, 121, 9, (60, 90, 96)); c.rect(72, 4, 121, 4, (90, 120, 126)); c.rect(72, 9, 121, 9, (40, 66, 70))
        for x in range(72, 122, 4):
            c.rect(x, 5, x + 1, 8, (50, 80, 86))
        c.ellipse(96.5, 44, 20, 24, (120, 170, 150)); grad(c, 20, 40, ['#d6ecf0', '#aad2dc'], 77, 116)
        c.ellipse(96.5, 44, 20, 24, (226, 220, 206), cond=lambda x, y: ((x - 96.5) / 20) ** 2 + ((y - 44) / 24) ** 2 > 1 and y < 44)
        c.poly([(78, 46), (88, 34), (96, 42), (106, 30), (116, 46)], (150, 180, 170))
        c.ellipse(96.5, 44, 20, 24, (120, 170, 150), cond=lambda x, y: y >= 46 and ((x - 96.5) / 20) ** 2 + ((y - 44) / 24) ** 2 <= 1)
        ring(c, 96.5, 44, 21, (120, 110, 100)); ring(c, 96.5, 44, 21.8, (170, 160, 150))
        for y in range(8, 76):                                    # re-wall outside the ring
            for x in range(72, 122):
                if ((x - 96.5) / 22.4) ** 2 + ((y - 44) / 26.4) ** 2 > 1 and c.get(x, y) not in ((226, 220, 206), (60, 90, 96), (90, 120, 126), (40, 66, 70), (50, 80, 86)):
                    c.set(x, y, (226, 220, 206))
        c.rect(80, 66, 113, 75, (150, 144, 134)); c.rect(80, 66, 113, 66, (190, 184, 174))
        cyl(c, 94, 48, 96, 66, (70, 100, 70)); ball(c, 92, 46, 6, 4, (60, 120, 80)); ball(c, 102, 52, 5, 3.2, (80, 140, 96)); ball(c, 89, 54, 3.6, 2.4, (70, 130, 86))
    elif kind == 'slide':                                         # sliding paper doors
        c.rect(74, 12, 119, 75, (60, 40, 34)); c.rect(74, 12, 119, 12, (96, 66, 50))
        for x0 in (76, 98):
            c.rect(x0, 16, x0 + 19, 73, (236, 226, 200))
            for x in range(x0 + 5, x0 + 19, 5):
                c.rect(x, 16, x, 73, (96, 66, 50))
            for y in range(25, 73, 10):
                c.rect(x0, y, x0 + 19, y, (96, 66, 50))
            frame_(c, x0, 16, x0 + 19, 73, (80, 54, 40)); c.rect(x0 + 16, 44, x0 + 17, 48, (60, 40, 30))
        tint_rect(c, 98, 16, 117, 73, (255, 200, 120), (.15, .2, .17, .22)[t])
    elif kind == 'bulkhead':
        c.rect(76, 12, 117, 75, (60, 66, 82)); c.poly([(82, 18), (111, 18), (115, 26), (115, 75), (78, 75), (78, 26)], (96, 104, 122))
        c.poly([(82, 18), (96, 18), (96, 75), (78, 75), (78, 26)], (106, 114, 132))
        c.rect(96, 18, 97, 75, (40, 44, 56)); c.rect(82, 18, 111, 18, (150, 158, 176))
        for y in (28, 60):
            for x in range(80, 114, 2):
                c.rect(x, y, x, y + 1, (236, 190, 50) if (x // 4) % 2 else (30, 30, 34))
        for x in (82, 111):
            for y in range(32, 72, 8):
                rivet(c, x, y, (96, 104, 122))
        bevel(c, 91, 40, 102, 47, (20, 24, 34), .3); c.rect(93, 42, 100, 45, (120, 255, 140) if t % 2 else (255, 60, 80))
        glow(c, 96.5, 8, 16, '#ff5050', .3 if t % 2 else .1)
        c.rect(92, 6, 101, 9, (255, 60, 60) if t % 2 else (110, 30, 30)); c.rect(92, 6, 101, 6, (255, 170, 170) if t % 2 else (140, 50, 50))
    elif kind == 'lift':
        c.rect(76, 12, 117, 75, (70, 74, 86)); c.rect(76, 12, 117, 12, (110, 114, 128))
        for x0 in (80, 98):
            c.rect(x0, 16, x0 + 15, 75, (160, 166, 176)); c.rect(x0, 16, x0, 75, (210, 216, 226)); c.rect(x0 + 15, 16, x0 + 15, 75, (130, 136, 146))
            for y in range(22, 74, 8):
                c.rect(x0 + 2, y, x0 + 13, y, (172, 178, 188))
        bevel(c, 86, 4, 107, 10, (20, 20, 26), .2)
        for i in range(5):
            c.rect(88 + i * 4, 6, 89 + i * 4, 8, (255, 180, 60) if i == t else (70, 60, 40))
    elif kind == 'exit':                                          # back-alley door (stage.py alley)
        c.rect(82, 32, 111, 75, (34, 40, 44)); c.rect(84, 34, 109, 75, (54, 62, 66)); c.rect(84, 34, 84, 75, (74, 82, 86))
        inset(c, 86, 36, 107, 53, (64, 72, 76), .3); c.rect(104, 56, 107, 59, (180, 170, 140)); c.rect(104, 56, 107, 56, (220, 214, 190))
        for y in range(38, 52, 4):
            c.rect(88, y, 105, y, (58, 66, 70))
        c.rect(84, 72, 109, 75, (44, 50, 54))
        glow(c, 96.5, 26, 14, '#40ff80', .25 if t != 2 else .05)
        bevel(c, 88, 24, 105, 29, (30, 110, 60), .3); c.rect(91, 26, 102, 27, (220, 255, 220) if t != 2 else (60, 110, 70))
    elif kind == 'vault':
        c.rect(74, 10, 119, 75, (70, 74, 84)); c.rect(74, 10, 119, 11, (110, 114, 126))
        ball(c, 96.5, 42, 21, 21, (130, 136, 148)); ring(c, 96.5, 42, 20, (60, 64, 74)); ring(c, 96.5, 42, 14, (90, 96, 108)); ring(c, 96.5, 42, 13.4, (160, 166, 178))
        for k in range(12):
            a = k * math.pi / 6
            rivet(c, 96.5 + math.cos(a) * 17, 42 + math.sin(a) * 17, (130, 136, 148))
        a = t * math.pi / 8
        for k in range(4):
            c.line(96.5, 42, 96.5 + math.cos(a + k * math.pi / 2) * 10, 42 + math.sin(a + k * math.pi / 2) * 10, (200, 206, 216), 2)
        ball(c, 96.5, 42, 3, 3, (60, 64, 74))
        for y in (20, 42, 64):
            bevel(c, 114, y, 119, y + 3, (40, 44, 52), .3)
    else:                                                         # cell door with barred hatch
        c.rect(80, 18, 113, 75, (50, 46, 56)); c.rect(82, 20, 111, 75, (84, 70, 60))
        for x in range(82, 112, 8):
            c.rect(x, 20, x, 75, (60, 50, 44)); c.rect(x + 1, 20, x + 1, 75, (100, 86, 74))
        c.rect(88, 28, 105, 41, (14, 12, 20)); frame_(c, 87, 27, 106, 42, (100, 100, 112))
        for x in range(90, 105, 4):
            cyl(c, x, 28, x + 1, 41, (120, 120, 132))
        for y in (24, 48, 68):
            c.rect(82, y, 111, y + 1, (60, 60, 70)); c.rect(82, y, 111, y, (100, 100, 112))
            for x in range(84, 111, 6):
                c.set(x, y + 1, (140, 140, 150))
        c.rect(106, 52, 109, 57, (150, 150, 160)); c.rect(106, 52, 109, 52, (200, 200, 210))
        c.set(92 + t % 3 * 4, 34, (255, 240, 200) if t == 1 else (14, 12, 20)); c.set(93 + t % 3 * 4, 34, (255, 240, 200) if t == 1 else (14, 12, 20))


def t_window(c, t, stops=('#f4f8ff', '#cfe0f2', '#a8c6e6'), frame=(70, 48, 34), curt=((130, 40, 44), (100, 28, 34)), sill=(160, 120, 80)):
    arch_window(c, 78, 6, 115, 61, list(stops), frame)
    for y in range(28, 61, 8):
        c.rect(78, y, 115, y, mix(C(frame), C(stops[-1]), .45))
    bevel(c, 72, 62, 121, 65, sill, .35); c.rect(74, 66, 119, 66, dk(sill, .5))
    if curt:
        c.rect(72, 0, 121, 2, (60, 44, 30)); c.rect(72, 0, 121, 0, (110, 80, 54))
        for x0, x1, s in ((72, 80, 1), (113, 121, -1)):
            for x in range(x0, x1 + 1):
                k = (x - x0) % 4
                col = curt[0] if k < 2 else curt[1]
                if k == 0:
                    col = hi(curt[0], .15)
                c.rect(x, 3, x, 60 - abs(x - (x0 if s > 0 else x1)) // 2, col)
            ty = 38
            c.rect(x0, ty, x1, ty + 1, GOLD)


def t_stained(c, t):
    arch_window(c, 80, 6, 113, 63, ['#40306a', '#40306a'], (30, 26, 40), mull=False)
    pal = ((200, 50, 60), (60, 110, 200), (230, 190, 70), (70, 160, 110), (160, 80, 180))
    lead = (30, 26, 40)
    for y in range(7, 63):
        for x in range(81, 113):
            if ((x - 96.5) / 16) ** 2 + ((y - 23) / 17) ** 2 <= 1 or y >= 23:
                d = math.hypot(x - 96.5, (y - 24) * .95)
                if d < 8:                                         # rose centre
                    a = math.atan2(y - 24, x - 96.5) / math.pi * 4
                    cell = int(math.floor(a)) % 5; edge = a - math.floor(a) < .14 or abs(d - 4) < .5
                elif y < 40:
                    cell = (x // 6 + (y // 8) * 3) % 5; edge = (x - 81) % 6 == 0 or y % 8 == 0 or abs(d - 8) < .6
                else:
                    cell = ((x - 81) // 8 + (y // 10)) % 5; edge = (x - 81) % 8 == 0 or y % 10 == 0
                col = pal[cell]
                if not edge:
                    col = hi(col, .3) if (x + y + t * 3) % 23 == 0 else dk(col, .15) if (x - 81) % 8 > 5 else col
                c.set(x, y, lead if edge else col)
    c.ellipse(96.5, 24, 3.4, 3.4, (255, 236, 170)); c.set(96, 23, (255, 255, 230))
    beam(c, (82, 111), (72, 121), 64, 95, '#ffd0e0', .1)


def t_seat(c, t, wood=(96, 50, 40)):
    """Sect master's seat: wide chair, painted screen, side stands (wuxia)."""
    c.rect(74, 10, 119, 53, (40, 30, 34)); c.rect(76, 12, 117, 51, (226, 214, 180))
    for x in (90, 104):
        c.rect(x, 12, x, 51, (200, 188, 156))
    c.poly([(76, 51), (88, 24), (98, 40), (108, 18), (117, 51)], (130, 150, 150)); c.poly([(88, 24), (92, 32), (86, 34)], (240, 240, 236)); c.poly([(108, 18), (112, 26), (105, 26)], (240, 240, 236))
    ball(c, 104.5, 18, 3, 3, (200, 70, 60)); c.rect(76, 44, 117, 51, (160, 180, 180)); c.rect(76, 44, 117, 44, (190, 206, 206))
    c.rect(74, 8, 119, 11, K2)
    dais(c, ((24, 72), (20, 68)), ((96, 46, 40), (120, 60, 50), (160, 90, 70)))
    grain(c, 82, 38, 111, 67, wood, 4, horiz=False); c.rect(82, 38, 111, 39, hi(wood, .4)); c.rect(110, 40, 111, 67, dk(wood, .35))
    c.rect(86, 42, 107, 57, K3); c.rect(88, 44, 105, 45, K1); c.rect(95, 47, 98, 55, K1)
    bevel(c, 78, 52, 115, 59, hi(wood, .15), .35); c.rect(80, 60, 83, 67, wood); c.rect(110, 60, 113, 67, wood)
    for ax in (78, 114):
        c.rect(ax, 48, ax + 1, 51, hi(wood, .3)); c.set(ax, 47, GOLD)


def t_booth(c, t):
    on = (255, 47, 160) if t % 2 else (0, 220, 255)
    c.rect(72, 54, 121, 75, (30, 22, 44)); c.rect(72, 54, 121, 55, on); c.rect(72, 56, 121, 56, dk(on, .5))
    for x in range(76, 120, 8):
        c.rect(x, 60, x + 5, 73, (40, 32, 58)); c.rect(x, 60, x + 5, 60, (60, 52, 80))
    c.ellipse(84, 59, 5, 2, (70, 70, 80)); c.ellipse(84, 58.5, 3, 1, (110, 110, 120)); c.ellipse(108, 59, 5, 2, (70, 70, 80)); c.ellipse(108, 58.5, 3, 1, (110, 110, 120))
    for x in range(92, 102):
        c.set(x, 58, ((255, 47, 160), (0, 220, 255), (255, 200, 60), (140, 80, 255))[(x // 2 + t) % 4])
    for i in range(10):
        h = 4 + (i * 5 + t * 3) % 14
        col = ((255, 47, 160), (0, 220, 255))[i % 2]
        c.rect(78 + i * 4, 48 - h, 79 + i * 4, 48, col); c.rect(78 + i * 4, 48 - h, 79 + i * 4, 48 - h, hi(col, .5))
    c.rect(76, 50, 117, 51, (60, 50, 90)); c.rect(76, 50, 117, 50, (90, 80, 130))


def t_clock(c, t):
    grain(c, 88, 8, 105, 75, (84, 54, 36), 3, horiz=False); c.rect(88, 8, 89, 75, (130, 90, 60)); c.rect(104, 8, 105, 75, (60, 38, 26))
    c.poly([(86, 8), (96.5, 0), (107, 8)], (110, 74, 46)); c.line(86, 8, 96.5, 0, (160, 110, 70)); c.set(96, 0, GOLD)
    ball(c, 96.5, 20, 7, 7, (240, 236, 220), amb=2.6); ring(c, 96.5, 20, 7, GOLD); ring(c, 96.5, 20, 7.6, dk(GOLD, .3))
    for k in range(12):
        a = k * math.pi / 6
        c.set(96.5 + math.cos(a) * 5.6, 20 + math.sin(a) * 5.6, (60, 50, 50))
    c.line(96.5, 20, 96.5, 15, (20, 20, 24)); a = math.radians(t * 90); c.line(96.5, 20, 96.5 + math.sin(a) * 5, 20 - math.cos(a) * 5, (150, 30, 30))
    c.rect(91, 34, 102, 63, (40, 26, 20)); frame_(c, 90, 33, 103, 64, (110, 74, 46)); c.line(92, 62, 96, 36, (70, 50, 40))
    s = SW[t]
    c.line(96.5, 34, 96.5 + s * 2.8, 54, GOLD); ball(c, 96.5 + s * 2.8, 56, 2.8, 2.8, GOLD)
    for wx in (93, 100):
        c.rect(wx, 36, wx, 44 + (wx + t) % 3, (150, 140, 120)); cyl(c, wx - 1, 45 + (wx + t) % 3, wx + 1, 49 + (wx + t) % 3, GOLD)
    c.rect(86, 72, 107, 75, (60, 38, 26)); c.rect(86, 72, 107, 72, (100, 68, 44))


def t_reception(c, t, col=(190, 196, 206), logo=K1):
    bevel(c, 80, 12, 113, 33, (30, 32, 44), .3); glow(c, 96.5, 22, 18, '#ffffff', .15)
    c.ellipse(96.5, 22.5, 8, 8, logo); c.rect(95, 16, 98, 29, K2); c.rect(90, 21, 103, 24, K2)
    c.poly([(72, 52), (121, 52), (121, 75), (72, 75)], col); c.rect(72, 52, 121, 53, hi(col, .5)); c.rect(72, 60, 121, 61, K1); c.rect(72, 62, 121, 63, dk(col, .2))
    for x in range(76, 120, 12):
        c.rect(x, 66, x, 74, dk(col, .12))
    screen(c, t, 84, 42, 95, 48, (20, 30, 50), (150, 200, 240)); c.rect(88, 51, 91, 51, (40, 40, 48))
    cyl(c, 105, 44, 109, 51, (200, 200, 196)); ball(c, 107, 40, 4, 3, (80, 150, 90)); ball(c, 104, 38, 2.4, 2, (100, 170, 100)); ball(c, 110, 37, 2.4, 2, (70, 140, 80))


def t_gate(c, t, col=(30, 220, 255)):
    """Stargate / portal ring."""
    k = (.5, .65, .8, .65)[t]
    glow(c, 96.5, 40, 32, col, k)
    for y in range(16, 66):
        for x in range(76, 118):
            d = math.hypot(x - 96.5, (y - 40) * .85)
            if d < 18:
                w = .35 + .3 * math.sin(d * .65 - t * 1.57)
                c.set(x, y, mix(col, (10, 10, 40), round(w * 5) / 5))
    for i in range(96):
        a = i * math.pi / 48
        for r_ in (19.5, 20.5, 21.5, 22.5):
            seg = (i // 4)
            col_ = (110, 116, 130) if i % 4 else (60, 64, 76)
            if r_ == 22.5:
                col_ = (70, 74, 88)
            elif r_ == 19.5:
                col_ = (150, 156, 170)
            if i % 8 == 4 and r_ in (20.5, 21.5):
                col_ = (255, 200, 90) if (seg + t) % 3 == 0 else (120, 90, 40)
            c.set(96.5 + math.cos(a) * r_, 40 + math.sin(a) * r_ * 1.15, col_)
    bevel(c, 76, 66, 117, 75, (70, 74, 86), .35); c.rect(76, 66, 117, 66, (130, 136, 150))
    for x in range(80, 116, 8):
        c.rect(x, 70, x + 4, 71, col if (x // 8 + t) % 2 else dk(col, .5))


def t_reactor(c, t, col='#60ffb0'):
    k = (.45, .6, .75, .6)[t]
    bevel(c, 82, 4, 111, 13, (70, 76, 90), .35); bevel(c, 82, 62, 111, 75, (70, 76, 90), .35); c.rect(82, 62, 111, 62, (130, 136, 150))
    for x in range(86, 110, 6):
        rivet(c, x, 7, (70, 76, 90)); rivet(c, x, 68, (70, 76, 90))
    for x in (76, 116):
        cyl(c, x, 40, x + 2, 75, (60, 64, 76)); c.line(x + 1, 40, 96.5, 12, (60, 64, 76), 2)
    for y in range(14, 62):
        for x in range(88, 106):
            c.set(x, y, mix(C(col), (10, 30, 30), round((.15 + .55 * abs(math.sin(y * .25 + t * 1.57)) * abs(x - 96.5) / 8.5) * 6) / 6))
    cyl(c, 86, 14, 87, 61, (150, 156, 170)); cyl(c, 106, 14, 107, 61, (150, 156, 170))
    for y in (20, 36, 52):
        cyl(c, 84, y, 109, y + 1, (90, 96, 110), horiz=True)
    glow(c, 96.5, 36, 40, col, k)


def t_optable(c, t):
    c.rect(94, 0, 97, 12, (150, 156, 166)); ball(c, 96.5, 16, 12, 4.8, (200, 206, 216)); c.ellipse(96.5, 18, 8, 2.4, (255, 255, 230))
    for x in (90, 96, 102):
        c.set(x, 18, (255, 255, 255))
    beam(c, (88, 105), (80, 113), 20, 60, '#ffffee', .16)
    bevel(c, 78, 56, 115, 61, (220, 226, 230), .2); c.rect(80, 52, 113, 56, (150, 200, 190)); c.rect(80, 52, 113, 52, (190, 230, 220))
    ball(c, 85, 53, 4, 2.8, (230, 200, 180)); c.rect(94, 62, 99, 72, (120, 126, 136)); c.rect(94, 62, 95, 72, (170, 176, 186)); c.rect(86, 73, 107, 75, (90, 96, 104))
    bevel(c, 116, 48, 121, 75, (150, 156, 164), .3); screen(c, t, 112, 32, 120, 42, (16, 30, 26), (90, 255, 140), (40, 44, 50))
    c.rect(102, 44, 109, 45, (160, 166, 176)); c.set(104, 43, STEEL); c.set(107, 43, STEEL)


def t_sarcophagus(c, t, col=(190, 170, 110), glowc='#70e0ff'):
    dais(c, ((24, 72), (20, 68)), ((100, 92, 84), (120, 110, 100), (160, 150, 136)))
    c.rect(78, 48, 115, 67, col); c.rect(76, 44, 117, 48, hi(col, .3)); c.rect(76, 44, 117, 44, hi(col, .5)); c.rect(78, 48, 115, 49, dk(col, .3))
    for x in range(82, 114, 8):
        inset(c, x, 52, x + 4, 63, dk(col, .2), .3)
    c.ellipse(96.5, 42, 12, 3.2, hi(col, .15)); ball(c, 88, 41, 3.4, 2.6, hi(col, .3))       # effigy on the lid
    c.ellipse(98, 41, 9, 1.8, hi(col, .25)); c.rect(104, 39, 106, 42, (60, 110, 150))
    if glowc:
        glow(c, 96.5, 44, 24, glowc, (.15, .3, .4, .3)[t]); c.rect(76, 46, 117, 46, hi(C(glowc), .2) if t else dk(col, .3))


def t_tunnel(c, t, kind='mine'):
    c.rect(76, 20, 117, 75, (14, 12, 18)); c.ellipse(96.5, 24, 20.5, 14, (14, 12, 18))
    c.ellipse(96.5, 48, 12, 20, (8, 6, 12)); c.ellipse(96.5, 50, 7, 13, (4, 2, 8))     # depth: darker towards the back
    if kind == 'mine':
        for x in (74, 114):
            cyl(c, x, 16, x + 5, 75, (110, 80, 56)); c.rect(x, 16, x, 75, (150, 116, 84))
        grain(c, 72, 12, 121, 17, (120, 90, 62), 2); c.rect(72, 12, 121, 12, (160, 124, 90)); c.rect(72, 17, 121, 17, (70, 50, 36))
        c.line(80, 18, 75, 26, (100, 74, 50), 2); c.line(113, 18, 118, 26, (100, 74, 50), 2)
        for x in (88, 105):
            c.line(x, 75, 96.5 + (x - 96.5) * .3, 44, (120, 110, 104)); c.line(x + (1 if x < 96 else -1), 75, 96.5 + (x - 96.5) * .3, 44, (80, 74, 70))
        for y in range(48, 76, 5):
            hw = (y - 40) * .3 + 2
            c.rect(96.5 - hw - 1, y, 96.5 + hw + 1, y + 1, (84, 60, 44))
        glow(c, 96.5, 36, 12, '#ffb050', .3 + .1 * (t % 2)); c.rect(96, 35, 97, 37, (255, 220, 140))
    else:                                                         # round sewer / maintenance tunnel
        band = lambda r0, r1: (lambda x, y: r0 <= math.hypot(x - 96.5, y - 44) <= r1)
        c.ellipse(96.5, 44, 24.5, 24.5, (90, 96, 92), cond=band(20.5, 24.5))
        c.ellipse(96.5, 44, 24.5, 24.5, (110, 116, 110), cond=lambda x, y: band(21.5, 23)(x, y) and y < 44 + (x - 96.5) * .3)
        c.ellipse(96.5, 44, 24.5, 24.5, (60, 66, 62), cond=band(23.6, 24.5))
        for k in range(16):
            a = k * math.pi / 8
            c.line(96.5 + math.cos(a) * 20.5, 44 + math.sin(a) * 20.5, 96.5 + math.cos(a) * 24, 44 + math.sin(a) * 24, (60, 66, 62))
        for r_ in (16, 10):
            c.ellipse(96.5, 44, r_ + 1, r_ + 1, (30, 34, 34), cond=band(r_ - .5, r_ + .5))
        c.rect(78, 68, 115, 75, (40, 70, 56)); c.rect(78, 68, 115, 68, (60, 100, 80))
        for x in range(80, 114):
            if (x + t * 2) % 6 == 0:
                c.set(x, 70, (120, 170, 130)); c.set(x + 1, 70, (90, 140, 100))
        eye = (255, 60, 60) if t == 1 else (14, 12, 18)
        c.rect(90, 40, 91, 40, eye); c.rect(94, 40, 95, 40, eye)


def t_shrine(c, t):
    """Small roofed shrine with offering box (wuxia / east / forest)."""
    for y in range(12, 22):
        k = (y - 12) / 9
        c.rect(80 - k * 8, y, 113 + k * 8, y, (40, 70, 76) if y % 3 else (52, 86, 92))
        c.set(80 - k * 8, y, (70, 106, 112))
    for x in range(74, 120, 4):
        c.rect(x, 20, x + 1, 21, (30, 52, 58))
    c.rect(70, 17, 71, 19, GOLD); c.rect(122, 17, 123, 19, GOLD); c.rect(84, 10, 109, 11, (30, 52, 58)); c.rect(84, 10, 109, 10, (70, 106, 112))
    for x in (80, 110):
        cyl(c, x, 22, x + 3, 67, (170, 40, 36))
    c.rect(84, 22, 109, 61, (40, 30, 30)); inset(c, 88, 26, 105, 49, (60, 44, 40), .3); glow(c, 96.5, 38, 14, '#ffd070', (.35, .45, .4, .5)[t])
    ball(c, 96.5, 38, 5, 6, (220, 180, 80)); c.ellipse(96.5, 33, 2.4, 2, (240, 210, 120))
    c.rect(78, 66, 115, 75, (150, 144, 136)); c.rect(78, 66, 115, 66, (196, 190, 182)); c.rect(78, 70, 115, 70, (130, 124, 116))
    bevel(c, 88, 54, 105, 65, (110, 70, 46), .3)
    for x in range(90, 104, 3):
        c.rect(x, 56, x + 1, 56, (40, 26, 20))
    c.line(84, 24, 109, 24, (236, 226, 200)); c.line(84, 25, 109, 25, (200, 190, 166))   # shimenawa rope + paper streamers
    for x in range(86, 108, 6):
        c.rect(x, 26, x + 1, 29, (250, 250, 240)); c.rect(x + 1, 30, x + 2, 31, (250, 250, 240))


def t_hearth(c, t):
    """Great central fireplace (lodge / great hall)."""
    rock_tex(c, 74, 4, 119, 75, '#7a7078', 33, 8)
    voussoirs(c, 96.5, 56, 17, 21, '#7a7078', 9)
    grain(c, 72, 32, 121, 35, (80, 56, 40), 2); c.rect(72, 32, 121, 32, (130, 96, 68)); c.rect(72, 35, 121, 35, (50, 34, 24))
    c.ellipse(96.5, 56, 16, 14, (24, 16, 14), cond=lambda x, y: y >= 42); c.rect(80, 56, 113, 75, (24, 16, 14))
    bricks(c, 83, 50, 110, 69, '#3e2a24', '#160e0c', bw=8, bh=4, seed=9)
    c.ellipse(96.5, 56, 13.6, 11, (24, 16, 14), cond=lambda x, y: y < 50)
    glow(c, 96.5, 64, 48 + t % 2 * 2, '#ff8a30', .6, 32)
    for lx0, ly in ((82, 70), (86, 67)):
        cyl(c, lx0, ly, lx0 + 24, ly + 3, (96, 58, 34), horiz=True); c.ellipse(lx0 + 1, ly + 1.5, 1.8, 2, (176, 130, 84))
    for x in range(82, 112):
        c.rect(x, 73, x, 75, ((255, 150, 50), (200, 70, 30), (120, 40, 24))[(x * 5 + t + (x // 3)) % 3])
    for i, x in enumerate((86, 92, 98, 104)):
        flame(c, x, 68, t, i * 3, big=i in (1, 2))
    c.poly([(86, 12), (107, 12), (107, 20), (96.5, 28), (86, 20)], K1); c.rect(86, 12, 105, 13, K2); c.rect(95, 14, 98, 24, K2)


def t_stairs(c, t, col=(150, 144, 136), carpet_=None):
    for i in range(8):
        w = 24 - i * 1.6; y = 75 - i * 6
        c.rect(96.5 - w, y - 5, 96.5 + w, y, dk(col, .08 * (i % 2))); c.rect(96.5 - w, y - 5, 96.5 + w, y - 4, hi(col, .4)); c.rect(96.5 - w, y, 96.5 + w, y, dk(col, .3))
        c.rect(96.5 - w, y - 5, 96.5 - w, y, hi(col, .2)); c.rect(96.5 + w, y - 5, 96.5 + w, y, dk(col, .35))
        if carpet_:
            c.rect(96.5 - w * .45, y - 5, 96.5 + w * .45, y, carpet_ if i % 2 else dk(carpet_, .15)); c.rect(96.5 - w * .45, y - 5, 96.5 + w * .45, y - 5, hi(carpet_, .2))
            c.set(96.5 - w * .45, y - 1, GOLD); c.set(96.5 + w * .45, y - 1, GOLD)
    c.rect(84, 8, 109, 27, (20, 16, 26)); c.ellipse(96.5, 8, 13, 6, (20, 16, 26)); tint_rect(c, 86, 10, 107, 27, (255, 220, 150), .12)
    for x in (82, 110):
        cyl(c, x, 4, x + 2, 27, col)


def t_holotable(c, t, col=(0, 220, 255)):
    c.poly([(76, 60), (117, 60), (113, 75), (80, 75)], (50, 56, 72)); c.rect(76, 60, 117, 61, col); c.rect(80, 74, 113, 75, (30, 34, 46))
    for x in range(84, 110, 8):
        c.rect(x, 65, x + 4, 66, dk(col, .5) if (x // 8 + t) % 2 else col)
    k = (.4, .5, .6, .5)[t]
    glow(c, 96.5, 44, 26, col, k)
    for i in range(48):
        a = i * math.pi / 24 + t * .4
        tint(c, round(96.5 + math.cos(a) * 14), round(42 + math.sin(a) * 6), col, .9); tint(c, round(96.5 + math.cos(a) * 8), round(42 + math.sin(a) * 12), col, .7)
    for i in range(24):
        a = i * math.pi / 12 - t * .4
        tint(c, round(96.5 + math.cos(a) * 11), round(42 + math.sin(a) * 9), col, .5)
    ball(c, 96.5, 42, 4, 4, hi(col, .5), amb=1.6); beam(c, (95, 98), (80, 113), 24, 59, col, .12)


def t_well(c, t):
    bricks(c, 80, 56, 113, 75, '#8a8290', '#3a3442', bw=10, bh=5, seed=3); c.rect(78, 54, 115, 55, (176, 168, 180)); c.rect(78, 54, 115, 54, (210, 204, 214))
    for x in (80, 110):
        cyl(c, x, 24, x + 3, 54, (96, 66, 44))
    c.poly([(74, 24), (96.5, 12), (119, 24)], (120, 64, 52))
    for k in range(4):
        c.line(74 + k * 5.6, 24, 96.5, 12, (100, 52, 42))
    c.line(74, 24, 96.5, 12, (160, 90, 70)); c.rect(74, 24, 119, 25, (80, 44, 36))
    cyl(c, 84, 30, 109, 33, (110, 78, 50), horiz=True); c.rect(108, 31, 113, 32, (60, 60, 68)); c.rect(113, 32, 113, 37, (60, 60, 68))
    y = 44 + PP[t] * 2
    c.rect(96, 34, 97, y, (200, 180, 130))
    cyl(c, 92, y, 101, y + 7, (110, 74, 46)); c.rect(92, y + 2, 101, y + 2, (60, 60, 68)); c.rect(92, y + 6, 101, y + 6, (60, 60, 68))


TL = lambda n, cat, tags, fn, *a, **k: P('tall.' + n, cat, 'tall', tags, fn, *a, **k)
for _k, _tg in (('gold', 'throne noble castle'), ('silver', 'throne noble castle snow'), ('stone', 'throne castle temple ruin'), ('iron', 'throne military horror castle'),
                ('wood', 'throne rustic castle'), ('bone', 'throne horror crypt'), ('faction', 'throne faction sect noble')):
    TL('throne.' + _k, 'furn', _tg, t_throne, _k)
TL('throne.dark', 'furn', 'throne horror castle', t_throne, 'gold', ((70, 62, 72), (58, 50, 60), (104, 96, 110)))
TL('altar.sun', 'furn', 'altar temple sacred', t_altar)
TL('altar.moon', 'furn', 'altar temple sacred snow', t_altar, (40, 44, 70), '#c0d8ff', (170, 176, 196), 'moon')
TL('altar.eye', 'furn', 'altar horror crypt', t_altar, (30, 20, 30), '#ff5060', (90, 80, 90), 'eye')
TL('altar.faction', 'furn', 'altar faction sect temple', t_altar, (50, 40, 44), '#ffe0a0', (180, 170, 160), 'faction')
TL('idol.gold', 'decor', 'idol temple sacred wuxia', t_idol)
TL('idol.jade', 'decor', 'idol temple wuxia', t_idol, (110, 180, 140), (40, 46, 44))
TL('idol.stone', 'decor', 'idol tomb desert ruin', t_idol, (170, 160, 140), (70, 56, 44))
for _k, _tg in (('wood', 'door rustic tavern castle fantasy home'), ('double', 'door noble mansion castle'), ('gate', 'door castle dungeon military'),
                ('moon', 'door wuxia garden'), ('slide', 'door wuxia tea home'), ('bulkhead', 'door tech cyber ship-scifi industrial'),
                ('lift', 'door corp office modern transit'), ('exit', 'door alley modern under garage'), ('vault', 'door corp industrial tech'),
                ('cell', 'door prison dungeon police')):
    TL('door.' + _k, 'arch', _tg, t_door, _k)
TL('window.day', 'arch', 'bigwindow study noble temple mansion', t_window)
TL('window.eve', 'arch', 'bigwindow study noble mansion castle', t_window, ('#3a4a7a', '#a87890', '#f0a870'), (70, 48, 34), ((40, 70, 110), (30, 54, 90)))
TL('window.night', 'arch', 'bigwindow horror mansion crypt study', t_window, ('#141a40', '#2a3464', '#4a5a8a'), (40, 34, 44), ((70, 30, 60), (50, 20, 44)), (90, 80, 90))
TL('window.bare', 'arch', 'bigwindow castle temple ruin', t_window, ('#e8f0ff', '#a8c8ec', '#7aa0d0'), (52, 46, 60), None, (150, 144, 160))
TL('stained', 'arch', 'bigwindow temple sacred noble', t_stained)
TL('seat', 'furn', 'throne wuxia sect faction', t_seat)
TL('seat.black', 'furn', 'throne wuxia sect faction horror', t_seat, (40, 34, 40))
TL('djbooth', 'furn', 'club', t_booth)
TL('clock', 'furn', 'mansion study home transit', t_clock)
TL('reception', 'furn', 'corp office modern medical faction', t_reception)
TL('reception.dark', 'furn', 'corp cyber faction', t_reception, (50, 54, 70))
TL('gate.blue', 'arch', 'portal tech magic ship-scifi', t_gate)
TL('gate.violet', 'arch', 'portal magic horror', t_gate, (190, 80, 255))
TL('reactor', 'furn', 'reactor tech industrial ship-scifi', t_reactor)
TL('reactor.amber', 'furn', 'reactor tech industrial cyber', t_reactor, '#ffb040')
TL('optable', 'furn', 'medical lab horror', t_optable)
TL('sarcophagus', 'furn', 'tomb crypt desert', t_sarcophagus)
TL('sarcophagus.stone', 'furn', 'tomb crypt horror', t_sarcophagus, (130, 130, 144), None)
TL('tunnel.mine', 'arch', 'tunnel mine cave under', t_tunnel)
TL('tunnel.sewer', 'arch', 'tunnel sewer under', t_tunnel, 'sewer')
TL('shrine', 'arch', 'shrine wuxia sacred', t_shrine)
TL('hearth', 'furn', 'hearth rustic castle cabin faction', t_hearth)
TL('stairs', 'arch', 'stairs castle temple mansion', t_stairs)
TL('stairs.red', 'arch', 'stairs noble mansion', t_stairs, (190, 180, 170), (150, 30, 40))
TL('holotable', 'furn', 'holo tech cyber ship-scifi military', t_holotable)
TL('holotable.amber', 'furn', 'holo tech corp', t_holotable, (255, 180, 60))
TL('well', 'arch', 'well rustic fantasy', t_well)


# ======================================================================= HIGH centre (x 76..117, y 6..55)
def h_window(c, t, stops, frame=(54, 36, 26), kind='rect', extra=None):
    if kind == 'rect':
        rect_window(c, 82, 22, 111, 49, list(stops), frame)
        c.rect(80, 20, 113, 20, hi(frame, .3)); c.rect(80, 20, 80, 51, hi(frame, .15)); c.rect(113, 20, 113, 51, dk(frame, .3))
        bevel(c, 78, 52, 115, 54, hi(frame), .3)
    elif kind == 'round':
        for y in range(14, 56):
            for x in range(76, 118):
                d = math.hypot(x - 96.5, y - 34.5)
                if d <= 16:
                    c.set(x, y, gcol(list(stops), (y - 18) / 32, x, y))
                elif d <= 17.4:
                    c.set(x, y, hi(frame, .25) if y < 34.5 - (x - 96.5) else frame)
                elif d <= 18.6:
                    c.set(x, y, dk(frame, .35))
        c.rect(96, 18, 97, 51, frame); c.rect(80, 34, 113, 35, frame)
    elif kind == 'wide':
        rect_window(c, 77, 14, 116, 49, list(stops), frame, cols=3, rows=1)
        c.rect(76, 13, 117, 13, hi(frame, .3)); bevel(c, 75, 50, 118, 52, hi(frame, .2), .3)
    elif kind == 'barred':
        bevel(c, 86, 16, 107, 37, frame, .3); grad(c, 18, 35, list(stops), 88, 105)
        for x in range(90, 105, 4):
            cyl(c, x, 18, x + 1, 35, (70, 70, 80)); c.set(x, 18, (130, 130, 140))
        c.rect(88, 26, 105, 26, (50, 50, 58))
        beam(c, (88, 105), (80, 124), 38, 95, '#c8d8ff', .12)
    if extra == 'moon':
        ball(c, 104, 29, 3.6, 3.6, (244, 236, 208), amb=2); c.set(103, 28, (255, 252, 236))
        for sx, sy in ((88, 26), (92, 40), (106, 42)):
            c.set(sx, sy, (200, 206, 230))
    elif extra == 'city':
        r = random.Random(6)
        x = 78 if kind == 'wide' else 84
        x1 = 116 if kind == 'wide' else 110
        while x < x1:
            w = r.randint(4, 8); h = r.randint(8, 20)
            c.rect(x, 49 - h, min(x1, x + w), 49, (60, 56, 90)); c.rect(x, 49 - h, min(x1, x + w), 49 - h, (84, 80, 118))
            window_grid(c, x + 1, 51 - h, min(x1 - 1, x + w - 1), 48, '#ffd890', '#46426e', x, .4, gx=3, gy=3, t=t)
            x += w + 2
        for k in (1, 2):
            c.rect(77 + k * 13, 14, 77 + k * 13, 49, frame)
    elif extra == 'sea':
        if kind == 'round':
            for y in range(36, 52):
                for x in range(80, 114):
                    if math.hypot(x - 96.5, y - 34.5) <= 16:
                        c.set(x, y, (50, 100, 150) if (y - 36) % 4 else (70, 124, 176))
            for x in range(82, 112):
                if math.hypot(x - 96.5, 3) <= 16 and (x + t * 2) % 8 == 0:
                    c.rect(x, 38 + (x % 3), x + 1, 38 + (x % 3), (200, 230, 250))
            c.rect(96, 18, 97, 51, frame); c.rect(80, 34, 113, 35, frame)
            ring(c, 96.5, 34.5, 17.4, frame); ring(c, 96.5, 34.5, 18.8, hi(frame, .3))
            for k in range(8):
                a = k * math.pi / 4 + math.pi / 8
                ball(c, 96.5 + math.cos(a) * 18, 34.5 + math.sin(a) * 18, 1.3, 1.3, hi(frame, .2))
    elif extra == 'blinds':
        pol = (220, 50, 60) if t % 2 == 0 else (50, 90, 230)
        glow(c, 96.5, 36, 24, pol, .55, 12)
        for y in range(16, 50, 4):
            c.line(77, y, 116, y, (190, 190, 180)); c.line(77, y + 1, 116, y + 1, (140, 140, 134))
        c.rect(108, 14, 108, 40, (220, 220, 210))
    elif extra == 'rain':
        for i in range(16):
            x = 84 + (i * 7) % 26; y = 24 + (i * 11 + t * 6) % 24
            c.set(x, y, (200, 220, 240)); c.set(x, y + 1, (160, 190, 220)); c.set(x - 1, y + 2, (130, 160, 200))
        c.rect(82, 46, 111, 49, mix(C(stops[-1]), (60, 70, 90), .4))
    elif extra == 'neon':
        tint_rect(c, 77, 14, 116, 49, ((255, 47, 160), (0, 220, 255))[t % 2], .25)
        for k, col in ((0, (255, 47, 160)), (1, (0, 220, 255))):
            c.rect(82 + k * 18, 22 + k * 6, 92 + k * 18, 23 + k * 6, col if (t + k) % 2 else dk(col, .4))


def h_trophy(c, t, kind):
    plaque = lambda col=(96, 62, 40): (c.poly([(88, 34), (105, 34), (107, 44), (96.5, 50), (86, 44)], col), c.line(88, 34, 86, 44, hi(col, .3)),
                                       c.line(86, 44, 96.5, 50, dk(col, .3)), c.line(105, 34, 107, 44, dk(col, .3)))
    if kind == 'antlers':
        plaque()
        ball(c, 96.5, 38, 7, 6, (110, 76, 50)); c.ellipse(96.5, 43, 3.6, 3, (150, 110, 80)); c.set(95, 44, (30, 20, 16)); c.set(98, 44, (30, 20, 16))
        c.rect(92, 37, 93, 38, (20, 16, 14)); c.rect(100, 37, 101, 38, (20, 16, 14)); c.rect(90, 32, 92, 34, (90, 60, 40)); c.rect(101, 32, 103, 34, (90, 60, 40))
        for s in (-1, 1):
            a = (220, 206, 176)
            c.line(96.5 + s * 5, 33, 96.5 + s * 14, 23, a, 2); c.line(96.5 + s * 10, 28, 96.5 + s * 17, 28, a, 2)
            c.line(96.5 + s * 12, 25, 96.5 + s * 10, 18, a, 2); c.line(96.5 + s * 14, 23, 96.5 + s * 18, 17, a, 2)
            c.set(96.5 + s * 18, 16, hi(a, .4)); c.set(96.5 + s * 10, 17, hi(a, .4))
    elif kind == 'swords':
        for (x0, y0, x1, y1) in ((82, 22, 110, 51), (111, 22, 83, 51)):
            c.line(x0, y0, x1, y1, STEEL, 2); c.line(x0, y0 - 1, x1, y1 - 1, (240, 244, 250))
            gx, gy = x0 + (x1 - x0) * .78, y0 + (y1 - y0) * .78
            c.line(gx - 3, gy + 3 * (1 if x1 > x0 else -1) * -1, gx + 3, gy - 3 * (1 if x1 > x0 else -1) * -1, GOLD, 2)
        ball(c, 96.5, 37, 9, 9, (130, 44, 48)); ring(c, 96.5, 37, 9, GOLD); ring(c, 96.5, 37, 6, (100, 30, 36))
        c.rect(95, 31, 98, 43, GOLD); c.rect(91, 35, 102, 38, GOLD); c.set(95, 31, (255, 240, 170))
    elif kind == 'fish':
        bevel(c, 80, 28, 113, 47, (110, 74, 46), .3); inset(c, 82, 30, 111, 45, (80, 54, 34), .3)
        ball(c, 95, 37, 10, 4.8, (110, 150, 170)); c.poly([(104, 37), (111, 32), (111, 42)], (90, 130, 150)); c.line(104, 37, 111, 32, (150, 186, 200))
        c.poly([(92, 33), (99, 33), (96, 29)], (90, 130, 150)); c.rect(88, 36, 89, 36, (20, 20, 24)); c.set(87, 35, (240, 240, 250))
        c.ellipse(94, 35.5, 6, 1.6, (170, 200, 210)); c.line(86, 39, 90, 38, (60, 90, 110))
        for x in range(93, 103, 3):
            c.set(x, 38, (80, 120, 140))
        c.rect(92, 44, 101, 45, GOLD)
    elif kind == 'skull':
        for s in (-1, 1):
            c.line(96.5 + s * 7, 26, 96.5 + s * 18, 17, (190, 184, 166), 2); c.line(96.5 + s * 14, 20, 96.5 + s * 16, 13, (190, 184, 166), 2)
            c.set(96.5 + s * 18, 16, (230, 224, 206)); c.set(96.5 + s * 16, 12, (230, 224, 206))
        ball(c, 96.5, 30, 9, 8, (214, 208, 190)); c.rect(92, 36, 101, 41, (214, 208, 190)); c.rect(92, 41, 101, 41, (170, 164, 146))
        c.rect(91, 30, 94, 33, (20, 16, 26)); c.rect(99, 30, 102, 33, (20, 16, 26)); c.rect(96, 35, 97, 36, (20, 16, 26))
        for x in (93, 95, 98, 100):
            c.rect(x, 39, x, 41, (20, 16, 26))
        c.line(96, 22, 98, 26, (170, 164, 146))
    elif kind == 'shield':
        c.poly([(84, 18), (109, 18), (109, 36), (96.5, 51), (84, 36)], K1)
        c.poly([(97, 18), (109, 18), (109, 36), (97, 50)], K3)
        c.rect(84, 18, 108, 19, K2); c.rect(95, 20, 98, 47, K2); c.rect(86, 28, 107, 31, K2)
        c.line(84, 18, 84, 36, K2); c.line(84, 36, 96.5, 51, K2); c.line(109, 18, 109, 36, K2); c.line(109, 36, 96.5, 51, K2)
    else:                                                         # mounted axe pair
        for s in (-1, 1):
            c.line(96.5 + s * 12, 51, 96.5 - s * 8, 18, (130, 96, 64), 2); c.line(96.5 + s * 12 + 1, 51, 96.5 - s * 8 + 1, 18, (90, 64, 40))
            c.poly([(96.5 - s * 8, 16), (96.5 - s * 17, 19), (96.5 - s * 18, 27), (96.5 - s * 12, 29)], STEEL)
            c.line(96.5 - s * 17, 19, 96.5 - s * 18, 27, (240, 244, 250)); c.line(96.5 - s * 8, 16, 96.5 - s * 12, 29, (120, 126, 136))
        ball(c, 96.5, 36, 3, 3, (96, 62, 40))


def h_picture(c, t, kind='portrait', frame=GOLD):
    if kind == 'portrait':
        bevel(c, 84, 14, 109, 47, frame, .35); frame_(c, 86, 16, 107, 45, dk(frame, .35))
        c.rect(87, 17, 106, 44, (50, 40, 50)); glow(c, 96.5, 26, 12, '#7a6070', .4)
        c.rect(88, 35, 105, 44, (90, 30, 40)); c.rect(88, 35, 105, 35, (130, 50, 60)); c.rect(94, 35, 99, 38, (236, 226, 206))
        ball(c, 96.5, 27, 5.4, 6.4, (220, 180, 150)); c.rect(91, 18, 102, 22, (60, 40, 30)); c.rect(90, 20, 91, 30, (60, 40, 30)); c.rect(102, 20, 103, 30, (60, 40, 30))
        eye = (30, 20, 20) if t != 3 else (255, 60, 60)
        c.rect(93, 26, 94, 26, eye); c.rect(98, 26, 99, 26, eye); c.rect(95, 31, 98, 31, (170, 110, 100))
        for x, y in ((84, 14), (109, 14), (84, 47), (109, 47)):
            c.set(x, y, (255, 240, 170))
    elif kind == 'landscape':
        bevel(c, 78, 18, 115, 45, frame, .35); frame_(c, 80, 20, 113, 43, dk(frame, .35))
        grad(c, 21, 32, ['#8ab4e2', '#f0d0a0'], 81, 112); c.rect(81, 33, 112, 42, (80, 130, 80))
        c.poly([(84, 34), (94, 24), (104, 34)], (110, 110, 140)); c.poly([(91, 27), (94, 24), (97, 27)], (236, 236, 244))
        c.poly([(98, 34), (106, 28), (114, 34)], (96, 96, 126)); ball(c, 106, 24, 2.6, 2.6, (255, 240, 180))
        for x in range(82, 112, 5):
            c.rect(x, 38 + x % 3, x + 1, 38 + x % 3, (60, 110, 60))
        c.line(88, 42, 96, 35, (190, 170, 120))
    elif kind == 'pair':
        for x0, col in ((78, (120, 160, 140)), (100, (200, 120, 100))):
            bevel(c, x0, 16, x0 + 15, 33, (60, 50, 40), .3); c.rect(x0 + 2, 18, x0 + 13, 31, col)
            grad(c, 18, 24, [hi(col, .3), col], x0 + 2, x0 + 13); ball(c, x0 + 8, 24, 3, 2.4, (240, 210, 120))
            c.poly([(x0 + 2, 31), (x0 + 7, 26), (x0 + 13, 31)], dk(col, .3))
    elif kind == 'scroll':                                        # hanging calligraphy scroll
        cyl(c, 86, 8, 107, 9, (60, 40, 30), horiz=True); c.rect(96, 6, 97, 7, (60, 40, 30))
        c.rect(88, 10, 105, 51, (236, 226, 200)); c.rect(88, 10, 88, 51, (210, 198, 170)); c.rect(105, 10, 105, 51, (210, 198, 170))
        c.rect(88, 10, 105, 12, (150, 120, 90)); c.rect(88, 49, 105, 51, (150, 120, 90))
        for i, (x, y, h) in enumerate(((92, 15, 10), (100, 16, 14), (94, 28, 12), (100, 34, 8), (92, 42, 6))):
            c.rect(x, y, x + 1, y + h, (30, 26, 30)); c.rect(x - 2, y + 2, x + 3, y + 2, (30, 26, 30)); c.set(x + 2, y + h // 2, (30, 26, 30))
            c.line(x - 1, y + h - 2, x - 3, y + h, (30, 26, 30))
        c.rect(100, 44, 103, 47, (190, 40, 40)); c.set(101, 45, (240, 120, 110))
        cyl(c, 86, 52, 107, 53, (60, 40, 30), horiz=True)
    elif kind == 'ink':                                           # ink landscape scroll
        cyl(c, 78, 12, 115, 13, (60, 40, 30), horiz=True); c.rect(80, 14, 113, 45, (226, 216, 190)); cyl(c, 78, 46, 115, 47, (60, 40, 30), horiz=True)
        c.poly([(80, 45), (90, 22), (98, 34), (106, 18), (113, 45)], (120, 130, 130)); c.poly([(90, 22), (94, 30), (86, 32)], (90, 100, 100))
        c.poly([(106, 18), (110, 28), (102, 28)], (150, 160, 160))
        c.rect(80, 40, 113, 45, (170, 180, 176)); c.rect(80, 40, 113, 40, (196, 204, 200))
        ball(c, 102, 20, 2.4, 2.4, (200, 70, 60))
        for x, y in ((86, 22), (90, 20), (94, 22)):
            c.set(x, y, (60, 60, 70)); c.set(x + 1, y - 1, (60, 60, 70)); c.set(x + 2, y, (60, 60, 70))
    elif kind == 'map':
        bevel(c, 78, 14, 115, 47, (120, 84, 56), .3); c.rect(80, 16, 113, 45, (214, 200, 160))
        for y in range(16, 46):
            for x in range(80, 114):
                if n2(x, y, 11) < .05:
                    c.set(x, y, (196, 180, 140))
        c.poly([(84, 39), (90, 22), (100, 28), (108, 20), (110, 40)], (150, 170, 130)); c.poly([(90, 22), (94, 28), (86, 32)], (130, 150, 110))
        c.line(84, 43, 110, 39, (90, 130, 170)); c.line(84, 44, 110, 40, (120, 160, 196))
        for x, y in ((92, 28), (104, 26), (98, 36)):
            c.rect(x, y, x + 1, y + 1, (200, 40, 40))
        c.line(92, 28, 104, 26, (200, 40, 40)); c.line(104, 26, 98, 36, (200, 40, 40))
    elif kind == 'board':                                         # wanted / notice board
        bevel(c, 76, 14, 117, 47, (160, 120, 80), .3); c.rect(76, 14, 117, 15, (110, 80, 50))
        for i, (px_, py) in enumerate(((80, 18), (92, 20), (104, 18), (84, 32), (100, 32))):
            c.rect(px_ + 1, py + 1, px_ + 9, py + 11, (120, 86, 54))
            c.rect(px_, py, px_ + 8, py + 10, (236, 230, 210)); ball(c, px_ + 4, py + 4, 2.2, 2.4, (60, 60, 70)); c.rect(px_ + 2, py + 7, px_ + 6, py + 9, (60, 60, 70))
            c.set(px_ + 4, py, (200, 50, 50))
    elif kind == 'mirror':
        fr = ramp(frame)
        for y in range(10, 52):
            for x in range(80, 114):
                d = math.hypot((x - 96.5) / 10, (y - 30) / 15)
                if d <= 1:
                    c.set(x, y, gcol(['#d0e4ee', '#9ab8c8'], (y - 15) / 30, x, y))
                elif d <= 1.2:
                    c.set(x, y, fr[3] if (x - 96.5) + (y - 30) < 0 else fr[2])
                elif d <= 1.3:
                    c.set(x, y, fr[0])
        c.line(90, 22, 96, 34, (236, 246, 250)); c.line(92, 20, 100, 36, (236, 246, 250)); ball(c, 96.5, 11, 2.4, 2, hi(frame, .3))
    elif kind == 'clock':
        ball(c, 96.5, 30, 12, 12, (50, 50, 58)); ball(c, 96.5, 30, 10, 10, (240, 236, 220), amb=2.6)
        for k in range(12):
            a = k * math.pi / 6
            r0 = 7.6 if k % 3 else 6.4
            c.line(96.5 + math.cos(a) * r0, 30 + math.sin(a) * r0, 96.5 + math.cos(a) * 8.6, 30 + math.sin(a) * 8.6, (60, 50, 50))
        c.line(96.5, 30, 96.5, 23, (20, 20, 24), 2); a = math.radians(t * 90); c.line(96.5, 30, 96.5 + math.sin(a) * 7, 30 - math.cos(a) * 7, (150, 30, 30))
        ball(c, 96.5, 30, 1.4, 1.4, (60, 50, 50))
    elif kind == 'cross':
        glow(c, 96.5, 28, 20, '#ffe0a0', (.3, .38, .34, .42)[t])
        c.rect(94, 12, 99, 49, frame); c.rect(86, 20, 107, 25, frame); c.rect(94, 12, 95, 49, hi(frame)); c.rect(86, 20, 107, 21, hi(frame))
        c.rect(99, 12, 99, 49, dk(frame, .3)); c.rect(86, 25, 107, 25, dk(frame, .3)); ball(c, 96.5, 22.5, 2, 2, (200, 60, 70))
    elif kind == 'yinyang':
        ring(c, 96.5, 30, 15, GOLD); ring(c, 96.5, 30, 14.4, dk(GOLD, .3))
        c.ellipse(96.5, 30, 14, 14, (236, 232, 220)); c.ellipse(96.5, 30, 14, 14, (30, 28, 36), cond=lambda x, y: x > 96.5)
        c.ellipse(96.5, 23, 7, 7, (30, 28, 36)); c.ellipse(96.5, 37, 7, 7, (236, 232, 220))
        c.ellipse(96.5, 23, 2, 2, (236, 232, 220)); c.ellipse(96.5, 37, 2, 2, (30, 28, 36))
        for y in range(16, 44):                                   # a soft lit edge on the light half
            for x in range(82, 92):
                if 13 < math.hypot(x - 96.5, y - 30) <= 14:
                    c.set(x, y, (255, 250, 240))


def h_tech(c, t, kind='monitors'):
    if kind == 'monitors':
        glow(c, 96.5, 30, 28, '#80c0ff', .15)
        for i, (x0, y0) in enumerate(((76, 12), (98, 12), (76, 32), (98, 32))):
            screen(c, t, x0 + 3, y0 + 3, x0 + 17, y0 + 15, ((20, 40, 60), (40, 20, 50), (20, 50, 40), (50, 40, 20))[i],
                   ((120, 220, 255), (255, 120, 220), (120, 255, 170), (255, 210, 120))[i], (24, 26, 34), i)
        c.rect(95, 8, 98, 11, (40, 40, 48)); c.rect(96, 0, 97, 8, (40, 40, 48))
    elif kind == 'fan':
        bevel(c, 80, 14, 113, 47, (70, 74, 84), .3)
        for x, y in ((82, 16), (110, 16), (82, 44), (110, 44)):
            rivet(c, x, y, (70, 74, 84))
        c.ellipse(96.5, 30.5, 14, 14, (20, 20, 26))
        a = t * math.pi / 4
        for k in range(4):
            aa = a + k * math.pi / 2
            c.poly([(96.5, 30.5), (96.5 + math.cos(aa) * 12, 30.5 + math.sin(aa) * 12), (96.5 + math.cos(aa + .5) * 11, 30.5 + math.sin(aa + .5) * 11)], (130, 136, 146))
            c.line(96.5, 30.5, 96.5 + math.cos(aa) * 12, 30.5 + math.sin(aa) * 12, (170, 176, 186))
        for r_ in (14, 10, 6):
            ring(c, 96.5, 30.5, r_, (110, 116, 126))
        ball(c, 96.5, 30.5, 2.6, 2.6, (150, 156, 166)); beam(c, (84, 109), (76, 121), 48, 95, '#c8e0ff', .08)
    elif kind == 'board':                                         # departure board
        bevel(c, 72, 18, 121, 35, (24, 24, 30), .25); c.rect(74, 26, 119, 26, (40, 40, 50))
        for row, y in enumerate((21, 24, 28, 31)):
            for x in range(75, 119, 2):
                if (x * 3 + row * 5) % 7 and not (row == 2 and t % 2) and (x - 75) % 16 != 14:
                    c.set(x, y, (255, 180, 60)); c.set(x, y + 1, (200, 130, 40))
        c.rect(84, 14, 85, 17, (60, 60, 70)); c.rect(108, 14, 109, 17, (60, 60, 70))
    elif kind == 'neonbar':
        on = t != 1
        col = (255, 60, 150) if on else (90, 40, 60)
        if on:
            glow(c, 96.5, 30, 24, '#ff50a0', .35)
        bevel(c, 80, 20, 113, 41, (20, 16, 30), .25)
        for x0 in (84, 94, 104):
            c.rect(x0, 24, x0 + 1, 37, col); c.rect(x0, 24, x0 + 5, 25, col); c.rect(x0, 30, x0 + 4, 31, col)
            if on:
                c.set(x0, 24, hi(col, .6))
        c.rect(96, 14, 97, 19, (60, 60, 70))
    elif kind == 'neonsign':                                      # vertical glyph sign (cyber / east)
        col = ((0, 220, 255), (0, 220, 255), (255, 80, 180), (0, 220, 255))[t]
        glow(c, 96.5, 30, 24, col, .3)
        bevel(c, 88, 8, 105, 53, (16, 14, 28), .3); c.rect(86, 12, 87, 13, (70, 70, 80)); c.rect(86, 46, 87, 47, (70, 70, 80))
        for i, y in enumerate((12, 26, 40)):
            c.rect(92, y, 101, y + 1, col); c.rect(92 + i * 2, y, 93 + i * 2, y + 9, col); c.rect(92, y + 8, 101, y + 9, col); c.rect(100 - i * 2, y + 4, 101 - i * 2, y + 5, col)
            c.set(92, y, hi(col, .6))
    elif kind == 'hex':
        bevel(c, 78, 12, 115, 49, (14, 20, 30), .3); glow(c, 96.5, 30, 24, '#60ffb0', .15)
        for y in range(20, 48, 4):
            c.rect(80, y, 113, y, (20, 30, 40))
        for i in range(10):
            x = 81 + i * 3; h = 6 + (i * 5 + t * 2) % 22
            c.rect(x, 47 - h, x + 1, 47, (60, 255, 170) if h < 20 else (255, 90, 90)); c.set(x, 47 - h, (220, 255, 240))
        c.rect(80, 16, 113, 16, (60, 255, 170)); c.rect(80, 14, 90, 14, (120, 255, 200))
    elif kind == 'eye':                                           # surveillance camera + red eye
        s = SW[t] * 4
        bevel(c, 92, 8, 101, 12, (60, 64, 74), .3); c.line(96.5, 12, 96.5 + s, 22, (60, 64, 74), 2)
        bevel(c, 90 + s, 22, 103 + s, 28, (90, 96, 108), .3); c.rect(103 + s, 23, 105 + s, 27, (70, 76, 88))
        c.rect(105 + s, 24, 105 + s, 26, (255, 60, 60) if t % 2 else (110, 30, 30))
        if t % 2:
            glow(c, 106 + s, 25, 6, '#ff4040', .5)
        c.set(91 + s, 24, (150, 156, 170))


HI = lambda n, cat, tags, fn, *a, **k: P('high.' + n, cat, 'high', tags, fn, *a, **k)
HI('win.eve', 'arch', 'window tavern rustic home fantasy', h_window, ('#3a4a7a', '#a87890', '#f0a870'))
HI('win.day', 'arch', 'window tavern rustic home fantasy shop', h_window, ('#8ab4e2', '#cfe0f2'))
HI('win.grey', 'arch', 'window tavern rustic home horror', h_window, ('#7a8698', '#aab4c0'), (54, 36, 26), 'rect', 'rain')
HI('win.moon', 'arch', 'window home horror mansion rustic', h_window, ('#141a40', '#34406e'), (40, 30, 30), 'rect', 'moon')
HI('win.white', 'arch', 'window medical modern office school', h_window, ('#a8d0f0', '#d4e8f8'), (230, 236, 236))
HI('win.city', 'arch', 'window home modern corp', h_window, ('#3a3e74', '#8a6a90', '#e89a7a'), (236, 230, 220), 'wide', 'city')
HI('win.cityday', 'arch', 'window office modern home', h_window, ('#8ab4e2', '#dce8f2'), (90, 96, 108), 'wide', 'city')
HI('win.neon', 'arch', 'window cyber club', h_window, ('#1a1030', '#6a2a5a'), (40, 44, 60), 'wide', 'neon')
HI('win.blinds', 'arch', 'window police office modern', h_window, ('#2a3050', '#4a4a6a'), (60, 66, 80), 'wide', 'blinds')
HI('win.round', 'arch', 'window wuxia tea mansion', h_window, ('#cfe4d8', '#9ac0a8'), (70, 40, 34), 'round')
HI('win.port', 'arch', 'window ship nautical', h_window, ('#9ac4e8', '#4a80b8'), (150, 116, 60), 'round', 'sea')
HI('win.barred', 'arch', 'window prison dungeon police crypt', h_window, ('#8aa0c8', '#5a6a9a'), (50, 46, 56), 'barred')
for _k, _tg in (('antlers', 'trophy tavern rustic cabin'), ('swords', 'trophy tavern castle military'), ('fish', 'trophy tavern nautical ship'),
                ('skull', 'trophy horror crypt camp'), ('shield', 'trophy faction castle sect military'), ('axes', 'trophy castle forge military')):
    HI('trophy.' + _k, 'decor', _tg, h_trophy, _k)
for _k, _tg in (('portrait', 'picture mansion noble horror study'), ('landscape', 'picture home mansion office tavern'), ('pair', 'picture home modern office medical'),
                ('scroll', 'picture wuxia tea sect'), ('ink', 'picture wuxia tea home'), ('map', 'picture military study ship office'),
                ('board', 'picture police tavern street'), ('mirror', 'picture mansion home noble'), ('clock', 'picture transit office school home modern'),
                ('cross', 'picture temple sacred'), ('yinyang', 'picture wuxia sect temple')):
    HI('pic.' + _k, 'decor', _tg, h_picture, _k)
for _k, _tg in (('monitors', 'screen tech cyber police corp'), ('fan', 'screen industrial under garage tech'), ('board', 'screen transit modern'),
                ('neonbar', 'screen club cyber diner'), ('neonsign', 'screen cyber wuxia street'), ('hex', 'screen tech lab ship-scifi'), ('eye', 'screen tech corp prison')):
    HI('tech.' + _k, 'decor', _tg, h_tech, _k)


# ======================================================================= LOW centre (x 72..121, y 54..75)
def l_piece(c, t, kind):
    if kind == 'barrel':
        barrel(c, t, 90, 75, 15, 15)
    elif kind == 'barrels':
        barrel(c, t, 76, 75, 14, 14); barrel(c, t, 92, 75, 14, 16, (124, 84, 50)); barrel(c, t, 108, 75, 12, 12, (100, 64, 38))
    elif kind == 'crates':
        crate(c, t, 78, 75, 14); crate(c, t, 96, 75, 10, (136, 96, 56))
        for dx, dy, r_ in ((0, 0, 6), (8, -2, 5.2)):                   # grain sacks
            ball(c, 110 + dx, 70 + dy, r_, 5, (170, 150, 110)); c.rect(109 + dx, 64 + dy, 111 + dx, 65 + dy, (130, 110, 76))
        c.line(106, 68, 112, 70, (140, 120, 84))
    elif kind == 'bench':
        grain(c, 76, 58, 117, 61, (110, 76, 48), 1); c.rect(76, 58, 117, 58, (150, 106, 68)); c.rect(76, 61, 117, 61, (70, 48, 30))
        grain(c, 76, 66, 117, 69, (130, 90, 56), 3); c.rect(76, 66, 117, 66, (176, 128, 82)); c.rect(76, 69, 117, 69, (80, 56, 34))
        for x in (78, 114):
            c.rect(x, 62, x + 1, 65, (50, 50, 56)); c.rect(x, 70, x + 1, 75, (50, 50, 56)); c.rect(x - 1, 74, x + 2, 75, (40, 40, 46))
    elif kind == 'table':
        grain(c, 86, 62, 107, 65, (130, 86, 50), 2); c.rect(86, 62, 107, 62, (186, 132, 80)); c.rect(86, 65, 107, 65, (80, 52, 32))
        cyl(c, 94, 66, 99, 73, (78, 50, 32)); c.rect(90, 74, 103, 75, (60, 38, 26)); c.rect(90, 74, 103, 74, (96, 64, 40))
        c.rect(97, 60, 101, 61, (160, 124, 44)); candle(c, 99, 54, t, 2, 10); mug(c, 88, 55)
        for sx in (74, 112):
            grain(c, sx, 67, sx + 7, 69, (150, 104, 64), sx); c.rect(sx, 67, sx + 7, 67, (196, 146, 96)); cyl(c, sx + 2, 70, sx + 5, 75, (84, 54, 34))
    elif kind == 'chest':
        grain(c, 84, 60, 109, 75, (110, 74, 46), 1); c.rect(108, 61, 109, 75, (70, 46, 28))
        cyl(c, 84, 56, 109, 63, (150, 104, 64), horiz=True, lit=.2)
        c.rect(84, 64, 109, 65, GOLD); c.rect(84, 64, 109, 64, (255, 230, 140))
        bevel(c, 94, 63, 99, 70, GOLD, .35); c.rect(96, 67, 97, 68, (40, 30, 20))
        for x in (89, 103):
            c.rect(x, 56, x + 1, 75, (70, 70, 80)); c.set(x, 58, (150, 150, 160)); c.set(x, 72, (150, 150, 160))
    elif kind == 'tea':
        grain(c, 80, 66, 113, 68, (96, 50, 40), 2); c.rect(80, 66, 113, 66, (150, 86, 66))
        cyl(c, 84, 69, 87, 75, (70, 36, 30)); cyl(c, 106, 69, 109, 75, (70, 36, 30))
        ball(c, 96.5, 61, 5, 3.6, (120, 150, 130)); c.rect(94, 57, 99, 57, (150, 180, 160)); c.set(96, 56, (170, 200, 180))
        c.line(101, 60, 104, 58, (120, 150, 130), 2); smoke(c, 104, 55, t, 2, (240, 240, 240), .35, 2, 4)
        for x in (86, 104):
            c.rect(x, 62, x + 3, 65, (230, 230, 220)); c.rect(x, 62, x + 3, 62, (250, 250, 244)); c.rect(x + 3, 63, x + 3, 65, (190, 190, 180))
    elif kind == 'sofa':
        rp = ramp((96, 76, 124))
        c.rect(76, 56, 117, 66, rp[2]); c.rect(76, 56, 117, 57, rp[3]); c.rect(96, 58, 96, 65, rp[1])
        bevel(c, 74, 64, 119, 72, rp[2], .3); c.rect(80, 64, 94, 64, rp[4]); c.rect(98, 64, 113, 64, rp[4]); c.rect(96, 65, 96, 71, rp[1])
        for ax in (72, 116):
            cyl(c, ax, 60, ax + 5, 72, (96, 76, 124)); c.rect(ax, 60, ax + 5, 60, rp[4])
        c.rect(76, 73, 78, 75, (60, 44, 30)); c.rect(115, 73, 117, 75, (60, 44, 30))
    elif kind == 'gurney':
        bevel(c, 76, 60, 117, 63, (236, 240, 244), .2); c.rect(76, 64, 117, 65, (150, 156, 166)); bevel(c, 80, 56, 91, 60, (250, 250, 250), .15)
        c.rect(92, 58, 115, 60, (150, 200, 230)); c.rect(92, 58, 115, 58, (190, 226, 246))
        c.line(80, 66, 112, 74, (120, 126, 136)); c.line(112, 66, 80, 74, (120, 126, 136))
        for x in (80, 112):
            ball(c, x, 74, 1.6, 1.6, (30, 30, 36))
    elif kind == 'incense':
        c.poly([(86, 66), (107, 66), (105, 75), (88, 75)], (100, 84, 50)); bevel(c, 84, 64, 109, 65, (140, 116, 66), .3)
        cyl(c, 88, 58, 105, 63, (120, 100, 58), horiz=True); c.rect(88, 58, 105, 58, (170, 146, 90))
        for x in (93, 96.5, 100):
            c.rect(x, 52, x, 57, (150, 70, 60)); c.set(x, 51, (255, 120, 60) if (t + int(x)) % 2 else (255, 200, 120))
        for x in (82, 108):
            c.rect(x, 68, x + 3, 70, (140, 116, 66)); c.set(x + 1, 68, (190, 166, 110))
        smoke(c, 96.5, 48, t, 6, (236, 232, 228), .45, 3.2, 6)
    elif kind == 'rubble':
        for x, y, r_ in ((80, 72, 6), (92, 70, 8), (106, 72, 6.8), (98, 64, 4.8), (114, 72, 4)):
            ball(c, x, y, r_, r_ * .7, (110, 106, 112))
            c.line(x - r_ * .5, y + r_ * .2, x + r_ * .3, y - r_ * .3, (80, 76, 84))
        cyl(c, 86, 56, 89, 72, (130, 126, 132)); c.rect(84, 56, 91, 57, (170, 166, 170)); c.line(86, 56, 89, 60, (90, 86, 94))
        for x, y in ((100, 74), (84, 75), (110, 66)):
            c.rect(x, y, x + 1, y, (150, 146, 150))
    elif kind == 'bowls':                                         # twin fire bowls
        for tx in (80, 112):
            glow(c, tx, 54, 18 + t % 2 * 2, '#ff9a40', .5)
            c.poly([(tx - 7, 60), (tx + 7, 60), (tx + 5, 65), (tx - 5, 65)], (150, 110, 50)); c.rect(tx - 7, 60, tx + 7, 60, (200, 160, 80))
            c.line(tx - 7, 60, tx - 5, 65, (190, 150, 70)); c.line(tx + 7, 60, tx + 5, 65, (110, 80, 34))
            cyl(c, tx - 1, 66, tx + 1, 72, (120, 86, 40)); c.rect(tx - 5, 73, tx + 5, 75, (120, 86, 40)); c.rect(tx - 5, 73, tx + 5, 73, (170, 130, 66))
            for i, dx in enumerate((-3, 0, 3)):
                flame(c, tx + dx, 59, t, i + tx, big=dx == 0)
    elif kind == 'anvil':
        c.rect(86, 62, 107, 66, (70, 72, 82)); c.rect(86, 62, 107, 62, (150, 154, 166)); c.poly([(78, 62), (86, 62), (86, 65)], (70, 72, 82)); c.line(78, 62, 86, 62, (150, 154, 166))
        c.rect(92, 67, 101, 71, (60, 62, 70)); c.rect(88, 72, 105, 75, (60, 62, 70)); c.rect(88, 72, 105, 72, (100, 102, 114))
        bevel(c, 110, 64, 119, 75, (96, 66, 44), .3); c.rect(112, 66, 117, 69, (60, 100, 150)); c.rect(112, 66, 117, 66, (110, 150, 200))
        c.rect(98, 60, 104, 61, (255, 150, 60) if t % 2 else (220, 90, 40))
    elif kind == 'planter':
        bevel(c, 76, 66, 117, 75, (150, 144, 136), .3); c.rect(76, 66, 117, 67, (190, 184, 176))
        for i, x in enumerate(range(80, 116, 6)):
            ball(c, x, 62 - i % 2 * 2, 4.6, 4, (60, 130, 70) if i % 2 else (90, 160, 90))
            col = ((240, 120, 150), (240, 220, 90), (250, 250, 250))[i % 3]
            c.rect(x - 1, 57 - i % 2 * 2, x, 58 - i % 2 * 2, col); c.set(x + 2, 60 - i % 2 * 2, col)
    elif kind == 'fountain':
        c.ellipse(96.5, 70, 22, 5, (150, 150, 160)); c.ellipse(96.5, 70, 22, 5, (120, 120, 132), cond=lambda x, y: y > 71)
        c.ellipse(96.5, 69, 18, 3.2, (90, 150, 200)); c.ellipse(96.5, 68.5, 14, 1.8, (120, 180, 220))
        cyl(c, 94, 56, 99, 68, (170, 170, 180)); ball(c, 96.5, 56, 8, 2.4, (170, 170, 180)); c.ellipse(96.5, 55.6, 6, 1.2, (120, 180, 220))
        for i in range(8):
            a = (i * 2 + t) % 9
            c.set(90 + (i * 3 + t * 2) % 14, 58 + (i + t) % 8, (220, 240, 255))
        for s in (-1, 1):
            for k in range(6):
                c.set(96.5 + s * (2 + k * 1.6), 55 + k * k * .4, (200, 230, 250) if (k + t) % 2 else (150, 200, 240))
    elif kind == 'coffin':
        c.poly([(76, 62), (84, 58), (117, 58), (117, 72), (84, 72), (76, 68)], (70, 50, 44))
        c.poly([(76, 62), (84, 58), (117, 58), (117, 60), (84, 60), (78, 63)], (110, 84, 70))
        c.rect(84, 58, 84, 72, (90, 66, 56)); c.rect(84, 72, 117, 72, (40, 28, 24)); c.rect(116, 59, 117, 72, (50, 36, 30))
        c.rect(98, 61, 99, 69, (150, 130, 90)); c.rect(94, 63, 103, 64, (150, 130, 90))
    elif kind == 'console':
        c.poly([(76, 60), (117, 60), (119, 75), (74, 75)], (60, 66, 84)); c.rect(76, 60, 117, 61, (120, 128, 150))
        for i, x in enumerate(range(80, 116, 4)):
            c.rect(x, 64, x + 1, 65, ((0, 220, 255), (255, 180, 60), (255, 60, 80), (120, 255, 140))[(i + t) % 4]); c.rect(x, 68, x + 2, 69, (30, 34, 46))
        for x in range(82, 114, 8):
            c.rect(x, 72, x + 5, 72, (44, 48, 62))
    elif kind == 'spools':
        for x in (84, 106):
            ball(c, x, 66, 9, 9, (130, 96, 60)); ring(c, x, 66, 9, (90, 64, 40)); ring(c, x, 66, 6, (110, 80, 50))
            c.ellipse(x, 66, 4, 4, (30, 30, 36)); ball(c, x, 66, 1.6, 1.6, (130, 96, 60))
        c.line(92, 72, 100, 75, (30, 30, 36), 2); c.line(76, 74, 80, 70, (30, 30, 36))
    elif kind == 'bones':
        skull(c, 88, 69)
        for x0, y0, x1, y1 in ((96, 72, 112, 74), (100, 68, 116, 70), (76, 74, 84, 75)):
            bone(c, x0, y0, x1, y1)
    elif kind == 'altar':
        bevel(c, 82, 62, 111, 67, (190, 176, 160), .3); c.rect(86, 68, 107, 75, (160, 146, 130)); c.rect(86, 68, 107, 68, (130, 118, 104))
        c.rect(90, 60, 103, 61, (150, 40, 40)); c.rect(90, 60, 103, 60, (190, 70, 60))
        for i, x in enumerate((84, 109)):
            c.rect(x - 1, 60, x + 1, 61, (160, 124, 44)); candle(c, x, 54, t, i, 10)
        ball(c, 96.5, 57, 4, 2.8, GOLD); c.rect(94, 59, 99, 59, dk(GOLD, .3))
    elif kind == 'desk':
        bevel(c, 78, 60, 115, 63, (130, 96, 64), .3); cyl(c, 80, 64, 83, 75, (96, 66, 44)); cyl(c, 110, 64, 113, 75, (96, 66, 44))
        grain(c, 84, 64, 109, 69, (110, 80, 54), 2); c.rect(95, 66, 98, 66, GOLD)
        c.rect(86, 58, 97, 59, (236, 228, 206)); c.rect(88, 58, 95, 58, (200, 192, 170))
        c.line(104, 58, 108, 50, (240, 240, 240)); c.line(105, 58, 109, 51, (210, 210, 220)); ball(c, 104, 58, 2.4, 1.6, (30, 30, 50))
    elif kind == 'weapons':                                       # weapon crate with swords
        grain(c, 80, 62, 113, 75, (110, 78, 50), 2); c.rect(80, 62, 113, 63, (150, 110, 70)); c.rect(112, 63, 113, 75, (70, 50, 32))
        c.rect(80, 68, 113, 69, (70, 70, 80)); c.rect(80, 68, 113, 68, (120, 120, 130))
        for i, x in enumerate(range(84, 112, 6)):
            tip = (x + 1 - i % 2 * 4, 48 - i % 3 * 2)
            c.line(x, 61, tip[0], tip[1], STEEL, 2); c.line(x - 1, 61, tip[0] - 1, tip[1], (240, 244, 250))
            c.rect(x - 3, 59, x + 2, 60, (150, 120, 60)); c.rect(x - 3, 59, x + 2, 59, (200, 170, 90))
    elif kind == 'cart':
        bevel(c, 80, 58, 107, 67, (130, 90, 56), .3); grain(c, 81, 60, 106, 66, (130, 90, 56), 3)
        for wx in (86, 102):
            ball(c, wx, 71, 4.4, 4.4, (80, 58, 40)); ring(c, wx, 71, 4.4, (60, 44, 34))
            for k in range(4):
                a = k * math.pi / 4
                c.line(wx - math.cos(a) * 3.6, 71 - math.sin(a) * 3.6, wx + math.cos(a) * 3.6, 71 + math.sin(a) * 3.6, (110, 80, 54))
        c.line(107, 64, 119, 58, (110, 76, 48), 2)
        for i, x in enumerate(range(82, 106, 5)):
            ball(c, x + 2, 56, 3, 2.6, ((220, 90, 60), (240, 190, 70), (110, 170, 80), (200, 130, 60))[i % 4])
    elif kind == 'cushions':
        for i, x in enumerate((82, 96.5, 111)):
            col, top = (K1, (60, 100, 76), K1)[i], (K2, (96, 140, 100), K2)[i]
            c.ellipse(x, 71, 7, 3.4, col); c.ellipse(x, 70, 4.6, 1.6, top)
            c.set(x - 6, 69, top); c.set(x + 6, 69, top)
    elif kind == 'dumpster':
        bevel(c, 78, 58, 115, 75, (40, 66, 52), .3); c.rect(76, 56, 117, 58, (30, 50, 40)); c.rect(76, 56, 117, 56, (60, 90, 70))
        c.rect(80, 62, 113, 63, (56, 90, 70)); c.rect(80, 62, 113, 62, (76, 110, 90))
        for x in range(84, 112, 6):
            c.rect(x, 64, x, 73, (34, 56, 44))
        c.rect(86, 66, 96, 70, (236, 232, 220)); ball(c, 110, 54, 4.6, 3, (54, 56, 66)); c.rect(104, 55, 108, 56, (180, 170, 140))
        for x in (80, 112):
            ball(c, x, 75, 1.6, 1.2, (20, 20, 24))


LO = lambda n, cat, tags: P('low.' + n, cat, 'low', tags, l_piece, n)
for _n, _cat, _tg in (
        ('barrel', 'prop', 'tavern rustic ship storage'), ('barrels', 'prop', 'tavern rustic ship storage cellar'), ('crates', 'prop', 'storage rustic ship shop mine military'),
        ('bench', 'furn', 'rustic tavern transit street temple garden'), ('table', 'furn', 'tavern rustic home'), ('chest', 'prop', 'rustic castle ship camp noble'),
        ('tea', 'furn', 'wuxia tea home'), ('sofa', 'furn', 'home modern office corp'), ('gurney', 'furn', 'medical lab horror'), ('incense', 'prop', 'wuxia temple sacred sect'),
        ('rubble', 'prop', 'ruin cave mine horror dungeon desert'), ('bowls', 'light', 'noble castle temple sacred sect'), ('anvil', 'furn', 'forge military'),
        ('planter', 'decor', 'garden noble modern corp office'), ('fountain', 'arch', 'garden noble street wuxia'), ('coffin', 'furn', 'crypt horror'),
        ('console', 'furn', 'tech cyber ship-scifi lab industrial'), ('spools', 'prop', 'industrial garage cyber under'), ('bones', 'prop', 'horror dungeon crypt cave desert'),
        ('altar', 'furn', 'temple sacred magic'), ('desk', 'furn', 'study office police school military'), ('weapons', 'prop', 'military castle sect training camp'),
        ('cart', 'prop', 'shop rustic street farm'), ('cushions', 'furn', 'wuxia tea sect faction'), ('dumpster', 'prop', 'alley modern street cyber')):
    LO(_n, _cat, _tg)
