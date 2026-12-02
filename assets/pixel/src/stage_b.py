"""Theatre backdrops, part B: 13 locations drawn by hand at 384x192 (4x the original 96x48; the 192x96 pass is
composition reference only). Same contract as stage.py: one function per location id, t = loop frame 0-3,
returns a 384x192 Canvas. Floor line (cast feet) at y 180 (stage.FLOOR_Y). The cast band x 72..312 / y 120..191
holds floor detail only: centre props (altar, throne, DJ booth) sit on the back wall above y ~118.
Light comes from the upper-left unless a scene has its own source. Every loop is fitted to <= 250 colours
(bg.fit_palette). The lead merges STAGES_B into stage.STAGES. Self-contained: only bg.py / lib.py helpers are
imported, so this file never depends on stage.py's import order."""
import functools, math, random
from lib import ramp, mix
from bg import BW, BH, C, new, grad, glow, vignette, ell, sphere, fit_palette

W, H = BW, BH
FY = 180                     # cast feet (stage.FLOOR_Y)
PP = (0, 1, 2, 1)            # ping-pong steps -> seamless 4-frame loops
SW = (0, 1, 0, -1)           # sway steps
DARK = (10, 8, 18)
WARM = (255, 246, 226)


def _fit(fn):
    """Render the 4 frames once, fit them to one <=250 colour palette (bg.fit_palette), hand out copies."""
    raw = functools.lru_cache(maxsize=None)(fn)

    @functools.wraps(fn)
    def run(t):
        return fit_palette(raw, t % 4, 250).copy()
    return run


# ======================================================================= local helpers (384x192 space)
def n2(x, y, seed=0):
    h = (int(x) * 374761393 + int(y) * 668265263 + int(seed) * 2246822519) & 0xffffffff
    h = ((h ^ (h >> 13)) * 1274126177) & 0xffffffff
    return (h ^ (h >> 16)) / 0xffffffff


def vn2(x, y, s, seed=0):
    fx, fy = x / s, y / s
    ix, iy = math.floor(fx), math.floor(fy)
    u, v = fx - ix, fy - iy
    u, v = u * u * (3 - 2 * u), v * v * (3 - 2 * v)
    a, b = n2(ix, iy, seed), n2(ix + 1, iy, seed)
    cc, d = n2(ix, iy + 1, seed), n2(ix + 1, iy + 1, seed)
    return (a * (1 - u) + b * u) * (1 - v) + (cc * (1 - u) + d * u) * v


def tint(c, x, y, col, k, steps=8):
    """Blend toward col by k, posterised to `steps` levels (keeps the palette small, no dither)."""
    p = c.get(x, y)
    if p is not None:
        lv = round(max(0., min(1., k)) * steps)
        if lv:
            c.set(x, y, mix(p, C(col), lv / steps))


def trect(c, x0, y0, x1, y1, col, k, steps=8):
    for y in range(int(y0), int(y1) + 1):
        for x in range(int(x0), int(x1) + 1):
            tint(c, x, y, col, k, steps)


def _wob(x, y, cx, cy, r, ry, seed, amt=.24):
    """Angle-periodic edge wobble for light pools: 1 +- amt, smooth around the full circle (no seam)."""
    a = math.atan2((y - cy) / ry, (x - cx) / r)
    return 1 + (vn2(math.cos(a) * 2.2 + 40, math.sin(a) * 2.2 + 40, 1, seed + 31) - .5) * amt \
             + (vn2(math.cos(a) * 6 + 80, math.sin(a) * 6 + 80, 1, seed + 37) - .5) * amt * .35


def halo(c, cx, cy, r, col, k=.6, ry=None, rings=3, seed=0, cond=None):
    """Hand-style light pool: 2-3 flat tone rings with irregular, light-shaped edges. No smooth radial ramp, so
    the palette fit can never posterise it into a target pattern. Tints only pixels already painted."""
    col = C(col); ry = ry or r
    fr = (1., .62, .32)[-rings:] if rings < 3 else (1., .62, .32)
    ks = [k * w for w in ((.2, .42, .66) if rings == 3 else (.24, .52))]
    cache = {}
    for y in range(max(0, int(cy - ry * 1.2)), min(c.h, int(cy + ry * 1.2) + 1)):
        for x in range(max(0, int(cx - r * 1.2)), min(c.w, int(cx + r * 1.2) + 1)):
            p = c.px[y][x]
            if p is None or (cond is not None and not cond(x, y)):
                continue
            d = math.hypot((x - cx) / r, (y - cy) / ry) / _wob(x, y, cx, cy, r, ry, seed)
            lv = sum(d < f for f in fr)
            if lv:
                key = (p, lv)
                if key not in cache:
                    cache[key] = mix(p, col, min(.85, ks[lv - 1]))
                c.px[y][x] = cache[key]


def glow(c, cx, cy, r, col, k=.6, ry=None, steps=24):
    """Local override of bg.glow (same signature): every light pool in this file is a 3-ring hand-edged halo."""
    halo(c, cx, cy, r, col, k, ry, 3 if r > 30 else 2, seed=int(cx * 7 + cy * 3))


def vignette(c, k=.45, snap=10):
    """Local override of bg.vignette (same signature): two flat, wobbly-edged corner shades, no fine ramp
    (a 20-step ramp turns into visible rings after the palette fit). Darkened colours snap to existing ones."""
    pal = list({p for row in c.px for p in row if p is not None}); cache = {}
    for y in range(c.h):
        for x in range(c.w):
            p = c.px[y][x]
            if p is None:
                continue
            d = math.hypot((x - c.w / 2) / (c.w / 2), (y - c.h / 2) / (c.h / 2 * 1.2))
            d /= _wob(x, y, c.w / 2, c.h / 2, c.w / 2, c.h / 2, 5, .14)
            lv = (d > .98) + (d > 1.16)
            if lv:
                m = mix(p, (6, 4, 12), k * (.22, .45)[lv - 1])
                if m not in cache:
                    b = min(pal, key=lambda q: sum((q[i] - m[i]) ** 2 for i in range(3)))
                    cache[m] = b if sum((b[i] - m[i]) ** 2 for i in range(3)) <= snap * snap * 3 else m
                c.px[y][x] = cache[m]


def hline(c, x0, x1, y, col):
    c.rect(x0, y, x1, y, col)


def vline(c, x, y0, y1, col):
    c.rect(x, y0, x, y1, col)


def frame_box(c, x0, y0, x1, y1, hi, lo):
    """1-px bevel: lit top/left, shadowed bottom/right."""
    hline(c, x0, x1, y0, hi); vline(c, x0, y0, y1, hi)
    hline(c, x0 + 1, x1, y1, lo); vline(c, x1, y0 + 1, y1, lo)


def slab(c, x0, y0, x1, y1, rp, outline=True):
    """Bevelled block from a 5-tone ramp: face rp[2], 1-px lit top + left, shadow bottom + right, dark outline."""
    c.rect(x0, y0, x1, y1, rp[2])
    hline(c, x0, x1, y0, rp[4]); hline(c, x0, x1, y0 + 1, rp[3]); vline(c, x0, y0, y1, rp[3])
    hline(c, x0, x1, y1, rp[1]); vline(c, x1, y0 + 1, y1, rp[1])
    if outline:
        hline(c, x0, x1, y1 + 1, rp[0]); vline(c, x1 + 1, y0, y1 + 1, rp[0])


def column(c, x0, x1, y0, y1, rp, flute=4, light=.28):
    """Fluted column lit from `light` (0 left .. 1 right): banded ramp, fluting grooves with a lit lip."""
    w = x1 - x0 + 1
    for x in range(x0, x1 + 1):
        f = (x - x0 + .5) / w
        k = 1 - abs(f - light) * 2.3
        i = 4 if k > .8 else 3 if k > .45 else 2 if k > -.15 else 1 if k > -.8 else 0
        if flute and 1 < x - x0 < w - 2 and (x - x0) % flute == 0:
            i = max(0, i - 1)
        elif flute and 1 < x - x0 < w - 2 and (x - x0) % flute == 1 and i < 4:
            i = min(4, i + 1) if f < light + .3 else i
        vline(c, x, y0, y1, rp[i])
    vline(c, x1, y0, y1, rp[0])


def beam(c, top, bot, y0, y1, col, k=.18):
    """Light shaft (xl, xr) at y0 -> (xl, xr) at y1, fading down, soft 3-px edges, posterised (no dither)."""
    for y in range(int(y0), int(y1) + 1):
        f = (y - y0) / max(1, y1 - y0)
        xl = top[0] + (bot[0] - top[0]) * f
        xr = top[1] + (bot[1] - top[1]) * f
        for x in range(int(xl), int(xr) + 1):
            e = min(x - xl, xr - x)
            tint(c, x, y, col, k * (1 - f * .5) * min(1, (e + 1) / 4), 12)


def flame(c, x, y, t, seed=0, s=1.):
    """Teardrop flame standing on (x, y): red skin, orange body, yellow core, white-hot root; tip sways."""
    ph = (t + seed) % 4
    h = int(((12, 15, 13, 17)[ph]) * s)
    w0 = 4.2 * s
    sway = SW[ph] * 2.5 * s
    for i in range(h):
        f = i / h
        hw = w0 * (1 - f) ** .8 * (.75 + f * 1.8 if f < .14 else 1)
        cx = x + sway * f * f
        yy = y - i
        hline(c, round(cx - hw), round(cx + hw), yy, (214, 72, 34))
        if f < .82:
            hline(c, round(cx - hw * .62), round(cx + hw * .62), yy, (255, 150, 52))
        if f < .5:
            hline(c, round(cx - hw * .28), round(cx + hw * .28), yy, (255, 226, 140))
    vline(c, x, y - 3, y - 1, (255, 250, 222))
    if ph % 2:
        c.set(x + sway + 1, y - h - 3, (255, 160, 60)); c.set(x + sway + 1, y - h - 4, (226, 90, 40))


def torch(c, x, y, t, seed=0, r=44):
    """Wall torch: flame base at (x, y), iron cup, wooden haft, wall bracket."""
    glow(c, x, y - 10, r + (t + seed) % 2 * 3, '#ffa040', .5)
    iron = ramp('#4a3c34')
    c.rect(x - 6, y, x + 6, y + 3, iron[2]); hline(c, x - 6, x + 6, y, iron[4]); hline(c, x - 5, x + 5, y + 3, iron[0])
    for px_ in (-7, -3, 3, 7):
        vline(c, x + px_, y - 4, y, iron[3] if px_ < 0 else iron[1])
    wd = ramp('#6c4628')
    c.rect(x - 2, y + 4, x + 2, y + 20, wd[2]); vline(c, x - 2, y + 4, y + 20, wd[3]); vline(c, x + 2, y + 4, y + 20, wd[0])
    c.rect(x - 5, y + 11, x + 5, y + 14, iron[2]); hline(c, x - 5, x + 5, y + 11, iron[4]); hline(c, x - 4, x + 5, y + 14, iron[0])
    c.rect(x - 3, y + 14, x + 3, y + 16, iron[1])
    hline(c, x - 4, x + 4, y - 1, (44, 30, 22))
    flame(c, x, y - 2, t, seed)


def candle(c, x, y, t, seed=0, h=10, r=18):
    """Candle with its top at y: wax column, drip, wick, flickering flame + halo."""
    glow(c, x, y - 6, r, '#ffc060', .45)
    wax = ramp('#e8dcc0')
    c.rect(x - 2, y, x + 2, y + h, wax[2]); vline(c, x - 2, y, y + h, wax[4]); vline(c, x + 2, y + 1, y + h, wax[1])
    hline(c, x - 2, x + 1, y, wax[3]); vline(c, x + 1, y + 1, y + 4, wax[3])
    c.set(x, y - 1, (60, 44, 34))
    ph = (t + seed) % 4
    fx = x + (SW[ph] if ph % 2 else 0)
    vline(c, fx, y - 7, y - 6, (255, 168, 70)); c.rect(x - 1, y - 5, x + 1, y - 3, (255, 200, 100))
    vline(c, x, y - 4, y - 2, (255, 248, 200))


def smoke(c, x, y, t, n=7, col=(220, 220, 226), k=.45, spread=5., step=12, r0=3.):
    """Rising smoke ribbon: a wavy strand that widens and fades with height, a lighter core; the wave phase
    advances a quarter turn per frame (seamless loop). Length = n * step."""
    L = n * step
    for i in range(L):
        f = i / L
        yy = y - i
        cx = x + math.sin(i * .11 - t * math.pi / 2) * spread * (.3 + f * 1.4) + f * spread
        hw = r0 * .5 + f * r0 * 1.6
        a = k * (1 - f) ** 1.2
        for xx in range(int(cx - hw - 1), int(cx + hw) + 2):
            d = abs(xx - cx) / max(.6, hw)
            if d < 1:
                tint(c, xx, yy, col, a * (1 - d * d * .7), 5)


def motes(c, t, n, seed, x0, x1, y0, y1, col=(255, 240, 200), k=.6):
    r = random.Random(seed)
    for i in range(n):
        x = r.randint(x0, x1) + SW[(t + i) % 4] * 3; y = r.randint(y0, y1) - PP[(t + i) % 4] * 3
        tint(c, x, y, col, k)
        if i % 3 == 0:
            tint(c, x + 1, y, col, k * .5); tint(c, x, y + 1, col, k * .4)


def cloud(c, cx, cy, rx, col, shade, rim=None, seed=0):
    """Cumulus from lobes: flat body, shaded belly (2 bands), lit upper-left rim; no dither."""
    col, shade = C(col), C(shade)
    lit = C(rim) if rim else mix(col, (255, 255, 250), .6)
    r = random.Random(seed)
    lobes = [(cx, cy, rx, rx * .26)]
    for i in range(5):
        f = (i + .5) / 5 - .5
        lobes.append((cx + f * rx * 1.5, cy - rx * (.14 + .14 * (1 - abs(f) * 2)) + r.uniform(-1, 1),
                      rx * r.uniform(.28, .4), rx * r.uniform(.2, .3)))
    def inside(x, y):
        return any(((x - px) / pr) ** 2 + ((y - py) / pq) ** 2 <= 1 for px, py, pr, pq in lobes)
    for y in range(int(cy - rx * .8), int(cy + rx * .35) + 2):
        for x in range(int(cx - rx * 1.3), int(cx + rx * 1.3) + 2):
            if not inside(x, y):
                continue
            k = col
            if y > cy + rx * .02:
                k = shade if y > cy + rx * .14 else mix(col, shade, .5)
            if not inside(x, y - 1) or not inside(x - 1, y - 1):
                k = lit
            elif not inside(x, y - 2) and x < cx:
                k = mix(lit, col, .5)
            c.set(x, y, k)


def bird(c, x, y, t, col, span=10):
    """Soaring bird seen from below: body, small head, broad wings thick at the root with fingered tips;
    wings lift on odd frames."""
    up = t % 2
    col = C(col); hi = mix(col, (255, 240, 220), .25)
    c.rect(x - 2, y, x + 2, y + 2, col); c.set(x, y - 1, col); c.rect(x - 1, y + 3, x + 1, y + 3, col)   # body, head, tail
    for i in range(1, span + 1):
        f = i / span
        dy = -(f ** 1.3) * span * .38 if up else math.sin(f * 2.4) * span * .1 - f * span * .05
        th = 3 if f < .45 else 2 if f < .8 else 1
        for sgn in (-1, 1):
            xx = x + sgn * (2 + i)
            for k in range(th):
                c.set(xx, y + dy + k, col)
            if f < .7:
                c.set(xx, y + dy, hi if sgn < 0 else col)               # lit leading edge
            if f > .82 and i % 2 == 0:
                c.set(xx, y + dy - 1 + (0 if up else 1), col)           # primaries splay


def floor_tiles(c, y0, y1, a, b, seam, k=6, vy=None, rows=3, fade=DARK, fk=.35, seed=0, lip=(255, 244, 230), gloss=0.):
    """Tile floor in one-point perspective (vanishing point (W/2, vy)): per-tile tone, 1-px seams with a lit lip,
    optional gloss streak (polished stone). k = tiles across per unit depth, rows = depth scale."""
    a, b, seam = C(a), C(b), C(seam)
    vy = y0 - 56 if vy is None else vy
    cx = W / 2
    for y in range(y0, y1 + 1):
        d = y - vy
        du, dv = k / d, rows * 160 / d / d
        v = rows * 160 / d
        iv = math.floor(v); fv = v - iv
        fdk = fk * (1 - (y - y0) / max(1, y1 - y0)) ** 1.4
        for x in range(W):
            u = (x - cx) / d * k
            iu = math.floor(u); fu = u - iu
            col = a if (iu + iv) % 2 else b
            col = mix(col, (0, 0, 0), round(n2(iu, iv, seed + 3) * 3) / 3 * .08)
            if fu < du or fv < dv:
                col = seam
            elif fu < du * 2.2 or fv < dv * 2.2:
                col = mix(col, lip, .14)
            elif gloss and abs(((x - cx) / d * 2.2 + (y - y0) * .02) % 1 - .5) < .07:
                col = mix(col, (255, 255, 255), gloss)
            if fdk > 0:
                col = mix(col, fade, round(fdk * 6) / 6)
            c.set(x, y, col)


def floor_planks(c, y0, y1, a, b, seam, k=8, vy=None, rows=3, fade=DARK, fk=.35, seed=0):
    """Plank floor in one-point perspective: long boards with staggered butt joints, grain streaks, knots."""
    a, b, seam = C(a), C(b), C(seam)
    vy = y0 - 56 if vy is None else vy
    cx = W / 2
    for y in range(y0, y1 + 1):
        d = y - vy
        du = k / d
        fdk = fk * (1 - (y - y0) / max(1, y1 - y0)) ** 1.4
        for x in range(W):
            u = (x - cx) / d * k
            iu = math.floor(u); fu = u - iu
            v = rows * 160 / d / 2 + n2(iu, 1, seed) * 3
            iv = math.floor(v); fv = v - iv
            dv = rows * 80 / d / d
            col = a if n2(iu, iv, seed) < .5 else b
            if fu < du or fv < dv:
                col = seam
            else:
                g = math.sin(fu * 19 + n2(iu, iv, seed + 4) * 6 + v * 2.2)
                if g > .82:
                    col = mix(col, seam, .3)
                elif fu < du * 2.3:
                    col = mix(col, (255, 236, 200), .12)
                if n2(iu, iv, seed + 5) < .06 and abs(fu - .5) < du * 1.6 and abs(fv - .4) < dv * 1.6:
                    col = mix(col, seam, .65)
            if fdk > 0:
                col = mix(col, fade, round(fdk * 6) / 6)
            c.set(x, y, col)


def _poly_mask(pts):
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    m = set()
    n = len(pts)
    for y in range(int(min(ys)), int(max(ys)) + 1):
        yc = y + .5; xs_ = []
        for i in range(n):
            (x0, y0), (x1, y1) = pts[i], pts[(i + 1) % n]
            if (y0 <= yc) != (y1 <= yc):
                xs_.append(x0 + (yc - y0) * (x1 - x0) / (y1 - y0))
        xs_.sort()
        for j in range(0, len(xs_) - 1, 2):
            for x in range(math.ceil(xs_[j] - .5), math.floor(xs_[j + 1] - .5) + 1):
                m.add((x, y))
    return m


def fill_mask(c, m, col):
    for (x, y) in m:
        c.set(x, y, col)


def shade_mask(c, m, rp, light=(-1, -1), base=2):
    """Flat fill rp[base] + lit rim on the light side, shadow rim on the far side, 1-px dark outline below-right."""
    lx, ly = light
    for (x, y) in m:
        col = rp[base]
        if (x + lx, y + ly) not in m or (x + lx, y) not in m:
            col = rp[min(4, base + 2)]
        elif (x + 2 * lx, y + 2 * ly) not in m:
            col = rp[min(4, base + 1)]
        elif (x - lx, y - ly) not in m or (x - lx, y) not in m:
            col = rp[max(0, base - 2)]
        elif (x - 2 * lx, y - 2 * ly) not in m:
            col = rp[max(0, base - 1)]
        c.set(x, y, col)


