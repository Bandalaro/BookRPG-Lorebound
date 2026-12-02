"""Parts kit, part 3: floor-side props (x 0..35, drawn left), faction banners / emblems / flags,
exterior mid structures (bottom at y 75) and exterior near frames.  All coordinates are 192x96 space on a Hi surface (baked at 384x192, see room_kit)."""
import math, random
from lib import ramp, mix
from room_kit import (BW, BH, NW, NH, Hi, native, C, dmix, grad, ridge, glow, stars, bricks, window_grid, n2, vn2, gcol, tint, tint_rect, beam, flame, torch, candle, smoke, persp_floor, rock_tex, arch_window, rect_window, shelf, lamp_post, PP, SW,
                      P, PV, K1, K2, K3, flipped, ring, hi, dk, box, pine, fx_embers)
from room_kit_b import GOLD, IRON, STEEL, screen, ball, cyl, inset, shade_floor, b_bed, b_sofa, b_vending, t_throne, b_statue_niche
from room_kit import vgrad, KIT


# ======================================================================= local shading helpers
def _tones(col):
    """5-step ramp, darkest..lightest. Faction keys stay exact (K1 shades to K3) so the runtime swap still finds them."""
    col = C(col)
    if col == K1:
        return [K3, K3, K1, K1, K1]
    if col in (K2, K3):
        return [col] * 5
    return ramp(col)


def _band(c, x, y, r, L, dither=True):
    """Posterised tone L (0..4) with a one-step checker dither only at the band seams."""
    L = max(0., min(4., L)); i = min(3, int(L)); f = L - i
    if not dither:
        c.set(x, y, r[i + (f >= .5)]); return
    c.set(x, y, r[i] if f < .42 else r[i + 1] if f > .58 else (r[i + 1] if (int(x) + int(y)) % 2 else r[i]))


@native('x0:x y0:x x1:X y1:X cond:C')
def _cyl(c, x0, y0, x1, y1, col, light=.3, lo=.5, top=3.2, cond=None):
    """Vertical cylinder (pole, trunk, pillar, can): lit from the upper left."""
    r = _tones(col); w = max(1., x1 - x0 + 1)
    for x in range(int(x0), int(x1) + 1):
        L = lo + (top - lo) * max(0., math.cos(((x - x0 + .5) / w - light) * math.pi * .95))
        for y in range(int(y0), int(y1) + 1):
            if cond is None or cond(x, y):
                _band(c, x, y, r, L, w > 10)


@native('cx:c cy:c rx:L ry:L cond:C')
def _orb(c, cx, cy, rx, ry, col, cond=None, lo=.3, top=3.8):
    """Shaded ellipsoid (rock, bush clump, pot, head, fruit)."""
    r = _tones(col)
    for y in range(int(cy - ry) - 1, int(cy + ry) + 2):
        for x in range(int(cx - rx) - 1, int(cx + rx) + 2):
            nx, ny = (x - cx) / rx, (y - cy) / ry; d = nx * nx + ny * ny
            if d > 1 or (cond and not cond(x, y)):
                continue
            dot = -.45 * nx - .55 * ny + .7 * math.sqrt(1 - d)
            _band(c, x, y, r, lo + (top - lo) * max(0., dot))


@native('x0:x y0:x x1:X y1:X')
def _slab(c, x0, y0, x1, y1, col):
    """Flat lit block: light top + left edge, dark right + bottom edge."""
    r = _tones(col)
    c.rect(x0, y0, x1, y1, r[2]); c.rect(x0, y0 + 1, x0, y1, r[3]); c.rect(x1, y0 + 1, x1, y1, r[1])
    c.rect(x0 + 1, y1, x1, y1, r[1]); c.rect(x0, y0, x1, y0, r[4])


