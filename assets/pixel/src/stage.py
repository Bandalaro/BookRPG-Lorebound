"""Location backdrops for the Stage 4 theatre band (docs/features/game-ui-v2.md Â§4.x).

Same pixel-bg/1 format as bg.py (384x192, 4 looping frames), one function per id, t = loop frame 0-3.
Floor convention: every cast figure (64x96) stands with its feet on y = FLOOR_Y (180). The app shows a horizontal
window of rows 52..154 (exterior) / 88..191 (interior), so the band x 72..312 / y 120..191 stays free of tall props
(floor detail only).
Base palettes are day / evening; the app shifts them for time of day at runtime.
HD art 2 (2026-11-20): every helper takes 384x192-space pixels and its hard-coded sizes are doubled again
(torch, candle, flame, lamp, birds, books, barrel, crate, ...). Light comes from the upper-left. Shading is flat
bands (no checker dither), 1-px selective outlines. Each STAGES entry renders through bg.fit_palette (<= 250
colours per loop)."""
import math, random
from lib import ramp, mix
from bg import (BW, BH, C, new, dmix, bmix, blevel, grad, ridge, glow, stars, bricks, vignette, window_grid, ell,
                qmix, sphere, fit_palette)

FLOOR_Y = 180
PP = (0, 1, 2, 1)       # ping-pong steps -> seamless 4-frame loops (multiply by 4 for 384-space pixels)
SW = (0, 1, 0, -1)      # sway steps
BOOKS = ['#7a2a3a', '#2a4a7a', '#3a6a4a', '#8a6a2a', '#5a3a6a', '#2a5a6a', '#9a4a2a']
DARK = (8, 6, 14)


# ======================================================================= helpers
def n2(x, y, seed=0):
    h = (int(x) * 374761393 + int(y) * 668265263 + int(seed) * 2246822519) & 0xffffffff
    h = ((h ^ (h >> 13)) * 1274126177) & 0xffffffff
    return (h ^ (h >> 16)) / 0xffffffff


def vn2(x, y, s, seed=0):
    """Smooth value noise, cell size s pixels."""
    fx, fy = x / s, y / s
    ix, iy = math.floor(fx), math.floor(fy)
    u, v = fx - ix, fy - iy
    u, v = u * u * (3 - 2 * u), v * v * (3 - 2 * v)
    a, b = n2(ix, iy, seed), n2(ix + 1, iy, seed)
    cc, d = n2(ix, iy + 1, seed), n2(ix + 1, iy + 1, seed)
    return (a * (1 - u) + b * u) * (1 - v) + (cc * (1 - u) + d * u) * v