def shimmer(c, y0, y1, t):
    """Heat haze: shift alternate rows by +-1 px (edge pixels clamp, no wrap)."""
    for y in range(y0, y1 + 1):
        s = SW[(t + y // 3) % 4]
        if s and y % 3 != 2:
            row = c.px[y]
            c.px[y] = row[s:] + [row[-1]] * s if s > 0 else [row[0]] * -s + row[:s]


# ======================================================================= desert
SAND = [(150, 86, 58), (192, 120, 76), (226, 164, 102), (240, 194, 134), (250, 222, 172)]    # warm, not olive
STONE = [(124, 86, 72), (172, 130, 100), (214, 180, 138), (236, 212, 172), (250, 238, 208)]
ROCK = [(100, 66, 56), (142, 100, 78), (182, 142, 108), (212, 178, 138), (236, 212, 176)]
SAND2 =[(140, 78, 52), (182, 110, 70), (222, 158, 98), (238, 190, 128), (250, 218, 166)]
def _dune2(c, px, py, base, wl, wr, rp, seed, haze=None, hk=0., ripples=3):
    """Curved dune: S-shaped windward rise to a sharp crest at (px, py), steep slip face to the right. The crest
    (brink) line runs from the peak down-right as an S curve; the lit face left of it steps through a 4-tone
    ramp following the form (bright along the brink, mid, then shade toward the windward foot), the slip face
    right of it is core shadow -> shadow -> reflected light. A few sparse curved ripple arcs follow the form."""
    rp = [mix(p, C(haze), hk) for p in rp] if haze else rp
    Hh = base - py
    tops = {}
    for x in range(max(0, int(px - wl)), min(W, int(px + wr) + 1)):
        if x <= px:
            u = (x - (px - wl)) / wl
            g = u * u * (3 - 2 * u)                                       # S-shaped windward rise
            g = g ** .8
        else:
            v = (x - px) / wr
            g = 1 - v ** 1.25 * (1.1 - .1 * v)                            # rounded shoulder, then the slip face
        tops[x] = base - Hh * g
    def brink(y):
        f = max(0., min(1., (y - py) / Hh))
        return px + wr * (.04 * f + .26 * f * f) + math.sin(f * math.pi) * wr * .1 * (1 if seed % 2 else -1)
    for x, ty in tops.items():
        top = int(round(ty))
        for y in range(top, base + 1):
            bx = brink(y)
            g = (y - ty) / max(1., base - ty)                             # 0 at the surface edge, 1 at the foot
            if x < bx:
                e = (bx - x) / (wl * .9)
                v = e * .7 + g * .5
                col = rp[4] if v < .1 else rp[3] if v < .42 else mix(rp[3], rp[2], .5) if v < .7 else rp[2]
            else:
                e = x - bx
                col = rp[0] if e < 2 + g * 2 else rp[1] if e < wr * .4 + g * 6 else mix(rp[1], rp[2], .5)
            if y == top:
                col = rp[4] if x < bx else mix(rp[1], rp[2], .5)
            c.set(x, y, col)
    r = random.Random(seed + 40)
    for k in range(ripples):                                              # sparse ripple arcs across the lit face
        f0 = .25 + k * .55 / max(1, ripples)
        y0 = py + Hh * f0; x0 = brink(y0) - 3 - r.randint(0, 4)
        L = r.randint(int(wl * .35), int(wl * .6))
        for i in range(L):
            s_ = i / L
            x = x0 - i; y = y0 + s_ * L * .12 + s_ * s_ * L * .16 + math.sin(s_ * math.pi) * -2.5
            if x in tops and y > tops[x] + 2 and y < base - 1 and (i < L - 4 or i % 2):
                c.set(x, y, mix(rp[2], rp[3], .3)); c.set(x, y - 1, rp[4])
    return tops


def _mesa(c, x0, x1, top, foot, rp, seed):
    """Flat-topped butte: jagged cap rock, horizontal strata, lit left face, shaded right face, scree apron."""
    r = random.Random(seed)
    lslope, rslope = r.randint(10, 14), r.randint(12, 18)
    pts = [(x0, foot), (x0 + lslope * .45, top + 16), (x0 + lslope * .6, top + 8), (x0 + lslope, top + 1),
           (x0 + lslope + 4, top), (x1 - rslope - 6, top), (x1 - rslope, top + 2), (x1 - rslope * .6, top + 10),
           (x1 - rslope * .3, top + 18), (x1, foot)]
    m = _poly_mask(pts)
    for (x, y) in m:
        d = y - top
        band = int((d + math.sin(x * .2 + seed) * 1.2) // 5) % 4
        col = (rp[2], rp[3], rp[2], mix(rp[2], rp[1], .5))[band]
        if (x - 1, y) not in m or (x - 2, y) not in m or (x - 3, y) not in m:
            col = rp[4] if band != 3 else rp[3]                         # sunlit left face
        elif (x + 1, y) not in m:
            col = rp[0]
        elif any((x + i, y) not in m for i in range(2, 9)):
            col = rp[1]                                                 # shaded right face
        if (x, y - 1) not in m:
            col = rp[4]
        elif (x, y - 2) not in m:
            col = rp[3]
        c.set(x, y, col)
    for x in range(x0 + 2, x1 - 1, 7):                                  # vertical erosion runnels
        if n2(x, 0, seed) < .6:
            for y in range(top + 8, foot - 2):
                if (x, y) in m and (x - 1, y) in m and (x + 3, y) in m and n2(x, y // 4, seed + 1) < .7:
                    c.set(x, y, rp[1]); c.set(x - 1, y, rp[3])
    for x in range(x0 - 10, x1 + 12):                                   # scree apron
        h = 6 * math.sin(max(0, min(1, (x - x0 + 10) / (x1 - x0 + 22))) * math.pi) + n2(x, 1, seed) * 2
        for y in range(int(foot - h), foot + 1):
            lit = x < (x0 + x1) / 2 - (foot - y)
            col = rp[3] if lit else rp[2]
            if y == int(foot - h):
                col = rp[4] if lit else rp[3]
            if n2(x, y, seed + 2) < .06:
                col = rp[1]
            c.set(x, y, col)


def _broken_column(c, x0, x1, ytop, ybot, rp, seed, jag=8):
    column(c, x0, x1, ytop, ybot, rp, flute=4, light=.25)
    for x in range(x0, x1 + 1 if jag else x0):                                         # broken top: jagged, lit fracture face
        h = int(n2(x // 2, 0, seed) * jag * .6 + (2 if x < (x0 + x1) // 2 else jag))
        for y in range(ytop, ytop + h):
            c.set(x, y, None)
        c.set(x, ytop + h, rp[4]); c.set(x, ytop + h + 1, rp[3])
    # base torus + plinth
    c.rect(x0 - 3, ybot - 7, x1 + 3, ybot - 3, rp[2]); hline(c, x0 - 3, x1 + 3, ybot - 7, rp[4])
    hline(c, x0 - 3, x1 + 3, ybot - 4, rp[1]); vline(c, x1 + 3, ybot - 6, ybot - 3, rp[0])
    c.rect(x0 - 5, ybot - 2, x1 + 5, ybot, rp[1]); hline(c, x0 - 5, x1 + 5, ybot - 2, rp[3])


def _skull(c, x, y):
    """Horned cattle skull lying in the sand, (x, y) = snout tip."""
    bone = ramp('#e4d8bc')
    ell(c, x + 8, y + 4, 9, 2.4, (200, 150, 96))                        # contact shadow
    c.poly([(x, y), (x + 4, y - 3), (x + 13, y - 5), (x + 17, y - 3), (x + 16, y + 2), (x + 6, y + 3)], bone[2])
    c.poly([(x + 2, y - 1), (x + 5, y - 3), (x + 12, y - 5), (x + 12, y - 2), (x + 6, y)], bone[3])
    hline(c, x + 5, x + 12, y - 5, bone[4])
    c.rect(x + 10, y - 2, x + 11, y - 1, (70, 50, 46)); c.rect(x + 3, y, x + 4, y + 1, (90, 64, 54))
    for i in range(9):                                                   # horns curling up and out
        a = i / 8
        c.set(x + 15 + i * 1.2, y - 5 - math.sin(a * 2.4) * 5, bone[3 if i < 6 else 4])
        c.set(x + 15 + i * 1.2, y - 4 - math.sin(a * 2.4) * 5, bone[1])
    hline(c, x + 6, x + 15, y + 3, bone[0])


@_fit
def desert(t):
    c = new()
    grad(c, 0, 124, ['#3f78c4', '#5e94d2', '#8cb4dc', '#c2d2d8', '#ecd6aa', '#f6c88a'])
    sx, sy = 74, 34
    halo(c, sx, sy, 50, '#fff0c0', .36, 42, rings=2, seed=2)
    halo(c, sx, sy, 22, '#fffbe8', .55, rings=2, seed=4)
    ell(c, sx, sy, 13, 13, (255, 244, 206)); ell(c, sx - 1, sy - 1, 11, 11, (255, 250, 228)); ell(c, sx - 2, sy - 2, 7, 7, (255, 255, 246))
    for (x0, x1, y, k) in ((150, 296, 22, .4), (186, 262, 26, .3), (232, 360, 46, .32), (12, 128, 70, .2)):
        for x in range(x0, x1):                                          # thin high cirrus: tapered, 1-2 px
            f = 1 - abs((x - (x0 + x1) / 2) / ((x1 - x0) / 2))
            yy = y + math.sin(x * .03) * 2
            tint(c, x, yy, (255, 255, 250), k * f ** .6)
            if f > .5:
                tint(c, x + 3, yy + 1, (255, 255, 250), k * .5 * f)
    grad(c, 104, 156, ['#e8cba0', '#e4b67c', '#dca46a'])
    # far mesas (blue haze) -> mid buttes
    haze = (226, 206, 190)
    _mesa(c, 214, 270, 82, 112, [mix(p, haze, .55) for p in ramp('#b07a6c')], 5)
    _mesa(c, 296, 372, 70, 112, [mix(p, haze, .42) for p in ramp('#b07a6c')], 3)
    _mesa(c, 12, 104, 66, 114, [mix(p, haze, .22) for p in ramp('#b4766a')], 1)
    _mesa(c, 126, 164, 86, 116, [mix(p, haze, .34) for p in ramp('#ae786c')], 7)
    # dunes, back to front
    dr = SAND
    hz = (234, 214, 196)
    _dune2(c, 252, 104, 130, 130, 70, dr, 1, hz, .38, 2)
    _dune2(c, 70, 108, 132, 110, 64, dr, 2, hz, .3, 2)
    _dune2(c, 380, 106, 134, 120, 60, dr, 6, hz, .3, 2)
    _dune2(c, 168, 112, 150, 140, 84, dr, 3, hz, .14, 3)
    _dune2(c, 336, 118, 154, 120, 76, SAND2, 4, ripples=3)
    _dune2(c, 18, 124, 156, 90, 96, SAND2, 5, ripples=2)
    shimmer(c, 98, 122, t)
    # the flat (cast floor): smooth bands, long curved ripples with a dark trough under a lit lip
    fl = ramp('#d8a262')
    grad(c, 152, 191, [mix(fl[3], fl[2], .4), fl[2], mix(fl[2], fl[1], .4)])
    for (x0, x1, yb, ph) in ((120, 236, 163, .5), (230, 330, 176, 2.), (96, 210, 186, 3.4)):   # three soft ripples only
        for x in range(x0, x1):
            f = (x - x0) / (x1 - x0)
            y = yb + math.sin(f * math.pi * 1.3 + ph) * 2.5
            if .05 < f < .95 or x % 2:
                c.set(x, y, mix(fl[2], fl[1], .45)); c.set(x, y - 1, mix(fl[3], fl[2], .3))
    for x in range(W):                                                    # soft lip where the front dunes meet the flat
        if c.get(x, 151) is not None and c.get(x, 151) != c.get(x, 152):
            c.set(x, 152, mix(c.get(x, 151), c.get(x, 153), .5))
    # ruined colonnade (left): two standing columns, an architrave block, a fallen drum
    st = STONE
    _broken_column(c, 24, 42, 92, 162, st, 2, 0)
    c.rect(18, 84, 48, 92, st[2]); hline(c, 18, 48, 84, st[4]); hline(c, 18, 48, 85, st[3]); hline(c, 18, 48, 92, st[1])
    c.rect(20, 87, 46, 88, st[1]); vline(c, 48, 85, 92, st[0])            # abacus + echinus
    for x in range(18, 49):
        if n2(x, 3, 4) < .25:
            c.set(x, 84, None if n2(x, 4, 4) < .5 else st[3])
    _broken_column(c, 54, 70, 118, 164, st, 9, 10)
    for (a, b) in (((60, 130), (63, 142)), ((63, 142), (61, 152))):      # crack
        c.line(*a, *b, st[0]); c.line(a[0] + 1, a[1], b[0] + 1, b[1], st[3])
    # fallen drum lying on its side + sand drift against the ruins
    ell(c, 98, 170, 14, 3, (180, 128, 80))
    c.rect(78, 156, 96, 168, st[2]); hline(c, 78, 96, 156, st[4]); hline(c, 78, 96, 157, st[3]); hline(c, 78, 96, 168, st[0])
    for yy in (160, 163, 166):
        hline(c, 79, 95, yy, st[1])
    ell(c, 97, 162, 5, 6.5, st[1]); ell(c, 96, 162, 4, 5.5, st[3]); ell(c, 96, 162, 1.5, 2, st[1])
    for x in range(0, 112):
        h = 9 * math.sin(min(1, x / 110) * math.pi) * (1 - x / 140) + vn2(x, 0, 9, 3) * 3
        y0 = 170 - h
        for y in range(int(y0), 172):
            c.set(x, y, fl[3] if y - y0 < 2 else fl[2] if (x + y) % 9 else fl[2])
        c.set(x, int(y0), fl[4])
    # bleached boulder + skull (right, outside the cast band)
    br = ROCK
    ell(c, 344, 172, 30, 5, (178, 122, 74))
    sphere(c, 338, 160, 22, 12, None, cond=lambda x, y: y < 171, rp=ROCK)
    sphere(c, 360, 164, 12, 8, None, cond=lambda x, y: y < 171, rp=[mix(p, (120, 80, 60), .15) for p in ROCK])
    for (a, b) in (((330, 152), (338, 160)), ((338, 160), (336, 166))):
        c.line(*a, *b, br[0])
    _skull(c, 324, 182)
    # vulture circling + blowing sand streaks
    bird(c, 200 + PP[t] * 10, 34 + SW[t] * 3, t, (60, 42, 40), 12)
    bird(c, 262 - PP[t] * 6, 52 + SW[(t + 1) % 4] * 2, t + 1, (96, 78, 82), 7)
    r = random.Random(14)
    for i in range(14):
        x = (r.randint(0, W - 1) + t * 24) % W; y = r.randint(136, 190)
        L = r.randint(3, 9)
        for j in range(L):
            tint(c, x - j, y + j * .12, (255, 236, 196), .55 * (1 - j / L))
    vignette(c, .22)
    return c


# ======================================================================= snowfield
def peaks(c, base, amp, seed, rp, snow=None, snow_k=.45, freq=.0125, bottom=H - 1, haze=None, hk=0.):
    """Mountain range: smooth normalised heights, faces lit from the left (slope over a 12-px window), ridge
    lines slanting down from each crest, gullies, snow caps that bleed down the gullies."""
    if haze is not None:
        rp = [mix(p, C(haze), hk) for p in rp]
    P = 8
    hs = [vn2(x, 0, 1 / freq, seed) * .72 + vn2(x, 0, 1 / freq / 3, seed + 3) * .21 + vn2(x, 0, 1 / freq / 9, seed + 7) * .07
          for x in range(-P, W + P)]
    lo, hi = min(hs), max(hs)
    tops = [base - (h - lo) / max(1e-6, hi - lo) * amp for h in hs]
    ymin = min(tops)
    sn = None
    if snow:
        sn = [mix(p, C(haze), hk) for p in snow] if haze is not None else snow
    for x in range(W):
        ty = int(round(tops[x + P]))
        lim = ymin + amp * snow_k + n2(x // 3, 0, seed) * 8
        for y in range(max(0, ty), bottom + 1):
            dd = y - ty
            xs = min(W - 1, max(0, int(x - dd * .5)))
            lit = tops[xs + P + 6] - tops[xs + P - 6] > 0
            key = x + dd * (.8 if lit else -.8)
            q = math.floor(key / 11)
            gully = key - q * 11 < 1.6 and n2(q, dd // 16, seed + 2) < .55 and dd > 4
            col = rp[3] if lit else rp[1]
            if gully:
                col = rp[2] if lit else rp[0]
            elif not lit and key - q * 11 > 9:
                col = rp[2]                                              # reflected light on the far edge
            if dd == 0:
                col = rp[4] if lit else rp[2]
            if sn:
                cap = y < lim and dd < 24 + n2(x, 1, seed) * 10
                if cap or (gully and y < lim + 18 and dd < 40):
                    col = sn[4] if lit else sn[2]
                    if gully and not cap:
                        col = sn[3] if lit else sn[1]
                    if dd == 0:
                        col = sn[4]
            c.set(x, y, col)
    return tops


def facet_peaks(c, base, amp, seed, rp, snow=None, haze=None, hk=0., bottom=H - 1, span=(22, 40), snow_d=.45):
    """Mountain range built from straight ridge segments (clean, even pixel steps, a soft AA step on the
    silhouette) shaded as flat planes: lit left face rp[3] (a brighter spur plane rp[4]-ish near the left
    edge), shadow face rp[1] right of a ridge line that runs down-right from each peak, a 1-px core shadow
    along that ridge. Optional snow caps with clean V-tongues that run lower along the ridges."""
    if haze is not None:
        rp = [mix(p, C(haze), hk) for p in rp]
        snow = [mix(p, C(haze), hk * .8) for p in snow] if snow else None
    r = random.Random(seed)
    vx, vy, pk = [], [], []
    x = -r.randint(10, 40)
    while x < W + 60:
        vx.append(x); vy.append(base - r.uniform(.0, .28) * amp); pk.append(False)        # saddle
        x += r.randint(*span)
        if r.random() < .5:                                                                # shoulder on the way up
            vx.append(x - r.randint(6, 12)); vy.append(None); pk.append(False)
        vx.append(x); vy.append(base - r.uniform(.55, 1.) * amp); pk.append(True)          # peak
        x += r.randint(*span)
    for i, v in enumerate(vy):                                                             # shoulders: a bump on the slope
        if v is None:
            a, b = vy[i - 1], vy[i + 1]
            f = (vx[i] - vx[i - 1]) / (vx[i + 1] - vx[i - 1])
            vy[i] = a + (b - a) * f - r.uniform(2, 6)
    top = []
    for x in range(W):
        i = max(j for j in range(len(vx)) if vx[j] <= x)
        f = (x - vx[i]) / (vx[i + 1] - vx[i])
        top.append(vy[i] + (vy[i + 1] - vy[i]) * f)
    pidx = [i for i in range(len(vx)) if pk[i]]
    peaks_ = [(vx[i], vy[i], r.uniform(.3, .55), r.uniform(.8, 1.2)) for i in pidx]
    sad = [min(range(a + 1, b), key=lambda j: -vy[j]) for a, b in zip(pidx, pidx[1:])]
    bounds = [(vx[j], vy[j]) for j in sad]                                             # the saddle between two peaks
    # each column belongs to the peak whose saddle-to-saddle span holds it
    for x in range(W):
        ty = top[x]
        y0 = int(math.floor(ty))
        for y in range(max(0, y0), bottom + 1):
            # the valley below each saddle slants down-left: the right peak's lit spur comes forward
            px, py, ks, sd = peaks_[sum(x >= bx - max(0, y - by) * .6 for (bx, by) in bounds)]
            dd = y - py
            xr = px + max(0, dd) * ks + math.sin(max(0, dd) * .09 + px) * 2           # ridge line, down-right
            xs = px - 6 - max(0, dd) * .35                                            # spur line on the lit face
            lit = x < xr
            col = rp[3] if lit else rp[1]
            if lit and x < xs and y > ty + 3:
                col = mix(rp[3], rp[4], .5)                                           # face turned to the sun
            if lit and xr - x < 1.5 and dd < 30:
                col = rp[4]                                                           # sunlit ridge crest
            elif not lit and x - xr < 1.2:
                col = rp[0]                                                           # core shadow on the ridge
            if y == y0:
                col = rp[4] if lit else rp[2]                                         # rim light / edge
            if snow:
                kx = x / 7; ki = math.floor(kx); kf = kx - ki                         # piecewise-linear: clean V tongues
                zz = n2(ki, 0, seed) * (1 - kf) + n2(ki + 1, 0, seed) * kf
                sl_ = py + amp * snow_d * sd * (.45 + .55 * zz)
                sl_ += max(0, 1 - abs(x - xr) / 7) * amp * .35 * sd                   # tongue down the ridge
                if y < sl_:
                    col = snow[4] if lit else snow[2]
                    if lit and x < xs and y > ty + 3:
                        col = snow[3]
                    if not lit and x - xr < 1.2:
                        col = snow[1]
                    if y == y0:
                        col = snow[4] if lit else snow[3]
            if y == y0:
                cov = 1 - (ty - y0)                                                   # soft AA step on the silhouette
                if cov < .5:
                    col = mix(c.get(x, y) or col, col, .5)
            c.set(x, y, col)
    return top


def pine(c, x, base, h, haze=None, hk=0., seed=0, snow=True):
    """Snow-laden spruce: tiers of drooping boughs (dark core, lit upper-left needles), snow resting on the
    top of each tier with a blue shadow on its right, short trunk."""
    g = [(14, 34, 40), (22, 52, 52), (36, 76, 64), (60, 104, 80), (96, 138, 98)]
    sn = [(150, 170, 206), (184, 200, 228), (220, 230, 244), (240, 245, 252), (255, 255, 255)]
    tr = [(50, 34, 32), (78, 54, 42), (104, 74, 54)]
    if haze is not None:
        hz = C(haze)
        g = [mix(p, hz, hk) for p in g]; sn = [mix(p, hz, hk * .7) for p in sn]; tr = [mix(p, hz, hk) for p in tr]
    c.rect(x - 1, base - max(3, h // 8), x + 1, base, tr[1]); vline(c, x - 1, base - h // 8, base, tr[2])
    vline(c, x + 1, base - h // 8, base, tr[0])
    top = base - h
    tiers = max(3, h // 10)
    for i in range(tiers):
        ty0 = top + i * h * .82 / tiers - (2 if i else 0)
        ty1 = top + (i + 1) * h * .82 / tiers + h * .1
        wmax = 1.5 + (i + 1) / tiers * h * .3
        for y in range(int(ty0), int(ty1) + 1):
            f = max(0., (y - ty0) / max(1, ty1 - ty0))
            w = .6 + wmax * f ** .9
            for xx in range(int(round(x - w)), int(round(x + w)) + 1):
                rel = (xx - x) / max(1, w)
                droop = abs(rel) ** 2 * 3
                if y > ty1 - 1 + droop - 3 * (1 - abs(rel)):
                    if y > ty1 + droop * .6:
                        continue
                col = g[3] if rel < -.4 else g[2] if rel < .2 else g[1]
                if f > .7:
                    col = g[1] if rel < .3 else g[0]                      # the tier's underside is in shade
                if (xx * 3 + y * 5 + seed) % 7 == 0 and f > .3:
                    col = g[max(0, g.index(col) - 1)]                      # needle texture
                if snow and f < .5 and vn2(xx, y * 1.6, 3, seed + i) < 1.05 - f * 1.5 - max(0, rel) * .8:
                    col = sn[4] if rel < -.3 else sn[3] if rel < .15 else sn[1]
                    if f > .38:
                        col = sn[2] if rel < 0 else sn[0]
                c.set(xx, y, col)
        c.set(x - wmax - 1, ty1 + 1, g[0]); c.set(x + wmax + 1, ty1 + 1, g[0])
    if snow:
        vline(c, x, top - 2, top, sn[4]); c.set(x + 1, top, sn[2])


@_fit
def snowfield(t):
    c = new()
    grad(c, 0, 120, ['#6f88b2', '#8ea6c8', '#b2c4dc', '#d2dcea', '#e6eaf0'])
    for (cx, cy, rx, ry) in ((70, 22, 74, 7), (300, 34, 60, 6), (190, 12, 50, 4)):     # soft overcast banks
        for y in range(int(cy - ry), int(cy + ry) + 1):
            for x in range(int(cx - rx), int(cx + rx) + 1):
                d = ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2
                if d < 1:
                    tint(c, x, y, (236, 240, 248), .4 * (1 - d))
    halo(c, 96, 30, 30, '#fff8ea', .4, rings=2, seed=3)                   # pale sun behind the overcast
    ell(c, 96, 30, 9, 9, (246, 244, 236))
    mt = [(84, 96, 132), (110, 122, 158), (138, 150, 182), (170, 182, 208), (204, 214, 232)]
    snw = [(150, 164, 200), (178, 192, 222), (206, 216, 236), (230, 236, 246), (250, 252, 255)]
    facet_peaks(c, 100, 56, 6, mt, snw, haze=(214, 222, 236), hk=.38, span=(28, 52), snow_d=.6)
    facet_peaks(c, 114, 28, 11, mt, snw, haze=(214, 222, 236), hk=.16, span=(18, 32), snow_d=.5)
    for y in range(92, 124):                                              # valley haze
        trect(c, 0, y, W - 1, y, (220, 228, 240), (y - 92) / 32 * .55)
    for i, x in enumerate((104, 122, 138, 228, 246, 262, 280, 300)):     # far tree line
        pine(c, x, 128, 22 + (i * 7) % 9, (196, 208, 228), .55, x)
    # snow ground: long drifts lit on the left, blue shade on their right flanks
    grad(c, 126, 191, ['#e8eef8', '#dce6f2', '#ccd8ea', '#c0cee4'])
    for k, (yb, amp, sd) in enumerate(((132, 5, 3), (146, 7, 8), (164, 9, 12))):
        prev = None
        for x in range(W):
            y = yb - vn2(x, k, 48, sd) * amp
            if prev is not None:
                lit = y < prev
                for yy in range(int(y), int(y) + 3 + k):
                    tint(c, x, yy, (255, 255, 255) if lit else (150, 168, 206), .45 if lit else .22)
                c.set(x, y, (255, 255, 255) if lit else (220, 230, 244))
            prev = y
    for (x0, x1, yb, ph) in ((96, 200, 158, 1.), (250, 344, 170, 2.6), (120, 236, 184, 4.)):   # few wind-carved sastrugi
        for x in range(x0, x1):
            f = (x - x0) / (x1 - x0)
            y = yb + math.sin(f * math.pi * 1.4 + ph) * 3
            if .06 < f < .94 or n2(x, 1, 3) < .5:
                c.set(x, y, (196, 210, 232)); c.set(x, y - 1, (255, 255, 255))
    for i in range(12):                                                   # footprints leading in from the right
        f = i / 11
        y = 150 + f * 40
        x = 236 - f * 30 + (6 if i % 2 else -6) * (.5 + f * .5)
        rx, ry = 1.6 + f * 2.2, .9 + f * 1.1
        ell(c, x, y, rx, ry, (156, 172, 206)); ell(c, x - .5, y - .6, rx * .6, ry * .5, (126, 142, 184))
        hline(c, x - rx, x + rx * .5, y - ry - 1, (255, 255, 255))
    # near pines (left / right), cast blue shadows to the right on the snow
    for x, h in ((16, 104), (48, 76), (78, 50), (322, 82), (362, 112)):
        for yy in range(160, 172):
            for xx in range(x - h // 4, x + h // 2 + 8):
                if ((xx - x - h // 7) / (h * .44)) ** 2 + ((yy - 166) / 4.5) ** 2 < 1:
                    tint(c, xx, yy, (118, 138, 188), .38)
        pine(c, x, 164, h, seed=x)
        for xx in range(x - 9, x + 10):                                   # snow banked at the trunk
            yb = 163 - max(0, 3 - abs(xx - x) * .4)
            vline(c, xx, yb, 165, (246, 249, 253)); c.set(xx, yb, (255, 255, 255))
    # sparkle glints (cross + soft arms)
    for i, (x, y) in enumerate(((140, 168), (240, 180), (280, 160), (60, 184), (180, 188), (352, 180), (110, 154), (206, 162))):
        if (i + t) % 3 == 0:
            c.set(x, y, (255, 255, 255))
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                c.set(x + dx, y + dy, (226, 236, 252))
            for dx, dy in ((2, 0), (-2, 0)):
                tint(c, x + dx, y + dy, (255, 255, 255), .5)
    # powder gusts drifting over the ground
    for y in range(140, 152):
        for x in range(W):
            ph = (x - t * 16 + y * 3) % 96
            if ph < 30:
                tint(c, x, y - (x % 5 == 0), (255, 255, 255), .5 * math.sin(ph / 30 * math.pi) * (1 - abs(y - 146) / 7))
    # snowfall: staggered per-flake phases -> seamless 4-frame fall
    r = random.Random(16)
    for i in range(150):
        x0, y0, ph = r.randint(0, W - 1), r.randint(0, H - 1), r.randint(0, 3)
        near = i % 5 == 0
        s = (ph + t) % 4
        x = (x0 + SW[s] * 2 + s) % W; y = (y0 + s * (8 if near else 4)) % H
        if near:
            c.rect(x, y, x + 1, y + 1, (255, 255, 255)); c.set(x + 1, y + 1, (214, 224, 242))
        else:
            c.set(x, y, (255, 255, 255) if i % 3 else (222, 230, 244))
    return c


# ======================================================================= cave
def facet_rock(c, x0, y0, x1, y1, rp, seed, cw=22, ch=18, cond=None, lightf=None, slope=0., cracks=.5, lights=()):
    """Faceted rock (no blobs): domain-warped Voronoi plates, each one flat tone from its own tilt; only some
    plate borders are cracks (dark 1-px line + shade), the rest read by the tone step alone, so plates merge
    into larger masses; a lit lip where a plate stands proud. slope tilts the strata.
    lightf(x, y) -> tone offset (e.g. -3 deep in the dark, +1 in daylight).
    lights = [(cx, cy, r, col, k)]: local lamps light whole plates (by the plate's centre), in 2 flat steps,
    so the lit area follows the rock facets instead of drawing a radial halo."""
    def tone(s):
        return (1, 2, 2, 3, 3)[int(n2(*s, seed + 2) * 4.99)]
    def crack(a, b):
        return n2(a[0] + b[0] + (a[0] * b[0]) % 97, a[1] + b[1] + (a[1] * b[1]) % 89, seed + 4) < cracks
    x0, y0, x1, y1 = int(x0), int(y0), int(x1), int(y1)
    ids = {}
    def pid(x, y):
        x = x + (vn2(x, y, 34, seed + 7) - .5) * cw * .9                 # domain warp: no lattice look
        y = y + (vn2(x, y, 26, seed + 8) - .5) * ch * .9 + x * slope
        j = math.floor(y / ch)
        best, bid = 1e9, None
        for dj in (-1, 0, 1):
            jj = j + dj; off = (jj % 2) * cw / 2
            i = math.floor((x - off) / cw)
            for di in (-1, 0, 1):
                ii = i + di
                px = (ii + .15 + n2(ii, jj, seed) * .7) * cw + off; py = (jj + .15 + n2(ii, jj, seed + 1) * .7) * ch
                d = ((x - px) / cw) ** 2 + ((y - py) / ch) ** 2
                if d < best:
                    best, bid = d, (ii, jj)
        return bid
    for y in range(y0 - 1, y1 + 2):
        for x in range(x0 - 1, x1 + 2):
            ids[(x, y)] = pid(x, y)
    lit = {}
    if lights:
        acc = {}
        for (x, y), s in ids.items():
            a = acc.setdefault(s, [0, 0, 0]); a[0] += x; a[1] += y; a[2] += 1
        for s, (sx, sy, n) in acc.items():
            sx, sy = sx / n, sy / n
            for (lx, ly, lr, lc, lk) in lights:
                d = math.hypot(sx - lx, (sy - ly) * 1.2) / lr
                if d < 1:
                    lit[s] = (C(lc), lk * (.42 if d < .45 else .2))
                    break
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            if cond and not cond(x, y):
                continue
            s = ids[(x, y)]
            base = tone(s)
            lr = ids[(x + 1, y + 1)] if ids[(x + 1, y + 1)] != s else ids[(x + 1, y)]
            ul = ids[(x - 1, y - 1)] if ids[(x - 1, y - 1)] != s else ids[(x, y - 1)]
            if lr != s and (crack(s, lr) or tone(lr) > base):
                i = 0 if crack(s, lr) else base - 1                     # crack, or the step down into shade
            elif ul != s and tone(ul) <= base:
                i = base + 1                                             # lit lip of a plate standing proud
            elif ids.get((x + 2, y + 2), s) != s and crack(s, ids[(x + 2, y + 2)]):
                i = base - 1
            else:
                i = base
            if lightf:
                i = i + lightf(x, y) if i else min(0, i + lightf(x, y))
            col = rp[max(0, min(4, int(i)))] if i >= 0 else mix(rp[0], DARK, min(1, -i * .35))
            if s in lit:
                col = mix(col, lit[s][0], lit[s][1])
            c.set(x, y, col)


def stalactite(c, x, y0, h, w, rp, tip=None):
    """Tapered hanging cone: lit left flank, shaded right flank, ring bulges, wet bright tip."""
    for y in range(y0, y0 + h):
        f = (y - y0) / h
        hw = w * (1 - f) ** 1.1 + .4
        hw += .8 * (math.sin(f * 11) > .7) * (1 - f)
        for xx in range(int(round(x - hw)), int(round(x + hw)) + 1):
            u = (xx - x) / max(.6, hw)
            c.set(xx, y, rp[3] if u < -.45 else rp[2] if u < .2 else rp[1])
        c.set(x + hw, y, rp[0])
    if tip:
        c.set(x, y0 + h, tip); c.set(x, y0 + h - 1, mix(tip, rp[2], .5))


def stalagmite(c, x, yb, h, w, rp):
    for y in range(yb - h, yb + 1):
        f = (yb - y) / h
        hw = w * (1 - f) ** .9 + .5
        for xx in range(int(round(x - hw)), int(round(x + hw)) + 1):
            u = (xx - x) / max(.6, hw)
            c.set(xx, y, rp[3] if u < -.4 else rp[2] if u < .25 else rp[1])
        c.set(x + hw + 1, y, rp[0])
    c.set(x, yb - h, rp[4])
    ell(c, x + 2, yb + 1, w + 4, 2, rp[0])


@_fit
def cave(t):
    c = new()
    OX, OY, RX, RY = 222, 98, 60, 48
    def dop(x, y):
        a = math.atan2(y - OY, x - OX)
        rr = 1 + (vn2(a * 7, 0, 1, 4) - .5) * .3 + (vn2(a * 22, 0, 1, 5) - .5) * .05
        return math.hypot((x - OX) / RX, (y - OY) / RY) / rr
    # daylight through the mouth: sky, far ridges, meadow
    grad(c, 40, 150, ['#dce8ee', '#bed6e4', '#a2c2d8', '#c6d6d0'], 150, 290)
    for k, (base, amp, col, sd) in enumerate(((118, 18, (150, 172, 190), 4), (126, 12, (124, 150, 152), 6), (134, 8, (104, 136, 112), 8))):
        for x in range(150, 291):
            top = base - vn2(x, 0, 28 - k * 6, sd) * amp
            for y in range(int(top), 152):
                c.set(x, y, mix(col, (180, 200, 214), .0 if y > top + 1 else .3))
            c.set(x, int(top), mix(col, (236, 244, 246), .45))
    for y in range(136, 152):
        for x in range(150, 291):
            if vn2(x, y, 7, 9) > .62:
                c.set(x, y, (126, 158, 112))
    # rock: faceted plates, darker away from the mouth, cool daylight on the rim
    rp = [(24, 20, 32), (44, 38, 56), (68, 60, 82), (96, 88, 112), (132, 126, 150)]
    def lightf(x, y):
        d = dop(x, y)
        return 1 if d < 1.18 else 0 if d < 1.6 else -1 if d < 2.3 else -2 if d < 3.2 else -3
    rockc = lambda x, y: dop(x, y) > 1
    pk = (.42, .56, .66, .56)[t]
    LIGHTS = [(346, 76, 62, (255, 160, 90), (.56, .64)[t % 2]), (44, 136, 64, (80, 210, 255), pk)]
    facet_rock(c, 0, 0, W - 1, 156, rp, 51, 50, 26, rockc, lightf, slope=.1, cracks=.42, lights=LIGHTS)
    for y in range(0, 156):                                               # daylight bounce on the rim
        for x in range(W):
            d = dop(x, y)
            if 1 < d < 1.5:
                tint(c, x, y, (170, 200, 220), .3 * (1.5 - d) / .5)
            if 1 < d and dop(x - 1, y - 1) <= 1 or 1 < d and dop(x, y - 1) <= 1:
                c.set(x, y, (184, 206, 220))                              # sunlit lip of the mouth
            elif 1 < d < 1.06 and (dop(x + 2, y + 1) <= 1 or dop(x + 1, y) <= 1):
                c.set(x, y, (30, 26, 40))                                 # thickness of the overhang
    # stalactites (ceiling) with wet tips
    r = random.Random(3)
    for i in range(26):
        x = r.randint(4, W - 5); h = r.randint(12, 44); w = r.uniform(3.5, 7)
        if dop(x, 6) > 1:
            dk = 0 if dop(x, h) < 1.6 else .35
            stalactite(c, x, 0, h if dop(x, h) > 1 else h // 2, w, [mix(p, DARK, dk) for p in rp], (170, 196, 214))
    # floor: flattened plates in perspective + the daylight path
    def floorf(x, y):
        return 1 if abs(x - (OX - 10)) < 12 + (y - 150) * 2.2 else 0 if abs(x - OX) < 80 + (y - 150) * 3 else -1
    fb = [146 + vn2(x, 0, 26, 3) * 9 for x in range(W)]                  # irregular foot of the walls
    facet_rock(c, 0, 146, W - 1, H - 1, [(30, 26, 38), (52, 46, 64), (76, 68, 90), (102, 94, 118), (136, 130, 152)],
               57, 64, 11, lambda x, y: y >= fb[x] and dop(x, y) > .98 or y > 152, floorf, cracks=.38, lights=LIGHTS)
    for x in range(W):
        if dop(x, fb[x]) > 1:
            c.set(x, fb[x], (24, 20, 30)); tint(c, x, fb[x] + 1, DARK, .4)
    # puddle mirroring the sky, ripple on the drip
    ell(c, 246, 176, 40, 7, (40, 52, 72)); ell(c, 244, 175, 36, 5.6, (86, 116, 142)); ell(c, 240, 174, 24, 3.4, (150, 184, 206))
    ell(c, 236, 173.5, 10, 1.4, (206, 228, 238))
    for x in range(208, 286):
        if (x + t * 3) % 11 == 0:
            hline(c, x, x + 2, 177, (178, 206, 224))
    dy = (24, 66, 112, 168)[t]
    vline(c, 248, dy - 3, dy, (180, 214, 236)); c.set(248, dy + 1, (226, 244, 252))
    if t == 3:
        for rr, col in ((12, (200, 228, 244)), (7, (120, 156, 184))):
            for k in range(40):
                a = k / 40 * math.tau
                c.set(248 + math.cos(a) * rr, 176 + math.sin(a) * rr * .2, col)
        c.set(240, 170, (210, 236, 250)); c.set(256, 170, (210, 236, 250))
    # crystal cluster (left): faceted prisms, pulsing glow lighting the nearby rock
    cr = [(24, 70, 130), (36, 110, 180), (70, 170, 224), (150, 226, 250), (236, 252, 255)]
    for (x, y, h, w, lean) in ((34, 154, 44, 6, -.25), (48, 156, 30, 5, .2), (22, 156, 24, 4.5, -.45),
                                (60, 158, 18, 4, .4), (12, 158, 16, 4, -.6), (72, 160, 9, 3, .5), (42, 160, 12, 3.5, 0)):
        tip = (x + lean * h, y - h)
        pts = [(x - w, y), (x + w, y), (tip[0] + w * .55, tip[1] + w * 1.4), tip, (tip[0] - w * .55, tip[1] + w * 1.4)]
        m = _poly_mask(pts)
        for (px, py) in m:
            f = (px - (x + lean * (y - py))) / w
            col = cr[3] if f < -.35 else cr[2] if f < .25 else cr[1]
            if (px + 1, py) not in m:
                col = cr[0]
            if (px - 1, py) not in m:
                col = cr[4]
            c.set(px, py, col)
        c.set(*tip, cr[4]); c.line(tip[0] - w * .3, tip[1] + w * 1.6, x - w * .5, y - 2, cr[4])
    if t in (1, 2):
        sx, sy = (38, 118) if t == 1 else (50, 130)
        c.set(sx, sy, (255, 255, 255))
        for dx, dy_ in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            c.set(sx + dx, sy + dy_, (190, 240, 255))
        for dx, dy_ in ((2, 0), (-2, 0), (0, 2), (0, -2)):
            tint(c, sx + dx, sy + dy_, (190, 240, 255), .6)
    # wall torch on its bracket (right)
    torch(c, 346, 82, t, 2, 12)
    # stalagmites framing the floor
    for x, h, w in ((104, 26, 7), (318, 34, 8), (370, 48, 10), (8, 22, 6)):
        stalagmite(c, x, 162, h, w, [(30, 26, 38), (54, 48, 66), (80, 72, 96), (110, 102, 128), (150, 144, 168)])
    vignette(c, .5)
    return c


# ======================================================================= temple
def ashlar(c, x0, y0, x1, y1, rp, bw=48, bh=20, seed=0, cond=None):
    """Dressed stone courses: per-block tone, 1-px dark joint, lit top + left lip, shadowed bottom + right,
    sparse chips and weathering streaks."""
    for y in range(y0, y1 + 1):
        row = (y - y0) // bh; iy = (y - y0) % bh
        off = (bw // 2) * (row % 2) + int(n2(row, 0, seed) * 8)
        for x in range(x0, x1 + 1):
            if cond and not cond(x, y):
                continue
            col_i = (x - x0 + off) // bw; ix = (x - x0 + off) % bw
            h = n2(col_i, row, seed + 1)
            tone = rp[2] if h < .55 else mix(rp[2], rp[1], .5) if h < .8 else mix(rp[2], rp[3], .4)
            if iy == 0 or ix == 0:
                col = rp[0]
            elif iy == 1 or ix == 1:
                col = mix(tone, rp[4], .45)
            elif iy == bh - 1 or ix == bw - 1:
                col = mix(tone, rp[0], .45)
            else:
                col = tone
                if n2(x // 2, y // 5, seed + 3) < .035:
                    col = mix(tone, rp[0], .3)                          # weathering streak
                elif n2(x, y, seed + 4) < .008:
                    col = rp[1]                                          # chip
            c.set(x, y, col)


def gold_ramp():
    return [(110, 66, 24), (168, 112, 40), (214, 162, 64), (242, 206, 110), (255, 240, 184)]


def candle_stand(c, x, ytop, t, seed, h=12):
    candle(c, x, ytop, t, seed, h, 16)


@_fit
def temple(t):
    c = new()
    sand = [(70, 54, 52), (112, 90, 80), (150, 124, 104), (182, 156, 128), (214, 194, 164)]
    ashlar(c, 0, 10, W - 1, 147, sand, 48, 20, 3)
    for y in range(10, 148):                                              # light falls off toward the vault
        trect(c, 0, y, W - 1, y, (34, 24, 30), .45 * (1 - (y - 10) / 137) ** 1.6)
    c.rect(0, 0, W - 1, 9, (52, 40, 40)); hline(c, 0, W - 1, 8, (96, 78, 68)); hline(c, 0, W - 1, 9, (130, 108, 90))
    for x in range(0, W, 12):                                             # dentil frieze under the vault
        c.rect(x + 2, 10, x + 8, 14, (120, 98, 82)); hline(c, x + 2, x + 8, 10, (160, 136, 112)); vline(c, x + 8, 11, 14, (84, 66, 58))
    hline(c, 0, W - 1, 15, (70, 56, 52))
    # apse: deep arched niche, rim moulding, radiant sun emblem
    AX, AW, ATOP, ABOT = 192, 52, 20, 120
    def apse(x, y):
        return abs(x - AX) <= AW and (y >= ATOP + AW or ((x - AX) / AW) ** 2 + ((y - ATOP - AW) / AW) ** 2 <= 1) and y <= ABOT
    gd = gold_ramp()
    for y in range(ATOP - 6, ABOT + 1):
        for x in range(AX - AW - 6, AX + AW + 7):
            if apse(x, y):
                f = (y - ATOP) / (ABOT - ATOP)
                col = mix((40, 28, 30), (72, 52, 46), f)
                if x > AX + AW - 10 - (y - ATOP) * .05:
                    col = mix(col, DARK, .3)                                # the niche's own shadow on the right
                c.set(x, y, col)
            elif apse(x + 1, y) or apse(x - 1, y) or apse(x, y + 1):
                c.set(x, y, gd[1])
            elif apse(x + 2, y) or apse(x - 2, y) or apse(x, y + 2):
                c.set(x, y, gd[3] if x < AX else gd[2])
            elif apse(x + 4, y) or apse(x - 4, y) or apse(x, y + 4):
                c.set(x, y, sand[3] if x < AX else sand[1])
            elif apse(x + 5, y) or apse(x - 5, y) or apse(x, y + 5):
                c.set(x, y, sand[0])
    sx, sy = AX, 54
    glow(c, sx, sy, 80, '#ffcc66', (.48, .56, .52, .6)[t], 60)
    for k in range(24):                                                   # rays: long gold / short pale, alternating
        a = k * math.pi / 12 + math.pi / 24
        r1 = 30 if k % 2 else 38
        for s in range(0, 3):
            aa = a + (s - 1) * .02
            c.line(sx + math.cos(aa) * 19, sy + math.sin(aa) * 19, sx + math.cos(aa) * (r1 - s * 2), sy + math.sin(aa) * (r1 - s * 2),
                   gd[3] if k % 2 else gd[2])
        c.line(sx + math.cos(a) * 19, sy + math.sin(a) * 19, sx + math.cos(a) * r1, sy + math.sin(a) * r1, gd[4] if k % 2 == 0 else gd[3])
    sphere(c, sx, sy, 17, 17, None, rp=gd, outline=gd[0])
    for k in range(32):                                                   # engraved ring
        a = k / 32 * math.tau
        c.set(sx + math.cos(a) * 12, sy + math.sin(a) * 12, gd[1] if math.cos(a) + math.sin(a) > 0 else gd[4])
    ell(c, sx - 5, sy - 5, 4, 3, (255, 250, 220))
    # altar inside the apse (top of the dais at y 120)
    st = [(96, 80, 74), (146, 126, 110), (190, 172, 150), (220, 206, 184), (244, 236, 218)]
    slab(c, 156, 92, 228, 118, st)
    c.rect(150, 86, 234, 91, st[3]); hline(c, 150, 234, 86, st[4]); hline(c, 150, 234, 91, st[1]); vline(c, 234, 87, 91, st[0])
    c.rect(162, 98, 222, 114, st[1]); c.rect(163, 99, 221, 113, st[2]); hline(c, 163, 221, 113, st[3]); vline(c, 221, 99, 113, st[3])
    for x in range(168, 218, 8):                                          # carved reed panels
        vline(c, x, 101, 111, st[1]); vline(c, x + 1, 101, 111, st[3])
    cl = [(80, 14, 24), (124, 24, 34), (162, 40, 46), (198, 74, 70), (230, 120, 104)]
    c.rect(176, 87, 208, 108, cl[2]); vline(c, 176, 87, 108, cl[3]); vline(c, 207, 88, 108, cl[1]); vline(c, 208, 88, 108, cl[0])
    hline(c, 176, 208, 87, cl[4])
    for x in range(178, 207, 4):
        vline(c, x + 2, 90, 106, cl[1])                                  # cloth folds
    for x in range(176, 209, 2):
        vline(c, x, 109, 111, gd[3] if x % 4 else gd[2]); c.set(x, 112, gd[1])
    c.rect(188, 94, 196, 100, gd[2]); c.rect(189, 95, 195, 99, gd[3]); c.set(192, 97, (255, 250, 210))
    for bx in (164, 220):                                                 # offering bowls with fruit
        ell(c, bx, 84, 7, 3, gd[2]); hline(c, bx - 7, bx + 7, 83, gd[4]); ell(c, bx, 85, 5, 1.6, gd[1])
        sphere(c, bx - 2, 80, 3, 3, '#c04a40'); sphere(c, bx + 3, 80, 3, 3, '#e0a040'); sphere(c, bx, 77, 2.4, 2.4, '#7aa040')
    for i, x in enumerate((172, 182, 202, 212)):
        candle(c, x, 74 + (i % 2) * 3, t, i, 9 + (i % 2) * 3 - (i % 2) * 3, 14)
    # dais: three broad steps down to the hall floor (low, so they read as floor)
    for i, (x0, x1, y0, y1) in enumerate(((140, 244, 120, 128), (124, 260, 129, 138), (108, 276, 139, 147))):
        c.rect(x0, y0, x1, y1, st[2]); hline(c, x0, x1, y0, st[4]); hline(c, x0, x1, y0 + 1, st[3])
        hline(c, x0, x1, y1, st[0]); vline(c, x0, y0, y1, st[3]); vline(c, x1, y0, y1, st[1])
        for x in range(x0 + 20, x1, 34):
            vline(c, x, y0 + 2, y1 - 1, st[1])
    # braziers on the top step, incense smoke
    br = [(64, 40, 24), (110, 72, 36), (156, 110, 56), (196, 150, 84), (232, 196, 130)]
    for bx in (128, 256):
        glow(c, bx, 96, 36, '#ff9040', .42)
        c.rect(bx - 2, 108, bx + 2, 119, br[2]); vline(c, bx - 2, 108, 119, br[3]); vline(c, bx + 2, 108, 119, br[0])
        c.rect(bx - 7, 118, bx + 7, 119, br[1]); hline(c, bx - 7, bx + 7, 118, br[3])
        bowl = _poly_mask([(bx - 12, 94), (bx + 12, 94), (bx + 8, 106), (bx - 8, 106)])
        shade_mask(c, bowl, br)
        hline(c, bx - 12, bx + 12, 94, br[4]); hline(c, bx - 8, bx + 8, 106, br[0])
        for x in range(bx - 9, bx + 10, 3):
            c.set(x, 99, br[1]); c.set(x + 1, 99, br[3])
        hline(c, bx - 10, bx + 10, 93, (170, 60, 30))
        for k in range(-8, 9, 3):
            c.set(bx + k, 92, (255, 150 + (k * 13 + t * 40) % 80, 60))
        flame(c, bx, 92, t, bx, .9)
        smoke(c, bx + 1, 78, t, 7, (226, 220, 214), .42, 5, 12, 3)
    # columns (outside the cast band), lit from the apse side
    col_rp = [(96, 82, 76), (150, 134, 120), (196, 182, 164), (226, 214, 196), (248, 242, 228)]
    for x0 in (10, 46, 314, 350):
        light = .78 if x0 < AX else .22
        column(c, x0, x0 + 24, 30, 136, col_rp, flute=4, light=light)
        c.rect(x0 - 5, 18, x0 + 29, 29, col_rp[3]); hline(c, x0 - 5, x0 + 29, 18, col_rp[4]); hline(c, x0 - 5, x0 + 29, 29, col_rp[0])
        c.rect(x0 - 3, 22, x0 + 27, 25, col_rp[2]); hline(c, x0 - 3, x0 + 27, 25, col_rp[1])
        for vx in (x0 - 3, x0 + 25):                                      # volutes
            ell(c, vx + 1.5, 27, 3, 3, col_rp[3]); c.set(vx + 1, 27, col_rp[0]); c.set(vx + 2, 26, col_rp[4])
        c.rect(x0 - 5, 137, x0 + 29, 147, col_rp[2]); hline(c, x0 - 5, x0 + 29, 137, col_rp[4])
        hline(c, x0 - 4, x0 + 28, 141, col_rp[1]); hline(c, x0 - 4, x0 + 28, 142, col_rp[3]); hline(c, x0 - 5, x0 + 29, 147, col_rp[0])
    # long hanging banners between the columns (end above the cast band)
    for bx in (86, 274):
        cl2 = [(40, 34, 90), (60, 54, 130), (86, 80, 166), (126, 120, 196), (170, 166, 222)]
        hline(c, bx - 3, bx + 27, 18, gd[2]); hline(c, bx - 3, bx + 27, 17, gd[4])
        for y in range(19, 104):
            s = SW[(t + bx // 10) % 4] * (y - 19) / 85
            for x in range(bx, bx + 25):
                u = x - bx
                if y > 96 and abs(u - 12) < (y - 96) * 1.7:
                    continue                                              # swallow tail
                col = cl2[3] if u < 3 else cl2[1] if u > 20 else cl2[2]
                if u % 8 == 5:
                    col = cl2[1]
                if u in (1, 23):
                    col = gd[2]
                c.set(x + s, y, col)
        s = SW[(t + bx // 10) % 4] * .45
        sphere(c, bx + 12 + s, 46, 7, 7, None, rp=gd, outline=gd[0])
        ell(c, bx + 12 + s, 46, 3, 3, cl2[1]); c.set(bx + 11 + s, 45, gd[4])
    # polished floor, sun reflection, shaft of light, motes
    floor_tiles(c, 148, H - 1, '#d2c6b2', '#bcae98', '#8a7a68', k=6, rows=3, fade=(40, 30, 32), fk=.3, gloss=.08)
    hline(c, 0, W - 1, 148, (90, 74, 66))
    for x in range(108, 277):
        c.set(x, 148, st[0])
    for y in range(152, H):                                               # the emblem glints in the polish
        for x in range(172, 213):
            if abs(x - 192) < 20 - (y - 152) * .4:
                tint(c, x, y, (255, 214, 130), .22 * (1 - (y - 152) / 40))
    beam(c, (170, 214), (150, 250), 16, H - 1, '#fff2cc', (.12, .15, .13, .16)[t])
    motes(c, t, 34, 3, 156, 236, 24, 176)
    vignette(c, .4)
    return c


# ======================================================================= throne room
def drapes(c, x0, x1, y0, y1, rp, period=22, seed=0, t=0, sway=0):
    """Hanging velvet: vertical folds shaded as rounded tubes (lit left crest, deep valley on the right),
    folds pinch toward the top, hem with a lit lip."""
    for x in range(x0, x1 + 1):
        for y in range(y0, y1 + 1):
            f = (y - y0) / max(1, y1 - y0)
            col_i = (x - x0) // period
            ph = ((x - x0) + math.sin(y * .045 + col_i * 1.7 + seed) * 1.2 * f + sway * f) / period
            u = ph - math.floor(ph)
            k = math.cos((u - .32) * math.tau)                           # crest at u .32, valley opposite
            i = 4 if k > .93 else 3 if k > .55 else 2 if k > -.15 else 1 if k > -.75 else 0
            c.set(x, y, rp[i])


def gold_trim(c, x0, x1, y, gd):
    hline(c, x0, x1, y, gd[4]); hline(c, x0, x1, y + 1, gd[2]); hline(c, x0, x1, y + 2, gd[1])


@_fit
def throne_room(t):
    c = new()
    vel = [(54, 8, 20), (92, 16, 30), (132, 28, 42), (170, 50, 58), (206, 92, 88)]
    gd = gold_ramp()
    drapes(c, 0, W - 1, 0, 147, vel, 26, 2)
    glow(c, 192, 0, 140, '#ffcf80', (.3, .36, .32, .38)[t], 110)          # chandelier light from above
    for y in range(80, 148):                                              # drapes darken toward the floor
        trect(c, 0, y, W - 1, y, DARK, (y - 80) / 68 * .35)
    # valance: scalloped swags with gold fringe
    c.rect(0, 0, W - 1, 12, vel[1]); hline(c, 0, W - 1, 10, vel[3]); gold_trim(c, 0, W - 1, 12, gd)
    for x0 in range(0, W, 32):
        for x in range(x0, x0 + 32):
            u = (x - x0) / 32
            yb = 15 + math.sin(u * math.pi) * 8
            for y in range(15, int(yb) + 1):
                c.set(x, y, vel[3] if y < 15 + (yb - 15) * .4 else vel[2] if y < yb - 1 else vel[1])
            c.set(x, yb + 1, gd[3]); c.set(x, yb + 2, gd[2])
            if x % 3 == 0:
                vline(c, x, yb + 2, yb + 5, gd[2]); c.set(x, yb + 6, gd[1])
        sphere(c, x0, 16, 3, 3, None, rp=gd)
    # dais at the back: top at y 118, three low steps to the floor (wide, floor-level)
    st = [(70, 56, 60), (112, 96, 96), (156, 140, 134), (196, 182, 172), (226, 216, 206)]
    for i, (x0, x1, y0, y1) in enumerate(((132, 252, 112, 119), (116, 268, 120, 129), (100, 284, 130, 139), (84, 300, 140, 147))):
        c.rect(x0, y0, x1, y1, st[2]); hline(c, x0, x1, y0, st[4]); hline(c, x0, x1, y0 + 1, st[3])
        hline(c, x0, x1, y1, st[0]); vline(c, x1, y0, y1, st[1])
        gold_trim(c, x0, x1, y0 + 3, gd) if i == 0 else None
    for y in range(120, 148):                                             # carpet up the steps
        w = 22 + (y - 120) * .25
        c.rect(192 - w, y, 192 + w, y, vel[2] if (y - 120) % 10 > 1 else vel[1])
        vline(c, 192 - w, y, y, gd[3]); vline(c, 192 + w, y, y, gd[1])
    # throne: gilded frame, tufted velvet back, crest of three points with gems, lion-paw arms
    TX = 192
    back = _poly_mask([(TX - 30, 108), (TX - 30, 44), (TX - 22, 30), (TX - 12, 34), (TX, 16), (TX + 12, 34), (TX + 22, 30),
                       (TX + 30, 44), (TX + 30, 108)])
    shade_mask(c, back, gd)
    for (x, y) in back:
        if (x, y - 1) not in back:
            c.set(x, y, gd[4])
    inner = _poly_mask([(TX - 22, 104), (TX - 22, 48), (TX - 14, 40), (TX, 30), (TX + 14, 40), (TX + 22, 48), (TX + 22, 104)])
    for (x, y) in inner:
        u = (x - TX) / 22
        col = vel[3] if u < -.6 else vel[2] if u < .5 else vel[1]
        c.set(x, y, col)
    for yy in range(46, 104, 10):                                         # button tufting, diamond pleats
        for xx in range(TX - 18, TX + 19, 12):
            ox = xx + (6 if (yy // 10) % 2 else 0)
            if (ox, yy) in inner:
                c.line(ox - 5, yy - 5, ox, yy, vel[1]); c.line(ox, yy, ox + 5, yy - 5, vel[1])
                c.line(ox - 5, yy - 4, ox - 1, yy, vel[3])
                c.set(ox, yy, gd[3]); c.set(ox + 1, yy + 1, gd[1])
    for (x, y) in inner:
        if any((x + dx, y + dy) not in inner for dx, dy in ((1, 0), (-1, 0), (0, -1))):
            c.set(x, y, gd[1])
    for (gx, gy, gcol) in ((TX, 22, '#3a7ae0'), (TX - 22, 34, '#d03a4a'), (TX + 22, 34, '#d03a4a')):
        sphere(c, gx, gy, 3.5, 3.5, gcol, outline=(30, 20, 40)); c.set(gx - 1, gy - 2, (255, 255, 255))
        vline(c, gx, gy - 9, gy - 5, gd[3]); c.set(gx, gy - 10, (255, 248, 210))
    c.rect(TX - 26, 92, TX + 26, 102, vel[2]); hline(c, TX - 26, TX + 26, 92, vel[4]); hline(c, TX - 26, TX + 26, 93, vel[3])
    gold_trim(c, TX - 28, TX + 28, 102, gd)
    for sx in (-1, 1):                                                    # arms + paw feet
        ax0 = TX + sx * 30
        c.rect(min(ax0, ax0 + sx * 8), 76, max(ax0, ax0 + sx * 8), 108, gd[2])
        vline(c, min(ax0, ax0 + sx * 8), 76, 108, gd[3]); vline(c, max(ax0, ax0 + sx * 8), 76, 108, gd[1])
        sphere(c, ax0 + sx * 4, 76, 6, 5, None, rp=gd, outline=gd[0])
        ell(c, ax0 + sx * 4, 110, 6, 3, gd[2]); hline(c, ax0 + sx * 4 - 5, ax0 + sx * 4 + 5, 108, gd[4])
        for k in (-3, 0, 3):
            c.set(ax0 + sx * 4 + k, 112, gd[0])
    # pillars (outside the cast band) with gilded capitals and bases
    pil = [(104, 92, 84), (160, 146, 128), (206, 194, 170), (232, 222, 200), (250, 246, 232)]
    for x0 in (8, 44, 316, 352):
        column(c, x0, x0 + 24, 28, 136, pil, flute=4, light=.3)
        c.rect(x0 - 4, 18, x0 + 28, 27, gd[2]); hline(c, x0 - 4, x0 + 28, 18, gd[4]); hline(c, x0 - 4, x0 + 28, 19, gd[3])
        hline(c, x0 - 4, x0 + 28, 27, gd[0]); hline(c, x0 - 2, x0 + 26, 23, gd[1])
        for k in range(x0 - 2, x0 + 27, 5):
            c.set(k, 21, gd[4]); c.set(k + 1, 25, gd[1])
        c.rect(x0 - 4, 136, x0 + 28, 147, gd[2]); hline(c, x0 - 4, x0 + 28, 136, gd[4]); hline(c, x0 - 4, x0 + 28, 147, gd[0])
        hline(c, x0 - 3, x0 + 27, 141, gd[1]); hline(c, x0 - 3, x0 + 27, 142, gd[3])
    # royal banners: swallow-tailed, gold crown device, sway
    ban = [(20, 30, 76), (32, 50, 118), (46, 70, 156), (76, 104, 190), (126, 152, 220)]
    for bx in (92, 266):
        hline(c, bx - 4, bx + 29, 30, gd[2]); hline(c, bx - 4, bx + 29, 29, gd[4]); sphere(c, bx - 5, 30, 2.5, 2.5, None, rp=gd)
        sphere(c, bx + 30, 30, 2.5, 2.5, None, rp=gd)
        sw = SW[(t + bx // 30) % 4]
        for y in range(31, 106):
            s = sw * 1.2 * (y - 31) / 75
            for x in range(bx, bx + 26):
                u = x - bx
                if y > 96 and abs(u - 12.5) < (y - 96) * 1.6:
                    continue
                col = ban[3] if u < 3 else ban[1] if u > 21 else ban[2]
                if u in (1, 24):
                    col = gd[2]
                c.set(x + s, y, col)
        s = sw * .5
        crown = _poly_mask([(bx + 4 + s, 66), (bx + 4 + s, 52), (bx + 8 + s, 58), (bx + 13 + s, 48), (bx + 18 + s, 58),
                            (bx + 22 + s, 52), (bx + 22 + s, 66)])
        shade_mask(c, crown, gd)
        hline(c, bx + 4 + s, bx + 22 + s, 66, gd[0]); c.set(bx + 13 + s, 47, gd[4])
        for gx in (8, 13, 18):
            c.set(bx + gx + s, 62, (200, 40, 60))
    # torches on the pillars
    for tx in (32, 352):
        torch(c, tx + (24 if tx < 192 else -24) * 0 + (2 if tx < 192 else -2) * 0, 70, t, tx, 46)
    # floor: dark marble, red runner with gold borders in perspective
    floor_tiles(c, 148, H - 1, '#4a3a40', '#3a2c32', '#1c1418', k=5, rows=3, fade=(20, 10, 16), fk=.3, gloss=.06)
    hline(c, 0, W - 1, 148, (30, 20, 24))
    for y in range(148, H):
        f = (y - 148) / 43
        w = 30 + f * 40
        for x in range(int(192 - w), int(192 + w) + 1):
            u = abs(x - 192) / w
            col = vel[2] if (y // 6) % 2 else mix(vel[2], vel[1], .4)
            if u > .9:
                col = gd[3] if x < 192 else gd[2]
            elif u > .84:
                col = vel[0]
            c.set(x, y, col)
        if (y - 150) % 14 == 6:
            c.rect(190, y - 1, 194, y + 1, gd[2]); c.set(192, y - 2, gd[4]); c.set(192, y + 2, gd[1])
            c.set(188, y, gd[1]); c.set(196, y, gd[1])
    motes(c, t, 30, 8, 80, 304, 20, 168, (255, 220, 150), .5)
    vignette(c, .5)
    return c


# ======================================================================= library
BOOKS = ['#8a2a3a', '#2a4a7a', '#3a6a4a', '#9a7a32', '#5a3a6a', '#2a5a6a', '#a04a2a', '#6a4a30', '#3a3a50']


def bookcase(c, x0, y0, x1, y1, seed, wood=None, bay=28):
    """Bookcase: dark bays, 4-px shelves with lit lip + shadow below, books 4-8 px wide with lit/shaded spines,
    gilt bands, title labels, leaning books, gaps, the odd jar or skull; carcass sides with bevels."""
    r = random.Random(seed)
    wd = wood or [(40, 24, 18), (70, 44, 28), (104, 68, 42), (140, 96, 60), (176, 132, 88)]
    c.rect(x0, y0, x1, y1, (26, 16, 14))
    sy = y0 + 4
    while sy + bay <= y1 + 1:
        bot = sy + bay - 5                                                # book base (top of the shelf board)
        bx = x0 + 5
        while bx < x1 - 6:
            roll = r.random()
            if roll < .06:
                bx += r.randint(5, 9); continue
            if roll < .1 and bx < x1 - 16:                                # a small object instead of books
                kind = r.randint(0, 2)
                if kind == 0:
                    sphere(c, bx + 4, bot - 4, 4.5, 4.5, '#d8d0b8', outline=wd[0])     # skull
                    c.rect(bx + 2, bot - 4, bx + 3, bot - 3, (30, 20, 20)); c.rect(bx + 5, bot - 4, bx + 6, bot - 3, (30, 20, 20))
                    hline(c, bx + 2, bx + 6, bot, (200, 190, 168))
                elif kind == 1:
                    c.rect(bx + 1, bot - 10, bx + 8, bot, (70, 110, 100)); vline(c, bx + 2, bot - 9, bot - 1, (150, 200, 180))
                    c.rect(bx + 2, bot - 12, bx + 7, bot - 11, (120, 80, 50)); hline(c, bx + 1, bx + 8, bot - 6, (110, 160, 140))
                else:
                    for k in range(4):                                    # stack lying flat
                        bc = ramp(r.choice(BOOKS))
                        c.rect(bx, bot - 3 - k * 3, bx + 12 - k, bot - k * 3, bc[2]); hline(c, bx, bx + 12 - k, bot - 3 - k * 3, bc[3])
                        vline(c, bx + 12 - k, bot - 2 - k * 3, bot - k * 3, (226, 216, 190))
                bx += 13; continue
            bw = r.choice((4, 5, 5, 6, 6, 7, 8)); h = r.randint(14, bay - 8)
            xe = min(x1 - 6, bx + bw - 1)
            bc = ramp(r.choice(BOOKS))
            lean = r.random() < .07 and xe < x1 - 12
            for x in range(bx, xe + 1):
                u = (x - bx) / max(1, xe - bx)
                col = bc[3] if u < .2 else bc[2] if u < .75 else bc[1]
                if lean:
                    sh = int((bot - (bot - h)) * .35 * (x - bx) / max(1, bw))
                    vline(c, x + 2, bot - h + 2 + sh // 3, bot, col)
                else:
                    vline(c, x, bot - h + 1, bot, col)
            if not lean:
                hline(c, bx, xe, bot - h + 1, bc[4])
                for yb in (bot - h + 4, bot - 3):
                    hline(c, bx + 1, xe - 1, yb, (210, 170, 80)); c.set(bx + 1, yb, (240, 210, 130))
                if bw >= 6 and r.random() < .5:
                    c.rect(bx + 1, bot - h + 7, xe - 1, bot - h + 10, mix(bc[4], (240, 230, 200), .4))
                    hline(c, bx + 2, xe - 2, bot - h + 8, bc[1])
            bx = xe + 1 + (2 if lean else 0)
        c.rect(x0, bot + 1, x1, bot + 4, wd[2]); hline(c, x0, x1, bot + 1, wd[4]); hline(c, x0, x1, bot + 2, wd[3])
        hline(c, x0, x1, bot + 4, wd[0])
        trect(c, x0 + 4, sy, x1 - 4, sy + 3, DARK, .45)                    # shadow under the shelf above
        sy += bay
    for (a, b) in ((x0, x0 + 4), (x1 - 4, x1)):                            # carcass sides
        c.rect(a, y0, b, y1, wd[2]); vline(c, a, y0, y1, wd[4]); vline(c, a + 1, y0, y1, wd[3]); vline(c, b, y0, y1, wd[0])
    c.rect(x0, y0, x1, y0 + 3, wd[3]); hline(c, x0, x1, y0, wd[4]); hline(c, x0, x1, y0 + 3, wd[0])


def arch_window(c, x0, y0, x1, y1, sky, frame, inside=None, mull=True):
    """Round-topped window: gradient glass, 3-px frame with lit inner bevel, mullion + transom, optional scenery."""
    w = (x1 - x0) / 2; cx = (x0 + x1) / 2
    fr = [C(f) for f in frame] if isinstance(frame, list) else ramp(frame)
    def ins(x, y):
        return x0 <= x <= x1 and y <= y1 and (y >= y0 + w or ((x - cx) / w) ** 2 + ((y - (y0 + w)) / w) ** 2 <= 1)
    for y in range(int(y0) - 4, int(y1) + 5):
        for x in range(int(x0) - 4, int(x1) + 5):
            if ins(x, y):
                c.set(x, y, sky((y - y0) / max(1, y1 - y0), x, y))
            else:
                near = [k for k in range(1, 5) if any(ins(x + dx * k, y + dy * k) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))]
                if near:
                    k = near[0]
                    c.set(x, y, (fr[3] if x > cx else fr[2]) if k == 1 else fr[2] if k == 2 else fr[1] if k == 3 else fr[0])
    if inside:
        inside(ins)
    if mull:
        m = int(cx)
        c.rect(m - 1, y0 + 1, m + 1, y1, fr[2]); vline(c, m - 1, y0 + 1, y1, fr[3]); vline(c, m + 1, y0 + 1, y1, fr[0])
        ty = int(y0 + w + (y1 - y0 - w) * .45)
        c.rect(x0, ty, x1, ty + 2, fr[2]); hline(c, x0, x1, ty, fr[3]); hline(c, x0, x1, ty + 2, fr[0])
    return ins


@_fit
def library(t):
    c = new()
    wd = [(36, 22, 16), (60, 38, 26), (88, 58, 38), (118, 82, 54), (152, 112, 76)]
    c.rect(0, 0, W - 1, 147, wd[1])
    for x in range(132, 252, 30):                                        # panelled wall between the cases
        c.rect(x + 4, 6, x + 26, 140, wd[2]); frame_box(c, x + 4, 6, x + 26, 140, wd[3], wd[0])
    bookcase(c, 0, 0, 134, 147, 21)
    bookcase(c, 250, 0, W - 1, 147, 22)
    # tall arched window: dusk sky, a skyline of spires, one lit tower window
    sky_st = [(250, 214, 170), (236, 176, 150), (170, 150, 180), (96, 104, 150)]
    def sky(f, x, y):
        f = 1 - f
        i = min(2, int(f * 3)); g = f * 3 - i
        return mix(sky_st[i], sky_st[i + 1], round(g * 4) / 4)
    def inside(ins):
        for x in range(150, 236):
            h = 100 - vn2(x, 0, 10, 3) * 8 - (26 if 168 < x < 174 else 0) - (36 if x in range(204, 207) else 0) - (16 if 210 < x < 216 else 0)
            if 166 < x < 176:
                h = min(h, 92 - (171 - abs(x - 171) * 4 if abs(x - 171) < 5 else 0) * 0)
            for y in range(int(h), 124):
                if ins(x, y):
                    c.set(x, y, (84, 72, 104) if y > h else (120, 104, 138))
        for (wx, wy) in ((171, 84), (205, 72), (190, 104), (222, 98)):
            if ins(wx, wy):
                c.rect(wx, wy, wx + 1, wy + 2, (255, 210, 120))
        for (cx_, cy_, rx_) in ((176, 40, 14), (214, 58, 10)):
            for y in range(cy_ - 3, cy_ + 3):
                for x in range(cx_ - rx_, cx_ + rx_):
                    if ins(x, y) and ((x - cx_) / rx_) ** 2 + ((y - cy_) / 3) ** 2 < 1:
                        c.set(x, y, (255, 226, 200) if y < cy_ else (226, 170, 160))
    frame = [(40, 26, 20), (72, 48, 32), (110, 76, 50), (150, 108, 72), (186, 146, 104)]
    arch_window(c, 152, 12, 232, 120, sky, frame, inside)
    c.rect(142, 122, 242, 128, frame[2]); hline(c, 142, 242, 122, frame[4]); hline(c, 142, 242, 123, frame[3])
    hline(c, 142, 242, 128, frame[0])
    # curtains with soft folds + tasselled tie-backs
    cu = [(70, 14, 22), (108, 26, 34), (146, 42, 48), (178, 72, 70), (210, 116, 102)]
    for x0, x1, side in ((136, 156, -1), (228, 248, 1)):
        for x in range(x0, x1 + 1):
            for y in range(4, 128):
                pinch = 0 if y < 60 else (y - 60) / 68
                ph = ((x - x0) + side * pinch * 6) / 7
                u = ph - math.floor(ph)
                k = math.cos((u - .3) * math.tau)
                if 58 < y < 70 and abs((x - x0) - (x1 - x0) / 2) > (x1 - x0) / 2 - 3:
                    pass
                c.set(x, y, cu[4 if k > .92 else 3 if k > .5 else 2 if k > -.2 else 1 if k > -.8 else 0])
        gdr = gold_ramp()
        c.rect(x0, 62, x1, 67, gdr[2]); hline(c, x0, x1, 62, gdr[4]); hline(c, x0, x1, 67, gdr[0])
        tx = x0 + 2 if side < 0 else x1 - 2
        c.rect(tx - 2, 68, tx + 2, 72, gdr[2]); c.poly([(tx - 3, 72), (tx + 3, 72), (tx + 4, 82), (tx - 4, 82)], gdr[2])
        for k in range(-3, 4, 2):
            vline(c, tx + k, 74, 82, gdr[3] if k < 0 else gdr[1])
    c.rect(130, 0, 254, 4, wd[0]); hline(c, 130, 254, 4, wd[3])
    for x in range(132, 252, 6):
        c.set(x, 3, wd[4])
    # rolling ladder on its brass rail (outside the cast band)
    hline(c, 250, W - 1, 8, (196, 156, 76)); hline(c, 250, W - 1, 9, (130, 96, 40))
    lw = [(58, 38, 26), (100, 68, 44), (146, 104, 66), (184, 140, 92), (214, 178, 128)]
    for (a, b) in ((330, 346), (354, 370)):
        c.line(a, 8, b, 148, lw[2], 3); c.line(a - 1, 8, b - 1, 148, lw[3]); c.line(a + 1, 8, b + 1, 148, lw[0])
    for y in range(18, 146, 14):
        f = y / 148
        x0_, x1_ = 330 + 16 * f, 354 + 16 * f
        c.rect(x0_ + 2, y, x1_ - 2, y + 1, lw[2]); hline(c, x0_ + 2, x1_ - 2, y, lw[4]); hline(c, x0_ + 2, x1_ - 2, y + 2, lw[0])
    for x in (345, 369):
        c.rect(x - 1, 147, x + 3, 150, (40, 36, 40)); c.set(x + 1, 151, (20, 18, 22))
    # floor: warm planks + a patterned rug
    floor_planks(c, 148, H - 1, '#7a5034', '#6c4630', '#3a2418', k=8, fade=(20, 12, 10), fk=.35)
    hline(c, 0, W - 1, 148, wd[0])
    rg = [(70, 20, 30), (120, 36, 44), (170, 70, 60), (210, 150, 90), (236, 206, 150)]
    for y in range(158, 188):
        f = (y - 158) / 30
        w = 110 + f * 24
        for x in range(int(192 - w), int(192 + w) + 1):
            u, v = abs(x - 192) / w, abs(y - 173) / 15
            col = rg[1]
            if u > .95 or v > .86:
                col = rg[3] if (x + y) % 4 else rg[2]
            elif u > .9 or v > .74:
                col = rg[0]
            elif abs(u - .45) < .03 or abs(v - .4) < .06:
                col = rg[2]
            elif (u * 10 + v * 6) % 2 < .2:
                col = rg[3]
            c.set(x, y, col)
        if y == 187:
            for x in range(int(192 - w), int(192 + w) + 1, 3):
                c.set(x, y + 1, rg[4])
    # reading desk + banker's lamp + open book (left)
    dk = [(52, 30, 20), (90, 58, 36), (128, 86, 54), (164, 120, 80), (196, 156, 110)]
    c.rect(4, 128, 70, 135, dk[2]); hline(c, 4, 70, 128, dk[4]); hline(c, 4, 70, 129, dk[3]); hline(c, 4, 70, 135, dk[0])
    for lx in (8, 62):
        c.rect(lx, 136, lx + 4, 168, dk[1]); vline(c, lx, 136, 168, dk[3]); vline(c, lx + 4, 136, 168, dk[0])
    c.rect(14, 136, 58, 144, dk[1]); hline(c, 14, 58, 136, dk[0]); c.rect(32, 139, 40, 140, (210, 176, 96))
    glow(c, 26, 112, 44 + t % 2 * 2, '#ffd890', .45)
    vline(c, 26, 112, 127, (196, 160, 80)); c.rect(20, 126, 32, 127, (150, 118, 50))
    shade = _poly_mask([(14, 116), (38, 116), (34, 106), (18, 106)])
    shade_mask(c, shade, [(14, 54, 34), (24, 84, 52), (36, 116, 72), (80, 160, 110), (140, 210, 160)])
    hline(c, 15, 37, 117, (255, 234, 170)); hline(c, 18, 34, 118, (255, 220, 140))
    for x in range(42, 66):                                              # open book: curved pages
        dy = abs(x - 54) * .15
        vline(c, x, 122 + dy, 127, (240, 232, 210) if x < 54 else (222, 212, 190))
        if x % 3 == 0 and x != 54:
            c.set(x, 124 + dy, (150, 140, 124))
    vline(c, 54, 122, 127, (150, 136, 116))
    c.rect(66, 120, 69, 127, (30, 30, 40)); c.line(68, 120, 74, 108, (240, 236, 230)); c.line(69, 120, 75, 109, (200, 196, 190))
    # globe on its stand (right)
    gl = [(20, 50, 80), (36, 80, 120), (60, 120, 160), (110, 170, 200), (190, 226, 240)]
    sphere(c, 342, 126, 15, 15, None, rp=gl, outline=gl[0])
    for (ex, ey, rx_, ry_) in ((336, 120, 6, 4), (348, 130, 5, 6), (334, 132, 3, 3)):
        ell(c, ex, ey, rx_, ry_, (110, 150, 90), cond=lambda x, y: math.hypot(x - 342, y - 126) < 14)
        ell(c, ex - 1, ey - 1, rx_ * .5, ry_ * .4, (160, 196, 120), cond=lambda x, y: math.hypot(x - 342, y - 126) < 14)
    c.set(335, 117, (230, 250, 255)); c.set(336, 116, (230, 250, 255))
    br = gold_ramp()
    for k in range(70):
        a = math.pi * .15 + k / 69 * math.pi * 1.25
        c.set(342 + math.cos(a) * 18, 126 + math.sin(a) * 18, br[2] if math.cos(a) < 0 else br[1])
    c.rect(340, 144, 344, 166, dk[2]); vline(c, 340, 144, 166, dk[3]); c.rect(330, 166, 354, 169, dk[2]); hline(c, 330, 354, 166, dk[4])
    # window light on the floor + dust motes
    beam(c, (160, 224), (172, 300), 124, H - 1, '#fff2d0', (.16, .2, .18, .21)[t])
    motes(c, t, 34, 4, 160, 270, 24, 176)
    vignette(c, .45)
    return c


# ======================================================================= office
def tower(c, x0, x1, top, base, body, seed, win_on, win_off, p=.35, t=0, cond=None, gx=6, gy=7):
    """Skyscraper: lit left face, shaded right side face, window grid (lit windows warm with a glint, unlit ones
    catching the sky), parapet, optional setback + antenna / water tank."""
    r = random.Random(seed)
    rp = ramp(body) if isinstance(body, str) else body
    def put(x, y, col):
        if cond is None or cond(x, y):
            c.set(x, y, col)
    side = max(2, (x1 - x0) // 6)
    setback = r.random() < .45 and x1 - x0 > 16
    for y in range(top, base + 1):
        sb = 3 if setback and y < top + (base - top) * .25 else 0
        for x in range(x0 + sb, x1 - sb + 1):
            col = rp[2] if x < x1 - sb - side else rp[1]
            if x == x0 + sb:
                col = rp[3]
            put(x, y, col)
        if y == top or (setback and y == int(top + (base - top) * .25)):
            for x in range(x0 + sb, x1 - sb + 1):
                put(x, y, rp[4] if x < x1 - sb - side else rp[2])
    for y in range(top + 4, base - 2, gy):
        for x in range(x0 + 3, x1 - side - 2, gx):
            sb = 3 if setback and y < top + (base - top) * .25 else 0
            if x < x0 + sb + 2 or x + 2 > x1 - sb - side:
                continue
            on = n2(x, y, seed) < p and not (n2(x, y, seed + 1) < .15 and t % 2)
            for yy in range(y, y + 4):
                for xx in range(x, x + 3):
                    put(xx, yy, (win_on if yy < y + 2 else mix(win_on, rp[1], .35)) if on else (mix(win_off, (255, 255, 255), .25) if yy == y else win_off))
            if on:
                put(x, y, mix(win_on, (255, 255, 240), .5))
    if r.random() < .5:
        ax = (x0 + x1) // 2
        for y in range(top - 10, top):
            put(ax, y, rp[1])
        put(ax, top - 11, (255, 80, 70) if t % 2 == 0 else (120, 40, 40))
    elif r.random() < .5:
        tx = x0 + 4
        for y in range(top - 6, top):
            for x in range(tx, tx + 6):
                put(x, y, rp[1] if x > tx + 3 else rp[2])
        put(tx, top - 7, rp[3]); put(tx + 5, top - 7, rp[1])


@_fit
def office(t):
    c = new()
    wall = [(140, 146, 158), (170, 176, 188), (198, 202, 210), (220, 224, 230), (240, 242, 246)]
    c.rect(0, 0, W - 1, 147, wall[2])
    c.rect(0, 0, W - 1, 13, wall[3]); hline(c, 0, W - 1, 13, wall[1]); hline(c, 0, W - 1, 14, wall[0])
    for i, x in enumerate((64, 192, 320)):                               # recessed light panels, one flickers off
        on = not (i == 2 and t == 3)
        c.rect(x - 30, 3, x + 30, 9, (252, 252, 255) if on else (206, 210, 216))
        frame_box(c, x - 31, 2, x + 31, 10, (180, 184, 192), (150, 154, 162))
        for k in range(x - 26, x + 27, 8):
            vline(c, k, 4, 8, (232, 236, 244) if on else (196, 200, 206))
        if on:
            glow(c, x, 14, 46, '#ffffff', .22, 20)
    # window wall with the skyline (all above the cast band's floor detail)
    WX0, WX1, WY0, WY1 = 92, 378, 24, 112
    sky = ['#5a8ed0', '#82acdc', '#a8c6e6', '#cfdeee', '#e4ecf2']
    grad(c, WY0, WY1, sky, WX0, WX1)
    inwin = lambda x, y: WX0 <= x <= WX1 and WY0 <= y <= WY1
    for (cx, cy, rx) in ((150, 40, 26), (300, 32, 20), (360, 52, 12)):
        cloud(c, cx + PP[t], cy, rx, '#f6f9fc', '#c6d6ea', seed=cx)
    r = random.Random(13)
    for layer, (col, p) in enumerate(((mix(C('#8ea4c2'), (210, 222, 236), .35), .0), (C('#7088aa'), .18), (C('#566c90'), .3))):
        x = WX0 - r.randint(0, 10)
        while x < WX1:
            w = r.randint(16, 34); h = r.randint(24, 70) - layer * 6
            base = WY1
            tower(c, x, min(WX1 + 8, x + w), base - h, base, [mix(col, DARK, .35), mix(col, DARK, .15), col,
                  mix(col, (255, 255, 255), .2), mix(col, (255, 255, 255), .4)], x * 7 + layer, (255, 230, 170),
                  mix(col, (40, 60, 100), .3), p, t, inwin)
            x += w + r.randint(2, 8) - layer * 2
    for y in range(WY0, WY1 + 1):                                        # glass sheen: two soft diagonal bands
        for x in range(WX0, WX1 + 1):
            d = (x + y * .9) % 96
            if d < 10:
                tint(c, x, y, (255, 255, 255), .18 * math.sin(d / 10 * math.pi), 6)
            elif 14 < d < 17:
                tint(c, x, y, (255, 255, 255), .12, 6)
    fr = [(60, 64, 74), (90, 96, 108), (120, 126, 138), (160, 166, 178), (200, 206, 216)]
    for xx in range(WX0 - 4, WX1 + 4, 48):
        c.rect(xx, WY0, xx + 3, WY1, fr[2]); vline(c, xx, WY0, WY1, fr[3]); vline(c, xx + 3, WY0, WY1, fr[0])
    c.rect(WX0 - 4, WY0 - 4, WX1 + 4, WY0 - 1, fr[2]); hline(c, WX0 - 4, WX1 + 4, WY0 - 4, fr[3]); hline(c, WX0 - 4, WX1 + 4, WY0 - 1, fr[0])
    c.rect(WX0 - 4, WY1 + 1, WX1 + 4, WY1 + 8, wall[3]); hline(c, WX0 - 4, WX1 + 4, WY1 + 1, wall[4]); hline(c, WX0 - 4, WX1 + 4, WY1 + 8, wall[0])
    # lower wall: light timber wainscot
    wd = [(110, 92, 72), (150, 128, 100), (186, 164, 130), (210, 192, 160), (232, 218, 190)]
    c.rect(0, 122, W - 1, 147, wd[2]); hline(c, 0, W - 1, 122, wd[4]); hline(c, 0, W - 1, 123, wd[3])
    for x in range(0, W, 48):
        vline(c, x, 124, 147, wd[1]); vline(c, x + 1, 124, 147, wd[3])
    # workstation (left): desk, monitor with scrolling code, keyboard, mug, phone
    dk = [(110, 104, 96), (160, 152, 140), (204, 196, 180), (226, 220, 206), (244, 240, 230)]
    c.rect(2, 110, 82, 115, dk[2]); hline(c, 2, 82, 110, dk[4]); hline(c, 2, 82, 115, dk[0])
    c.rect(4, 116, 80, 148, dk[1]); c.rect(6, 118, 34, 146, dk[2]); frame_box(c, 6, 118, 34, 146, dk[3], dk[0])
    hline(c, 7, 33, 132, dk[0]); c.rect(18, 124, 22, 125, dk[4]); c.rect(18, 138, 22, 139, dk[4])
    c.rect(22, 72, 66, 102, (28, 30, 36)); c.rect(25, 75, 63, 99, (24, 44, 78)); hline(c, 22, 66, 72, (70, 74, 84))
    for i in range(7):
        y = 77 + ((i * 3 + t * 3) % 21)
        ind = (i * 3) % 4 * 2
        hline(c, 28 + ind, min(60, 28 + ind + 8 + (i * 7 + t) % 16), y, (150, 210, 250) if i % 3 else (250, 200, 110))
    c.rect(41, 103, 47, 108, (40, 42, 50)); c.rect(34, 108, 54, 109, (60, 62, 70))
    c.rect(6, 106, 26, 109, (70, 72, 82)); hline(c, 6, 26, 106, (120, 122, 132))
    for x in range(8, 26, 3):
        c.set(x, 107, (150, 152, 160))
    c.rect(70, 100, 76, 109, (240, 240, 240)); vline(c, 70, 100, 109, (255, 255, 255)); vline(c, 76, 101, 109, (190, 190, 196))
    c.rect(77, 103, 79, 106, (240, 240, 240)); hline(c, 71, 75, 101, (110, 64, 40))
    smoke(c, 73, 96, t, 3, (255, 255, 255), .4, 2, 6, 1.5)
    # office chair (pulled out, outside the band's centre)
    ch = [(20, 22, 30), (36, 40, 52), (54, 60, 76), (80, 88, 108), (120, 128, 150)]
    c.rect(52, 112, 74, 132, ch[2]); vline(c, 52, 112, 132, ch[3]); vline(c, 74, 112, 132, ch[0]); hline(c, 52, 74, 112, ch[4])
    c.rect(48, 133, 78, 139, ch[2]); hline(c, 48, 78, 133, ch[3]); hline(c, 48, 78, 139, ch[0])
    c.rect(62, 140, 64, 160, ch[1]); hline(c, 50, 76, 161, ch[1]); hline(c, 50, 76, 162, ch[0])
    for wx in (50, 63, 76):
        c.rect(wx - 1, 163, wx + 1, 165, (16, 16, 20))
    # water cooler + potted plant (right)
    cl = [(150, 154, 162), (196, 200, 206), (222, 224, 228), (238, 240, 242), (252, 252, 254)]
    c.rect(308, 98, 330, 148, cl[2]); vline(c, 308, 98, 148, cl[4]); vline(c, 330, 98, 148, cl[0]); hline(c, 308, 330, 98, cl[3])
    bottle = [(60, 110, 170), (90, 150, 210), (130, 186, 232), (180, 220, 248), (230, 246, 255)]
    c.rect(310, 66, 328, 96, bottle[2]); vline(c, 311, 68, 94, bottle[4]); vline(c, 313, 68, 94, bottle[3]); vline(c, 327, 66, 96, bottle[1])
    c.rect(314, 62, 324, 65, bottle[1]); hline(c, 310, 328, 66, bottle[3])
    for i in range(3):
        by = 92 - ((t + i * 2) % 4) * 6
        c.set(318 + i * 2, by, bottle[4]); c.set(319 + i * 2, by - 1, bottle[3])
    c.rect(312, 110, 314, 113, (60, 120, 200)); c.rect(324, 110, 326, 113, (210, 60, 60))
    hline(c, 310, 328, 120, cl[0])
    pl = [(26, 60, 40), (40, 96, 56), (60, 130, 72), (100, 170, 96), (160, 210, 140)]
    for k in range(9):                                                   # long leaves arching out of the pot
        a = -math.pi / 2 + (k - 4) * .32
        L = 34 - abs(k - 4) * 3
        for s in range(L):
            f = s / L
            x = 356 + math.cos(a) * s * (1 + f * .4)
            y = 126 + math.sin(a) * s + f * f * L * .55
            w = 2.5 * math.sin(f * math.pi) + .5
            for d in range(-int(w), int(w) + 1):
                c.set(x + d * .3, y + d, pl[3] if d < 0 else pl[1] if d > 0 else pl[2])
            if f > .2 and k % 2:
                c.set(x, y, pl[4])
    pot = _poly_mask([(342, 124), (370, 124), (366, 148), (346, 148)])
    shade_mask(c, pot, [(90, 40, 30), (140, 66, 44), (180, 96, 64), (210, 132, 92), (234, 176, 136)])
    hline(c, 340, 372, 124, (234, 176, 136)); hline(c, 340, 372, 125, (180, 96, 64))
    # carpet floor
    floor_tiles(c, 148, H - 1, '#7a8090', '#727888', '#5c6272', k=7, rows=3, fade=(60, 64, 76), fk=.2, lip=(160, 166, 180))
    hline(c, 0, W - 1, 148, (90, 94, 104))
    beam(c, (WX0, WX1), (WX0 - 30, WX1 + 20), WY1, H - 1, '#ffffff', .08)
    vignette(c, .22)
    return c


# ======================================================================= apartment
def picture(c, x0, y0, x1, y1, frame, draw):
    """Framed picture: 3-px moulded frame (lit top/left), passe-partout line, content via draw(x0, y0, x1, y1)."""
    fr = frame
    c.rect(x0, y0, x1, y1, fr[2])
    hline(c, x0, x1, y0, fr[4]); vline(c, x0, y0, y1, fr[3]); hline(c, x0, x1, y1, fr[0]); vline(c, x1, y0, y1, fr[1])
    hline(c, x0 + 2, x1 - 2, y1 - 2, fr[3]); vline(c, x1 - 2, y0 + 2, y1 - 2, fr[3])
    hline(c, x0 + 2, x1 - 2, y0 + 2, fr[1]); vline(c, x0 + 2, y0 + 2, y1 - 2, fr[1])
    draw(x0 + 3, y0 + 3, x1 - 3, y1 - 3)
    trect(c, x0 + 1, y1 + 1, x1 + 2, y1 + 2, DARK, .3); trect(c, x1 + 1, y0 + 2, x1 + 2, y1, DARK, .3)


@_fit
def apartment(t):
    c = new()
    wp = [(150, 120, 96), (176, 146, 116), (198, 170, 138), (214, 190, 158), (232, 214, 186)]
    c.rect(0, 0, W - 1, 147, wp[2])
    for y in range(12, 120):                                              # wallpaper: soft stripes + small damask
        for x in range(W):
            if x % 24 in (0, 1):
                c.set(x, y, wp[1] if x % 24 == 0 else wp[3])
            elif (x % 24 - 12) ** 2 * .6 + ((y % 28) - 14) ** 2 < 10 and (x % 24 - 12) ** 2 * .6 + ((y % 28) - 14) ** 2 > 4:
                c.set(x, y, mix(wp[2], wp[3], .5))
    c.rect(0, 0, W - 1, 9, wp[4]); hline(c, 0, W - 1, 9, wp[1]); hline(c, 0, W - 1, 10, wp[0])
    wc = [(100, 76, 56), (140, 110, 82), (176, 146, 112), (204, 178, 142), (228, 208, 176)]
    c.rect(0, 118, W - 1, 147, wc[2]); hline(c, 0, W - 1, 118, wc[4]); hline(c, 0, W - 1, 119, wc[3]); hline(c, 0, W - 1, 121, wc[0])
    for x in range(8, W, 48):
        frame_box(c, x, 126, x + 38, 142, wc[1], wc[3])
    for y in range(126, 148):                                             # dusk falls in: darker toward the floor
        trect(c, 0, y, W - 1, y, (40, 30, 50), .12)
    # window: evening city under a dusk sky
    WX0, WX1, WY0, WY1 = 148, 236, 26, 102
    dusk = ['#2c2e64', '#4c4a80', '#8a6a96', '#d0868a', '#f2a872', '#ffc888']
    grad(c, WY0, WY1, dusk, WX0, WX1)
    ell(c, 214, 46, 5, 5, (255, 240, 210)); ell(c, 216, 45, 5, 5, mix(C('#4c4a80'), C('#8a6a96'), .5))   # crescent moon
    for (sx, sy) in ((160, 32), (190, 38), (226, 30), (174, 50)):
        c.set(sx, sy, (240, 230, 255))
    r = random.Random(6)
    for layer, (col, p) in enumerate((((96, 76, 120), .2), ((62, 52, 96), .38))):
        x = WX0 - r.randint(0, 6)
        while x < WX1:
            w = r.randint(10, 20); h = r.randint(20, 50) - layer * 8
            tower(c, x, min(WX1 + 4, x + w), WY1 - h, WY1, [mix(col, DARK, .4), mix(col, DARK, .2), col,
                  mix(col, (255, 200, 200), .15), mix(col, (255, 210, 190), .3)], x + layer * 50, (255, 214, 140),
                  mix(col, DARK, .25), p, t, lambda x_, y_: WX0 <= x_ <= WX1 and y_ <= WY1, 5, 6)
            x += w + r.randint(1, 4)
    wf = [(150, 140, 130), (196, 188, 178), (226, 220, 210), (240, 236, 228), (252, 250, 246)]
    c.rect(WX0 - 4, WY0 - 4, WX1 + 4, WY0 - 1, wf[2]); hline(c, WX0 - 4, WX1 + 4, WY0 - 4, wf[4])
    c.rect(WX0 - 4, WY0, WX0 - 1, WY1, wf[3]); c.rect(WX1 + 1, WY0, WX1 + 4, WY1, wf[1])
    c.rect(191, WY0, 193, WY1, wf[2]); vline(c, 191, WY0, WY1, wf[4]); vline(c, 193, WY0, WY1, wf[0])
    c.rect(WX0 - 8, WY1 + 1, WX1 + 8, WY1 + 6, wf[3]); hline(c, WX0 - 8, WX1 + 8, WY1 + 1, wf[4]); hline(c, WX0 - 8, WX1 + 8, WY1 + 6, wf[0])
    # sill succulent in a clay pot
    pot = [(110, 50, 36), (156, 78, 54), (194, 110, 76), (220, 146, 106), (240, 186, 150)]
    c.rect(198, 94, 208, 101, pot[2]); vline(c, 198, 94, 101, pot[3]); vline(c, 208, 94, 101, pot[1]); hline(c, 197, 209, 94, pot[4])
    for k, (dx, dy) in enumerate(((-4, -3), (4, -3), (0, -6), (-2, -9), (3, -8))):
        sphere(c, 203 + dx, 92 + dy, 3, 2.2, None, rp=[(30, 70, 50), (50, 104, 70), (80, 140, 92), (130, 186, 130), (190, 230, 180)])
    # curtains (sway) on a rod
    cu = [(36, 54, 80), (56, 80, 112), (80, 110, 144), (116, 146, 176), (160, 186, 210)]
    for side, x0 in ((-1, 126), (1, 240)):
        for i in range(20):
            xx = x0 + i
            f = i / 19 if side > 0 else (19 - i) / 19
            for y in range(14, 112):
                off = SW[(t + i // 4) % 4] * side * f * (y - 14) / 98 * 1.5
                ph = (i + (y - 14) * .03 * side) / 10
                u = ph - math.floor(ph)
                k = math.cos((u - .3) * math.tau)
                c.set(xx + off, y, cu[4 if k > .92 else 3 if k > .45 else 2 if k > -.25 else 1 if k > -.8 else 0])
    c.rect(118, 11, 266, 13, (70, 60, 52)); hline(c, 118, 266, 11, (120, 104, 90))
    for x in (116, 266):
        sphere(c, x, 12, 3.5, 3.5, None, rp=gold_ramp())
    # pictures
    def land(x0, y0, x1, y1):
        grad(c, y0, y1, ['#8ec2e2', '#c6e0ea', '#f0e6c8'], x0, x1)
        for x in range(x0, x1 + 1):
            h1 = y1 - 6 - vn2(x, 0, 8, 2) * 8
            for y in range(int(h1), y1 + 1):
                c.set(x, y, (100, 140, 120) if y < h1 + 2 else (70, 110, 96))
        ell(c, x1 - 8, y0 + 6, 3, 3, (255, 236, 160))
    picture(c, 30, 30, 84, 66, [(60, 40, 24), (96, 66, 40), (140, 100, 60), (184, 144, 96), (220, 190, 140)], land)
    def abstract(x0, y0, x1, y1):
        c.rect(x0, y0, x1, y1, (236, 226, 204))
        c.rect(x0 + 4, y0 + 4, x0 + 14, y0 + 16, (204, 96, 76)); c.rect(x0 + 12, y0 + 12, x1 - 4, y1 - 4, (60, 92, 146))
        c.rect(x0 + 6, y1 - 8, x0 + 10, y1 - 3, (226, 180, 70)); hline(c, x0 + 2, x1 - 2, y0 + 20, (40, 40, 40))
    picture(c, 300, 28, 336, 66, [(30, 30, 34), (50, 50, 56), (70, 70, 78), (110, 110, 120), (160, 160, 170)], abstract)
    # floor lamp (far left) + sofa
    glow(c, 16, 58, 60 + t % 2 * 3, '#ffd890', .48)
    shade_ = _poly_mask([(4, 70), (28, 70), (24, 54), (8, 54)])
    shade_mask(c, shade_, [(176, 140, 96), (210, 180, 130), (240, 220, 180), (252, 240, 214), (255, 252, 236)])
    hline(c, 4, 28, 71, (255, 236, 180))
    c.rect(15, 72, 17, 168, (60, 56, 50)); vline(c, 15, 72, 168, (110, 104, 96)); c.rect(9, 166, 23, 169, (60, 56, 50)); hline(c, 9, 23, 166, (110, 104, 96))
    sp = [(44, 32, 70), (70, 54, 104), (96, 78, 136), (130, 112, 166), (170, 156, 200)]
    c.rect(28, 104, 100, 128, sp[2]); hline(c, 28, 100, 104, sp[4]); hline(c, 28, 100, 105, sp[3])
    for x0 in (32, 66):                                                    # back cushions, rounded
        sphere(c, x0 + 15, 116, 16, 11, None, rp=sp, cond=lambda x, y: y < 128)
    c.rect(24, 128, 104, 150, sp[1]); hline(c, 24, 104, 128, sp[3]); hline(c, 24, 104, 129, sp[2])
    for x0 in (32, 66):
        c.rect(x0, 126, x0 + 32, 134, sp[3]); hline(c, x0, x0 + 32, 126, sp[4]); vline(c, x0 + 32, 127, 134, sp[1])
        hline(c, x0, x0 + 32, 134, sp[1])
    for ax in (22, 98):                                                    # arms
        sphere(c, ax + 3, 122, 7, 6, None, rp=sp)
        c.rect(ax - 3, 122, ax + 9, 150, sp[2]); vline(c, ax - 3, 122, 150, sp[3]); vline(c, ax + 9, 122, 150, sp[0])
    c.rect(28, 151, 32, 154, (40, 30, 26)); c.rect(96, 151, 100, 154, (40, 30, 26))
    cush = _poly_mask([(38, 108), (56, 106), (58, 124), (40, 126)])
    shade_mask(c, cush, [(150, 100, 30), (200, 150, 50), (236, 190, 90), (250, 220, 140), (255, 240, 190)])
    c.rect(68, 114, 86, 124, (110, 170, 160)); hline(c, 68, 86, 114, (160, 210, 200)); vline(c, 86, 115, 124, (70, 120, 112))
    # TV on its stand (flicker), remote, games
    tvc = ((80, 140, 200), (110, 170, 220), (70, 120, 190), (130, 120, 200))[t]
    st = [(52, 36, 26), (84, 60, 42), (116, 86, 60), (150, 116, 84), (182, 150, 112)]
    c.rect(282, 126, 378, 148, st[2]); hline(c, 282, 378, 126, st[4]); hline(c, 282, 378, 127, st[3]); hline(c, 282, 378, 148, st[0])
    for x0 in (286, 332):
        c.rect(x0, 132, x0 + 42, 144, st[1]); frame_box(c, x0, 132, x0 + 42, 144, st[0], st[3])
        c.rect(x0 + 18, 137, x0 + 24, 138, st[4])
    glow(c, 330, 96, 62, tvc, .22)
    c.rect(288, 72, 372, 118, (16, 16, 20)); hline(c, 288, 372, 72, (60, 60, 70))
    c.rect(292, 76, 368, 114, tvc)
    c.rect(292, 100, 368, 114, mix(tvc, (40, 70, 40), .5))
    sphere(c, 312, 90, 7, 6, None, rp=[mix(tvc, (255, 255, 255), k) for k in (.1, .2, .35, .5, .7)])
    for x in range(292, 369):
        if (x + t * 7) % 23 < 2:
            vline(c, x, 76, 114, mix(tvc, (255, 255, 255), .15))
    hline(c, 292, 368, 76, mix(tvc, (255, 255, 255), .3))
    c.set(370, 117, (40, 220, 80) if t % 2 else (20, 20, 24))
    c.rect(322, 119, 338, 125, (20, 20, 24)); hline(c, 322, 338, 119, (60, 60, 66))
    c.rect(344, 122, 352, 125, (40, 40, 46)); c.set(346, 123, (200, 60, 60))
    # floor: honey planks + an oval rug
    floor_planks(c, 148, H - 1, '#a07a56', '#94704e', '#5e4430', k=8, fade=(40, 28, 30), fk=.3)
    hline(c, 0, W - 1, 148, (90, 68, 50))
    rug = [(110, 50, 46), (150, 76, 64), (190, 120, 90), (220, 170, 126), (240, 214, 170)]
    for y in range(160, 190):
        for x in range(60, 324):
            d = ((x - 192) / 124) ** 2 + ((y - 175) / 14) ** 2
            if d <= 1:
                col = rug[0] if d > .9 else rug[3] if d > .78 else rug[1] if d > .6 else rug[2] if d > .45 else rug[1] if d > .2 else rug[3]
                if .62 < d < .7 and (x // 4) % 2:
                    col = rug[4]
                c.set(x, y, col)
    for k in range(40):
        a = k / 40 * math.tau
        c.set(192 + math.cos(a) * 128, 175 + math.sin(a) * 15, rug[4])
    trect(c, 0, 148, W - 1, 152, DARK, .2)
    vignette(c, .3)
    return c


# ======================================================================= hospital
@_fit
def hospital(t):
    c = new()
    wl = [(150, 176, 170), (186, 208, 202), (212, 228, 224), (228, 240, 236), (244, 250, 248)]
    c.rect(0, 0, W - 1, 147, wl[2])
    lw = [(70, 130, 124), (100, 160, 152), (136, 190, 182), (170, 214, 206), (206, 236, 230)]
    c.rect(0, 92, W - 1, 147, lw[2]); hline(c, 0, W - 1, 92, lw[4]); hline(c, 0, W - 1, 93, lw[3])
    for x in range(0, W, 32):
        vline(c, x, 94, 147, lw[1]); vline(c, x + 1, 94, 147, lw[3])
    rl = [(120, 126, 132), (160, 166, 172), (196, 200, 206), (222, 226, 230), (246, 248, 250)]
    c.rect(0, 84, W - 1, 89, rl[2]); hline(c, 0, W - 1, 84, rl[4]); hline(c, 0, W - 1, 85, rl[3]); hline(c, 0, W - 1, 89, rl[0])
    for x in range(20, W, 64):                                            # rail brackets
        c.rect(x, 90, x + 3, 92, rl[1])
    c.rect(0, 0, W - 1, 9, wl[4]); hline(c, 0, W - 1, 9, wl[0]); hline(c, 0, W - 1, 10, wl[1])
    on = [True, t != 1, True]
    for i, x in enumerate((64, 192, 320)):
        c.rect(x - 32, 2, x + 32, 8, (255, 255, 250) if on[i] else (196, 202, 202))
        frame_box(c, x - 33, 1, x + 33, 9, rl[3], rl[1])
        for xx in range(x - 28, x + 29, 8):
            c.rect(xx, 3, xx + 4, 7, (240, 244, 240) if on[i] else (180, 186, 186))
        if on[i]:
            glow(c, x, 12, 50, '#ffffff', .2, 22)
    # door (left): frame, porthole, push plate, room plate, kick plate
    dr = [(110, 140, 156), (150, 176, 190), (186, 208, 218), (214, 230, 238), (238, 246, 250)]
    c.rect(10, 20, 74, 148, rl[1]); hline(c, 10, 74, 20, rl[3])
    c.rect(14, 24, 70, 148, dr[2]); vline(c, 14, 24, 148, dr[4]); vline(c, 15, 24, 148, dr[3]); vline(c, 70, 24, 148, dr[0])
    ell(c, 42, 52, 13, 13, rl[1]); ell(c, 42, 52, 11, 11, rl[3]); ell(c, 42, 52, 10, 10, (120, 160, 196))
    ell(c, 42, 52, 9, 9, (150, 190, 220))
    c.line(36, 58, 48, 46, (210, 230, 246)); c.line(38, 60, 50, 48, (190, 216, 238))
    c.rect(58, 88, 66, 98, rl[2]); hline(c, 58, 66, 88, rl[4]); vline(c, 66, 89, 98, rl[0])
    c.rect(26, 72, 58, 80, (246, 248, 248)); frame_box(c, 26, 72, 58, 80, (255, 255, 255), (170, 180, 186))
    hline(c, 30, 46, 76, (110, 140, 150)); hline(c, 50, 54, 76, (200, 70, 70))
    c.rect(16, 132, 68, 146, dr[1]); hline(c, 16, 68, 132, dr[3])
    # window with daylight, roller blind half down + pull cord
    rect_win = (98, 22, 178, 72)
    x0, y0, x1, y1 = rect_win
    grad(c, y0, y1, ['#86bce8', '#b2d6f2', '#e2eff8'], x0, x1)
    for (cx, cy, rx) in ((118 + PP[t], 46, 14), (160 + PP[t], 58, 9)):
        cloud(c, cx, cy, rx, '#ffffff', '#d6e4f0', seed=cx)
    for x in range(x0, x1 + 1):                                          # far trees / roofs
        h = y1 - 4 - vn2(x, 0, 9, 4) * 6
        vline(c, x, h, y1, (120, 170, 130) if x % 7 else (100, 150, 116))
    bl = [(190, 194, 186), (218, 222, 214), (236, 238, 232), (246, 246, 242), (255, 255, 252)]
    c.rect(x0, y0, x1, y0 + 14, bl[2])
    for y in range(y0, y0 + 14, 3):
        hline(c, x0, x1, y, bl[3]); hline(c, x0, x1, y + 2, bl[1])
    c.rect(x0 - 2, y0 + 14, x1 + 2, y0 + 16, bl[1]); hline(c, x0 - 2, x1 + 2, y0 + 14, bl[4])
    vline(c, 172, y0 + 17, y0 + 40, (180, 184, 180)); ell(c, 172, y0 + 42, 1.5, 2, (150, 154, 150))
    for (a, b) in ((x0 - 4, x0 - 1), (x1 + 1, x1 + 4)):
        c.rect(a, y0 - 4, b, y1 + 4, rl[2]); vline(c, a, y0 - 4, y1 + 4, rl[4]); vline(c, b, y0 - 4, y1 + 4, rl[0])
    c.rect(x0 - 4, y0 - 4, x1 + 4, y0 - 1, rl[2]); hline(c, x0 - 4, x1 + 4, y0 - 4, rl[4])
    c.rect(x0 - 8, y1 + 1, x1 + 8, y1 + 5, rl[3]); hline(c, x0 - 8, x1 + 8, y1 + 1, rl[4]); hline(c, x0 - 8, x1 + 8, y1 + 5, rl[0])
    c.rect(x0 + 1, y0 + 17, x0 + 2, y1, mix(C('#86bce8'), (255, 255, 255), .5))
    # green cross sign + hand-sanitiser dispenser
    c.rect(198, 24, 246, 52, (34, 110, 92)); c.rect(200, 26, 244, 50, (52, 148, 120)); hline(c, 200, 244, 26, (100, 196, 160))
    c.rect(218, 29, 226, 47, (255, 255, 255)); c.rect(209, 34, 235, 42, (255, 255, 255))
    hline(c, 218, 226, 47, (196, 226, 214)); hline(c, 209, 217, 42, (196, 226, 214)); hline(c, 227, 235, 42, (196, 226, 214))
    vline(c, 226, 30, 33, (196, 226, 214)); vline(c, 235, 35, 41, (196, 226, 214)); vline(c, 226, 43, 46, (196, 226, 214))
    c.rect(214, 60, 228, 76, (240, 244, 244)); frame_box(c, 214, 60, 228, 76, (255, 255, 255), (170, 180, 186))
    c.rect(219, 77, 223, 79, (150, 160, 166)); c.rect(217, 64, 225, 68, (110, 180, 220))
    # privacy curtain bunched on its ceiling rail (hem above the cast band)
    hline(c, 252, W - 1, 14, rl[1]); hline(c, 252, W - 1, 13, rl[3])
    cu = [(70, 120, 150), (100, 152, 180), (136, 186, 210), (176, 214, 232), (214, 236, 246)]
    for x in range(254, 282):
        for y in range(15, 118):
            ph = (x - 254 + (y - 15) * .04) / 5
            u = ph - math.floor(ph)
            k = math.cos((u - .3) * math.tau)
            c.set(x, y, cu[4 if k > .9 else 3 if k > .4 else 2 if k > -.3 else 1 if k > -.85 else 0])
        c.set(x, 118, cu[0])
    for x in range(256, 282, 5):
        c.rect(x, 12, x + 1, 15, rl[0])
    # vitals monitor on its arm with a moving trace
    c.rect(322, 30, 370, 64, (40, 44, 50)); c.rect(325, 33, 367, 61, (12, 26, 22)); hline(c, 322, 370, 30, (96, 100, 108))
    beat = [0, 0, 0, 0, 0, 0, -3, 6, -11, 2, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0]
    for i in range(41):
        x = 326 + i
        y = 44 + beat[(i // 2 - t * 5) % 21]
        y2 = 44 + beat[((i + 1) // 2 - t * 5) % 21]
        head = abs(i // 2 - (t * 5 + 9) % 21) < 2
        vline(c, x, min(y, y2), max(y, y2), (140, 255, 170) if head else (40, 190, 96))
    hline(c, 327, 336, 56, (240, 200, 80)); hline(c, 346, 364 - 3 * (t % 2), 56, (90, 200, 240))
    c.rect(344, 65, 347, 82, (90, 96, 104)); c.rect(338, 82, 354, 84, (90, 96, 104))
    # bed (right): headboard, mattress, pillow, folded blanket, wheels
    bd = [(110, 116, 126), (150, 156, 166), (186, 192, 200), (214, 220, 226), (240, 244, 248)]
    c.rect(368, 96, 376, 148, bd[2]); vline(c, 368, 96, 148, bd[4]); vline(c, 376, 96, 148, bd[0]); hline(c, 368, 376, 96, bd[3])
    c.rect(288, 120, 372, 130, (238, 242, 244)); hline(c, 288, 372, 120, (255, 255, 255)); hline(c, 288, 372, 130, (196, 204, 210))
    bl2 = [(50, 90, 150), (80, 124, 186), (110, 160, 214), (150, 196, 236), (200, 228, 250)]
    c.rect(288, 126, 344, 136, bl2[2]); hline(c, 288, 344, 126, bl2[4]); hline(c, 288, 344, 127, bl2[3]); hline(c, 288, 344, 136, bl2[0])
    for x in range(296, 344, 12):
        vline(c, x, 128, 136, bl2[1])
    sphere(c, 354, 117, 14, 6, None, rp=[(196, 204, 214), (220, 226, 234), (240, 244, 248), (250, 252, 254), (255, 255, 255)])
    c.rect(286, 136, 372, 140, bd[2]); hline(c, 286, 372, 136, bd[4]); hline(c, 286, 372, 140, bd[0])
    for lx in (292, 366):
        c.rect(lx, 141, lx + 2, 156, bd[1]); ell(c, lx + 1, 158, 3, 3, (40, 40, 46)); c.set(lx, 157, (110, 110, 120))
    c.rect(284, 112, 288, 140, bd[1]); vline(c, 284, 112, 140, bd[3]); hline(c, 284, 288, 112, bd[4])     # foot rail
    # IV stand with a bag and a drip
    c.rect(378, 26, 379, 156, (150, 156, 164)); vline(c, 378, 26, 156, (210, 216, 222))
    hline(c, 370, 383, 26, (150, 156, 164))
    c.rect(368, 28, 376, 48, (214, 236, 244)); vline(c, 368, 28, 48, (246, 252, 254)); c.rect(369, 38, 375, 48, (176, 218, 236))
    c.set(372, 49, (160, 170, 176)); c.set(372, 51 + t * 3, (180, 224, 244)); c.line(372, 52, 366, 118, (200, 222, 232))
    # glossy floor: big tiles, ceiling lights and the bed reflected
    floor_tiles(c, 148, H - 1, '#dde6e4', '#cfd8d6', '#a8b4b2', k=5, rows=3, fade=(120, 140, 140), fk=.2, lip=(255, 255, 255), gloss=.1)
    hline(c, 0, W - 1, 148, lw[0]); hline(c, 0, W - 1, 149, lw[1])
    for i, x in enumerate((64, 192, 320)):
        if on[i]:
            for y in range(158, 168):
                trect(c, x - 30 + (y - 158) * 2, y, x + 30 - (y - 158) * 2, y, (255, 255, 255), .32 * (1 - (y - 158) / 10), 6)
    for x in range(288, 373):
        for y in range(150, 160):
            tint(c, x, y, (110, 150, 210), .12 * (1 - (y - 150) / 10), 6)
    vignette(c, .18)
    return c


# ======================================================================= police station
@_fit
def police_station(t):
    c = new()
    bk = [(96, 108, 128), (122, 134, 154), (146, 158, 178), (168, 180, 198), (190, 200, 216)]
    ashlar(c, 0, 10, W - 1, 91, bk, 32, 14, 7)                           # painted cinder block
    lw = [(50, 58, 76), (66, 76, 96), (84, 96, 118), (104, 116, 138), (130, 142, 162)]
    c.rect(0, 92, W - 1, 147, lw[2]); hline(c, 0, W - 1, 92, lw[4]); hline(c, 0, W - 1, 93, lw[3])
    for x in range(0, W, 24):
        vline(c, x, 94, 147, lw[1]); vline(c, x + 1, 94, 147, lw[3])
    c.rect(0, 0, W - 1, 9, (196, 202, 210)); hline(c, 0, W - 1, 9, (140, 146, 156))
    for x in (48, 184):
        c.rect(x - 30, 2, x + 30, 7, (250, 252, 236)); frame_box(c, x - 31, 1, x + 31, 8, (220, 224, 214), (160, 164, 156))
        glow(c, x, 12, 50, '#fffce8', .2, 20)
    pol = (230, 50, 60) if t % 2 == 0 else (50, 96, 240)
    # cork board: wanted posters, pins, red string, sticky notes
    cork = [(110, 76, 44), (150, 108, 66), (180, 136, 88), (204, 162, 112), (226, 192, 146)]
    c.rect(88, 18, 176, 78, (90, 62, 40)); frame_box(c, 88, 18, 176, 78, (140, 104, 70), (60, 40, 26))
    c.rect(91, 21, 173, 75, cork[2])
    for y in range(21, 76):
        for x in range(91, 174):
            v = n2(x, y, 4)
            if v < .1:
                c.set(x, y, cork[1])
            elif v > .93:
                c.set(x, y, cork[3])
    pins = []
    for i, (px_, py) in enumerate(((96, 26), (122, 30), (150, 26), (106, 48), (138, 50), (158, 52))):
        paper = (238, 232, 212) if i % 2 == 0 else (232, 226, 200)
        c.rect(px_, py, px_ + 16, py + 20, paper); vline(c, px_ + 16, py + 1, py + 20, (196, 188, 166)); hline(c, px_ + 1, px_ + 16, py + 20, (196, 188, 166))
        hline(c, px_ + 2, px_ + 14, py + 2, (170, 50, 44)); hline(c, px_ + 3, px_ + 13, py + 3, (170, 50, 44))
        sphere(c, px_ + 8, py + 9, 3.2, 3.6, None, rp=[(40, 40, 48), (60, 60, 70), (80, 80, 92), (110, 110, 120), (140, 140, 150)])
        c.rect(px_ + 4, py + 13, px_ + 12, py + 15, (70, 70, 80))
        hline(c, px_ + 3, px_ + 13, py + 17, (150, 146, 136)); hline(c, px_ + 3, px_ + 10, py + 18, (150, 146, 136))
        sphere(c, px_ + 8, py, 1.8, 1.8, '#e04040'); pins.append((px_ + 8, py))
    for a, b in ((0, 3), (3, 4), (4, 2), (1, 4), (4, 5)):
        c.line(*pins[a], *pins[b], (196, 36, 40))
    for (nx, ny, col) in ((160, 66, (250, 230, 110)), (120, 68, (140, 220, 160))):
        c.rect(nx, ny, nx + 9, ny + 7, col); hline(c, nx + 1, nx + 7, ny + 3, mix(col, (0, 0, 0), .3))
    # window with blinds; patrol lights flash outside
    WX0, WX1, WY0, WY1 = 196, 268, 20, 76
    # night street outside: sky, a block of flats with lit windows, a street lamp, the patrol car's light bar
    grad(c, WY0, WY1, ['#1c2040', '#2a2e52', '#383a62'], WX0, WX1)
    c.rect(WX0, 30, 236, WY1, (28, 28, 44)); c.rect(244, 38, WX1, WY1, (34, 32, 50))
    for (wx, wy) in ((202, 36), (214, 36), (226, 44), (202, 52), (250, 44), (262, 52), (214, 60)):
        c.rect(wx, wy, wx + 4, wy + 4, (232, 196, 120)); hline(c, wx, wx + 4, wy + 4, (170, 130, 80))
    vline(c, 240, 34, WY1, (60, 60, 74)); c.rect(238, 33, 243, 35, (250, 236, 180))
    c.rect(204, 50, 264, WY1, (22, 24, 34)); c.rect(212, 47, 256, 50, (34, 36, 52)); hline(c, 212, 256, 47, (70, 74, 96))   # car roof
    lr, lb = ((255, 90, 90), (40, 60, 120)) if t % 2 == 0 else ((110, 30, 40), (110, 170, 255))
    c.rect(220, 43, 233, 46, lr); c.rect(235, 43, 248, 46, lb); hline(c, 220, 248, 43, (240, 240, 250))
    hline(c, 220, 248, 46, (40, 40, 50))
    outside = {(x, y): c.get(x, y) for y in range(WY0, WY1 + 1) for x in range(WX0, WX1 + 1)}
    # blind: slats every 4 px; the slat at y 44 is bent open (top slat lifted, bottom pushed down) -> a lens gap
    sl = [(196, 196, 186), (160, 160, 150), (120, 120, 114)]
    for y in range(WY0, WY1 + 1, 4):
        for x in range(WX0, WX1 + 1):
            f = (x - 212) / 48
            bend = math.sin(f * math.pi) * 6 if 0 < f < 1 else 0
            yy = y - round(bend) if y == 40 else y + round(bend) if y == 44 else y
            c.set(x, yy, sl[0]); c.set(x, yy + 1, sl[1]); c.set(x, yy + 2, sl[2])
    for x in range(213, 260):                                             # the gap shows the street behind
        f = (x - 212) / 48
        b = round(math.sin(f * math.pi) * 6)
        if b >= 1:
            for oy in range(40 - b + 3, 44 + b):
                c.set(x, oy, outside[(x, oy)])
            c.set(x, 40 - b, (236, 236, 226)); c.set(x, 44 + b + 2, (96, 96, 92))     # curl highlight / shade
    # siren light catching the lit edge of each slat: red over the left half, then blue over the right half
    sc = (255, 70, 80) if t % 2 == 0 else (80, 120, 255)
    for y in range(WY0, WY1 + 1, 4):
        if y in (40, 44):
            continue
        a = WX0 + 2 + int(n2(y, t % 2, 5) * 8) if t % 2 == 0 else 232 + int(n2(y, t % 2, 6) * 8)
        b = 226 + int(n2(y, 1, 7) * 12) if t % 2 == 0 else WX1 - 2 - int(n2(y, 2, 8) * 8)
        k = .5 - abs(y - 52) / 70
        for x in range(a, b + 1):
            if c.get(x, y) == sl[0]:
                tint(c, x, y, sc, k if a + 3 < x < b - 3 else k * .5)
    vline(c, 258, WY0, WY1 + 6, (220, 220, 210)); c.rect(257, WY1 + 6, 259, WY1 + 9, (180, 180, 170))
    fr = [(50, 56, 70), (70, 78, 94), (96, 104, 120), (130, 138, 154), (170, 176, 190)]
    for (a, b) in ((WX0 - 4, WX0 - 1), (WX1 + 1, WX1 + 4)):
        c.rect(a, WY0 - 4, b, WY1 + 4, fr[2]); vline(c, a, WY0 - 4, WY1 + 4, fr[3]); vline(c, b, WY0 - 4, WY1 + 4, fr[0])
    c.rect(WX0 - 4, WY0 - 4, WX1 + 4, WY0 - 1, fr[2]); hline(c, WX0 - 4, WX1 + 4, WY0 - 4, fr[4])
    c.rect(WX0 - 6, WY1 + 1, WX1 + 6, WY1 + 4, fr[3]); hline(c, WX0 - 6, WX1 + 6, WY1 + 1, fr[4])
    # wall clock
    sphere(c, 232, 104, 9, 9, None, rp=[(40, 40, 46), (70, 70, 80), (100, 100, 110), (140, 140, 150), (180, 180, 190)])
    ell(c, 232, 104, 7, 7, (240, 238, 228))
    for k in range(12):
        a = k * math.pi / 6
        c.set(232 + math.sin(a) * 5.6, 104 - math.cos(a) * 5.6, (60, 60, 66))
    c.line(232, 104, 232, 99, (20, 20, 24)); c.line(232, 104, 236, 104, (20, 20, 24))
    a = math.radians(t * 90); c.line(232, 104, 232 + math.sin(a) * 6, 104 - math.cos(a) * 6, (190, 40, 40))
    # holding cell (right): dark interior, bunk, bars with lit edges, lock
    c.rect(300, 10, W - 1, 147, (40, 44, 52))
    for y in range(18, 148, 12):
        hline(c, 300, W - 1, y, (34, 38, 46))
    c.rect(318, 104, 370, 112, (78, 78, 88)); hline(c, 318, 370, 104, (110, 110, 122)); c.rect(318, 113, 370, 116, (58, 58, 66))
    for lx in (322, 364):
        c.rect(lx, 117, lx + 3, 130, (50, 50, 58))
    c.rect(326, 96, 346, 103, (200, 200, 190)); hline(c, 326, 346, 96, (230, 230, 220))           # folded blanket
    bar = [(70, 74, 84), (110, 116, 128), (150, 156, 168), (190, 196, 206), (226, 230, 238)]
    for x in range(304, W, 11):
        c.rect(x, 10, x + 3, 147, bar[2]); vline(c, x, 10, 147, bar[4]); vline(c, x + 1, 10, 147, bar[3]); vline(c, x + 3, 10, 147, bar[0])
    for y0 in (10, 76):
        c.rect(298, y0, W - 1, y0 + 5, bar[2]); hline(c, 298, W - 1, y0, bar[4]); hline(c, 298, W - 1, y0 + 5, bar[0])
    c.rect(294, 10, 299, 147, bar[1]); vline(c, 294, 10, 147, bar[3])
    c.rect(338, 84, 348, 96, (70, 70, 78)); hline(c, 338, 348, 84, (120, 120, 130)); c.rect(342, 89, 343, 92, (20, 20, 24))
    # desk (left): computer, lamp, blinking phone, case files, mug
    dk = [(60, 44, 30), (96, 72, 50), (130, 100, 70), (164, 132, 96), (196, 168, 130)]
    c.rect(2, 108, 82, 114, dk[2]); hline(c, 2, 82, 108, dk[4]); hline(c, 2, 82, 109, dk[3]); hline(c, 2, 82, 114, dk[0])
    c.rect(4, 115, 80, 148, dk[1]); c.rect(8, 118, 34, 146, dk[2]); frame_box(c, 8, 118, 34, 146, dk[3], dk[0])
    hline(c, 9, 33, 132, dk[0]); c.rect(18, 124, 24, 125, (210, 190, 140)); c.rect(18, 138, 24, 139, (210, 190, 140))
    c.rect(14, 70, 46, 98, (38, 38, 44)); c.rect(17, 73, 43, 95, (44, 92, 104)); hline(c, 14, 46, 70, (80, 80, 90))
    for i, y in enumerate(range(76, 94, 3)):
        hline(c, 19, 19 + (y * 3 + t * 5) % 22, y, (150, 226, 200))
    c.rect(26, 99, 34, 104, (38, 38, 44)); c.rect(20, 104, 40, 107, (58, 58, 66))
    c.rect(58, 100, 72, 107, (28, 28, 32)); c.rect(58, 98, 64, 99, (50, 50, 56)); c.set(70, 99, (255, 60, 60) if t in (0, 1) else (90, 30, 30))
    glow(c, 64, 84, 26, '#ffe0a0', .3)
    shade = _poly_mask([(54, 88), (74, 88), (70, 80), (58, 80)])
    shade_mask(c, shade, [(20, 60, 36), (34, 90, 54), (50, 120, 72), (90, 160, 110), (150, 210, 160)])
    vline(c, 64, 89, 97, (60, 60, 60))
    c.rect(42, 102, 56, 107, (226, 196, 120)); c.rect(44, 99, 56, 101, (200, 168, 96)); hline(c, 42, 56, 102, (240, 214, 150))
    c.rect(74, 98, 80, 107, (236, 236, 232)); hline(c, 74, 80, 98, (90, 60, 40)); c.rect(81, 101, 82, 104, (236, 236, 232))
    smoke(c, 77, 92, t, 3, (240, 240, 245), .4, 2, 6, 1.5)
    # linoleum floor; the patrol light washes in from the window
    floor_tiles(c, 148, H - 1, '#8c8e86', '#7c7e78', '#5a5c58', k=4, rows=1.4, fade=(40, 44, 54), fk=.25, lip=(170, 172, 164), gloss=.05)
    hline(c, 0, W - 1, 148, lw[0])
    vignette(c, .32)
    return c


# ======================================================================= nightclub
@_fit
def nightclub(t):
    c = new()
    grad(c, 0, 147, ['#0c0820', '#160c2c', '#22123c', '#2a1648'])
    pal = [(255, 47, 160), (0, 220, 255), (255, 200, 60), (150, 90, 255)]
    # LED wall: rounded diodes with a hot core, a slow diagonal colour wave
    LX0, LX1, LY0, LY1 = 84, 300, 14, 92
    c.rect(LX0 - 4, LY0 - 4, LX1 + 4, LY1 + 4, (14, 8, 26))
    frame_box(c, LX0 - 5, LY0 - 5, LX1 + 5, LY1 + 5, (90, 80, 120), (36, 28, 52))
    for y in range(LY0, LY1 - 3, 6):
        for x in range(LX0, LX1 - 3, 6):
            k = ((x - LX0) // 24 + (y - LY0) // 18 + t) % 4
            wave = math.sin((x - LX0) * .05 - (y - LY0) * .08 + t * math.pi / 2)
            col = pal[k]
            if wave < -.2:
                col = mix(col, (24, 14, 40), .75)
            elif wave < .4:
                col = mix(col, (24, 14, 40), .45)
            c.rect(x + 1, y, x + 3, y + 4, mix(col, (14, 8, 26), .45)); c.rect(x, y + 1, x + 4, y + 3, mix(col, (14, 8, 26), .45))
            c.rect(x + 1, y + 1, x + 3, y + 3, col)
            if wave > .75:
                c.set(x + 2, y + 2, mix(col, (255, 255, 255), .6))
    # disco ball: faceted sphere, lit upper-left, glints that move each frame
    vline(c, 192, 0, 6, (90, 90, 100))
    for y in range(7, 31):
        for x in range(180, 205):
            u, v = (x - 192) / 12, (y - 19) / 12
            if u * u + v * v <= 1:
                facet = ((x - 180) // 3 + (y - 7) // 3) % 2
                l = -u * .6 - v * .7 + math.sqrt(1 - u * u - v * v) * .5
                base = 200 if l > .5 else 160 if l > .1 else 110
                col = (base + facet * 30, base + facet * 30, base + 20 + facet * 30)
                if (x - 180) % 3 == 0 or (y - 7) % 3 == 0:
                    col = mix(col, (40, 40, 60), .45)
                c.set(x, y, col)
    for i, (dx, dy) in enumerate(((-5, -6), (3, -2), (0, 4), (-8, 2), (6, -6), (-3, -1), (2, -9), (7, 2))):
        if (i + t) % 3 == 0:
            c.set(192 + dx, 19 + dy, (255, 255, 255)); c.set(193 + dx, 19 + dy, (220, 230, 255))
    # sweeping spotlights
    angs = ((-60, 44), (-26, 70), (16, 76), (50, 26))[t]
    for i, (sx, col) in enumerate(((44, '#ff2fa0'), (340, '#00dcff'))):
        cx = 192 + angs[i]
        beam(c, (sx - 4, sx + 4), (cx - 34, cx + 34), 8, H - 1, col, .24)
        c.rect(sx - 8, 0, sx + 8, 8, (40, 40, 50)); hline(c, sx - 8, sx + 8, 0, (80, 80, 96)); hline(c, sx - 6, sx + 6, 8, C(col))
    r = random.Random(t)
    for i in range(46):                                                   # glints thrown by the ball
        x, y = r.randint(0, W - 1), r.randint(0, 144)
        tint(c, x, y, (255, 255, 255), .8)
        if i % 4 == 0:
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                tint(c, x + dx, y + dy, (255, 255, 255), .35)
    # DJ riser at the back: glowing step edge (low), booth on top (above the cast band)
    bc = (255, 47, 160) if t % 2 else (0, 220, 255)
    c.rect(96, 118, 288, 147, (28, 20, 42)); hline(c, 96, 288, 118, bc); hline(c, 96, 288, 119, mix(bc, (28, 20, 42), .5))
    for y in range(124, 147, 6):
        hline(c, 98, 286, y, (36, 26, 54))
    c.rect(132, 94, 252, 117, (30, 22, 46)); hline(c, 132, 252, 94, bc); hline(c, 132, 252, 95, mix(bc, (30, 22, 46), .55))
    for x in range(138, 248, 10):                                          # front panel: chevrons lit in sequence
        lit = ((x - 138) // 10 + t) % 4 == 0
        cc = mix(bc, (30, 22, 46), .2 if lit else .7)
        c.line(x, 100, x + 4, 106, cc); c.line(x + 4, 106, x, 112, cc)
    glow(c, 192, 94, 60, bc, .25, 20)
    for dx in (160, 224):                                                 # turntables
        ell(c, dx, 90, 14, 4, (60, 60, 72)); ell(c, dx, 90, 11, 3, (24, 24, 30)); ell(c, dx, 89.5, 4, 1.2, (150, 40, 60))
        a = t * math.pi / 2
        c.set(dx + math.cos(a) * 8, 90 + math.sin(a) * 2.2, (200, 200, 216))
        c.line(dx + 12, 86, dx + 6, 90, (190, 190, 200))
    c.rect(182, 84, 202, 93, (50, 48, 62)); hline(c, 182, 202, 84, (90, 88, 104))
    for x in range(184, 201, 2):
        h = 2 + (x * 7 + t * 3) % 5
        vline(c, x, 92 - h, 92, pal[(x // 2 + t) % 4])
    c.rect(208, 80, 209, 92, (40, 40, 50)); sphere(c, 209, 79, 2.5, 3, '#c04040')            # mic
    # speaker stacks (cones pump on the beat)
    sp = [(16, 14, 22), (26, 24, 34), (40, 38, 52), (60, 58, 76), (96, 94, 116)]
    for x0 in (4, 330):
        for (y0, y1) in ((60, 106), (107, 147)):
            c.rect(x0, y0, x0 + 50, y1, sp[1]); hline(c, x0, x0 + 50, y0, sp[4]); vline(c, x0, y0, y1, sp[3]); vline(c, x0 + 50, y0, y1, sp[0])
            cy = (y0 + y1) // 2; rr = (y1 - y0) // 2 - 4
            p = (t % 2) * 1.2
            ell(c, x0 + 25, cy, rr + p, rr + p, sp[3]); ell(c, x0 + 25, cy, rr - 2 + p, rr - 2 + p, sp[2])
            ell(c, x0 + 25, cy, rr * .55, rr * .55, sp[1]); ell(c, x0 + 24, cy - 1, rr * .3, rr * .3, sp[0])
            c.set(x0 + 25 - rr * .5, cy - rr * .5, sp[4]); c.set(x0 + 24 - rr * .5, cy - rr * .45, sp[4])
            for k in range(6):
                c.set(x0 + 4 + k * 8, y0 + 3, sp[0])
    # dance floor: perspective light tiles cycling, glossy reflections
    for y in range(148, H):
        d = y - 92
        for x in range(W):
            u = (x - 192) / d * 3.2; v = 260 / d
            iu, iv = math.floor(u), math.floor(v)
            k = (iu + iv + t) % 4
            col = pal[k] if (iu + iv) % 2 else (24, 16, 40)
            fu, fv = u - iu, v - iv
            if fu < 3.2 / d or fv < 260 / d / d * 1.2:
                c.set(x, y, (12, 8, 20)); continue
            cc = mix(col, (16, 10, 28), round((.5 + (H - 1 - y) * .008) * 8) / 8)
            if fu < 7 / d:
                cc = mix(cc, (255, 255, 255), .15)
            c.set(x, y, cc)
    hline(c, 0, W - 1, 148, (110, 60, 150)); hline(c, 0, W - 1, 149, (60, 30, 90))
    # haze drifting through the beams
    for y in range(100, 166):
        for x in range(W):
            v = vn2(x * .4 + PP[t] * 6, y * 2.2, 22, 5)
            if v > .5:
                tint(c, x, y, (170, 130, 210), (v - .5) * .36, 6)
    vignette(c, .55)
    return c


# ======================================================================= train station
def lamp_post(c, x, ytop, ybot, t, col='#ffe6a8', seed=0):
    """Victorian platform lamp: glass lantern with a glowing mantle, cap + finial, scroll arm, fluted iron post,
    flared foot."""
    ir = [(20, 22, 30), (36, 38, 50), (56, 60, 74), (84, 90, 108), (120, 126, 146)]
    glow(c, x, ytop + 8, 40 + (t + seed) % 2 * 3, col, .5)
    c.rect(x - 2, ytop + 18, x + 2, ybot, ir[2]); vline(c, x - 2, ytop + 18, ybot, ir[4]); vline(c, x - 1, ytop + 18, ybot, ir[3])
    vline(c, x + 2, ytop + 18, ybot, ir[0])
    for y in (ytop + 30, ybot - 30):
        c.rect(x - 4, y, x + 4, y + 3, ir[2]); hline(c, x - 4, x + 4, y, ir[4]); hline(c, x - 4, x + 4, y + 3, ir[0])
    foot = _poly_mask([(x - 9, ybot), (x + 9, ybot), (x + 5, ybot - 10), (x - 5, ybot - 10)])
    shade_mask(c, foot, ir)
    lan = _poly_mask([(x - 7, ytop + 2), (x + 7, ytop + 2), (x + 5, ytop + 16), (x - 5, ytop + 16)])
    for (px, py) in lan:
        c.set(px, py, (255, 240, 190) if abs(px - x) < 3 else C(col))
    for k in (-7, 0, 7):
        c.line(x + k, ytop + 2, x + k * .7, ytop + 16, ir[1])
    ell(c, x, ytop + 9, 2, 3, (255, 255, 240))
    c.poly([(x - 10, ytop + 2), (x + 10, ytop + 2), (x + 4, ytop - 4), (x - 4, ytop - 4)], ir[2])
    hline(c, x - 10, x + 10, ytop + 2, ir[0]); c.line(x - 10, ytop + 2, x - 4, ytop - 4, ir[4])
    vline(c, x, ytop - 8, ytop - 4, ir[2]); c.set(x, ytop - 9, ir[4])
    c.rect(x - 6, ytop + 16, x + 6, ytop + 18, ir[1])


@_fit
def train_station(t):
    c = new()
    grad(c, 0, 147, ['#c6d0da', '#b0bcc8', '#98a6b6', '#8a98aa'])
    ir = [(40, 44, 54), (58, 62, 74), (80, 86, 100), (110, 116, 130), (150, 156, 170)]
    # glass roof: panes catching the sky, iron glazing bars, arched trusses with lattice
    for y in range(0, 50):
        for x in range(W):
            if (x // 24 + y // 12) % 2 == 0:
                tint(c, x, y, (236, 244, 252), .3)
            if x % 24 == 0 or y % 12 == 0:
                c.set(x, y, ir[1])
    for cx in range(-64, W + 64, 128):
        for i in range(400):
            a = math.pi * i / 399
            px, py = cx + 64 - math.cos(a) * 64, 50 - math.sin(a) * 36
            c.set(px, py, ir[1]); c.set(px, py + 1, ir[0]); c.set(px, py - 1, ir[3]); c.set(px, py + 2, ir[1])
            ppx, ppy = cx + 64 - math.cos(a) * 52, 50 - math.sin(a) * 27
            c.set(ppx, ppy, ir[1])
        for k in range(1, 16):
            a = math.pi * k / 16; a2 = math.pi * (k + .5) / 16
            c.line(cx + 64 - math.cos(a) * 64, 50 - math.sin(a) * 36, cx + 64 - math.cos(a2) * 52, 50 - math.sin(a2) * 27, ir[2])
    c.rect(0, 50, W - 1, 54, ir[2]); hline(c, 0, W - 1, 50, ir[4]); hline(c, 0, W - 1, 54, ir[0])
    for x in range(0, W, 8):
        c.set(x + 2, 52, ir[0]); c.set(x + 3, 51, ir[4])                  # rivets on the girder
    for x in range(-2, W, 64):                                           # cast-iron columns with brackets
        c.rect(x, 55, x + 7, 147, ir[2]); vline(c, x, 55, 147, ir[4]); vline(c, x + 1, 55, 147, ir[3]); vline(c, x + 7, 55, 147, ir[0])
        c.line(x + 7, 64, x + 18, 55, ir[2], 2); c.line(x, 64, x - 11, 55, ir[2], 2)
        c.rect(x - 2, 55, x + 9, 58, ir[3]); hline(c, x - 2, x + 9, 58, ir[0])
    # big clock hanging from the girder
    vline(c, 191, 55, 60, ir[0]); vline(c, 193, 55, 60, ir[0])
    sphere(c, 192, 76, 16, 16, None, rp=ir, outline=ir[0])
    ell(c, 192, 76, 13, 13, (244, 240, 226)); ell(c, 193, 77, 12, 12, (230, 224, 208)); ell(c, 192, 76, 11.5, 11.5, (244, 240, 226))
    for k in range(12):
        a = k * math.pi / 6
        x1, y1 = 192 + math.sin(a) * 10, 76 - math.cos(a) * 10
        c.set(x1, y1, (40, 40, 46) if k % 3 else (160, 30, 30))
        if k % 3 == 0:
            c.set(192 + math.sin(a) * 9, 76 - math.cos(a) * 9, (40, 40, 46))
    c.line(192, 76, 192, 68, (20, 20, 24)); c.line(192, 76, 198, 76, (20, 20, 24))
    a = math.radians(t * 90); c.line(192, 76, 192 + math.sin(a) * 10, 76 - math.cos(a) * 10, (180, 30, 30))
    c.set(192, 76, (20, 20, 24))
    # departure board (split-flap rows, one row re-flipping)
    c.rect(262, 60, 372, 84, (20, 20, 26)); frame_box(c, 260, 58, 374, 86, ir[3], ir[0])
    for row, y in enumerate((63, 70, 77)):
        for x in range(265, 369, 4):
            if (x * 3 + row * 5) % 9 and not (row == 1 and t % 2 and x < 320) and (x - 265) % 36 != 32:
                c.rect(x, y, x + 2, y + 4, (52, 52, 60)); hline(c, x, x + 2, y + 2, (20, 20, 26))
                c.set(x + 1, y + 1, (255, 190, 70)); c.set(x + 1, y + 3, (210, 130, 40))
    vline(c, 290, 54, 58, ir[0]); vline(c, 344, 54, 58, ir[0])
    # the carriage: curved roof with vents, green body, gold lining, round-cornered windows with passengers
    gr = [(18, 50, 40), (30, 76, 58), (44, 104, 78), (70, 136, 102), (110, 170, 136)]
    gd = gold_ramp()
    roof = [(46, 48, 54), (66, 70, 78), (90, 94, 104), (120, 124, 134), (156, 160, 170)]
    for y in range(86, 98):
        f = (y - 86) / 12
        x0 = 12 + (1 - f) ** 2 * 10
        hline(c, x0, W - 1, y, roof[3] if f < .3 else roof[2] if f < .7 else roof[1])
    hline(c, 22, W - 1, 86, roof[4])
    for x in range(40, W, 72):
        c.rect(x, 82, x + 14, 86, roof[1]); hline(c, x, x + 14, 82, roof[3])
    c.rect(12, 98, W - 1, 146, gr[2]); hline(c, 12, W - 1, 98, gr[4]); hline(c, 12, W - 1, 99, gr[3])
    c.rect(12, 100, W - 1, 103, mix(gr[2], gr[3], .5))                    # curved upper body catches the roof light
    c.rect(12, 134, W - 1, 146, mix(gr[2], gr[1], .6))                    # tumblehome turns away below
    gold_trim(c, 12, W - 1, 104, gd); gold_trim(c, 12, W - 1, 132, gd)
    hline(c, 12, W - 1, 146, gr[0]); c.rect(12, 140, W - 1, 145, gr[1])
    vline(c, 12, 98, 146, gr[3]); vline(c, 13, 98, 146, gr[4])
    for x in range(30, W - 20, 40):
        if (x - 30) // 40 % 4 == 2:                                       # doors with brass handle + droplight
            c.rect(x, 101, x + 26, 145, gr[1]); frame_box(c, x, 101, x + 26, 145, gr[0], gr[3])
            c.rect(x + 6, 108, x + 20, 124, (40, 50, 50)); c.rect(x + 7, 109, x + 19, 123, (120, 150, 156))
            c.line(x + 8, 121, x + 15, 110, (200, 220, 226))
            c.rect(x + 22, 124, x + 24, 128, gd[3]); continue
        lit = (x + t * 40) % 200 != 110
        wx0, wx1, wy0, wy1 = x, x + 30, 108, 128
        for y in range(wy0 - 1, wy1 + 2):
            for xx in range(wx0 - 1, wx1 + 2):
                corner = min(xx - wx0, wx1 - xx) < 2 and min(y - wy0, wy1 - y) < 2 and (min(xx - wx0, wx1 - xx) + min(y - wy0, wy1 - y)) < 1
                if corner:
                    continue
                edge = xx in (wx0 - 1, wx1 + 1) or y in (wy0 - 1, wy1 + 1)
                c.set(xx, y, gr[0] if edge else ((255, 222, 156) if lit else (70, 92, 100)))
        if lit:
            c.rect(wx0, wy0, wx0 + 3, wy1, (176, 60, 60)); c.rect(wx1 - 3, wy0, wx1, wy1, (176, 60, 60))   # curtains
            hline(c, wx0, wx0 + 3, wy0, (210, 96, 90)); hline(c, wx1 - 3, wx1, wy0, (210, 96, 90))
            if (x // 40) % 3 != 1:                                         # passenger head + shoulders
                px_ = wx0 + 10 + (x // 40 % 2) * 8
                sphere(c, px_, 117, 3.5, 4, '#b07850'); c.rect(px_ - 6, 122, px_ + 6, wy1, (90, 70, 96))
                c.rect(px_ - 4, 112, px_ + 4, 114, (50, 34, 30)) if (x // 40) % 2 else None
            c.line(wx0 + 18, wy0 + 1, wx0 + 26, wy0 + 9, (255, 246, 214))
        else:
            c.line(wx0 + 4, wy0 + 2, wx0 + 12, wy0 + 10, (110, 136, 146))
    for x in range(14, W, 8):
        c.set(x, 101, gr[1]); c.set(x, 137, gr[1])                        # rivets
    c.rect(240, 134, 252, 139, gd[2]); c.rect(242, 135, 250, 138, gr[0]); c.set(245, 136, gd[4]); c.set(246, 137, gd[4])
    c.rect(0, 92, 11, 146, (40, 40, 46)); c.rect(6, 92, 11, 146, (56, 56, 64))     # gangway bellows
    for y in range(94, 146, 4):
        hline(c, 0, 11, y, (30, 30, 36))
    # steam from the engine off-stage left
    smoke(c, 8, 92, t, 8, (240, 240, 244), .55, 8, 10, 6)
    smoke(c, 22, 100, (t + 2) % 4, 6, (230, 232, 238), .35, 6, 9, 4)
    # platform: yellow safety line with tactile dots, stone slabs
    floor_tiles(c, 154, H - 1, '#aaa69c', '#9e9a90', '#76726a', k=5, rows=3, fade=(70, 76, 90), fk=.2, lip=(200, 196, 186))
    c.rect(0, 147, W - 1, 153, (226, 196, 56)); hline(c, 0, W - 1, 147, (255, 236, 130)); hline(c, 0, W - 1, 153, (160, 130, 30))
    for x in range(1, W, 4):
        c.set(x, 149, (196, 166, 40)); c.set(x + 2, 151, (196, 166, 40))
    # lamps (outside the cast band), bench with a forgotten newspaper, a pigeon
    for lx in (36, 348):
        lamp_post(c, lx, 72, 176, t, '#fff0c0', lx)
    bn = [(70, 44, 28), (110, 74, 46), (150, 106, 66), (186, 142, 96), (214, 178, 130)]
    for y0 in (152, 160):
        c.rect(52, y0, 108, y0 + 4, bn[2]); hline(c, 52, 108, y0, bn[4]); hline(c, 52, 108, y0 + 4, bn[0])
    c.rect(52, 166, 108, 169, bn[2]); hline(c, 52, 108, 166, bn[4]); hline(c, 52, 108, 169, bn[0])
    for lx in (56, 102):
        c.rect(lx, 152, lx + 2, 180, ir[1]); vline(c, lx, 152, 180, ir[3]); hline(c, lx - 3, lx + 5, 180, ir[0])
    c.rect(70, 162, 82, 165, (240, 236, 220)); hline(c, 71, 81, 163, (150, 146, 136)); c.set(76, 164, (150, 146, 136))
    px_ = 270 + PP[t] * 4
    sphere(c, px_ + 4, 178, 6, 4, '#8a8ea2')
    c.rect(px_ - 1, 176, px_ + 3, 178, (110, 114, 130))
    hy = 172 - (t % 2)
    sphere(c, px_ + 11, hy, 3, 3, '#7a7e92'); c.set(px_ + 12, hy - 1, (230, 160, 70)); c.set(px_ + 14, hy, (200, 130, 60))
    c.set(px_ + 9, hy + 2, (90, 150, 130)); c.set(px_ + 10, hy + 3, (110, 90, 140))
    vline(c, px_ + 3, 182, 184, (210, 120, 80)); vline(c, px_ + 6, 182, 184, (210, 120, 80))
    vignette(c, .28)
    return c


# ======================================================================= sect courtyard
def pine_pads(c, x, base, seed):
    """Gnarled courtyard pine: twisting trunk of vertical bark plates (lit left edge, dark right edge, fissures
    between plates), branches ending in flat cloud-like needle pads: each pad a union of lobes with a lit top
    rim, mid body, dark underside and a clean fringe of needle tufts under it."""
    tr = [(50, 30, 26), (80, 52, 40), (110, 74, 56), (140, 100, 76), (172, 132, 100)]
    def axis(y):
        f = (base - y) / 120
        return x + math.sin(f * 4.2 + seed) * 6 + f * 10, 6.5 - f * 3.5
    for y in range(base - 120, base + 1):                                 # every row painted: no gaps
        px, w = axis(y)
        for xx in range(int(round(px - w)), int(round(px + w)) + 1):
            u = (xx - px) / w
            col = tr[3] if u < -.35 else tr[2] if u < .35 else tr[1]
            # vertical bark plates: fissures at fixed offsets that follow the trunk's twist, broken in short runs
            for k, off in enumerate((-.45, .05, .5)):
                if abs(u - off - math.sin(y * .05 + seed + k) * .08) < .5 / w and n2(k, (y + k * 5) // 9, seed) < .75:
                    col = tr[1] if u < -.35 else tr[0]
            if u < -.8:
                col = tr[4] if n2(0, y // 6, seed + 3) < .7 else tr[3]          # lit left edge
            elif u > .8:
                col = tr[0]
            c.set(xx, y, col)
    for xx in range(x - 12, x + 22):                                      # root flare
        h = max(0, 4 - abs(xx - x - 4) * .35)
        for y in range(int(base - h), base + 1):
            c.set(xx, y, tr[2] if xx < x + 4 else tr[1])
    br = ((.35, -1, 34), (.55, 1, 40), (.75, -1, 30), (.9, 1, 24))
    pads = []
    for (f, sgn, L) in br:
        y = int(base - f * 120); px, w = axis(y)
        ex, ey = px + sgn * L, y - L * .35
        c.line(px, y, ex, ey, tr[1], 3); c.line(px, y - 1, ex, ey - 1, tr[3])
        pads.append((ex, ey - 2, 22 + L * .2, 6))
    tx, _ = axis(base - 120)
    pads.append((tx + 2, base - 124, 22, 7))
    g = [(20, 54, 44), (30, 76, 58), (44, 100, 70), (70, 132, 88), (110, 166, 110)]
    r = random.Random(seed)
    for (cx, cy, rx, ry) in pads:
        lobes = [(cx + (i / 3 - .5) * rx * 1.3, cy + r.uniform(-1.5, 1), rx * .42 + r.uniform(-2, 2), ry * r.uniform(.8, 1.05))
                 for i in range(4)]
        m = set()
        for (lx, ly, lrx, lry) in lobes:
            for y in range(int(ly - lry) - 1, int(ly + lry) + 2):
                for xx in range(int(lx - lrx) - 1, int(lx + lrx) + 2):
                    if ((xx - lx) / lrx) ** 2 + ((y - ly) / lry) ** 2 <= 1:
                        m.add((xx, y))
        for (xx, y) in m:
            v = (y - (cy - ry)) / (2 * ry)
            col = g[2]
            if (xx, y - 1) not in m:
                col = g[4] if xx < cx + rx * .2 else g[3]                 # lit top rim
            elif (xx, y - 2) not in m or (xx - 1, y - 1) not in m:
                col = g[3]
            elif (xx, y + 1) not in m:
                col = g[0]                                                # dark underside edge
            elif v > .62 or (xx, y + 2) not in m:
                col = g[1]
            c.set(xx, y, col)
        for (xx, y) in m:                                                 # fringe of needle tufts under the pad
            if (xx, y + 1) not in m and xx % 3 == 0:
                c.set(xx, y + 1, g[0])
                if xx % 6 == 0:
                    c.set(xx, y + 2, g[0])


@_fit
def sect_courtyard(t):
    c = new()
    grad(c, 0, 110, ['#6ea0d0', '#94bade', '#bcd4ea', '#e4ecf0'])
    for (cx, cy, rx) in ((70, 26, 34), (290, 18, 28), (200, 40, 18)):
        cloud(c, cx + PP[t] * 2, cy, rx, '#ffffff', '#d0dae8', seed=cx)
    mt = [(70, 90, 110), (96, 116, 136), (122, 142, 160), (156, 174, 188), (196, 210, 220)]
    facet_peaks(c, 94, 54, 21, mt, haze=(220, 230, 238), hk=.5, span=(24, 44))
    facet_peaks(c, 106, 30, 22, mt, haze=(220, 230, 238), hk=.25, span=(18, 30))
    for y0 in (80, 98):                                                   # drifting mist bands (seamless drift)
        for y in range(y0, y0 + 8):
            for x in range(W):
                v = math.sin((x + PP[t] * 6) * .03 + y0) * .5 + .5
                tint(c, x, y, (238, 244, 248), (.55 - abs(y - y0 - 4) * .1) * (.5 + v * .5), 6)
    # stone plaza (cast floor)
    floor_tiles(c, 136, H - 1, '#b8b2a8', '#aaa49a', '#7e786e', k=5, rows=2.4, vy=86, fade=(150, 150, 150), fk=.15, lip=(220, 216, 208))
    # main hall: stone terrace, red pillars, lattice doors, plaque, sweeping roof with upturned eaves
    st = [(96, 92, 88), (136, 130, 122), (170, 164, 154), (198, 192, 182), (226, 222, 214)]
    c.rect(72, 112, 312, 126, st[2]); hline(c, 72, 312, 112, st[4]); hline(c, 72, 312, 113, st[3]); hline(c, 72, 312, 126, st[0])
    for x in range(78, 312, 16):
        vline(c, x, 114, 125, st[1]); vline(c, x + 1, 114, 125, st[3])
    for i in range(4):                                                    # central steps
        y0 = 126 + i * 3
        c.rect(160 - i * 4, y0, 224 + i * 4, y0 + 2, st[2]); hline(c, 160 - i * 4, 224 + i * 4, y0, st[4]); hline(c, 160 - i * 4, 224 + i * 4, y0 + 2, st[1])
    c.rect(66, 126, 160, 128, st[1]); c.rect(224, 126, 318, 128, st[1])
    c.rect(88, 66, 296, 111, (46, 32, 30))
    for x0 in (106, 138, 222, 254):                                       # lattice panels
        for y in range(70, 110):
            for x in range(x0 + 3, x0 + 27):
                lat = (x - y) % 6 == 0 or (x + y) % 6 == 0
                c.set(x, y, (150, 96, 64) if lat else (70, 44, 36))
        c.rect(x0 + 3, 88, x0 + 26, 90, (90, 56, 40))
    c.rect(170, 70, 214, 111, (90, 56, 42)); vline(c, 192, 70, 111, (50, 32, 26)); hline(c, 170, 214, 70, (130, 86, 62))
    for (kx, ky) in ((186, 92), (198, 92)):
        ell(c, kx, ky, 2.5, 2.5, (220, 180, 70)); c.set(kx - 1, ky - 1, (255, 230, 150))
    for x in (90, 122, 154, 216, 248, 280):                               # red pillars
        cyl_rp = [(90, 18, 20), (140, 30, 30), (186, 48, 40), (220, 90, 70), (240, 140, 110)]
        column(c, x, x + 8, 66, 111, cyl_rp, flute=0, light=.3)
        c.rect(x - 2, 109, x + 10, 111, st[2]); hline(c, x - 2, x + 10, 109, st[4])
    gd = gold_ramp()
    rf =[(22, 56, 62), (34, 84, 90), (50, 112, 116), (80, 146, 146), (130, 186, 180)]
    for y in range(26, 67):
        k = (y - 26) / 40
        x0 = 96 - k * 32 - k ** 4 * 22; x1 = 288 + k * 32 + k ** 4 * 22
        for x in range(int(x0), int(x1) + 1):
            ch = (x - 192) % 8
            col = rf[3] if ch in (0, 1) else rf[2] if ch < 6 else rf[1]
            if y % 6 == 0 and ch > 1:
                col = rf[1]
            c.set(x, y, col)
        c.set(x0, y, rf[0]); c.set(x1, y, rf[0])
    for x in range(48, 337):                                              # eave line with round tile ends
        yb = 66 + (abs(x - 192) > 140) * -((abs(x - 192) - 140) * .35)
        c.set(x, yb, rf[0]); c.set(x, yb + 1, (36, 24, 22))
        if x % 8 == 4:
            ell(c, x, yb, 2, 2, rf[3]); c.set(x - 1, yb - 1, rf[4])
    c.rect(100, 20, 284, 25, rf[0]); hline(c, 100, 284, 20, rf[3]); hline(c, 100, 284, 21, rf[2])
    for sx in (-1, 1):                                                    # upturned ridge ends + ornaments
        ex = 192 + sx * 94
        c.line(ex, 22, ex + sx * 8, 12, rf[1], 3); c.line(ex, 21, ex + sx * 8, 11, rf[3])
        sphere(c, ex + sx * 9, 10, 3, 3, None, rp=gd)
        tip = 192 + sx * 150
        c.line(tip, 55, tip + sx * 8, 46, rf[1], 2); c.set(tip + sx * 9, 45, rf[3])
        sphere(c, tip + sx * 10, 44, 2.2, 2.2, None, rp=gd)
    sphere(c, 192, 16, 4, 4, None, rp=gd); vline(c, 192, 8, 12, gd[3])
    for y in range(66, 72):                                               # shadow under the eaves
        trect(c, 90, y, 294, y, DARK, .4 * (1 - (y - 66) / 6))
    c.rect(168, 68, 216, 84, (34, 22, 24)); c.rect(171, 71, 213, 81, gd[2]); hline(c, 171, 213, 71, gd[4])   # name plaque
    hline(c, 171, 213, 81, gd[0]); vline(c, 213, 72, 81, gd[1])
    for x in range(176, 210, 11):                                         # brush-stroke glyphs
        c.rect(x, 73, x + 6, 74, (60, 30, 24)); vline(c, x + 3, 73, 79, (60, 30, 24)); c.line(x + 1, 79, x + 3, 77, (60, 30, 24))
        c.set(x + 5, 78, (60, 30, 24)); c.set(x + 6, 79, (60, 30, 24))
    # hanging red lanterns at the eave corners (sway)
    for i, lx in enumerate((64, 320)):
        s = SW[(t + i) % 4] * 2
        yb = 60 + (0 if lx < 192 else 0)
        c.line(lx, yb, lx + s, yb + 8, (40, 30, 26))
        glow(c, lx + s, yb + 20, 26, '#ff6040', .42)
        sphere(c, lx + s, yb + 20, 8, 10, None, rp=[(120, 20, 20), (180, 34, 30), (220, 60, 44), (250, 120, 80), (255, 190, 140)])
        for k in (-4, 0, 4):
            c.line(lx + s + k, yb + 11, lx + s + k * 1.4, yb + 29, (150, 24, 22))
        c.rect(lx - 5 + s, yb + 9, lx + 5 + s, yb + 10, (60, 40, 30)); c.rect(lx - 5 + s, yb + 30, lx + 5 + s, yb + 31, (60, 40, 30))
        c.rect(lx - 1 + s, yb + 17, lx + 1 + s, yb + 22, (255, 220, 160))
        vline(c, lx + s, yb + 32, yb + 40, gd[2]); c.set(lx + s, yb + 41, gd[1])
    # gnarled pine (left) and bronze incense ding (right), both outside the cast band
    pine_pads(c, 26, 176, 3)
    ell(c, 30, 177, 18, 3, (120, 114, 104))
    br = [(54, 44, 30), (90, 72, 44), (126, 104, 62), (170, 146, 92), (210, 190, 136)]
    body = _poly_mask([(334, 140), (378, 140), (374, 166), (338, 166)])
    shade_mask(c, body, br)
    c.rect(330, 134, 382, 139, br[3]); hline(c, 330, 382, 134, br[4]); hline(c, 330, 382, 139, br[0])
    for (a, b) in ((336, 128), (372, 128)):
        c.rect(a, b, a + 4, 134, br[2]); vline(c, a, b, 134, br[3]); hline(c, a, a + 4, b, br[4])
    for x in range(342, 372, 8):
        c.rect(x, 146, x + 4, 150, br[1]); c.set(x, 146, br[3])            # taotie relief squares
    for lx in (340, 370):
        c.rect(lx, 167, lx + 3, 180, br[1]); vline(c, lx, 167, 180, br[3]); hline(c, lx - 2, lx + 5, 180, br[0])
    hline(c, 338, 374, 133, (90, 70, 60)); c.set(352, 132, (255, 120, 60)); c.set(360, 132, (255, 150, 70))
    smoke(c, 356, 128, t, 9, (236, 232, 228), .45, 6, 10, 3)
    # falling leaves: staggered phases for a seamless drift
    r = random.Random(21)
    for i in range(22):
        x0, y0, ph = r.randint(0, W - 1), r.randint(0, 180), r.randint(0, 3)
        s = (ph + t) % 4
        x = (x0 + s * 5 + SW[s] * 3) % W; y = (y0 + s * 6) % 186
        col = (230, 160, 60) if i % 2 else (200, 80, 60)
        c.set(x, y, col); c.set(x + (1 if s % 2 else -1), y, mix(col, (80, 40, 30), .3)); c.set(x, y + 1, mix(col, (80, 40, 30), .45))
    vignette(c, .28)
    return c


STAGES_B = dict(desert=desert, snowfield=snowfield, cave=cave, temple=temple, throne_room=throne_room,
                library=library, office=office, apartment=apartment, hospital=hospital,
                police_station=police_station, nightclub=nightclub, train_station=train_station,
                sect_courtyard=sect_courtyard)