@native('x0:x y0:x x1:X y1:X step:L')
def _planks(c, x0, y0, x1, y1, col, step=4, vert=False, seed=0):
    """Boards: lit block, plank seams, sparse grain flecks and a knot or two."""
    r = _tones(col); _slab(c, x0, y0, x1, y1, col)
    for y in range(int(y0) + 1, int(y1)):
        for x in range(int(x0) + 1, int(x1)):
            k = (x - x0) if vert else (y - y0)
            if k % step == 0:
                c.set(x, y, r[0] if k % (step * 2) == 0 else r[1])
            elif n2(x // (1 if vert else 5), y // (5 if vert else 1), seed + 7) < .12:
                c.set(x, y, r[1])
            elif k % step == 1 and n2(x, y, seed) < .3:
                c.set(x, y, r[3])


@native('x:x y0:x y1:X w:L')
def _pole(c, x, y0, y1, col, w=2):
    _cyl(c, x, y0, x + w - 1, y1, col, .25, .8, 2.7)


@native('x:x y:X w:L h:L')
def _barrel(c, x, y, w, h, wood=(110, 70, 40)):
    """Upright cask (native): staves bulging at the waist and lit from the left, stave joints with a lit lip,
    two banded iron hoops with rivets and a glint, a lid rim with the head boards behind it."""
    r = ramp(wood); y0 = y - h + 1; hp = ramp((84, 84, 94))
    cx = x + (w - 1) / 2
    for yy in range(y0, y + 1):
        g = (yy - y0) / max(1, h - 1) * 2 - 1
        ins = 2.4 * g ** 4
        for xx in range(int(x + ins), int(x + w - ins + .5)):
            u = (xx - x + .5) / w
            L = .45 + 3.4 * max(0., math.cos((u - .34) * math.pi * .95)) - .35 * abs(g) ** 3
            _band(c, xx, yy, r, L)
            k = (xx - x) % 7
            if 0 < xx - x < w - 1 and xx - x > ins + 1:
                if k == 3:
                    c.set(xx, yy, r[1] if L > 1.6 else r[0])
                elif k == 4 and L > 1.2:
                    c.set(xx, yy, mix(c.get(xx, yy), r[4], .25))
                elif n2(xx, yy // 3, 5) < .05:
                    c.set(xx, yy, mix(c.get(xx, yy), r[0], .4))
    for hy in (y0 + 6, y - 7):
        g = (hy - y0) / max(1, h - 1) * 2 - 1
        ins = int(2.4 * g ** 4)
        _cyl(c, x + ins, hy, x + w - 1 - ins, hy + 3, (84, 84, 94), .34)
        c.rect(x + ins + 1, hy, x + w - 2 - ins, hy, hp[3]); c.rect(x + ins, hy + 4, x + w - 1 - ins, hy + 4, mix(r[0], hp[0], .5))
        for rx in range(x + ins + 4, x + w - ins - 2, 9):
            c.set(rx, hy + 1, hp[4]); c.set(rx + 1, hy + 2, hp[0])
        c.set(x + int(w * .3), hy + 1, (230, 232, 240)); c.set(x + int(w * .3) + 1, hy + 1, (200, 204, 214))
    ins = 2
    c.rect(x + ins, y0, x + w - 1 - ins, y0 + 1, r[3]); c.rect(x + ins + 1, y0, x + w - 2 - ins, y0, r[4])
    c.rect(x + ins + 2, y0 + 2, x + w - 3 - ins, y0 + 3, r[0]); c.rect(x + ins + 3, y0 + 2, x + int(w * .45), y0 + 2, r[1])
    c.rect(x + ins, y, x + w - 1 - ins, y, mix(r[0], (10, 8, 18), .4))


@native('x:x y:X s:L')
def _crate(c, x, y, s, wood=(150, 110, 64)):
    """Slatted crate (native): framed edges with a lit bevel, horizontal slats with grain and dark gaps, a diagonal
    brace, nail heads with a glint, contact shadow line."""
    r = ramp(wood); x1, y0 = x + s, y - s + 1
    c.rect(x, y0, x1, y, r[2])
    for yy in range(y0 + 4, y - 3):
        for xx in range(x + 4, x1 - 3):
            k = (yy - y0 - 4) % 8
            if k == 7:
                col = r[0]
            elif k == 0:
                col = r[3]
            else:
                g = vn2(xx * .25 + yy * 3, yy, 2.5, int(s) + 3)
                col = r[1] if g < .26 else mix(r[2], r[3], .5) if g > .78 else r[2]
            c.set(xx, yy, col)
    c.line(x + 4, y - 5, x1 - 4, y0 + 4, r[3], 3); c.line(x + 5, y - 3, x1 - 3, y0 + 5, r[1])
    c.line(x + 4, y - 6, x1 - 5, y0 + 4, r[4])
    c.rect(x, y0, x1, y0 + 3, r[3]); c.rect(x, y - 3, x1, y, r[1]); c.rect(x, y0, x + 3, y, r[3]); c.rect(x1 - 3, y0, x1, y, r[1])
    c.rect(x, y0, x1, y0, r[4]); c.rect(x, y0, x, y, r[4]); c.rect(x1, y0, x1, y, r[0]); c.rect(x, y, x1, y, r[0])
    c.rect(x + 3, y0 + 4, x1 - 4, y0 + 4, r[0]); c.rect(x + 4, y0 + 4, x + 4, y - 4, r[1])
    for nx, ny in ((x + 2, y0 + 2), (x1 - 2, y0 + 2), (x + 2, y - 2), (x1 - 2, y - 2)):
        c.set(nx, ny, (90, 86, 92)); c.set(nx - 1, ny - 1, (220, 216, 206))


# ======================================================================= SIDE props
def s_barrels(c, t, x=2, y=89):
    _barrel(c, x, y, 16, 18); _barrel(c, x + 18, y - 2, 14, 16, (120, 82, 50)); _barrel(c, x + 8, y - 18, 14, 14, (100, 64, 38))
    c.rect(x + 1, y + 1, x + 31, y + 1, (30, 24, 30))


def s_crates(c, t, x=2, y=89, wood=(150, 110, 64)):
    _crate(c, x, y - 2, 16, wood); _crate(c, x + 16, y, 12, wood); _crate(c, x + 4, y - 18, 12, mix(C(wood), (90, 60, 40), .3))
    c.rect(x, y + 1, x + 28, y + 1, (30, 24, 30))


def s_sacks(c, t, x=4, y=89):
    for dx, dy, rr in ((0, 0, 9), (16, 0, 8), (8, -10, 8)):
        cx, cy = x + 8 + dx, y - 6 + dy
        _orb(c, cx, cy, rr, 6.8, (170, 150, 110), cond=lambda xx, yy, b=cy + 6: yy <= b)
        for yy in range(int(cy - 5), int(cy + 6)):
            for xx in range(int(cx - rr + 2), int(cx + rr - 1)):
                if (xx * 3 + yy * 5) % 11 == 0 and ((xx - cx) / rr) ** 2 + ((yy - cy) / 6.8) ** 2 < .7:
                    tint(c, xx, yy, (90, 70, 50), .35)
        c.rect(cx - 2, cy - 9, cx + 1, cy - 7, (186, 166, 124)); c.rect(cx - 3, cy - 10, cx + 2, cy - 10, (204, 186, 146))
        c.rect(cx - 2, cy - 7, cx + 1, cy - 7, (110, 90, 62)); c.set(cx + 2, cy - 6, (110, 90, 62))
        c.line(cx - rr + 3, cy + 1, cx + rr - 3, cy + 2, (150, 128, 90))


def s_rack(c, t, x=4, y=89, east=False):
    wd = (96, 64, 44)
    _pole(c, x, y - 24, y, wd); _pole(c, x + 24, y - 24, y, wd)
    for yy in (y - 20, y - 6):
        _slab(c, x, yy, x + 25, yy + 1, (120, 84, 56))
    for i, sx in enumerate((x + 6, x + 12, x + 18)):
        c.set(sx, y - 21, (50, 34, 24))
        if not east and i == 1:                                     # sword: blade, fuller, guard, grip, pommel
            c.rect(sx - 1, y - 40, sx + 1, y - 28, STEEL); c.rect(sx - 1, y - 40, sx - 1, y - 28, (240, 244, 250))
            c.rect(sx + 1, y - 40, sx + 1, y - 28, (130, 136, 150)); c.set(sx, y - 42, (240, 244, 250)); c.set(sx, y - 41, STEEL)
            c.rect(sx - 4, y - 27, sx + 4, y - 26, GOLD); c.set(sx - 4, y - 27, (255, 230, 150))
            c.rect(sx, y - 25, sx + 1, y - 19, (90, 50, 40)); c.set(sx, y - 23, (130, 80, 60)); c.rect(sx - 1, y - 18, sx + 1, y - 17, GOLD)
            c.rect(sx, y - 16, sx, y - 2, (60, 44, 32))
            continue
        _pole(c, sx, y - 40, y - 1, (140, 108, 76))
        if east:                                                    # spear with a red tassel
            c.poly([(sx - 1, y - 40), (sx + 3, y - 40), (sx + 1, y - 50)], STEEL); c.line(sx + 1, y - 49, sx + 1, y - 41, (240, 244, 250))
            for k in range(6):
                c.set(sx - 1 + k % 3 + SW[(t + k) % 4] * (k > 2), y - 39 + k, (210, 40, 50) if k % 2 else (160, 24, 40))
        else:                                                       # leaf-bladed spear
            c.poly([(sx - 2, y - 42), (sx + 1, y - 50), (sx + 4, y - 42), (sx + 1, y - 40)], (200, 206, 216)); c.line(sx + 1, y - 49, sx + 1, y - 41, (240, 244, 250))
            c.rect(sx, y - 40, sx + 1, y - 39, (70, 60, 56))


def s_shield(c, t, x=6, y=89, col=K1, trim=K2):
    _pole(c, x + 10, y - 8, y, (96, 64, 44)); _slab(c, x + 4, y - 1, x + 18, y, (70, 46, 32))
    pts = [(x, y - 33), (x + 23, y - 33), (x + 23, y - 18), (x + 11.5, y - 5), (x, y - 18)]
    c.poly(pts, col)
    c.poly([(x + 13, y - 33), (x + 23, y - 33), (x + 23, y - 18), (x + 13, y - 7)], K3 if col == K1 else dk(col, .25))
    for i in range(len(pts)):
        (ax, ay), (bx, by) = pts[i], pts[(i + 1) % len(pts)]
        c.line(ax, ay, bx, by, trim)
    c.rect(x, y - 33, x + 23, y - 32, trim)
    c.rect(x + 11, y - 31, x + 12, y - 8, trim); c.rect(x + 3, y - 25, x + 20, y - 24, trim)
    c.rect(x + 10, y - 26, x + 13, y - 23, trim); c.set(x + 11, y - 25, (255, 255, 255))


def s_brazier(c, t, x=20, y=89, r=32, col='#ff9a40'):
    glow(c, x, y - 28, r + t % 2, col, .55, r * .75)
    for lx, fx_ in ((x - 6, x - 10), (x + 6, x + 10)):               # splayed legs
        c.line(lx, y - 14, fx_, y, (50, 42, 46)); c.line(lx + 1, y - 14, fx_ + 1, y, (80, 70, 74))
    _cyl(c, x - 2, y - 16, x + 1, y - 1, (70, 62, 66)); _slab(c, x - 6, y - 1, x + 5, y, (44, 38, 42))
    for yy in range(y - 24, y - 15):                                # iron bowl
        f = (yy - (y - 24)) / 8; hw = 10 - f * 4
        for xx in range(int(x - hw), int(x + hw) + 1):
            _band(c, xx, yy, ramp((74, 64, 66)), .6 + 3 * max(0., math.cos(((xx - x + hw) / (2 * hw) - .3) * math.pi)))
    c.rect(x - 11, y - 25, x + 11, y - 24, (120, 106, 108)); c.rect(x - 11, y - 25, x + 11, y - 25, (160, 148, 150))
    for xx in range(x - 9, x + 10, 3):
        c.set(xx, y - 21, (40, 34, 38))
    for xx in range(x - 9, x + 10):
        c.set(xx, y - 26, (255, 120, 40) if n2(xx, t, 5) < .35 else (110, 40, 30))
    for i, dx in enumerate((-6, 0, 6)):
        flame(c, x + dx, y - 27, t, i, big=i == 1)
    fx_embers(c, t, x, y - 32, 3, 10, 8)


def s_beacon(c, t):
    glow(c, 20, 56, 40 + t % 2, '#ff9a40', .6, 30)
    for i, (x0, x1, y) in enumerate(((4, 35, 89), (8, 33, 83), (6, 35, 77), (10, 31, 71))):
        wd = (96, 62, 40) if i % 2 else (116, 78, 48)
        for yy in range(y - 4, y + 1):                                 # one log lying across: lit top, shaded belly
            for xx in range(x0, x1 + 1):
                _band(c, xx, yy, ramp(wd), (3.6, 3, 2.2, 1.5, .8)[yy - y + 4])
                if (xx * 7 + yy * 3) % 13 == 0:
                    c.set(xx, yy, ramp(wd)[1])
        for ex in (x0, x1):
            c.rect(ex, y - 3, ex, y - 1, (200, 160, 110)); c.set(ex, y - 2, (150, 110, 70))
    for i, dx in enumerate((12, 16, 20, 24, 28)):
        flame(c, dx, 66, t, i * 2, big=i in (1, 2, 3))
    fx_embers(c, t, 20, 58, 5, 14, 10)


def s_campfire(c, t, x=18, y=91):
    glow(c, x, y - 8, 28 + t % 2, '#ff9a40', .55, 20)
    for dx in (-12, -6, 6, 12, -9, 9):
        _orb(c, x + dx, y - (1 if abs(dx) == 9 else 0), 3.2, 2.4, (120, 114, 118))
    for a, b, wd in (((x - 9, y - 1), (x + 6, y - 7), (96, 62, 40)), ((x + 9, y - 1), (x - 6, y - 7), (116, 78, 48))):
        for k in range(3):
            c.line(a[0], a[1] - k, b[0], b[1] - k, ramp(wd)[(1, 2, 3)[k]])
        c.rect(a[0] - 1, a[1] - 2, a[0], a[1], (200, 160, 110))
    for xx in range(x - 4, x + 5):
        c.set(xx, y - 3, (255, 140, 50) if (xx + t) % 3 else (255, 220, 120))
    for i, dx in enumerate((-4, 0, 4)):
        flame(c, x + dx, y - 5, t, i, big=i == 1)
    fx_embers(c, t, x, y - 12, 9, 10, 6)


def s_candelabra(c, t, x=18, y=89):
    _cyl(c, x - 1, y - 28, x + 1, y - 2, GOLD)
    for yy, w in ((y - 1, 6), (y, 8), (y - 14, 3), (y - 22, 2)):
        _cyl(c, x - w, yy, x + w, yy + (1 if yy < y - 1 else 0), GOLD)
    for s in (-1, 1):                                               # curled arms
        for k in range(9):
            c.set(x + s * k, y - 27 + int((k / 8) ** 2 * -0 + math.sin(k / 8 * math.pi) * 3), GOLD)
        c.set(x + s * 4, y - 23, (255, 230, 150))
        _cyl(c, x + s * 8 - 2, y - 30, x + s * 8 + 2, y - 29, GOLD)
    _cyl(c, x - 2, y - 32, x + 2, y - 31, GOLD)
    for i, dx in enumerate((-8, 0, 8)):
        candle(c, x + dx, y - 36 - (dx == 0) * 4, t, i, 10)
        c.rect(x + dx, y - 34 - (dx == 0) * 4, x + dx + 1, y - 31 - (dx == 0), (236, 226, 200))


def s_plant(c, t, x=10, y=89, pot=(180, 100, 70), kind='leafy'):
    pr = ramp(pot)
    for yy in range(y - 10, y + 1):                                  # tapered pot
        ins = (yy - (y - 10)) * .25
        for xx in range(int(x + ins), int(x + 13 - ins) + 1):
            _band(c, xx, yy, pr, .6 + 3 * max(0., math.cos(((xx - x) / 13 - .3) * math.pi)))
    _cyl(c, x - 1, y - 12, x + 14, y - 10, pot); c.rect(x - 1, y - 12, x + 14, y - 12, pr[4]); c.rect(x + 1, y - 11, x + 12, y - 11, (60, 44, 34))
    cx = x + 6
    if kind == 'leafy':
        for k, (dx, dy, a) in enumerate(((-7, -14, -2.6), (7, -15, -.5), (-5, -21, -2.2), (5, -23, -.9), (0, -28, -1.6), (-1, -18, -1.9), (3, -19, -1.2))):
            lc = (60, 130, 70) if k % 2 else (84, 156, 84)
            _orb(c, cx + dx, y + dy, 5, 2.6, lc)
            c.line(cx, y - 12, cx + dx * .8, y + dy + 1, (50, 100, 56))
            c.line(cx + dx - 3, y + dy, cx + dx + 3, y + dy, (40, 96, 54))
    elif kind == 'palm':
        for yy in range(y - 28, y - 11):
            c.rect(cx - 1, yy, cx + 1, yy, (130, 100, 70) if yy % 3 else (96, 72, 50)); c.set(cx - 1, yy, (160, 128, 90))
        for a in range(-160, -15, 18):
            ra = math.radians(a)
            for k in range(16):
                fx_, fy = cx + math.cos(ra) * k, y - 28 + math.sin(ra) * k * .8 + (k / 16) ** 2 * 9
                c.set(fx_, fy, (70, 140, 80) if k % 3 else (110, 180, 100))
                if k > 3 and k % 2 == 0:
                    c.set(fx_, fy + 1, (50, 110, 64))
    elif kind == 'bonsai':
        for k in range(10):
            c.rect(cx + math.sin(k * .5) * 3, y - 12 - k, cx + 1 + math.sin(k * .5) * 3, y - 12 - k, (96, 66, 50))
        c.line(cx + 2, y - 20, cx + 9, y - 22, (96, 66, 50)); c.line(cx - 1, y - 22, cx - 7, y - 20, (96, 66, 50))
        for dx, dy, rr in ((-6, -21, 6), (9, -23, 5.6), (1, -28, 6.6), (-2, -19, 3.6)):
            _orb(c, cx + dx, y + dy, rr, rr * .5, (50, 110, 70))
            for k in range(3):
                c.set(cx + dx - rr + 2 + k * rr * .6, y + dy + rr * .5 - 1, (34, 80, 56))
    else:                                                           # dead / thorn
        for a, l in ((-100, 18), (-60, 14), (-130, 12), (-80, 10)):
            ra = math.radians(a); ex, ey = cx + math.cos(ra) * l, y - 10 + math.sin(ra) * l
            c.line(cx, y - 10, ex, ey, (70, 56, 50)); c.line(cx + 1, y - 10, ex + 1, ey, (100, 84, 74))
            c.line(ex, ey, ex + 3 * math.cos(ra + .7), ey + 3 * math.sin(ra + .7), (70, 56, 50))


def s_urn(c, t, x=10, y=89, col=(150, 110, 80), band=None):
    r = _tones(col)
    _orb(c, x + 8, y - 11, 8, 9, col)
    _cyl(c, x + 4, y - 23, x + 12, y - 19, col); c.rect(x + 3, y - 23, x + 13, y - 23, r[4]); c.rect(x + 5, y - 22, x + 11, y - 22, r[0])
    _cyl(c, x + 4, y - 2, x + 12, y, col); c.rect(x + 4, y, x + 12, y, r[0])
    if band:
        for xx in range(x + 1, x + 16):
            for yy in (y - 12, y - 11, y - 10):
                if ((xx - x - 8) / 8) ** 2 + ((yy - y + 11) / 9) ** 2 <= 1:
                    c.set(xx, yy, band if band in (K1, K2, K3) else _tones(band)[2 + (xx < x + 7)])
        for xx in range(x + 3, x + 14, 3):
            c.set(xx, y - 15, band if band in (K1, K2, K3) else _tones(band)[2])
    for hx in (x + 2, x + 13):                                       # handles
        c.rect(hx, y - 20, hx + 1, y - 20, r[1]); c.rect(hx + (0 if hx < x + 8 else 1), y - 19, hx + (0 if hx < x + 8 else 1), y - 16, r[1])


def s_statue(c, t, x=8, y=89, col=(170, 166, 176), kind='guard'):
    r = _tones(col)
    _slab(c, x, y - 8, x + 19, y, dk(col, .2)); c.rect(x - 1, y - 9, x + 20, y - 8, r[3]); c.rect(x - 1, y - 9, x + 20, y - 9, r[4])
    for xx in range(x + 2, x + 18, 4):
        c.rect(xx, y - 6, xx + 2, y - 2, r[1])
    if kind == 'guard':
        _cyl(c, x + 4, y - 32, x + 15, y - 10, col)                    # robed body
        c.poly([(x + 3, y - 10), (x + 16, y - 10), (x + 14, y - 22), (x + 5, y - 22)], r[2]); _cyl(c, x + 4, y - 22, x + 15, y - 10, col, .3)
        for k in range(3):
            c.line(x + 6 + k * 3, y - 21, x + 5 + k * 4, y - 11, r[1])
        _orb(c, x + 9.5, y - 37, 4.4, 4.8, col); c.rect(x + 7, y - 33, x + 12, y - 32, r[1])
        c.rect(x + 3, y - 31, x + 6, y - 29, r[3])
        _pole(c, x + 16, y - 46, y - 11, r[1]); c.poly([(x + 15, y - 46), (x + 18, y - 46), (x + 16.5, y - 51)], r[3])
        c.rect(x + 14, y - 26, x + 17, y - 24, r[2])
    elif kind == 'lion':                                            # guardian lion (wuxia / east)
        _orb(c, x + 11, y - 15, 8, 6.5, col)                             # haunch
        _cyl(c, x + 3, y - 20, x + 9, y - 10, col)                       # forelegs
        _orb(c, x + 6, y - 26, 7, 7, col)                                # maned head
        for k in range(10):
            a = k / 9 * math.pi * 1.5 - math.pi * .25
            _orb(c, x + 6 + math.cos(a) * 7, y - 26 - math.sin(a) * 7, 1.8, 1.8, r[3])
        _orb(c, x + 5, y - 25, 4.2, 3.8, col)
        c.rect(x + 2, y - 27, x + 3, y - 26, r[0]); c.rect(x + 6, y - 27, x + 7, y - 26, r[0]); c.rect(x + 3, y - 22, x + 7, y - 21, r[0]); c.set(x + 4, y - 22, (230, 230, 230))
        _orb(c, x + 6, y - 11, 3, 2, r[3]); _orb(c, x + 17, y - 23, 3.2, 5, col)
    elif kind == 'obelisk':
        pts = [(x + 4, y - 10), (x + 15, y - 10), (x + 13, y - 44), (x + 9.5, y - 50), (x + 6, y - 44)]
        c.poly(pts, r[2]); c.poly([(x + 10, y - 10), (x + 15, y - 10), (x + 13, y - 44), (x + 10, y - 49)], r[1])
        c.line(x + 6, y - 44, x + 4, y - 10, r[3]); c.line(x + 9.5, y - 50, x + 6, y - 44, r[4])
        for yy in range(y - 40, y - 12, 5):                              # carved glyphs
            g = int(n2(yy, x, 3) * 3)
            c.rect(x + 7, yy, x + 8, yy + 1 + g % 2, r[0]); c.set(x + 9 + g % 2, yy + 2, r[0]); c.set(x + 7, yy + 3, r[3])
    else:                                                           # broken torso + fallen head
        _cyl(c, x + 4, y - 24, x + 15, y - 10, col)
        c.poly([(x + 4, y - 24), (x + 15, y - 24), (x + 12, y - 28), (x + 9, y - 25), (x + 6, y - 30)], r[3])
        c.line(x + 9, y - 22, x + 12, y - 14, r[0]); c.line(x + 12, y - 14, x + 11, y - 11, r[0])
        _orb(c, x + 26, y - 3, 4.4, 4, col); c.rect(x + 24, y - 4, x + 25, y - 4, r[0]); c.set(x + 22, y, r[1]); c.set(x + 30, y, r[1])


def s_lamp(c, t, x=16, y=89, col='#ffd890', pole=(34, 34, 44)):
    lamp_post(c, x, y - 52, y, t, col, x, pole)


def s_stonelantern(c, t, x=10, y=89):
    st = (130, 134, 128)
    _slab(c, x, y - 2, x + 16, y, (100, 104, 98)); _cyl(c, x + 4, y - 10, x + 12, y - 3, st)
    _slab(c, x + 1, y - 12, x + 15, y - 11, st)
    glow(c, x + 8, y - 17, 14, '#ffc060', (.4, .5, .45, .5)[t])
    _slab(c, x + 2, y - 20, x + 14, y - 13, st)
    c.rect(x + 5, y - 19, x + 11, y - 14, (255, 200, 110)); c.rect(x + 6, y - 18, x + 10, y - 15, (255, 236, 170))
    c.rect(x + 8, y - 19, x + 8, y - 14, (90, 70, 50)); c.rect(x + 5, y - 17, x + 11, y - 17, (90, 70, 50))
    c.poly([(x - 3, y - 21), (x + 19, y - 21), (x + 13, y - 27), (x + 3, y - 27)], (150, 154, 146))
    c.poly([(x + 8, y - 21), (x + 19, y - 21), (x + 13, y - 27), (x + 8, y - 27)], (116, 120, 114))
    c.rect(x - 3, y - 21, x + 19, y - 21, (90, 94, 90)); c.set(x - 4, y - 22, (176, 180, 170)); c.set(x + 20, y - 22, (176, 180, 170))
    c.line(x + 3, y - 27, x - 3, y - 21, (196, 200, 190))
    _orb(c, x + 8, y - 29, 2.6, 2.6, st); c.set(x + 8, y - 32, (176, 180, 170))
    for k in range(4):
        c.set(x + 3 + k * 4, y - 6 + (k % 2), (90, 130, 76))


def s_signpost(c, t, x=12, y=89):
    _pole(c, x + 6, y - 30, y, (120, 86, 54), 3)
    for yy in range(y - 26, y, 5):
        c.set(x + 7, yy, (80, 56, 36))
    for pts, ty, col, d in (([(x - 4, y - 27), (x + 16, y - 27), (x + 21, y - 23), (x + 16, y - 19), (x - 4, y - 19)], y - 23, (150, 110, 70), 1),
                            ([(x + 21, y - 16), (x + 1, y - 16), (x - 4, y - 12.5), (x + 1, y - 9), (x + 21, y - 9)], y - 13, (130, 94, 60), -1)):
        c.poly(pts, col); r = ramp(col)
        c.line(pts[0][0], pts[0][1], pts[1][0], pts[1][1], r[4]); c.line(pts[-1][0], pts[-1][1], pts[-2][0], pts[-2][1], r[0])
        c.rect(min(pts[0][0], pts[1][0]) + 1, ty, max(pts[0][0], pts[1][0]) - 1, ty, r[1])
        for k in range(4):                                               # painted letters
            lx = (x - 1 if d > 0 else x + 3) + k * 4
            c.rect(lx, ty - 2, lx + 2, ty - 2, (60, 40, 28)); c.set(lx + (k % 2) * 2, ty - 1, (60, 40, 28)); c.rect(lx, ty + 1, lx + 1 + k % 2, ty + 1, (60, 40, 28))
        c.set(x + 7, ty, (200, 196, 186))
    _orb(c, x + 7, y - 1, 6, 2, (70, 110, 60))


def s_rock(c, t, x=16, y=91, rx=14, col=(100, 96, 96), moss=None):
    ry = rx * .55; cy = y - ry * .95
    rock_tex(c, x - rx, cy - ry, x + rx, y, col, int(rx * 7) + x, 5,
             cond=lambda xx, yy: ((xx - x) / rx) ** 2 + ((yy - cy) / ry) ** 2 <= 1 and yy <= y)
    r = ramp(col)
    for xx in range(int(x - rx), int(x + rx) + 1):                    # dark contact line + lit crown
        c.set(xx, y, r[0]) if c.get(xx, y) is not None and abs(xx - x) < rx * .9 else None
    _orb(c, x - rx * .25, cy - ry * .45, rx * .4, ry * .3, col, lo=2.5, top=4)
    if moss:
        mm = C(moss); mr = ramp(mm)
        for xx in range(int(x - rx), int(x + rx) + 1):
            top = cy - ry * math.sqrt(max(0., 1 - ((xx - x) / rx) ** 2))
            dep = 2 + int(n2(xx, 0, 9) * 3) + (2 if abs(xx - x) < rx * .5 else 0)
            for yy in range(int(top) + 1, int(top) + 1 + dep):
                c.set(xx, yy, mr[3] if yy == int(top) + 1 else mr[2] if yy < top + dep - 1 else dmix(xx, yy, mr[1], mr[2], .5))


def s_bush(c, t, x=16, y=91, rx=14, col=(52, 104, 52), h=(96, 160, 80), flowers=None):
    col, h = C(col), C(h)
    for k, (dx, dy, rr) in enumerate(((-.55, -4.5, .5), (.5, -4, .55), (0, -7, .6), (-.25, -10, .42), (.3, -10.5, .38))):
        _orb(c, x + dx * rx, y + dy, rx * rr, 4.6 + rr * 2, col if k < 3 else mix(col, h, .35), cond=lambda xx, yy: yy <= y)
    for i in range(int(rx * 2)):                                      # leaf-tip sparkle along the lit crown
        lx = x - rx + 2 + n2(i, 1, 4) * (rx * 2 - 4); ly = y - 3 - n2(i, 2, 4) * 11
        if c.get(round(lx), round(ly)) and ((lx - x) / rx) ** 2 + ((ly - y + 6) / 8) ** 2 < 1:
            c.set(lx, ly, h if ly < y - 7 else mix(col, h, .5)); c.set(lx + 1, ly + 1, dk(col, .35))
    c.rect(x - rx + 2, y, x + rx - 2, y, dk(col, .5))
    if flowers:
        for i in range(9):
            fx_ = x - rx + 3 + i * (rx * 2 - 6) / 8; fy = y - 4 - ((i * 5) % 9)
            fc = C(flowers[i % len(flowers)])
            c.set(fx_, fy, fc); c.set(fx_ + 1, fy, fc); c.set(fx_, fy - 1, fc); c.set(fx_ + 1, fy + 1, dk(fc, .3)); c.set(fx_ - 1, fy, hi(fc, .4))


def s_ferns(c, t):
    for bx, by, s in ((8, 86, 1), (28, 80, -1), (18, 88, 1)):
        for k, a in enumerate((-160, -130, -100, -75, -45, -20)):
            ra = math.radians(a + SW[(t + k) % 4] * 2)
            for i in range(13):
                fx_, fy = bx + math.cos(ra) * i, by + math.sin(ra) * i * .6 + (i / 13) ** 2 * 6
                c.set(fx_, fy, (52, 104, 52) if i % 2 else (40, 86, 46))
                if i % 2 == 0 and 2 < i < 12:
                    c.set(fx_, fy - 1, (96, 160, 80)); c.set(fx_, fy + 1, (34, 70, 40))
        c.rect(bx - 2, by + 1, bx + 2, by + 2, (40, 60, 40))


def s_bench(c, t, x=4, y=91, w=26, wood=(130, 90, 56)):
    for lx in (x + 2, x + w - 3):                                     # cast-iron legs with a curl
        c.rect(lx, y - 6, lx + 1, y, (50, 50, 56)); c.set(lx - 1, y, (70, 70, 78)); c.set(lx + 2, y, (70, 70, 78))
        c.rect(lx, y - 16, lx + 1, y - 9, (50, 50, 56)); c.set(lx + 2, y - 15, (80, 80, 90))
    _planks(c, x, y - 9, x + w, y - 7, wood, 99); _planks(c, x, y - 6, x + w, y - 6, dk(wood, .1), 99)
    _planks(c, x, y - 17, x + w, y - 15, dk(wood, .12), 99); _planks(c, x, y - 13, x + w, y - 12, dk(wood, .16), 99)
    c.rect(x + 1, y - 5, x + w - 1, y - 5, (40, 34, 36))


def s_stall(c, t, x=0, y=91, a=(200, 60, 60), b=(236, 230, 220)):
    for px_ in (x + 2, x + 32):
        _pole(c, px_, y - 38, y, (110, 76, 50))
    sa = K3 if a == K1 else dk(a, .3); sb = b if b in (K1, K2, K3) else dk(b, .2)
    for xx in range(x, x + 36):                                       # striped awning, shaded underside, scalloped hem
        on = (xx // 4) % 2
        for yy in range(y - 45, y - 36):
            col = a if on else b
            if yy > y - 39:
                col = sa if on else sb
            c.set(xx, yy, col)
        if (xx % 4) in (1, 2):
            c.set(xx, y - 36, sa if on else sb)
    c.rect(x, y - 46, x + 35, y - 46, K3 if a == K1 else dk(a, .45))
    _planks(c, x, y - 16, x + 35, y - 12, (130, 90, 56), 99); c.rect(x, y - 16, x + 35, y - 16, (176, 130, 84))
    _planks(c, x + 2, y - 11, x + 33, y, (84, 56, 38), 6, True, 3)
    fr = ((220, 80, 60), (240, 190, 70), (110, 170, 80), (230, 140, 60), (150, 90, 170))
    for i, gx in enumerate(range(x + 4, x + 32, 6)):                  # produce heaps
        for k, (dx, dy) in enumerate(((0, 0), (3, 0), (1.5, -2.4))):
            _orb(c, gx + dx, y - 19 + dy, 1.9, 1.9, fr[i % 5])
    for gx in (x + 8, x + 20):                                        # hanging goods
        c.rect(gx, y - 35, gx, y - 31, (60, 44, 34)); _orb(c, gx, y - 28, 2, 3, (200, 170, 90))


def s_stump(c, t, x=4, y=91):
    _cyl(c, x, y - 10, x + 19, y, (96, 68, 48))
    for xx in range(x + 2, x + 18, 3):
        c.rect(xx, y - 8, xx, y - 1, (70, 50, 36))
    c.poly([(x - 2, y), (x + 2, y - 4), (x + 4, y)], (90, 62, 44)); c.poly([(x + 17, y), (x + 20, y - 3), (x + 23, y)], (80, 56, 40))
    c.ellipse(x + 9.5, y - 11, 10, 2.6, (200, 168, 116)); c.ellipse(x + 9.5, y - 11, 6.5, 1.6, (170, 136, 90)); c.ellipse(x + 9.5, y - 11, 3, .8, (200, 168, 116))
    c.rect(x + 8, y - 11, x + 9, y - 11, (120, 90, 60)); c.rect(x - 1, y + 1, x + 21, y + 1, (60, 44, 32))
    for mx, my in ((x + 24, y), (x + 28, y - 1)):                     # toadstools
        c.rect(mx, my - 4, mx + 1, my, (236, 226, 206))
        _orb(c, mx + .5, my - 5, 3, 2.2, (200, 60, 50), cond=lambda xx, yy, b=my - 4: yy <= b)
        c.set(mx - 1, my - 6, (255, 240, 230)); c.set(mx + 2, my - 5, (255, 240, 230))


def s_log(c, t, x=2, y=91):
    for yy in range(y - 8, y + 1):
        for xx in range(x, x + 31):
            _band(c, xx, yy, ramp((90, 64, 46)), (3.4, 3, 2.6, 2.2, 2, 1.6, 1.2, .8, .4)[yy - y + 8])
            if (xx * 5 + yy * 11) % 17 == 0:
                c.set(xx, yy, (64, 44, 32))
    c.ellipse(x + 31, y - 4, 3.6, 4.6, (200, 168, 116)); ring(c, x + 31, y - 4, 2, (150, 120, 80)); c.set(x + 31, y - 4, (130, 100, 70))
    for mx in (x + 4, x + 14, x + 22):                                # moss pads
        _orb(c, mx + 2, y - 9, 3.4, 1.6, (80, 130, 66))
    c.line(x + 10, y - 9, x + 6, y - 18, (90, 64, 46)); c.line(x + 11, y - 9, x + 7, y - 18, (120, 90, 64))
    _orb(c, x + 6, y - 19, 2.2, 1.4, (96, 160, 80))


def s_mushrooms(c, t, x=6, y=91, col='#60e0ff'):
    k = (.35, .5, .6, .5)[t]
    glow(c, x + 12, y - 10, 20, col, k)
    cc = C(col)
    for mx, h, w in ((x, 10, 6), (x + 10, 18, 8), (x + 22, 8, 4.6), (x + 16, 6, 4)):
        _cyl(c, mx - 1, y - h, mx + 1, y, (220, 226, 220))
        _orb(c, mx, y - h, w, w * .6, cc, cond=lambda xx, yy, b=y - h: yy <= b)
        for g in range(int(w)):                                         # gills
            c.set(mx - w + 1 + g * 2, y - h + 1, dk(cc, .35))
        c.set(mx - w * .4, y - h - w * .35, (255, 255, 255)); c.set(mx + w * .3, y - h - w * .2, hi(cc, .7))
    for i in range(4):
        sx, sy = x + 4 + i * 6 + SW[(t + i) % 4], y - 24 - (i * 7 + t * 3) % 14
        tint(c, sx, sy, cc, .8)


def s_crystals(c, t, x=6, y=91, col='#60e0ff'):
    glow(c, x + 14, y - 12, 28, col, (.45, .6, .7, .6)[t], 20)
    cc = C(col); r = ramp(cc)
    for dx, h, lean in ((0, 8, -2), (6, 14, -1), (12, 20, 0), (18, 12, 2), (24, 8, 3)):
        tip = (x + dx + lean, y - h)
        c.poly([(x + dx - 3, y), (x + dx + 3, y), tip], r[2])
        c.poly([(x + dx, y), (x + dx + 3, y), tip], r[1])               # dark facet
        c.line(x + dx - 1, y - 1, tip[0], tip[1] + 1, r[4]); c.set(tip[0], tip[1], (255, 255, 255))
    if t % 2 == 0:
        c.set(x + 13, y - 17, (255, 255, 255)); c.set(x + 12, y - 16, hi(cc, .6))


def s_stalagmites(c, t, x=4, y=91, col=(74, 66, 84)):
    r = ramp(col)
    for dx, h in ((6, 16), (18, 24), (28, 12)):
        for yy in range(y - h, y + 1):
            hw = 6 * (yy - y + h) / h
            for xx in range(int(x + dx - hw), int(x + dx + hw) + 1):
                L = .6 + 3 * max(0., math.cos(((xx - x - dx + hw) / max(1, 2 * hw) - .3) * math.pi))
                _band(c, xx, yy, r, L)
        for yy in range(y - h + 4, y, 4):
            c.set(x + dx, yy, r[0])
        c.set(x + dx, y - h, r[4])


def s_bones(c, t, x=6, y=91):
    bn = (220, 214, 196); sh = (160, 152, 134)
    _orb(c, x + 8, y - 5, 6, 5, bn); c.rect(x + 5, y - 1, x + 11, y, bn)              # skull
    c.rect(x + 5, y - 5, x + 6, y - 4, (30, 26, 36)); c.rect(x + 9, y - 5, x + 10, y - 4, (30, 26, 36)); c.set(x + 8, y - 2, (60, 54, 60))
    for xx in range(x + 6, x + 11, 2):
        c.set(xx, y, (60, 54, 60))
    for x0, y0, x1, y1 in ((x + 14, y - 1, x + 28, y + 1), (x + 16, y - 8, x + 26, y - 6), (x - 2, y, x + 5, y - 2)):
        c.line(x0, y0, x1, y1, bn); c.line(x0, y0 + 1, x1, y1 + 1, sh)
        for ex, ey in ((x0, y0), (x1, y1)):
            c.rect(ex - 1, ey - 1, ex, ey, bn)
    for i in range(4):                                                  # ribs
        ring(c, x + 20, y - 13 + i * 2, 4.8 - i * .6, bn if i % 2 == 0 else sh, math.pi * .1, math.pi * 1.0)


def s_tomb(c, t, x=6, y=91, col=(120, 124, 136), kind='round'):
    if kind == 'round':
        r = ramp(col)
        _cyl(c, x, y - 16, x + 13, y, col); _orb(c, x + 6.5, y - 16, 7, 6, col, cond=lambda xx, yy: yy <= y - 16)
        c.rect(x + 4, y - 13, x + 9, y - 12, r[0]); c.rect(x + 6, y - 15, x + 7, y - 6, r[0]); c.rect(x + 7, y - 15, x + 7, y - 6, r[3])
        for xx in range(x + 2, x + 12, 3):
            c.set(xx, y - 3, r[1])
        for i in range(5):
            c.set(x + 1 + i * 2, y - 1 - i % 2, (70, 110, 60))
        _cyl(c, x + 20, y - 10, x + 28, y, dk(col, .15)); c.poly([(x + 20, y - 10), (x + 28, y - 10), (x + 26, y - 14), (x + 23, y - 12)], dk(col, .15))
        c.line(x + 23, y - 9, x + 25, y - 3, r[0])
    else:                                                               # wooden cross on a mound
        _pole(c, x + 10, y - 24, y - 2, (106, 82, 62), 3); _slab(c, x + 4, y - 18, x + 18, y - 16, (106, 82, 62))
        c.set(x + 11, y - 17, (40, 30, 26)); c.line(x + 12, y - 15, x + 15, y - 8, (200, 190, 150))
    _orb(c, x + 12, y + 1, 14, 3, (60, 70, 56), cond=lambda xx, yy: yy <= y)


def s_deadtree(c, t, x=16, y=91, col=(50, 44, 50)):
    r = ramp(col); hl = hi(col, .25)
    for yy in range(y - 32, y + 1):
        w = 1.5 + max(0, yy - y + 6) * .7
        c.rect(x - w + 1, yy, x + w, yy, col); c.set(x - w + 1, yy, hl)
    for a, l, y0 in ((-140, 14, 28), (-40, 16, 24), (-110, 12, 16), (-60, 10, 34), (-80, 12, 32)):
        ra = math.radians(a); ex, ey = x + math.cos(ra) * l, y - y0 + math.sin(ra) * l
        c.line(x, y - y0, ex, ey, col); c.line(x + 1, y - y0, ex + 1, ey, col)
        c.line(ex, ey, ex + math.cos(ra + .8) * 5, ey + math.sin(ra + .8) * 5, col); c.line(ex, ey, ex + math.cos(ra - .6) * 4, ey + math.sin(ra - .6) * 4, col)
    c.ellipse(x + 1, y - 18, 1.4, 2, (16, 12, 20))                     # hollow
    ox, oy = x + 10, y - 39                                            # the watching crow
    c.rect(ox, oy, ox + 3, oy + 2, (20, 16, 26)); c.rect(ox + 1, oy - 2, ox + 3, oy - 1, (20, 16, 26)); c.set(ox + 4, oy - 1, (60, 50, 50))
    c.set(ox + 2, oy - 2, (255, 60, 60) if t == 1 else (40, 34, 44)); c.rect(ox - 2, oy + 1, ox - 1, oy + 2, (20, 16, 26))


def s_cactus(c, t, x=14, y=91):
    g = (70, 130, 80)
    _cyl(c, x - 2, y - 28, x + 4, y, g); _orb(c, x + 1, y - 28, 3.5, 2.4, g, cond=lambda xx, yy: yy <= y - 28)
    _cyl(c, x - 9, y - 18, x - 6, y - 9, g); _cyl(c, x - 9, y - 10, x - 2, y - 8, g); _orb(c, x - 7.5, y - 18, 1.8, 1.4, g)
    _cyl(c, x + 9, y - 24, x + 12, y - 14, g); _cyl(c, x + 4, y - 15, x + 12, y - 13, g); _orb(c, x + 10.5, y - 24, 1.8, 1.4, g)
    for yy in range(y - 26, y - 1, 3):                                # ribs + spines
        c.set(x, yy, (50, 100, 64)); c.set(x + 2, yy + 1, (50, 100, 64)); c.set(x - 3, yy, (220, 220, 190))
    c.rect(x, y - 31, x + 1, y - 30, (240, 120, 150)); c.set(x + 2, y - 31, (255, 190, 210))
    _orb(c, x + 20, y - 2, 6, 3, (150, 130, 100)); c.rect(x - 4, y + 1, x + 6, y + 1, (130, 110, 80))


def s_ruinpillars(c, t, col=(214, 190, 150)):
    r = ramp(col)
    for x0, h in ((6, 32), (20, 20)):
        _cyl(c, x0, 89 - h, x0 + 9, 89, col)
        for xx in range(x0 + 2, x0 + 9, 3):                             # fluting
            c.rect(xx, 89 - h + 3, xx, 87, r[1])
        _slab(c, x0 - 2, 89 - h - 1, x0 + 11, 89 - h + 1, hi(col, .2))
        c.poly([(x0, 89 - h - 1), (x0 + 4, 89 - h - 5), (x0 + 6, 89 - h - 2), (x0 + 9, 89 - h - 3), (x0 + 9, 89 - h - 1)], r[3])
        c.line(x0 + 3, 89 - h + 5, x0 + 6, 89 - h + 12, r[0])
    _slab(c, 2, 89, 31, 93, dk(col, .12))
    for xx in (8, 22, 27):
        _orb(c, xx, 88, 2.4, 1.6, r[1])


def s_snowpine(c, t, x=16):
    pine(c, x - 6, 89, 44); pine(c, x + 12, 87, 28)


def s_snowman(c, t, x=16, y=91):
    for cy, rr in ((y - 6, 8), (y - 16, 6), (y - 25, 4.4)):
        _orb(c, x, cy, rr, rr * .85, (236, 242, 250), lo=1.2)
    for yy in (y - 18, y - 14, y - 9):
        c.rect(x, yy, x + 1, yy, (40, 40, 50))
    c.rect(x - 2, y - 26, x - 1, y - 26, (30, 30, 40)); c.rect(x + 2, y - 26, x + 3, y - 26, (30, 30, 40))
    c.poly([(x + 1, y - 24), (x + 7, y - 23), (x + 1, y - 22)], (240, 140, 60))
    _slab(c, x - 5, y - 30, x + 5, y - 29, (40, 40, 50)); _slab(c, x - 3, y - 35, x + 3, y - 30, (40, 40, 50)); c.rect(x - 3, y - 31, x + 3, y - 31, (170, 40, 40))
    c.rect(x - 5, y - 21, x + 5, y - 20, (190, 50, 50)); c.rect(x + 3, y - 20, x + 5, y - 15 + SW[t], (170, 40, 40))
    for s in (-1, 1):
        c.line(x + s * 6, y - 16, x + s * 14, y - 22, (90, 64, 46)); c.line(x + s * 11, y - 20, x + s * 13, y - 24, (90, 64, 46))


def s_tent(c, t, x=0, y=91, col=(170, 150, 112)):
    r = ramp(col)
    c.poly([(x, y), (x + 35, y), (x + 17.5, y - 28)], r[2]); c.poly([(x + 17.5, y), (x + 35, y), (x + 17.5, y - 28)], r[1])
    c.poly([(x + 11, y), (x + 24, y), (x + 17.5, y - 16)], (40, 34, 40)); c.poly([(x + 17.5, y), (x + 24, y), (x + 17.5, y - 16)], (28, 24, 30))
    c.poly([(x + 9, y), (x + 13, y), (x + 17, y - 14)], r[3])                      # tied-back flap
    c.line(x, y, x + 17.5, y - 28, r[4]); c.line(x + 17.5, y - 28, x + 35, y, r[0])
    for k in range(1, 4):
        c.line(x + 17.5 - k * 4, y - 28 + k * 6.4, x + 17.5 - k * 4 + 2, y - 28 + k * 6.4 + 1, r[1])
    c.line(x - 3, y, x + 4, y - 9, (200, 190, 160)); c.line(x + 35, y, x + 30, y - 7, (200, 190, 160))
    _pole(c, x + 17, y - 33, y - 27, (96, 66, 44))
    s = SW[t]
    c.poly([(x + 19, y - 33), (x + 27 + s, y - 31), (x + 19, y - 28)], K1); c.line(x + 19, y - 29, x + 26 + s, y - 31, K3)


def s_well(c, t, x=4, y=91):
    bricks(c, x, y - 12, x + 24, y, '#8a8290', '#3a3442', bw=8, bh=4, seed=3)
    tint_rect(c, x + 18, y - 12, x + 24, y, (10, 8, 24), .25)
    _slab(c, x - 2, y - 15, x + 26, y - 13, (176, 168, 180))
    for xx in (x, x + 22):
        _pole(c, xx, y - 36, y - 15, (96, 66, 44), 3)
    _cyl(c, x + 2, y - 31, x + 22, y - 30, (110, 80, 56))
    c.poly([(x - 5, y - 35), (x + 12, y - 46), (x + 29, y - 35)], (120, 64, 52)); c.poly([(x + 12, y - 46), (x + 29, y - 35), (x + 12, y - 35)], (96, 50, 42))
    for k in range(3):
        c.line(x - 3 + k * 5, y - 36 - k * 3, x + 27 - k * 5, y - 36 - k * 3, (90, 48, 40))
    c.line(x - 5, y - 35, x + 12, y - 46, (170, 100, 80))
    c.rect(x + 12, y - 30, x + 12, y - 22, (200, 180, 130))
    _cyl(c, x + 9, y - 22, x + 15, y - 17, (110, 74, 46)); c.rect(x + 9, y - 20, x + 15, y - 20, (70, 70, 78))
    c.rect(x + 3, y - 13, x + 21, y - 13, (20, 18, 28))


def s_cartwheel(c, t, x=2, y=91):
    _planks(c, x, y - 18, x + 28, y - 8, (130, 90, 56), 4, False, 5)
    c.line(x + 28, y - 10, x + 33, y - 7, (110, 76, 48))
    cols = ((220, 180, 90), (170, 150, 110), (110, 150, 80))
    for i, xx in enumerate(range(x + 2, x + 28, 5)):                   # load: sacks + cabbages
        _orb(c, xx + 2, y - 20 - (i % 2), 3.4, 3, cols[i % 3], cond=lambda a, b: b <= y - 18)
    for wx in (x + 7, x + 22):
        ring(c, wx, y - 5, 5, (60, 44, 34)); ring(c, wx, y - 5, 4.4, (90, 66, 46))
        for a in range(0, 360, 45):
            c.line(wx, y - 5, wx + math.cos(math.radians(a)) * 4, y - 5 + math.sin(math.radians(a)) * 4, (96, 70, 50))
        c.rect(wx - 1, y - 6, wx, y - 5, (60, 60, 66))


def s_scarecrow(c, t, x=16, y=91):
    _pole(c, x, y - 36, y, (110, 78, 50)); _slab(c, x - 12, y - 29, x + 13, y - 28, (110, 78, 50))
    c.poly([(x - 7, y - 28), (x + 8, y - 28), (x + 9, y - 13), (x - 8, y - 13)], (150, 70, 60))     # patched coat
    c.poly([(x + 1, y - 28), (x + 8, y - 28), (x + 9, y - 13), (x + 1, y - 13)], (120, 52, 48))
    c.rect(x - 4, y - 22, x - 1, y - 19, (90, 110, 150)); c.rect(x - 4, y - 22, x - 1, y - 22, (120, 140, 180))
    c.rect(x - 8, y - 15, x + 9, y - 14, (90, 64, 40))
    for k in range(5):
        c.set(x - 7 + k * 4, y - 12 + k % 2, (214, 180, 90))
    _orb(c, x + .5, y - 33, 5, 4.6, (214, 190, 130))
    c.rect(x - 2, y - 34, x - 1, y - 34, (40, 30, 26)); c.rect(x + 2, y - 34, x + 3, y - 34, (40, 30, 26)); c.line(x - 2, y - 31, x + 3, y - 31, (110, 70, 40))
    c.poly([(x - 9, y - 37), (x + 10, y - 37), (x, y - 46)], (120, 90, 50)); c.rect(x - 9, y - 38, x + 10, y - 37, (150, 116, 66))
    for s in (-1, 1):
        for k in range(4):
            c.set(x + s * 13, y - 27 + k + (SW[t] % 2) * (k > 1), (214, 180, 90)); c.set(x + s * 12, y - 27 + k, (180, 150, 70))


def s_fishrack(c, t, x=2, y=89):
    for px_ in (x, x + 30):
        _pole(c, px_, y - 36, y, (96, 66, 44))
    _slab(c, x, y - 35, x + 31, y - 34, (130, 92, 60))
    for i, fx_ in enumerate(range(x + 5, x + 29, 5)):
        h = 8 + (i * 3) % 4; s = SW[(t + i) % 4] * .5
        c.rect(fx_, y - 33, fx_, y - 31, (200, 190, 150))
        c.poly([(fx_ - 1 + s, y - 31), (fx_ + 2 + s, y - 31), (fx_ + 2 + s, y - 31 + h), (fx_ - 1 + s, y - 31 + h)], (150, 170, 186))
        c.rect(fx_ - 1 + s, y - 31, fx_ - 1 + s, y - 31 + h, (210, 224, 236)); c.rect(fx_ + 2 + s, y - 31, fx_ + 2 + s, y - 31 + h, (100, 120, 140))
        c.poly([(fx_ - 2 + s, y - 30 + h), (fx_ + 3 + s, y - 30 + h), (fx_ + .5 + s, y - 32 + h)], (110, 130, 150)); c.set(fx_ + s, y - 29, (30, 30, 40))
    for i in range(12):                                                 # drying net
        c.line(x + 2 + i * 2.6, y - 16, x + 6 + i * 2.6, y, (150, 140, 110))
        c.line(x + 6 + i * 2.6, y - 16, x + 2 + i * 2.6, y, (126, 116, 90))
    c.rect(x + 2, y - 16, x + 30, y - 16, (150, 140, 110))
    _orb(c, x + 26, y - 3, 4, 3, (200, 90, 60))


def s_hoist(c, t, x=2, y=89):
    _pole(c, x + 4, y - 60, y, (96, 66, 44), 5); _slab(c, x, y - 1, x + 12, y, (60, 42, 30))
    c.line(x + 6, y - 60, x + 31, y - 52, (96, 66, 44)); c.line(x + 6, y - 59, x + 31, y - 51, (70, 48, 32)); c.line(x + 6, y - 58, x + 31, y - 50, (70, 48, 32))
    c.line(x + 7, y - 44, x + 20, y - 56, (70, 48, 32)); c.line(x + 7, y - 43, x + 20, y - 55, (96, 66, 44))
    ring(c, x + 28, y - 50, 1.6, (60, 60, 66))
    yy = y - 28 + PP[t]
    c.rect(x + 28, y - 49, x + 28, yy - 10, (200, 180, 130))
    _crate(c, x + 22, yy, 11)
    c.line(x + 22, yy - 10, x + 28, yy - 16, (200, 180, 130)); c.line(x + 33, yy - 10, x + 28, yy - 16, (200, 180, 130))
    c.rect(x + 27, yy - 17, x + 29, yy - 16, (90, 90, 96))


def s_anchor(c, t, x=6, y=89):
    col = (70, 74, 84); hl = (140, 146, 156)
    _cyl(c, x + 10, y - 26, x + 12, y - 4, col)
    _slab(c, x + 4, y - 23, x + 18, y - 21, col); c.rect(x + 3, y - 23, x + 4, y - 21, hl); c.rect(x + 18, y - 23, x + 19, y - 21, hl)
    ring(c, x + 11, y - 30, 3.2, col); ring(c, x + 11, y - 30, 2.6, hl, math.pi, math.pi * 1.6)
    for i in range(23):
        a = math.pi * i / 22
        for k in range(3):
            c.set(x + 11 - math.cos(a) * (10 - k * .3), y - 8 + math.sin(a) * 6 + k * .6, (col, col, (46, 48, 58))[k])
    for s in (-1, 1):
        c.poly([(x + 11 + s * 10, y - 9), (x + 11 + s * 13, y - 12), (x + 11 + s * 10, y - 5)], col); c.set(x + 11 + s * 12, y - 11, hl)
    c.rect(x + 11, y - 3, x + 12, y - 1, col)
    for k in range(6):                                                    # chain off to the side
        ring(c, x + 18 + k * 2.4, y - 1 + (k % 2), 1.2, (90, 94, 104))
    _orb(c, x + 27, y - 1, 6, 2.2, (190, 160, 110))


def s_gullpost(c, t, x=12, y=89):
    _cyl(c, x, y - 24, x + 7, y, (90, 64, 46)); c.ellipse(x + 3.5, y - 24, 4, 1.2, (150, 116, 84))
    for yy in range(y - 20, y, 4):
        c.set(x + 2, yy, (60, 42, 30))
    _cyl(c, x - 1, y - 16, x + 8, y - 14, (200, 180, 130)); c.rect(x - 1, y - 15, x + 8, y - 15, (160, 140, 96))
    gx = x + 2 + (t == 2) * 2; hb = t % 2
    c.poly([(gx - 2, y - 27), (gx + 5, y - 27), (gx + 7, y - 30), (gx, y - 30)], (244, 244, 240))           # body
    c.rect(gx - 1, y - 30, gx + 3, y - 30, (170, 176, 186)); c.rect(gx - 3, y - 29, gx - 2, y - 28, (60, 64, 74))    # wing + tail
    c.rect(gx + 5, y - 33 + hb, gx + 7, y - 31 + hb, (250, 250, 248)); c.set(gx + 6, y - 32 + hb, (20, 20, 26))
    c.rect(gx + 8, y - 32 + hb, gx + 9, y - 32 + hb, (240, 190, 70)); c.set(gx + 9, y - 31 + hb, (220, 90, 50))
    c.set(gx + 1, y - 26, (240, 150, 60)); c.set(gx + 3, y - 26, (240, 150, 60))


def s_bollard(c, t):
    _cyl(c, 20, 76, 29, 87, (50, 50, 56)); _cyl(c, 18, 74, 31, 76, (76, 76, 84)); c.rect(18, 74, 31, 74, (120, 120, 130))
    c.rect(19, 82, 30, 82, (34, 34, 40)); c.rect(17, 87, 32, 88, (40, 40, 46))
    c.ellipse(10, 89, 8, 3, (190, 160, 110)); c.ellipse(10, 89, 5.5, 2, (150, 120, 80)); c.ellipse(10, 89, 3, 1, (190, 160, 110)); c.ellipse(10, 89, 1.2, .4, (110, 86, 54))
    c.line(17, 87, 20, 80, (190, 160, 110)); c.line(18, 87, 21, 80, (150, 120, 80))


def s_ropecoil(c, t, x=14, y=89):
    _barrel(c, x + 6, y - 4, 14, 16)
    for k, (rx, ry) in enumerate(((10, 3.6), (7.4, 2.6), (4.8, 1.7), (2.4, .9))):
        c.ellipse(x, y, rx, ry, (200, 170, 110) if k % 2 == 0 else (160, 130, 84))
        ring(c, x, y, rx, (130, 104, 66), 0, math.pi) if k == 0 else None
    for xx in range(int(x - 9), int(x + 10), 2):
        c.set(xx, y - 1 + (xx % 4 == 0), (236, 210, 150))
    c.line(x + 9, y, x + 16, y + 1, (200, 170, 110))


def s_ballista(c, t, x=2, y=89):
    wd = (116, 78, 48)
    _slab(c, x + 4, y - 1, x + 25, y, (70, 46, 30)); c.line(x + 6, y, x + 14, y - 10, (70, 46, 30)); c.line(x + 22, y, x + 14, y - 10, (70, 46, 30))
    _pole(c, x + 12, y - 12, y, wd, 4)
    for k in range(4):                                                    # stock
        c.line(x - 2, y - 16 + k, x + 30, y - 22 + k, ramp(wd)[(4, 3, 2, 1)[k]])
    for s in (-1, 1):                                                     # bow arms
        for i in range(10):
            a = i / 9
            c.set(x + 18 + math.sin(a * 1.4) * 5, y - 20 + s * a * 14, (60, 40, 28)); c.set(x + 19 + math.sin(a * 1.4) * 5, y - 20 + s * a * 14, (100, 70, 46))
    c.line(x + 20, y - 34, x + 6, y - 19, (220, 216, 200)); c.line(x + 20, y - 6, x + 6, y - 19, (220, 216, 200))
    c.line(x + 6, y - 19, x + 32, y - 23, (150, 110, 70)); c.poly([(x + 31, y - 25), (x + 36, y - 23), (x + 31, y - 21)], (220, 226, 236))
    c.rect(x + 4, y - 21, x + 6, y - 18, (200, 60, 50))


def s_scope(c, t, x=6, y=89):
    for dx in (0, 10, 20):
        c.line(x + 10, y - 20, x + dx, y, (70, 50, 36)); c.line(x + 11, y - 20, x + dx + 1, y, (100, 74, 52))
    _slab(c, x + 8, y - 21, x + 13, y - 19, (80, 60, 44))
    for k in range(4):                                                    # brass tube, three draws
        c.line(x + 1, y - 17 - k + 0, x + 22, y - 28 - k + 0, ((150, 110, 40), GOLD, (236, 200, 110), GOLD)[k])
    for bx in (x + 8, x + 15):
        c.line(bx, y - 21 - (bx - x) * .5 + 2, bx, y - 17 - (bx - x) * .5 + 1, (120, 90, 30))
    _cyl(c, x + 22, y - 33, x + 25, y - 26, (160, 124, 50)); c.rect(x + 23, y - 32, x + 24, y - 32, (200, 230, 255))
    c.rect(x - 1, y - 18, x, y - 16, (120, 90, 40))


def s_arrows(c, t, x=8, y=89):
    _planks(c, x, y - 12, x + 12, y, (110, 74, 46), 99); _cyl(c, x, y - 7, x + 12, y - 6, (70, 70, 78))
    for i, dx in enumerate((2, 5, 8, 11)):
        tx = x + dx + (i - 1.5) * 2
        c.line(x + dx, y - 13, tx, y - 26, (200, 180, 140))
        c.poly([(tx - 1.5, y - 26), (tx + 1.5, y - 26), (tx, y - 30)], (220, 60, 60) if i % 2 else (240, 240, 230))
    for k in range(24):                                                   # unstrung bow beside it
        a = -1.2 + k * .1
        c.set(x + 22 + math.cos(a) * 5, y - 16 + math.sin(a) * 16, (96, 66, 44)); c.set(x + 23 + math.cos(a) * 5, y - 16 + math.sin(a) * 16, (130, 96, 64))
    c.line(x + 19, y - 30, x + 25, y, (230, 226, 210)); c.rect(x + 26, y - 18, x + 27, y - 14, (70, 46, 32))


def s_dummy(c, t, x=14, y=91):
    _cyl(c, x - 2, y - 32, x + 4, y, (150, 112, 76)); _slab(c, x - 6, y - 1, x + 8, y, (90, 64, 44))
    for yy in range(y - 28, y - 2, 6):
        c.rect(x - 2, yy, x + 4, yy, (110, 80, 54))
    for yy, s in ((y - 26, -1), (y - 18, 1), (y - 10, -1)):               # wing-chun arms
        a, b = (x - 12, x - 2) if s < 0 else (x + 4, x + 14)
        _cyl(c, a, yy, b, yy + 1, (170, 130, 90)); c.set(a if s < 0 else b, yy, (210, 176, 130))
    _orb(c, x + 1, y - 36, 4.8, 4.8, (190, 160, 110))
    c.line(x - 2, y - 38, x + 4, y - 38, (150, 120, 80)); c.rect(x - 4, y - 37, x + 6, y - 36, (190, 40, 40))


def s_incense(c, t, x=8, y=89):
    _slab(c, x - 2, y - 17, x + 18, y - 16, (150, 124, 70))
    _cyl(c, x, y - 15, x + 16, y - 6, (110, 92, 54))
    for xx in range(x + 2, x + 15, 4):
        c.rect(xx, y - 13, xx + 1, y - 9, (80, 66, 40))
    for lx in (x + 2, x + 13):
        _cyl(c, lx, y - 5, lx + 2, y, (80, 66, 40))
    for k, dx in enumerate((5, 8, 11)):
        c.rect(x + dx, y - 24 + k % 2, x + dx, y - 18, (150, 60, 40)); c.set(x + dx, y - 25 + k % 2, (255, 120, 60) if (t + k) % 2 else (255, 200, 120))
    smoke(c, x + 8, y - 28, t, 7, (236, 232, 228), .5, 3.2, 6)


def s_bamboo(c, t, x=2, y=91):
    r = random.Random(x)
    for dx in (0, 8, 16, 24):
        col = (96, 150, 70) if r.random() < .5 else (70, 120, 60)
        top = y - 60 + (dx * 2) % 10
        _cyl(c, x + dx, top, x + dx + 3, y, col)
        for yy in range(top + 6, y, 12):
            n = yy + (dx * 3) % 5
            c.rect(x + dx - 1, n, x + dx + 4, n, (44, 84, 44)); c.rect(x + dx, n - 1, x + dx + 3, n - 1, hi(col, .3))
        for k in range(2):                                                # leaf sprays
            ly = top + 6 + k * 16
            for j in range(9):
                lx = x + dx + 3 + j; lyy = ly - j * .5 + (j / 9) ** 2 * 6 + SW[t] * .5 * (j > 4)
                c.set(lx, lyy, (110, 170, 80)); c.set(lx, lyy + 1, (70, 130, 60)) if j % 2 else None


def s_dumpster(c, t):
    _slab(c, 0, 72, 33, 91, (40, 66, 52))
    for xx in range(4, 31, 6):
        c.rect(xx, 76, xx, 89, (30, 52, 40)); c.rect(xx + 1, 76, xx + 1, 89, (56, 90, 70))
    c.poly([(0, 72), (34, 72), (35, 68), (2, 66)], (30, 50, 40)); c.line(2, 66, 35, 68, (60, 94, 74))
    c.rect(4, 80, 14, 82, (230, 220, 200)); c.rect(5, 81, 13, 81, (40, 66, 52))
    for wx in (4, 28):
        _orb(c, wx, 92, 2, 1.6, (30, 30, 34))
    _orb(c, 26, 65, 6, 4, (54, 56, 66)); c.set(23, 63, (110, 114, 130)); c.rect(30, 61, 31, 62, (60, 62, 74))
    c.rect(17, 69, 20, 70, (200, 190, 150))


def s_trash(c, t):
    _orb(c, 12, 86, 10, 6, (44, 46, 56)); _orb(c, 26, 88, 8, 5, (54, 56, 66))
    c.rect(11, 79, 13, 80, (30, 32, 40)); c.rect(25, 83, 27, 84, (30, 32, 40))
    c.set(9, 82, (110, 114, 130)); c.set(23, 85, (110, 114, 130))
    _slab(c, 2, 90, 8, 93, (190, 180, 150)); c.rect(3, 91, 7, 91, (150, 60, 50))
    _cyl(c, 18, 76, 20, 80, (150, 60, 50)); c.rect(18, 76, 20, 76, (200, 200, 210))


def s_oildrum(c, t, x=8, y=91):
    glow(c, x + 9, y - 28, 24 + t % 2, '#ff9a40', .5, 18)
    _cyl(c, x, y - 22, x + 17, y, (70, 80, 90))
    for yy in (y - 16, y - 6):
        _cyl(c, x, yy, x + 17, yy + 1, (50, 58, 66)); c.rect(x + 2, yy, x + 4, yy, (130, 140, 150))
    c.rect(x + 4, y - 12, x + 10, y - 10, (236, 190, 50)); c.rect(x + 6, y - 11, x + 8, y - 11, (40, 30, 30))
    for k in range(5):
        c.set(x + 3 + k * 3, y - 2 - k % 2, (130, 70, 40))
    c.rect(x, y - 23, x + 17, y - 23, (110, 120, 130)); c.rect(x + 1, y - 22, x + 16, y - 22, (255, 120, 40))
    for i, dx in enumerate((4, 9, 13)):
        flame(c, x + dx, y - 24, t, i, big=i == 1)
    fx_embers(c, t, x + 9, y - 30, 4, 8, 6)


def s_hydrant(c, t, x=8, y=91):
    _cyl(c, x, y - 10, x + 7, y, (200, 50, 50)); _cyl(c, x - 2, y - 7, x + 9, y - 5, (160, 36, 40))
    _orb(c, x + 3.5, y - 11, 4, 3, (200, 50, 50), cond=lambda a, b: b <= y - 10); c.rect(x + 3, y - 15, x + 4, y - 14, (230, 90, 80))
    c.rect(x - 1, y, x + 8, y, (120, 30, 34))
    _slab(c, x + 14, y - 18, x + 24, y, (50, 80, 130)); c.rect(x + 16, y - 14, x + 22, y - 12, (20, 30, 50))       # mailbox
    c.poly([(x + 14, y - 18), (x + 24, y - 18), (x + 22, y - 21), (x + 16, y - 21)], (70, 104, 160)); c.rect(x + 17, y - 8, x + 21, y - 6, (230, 230, 236))


def s_citytree(c, t, x=16, y=91):
    _slab(c, x - 9, y - 6, x + 9, y, (120, 112, 110))
    for xx in range(x - 7, x + 8, 3):
        c.rect(xx, y - 4, xx + 1, y - 4, (40, 40, 46))
    _cyl(c, x - 1, y - 32, x + 2, y - 6, (90, 64, 46))
    c.line(x, y - 26, x - 6, y - 34, (90, 64, 46)); c.line(x + 1, y - 28, x + 7, y - 34, (90, 64, 46))
    for dx, dy, rr in ((0, -40, 12), (-9, -34, 8), (10, -32, 8), (2, -48, 8), (-6, -44, 6), (8, -42, 6)):
        _orb(c, x + dx, y + dy, rr, rr * .72, (50, 110, 60))
    for i in range(16):
        lx, ly = x - 14 + n2(i, 3, 2) * 28, y - 54 + n2(i, 5, 2) * 26
        if c.get(round(lx), round(ly)) and n2(i, 7, 2) < .6:
            c.set(lx, ly, (110, 170, 90))


def s_kiosk(c, t, x=2, y=91):
    _slab(c, x, y - 32, x + 29, y, (50, 90, 80)); _slab(c, x - 1, y - 37, x + 31, y - 33, (36, 66, 60))
    c.rect(x + 2, y - 36, x + 28, y - 34, (220, 210, 170))
    for k in range(6):
        c.rect(x + 4 + k * 4, y - 35, x + 5 + k * 4, y - 35, (40, 60, 56))
    c.rect(x + 4, y - 27, x + 25, y - 14, (30, 30, 40))
    for i, xx in enumerate(range(x + 6, x + 24, 5)):                   # magazines on the rack
        cc = ((240, 230, 210), (230, 180, 90), (200, 90, 90), (120, 160, 210))[i % 4]
        _slab(c, xx, y - 25, xx + 3, y - 18, cc); c.rect(xx + 1, y - 23, xx + 2, y - 23, dk(cc, .5))
    _slab(c, x + 2, y - 12, x + 27, y - 10, (190, 180, 160))
    _slab(c, x + 6, y - 8, x + 23, y - 2, (240, 236, 226))
    for k in range(3):
        c.rect(x + 8, y - 7 + k * 2, x + 21 - k * 3, y - 7 + k * 2, (60, 60, 70))


def s_cone(c, t, x=6, y=91):
    for xx in (x, x + 18):
        for yy in range(y - 14, y + 1):
            hw = (yy - y + 14) * .3 + .5
            for px_ in range(int(xx + 4 - hw), int(xx + 4 + hw) + 1):
                _band(c, px_, yy, ramp((240, 120, 40)), .8 + 2.8 * max(0., math.cos(((px_ - xx - 4 + hw) / (2 * hw + .1) - .3) * math.pi)))
        c.rect(xx + 2, y - 8, xx + 6, y - 7, (250, 250, 250)); c.rect(xx - 2, y - 1, xx + 10, y, (200, 90, 30)); c.rect(xx - 2, y - 1, xx + 10, y - 1, (240, 130, 50))
    _slab(c, x + 3, y - 19, x + 23, y - 16, (236, 190, 50))
    for xx in range(x + 4, x + 22, 6):
        c.poly([(xx, y - 18), (xx + 2, y - 18), (xx + 5, y - 17), (xx + 3, y - 17)], (30, 30, 34))
    c.rect(x + 3, y - 15, x + 3, y - 11, (30, 30, 34)); c.rect(x + 23, y - 15, x + 23, y - 11, (30, 30, 34))
    c.set(x + 4, y - 20, (255, 160, 60) if t % 2 else (140, 70, 30))


def s_terminal(c, t, x=8, y=91, col=(0, 220, 255)):
    _slab(c, x + 4, y - 8, x + 14, y, (50, 54, 70)); c.rect(x + 2, y, x + 16, y, (34, 36, 48))
    c.poly([(x, y - 28), (x + 18, y - 28), (x + 16, y - 9), (x + 2, y - 9)], (40, 44, 60)); c.line(x, y - 28, x + 18, y - 28, (80, 86, 110))
    screen(c, t, x + 4, y - 24, x + 14, y - 14, mix(col, (8, 12, 24), .8), col, (30, 32, 44)); glow(c, x + 9, y - 19, 18, col, .25)
    c.rect(x + 3, y - 12, x + 15, y - 11, (30, 32, 44))
    for xx in range(x + 4, x + 15, 2):
        c.set(xx, y - 12, (90, 96, 120))
    c.set(x + 16, y - 4, (255, 60, 80) if t % 2 else (110, 30, 40))
    c.line(x + 16, y, x + 28, y + 2, (20, 20, 28)); c.line(x + 16, y - 1, x + 28, y + 1, (40, 40, 52))


def s_holosign(c, t, x=6, y=91, col=(255, 80, 180)):
    _pole(c, x + 11, y - 12, y, (60, 64, 80), 2); _slab(c, x + 6, y - 1, x + 17, y, (40, 44, 60))
    k = (.9, .7, .9, .4)[t]
    for yy in range(y - 44, y - 16):
        for xx in range(x, x + 24):
            ex, ey = xx - x, yy - y + 44
            border = ex in (0, 23) or ey in (0, 27)
            glyph = 4 < ex < 19 and 4 < ey < 23 and (ex * 2 + ey * 3) % 7 < 2 and (ey % 6) != 0
            scan = ey % 3 == (t % 3)
            if border or glyph:
                tint(c, xx, yy, col, k)
            elif scan:
                tint(c, xx, yy, col, k * .25)
    glow(c, x + 12, y - 30, 22, col, .25 * k)


def s_canisters(c, t, x=4, y=91):
    for i, (dx, col) in enumerate(((0, (200, 60, 50)), (10, (60, 120, 180)), (20, (230, 190, 60)))):
        _cyl(c, x + dx, y - 22, x + dx + 7, y, col); _orb(c, x + dx + 3.5, y - 22, 4, 2.2, col, cond=lambda a, b: b <= y - 22)
        _cyl(c, x + dx + 2, y - 27, x + dx + 5, y - 24, (150, 156, 166)); c.rect(x + dx + 1, y - 27, x + dx + 6, y - 27, (190, 196, 206))
        c.rect(x + dx, y - 12, x + dx + 7, y - 11, dk(col, .4))
        c.rect(x + dx + 2, y - 9, x + dx + 5, y - 7, (236, 236, 230)); c.set(x + dx + 3, y - 8, (30, 30, 34))
    _cyl(c, x - 2, y - 9, x + 29, y - 8, (60, 60, 66))


def s_robot(c, t, x=8, y=91):
    """Maintenance drone on its charging pad."""
    _slab(c, x, y - 1, x + 19, y, (60, 64, 80)); c.rect(x + 2, y - 2, x + 17, y - 2, (0, 220, 255) if t % 2 else (0, 110, 130))
    if t % 2:
        tint_rect(c, x + 3, y - 8, x + 16, y - 3, (0, 220, 255), .15, True)
    yy = y - 18 + PP[t]
    _orb(c, x + 9.5, yy + 5, 8, 6, (190, 196, 210))
    c.rect(x + 4, yy + 2, x + 15, yy + 5, (20, 24, 34)); c.rect(x + 5 + t * 2, yy + 3, x + 6 + t * 2, yy + 4, (255, 60, 80))
    c.rect(x + 9, yy - 4, x + 9, yy - 1, (150, 156, 170)); c.rect(x + 8, yy - 6, x + 10, yy - 5, (255, 200, 60) if t % 2 else (150, 110, 40))
    for s in (-1, 1):
        c.rect(x + 9.5 + s * 9, yy + 4, x + 9.5 + s * 10, yy + 7, (120, 126, 140))
    c.rect(x + 6, yy + 11, x + 13, yy + 11, (0, 220, 255))


def s_iv(c, t, x=16, y=91):
    _pole(c, x, y - 60, y, (150, 156, 164), 2); c.rect(x - 4, y - 60, x + 5, y - 59, (150, 156, 164))
    for s in (-1, 1):
        c.line(x, y, x + s * 7, y + 1, (110, 116, 124)); _orb(c, x + s * 7, y + 1, 1.2, 1.2, (40, 40, 46))
    c.rect(x - 5, y - 58, x - 2, y - 50, (220, 236, 240)); c.rect(x - 5, y - 58, x - 5, y - 50, (250, 255, 255)); c.rect(x - 4, y - 54, x - 2, y - 50, (180, 220, 240))
    c.rect(x - 4, y - 49, x - 3, y - 47, (150, 156, 164)); c.set(x - 3, y - 46 + t, (180, 220, 240))
    c.line(x - 3, y - 45, x + 4, y - 20, (200, 220, 230))
    _slab(c, x + 6, y - 16, x + 16, y - 14, (60, 110, 160)); _slab(c, x + 6, y - 24, x + 8, y - 16, (90, 96, 110))   # wheelchair corner
    ring(c, x + 11, y - 5, 5, (60, 64, 74)); ring(c, x + 11, y - 5, 4, (100, 104, 116)); c.set(x + 11, y - 5, (140, 146, 156))


def s_cooler(c, t, x=10, y=91):
    _slab(c, x, y - 26, x + 11, y, (220, 222, 226))
    c.rect(x + 2, y - 22, x + 9, y - 16, (200, 202, 210)); c.rect(x + 3, y - 19, x + 8, y - 18, (60, 62, 70))
    c.rect(x + 2, y - 21, x + 3, y - 20, (60, 120, 200)); c.rect(x + 8, y - 21, x + 9, y - 20, (200, 60, 60))
    _cyl(c, x + 2, y - 38, x + 9, y - 27, (150, 200, 240)); _orb(c, x + 5.5, y - 38, 4, 2, (170, 214, 246), cond=lambda a, b: b <= y - 38)
    c.rect(x + 2, y - 34, x + 9, y - 34, (110, 170, 220))
    c.set(x + 4, y - 28 - (t * 2), (240, 250, 255)); c.set(x + 6, y - 30 - t, (230, 245, 255))
    c.rect(x + 1, y - 3, x + 10, y - 3, (190, 192, 198))


def s_coatrack(c, t, x=14, y=91):
    _pole(c, x, y - 48, y, (96, 66, 44), 2)
    for s in (-1, 1):
        c.line(x + .5, y - 2, x + s * 6, y, (70, 46, 32)); c.line(x + .5, y - 44, x + s * 6, y - 48, (96, 66, 44))
        _orb(c, x + s * 6, y - 48, 1.2, 1.2, (150, 110, 70))
    c.poly([(x - 8, y - 44), (x - 1, y - 44), (x, y - 20), (x - 10, y - 20)], (90, 80, 70))              # coat
    c.poly([(x - 4, y - 44), (x - 1, y - 44), (x, y - 20), (x - 5, y - 20)], (70, 62, 54)); c.line(x - 5, y - 42, x - 5, y - 22, (60, 52, 46))
    c.rect(x - 9, y - 22, x - 1, y - 20, (110, 98, 86))
    _orb(c, x + 6, y - 50, 6, 2.6, (50, 46, 50), cond=lambda a, b: b <= y - 49); _orb(c, x + 6, y - 52, 3.6, 2.6, (50, 46, 50)); c.rect(x + 3, y - 51, x + 9, y - 51, (120, 40, 40))
    c.poly([(x + 2, y - 30), (x + 5, y - 30), (x + 6, y - 6), (x + 3, y - 6)], (40, 40, 44))             # umbrella
    c.line(x + 3, y - 30, x + 1, y - 34, (40, 40, 44))


def s_globe(c, t, x=10, y=91):
    for k in range(18):
        a = math.pi * .2 + k / 17 * math.pi * 1.2
        c.set(x + 8 + math.cos(a) * 10, y - 16 - math.sin(a) * 10, (200, 166, 80))
    _orb(c, x + 8, y - 16, 8, 8, (70, 120, 150))
    sh = t * 2
    for dx, dy, rx, ry in ((-3, -3, 3, 2.4), (2, 2, 2.4, 3.4), (4, -5, 1.6, 1.2)):        # turning continents
        cx = x + 8 + ((dx + sh + 8) % 16) - 8
        c.ellipse(cx, y - 16 + dy, rx, ry, (110, 160, 100), cond=lambda a, b: ((a - x - 8) / 8) ** 2 + ((b - y + 16) / 8) ** 2 < .82)
    c.set(x + 5, y - 20, (200, 230, 240))
    _cyl(c, x + 7, y - 7, x + 9, y - 1, (110, 72, 44)); _slab(c, x + 2, y - 1, x + 14, y, (110, 72, 44))


def s_armor(c, t, x=8, y=91):
    _slab(c, x + 5, y - 6, x + 15, y, (70, 50, 40))
    _cyl(c, x + 4, y - 30, x + 16, y - 12, (150, 156, 170))
    c.rect(x + 4, y - 22, x + 16, y - 22, (110, 116, 130)); c.rect(x + 4, y - 16, x + 16, y - 16, (110, 116, 130))
    for s in (-1, 1):
        _orb(c, x + 10 + s * 7, y - 29, 3.4, 2.4, (170, 176, 190))
        _cyl(c, x + 10 + s * 7 - 1, y - 27, x + 10 + s * 7 + 1, y - 16, (130, 136, 150))
    _cyl(c, x + 6, y - 11, x + 9, y - 6, (120, 126, 140)); _cyl(c, x + 11, y - 11, x + 14, y - 6, (120, 126, 140))
    _orb(c, x + 10, y - 36, 5, 5.4, (170, 176, 190)); c.rect(x + 6, y - 37, x + 14, y - 36, (30, 30, 40))
    for xx in range(x + 7, x + 14, 2):
        c.set(xx, y - 34, (30, 30, 40))
    for k in range(7):                                                   # faction plume
        c.rect(x + 10 + k * .4, y - 42 - k, x + 11 + k * .6, y - 42 - k, K1 if k % 3 else K3)
    _pole(c, x + 20, y - 48, y, (120, 90, 60), 2)
    c.poly([(x + 18, y - 48), (x + 23, y - 48), (x + 20.5, y - 56)], STEEL); c.line(x + 20, y - 55, x + 20, y - 49, (240, 244, 250))
    c.poly([(x + 22, y - 46), (x + 27, y - 44), (x + 22, y - 42)], K1)


def s_antenna(c, t):
    _pole(c, 16, 20, 89, (60, 60, 70), 2)
    for yy, w in ((32, 6), (44, 4), (56, 3)):
        c.rect(17 - w, yy, 17 + w, yy, (60, 60, 70)); c.set(17 - w, yy + 1, (90, 90, 100)); c.set(17 + w, yy + 1, (90, 90, 100))
    c.line(16, 60, 8, 89, (50, 50, 58)); c.line(17, 60, 25, 89, (50, 50, 58)); _slab(c, 10, 88, 22, 89, (50, 50, 58))
    if t % 2 == 0:
        glow(c, 16.5, 18, 10, '#ff3030', .6)
    c.rect(16, 17, 17, 18, (255, 60, 50) if t % 2 == 0 else (110, 30, 30))
    _orb(c, 27, 75, 7, 7, (170, 176, 186)); _orb(c, 28, 74, 4, 4, (110, 116, 126)); c.rect(28, 74, 30, 72, (200, 204, 214))
    _cyl(c, 26, 82, 27, 89, (90, 96, 106))


def s_acunit(c, t):
    _slab(c, 0, 66, 33, 89, (150, 150, 156)); c.rect(0, 89, 33, 89, (90, 90, 96))
    for yy in range(70, 87, 2):
        c.rect(26, yy, 31, yy, (110, 110, 116))
    c.ellipse(13, 77.5, 9, 9, (60, 60, 66)); ring(c, 13, 77.5, 9, (120, 120, 126)); ring(c, 13, 77.5, 9.6, (180, 180, 186), math.pi, math.pi * 1.6)
    a = t * math.pi / 6
    for k in range(4):
        aa = a + k * math.pi / 2
        c.poly([(13, 77.5), (13 + math.cos(aa) * 7, 77.5 + math.sin(aa) * 7), (13 + math.cos(aa + .5) * 7, 77.5 + math.sin(aa + .5) * 7)], (130, 130, 136))
    for k in range(-8, 9, 3):
        c.line(13 + k, 69, 13 + k, 86, (40, 40, 46)) if abs(k) < 8 else None
    _orb(c, 13, 77.5, 1.6, 1.6, (180, 180, 186))
    c.rect(4, 90, 6, 92, (60, 60, 66)); c.rect(27, 90, 29, 92, (60, 60, 66))


def s_watertower(c, t):
    for lx in (4, 30):
        _pole(c, lx, 52, 89, (50, 40, 36), 2)
    c.line(5, 72, 31, 56, (50, 40, 36)); c.line(5, 56, 31, 72, (50, 40, 36)); c.line(5, 88, 31, 74, (50, 40, 36)); c.line(5, 74, 31, 88, (50, 40, 36))
    _cyl(c, 0, 24, 35, 52, (120, 78, 50))
    for x in range(1, 35, 4):
        c.rect(x, 25, x, 52, (86, 54, 36))
    for yy in (30, 46):
        _cyl(c, 0, yy, 35, yy + 1, (60, 60, 64)); c.set(6, yy, (150, 150, 156))
    c.poly([(-2, 24), (17.5, 12), (37, 24)], (80, 54, 40)); c.poly([(17.5, 12), (37, 24), (17.5, 24)], (62, 42, 32)); c.line(-2, 24, 17.5, 12, (120, 84, 60))
    c.rect(17, 9, 18, 12, (60, 60, 64)); c.rect(0, 53, 35, 54, (70, 56, 44))


def s_vent(c, t):
    _cyl(c, 12, 68, 17, 89, (90, 90, 96)); _cyl(c, 9, 64, 20, 68, (110, 110, 116)); c.poly([(8, 64), (21, 64), (18, 60), (11, 60)], (130, 130, 136))
    smoke(c, 14.5, 58, t, 5, (190, 186, 196), .35, 2.4, 6)
    _slab(c, 22, 78, 35, 89, (110, 112, 120))
    for yy in range(80, 88, 2):
        c.rect(24, yy, 33, yy, (70, 72, 80))


def s_pigeon(c, t):
    for k, (bx, by, ph) in enumerate(((12 + PP[t] * 2, 87, t), (26, 89, (t + 2) % 4))):
        peck = ph == 2
        c.poly([(bx - 3, by), (bx + 4, by), (bx + 5, by - 3), (bx, by - 5), (bx - 3, by - 3)], (120, 124, 140))
        c.rect(bx - 1, by - 4, bx + 3, by - 3, (150, 156, 176)); c.line(bx - 3, by - 2, bx + 2, by - 1, (90, 94, 110))
        hx, hy = bx + 5, by - 6 + (3 if peck else 0)
        c.rect(hx, hy, hx + 2, hy + 2, (100, 104, 124)); c.set(hx + 1, hy + 2, (110, 160, 140)); c.set(hx + 1, hy, (240, 120, 60)); c.set(hx + 3, hy + 1, (60, 56, 60))
        c.set(bx, by + 1, (200, 120, 80)); c.set(bx + 2, by + 1, (200, 120, 80))
    for k in range(4):
        c.set(6 + k * 5, 91, (200, 190, 150))


def s_valve(c, t):
    _cyl(c, 4, 52, 11, 93, (110, 116, 126)); _cyl(c, 2, 64, 13, 66, (70, 76, 86))
    for yy in (65,):
        for xx in range(3, 13, 3):
            c.set(xx, yy, (160, 166, 176))
    for yy in range(72, 77):
        for xx in range(11, 30):
            _band(c, xx, yy, ramp((110, 116, 126)), (3.4, 3, 2.4, 1.6, .8)[yy - 72])
    _cyl(c, 26, 70, 29, 78, (90, 96, 106))
    ring(c, 22, 64, 6, (190, 50, 50)); ring(c, 22, 64, 5.4, (150, 36, 40))
    for a in range(0, 360, 90):
        c.line(22, 64, 22 + math.cos(math.radians(a + t * 20)) * 5, 64 + math.sin(math.radians(a + t * 20)) * 5, (190, 50, 50))
    _cyl(c, 21, 64, 22, 72, (120, 126, 136))
    smoke(c, 31, 72, t, 3, (220, 220, 226), .4, 2, 4)
    for k in range(3):
        c.set(30, 80 + k * 3 + t % 2, (120, 170, 200))


def s_cables(c, t):
    for i, (x, col) in enumerate(((6, (30, 30, 38)), (14, (60, 30, 40)), (24, (30, 44, 60)), (19, (40, 40, 30)))):
        for y in range(36, 93):
            xx = x + math.sin(y * .2 + i) * 3.2
            c.set(xx, y, col); c.set(xx + 1, y, hi(col, .2))
    _slab(c, 0, 24, 31, 36, (50, 54, 70))
    for xx in range(2, 30, 6):
        c.rect(xx, 26, xx + 3, 27, (36, 40, 54))
    for k, x in enumerate(range(4, 28, 6)):
        c.rect(x, 31, x + 1, 32, ((0, 220, 255), (255, 60, 80), (120, 255, 140), (255, 200, 60))[(k + t) % 4])
    if t == 1:
        c.set(20, 70, (255, 240, 140)); c.set(21, 69, (255, 255, 220))


def s_easel(c, t, x=6, y=91):
    for dx in (0, 20):
        c.line(x + 10, y - 40, x + dx, y, (110, 78, 50)); c.line(x + 11, y - 40, x + dx + 1, y, (140, 104, 70))
    c.line(x + 10, y - 40, x + 12, y, (90, 62, 40))
    _slab(c, x + 2, y - 34, x + 20, y - 12, (236, 230, 216))
    c.rect(x + 3, y - 33, x + 19, y - 22, (150, 190, 220)); c.rect(x + 3, y - 22, x + 19, y - 13, (120, 160, 90))
    c.poly([(x + 4, y - 14), (x + 10, y - 27), (x + 18, y - 14)], (90, 130, 170)); c.poly([(x + 8, y - 23), (x + 10, y - 27), (x + 12, y - 23)], (240, 244, 250))
    _orb(c, x + 16, y - 29, 2.4, 2.4, (240, 190, 80))
    _slab(c, x + 1, y - 11, x + 21, y - 10, (110, 78, 50))
    c.poly([(x + 20, y - 4), (x + 29, y - 6), (x + 28, y - 1), (x + 21, y)], (180, 140, 90))           # palette
    for k, pc in enumerate(((220, 60, 60), (240, 200, 80), (60, 110, 200), (240, 240, 240))):
        c.set(x + 22 + k * 2, y - 3 - k % 2, pc)


def s_piano(c, t):
    _slab(c, 0, 66, 33, 77, (30, 26, 34)); c.rect(1, 67, 32, 67, (70, 64, 80))
    c.rect(2, 69, 31, 75, (44, 38, 50)); c.rect(2, 69, 31, 69, (20, 16, 24))
    c.rect(2, 78, 31, 80, (240, 240, 236)); c.rect(2, 80, 31, 80, (190, 190, 186))
    for x in range(3, 31, 2):
        c.set(x, 78, (20, 20, 24)); c.set(x, 79, (20, 20, 24)) if x % 6 else None
    _slab(c, 0, 81, 33, 83, (30, 26, 34))
    for lx in (2, 30):
        _cyl(c, lx, 84, lx + 2, 91, (40, 34, 44)); c.rect(lx - 1, 91, lx + 3, 91, GOLD)
    _slab(c, 10, 60, 22, 66, (236, 230, 216)); c.rect(12, 62, 20, 62, (90, 90, 96)); c.rect(12, 64, 18, 64, (90, 90, 96))
    _cyl(c, 26, 62, 30, 65, GOLD); candle(c, 28, 58, t, 1, 8)


def s_paperlantern(c, t, x=14, y=91, col=(220, 50, 40)):
    _pole(c, x, y - 32, y, (60, 40, 30), 2); _slab(c, x - 4, y - 1, x + 5, y, (50, 34, 26)); c.rect(x, y - 32, x + 9, y - 31, (60, 40, 30))
    s = SW[t] * .8
    lx = x + 8 + s
    glow(c, lx, y - 22, 16, '#ff9060', .4)
    c.rect(lx - 1, y - 30, lx, y - 28, (60, 40, 30))
    _orb(c, lx, y - 22, 5.4, 6.4, col, lo=1.4)
    for yy in (y - 26, y - 22, y - 18):
        for xx in range(int(lx - 5), int(lx + 6)):
            if c.get(xx, yy) and ((xx - lx) / 5.4) ** 2 + ((yy - y + 22) / 6.4) ** 2 < .95:
                tint(c, xx, yy, (40, 10, 10), .35)
    c.rect(lx - 1, y - 23, lx, y - 21, (255, 210, 140))
    c.rect(lx - 3, y - 29, lx + 2, y - 28, GOLD); c.rect(lx - 3, y - 16, lx + 2, y - 15, GOLD)
    c.rect(lx - 1, y - 14, lx, y - 10, GOLD if col != K1 else K2)


def s_chair(c, t, x=8, y=91, col=(40, 44, 56)):
    _slab(c, x, y - 24, x + 11, y - 12, col)
    c.rect(x + 2, y - 22, x + 9, y - 14, hi(col, .08))
    _slab(c, x - 2, y - 12, x + 13, y - 8, hi(col, .15))
    _cyl(c, x + 4, y - 7, x + 6, y - 2, (30, 30, 36))
    c.rect(x - 2, y - 1, x + 13, y - 1, (30, 30, 36))
    for wx in (x - 2, x + 5, x + 13):
        _orb(c, wx, y, 1.2, 1.2, (20, 20, 24))
    c.rect(x - 3, y - 15, x - 2, y - 11, (30, 30, 36)); c.rect(x + 13, y - 15, x + 14, y - 11, (30, 30, 36))


SIDE = lambda n, cat, tags, fn, *a, **k: P('side.' + n, cat, 'side', tags, fn, *a, **k)
SIDE('barrels', 'prop', 'storage tavern rustic nautical military ship', s_barrels)
SIDE('crates', 'prop', 'storage tavern rustic nautical military shop mine ship', s_crates)
SIDE('crates.grey', 'prop', 'storage industrial garage cyber tech', s_crates, 2, 89, (120, 124, 130))
SIDE('sacks', 'prop', 'storage rustic nautical farm shop', s_sacks)
SIDE('rack', 'prop', 'military castle forge', s_rack)
SIDE('rack.east', 'prop', 'wuxia sect training', s_rack, 4, 89, True)
SIDE('shield', 'decor', 'military castle faction sect noble', s_shield)
SIDE('brazier', 'light', 'military castle temple fantasy camp ruin', s_brazier)
SIDE('brazier.blue', 'light', 'magic horror crypt snow', s_brazier, 20, 89, 28, '#60c0ff')
SIDE('beacon', 'light', 'military camp', s_beacon)
SIDE('campfire', 'light', 'camp nature cave rustic', s_campfire)
SIDE('candelabra', 'light', 'noble mansion temple sacred crypt study', s_candelabra)
SIDE('plant', 'decor', 'home office modern corp medical', s_plant)
SIDE('plant.palm', 'decor', 'home office corp desert club noble', s_plant, 10, 89, (200, 196, 190), 'palm')
SIDE('plant.bonsai', 'decor', 'wuxia tea home garden', s_plant, 10, 89, (90, 110, 130), 'bonsai')
SIDE('plant.dead', 'decor', 'horror mansion ruin', s_plant, 10, 89, (110, 90, 80), 'dead')
SIDE('urn', 'decor', 'noble temple desert mansion tomb', s_urn)
SIDE('urn.blue', 'decor', 'wuxia tea noble mansion', s_urn, 10, 89, (230, 234, 240), (60, 90, 170))
SIDE('urn.faction', 'decor', 'faction sect noble', s_urn, 10, 89, K1, K2)
SIDE('statue', 'decor', 'noble castle temple garden', s_statue)
SIDE('statue.lion', 'decor', 'wuxia sect temple garden', s_statue, 8, 89, (160, 164, 160), 'lion')
SIDE('statue.obelisk', 'decor', 'desert tomb ruin magic', s_statue, 8, 89, (190, 170, 130), 'obelisk')
SIDE('statue.broken', 'decor', 'ruin horror desert garden', s_statue, 4, 91, (150, 150, 150), 'broken')
SIDE('lamp', 'light', 'street modern nautical transit', s_lamp)
SIDE('lamp.gas', 'light', 'street fantasy mansion horror', s_lamp, 16, 91, '#ffc070', (60, 44, 36))
SIDE('lamp.neon', 'light', 'street cyber', s_lamp, 16, 91, '#60e0ff', (40, 44, 64))
SIDE('stonelantern', 'light', 'wuxia garden temple nature', s_stonelantern)
SIDE('signpost', 'prop', 'rustic nature road', s_signpost)
SIDE('rock', 'prop', 'nature cave peaks desert road', s_rock)
SIDE('rock.moss', 'prop', 'nature forest swamp ruin', s_rock, 16, 93, 16, (100, 104, 100), (70, 120, 60))
SIDE('rock.sand', 'prop', 'desert', s_rock, 16, 91, 14, (160, 130, 100))
SIDE('rock.snow', 'prop', 'snow peaks', s_rock, 16, 91, 14, (120, 130, 150), (240, 246, 252))
SIDE('bush', 'decor', 'nature garden rustic street', s_bush)
SIDE('bush.flowers', 'decor', 'nature garden rustic noble', s_bush, 16, 91, 16, (52, 104, 52), (96, 160, 80), ((240, 220, 90), (230, 120, 150), (240, 240, 250)))
SIDE('bush.dark', 'decor', 'horror swamp nature', s_bush, 16, 91, 16, (30, 56, 50), (50, 84, 70))
SIDE('ferns', 'decor', 'nature forest swamp', s_ferns)
SIDE('bench', 'furn', 'street garden transit rustic modern', s_bench)
SIDE('stall', 'furn', 'shop street rustic nautical', s_stall)
SIDE('stall.green', 'furn', 'shop street rustic', s_stall, 0, 91, (60, 130, 90))
SIDE('stall.blue', 'furn', 'shop street nautical wuxia', s_stall, 0, 91, (60, 90, 170))
SIDE('stall.faction', 'furn', 'shop street faction', s_stall, 0, 91, K1, K2)
SIDE('stump', 'prop', 'nature forest rustic', s_stump)
SIDE('log', 'prop', 'nature forest swamp camp', s_log)
SIDE('mushrooms', 'prop', 'cave magic swamp under', s_mushrooms)
SIDE('mushrooms.violet', 'prop', 'cave magic horror forest', s_mushrooms, 6, 91, '#c080ff')
SIDE('crystals', 'prop', 'cave magic mine snow', s_crystals)
SIDE('crystals.red', 'prop', 'cave magic volcano horror', s_crystals, 6, 91, '#ff6050')
SIDE('stalagmites', 'prop', 'cave mine under', s_stalagmites)
SIDE('stalagmites.ice', 'prop', 'snow cave', s_stalagmites, 4, 91, (170, 210, 236))
SIDE('bones', 'prop', 'horror dungeon crypt desert cave', s_bones)
SIDE('tomb', 'prop', 'graves horror crypt', s_tomb)
SIDE('tomb.cross', 'prop', 'graves horror rustic', s_tomb, 6, 91, (0, 0, 0), 'cross')
SIDE('deadtree', 'prop', 'horror graves swamp desert', s_deadtree)
SIDE('cactus', 'prop', 'desert', s_cactus)
SIDE('ruinpillars', 'arch', 'desert ruin tomb', s_ruinpillars)
SIDE('ruinpillars.grey', 'arch', 'ruin horror garden nature', s_ruinpillars, (150, 154, 150))
SIDE('snowpine', 'prop', 'snow', s_snowpine)
SIDE('snowman', 'prop', 'snow rustic', s_snowman)
SIDE('tent', 'prop', 'camp military desert faction', s_tent)
SIDE('well', 'arch', 'rustic farm road', s_well)
SIDE('cart', 'prop', 'rustic farm shop road', s_cartwheel)
SIDE('scarecrow', 'prop', 'farm rustic horror', s_scarecrow)
SIDE('fishrack', 'prop', 'nautical rustic', s_fishrack)
SIDE('hoist', 'prop', 'nautical industrial mine', s_hoist)
SIDE('anchor', 'prop', 'nautical ship', s_anchor)
SIDE('gullpost', 'prop', 'nautical', s_gullpost)
SIDE('bollard', 'prop', 'nautical', s_bollard)
SIDE('ropecoil', 'prop', 'nautical ship', s_ropecoil)
SIDE('ballista', 'prop', 'military castle', s_ballista)
SIDE('scope', 'prop', 'military study ship roof', s_scope)
SIDE('arrows', 'prop', 'military castle training', s_arrows)
SIDE('dummy', 'prop', 'training wuxia military', s_dummy)
SIDE('incense', 'prop', 'wuxia temple sacred sect', s_incense)
SIDE('bamboo', 'decor', 'wuxia garden nature tea', s_bamboo)
SIDE('paperlantern', 'light', 'wuxia tea sect street', s_paperlantern)
SIDE('paperlantern.faction', 'light', 'wuxia sect faction', s_paperlantern, 14, 91, K1)
SIDE('dumpster', 'prop', 'alley modern street', s_dumpster)
SIDE('trash', 'prop', 'alley modern street cyber under', s_trash)
SIDE('oildrum', 'light', 'alley cyber industrial under camp', s_oildrum)
SIDE('hydrant', 'prop', 'street modern', s_hydrant)
SIDE('citytree', 'decor', 'street modern garden corp', s_citytree)
SIDE('kiosk', 'furn', 'street modern transit', s_kiosk)
SIDE('cone', 'prop', 'street garage industrial transit', s_cone)
SIDE('terminal', 'furn', 'cyber tech street corp ship-scifi', s_terminal)
SIDE('terminal.amber', 'furn', 'tech industrial military lab', s_terminal, 8, 91, (255, 180, 60))
SIDE('holosign', 'decor', 'cyber street club', s_holosign)
SIDE('holosign.cyan', 'decor', 'cyber street corp tech', s_holosign, 6, 91, (0, 220, 255))
SIDE('canisters', 'prop', 'industrial lab garage tech medical', s_canisters)
SIDE('robot', 'prop', 'cyber tech lab corp ship-scifi', s_robot)
SIDE('iv', 'prop', 'medical', s_iv)
SIDE('cooler', 'furn', 'office modern police medical school', s_cooler)
SIDE('coatrack', 'furn', 'office home mansion police modern', s_coatrack)
SIDE('globe', 'decor', 'study mansion office school', s_globe)
SIDE('armor', 'decor', 'castle noble mansion faction', s_armor)
SIDE('antenna', 'prop', 'roof modern cyber', s_antenna)
SIDE('acunit', 'prop', 'roof modern alley industrial', s_acunit)
SIDE('watertower', 'arch', 'roof modern', s_watertower)
SIDE('vent', 'prop', 'roof industrial modern under', s_vent)
SIDE('pigeon', 'prop', 'transit street roof', s_pigeon)
SIDE('valve', 'prop', 'sewer industrial under', s_valve)
SIDE('cables', 'prop', 'cyber tech server under', s_cables)
SIDE('easel', 'decor', 'home study mansion school', s_easel)
SIDE('piano', 'furn', 'mansion noble club', s_piano)
SIDE('chair', 'furn', 'office police school modern', s_chair)
SIDE('chair.red', 'furn', 'home mansion club', s_chair, 8, 91, (130, 40, 50))


# ======================================================================= faction: banners, emblems, flags
def banner(c, t, shape='point', x=60):
    """Hanging faction banner, cloth x..x+11, rod at y 6. K1 cloth, K3 folds, K2 trim."""
    s = SW[(t + x) % 4] * .8
    c.rect(x - 3, 6, x + 14, 7, (60, 44, 30)); c.rect(x - 3, 6, x + 14, 6, (110, 84, 56))
    for fx_ in (x - 4, x + 15):
        c.rect(fx_, 5, fx_, 8, K2)
    c.rect(x + 2, 4, x + 9, 5, (60, 44, 30))
    bot = 47
    for y in range(8, bot + 1):
        o = s * (y - 8) / 40
        c.rect(x + o, y, x + 11 + o, y, K1)
        c.set(x + o, y, K3); c.set(x + 11 + o, y, K3)
        c.set(x + 4 + o, y, K3)                                           # fold in the cloth
        c.set(x + 1 + o, y, K2) if shape != 'scroll' else None          # inner trim line
        c.set(x + 10 + o, y, K2) if shape != 'scroll' else None
        if shape == 'striped' and y in (12, 13, 14, 40, 41, 42):
            c.rect(x + o, y, x + 11 + o, y, K2)
    c.rect(x, 8, x + 11, 9, K2)
    s = s * 1.0
    if shape in ('point', 'striped'):
        c.poly([(x + s, bot), (x + 12 + s, bot), (x + 6 + s, bot + 7)], K1); c.line(x + s, bot, x + 6 + s, bot + 6, K2); c.line(x + 11 + s, bot, x + 6 + s, bot + 6, K2)
        c.rect(x + 5 + s, bot + 7, x + 6 + s, bot + 8, K2)
    elif shape == 'swallow':
        c.poly([(x + s, bot), (x + 5 + s, bot), (x + s, bot + 8)], K1); c.poly([(x + 7 + s, bot), (x + 12 + s, bot), (x + 12 + s, bot + 8)], K1)
        c.line(x + s, bot, x + s, bot + 7, K3); c.line(x + 11 + s, bot, x + 11 + s, bot + 7, K3)
    elif shape == 'fringe':
        c.rect(x + s, bot + 1, x + 11 + s, bot + 2, K2)
        for xx in range(0, 12, 2):
            c.rect(x + xx + s, bot + 3, x + xx + s, bot + 5 + (xx // 2) % 2, K2)
    else:                                                               # scroll: weighted rod at the bottom
        c.rect(x - 2 + s, bot + 1, x + 13 + s, bot + 2, (60, 44, 30)); c.rect(x - 2 + s, bot + 1, x + 13 + s, bot + 1, (110, 84, 56))
        c.rect(x - 3 + s, bot, x - 3 + s, bot + 3, K2); c.rect(x + 14 + s, bot, x + 14 + s, bot + 3, K2)
        c.rect(x + 5 + s, bot + 3, x + 6 + s, bot + 8, K2); c.set(x + 5 + s, bot + 9, K2)


def _g_wave(p):
    for k in (0, 7):
        for x in range(12):
            y = 3 + k + math.sin(x / 11 * math.pi * 2) * 2
            p(x, y); p(x, y + 1)


def _g_ring(p):
    for y in range(14):
        for x in range(12):
            d = math.hypot(x - 5.5, y - 6.5)
            if 4 <= d <= 6.2:
                p(x, y)
    p(5, 0); p(6, 0); p(5, 13); p(6, 13)


def _g_claw(p):
    for k in range(3):
        for y in range(13):
            x = k * 3.6 + y * .28
            p(x, y)
            if 1 < y < 11:
                p(x + 1, y)


GLYPHS = {
    'bar': ['...######...'] + ['....####....'] * 12 + ['...######...'],
    'cross': ['.....##.....', '....####....', '.....##.....', '.....##.....', '.....##.....', '.#..####..#.', '############', '############',
              '.#..####..#.', '.....##.....', '.....##.....', '.....##.....', '....####....', '.....##.....'],
    'sun': ['.....##.....', '.#...##...#.', '..#......#..', '....####....', '...######...', '...######...', '##.######.##', '##.######.##',
            '...######...', '...######...', '....####....', '..#......#..', '.#...##...#.', '.....##.....'],
    'moon': ['...#####....', '.####.......', '.###........', '###.......#.', '###......###', '##........#.', '##..........', '##..........',
             '###.........', '###.........', '.###......#.', '.#####..###.', '..#######...', '....###.....'],
    'sword': ['.....##.....', '....####....', '....####....', '....####....', '....####....', '....####....', '....####....', '....####....',
              '.##########.', '.##########.', '.....##.....', '.....##.....', '....####....', '....####....'],
    'diamond': ['.....##.....', '....####....', '...######...', '..###..###..', '.###....###.', '###..##..###', '##..####..##', '##..####..##',
                '###..##..###', '.###....###.', '..###..###..', '...######...', '....####....', '.....##.....'],
    'chevron': ['............', '##........##', '###......###', '.###....###.', '..###..###..', '...######...', '....####....', '##........##',
                '###......###', '.###....###.', '..###..###..', '...######...', '....####....', '............'],
    'tower': ['##.##..##.##', '##.##..##.##', '############', '############', '.##########.', '..########..', '..###..###..', '..###..###..',
              '..########..', '..########..', '..###..###..', '..##....##..', '..##....##..', '.##########.'],
    'flame': ['......#.....', '.....##.....', '.....###....', '....####....', '...#####..#.', '..######.##.', '..#########.', '.####..####.',
              '.###....###.', '.###....###.', '.###.##.###.', '..###..###..', '...######...', '....####....'],
    'eye': ['............', '............', '....####....', '..########..', '.###....###.', '##..####..##', '#..######..#', '#..######..#',
            '##..####..##', '.###....###.', '..########..', '....####....', '............', '............'],
    'wave': _g_wave,
    'tree': ['.....##.....', '....####....', '...######...', '..########..', '...######...', '..########..', '.##########.', '..########..',
             '.##########.', '############', '.....##.....', '.....##.....', '....####....', '...######...'],
    'ring': _g_ring,
    'bolt': ['.......####.', '......####..', '.....####...', '....####....', '...####.....', '..#########.', '.#########..', '......####..',
             '.....####...', '....####....', '...###......', '..###.......', '.##.........', '#...........'],
    'claw': _g_claw,
    'lotus': ['.....##.....', '....####....', '....####....', '.#..####..#.', '.##.####.##.', '.###.##.###.', '####.##.####', '.###....###.',
              '..##....##..', '############', '.##########.', '...######...', '.....##.....', '....####....'],
}


def emblem(c, t, kind, x=60, y=20):
    """12x14 faction glyph (K2) with a K3 drop shadow, swaying with the banner it sits on."""
    x += SW[(t + 30) % 4] * .4
    pts = set()
    g = GLYPHS[kind]
    if callable(g):
        g(lambda gx, gy: pts.add((int(round(gx)), int(round(gy)))))
    else:
        pts = {(gx, gy) for gy, row in enumerate(g) for gx, ch in enumerate(row) if ch == '#'}
    for gx, gy in pts:
        if (gx + 1, gy + 1) not in pts:
            c.set(x + gx + 1, y + gy + 1, K3)
    for gx, gy in pts:
        c.set(x + gx, y + gy, K2)


def flag(c, t, kind='pole', x=30):
    _pole(c, x, 6, 89, (96, 70, 50), 2)
    c.rect(x - 1, 3, x + 2, 5, K2); c.rect(x, 2, x + 1, 2, K2)
    _slab(c, x - 3, 88, x + 4, 90, (70, 50, 36))
    if kind == 'pole':
        for i in range(24):
            ph = i / 24 * math.pi * 1.6 + t * math.pi / 2
            dy = math.sin(ph) * 2.4 * (i / 24)
            sh = math.cos(ph) * (i / 24)
            col = K3 if sh < -.25 else K1
            c.rect(x + 2 + i, 7 + dy, x + 2 + i, 7 + dy + 15 - i * .2, col)
            c.set(x + 2 + i, 7 + dy, K2)
        c.rect(x + 7, 11, x + 12, 16, K2); c.rect(x + 8, 12, x + 11, 15, K3); c.rect(x + 9, 13, x + 10, 14, K2)
    elif kind == 'vertical':                                            # tall east-style standard
        s = SW[t]
        c.rect(x, 6, x + 13, 7, (96, 70, 50)); c.rect(x + 13, 6, x + 13, 8, K2)
        for y in range(8, 53):
            o = s * (y - 8) / 45
            c.rect(x + 2 + o, y, x + 12 + o, y, K1); c.set(x + 12 + o, y, K3); c.set(x + 2 + o, y, K3)
            if y % 7 == 0:
                c.rect(x + 3 + o, y, x + 11 + o, y, K3)
        for y in (16, 26, 36):                                            # painted characters
            o = s * (y - 8) / 45
            c.rect(x + 5 + o, y, x + 9 + o, y, K2); c.rect(x + 7 + o, y - 2, x + 7 + o, y + 4, K2); c.rect(x + 5 + o, y + 3, x + 6 + o, y + 3, K2); c.rect(x + 8 + o, y + 2, x + 9 + o, y + 2, K2)
        for k in range(4):
            c.set(x + 3 + k * 3 + s, 53 + k % 2, K2)
    else:                                                               # pennant string
        for i in range(5):
            w = 10 + SW[(t + i) % 4] * 1.5
            y0 = 8 + i * 10
            c.poly([(x + 2, y0), (x + 2 + w, y0 + 4), (x + 2, y0 + 8)], K1 if i % 2 else K2)
            c.line(x + 2, y0 + 8, x + 2 + w, y0 + 4, K3)


BANNERS = [P('banner.' + k, 'decor', 'banner', 'faction', banner, k) for k in ('point', 'swallow', 'fringe', 'scroll', 'striped')]
EMBLEMS = [P('emblem.' + k, 'decor', 'emblem', 'faction', emblem, k) for k in
           ('bar', 'cross', 'sun', 'moon', 'sword', 'diamond', 'chevron', 'tower', 'flame', 'eye', 'wave', 'tree', 'ring', 'bolt', 'claw', 'lotus')]
FLAGS = [P('flag.' + k, 'decor', 'flag', 'faction', flag, k) for k in ('pole', 'vertical', 'pennants')]


# ======================================================================= MID: exterior structures (bottom y 75)
def _merlon(c, x0, y0, x1, y1, base, mortar, rp, seed):
    bricks(c, x0, y0, x1, y1, base, mortar, bw=12, bh=6, seed=seed)
    c.rect(x0, y0, x1, y0 + 1, rp[4]); c.rect(x0, y0 + 2, x1, y0 + 2, rp[3])
    tint_rect(c, x1 - 2, y0 + 2, x1, y1, (10, 8, 24), .3); c.rect(x0, y0 + 2, x0, y1, rp[3])


def m_parapet(c, t, base='#8a8290', mortar='#3a3442', style='crenel'):
    rp = ramp(base)
    if style == 'palisade':
        for x in range(0, BW, 8):
            top = 50 + (x // 8 * 7) % 5
            _cyl(c, x, top, x + 6, 75, base)
            c.poly([(x, top), (x + 7, top), (x + 3.5, top - 5)], rp[3]); c.line(x + 3.5, top - 5, x + 6, top, rp[1])
            for yy in range(top + 3, 75, 5):
                c.set(x + 2 + (yy // 5) % 3, yy, rp[1])
        for yy in (60, 70):
            c.rect(0, yy, 191, yy + 1, (150, 120, 76)); c.rect(0, yy + 1, 191, yy + 1, (100, 76, 48))
            for x in range(3, BW, 8):
                c.set(x, yy - 1, (170, 140, 90))
        return
    bricks(c, 0, 62, 191, 75, base, mortar, bw=16, bh=6, seed=4)
    if style == 'crenel':
        for x in range(18, 176, 26):
            _merlon(c, x, 44, x + 13, 61, base, mortar, rp, x)
    elif style == 'low':
        c.rect(0, 51, 191, 52, (70, 70, 82)); c.rect(0, 51, 191, 51, (130, 130, 144)); c.rect(0, 53, 191, 53, (34, 34, 44))
        for x in range(4, BW, 12):
            c.rect(x, 52, x + 1, 61, (50, 50, 60)); c.set(x, 52, (130, 130, 144)); c.rect(x - 1, 50, x + 2, 50, (120, 120, 132))
    else:                                                               # slits: broad merlons with cross loopholes
        for x in range(16, 176, 40):
            _merlon(c, x, 40, x + 23, 61, base, mortar, rp, x)
            c.rect(x + 11, 45, x + 12, 57, (20, 16, 26)); c.rect(x + 9, 49, x + 14, 50, (20, 16, 26)); c.rect(x + 13, 45, x + 13, 57, rp[3])
    c.rect(0, 62, 191, 63, rp[4]); c.rect(0, 64, 191, 64, rp[1])


def m_rail(c, t, wood=(120, 80, 50), kind='ship'):
    if kind == 'ship':
        wr = ramp(wood)
        for yy in range(60, 64):
            c.rect(0, yy, 191, yy, wr[(4, 3, 2, 1)[yy - 60]])
        for x in range(4, BW, 12):
            for yy in range(64, 73):
                hw = 1.5 + math.sin((yy - 64) / 8 * math.pi) * 1.2          # turned balusters
                _cyl(c, x - hw + 1.5, yy, x + hw + 1.5, yy, wood)
        c.rect(0, 72, 191, 75, wr[1]); c.rect(0, 72, 191, 72, wr[3]); c.rect(0, 75, 191, 75, wr[0])
        for x in range(0, BW, 24):
            c.set(x + 3, 61, (200, 196, 186))
    elif kind == 'roof':
        _slab(c, 0, 66, 191, 75, (120, 112, 120)); c.rect(0, 66, 191, 67, (170, 162, 168))
        for x in range(0, BW, 16):
            c.rect(x, 68, x, 74, (96, 90, 98))
        for x in range(0, BW, 7):
            if n2(x, 1, 3) < .4:
                c.set(x + 3, 70 + int(n2(x, 2, 3) * 4), (100, 94, 104))
    elif kind == 'fence':
        for x in range(0, BW, 8):
            _cyl(c, x, 63, x + 4, 75, (140, 104, 70)); c.poly([(x, 63), (x + 5, 63), (x + 2.5, 60)], (170, 130, 90))
        for yy in (66, 72):
            _slab(c, 0, yy, 191, yy + 1, (120, 88, 60))
    elif kind == 'iron':
        for x in range(0, BW, 6):
            c.rect(x, 56, x + 1, 75, (40, 40, 50)); c.set(x, 56, (90, 90, 104))
            c.poly([(x - 1, 56), (x + 2, 56), (x + .5, 52)], (60, 60, 74)); c.set(x, 53, (120, 120, 136))
        for yy in (60, 61):
            c.rect(0, yy, 191, yy, (40, 40, 50) if yy == 61 else (80, 80, 94))
        for x in range(3, BW, 12):                                          # scrollwork between rails
            ring(c, x, 66, 2, (40, 40, 50), math.pi, math.pi * 2.2)
        c.rect(0, 72, 191, 75, (60, 60, 70)); c.rect(0, 72, 191, 72, (100, 100, 114))
    elif kind == 'chain':                                                 # chain-link (modern lot / cyber)
        for y in range(48, 76):
            for x in range(BW):
                if (x + y) % 8 == 0 or (x - y) % 8 == 0:
                    c.set(x, y, (110, 116, 126) if (x + y) % 16 else (140, 146, 156))
        c.rect(0, 46, 191, 47, (150, 156, 166)); c.rect(0, 47, 191, 47, (100, 106, 116))
        for x in range(0, BW, 38):
            _cyl(c, x, 44, x + 2, 75, (110, 116, 126)); c.rect(x - 1, 43, x + 3, 44, (160, 166, 176))
        for x in range(0, BW, 4):                                           # barbed wire coil
            c.set(x, 42 + (x // 4) % 2, (90, 96, 106))
    elif kind == 'bridge':                                                # east-style red bridge rail
        for x in range(BW):
            y = 62 - math.sin(x / 191 * math.pi) * 8
            c.rect(x, y, x, y + 1, (190, 54, 46)); c.set(x, y, (230, 100, 80)); c.rect(x, y + 2, x, y + 2, (120, 30, 30))
            c.rect(x, y + 9, x, y + 9, (150, 40, 36))
            if x % 16 in (6, 7):
                c.rect(x, y + 3, x, y + 8, (150, 40, 36))
        for x in range(8, BW, 32):
            y = 62 - math.sin(x / 191 * math.pi) * 8
            _cyl(c, x, y - 6, x + 3, 75, (170, 44, 40)); c.rect(x - 1, y - 8, x + 4, y - 7, GOLD); c.set(x, y - 8, (255, 230, 150))
    else:                                                               # hedge
        for x in range(BW):
            h = 56 + int(vn2(x, 0, 8, 5) * 6)
            for y in range(h, 76):
                v = vn2(x, y, 3, 2)
                col = (86, 146, 86) if y == h else (44, 96, 56) if v > .45 else (34, 76, 46)
                if y > h and (x * 3 + y * 7) % 11 == 0:
                    col = (64, 124, 70)
                c.set(x, y, col)
        for i in range(28):
            fx_, fy = (i * 37) % 192, 60 + (i * 5) % 12
            fc = ((240, 120, 150), (250, 240, 120))[i % 2]
            c.set(fx_, fy, fc); c.set(fx_ + 1, fy, fc); c.set(fx_, fy + 1, dk(fc, .3))


def m_house(c, t, x0, x1, ybase, wall, roof, h, lit=(), east=False):
    rr = ramp(roof); wr = ramp(wall)
    top = ybase - h
    for y in range(top, ybase + 1):                                       # plaster with a faint mottle
        for x in range(x0, x1 + 1):
            c.set(x, y, wr[3] if vn2(x, y, 4, 7) > .3 else dmix(x, y, wr[3], wr[2], .5))
    c.rect(x0, top, x0 + 1, ybase, (92, 62, 40)); c.rect(x1 - 1, top, x1, ybase, (70, 46, 30))
    for xx in range(x0 + 12, x1 - 4, 12):                                  # timber frame
        c.rect(xx, top, xx + 1, ybase, (92, 62, 40))
    c.rect(x0, top, x1, top + 1, (92, 62, 40)); c.rect(x0, ybase - 1, x1, ybase, (70, 50, 40))
    if h > 16:
        c.rect(x0, top + h // 2, x1, top + h // 2, (92, 62, 40))
    mid = (x0 + x1) / 2; rh = (x1 - x0) * (.45 if not east else .28)
    if east:
        for k in range(int(rh) + 1):
            f = k / max(1, rh)
            c.rect(x0 - 6 + (x1 - x0) * .25 * (1 - f) - 4 * f * f + 4, top - k, x1 + 6 - (x1 - x0) * .25 * (1 - f) + 4 * f * f - 4, top - k, rr[2] if k % 3 else rr[1])
        c.rect(x0 - 6, top - 1, x0 - 5, top - 2, rr[3]); c.rect(x1 + 5, top - 1, x1 + 6, top - 2, rr[3])
        c.rect(mid - (x1 - x0) * .2, top - rh - 1, mid + (x1 - x0) * .2, top - rh, rr[0])
        tint_rect(c, x0, top + 2, x1, top + 3, (10, 8, 24), .35)
    else:
        c.poly([(x0 - 4, top + 2), (mid, top - rh), (x1 + 4, top + 2)], rr[2])
        for k in range(2, int(rh) + 2, 3):                                    # tile courses
            y = top + 2 - k
            hw = (x1 - x0 + 8) / 2 * (1 - k / (rh + 2))
            c.rect(mid - hw + 1, y, mid + hw - 1, y, rr[1])
            for xx in range(int(mid - hw + 2), int(mid + hw - 1), 4):
                c.set(xx + (k // 3) % 2 * 2, y + 1, rr[1])
        c.line(x0 - 4, top + 2, mid, top - rh, rr[4]); c.line(x0 - 3, top + 2, mid, top - rh + 1, rr[3])
        c.line(mid, top - rh, x1 + 4, top + 2, rr[0])
        tint_rect(c, x0, top + 2, x1, top + 4, (10, 8, 24), .3)
    dx = int(mid)
    _planks(c, dx - 4, ybase - 12, dx + 4, ybase, (90, 60, 38), 3, True, 2)
    c.rect(dx - 5, ybase - 13, dx + 5, ybase - 13, (60, 40, 28)); c.set(dx + 2, ybase - 6, (220, 190, 90))
    for i, wx in enumerate((x0 + 5, x1 - 12)):
        on = i in lit and not (i == 1 and t == 2)
        wy = top + 7
        c.rect(wx - 1, wy - 1, wx + 7, wy + 7, (70, 46, 30))
        c.rect(wx, wy, wx + 6, wy + 6, (255, 200, 110) if on else (60, 70, 96))
        if on:
            c.rect(wx, wy, wx + 6, wy + 1, (255, 236, 170))
        else:
            c.line(wx + 1, wy + 5, wx + 4, wy + 1, (100, 116, 150))
        c.rect(wx + 3, wy, wx + 3, wy + 6, (92, 62, 40)); c.rect(wx, wy + 3, wx + 6, wy + 3, (92, 62, 40))
        c.rect(wx - 2, wy + 8, wx + 8, wy + 8, wr[1])
        if on:
            glow(c, wx + 3, wy + 3, 8, '#ffc070', .3)
    return mid, top - rh


def m_village(c, t, kind='a'):
    cfg = dict(a=(('#c8bca8', '#8a5a4a'), ('#e8dcc4', '#9a4a3a'), ('#e4d6c0', '#5a6a8a'), False),
               b=(('#b8b0a0', '#6a6a7a'), ('#d8c8a8', '#6a7a4a'), ('#e8d8c0', '#a8603a'), False),
               east=(('#d8d0c0', '#3a5a5e'), ('#e4dccc', '#3a5a5e'), ('#dcd4c4', '#6a3a3a'), True),
               adobe=(('#d8b890', '#b08a60'), ('#e0c098', '#a87a50'), ('#d4b088', '#b89068'), False),
               snow=(('#b8a898', '#eef2f8'), ('#c8b8a4', '#f4f6fa'), ('#b4a494', '#e4eaf2'), False))[kind]
    for x0, x1 in ((68, 89), (104, 121)):
        m_house(c, t, x0, x1, 67, cfg[0][0], cfg[0][1], 12, east=cfg[3])
    m1, top1 = m_house(c, t, 6, 49, 75, cfg[1][0], cfg[1][1], 24, (0, 1), cfg[3])
    m2, top2 = m_house(c, t, 136, 185, 75, cfg[2][0], cfg[2][1], 26, (1,), cfg[3])
    if not cfg[3]:
        for cx, cy in ((38, int(top1 + 12)), (172, int(top2 + 14))):
            bricks(c, cx, cy - 8, cx + 5, cy + 4, '#8a6a5a', '#4a3430', bw=4, bh=3, seed=cx)
            _slab(c, cx - 2, cy - 10, cx + 7, cy - 9, (80, 60, 52))
            smoke(c, cx + 2.5, cy - 14, t, 5, (230, 226, 226), .55, 2.4, 6)
    for x in range(52, 132, 8):
        _cyl(c, x, 64, x + 2, 73, (140, 104, 70)); c.poly([(x, 64), (x + 3, 64), (x + 1.5, 61)], (170, 130, 90))
    _slab(c, 52, 66, 131, 67, (120, 88, 60)); _slab(c, 52, 70, 131, 71, (110, 80, 56))


def m_bay(c, t, x0, x1, top, col, style=0, awn=(200, 60, 60), glass=(230, 200, 140), seed=0):
    rp = ramp(col)
    if style == 0:
        bricks(c, x0, top, x1, 75, col, rp[1], bw=10, bh=4, seed=seed)
    elif style in (1, 4):
        c.rect(x0, top, x1, 75, rp[2])
        for y in range(top + 3, 75, 6):                                    # siding / panel seams
            c.rect(x0, y, x1, y, mix(rp[2], rp[1], .6))
    elif style == 2:                                                      # timber-framed gable
        c.rect(x0, top, x1, 75, rp[3])
        for x in range(x0, x1 + 1, 12):
            c.rect(x, top, x + 1, 75, (84, 56, 38))
        c.rect(x0, top + 16, x1, top + 17, (84, 56, 38))
        c.poly([(x0 - 1, top + 2), ((x0 + x1) / 2, top - 12), (x1 + 2, top + 2)], (120, 64, 52))
        for k in range(2, 13, 3):
            hw = (x1 - x0 + 3) / 2 * (1 - k / 14)
            c.rect((x0 + x1) / 2 - hw, top + 2 - k, (x0 + x1) / 2 + hw, top + 2 - k, (96, 50, 42))
        c.line(x0 - 1, top + 2, (x0 + x1) / 2, top - 12, (170, 100, 80))
    elif style == 3:                                                      # stone with pilasters
        bricks(c, x0, top, x1, 75, col, rp[1], bw=16, bh=8, seed=seed + 40)
        for x in (x0 + 2, x1 - 4):
            _cyl(c, x, top + 4, x + 3, 75, col)
        for y in range(top + 10, 48, 10):
            c.rect(x0, y, x1, y, rp[1]); c.rect(x0, y - 1, x1, y - 1, rp[3])
    else:                                                                 # 5: east shop - tiled eave, lattice upper floor
        c.rect(x0, top + 6, x1, 75, rp[3])
        for k in range(8):
            c.rect(x0 - 2 + k, top + k, x1 + 2 - k, top + k, (40, 70, 76) if k % 2 else (52, 86, 92))
        for x in range(x0 - 1, x1 + 2, 3):
            c.set(x, top + 7, (30, 52, 58))
        for x in range(x0 + 4, x1 - 2, 6):
            c.rect(x, top + 12, x, 40, (110, 40, 36))
        for y in range(top + 14, 40, 6):
            c.rect(x0 + 4, y, x1 - 4, y, (110, 40, 36))
        c.rect(x0, 42, x1, 45, (110, 40, 36)); c.rect(x0, 42, x1, 42, (160, 70, 60))
    if style != 5:
        c.rect(x0, top, x1, top + 2, rp[3]); c.rect(x0, top, x1, top, rp[4])
    if style == 4:                                                        # cyber: dark tower base with neon trims
        nc = awn or (0, 220, 255)
        window_grid(c, x0 + 4, top + 8, x1 - 2, 46, hi(nc, .3), rp[0], 10 + seed, .3, w=2, h=3, gx=6, gy=8, t=t)
        c.rect(x0 + 2, 50, x1 - 2, 75, (16, 14, 28)); c.rect(x0 + 6, 56, x1 - 6, 73, mix(glass, (16, 14, 28), .35))
        for y in range(57, 73, 3):
            tint_rect(c, x0 + 6, y, x1 - 6, y, (16, 14, 28), .3)
        c.rect(x0 + 2, 50, x1 - 2, 51, nc if (t + seed) % 4 else dk(nc, .5)); c.rect(x0 + 4, 52, x0 + 4, 73, nc)
        glow(c, (x0 + x1) / 2, 60, (x1 - x0) * .5, nc, .2, 16)
    else:
        if style != 5:
            c.rect(x0, top + 4, x1, top + 4, rp[0])
            window_grid(c, x0 + 4, top + 8, x1 - 2, 46, '#ffd890', rp[0], 10 + seed, .45, w=4, h=5, gx=8, gy=8, t=t)
        c.rect(x0 + 2, 50, x1 - 2, 75, (40, 36, 46))
        c.rect(x0 + 6, 55, x1 - 6, 73, glass)
        c.rect(x0 + 6, 55, x1 - 6, 56, hi(glass, .4)); c.line(x0 + 8, 72, x0 + 16, 58, hi(glass, .5))
        c.rect(x0 + 6, 70, x1 - 6, 73, dk(glass, .35))
        if awn:
            for y in range(50, 55):
                for xx in range(x0, x1 + 1):
                    on = (xx // 4) % 2
                    col = awn if on else (236, 230, 220)
                    if y >= 53:
                        col = (K3 if awn == K1 else dk(awn, .3)) if on else (190, 184, 176)
                    c.set(xx, y, col)
            for xx in range(x0, x1 + 1):
                if xx % 4 in (1, 2):
                    c.set(xx, 55, (K3 if awn == K1 else dk(awn, .3)) if (xx // 4) % 2 else (190, 184, 176))
        else:
            _slab(c, x0 + 4, 48, x1 - 4, 50, rp[4]); c.rect(x0 + 10, 48, x1 - 10, 48, (60, 50, 60))
        c.rect(x0 + 12, 56, x0 + 15, 73, (40, 36, 46)); c.set(x0 + 14, 64, (220, 190, 90))
    c.rect(x0, top, x0, 75, rp[0])


BAYS = ((0, 45, 8), (46, 93, 20), (94, 141, 14), (142, 191, 4))
_bst = dict(brick=('#8a5a4a', 0, (200, 60, 60), (230, 200, 140), 'modern fantasy'), slate=('#6a6a7a', 1, (60, 120, 90), (170, 210, 220), 'modern'),
            tan=('#9a7a5a', 0, (220, 160, 60), (230, 200, 140), 'modern fantasy desert'), blue=('#5a6a80', 1, (60, 90, 160), (230, 200, 140), 'modern'),
            timber=('#d8c8a8', 2, (150, 50, 50), (230, 200, 140), 'fantasy rustic'), stone=('#a09a90', 3, None, (230, 200, 140), 'fantasy modern noble'),
            plum=('#7a5070', 1, None, (255, 190, 150), 'modern horror'), timber2=('#c8b89a', 2, (60, 110, 80), (240, 210, 150), 'fantasy rustic'),
            east=('#d8ccb4', 5, None, (240, 200, 130), 'wuxia'), east2=('#c8b8a0', 5, (170, 40, 40), (250, 220, 150), 'wuxia'),
            neon=('#2a2648', 4, (0, 220, 255), (80, 200, 230), 'cyber'), neon2=('#34203c', 4, (255, 47, 160), (255, 150, 200), 'cyber'),
            neon3=('#20303a', 4, (255, 200, 60), (255, 220, 140), 'cyber'), faction=('#4a4650', 3, K1, (240, 210, 150), 'faction modern fantasy cyber wuxia'))
BAY = {i: [P(f'bay{i}.{k}', 'arch', f'bay{i}', v[4], m_bay, x0, x1, top, v[0], v[1], v[2], v[3], seed=i) for k, v in _bst.items()]
       for i, (x0, x1, top) in enumerate(BAYS)}


def m_secthall(c, t, roof=((40, 70, 76), (52, 86, 92), (30, 52, 58)), col=(170, 40, 36), trim=(200, 170, 60), tiers=1):
    _slab(c, 40, 56, 153, 65, (170, 164, 156))                             # terrace
    for x in range(40, 154, 10):
        c.rect(x, 57, x, 64, (140, 134, 126))
    _slab(c, 36, 64, 157, 75, (150, 144, 136)); c.rect(36, 64, 157, 64, (196, 190, 182))
    for i in range(5):                                                    # front steps
        c.rect(80 - i * 2, 66 + i * 2, 113 + i * 2, 67 + i * 2, (176, 170, 160) if i % 2 else (160, 154, 146))
    c.rect(48, 34, 145, 56, (40, 30, 30))
    for x in range(52, 144, 8):                                           # lattice panels between columns
        for y in range(38, 54, 3):
            c.rect(x + 2, y, x + 5, y, (70, 50, 44))
    for x in range(52, 145, 16):
        _cyl(c, x, 34, x + 3, 56, col); c.rect(x - 1, 54, x + 4, 56, (120, 114, 106))
    _planks(c, 88, 38, 105, 56, (90, 60, 44), 3, True, 9); c.rect(96, 38, 97, 56, (40, 30, 26))
    c.set(94, 47, GOLD); c.set(99, 47, GOLD)
    _slab(c, 86, 26, 107, 33, (40, 30, 30)); c.rect(88, 28, 105, 31, trim)                    # name plaque
    for k in range(4):
        c.rect(90 + k * 4, 29, 91 + k * 4, 30, (40, 30, 30))
    y0 = 16
    if tiers == 2:
        c.rect(68, 6, 125, 15, (40, 30, 30))
        for x in range(72, 124, 12):
            c.rect(x, 8, x + 1, 15, col)
        for y in range(0, 8):
            k = y / 7
            c.rect(72 - k * 12, y, 120 + k * 12, y, roof[0] if y % 2 else roof[1])
        c.rect(70, 0, 122, 0, roof[2])
    for y in range(y0, 34):                                               # sweeping main roof
        k = (y - y0) / 17
        x0, x1 = 48 - k * k * 16 - k * 4, 145 + k * k * 16 + k * 4
        c.rect(x0, y, x1, y, roof[0] if y % 2 else roof[1])
        for xx in range(int(x0) + 2, int(x1), 5):
            c.set(xx, y, roof[2]) if y % 2 == 0 else None
    c.rect(52, y0 - 2, 141, y0 - 1, roof[2]); c.rect(52, y0 - 2, 141, y0 - 2, hi(roof[1], .3) if roof[1] not in (K1, K2, K3) else K2)
    for s, ex in ((-1, 30), (1, 163)):                                     # upturned eave tips
        c.line(ex, 30, ex + s * 4, 26, roof[1]); c.line(ex + s, 31, ex + s * 5, 27, roof[0]); c.rect(ex + s * 5, 25, ex + s * 6, 26, trim)
    for xx in (60, 133):
        c.rect(xx, y0 - 4, xx + 1, y0 - 2, trim)
    for i, lx in enumerate((44, 148)):
        s = SW[(t + i) % 4]
        c.line(lx, 34, lx + s, 38, (40, 30, 26)); glow(c, lx + s, 42, 9, '#ff6040', .4)
        _orb(c, lx + s, 43, 3, 4, (220, 50, 40), lo=1.2); c.rect(lx - 2 + s, 38, lx + 2 + s, 38, GOLD); c.rect(lx - 2 + s, 47, lx + 2 + s, 47, GOLD)
        c.set(lx + s, 43, (255, 170, 110))


def m_citywall(c, t, base='#8a8290', gate=True):
    rp = ramp(base)
    bricks(c, 0, 36, 191, 75, base, rp[0], bw=16, bh=6, seed=6)
    for x in range(0, BW, 16):
        bricks(c, x, 30, x + 9, 35, base, rp[0], bw=10, bh=6, seed=x); c.rect(x, 30, x + 9, 30, rp[4]); c.rect(x + 9, 31, x + 9, 35, rp[1])
    c.rect(0, 36, 191, 37, rp[4]); c.rect(0, 38, 191, 38, rp[1])
    for x0 in (52, 124):                                                  # gate towers
        bricks(c, x0, 16, x0 + 17, 75, base, rp[0], bw=10, bh=6, seed=x0); c.rect(x0, 16, x0 + 17, 16, rp[4])
        c.rect(x0, 17, x0, 75, rp[3]); tint_rect(c, x0 + 14, 17, x0 + 17, 75, (10, 8, 24), .3)
        for x in (x0, x0 + 6, x0 + 12):
            c.rect(x, 10, x + 5, 15, rp[2]); c.rect(x, 10, x + 5, 10, rp[4]); c.rect(x + 5, 11, x + 5, 15, rp[1])
        c.rect(x0 + 8, 28, x0 + 9, 36, (20, 16, 26)); c.rect(x0 + 6, 31, x0 + 11, 32, (20, 16, 26))
    if gate:
        c.rect(80, 44, 112, 75, rp[3]); c.ellipse(96, 44, 17, 12, rp[3])
        c.rect(82, 46, 110, 75, (30, 24, 30)); c.ellipse(96, 46, 14.5, 10.5, (30, 24, 30))
        for k, (x, y) in enumerate(((96, 34), (85, 38), (107, 38))):
            c.rect(x - 1, y - 1, x + 1, y + 1, rp[4])
        for x in range(83, 111, 5):                                       # portcullis
            c.rect(x, 36, x + 1, 62, (96, 96, 108)); c.set(x, 36, (150, 150, 164)); c.poly([(x - 1, 62), (x + 2, 62), (x + .5, 65)], (120, 120, 132))
        for y in (44, 52, 60):
            c.rect(82, y, 110, y + 1, (80, 80, 92))
        _slab(c, 88, 18, 103, 31, K1); c.rect(88, 18, 88, 31, K1); c.rect(103, 19, 103, 31, K3); c.rect(88, 31, 103, 31, K3)
        c.rect(94, 20, 97, 29, K2); c.rect(91, 23, 100, 24, K2)
    for tx in (40, 152):
        torch(c, tx, 48, t, tx, 16)


def m_ruins(c, t, col=(150, 150, 144), moss=(76, 130, 70)):
    r = ramp(col)
    for x0, h in ((12, 40), (44, 24), (80, 48), (116, 18), (144, 36), (176, 28)):
        _cyl(c, x0, 75 - h, x0 + 7, 75, col)
        for xx in range(x0 + 2, x0 + 7, 3):
            c.rect(xx, 75 - h + 4, xx, 74, r[1])
        for yy in range(75 - h + 6, 75, 9):
            c.rect(x0, yy, x0 + 7, yy, r[1])
        c.poly([(x0 - 1, 75 - h), (x0 + 3, 75 - h - 3), (x0 + 5, 75 - h - 1), (x0 + 8, 75 - h - 2), (x0 + 8, 75 - h)], r[3])
        if h > 30:
            _slab(c, x0 - 2, 75 - h - 5, x0 + 9, 75 - h - 2, dk(col, .1))
        mm = ramp(moss)
        for k in range(10):
            mx, my = x0 + int(n2(k, h, 2) * 8), 75 - h + 6 + int(n2(h, k, 2) * h * .7)
            c.rect(mx, my, mx + 1, my + 1 + k % 3, mm[2 + k % 2])
    _slab(c, 80, 26, 151, 31, col)
    for xx in range(84, 150, 8):
        c.set(xx, 28, r[1])
    c.line(120, 26, 118, 31, r[0])
    for x, y in ((28, 73), (60, 71), (100, 73), (132, 73), (164, 71)):
        _orb(c, x, y, 6, 3, col, cond=lambda a, b: b <= 75)


def m_camp(c, t, col=(170, 150, 112)):
    rr = ramp(col)
    for x0, w, h in ((12, 44, 32), (68, 32, 22), (120, 56, 38)):
        mx = x0 + w / 2
        c.poly([(x0, 75), (x0 + w, 75), (mx, 75 - h)], rr[2]); c.poly([(mx, 75), (x0 + w, 75), (mx, 75 - h)], rr[1])
        c.poly([(x0 + w * .38, 75), (x0 + w * .62, 75), (mx, 75 - h * .55)], (40, 34, 40))
        c.line(x0, 75, mx, 75 - h, rr[4]); c.line(mx, 75 - h, x0 + w, 75, rr[0])
        for k in range(1, 4):
            f = k / 4
            c.line(mx - w / 2 * f, 75 - h + h * f, mx - w / 2 * f + 3, 75 - h + h * f + 1, rr[1])
        c.line(x0 - 4, 75, x0 + 4, 75 - h * .3, (200, 190, 160)); c.line(x0 + w + 4, 75, x0 + w - 4, 75 - h * .3, (200, 190, 160))
        _pole(c, mx, 75 - h - 7, 75 - h, (96, 66, 44))
        s = SW[(t + x0) % 4]
        c.poly([(mx + 2, 75 - h - 7), (mx + 10 + s, 75 - h - 5), (mx + 2, 75 - h - 3)], K1); c.line(mx + 2, 75 - h - 3, mx + 9 + s, 75 - h - 5, K3)
    glow(c, 104, 64, 20, '#ff9a40', .45)
    for dx in (-5, 5, -3, 3):
        _orb(c, 104 + dx, 74, 2, 1.4, (110, 106, 110))
    for i, dx in enumerate((-2, 2)):
        flame(c, 104 + dx, 71, t, i)
    smoke(c, 104, 58, t, 4, (200, 200, 206), .35, 2.4, 6)


def m_graves(c, t):
    for x in range(0, BW, 6):
        c.rect(x, 52, x + 1, 75, (30, 30, 40)); c.poly([(x - 1, 52), (x + 2, 52), (x + .5, 48)], (60, 60, 74))
    c.rect(0, 56, 191, 57, (30, 30, 40)); c.rect(0, 70, 191, 71, (30, 30, 40))
    for i, (x, h) in enumerate(((20, 14), (48, 18), (76, 12), (112, 16), (140, 20), (168, 14))):
        _cyl(c, x, 75 - h, x + 11, 75, (110, 114, 126)); _orb(c, x + 5.5, 75 - h, 6, 5, (110, 114, 126), cond=lambda a, b, y_=75 - h: b <= y_)
        c.rect(x + 4, 75 - h + 2, x + 7, 75 - h + 9, (70, 72, 84))
        if i % 2:
            c.rect(x + 2, 75 - h + 4, x + 9, 75 - h + 5, (70, 72, 84))
        for k in range(4):
            c.set(x + 1 + k * 3, 74 - k % 2, (60, 90, 56))
        c.line(x + 8, 75 - h + 3, x + 9, 75 - h + 8, (80, 82, 94))


def m_torii(c, t, col=(190, 44, 40)):
    r = _tones(col)
    for x0, x1, top in ((36, 157, 16), (60, 133, 32)):
        _cyl(c, x0 + 6, top + 4, x0 + 11, 75, col); _cyl(c, x1 - 11, top + 4, x1 - 6, 75, col)
        for px_ in (x0 + 6, x1 - 11):
            _slab(c, px_ - 1, 71, px_ + 6, 75, (40, 36, 40))
        for x in range(x0 - 2, x1 + 3):                                    # kasagi: dark cap, upswept ends
            lift = max(0, abs(x - (x0 + x1) / 2) - (x1 - x0) * .38) * .35
            c.rect(x, top - lift, x, top + 2 - lift, dk(col, .5)); c.set(x, top - lift, dk(col, .3))
        c.rect(x0 + 2, top + 4, x1 - 2, top + 7, col); c.rect(x0 + 2, top + 4, x1 - 2, top + 4, r[4])
        c.rect(x0 + 4, top + 14, x1 - 4, top + 17, col); c.rect(x0 + 4, top + 14, x1 - 4, top + 14, r[4]); c.rect(x0 + 4, top + 17, x1 - 4, top + 17, r[1])
    _slab(c, 89, 19, 102, 31, K1); c.rect(102, 20, 102, 31, K3); c.rect(89, 31, 102, 31, K3); c.rect(94, 21, 97, 29, K2); c.rect(92, 24, 99, 25, K2)
    for i in range(6):
        _slab(c, 68 + i * 10, 70 + (i % 2) * 2, 76 + i * 10, 75, (150, 144, 136))


def m_market(c, t):
    for i, (x0, a) in enumerate(((4, (200, 60, 60)), (52, (60, 130, 90)), (104, (60, 90, 170)), (152, (220, 160, 60)))):
        for px_ in (x0 + 2, x0 + 34):
            _pole(c, px_, 36, 75, (96, 66, 44))
        sa = dk(a, .3)
        for xx in range(x0, x0 + 38):
            on = (xx // 4) % 2
            for yy in range(28, 37):
                c.set(xx, yy, (a if on else (236, 230, 220)) if yy < 34 else (sa if on else (190, 184, 176)))
            if xx % 4 in (1, 2):
                c.set(xx, 37, sa if on else (190, 184, 176))
        c.rect(x0, 27, x0 + 37, 27, dk(a, .45))
        _planks(c, x0, 58, x0 + 37, 62, (130, 90, 56), 99); _planks(c, x0 + 2, 63, x0 + 35, 75, (84, 56, 38), 6, True, i)
        for k, gx in enumerate(range(x0 + 4, x0 + 34, 6)):
            fc = ((220, 80, 60), (240, 190, 70), (110, 170, 80), (230, 140, 60), (150, 90, 170))[(k + i) % 5]
            for dx, dy in ((0, 0), (3, 0), (1.5, -2.4)):
                _orb(c, gx + dx, 56 + dy, 1.8, 1.8, fc)
        c.rect(x0 + 17, 38, x0 + 17, 44, (60, 44, 34))
        lit = (t + i) % 4
        glow(c, x0 + 17.5, 48, 7, '#ffc070', .35 if lit else .2)
        _slab(c, x0 + 15, 45, x0 + 20, 50, (255, 200, 110) if lit else (200, 150, 80)); c.rect(x0 + 15, 45, x0 + 20, 45, (60, 44, 34))


def m_train(c, t, body=(50, 90, 70), trim=(200, 170, 80)):
    br = ramp(body)
    for y in range(44, 69):                                               # rounded carriage: lit roof, shaded belly
        f = (y - 44) / 24
        c.rect(8, y, 191, y, br[3] if f < .08 else br[2] if f < .75 else br[1])
    c.rect(8, 42, 191, 43, (40, 44, 50)); c.rect(8, 42, 191, 42, (90, 94, 104))
    c.rect(8, 62, 191, 63, trim); c.rect(8, 63, 191, 63, dk(trim, .3) if trim not in (K1, K2) else trim)
    for x in range(16, 191, 20):
        lit = (x + t * 20) % 80 != 36
        c.rect(x, 49, x + 13, 58, (255, 220, 150) if lit else (60, 80, 90)); c.rect(x, 49, x + 13, 50, br[0])
        if lit:
            c.rect(x + 1, 51, x + 4, 57, (255, 240, 200)); c.set(x + 9, 54, (150, 110, 80)); c.rect(x + 8, 55, x + 10, 58, (120, 86, 64))
        else:
            c.line(x + 2, 57, x + 6, 51, (90, 110, 120))
        c.rect(x - 2, 47, x - 2, 66, br[1])
    for x in range(10, 191, 80):                                          # doors
        c.rect(x, 47, x + 1, 67, br[0])
    c.rect(0, 44, 7, 68, (40, 40, 46)); c.rect(2, 46, 5, 66, (60, 60, 70))
    c.rect(8, 69, 191, 75, (30, 30, 34))
    for x in range(14, 191, 24):
        ring(c, x, 72, 3, (70, 70, 78)); c.set(x, 72, (110, 110, 120))
    smoke(c, 4, 40, t, 7, (240, 240, 244), .55, 4.4, 5)


def m_warehouses(c, t):
    for x0, w, h, col in ((0, 60, 32, '#7a5a4a'), (62, 68, 40, '#6a6a72'), (132, 60, 28, '#8a7458')):
        rp = ramp(col)
        c.rect(x0, 75 - h, x0 + w - 1, 75, rp[2])
        for x in range(x0 + 3, x0 + w - 1, 4):                               # corrugated cladding
            c.rect(x, 75 - h, x, 75, rp[1]); c.rect(x + 1, 75 - h, x + 1, 75, rp[3])
        c.poly([(x0 - 2, 75 - h), (x0 + w / 2, 75 - h - 12), (x0 + w + 1, 75 - h)], rp[1])
        c.poly([(x0 + w / 2, 75 - h - 12), (x0 + w + 1, 75 - h), (x0 + w / 2, 75 - h)], rp[0])
        c.line(x0 - 2, 75 - h, x0 + w / 2, 75 - h - 12, rp[4])
        d0, d1 = x0 + w / 2 - 11, x0 + w / 2 + 11
        _slab(c, d0 - 1, 52, d1 + 1, 75, rp[0])
        for x in range(int(d0), int(d1) + 1, 4):
            c.rect(x, 54, x, 75, dk(rp[0], .25))
        c.rect(d0, 53, d1, 53, rp[3])
        wx = x0 + 6
        lit = (x0 + t) % 3
        c.rect(wx, 75 - h + 6, wx + 7, 75 - h + 12, (255, 210, 130) if lit else (60, 60, 80)); c.rect(wx + 3, 75 - h + 6, wx + 4, 75 - h + 12, rp[0])
        c.rect(x0 + w - 14, 75 - h + 4, x0 + w - 6, 75 - h + 6, (230, 220, 190))
    c.rect(0, 73, 191, 75, (60, 50, 46)); c.rect(0, 73, 191, 73, (90, 80, 74))


def m_templestairs(c, t, col=(170, 164, 156)):
    for i in range(16):
        w = 80 - i * 3.4; y = 75 - i * 2
        c.rect(96 - w, y - 1, 96 + w, y, dk(col, .1)); c.rect(96 - w, y - 1, 96 + w, y - 1, hi(col, .3))
        c.set(96 - w, y, dk(col, .3)); c.set(96 + w, y, dk(col, .3))
    c.rect(68, 16, 124, 43, (60, 46, 44))
    for x in (68, 82, 106, 120):
        _cyl(c, x, 16, x + 3, 43, (200, 190, 176))
        _slab(c, x - 1, 15, x + 4, 16, (210, 200, 186)); _slab(c, x - 1, 42, x + 4, 43, (180, 170, 156))
    c.poly([(60, 16), (96, 2), (132, 16)], (150, 140, 130)); c.poly([(66, 15), (96, 5), (126, 15)], (126, 116, 108))
    c.line(60, 16, 96, 2, (210, 200, 186)); _slab(c, 60, 16, 132, 18, (176, 166, 152))
    _orb(c, 96, 11, 3, 2.4, (200, 190, 176))
    c.rect(90, 24, 102, 43, (30, 22, 26)); c.ellipse(96, 24, 6, 4, (30, 22, 26), cond=lambda a, b: b <= 24)
    glow(c, 96, 33, 12, '#ffd070', (.3, .4, .35, .45)[t])
    c.rect(95, 34, 97, 37, (255, 220, 140))


def m_pagoda(c, t, col=(170, 40, 36), roof=((40, 70, 76), (52, 86, 92))):
    for x in (60, 132):
        pine(c, x, 75, 24, .2)
    for i, (w, y) in enumerate(((32, 60), (26, 44), (20, 28), (14, 12))):
        c.rect(96 - w + 6, y, 96 + w - 6, y + 14, (226, 216, 196) if i % 2 else (210, 200, 180))
        tint_rect(c, 96 + w - 12, y, 96 + w - 6, y + 14, (10, 8, 24), .2)
        for x in range(int(96 - w + 8), int(96 + w - 6), 8):
            _cyl(c, x, y + 3, x + 1, y + 14, col)
        c.rect(96 - w + 6, y + 4, 96 + w - 6, y + 5, (90, 30, 30))
        for k in range(5):                                                  # flared eave
            yy = y - 5 + k
            c.rect(96 - w - 4 + k * .5, yy, 96 + w + 4 - k * .5, yy, roof[k % 2])
        c.rect(96 - w - 5, y - 6, 96 - w - 4, y - 5, GOLD); c.rect(96 + w + 4, y - 6, 96 + w + 5, y - 5, GOLD)
        tint_rect(c, 96 - w + 6, y, 96 + w - 6, y + 1, (10, 8, 24), .35)
    for y in range(0, 7):
        c.rect(96, y, 97, y, GOLD)
    for y in (2, 4):
        c.rect(94, y, 99, y, GOLD)
    _slab(c, 90, 66, 103, 75, (60, 44, 40)); c.rect(96, 66, 97, 75, (40, 30, 26))


def m_towerbase(c, t, base='#8a8290', lit='#ffd070', rune=None):
    """The foot of a great tower: the wall climbs out of the top of the picture, a lit gate at its base."""
    rp = ramp(base)
    dark = dk(rp[0], .55)
    for k in range(5):                                                    # 18-row courses, each narrower: it tapers upward
        yb = 75 - 18 * k
        ya, x0, x1 = max(0, yb - 17), 48 + k * 2, 143 - k * 2
        bricks(c, x0, ya, x1, yb, base, rp[0], bw=14, bh=6, seed=11 + k)
        c.rect(x0, ya, x0 + 2, yb, rp[4]); tint_rect(c, x1 - 10, ya, x1, yb, (10, 8, 24), .22); tint_rect(c, x1 - 2, ya, x1, yb, (10, 8, 24), .3)
        if k:
            c.rect(x0 - 4, yb, x1 + 4, yb, rp[4]); c.rect(x0 - 4, yb + 1, x1 + 4, yb + 1, rp[3]); c.rect(x0 - 4, yb + 2, x1 + 4, yb + 2, rp[1])
    for bx, s in ((48, -1), (143, 1)):                                    # stepped buttresses
        for i in range(5):
            xa, xb = min(bx, bx + s * (10 - 2 * i)), max(bx, bx + s * (10 - 2 * i))
            c.rect(xa, 54 + 4 * i, xb, 75, rp[2 if s < 0 else 1]); c.rect(xa, 54 + 4 * i, xb, 54 + 4 * i, rp[4])
    c.rect(78, 40, 113, 75, rp[3]); c.ellipse(95.5, 40, 18, 14, rp[3])     # gate surround, then the opening
    for k in range(9):                                                    # voussoirs
        a = math.pi * (k + .5) / 9
        c.line(95.5 - math.cos(a) * 14, 40 - math.sin(a) * 11, 95.5 - math.cos(a) * 18, 40 - math.sin(a) * 14, rp[1])
    c.rect(82, 42, 109, 75, dark); c.ellipse(95.5, 42, 14, 12, dark)
    lc = C(lit)
    c.rect(86, 48, 105, 75, mix(dark, lc, .3)); c.ellipse(95.5, 48, 10, 8, mix(dark, lc, .3))       # the lit way in
    k2 = (.55, .7, .6, .75)[t]
    c.rect(90, 54, 101, 75, mix(dark, lc, k2)); c.ellipse(95.5, 54, 6, 5, mix(dark, lc, k2))
    c.rect(93, 60, 98, 75, mix(dark, lc, min(1, k2 + .2)))
    _slab(c, 74, 72, 117, 75, rp[3]); _slab(c, 70, 74, 121, 75, rp[2])                               # steps
    _slab(c, 88, 18, 103, 25, K1); c.rect(103, 19, 103, 25, K3); c.rect(94, 20, 97, 23, K2); c.rect(88, 26, 103, 27, K3)   # the tower's plate
    for i, (x, y) in enumerate(((60, 48), (66, 12), (72, 30), (120, 28), (128, 50), (124, 6))):          # lit slits
        c.rect(x, y, x + 1, y + 7, dark); c.rect(x, y + 2 + ((i + t) % 2) * 2, x + 1, y + 3 + ((i + t) % 2) * 2, lc)
    if rune:
        for y in range(0, 16, 4):
            c.rect(94 + ((y // 4 + t) % 2) * 2, y, 95 + ((y // 4 + t) % 2) * 2, y + 1, lc)
        for x in (56, 134):
            for y in range(2, 52, 6):
                c.rect(x, y + (t + x) % 3 * 2, x + 1, y + (t + x) % 3 * 2, mix(rp[2], lc, .7))
    for tx in (66, 124):
        torch(c, tx, 52, t, tx, 14) if not rune else glow(c, tx, 54, 8, lit, .5)
        if rune:
            c.rect(tx - 1, 53, tx + 1, 55, lc)


def m_dunes(c, t):
    ridge(c, 60, 10, 21, '#e8c080', .025, top_col='#f8e0a8', bottom=75)
    for x in range(BW):                                                   # wind ripples on the far ridge
        for y in range(62, 76, 4):
            if c.get(x, y) == C('#e8c080') and (x + y * 3) % 9 < 4:
                c.set(x, y + (x // 9) % 2, (214, 176, 116))
    for x0, h in ((40, 18), (140, 14)):
        for y in range(75 - h, 76):
            hw = (y - 75 + h) * 1.8
            for x in range(int(x0 - hw), int(x0 + hw) + 1):
                c.set(x, y, (240, 214, 160) if x < x0 else (196, 160, 104) if (y + x // 3) % 4 else (180, 144, 92))
        c.line(x0 - h * 1.8, 75, x0, 75 - h, (250, 230, 180))


def m_treeline(c, t, col=(40, 70, 64), snow=(244, 248, 252)):
    for x, h in ((60, 14), (72, 14), (116, 14), (128, 14), (140, 14)):
        pine(c, x, 69, h, .55)
    for x, h in ((8, 44), (26, 32), (42, 20), (160, 36), (180, 48)):
        pine(c, x, 75, h)


def m_containers(c, t):
    r = random.Random(4)
    for x0 in range(0, BW, 38):
        for lvl in range(r.randint(1, 3)):
            col = r.choice(((170, 60, 50), (50, 100, 150), (200, 160, 50), (70, 120, 90), (110, 110, 120)))
            rp = ramp(col); y0 = 56 - lvl * 18
            c.rect(x0, y0, x0 + 35, y0 + 17, rp[2]); c.rect(x0, y0, x0 + 35, y0, rp[4]); c.rect(x0, y0 + 17, x0 + 35, y0 + 17, rp[0])
            for x in range(x0 + 2, x0 + 34, 3):
                c.rect(x, y0 + 2, x, y0 + 15, rp[1]); c.rect(x + 1, y0 + 2, x + 1, y0 + 15, rp[3]) if x % 2 else None
            c.rect(x0, y0, x0 + 1, y0 + 17, rp[1]); c.rect(x0 + 34, y0, x0 + 35, y0 + 17, rp[1])
            for k in range(3):
                c.rect(x0 + 6 + k * 2, y0 + 6, x0 + 6 + k * 2, y0 + 7, (236, 236, 230))
    c.rect(0, 74, 191, 75, (50, 50, 56))
    _cyl(c, 120, 0, 125, 40, (200, 160, 50))                              # gantry crane
    for y in range(4, 40, 6):
        c.line(120, y, 125, y + 6, (150, 116, 30))
    c.rect(80, 4, 160, 7, (200, 160, 50)); c.rect(80, 4, 160, 4, (240, 210, 110))
    for x in range(82, 160, 6):
        c.line(x, 7, x + 3, 4, (150, 116, 30))
    hy = 20 + PP[t] * 2
    c.rect(104, 7, 104, hy, (40, 40, 46)); c.rect(106, 7, 106, hy, (40, 40, 46)); _slab(c, 100, hy + 1, 110, hy + 4, (60, 60, 70))


def m_tanks(c, t):
    c.rect(0, 48, 191, 50, (150, 90, 60)); c.rect(0, 48, 191, 48, (190, 130, 90))
    for x0, w, h in ((4, 44, 36), (60, 32, 48), (104, 52, 32), (164, 28, 44)):
        _cyl(c, x0, 75 - h, x0 + w, 75, (110, 116, 126))
        _orb(c, x0 + w / 2, 75 - h, w / 2 + .5, 5, (140, 146, 156), cond=lambda a, b, y_=75 - h: b <= y_)
        for y in range(75 - h + 10, 75, 12):
            c.rect(x0, y, x0 + w, y, (80, 86, 96))
            for x in range(x0 + 2, x0 + w, 5):
                c.set(x, y + 1, (160, 166, 176))
        for k in range(0, h - 4, 3):                                          # ladder
            c.rect(x0 + w - 7, 75 - h + 4 + k, x0 + w - 4, 75 - h + 4 + k, (70, 76, 86))
        c.rect(x0 + w - 7, 75 - h + 4, x0 + w - 7, 75, (70, 76, 86)); c.rect(x0 + w - 4, 75 - h + 4, x0 + w - 4, 75, (70, 76, 86))
        _slab(c, x0 + 6, 75 - h + 16, x0 + 14, 75 - h + 20, (236, 190, 50)); c.rect(x0 + 8, 75 - h + 18, x0 + 12, 75 - h + 18, (40, 40, 40))
    smoke(c, 76, 16, t, 5, (200, 200, 210), .4, 4, 6)


def m_huts(c, t, kind='adobe'):
    if kind == 'adobe':
        for x0, w, h in ((4, 48, 28), (60, 36, 20), (108, 32, 32), (148, 44, 24)):
            for y in range(75 - h, 76):
                for x in range(x0, x0 + w + 1):
                    c.set(x, y, (214, 176, 130) if vn2(x, y, 5, 3) > .35 else (204, 166, 120))
            c.rect(x0, 75 - h, x0 + w, 75 - h + 1, (240, 210, 170)); c.rect(x0 + w - 1, 75 - h, x0 + w, 75, (170, 136, 96))
            tint_rect(c, x0 + w - 8, 75 - h + 2, x0 + w - 2, 75, (110, 70, 40), .12)
            c.rect(x0 + w / 2 - 4, 62, x0 + w / 2 + 4, 75, (70, 50, 40)); c.ellipse(x0 + w / 2, 62, 4, 3, (70, 50, 40), cond=lambda a, b: b <= 62)
            c.rect(x0 + 6, 75 - h + 6, x0 + 10, 75 - h + 10, (60, 50, 60)); c.rect(x0 + 6, 75 - h + 11, x0 + 10, 75 - h + 11, (240, 210, 170))
            for x in range(x0 + 4, x0 + w - 1, 10):                            # viga beam ends
                _slab(c, x, 75 - h + 3, x + 2, 75 - h + 4, (120, 90, 60))
        c.poly([(80, 44), (92, 44), (86, 28)], (150, 60, 50)); c.line(86, 28, 80, 44, (190, 90, 70))
    else:                                                                 # igloos / ice huts
        for cx, r_ in ((28, 24), (88, 18), (148, 26)):
            _orb(c, cx, 75, r_, r_ * .8, (226, 236, 246), cond=lambda x, y: y <= 75, lo=1.4)
            for y in range(int(75 - r_ * .75), 75, 5):                          # block courses
                hw = r_ * math.sqrt(max(0, 1 - ((y - 75) / (r_ * .8)) ** 2))
                c.rect(cx - hw + 1, y, cx + hw - 1, y, (180, 196, 218))
                for x in range(int(cx - hw + 3), int(cx + hw - 2), 7):
                    c.set(x + (y // 5) % 2 * 3, y + 1, (190, 206, 226)); c.set(x + (y // 5) % 2 * 3, y + 2, (190, 206, 226))
            c.ellipse(cx, 75, 7, 9, (196, 210, 228), cond=lambda x, y: y <= 75); c.ellipse(cx, 75, 5, 7, (60, 80, 110), cond=lambda x, y: y <= 75)


def m_shipdeck(c, t):
    """Mast + sails + rigging rising from the rail (stage.py ship_deck)."""
    for x0, y0, x1, y1 in ((127, 0, 52, 60), (127, 0, 188, 60), (127, 8, 80, 60), (127, 8, 176, 60)):     # shrouds
        c.line(x0, y0, x1, y1, (70, 54, 40))
    for k in range(5):                                                    # ratlines
        f = .35 + k * .12
        c.line(127 + (52 - 127) * f, 60 * f, 127 + (80 - 127) * f, 8 + 52 * f, (90, 70, 52))
    _cyl(c, 124, 0, 129, 73, (110, 74, 46))
    for y in range(4, 72, 9):
        c.set(125, y, (80, 54, 36))
    b = (0, 1, 2, 1)[t]
    for yard, y0, y1, xa, xb in ((8, 10, 35, 100, 160), (36, 38, 53, 108, 152)):
        _cyl(c, xa - 4, yard, xb + 4, yard + 1, (90, 60, 38))
        for y in range(y0, y1 + 1):
            f = (y - y0) / (y1 - y0)
            bulge = math.sin(f * math.pi) * (4 + b * 2)
            xl, xr = xa + bulge * .3, xb + bulge
            for x in range(int(xl), int(xr) + 1):
                g = (x - xl) / max(1, xr - xl)
                col = (244, 236, 218) if g < .55 else (226, 216, 196) if g < .85 else (200, 188, 164)
                if (x - xa) % 15 == 0:
                    col = mix(col, (150, 136, 110), .45)                          # sailcloth seams
                c.set(x, y, col)
            c.set(xr, y, (180, 164, 136))
        c.rect(xa, y1, xb + 2, y1, (190, 176, 150))
    glow(c, 121, 44, 16 + t % 2, '#ffc060', .4)
    _slab(c, 118, 41, 123, 48, (60, 44, 30)); c.rect(119, 42, 122, 47, (255, 200, 100)); c.rect(120, 43, 121, 46, (255, 240, 190))
    c.rect(119, 40, 122, 40, (50, 40, 30))


def m_boat(c, t, kind='sail'):
    by = 62 + PP[t]
    if kind == 'sail':
        c.poly([(8, by), (48, by), (42, by + 8), (14, by + 8)], (110, 60, 40)); c.rect(8, by, 48, by + 1, (170, 110, 66))
        c.rect(12, by + 4, 44, by + 4, (80, 44, 30))
        _pole(c, 26, by - 22, by, (80, 56, 40))
        c.poly([(28, by - 20), (44, by - 4), (28, by - 4)], (236, 228, 208)); c.line(28, by - 20, 44, by - 4, (200, 190, 168))
        c.poly([(25, by - 18), (14, by - 4), (25, by - 4)], (220, 212, 192))
        c.rect(6, by + 9, 50, by + 9, (150, 180, 210))
    elif kind == 'row':
        c.poly([(44, by + 2), (80, by + 2), (74, by + 8), (50, by + 8)], (70, 96, 110)); c.rect(44, by + 2, 80, by + 3, (120, 150, 160))
        c.rect(50, by + 5, 74, by + 5, (50, 70, 84))
        c.line(54, by - 2, 72, by + 7, (150, 110, 70)); c.line(55, by - 2, 73, by + 7, (110, 80, 50))
        _orb(c, 62, by - 1, 3, 3, (160, 70, 50)); _orb(c, 62, by - 5, 2, 2, (220, 180, 140))
        c.rect(42, by + 9, 82, by + 9, (150, 180, 210))
    elif kind == 'hull':
        hr = ramp((76, 48, 36))
        c.poly([(0, 28), (56, 32), (44, 68), (0, 72)], hr[2])
        for y in range(28, 72):
            xe = 56 - (y - 28) * .28 if y < 40 else 56 - 3.4 - (y - 40) * .4
            c.rect(xe - 3, y, xe, y, hr[1])
        for y in (38, 48, 58):
            c.line(0, y, 52 - (y - 32) * .3, y + 2, hr[0]); c.line(0, y + 1, 52 - (y - 32) * .3, y + 3, hr[3])
        c.rect(0, 28, 54, 30, (150, 104, 60)); c.rect(0, 28, 54, 28, (190, 140, 90))
        for x in (8, 24, 40):                                             # lit gunports
            c.rect(x, 40, x + 5, 44, (30, 22, 20)); c.rect(x + 1, 41, x + 4, 43, (255, 200, 110) if (x + t) % 3 else (120, 90, 50))
        c.line(56, 30, 92, 18, (120, 84, 50)); c.line(56, 31, 92, 19, (90, 60, 36))
        _slab(c, 0, 18, 52, 20, (110, 76, 46))
        for x in range(2, 52, 8):
            _pole(c, x, 20, 28, (110, 76, 46))
        c.line(44, 60, 60, 74, (200, 180, 130)); c.line(45, 60, 61, 74, (150, 130, 90))
    else:                                                                 # buoys
        for i, (x, y) in enumerate(((24, 60), (60, 68), (92, 56))):
            yy = y + PP[(t + i) % 4]
            _orb(c, x, yy, 4, 4, (210, 70, 50), lo=1)
            c.rect(x - 3, yy - 2, x + 3, yy - 1, (240, 230, 220)); _pole(c, x, yy - 9, yy - 4, (60, 56, 60))
            if (t + i) % 2 == 0:
                c.set(x, yy - 10, (255, 220, 120))
            c.rect(x - 6, yy + 4, x + 6, yy + 4, (150, 180, 210))


def m_road(c, t, kind='car'):
    """City street between the facades and the sidewalk (y 68..75 strip is the far kerb)."""
    cx = (t * 56 - 40) % 240 - 40
    if kind in ('car', 'taxi'):
        body = (160, 40, 40) if kind == 'car' else (236, 190, 50)
        br = ramp(body)
        c.rect(cx, 64, cx + 27, 71, br[2]); c.rect(cx, 64, cx + 27, 64, br[4]); c.rect(cx, 70, cx + 27, 71, br[0])
        c.poly([(cx + 5, 64), (cx + 22, 64), (cx + 19, 58), (cx + 8, 58)], br[1])
        c.poly([(cx + 7, 63), (cx + 13, 63), (cx + 13, 59), (cx + 9, 59)], (150, 190, 210)); c.poly([(cx + 15, 63), (cx + 20, 63), (cx + 18, 59), (cx + 15, 59)], (120, 160, 186))
        c.rect(cx + 26, 66, cx + 27, 67, (255, 240, 180)); c.rect(cx, 66, cx + 1, 67, (220, 40, 40))
        c.rect(cx + 14, 65, cx + 14, 69, br[0])
        if kind == 'taxi':
            _slab(c, cx + 11, 55, cx + 16, 57, (240, 240, 230))
        for wx in (cx + 6, cx + 21):
            _orb(c, wx, 72, 3, 3, (20, 20, 24)); c.set(wx, 72, (120, 120, 130))
    elif kind == 'tram':
        tx = 60 + PP[t] * 2
        tr = ramp((60, 110, 96))
        c.rect(tx, 54, tx + 60, 70, tr[2]); c.rect(tx, 54, tx + 60, 55, tr[4]); c.rect(tx, 67, tx + 60, 68, (220, 190, 90))
        for x in range(tx + 4, tx + 56, 12):
            c.rect(x, 58, x + 7, 64, (255, 224, 150)); c.rect(x, 58, x + 7, 58, (200, 160, 100))
        c.line(tx + 30, 54, tx + 24, 46, (50, 50, 56)); c.line(tx + 24, 46, tx + 32, 46, (50, 50, 56))
        c.rect(0, 46, 191, 46, (50, 50, 56)); c.rect(0, 72, 191, 73, (120, 120, 130)); c.rect(0, 73, 191, 73, (80, 80, 90))
        for wx in (tx + 10, tx + 50):
            _orb(c, wx, 71, 2.6, 2, (30, 30, 34))
    elif kind == 'cart':
        _planks(c, 116, 60, 140, 66, (130, 90, 56), 3, False, 4)
        for wx in (122, 136):
            ring(c, wx, 70, 4, (60, 44, 34)); ring(c, wx, 70, 3.4, (90, 66, 46)); c.line(wx - 3, 70, wx + 3, 70, (90, 66, 46)); c.line(wx, 67, wx, 73, (90, 66, 46))
        c.line(140, 64, 150, 58, (110, 76, 48)); c.line(140, 65, 150, 59, (80, 56, 36))
        for k, gx in enumerate(range(120, 138, 5)):
            _orb(c, gx, 57, 3, 2.6, ((190, 170, 110), (220, 180, 90), (110, 150, 80))[k % 3], cond=lambda a, b: b <= 59)
    elif kind == 'hover':                                                 # cyber: hover car with underglow
        hy = 58 + PP[t] * .5
        c.rect(cx, hy, cx + 28, hy + 6, (60, 64, 90)); c.rect(cx, hy, cx + 28, hy, (120, 126, 160)); c.rect(cx, hy + 6, cx + 28, hy + 6, (30, 32, 50))
        c.poly([(cx + 6, hy), (cx + 22, hy), (cx + 18, hy - 6), (cx + 10, hy - 6)], (40, 200, 230)); c.line(cx + 10, hy - 6, cx + 18, hy - 6, (180, 250, 255))
        tint_rect(c, cx, hy + 8, cx + 28, 74, (0, 220, 255), .4); tint_rect(c, cx + 4, 73, cx + 24, 74, (0, 220, 255), .3)
        c.rect(cx + 27, hy + 2, cx + 28, hy + 3, (255, 240, 200)); c.rect(cx, hy + 2, cx + 1, hy + 3, (255, 60, 80))
    elif kind == 'rickshaw':                                              # east: sedan chair / rickshaw
        _slab(c, 80, 54, 100, 68, (150, 40, 40)); c.rect(80, 52, 100, 53, GOLD)
        c.poly([(78, 52), (102, 52), (96, 46), (84, 46)], (110, 30, 30)); c.rect(89, 44, 91, 46, GOLD)
        c.rect(84, 58, 96, 64, (40, 30, 34)); c.rect(84, 58, 96, 58, (200, 150, 60))
        c.line(68, 66, 112, 66, (110, 76, 48)); c.line(68, 67, 112, 67, (80, 56, 36))
        ring(c, 90, 70, 4, (60, 44, 34)); ring(c, 90, 70, 3, (90, 66, 46))


for _k, _v in dict(grey=('#8a8290', '#3a3442'), sand=('#b09a7a', '#5a4a38'), dark=('#5a5666', '#221e2c'), red=('#8a5e56', '#3a2424')).items():
    for _s in ('crenel', 'slits'):
        P(f'mid.parapet.{_k}.{_s}', 'arch', 'mid', 'parapet military castle' + (' desert' if _k == 'sand' else ' horror' if _k == 'dark' else ''), m_parapet, *_v, _s)
P('mid.parapet.low', 'arch', 'mid', 'parapet military castle roof', m_parapet, '#8a8290', '#3a3442', 'low')
P('mid.parapet.palisade', 'arch', 'mid', 'parapet military camp rustic', m_parapet, '#7a5238', None, 'palisade')
for _k, _tg, _a in (('ship', 'shiprail nautical', ((120, 80, 50), 'ship')), ('ship.dark', 'shiprail nautical horror', ((70, 50, 44), 'ship')), ('roof', 'roofrail modern', (0, 'roof')),
                    ('fence', 'fence rustic farm', (0, 'fence')), ('iron', 'fence mansion horror graves garden', (0, 'iron')), ('chain', 'fence modern cyber industrial', (0, 'chain')),
                    ('bridge', 'fence wuxia garden', (0, 'bridge')), ('hedge', 'fence garden noble', (0, 'hedge'))):
    P('mid.rail.' + _k, 'arch', 'mid', _tg, m_rail, *_a)
for _k, _tg in (('a', 'village rustic fantasy'), ('b', 'village rustic fantasy'), ('east', 'village wuxia'), ('adobe', 'village desert'), ('snow', 'village snow')):
    P('mid.village.' + _k, 'arch', 'mid', _tg, m_village, _k)
P('mid.secthall', 'arch', 'mid', 'secthall wuxia', m_secthall)
P('mid.secthall.gold', 'arch', 'mid', 'secthall wuxia noble', m_secthall, ((150, 110, 40), (190, 150, 60), (110, 80, 30)), (150, 36, 36), (236, 200, 90), 2)
P('mid.secthall.black', 'arch', 'mid', 'secthall wuxia horror', m_secthall, ((30, 30, 40), (50, 50, 64), (20, 20, 28)), (70, 30, 80), (190, 60, 60))
P('mid.secthall.faction', 'arch', 'mid', 'secthall wuxia faction', m_secthall, (K3, K1, (30, 26, 30)), (60, 40, 36), K2, 2)
P('mid.citywall', 'arch', 'mid', 'citywall castle military fantasy', m_citywall)
P('mid.citywall.sand', 'arch', 'mid', 'citywall desert castle', m_citywall, '#b09a7a')
P('mid.citywall.shut', 'arch', 'mid', 'citywall castle military horror', m_citywall, '#5a5666', False)
P('mid.ruins', 'arch', 'mid', 'ruins ruin nature', m_ruins)
P('mid.ruins.sand', 'arch', 'mid', 'ruins ruin desert', m_ruins, (214, 190, 150), (170, 150, 110))
P('mid.camp', 'arch', 'mid', 'camp military', m_camp)
P('mid.camp.red', 'arch', 'mid', 'camp desert noble', m_camp, (170, 70, 56))
P('mid.graves', 'arch', 'mid', 'graves horror', m_graves)
P('mid.torii', 'arch', 'mid', 'torii wuxia sacred', m_torii)
P('mid.torii.stone', 'arch', 'mid', 'torii wuxia ruin', m_torii, (140, 140, 136))
P('mid.market', 'arch', 'mid', 'market shop street', m_market)
P('mid.train', 'arch', 'mid', 'train transit modern', m_train)
P('mid.train.red', 'arch', 'mid', 'train transit modern', m_train, (140, 50, 46), (230, 220, 200))
P('mid.train.blue', 'arch', 'mid', 'train transit modern', m_train, (52, 84, 140), (236, 236, 240))
P('mid.train.cream', 'arch', 'mid', 'train transit modern', m_train, (214, 200, 160), (150, 50, 46))
P('mid.train.steel', 'arch', 'mid', 'train transit cyber', m_train, (110, 120, 140), (0, 220, 255))
P('mid.warehouses', 'arch', 'mid', 'warehouses nautical industrial', m_warehouses)
P('mid.templestairs', 'arch', 'mid', 'templestairs sacred temple', m_templestairs)
P('mid.templestairs.sand', 'arch', 'mid', 'templestairs desert tomb', m_templestairs, (214, 190, 150))
P('mid.pagoda', 'arch', 'mid', 'pagoda wuxia sacred', m_pagoda)
P('mid.towerbase', 'arch', 'mid', 'towerbase fantasy modern', m_towerbase)
P('mid.towerbase.dark', 'arch', 'mid', 'towerbase horror modern cyber', m_towerbase, '#565266', '#7fe0ff', True)
P('mid.towerbase.sand', 'arch', 'mid', 'towerbase desert fantasy', m_towerbase, '#b09a7a')
P('mid.towerbase.pale', 'arch', 'mid', 'towerbase modern sacred', m_towerbase, '#b8b8c6', '#ffe9a0')
P('mid.dunes', 'back', 'mid', 'dunes desert', m_dunes)
P('mid.treeline', 'back', 'mid', 'treeline snow', m_treeline)
P('mid.containers', 'arch', 'mid', 'containers industrial nautical cyber', m_containers)
P('mid.tanks', 'arch', 'mid', 'tanks industrial under', m_tanks)
P('mid.huts.adobe', 'arch', 'mid', 'huts desert', m_huts)
P('mid.huts.ice', 'arch', 'mid', 'huts snow', m_huts, 'ice')
P('mid.shipdeck', 'arch', 'mid2', 'ship nautical', m_shipdeck)
for _k in ('sail', 'row', 'hull', 'buoys'):
    P('mid.boat.' + _k, 'prop', 'boat', 'nautical', m_boat, _k)
for _k, _tg in (('car', 'modern'), ('taxi', 'modern'), ('tram', 'modern'), ('cart', 'fantasy rustic wuxia'), ('hover', 'cyber'), ('rickshaw', 'wuxia')):
    P('mid.road.' + _k, 'prop', 'vehicle', _tg, m_road, _k)


# ======================================================================= FRAME: exterior near frames (strips x 0..33 / 158..191 + top edge)
def f_tower(c, t, hang='bell', wood=(70, 46, 32), roof=(58, 36, 28)):
    rr = ramp(roof)
    c.rect(0, 0, 191, 7, rr[2])
    for x in range(0, BW, 8):                                             # shingle row
        c.rect(x, 0, x, 6, rr[1]); c.rect(x + 1, 6, x + 6, 8, mix(roof, (150, 100, 70), .3)); c.rect(x + 1, 9, x + 6, 9, rr[0])
        c.set(x + 2, 7, hi(roof, .4))
    for px_ in (6, 180):
        _cyl(c, px_, 10, px_ + 7, 75, wood)
        for y in range(14, 74, 9):
            c.rect(px_ + 2, y, px_ + 2, y + 3, dk(wood, .3))
        _slab(c, px_ - 2, 10, px_ + 9, 12, dk(wood, .1))
    c.line(14, 12, 30, 28, wood); c.line(14, 13, 29, 28, dk(wood, .3)); c.line(179, 12, 163, 28, wood); c.line(179, 13, 164, 28, dk(wood, .3))
    if hang == 'bell':
        sw = SW[t] * 1.2
        bx = 28 + sw
        c.line(28, 10, bx, 14, (40, 30, 24))
        br = ramp((170, 130, 60))
        for y in range(14, 25):
            hw = 2 + (y - 14) * .45 + (1.5 if y > 22 else 0)
            for x in range(int(bx - hw), int(bx + hw) + 1):
                _band(c, x, y, br, .8 + 3 * max(0., math.cos(((x - bx + hw) / (2 * hw + .1) - .3) * math.pi)))
        c.rect(bx - 7, 24, bx + 7, 24, br[0]); _orb(c, bx - SW[(t + 1) % 4], 26, 1.4, 1.4, br[1])
    elif hang == 'lantern':
        sx = 32 + SW[t] * 1.4
        c.line(32, 10, sx, 16, (40, 30, 24)); glow(c, sx, 22, 24 + t % 2, '#ffc070', .5, 18)
        _slab(c, sx - 5, 17, sx + 5, 27, (60, 40, 26)); c.rect(sx - 3, 19, sx + 3, 25, (255, 210, 120)); c.rect(sx - 1, 20, sx + 1, 24, (255, 240, 190))
        c.rect(sx - 4, 16, sx + 4, 16, (40, 30, 24)); c.rect(sx, 19, sx, 25, (60, 40, 26))
    else:                                                                 # horn on a hook
        c.rect(28, 10, 28, 15, (40, 30, 24))
        for k in range(14):
            x = 21 + k; y = 17 + k * .25 + (k / 14) ** 2 * 3
            r_ = 1 + k * .18
            c.rect(x, y - r_, x, y + r_, (226, 214, 190) if k % 4 else (180, 160, 120))
        _cyl(c, 34, 18, 37, 24, (150, 110, 60))


def f_turrets(c, t, base='#8a8290'):
    rp = ramp(base)
    for x0 in (0, 180):
        bricks(c, x0, 24, x0 + 11, 75, base, rp[0], bw=12, bh=6, seed=x0)
        c.rect(x0, 24, x0 + 11, 25, rp[4])
        tint_rect(c, x0 + 8, 26, x0 + 11, 75, (10, 8, 24), .3); c.rect(x0, 26, x0, 75, rp[3])
        for x in (x0, x0 + 8):
            _slab(c, x, 17, x + 3, 23, rp[2])
        c.rect(x0 + 5, 38, x0 + 6, 48, (20, 16, 26)); c.rect(x0 + 4, 42, x0 + 7, 43, (20, 16, 26))


def f_arch(c, t, stone='#8a8290'):
    rp = ramp(stone)
    for x0 in (0, 178):
        bricks(c, x0, 0, x0 + 13, 75, stone, rp[0], bw=14, bh=6, seed=x0 + 1)
        e = x0 + (13 if x0 == 0 else 0)
        c.rect(e - (1 if x0 == 0 else 0), 0, e + (0 if x0 == 0 else 1), 75, rp[1])
        _slab(c, x0 - (0 if x0 == 0 else 2), 70, x0 + 15 - (2 if x0 == 0 else 0), 75, rp[3])
    for x in range(14, 178):
        h = 4 + int(max(0, (abs(x - 96) - 52)) ** 1.5 * .085)
        c.rect(x, 0, x, h, rp[2]); c.set(x, h, rp[0]); c.set(x, h - 1, rp[1]); c.set(x, 0, rp[1])
        if (x - 14) % 14 == 0:
            c.rect(x, 1, x, h - 2, rp[1])                                   # voussoir joints
    c.poly([(90, 0), (102, 0), (100, 9), (92, 9)], rp[3]); c.line(92, 9, 100, 9, rp[0]); c.rect(91, 0, 91, 8, rp[4])


def f_trees(c, t, kind='oak'):
    if kind in ('oak', 'dark', 'autumn', 'blossom'):
        cols = ('#2e2a30', '#3a343a') if kind == 'dark' else ('#4a3426', '#5a4030')
        leaf = dict(oak=((44, 92, 52), (34, 74, 42), (80, 140, 76)), dark=((30, 60, 56), (22, 46, 44), (60, 104, 90)),
                    autumn=((200, 110, 40), (160, 70, 34), (240, 170, 70)), blossom=((240, 170, 190), (210, 130, 160), (255, 220, 230)))[kind]
        for x0, x1, col in ((0, 15, cols[0]), (22, 29, cols[1]), (164, 171, cols[1]), (176, 191, cols[0])):
            rp = ramp(col)
            _cyl(c, x0, 0, x1, 83, col, .3, .5, 2.6)
            for y in range(4, 82, 6):                                       # bark furrows
                xx = x0 + 2 + (y * 7) % max(1, x1 - x0 - 3)
                c.rect(xx, y, xx, y + 3, rp[0])
            for k in range(3):                                              # root flare
                c.poly([(x0 - 3 + k * (x1 - x0 + 6) / 2, 85), (x0 + 1 + k * (x1 - x0) / 2, 78), (x0 + 3 + k * (x1 - x0) / 2, 85)], rp[1])
            c.rect(x0 - 2, 84, x1 + 2, 85, rp[0])
        for cx, cy, rx in ((12, 0, 32), (56, -4, 28), (100, -6, 24), (140, -4, 30), (184, 0, 32)):
            c.ellipse(cx, cy, rx, 13, leaf[0])
            c.ellipse(cx + 3, cy + 5, rx * .82, 8, leaf[1], cond=lambda x, y: vn2(x, y, 1.6, 4) < .55)
            for k in range(int(rx * .7)):                                     # leaf clusters with lit tops
                lx, ly = cx - rx + 4 + n2(k, cx, 3) * (rx * 2 - 8), cy + 2 + n2(cx, k, 3) * 9
                c.rect(lx, ly, lx + 2, ly, leaf[2]); c.rect(lx, ly + 1, lx + 2, ly + 1, leaf[0]); c.set(lx + 1, ly + 2, leaf[1])
            c.ellipse(cx - 6, cy - 2, rx * .45, 6, leaf[2], cond=lambda x, y: vn2(x, y, 1.3, 7) < .7)
        if kind in ('autumn', 'blossom'):
            for i in range(10):
                lx = (i * 41 + t * 9) % 192; ly = 16 + (i * 13 + t * 6) % 50
                if lx < 34 or lx > 157:
                    c.set(lx, ly, leaf[2]); c.set(lx + 1, ly, leaf[0])
    elif kind == 'birch':
        for x0, x1 in ((2, 11), (18, 23), (30, 33), (160, 163), (170, 175), (182, 191)):
            _cyl(c, x0, 0, x1, 83, (226, 224, 214))
            for y in range(2 + x0 % 8, 82, 10):
                c.rect(x0, y, x0 + (x1 - x0) // 2, y, (50, 46, 50)); c.rect(x0 + 1, y + 1, x0 + (x1 - x0) // 3, y + 1, (90, 86, 90))
                c.set(x1 - 1, y + 5, (80, 76, 80))
            c.rect(x0 - 2, 83, x1 + 2, 83, (150, 150, 146))
        for cx, cy, rx in ((12, 0, 30), (60, -6, 24), (132, -6, 26), (180, 0, 30)):
            c.ellipse(cx, cy, rx, 12, (150, 176, 70)); c.ellipse(cx + 4, cy + 4, rx * .8, 8, (120, 150, 60), cond=lambda x, y: vn2(x, y, 1.6, 4) < .55)
            for k in range(int(rx)):
                lx, ly = cx - rx + 3 + n2(k, cx, 5) * (rx * 2 - 6), cy + 1 + n2(cx, k, 5) * 9
                c.set(lx, ly, (220, 230, 130)); c.set(lx + 1, ly + 1, (110, 140, 56))
    elif kind == 'pine':
        for x0, x1 in ((4, 13), (24, 29), (166, 171), (180, 189)):
            _cyl(c, x0, 0, x1, 85, (70, 48, 40), .3, .5, 2.6)
            m = (x0 + x1) // 2
            for y in range(0, 60, 14):
                w = 10 + y * .22
                for yy in range(y - 2, y + 14):
                    hw = w * (yy - y + 2) / 16
                    for xx in range(int(m - hw), int(m + hw) + 1):
                        c.set(xx, yy, (30, 70, 60) if xx > m - hw * .3 else (44, 92, 74))
                    c.set(m - hw, yy, (70, 120, 96))
                for xx in range(int(m - w), int(m + w) + 1, 3):
                    c.rect(xx, y + 14, xx + 1, y + 14, (20, 50, 44))
    elif kind == 'giant':
        rp = ramp('#4e3a2c')
        for y in range(0, 88):
            w = 26 + max(0, y - 60) * 1.8 + math.sin(y * .25) * 1.6
            for x in range(0, int(w) + 1):
                L = .8 + 2.6 * max(0., math.cos((x / w - .45) * math.pi))
                _band(c, x, y, rp, L)
                if n2(x // 2, y // 6, 4) < .3 and x % 4 == 0:
                    c.set(x, y, rp[1])
            c.set(w, y, rp[0]); c.set(w - 1, y, rp[1])
        c.ellipse(10, 40, 6, 8, rp[0]); c.ellipse(10, 41, 4, 6, (20, 14, 16))
        c.rect(8, 38, 9, 39, (255, 220, 120) if t % 2 else (200, 170, 90)); c.rect(12, 38, 13, 39, (255, 220, 120) if t % 2 else (200, 170, 90))
        for x in range(0, 28):
            if n2(x, 0, 6) < .55:
                c.rect(x, 60 + x % 5, x, 66 + x % 3, (70, 120, 60)); c.set(x, 60 + x % 5, (110, 170, 90))
        for x0, x1 in ((168, 173), (180, 191)):
            _cyl(c, x0, 0, x1, 83, "#4e3a2c", .3, .5, 2.6); c.rect(x0 - 2, 83, x1 + 2, 85, rp[1])
        for cx, cy, rx in ((20, -2, 44), (96, -6, 28), (172, 0, 36)):
            c.ellipse(cx, cy, rx, 14, (40, 86, 50)); c.ellipse(cx + 4, cy + 6, rx * .8, 8, (30, 68, 40), cond=lambda x, y: vn2(x, y, 1.6, 4) < .55)
            for k in range(int(rx * .6)):
                lx, ly = cx - rx + 4 + n2(k, cx, 7) * (rx * 2 - 8), cy + 1 + n2(cx, k, 7) * 10
                c.rect(lx, ly, lx + 2, ly, (76, 132, 72)); c.set(lx + 1, ly + 1, (30, 68, 40))
    elif kind == 'bamboo':
        r = random.Random(3)
        for x in (2, 8, 16, 22, 30, 162, 168, 176, 182, 188):
            col = (96, 150, 70) if r.random() < .5 else (70, 120, 60)
            w = r.choice((3, 4))
            _cyl(c, x, 0, x + w - 1, 85, col)
            for y in range(r.randint(0, 10), 85, 12):
                c.rect(x - 1, y, x + w, y, (44, 84, 44)); c.rect(x, y - 1, x + w - 1, y - 1, hi(col, .3))
                if r.random() < .6:
                    s = r.choice((-1, 1)); bx = x if s < 0 else x + w - 1
                    for j in range(9):
                        c.set(bx + s * j, y - j * .4 + (j / 9) ** 2 * 4, (110, 170, 80)); c.set(bx + s * j, y + 1 - j * .4 + (j / 9) ** 2 * 4, (70, 130, 60))
        for cx in range(0, 192, 18):
            for j in range(10):
                c.set(cx + j + SW[t] * (j > 5), j * .7, (110, 170, 80)); c.set(cx + 8 - j, j * .6 + 1, (80, 140, 66))
    elif kind == 'dead':
        for x0, x1 in ((4, 13), (24, 27), (168, 171), (180, 189)):
            _cyl(c, x0, 0, x1, 85, (44, 40, 48), .3, .5, 2.4)
            for y in range(4, 80, 11):
                c.set(x0 + 2, y, (24, 20, 28)); c.set(x0 + 2, y + 1, (24, 20, 28))
            for y in range(8, 60, 16):
                s = 1 if x0 < 96 else -1
                bx = x1 if s > 0 else x0
                c.line(bx, y + 12, bx + s * 18, y, (44, 40, 48)); c.line(bx, y + 13, bx + s * 18, y + 1, (44, 40, 48))
                c.line(bx + s * 10, y + 6, bx + s * 16, y + 10, (44, 40, 48)); c.line(bx + s * 18, y, bx + s * 21, y - 4, (44, 40, 48))
        for x in range(0, 192, 7):
            c.line(x, 0, x + 6, 6 + x % 5, (44, 40, 48))
    elif kind == 'palm':
        for x, lean in ((12, 1), (180, -1)):
            for y in range(8, 88):
                o = lean * (88 - y) * .14
                for xx in range(5):
                    c.set(x + o + xx, y, ((150, 118, 82), (130, 100, 70), (130, 100, 70), (100, 76, 54), (80, 60, 44))[xx] if y % 5 else (90, 68, 48))
            tx = x + 2 + lean * 11
            for a in range(-175, -4, 17):
                ra = math.radians(a + SW[t] * 2)
                for k in range(26):
                    fx_, fy = tx + math.cos(ra) * k, 10 + math.sin(ra) * k * .55 + (k / 26) ** 2 * 14
                    c.set(fx_, fy, (60, 130, 70)); c.set(fx_, fy - 1, (100, 170, 90))
                    if k % 2 and k > 4:
                        c.set(fx_, fy + 1, (40, 96, 54)); c.set(fx_, fy + 2, (40, 96, 54)) if k % 4 == 1 else None
            for k in range(3):
                _orb(c, tx - 2 + k * 2, 12, 1.8, 1.8, (110, 80, 50))
    else:                                                                 # willow / vines hanging from the top
        for x in range(0, 192, 2):
            if x < 44 or x > 147:
                h = 20 + int(n2(x, 0, 3) * 44)
                for y in range(h):
                    sw = (SW[t] if y > h * .6 else 0)
                    c.set(x + sw, y, (70, 130, 80) if (x + y) % 3 else (110, 170, 100))
                    if y % 4 == 0:
                        c.set(x + sw + 1, y, (50, 104, 64))
        for x0, x1 in ((0, 9), (182, 191)):
            _cyl(c, x0, 0, x1, 85, (70, 56, 44), .3, .5, 2.6)


def f_cliffs(c, t, a='#6a6064', b='#625a60', snow=(230, 236, 244)):
    rock_tex(c, 0, 8, 45, 87, a, 41, 8, cond=lambda x, y: x < (34 if y > 75 else 44) - (y < 40) * (40 - y) * .9 + math.sin(y * .35) * 3)
    rock_tex(c, 144, 4, 191, 87, b, 43, 8, cond=lambda x, y: x > (158 if y > 75 else 148) + (y < 44) * (44 - y) * .9 + math.sin(y * .25) * 3)
    if snow:
        for (x0, y0) in ((4, 20), (18, 40), (160, 28), (176, 52)):
            c.rect(x0, y0, x0 + 9, y0 + 1, snow); c.rect(x0 + 2, y0 - 1, x0 + 6, y0 - 1, snow); c.rect(x0 + 1, y0 + 2, x0 + 3, y0 + 2, (190, 200, 216))


def f_cavemouth(c, t, base='#463e54'):
    rock_tex(c, 0, 0, 191, 87, base, 13, 8, cond=lambda x, y: (y < 12 + math.sin(x * .15) * 4 + abs(x - 96) * .08) or x < (24 if y < 76 else 16) + math.sin(y * .25) * 4 - (y - 20) * .1 or x > (167 if y < 76 else 175) - math.sin(y * .2) * 4 + (y - 20) * .1)
    rp = ramp(base)
    r = random.Random(7)
    for i in range(9):
        x = r.randint(28, 164); h = r.randint(8, 20)
        for y in range(10, 10 + h):
            hw = 4 * (1 - (y - 10) / h)
            for xx in range(int(x - hw), int(x + hw) + 1):
                _band(c, xx, y, rp, 1 + 2.4 * max(0., math.cos(((xx - x + hw) / (2 * hw + .1) - .3) * math.pi)))
        if (t + i) % 4 == 0:
            c.set(x, 10 + h + t, (150, 180, 220))


def f_gate(c, t, col=(190, 44, 40), kind='torii'):
    if kind == 'torii':
        r = _tones(col)
        for x in (10, 174):
            _cyl(c, x, 12, x + 7, 87, col); _slab(c, x - 2, 86, x + 9, 89, (90, 90, 96))
        for x in range(0, 192):
            lift = max(0, abs(x - 96) - 80) * .4
            c.rect(x, 4 - lift, x, 8 - lift, dk(col, .5)); c.set(x, 4 - lift, dk(col, .25))
        c.rect(4, 10, 187, 14, col); c.rect(4, 10, 187, 10, r[4]); c.rect(4, 14, 187, 14, r[1])
        c.rect(8, 24, 183, 27, col); c.rect(8, 24, 183, 24, r[4]); c.rect(8, 27, 183, 27, r[1])
        _slab(c, 88, 12, 104, 23, K1); c.rect(104, 13, 104, 23, K3); c.rect(94, 14, 97, 21, K2); c.rect(91, 17, 100, 18, K2)
    elif kind == 'paifang':                                               # east city gate with tiled lintel
        for x in (8, 176):
            _cyl(c, x, 18, x + 7, 87, (150, 144, 136)); _slab(c, x - 2, 84, x + 9, 89, (130, 124, 116))
        for k in range(10):
            c.rect(-4 + k, k, 195 - k, k, (40, 70, 76) if k % 2 else (52, 86, 92))
        for x in range(0, 192, 4):
            c.set(x + 1, 10, (30, 52, 58))
        _slab(c, 4, 11, 187, 17, (150, 40, 36)); _slab(c, 72, 11, 119, 17, K3)
        for x in range(80, 116, 8):
            c.rect(x, 13, x + 3, 15, K2)
        for x in (20, 172):
            c.rect(x, 17, x, 22, (40, 30, 26)); _orb(c, x, 25, 3, 3.6, (220, 50, 40), lo=1.2); c.set(x, 25, (255, 190, 120))
    else:                                                                 # iron mansion gate posts
        for x in (4, 176):
            bricks(c, x, 20, x + 11, 87, '#6a6470', '#2a2630', bw=8, bh=6, seed=x); tint_rect(c, x + 8, 20, x + 11, 87, (10, 8, 24), .3)
            _slab(c, x - 2, 17, x + 13, 20, (150, 144, 160)); _orb(c, x + 5.5, 12, 4.6, 4.6, (150, 144, 160))
        for xs, xe in ((16, 36), (156, 176)):
            for x in range(xs, xe, 4):
                top = 28 - (x % 8 == 0) * 4
                c.rect(x, top, x + 1, 75, (30, 30, 40)); c.poly([(x - 1, top), (x + 2, top), (x + .5, top - 4)], (50, 50, 62))
            c.rect(xs, 36, xe, 37, (30, 30, 40)); c.rect(xs, 66, xe, 67, (30, 30, 40))
            for x in range(xs + 2, xe - 2, 8):
                ring(c, x + 2, 50, 3, (40, 40, 52))


def f_girders(c, t, col=(90, 70, 60)):
    rp = ramp(col)
    for x in (4, 180):
        _cyl(c, x, 0, x + 7, 87, col)
        for y in range(4, 84, 12):
            c.line(x, y, x + 7, y + 10, rp[0]); c.line(x + 7, y, x, y + 10, rp[1])
        for y in range(2, 86, 6):
            c.set(x + 1, y, rp[4]); c.set(x + 6, y, rp[0])
    _slab(c, 0, 4, 191, 11, col); c.rect(0, 4, 191, 4, rp[4])
    for x in range(12, 180, 16):
        c.line(x, 10, x + 8, 5, rp[0]); c.line(x + 8, 5, x + 16, 10, rp[0])
    for x in range(0, 192, 6):
        c.set(x + 2, 6, rp[3])
    for x in (60, 132):
        c.rect(x, 12, x, 18, (40, 40, 46)); glow(c, x, 24, 18, '#ffe0a0', .35)
        c.poly([(x - 5, 18), (x + 5, 18), (x + 3, 21), (x - 3, 21)], (60, 60, 66)); c.rect(x - 2, 22, x + 2, 22, (255, 240, 190))


def f_neonwalls(c, t, a=(255, 47, 160), b=(0, 220, 255)):
    """Cyber alley: dark walls closing in on both sides, stacked signs, cables overhead."""
    for x0, x1, s in ((0, 31, 1), (160, 191, -1)):
        for y in range(0, 88):
            for x in range(x0, x1 + 1):
                c.set(x, y, dmix(x, y, (26, 22, 44), (38, 32, 60), vn2(x, y, 6, 5)))
                if y % 16 == 0:
                    c.set(x, y, (20, 16, 34))
        e = x1 if s > 0 else x0
        c.rect(e, 0, e, 87, (60, 52, 90)); c.rect(e - s, 0, e - s, 87, (44, 38, 70))
    for i, (x, y, w, h, col) in enumerate(((4, 12, 8, 28, a), (18, 24, 10, 14, b), (168, 8, 10, 20, b), (180, 32, 8, 32, a), (6, 52, 20, 10, (255, 200, 60)))):
        on = (t + i) % 4 != 1
        c.rect(x, y, x + w, y + h, (14, 12, 24)); cc = col if on else dk(col, .6)
        for yy in range(y + 2, y + h - 1, 4):                               # glyph strokes
            c.rect(x + 2, yy, x + w - 2, yy, cc); c.set(x + 2 + (yy * 3) % max(1, w - 4), yy + 1, cc)
        c.rect(x, y, x, y + h, cc); c.rect(x + w, y, x + w, y + h, cc); c.rect(x, y, x + w, y, cc); c.rect(x, y + h, x + w, y + h, cc)
        if on:
            glow(c, x + w / 2, y + h / 2, 18, col, .3)
    for i, y in enumerate((4, 10, 18)):
        for x in range(32, 160):
            c.set(x, y + math.sin((x - 32) / 128 * math.pi) * (6 + i * 2), (16, 14, 24))
    c.rect(80, 18, 82, 22, (255, 200, 60) if t % 2 else (120, 90, 30))
    for k in range(3):                                                    # drips
        c.set(40 + k * 50, 30 + (t * 6 + k * 9) % 40, (120, 140, 200))


def f_awnings(c, t, a=(200, 60, 60), b=(60, 130, 90)):
    for x0, col in ((0, a), (158, b)):
        for px_ in (x0 + 2, x0 + 30):
            _pole(c, px_, 24, 87, (96, 66, 44))
        sa = dk(col, .3)
        for xx in range(x0, x0 + 34):
            on = (xx // 4) % 2
            for yy in range(14, 23):
                c.set(xx, yy, (col if on else (236, 230, 220)) if yy < 20 else (sa if on else (190, 184, 176)))
            if xx % 4 in (1, 2):
                c.set(xx, 23, sa if on else (190, 184, 176))
        c.rect(x0, 12, x0 + 33, 13, dk(col, .45))
    for i in range(40):                                                   # bunting string
        x = 36 + i * 3; y = 8 + math.sin(i / 39 * math.pi) * 6
        c.set(x, y, (60, 56, 60))
        if i % 2 == 0:
            fc = ((220, 70, 70), (240, 200, 80), (70, 130, 200), (90, 170, 100))[(i // 2) % 4]
            c.poly([(x, y + 1), (x + 4, y + 1), (x + 2, y + 6 + SW[(t + i) % 4] * .5)], fc); c.set(x + 1, y + 1, hi(fc, .4))


def f_columns(c, t, col=(214, 190, 150)):
    r = ramp(col)
    for x0, h in ((4, 80), (24, 52), (164, 64), (182, 80)):
        _cyl(c, x0, 87 - h, x0 + 7, 87, col)
        for xx in range(x0 + 2, x0 + 7, 2):
            c.rect(xx, 87 - h + 4, xx, 84, r[1])
        _slab(c, x0 - 2, 87 - h, x0 + 9, 87 - h + 3, hi(col, .3)); _slab(c, x0 - 2, 84, x0 + 9, 87, dk(col, .1))
        if h < 80:
            c.poly([(x0 - 2, 87 - h), (x0 + 3, 87 - h - 4), (x0 + 6, 87 - h - 1), (x0 + 9, 87 - h - 2), (x0 + 9, 87 - h)], r[3])
    _slab(c, 0, 6, 13, 11, col); _slab(c, 178, 6, 191, 11, col)


def f_eaves(c, t, col=(170, 40, 36), tile=((40, 70, 76), (52, 86, 92))):
    """Wuxia veranda: tiled eave along the top + red columns at the edges."""
    for k in range(10):
        c.rect(0, k, 191, k, tile[k % 2])
    for x in range(0, BW, 4):
        c.rect(x + 1, 10, x + 2, 11, tile[0]); c.set(x + 1, 12, dk(tile[0], .4) if tile[0] not in (K1, K2, K3) else tile[0])
    c.rect(0, 9, 191, 9, dk(tile[1], .3))
    r = _tones(col)
    for x in (4, 180):
        _cyl(c, x, 10, x + 7, 87, col); _slab(c, x - 2, 84, x + 9, 87, (120, 114, 106))
        c.rect(x - 2, 12, x + 9, 13, (60, 40, 36))
    for i, x in enumerate((40, 96, 152)):
        s = SW[(t + i) % 4]
        c.line(x, 10, x + s, 16, (40, 30, 26)); glow(c, x + s, 21, 10, '#ff7050', .35)
        _orb(c, x + s, 21, 3.6, 4.4, (220, 50, 40), lo=1.2); c.rect(x - 2 + s, 16, x + 2 + s, 16, GOLD); c.rect(x - 2 + s, 26, x + 2 + s, 26, GOLD)
        c.set(x + s, 21, (255, 190, 120)); c.rect(x + s, 27, x + s, 30, GOLD)


def f_curtains(c, t, a=K1, b=K3):
    """Stage / pavilion drapes pulled to both sides."""
    for x0, s in ((0, 1), (191, -1)):
        for i in range(28):
            x = x0 + s * i
            h = 87 - i * 1.6 - (math.sin(i * .9) + 1) * 2
            fold = (i % 6)
            c.rect(x, 0, x, h, b if fold in (0, 5) else a)
            c.set(x, h, b)
        c.rect(min(x0, x0 + s * 32), 0, max(x0, x0 + s * 32), 4, b)
        c.rect(min(x0, x0 + s * 30), 52, max(x0, x0 + s * 30) - 0, 53, K2)        # tie-back cord
        c.rect(x0 + s * 30 - 1, 53, x0 + s * 30, 58, K2)
    c.rect(0, 0, 191, 2, K2)
    for x in range(4, 190, 12):
        c.poly([(x, 4), (x + 10, 4), (x + 5, 10)], K2); c.set(x + 5, 11, K2)


def f_icicles(c, t):
    r = random.Random(5)
    for x in range(0, 192, 4):
        h = r.randint(4, 18) + (10 if x < 28 or x > 164 else 0)
        c.poly([(x - 1, 0), (x + 3, 0), (x + 1, h)], (200, 230, 250)); c.line(x, 0, x + 1, h - 2, (240, 250, 255))
        c.set(x + 2, 1, (150, 190, 220))
        if (t + x // 4) % 7 == 0:
            c.set(x + 1, h + 2 + t, (220, 240, 255))
    for x0 in (0, 176):
        rock_tex(c, x0, 0, x0 + 15, 87, '#8ab4d4', 61 + x0, 10)


FR = lambda n, tags, fn, *a, **k: P('frame.' + n, 'arch', 'frame', tags, fn, *a, **k)
FR('tower.bell', 'tower military castle', f_tower)
FR('tower.lantern', 'tower military castle nautical', f_tower, 'lantern')
FR('tower.horn', 'tower military snow', f_tower, 'horn', (60, 56, 66), (40, 44, 60))
FR('turrets', 'tower military castle', f_turrets)
FR('turrets.sand', 'tower military desert', f_turrets, '#b09a7a')
FR('arch', 'tower castle ruin temple', f_arch)
FR('arch.sand', 'tower desert tomb ruin', f_arch, '#b8a078')
for _k, _tg in (('oak', 'trees forest nature'), ('dark', 'trees forest horror swamp'), ('autumn', 'trees forest wuxia nature'), ('blossom', 'trees wuxia garden nature'),
                ('birch', 'trees forest nature snow'), ('pine', 'trees forest snow peaks'), ('giant', 'trees forest magic nature'), ('bamboo', 'trees wuxia bamboo'),
                ('dead', 'trees horror graves swamp'), ('palm', 'trees desert nautical beach'), ('willow', 'trees swamp garden wuxia nature')):
    FR('trees.' + _k, _tg, f_trees, _k)
FR('cliffs', 'cliffs peaks snow', f_cliffs)
FR('cliffs.red', 'cliffs desert peaks', f_cliffs, '#8a5a4a', '#7a5044', None)
FR('cliffs.dark', 'cliffs horror volcano peaks', f_cliffs, '#3a3440', '#34303c', None)
FR('cavemouth', 'cavemouth cave nature', f_cavemouth)
FR('cavemouth.ice', 'cavemouth snow', f_cavemouth, '#7a9ab8')
FR('gate.torii', 'gate wuxia sacred faction', f_gate)
FR('gate.paifang', 'gate wuxia street faction', f_gate, (0, 0, 0), 'paifang')
FR('gate.iron', 'gate mansion horror graves garden', f_gate, (0, 0, 0), 'iron')
FR('girders', 'girders industrial transit nautical', f_girders)
FR('girders.blue', 'girders transit modern cyber', f_girders, (60, 76, 100))
FR('neonwalls', 'neonwalls cyber', f_neonwalls)
FR('neonwalls.gold', 'neonwalls cyber', f_neonwalls, (255, 200, 60), (255, 80, 80))
FR('neonwalls.toxic', 'neonwalls cyber', f_neonwalls, (120, 255, 90), (190, 90, 255))
FR('neonwalls.ice', 'neonwalls cyber', f_neonwalls, (90, 160, 255), (240, 240, 255))
FR('awnings', 'awnings shop street', f_awnings)
FR('awnings.gold', 'awnings shop street desert wuxia', f_awnings, (220, 160, 60), (150, 60, 140))
FR('columns', 'columns desert ruin tomb', f_columns)
FR('columns.grey', 'columns ruin temple garden', f_columns, (160, 164, 160))
FR('eaves', 'eaves wuxia', f_eaves)
FR('eaves.dark', 'eaves wuxia horror', f_eaves, (60, 40, 44), ((30, 30, 40), (50, 50, 64)))
FR('curtains', 'curtains faction noble', f_curtains)
FR('icicles', 'icicles snow', f_icicles)


# ======================================================================= HD art 2: focal furniture redrawn at native 384x192
# Hand-drawn native versions of the pieces the eye lands on (throne, knights, banners, shield, statue, long table,
# beds, sofa, vending machines, market stall, tent, torii, fireplace mantel). Each is a @native() function: c is the
# 384x192 canvas and every coordinate below is a native pixel. 5-tone hue-shifted ramps (lib.ramp / _tones), light
# from the upper left, 1-px selective edges, no dither. Faction keys stay exact (K1 shades only to K3, K2 is flat;
# neutral warm-white glints and dark ink lines carry the detail on keyed areas). _redo() points the registered part
# ids at these; ids, kinds, args and slots are unchanged.
INK = (22, 16, 28)
GLINT = (255, 248, 226)


def _redo(ids, fn):
    for pid in ids:
        KIT[pid]['fn'] = fn


def nbox(c, x0, y0, x1, y1, col, foot=True):
    """Lit block, native: lightest top row, lit second row + left column, shaded right column, dark foot."""
    r = _tones(col)
    c.rect(x0, y0, x1, y1, r[2])
    if y1 - y0 >= 6:
        c.rect(x0 + 1, y0 + 1, x1 - 1, y0 + 1, r[3])
    c.rect(x0, y0 + 1, x0, y1, r[3]); c.rect(x1, y0 + 1, x1, y1, r[1])
    if foot and y1 - y0 >= 3:
        c.rect(x0 + 1, y1, x1, y1, r[0])
    c.rect(x0, y0, x1, y0, r[4])


def nwood(c, x0, y0, x1, y1, col, seed=0, horiz=True, edge=True):
    """Wood at native size: wavy grain lines (dark) with a few lit streaks, then a lit top / left and dark foot."""
    r = ramp(C(col))
    for y in range(int(y0), int(y1) + 1):
        for x in range(int(x0), int(x1) + 1):
            a, b = (y, x) if horiz else (x, y)
            g = (a + 2.2 * math.sin(b * .045 + seed) + vn2(b * .35, a, 7, seed) * 2.6) / 4.2
            f = g - math.floor(g)
            col_ = r[1] if f < .15 else r[3] if .52 < f < .6 and n2(b // 9, int(g), seed) < .45 else r[2]
            c.set(x, y, col_)
    if edge:
        c.rect(x0, y0, x1, y0, r[4]); c.rect(x0, y0 + 1, x0, y1, r[3])
        c.rect(x1, y0 + 1, x1, y1, r[1]); c.rect(x0 + 1, y1, x1, y1, r[0])


def nfold(c, x0, y0, x1, y1, col, period=10., phase=0., sway=0., cond=None, lo=.4):
    """Hanging cloth, native: soft vertical folds (rounded crests lit on the left, creases in shadow) that widen
    toward the hem; `sway` shifts the hem sideways. Faction K1 folds into K3 only."""
    r = _tones(col)
    H = max(1, y1 - y0)
    for y in range(int(y0), int(y1) + 1):
        fy = (y - y0) / H
        o = sway * fy
        for x in range(int(x0 + o), int(x1 + o) + 1):
            if cond and not cond(x - o, y):
                continue
            ph = 2 * math.pi * (x - x0 - o) / (period * (1 + .35 * fy)) + phase
            L = 2.3 + 1.45 * math.sin(ph) * (.55 + .45 * fy) - lo * fy
            if math.cos(ph) > .8 and math.sin(ph) > -.2:
                L += .6                                              # crest catches the light
            c.set(x, y, r[max(0, min(4, int(L + .5)))])


def ngem(c, cx, cy, s, col):
    """Cut gem: four facets (lit top-left, dark bottom-right), dark rim and a white glint."""
    r = ramp(C(col))
    c.poly([(cx, cy - s - 1), (cx + s + 1, cy), (cx, cy + s + 1), (cx - s - 1, cy)], INK)
    c.poly([(cx, cy - s), (cx + s, cy), (cx, cy + s), (cx - s, cy)], r[2])
    c.poly([(cx, cy - s), (cx, cy), (cx - s, cy)], r[4]); c.poly([(cx, cy), (cx + s, cy), (cx, cy + s)], r[0])
    c.poly([(cx - s, cy), (cx, cy), (cx, cy + s)], r[1])
    c.set(cx - s // 2, cy - s // 2, GLINT)


# ----------------------------------------------------------------------- throne (gold / silver / faction / dark)
_TH = {'gold': ((200, 160, 50), (130, 24, 36), (60, 170, 240)), 'silver': ((168, 174, 190), (40, 50, 120), (255, 90, 110)),
       'faction': ((76, 64, 70), K1, K2)}


@native()
def _throne_n(c, t, kind, dais_):
    X = 193
    for i, (w, y) in enumerate(((48, 144), (40, 136), (32, 128))):        # dais: three stone steps
        r = ramp(dais_[i % 2])
        c.rect(X - w, y, X + w, y + 7, r[2]); c.rect(X - w, y, X + w, y, dais_[2]); c.rect(X - w, y + 1, X + w, y + 1, r[3])
        c.rect(X - w, y + 2, X - w, y + 7, r[3]); c.rect(X + w, y + 1, X + w, y + 7, r[1]); c.rect(X - w + 1, y + 7, X + w, y + 7, r[1])
        for jx in range(X - w + 14 + i * 5, X + w - 6, 22):
            c.rect(jx, y + 2, jx, y + 6, r[1]); c.rect(jx + 1, y + 2, jx + 1, y + 6, r[3])
        if i:
            c.rect(X - w - 3, y + 8, X + w + 3, y + 9, mix(ramp(dais_[(i - 1) % 2])[2], INK, .35))   # cast shadow
    gb, cb, gem = _TH[kind]
    fac = kind == 'faction'
    g = ramp(gb); cu = _tones(cb)
    trim = K2 if fac else g[4]
    # back silhouette: posts + arched rail + three spires
    arch = lambda x, y: ((x - X) / 30.5) ** 2 + ((y - 50) / 16) ** 2 <= 1 and y <= 56
    for y in range(32, 128):
        for x in range(162, 226):
            if arch(x, y) or (y >= 50 and (164 <= x <= 171 or 216 <= x <= 223)):
                nx, ny = (x - X) / 30.5, (y - 50) / 16
                L = -.6 * nx - .8 * ny if y < 50 else 0
                c.set(x, y, g[3] if L > .45 else g[1] if L < -.35 else g[2])
    for sx, tip, base in ((176, 22, 38), (193, 14, 34), (210, 22, 38)):    # spires
        c.poly([(sx - 6, base + 2), (sx, tip), (sx + 6, base + 2)], g[2])
        c.poly([(sx - 6, base + 2), (sx, tip), (sx, base + 2)], g[3]); c.line(sx - 5, base, sx, tip + 1, g[4])
        c.line(sx + 1, tip + 2, sx + 5, base + 1, g[1])
        ball(c, sx, tip - 2, 3.2, 3.2, gb)
    for px in (164, 216):                                                  # posts: turned columns with mouldings
        cyl(c, px, 50, px + 7, 127, gb)
        for my in range(58, 124, 12):
            c.rect(px, my, px + 7, my, g[0]); c.rect(px, my + 1, px + 7, my + 1, g[4] if not fac else trim)
        ball(c, px + 3.5, 46, 5, 5, gb)
    # cushion: arched top, diamond tufting (buttons, creases, lit puffs)
    ins = lambda x, y: (((x - X) / 22.5) ** 2 + ((y - 52) / 10) ** 2 <= 1 or y >= 52) and 172 <= x <= 215 and 42 <= y <= 100
    for y in range(40, 101):
        for x in range(170, 218):
            if not ins(x, y):
                if ins(x + 1, y) or ins(x, y + 1) or ins(x - 1, y):
                    c.set(x, y, g[0])                                     # recess line round the cushion
                continue
            u, v = (x - X) / 11, (y - 44) / 11
            a, b = u + v, u - v
            fa, fb = a - math.floor(a) - .5, b - math.floor(b) - .5
            L = 2 - (fa + fb) * 1.6 + (fa - fb) * .2
            if abs(fa) > .44 or abs(fb) > .44:
                L = 1.2
            if abs(fa) > .4 and abs(fb) > .4:
                L = 0
            if y < 50 or x > 212:
                L -= .8                                                    # shade under the rail / right side
            c.set(x, y, cu[max(0, min(4, int(L + .5)))])
    for y in range(44, 100, 11):                                           # button glints (non-key: on any cushion)
        for x in range(X - 22, X + 23, 11):
            if ((x - X) // 11 + (y - 44) // 11) % 2 == 0 and ins(x, y) and ins(x, y + 1):
                c.set(x, y, INK); c.set(x - 1, y - 1, mix(GLINT, cu[2] if not fac else (200, 180, 180), .4))
    if fac:
        for y in range(40, 128):
            for x in range(162, 226):
                if arch(x, y) and not arch(x, y - 3):
                    c.set(x, y, K2)                                        # faction trim on the rail
        c.line(164, 50, 164, 127, K2); c.line(216, 50, 216, 127, K2)
    ngem(c, X, 38, 5, gem if not fac else (230, 230, 240))
    # seat cushion + rail
    c.rect(170, 98, 217, 107, cu[2]); c.rect(170, 98, 217, 98, cu[3]); c.rect(170, 99, 217, 99, mix(cu[3], cu[2], .5) if not fac else cu[3]); c.rect(170, 100, 217, 100, cu[3]); c.rect(170, 106, 217, 107, cu[1])
    c.rect(170, 100, 170, 107, cu[3]); c.rect(217, 100, 217, 107, cu[0])
    nbox(c, 160, 108, 227, 115, gb)
    for x in range(164, 225, 6):                                           # carved beads along the rail
        c.set(x, 111, g[0]); c.set(x, 110, g[4]); c.set(x + 1, 112, g[1])
    if fac:
        c.rect(160, 108, 227, 108, K2); c.rect(160, 115, 227, 115, INK)
    for sx in range(172, 216, 14):                                         # scalloped apron
        c.ellipse(sx + 7, 116, 7, 5, g[1], cond=lambda x, y: y >= 116); c.ellipse(sx + 7, 116, 5.5, 3.5, g[2], cond=lambda x, y: y >= 116)
        c.set(sx + 7, 119, g[4])
    # arms: scrolled armrests with a velvet pad, balusters
    for ax, sx in ((156, 160), (216, 227)):
        cyl(c, ax, 88, ax + 15, 94, gb, horiz=True)
        c.rect(ax + 1, 86, ax + 14, 88, cu[2]); c.rect(ax + 1, 86, ax + 14, 86, cu[3]); c.rect(ax + 1, 88, ax + 14, 88, cu[1])
        cyl(c, ax + 3, 95, ax + 8, 108, gb)
        ball(c, sx, 91, 5.5, 5.5, gb); ring(c, sx + .3, 91.3, 2.6, g[0], 0, 5.2); c.set(sx - 2, 89, g[4])
    for lx in (162, 218):                                                  # legs with ball-and-claw feet
        cyl(c, lx, 116, lx + 7, 124, gb)
        ball(c, lx + 3.5, 126, 6, 3, gb)
        for k in (-3, 0, 3):
            c.set(lx + 3.5 + k, 128, g[0])
    shade_floor(c, 150, 236, 127, h=2)


def t_throne2(c, t, kind='gold', dais_=((190, 176, 160), (170, 156, 140), (220, 208, 190))):
    if kind in _TH:
        _throne_n(c, t, kind, dais_)
    else:
        t_throne(c, t, kind, dais_)


_redo([k for k in KIT if k.startswith('tall.throne')], t_throne2)


# ----------------------------------------------------------------------- knight in armour (side + big pair)
STL = (150, 156, 172)


def knight(c, X, Y, t, plume=K1, spear=True, stl=STL):
    """Suit of plate on a stand, native: feet at (X..X+40, Y). Great helm with visor slits and breaths, ridged
    breastplate, layered pauldrons, faulds, articulated knees; faction plume; a spear with a pennant."""
    s = ramp(stl)
    stone = stl != STL
    wood_, shaft_, band_ = (dk(stl, .2), dk(stl, .1), stl) if stone else ((90, 62, 44), (128, 92, 60), GOLD)
    nwood(c, X + 8, Y - 10, X + 32, Y, wood_, 3)                       # plinth
    c.rect(X + 18, Y - 16, X + 21, Y - 11, (60, 50, 46))
    for lx in (X + 12, X + 22):                                               # legs
        cyl(c, lx, Y - 34, lx + 6, Y - 14, stl)
        ball(c, lx + 3, Y - 26, 4, 3.4, stl); c.set(lx + 2, Y - 28, GLINT)
        c.poly([(lx - 1, Y - 14), (lx + 7, Y - 14), (lx + 9, Y - 11), (lx - 1, Y - 11)], s[1]); c.rect(lx - 1, Y - 14, lx + 6, Y - 14, s[3])
    for k in range(3):                                                        # faulds: overlapping lames
        y = Y - 44 + k * 4
        cyl(c, X + 9 - k, y, X + 31 + k, y + 4, stl, horiz=True); c.rect(X + 9 - k, y + 4, X + 31 + k, y + 4, s[0])
    for y in range(Y - 70, Y - 43):                                           # breastplate: barrel chest, waist taper
        f = (y - (Y - 70)) / 26
        hw = 13 - 3.5 * max(0., f - .55) / .45
        for x in range(int(X + 20 - hw), int(X + 20 + hw) + 1):
            nx = (x - X - 20) / hw; ny = f * 2 - 1
            L = 1.7 - nx * 1.2 - ny * .5 + (1 - nx * nx) * .45
            c.set(x, y, s[max(0, min(4, int(L + .5)))])
    c.line(X + 20, Y - 69, X + 20, Y - 46, s[4]); c.line(X + 21, Y - 68, X + 21, Y - 46, s[1])     # medial ridge
    c.line(X + 9, Y - 52, X + 31, Y - 52, s[1]); c.line(X + 9, Y - 51, X + 31, Y - 51, s[3])
    for rx in (X + 11, X + 29):
        c.set(rx, Y - 66, GLINT); c.set(rx, Y - 48, s[4])
    for sd in (-1, 1):                                                        # arms, couters, gauntlets
        ax = X + 20 + sd * 15
        cyl(c, ax - 3, Y - 66, ax + 3, Y - 44, stl)
        ball(c, ax, Y - 54, 4, 3.5, stl)
        ball(c, ax, Y - 40, 3.6, 3.2, dk(stl, .1))
        for k in range(3):                                                    # pauldron: 3 lames
            ball(c, ax + sd * 0.5, Y - 69 + k * 3, 8.5 - k, 5 - k * .8, dk(stl, .12), cond=lambda x, y, k=k: y <= Y - 66 + k * 3, amb=.2)
            c.line(ax - 7 + k, Y - 66 + k * 3, ax + 7 - k, Y - 66 + k * 3, s[0])
            c.line(ax - 6 + k, Y - 67 + k * 3, ax + sd * 2, Y - 67 + k * 3, s[3])
    c.rect(X + 15, Y - 74, X + 25, Y - 70, s[1]); c.rect(X + 15, Y - 74, X + 25, Y - 74, s[3])      # gorget
    cyl(c, X + 12, Y - 92, X + 28, Y - 74, stl)                               # great helm
    c.ellipse(X + 20, Y - 92, 8, 2.6, s[3]); c.rect(X + 13, Y - 92, X + 27, Y - 92, s[4])
    c.rect(X + 12, Y - 85, X + 28, Y - 83, INK); c.rect(X + 13, Y - 86, X + 27, Y - 86, s[4])          # visor slit
    c.rect(X + 19, Y - 82, X + 21, Y - 82, INK)
    c.line(X + 20, Y - 91, X + 20, Y - 75, s[4]); c.line(X + 21, Y - 90, X + 21, Y - 75, s[1])
    for k in range(3):
        c.set(X + 24 + (k % 2) * 2, Y - 80 + k * 2, INK)                      # breaths
    pr = _tones(plume)
    c.poly([(X + 19, Y - 92), (X + 24, Y - 102), (X + 20, Y - 109), (X + 10, Y - 108), (X + 3, Y - 99), (X + 4, Y - 90), (X + 11, Y - 97)], pr[2])
    c.poly([(X + 4, Y - 90), (X + 3, Y - 99), (X + 9, Y - 101), (X + 11, Y - 97)], pr[0])
    for k, (tx, ty) in enumerate(((X + 21, Y - 107), (X + 13, Y - 107), (X + 6, Y - 101))):
        c.line(X + 19, Y - 93, tx, ty, pr[0])
    c.line(X + 20, Y - 108, X + 11, Y - 107, pr[4]); c.line(X + 23, Y - 103, X + 21, Y - 107, pr[4])
    if spear:
        cyl(c, X + 38, Y - 116, X + 40, Y - 1, shaft_)
        c.poly([(X + 35, Y - 116), (X + 43, Y - 116), (X + 39, Y - 132)], s[2])
        c.poly([(X + 35, Y - 116), (X + 39, Y - 116), (X + 39, Y - 132)], s[4]); c.line(X + 39, Y - 131, X + 39, Y - 117, GLINT)
        c.rect(X + 36, Y - 115, X + 42, Y - 114, band_)
        sw = SW[t] * 1.5
        c.poly([(X + 41, Y - 112), (X + 54 + sw, Y - 108), (X + 41, Y - 103)], _tones(plume)[2])
        c.line(X + 41, Y - 104, X + 53 + sw, Y - 108, _tones(plume)[0])


@native()
def s_armor_n(c, t, x=8, y=91):
    knight(c, 2 * x, 2 * y, t)


@native()
def b_armor_n(c, t):
    for x0 in (14, 74):
        knight(c, x0, 150, t, K1, True)


_redo(['side.armor'], s_armor_n)
_redo(['big.armor'], b_armor_n)


# ----------------------------------------------------------------------- faction banner + shield
@native()
def banner_n(c, t, shape='point', x=60):
    """Hanging banner, native: cloth X..X+23 from y 16, folds in K1/K3, K2 border + top band, turned rod with
    finials, hanging loops; hem by shape (point, swallow, fringe, scroll, striped)."""
    X = 2 * x
    s = SW[(t + x) % 4] * 1.6
    nwood(c, X - 6, 11, X + 29, 14, (96, 68, 44), 2)
    for fx in (X - 9, X + 30):
        ball(c, fx + .5, 12.5, 3, 3, (200, 160, 50))
    for lx in (X + 2, X + 11, X + 20):
        c.rect(lx, 14, lx + 2, 16, (60, 44, 30))
    bot = 95
    tip = {'point': 15, 'striped': 15, 'swallow': 16, 'fringe': 0, 'scroll': 0}[shape]

    def inside(xx, yy):
        u = xx - X
        if not 0 <= u <= 23:
            return False
        if yy <= bot:
            return True
        d = yy - bot
        if shape in ('point', 'striped'):
            return abs(u - 11.5) <= 12 * (1 - d / tip)
        if shape == 'swallow':
            return u <= 9 * (1 - d / tip) + .5 or u >= 23 - 9 * (1 - d / tip) - .5
        return False
    nfold(c, X, 16, X + 23, bot + tip, K1, 9, 1.2, s, cond=inside)
    for y in range(16, bot + tip + 1):                                       # K2 border, 2 px in from the edge
        o = s * (y - 16) / (bot + tip - 16)
        for u in range(24):
            xx = X + u
            if not inside(xx, y):
                continue
            edge = not inside(xx - 1, y) or not inside(xx + 1, y) or not inside(xx, y + 1)
            if edge:
                c.set(xx + o, y, K3)
            elif shape != 'scroll' and (u in (2, 21) and y < bot or y in (19, 20)) and inside(xx - 2, y) and inside(xx + 2, y + 1):
                c.set(xx + o, y, K2)
            if shape == 'striped' and (24 <= y <= 27 or 80 <= y <= 83) and not edge:
                c.set(xx + o, y, K2)
    c.rect(X, 16, X + 23, 17, K2)
    if shape in ('point', 'striped'):
        c.rect(X + 11 + s, bot + tip, X + 12 + s, bot + tip + 4, K2); ball(c, X + 11.5 + s, bot + tip + 6, 2.2, 2.2, (200, 160, 50))
    elif shape == 'fringe':
        for u in range(0, 24, 2):
            c.rect(X + u + s, bot + 1, X + u + s, bot + 6 + (u // 2) % 2 * 2, K2)
    elif shape == 'scroll':
        nwood(c, X - 4 + s, bot + 1, X + 27 + s, bot + 4, (96, 68, 44), 5)
        ball(c, X - 6 + s, bot + 2.5, 2.4, 2.4, (200, 160, 50)); ball(c, X + 29 + s, bot + 2.5, 2.4, 2.4, (200, 160, 50))
        c.rect(X + 11 + s, bot + 5, X + 12 + s, bot + 14, K2)


_redo([k for k in KIT if k.startswith('banner.')], banner_n)


@native()
def s_shield_n(c, t, x=6, y=89, col=K1, trim=K2):
    """Heater shield on a stand, native: field with a lit left half, 2-px trim with rivets, cross charge, boss."""
    X, Y = 2 * x, 2 * y
    cyl(c, X + 21, Y - 16, X + 25, Y, (110, 74, 50)); nwood(c, X + 8, Y - 3, X + 38, Y, (80, 54, 36), 4)
    top, mid, bot = Y - 68, Y - 38, Y - 10
    shape = lambda xx, yy: top <= yy <= bot and (abs(xx - X - 23.5) <= 23.5 if yy <= mid else abs(xx - X - 23.5) <= 23.5 * (1 - ((yy - mid) / (bot - mid)) ** 1.6))
    sh = K3 if col == K1 else dk(col, .25)
    for yy in range(top - 1, bot + 2):
        for xx in range(X - 1, X + 49):
            if not shape(xx, yy):
                continue
            ed = not (shape(xx - 2, yy) and shape(xx + 2, yy) and shape(xx, yy + 2) and shape(xx, yy - 2))
            if ed:
                c.set(xx, yy, trim)
            else:
                c.set(xx, yy, col if xx < X + 26 + (yy - top) * .1 else sh)
    for yy in range(top, bot + 1):                                           # ink just inside the trim (reads on any colour)
        for xx in range(X, X + 48):
            if shape(xx, yy) and shape(xx - 2, yy) and shape(xx + 2, yy) and shape(xx, yy + 2) and shape(xx, yy - 2) and \
                    not (shape(xx - 3, yy) and shape(xx + 3, yy) and shape(xx, yy + 3)):
                c.set(xx, yy, INK)
    c.rect(X + 22, top + 4, X + 25, bot - 6, trim); c.rect(X + 5, top + 16, X + 42, top + 19, trim)
    c.rect(X + 22, top + 4, X + 22, bot - 6, GLINT); c.rect(X + 5, top + 16, X + 42, top + 16, GLINT)
    ball(c, X + 23.5, top + 17.5, 5, 5, (200, 160, 50)); c.set(X + 21, top + 15, GLINT)
    for rx, ry in ((X + 4, top + 3), (X + 43, top + 3), (X + 23.5, bot - 3)):
        c.set(rx, ry, GLINT); c.set(rx + 1, ry + 1, INK)
    c.line(X + 1, top + 1, X + 1, mid, GLINT)


_redo(['side.shield'], s_shield_n)


# ----------------------------------------------------------------------- stone guard statue (robed, spear)
@native()
def _statue_guard(c, t, x, y, col):
    X, Y = 2 * x, 2 * y
    r = _tones(col)
    nbox(c, X - 2, Y - 18, X + 41, Y - 15, col); nbox(c, X, Y - 15, X + 39, Y, dk(col, .12))
    for k in range(4):
        c.rect(X + 4 + k * 9, Y - 12, X + 9 + k * 9, Y - 4, r[1]); c.rect(X + 4 + k * 9, Y - 4, X + 9 + k * 9, Y - 4, r[3])
    robe = lambda xx, yy: abs(xx - X - 19) <= 10 + (yy - (Y - 66)) * .16
    nfold(c, X + 4, Y - 66, X + 34, Y - 19, col, 7, .5, 0, cond=lambda xx, yy: robe(xx, yy), lo=.2)
    c.rect(X + 6, Y - 20, X + 33, Y - 19, r[1])
    ball(c, X + 19, Y - 62, 11, 7, col, cond=lambda xx, yy: yy <= Y - 60)  # shoulders / mantle
    c.line(X + 9, Y - 58, X + 29, Y - 52, r[1]); c.line(X + 9, Y - 59, X + 29, Y - 53, r[3])
    ball(c, X + 19, Y - 74, 8, 9, col)                                         # hooded head, face in shadow
    c.ellipse(X + 20, Y - 72, 4.5, 5.5, r[1]); c.ellipse(X + 20.5, Y - 71, 3, 4, r[0])
    c.set(X + 18, Y - 73, r[2]); c.set(X + 22, Y - 73, r[2])
    cyl(c, X + 30, Y - 50, X + 36, Y - 42, col)                                # hand on the haft
    cyl(c, X + 32, Y - 102, X + 34, Y - 20, r[1])
    c.poly([(X + 29, Y - 102), (X + 37, Y - 102), (X + 33, Y - 116)], r[3]); c.line(X + 33, Y - 115, X + 33, Y - 103, r[4])
    for k in range(5):                                                          # weathering streaks
        c.line(X + 8 + k * 6, Y - 64 + k * 3, X + 8 + k * 6, Y - 56 + k * 3, mix(r[1], r[2], .5))


def s_statue2(c, t, x=8, y=89, col=(170, 166, 176), kind='guard'):
    if kind == 'guard':
        _statue_guard(c, t, x, y, col)
    else:
        s_statue(c, t, x, y, col, kind)


_redo([k for k in KIT if k.startswith('side.statue')], s_statue2)


# ----------------------------------------------------------------------- long tavern table (big, drawn right)
@native()
def _longtable_n(c, t):
    nwood(c, 252, 66, 375, 70, (120, 80, 50), 2)                              # plate rail
    c.rect(252, 71, 375, 73, (50, 32, 22))
    for bx in (260, 316, 368):
        c.poly([(bx, 74), (bx + 6, 74), (bx + 6, 84)], (80, 54, 34)); c.line(bx, 74, bx + 6, 84, (110, 76, 48))
    for x in range(266, 372, 24):                                             # plates on the rail
        c.ellipse(x, 59, 9, 8, (150, 140, 128)); c.ellipse(x, 59, 8, 7, (226, 218, 200)); c.ellipse(x, 59, 5, 4.4, (200, 190, 172))
        c.ellipse(x - 1, 58, 4, 3.4, (214, 204, 188)); c.set(x - 5, 54, GLINT); c.set(x - 4, 53, GLINT)
        c.rect(x - 1, 64, x + 1, 65, (150, 140, 128))
    nwood(c, 240, 110, 383, 117, (136, 90, 54), 4)                            # table top + front edge
    c.rect(240, 118, 383, 121, (92, 60, 36)); c.rect(240, 118, 383, 118, (70, 44, 28)); c.rect(240, 121, 383, 121, (52, 34, 22))
    for lx in (250, 312, 374):                                                # trestle legs with stretcher
        cyl(c, lx, 122, lx + 7, 150, (90, 58, 36))
    c.rect(250, 134, 381, 136, (70, 46, 30)); c.rect(250, 134, 381, 134, (104, 70, 44))
    nwood(c, 256, 132, 383, 137, (116, 76, 46), 6)                            # bench in front
    for lx in (264, 326, 378):
        cyl(c, lx, 138, lx + 4, 151, (80, 52, 32))
    shade_floor(c, 240, 383, 151, h=3)
    for mx in (256, 292, 356):                                                # tankards
        cyl(c, mx, 98, mx + 10, 109, (176, 130, 76))
        c.rect(mx, 101, mx + 10, 102, (90, 90, 100)); c.rect(mx, 106, mx + 10, 107, (90, 90, 100)); c.rect(mx, 101, mx + 10, 101, (150, 150, 160))
        c.ellipse(mx + 5, 97, 6, 2.6, (250, 246, 232)); c.ellipse(mx + 4, 96, 3, 1.4, (255, 255, 250)); c.set(mx + 9, 99, (230, 220, 200))
        ring(c, mx + 12, 103.5, 3.4, (120, 86, 50), -1.6, 1.6)
    c.rect(318, 106, 330, 109, (180, 140, 60)); c.rect(318, 106, 330, 106, (230, 190, 90))
    candle(c, 324, 94, t, 1, 22)
    c.ellipse(278, 107, 11, 3.6, (150, 140, 128)); c.ellipse(278, 106, 10, 3, (226, 218, 200))  # bread on a board
    ball(c, 276, 102, 7, 4.4, (196, 130, 64)); c.line(272, 101, 274, 99, (240, 200, 130)); c.line(277, 101, 279, 99, (240, 200, 130))
    ball(c, 344, 104, 6, 4, (170, 90, 60)); c.ellipse(342, 102, 2, 1.2, (230, 160, 120))     # roast
    c.line(349, 101, 352, 97, (236, 228, 210), 2)


_redo(['big.longtable'], flipped(_longtable_n))


# ----------------------------------------------------------------------- beds (single / red / poster)
@native()
def _bed_n(c, t, kind, sheet):
    sr = ramp(C(sheet))
    if kind == 'poster':
        for px in (4, 120):
            cyl(c, px, 16, px + 6, 151, (86, 54, 38)); ball(c, px + 3, 13, 4.4, 4, (200, 160, 50))
            for my in range(40, 150, 26):
                c.rect(px, my, px + 6, my, (52, 32, 22)); c.rect(px, my + 1, px + 6, my + 1, (130, 90, 62))
        nwood(c, 0, 12, 131, 20, (120, 34, 50), 1)
        c.rect(0, 21, 131, 22, GOLD); c.rect(0, 21, 131, 21, (255, 230, 140))
        for x in range(4, 122):                                              # scalloped valance
            d = (x - 4) % 16
            c.rect(x, 23, x, 30 + int(5 * math.sin(d / 16 * math.pi)), (140, 40, 60) if d < 13 else (104, 26, 44))
        nfold(c, 10, 23, 26, 118, (130, 36, 56), 6, 0, 0, cond=lambda x, y: x - 10 < 16 - (y - 23) * .1)   # tied drape
        c.rect(10, 92, 22, 95, GOLD)
        nwood(c, 8, 78, 26, 127, (100, 62, 44), 2, horiz=False)                # headboard
        inset(c, 12, 86, 22, 116, (84, 52, 34), .3)
        mattress = (230, 224, 214)
    else:
        nwood(c, 4, 80, 19, 151, (120, 84, 56), 1, horiz=False)                # headboard
        c.ellipse(11.5, 80, 7.5, 4, (140, 100, 68)); c.rect(4, 80, 19, 81, (160, 116, 80))
        inset(c, 8, 88, 15, 120, (100, 68, 44), .3)
        mattress = (236, 232, 222)
    mr = ramp(mattress)
    c.rect(16, 110, 123, 127, mr[2]); c.rect(16, 110, 123, 110, mr[4]); c.rect(16, 127, 123, 127, mr[1])
    ball(c, 32, 106, 13, 6, (250, 250, 244))                                   # pillow
    c.line(22, 109, 42, 109, mr[1]); c.set(25, 102, GLINT)
    for y in range(112, 134):                                                  # blanket draped over the edge
        for x in range(44, 124):
            if y < 128 or x > 46 + (y - 128) * .4:
                v = (x - 44) / 80
                L = 2 + (y < 115) - (y >= 128)
                c.set(x, y, sr[max(0, min(4, int(L + .5)))])
    c.rect(44, 112, 123, 112, sr[4]); c.rect(44, 113, 44, 133, sr[3])
    for fx in (60, 82, 104):                                                    # soft folds
        for y in range(116, 128):
            xx = fx + 3 * math.sin((y - 116) / 12 * math.pi * .8)
            c.set(xx, y, sr[1]); c.set(xx - 1, y, sr[3])
    nwood(c, 16, 134, 123, 141, (96, 66, 44), 4)                               # frame
    for lx in (18, 116):
        cyl(c, lx, 142, lx + 5, 151, (70, 48, 32))
    shade_floor(c, 10, 128, 151, h=3)
    if kind != 'poster':                                                       # nightstand + lamp
        nwood(c, 104, 96, 135, 109, (130, 92, 60), 3); inset(c, 108, 101, 131, 107, (110, 76, 50), .3); c.rect(118, 104, 121, 104, GOLD)
        glow(c, 119, 80, 28, '#ffd890', .35)
        c.rect(117, 84, 119, 95, (90, 80, 70)); c.rect(112, 94, 125, 95, (90, 80, 70))
        c.poly([(108, 83), (127, 83), (123, 68), (112, 68)], (240, 220, 180)); c.line(112, 68, 108, 83, GLINT)
        c.line(123, 69, 126, 82, (210, 186, 146)); c.rect(108, 83, 127, 83, (220, 196, 150))


def b_bed2(c, t, kind='single', sheet=(110, 160, 210)):
    if kind in ('single', 'poster'):
        _bed_n(c, t, kind, sheet if kind == 'single' else (140, 40, 60))
    else:
        b_bed(c, t, kind, sheet)


_redo(['big.bed', 'big.bed.red', 'big.bed.poster', 'big.bed.hospital', 'big.bed.bunk'], b_bed2)


# ----------------------------------------------------------------------- sofa
@native()
def b_sofa_n(c, t, col=(110, 90, 140), pic=(120, 160, 140)):
    nwood(c, 32, 32, 75, 63, (64, 50, 40), 1)                                 # framed landscape
    c.rect(36, 36, 71, 59, pic); vgrad(c, 36, 48, [hi(pic, .45), hi(pic, .15)], 36, 71)
    ball(c, 52, 45, 5, 4, (244, 214, 130))
    c.poly([(36, 59), (48, 47), (58, 55), (64, 50), (71, 57), (71, 59)], dk(pic, .3)); c.poly([(36, 59), (48, 47), (52, 59)], dk(pic, .45))
    c.rect(36, 36, 71, 36, INK); c.rect(36, 36, 36, 59, INK)
    r = ramp(C(col))
    for x0 in (8, 37, 66):                                                    # back cushions (rounded, lit top-left)
        for y in range(98, 126):
            for x in range(x0, x0 + 28):
                nx, ny = (x - x0 - 14) / 14, (y - 112) / 14
                d = max(abs(nx), abs(ny)) ** 3
                if d <= 1:
                    L = 2.2 - nx * .7 - ny * .9 - d * 1.2
                    c.set(x, y, r[max(0, min(4, int(L + .5)))])
        c.set(x0 + 14, 110, r[0]); c.set(x0 + 13, 109, r[3])                    # button
    for x0 in (6, 52):                                                        # seat cushions
        nbox(c, x0, 124, x0 + 45, 133, col)
        c.rect(x0 + 2, 125, x0 + 43, 125, r[4])
    c.rect(4, 134, 99, 143, r[1]); c.rect(4, 134, 99, 134, r[2]); c.rect(4, 143, 99, 143, r[0])
    for ax in (0, 92):                                                        # rolled arms
        cyl(c, ax, 112, ax + 11, 143, col)
        ball(c, ax + 5.5, 112, 6, 5, col)
    for lx in (8, 92):
        c.rect(lx, 144, lx + 4, 151, (60, 44, 30)); c.rect(lx, 144, lx, 151, (100, 76, 52))
    shade_floor(c, 0, 104, 151, h=3)
    nbox(c, 24, 108, 39, 122, (230, 180, 90)); c.line(26, 110, 37, 120, (200, 150, 70))   # throw pillow
    glow(c, 117, 64, 48 + t % 2 * 2, '#ffd890', .45)                          # floor lamp
    c.poly([(104, 72), (131, 72), (125, 56), (110, 56)], (240, 220, 180)); c.line(110, 56, 104, 72, GLINT)
    c.line(125, 57, 130, 71, (210, 186, 146)); c.rect(104, 72, 131, 73, (214, 190, 150))
    cyl(c, 116, 74, 118, 147, (90, 86, 80)); c.ellipse(117, 149, 9, 2.4, (60, 56, 50)); c.ellipse(116, 148, 6, 1.2, (110, 106, 100))


_redo(['big.sofa', 'big.sofa.green', 'big.sofa.leather'], b_sofa_n)


# ----------------------------------------------------------------------- vending machines
@native()
def b_vending_n(c, t, cols=((200, 50, 60), (50, 110, 190))):
    for i, x0 in enumerate((8, 68)):
        col = cols[i]; r = ramp(C(col))
        glow(c, x0 + 22, 76, 40, hi(col, .5), .22)
        nbox(c, x0, 36, x0 + 51, 151, col)
        c.rect(x0 + 2, 38, x0 + 49, 44, r[1]); c.rect(x0 + 4, 39, x0 + 34, 42, GLINT); c.rect(x0 + 4, 42, x0 + 34, 42, (220, 220, 230))
        c.rect(x0 + 3, 46, x0 + 36, 112, INK); c.rect(x0 + 4, 47, x0 + 35, 111, (24, 28, 40))          # glass front
        for row, y in enumerate(range(50, 108, 15)):
            for k, x in enumerate(range(x0 + 7, x0 + 34, 7)):
                cc = ((240, 200, 60), (120, 220, 140), (236, 236, 240), (255, 120, 60))[(k + row + i) % 4]
                cyl(c, x, y, x + 4, y + 10, cc)
                c.rect(x, y, x + 4, y, hi(cc, .6))
            c.rect(x0 + 4, y + 11, x0 + 35, y + 12, (90, 96, 112)); c.rect(x0 + 4, y + 11, x0 + 35, y + 11, (150, 156, 170))
            for x in range(x0 + 8, x0 + 34, 7):
                c.set(x + 1, y + 13, (230, 230, 240))
        for k in range(5):                                                     # glass reflection band
            if k in (1, 3):
                for yy in range(48, 111, 1):
                    xx = x0 + 22 + k - (yy - 48) * 14 / 62
                    _t = c.get(int(xx), yy)
                    c.set(xx, yy, mix(_t, (210, 225, 255), .22 if k == 1 else .12))
        nbox(c, x0 + 39, 52, x0 + 47, 82, (34, 34, 42))                        # coin / keypad panel
        c.rect(x0 + 41, 55, x0 + 45, 58, (120, 255, 140) if (t + i) % 2 else (40, 110, 60))
        for ky in range(62, 80, 4):
            for kx in (x0 + 41, x0 + 44):
                c.rect(kx, ky, kx + 1, ky + 1, (170, 170, 180)); c.set(kx + 1, ky + 1, (90, 90, 100))
        c.rect(x0 + 6, 120, x0 + 36, 135, INK); c.rect(x0 + 7, 121, x0 + 35, 134, (14, 14, 20))         # pickup bay
        c.rect(x0 + 7, 121, x0 + 35, 122, (60, 60, 72)); c.rect(x0 + 7, 134, x0 + 35, 134, r[3])
        c.rect(x0 + 2, 148, x0 + 49, 151, r[0])
    shade_floor(c, 4, 124, 151, h=3)


_redo(['big.vending', 'big.vending.neon'], b_vending_n)


# ----------------------------------------------------------------------- market stall
@native()
def s_stall_n(c, t, x=0, y=91, a=(200, 60, 60), b=(236, 230, 220)):
    X, Y = 2 * x, 2 * y
    for px in (X + 4, X + 64):
        cyl(c, px, Y - 76, px + 4, Y, (110, 76, 50))
    ra, rb = _tones(a), _tones(b)
    for xx in range(X, X + 72):                                               # striped awning: lit slope, shaded fall
        on = (xx - X) // 8 % 2
        r = ra if on else rb
        u = (xx - X) % 8
        for yy in range(Y - 92, Y - 72):
            if yy < Y - 79:
                L = 3 if yy < Y - 89 else 2
            else:
                L = 1 if yy > Y - 76 else 2
            if u == 0 and r is rb:
                L -= 1
            c.set(xx, yy, r[max(0, min(4, L))])
        if 1 <= u <= 6:                                                       # scalloped hem
            for yy in range(Y - 72, Y - 72 + int(3 * math.sin(u / 7 * math.pi)) + 1):
                c.set(xx, yy, r[1])
    c.rect(X, Y - 93, X + 71, Y - 93, ra[0] if a != K1 else K3)
    nwood(c, X, Y - 32, X + 71, Y - 25, (136, 94, 58), 2)                      # counter
    nwood(c, X + 4, Y - 24, X + 67, Y, (88, 58, 40), 3, horiz=False)
    for k in range(X + 12, X + 67, 12):
        c.rect(k, Y - 23, k, Y - 1, (60, 40, 28))
    fr = ((220, 70, 50), (240, 190, 60), (110, 170, 70), (230, 130, 50), (150, 80, 170))
    for i, gx in enumerate(range(X + 8, X + 66, 12)):                         # baskets of produce
        c.ellipse(gx + 4, Y - 33, 7, 3, (150, 110, 60)); c.rect(gx - 3, Y - 33, gx + 11, Y - 32, (120, 84, 44))
        for k, (dx, dy) in enumerate(((0, 0), (5, 0), (2.5, -4), (8, -1), (-2, -2))):
            if k < 4:
                ball(c, gx + dx, Y - 37 + dy, 3, 3, fr[(i + k // 3) % 5])
                c.set(gx + dx - 1, Y - 39 + dy, GLINT)
    for gx in (X + 18, X + 42):                                                # hanging gourds / garlic
        c.line(gx, Y - 71, gx, Y - 62, (70, 50, 36))
        ball(c, gx, Y - 56, 4, 6, (210, 180, 100)); c.set(gx - 2, Y - 59, GLINT)
    shade_floor(c, X, X + 72, Y, h=3)


_redo([k for k in KIT if k.startswith('side.stall')], s_stall_n)


# ----------------------------------------------------------------------- tent
@native()
def s_tent_n(c, t, x=0, y=91, col=(170, 150, 112)):
    X, Y = 2 * x, 2 * y
    r = ramp(C(col)); A = (X + 35, Y - 56)
    for yy in range(Y - 56, Y + 1):                                           # canvas: lit left slope, shaded right
        f = (yy - A[1]) / 56
        for xx in range(int(A[0] - 35 * f), int(A[0] + 35 * f) + 1):
            u = (xx - A[0]) / max(1, 35 * f)
            L = 3 if u < -.55 else 2 if u < 0 else 1
            if abs((xx - A[0]) - 12 * f) < .6 or abs((xx - A[0]) + 12 * f) < .6 or abs((xx - A[0]) + 24 * f) < .6:
                L -= 1                                                         # seams
            if (yy - A[1]) % 14 == 13 and u < 0:
                L -= 1
            c.set(xx, yy, r[max(0, min(4, L))])
    c.poly([(X + 23, Y), (X + 47, Y), (X + 35, Y - 32)], (40, 34, 40)); c.poly([(X + 35, Y), (X + 47, Y), (X + 35, Y - 32)], (26, 22, 28))
    glow(c, X + 35, Y - 8, 14, '#ffb060', .25)
    c.poly([(X + 18, Y), (X + 26, Y), (X + 34, Y - 28)], r[3]); c.line(X + 18, Y, X + 33, Y - 27, r[4])  # tied flap
    c.line(X + 22, Y - 14, X + 27, Y - 14, (120, 86, 50))
    c.line(A[0], A[1], X, Y, r[4]); c.line(A[0] + 1, A[1] + 1, X + 70, Y, r[0])
    c.line(X - 6, Y, X + 8, Y - 18, (210, 200, 170)); c.line(X + 70, Y, X + 60, Y - 14, (210, 200, 170))
    for px in (X - 7, X + 71):
        c.rect(px, Y - 3, px + 1, Y, (90, 66, 44))
    cyl(c, X + 34, Y - 68, X + 36, Y - 54, (96, 66, 44))
    s = SW[t] * 1.5
    c.poly([(X + 37, Y - 68), (X + 54 + s, Y - 63), (X + 37, Y - 57)], K1); c.line(X + 37, Y - 58, X + 53 + s, Y - 63, K3)
    shade_floor(c, X - 4, X + 74, Y, h=3)


_redo(['side.tent'], s_tent_n)


# ----------------------------------------------------------------------- torii (mid structure + near frame)
def _torii(c, x0, x1, top, base, col, pw=12):
    """Native torii: tapered pillars (cylinder ramp) on stone footings, kasagi with upswept ends (dark cap over a
    lit lip), shimaki, nuki tie-beam through the pillars, centre gakuzuka strut."""
    r = _tones(col); cx = (x0 + x1) / 2
    for px in (x0 + 12, x1 - 12 - pw):
        cyl(c, px, top + 8, px + pw, base, col)
        nbox(c, px - 3, base - 8, px + pw + 3, base, (70, 66, 70))
    for x in range(x0 - 6, x1 + 7):                                            # kasagi
        lift = max(0., abs(x - cx) - (x1 - x0) * .42) ** 1.5 * .1
        yt = top - lift
        c.rect(x, yt, x, yt + 5, (40, 30, 34)); c.set(x, yt, (90, 76, 80)); c.set(x, yt + 1, (60, 48, 52))
        c.rect(x, yt + 6, x, yt + 9, r[2]); c.set(x, yt + 6, r[4]); c.set(x, yt + 9, r[0])
    c.rect(x0 + 4, top + 10, x1 - 4, top + 14, r[1]); c.rect(x0 + 4, top + 10, x1 - 4, top + 10, r[3])
    ny = top + 30
    c.rect(x0 + 2, ny, x1 - 2, ny + 6, r[2]); c.rect(x0 + 2, ny, x1 - 2, ny, r[4]); c.rect(x0 + 2, ny + 1, x1 - 2, ny + 1, r[3])
    c.rect(x0 + 2, ny + 6, x1 - 2, ny + 6, r[0]); c.rect(x0 + 2, ny + 1, x0 + 2, ny + 6, r[3])
    c.rect(cx - 2, top + 15, cx + 2, ny - 1, r[1]); c.rect(cx - 2, top + 15, cx - 2, ny - 1, r[3])


@native()
def m_torii_n(c, t, col=(190, 44, 40)):
    _torii(c, 72, 314, 32, 151, col, 12)
    _torii(c, 120, 266, 64, 151, col, 10)
    nbox(c, 178, 38, 205, 62, K1); c.rect(205, 39, 205, 62, K3); c.rect(179, 62, 205, 62, K3)        # faction plaque
    c.rect(178, 38, 205, 38, K2); c.rect(189, 42, 194, 58, K2); c.rect(184, 48, 199, 51, K2); c.rect(183, 41, 200, 41, INK)
    for i in range(6):                                                          # stepping stones
        sx = 136 + i * 20
        c.ellipse(sx + 8, 147 + (i % 2) * 2, 9, 3.4, (128, 122, 116)); c.ellipse(sx + 7, 146 + (i % 2) * 2, 7, 2, (170, 164, 156))


_redo(['mid.torii', 'mid.torii.stone'], m_torii_n)


@native()
def _gate_torii(c, t, col):
    _torii(c, -4, 388, 8, 179, col, 16)
    nbox(c, 176, 24, 209, 46, K1); c.rect(209, 25, 209, 46, K3); c.rect(177, 46, 209, 46, K3)
    c.rect(176, 24, 209, 24, K2); c.rect(189, 28, 195, 42, K2); c.rect(182, 33, 202, 36, K2)


def f_gate2(c, t, col=(190, 44, 40), kind='torii'):
    if kind == 'torii':
        _gate_torii(c, t, col)
    else:
        f_gate(c, t, col, kind)


_redo(['frame.gate.torii', 'frame.gate.paifang', 'frame.gate.iron'], f_gate2)


# ----------------------------------------------------------------------- statue niches: stone knight / robed figure
@native()
def _niche_fig(c, t, col, kind):
    if kind == 'knight':
        knight(c, 33, 132, t, dk(col, .25), True, col)
    else:
        _statue_guard(c, t, 17, 66, col)


def niche2(c, t, col=(186, 180, 170), dark=(30, 22, 30), kind='knight'):
    b_statue_niche(c, t, col, dark, 'empty' if kind in ('knight', 'robed') else kind)
    if kind in ('knight', 'robed'):
        _niche_fig(c, t, col, kind)


_redo(['big.niche.knight', 'big.niche.robed', 'big.niche.winged'], niche2)