def gcol(stops, f, x, y):
    """Colour at f (0..1) along `stops`: 3 flat bands per stop pair joined by thin seams (bg.grad look, no grain)."""
    stops = [C(s) for s in stops]
    n = len(stops) - 1; L = n * 3
    lv = blevel(x, y, f, L)
    i = min(lv // 3, n - 1); ff = lv / 3 - i
    return mix(stops[i], stops[i + 1], ff) if ff < 1 else stops[i + 1]


def tint(c, x, y, col, k):
    p = c.get(x, y)
    if p:
        c.set(x, y, mix(p, C(col), k))


def tint_rect(c, x0, y0, x1, y1, col, k, dither=False):
    """Flat tint over a box. dither=True (legacy) now means a lighter, even tint (no checkerboard)."""
    k = k * .55 if dither else k
    for y in range(int(y0), int(y1) + 1):
        for x in range(int(x0), int(x1) + 1):
            tint(c, x, y, col, k)


def beam(c, top, bot, y0, y1, col, k=.18):
    """Translucent light shaft from (xl, xr) at y0 to (xl, xr) at y1, fading downwards, 5-px soft edges.
    Strength is quantised to 1/24 steps: smooth flat bands, no dither dots."""
    col = C(col)
    for y in range(int(y0), int(y1) + 1):
        f = (y - y0) / max(1, y1 - y0)
        xl = top[0] + (bot[0] - top[0]) * f
        xr = top[1] + (bot[1] - top[1]) * f
        for x in range(int(xl), int(xr) + 1):
            e = min(1., (min(x - xl, xr - x) + .5) / 5)
            kk = round(k * (1 - f * .5) * e * 24) / 24
            if kk > 0:
                tint(c, x, y, col, kk)


FL = ((150, 40, 30), (226, 82, 34), (255, 150, 50), (255, 214, 110), (255, 248, 220))


def flame(c, x, y, t, seed=0, big=False):
    """Flickering flame with its base at (x, y): dark-red skin, orange body, yellow core, white-hot root,
    a side tongue and a spark breaking off the tip. Call after the glow."""
    s = (t + seed) % 4
    h = (12, 16, 13, 19)[s] + (8 if big else 0)
    w0 = 7. if big else 4.2
    sway = SW[s] * 3
    for i in range(h):
        f = i / h
        hw = w0 * (1 - f) ** .8 * min(1., .6 + f * 4)
        xx = x + sway * f * f + math.sin(f * 5 + s * 1.7 + seed) * f * 1.2
        yy = y - i
        for px in range(round(xx - hw), round(xx + hw) + 1):
            d = abs(px - xx) / max(.6, hw)
            k = 4 if d < .3 and f < .35 else 3 if d < .5 and f < .6 else 2 if d < .8 and f < .85 else 1
            if d > .92 and hw > 2:
                k = 0 if f > .5 else 1
            c.set(px, yy, FL[k])
    tx = x + (w0 * .7 if s % 2 else -w0 * .7)                       # side tongue
    for i in range(int(h * .45)):
        f = i / (h * .45)
        hw = (w0 * .35) * (1 - f)
        c.rect(round(tx - hw + SW[s] * f), y - 2 - i, round(tx + hw + SW[s] * f), y - 2 - i, FL[2] if f < .5 else FL[1])
    c.rect(x - 1, y - 2, x + 1, y, FL[4])
    if s % 2:
        c.set(x + sway - SW[(s + 1) % 4] * 2, y - h - 3, FL[2]); c.set(x + sway + 2, y - h - 7, FL[1])


def torch(c, x, y, t, seed=0, r=40):
    """Wall torch, cup top at (x, y): iron cup with prongs, wrapped wooden haft, wall band, flame + glow."""
    glow(c, x, y - 12, r + (t + seed) % 2 * 3, '#ffa040', .5)
    ir = ramp('#4a3e3a'); wd = ramp('#6a4630')
    for yy in range(y + 4, y + 21):                                   # haft
        c.rect(x - 2, yy, x + 2, yy, wd[2]); c.set(x - 2, yy, wd[3]); c.set(x + 2, yy, wd[1])
    for yy in range(y + 5, y + 12, 3):                                # binding
        c.rect(x - 2, yy, x + 2, yy, wd[1])
    c.rect(x - 4, y + 12, x + 4, y + 15, ir[2]); c.rect(x - 4, y + 12, x + 4, y + 12, ir[3]); c.rect(x - 4, y + 15, x + 4, y + 15, ir[0])
    c.set(x - 3, y + 13, ir[4]); c.rect(x + 5, y + 11, x + 6, y + 16, ir[1])        # wall band + bolt
    for yy in range(y, y + 5):                                        # cup, tapering
        hw = 6 - (yy - y)
        c.rect(x - hw, yy, x + hw, yy, ir[2]); c.set(x - hw, yy, ir[3]); c.set(x + hw, yy, ir[0])
    c.rect(x - 6, y, x + 6, y, ir[4]); c.rect(x - 5, y + 1, x + 5, y + 1, ir[1])
    for px in (x - 7, x + 7):                                         # prongs
        c.rect(px, y - 4, px, y, ir[2]); c.set(px, y - 4, ir[3])
    c.rect(x - 4, y - 2, x + 4, y - 1, (44, 30, 22)); c.set(x - 3, y - 2, (200, 90, 40)); c.set(x + 2, y - 1, (255, 150, 60))
    flame(c, x, y - 3, t, seed, big=True)


def candle(c, x, y, t, seed=0, glow_r=20):
    """Candle, wax top at (x, y): lit-left wax stick, melted lip + drip, wick, teardrop flame."""
    if glow_r > 0:
        glow(c, x, y - 7, glow_r, '#ffc060', .45)
    wx =((255, 248, 230), (236, 226, 200), (206, 192, 166), (170, 152, 128))
    c.rect(x - 2, y, x + 2, y + 10, wx[1]); c.rect(x - 2, y, x - 2, y + 10, wx[0])
    c.rect(x + 2, y + 1, x + 2, y + 10, wx[2]); c.rect(x - 2, y, x + 2, y, wx[0])
    c.rect(x + 1, y + 1, x + 1, y + 4, wx[0]); c.set(x + 1, y + 5, wx[1])                # drip
    c.set(x + 2, y + 10, wx[3])
    c.rect(x, y - 2, x, y - 1, (60, 44, 34))
    s = (t + seed) % 4
    fx = x + SW[s] * (s % 2)
    for i, hw in enumerate((1, 1.5, 1.5, 1, .5, .5, 0)):
        yy = y - 3 - i
        xx = x + (fx - x) * i / 6
        c.rect(round(xx - hw), yy, round(xx + hw), yy, (255, 170, 70) if hw <= .5 else (255, 214, 110))
    c.rect(x, y - 5, x, y - 3, (255, 248, 220))


def smoke(c, x, y, t, n=6, col=(200, 200, 206), k=.5, spread=4.8, step=12):
    """Rising plume: every puff (3 lobes each) adds into ONE metaball field, thresholded into a hard-edged
    shape with 3 flat value steps - lit upper-left crown, mid body, darker lower-right edge - so puff circles
    never show through each other. Puffs swell, drift sideways and pinch out at the top (tapering column).
    One opacity for the whole plume (k only sets how strongly it covers: .35 -> .78, .5 -> .87).
    spread / step are pixels of the canvas it is drawn on. Loops seamlessly over 4 frames (lobes are keyed to
    the puff's height p, not its index)."""
    col = C(col)
    tones = (mix(col, (255, 255, 248), .62), col, mix(col, (36, 34, 54), .42))
    al = min(.94, .56 + k * .62)
    blobs = []; puffs = []
    for i in range(-1, n + 1):
        p = i + t / 4
        if p < 0 or p > n:
            continue
        rr = (1.6 + step * .42 + p * step * .17) * min(1, .72 + p * .28) * min(1, (n - p) / 1.6) ** .8
        if rr < .8:
            continue
        xx = x + math.sin(p * 1.1) * spread * p * .22 + p * spread * .42
        yy = y - p * step
        puffs.append((xx, yy, rr))                     # lowest (youngest) first: it sits in front
        for j in range(3):
            a = p * 1.9 + j * 2.09
            o = rr * .38
            blobs.append((xx + math.cos(a) * o, yy + math.sin(a) * o * .8, rr * (.74 if j else .86)))
    if not blobs:
        return
    def f(px, py):
        s = 0.
        for b in blobs:
            d2 = ((px - b[0]) ** 2 + (py - b[1]) ** 2) / (b[2] * b[2])
            if d2 < 1:
                s += (1 - d2) ** 2
        return s
    th = .32
    o2 = max(1, round(step * .12))
    x0 = int(min(b[0] - b[2] for b in blobs)) - 1; x1 = int(max(b[0] + b[2] for b in blobs)) + 1
    y0 = int(min(b[1] - b[2] for b in blobs)) - 1; y1 = int(max(b[1] + b[2] for b in blobs)) + 1
    for py in range(max(0, y0), min(c.h - 1, y1) + 1):
        for px in range(max(0, x0), min(c.w - 1, x1) + 1):
            if f(px, py) < th:
                continue
            own = next((q for q in puffs if math.hypot(px - q[0], py - q[1]) < q[2] * .95), None)
            if own is None:
                own = min(puffs, key=lambda q: math.hypot(px - q[0], py - q[1]) / q[2])
            u, v = (px - own[0]) / own[2], (py - own[1]) / own[2]
            nz = math.sqrt(max(0., 1 - u * u - v * v))
            li = -.5 * u - .6 * v + .62 * nz                  # each billow is a dome lit from the upper-left
            if li > .78:
                tone = tones[0]
            elif li < .3 or f(px + o2, py + o2) < th:
                tone = tones[2]                               # billow undersides + the plume's lower-right edge
            else:
                tone = tones[1]
            tint(c, px, py, tone, al)


def persp_floor(c, y0, y1, a, b, seam, mode='planks', k=6, vy=None, rows=3, fade=(10, 8, 18), fk=.4, seed=0):
    """Floor in one-point perspective (vanishing point (BW/2, vy)). mode: planks | tiles. 1-px seams with a
    2-px light lip, plank grain streaks / per-tile tone. k and rows keep their 192-era meaning (same number of
    boards / tile rows), the internal depth constant doubled for 384 space."""
    a, b = C(a), C(b)
    seam = C(seam) if seam is not None else None
    vy = y0 - 56 if vy is None else vy
    cx = BW / 2
    mid = mix(a, b, .5)
    for y in range(y0, y1 + 1):
        d = y - vy
        du = k / d
        dv = rows * 160 / d / d
        ff = fk * (1 - (y - y0) / max(1, y1 - y0))
        for x in range(BW):
            u = (x - cx) / d * k
            iu = math.floor(u)
            fu = u - iu
            v = rows * 160 / d
            if mode == 'planks':
                vv = v / 2 + n2(iu, 1, seed) * 3
                fv = vv - math.floor(vv)
                dvv = dv / 2
                r = n2(iu, math.floor(vv), seed)
                col = a if r < .4 else b if r < .8 else mid
                if fu < du or fv < dvv:
                    col = seam
                else:
                    if n2(iu * 7 + int(fu * 7), int(vv * 9), seed + 2) < .14:
                        col = mix(col, seam, .28)
                    elif fu < du * 2.5 or fv < dvv * 2.5:
                        col = mix(col, (255, 236, 200), .1)
                    elif fu > 1 - du * 1.5:
                        col = mix(col, seam, .15)
                    if n2(iu, math.floor(vv), seed + 5) < .05 and abs(fu - .5) < du * 1.5 and abs(fv - .5) < dvv * 1.5:
                        col = mix(col, seam, .6)
            else:
                iv = math.floor(v)
                fv = v - iv
                col = a if (iu + iv) % 2 else b
                col = mix(col, (0, 0, 0), int(n2(iu, iv, seed + 3) * 3) * .04)
                if seam is not None and (fu < du * .9 or fv < dv * .9):
                    col = seam
                elif fu < du * 2.2 or fv < dv * 2.2:
                    col = mix(col, (255, 244, 230), .1)
                elif fu > 1 - du * 1.2 or fv > 1 - dv * 1.2:
                    col = mix(col, (0, 0, 0), .08)
            if ff > 0:
                col = mix(col, fade, round(ff * 10) / 10)
            c.set(x, y, col)


def _cells(x0, y0, x1, y1, sx, sy, seed):
    """Jittered-grid Voronoi over the box (+1 px border): {(x, y): (cell id, distance to the cell border in px)}."""
    out = {}
    pts = {}
    def pt(ii, jj):
        if (ii, jj) not in pts:
            pts[ii, jj] = ((ii + .15 + n2(ii, jj, seed) * .7) * sx, (jj + .15 + n2(ii, jj, seed + 1) * .7) * sy)
        return pts[ii, jj]
    for y in range(y0 - 2, y1 + 3):
        j0 = math.floor(y / sy)
        for x in range(x0 - 2, x1 + 3):
            i0 = math.floor(x / sx)
            b1 = b2 = 1e9; cell = cell2 = None
            for jj in (j0 - 1, j0, j0 + 1):
                for ii in (i0 - 1, i0, i0 + 1):
                    px, py = pt(ii, jj)
                    d = math.hypot((x - px) / sx, (y - py) / sy)
                    if d < b1:
                        b2, cell2, b1, cell = b1, cell, d, (ii, jj)
                    elif d < b2:
                        b2, cell2 = d, (ii, jj)
            out[x, y] = (cell, (b2 - b1) * min(sx, sy) * .5, cell2, pt(*cell))
    return out


def rock_tex(c, x0, y0, x1, y1, base, seed, s=24, cond=None, strata=1., top=4):
    """Faceted rock: Voronoi chunks (s px across, squashed by `strata` for layered cliffs). Each chunk is a
    planar facet lit by its own tilt toward the upper-left light, brighter toward its upper-left corner, over a
    broad swell that darkens downward. Only about half the chunk borders are dark 1-px crack joints (so chunks
    merge into larger masses instead of a cobble wall); the rest are plain tone steps. Lit lip on upper-left
    facet edges, shadow on lower-right ones; with cond, the silhouette gets a lit top-left rim and a dark
    right / bottom edge. top caps the ramp."""
    rp = ramp(base); top = max(2, min(4, top))
    x0, y0, x1, y1 = int(x0), int(y0), int(x1), int(y1)
    cl = _cells(x0, y0, x1, y1, s, s / strata, seed)
    lx, ly = -.62, -.78
    H = max(1, y1 - y0)
    bw = 2 if s >= 14 else 1                          # bevel width: lit lip / shaded foot of each facet
    def crack(e):
        a, b = sorted((e[0], e[2]))
        return n2(a[0] * 31 + b[0], a[1] * 17 + b[1], seed + 6) < .38
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            if cond and not cond(x, y):
                continue
            e = cl[x, y]; cell, gap, _, (px, py) = e
            a = n2(*cell, seed + 3) * math.tau; tilt = .3 + n2(*cell, seed + 4) * .7
            l = (.46 + .4 * tilt * (math.cos(a) * lx + math.sin(a) * ly)
                 + ((x - px) * lx + (y - py) * ly) / s * .85           # ramp inside the facet: lit upper-left
                 + (vn2(x, y, s * 4, seed + 9) - .5) * .3 - (y - y0) / H * .16)
            i = max(1, min(top, 1 + int(l * (top - 1) + .5)))
            if gap < .55:
                if crack(e):
                    c.set(x, y, rp[0]); continue
            else:                                       # bevels only along real cracks; other borders are
                ul = cl[x - bw, y - bw]                 # plain tone steps, so facets merge into larger masses
                dr = cl[x + bw, y + bw]
                if ul[0] != cell and crack((cell, 0, ul[0])):
                    i = min(top, i + 1)
                elif dr[0] != cell and crack((cell, 0, dr[0])):
                    i = max(0, i - 2)
            if cond:
                if not cond(x - 1, y) or not cond(x, y - 1):
                    i = min(4, top + (not cond(x, y - 1)))
                elif not cond(x + 1, y) or not cond(x, y + 1):
                    i = 0
            c.set(x, y, rp[i])


def fieldstone(c, x0, y0, x1, y1, base, seed, cw=20, ch=14, mortar=None, cond=None):
    """Irregular rounded stones (jittered-grid Voronoi): per-stone tone, 2-px lit top-left rim, shadowed
    bottom-right rim, dark mortar joints. cw / ch = mean stone size in pixels."""
    rp = ramp(base); mortar = C(mortar) if mortar else rp[0]
    x0, y0, x1, y1 = int(x0), int(y0), int(x1), int(y1)
    cl = _cells(x0, y0, x1, y1, cw, ch, seed)
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            if cond and not cond(x, y):
                continue
            s, gap = cl[x, y][:2]
            if gap < .9:
                c.set(x, y, mortar); continue
            ti = (1, 2, 2, 3)[int(n2(*s, seed + 2) * 3.99)]
            col = rp[ti]
            if any(cl[x - d, y - d][0] != s or cl[x - d, y - d][1] < .9 for d in (1, 2)):
                col = rp[min(4, ti + 1)]
            elif any(cl[x + d, y + d][0] != s or cl[x + d, y + d][1] < .9 for d in (1, 2)):
                col = rp[max(0, ti - 1)]
            elif n2(x, y, seed + 7) < .025:
                col = rp[max(0, ti - 1)]
            c.set(x, y, col)


def _frame_ring(c, ins, x0, y0, x1, y1, frame, cx, cy, width=4):
    """Bevelled frame `width` px around the mask ins(x, y): inner dark lip, lit top-left / shaded bottom-right body,
    1-px dark outer outline."""
    fr = ramp(frame) if not isinstance(frame, list) else frame
    fo = mix(fr[0], DARK, .45)
    dist = {}
    for y in range(int(y0) - width, int(y1) + width + 1):
        for x in range(int(x0) - width, int(x1) + width + 1):
            if ins(x, y):
                continue
            for d in range(1, width + 1):
                if any(ins(x + dx, y + dy) for dx in range(-d, d + 1) for dy in (-d, d)) or \
                        any(ins(x + dx, y + dy) for dx in (-d, d) for dy in range(-d + 1, d)):
                    dist[x, y] = d; break
    for (x, y), d in dist.items():
        lit = (x - cx) + (y - cy) * .9 < 0
        if d == 1:
            col = fr[0]
        elif d == width:
            col = fo
        elif d == 2:
            col = fr[3] if lit else fr[1]
        else:
            col = fr[2] if lit else mix(fr[1], fr[2], .5)
        c.set(x, y, col)


def _glass(c, ins, x0, y0, x1, y1, stops, night):
    """Gradient pane + two diagonal reflection streaks; night (0..1) dims the sky seen through it."""
    st = [mix(C(s), (14, 18, 40), night) for s in stops]
    for y in range(int(y0), int(y1) + 1):
        f = (y - y0) / max(1, y1 - y0)
        for x in range(int(x0), int(x1) + 1):
            if ins(x, y):
                col = gcol(st, f, x, y)
                q = (x - x0) + (y - y0) * .8
                w = (x1 - x0)
                if w * .18 < q < w * .18 + 3 or w * .3 < q < w * .3 + 1.5:
                    col = mix(col, (255, 255, 255), .22 * (1 - night * .6))
                c.set(x, y, col)


def arch_window(c, x0, y0, x1, y1, stops, frame, mull=True, inside=None, night=0.):
    """Round-topped window: gradient glass with reflection streaks, 4-px bevelled frame (lit top-left),
    3-px mullion + transom with a lit edge. night dims the glass toward a night sky."""
    w = (x1 - x0) / 2; cx = (x0 + x1) / 2
    def ins(x, y):
        return x0 <= x <= x1 and y0 <= y <= y1 and (y >= y0 + w or ((x - cx) / (w + .5)) ** 2 + ((y - (y0 + w)) / (w + .5)) ** 2 <= 1)
    _glass(c, ins, x0, y0, x1, y1, stops, night)
    _frame_ring(c, ins, x0, y0, x1, y1, frame, cx, (y0 + y1) / 2)
    if inside:
        inside(ins)
    if mull:
        fr = ramp(frame)
        m = int(cx) - 1
        c.rect(m, y0 + 1, m + 2, y1, fr[2]); c.rect(m, y0 + 1, m, y1, fr[3]); c.rect(m + 2, y0 + 1, m + 2, y1, fr[1])
        ty = int(y0 + w + (y1 - y0 - w) / 2)
        c.rect(x0, ty, x1, ty + 2, fr[2]); c.rect(x0, ty, x1, ty, fr[3]); c.rect(x0, ty + 2, x1, ty + 2, fr[1])
        c.rect(m, ty, m + 2, ty + 2, fr[2])


def rect_window(c, x0, y0, x1, y1, stops, frame, cols=2, rows=2, night=0.):
    """Gradient pane with reflection streaks, a 4-px bevelled frame and 2-px glazing bars (lit top / left edge)."""
    fr = ramp(frame)
    ins = lambda x, y: x0 <= x <= x1 and y0 <= y <= y1
    _glass(c, ins, x0, y0, x1, y1, stops, night)
    _frame_ring(c, ins, x0, y0, x1, y1, frame, (x0 + x1) / 2, (y0 + y1) / 2)
    for i in range(1, cols):
        xx = x0 + (x1 - x0) * i // cols
        c.rect(xx, y0, xx + 1, y1, fr[2]); c.rect(xx, y0, xx, y1, fr[3])
    for i in range(1, rows):
        yy = y0 + (y1 - y0) * i // rows
        c.rect(x0, yy, x1, yy + 1, fr[2]); c.rect(x0, yy, x1, yy, fr[3])


def drape(c, x0, y0, x1, y1, base, folds=4, sway=0., tie=None, side='l'):
    """Hanging curtain: vertical folds shaded as rounded cloth (lit left flanks, deep valleys), widening toward
    the hem; tie = y of a tie-back that gathers the cloth toward `side` ('l' / 'r'); dark hem with lit crests."""
    rp = ramp(base)
    W = x1 - x0 + 1; H = max(1, y1 - y0)
    for y in range(int(y0), int(y1) + 1):
        f = (y - y0) / H
        gw = W
        if tie is not None:
            gw = W * (1 - .55 * math.exp(-((y - tie) / (H * .16)) ** 2) * (1 if y >= y0 else 0))
        xs = x0 if side == 'l' else x1 - gw + 1
        for x in range(int(xs), int(xs + gw)):
            u = (x - xs) / max(1, gw) * folds + sway * f * f + f * .15
            ph = u - math.floor(u)
            l = .5 + .5 * math.sin(ph * math.tau + .9)
            i = 0 if l < .1 else 1 if l < .32 else 2 if l < .7 else 3 if l < .93 else 4
            if y >= y1 - 2:
                i = max(0, i - 1)
            c.set(x, y, rp[i])
        if tie is not None and abs(y - tie) < 2:
            c.rect(xs - 1, y, xs + gw, y, rp[0] if abs(y - tie) == 1 else mix(rp[4], (230, 190, 90), .6))


def shelf(c, x0, y0, x1, y1, seed, wood='#5a3a24', dk=0.):
    """Bookcase: 24-px bays, books 4-8 px wide with lit spines, gilt bands and title plates, the odd leaning
    book, gap or lying stack; 4-px shelf boards with a lit lip."""
    r = random.Random(seed); wd = ramp(wood)
    m = lambda col: mix(col, DARK, dk)
    c.rect(x0, y0, x1, y1, m(wd[0]))
    sy = y0 + 4
    while sy + 24 <= y1:
        for yy in range(sy, sy + 20):                             # back panel, darker toward the top
            c.rect(x0 + 2, yy, x1 - 2, yy, m(mix(wd[0], DARK, .3 - (yy - sy) / 80)))
        bx = x0 + 4
        while bx < x1 - 3:
            bw = r.choice((4, 4, 5, 5, 6, 6, 8)); h = r.randint(12, 19); bc = ramp(r.choice(BOOKS))
            q = r.random()
            if q < .06:
                bx += 6; continue
            xe = min(x1 - 4, bx + bw - 1)
            if q < .12 and xe - bx > 2:                           # lying stack
                for k in range(3):
                    sc = ramp(r.choice(BOOKS)); yy = sy + 19 - k * 4
                    c.rect(bx, yy - 3, bx + 12, yy, m(sc[2])); c.rect(bx, yy - 3, bx + 12, yy - 3, m(sc[3]))
                    c.rect(bx + 12, yy - 3, bx + 12, yy, m(sc[1])); c.rect(bx + 1, yy - 2, bx + 1, yy - 1, m((236, 226, 200)))
                bx += 15; continue
            top = sy + 20 - h
            c.rect(bx, top, xe, sy + 19, m(bc[2]))
            c.rect(bx, top, bx, sy + 19, m(bc[3]))
            if xe - bx >= 4:
                c.rect(bx + 1, top, bx + 1, sy + 19, m(mix(bc[3], bc[2], .5)))
            c.rect(xe, top + 1, xe, sy + 19, m(bc[1]))
            c.rect(bx, top, xe, top, m(bc[4]))
            if h > 13:
                gy = top + 3
                c.rect(bx, gy, xe, gy, m(mix(bc[4], (240, 200, 90), .5)))
                c.rect(bx, sy + 16, xe, sy + 16, m(mix(bc[4], (240, 200, 90), .5)))
                if xe - bx >= 4:
                    c.rect(bx + 1, gy + 3, xe - 1, gy + 5, m(mix(bc[1], (230, 220, 190), .6)))
            bx += bw
            if r.random() < .05 and bx < x1 - 12:                 # leaning book
                lc = ramp(r.choice(BOOKS))
                for k in range(16):
                    c.rect(bx + k * .35, sy + 19 - k, bx + 3 + k * .35, sy + 19 - k, m(lc[2] if k else lc[1]))
                    c.set(bx + k * .35, sy + 19 - k, m(lc[3]))
                bx += 10
        c.rect(x0, sy + 20, x1, sy + 23, m(wd[2])); c.rect(x0, sy + 20, x1, sy + 20, m(wd[4]))
        c.rect(x0, sy + 21, x1, sy + 21, m(wd[3])); c.rect(x0, sy + 23, x1, sy + 23, m(wd[1]))
        c.rect(x0, sy + 24, x1, sy + 24, m(mix(wd[0], DARK, .5)))
        sy += 24
    c.rect(x0, y0, x0 + 3, y1, m(wd[2])); c.rect(x0, y0, x0, y1, m(wd[4])); c.rect(x0 + 3, y0, x0 + 3, y1, m(wd[1]))
    c.rect(x1 - 3, y0, x1, y1, m(wd[1])); c.rect(x1 - 3, y0, x1 - 3, y1, m(wd[3])); c.rect(x1, y0, x1, y1, m(wd[0]))
    c.rect(x0, y0, x1, y0 + 3, m(wd[3])); c.rect(x0, y0, x1, y0, m(wd[4])); c.rect(x0, y0 + 3, x1, y0 + 3, m(wd[1]))


def lamp_post(c, x, ytop, ybot, t, col='#ffd890', seed=0, pole=(34, 34, 44)):
    """Iron street lamp: cap + finial, four-pane lantern head (ytop..ytop+14), 4-px lit pole with a collar
    and a flared, stepped foot at ybot."""
    pole = C(pole); pr = ramp(pole); col = C(col)
    hot = mix(col, (255, 252, 236), .6)
    glow(c, x, ytop + 6, 44 + (t + seed) % 2 * 2, col, .5)
    for yy in range(ytop + 15, ybot + 1):                             # pole
        c.rect(x - 2, yy, x + 1, yy, pr[2]); c.set(x - 2, yy, pr[4]); c.set(x - 1, yy, pr[3]); c.set(x + 1, yy, pr[0])
    for yy, hw in ((ytop + 28, 3), (ytop + 29, 4), (ytop + 30, 3)):
        c.rect(x - hw - 1, yy, x + hw, yy, pr[2]); c.set(x - hw - 1, yy, pr[4])
    for k, hw in enumerate((7, 6, 6, 5, 4, 4, 3, 3)):                 # flared foot
        yy = ybot - k
        c.rect(x - hw - 1, yy, x + hw, yy, pr[1] if k == 0 else pr[2]); c.set(x - hw - 1, yy, pr[3])
    c.rect(x - 7, ybot - 2, x + 6, ybot - 2, pr[3])
    for yy in range(ytop + 1, ytop + 13):                             # lantern glass, flared upward
        hw = 5 + (yy - ytop - 1) // 6 * -1 + 1
        c.rect(x - hw - 1, yy, x + hw, yy, col)
        c.rect(x - hw + 1, yy, x + hw - 2, yy, hot)
    c.rect(x - 1, ytop + 1, x, ytop + 12, mix(col, pole, .55))      # frame bars
    c.rect(x - 7, ytop + 6, x + 6, ytop + 6, mix(col, pole, .55))
    c.rect(x - 3, ytop + 3, x - 2, ytop + 4, (255, 255, 248))
    c.rect(x - 6, ytop + 13, x + 5, ytop + 14, pr[2]); c.rect(x - 6, ytop + 13, x + 5, ytop + 13, pr[3])
    c.rect(x - 8, ytop - 1, x + 7, ytop, pr[2]); c.rect(x - 8, ytop - 1, x + 7, ytop - 1, pr[4])     # cap
    c.rect(x - 6, ytop - 3, x + 5, ytop - 2, pr[2]); c.rect(x - 4, ytop - 5, x + 3, ytop - 4, pr[2])
    c.rect(x - 6, ytop - 3, x - 4, ytop - 3, pr[3])
    c.rect(x - 1, ytop - 8, x, ytop - 6, pr[2]); c.set(x - 1, ytop - 8, pr[4])


def birds(c, t, pts, col=(40, 36, 50)):
    """Gull/crow shapes, 11 px wingspan, wings up / level on alternate frames, drifting with t."""
    for i, (bx, by) in enumerate(pts):
        x = bx + PP[t] * 8; y = by + SW[(t + i) % 4] * 2
        up = (t + i) % 2
        c.rect(x, y, x + 1, y, col)
        wing = ((1, -1), (2, -2), (3, -3), (4, -3), (5, -2)) if up else ((1, -1), (2, -1), (3, -1), (4, 0), (5, 1))
        for dx, dy in wing:
            c.set(x - dx, y + dy, col); c.set(x + 1 + dx, y + dy, col)
        c.set(x + 2, y, col)


def cloud(c, cx, cy, rx, col, shade):
    """Puffy cumulus: five crowns over a flat base, 2-px lit rim on the tops, a flat shaded belly band and a
    darker underside line. rx is 384-space pixels."""
    col, shade = C(col), C(shade)
    lit = mix(col, (255, 255, 250), .55)
    under = mix(shade, (0, 0, 0), .12)
    parts = [(cx, cy, rx, rx * .28), (cx - rx * .4, cy - rx * .16, rx * .42, rx * .28),
             (cx - rx * .05, cy - rx * .3, rx * .38, rx * .34), (cx + rx * .35, cy - rx * .2, rx * .36, rx * .3),
             (cx + rx * .7, cy - rx * .02, rx * .3, rx * .18)]
    def inside(x, y):
        return any(((x - px) / pr) ** 2 + ((y - py) / pq) ** 2 <= 1 for px, py, pr, pq in parts)
    x0, x1 = int(cx - rx * 1.2) - 2, int(cx + rx * 1.2) + 2
    y0, y1 = int(cy - rx * .7) - 2, int(cy + rx * .4) + 2
    m = {(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1) if inside(x, y)}
    for (x, y) in m:
        col_ = col
        if y > cy + rx * .06:
            col_ = shade
        if (x, y + 1) not in m or (x, y + 2) not in m and y > cy:
            col_ = under
        if (x, y - 1) not in m or (x - 1, y - 1) not in m or ((x, y - 2) not in m and (x + 1, y - 1) in m):
            col_ = lit
        c.set(x, y, col_)


def motes(c, t, n, seed, x0, x1, y0, y1, col=(255, 240, 200), k=.6):
    """Floating dust / pollen: drifting points, every 4th a 2x2 mote with a dim corner."""
    r = random.Random(seed)
    for i in range(n):
        x = r.randint(x0, x1) + SW[(t + i) % 4] * 4; y = r.randint(y0, y1) - PP[(t + i) % 4] * 4
        tint(c, x, y, col, k)
        if i % 4 == 0:
            tint(c, x + 1, y, col, k * .6); tint(c, x, y + 1, col, k * .6); tint(c, x + 1, y + 1, col, k * .3)


def peaks(c, base, amp, seed, col, snow=None, snow_k=.45, freq=.0125, bottom=BH - 1):
    """Mountain range: smooth heights, faces lit from the left (slope over a 20-px window), 2-px crest rim,
    slanted gullies down each face, snow caps that bleed down the gullies. freq is per 384-space pixel."""
    rp = ramp(col)
    P = 12
    hs = [vn2(x, 0, 1 / freq, seed) * .74 + vn2(x, 0, 1 / freq / 3, seed + 3) * .2 + vn2(x, 0, 1 / freq / 9, seed + 7) * .06
          for x in range(-P, BW + P)]
    lo, hi = min(hs), max(hs)
    tops = [base - (h - lo) / max(1e-6, hi - lo) * amp for h in hs]
    ymin = min(tops)
    sn = C(snow) if snow else None
    def T(x):
        return tops[min(BW + P - 1, max(0, int(x) + P))]
    def is_lit(x, dd):                                 # face orientation, spurs lean down-right from summits
        xs = x - dd * .5
        return T(xs + 6) - T(xs - 6) > 0
    # gullies: from every saddle (local crest minimum) and a few seeded face points, wandering down the fall line
    gm = {}
    r = random.Random(seed * 7 + 1)
    srcs = [x for x in range(4, BW - 4) if T(x) >= max(T(x + d) for d in range(-10, 11))]
    srcs += [r.randint(0, BW - 1) for _ in range(int(BW / 60))]
    for sx in srcs:
        d0 = 3 if T(sx) >= max(T(sx - 10), T(sx + 10)) - 1 else int(4 + r.random() * amp * .25)
        L = int(amp * (.35 + r.random() * .4))
        side = (T(sx + 6) - T(sx - 6))
        drift = 0 if abs(side) < 2 else (-.32 if side > 0 else .32)
        ph = r.random() * 6
        for dd in range(d0, d0 + L):
            gx = sx + drift * (dd - d0) + math.sin(dd * .19 + ph) * 1.6
            gy = int(round(T(sx))) + dd
            w = 2 if dd - d0 < L * .55 else 1
            for k in range(w):
                gm[int(round(gx)) + k, gy] = 'g'
            gm.setdefault((int(round(gx)) - 1, gy), 'l')
    for x in range(BW):
        top = tops[x + P]
        ty = int(round(top))
        lim = ymin + amp * snow_k + n2(x // 3, 0, seed) * 8
        for y in range(ty, bottom + 1):
            dd = y - ty
            lit = is_lit(x, dd)
            i = 3 if lit else 2
            g = gm.get((x, y)) if dd > 2 else None
            if g == 'g':
                i -= 1
            elif g == 'l' and lit:
                i += 1
            col_ = rp[max(0, min(4, i))]
            if dd <= 1:
                col_ = rp[4] if lit else rp[3]
            if sn:
                cap = y < lim and dd < 22 + n2(x // 3, 1, seed) * 12
                if cap or (g == 'g' and y < lim + 18 and dd < 44):
                    col_ = sn if lit else mix(sn, rp[2], .4)
                    if g == 'g':
                        col_ = mix(sn, rp[2], .2) if lit else mix(sn, rp[2], .55)
                    if dd <= 1:
                        col_ = mix(sn, (255, 255, 255), .5) if lit else sn
                elif lim <= y < lim + 2 and dd < 26:
                    col_ = mix(sn, rp[2], .45) if lit else mix(sn, rp[2], .7)     # clean 2-px melt line
            c.set(x, y, col_)


def silhouette(c, x, y, col=(11, 13, 28), edge=(200, 170, 90)):
    """Preview-only stand-in for a 64x96 cast figure (feet at y + 95)."""
    ell(c, x + 32, y + 16, 10, 12, col)
    c.rect(x + 28, y + 26, x + 36, y + 30, col)
    c.rect(x + 18, y + 30, x + 46, y + 62, col)
    c.rect(x + 20, y + 63, x + 29, y + 95, col); c.rect(x + 35, y + 63, x + 44, y + 95, col)
    c.rect(x + 10, y + 32, x + 16, y + 62, col); c.rect(x + 48, y + 32, x + 54, y + 62, col)


# ======================================================================= backdrop props (384-space)
def timber(c, x0, y0, x1, y1, base, seed=0, vertical=True):
    """Wooden post / beam: lit leading edge (2 px), shadowed trailing edge, long grain streaks, knots with a
    dark eye and a lit rim."""
    rp = ramp(base)
    x0, y0, x1, y1 = int(x0), int(y0), int(x1), int(y1)
    c.rect(x0, y0, x1, y1, rp[2])
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            a, b = (x, y) if vertical else (y, x)
            if n2(a, b // 14, seed) < .15:
                c.set(x, y, rp[1])
            elif n2(a, b // 22, seed + 1) < .06:
                c.set(x, y, rp[3])
    if vertical:
        c.rect(x0, y0, x0, y1, rp[4]); c.rect(x0 + 1, y0, x0 + 1, y1, rp[3]); c.rect(x1, y0, x1, y1, rp[0])
        if x1 - x0 > 6:
            c.rect(x1 - 1, y0, x1 - 1, y1, rp[1])
    else:
        c.rect(x0, y0, x1, y0, rp[4]); c.rect(x0, y0 + 1, x1, y0 + 1, rp[3]); c.rect(x0, y1, x1, y1, rp[0])
        if y1 - y0 > 6:
            c.rect(x0, y1 - 1, x1, y1 - 1, rp[1])
    r = random.Random(seed)
    for _ in range(int((x1 - x0) * (y1 - y0) / 900)):
        kx, ky = r.randint(x0 + 3, max(x0 + 3, x1 - 3)), r.randint(y0 + 3, max(y0 + 3, y1 - 3))
        if vertical:
            ell(c, kx, ky, 1.6, 2.6, rp[1]); c.set(kx, ky, rp[0]); c.set(kx - 1, ky - 2, rp[3])
        else:
            ell(c, kx, ky, 2.6, 1.6, rp[1]); c.set(kx, ky, rp[0]); c.set(kx - 2, ky - 1, rp[3])


def barrel(c, x0, y0, x1, y1, wood='#8a5a34', hoop=(70, 70, 76)):
    """Upright barrel: bulging staves lit from the left with seams, two 2-px iron hoops with a glint and
    rivets, dark lid ellipse with a lit rim."""
    rp = ramp(wood); hp = ramp(hoop)
    cx, w = (x0 + x1) / 2, (x1 - x0) / 2
    hoops = (y0 + 5, y0 + 6, y1 - 6, y1 - 5)
    for y in range(int(y0), int(y1) + 1):
        f = (y - y0) / max(1, y1 - y0)
        hw = w * (.86 + .14 * math.sin(f * math.pi))
        for x in range(round(cx - hw), round(cx + hw) + 1):
            u = (x - cx) / max(1, hw)
            col = rp[4] if -.75 < u < -.55 else rp[3] if u < -.3 else rp[2] if u < .4 else rp[1] if u < .8 else rp[0]
            if abs(math.asin(max(-1, min(1, u))) * 6 / math.pi % 1 - .5) > .44 and abs(u) < .85:
                col = rp[max(0, rp.index(col) - 1)]
            if y in hoops:
                col = hp[4] if -.7 < u < -.5 else hp[3] if u < -.3 else hp[2] if u < .4 else hp[1]
                if y in (hoops[1], hoops[3]):
                    col = hp[max(0, hp.index(col) - 1)]
            c.set(x, y, col)
    ell(c, cx, y0, w * .86, 2.5, rp[1]); ell(c, cx + 1, y0 + .5, w * .7, 1.6, rp[0])
    c.rect(cx - w * .6, y0 - 2, cx + w * .2, y0 - 2, rp[3])


def crate(c, x0, y0, s, wood=(150, 110, 64)):
    """Plank crate s x s: plank courses with seams, frame boards, diagonal brace, 2x2 nail heads, lit top /
    left, dark bottom / right."""
    rp = ramp(wood)
    x1, y1 = x0 + s, y0 + s - 1
    c.rect(x0, y0, x1, y1, rp[2])
    for k, yy in enumerate(range(y0 + 4, y1 - 3, max(5, s // 4))):
        c.rect(x0, yy, x1, yy, rp[1]); c.rect(x0, yy + 1, x1, yy + 1, rp[3])
        for x in range(x0 + 4, x1 - 3):
            if n2(x // 3, yy, k) < .12:
                c.set(x, yy + 3, mix(rp[2], rp[1], .6))
    c.line(x0 + 4, y1 - 4, x1 - 4, y0 + 4, rp[3], thick=3)
    c.line(x0 + 5, y1 - 3, x1 - 3, y0 + 5, rp[1])
    for b in range(3):
        c.rect(x0, y0 + b, x1, y0 + b, rp[3] if b < 2 else rp[1]); c.rect(x0 + b, y0, x0 + b, y1, rp[3] if b < 2 else rp[1])
        c.rect(x1 - b, y0, x1 - b, y1, rp[1] if b else rp[0]); c.rect(x0, y1 - b, x1, y1 - b, rp[1] if b else rp[0])
    c.rect(x0, y0, x1, y0, rp[4]); c.rect(x0, y0, x0, y1, rp[4])
    for nx, ny in ((x0 + 3, y0 + 3), (x1 - 4, y0 + 3), (x0 + 3, y1 - 4), (x1 - 4, y1 - 4)):
        c.rect(nx, ny, nx + 1, ny + 1, rp[0]); c.set(nx, ny, rp[4])


def soft_vignette(c, k=.45, ground=None):
    """Edge darkening in fine flat steps (bg.vignette). ground = first row of the near ground / floor: nothing
    above it is darkened (no radial contours across sky or sea bands) and the darkening fades in over the next
    24 rows in 4 flat steps, so props that cross that row get a soft floor-shadow fade, not a seam."""
    if ground is None:
        vignette(c, k); return
    old = [row[:] for row in c.px]
    vignette(c, k)
    for y in range(c.h):
        w = min(4, max(0, (y - ground + 6) // 6)) / 4
        if w >= 1:
            continue
        for x in range(c.w):
            o, v = old[y][x], c.px[y][x]
            c.px[y][x] = o if w == 0 or o is None or o == v else mix(o, v, w)


def foliage(c, cx, cy, rx, ry, base, seed, n=None, cond=None):
    """Leaf mass from lit clumps: dark core, each clump a 3-tone dome (lit crown upper-left, shaded lower-right
    rim) with a few leaf-tip pixels, so the mass reads as leaves, not noise."""
    rp = ramp(base); r = random.Random(seed)
    ell(c, cx, cy, rx, ry, rp[1], cond=cond)
    n = n or int(rx * ry / 22)
    cl = []
    for i in range(n):
        a = r.random() * math.tau; d = math.sqrt(r.random())
        cl.append((cx + math.cos(a) * rx * d * .9, cy + math.sin(a) * ry * d * .9, r.uniform(4.4, 8.4)))
    cl.sort(key=lambda p: p[1])
    for x, y, rr in cl:
        lit = (x - cx) / rx + (y - cy) / ry < -.2
        lo = (y - cy) / ry > .45
        tone = rp[3] if lit else rp[1] if lo else rp[2]
        ell(c, x, y, rr, rr * .8, rp[max(0, rp.index(tone) - 1)], cond=cond)
        ell(c, x - rr * .15, y - rr * .15, rr * .82, rr * .62, tone, cond=cond)
        hi = rp[min(4, rp.index(tone) + 1)]
        ell(c, x - rr * .35, y - rr * .35, rr * .38, rr * .28, hi, cond=cond)
        for k in range(3):
            aa = r.random() * math.pi + math.pi
            px, py = x + math.cos(aa) * rr, y + math.sin(aa) * rr * .8 - 1
            if cond is None or cond(px, py):
                c.set(px, py, hi if lit else tone)


def bark(c, xl, xr, y0, y1, rp, seed, sp=5):
    """Connected vertical bark furrows over a left-lit trunk whose edges at row y are xl(y), xr(y): each furrow
    wanders gently, is a 1-px dark groove (2 px in the shaded half) with a lit ridge on its left in the lit
    half, and now and then ends so the bark breaks into long plates."""
    r = random.Random(seed)
    w0 = xr(y0) - xl(y0)
    n = max(1, int(w0 / sp))
    for j in range(n):
        u0 = (j + .5 + (r.random() - .5) * .5) / n
        ph, fr = r.random() * 6, .05 + r.random() * .05
        gaps = {r.randint(y0, y1) // 10 for _ in range(int((y1 - y0) / 40))}
        for y in range(y0, y1 + 1):
            if y // 10 in gaps and n2(j, y // 10, seed) < .5:
                continue
            a, b = xl(y), xr(y)
            u = u0 + math.sin(y * fr + ph) * .6 / n
            x = int(round(a + (b - a) * u))
            if not a + 1 < x < b - 1:
                continue
            c.set(x, y, rp[0] if u > .55 else rp[1])
            if u > .6:
                c.set(x + 1, y, rp[1])
            elif u < .5:
                c.set(x - 1, y, rp[4] if u < .3 else rp[3])


def _shade_rows(c, x0, x1, y, rp, lit_frac=.3, edge=True):
    """One row of a left-lit cylinder / rounded object between x0 and x1 using ramp rp."""
    w = max(1, x1 - x0)
    for x in range(int(round(x0)), int(round(x1)) + 1):
        u = (x - x0) / w
        i = 4 if .1 < u < .22 else 3 if u < lit_frac + .05 else 2 if u < .72 else 1
        if edge and (u < .04 or u > .94):
            i = 1 if u < .04 else 0
        c.set(x, y, rp[i])


# ======================================================================= backdrops
def watchtower(t):
    c = new()
    grad(c, 0, 120, ['#2e3a6c', '#4a5288', '#7c7098', '#ba8a8c', '#eeb07e', '#f8c890'])
    glow(c, 280, 104, 140, '#ffd08a', .45)
    ell(c, 280, 100, 12, 12, (255, 228, 160)); ell(c, 279, 99, 9, 9, (255, 244, 210))
    for cx, cy, rx in ((64, 32, 40), (240, 20, 32), (340, 50, 26)):
        cloud(c, cx + PP[t] * 2, cy, rx, '#eeb0a4', '#b68090')
    peaks(c, 86, 40, 4, '#7a74a0', snow='#f0dce0', snow_k=.35, freq=.0125)
    ridge(c, 96, 12, 12, '#6e8478', freq=.015, fade='#5f7a60', rim='#9ab0a0')
    grad(c, 100, 124, ['#6a8064', '#5a7058', '#4a6248'])
    r = random.Random(8)
    fields = ((150, 150, 80), (96, 124, 72), (124, 108, 72), (168, 156, 96), (110, 136, 70))
    for i in range(70):                                          # patchwork fields with furrows + hedges
        fy = r.randint(96, 120); fx = r.randint(-8, 376)
        w = int(r.randint(10, 18) * (1 + (fy - 96) / 20)); h = 2 + (fy > 104) * 2 + (fy > 112) * 2
        col = r.choice(fields); fur = mix(col, (50, 70, 40), .22)
        for yy in range(fy, fy + h + 1):
            sk = (yy - fy) // 2
            for xx in range(fx + sk, fx + w + sk):
                c.set(xx, yy, fur if (xx - yy) % 4 == 0 else col)
        c.rect(fx + h // 2 + 1, fy + h + 1, fx + w + h // 2, fy + h + 1, (60, 84, 52))
    for i in range(50):                                          # copses
        tx, ty = r.randint(0, 383), r.randint(98, 122)
        ell(c, tx, ty, 2.4, 1.8, (52, 80, 52)); c.set(tx - 1, ty - 1, (96, 128, 80)); c.set(tx + 1, ty + 1, (36, 56, 40))
    for x in range(BW):                                          # the river
        y = int(110 + math.sin(x * .0225) * 8)
        c.rect(x, y, x, y + 1, (190, 210, 232)); c.rect(x, y + 2, x, y + 3, (140, 168, 204)); c.set(x, y + 4, (104, 130, 172))
        if (x + t * 12) % 46 < 3:
            c.set(x, y + 1, (255, 240, 214))
    for i in range(8):                                           # hamlets
        hx, hy = r.randint(16, 360), r.randint(98, 118)
        c.rect(hx, hy, hx + 7, hy + 3, (214, 204, 184)); c.rect(hx + 5, hy, hx + 7, hy + 3, (160, 150, 132))
        c.poly([(hx - 1, hy), (hx + 3.5, hy - 4), (hx + 8, hy)], (156, 72, 60)); c.set(hx + 2, hy + 2, (60, 50, 50))
    birds(c, t, ((120, 40), (144, 48), (280, 32)))
    # lookout roof: boarded underside, rafter ends
    c.rect(0, 0, 383, 12, (58, 36, 28))
    for x in range(0, BW, 28):
        c.rect(x, 0, x, 12, (40, 26, 20)); c.rect(x + 1, 0, x + 1, 12, (78, 50, 38))
    c.rect(0, 12, 383, 13, (36, 24, 18))
    for x in range(0, BW, 16):
        c.rect(x, 14, x + 9, 19, (80, 52, 38)); c.rect(x, 14, x + 9, 14, (118, 80, 54)); c.rect(x, 14, x, 19, (104, 70, 48))
        c.rect(x + 9, 15, x + 9, 19, (50, 32, 24)); c.rect(x, 20, x + 9, 20, (40, 26, 20))
        c.rect(x + 3, 16, x + 6, 17, (66, 42, 30))
    for px_ in (12, 356):
        timber(c, px_, 16, px_ + 15, 152, '#6a4430', px_)
        c.rect(px_ - 2, 20, px_ + 17, 25, (86, 58, 40)); c.rect(px_ - 2, 20, px_ + 17, 20, (124, 86, 58)); c.rect(px_ - 2, 25, px_ + 17, 25, (44, 28, 20))
        d = 1 if px_ < 100 else -1
        bx0 = px_ + (16 if d > 0 else -1)
        for k in range(3):                                       # knee brace
            c.line(bx0, 50 + k, bx0 + d * 22, 26 + k, ((120, 84, 56), (86, 58, 40), (50, 32, 24))[k])
    # bell under the roof (swings)
    bx = 58 + SW[t] * 2.5
    c.line(58, 21, bx, 30, (40, 30, 24)); c.line(59, 21, bx + 1, 30, (70, 54, 40))
    bp = ramp('#b08a44')
    c.rect(bx - 2, 30, bx + 2, 33, bp[1])
    for yy in range(33, 52):
        f = (yy - 33) / 18
        hw = 5 + f * f * 7 + (2 if yy > 48 else 0)
        _shade_rows(c, bx - hw, bx + hw, yy, bp)
    c.rect(bx - 14, 50, bx + 14, 51, bp[1]); c.rect(bx - 14, 49, bx + 14, 49, bp[3])
    c.rect(bx - 5, 38, bx + 5, 38, bp[1]); c.rect(bx - 6, 44, bx + 6, 44, bp[1])
    c.rect(bx - 1, 52, bx + 1, 55, (60, 46, 30)); c.rect(bx - 2, 55, bx + 2, 57, (70, 54, 36))
    # crenellated parapet
    for x in range(36, 344, 52):
        bricks(c, x, 88, x + 24, 123, '#8a8290', '#3a3442', bw=24, bh=12, seed=x)
        c.rect(x, 88, x + 24, 90, (186, 178, 190)); c.rect(x, 88, x + 24, 88, (214, 208, 220)); c.rect(x, 91, x + 24, 92, (146, 138, 154))
        c.rect(x + 24, 91, x + 25, 123, (70, 64, 78)); c.rect(x + 23, 91, x + 23, 123, (104, 96, 112))
        for m in range(4):                                       # moss on the merlon caps
            mx = x + 3 + (x * 7 + m * 5) % 18
            c.rect(mx, 88, mx + 2, 88, (106, 128, 78)); c.set(mx + 1, 89, (84, 104, 64))
    bricks(c, 0, 124, 383, 152, '#8a8290', '#3a3442', seed=4)
    c.rect(0, 124, 383, 127, (186, 178, 190)); c.rect(0, 124, 383, 124, (214, 208, 220)); c.rect(0, 128, 383, 129, (120, 112, 128))
    for x in range(36, 344, 52):                                  # merlon shadow on the walkway cap
        c.rect(x + 26, 124, x + 31, 127, (130, 122, 140))
    persp_floor(c, 156, 191, '#6e6872', '#625c68', '#3a3442', mode='tiles', k=3, rows=4, fk=.25)
    c.rect(0, 152, 383, 153, (44, 38, 50)); c.rect(0, 154, 383, 155, (60, 54, 66))
    # brazier (right) - fire flickers
    glow(c, 330, 116, 66 + t % 2 * 4, '#ff9a40', .55)
    ir = ramp('#4a3c3c')
    for yy in range(128, 147):
        f = (yy - 128) / 18
        _shade_rows(c, 310 + f * 8, 350 - f * 8, yy, ir)
    c.rect(308, 127, 352, 128, ir[4]); c.rect(308, 129, 352, 129, ir[1])
    for x in range(314, 348, 8):
        c.rect(x, 136, x + 1, 137, ir[0]); c.set(x, 136, ir[3])
    c.rect(318, 147, 342, 148, ir[1])
    for yy in range(149, 176):
        _shade_rows(c, 326, 333, yy, ir)
    c.rect(324, 160, 335, 162, ir[2]); c.rect(324, 160, 335, 160, ir[3])
    for k in range(2):
        c.line(328 + k, 164, 314 + k, 178, ir[1 + k]); c.line(331 + k, 164, 345 + k, 178, ir[1 - k])
    c.rect(310, 178, 350, 179, ir[0]); c.rect(310, 178, 350, 178, ir[2])
    c.rect(312, 122, 348, 126, (70, 30, 24))
    for x in range(313, 348, 3):
        c.rect(x, 123 + x % 2, x + 1, 124 + x % 2, (255, 140, 50) if (x + t) % 3 else (255, 210, 110))
    for i, fx_ in enumerate((317, 330, 343)):
        flame(c, fx_, 122, t, i, big=i == 1)
    r = random.Random(3)
    for i in range(16):
        y = 112 - (i * 7 + t * 8) % 100; x = 330 + r.randint(-16, 16) + SW[(t + i) % 4] * 4
        c.set(x, y, (255, 200, 90) if i % 2 else (255, 140, 50))
        if i % 3 == 0:
            c.set(x, y + 1, (200, 90, 40))
    soft_vignette(c, .35)
    return c


def castle_hall(t):
    c = new()
    bricks(c, 0, 0, 383, 146, '#7c7686', '#3c3646', bw=32, bh=16, seed=11)
    for y in range(0, 60):
        k = round((1 - y / 60) ** 1.6 * .5 * 12) / 12
        if k > 0:
            for x in range(BW):
                tint(c, x, y, (20, 16, 30), k)
    # plinth course
    c.rect(0, 132, 383, 146, (72, 66, 82)); c.rect(0, 132, 383, 133, (150, 144, 160)); c.rect(0, 134, 383, 135, (104, 98, 116))
    for x in range(0, BW, 48):
        c.rect(x, 136, x, 146, (44, 38, 54)); c.rect(x + 1, 136, x + 1, 146, (92, 86, 104))
    def lattice(ins):                                            # leaded diamond panes
        for y in range(18, 108):
            for x in range(BW):
                if not ins(x, y):
                    continue
                a, b = (x + y) % 14, (x - y) % 14
                if a == 0 or b == 0:
                    tint(c, x, y, (50, 60, 90), .5)
                elif a == 1 and b > 1:
                    tint(c, x, y, (255, 255, 255), .2)
    for cx in (80, 192, 304):
        arch_window(c, cx - 27, 12, cx + 27, 114, ['#3a3448', '#4a4458', '#575066'], '#7a7286', mull=False)
        for y in range(12, 115):                                 # stone surround: voussoir joints
            for x in range(cx - 27, cx + 28):
                if c.get(x, y) and abs(math.atan2(y - 39, x - cx) * 6 / math.pi % 1) < .05 and y < 40:
                    c.set(x, y, (40, 36, 50))
        arch_window(c, cx - 20, 20, cx + 20, 106, ['#f4f8ff', '#c4daf2', '#a8c8ec', '#7aa0d0'], '#4a4458', inside=lattice)
        c.rect(cx - 31, 112, cx + 31, 117, (150, 144, 160)); c.rect(cx - 31, 112, cx + 31, 112, (204, 198, 212))
        c.rect(cx - 31, 113, cx + 31, 113, (176, 170, 186)); c.rect(cx - 29, 118, cx + 29, 119, (52, 46, 60))
        c.rect(cx - 2, 2, cx + 2, 8, (150, 144, 160)); c.rect(cx - 2, 2, cx + 2, 2, (196, 190, 204))   # keystone
    # banners between the windows (sway)
    gold = ramp('#d8b040')
    for i, bx in enumerate((126, 238)):
        s = SW[(t + i) % 4] * 2
        col = ramp('#962a36' if i == 0 else '#2a4a8e')
        c.rect(bx - 6, 4, bx + 26, 6, (64, 46, 32)); c.rect(bx - 6, 4, bx + 26, 4, (110, 80, 54)); c.rect(bx - 6, 7, bx + 26, 7, (36, 26, 20))
        for ex in (bx - 9, bx + 27):
            ell(c, ex + 1, 5.5, 2.5, 2.5, gold[2]); c.set(ex, 4, gold[4])
        for y in range(8, 84):
            off = s * ((y - 8) / 76) ** 1.3
            for k in range(20):
                ph = (k + off * .4) / 20 * 3
                l = .5 + .5 * math.sin(ph * math.tau + .9)
                tone = col[1] if l < .25 else col[2] if l < .7 else col[3] if l < .95 else col[4]
                if k == 0:
                    tone = col[3]
                if k == 19:
                    tone = col[0]
                c.set(bx + k + off, y, tone)
            if y in (11, 12, 76, 77):
                c.rect(bx + off, y, bx + 19 + off, y, gold[3] if y in (11, 76) else gold[1])
        for k in range(10):                                      # swallowtail
            c.rect(bx + s + k * .45, 84 + k, bx + 8 + s - k * .4, 84 + k, col[2]); c.set(bx + s + k * .45, 84 + k, col[3])
            c.rect(bx + 11 + s + k * .4, 84 + k, bx + 19 + s - k * .45, 84 + k, col[1])
        e = s * .5                                               # gold crest: crown over a chevron
        c.rect(bx + 4 + e, 32, bx + 15 + e, 36, gold[2]); c.rect(bx + 4 + e, 32, bx + 15 + e, 32, gold[3])
        c.rect(bx + 4 + e, 37, bx + 15 + e, 37, gold[1])
        for px, h in ((4, 6), (9, 8), (14, 6)):
            c.rect(bx + px + e, 32 - h, bx + px + 1 + e, 31, gold[3]); c.set(bx + px + e, 31 - h, gold[4])
        c.set(bx + 7 + e, 34, (200, 40, 50)); c.set(bx + 12 + e, 34, (60, 120, 200))
        for k in range(3):
            c.line(bx + 3 + e, 54 + k, bx + 9.5 + e, 46 + k, gold[3 - k]); c.line(bx + 9.5 + e, 46 + k, bx + 16 + e, 54 + k, gold[2 - k])
    for tx in (28, 356):
        torch(c, tx, 78, t, tx)
    # floor: flagstones + carpet runner
    persp_floor(c, 152, 191, '#6a6470', '#5e5866', '#3a3444', mode='tiles', k=3, rows=4, fk=.3)
    c.rect(0, 147, 383, 151, (40, 34, 48)); c.rect(0, 147, 383, 147, (90, 84, 100))
    red = ramp('#8c1e2a'); gold = ramp('#d2aa46')
    for y in range(152, 192):
        w = 20 + (y - 152) * .95
        for x in range(int(192 - w), int(192 + w) + 1):
            dx = abs(x - 192)
            col = red[2]
            if w - 9 < dx <= w - 7:
                col = red[1]
            elif dx > w - 7:
                col = red[2]
            ph = (y - 152) / 40 * 6
            if dx < w * .35 and abs((dx / max(1, w * .35)) - abs(ph % 2 - 1)) < .12:
                col = red[3]                                      # woven chevrons
            c.set(x, y, col)
        c.set(192 - w, y, gold[1]); c.set(192 + w, y, gold[1])
        c.set(192 - w + 1, y, gold[3]); c.set(192 + w - 1, y, gold[2])
        c.set(192 - w + 6, y, gold[2]); c.set(192 + w - 6, y, gold[2])
    sh = (.14, .18, .16, .2)[t]
    for cx in (80, 192, 304):
        beam(c, (cx - 18, cx + 18), (cx + 18, cx + 64), 116, 191, '#fff0c8', sh)
    motes(c, t, 30, 5, 80, 360, 110, 184)
    soft_vignette(c, .45)
    return c


def tavern(t):
    c = new()
    for y in range(0, 152):          # plank wall: grain streaks, knots, seams
        for x in range(BW):
            p = x // 24; ix = x % 24
            base = ((92, 60, 38), (84, 54, 34), (98, 64, 40))[p % 3]
            col = base
            if n2(x, (y + int(n2(p, 0) * 80)) // 14, p) < .13:
                col = mix(base, (52, 34, 24), .4)
            elif n2(x, y // 18, p + 9) < .06:
                col = mix(base, (130, 92, 58), .45)
            if ix == 0:
                col = (42, 28, 20)
            elif ix in (1, 2):
                col = mix(base, (130, 92, 58), .3 if ix == 1 else .15)
            elif ix == 23:
                col = mix(base, (48, 32, 22), .35)
            c.set(x, y, col)
    r = random.Random(2)
    for _ in range(20):
        kx, ky = r.randint(4, 379), r.randint(44, 144)
        ell(c, kx, ky, 3, 2, (66, 42, 28)); ell(c, kx, ky, 1.5, 1, (44, 28, 20)); c.set(kx - 2, ky - 2, (126, 88, 58))
    for x in range(10, 380, 24):                                      # nail heads on the planks
        for y in (52, 128):
            c.set(x + (y % 3), y, (40, 30, 26)); c.set(x + (y % 3) - 1, y - 1, (130, 100, 80))
    c.rect(0, 0, 383, 8, (46, 30, 22)); c.rect(0, 8, 383, 9, (30, 20, 14))
    timber(c, 0, 36, 383, 43, '#6a4430', 5, vertical=False)
    c.rect(0, 44, 383, 45, (40, 26, 18))
    for x in range(20, 380, 72):                                      # beam pegs
        ell(c, x, 39.5, 1.6, 1.6, (40, 26, 18)); c.set(x - 1, 38, (140, 100, 66))
    # window (evening) with a sliver of moon
    rect_window(c, 112, 52, 160, 96, ['#2a3a6a', '#5a5a8a', '#a87890', '#f0a870'], '#5a3a28')
    ell(c, 124, 62, 3.5, 3.5, (244, 238, 212)); ell(c, 126, 61, 3, 3, mix(C('#2a3a6a'), C('#5a5a8a'), .3))
    for sx_, sy_ in ((140, 58), (150, 64), (132, 70)):
        c.set(sx_, sy_, (230, 226, 250))
    c.rect(106, 101, 166, 104, (110, 74, 48)); c.rect(106, 101, 166, 101, (156, 110, 72)); c.rect(108, 105, 164, 106, (44, 28, 20))
    c.rect(118, 94, 124, 100, (150, 80, 60)); c.rect(118, 94, 124, 94, (190, 120, 90))  # flower pot on the sill
    for dx, dy, fc in ((-2, -4, (220, 80, 90)), (1, -6, (240, 200, 90)), (4, -3, (220, 80, 90))):
        c.rect(121 + dx, 93 + dy, 122 + dx, 94 + dy, fc); c.set(121 + dx, 95 + dy + 1, (70, 120, 60))
    # fireplace left
    fieldstone(c, 4, 48, 92, 151, '#7a7078', 21, 18, 13)
    c.rect(0, 40, 96, 49, (70, 50, 36)); c.rect(0, 40, 96, 41, (126, 90, 58)); c.rect(0, 49, 96, 49, (36, 24, 18))
    for x in range(4, 96, 12):
        c.rect(x, 46, x + 5, 47, (56, 38, 26))
    ell(c, 48, 108, 28, 20, (24, 16, 14), cond=lambda x, y: y >= 88)
    c.rect(20, 108, 76, 151, (24, 16, 14))
    for y in range(96, 148, 8):                                       # soot-dark fire bricks inside
        for x in range(24 + (y // 8 % 2) * 8, 74, 16):
            c.rect(x, y, x + 13, y + 5, (38, 24, 18)); c.rect(x, y, x + 13, y, (50, 32, 24))
    for y in range(88, 152):                                          # arch voussoir ring
        for x in range(16, 81):
            d = math.hypot((x - 48) / 32, (y - 108) / 24)
            if y < 109 and .86 < d <= 1 and not (abs(math.atan2(y - 108, x - 48) * 8 / math.pi % 1) < .08):
                c.set(x, y, (120, 112, 116) if d < .93 else (84, 76, 82))
    c.rect(16, 108, 19, 151, (96, 88, 92)); c.rect(77, 108, 80, 151, (70, 62, 68)); c.rect(16, 108, 16, 151, (140, 132, 136))
    glow(c, 48, 132, 84 + t % 2 * 4, '#ff8a30', .6)
    timber(c, 24, 140, 72, 146, '#5a2e1e', 7, vertical=False); timber(c, 28, 134, 68, 139, '#7a3e24', 8, vertical=False)
    for lx in (24, 72):
        ell(c, lx, 143, 2, 3, (176, 124, 80)); ell(c, lx, 143, 1, 1.5, (120, 74, 44))
    for i, fx_ in enumerate((32, 43, 54, 64)):
        flame(c, fx_, 134, t, i * 3, big=i in (1, 2))
    for x in range(28, 70, 3):
        c.rect(x, 139 + x % 2, x + 1, 139 + x % 2, (255, 150, 60) if (x + t) % 2 else (220, 80, 30))
    smoke(c, 48, 92, t, 4, (110, 96, 90), .35, 3, 10)
    candle(c, 12, 30, t, 0); candle(c, 84, 30, t, 2)
    pl = ramp('#a09888')
    ell(c, 48, 32, 10, 7, pl[1]); ell(c, 48, 32, 9, 6, pl[3]); ell(c, 48, 32, 6, 4, pl[2]); c.rect(40, 26, 44, 27, pl[4])   # plate
    c.rect(38, 39, 58, 39, pl[0])
    tk = ramp('#9a6838')                                              # tankard
    for yy in range(28, 40):
        _shade_rows(c, 64, 71, yy, tk)
    c.rect(64, 28, 71, 29, (220, 210, 190)); c.rect(72, 30, 74, 31, tk[2]); c.rect(74, 32, 74, 35, tk[2]); c.rect(72, 36, 74, 36, tk[2])
    c.rect(64, 31, 71, 31, tk[1]); c.rect(64, 37, 71, 37, tk[1])
    # bar right: bottle shelves
    for sy in (56, 84):
        c.rect(248, sy + 16, 383, sy + 19, (120, 80, 50)); c.rect(248, sy + 16, 383, sy + 16, (166, 116, 72))
        c.rect(248, sy + 20, 383, sy + 20, (50, 32, 22))
        for bxx in (252, 316, 380):
            c.rect(bxx, sy + 21, bxx + 2, sy + 25, (80, 52, 34)); c.set(bxx, sy + 21, (130, 90, 60))
        rr = random.Random(sy)
        x = 256
        while x < 376:
            col = rr.choice(((60, 120, 70), (140, 50, 40), (180, 140, 60), (70, 80, 140), (210, 210, 200), (110, 70, 120)))
            bp = ramp(col); h = rr.randint(11, 16); kind = rr.random()
            yb = sy + 15
            if kind < .7:                                               # bottle: shoulders, neck, cork, label, glint
                for yy in range(yb - h + 6, yb + 1):
                    _shade_rows(c, x, x + 5, yy, bp)
                c.rect(x + 1, yb - h + 5, x + 4, yb - h + 5, bp[2])
                c.rect(x + 2, yb - h + 1, x + 3, yb - h + 4, bp[2]); c.set(x + 2, yb - h + 2, bp[4])
                c.rect(x + 2, yb - h - 1, x + 3, yb - h, (160, 118, 74))
                if h > 12:
                    c.rect(x + 1, yb - 6, x + 4, yb - 3, (226, 214, 180)); c.rect(x + 1, yb - 5, x + 4, yb - 5, mix(col, (40, 30, 30), .3))
                x += rr.choice((8, 8, 9, 10))
            else:                                                       # stoneware jug
                jr = ramp('#b0a082')
                for yy in range(yb - 9, yb + 1):
                    hw = 3.5 + math.sin((yy - yb + 9) / 9 * math.pi) * 1.5
                    _shade_rows(c, x + 4 - hw, x + 4 + hw, yy, jr)
                c.rect(x + 2, yb - 11, x + 6, yb - 10, jr[2]); c.rect(x + 2, yb - 5, x + 7, yb - 5, (120, 80, 50))
                c.rect(x + 8, yb - 8, x + 9, yb - 4, jr[1])
                x += 12
    c.rect(240, 116, 383, 122, (130, 86, 50)); c.rect(240, 116, 383, 117, (184, 132, 80)); c.rect(240, 122, 383, 123, (54, 34, 22))
    c.rect(244, 124, 383, 151, (78, 50, 32))
    for x in range(252, 384, 32):
        c.rect(x, 128, x + 23, 147, (66, 42, 28)); c.rect(x, 128, x + 23, 128, (100, 68, 44)); c.rect(x, 128, x, 147, (96, 64, 42))
        c.rect(x + 23, 129, x + 23, 147, (50, 32, 22)); c.rect(x + 1, 147, x + 23, 147, (54, 36, 24))
        c.rect(x + 4, 132, x + 19, 143, (72, 46, 30))
    c.rect(244, 124, 383, 124, (40, 26, 18)); c.rect(244, 124, 245, 151, (110, 74, 48))
    for mx in (262, 296, 344):                                          # tankards of ale
        mr = ramp('#c8a868')
        for yy in range(104, 116):
            _shade_rows(c, mx, mx + 9, yy, mr)
        c.rect(mx, 106, mx + 9, 106, mr[1]); c.rect(mx, 113, mx + 9, 113, mr[1])
        c.rect(mx + 10, 106, mx + 12, 107, mr[2]); c.rect(mx + 12, 108, mx + 12, 111, mr[2]); c.rect(mx + 10, 112, mx + 12, 112, mr[2])
        ell(c, mx + 4.5, 103, 6, 2.5, (250, 246, 232)); c.rect(mx + 1, 100, mx + 5, 101, (255, 252, 244)); c.rect(mx + 6, 101, mx + 9, 102, (226, 220, 204))
        c.rect(mx + 9, 104, mx + 10, 106, (250, 246, 232))
    # hanging lantern (sways) + warm pool
    sx = 192 + SW[t] * 3
    c.line(192, 0, sx, 22, (40, 30, 24)); c.line(193, 0, sx + 1, 22, (70, 50, 36))
    glow(c, sx, 40, 70 + t % 2 * 4, '#ffc070', .34)
    lr = ramp('#5a3c26')
    c.poly([(sx - 10, 28), (sx, 21), (sx + 10, 28)], lr[2]); c.line(sx - 10, 28, sx, 21, lr[3])
    c.rect(sx - 2, 18, sx + 2, 21, lr[2])
    c.rect(sx - 8, 28, sx + 8, 47, lr[1]); c.rect(sx - 7, 30, sx + 7, 45, (255, 210, 120))
    c.rect(sx - 5, 32, sx + 5, 43, (255, 236, 176))
    c.rect(sx - 1, 30, sx, 45, lr[1]); c.rect(sx - 7, 37, sx + 7, 37, lr[1])
    c.rect(sx - 5, 32, sx - 3, 35, (255, 252, 236)); candle(c, sx + 3, 41, t, 1, 0)
    c.rect(sx - 10, 47, sx + 10, 49, lr[2]); c.rect(sx - 10, 47, sx + 10, 47, lr[3]); c.rect(sx - 10, 28, sx + 10, 29, lr[2])
    persp_floor(c, 152, 191, '#6a4430', '#5e3c2a', '#3a2418', k=5, fk=.35)
    c.rect(0, 148, 383, 151, (42, 28, 20)); c.rect(0, 148, 383, 148, (90, 60, 40))
    for i, hx in enumerate(range(8, 92, 20)):                           # hearth stones in front of the fire
        c.rect(hx, 152, hx + 17, 157, (96, 88, 92)); c.rect(hx, 152, hx + 17, 153, (146, 138, 142)); c.rect(hx + 17, 153, hx + 17, 157, (60, 54, 60))
        c.rect(hx, 157, hx + 17, 157, (50, 44, 50))
    glow(c, 48, 156, 40, '#ff8a30', .3)
    barrel(c, 102, 120, 128, 151)
    soft_vignette(c, .6)
    return c


def forest(t):
    c = new()
    grad(c, 0, 104, ['#e8f4e8', '#c6e2d0', '#a4cfb8', '#8cbfa6'])
    hs1 = ridge(c, 80, 24, 31, '#7aa892', .03, octaves=3, rim='#94c0aa', fade='#6a9a84')
    r = random.Random(4)
    hs2 = ridge(c, 96, 24, 33, '#5a8c6e', .025, octaves=3, rim='#78a888', fade='#3e6a52')

    def trunks(n, wr, base, ybot, xs):
        tr = ramp(base)
        for i in range(n):
            x = xs[i] + r.randint(-6, 6); w = r.randint(*wr)
            def hw(y, x=x, w=w):                                    # gentle taper + root flare at the foot
                f = (y - 16) / (ybot - 16)
                return (w * (.85 + .15 * f) + max(0, (y - ybot + 14) / 14) ** 2 * w * 1.3) / 2
            for y in range(16, ybot + 1):
                _shade_rows(c, x - hw(y), x + hw(y), y, tr, edge=w > 4)
            if w >= 5:
                bark(c, lambda y, x=x, hw=hw: x - hw(y), lambda y, x=x, hw=hw: x + hw(y), 16, ybot - 2, tr, x, sp=3.2)
            for k in range(2):                                      # branch stubs, lit on top
                yy = 36 + r.randint(0, 70); sd = -1 if (i + k) % 2 else 1
                bx = x + sd * hw(yy)
                for j in range(int(3 + w * .5)):
                    c.rect(bx + sd * j, yy - j // 2, bx + sd * j, yy - j // 2 + 1, tr[1])
                    c.set(bx + sd * j, yy - j // 2 - 1, tr[3])
    trunks(9, (5, 7), '#80a892', 132, (90, 118, 150, 176, 214, 236, 262, 290, 306))   # far, pale + low contrast
    ridge(c, 120, 16, 35, '#3e6e4a', .035, bottom=144, octaves=3, rim='#5a8c5c')
    trunks(5, (9, 13), '#3a5040', 150, (80, 132, 250, 278, 300))                   # mid: tapered, lit left
    for x in (74, 136, 246, 296):                                        # undergrowth at their feet
        foliage(c, x, 148, 16, 6, '#3e7a44', x, n=8)
    # ground + winding dirt path
    grad(c, 144, 191, ['#4c7a3c', '#3e6a32', '#2e5228'])
    for y in range(144, 192):
        for x in range(BW):
            q = n2(x, y, 11)
            if q < .05:
                c.set(x, y, (92, 134, 62)); c.set(x, y - 1, (72, 112, 52))           # grass blade
            elif q < .08:
                c.set(x, y, (36, 64, 32))
    for y in range(144, 192):
        w = 12 + (y - 144) * 2.4 + math.sin(y * .15) * 3
        cxp = 192 + math.sin((y - 144) * .06) * 10
        for x in range(int(cxp - w), int(cxp + w) + 1):
            v = vn2(x, y, 12, 2)
            col = (156, 126, 84) if v > .62 else (138, 110, 72) if v > .35 else (124, 98, 62)
            if n2(x // 2, y // 2, 13) < .02:
                col = (190, 166, 124); c.set(x + 1, y + 1, (96, 74, 48))           # pebble
            c.set(x, y, col)
        for side in (-1, 1):
            c.set(cxp + side * (w + 1), y, (88, 112, 60)); c.set(cxp + side * (w + 2), y - (y % 3 == 0), (70, 100, 50))
    # near trunks at the edges, bark fissures + root flares
    for x0, x1, col, sd in ((0, 30, '#4a3426', 1), (44, 58, '#5a4030', 2), (326, 340, '#5a4030', 3), (352, 383, '#4a3426', 4)):
        rp = ramp(col)
        for y in range(0, 166):
            _shade_rows(c, x0, x1, y, rp, edge=True)
        bark(c, lambda y, a=x0: a, lambda y, b=x1: b, 0, 165, rp, sd, sp=5 if x1 - x0 > 20 else 4)
        c.poly([(x0 - 8, 168), (x0 + 2, 150), (x1 - 2, 150), (x1 + 8, 168)], rp[1])
        c.rect(x0 - 4, 164, x1 + 4, 168, rp[1]); c.line(x0 - 6, 166, x0 + 4, 154, rp[2]); c.line(x1 + 6, 166, x1 - 4, 154, rp[0])
        c.rect(x0 - 4, 169, x1 + 4, 170, (30, 46, 26))
    for cx, cy, rx, sd in ((24, 0, 64, 1), (112, -8, 56, 2), (200, -12, 48, 3), (280, -8, 60, 4), (368, 0, 64, 5)):
        foliage(c, cx, cy, rx, 26, '#3c7a46', sd)
    for bx, by, sd in ((16, 168, 6), (72, 152, 7), (312, 152, 8), (368, 172, 9)):
        foliage(c, bx, by, 24, 12, '#3e8a44', sd)
    sh = (.16, .2, .18, .22)[t]
    beam(c, (96, 120), (136, 184), 16, 191, '#fff6c8', sh)
    beam(c, (224, 240), (256, 296), 16, 191, '#fff6c8', sh * .8)
    r = random.Random(7)
    for i in range(24):                                                 # falling leaves + motes
        x = (r.randint(0, 383) + t * 8 + SW[(t + i) % 4] * 4) % BW; y = (r.randint(0, 184) + t * 12) % 188
        col = (214, 180, 72) if i % 3 else (180, 94, 40)
        c.rect(x, y, x + 1, y, col); c.set(x + (2 if (t + i) % 2 else -1), y + 1, mix(col, (60, 40, 20), .35))
    motes(c, t, 18, 9, 96, 296, 40, 160, (255, 255, 210), .5)
    soft_vignette(c, .35, 144)
    return c


def mountain_pass(t):
    c = new()
    grad(c, 0, 120, ['#5a86c8', '#7aa2d6', '#a8c6e6', '#d2e2ee', '#ecf0f0'])
    for cx, cy, rx in ((80, 28, 40), (264, 16, 34), (352, 40, 24)):
        cloud(c, cx + PP[t] * 2, cy, rx, '#ffffff', '#c8d4e4')
    peaks(c, 96, 72, 2, '#7a86a8', snow='#f4f6fa', snow_k=.4, freq=.01125)
    for y in range(100, 126):                                          # valley haze
        k = round((1 - abs(y - 113) / 13) * .22 * 10) / 10
        for x in range(BW):
            tint(c, x, y, (210, 222, 238), k)
    peaks(c, 124, 40, 5, '#5e6880', snow='#dfe6f0', snow_k=.3, freq=.0175)
    ex, ey = 224 + PP[t] * 12, 48 - SW[t] * 4                         # eagle
    up = t % 2; ek = (44, 36, 30); eh = (120, 96, 72)
    ell(c, ex, ey, 4, 1.6, ek); c.rect(ex + 4, ey - 1, ex + 6, ey, (236, 228, 210)); c.set(ex + 7, ey, (230, 190, 60))
    c.rect(ex - 7, ey, ex - 4, ey + 1, ek)
    for k in range(1, 13):
        dy = (-k // 2) if up else (k // 5)
        c.set(ex - 2 - k * .4, ey - 1 + dy, ek); c.set(ex + 2 + k * .4, ey - 1 + dy, ek)
        if k < 9:
            c.set(ex - 2 - k * .4, ey + dy, eh); c.set(ex + 2 + k * .4, ey + dy, eh)
    # cliffs framing the pass
    cl_l = lambda x, y: x < 88 - (y < 80) * (80 - y) * .9 + math.sin(y * .175) * 6
    cl_r = lambda x, y: x > 296 + (y < 88) * (88 - y) * .9 + math.sin(y * .125) * 6
    for (x0, x1, base, sd, cnd) in ((0, 92, '#5e565c', 41, cl_l), (284, 383, '#585058', 43, cl_r)):
        rock_tex(c, x0, 0, x1, 191, base, sd, 15, cond=cnd, strata=.6, top=3)
        rp = ramp(base); r = random.Random(sd)
        for _ in range(11):                                            # vertical joints: dark slot, lit right wall
            jx = r.randint(x0 + 6, x1 - 6); ja = r.randint(0, 120); jb = ja + r.randint(30, 70); ph = r.random() * 6
            for y in range(ja, min(191, jb)):
                xx = round(jx + math.sin(y * .09 + ph) * 3)
                if cnd(xx, y) and cnd(xx + 1, y) and cnd(xx - 1, y):
                    c.set(xx, y, rp[0]); c.set(xx + 1, y, rp[3])
        for _ in range(5):                                             # bedding ledges: lit top, dark undercut
            ly = r.randint(16, 170); lx0 = r.randint(x0, x1 - 30); lw = r.randint(18, 40)
            for x in range(lx0, lx0 + lw):
                yy = ly + round(math.sin(x * .07 + ly) * 1.5 + (x - lx0) * .06)
                if cnd(x, yy) and cnd(x, yy + 2):
                    c.set(x, yy, rp[3] if x < lx0 + lw * .6 else rp[2]); c.set(x, yy + 1, rp[0]); c.set(x, yy + 2, rp[1])
    for (x0, y0, w) in ((8, 40, 18), (36, 80, 14), (320, 56, 16), (352, 104, 18)):      # snow ledges
        for k in range(4):
            c.rect(x0 + k, y0 + k, x0 + w - k, y0 + k, ((248, 250, 255), (226, 232, 244), (200, 210, 226), (170, 180, 200))[k])
    grad(c, 144, 191, ['#8a7c6e', '#76695c', '#5e5248'])
    for y in range(144, 192):                                          # gravel / bare-rock patches
        for x in range(BW):
            v = vn2(x, y * 2.2, 22, 8)
            if v > .7:
                c.set(x, y, mix(c.get(x, y), (190, 176, 156), .25 if v < .78 else .4))
            elif v < .28:
                c.set(x, y, mix(c.get(x, y), (60, 50, 44), .3))
    for y in range(144, 192):                                          # pebbles: lit top, dark base
        for x in range(BW):
            if n2(x // 4, y // 3, 5) < .03 and x % 4 and y % 3 == 0:
                c.rect(x, y, x + 1, y, (176, 162, 146)); c.rect(x, y + 1, x + 1, y + 1, (110, 98, 86)); c.rect(x, y + 2, x + 1, y + 2, (66, 58, 50))
            elif n2(x, y, 6) < .012:
                c.set(x, y, (66, 58, 50))
    for y in range(144, 192):
        w = 16 + (y - 144) * 2
        for x in range(int(192 - w), int(192 + w) + 1):
            tint(c, x, y, (210, 190, 160), .25 if abs(x - 192) < w - 6 else .12)
    for (bx, by, rx, ry) in ((60, 168, 28, 14), (330, 164, 24, 11)):     # boulders
        ell(c, bx + 4, by + ry * .8, rx + 4, ry * .35, (70, 60, 54))
        sphere(c, bx, by, rx, ry, '#7a706a', outline=(50, 44, 42))
        c.line(bx + rx * .2, by - ry * .6, bx + rx * .35, by + ry * .5, (70, 62, 60))
        c.line(bx + rx * .2 - 1, by - ry * .6, bx + rx * .35 - 1, by + ry * .5, (150, 140, 134))
        for k in range(3):                                             # snow dusting
            c.rect(bx - rx * .5 + k * 2, by - ry + 2 + k, bx + rx * .3 - k * 2, by - ry + 2 + k, ((248, 250, 255), (226, 232, 244), (200, 210, 226))[k])
    r = random.Random(12)
    for i in range(7):                                                  # a few wind streaks, open sky only
        x = 110 + (r.randint(0, 150) + t * 16) % 170; y = r.randint(10, 64) + SW[(t + i) % 4] * 2
        L = r.randint(10, 18)
        for k in range(L):
            tint(c, x - k, y + (k > L // 2), (236, 242, 250), .55 if k < 3 else .3 if k < L * .6 else .15)
    soft_vignette(c, .3, 144)
    return c


def _house(c, t, x0, x1, ybase, wall, roof, h, seed, lit=()):
    rr = ramp(roof); wr = ramp(wall); tim = ramp('#5c3e28')
    c.rect(x0, ybase - h, x1, ybase, wr[3])
    for y in range(ybase - h, ybase + 1):                             # plaster texture + a soft lower shade
        for x in range(x0, x1 + 1):
            q = n2(x // 2, y // 2, seed)
            if q < .05:
                c.set(x, y, wr[2])
            elif q > .97:
                c.set(x, y, wr[4])
    big = h >= 40
    c.rect(x0, ybase - h, x0 + 3, ybase, tim[2]); c.rect(x0, ybase - h, x0, ybase, tim[3]); c.rect(x1 - 3, ybase - h, x1, ybase, tim[1])
    for xx in range(x0 + 24, x1 - 4, 24):                           # timber frame
        c.rect(xx, ybase - h, xx + 3, ybase, tim[2]); c.rect(xx, ybase - h, xx, ybase, tim[3]); c.rect(xx + 3, ybase - h, xx + 3, ybase, tim[1])
    c.rect(x0, ybase - h, x1, ybase - h + 3, tim[2]); c.rect(x0, ybase - h + 3, x1, ybase - h + 3, tim[1])
    c.rect(x0, ybase - h // 2, x1, ybase - h // 2 + 2, tim[2]); c.rect(x0, ybase - h // 2, x1, ybase - h // 2, tim[3])
    if big:
        for xx in range(x0 + 24, x1 - 4, 24):                       # diagonal braces
            for k in range(3):
                c.line(xx - 20, ybase - h // 2 - k, xx - 1, ybase - h + 4 - k, tim[1 + (k == 1)])
    c.rect(x0 - 2, ybase, x1 + 2, ybase + 3, (112, 102, 92)); c.rect(x0 - 2, ybase, x1 + 2, ybase, (150, 140, 128))
    for xx in range(x0, x1, 8):
        c.rect(xx, ybase + 1, xx, ybase + 3, (80, 72, 66))
    mid = (x0 + x1) / 2; rh = (x1 - x0) * .45
    pts = [(x0 - 8, ybase - h + 4), (mid, ybase - h - rh), (x1 + 8, ybase - h + 4)]
    c.poly(pts, rr[2])
    for k in range(3, int(rh) + 4, 5):                                # shingle courses with staggered tabs
        yy = ybase - h + 4 - k
        span = (x1 - x0 + 16) / 2 / (rh + 4)
        xl, xr = x0 - 8 + k * span, x1 + 8 - k * span
        c.line(xl + 1, yy, xr - 1, yy, rr[1]); c.line(xl + 1, yy - 1, xr - 1, yy - 1, rr[3])
        for xx in range(int(xl) + (k % 2) * 4 + 2, int(xr) - 1, 8):
            c.rect(xx, yy + 1, xx, yy + 3, rr[1])
    for k in range(3):
        c.line(x0 - 8 + k, ybase - h + 4, mid, ybase - h - rh + k, rr[4] if k == 0 else rr[3])
    c.line(mid, ybase - h - rh, x1 + 8, ybase - h + 4, rr[0]); c.line(mid, ybase - h - rh + 1, x1 + 7, ybase - h + 4, rr[1])
    c.rect(x0 - 8, ybase - h + 4, x1 + 8, ybase - h + 6, rr[0]); c.rect(x0 - 8, ybase - h + 4, x1 + 8, ybase - h + 4, rr[1])
    c.rect(x0, ybase - h + 7, x1, ybase - h + 9, wr[1])                 # eave shadow on the wall
    if big:                                                          # plank door with strap hinges
        dx = int(mid) - 8
        c.rect(dx - 2, ybase - 28, dx + 18, ybase, tim[1])
        c.rect(dx, ybase - 26, dx + 16, ybase, (88, 58, 38))
        for xx in range(dx + 4, dx + 16, 4):
            c.rect(xx, ybase - 25, xx, ybase, (62, 40, 26)); c.rect(xx + 1, ybase - 25, xx + 1, ybase, (106, 72, 48))
        for yy in (ybase - 21, ybase - 7):
            c.rect(dx, yy, dx + 10, yy + 1, (44, 40, 42)); c.set(dx, yy, (110, 104, 100))
        ell(c, dx + 13, ybase - 13, 1.5, 1.5, (220, 190, 90)); c.set(dx + 12, ybase - 14, (255, 236, 150))
        c.rect(dx - 4, ybase - 30, dx + 20, ybase - 29, tim[2]); c.rect(dx - 4, ybase - 30, dx + 20, ybase - 30, tim[3])
    ww = 12 if big else 6
    for i, wx in enumerate((x0 + 10, x1 - 10 - ww)):
        on = i in lit and not (i == 1 and t == 2)
        wy = ybase - h + (14 if big else 8)
        glass = (255, 200, 110) if on else (60, 72, 100)
        c.rect(wx - 1, wy - 1, wx + ww + 1, wy + ww + 1, tim[0])
        c.rect(wx, wy, wx + ww, wy + ww, glass)
        if big:
            c.rect(wx + 1, wy + 1, wx + 4, wy + 3, (255, 240, 190) if on else (120, 136, 164))
            c.rect(wx, wy + ww // 2 + 1, wx + ww, wy + ww, mix(glass, (0, 0, 0), .15))
            c.rect(wx + ww // 2, wy, wx + ww // 2 + 1, wy + ww, tim[1]); c.rect(wx, wy + ww // 2, wx + ww, wy + ww // 2 + 1, tim[1])
            for sx in (wx - 7, wx + ww + 2):                          # shutters with slats
                c.rect(sx, wy - 1, sx + 4, wy + ww + 1, rr[2]); c.rect(sx, wy - 1, sx, wy + ww + 1, rr[3]); c.rect(sx + 4, wy - 1, sx + 4, wy + ww + 1, rr[0])
                for yy in range(wy + 1, wy + ww, 3):
                    c.rect(sx + 1, yy, sx + 3, yy, rr[1])
            c.rect(wx - 2, wy + ww + 2, wx + ww + 2, wy + ww + 3, tim[3]); c.rect(wx - 2, wy + ww + 3, wx + ww + 2, wy + ww + 3, tim[1])
            fb = (200, 70, 80) if i == 0 else (230, 180, 60)
            c.rect(wx - 1, wy + ww + 4, wx + ww + 1, wy + ww + 7, (120, 80, 50)); c.rect(wx - 1, wy + ww + 4, wx + ww + 1, wy + ww + 4, (150, 104, 66))
            for k in range(wx, wx + ww + 1, 3):                          # flowers + leaves over the box
                c.rect(k, wy + ww + 2, k + 1, wy + ww + 3, fb); c.set(k + 2, wy + ww + 3, (70, 120, 60))
        if on:
            glow(c, wx + ww / 2, wy + ww / 2, 18, '#ffc070', .3)
    return mid, ybase - h - rh


def village(t):
    c = new()
    grad(c, 0, 120, ['#6e9ed2', '#a8c4e0', '#d8d6cc', '#e8d8c0', '#f4c89a'])
    for cx, cy, rx in ((96, 26, 36), (296, 32, 32)):
        cloud(c, cx + PP[t] * 2, cy, rx, '#fff8f0', '#e0c8c0')
    ridge(c, 108, 24, 7, '#7aa078', .015, octaves=3, rim='#98ba90')
    ridge(c, 124, 16, 8, '#5e8a5c', .025, octaves=3, rim='#7aa470')
    r = random.Random(3)
    for i in range(16):                                                 # hedgerow trees on the hills
        tx, ty = r.randint(0, 383), r.randint(112, 128)
        foliage(c, tx, ty, 8, 6, '#4c7a48', i, n=4)
    birds(c, t, ((160, 32), (180, 40)))
    for x0, x1 in ((136, 176), (208, 240)):                             # far cottages
        _house(c, t, x0, x1, 132, '#c8bca8', '#8a5a4a', 24, x0)
    m1, top1 = _house(c, t, 12, 96, 148, '#e8dcc4', '#9a4a3a', 48, 1, lit=(0, 1))
    m2, top2 = _house(c, t, 272, 368, 148, '#e4d6c0', '#5a6a8a', 52, 2, lit=(1,))
    for cx, cy in ((76, int(top1) + 24), (344, int(top2) + 28)):        # chimneys + smoke
        bricks(c, cx, cy - 16, cx + 9, cy + 8, '#8a6458', '#4a3430', bw=6, bh=4, seed=cx)
        c.rect(cx - 2, cy - 20, cx + 11, cy - 17, (80, 60, 52)); c.rect(cx - 2, cy - 20, cx + 11, cy - 20, (126, 100, 90))
        c.rect(cx + 2, cy - 22, cx + 7, cy - 21, (50, 40, 36))
        smoke(c, cx + 4, cy - 24, t, 5, (196, 192, 200), .6, 4, 11)
    fw = ramp('#8c6846')                                                # fence
    for x in range(104, 264, 16):
        c.rect(x, 128, x + 3, 144, fw[2]); c.rect(x, 128, x, 144, fw[4]); c.rect(x + 3, 128, x + 3, 144, fw[1])
        c.poly([(x, 128), (x + 1.5, 125), (x + 3, 128)], fw[3])
    for y in (132, 140):
        c.rect(104, y, 263, y + 1, fw[2]); c.rect(104, y, 263, y, fw[3]); c.rect(104, y + 2, 263, y + 2, fw[0])
    grad(c, 148, 191, ['#7a9c58', '#6a8c4c', '#5e8044'])
    for y in range(150, 192):
        for x in range(BW):
            if n2(x, y, 21) < .07:
                c.set(x, y, (104, 140, 74) if n2(x, y, 22) < .6 else (60, 96, 50))
    for y in range(148, 192):                                           # rutted road
        w = 40 + (y - 148) * 3.4
        for x in range(int(192 - w), int(192 + w) + 1):
            v = vn2(x, y, 10, 3)
            col = (180, 154, 114) if v > .6 else (166, 140, 102) if v > .3 else (154, 128, 92)
            u = (x - 192) / w
            if abs(abs(u) - .45) < .04:
                col = (128, 104, 74)
            elif abs(abs(u) - .45) < .07 and u * (abs(u) - .45) < 0:
                col = (194, 172, 134)
            elif n2(x // 2, y, 23) < .015:
                col = (204, 184, 148)
            c.set(x, y, col)
        c.set(192 - w - 1, y, (120, 140, 80)); c.set(192 + w + 1, y, (120, 140, 80))
    for (fx_, fy, fc) in ((32, 164, (240, 220, 90)), (352, 168, (230, 120, 140)), (56, 180, (240, 240, 250)), (336, 184, (240, 220, 90)),
                          (16, 184, (230, 120, 140)), (368, 160, (240, 240, 250)), (24, 156, (240, 240, 250)), (360, 176, (230, 120, 140))):
        c.rect(fx_, fy + 3, fx_, fy + 6, (60, 110, 50)); c.set(fx_ + 1, fy + 5, (80, 130, 60))
        for dx, dy in ((0, -1), (-1, 0), (1, 0), (0, 1)):
            c.set(fx_ + dx, fy + dy, fc)
        c.set(fx_, fy, (250, 230, 120) if fc != (240, 220, 90) else (200, 120, 40))
    soft_vignette(c, .3, 148)
    return c


def city_street(t):
    c = new()
    grad(c, 0, 104, ['#3c4c80', '#5e5c90', '#7a6c98', '#e09a84', '#f2c090'])
    r = random.Random(5)
    x = 0
    while x < BW:                                       # far skyline
        w = r.randint(20, 36); h = r.randint(40, 80)
        c.rect(x, 120 - h, x + w + 3, 132, (86, 82, 112)); c.rect(x, 120 - h, x + 1, 132, (104, 98, 128))
        window_grid(c, x + 4, 126 - h, x + w - 2, 116, '#f0d090', '#6a6690', x, .25, w=2, h=3, gx=6, gy=8, t=t)
        if r.random() < .4:
            c.rect(x + 6, 110 - h, x + 7, 119 - h, (86, 82, 112)); c.rect(x + 6, 108 - h, x + 7, 109 - h, (255, 120, 100))
        x += w + 4
    fac = [(0, 88, 16, '#8a5a4a'), (92, 184, 40, '#6a6a7a'), (188, 280, 28, '#9a7a5a'), (284, 383, 8, '#5a6a80')]
    awn = ((200, 60, 60), (60, 120, 90), (220, 160, 60), (60, 90, 160))
    for i, (x0, x1, top, col) in enumerate(fac):
        rp = ramp(col)
        if i % 2 == 0:
            bricks(c, x0, top, x1, 132, col, rp[1], bw=20, bh=8, seed=i)
        else:
            c.rect(x0, top, x1, 132, rp[2])
            for y in range(top + 8, 100, 8):
                c.rect(x0, y, x1, y, rp[1]); c.rect(x0, y + 1, x1, y + 1, rp[3])          # siding courses
        c.rect(x0, top, x1, top + 7, rp[3]); c.rect(x0, top, x1, top + 1, rp[4]); c.rect(x0, top + 8, x1, top + 9, rp[0])
        for xx in range(x0 + 3, x1, 7):
            c.rect(xx, top + 5, xx + 3, top + 7, rp[1]); c.set(xx, top + 5, rp[2])            # cornice dentils
        c.rect(x1 - 1, top, x1, 132, rp[0])
        for wy in range(top + 18, 92, 20):                                                  # sash windows with lintel + sill
            for wx in range(x0 + 10, x1 - 14, 18):
                on = n2(wx, wy, 10 + i) < .5 and not (n2(wx, wy, 70 + i) < .12 and t == 2)
                gl = (255, 210, 130) if on else (60, 66, 96)
                c.rect(wx - 2, wy - 3, wx + 11, wy - 2, rp[3]); c.rect(wx - 2, wy - 1, wx + 11, wy - 1, rp[0])
                c.rect(wx, wy, wx + 9, wy + 13, gl)
                if on:
                    c.rect(wx, wy + 7, wx + 9, wy + 13, mix(gl, (120, 70, 40), .3))
                    if n2(wx, wy, 5) < .3:
                        c.rect(wx + 3, wy + 4, wx + 6, wy + 13, mix(gl, (40, 30, 30), .55))      # someone home
                    c.rect(wx + 1, wy + 1, wx + 2, wy + 2, (255, 246, 214))
                else:
                    c.rect(wx, wy, wx + 9, wy + 1, (110, 120, 160)); c.set(wx + 2, wy + 3, (90, 100, 140))
                c.rect(wx, wy + 6, wx + 9, wy + 6, rp[1]); c.rect(wx + 4, wy, wx + 5, wy + 13, rp[1])
                c.rect(wx - 2, wy + 14, wx + 11, wy + 15, rp[3]); c.rect(wx - 2, wy + 16, wx + 11, wy + 16, rp[0])
        # shopfront
        c.rect(x0 + 4, 100, x1 - 4, 132, (40, 36, 46))
        glass = (230, 200, 140) if i != 1 else (170, 210, 220)
        gx0, gx1 = x0 + 36, x1 - 10
        c.rect(gx0, 110, gx1, 128, glass); c.rect(gx0, 110, gx1, 111, mix(glass, (255, 255, 255), .5))
        for k, gx in enumerate(range(gx0 + 4, gx1 - 8, 12)):                                # goods in the window
            gc = ramp(((180, 80, 60), (90, 140, 90), (220, 200, 160), (90, 100, 170))[(k + i) % 4])
            kind = (k + i) % 3
            if kind == 0:
                c.rect(gx, 118, gx + 7, 127, gc[2]); c.rect(gx, 118, gx + 7, 118, gc[3]); c.rect(gx + 7, 119, gx + 7, 127, gc[1])
            elif kind == 1:
                sphere(c, gx + 4, 123, 4, 4, gc[2], rp=gc); c.rect(gx + 1, 127, gx + 7, 127, gc[0])
            else:
                c.rect(gx + 2, 114, gx + 5, 127, gc[2]); c.rect(gx + 2, 114, gx + 2, 127, gc[4]); c.rect(gx + 1, 116, gx + 6, 117, gc[1])
        c.rect(gx0, 128, gx1, 128, mix(glass, (40, 36, 46), .5))
        c.line(gx0 + 6, 126, gx0 + 18, 112, mix(glass, (255, 255, 255), .35))
        for y in range(100, 109):                                                            # striped awning + scallops
            f = (y - 100) / 8
            for xx in range(x0, x1 + 1):
                stripe = awn[i] if (xx // 8) % 2 else (236, 230, 220)
                c.set(xx, y, mix(stripe, (0, 0, 0), .12) if f > .6 else stripe)
        for xx in range(x0, x1 + 1):
            ph = (xx % 8) / 8
            if abs(ph - .5) < .38:
                stripe = awn[i] if (xx // 8) % 2 else (236, 230, 220)
                c.rect(xx, 109, xx, 110 + (abs(ph - .5) < .22), mix(stripe, (0, 0, 0), .2))
        c.rect(x0, 100, x1, 100, mix(awn[i], (255, 255, 255), .3)); c.rect(x0, 99, x1, 99, (30, 26, 36))
        dx0 = x0 + 14                                                                         # shop door
        c.rect(dx0, 112, dx0 + 15, 132, (34, 30, 40)); c.rect(dx0 + 2, 114, dx0 + 13, 132, (74, 64, 72))
        c.rect(dx0 + 4, 116, dx0 + 11, 124, mix(glass, (40, 36, 46), .3)); c.rect(dx0 + 11, 126, dx0 + 12, 127, (220, 190, 90))
    # neon blade sign
    on = t != 1
    neon = (255, 80, 120) if on else (90, 40, 60)
    if on:
        glow(c, 196, 70, 34, '#ff5080', .42)
    c.rect(188, 48, 205, 92, (30, 26, 36)); c.rect(188, 48, 205, 49, (70, 60, 80)); c.rect(204, 48, 205, 92, (18, 14, 24))
    c.rect(189, 50, 189, 91, (54, 48, 62))
    c.rect(182, 58, 187, 59, (60, 56, 70)); c.rect(182, 80, 187, 81, (60, 56, 70))
    glyphs = (('1110', '1001', '1110', '1001', '1110'), ('0110', '1001', '1111', '1001', '1001'),
              ('1110', '1001', '1110', '1010', '1001'))
    for gy0, g in zip((52, 66, 80), glyphs):
        for j, row in enumerate(g):
            for i, ch in enumerate(row):
                if ch == '1':
                    c.rect(192 + i * 2, gy0 + j * 2, 193 + i * 2, gy0 + j * 2 + 1, neon)
                    if on:
                        c.set(192 + i * 2, gy0 + j * 2, (255, 210, 228))
    # road + passing car
    grad(c, 134, 159, ['#3a3a44', '#4a4a54'])
    for y in range(134, 160):
        for x in range(BW):
            if n2(x, y, 31) < .05:
                c.set(x, y, (56, 56, 66) if n2(x, y, 32) < .5 else (36, 36, 42))
    c.rect(0, 133, 383, 134, (90, 88, 96)); c.rect(0, 133, 383, 133, (150, 146, 150))
    for x in range(8, BW, 40):
        c.rect(x, 148, x + 17, 149, (220, 210, 160)); c.rect(x, 150, x + 17, 150, (150, 144, 116))
    cx = (t * 112 - 80) % 480 - 80
    body = ramp('#a82a2a')
    c.rect(cx + 4, 146, cx + 52, 148, (22, 20, 28))
    for y in range(124, 146):
        f = (y - 124) / 21
        c.rect(cx, y, cx + 55, y, body[3] if f < .1 else body[2] if f < .55 else body[1])
    c.rect(cx, 133, cx + 55, 133, body[4]); c.rect(cx, 141, cx + 55, 142, body[0])
    c.poly([(cx + 10, 124), (cx + 17, 112), (cx + 40, 112), (cx + 46, 124)], body[2])
    c.rect(cx + 17, 112, cx + 40, 113, body[3])
    c.poly([(cx + 14, 124), (cx + 19, 115), (cx + 27, 115), (cx + 27, 124)], (150, 190, 210))
    c.poly([(cx + 30, 124), (cx + 30, 115), (cx + 38, 115), (cx + 42, 124)], (118, 158, 186))
    c.line(cx + 18, 122, cx + 22, 116, (226, 240, 248)); c.line(cx + 31, 122, cx + 33, 117, (170, 200, 220))
    c.rect(cx + 28, 126, cx + 31, 126, body[0]); c.rect(cx + 14, 129, cx + 17, 129, (200, 200, 210))
    c.rect(cx + 52, 128, cx + 55, 131, (255, 240, 180)); c.rect(cx, 128, cx + 1, 131, (255, 60, 50))
    if 0 < cx < BW:
        beam(c, (cx + 56, cx + 56), (cx + 90, cx + 110), 128, 150, '#fff0c0', .14)
    for wx in (cx + 12, cx + 43):
        ell(c, wx, 145, 6, 6, (20, 20, 24)); ell(c, wx, 145, 3, 3, (130, 130, 140)); c.set(wx - 1, 144, (190, 190, 200))
    # sidewalk
    c.rect(0, 160, 383, 161, (196, 192, 186)); c.rect(0, 162, 383, 163, (130, 126, 120))
    persp_floor(c, 164, 191, '#9a9690', '#908c86', '#6a6660', mode='tiles', k=3, rows=3, fk=.15)
    hr = ramp('#b83828')                                                   # hydrant
    for y in range(162, 178):
        _shade_rows(c, 52, 63, y, hr)
    ell(c, 57.5, 161, 6, 3, hr[3]); c.rect(56, 156, 59, 158, hr[2])
    c.rect(48, 166, 67, 169, hr[2]); c.rect(48, 166, 67, 166, hr[4]); c.rect(48, 169, 67, 169, hr[0])
    c.rect(50, 178, 65, 179, hr[0])
    for lx in (32, 352):
        lamp_post(c, lx, 64, 176, t, seed=lx)
    soft_vignette(c, .35)
    return c


def alley(t):
    c = new()
    grad(c, 0, 24, ['#141830', '#2a2c44'])
    stars(c, 12, 2, 12, t)
    bricks(c, 0, 16, 383, 151, '#5c3c36', '#22161a', bw=24, bh=12, seed=7)
    for y in range(16, 152):                         # edges darker -> depth; damp streaks
        for x in range(BW):
            d = abs(x - 208) / 192
            k = min(.75, .25 + d * .6)
            if n2(x // 6, 0, 9) < .25 and y > 60 + n2(x // 6, 1, 9) * 60:
                k += .12
            tint(c, x, y, (8, 8, 14), round(k * 12) / 12)
    # torn poster
    pp = ((196, 180, 140), (176, 160, 120), (140, 124, 92))
    c.rect(100, 60, 127, 93, pp[1]); c.rect(100, 60, 127, 60, pp[0]); c.rect(127, 61, 127, 93, pp[2])
    c.rect(104, 66, 123, 75, (150, 60, 50)); c.rect(104, 66, 123, 66, (186, 90, 74))
    sphere(c, 113, 71, 4, 4, '#2a2020')
    for yy in (80, 84, 88):
        c.rect(104, yy, 104 + (yy * 7) % 16 + 4, yy, (90, 80, 70))
    c.poly([(116, 93), (127, 81), (128, 93)], (60, 40, 36)); c.line(116, 93, 127, 81, (220, 206, 170))
    for px, py in ((101, 61), (126, 61)):
        c.set(px, py, (160, 160, 170))
    # door + bulb
    c.rect(176, 64, 232, 151, (30, 36, 40)); c.rect(180, 68, 228, 151, (54, 62, 66))
    c.rect(180, 68, 228, 69, (84, 92, 98)); c.rect(180, 68, 181, 151, (74, 82, 88)); c.rect(227, 70, 228, 151, (40, 46, 50))
    c.rect(184, 72, 224, 104, (64, 72, 76)); c.rect(184, 72, 224, 72, (90, 98, 104)); c.rect(184, 104, 224, 104, (40, 46, 50))
    c.rect(184, 128, 224, 146, (48, 56, 60)); c.rect(184, 128, 224, 128, (66, 74, 80))
    for xx in (186, 222):
        for yy in (76, 100, 132, 142):
            c.set(xx, yy, (104, 112, 118)); c.set(xx + 1, yy + 1, (30, 34, 38))
    c.rect(214, 112, 222, 116, (180, 170, 140)); c.rect(214, 112, 222, 112, (232, 222, 192)); c.rect(217, 116, 218, 119, (150, 140, 110))
    c.rect(196, 82, 212, 86, (40, 46, 50)); c.rect(196, 82, 212, 82, (90, 98, 104))   # peep slot
    for y in range(110, 150):                                                 # rust bleed under the hinges
        if n2(0, y, 8) < .6:
            tint(c, 181, y, (130, 70, 40), .3)
    c.rect(168, 148, 240, 151, (90, 90, 96)); c.rect(168, 148, 240, 148, (136, 136, 142))
    on = t != 2
    if on:
        glow(c, 204, 52, 64, '#ffd890', .5)
        for y in range(56, 152):
            w = (y - 56) * .55
            for x in range(int(204 - w), int(204 + w) + 1):
                e = min(1, (w - abs(x - 204) + .5) / 6)
                tint(c, x, y, (255, 220, 150), round(.11 * e * 12) / 12)
    hood = ramp('#3a3a40')
    c.rect(190, 40, 218, 43, hood[2]); c.rect(190, 40, 218, 40, hood[3]); c.rect(194, 38, 214, 39, hood[2]); c.rect(190, 44, 218, 44, hood[0])
    c.rect(202, 34, 205, 37, hood[1]); c.rect(203, 24, 204, 33, hood[1])
    bulb = (255, 236, 180) if on else (90, 84, 70)
    ell(c, 204, 49, 4.5, 4.5, bulb); c.rect(201, 45, 207, 46, (110, 100, 80))
    if on:
        ell(c, 203, 48, 2, 2, (255, 252, 236))
    # pipe + AC unit
    pr = ramp('#5a5e66')
    for y in range(16, 152):
        _shade_rows(c, 144, 151, y, pr)
    for y in (48, 96):
        c.rect(140, y, 155, y + 3, pr[1]); c.rect(140, y, 155, y, pr[3]); c.set(142, y + 1, pr[4])
    ac = ramp('#7a7c84')
    c.rect(256, 40, 297, 65, ac[2]); c.rect(256, 40, 297, 41, ac[4]); c.rect(256, 40, 257, 65, ac[3]); c.rect(296, 42, 297, 65, ac[1])
    c.rect(260, 44, 293, 61, ac[1])
    for y in range(45, 61, 3):
        c.rect(260, y, 293, y, ac[0]); c.rect(260, y + 1, 293, y + 1, ac[2])
    c.rect(256, 66, 297, 67, (30, 30, 36)); c.rect(260, 68, 263, 72, (60, 60, 66)); c.rect(290, 68, 293, 72, (60, 60, 66))
    for y in range(68, 120):                                                  # rust stain under it
        if n2(0, y // 2, 4) < .8:
            tint(c, 272 + (y % 5 == 0), y, (120, 70, 40), .25)
    dy = 68 + t * 8
    c.set(272, dy, (170, 190, 210)); c.rect(272, dy + 1, 272, dy + 2, (120, 140, 170))
    # fire escape left
    fe = ramp('#4a4a5a')
    for y in (32, 80):
        c.rect(8, y, 104, y + 3, fe[2]); c.rect(8, y, 104, y, fe[4]); c.rect(8, y + 3, 104, y + 3, fe[0])
        c.rect(8, y - 16, 104, y - 15, fe[2]); c.rect(8, y - 16, 104, y - 16, fe[3])
        for x in range(8, 105, 8):
            c.rect(x, y - 15, x, y - 1, fe[1])
        c.rect(8, y + 4, 104, y + 5, (24, 20, 28))
    for k in range(3):
        c.line(24, 80 + k - 1, 80, 32 + k - 1, fe[3 - k])
    for k in range(1, 8):
        x = 24 + k * 7; y = 80 - k * 6
        c.rect(x - 3, y, x + 4, y, fe[4]); c.rect(x - 3, y + 1, x + 4, y + 1, fe[0])
    # dumpster + trash bags
    g = ramp('#2e5a44')
    c.rect(12, 116, 88, 151, g[2]); c.rect(8, 110, 92, 116, g[1]); c.rect(8, 110, 92, 111, g[3]); c.rect(8, 116, 92, 116, g[0])
    c.rect(16, 124, 84, 124, g[3])
    for x in range(20, 88, 16):
        c.rect(x, 126, x + 3, 148, g[1]); c.rect(x, 126, x, 148, g[3])
    c.rect(12, 116, 13, 151, g[3]); c.rect(88, 116, 88, 151, g[0])
    for wx in (20, 80):
        ell(c, wx, 152, 3.5, 3.5, (24, 24, 28)); c.set(wx - 1, 151, (90, 90, 100))
    c.rect(36, 132, 60, 138, (150, 140, 90)); c.rect(38, 134, 58, 136, g[1])
    for bx, by, rx, ry in ((320, 140, 20, 12), (348, 146, 16, 10), (332, 126, 12, 8)):
        sphere(c, bx, by, rx, ry, '#3a3e4e', outline=(18, 18, 24))
        c.rect(bx - 2, by - ry - 2, bx + 2, by - ry, (30, 32, 40)); c.set(bx - 1, by - ry - 3, (60, 64, 80))
        c.line(bx - rx * .3, by - ry * .6, bx - rx * .1, by + ry * .3, (30, 32, 42))
    # wet asphalt + puddle + steam grate
    grad(c, 152, 191, ['#24242c', '#1a1a22'])
    for y in range(156, 192):
        for x in range(BW):
            if n2(x, y, 41) < .04:
                c.set(x, y, (40, 40, 48))
    c.rect(0, 152, 383, 154, (44, 40, 46)); c.rect(0, 152, 383, 152, (70, 66, 72))
    for k in range(2):
        c.line(40, 172 + k, 88, 180 + k, (12, 12, 16)); c.line(88, 180 + k, 120, 178 + k, (12, 12, 16))
    ell(c, 208, 176, 48, 8, (34, 38, 52)); ell(c, 208, 176, 45, 6.5, (40, 44, 58))
    c.rect(180, 175, 232, 176, (54, 62, 66))                                    # door reflection
    if on:
        for x in range(176, 242):
            if (x + t * 2) % 6 < 4:
                c.set(x, 176, (150, 136, 100))
        c.rect(198, 172, 210, 174, (210, 190, 140)); c.rect(201, 171, 207, 171, (255, 236, 190))
    c.rect(280, 168, 312, 175, (50, 50, 56)); c.rect(280, 168, 312, 168, (86, 86, 94)); c.rect(280, 175, 312, 175, (24, 24, 28))
    for x in range(283, 311, 5):
        c.rect(x, 170, x + 2, 174, (14, 14, 18)); c.rect(x + 3, 170, x + 3, 174, (70, 70, 78))
    smoke(c, 296, 160, t, 7, (176, 176, 188), .45, 6.4, 13)
    soft_vignette(c, .7)
    return c


def docks(t):
    c = new()
    grad(c, 0, 96, ['#4e5e96', '#7a7ca8', '#b694a8', '#f0b48a', '#ffd8a0'])
    glow(c, 120, 92, 110, '#fff0b0', .5)
    ell(c, 120, 92, 16, 16, (255, 232, 172), cond=lambda x, y: y < 96)
    ell(c, 118, 90, 12, 12, (255, 246, 214), cond=lambda x, y: y < 96)
    for cx, cy, rx in ((240, 32, 44), (64, 24, 28)):
        cloud(c, cx + PP[t] * 2, cy, rx, '#f8c8a8', '#c8909c')
    grad(c, 96, 148, ['#7a8cb8', '#5a74a4', '#4a6494', '#2e4672'])
    for y in range(96, 148):                                            # sea: ripples, the sun's road
        f = (y - 96) / 52
        for x in range(BW):
            if abs(x - 120) < 10 + (y - 96) * .55 and y % 3 == 0 and n2((x + t * 4 + y) // 5, y, 77) < .45:
                c.set(x, y, (255, 222, 160) if (x // 2 + t) % 2 else (255, 244, 204))
            elif y % 3 == 0 and vn2(x + t * 6 * (1 + f), y * 3, 12 + f * 12, y) > .76:
                c.set(x, y, (156, 176, 214) if f < .5 else (112, 138, 188))
            elif y % 3 == 1 and vn2(x - t * 4, y * 3, 16, y + 50) > .8:
                c.set(x, y, mix(c.get(x, y), (20, 30, 60), .3))
    # far three-master against the sunset: curved hull, stern castle, bowsprit, yards with furled sails,
    # rigging. Silhouette ramp: hull darkest, masts / sails a step lighter (aerial depth), warm rim on the left.
    hk, hm, sk, rg, rim = (36, 30, 48), (52, 44, 64), (78, 66, 88), (70, 60, 84), (176, 120, 120)
    def sheer(x):                                       # deck line: high stern (left), dip amidships, rising bow
        u = (x - 240) / 78
        return 84 - 6 * (1 - u) ** 3 + 2.5 * math.sin(u * math.pi) - 3 * u ** 4
    for x in range(240, 319):
        top = sheer(x)
        u = (x - 240) / 78
        bot = 94 - (max(0, u - .82) / .18) ** 2 * 9 - (max(0, .06 - u) / .06) ** 2 * 5   # stem + stern rake
        for y in range(int(round(top)), int(round(bot)) + 1):
            c.set(x, y, hk if y > top + 3 else hm)
        c.set(x, int(round(top)), sk)
        c.set(x, int(round(top + 5)), hm)                                                  # wale
    c.rect(240, 74, 252, 79, hk); c.rect(240, 74, 252, 74, hm); c.rect(240, 74, 240, 79, rim)   # stern castle
    for x in (243, 247):
        c.set(x, 76, (240, 196, 130))                                                      # stern lights
    for x in range(256, 306, 9):
        c.rect(x, 87, x + 1, 87, (220, 170, 110) if (x // 9 + t) % 5 else (255, 214, 150))   # lit gun ports
    c.line(316, 81, 340, 72, hm); c.line(316, 82, 338, 74, hk)                           # bowsprit
    masts = ((254, 52, .7), (277, 40, 1.), (299, 48, .82))                               # mizzen, main, fore
    for mx, mt, sc in masts:
        c.rect(mx, mt, mx + 1, int(sheer(mx)), hm); c.set(mx, mt, sk)
        for k, fy in enumerate((.18, .45, .72)):
            yy = int(mt + (sheer(mx) - mt) * fy)
            hw = int((7 + k * 4) * sc)
            c.rect(mx - hw, yy, mx + hw + 1, yy, hm)                                       # yard
            c.rect(mx - hw + 1, yy + 1, mx + hw, yy + 2, sk); c.rect(mx - hw + 1, yy + 1, mx - hw + 2, yy + 2, rim)  # furled sail
            for sx in range(mx - hw + 3, mx + hw, 4):
                c.set(sx, yy + 3, sk)                                                       # gasket bulges
    for (ax, ay), (bx2, by2) in (((277, 40), (299, 48)), ((299, 48), (340, 72)), ((254, 52), (277, 40)), ((277, 40), (240, 74)),
                                ((299, 48), (316, 82)), ((254, 52), (246, 76)), ((277, 41), (262, 84)), ((277, 41), (292, 84))):
        c.line(ax, ay, bx2, by2, rg)                                                       # stays + shrouds
    fl = (0, 1, 2, 1)[t]
    c.rect(278, 36, 282 + fl, 37, (150, 60, 60)); c.set(283 + fl, 37 - fl % 2, (150, 60, 60))   # pennant
    for y in range(95, 102):                                                               # broken reflection
        for x in range(244, 316):
            if (x // 3 + y * 2 + t) % 4 == 0 and y % 2:
                c.set(x, y, mix(c.get(x, y), hk, .45 - (y - 95) * .05))
    ell(c, 340, 100, 24, 8, (60, 56, 72)); ell(c, 334, 96, 14, 4, (84, 78, 96))          # lighthouse rock
    lh = ramp('#e2dcd6')
    for y in range(48, 97):
        f = (y - 48) / 48
        _shade_rows(c, 334 - f * 2, 346 + f * 2, y, lh)
        if 64 <= y <= 69 or 80 <= y <= 85:
            for x in range(int(334 - f * 2), int(346 + f * 2) + 1):
                tint(c, x, y, (190, 50, 50), .7)
    c.rect(328, 40, 352, 44, (60, 56, 72)); c.rect(328, 40, 352, 40, (100, 94, 110))
    c.rect(330, 36, 350, 39, (40, 36, 50))
    c.rect(334, 22, 346, 26, (60, 56, 72)); c.poly([(334, 22), (340, 16), (346, 22)], (60, 56, 72)); c.set(340, 14, (60, 56, 72))
    beam_on = t % 2 == 0
    if beam_on:
        glow(c, 340, 32, 36, '#fff4b0', .6)
        for x in range(344, BW):                        # beam: bright core + soft outer step, fading outward
            h = (x - 341) * .46; fo = 1 if x < 366 else .7
            for y in range(int(31 - h), int(31 + h) + 1):
                d = abs(y - 31) / max(1, h)
                tint(c, x, y, (255, 240, 190), (.5 if d < .45 else .25) * fo)
    c.rect(335, 27, 345, 35, (255, 240, 180) if beam_on else (150, 130, 90))
    c.rect(339, 27, 340, 35, (60, 56, 72))
    by = 124 + PP[t] * 2                                                # moored boat (bobs)
    hull = ramp('#2e5a6a')                                              # painted hull, behind the crates
    B0, B1 = 40, 124
    for y in range(by, by + 17):
        f = (y - by) / 16
        xl, xr = B0 + f * f * 10, B1 - f * 16
        for x in range(int(xl), int(xr) + 1):
            c.set(x, y, hull[3] if f < .15 else hull[2] if f < .6 else hull[1])
        if int(f * 16) == 4:
            c.rect(xl, y, xr, y + 1, (226, 214, 186))                  # cream boot stripe
        c.set(xr, y, hull[0])
    c.rect(B0, by - 2, B1, by - 1, (150, 104, 64)); c.rect(B0, by - 2, B1, by - 2, (206, 160, 104))
    c.rect(B1 - 22, by + 8, B1 - 16, by + 9, (230, 220, 200))         # name plate near the bow
    for y in range(by - 44, by - 1):
        c.rect(78, y, 80, y, (84, 58, 42)); c.set(78, y, (130, 96, 64))
    sail = ramp('#e8e0cc')
    for y in range(by - 40, by - 7):
        f = (y - by + 40) / 33
        xr = 82 + f * 30
        for x in range(82, int(xr) + 1):
            u = (x - 82) / max(1, xr - 82)
            c.set(x, y, sail[3] if u < .35 else sail[2] if u < .8 else sail[1])
        c.set(xr, y, sail[0])
    c.rect(82, by - 24, 96, by - 24, sail[1]); c.rect(82, by - 7, 112, by - 6, (110, 80, 56))
    c.line(80, by - 44, 122, by - 2, (60, 44, 32))
    for x in range(B0 + 2, B1, 3):                                       # waterline lap, in 2 tones
        if (x // 3 + t) % 4:
            c.rect(x, by + 17, x + 1, by + 17, (140, 160, 200) if (x // 3 + t) % 4 != 2 else (210, 220, 236))
        c.set(x, by + 18, mix(hull[0], (46, 70, 110), .5))
    persp_floor(c, 152, 191, '#8a6648', '#7c5a40', '#4a3424', k=4, fk=.2, vy=96)
    c.rect(0, 148, 383, 151, (60, 42, 30)); c.rect(0, 148, 383, 149, (116, 84, 56))
    for x in range(0, BW, 48):                                          # pilings with water stain
        timber(c, x, 140, x + 7, 158, '#5a3e2a', x)
        ell(c, x + 3.5, 140, 4, 1.5, (136, 104, 72))
    tint_rect(c, 0, 152, 66, 158, (20, 12, 10), .4)                    # contact shadow of the stack
    for (x0, y0, s) in ((4, 120, 32), (36, 132, 24), (12, 96, 24)):      # crates (left), outlined in front
        c.rect(x0 - 1, y0 - 1, x0 + s + 1, y0 + s, (34, 22, 16))
        crate(c, x0, y0, s)
    br = ramp('#4a4a54')                                                # bollard + rope (right)
    for y in range(148, 169):
        _shade_rows(c, 320, 337, y, br)
    ell(c, 328.5, 147, 12, 4, br[2]); ell(c, 327, 146, 9, 2.5, br[3]); c.rect(316, 150, 341, 152, br[1])
    rp = ramp('#bea06e')
    for k, (rx, ry) in enumerate(((16, 6), (12, 4.4), (8, 2.8), (4, 1.4))):
        ell(c, 356, 172, rx, ry, rp[2] if k % 2 == 0 else rp[1])
        for a in range(0, 360, 30):
            c.set(356 + math.cos(math.radians(a)) * rx * .85, 172 + math.sin(math.radians(a)) * ry * .85, rp[3 if k % 2 else 1])
    c.rect(344, 168, 352, 168, rp[3])
    for k in range(2):
        c.line(336 + k, 156, 344 + k, 170, rp[2 + k])
    lamp_post(c, 374, 72, 160, t)
    birds(c, t, ((176, 48), (200, 60)), (240, 240, 240))
    soft_vignette(c, .35, 148)
    return c


def ship_deck(t):
    c = new()
    grad(c, 0, 112, ['#3e72bc', '#5a8ccc', '#7aa6dc', '#c2dcf0'])
    for cx, cy, rx in ((72, 32, 36), (224, 20, 28)):
        cloud(c, cx + PP[t] * 3, cy, rx, '#ffffff', '#c6d4e8')
    hz = 104 + PP[t] * 2
    hz = int(hz)
    for y in range(hz, 152):                                            # rolling sea: flat bands + swell lines
        f = (y - hz) / 48
        for x in range(BW):
            col = gcol(['#3a6aa4', '#2c5690', '#284e86', '#1e3c6c'], f, x, y)
            sw = math.sin(x * (.05 - f * .02) + y * .9 + PP[t] * .8 + vn2(x, y, 40, 3) * 4)
            if sw > .82 and (y - hz) % max(2, int(2 + f * 6)) == 0:
                col = mix(col, (14, 30, 66), .35)                          # darker swell trough
            c.set(x, y, col)
    r = random.Random(23)                                               # glints: short 2-tone dashes, clustered
    for i in range(170):                                                # in bands, smaller with distance
        y = hz + 2 + int(r.random() ** 1.6 * 46)
        x = r.randint(0, 383); ph = r.randint(0, 3); lr_ = r.random()
        f = (y - hz) / 48
        if vn2(x, y * 4, 36, 5) < .45 or (t + ph) % 4 == 0:            # clustered; each blinks off 1 frame in 4
            continue
        L = max(2, int(2 + f * 5 * lr_))
        c.rect(x, y, x + L - 1, y, (150, 184, 224))
        c.rect(x + L // 3, y, x + L // 3 + max(0, L // 3 - 1), y, (226, 240, 252))
    c.rect(0, hz, 383, hz, (150, 180, 220))
    timber(c, 248, 0, 256, 144, '#7a4e30', 3)
    timber(c, 192, 16, 328, 19, '#5a3c26', 4, vertical=False); timber(c, 208, 72, 320, 75, '#5a3c26', 5, vertical=False)
    b = (0, 1, 2, 1)[t]
    sail = ramp('#e8dcc2')
    for (ya, yb, xa, xb, bb) in ((20, 72, 200, 320, 8 + b * 4), (76, 108, 216, 304, 4 + b * 2)):
        for y in range(ya, yb):
            bulge = math.sin((y - ya) / (yb - ya) * math.pi) * bb
            xl, xr = xa + bulge * .3, xb + bulge
            for x in range(int(xl), int(xr) + 1):
                u = (x - xl) / (xr - xl)
                col = sail[4] if u < .08 else sail[3] if u < .32 else sail[2] if u < .74 else sail[1]
                if int(x - xl) % 24 == 0:
                    col = mix(col, sail[0], .35)                                  # cloth panel seams
                if (y - ya) % 18 == 9 and u > .1:
                    col = mix(col, sail[0], .2)                                   # reef band
                c.set(x, y, col)
            c.set(xr, y, sail[0]); c.set(xr - 1, y, sail[1])
        c.rect(xa, ya, xb, ya, sail[4])
        for x in range(xa + 6, xb, 12):
            c.rect(x, ya + 1, x, ya + 3, sail[1])                                # reef points
    timber(c, 248, 0, 256, 19, '#7a4e30', 3)
    for x0, y0, x1, y1 in ((252, 0, 104, 120), (252, 0, 376, 120), (252, 16, 160, 120), (252, 16, 352, 120)):
        c.line(x0, y0, x1, y1, (66, 50, 38)); c.line(x0 + 1, y0, x1 + 1, y1, (96, 74, 54))
    for y in range(28, 120, 9):                                         # ratlines between the shrouds
        c.line(252 - 148 * y / 120, y, 252 - 92 * (y - 16) / 104, y, (90, 70, 52))
        c.line(252 + 124 * y / 120, y, 252 + 100 * (y - 16) / 104, y, (90, 70, 52))
    timber(c, 0, 120, 383, 127, '#8a5a36', 6, vertical=False)
    for x in range(8, BW, 24):                                          # balusters
        for y in range(128, 145):
            hw = 2 + (1 if 132 < y < 140 else 0)
            _shade_rows(c, x - hw, x + hw + 1, y, ramp('#7a5034'))
    timber(c, 0, 144, 383, 151, '#6a4630', 7, vertical=False)
    persp_floor(c, 152, 191, '#a07850', '#946e48', '#5a4028', k=5, fk=.2)
    glow(c, 244, 88, 32 + t % 2 * 4, '#ffc060', .42)                     # lantern on the mast
    lr = ramp('#3e3226')
    c.rect(238, 80, 248, 82, lr[2]); c.rect(240, 78, 246, 79, lr[1])
    c.rect(238, 83, 248, 96, lr[1]); c.rect(239, 84, 247, 95, (255, 200, 100)); c.rect(241, 86, 245, 93, (255, 236, 176))
    c.rect(243, 84, 243, 95, lr[1]); c.rect(240, 85, 241, 87, (255, 252, 236)); c.rect(238, 97, 248, 98, lr[2])
    barrel(c, 16, 120, 48, 156)
    rp = ramp('#c8aa6e')                                                # coiled rope
    for k, (rx, ry) in enumerate(((20, 7.2), (15, 5.2), (10, 3.6), (5.2, 2))):
        ell(c, 352, 168, rx, ry, rp[2] if k % 2 == 0 else rp[1])
        for a in range(0, 360, 24):
            c.set(352 + math.cos(math.radians(a)) * rx * .85, 168 + math.sin(math.radians(a)) * ry * .85, rp[3 if k % 2 else 1])
    c.rect(336, 164, 344, 164, rp[3])
    for k in range(2):
        c.line(372 + k, 168, 383 + k, 160, rp[2 + k])
    birds(c, t, ((96, 56), (120, 44)), (250, 250, 250))
    soft_vignette(c, .3, 152)
    return c


def rooftop(t):
    c = new()
    grad(c, 0, 132, ['#20245a', '#3a3470', '#5a447e', '#a8607a', '#f09a6a'])
    stars(c, 50, 4, 36, t)
    r = random.Random(19)
    x = -8
    while x < BW:                                                       # hazy back row of towers
        w = r.randint(16, 28); h = r.randint(28, 60)
        c.rect(x, 132 - h, x + w, 132, (72, 58, 98))
        window_grid(c, x + 3, 136 - h, x + w - 3, 128, '#e0b880', '#5a4a84', x + 7, .15, w=2, h=2, gx=6, gy=8, t=t)
        x += w + 2
    r = random.Random(9)
    x = 0
    while x < BW:
        w = r.randint(20, 40); h = r.randint(32, 88)
        col = (52, 46, 80) if r.random() < .6 else (60, 52, 88)
        c.rect(x, 132 - h, x + w, 132, col); c.rect(x, 132 - h, x + w, 133 - h, mix(col, (240, 150, 120), .3))
        c.rect(x, 132 - h, x, 132, mix(col, (240, 150, 120), .15)); c.rect(x + w, 132 - h, x + w, 132, mix(col, (0, 0, 0), .25))
        window_grid(c, x + 4, 138 - h, x + w - 3, 128, '#ffd890', '#3a3460', x + 3, .35, w=3, h=4, gx=7, gy=9, t=t)
        kind = r.random()
        if kind < .3:
            c.rect(x + w // 2, 120 - h, x + w // 2 + 1, 131 - h, col); c.rect(x + w // 2, 118 - h, x + w // 2 + 1, 119 - h, (255, 80, 70))
        elif kind < .5:
            c.rect(x + 4, 124 - h, x + w // 2, 131 - h, col)
        x += w + 4
    # parapet
    # parapet: flat stone blocks (two courses, staggered seams) under a coping with a lit top and drip shadow
    pa = ((206, 198, 204), (176, 168, 174), (140, 132, 140), (122, 114, 122), (112, 104, 114), (70, 64, 74))
    c.rect(0, 138, 383, 151, pa[3])
    c.rect(0, 132, 383, 135, pa[1]); c.rect(0, 132, 383, 132, pa[0]); c.rect(0, 136, 383, 136, pa[2]); c.rect(0, 137, 383, 137, pa[5])
    for x in range(0, BW, 48):
        c.rect(x, 132, x, 135, pa[2])                                    # coping joints
    for row, (ya, yb) in enumerate(((138, 144), (145, 151))):
        for k, x in enumerate(range(-(row * 16), BW, 32)):
            if n2(k, row, 52) < .35:
                c.rect(max(0, x + 1), ya, x + 31, yb, pa[4])                # a few blocks a tone darker
            c.rect(x, ya, x, yb, pa[5]); c.rect(x + 1, ya, x + 1, yb, pa[2])
        c.rect(0, yb, 383, yb, pa[5] if row else pa[4])
    for x in range(0, BW, 64):
        for y in range(138, 151):                                        # rain streak under some coping joints
            if n2(x, y // 3, 53) < .7:
                c.set(x + 9, y, pa[4])
    # roof surface: flat tar, seams, patches, a puddle, sparse 2x2 gravel clusters
    tar = ((40, 38, 46), (48, 46, 54), (56, 52, 62), (66, 62, 72), (84, 80, 90))
    grad(c, 152, 191, [tar[1], tar[2]])
    for (px0, py0, px1, py1) in ((24, 164, 92, 174), (196, 178, 268, 188), (300, 160, 352, 168)):
        c.rect(px0, py0, px1, py1, tar[0]); c.rect(px0, py0, px1, py0, tar[3])     # patched tar, lit lip
    for y0 in (160, 176):
        c.rect(0, y0, 383, y0, (34, 32, 40)); c.rect(0, y0 + 1, 383, y0 + 1, tar[3])
    ell(c, 150, 184, 30, 4.5, (58, 52, 80)); ell(c, 150, 184, 27, 3.2, (78, 64, 96))       # puddle mirrors the dusk
    c.rect(134, 183, 160, 183, (168, 96, 112)); c.rect(140, 185, 152, 185, (110, 76, 104))
    r = random.Random(31)
    for _ in range(70):
        gx, gy = r.randint(0, 382), r.randint(153, 190)
        if c.get(gx, gy) in (tar[1], tar[2]) or n2(gx, gy, 3) < .5:
            c.rect(gx, gy, gx + 1, gy, tar[4]); c.rect(gx, gy + 1, gx + 1, gy + 1, tar[0])
    # water tower (left)
    lg = ramp('#4e3e34')
    for lx in (20, 72):
        for y in range(88, 153):
            _shade_rows(c, lx, lx + 3, y, lg)
    for ya, yb in ((96, 120), (120, 144)):
        c.line(22, yb, 72, ya, lg[1]); c.line(22, ya, 72, yb, lg[1])
    c.rect(16, 88, 80, 91, (70, 56, 46)); c.rect(16, 88, 80, 88, (110, 90, 72))
    tank = ramp('#7a4e32')
    for y in range(32, 88):
        _shade_rows(c, 12, 80, y, tank)
    for x in range(12, 81, 10):
        c.rect(x, 32, x, 87, tank[1])
    for y in (44, 74):
        c.rect(12, y, 80, y + 2, (60, 60, 64)); c.rect(12, y, 80, y, (120, 120, 130)); c.rect(12, y + 2, 80, y + 2, (40, 40, 46))
        for x in range(16, 80, 10):
            c.set(x, y + 1, (150, 150, 160))
    c.poly([(6, 34), (46, 8), (86, 34)], (80, 54, 40))
    for k in range(3):
        c.line(6 + k, 34, 46, 8 + k, (126, 90, 66) if k < 2 else (100, 70, 52))
    c.line(46, 8, 86, 34, (52, 36, 28)); c.rect(6, 34, 86, 35, (50, 34, 26))
    c.rect(44, 3, 47, 8, (60, 50, 44)); c.set(44, 3, (110, 96, 86))
    for y in range(32, 152, 4):                                          # ladder
        c.rect(84, y, 90, y, (90, 90, 98))
    c.rect(84, 32, 84, 152, (70, 70, 78)); c.rect(90, 32, 90, 152, (60, 60, 68))
    # AC unit with spinning fan + antenna w/ blinking light
    ac = ramp('#96969c')
    c.rect(288, 112, 360, 156, ac[2]); c.rect(288, 112, 360, 114, ac[4]); c.rect(288, 112, 289, 156, ac[3])
    c.rect(359, 115, 360, 156, ac[1]); c.rect(288, 156, 360, 157, ac[0])
    for y in range(120, 152, 4):
        c.rect(340, y, 355, y, ac[1]); c.rect(340, y + 1, 355, y + 1, ac[3])
    ell(c, 316, 134, 18, 18, ac[1]); ell(c, 316, 134, 16, 16, (54, 54, 60))
    a = t * math.pi / 6
    for k in range(3):
        aa = a + k * 2 * math.pi / 3
        for j in range(3):
            c.line(316, 134, 316 + math.cos(aa + j * .12) * 14, 134 + math.sin(aa + j * .12) * 14, (150, 150, 158) if j < 2 else (110, 110, 118), thick=2)
    ell(c, 316, 134, 3, 3, (190, 190, 198)); c.set(315, 133, (230, 230, 236))
    for k in range(-16, 17, 8):
        c.line(300, 134 + k, 332, 134 + k, (40, 40, 46))
    c.rect(344, 16, 347, 112, (60, 60, 70)); c.rect(344, 16, 344, 112, (100, 100, 116))
    for yy, hw in ((40, 14), (64, 10), (84, 7)):
        c.rect(345 - hw, yy, 346 + hw, yy + 1, (60, 60, 70)); c.rect(345 - hw, yy, 346 + hw, yy, (100, 100, 116))
    if t % 2 == 0:
        glow(c, 345, 12, 20, '#ff3030', .6)
    ell(c, 345.5, 12, 2.5, 2.5, (255, 60, 50) if t % 2 == 0 else (110, 30, 30))
    # vent pipe
    vp = ramp('#5e5e66')
    for y in range(120, 152):
        _shade_rows(c, 240, 249, y, vp)
    c.rect(236, 116, 253, 120, vp[2]); c.rect(236, 116, 253, 116, vp[4]); c.rect(236, 120, 253, 120, vp[0])
    smoke(c, 244, 108, t, 5, (196, 190, 204), .4)
    soft_vignette(c, .45, 152)
    return c


_RAW = dict(watchtower=watchtower, castle_hall=castle_hall, tavern=tavern, forest=forest,
            mountain_pass=mountain_pass, village=village, city_street=city_street, alley=alley, docks=docks,
            ship_deck=ship_deck, rooftop=rooftop)


def _fitted(fn):
    def run(t):
        return fit_palette(fn, t)       # <= 250 colours over the whole loop, one shared palette
    run.__name__ = fn.__name__
    return run


STAGES = {k: _fitted(f) for k, f in _RAW.items()}
# the other 13 are drawn in stage_b.py (it imports the helpers above)
import stage_b as _B
STAGES.update(_B.STAGES_B)
STAGE_MS = dict(nightclub=180, city_street=220, alley=[700, 700, 90, 700], hospital=[600, 120, 600, 500])  # default 260
