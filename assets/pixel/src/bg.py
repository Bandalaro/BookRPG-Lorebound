"""384x192 animated title backgrounds, one per genre (4x the original 96x48). The 128x128 hero sprite is drawn at
ANCHOR on top. Every helper here works in native 384x192 space; stage.py / stage_b.py / the room kit import them.
Light comes from the upper-left everywhere. Gradients are flat bands joined by a thin 2-px checker seam (no grain),
glows are smooth fine-stepped halos (no dither dots), the vignette is 16 fine steps with seams (no visible rings)."""
import math, random, heapq
from lib import Canvas, ramp, mix, hexc

BW, BH = 384, 192
ANCHOR = (128, 56)         # 128x128 sprite top-left in background pixels -> feet land on y~176-180
FEET = (192, 180)          # ground contact point (for the drop shadow)
FRAMES = 4                 # ambient loop length
BAYER = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]


def C(x):
    return hexc(x) if isinstance(x, str) else x


def new():
    return Canvas(BW, BH)


def dmix(x, y, a, b, t):
    """Ordered-dither between a and b (2 colours only). Prefer bmix() for large areas: dmix is grainy by design."""
    return b if t * 16 > BAYER[int(y) % 4][int(x) % 4] + .5 else a


def blevel(x, y, t, steps):
    """Band index 0..steps for t in [0,1]: flat bands, only the last ~30% of each band gets a checker seam."""
    v = max(0., min(1., t)) * steps
    lv = int(v); f = v - lv
    if lv < steps and ((f > .7 and (int(x) + int(y)) % 2 == 0) or (f > .88 and BAYER[int(y) % 4][int(x) % 4] < 12)):
        lv += 1
    return lv


def bmix(x, y, a, b, t, steps=6):
    """Banded mix a->b (steps flat bands, thin seams). Few colours, no grain."""
    lv = blevel(x, y, t, steps)
    return a if lv == 0 else b if lv == steps else mix(C(a), C(b), lv / steps)


def grad(c, y0, y1, stops, x0=0, x1=BW - 1, sub=3):
    """Vertical gradient through `stops`: each stop pair split into `sub` flat bands joined by thin seams."""
    stops = [C(s) for s in stops]
    n = len(stops) - 1; L = n * sub
    tones = []
    for k in range(L + 1):
        i = min(k // sub, n - 1); f = k / sub - i
        tones.append(mix(stops[i], stops[i + 1], f) if f < 1 else stops[i + 1])
    for y in range(y0, y1 + 1):
        t = (y - y0) / max(1, y1 - y0)
        for x in range(x0, x1 + 1):
            c.set(x, y, tones[blevel(x, y, t, L)])


def vnoise(x, seed, freq):
    r = random.Random(seed)
    pts = [r.random() for _ in range(int(BW * freq) + 3)]
    fx = x * freq; i = int(fx); f = fx - i
    f = f * f * (3 - 2 * f)
    return pts[i] * (1 - f) + pts[i + 1] * f


def ridge(c, base, amp, seed, col, freq=.02, bottom=BH - 1, top_col=None, octaves=2, fade=None, rim=None):
    """Noise skyline filled down to `bottom`; returns the crest heights. fade = colour banded in over the lower
    ~65% (misty foot / aerial depth); rim = 2-px lit crest where the slope faces the light (left), 1 px elsewhere
    is left dark so the silhouette reads."""
    col = C(col); fade = C(fade) if fade else None
    hs = [int(base - sum(vnoise(x, seed + o, freq * (2 ** o)) / (2 ** o) for o in range(octaves)) * amp) for x in range(BW)]
    for x in range(BW):
        y = hs[x]
        for yy in range(max(0, y), bottom + 1):
            c.set(x, yy, bmix(x, yy, col, fade, max(0, (yy - y) / max(1, bottom - y) - .35) * 1.4, 4) if fade else col)
        if top_col:
            c.set(x, y, C(top_col))
        if rim and x > 0 and hs[x - 1] >= y:
            c.set(x, y, C(rim))
            if x > 1 and hs[x - 1] > y and hs[x - 2] > hs[x - 1] - 1:
                c.set(x, y + 1, mix(C(rim), col, .5))
    return hs


def glow(c, cx, cy, r, col, k=.6, ry=None, steps=24):
    """Smooth halo: weight (1-d)^1.4*k in `steps` fine bands joined by thin seams (no dither dots, no rings), only over painted pixels."""
    col = C(col); ry = ry or r
    cache = {}
    for y in range(max(0, int(cy - ry)), min(c.h, int(cy + ry) + 1)):
        for x in range(max(0, int(cx - r)), min(c.w, int(cx + r) + 1)):
            d = math.hypot((x - cx) / r, (y - cy) / ry)
            p = c.px[y][x]
            if d < 1 and p is not None:
                w = min(.85, (1 - d) ** 1.4 * k * .9)
                lv = int(w * steps + .5)                     # fine flat bands: no checker seams, no rings
                if lv > 0:
                    key = (p, lv)
                    if key not in cache:
                        cache[key] = mix(p, col, lv / steps)
                    c.px[y][x] = cache[key]


def stars(c, n, seed, ymax, t=0, xmin=0, xmax=BW - 1):
    """Star field: dim far stars, mid stars, and twinkling sparkle stars (cross + soft arms) that change with t."""
    r = random.Random(seed)
    for i in range(n):
        x, y = r.randint(xmin, xmax), r.randint(0, ymax)
        tw = (i + t) % 5 == 0
        if i % 4 == 1 and not tw:       # dim far stars
            c.set(x, y, (110, 112, 150)); continue
        c.set(x, y, (255, 250, 230) if tw else (170, 170, 200))
        if tw and i % 3 == 0:
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                c.set(x + dx, y + dy, (170, 170, 205))
            for dx, dy in ((2, 0), (-2, 0), (0, 2), (0, -2)):
                c.set(x + dx, y + dy, (110, 110, 150))
        elif i % 7 == 2:
            c.set(x + 1, y, (120, 120, 160))


def ell(c, cx, cy, rx, ry, col, cond=None):
    """Bounded ellipse fill (Canvas.ellipse scans the whole canvas - slow at this size)."""
    for y in range(max(0, int(cy - ry) - 1), min(c.h, int(cy + ry) + 2)):
        for x in range(max(0, int(cx - rx) - 1), min(c.w, int(cx + rx) + 2)):
            if ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1.0 and (cond is None or cond(x, y)):
                c.px[y][x] = C(col)


def sphere(c, cx, cy, rx, ry, base, lx=-.6, ly=-.7, cond=None, outline=None, rp=None):
    """Lit ellipsoid: 5-tone hue-shifted ramp by the light direction (upper-left), banded with thin seams,
    a 1-px darker rim on the shadow side. Used for clouds, foliage, lamps, moons, bells."""
    rp = rp or ramp(base)
    n = math.hypot(lx, ly); lx, ly = lx / n, ly / n
    for y in range(max(0, int(cy - ry) - 1), min(c.h, int(cy + ry) + 2)):
        for x in range(max(0, int(cx - rx) - 1), min(c.w, int(cx + rx) + 2)):
            u, v = (x - cx) / rx, (y - cy) / ry
            dd = u * u + v * v
            if dd > 1 or (cond is not None and not cond(x, y)):
                continue
            z = math.sqrt(1 - dd)
            dot = u * lx + v * ly                                        # > 0 = facing the light
            l = max(0, min(1, dot * .55 + z * .45 + .05))               # 0..1
            idx = int(l * 4 + .5)                                        # clean flat bands, no checker seams
            if outline is not None and dd > .86 and dot < .1:           # rim on the shadow (lower-right) side
                c.px[y][x] = C(outline) if outline else rp[0]
            else:
                c.px[y][x] = rp[min(4, idx)]


def cyl(c, x0, y0, x1, y1, base, rp=None, outline=True):
    """Vertical cylinder / post x0..x1, y0..y1: column-wise ramp (bright 1/3 from the left), dark right edge."""
    rp = rp or ramp(base)
    w = max(1, x1 - x0)
    for x in range(int(x0), int(x1) + 1):
        u = (x - x0) / w
        if outline and (x == int(x1)) and w >= 3:
            tone = rp[0]
        else:
            l = 1 - abs(u - .28) * 1.55
            tone = rp[max(1, min(4, int(l * 4 + 1.2)))] if w >= 3 else rp[3 if x == int(x0) else 1]
        for y in range(int(y0), int(y1) + 1):
            c.set(x, y, tone)


def box(c, x0, y0, x1, y1, base, rp=None, bevel=1, outline=None):
    """Bevelled block: flat face rp[2], lit top/left bevel, shadowed bottom/right, optional 1-px outline."""
    rp = rp or ramp(base)
    c.rect(x0, y0, x1, y1, rp[2])
    for b in range(bevel):
        c.rect(x0 + b, y0 + b, x1 - b, y0 + b, rp[4] if b == 0 else rp[3])
        c.rect(x0 + b, y0 + b + 1, x0 + b, y1 - b, rp[3])
        c.rect(x0 + b + 1, y1 - b, x1 - b, y1 - b, rp[1])
        c.rect(x1 - b, y0 + b + 1, x1 - b, y1 - b - 1, rp[1])
    if outline is not None:
        o = C(outline) if outline else rp[0]
        c.rect(x0 - 1, y0 - 1, x1 + 1, y0 - 1, o); c.rect(x0 - 1, y1 + 1, x1 + 1, y1 + 1, o)
        c.rect(x0 - 1, y0, x0 - 1, y1, o); c.rect(x1 + 1, y0, x1 + 1, y1, o)


def moon(c, cx, cy, r, col='#f4ecd0', cracked=False, crescent=False, bg=(20, 22, 48)):
    """Shaded moon: smooth halo, sphere-lit disc (upper-left light), maria + craters with lit lower-right lips,
    bright limb; crescent = sky-coloured bite; cracked = dark fissures with lit edges."""
    rp = ramp(col)
    glow(c, cx, cy, r * 3.2, rp[3], .32)
    glow(c, cx, cy, r * 1.6, rp[4], .3)
    sphere(c, cx, cy, r, r, col, rp=[rp[1], rp[2], rp[3], rp[3], rp[4]])
    mare = mix(rp[1], rp[2], .62)
    for fx, fy, fr in ((.2, .15, .34), (-.38, .3, .2), (.1, -.42, .16), (-.2, .62, .12), (.52, .4, .14), (-.5, -.2, .1)):
        mx, my, mr = cx + fx * r, cy + fy * r, fr * r
        ell(c, mx, my, mr, mr * .9, mare, cond=lambda x, y: math.hypot(x - cx, y - cy) < r - .5)
        ell(c, mx - mr * .2, my - mr * .25, mr * .4, mr * .32, mix(rp[1], mare, .5), cond=lambda x, y: math.hypot(x - cx, y - cy) < r - .5)
        c.set(mx + mr * .45, my + mr * .4, rp[4])
    for k in range(int(r * 6.3)):                                     # bright limb on the lit edge
        a = k / (r * 6.3) * 2 * math.pi
        if math.cos(a) + math.sin(a) < -.5:
            c.set(cx + math.cos(a) * (r - .6), cy + math.sin(a) * (r - .6), rp[4])
    if crescent:
        ell(c, cx + r * .5, cy - r * .3, r * .9, r * .9, C(bg))
    if cracked:
        for a, b in (((cx - r, cy - 3), (cx + 3, cy + 3)), ((cx + 3, cy + 3), (cx + r * .8, cy + r * .5)),
                     ((cx, cy), (cx - 3, cy + r)), ((cx + 3, cy + 3), (cx + r * .3, cy - r * .9)),
                     ((cx - r * .45, cy - 1), (cx - r * .55, cy - r * .55))):
            c.line(a[0] + 1, a[1] + 1, b[0] + 1, b[1] + 1, rp[4])
            c.line(*a, *b, mix(rp[0], (40, 20, 30), .4))


def bricks(c, x0, y0, x1, y1, base, mortar=None, bw=24, bh=12, seed=0):
    """Running-bond brick/stone: per-brick tone, lit top + left edge, shadowed bottom + right edge, sparse pits,
    a few cracked or chipped bricks. Default size is for 384x192 space."""
    r = ramp(base)
    mortar = C(mortar) if mortar else r[0]
    deep = mix(r[1], r[0], .5)
    for y in range(y0, y1 + 1):
        ry = y - y0; row = ry // bh; iy = ry % bh
        off = (bw // 2) * (row % 2)
        for x in range(x0, x1 + 1):
            rx = x - x0 + off; col_i = rx // bw; ix = rx % bw
            if iy == 0 or ix == 0:
                c.set(x, y, mortar); continue
            h = ((col_i * 73856093) ^ (row * 19349663) ^ (seed * 83492791)) & 1023
            tone = r[2] if h % 3 else r[1]
            if h % 11 == 0:
                tone = deep
            if bh > 3 and iy == 1:
                tone = r[3] if h % 3 else r[2]
            elif bh > 3 and iy == bh - 1:
                tone = r[1] if tone != r[1] else deep
            elif bw > 6 and ix == 1:
                tone = r[3] if h % 3 else r[2]
            elif bw > 6 and ix == bw - 1:
                tone = r[1] if tone != r[1] else deep
            if ix == 1 and iy == 1:
                tone = r[4] if h % 3 else r[3]
            if bh > 6 and 1 < ix < bw - 1 and 1 < iy < bh - 1:
                q = ((x * 2654435761) ^ (y * 40503) ^ (seed * 97)) & 255
                if q < 6:
                    tone = r[1] if tone != r[1] else deep        # pit
                elif q < 9 and tone == r[2]:
                    tone = r[3]                                  # fleck
            if h % 17 == 0 and bw > 4 and iy in (2, 3, 4) and ix == (h >> 4) % (bw - 2) + 1 + (iy - 2):
                tone = mortar                                    # crack
            if h % 13 == 0 and ix >= bw - 2 and iy <= 2:
                tone = mortar                                    # chipped corner
            c.set(x, y, tone)


def shadow(c, cx=FEET[0], cy=FEET[1], rx=36, ry=6.5, k=.55):
    """Contact shadow: dark core + two soft flat rings (no dither)."""
    for y in range(int(cy - ry) - 1, int(cy + ry) + 2):
        for x in range(int(cx - rx) - 1, int(cx + rx) + 2):
            d = ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2
            p = c.get(x, y)
            if p is None or d > 1:
                continue
            c.set(x, y, mix(p, (6, 4, 12), k if d < .4 else k * .62 if d < .72 else k * .3))


def qmix(x, y, a, b, t, steps=8):
    """mix() posterised to `steps` levels with Bayer dither between levels (keeps the palette small)."""
    v = max(0., min(1., t)) * steps
    lv = int(v)
    if (v - lv) * 16 > BAYER[int(y) % 4][int(x) % 4] + .5:
        lv += 1
    return a if lv == 0 else mix(a, b, lv / steps)


def _cdist(a, b):
    return (a[0] - b[0]) ** 2 * 3 + (a[1] - b[1]) ** 2 * 4 + (a[2] - b[2]) ** 2 * 2


def vignette(c, k=.45, snap=10):
    """Smooth edge darkening: 20 fine steps joined by thin seams (no rings, no speckle). Darkened colours snap to
    a colour already on the canvas when one lies within `snap` (avg per channel) - keeps the palette small."""
    pal = list({p for row in c.px for p in row if p is not None}); cache = {}
    W, H = c.w, c.h
    for y in range(H):
        for x in range(W):
            p = c.px[y][x]
            if p is None:
                continue
            d = math.hypot((x - W / 2) / (W / 2), (y - H / 2) / (H / 2 * 1.2))
            t = max(0, d - .72) * k * 2.2
            if t > 0:
                lv = blevel(x, y, min(.7, t) / .7, 20)
                if lv == 0:
                    continue
                m = mix(p, (6, 4, 12), lv / 20 * .7)
                if m not in cache:
                    b = min(pal, key=lambda q: _cdist(q, m))
                    cache[m] = b if _cdist(b, m) <= snap * snap * 9 else m
                c.px[y][x] = cache[m]


_FIT = {}


def fit_palette(fn, t, n=250):
    """Render frame t of fn(t) with ONE palette of <= n colours shared by all FRAMES frames: the rarest colours
    (counted over the whole loop) merge into their nearest neighbour. Mapping is cached per fn, so frames stay
    consistent (no flicker). Identity when the loop already fits."""
    if fn not in _FIT:
        from collections import Counter
        cnt = Counter()
        for k in range(FRAMES):
            for row in fn(k).px:
                cnt.update(p for p in row if p is not None)
        alive = dict(cnt); parent = {}
        heap = [(v, p) for p, v in alive.items()]; heapq.heapify(heap)
        while len(alive) > n:
            v, p = heapq.heappop(heap)
            if alive.get(p) != v:
                continue                                          # stale entry
            del alive[p]
            q = min(alive, key=lambda q: (_cdist(p, q), q))
            alive[q] += v; parent[p] = q
            heapq.heappush(heap, (alive[q], q))
        def root(p):
            while p in parent:
                p = parent[p]
            return p
        _FIT[fn] = {p: root(p) for p in parent}
    mp = _FIT[fn]
    c = fn(t)
    if mp:
        c.px = [[mp.get(p, p) for p in row] for row in c.px]
    return c


def window_grid(c, x0, y0, x1, y1, lit, dark, seed, p=.35, w=4, h=4, gx=12, gy=12, t=0):
    """Window lattice. Lit windows: warm top-left glint, dimmer lower half (blind / room depth), 1-px sill;
    a few lit windows carry a silhouette. Dark windows: faint sky reflection on the top row. Default size is for
    384x192 space; occasional windows switch off with t."""
    r = random.Random(seed)
    lit, dark = C(lit), C(dark)
    glint, low = mix(lit, (255, 250, 230), .45), mix(lit, dark, .35)
    sill, refl = mix(dark, (0, 0, 0), .3), mix(dark, (150, 160, 200), .18)
    for y in range(y0, y1 - h + 1, gy):
        for x in range(x0, x1 - w + 1, gx):
            on = r.random() < p
            if on and (x * 7 + y * 3 + t) % 37 == 0:
                on = False  # occasional window turning off for animation
            c.rect(x, y, x + w - 1, y + h - 1, lit if on else dark)
            if w >= 2 and h >= 2:
                if on:
                    if h >= 4:
                        c.rect(x, y + h // 2, x + w - 1, y + h - 1, low)
                        if w >= 4 and (x * 3 + y) % 5 == 0:
                            c.rect(x + w // 2 - 1, y + h // 2 - 1, x + w // 2, y + h - 1, mix(dark, low, .3))   # someone home
                    c.set(x, y, glint)
                    if w >= 3:
                        c.set(x + 1, y, glint)
                else:
                    c.rect(x, y, x + w - 1, y, refl if h >= 3 else dark)
                if h >= 3:
                    c.rect(x, y + h, x + w - 1, y + h, sill)


# ======================================================================= scenes
# Every scene is drawn natively at 384x192 (old 192x96 composition as reference only: old (x, y) ~ (2x, 2y)).
def _tint(c, x, y, col, k, steps=8):
    p = c.get(x, y)
    if p is not None:
        c.set(x, y, mix(p, C(col), round(max(0, min(1, k)) * steps) / steps))


def _leaf(c, x, y, dx, dy, L, light, dark, droop=.02, w=2.4, mid=None):
    """Tapered lancet leaf (bamboo / willow): light upper half, dark underside, optional midrib."""
    for s in range(L + 1):
        f = s / L
        px, py = x + dx * s, y + dy * s + droop * s * s
        th = math.sin(math.pi * min(1, f * 1.1)) * w
        c.set(px, py, light if mid is None or th < 1.2 else mid)
        for k in range(1, int(th + .5) + 1):
            c.set(px, py + k, dark)
            if k < th - .6:
                c.set(px, py - k, light)


def _mask(blobs):
    m = set()
    for bx, by, rx, ry in blobs:
        for y in range(int(by - ry) - 1, int(by + ry) + 2):
            for x in range(int(bx - rx) - 1, int(bx + rx) + 2):
                if ((x - bx) / rx) ** 2 + ((y - by) / ry) ** 2 <= 1:
                    m.add((x, y))
    return m


def _cloud(c, blobs, body, top, under, under2, top2=None):
    """Cloud from overlapping ellipses: lit underside rim (2 tones), lighter top rim, flat body."""
    m = _mask(blobs)
    for (x, y) in m:
        if (x, y + 1) not in m:
            col = under
        elif (x, y + 2) not in m:
            col = under2
        elif (x, y - 1) not in m:
            col = top
        elif top2 is not None and ((x, y - 2) not in m or (x - 1, y - 1) not in m):
            col = top2
        else:
            col = body
        c.set(x, y, C(col))


def _flame(c, x, y, h, w, ph, pal=((210, 60, 30), (255, 150, 50), (255, 230, 140))):
    """Teardrop flame standing on (x, y): red skin, orange body, yellow core; tip sways with ph."""
    for k in range(h):
        f = k / h
        hw = w * (1 - f) ** .75 * (.75 + f * 1.6 if f < .15 else 1)
        cx = x + math.sin(f * 3 + ph) * f * 1.6
        for xx in range(int(round(cx - hw)), int(round(cx + hw)) + 1):
            d = abs(xx - cx) / max(.5, hw)
            col = pal[2] if d < .4 and f < .55 else pal[1] if d < .75 and f < .85 else pal[0]
            c.set(xx, y - k, col)


def action_fantasy(t):
    c = new()
    grad(c, 0, 126, ['#1c1238', '#2e1844', '#4a1f4e', '#7a2a50', '#a8344a', '#d0503e', '#f07a3a', '#ffc070'])
    stars(c, 150, 1, 54, t)
    moon(c, 226, 30, 18, '#ffe4c0', cracked=True)
    # long strata clouds: dusky tops, fire-lit undersides
    for cx, cy, w, s in ((78, 66, 64, 1), (236, 58, 48, 2), (356, 80, 34, 3), (170, 90, 56, 4)):
        r = random.Random(s)
        blobs = [(cx + (k - 3) * w / 4 + r.uniform(-4, 4), cy + r.uniform(-2, 2), w / 3.2 + r.uniform(-3, 3), 3.2 + r.uniform(0, 1.6))
                 for k in range(7)]
        lit = mix((255, 150, 90), (120, 40, 70), max(0, (96 - cy)) / 60)
        _cloud(c, blobs, (70, 30, 66), (96, 48, 86), lit, mix(lit, (70, 30, 66), .5), )
    hs1 = ridge(c, 120, 46, 3, '#5a2a4a', .0125, rim='#8a3a58', fade='#74304a')
    # far keep on the right ridge, windows lit
    kx = 286; ky = min(hs1[kx:kx + 30])
    kc, kd = (64, 30, 62), (48, 22, 48)
    c.rect(kx, ky - 14, kx + 26, ky + 4, kc); c.rect(kx + 26, ky - 14, kx + 26, ky + 4, kd)
    c.rect(kx + 4, ky - 26, kx + 12, ky - 12, kc); c.rect(kx + 12, ky - 26, kx + 12, ky - 12, kd)
    c.poly([(kx + 3, ky - 26), (kx + 8, ky - 35), (kx + 14, ky - 26)], kd)
    for k in range(0, 27, 4):
        c.rect(kx + k, ky - 17, kx + k + 1, ky - 15, kc)
    for wx, wy in ((kx + 7, ky - 22), (kx + 6, ky - 8), (kx + 16, ky - 8), (kx + 21, ky - 3)):
        c.rect(wx, wy, wx + 1, wy + 2, (255, 170, 80)); c.set(wx, wy, (255, 220, 140))
    hs = ridge(c, 132, 34, 7, '#3a1a3a', .0225, rim='#5a2a48')
    # burning valley glow
    glow(c, 80, 138, 110, '#ff7a20', .7, 34); glow(c, 336, 142, 74, '#ff5a10', .5, 24)
    r = random.Random(5)
    for i in range(22):                                             # camp fires dotting the valley
        x = r.randint(2, BW - 4); y = max(hs[x] + 4, r.randint(128, 146))
        glow(c, x, y - 2, 7, '#ffa040', .5)
        c.rect(x - 2, y, x + 2, y, (90, 30, 30))
        _flame(c, x, y - 1, 4 + (t + i) % 3, 1.8, t + i)
    # distant broken tower, rim-lit by the fires on its right
    tx0, tx1 = 38, 63
    bricks(c, tx0, 64, tx1, 145, '#46203c', '#24101e', bw=8, bh=5, seed=11)
    c.poly([(36, 46), (40, 46), (40, 51), (44, 51), (44, 46), (48, 46), (48, 51), (52, 51), (56, 47), (60, 54),
            (66, 56), (66, 64), (36, 64)], (44, 22, 40))
    c.rect(36, 62, 66, 63, (30, 14, 30)); c.rect(36, 60, 66, 61, (78, 40, 62))
    for y in range(64, 146):                                        # cylinder shade + fire rim
        for x in range(tx0, tx1 + 1):
            u = (x - tx0) / (tx1 - tx0)
            if u < .25:
                _tint(c, x, y, (20, 8, 24), .35)
            elif u > .86:
                _tint(c, x, y, (255, 130, 70), .45 if u > .94 else .25)
    for wx, wy, fl in ((49, 78, 0), (53, 106, 1), (45, 126, 0)):
        c.rect(wx, wy, wx + 2, wy + 7, (24, 10, 20))
        c.rect(wx, wy + 1, wx + 1, wy + 7, (255, 150, 60) if not fl or t % 2 else (255, 200, 110))
        c.set(wx, wy + 1, (255, 230, 150))
    for i in range(8):                                              # smoke drifting off the broken crown
        y = 40 - i * 7 - t * 2; x = 56 + i * 4 + math.sin(i * .9 + t * .7) * 3
        rr = 3.4 + i * .9
        ell(c, x, y, rr, rr * .7, (66, 36, 64))
        ell(c, x - rr * .25, y - rr * .2, rr * .6, rr * .4, (84, 48, 78))
    # rampart wall + crenellations
    stone, mort = '#6a6478', '#2a2434'
    bricks(c, 0, 148, 383, 191, stone, mort, bw=28, bh=11, seed=2)
    for x in range(0, BW, 48):
        bricks(c, x, 128, x + 27, 147, stone, mort, bw=14, bh=10, seed=3 + x)
        c.rect(x, 126, x + 27, 127, (176, 166, 184)); c.rect(x, 128, x + 27, 128, (132, 124, 146))
        c.rect(x + 26, 129, x + 27, 147, (52, 44, 64)); c.rect(x, 129, x, 147, (150, 142, 162))
        c.rect(x + 12, 133, x + 15, 143, (20, 14, 26)); c.rect(x + 10, 136, x + 17, 137, (20, 14, 26))   # arrow loop
        c.rect(x + 12, 133, x + 12, 143, (40, 32, 50))
        for k in range(x, x + 28):                                  # warm rim on the merlon caps
            _tint(c, k, 126, (255, 170, 90), max(0, .55 - abs(k - 80) / 300))
            _tint(c, k, 127, (255, 170, 90), max(0, .4 - abs(k - 80) / 300))
    c.rect(0, 146, 383, 147, (150, 140, 160)); c.rect(0, 148, 383, 149, (112, 104, 124)); c.rect(0, 150, 383, 151, (58, 52, 70))
    for k in range(BW):
        _tint(c, k, 146, (255, 170, 90), max(0, .6 - abs(k - 80) / 280))
    for y in range(152, 192):                                       # walkway darkens toward the bottom
        for x in range(BW):
            _tint(c, x, y, (14, 10, 22), (y - 152) / 40 * .45, 6)
    # wall torches (flicker)
    for tx in (92, 300):
        glow(c, tx, 158, 22, '#ffb050', .55)
        c.rect(tx - 1, 162, tx + 1, 172, (70, 46, 34)); c.rect(tx - 1, 162, tx - 1, 172, (110, 76, 50))
        c.rect(tx - 3, 160, tx + 3, 162, (60, 56, 70)); c.rect(tx - 3, 160, tx + 3, 160, (120, 114, 132))
        _flame(c, tx, 159, 9 + (t + tx) % 3, 2.6, t * 1.7 + tx)
    # banner pole + torn banner (waves with t)
    px = 320
    cyl(c, px - 1, 44, px + 2, 148, '#6e4e36')
    c.poly([(px - 2, 28), (px + 3, 28), (px + 6, 42), (px - 5, 42)], (220, 180, 60))
    c.poly([(px - 2, 28), (px, 28), (px - 1, 42), (px - 5, 42)], (255, 226, 130))
    c.poly([(px + 2, 28), (px + 3, 28), (px + 6, 42), (px + 3, 42)], (150, 110, 36))
    c.rect(px - 5, 42, px + 6, 44, (160, 120, 40)); c.rect(px - 5, 42, px + 6, 42, (240, 200, 100))
    reds = [(96, 14, 28), (138, 24, 38), (174, 36, 46), (206, 60, 62), (236, 104, 92)]
    rows = {}
    for i in range(46):
        y = 48 + i; ph = i * .18 + t * 1.5
        w = int(round(math.sin(ph) * 4))
        end = px + 34 + w - (max(0, i - 30) * 2)
        rows[y] = (w, end)
        for x in range(px + 3, end + 1):
            if i > 30 and (x * 7 + i * 3) % 9 == 0 and x > px + 8:
                continue                                            # rips in the tattered hem
            if i > 36 and (x - px) % 11 > 6 and x > px + 6:
                continue                                            # torn fringe
            s = math.sin((x - px - 3) * .21 - ph)
            c.set(x, y, reds[0 if s < -.65 else 1 if s < -.1 else 2 if s < .45 else 3 if s < .85 else 4])
        c.set(px + 3, y, (80, 10, 22)); c.set(end, y, reds[0])
    c.rect(px + 3, 48, px + 36, 48, (230, 190, 80)); c.rect(px + 3, 49, px + 36, 49, (150, 100, 40))
    for k, y in enumerate(range(54, 82)):                           # golden sword emblem, rides the wave
        ox = rows[y][0] // 2 + px + 19
        if y < 58:
            c.rect(ox - 1, y, ox + 1, y, (232, 186, 70)); c.set(ox - 1, y, (255, 236, 150))
        elif y < 60:
            c.rect(ox - 6, y, ox + 6, y, (232, 186, 70) if y == 58 else (170, 120, 40)); c.set(ox - 6, y, (255, 236, 150))
        else:
            c.set(ox, y, (255, 240, 200)); c.set(ox + 1, y, (190, 190, 210)); c.set(ox - 1, y, (230, 230, 240))
            if y > 78:
                c.set(ox - 1, y, reds[2]); c.set(ox + 1, y, reds[2])
    # embers rising
    r = random.Random(9)
    for i in range(110):
        x = r.randint(0, BW - 1) + int(math.sin(t * 1.3 + i) * 4); y = (r.randint(0, BH) - t * 12 - i * 3) % 160
        col = (255, 210, 110) if i % 3 else (255, 130, 50)
        c.set(x, y, col)
        if i % 5 == 0:
            c.set(x + 1, y, (255, 160, 70)); c.set(x, y + 1, (190, 70, 40))
    shadow(c); vignette(c)
    return c


def mystery(t):
    c = new()
    grad(c, 0, 191, ['#06081a', '#0a0c20', '#10142a', '#161a32', '#1a1e38'])
    # tall arched window high in the far wall, moon beams
    ax0, ax1 = 168, 216
    for y in range(6, 64):
        for x in range(ax0, ax1 + 1):
            u = (x - 192) / 24; top = 30 - math.sqrt(max(0, 1 - u * u)) * 24
            if y >= top:
                c.set(x, y, mix((40, 52, 90), (90, 110, 150), max(0, 1 - (y - 6) / 70)))
    for x in range(ax0, ax1 + 1, 12):
        c.rect(x, 6, x + 1, 64, (16, 18, 34))
    for y in range(22, 64, 14):
        c.rect(ax0, y, ax1, y + 1, (16, 18, 34))
    for k in range(int(24 * math.pi * 2)):
        a = k / (24 * 2)
        c.set(192 + math.cos(a) * 24, 30 - abs(math.sin(a)) * 24, (60, 64, 92))
    for i in range(3):                                              # dusty moon beams falling to the right
        for y in range(64, 170):
            x0 = 172 + i * 16 + (y - 64) * .45
            for x in range(int(x0), int(x0 + 6)):
                _tint(c, x, y, (130, 150, 200), .08, 16)
    # shelves on both sides, receding (far drawn first)
    r = random.Random(12)
    book_cols = ['#7a2a3a', '#2a4a7a', '#3a6a4a', '#8a6a2a', '#5a3a6a', '#2a5a6a', '#6a3a24']
    ramps = [ramp(b) for b in book_cols]
    for col in (2, 1, 0):
        for side in (0, 1):
            w = 56 - col * 12; x0 = (col * 48) if side == 0 else (BW - 1 - col * 48 - w)
            top = 8 + col * 12; bot = 168 - col * 12
            dk = col * .25
            fade = lambda p: mix(p, (10, 10, 22), dk)
            c.rect(x0, top, x0 + w, bot, fade((40, 28, 24)))
            c.rect(x0 - 2, top - 4, x0 + w + 2, top, fade((80, 56, 40))); c.rect(x0 - 2, top - 4, x0 + w + 2, top - 4, fade((120, 88, 60)))
            c.rect(x0 - 2, top, x0 + w + 2, top, fade((50, 34, 26)))
            c.rect(x0, top, x0 + 2, bot, fade((70, 50, 36))); c.rect(x0 + w - 2, top, x0 + w, bot, fade((28, 18, 16)))
            for sy in range(top + 8, bot - 8, 24):
                c.rect(x0, sy + 20, x0 + w, sy + 21, fade((100, 72, 50))); c.rect(x0, sy + 22, x0 + w, sy + 23, fade((46, 32, 24)))
                c.rect(x0 + 3, sy, x0 + w - 3, sy + 19, fade((22, 14, 14)))
                bx = x0 + 3
                while bx < x0 + w - 3:
                    bw = r.choice((3, 4, 4, 5, 6)); bc = ramps[r.randrange(len(ramps))]
                    h = r.randint(13, 18)
                    if r.random() < .07:
                        bx += bw; continue                          # gap on the shelf
                    bw = min(bw, x0 + w - 3 - bx)
                    if bw < 2:
                        break
                    lean = r.random() < .06 and bw >= 4
                    y0 = sy + 20 - h
                    c.rect(bx, y0, bx + bw - 1, sy + 19, fade(bc[2]))
                    c.rect(bx, y0, bx, sy + 19, fade(bc[3])); c.rect(bx + bw - 1, y0, bx + bw - 1, sy + 19, fade(bc[1]))
                    c.rect(bx, y0, bx + bw - 1, y0, fade(bc[4]))
                    if bw > 3:
                        c.rect(bx + 1, y0 + 3, bx + bw - 2, y0 + 3, fade((210, 180, 100)))
                        c.rect(bx + 1, sy + 15, bx + bw - 2, sy + 15, fade((190, 160, 90)))
                        c.rect(bx + 1, y0 + 6, bx + bw - 2, y0 + 8, fade(bc[1]))
                    if lean:
                        c.set(bx + bw - 1, y0, fade((22, 14, 14)))
                    bx += bw
    # spiral stair in the distance
    steps = []
    for i in range(23):                                             # stops below the window: no tangle with the mullions
        a = i * .45
        steps.append((192 + math.cos(a) * 24, 140 - i * 3, math.sin(a)))
    for x, y, s in steps:
        if s < 0:
            c.rect(x - 6, y, x + 6, y, (54, 50, 74)); c.rect(x - 6, y + 1, x + 6, y + 2, (34, 30, 50))
    cyl(c, 187, 70, 196, 146, None, rp=[(26, 24, 40), (40, 36, 60), (56, 52, 80), (74, 68, 104), (96, 90, 130)])
    # top landing (round platform with a lit rim) the stair climbs to
    ell(c, 192, 72, 30, 5, (34, 30, 50)); ell(c, 192, 70, 30, 4, (74, 68, 100)); ell(c, 192, 69, 28, 3, (96, 90, 128))
    c.rect(163, 70, 221, 70, (110, 102, 140))
    for px_ in range(164, 222, 6):                                  # landing balusters
        c.rect(px_, 60, px_, 68, (66, 60, 88))
    c.rect(162, 59, 222, 59, (130, 120, 164)); c.rect(162, 60, 222, 60, (60, 54, 82))
    for x, y, s in steps:
        if s >= 0:
            c.rect(x - 6, y, x + 6, y, (110, 102, 140)); c.rect(x - 6, y + 1, x + 6, y + 1, (84, 78, 112)); c.rect(x - 6, y + 2, x + 6, y + 2, (46, 42, 64))
            side = 6 * (1 if x > 192 else -1)
            c.rect(x + side, y - 10, x + side, y - 1, (66, 60, 88))
    for (x0, y0, s0), (x1, y1, s1) in zip(steps, steps[1:]):
        if s0 >= 0 and s1 >= 0:
            c.line(x0 + (6 if x0 > 192 else -6), y0 - 10, x1 + (6 if x1 > 192 else -6), y1 - 10, (130, 120, 164))
    # floating lanterns (bob)
    for i, (lx, ly) in enumerate(((120, 40), (256, 32), (160, 80), (232, 72), (88, 112), (296, 104))):
        y = ly + 3 * ((t + i) % 4 in (1, 2))
        glow(c, lx + 3, y + 6, 30, '#ffcf5a', .55)
        lamp = [(170, 110, 50), (220, 160, 70), (255, 210, 110), (255, 232, 160), (255, 248, 210)]
        box(c, lx, y, lx + 6, y + 10, None, rp=lamp)
        c.rect(lx + 2, y + 2, lx + 3, y + 8, lamp[4])
        c.rect(lx - 1, y - 2, lx + 7, y - 1, (90, 70, 40)); c.rect(lx - 1, y + 11, lx + 7, y + 12, (90, 70, 40))
        c.rect(lx + 3, y - 4, lx + 3, y - 3, (90, 70, 40))
        c.rect(lx + 3, y + 13, lx + 3, y + 14 + (t + i) % 2, (200, 80, 50))
    # fog bands (translucent, drifting)
    for y in range(136, 192):
        for x in range(BW):
            if (x + t * 8 + y * 3) % 56 < 26 + (y - 136) // 2 + math.sin(x * .05 + y * .1) * 6:
                _tint(c, x, y, (90, 110, 130), .2 + (y - 136) * .004, 16)
    # floor reflection line
    c.line(0, 176, 383, 176, (40, 46, 70)); c.line(0, 177, 383, 177, (30, 34, 54)); c.line(0, 178, 383, 178, (24, 28, 46))
    # drifting pages (folded sheets with a line of text)
    for i in range(30):
        x = (r.randint(0, BW) + t * 8) % BW; y = (r.randint(0, 160) - t * 8) % 176
        flip = (i + t) % 2
        if flip:
            c.rect(x, y, x + 5, y + 1, (232, 224, 204)); c.rect(x, y + 2, x + 4, y + 2, (182, 172, 152))
            c.rect(x + 1, y, x + 3, y, (150, 140, 124))
        else:
            c.rect(x, y, x + 2, y + 3, (232, 224, 204)); c.rect(x + 3, y + 1, x + 4, y + 3, (190, 180, 160))
            c.set(x + 1, y + 1, (150, 140, 124))
    shadow(c); vignette(c, .8)
    return c


_PINK = [(196, 104, 146), (226, 132, 170), (250, 168, 196), (255, 202, 220), (255, 234, 242)]


def _blossom(c, cx, cy, s, seed):
    """Cherry-blossom cloud: lit clumps (pink ramp), a few dark gaps between them, single florets on the rim."""
    r = random.Random(seed)
    blobs = [(cx, cy, s * .55)]
    for k in range(10):
        a = k / 10 * 2 * math.pi + r.random() * .4
        blobs.append((cx + math.cos(a) * s * .72, cy + math.sin(a) * s * .46, s * (.26 + .12 * r.random())))
    for bx, by, br in sorted(blobs, key=lambda b: b[1]):
        ell(c, bx + 1.5, by + 2, br, br * .74, _PINK[0])
    for bx, by, br in sorted(blobs, key=lambda b: b[1]):
        sphere(c, bx, by, br, br * .72, None, rp=_PINK[1:] + [_PINK[4]])
    for k in range(int(s * 2.2)):
        a = r.random() * 2 * math.pi; d = s * (.75 + r.random() * .25)
        x, y = cx + math.cos(a) * d * 1.05, cy + math.sin(a) * d * .7
        c.set(x, y, _PINK[3]); c.set(x + 1, y, _PINK[2]); c.set(x, y + 1, _PINK[1])


def _flower(c, x, y, col, ctr=(255, 220, 110)):
    rp = ramp(col)
    c.set(x, y - 1, rp[3]); c.set(x - 1, y, rp[3]); c.set(x + 1, y, rp[2]); c.set(x, y + 1, rp[1])
    c.set(x, y, ctr); c.set(x, y + 2, (70, 130, 70))


def romance(t):
    c = new()
    grad(c, 0, 142, ['#ffd6b8', '#ffccc0', '#ffc0c8', '#f2bcd8', '#e6b8e6', '#ccb0e8', '#b8a8e8'])
    glow(c, 240, 54, 96, '#fff4d8', .6)
    sphere(c, 240, 54, 11, 11, '#fff2d0', rp=[(255, 236, 200), (255, 242, 214), (255, 248, 228), (255, 252, 240), (255, 255, 250)])
    # puffy cumulus, lit from the upper-left, lavender shade underneath
    for cx, cy, rx, s in ((72, 32, 30, 1), (112, 42, 20, 2), (284, 22, 26, 3), (318, 34, 18, 4), (196, 14, 14, 5)):
        cx += (t % 2) * 2
        r = random.Random(s)
        blobs = [(cx + r.uniform(-rx, rx) * .8, cy + r.uniform(-2, 3), rx * r.uniform(.35, .55), rx * r.uniform(.22, .32)) for _ in range(6)]
        blobs.append((cx, cy + 3, rx, rx * .2))
        _cloud(c, blobs, (255, 236, 240), (255, 250, 250), (214, 184, 218), (236, 208, 230), (255, 244, 246))
    ridge(c, 124, 16, 21, '#c8aedc', .015, rim='#dcc6ea', fade='#d2b8e2')
    hs = ridge(c, 133, 10, 4, '#4e8e60', .03, rim='#8ac08a')
    for x in range(3, BW, 11):                                      # hedge leaf clumps
        sphere(c, x, hs[x] + 5, 7, 5, '#5a9a6a', cond=lambda xx, yy: yy > hs[min(BW - 1, max(0, xx))] - 3)
    # lawn: banded greens, grass blades, little flowers
    grad(c, 144, 191, ['#8ccc86', '#7ac07a', '#5aa060', '#3a7a4a'], sub=2)
    r = random.Random(41)
    for i in range(300):
        x, y = r.randint(0, BW - 1), r.randint(146, 191)
        g = (156, 214, 140) if y < 168 else (112, 182, 110)
        c.set(x, y, g); c.set(x + 1, y - 1, mix(g, (60, 120, 70), .4)); c.set(x - 1, y - 1, mix(g, (255, 255, 220), .2))
    for i in range(46):
        x, y = r.randint(0, BW - 1), r.randint(148, 188)
        _flower(c, x, y, ((255, 244, 250), (255, 210, 120), (250, 160, 206), (200, 170, 255))[i % 4])
    # flagstone path in perspective
    rows = [148, 152, 157, 163, 171, 180, 192]
    tones = [(226, 212, 200), (214, 200, 192), (236, 224, 214), (220, 206, 204)]
    for y in range(148, 192):
        w = 12 + (y - 148) * 1.5
        ri = max(i for i in range(len(rows) - 1) if rows[i] <= y)
        for x in range(int(192 - w), int(192 + w) + 1):
            u = (x - 192) / w * 3 + ri * .5
            si = math.floor(u)
            edge = (u - si) * w / 3
            if y == rows[ri] or edge < 1.2:
                col = (176, 160, 160)
            elif y == rows[ri] + 1 or edge < 2.4:
                col = (246, 238, 230)
            elif y == rows[ri + 1] - 1:
                col = (196, 182, 180)
            else:
                col = tones[(si * 7 + ri * 3) % 4]
                if ((x * 31 + y * 17) % 53) == 0:
                    col = (200, 186, 182)
            c.set(x, y, col)
        c.set(int(192 - w) - 1, y, (80, 140, 84)); c.set(int(192 + w) + 1, y, (80, 140, 84))
    # gazebo (left)
    gx = 22
    wh = [(170, 156, 192), (206, 196, 222), (236, 232, 244), (250, 248, 252), (255, 255, 255)]
    for x in range(gx, gx + 78):                                    # shaded interior
        for y in range(90, 138):
            _tint(c, x, y, (140, 120, 176), .3)
    c.rect(gx - 4, 136, gx + 82, 145, wh[2]); c.rect(gx - 4, 136, gx + 82, 136, wh[4])
    c.rect(gx - 4, 137, gx + 82, 137, wh[3]); c.rect(gx - 4, 145, gx + 82, 145, wh[0])
    c.rect(gx - 8, 142, gx + 86, 145, wh[1]); c.rect(gx - 8, 142, gx + 86, 142, wh[3])
    for px_ in (gx + 4, gx + 34, gx + 66):
        cyl(c, px_, 92, px_ + 7, 136, None, rp=wh)
        box(c, px_ - 2, 90, px_ + 9, 93, None, rp=wh); box(c, px_ - 2, 131, px_ + 9, 135, None, rp=wh)
    c.rect(gx, 114, gx + 75, 115, wh[3]); c.rect(gx, 116, gx + 75, 116, wh[0])
    c.rect(gx, 128, gx + 75, 129, wh[2]); c.rect(gx, 130, gx + 75, 130, wh[0])
    for x in range(gx + 2, gx + 75, 5):                             # turned balusters
        if not any(px_ - 1 <= x <= px_ + 8 for px_ in (gx + 4, gx + 34, gx + 66)):
            c.rect(x, 117, x + 1, 127, wh[2]); c.rect(x + 1, 117, x + 1, 127, wh[1])
            c.rect(x - 1, 121, x + 2, 123, wh[3]); c.set(x + 2, 122, wh[1])
    # domed roof with ribs
    for y in range(52, 90):
        f = (y - 52) / 38
        hw = 46 * math.sin(min(1, f * 1.15) * math.pi / 2) ** .8
        for x in range(int(gx + 38 - hw), int(gx + 38 + hw) + 1):
            u = (x - (gx + 38 - hw)) / max(1, 2 * hw)
            tone = wh[4] if u < .22 else wh[3] if u < .5 else wh[2] if u < .78 else wh[1]
            rib = int((x - gx - 38) / max(1, hw) * 3.5 + 10) != int((x + 1 - gx - 38) / max(1, hw) * 3.5 + 10)
            c.set(x, y, mix(tone, wh[0], .45) if rib else tone)
    c.rect(gx - 10, 88, gx + 86, 90, wh[3]); c.rect(gx - 10, 88, gx + 86, 88, wh[4]); c.rect(gx - 10, 91, gx + 86, 91, wh[0])
    for x in range(gx - 9, gx + 86, 6):                             # scalloped valance
        ell(c, x + 3, 92, 3, 2.2, wh[2], cond=lambda xx, yy: yy >= 92)
        c.set(x + 3, 94, wh[0])
    c.rect(gx + 37, 40, gx + 39, 52, wh[1]); c.rect(gx + 37, 40, gx + 37, 52, wh[3])
    sphere(c, gx + 38, 38, 3, 3, '#ffd070')
    for post in (gx + 4, gx + 74):                                  # climbing roses on the outer posts
        for y in range(92, 136):
            x = post + int(math.sin(y * .45 + post) * 2.2)
            c.set(x, y, (60, 120, 72)); c.set(x + 1, y, (90, 150, 90))
            if y % 6 == 0:
                c.set(x - 1, y, (90, 160, 90)); c.set(x - 2, y - 1, (70, 140, 80))
            if y % 7 == 3:
                c.rect(x + 1, y - 1, x + 2, y, (230, 80, 120)); c.set(x + 1, y - 1, (255, 160, 190)); c.set(x + 2, y + 1, (180, 50, 90))
    # cherry trees
    for tx, ty, s, seed in ((264, 72, 24, 1), (338, 46, 44, 2), (6, 22, 28, 3)):
        bark = [(70, 40, 52), (100, 62, 66), (128, 84, 82), (156, 110, 100), (186, 140, 124)]
        cyl(c, tx - 4, ty, tx + 4, 148, None, rp=bark)
        for y in range(ty + 6, 146, 9):
            c.set(tx + 1, y, bark[0]); c.set(tx, y + 1, bark[1]); c.set(tx - 2, y + 4, bark[3])
        ell(c, tx, 148, 9, 2.5, bark[1], cond=lambda x, y: y >= 147)
        for dx, dy in ((-s * .7, 12), (s * .7, 8), (-s * .2, -s * .3)):
            c.line(tx, ty + 18, tx + dx, ty + dy, bark[1], thick=3); c.line(tx, ty + 17, tx + dx, ty + dy - 1, bark[3])
        for k, (dx, dy, rr) in enumerate(((0, 0, s), (-s * .72, 10, s * .7), (s * .72, 8, s * .74), (0, -s * .55, s * .62))):
            _blossom(c, tx + dx, ty + dy, rr, seed * 10 + k)
    # fountain
    fx_, fy = 300, 156
    stone = [(150, 140, 168), (184, 176, 198), (214, 208, 226), (234, 230, 242), (250, 248, 255)]
    ell(c, fx_, fy + 13, 34, 8, stone[1]); ell(c, fx_, fy + 11, 34, 7.5, stone[3]); ell(c, fx_, fy + 11, 31, 6, stone[1])
    ell(c, fx_, fy + 12, 30, 5, (130, 180, 226)); ell(c, fx_ - 6, fy + 11, 18, 2.5, (160, 204, 236))
    c.rect(fx_ - 34, fy + 13, fx_ + 34, fy + 13, stone[3])
    for y in range(fy + 13, fy + 21):
        hw = 34 * math.sqrt(max(0, 1 - ((y - fy - 13) / 8.5) ** 2) * .2 + .8)
        for x in range(int(fx_ - 34), int(fx_ + 35)):
            u = (x - fx_ + 34) / 68
            c.set(x, y, stone[3] if u < .25 else stone[2] if u < .6 else stone[1] if u < .9 else stone[0])
    for k in range(7):                                              # ripples
        x = fx_ - 24 + ((k * 7 + t * 3) % 48)
        c.rect(x, fy + 12 + k % 2, x + 3, fy + 12 + k % 2, (214, 238, 252))
    cyl(c, fx_ - 4, fy - 16, fx_ + 4, fy + 10, None, rp=stone)
    ell(c, fx_, fy - 16, 14, 3.6, stone[3]); ell(c, fx_, fy - 15, 14, 3, stone[1], cond=lambda x, y: y > fy - 15)
    ell(c, fx_, fy - 17, 11, 2, (150, 198, 234)); c.rect(fx_ - 9, fy - 17, fx_ - 4, fy - 17, (210, 236, 252))
    jet = 10 + (t % 2) * 4
    c.rect(fx_ - 1, fy - 18 - jet, fx_, fy - 18, (226, 244, 255)); c.rect(fx_ + 1, fy - 18 - jet + 2, fx_ + 1, fy - 18, (170, 214, 245))
    for i, dx in enumerate((-13, -10, -6, 6, 10, 13)):              # falling droplets, two phases
        for ph in (0, 1):
            y = fy - 18 + abs(dx) * .9 + ((t + i + ph * 2) % 4) * 4
            c.set(fx_ + dx * (1 + ph * .2), y, (196, 232, 255))
    # butterfly flitting near the gazebo
    bx, by = ((112, 120), (118, 114), (126, 118), (120, 124))[t]
    wing = (255, 200, 90) if t % 2 else (255, 230, 150)
    c.rect(bx, by, bx, by + 2, (70, 50, 60))
    if t % 2:
        c.rect(bx - 3, by - 1, bx - 1, by + 1, wing); c.rect(bx + 1, by - 1, bx + 3, by + 1, wing)
        c.set(bx - 2, by + 2, (240, 150, 60)); c.set(bx + 2, by + 2, (240, 150, 60))
    else:
        c.rect(bx - 1, by - 3, bx - 1, by + 1, wing); c.rect(bx + 1, by - 3, bx + 1, by + 1, wing)
    # petals drifting
    r = random.Random(4)
    for i in range(110):
        x = (r.randint(0, BW) + t * 8 + i) % BW; y = (r.randint(0, BH) + t * 8) % BH
        c.set(x, y, _PINK[3]); c.set(x + 1, y, _PINK[2])
        if i % 3 == 0:
            c.set(x + 1, y + 1, _PINK[1])
    shadow(c, k=.3); vignette(c, .3)
    return c


def _pine(c, x, y, h, dark, lit):
    """Layered pine silhouette standing on (x, y): 3-4 drooping tiers, lit left edge."""
    tiers = max(2, h // 5)
    for k in range(tiers):
        ty = y - h + k * h / (tiers + .5)
        tw = 1.5 + (k + 1) * h / tiers * .42
        th = h / tiers + 2
        for j in range(int(th) + 1):
            hw = tw * (j / th) ** .9
            yy = ty + j
            c.rect(x - hw, yy, x + hw, yy, dark)
            c.set(x - hw, yy, lit)
    c.rect(x, y - 2, x, y, mix(dark, (0, 0, 0), .3))


def wuxia(t):
    c = new()
    grad(c, 0, 126, ['#0a0e22', '#10162e', '#141c3a', '#1c2650', '#22305a', '#2e3c66', '#3a4a70'])
    stars(c, 150, 2, 70, t)
    moon(c, 272, 36, 24, '#f2f0e0', bg=(18, 24, 48))
    for cx, cy, w, s in ((300, 50, 40, 6), (90, 30, 56, 7)):         # thin moonlit cloud wisps
        r = random.Random(s)
        blobs = [(cx + (k - 2) * w / 3 + r.uniform(-3, 3), cy + r.uniform(-1, 1), w / 3, 2.4 + r.uniform(0, 1)) for k in range(5)]
        _cloud(c, blobs, (44, 56, 92), (120, 130, 164), (30, 40, 72), (38, 48, 82))
    ridge(c, 84, 36, 21, '#4a5a7e', .015, bottom=140, fade='#56668a', octaves=3)
    ridge(c, 100, 60, 11, '#34425f', .01125, fade='#46567a', rim='#7080aa', octaves=3)
    hs = ridge(c, 124, 40, 13, '#232c46', .0175, fade='#323e5e', rim='#46557e', octaves=3)
    r = random.Random(17)
    for x in sorted(r.sample(range(8, BW - 8), 30)):                 # pines on the near ridge
        _pine(c, x, hs[x] + 2, r.randint(9, 16), (22, 28, 50), (52, 64, 98))
    # mist bands (drift): soft-edged, wavy gaps
    for y0, k in ((102, .34), (120, .3), (136, .24)):
        for y in range(y0 - 5, y0 + 6):
            w = k * max(0, 1 - abs(y - y0) / 5.5)
            for x in range(BW):
                if (x + t * 8 + y0 * 5) % 120 < 78 + math.sin(x * .045 + y0) * 18 - abs(y - y0) * 5:
                    _tint(c, x, y, (170, 190, 215), w, 10)
    # sect gate far away with lanterns
    gx = 88
    red = [(70, 18, 22), (104, 30, 30), (134, 42, 36), (170, 64, 48), (204, 104, 70)]
    for px_ in (gx + 4, gx + 50):
        cyl(c, px_, 84, px_ + 7, 120, None, rp=red)
        c.rect(px_ - 2, 118, px_ + 9, 121, (60, 62, 76)); c.rect(px_ - 2, 118, px_ + 9, 118, (96, 98, 116))
    box(c, gx, 84, gx + 61, 89, None, rp=red); box(c, gx + 2, 94, gx + 59, 96, None, rp=red)
    c.rect(gx - 6, 78, gx + 67, 83, (54, 30, 34)); c.rect(gx - 6, 78, gx + 67, 78, (90, 50, 50))
    roof = [(28, 24, 40), (40, 36, 56), (56, 54, 78), (80, 80, 108), (110, 112, 140)]
    for y in range(66, 79):                                         # curved roof with upturned eaves
        f = (y - 66) / 12
        hw = 30 + f * 12 + (f ** 3) * 6
        for x in range(int(gx + 31 - hw), int(gx + 31 + hw) + 1):
            tone = roof[1] if (x - gx) % 4 == 0 else roof[2]
            if y == 66:
                tone = roof[3]
            elif y == 78:
                tone = roof[0]
            c.set(x, y, tone)
    c.rect(gx - 2, 64, gx + 64, 65, roof[3]); c.rect(gx - 2, 64, gx + 64, 64, roof[4])
    for d in (-1, 1):                                               # flying eave tips + ridge ornaments
        ex = gx + 31 + d * 44
        c.line(ex, 78, ex + d * 6, 71, roof[1], thick=2); c.set(ex + d * 7, 70, roof[4])
        c.rect(gx + 31 + d * 32, 60, gx + 31 + d * 34, 64, roof[2]); c.set(gx + 31 + d * 34, 59, roof[4])
    c.rect(gx + 24, 87, gx + 37, 97, (40, 22, 22)); c.rect(gx + 25, 88, gx + 36, 96, (196, 156, 70))
    c.rect(gx + 25, 88, gx + 36, 88, (240, 206, 120))
    for k in range(3):
        c.rect(gx + 28 + k * 3, 90, gx + 29 + k * 3, 94, (70, 36, 24))
    for x in range(gx - 8, gx + 70):
        c.set(x, 121, (60, 64, 80)); c.set(x + 1, 122, (44, 48, 62))
    for lx in (gx + 17, gx + 42):
        glow(c, lx + 2, 103, 18, '#ff6040', .55)
        c.rect(lx + 2, 96, lx + 2, 98, (40, 22, 22))
        sphere(c, lx + 2, 103, 4.5, 5.5, '#e03c32')
        c.rect(lx - 1, 98, lx + 5, 98, (60, 30, 24)); c.rect(lx - 1, 108, lx + 5, 108, (60, 30, 24))
        c.rect(lx + 2, 109, lx + 2, 112 + (t % 2), (220, 170, 70))
    # ground + stone path
    grad(c, 144, 191, ['#2a3a3a', '#22302f', '#1e2a2c', '#141c1e'], sub=2)
    for y in range(148, 192):
        w = 8 + (y - 148) * 1.2
        band = int(math.log(y - 140) * 6)
        for x in range(int(192 - w), int(192 + w) + 1):
            col = (72, 78, 88) if band % 2 else (60, 66, 76)
            u = (x - 192) / w * 2 + band * .5 + 4
            if y == 148 or int(math.log(y - 141) * 6) != band:
                col = (36, 42, 50)
            elif int(u) != int((x - 191) / w * 2 + band * .5 + 4):
                col = (36, 42, 50)
            elif int(math.log(y - 139) * 6) != band or int(u) != int((x - 193) / w * 2 + band * .5 + 4):
                col = (92, 100, 110)                                # lit lip of each slab
            c.set(x, y, col)
        c.set(int(192 - w) - 1, y, (46, 70, 58)); c.set(int(192 + w) + 1, y, (46, 70, 58))
    r = random.Random(23)
    for i in range(140):
        x, y = r.randint(0, BW - 1), r.randint(148, 191)
        if abs(x - 192) > 10 + (y - 148) * 1.2 + 2:
            c.set(x, y, (58, 90, 70)); c.set(x + 1, y - 1, (42, 68, 54)); c.set(x - 1, y - 2, (74, 110, 84))
    # bamboo stalks (sway), node rings, leaf sprays
    stalks = ((288, '#2e5a3a', 6), (10, '#4a8a5a', 8), (34, '#3a7a4a', 8), (58, '#5a9a62', 8),
              (314, '#4a8a5a', 8), (340, '#3a7a4a', 8), (364, '#5a9a62', 8))
    for i, (bx, col, wd) in enumerate(stalks):
        rp = ramp(col)
        sway = math.sin(t * math.pi / 2 + i) * 3
        for y in range(BH):
            xi = int(round(bx + sway * (1 - y / BH) ** 1.5))
            for k in range(wd):
                u = k / (wd - 1)
                c.set(xi + k, y, rp[0] if k == wd - 1 else rp[4] if k == 1 else rp[3] if u < .4 else rp[2] if u < .75 else rp[1])
            c.set(xi, y, rp[1])
            ny = (y + i * 9) % 36
            if ny == 0:
                c.rect(xi - 1, y, xi + wd, y, rp[0]); c.rect(xi, y - 1, xi + wd - 1, y - 1, rp[4])
                c.rect(xi, y + 1, xi + wd - 1, y + 1, rp[1])
            if ny == 12 and i % 2 == 0:
                for L, dy, cl in ((24, -.3, 3), (18, .02, 2), (14, .25, 1)):
                    _leaf(c, xi + wd, y + (cl == 1), 1, dy, L, rp[cl + 1], rp[cl - 1], mid=rp[cl])
            if (y + i * 13) % 52 == 20 and i % 2:
                for L, dy, cl in ((22, -.3, 3), (16, .05, 2)):
                    _leaf(c, xi - 1, y, -1, dy, L, rp[cl + 1], rp[cl - 1], mid=rp[cl])
    # fireflies (blink)
    r = random.Random(31)
    for i in range(14):
        x, y = r.randint(70, 360), r.randint(110, 170)
        if (i + t) % 3:
            continue
        glow(c, x, y, 5, '#d8ff90', .6)
        c.set(x, y, (240, 255, 190))
    # falling leaves
    r = random.Random(8)
    for i in range(46):
        x = (r.randint(0, BW) - t * 8) % BW; y = (r.randint(0, BH) + t * 8) % BH
        lc = ((132, 190, 104), (96, 150, 84), (180, 200, 110))[i % 3]
        c.set(x, y, lc); c.set(x + 1, y + (1 if (i + t) % 2 else -1), mix(lc, (30, 50, 30), .4)); c.set(x - 1, y, mix(lc, (255, 255, 220), .3))
    shadow(c); vignette(c)
    return c


_ROMAN = {'I': ['1', '1', '1', '1', '1'], 'V': ['101', '101', '101', '101', '010'], 'X': ['101', '101', '010', '101', '101']}


def _roman(c, x, y, n, col, shade):
    s = ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI', 'XII'][n - 1]
    w = sum(len(_ROMAN[ch][0]) + 1 for ch in s) - 1
    ox = int(round(x - w / 2)); oy = int(round(y - 2))
    for ch in s:
        g = _ROMAN[ch]
        for gy, row in enumerate(g):
            for gx, b in enumerate(row):
                if b == '1':
                    c.set(ox + gx + 1, oy + gy + 1, shade); c.set(ox + gx, oy + gy, col)
        ox += len(g[0]) + 1


def regression(t):
    c = new()
    grad(c, 0, 142, ['#22242e', '#2a2c38', '#363844', '#40434f', '#4e505a', '#5a5c66', '#6e6e74'])
    # giant golden dial in the sky (hands run backward)
    cx, cy, R = 192, 72, 70
    glow(c, cx, cy, 104, '#ffd060', .25)
    gold = [(120, 86, 30), (170, 130, 40), (214, 172, 58), (240, 204, 96), (255, 236, 160)]
    for y in range(int(cy - R) - 2, int(cy + R) + 3):               # translucent chapter ring + inner disc wash
        for x in range(cx - R - 2, cx + R + 3):
            d = math.hypot(x - cx, (y - cy) / .9)
            if R - 15 <= d <= R - 2:
                _tint(c, x, y, (232, 192, 64), .2)
            elif d < R - 15:
                _tint(c, x, y, (232, 192, 64), .06, 16)
    for i in range(1440):
        a = 2 * math.pi * i / 1440
        ca, sa = math.cos(a), math.sin(a)
        lit = (ca + sa) < -.3                                        # upper-left arc catches the light
        for rr, col in ((R + 2, gold[1]), (R + 1, gold[4] if lit else gold[3]), (R, gold[2]), (R - 1, gold[1]),
                        (R - 15, gold[1]), (R - 16, gold[3] if lit else gold[2])):
            c.set(cx + ca * rr, cy + sa * rr * .9, col)
    for k in range(60):
        a = 2 * math.pi * k / 60
        L = R - 11 if k % 5 == 0 else R - 6
        c.line(cx + math.cos(a) * L, cy + math.sin(a) * L * .9, cx + math.cos(a) * (R - 3), cy + math.sin(a) * (R - 3) * .9,
               gold[4] if k % 5 == 0 else gold[2], thick=2 if k % 5 == 0 else 1)
    for k in range(12):                                             # roman numerals
        a = 2 * math.pi * k / 12 - math.pi / 2
        _roman(c, cx + math.cos(a) * (R - 24), cy + math.sin(a) * (R - 24) * .9, k or 12, gold[3], gold[0])
    for rr in (R - 34, R - 36):                                     # inner engraved ring
        for i in range(720):
            a = 2 * math.pi * i / 720
            c.set(cx + math.cos(a) * rr, cy + math.sin(a) * rr * .9, gold[1] if rr == R - 34 else gold[3])
    ang = -t * 25
    for L, col, off, th in ((R - 14, gold[4], -60, 2), (R - 34, gold[3], 120, 4)):
        a = math.radians(ang * (3 if off < 0 else 1) - 90 + off)
        ex, ey = cx + math.cos(a) * L, cy + math.sin(a) * L * .9
        c.line(cx + 1, cy + 1, ex + 1, ey + 1, gold[0], thick=th)
        c.line(cx, cy, ex, ey, col, thick=th)
        bx, by = cx - math.cos(a) * 10, cy - math.sin(a) * 9          # counterweight tail
        c.line(cx, cy, bx, by, gold[2], thick=th)
    sphere(c, cx, cy, 5, 4.6, None, rp=gold); c.set(cx - 2, cy - 2, (255, 250, 220))
    # frozen birds mid-wingbeat
    for bx, by, s in ((70, 36, 1), (88, 46, 0), (58, 52, 0)):
        pts = ((0, 2), (1, 1), (2, 0), (3, 0), (4, 1), (5, 2), (6, 1), (7, 0), (8, 0), (9, 1), (10, 2)) if s else \
              ((0, 0), (1, 1), (2, 1), (3, 2), (4, 2), (5, 2), (6, 1), (7, 1), (8, 0))
        for (x, y) in pts:
            c.set(bx + x, by + y, (36, 38, 48)); c.set(bx + x, by + y + 1, (52, 54, 66))
    # far skyline (hazy) then near skyline
    r = random.Random(13)
    x = -6
    while x < BW:
        w = r.randint(24, 46); h = r.randint(48, 92)
        c.rect(x, 152 - h, x + w, 160, (78, 80, 90)); c.rect(x, 152 - h, x, 160, (90, 92, 102))
        window_grid(c, x + 4, 158 - h, x + w - 4, 152, '#8c8c80', '#6c6e7a', x + 7, .15, w=2, h=3, gx=6, gy=9, t=t)
        x += w + 2
    r = random.Random(3)
    x = 0
    stone = [(40, 42, 52), (52, 54, 66), (62, 64, 76), (80, 82, 96), (100, 102, 116)]
    while x < BW:
        w = r.randint(22, 40); h = r.randint(32, 80)
        top = 144 - h
        c.rect(x, top, x + w, 160, stone[2])
        c.rect(x, top, x + 1, 160, stone[3]); c.rect(x + w - 1, top, x + w, 160, stone[1])
        c.rect(x - 1, top, x + w + 1, top + 1, stone[4]); c.rect(x, top + 2, x + w, top + 2, stone[0])
        for yy in range(top + 14, 156, 14):
            c.rect(x + 1, yy, x + w - 1, yy, stone[1])
        kind = r.randint(0, 3)
        if kind == 0:                                               # water tower
            wx = x + 5
            c.rect(wx, top - 13, wx + 11, top - 5, (70, 60, 56)); c.rect(wx, top - 13, wx + 1, top - 5, (96, 84, 76))
            c.poly([(wx - 1, top - 13), (wx + 6, top - 18), (wx + 13, top - 13)], (60, 52, 50))
            for k in (1, 10):
                c.rect(wx + k, top - 4, wx + k, top - 1, (46, 42, 44))
            c.line(wx + 1, top - 4, wx + 10, top - 1, (46, 42, 44))
        elif kind == 1:                                             # antenna
            ax = x + w // 2
            c.rect(ax, top - 18, ax, top - 1, (90, 92, 104)); c.rect(ax - 3, top - 12, ax + 3, top - 12, (90, 92, 104))
            c.set(ax, top - 19, (220, 70, 60)); c.set(ax, top - 20, (255, 140, 120))
        elif kind == 2:                                             # stepped crown
            c.rect(x + 4, top - 6, x + w - 4, top - 1, stone[2]); c.rect(x + 4, top - 6, x + w - 4, top - 6, stone[4])
            c.rect(x + 8, top - 10, x + w - 8, top - 7, stone[2]); c.rect(x + 8, top - 10, x + w - 8, top - 10, stone[4])
        window_grid(c, x + 4, top + 7, x + w - 4, 154, '#9a9670', '#40424e', x, .25, w=4, h=4, gx=8, gy=10, t=t)
        x += w + 3
    # clock tower
    tx0, tx1 = 312, 352
    bricks(c, tx0, 32, tx1, 160, '#3c3c4a', '#22222c', bw=10, bh=5, seed=7)
    for y in range(32, 161):
        for x in range(tx0, tx1 + 1):
            u = (x - tx0) / (tx1 - tx0)
            if u < .1:
                _tint(c, x, y, (120, 120, 140), .3)
            elif u > .82:
                _tint(c, x, y, (10, 10, 16), .45)
    c.rect(tx1, 32, tx1, 160, (22, 22, 28))
    c.poly([(308, 32), (332, 4), (356, 32)], (40, 40, 50)); c.poly([(308, 32), (332, 4), (332, 32)], (56, 56, 68))
    for y in range(10, 32, 4):
        c.line(332 - (y - 4) * .86, y, 332 + (y - 4) * .86, y, (30, 30, 38))
    c.line(309, 32, 331, 5, (80, 80, 96))
    c.rect(331, 0, 332, 4, (170, 140, 70)); c.set(331, 0, (240, 210, 120))
    for y in (32, 76, 104):
        c.rect(308, y, 356, y + 2, (74, 74, 88)); c.rect(308, y, 356, y, (110, 110, 126)); c.rect(308, y + 3, 356, y + 3, (24, 24, 32))
    face = [(84, 76, 60), (150, 140, 116), (206, 198, 172), (232, 226, 204), (248, 244, 228)]
    ell(c, 332, 56, 17, 17, (120, 100, 60)); ell(c, 332, 56, 16, 16, (196, 160, 76)); ell(c, 332, 56, 15, 15, (90, 74, 44))
    sphere(c, 332, 56, 14, 14, None, rp=face)
    for k in range(12):
        a = 2 * math.pi * k / 12
        c.line(332 + math.cos(a) * 10, 56 + math.sin(a) * 10, 332 + math.cos(a) * 13, 56 + math.sin(a) * 13, (70, 60, 50))
    c.line(332, 56, 332, 46, (30, 30, 40), thick=2); c.line(332, 56, 338 - (t % 2) * 12, 62, (30, 30, 40), thick=2)
    c.line(320, 70, 338, 42, (20, 20, 26)); c.line(321, 70, 339, 42, (250, 246, 230))     # crack (lit lip)
    c.rect(322, 82, 342, 102, (22, 22, 30)); ell(c, 332, 84, 10, 6, (22, 22, 30))         # belfry arch + bell
    bell = [(90, 66, 24), (140, 104, 36), (190, 150, 60), (230, 196, 100), (255, 232, 160)]
    sphere(c, 332, 92, 6, 8, None, rp=bell, cond=lambda x, y: y >= 87)
    c.rect(325, 99, 339, 100, bell[1]); c.rect(325, 99, 339, 99, bell[3]); c.rect(331, 101, 333, 102, bell[0])
    for y in range(114, 158, 14):
        c.rect(328, y, 335, y + 8, (24, 24, 32)); ell(c, 331.5, y, 3.5, 2.5, (24, 24, 32))
        if (y + t) % 3 == 0:
            c.rect(329, y + 1, 334, y + 7, (150, 140, 90)); c.set(329, y + 1, (220, 210, 150))
    # frozen street lamp (its light hangs in mid-flicker)
    lx = 44
    cyl(c, lx - 1, 112, lx + 2, 160, '#3a3c48')
    c.rect(lx - 6, 104, lx + 7, 106, (50, 52, 62)); c.rect(lx - 4, 107, lx + 5, 112, (230, 214, 150))
    c.rect(lx - 4, 107, lx - 3, 112, (255, 246, 200))
    glow(c, lx, 112, 30, '#ffe6a0', .4)
    # street
    grad(c, 160, 191, ['#3a3c46', '#30323c', '#2a2c34'], sub=2)
    c.rect(0, 160, 383, 161, (96, 98, 110)); c.rect(0, 162, 383, 163, (24, 24, 30))
    for x in range(0, BW, 32):
        c.rect(x + 8, 176, x + 23, 177, (136, 136, 124)); c.rect(x + 8, 178, x + 23, 178, (70, 70, 72))
    for px_, pw in ((60, 26), (300, 34)):                           # puddles reflecting the gold
        ell(c, px_, 184, pw, 3, (44, 46, 58)); c.rect(px_ - pw // 2, 184, px_ + pw // 3, 184, (150, 126, 60))
    # frozen rain (doesn't move) + glitch on frame 3
    r = random.Random(11)
    for i in range(130):
        x, y = r.randint(0, BW - 1), r.randint(0, 184)
        c.set(x, y, (176, 186, 210)); c.set(x, y + 1, (150, 160, 190)); c.set(x, y + 2, (120, 128, 156)); c.set(x, y + 3, (96, 102, 128))
    if t == 3:
        for y in range(80, 84):
            row = c.px[y][:]
            c.px[y] = row[16:] + row[:16]
        row = c.px[92][:]
        c.px[92] = row[-10:] + row[:-10]
        row = c.px[93][:]
        c.px[93] = row[-10:] + row[:-10]
        c.line(0, 84, 383, 84, (255, 220, 120)); c.line(60, 86, 140, 86, (120, 230, 255)); c.line(230, 70, 290, 70, (255, 120, 200))
    shadow(c); vignette(c)
    return c


_DIG = {'1': ['010', '110', '010', '010', '111'], '3': ['110', '001', '010', '001', '110']}


def _hand(c, hx, hy, col, dark, s=1):
    """Bloody handprint (palm + 4 fingers + thumb) with a drip, palm at (hx, hy)."""
    ell(c, hx + 3, hy + 4, 4, 4.5, col)
    for k, (fx, L) in enumerate(((0, 6), (2, 8), (4, 8), (6, 6))):
        c.line(hx + fx, hy, hx + fx - 1 + k * .4, hy - L, col, thick=2)
    c.line(hx - 1, hy + 4, hx - 4, hy + 1, col, thick=2)
    c.line(hx + 3, hy + 8, hx + 3, hy + 16, dark); c.line(hx + 4, hy + 8, hx + 4, hy + 12, dark)
    c.set(hx + 3, hy + 17, dark); c.set(hx + 5, hy + 3, mix(col, (255, 120, 120), .35))


def horror(t):
    c = new()
    # one-point perspective corridor, vanishing point (192, 88); maths in half-scale units for the old proportions
    vx, vy = 192, 88
    on = t in (0, 2)                                                # fluorescent tube flicker (light folded into depth shading)
    DOORS = ((2.4, 3.4), (5.4, 6.1), (9.0, 9.5))
    for y in range(BH):
        for x in range(BW):
            dx, dy = (x - vx) / 2, (y - vy) / 2
            adx = abs(dx) + .01
            if dy > 0 and adx < dy * 2.2:                           # carpet: diamond motif in perspective, gold border
                u, v = dx / dy * 2, 70 / dy
                a, b = u + v, u - v
                col = (72, 30, 34) if (math.floor(a) + math.floor(b)) % 2 else (58, 24, 30)
                if abs(a % 1 - .5) < .035 or abs(b % 1 - .5) < .035:
                    col = (96, 60, 40)
                e = adx / (dy * 2.2)
                if .8 < e < .88:
                    col = (110, 76, 44)
                elif e >= .88:
                    col = (44, 18, 22)
            elif dy < 0 and adx < -dy * 2.6:                        # ceiling tiles
                u, v = dx / -dy * 1.5, 60 / -dy
                col = (40, 42, 38) if (u % 1 < .04 or v % 1 < .07) else (54, 58, 52)
                if (math.floor(u) * 7 + math.floor(v) * 3) % 11 == 0 and not (u % 1 < .04 or v % 1 < .07):
                    col = (66, 62, 46)                              # stained tile
            else:                                                   # walls
                v = 140 / adx
                f = (dy + adx / 2.6) / (adx / 2.2 + adx / 2.6)
                door = None
                for a0, b0 in DOORS:
                    if a0 < v < b0 and .14 < f < .965:
                        door = (v - a0) / (b0 - a0)
                if door is not None and not (dx > 0 and v < 4):
                    if door < .1 or door > .9 or f < .19:
                        col = (66, 46, 32) if door > .1 else (96, 70, 50)
                    elif .3 < f < .55 and .2 < door < .8 or .6 < f < .9 and .2 < door < .8:
                        col = (40, 26, 20)
                    else:
                        col = (52, 34, 26)
                elif f > .96:
                    col = (30, 22, 20)                              # skirting
                elif f > .66:
                    col = (36, 26, 22) if v % 1 < .06 else (56, 42, 34)
                    if v % 1 < .12 and v % 1 >= .06:
                        col = (66, 50, 40)
                elif f > .61:
                    col = (96, 74, 52) if f < .63 else (70, 54, 40)  # chair rail
                else:
                    st = int(v * 2) % 2
                    col = (74, 88, 64) if st else (60, 74, 54)
                    mu, mf = (v * 2) % 1, (f * 22) % 1
                    if st and abs(mu - .5) + abs(mf - .5) * .6 < .22 and int(f * 22) % 2:
                        col = (98, 98, 76)                          # little damask diamonds
                    if f < .18 and (x * 13 + y * 7) % 7 < 3:
                        col = (72, 64, 44)                          # water stain under the ceiling
            depth = max(abs(dx) / 96, abs(dy) / 52)
            lit = .35 * max(0, 1 - math.hypot((x / 2 - 96) / 80, (y / 2 - 12) / 44)) ** 1.4 if on else -.15
            c.set(x, y, bmix(x, y, col, (6, 6, 8), max(0, .9 - depth * 1.2 - lit), 10))
    # far darkness (+ a pale face when the light dies)
    c.rect(170, 74, 214, 102, (4, 4, 6))
    if t in (1, 3):
        ell(c, 192, 86, 4, 5, (62, 62, 58)); c.rect(190, 85, 190, 86, (4, 4, 6)); c.rect(194, 85, 194, 86, (4, 4, 6))
        c.rect(191, 89, 193, 89, (30, 28, 28))
    # door 13 on the right wall (open, pitch black)
    c.poly([(280, 32), (312, 16), (312, 160), (280, 144)], (6, 4, 6))
    c.line(280, 32, 312, 16, (110, 86, 62)); c.line(312, 16, 312, 160, (70, 52, 38)); c.line(311, 18, 311, 159, (40, 30, 22))
    wood = [(50, 32, 22), (70, 48, 34), (90, 64, 44), (114, 86, 60), (140, 108, 76)]
    c.poly([(264, 40), (280, 32), (280, 144), (264, 132)], wood[2])
    c.poly([(267, 48), (277, 43), (277, 84), (267, 86)], wood[1]); c.poly([(267, 96), (277, 94), (277, 132), (267, 124)], wood[1])
    c.line(267, 48, 277, 43, wood[0]); c.line(267, 96, 277, 94, wood[0]); c.line(277, 43, 277, 84, wood[3]); c.line(277, 94, 277, 132, wood[3])
    c.line(264, 40, 264, 132, wood[4]); c.line(280, 32, 280, 144, wood[0])
    ell(c, 276, 92, 1.6, 1.6, (220, 190, 110)); c.set(275, 91, (255, 236, 170))
    c.rect(292, 48, 303, 55, (190, 170, 110)); c.rect(292, 48, 303, 48, (232, 212, 150)); c.rect(292, 55, 303, 55, (120, 100, 60))
    ox = 294
    for ch in '13':
        for gy, row in enumerate(_DIG[ch]):
            for gx, b in enumerate(row):
                if b == '1':
                    c.set(ox + gx, 49 + gy, (60, 40, 20))
        ox += 5
    if t in (1, 3):                                                 # eyes in the doorway
        c.rect(294, 88, 295, 88, (190, 20, 24)); c.rect(302, 88, 303, 88, (190, 20, 24))
    # fluorescent tube (flicker anim)
    c.line(192, 0, 192, 4, (50, 52, 48))
    c.rect(140, 6, 244, 14, (60, 64, 60)); c.rect(140, 6, 244, 6, (84, 90, 84)); c.rect(140, 14, 244, 14, (34, 36, 34))
    c.rect(144, 8, 240, 12, (226, 255, 226) if on else (90, 100, 90))
    if on:
        c.rect(144, 8, 240, 9, (250, 255, 250))
        glow(c, 192, 16, 64, '#c8ffd0', .35, 18)
    for k in range(146, 240, 12):
        c.rect(k, 7, k, 13, (70, 76, 70))
    # peeling wallpaper (curled flaps, lighter backing, cast shadow)
    for px_, py, d in ((40, 48, 1), (80, 120, 1), (336, 56, -1), (352, 120, -1)):
        pts = [(px_, py), (px_ + 10 * d, py + 2), (px_ + 12 * d, py + 14), (px_ + 3 * d, py + 18), (px_ - d, py + 9)]
        c.poly(pts, (68, 62, 50))                                   # dark bare plaster where the paper tore away
        for k in range(9):                                          # damp mottling + hairline cracks in the plaster
            sx, sy = px_ + (2 + (k * 5) % 9) * d, py + 3 + (k * 7) % 13
            c.set(sx, sy, (54, 50, 40)); c.set(sx + d, sy, (82, 76, 60))
        c.line(px_ + 3 * d, py + 6, px_ + 6 * d, py + 11, (44, 40, 32)); c.line(px_ + 6 * d, py + 11, px_ + 5 * d, py + 15, (44, 40, 32))
        for i, (p0, p1) in enumerate(zip(pts, pts[1:] + pts[:1])):  # jagged torn paper edge: pale fibres, 1 px
            n = max(abs(p1[0] - p0[0]), abs(p1[1] - p0[1]))
            for s in range(n + 1):
                x_ = p0[0] + (p1[0] - p0[0]) * s / max(1, n); y_ = p0[1] + (p1[1] - p0[1]) * s / max(1, n)
                jag = (s + i) % 3 == 0
                c.set(x_ - (d if jag and i in (3, 4) else 0), y_ - (1 if jag and i == 0 else 0), (124, 116, 88) if jag else (96, 90, 68))
        # the curled flap: wallpaper back (dull, yellowed), a strip of the green front on the curl, cast shadow
        c.line(px_ + 18 * d, py + 8, px_ + 17 * d, py + 20, (14, 14, 12)); c.line(px_ + 19 * d, py + 9, px_ + 18 * d, py + 19, (22, 22, 18))
        c.poly([(px_ + 10 * d, py + 2), (px_ + 17 * d, py + 6), (px_ + 16 * d, py + 17), (px_ + 12 * d, py + 14)], (104, 98, 74))
        c.line(px_ + 11 * d, py + 3, px_ + 12 * d, py + 13, (84, 78, 58))
        c.line(px_ + 17 * d, py + 6, px_ + 16 * d, py + 17, (66, 80, 58)); c.line(px_ + 16 * d, py + 6, px_ + 15 * d, py + 16, (128, 120, 92))
        ell(c, px_ + 15 * d, py + 17, 1.6, 1.4, (74, 88, 64)); c.set(px_ + 14 * d, py + 16, (124, 116, 88))
    # blood pool + drag mark
    for i in range(14):
        ell(c, 210 + 4 * (i % 5), 176 - 4 * (i // 5), 22 - i * 1.1, 5, (84, 6, 12))
    ell(c, 214, 176, 16, 3.4, (110, 10, 18)); ell(c, 206, 175, 7, 1.4, (150, 30, 36)); c.rect(202, 174, 205, 174, (200, 80, 84))
    for k in range(4):
        c.line(224 + k * 2, 191, 256 + k, 168, (100, 10, 18) if k % 2 else (80, 8, 14), thick=2)
    for (x, y) in ((198, 174), (216, 170), (232, 178), (246, 186)):
        c.set(x, y, (160, 40, 44)); c.set(x + 1, y, (120, 20, 26))
    # bloody handprints on the left wall
    for hx, hy in ((104, 80), (120, 112)):
        _hand(c, hx, hy, (104, 14, 20), (78, 10, 16))
    shadow(c, k=.7); vignette(c, .9)
    return c


def cyber_world(t):
    c = new()
    grad(c, 0, 146, ['#0a0418', '#120626', '#1a0a34', '#2a0a40', '#3a0a4a', '#4a0e4e', '#5a1050'])
    c.rect(0, 146, BW - 1, 160, (26, 16, 48))
    glow(c, 192, 146, 200, '#ff2fa0', .35, 56)
    r = random.Random(71)
    x = -6
    while x < BW:                                                   # hazy far layer with spires
        w = r.randint(20, 36); h = r.randint(80, 128)
        c.rect(x, 160 - h, x + w, 160, (44, 20, 66)); c.rect(x, 160 - h, x + 1, 160, (58, 30, 84))
        c.rect(x + w // 2, 160 - h - 12, x + w // 2, 160 - h, (44, 20, 66))
        if r.random() < .5:
            c.set(x + w // 2, 160 - h - 13, (255, 60, 120) if (t + x) % 2 else (120, 30, 70))
        x += w + 4
    # flying traffic lanes (period 96 px = seamless 4-frame loop)
    for k in range(4):
        x = (k * 96 + t * 24 + 10) % BW
        c.rect(x, 60, x + 5, 61, (60, 50, 80)); c.rect(x + 4, 60, x + 5, 60, (255, 220, 150))
        for j in range(1, 10):
            c.set(x - j, 61, mix((255, 160, 90), (40, 16, 60), j / 10))
        x = (k * 96 + 50 - t * 24) % BW
        c.rect(x, 76, x + 4, 77, (60, 50, 80)); c.rect(x, 76, x, 77, (120, 230, 255))
        for j in range(1, 8):
            c.set(x + 4 + j, 77, mix((90, 200, 255), (40, 16, 60), j / 8))
    r = random.Random(7)
    x = -6
    while x < BW:                                                   # far towers
        w = r.randint(16, 32); h = r.randint(56, 120)
        c.rect(x, 152 - h, x + w, 160, (26, 16, 48)); c.rect(x, 152 - h, x + 1, 160, (44, 30, 76))
        c.rect(x, 152 - h, x + w, 152 - h, (60, 44, 100))
        window_grid(c, x + 4, 158 - h, x + w - 4, 152, '#6a58b8', '#1e1236', x + 50, .3, w=3, h=2, gx=6, gy=6, t=t)
        x += w + 4
    # near towers with ledges, neon edge tube, AC units
    for bx, bw, top in ((0, 72, 24), (296, 87, 8)):
        c.rect(bx, top, bx + bw, 160, (22, 14, 40))
        for y in range(top + 12, 160, 24):
            c.rect(bx, y, bx + bw, y + 1, (40, 28, 66)); c.rect(bx, y + 2, bx + bw, y + 2, (14, 8, 26))
        window_grid(c, bx + 8, top + 6, bx + bw - 8, 154, '#40e8ff', '#2a1e48', bx, .45, w=8, h=4, gx=14, gy=12, t=t)
        edge = bx + bw if bx == 0 else bx
        inner = -1 if bx == 0 else 1
        c.rect(edge + inner * 2, top, edge + inner * 2, 160, (60, 40, 96))
        glow(c, edge, 90, 14, '#ff2fa0', .35, 70)
        c.rect(edge, top, edge, 160, (255, 47, 160)); c.rect(edge + inner, top, edge + inner, 160, (255, 160, 220))
        for ay in range(top + 30, 150, 48):                         # AC units
            ax = bx + (bw - 18 if bx == 0 else 6)
            box(c, ax, ay, ax + 12, ay + 8, '#4a4466')
            for k in range(ax + 2, ax + 11, 2):
                c.rect(k, ay + 2, k, ay + 6, (40, 36, 56))
    c.rect(8, 12, 28, 22, (40, 30, 60)); c.rect(8, 12, 28, 12, (70, 56, 96)); c.rect(40, 16, 52, 22, (40, 30, 60))
    c.rect(352, 0, 352, 6, (90, 80, 120)); c.set(352, 0, (255, 40, 60) if t % 2 else (110, 30, 40))
    # holo billboard (flickers)
    if t != 2:
        sh = 3 if t == 1 else 0
        hx0, hy0, hx1, hy1 = 14, 48, 64, 92
        for y in range(hy0, hy1 + 1):
            for x in range(hx0, hx1 + 1):
                _tint(c, x, y, (0, 120, 150), .55 if y % 2 else .4)
        c.rect(hx0, hy0, hx1, hy0, (0, 240, 255)); c.rect(hx0, hy1, hx1, hy1, (0, 240, 255))
        c.rect(hx0, hy0 + 1, hx0, hy1 - 1, (0, 170, 200)); c.rect(hx1, hy0 + 1, hx1, hy1 - 1, (0, 170, 200))
        for (ex, ey) in ((hx0, hy0), (hx1, hy0), (hx0, hy1), (hx1, hy1)):
            c.set(ex, ey, (200, 255, 255))
        hc = 34 + sh
        sphere(c, hc + 5, 66, 6, 7, '#ff2fa0'); sphere(c, hc - 3, 66, 6, 7, '#ff2fa0')
        c.poly([(hc - 9, 67), (hc + 11, 67), (hc + 1, 82)], (230, 30, 140))
        c.set(hc - 5, 63, (255, 220, 240)); c.set(hc - 4, 62, (255, 220, 240))
        for k in range(3):
            c.rect(50, 56 + k * 8, 60 - k * 3, 58 + k * 8, (120, 240, 255))
        if t == 1:
            row = c.px[72][:]; c.px[72] = row[-6:] + row[:-6]
    # vertical neon sign
    glyphs = [[(1, 1), (2, 1), (3, 1), (2, 2), (2, 3), (1, 4), (3, 4), (1, 5), (2, 5), (3, 5)],
              [(1, 1), (1, 2), (1, 3), (1, 4), (1, 5), (2, 3), (3, 1), (3, 2), (3, 3), (3, 4), (3, 5)],
              [(1, 1), (2, 1), (3, 1), (1, 3), (2, 3), (3, 3), (1, 5), (2, 5), (3, 5), (2, 2), (2, 4)],
              [(2, 1), (1, 2), (3, 2), (2, 3), (1, 4), (3, 4), (2, 5), (1, 5), (3, 5)]]
    glow(c, 330, 72, 40, '#ff2fa0', .4)
    c.rect(328, 26, 329, 31, (60, 60, 80))
    for i, col in enumerate(((255, 47, 160), (0, 240, 255), (255, 220, 60), (255, 47, 160))):
        y0 = 32 + i * 20
        on = (t + i) % 4
        cc = col if on else mix(col, (0, 0, 0), .6)
        c.rect(318, y0, 341, y0 + 17, (30, 10, 30)); c.rect(318, y0, 341, y0, cc); c.rect(318, y0 + 17, 341, y0 + 17, mix(cc, (0, 0, 0), .5))
        c.rect(318, y0 + 1, 318, y0 + 16, mix(cc, (0, 0, 0), .3)); c.rect(341, y0 + 1, 341, y0 + 16, mix(cc, (0, 0, 0), .5))
        for gx_, gy_ in glyphs[i]:
            c.rect(318 + gx_ * 4, y0 + gy_ * 2 + 1, 320 + gx_ * 4, y0 + gy_ * 2 + 2, cc)
            if on:
                c.set(318 + gx_ * 4, y0 + gy_ * 2 + 1, mix(col, (255, 255, 255), .6))
    # drone (period 96)
    dx = (t * 24 + 120) % BW
    c.rect(dx, 28, dx + 11, 31, (120, 120, 150)); c.rect(dx, 28, dx + 11, 28, (210, 210, 230))
    c.rect(dx - 4, 26, dx, 26, (150, 150, 170)); c.rect(dx + 11, 26, dx + 15, 26, (150, 150, 170))
    c.rect(dx - 2, 27, dx - 2, 28, (80, 80, 100)); c.rect(dx + 13, 27, dx + 13, 28, (80, 80, 100))
    c.set(dx + 5, 32, (255, 40, 60) if t % 2 == 0 else (120, 20, 40))
    if t % 2 == 0:
        glow(c, dx + 5, 33, 6, '#ff2840', .5)
    # rooftop
    grad(c, 164, 191, ['#1e1a30', '#18142a', '#14101e'], sub=2)
    c.rect(0, 160, 383, 163, (60, 50, 90)); c.rect(0, 160, 383, 160, (96, 82, 140)); c.rect(0, 163, 383, 163, (30, 24, 50))
    for x in range(0, BW, 24):
        c.rect(x, 161, x + 3, 161, (0, 240, 255)); c.set(x, 161, (200, 255, 255))
    c.rect(0, 144, 383, 145, (44, 36, 70)); c.rect(0, 144, 383, 144, (70, 60, 104))
    for x in range(0, BW, 32):
        c.rect(x, 144, x + 2, 159, (36, 30, 58)); c.rect(x, 144, x, 159, (60, 52, 92))
    box(c, 300, 166, 344, 182, '#2c2444')                         # vent box with spinning fan
    ell(c, 322, 174, 6, 6, (18, 14, 30))
    for k in range(3):
        a = k * 2 * math.pi / 3 + t * math.pi / 6
        c.line(322, 174, 322 + math.cos(a) * 5, 174 + math.sin(a) * 5, (90, 80, 120))
    ell(c, 322, 174, 1.5, 1.5, (150, 140, 180))
    for x in range(304, 315, 3):
        c.rect(x, 169, x, 179, (20, 16, 34))
    cyl(c, 28, 150, 33, 168, '#3e3858'); c.line(30, 150, 18, 140, (90, 84, 120), thick=2)    # sat dish
    ell(c, 16, 138, 8, 4, (110, 104, 140)); ell(c, 15, 137, 6, 2.6, (150, 146, 180))
    # puddle reflections
    ell(c, 192, 184, 76, 5, (22, 16, 38))
    for x in range(120, 264):
        if (x + t) % 3 == 0 and abs(x - 192) < 72:
            c.set(x, 184, (255, 47, 160) if x % 2 else (0, 200, 230))
        if (x + t) % 5 == 0 and abs(x - 192) < 56:
            c.set(x, 186, (170, 40, 120) if x % 2 else (0, 140, 170))
    # rain
    r = random.Random(77)
    for i in range(170):
        x = r.randint(0, BW - 1); y = (r.randint(0, BH) + t * 24) % BH
        c.set(x, y, (150, 140, 230)); c.set(x, y + 1, (126, 116, 210)); c.set(x - 1, y + 2, (90, 80, 170)); c.set(x - 1, y + 3, (70, 60, 140))
    shadow(c); vignette(c)
    return c


def crime(t):
    c = new()
    grad(c, 0, 40, ['#0c0e1a', '#141728', '#1a1e30'])
    pol = (220, 40, 50) if t % 2 == 0 else (40, 80, 230)
    # far alley: back buildings, distant street, police car
    grad(c, 40, 160, ['#141828', '#181c2e', '#1c2032'], 112, 271)
    c.rect(112, 28, 168, 120, (20, 22, 36)); c.rect(220, 44, 271, 120, (18, 20, 32))
    c.rect(112, 28, 168, 29, (34, 36, 54)); c.rect(220, 44, 271, 45, (32, 34, 50))
    window_grid(c, 118, 36, 166, 112, '#c8a060', '#262a40', 31, .2, w=4, h=6, gx=12, gy=14, t=t)
    window_grid(c, 226, 52, 270, 112, '#c8a060', '#242838', 32, .2, w=4, h=6, gx=12, gy=14, t=t)
    c.rect(112, 120, 271, 160, (24, 26, 38)); c.rect(112, 120, 271, 121, (42, 44, 58))
    glow(c, 192, 120, 72, pol, .55, 40)
    car = [(16, 16, 22), (26, 26, 34), (196, 196, 206), (226, 226, 234)]
    c.rect(172, 132, 212, 146, car[0]); c.rect(172, 132, 212, 133, car[1])
    c.poly([(180, 132), (184, 124), (202, 124), (206, 132)], car[0]); c.poly([(183, 131), (186, 126), (200, 126), (203, 131)], (60, 80, 110))
    c.rect(186, 126, 188, 131, (110, 140, 170))
    c.rect(172, 135, 212, 136, car[3]); c.rect(172, 137, 212, 137, car[2])
    c.rect(184, 120, 191, 123, (255, 60, 70) if t % 2 == 0 else (90, 20, 30)); c.rect(194, 120, 201, 123, (60, 110, 255) if t % 2 else (20, 30, 90))
    c.rect(184, 120, 201, 120, (230, 230, 240))
    ell(c, 180, 147, 4, 4, (8, 8, 10)); ell(c, 204, 147, 4, 4, (8, 8, 10)); c.set(179, 146, (60, 60, 70)); c.set(203, 146, (60, 60, 70))
    c.rect(172, 139, 173, 140, (255, 240, 200)); c.rect(211, 139, 212, 140, (200, 30, 30))
    # alley walls (brick, darker toward the viewer's edges)
    bricks(c, 0, 0, 111, 191, '#5a2a26', '#1e1214', bw=20, bh=8, seed=1)
    bricks(c, 272, 0, 383, 191, '#4a2624', '#1a1012', bw=20, bh=8, seed=2)
    for y in range(BH):
        for x in list(range(0, 112)) + list(range(272, BW)):
            d = (112 - x) / 112 if x < 112 else (x - 272) / 112
            _tint(c, x, y, (8, 8, 14), .55 - d * .4, 6)
    for x in (110, 111, 272, 273):
        c.rect(x, 0, x, 191, (12, 8, 12))
    for y in range(20, 180):                                        # police light catching the inner wall edges
        if (y * 7) % 5 < 3:
            for k, w in ((108, .35), (106, .2), (275, .35), (277, .2)):
                _tint(c, k, y, pol, w, 6)
    # drainpipe on the right wall
    cyl(c, 370, 0, 376, 191, '#4e5260')
    for y in range(16, 191, 44):
        box(c, 368, y, 378, y + 3, '#3a3e4a')
    # fire escape left
    iron = [(24, 24, 30), (36, 36, 44), (52, 52, 62), (76, 76, 90), (100, 100, 116)]
    for y in (40, 84):
        c.rect(56, y, 111, y + 2, iron[1]); c.rect(56, y, 111, y, iron[3]); c.rect(56, y + 3, 111, y + 3, iron[0])
        c.rect(56, y - 14, 111, y - 13, iron[2]); c.rect(56, y - 14, 111, y - 14, iron[3])
        for x in range(56, 112, 5):
            c.rect(x, y - 12, x, y - 1, iron[1])
            c.set(x, y + 4, iron[0])
        c.line(60, y, 108, y - 24 if y > 40 else y - 24, iron[2], thick=2)
        for k in range(60, 108, 6):
            c.rect(k + 1, y - (k - 60) / 2 - 2, k + 4, y - (k - 60) / 2 - 2, iron[4])
    c.rect(96, 86, 96, 124, iron[1]); c.rect(106, 86, 106, 124, iron[1])
    for y in range(92, 124, 6):
        c.rect(96, y, 106, y, iron[2])
    # PAWN neon sign on the right wall (one letter flickers)
    sx, sy = 288, 30
    c.rect(sx + 30, sy - 8, sx + 30, sy, (40, 40, 48)); c.rect(sx + 56, sy - 8, sx + 56, sy, (40, 40, 48))
    glow(c, sx + 40, sy + 16, 52, '#ff3040', .45)
    box(c, sx, sy, sx + 79, sy + 31, '#2a1218')
    letters = [[(0, 0), (0, 1), (0, 2), (0, 3), (1, 0), (2, 0), (2, 1), (1, 2)],
               [(0, 3), (0, 2), (0, 1), (1, 0), (2, 1), (2, 2), (2, 3), (1, 2)],
               [(0, 0), (0, 1), (0, 2), (0, 3), (1, 2), (2, 0), (2, 1), (2, 2), (2, 3)],
               [(0, 0), (0, 1), (0, 2), (0, 3), (1, 1), (2, 2), (3, 0), (3, 1), (3, 2), (3, 3)]]
    ox = sx + 8
    for li, L in enumerate(letters):
        on = not (li == 2 and t in (1, 3))
        for (lx, ly) in L:
            px_, py = ox + lx * 4, sy + 8 + ly * 4
            c.rect(px_, py, px_ + 3, py + 3, (255, 60, 70) if on else (80, 20, 26))
            if on:
                c.rect(px_ + 1, py + 1, px_ + 2, py + 2, (255, 190, 190))
        ox += 16 if li < 3 else 20
    # back door + caged bulb on the right wall
    c.rect(300, 104, 340, 160, (30, 26, 30))
    box(c, 304, 108, 336, 160, '#3a4246')
    for y in (120, 140):
        c.rect(308, y, 332, y + 12, (50, 58, 62)); c.rect(308, y, 332, y, (34, 40, 44)); c.rect(308, y + 12, 332, y + 12, (72, 82, 86))
    c.rect(330, 132, 332, 134, (170, 160, 120)); c.set(330, 132, (230, 220, 170))
    glow(c, 320, 96, 26, '#ffcc70', .5)
    sphere(c, 320, 96, 3, 3, '#ffe6a0')
    for k in (-3, 0, 3):
        c.rect(320 + k, 92, 320 + k, 100, (60, 50, 40))
    c.rect(316, 91, 324, 91, (60, 50, 40))
    # dumpster left + trash bags
    green = [(22, 40, 34), (30, 56, 44), (40, 74, 58), (60, 104, 84), (90, 140, 112)]
    box(c, 16, 136, 82, 174, None, rp=green)
    c.poly([(12, 128), (86, 128), (84, 136), (14, 136)], green[1]); c.rect(12, 128, 86, 129, green[4]); c.rect(14, 135, 84, 136, green[0])
    for x in range(24, 80, 12):
        c.rect(x, 144, x + 1, 170, green[1]); c.rect(x + 2, 144, x + 2, 170, green[3])
    for (x, y, rr) in ((32, 156, 3), (34, 158, 2), (60, 164, 3), (72, 150, 2)):
        ell(c, x, y, rr, rr * .7, (110, 70, 40)); c.set(x, y - 1, (150, 100, 60))
    c.rect(36, 140, 60, 142, (230, 226, 210)); c.rect(36, 143, 60, 143, (150, 146, 130))
    ell(c, 24, 176, 4, 4, (16, 16, 18)); ell(c, 74, 176, 4, 4, (16, 16, 18))
    for bx_, by_, s in ((96, 168, 11), (86, 176, 8)):
        sphere(c, bx_, by_, s, s * .8, '#2a2c38')
        c.rect(bx_ - 1, by_ - s * .8 - 3, bx_ + 1, by_ - s * .8, (30, 32, 40))
    # wet ground with reflections
    grad(c, 160, 191, ['#1a1c26', '#161822', '#121420'], 0, 383, sub=2)
    c.rect(0, 160, 383, 160, (40, 42, 54))
    rr = random.Random(19)
    for i in range(46):                                             # wet streak reflections of the police light
        y = rr.randint(163, 190); x = int(rr.gauss(192, 46)); L = rr.randint(3, 10)
        c.rect(x, y, x + L, y, mix(pol, (20, 20, 30), .45 + (y - 163) / 60))
    ell(c, 332, 182, 40, 5, (14, 14, 22))
    for x in range(296, 368):
        if (x + t) % 2:
            c.set(x, 180, (180, 40, 50))
        if (x + t) % 3 == 0:
            c.set(x, 184, (120, 30, 40))
    for x in range(160, 224):
        if (x + t) % 3 == 0:
            c.set(x, 168, mix(pol, (20, 20, 30), .4))
    # manhole + steam
    ell(c, 120, 178, 14, 3.5, (30, 30, 36)); ell(c, 120, 178, 12, 2.6, (46, 46, 54))
    for k in range(-9, 10, 4):
        c.rect(120 + k, 177, 120 + k + 1, 177, (30, 30, 36))
    for i in range(6):                                              # translucent steam puffs
        y = 170 - i * 6 - (t * 2) % 6; x = 120 + math.sin(i * .7 + t * .8) * 4 + i * 1.5
        rx, ry = 7 + i * 1.8, 4.5 + i * .9
        a = .42 - i * .06
        for yy in range(int(y - ry), int(y + ry) + 1):
            for xx in range(int(x - rx), int(x + rx) + 1):
                d = ((xx - x) / rx) ** 2 + ((yy - y) / ry) ** 2
                if d <= 1:
                    _tint(c, xx, yy, (130, 136, 156), a * (1 if d < .45 else .55), 10)
    # rain + splashes
    r = random.Random(4)
    for i in range(180):
        x = r.randint(0, BW - 1); y = (r.randint(0, BH) + t * 24) % BH
        c.set(x, y, (120, 140, 180)); c.set(x, y + 1, (96, 114, 152)); c.set(x, y + 2, (76, 92, 126)); c.set(x, y + 3, (60, 72, 104))
    for i in range(14):
        x = r.randint(10, 374); y = r.randint(166, 188)
        if (i + t) % 4 == 0:
            c.set(x, y, (140, 160, 200)); c.set(x - 2, y - 1, (110, 130, 170)); c.set(x + 2, y - 1, (110, 130, 170))
        elif (i + t) % 4 == 1:
            c.rect(x - 3, y, x - 2, y, (90, 106, 140)); c.rect(x + 2, y, x + 3, y, (90, 106, 140))
    shadow(c); vignette(c, .6)
    return c


def _smoke(c, x0, y0, y1, t, col_near, col_far, amp=.1, drift=.05):
    """Thin curling smoke ribbon rising from (x0, y0) up to y1, 1-2 px wide, broken into wisps."""
    for y in range(y1, y0):
        s = y0 - y
        x = x0 + math.sin(s * .09 - t * math.pi / 2) * s * amp + s * drift
        if (s // 5 + t) % 4 == 3 and s > 12:
            continue
        col = col_near if s < 36 else col_far
        c.set(x, y, col)
        if s > 20:
            c.set(x + 1, y, mix(col, col_far, .5))


def detective(t):
    c = new()
    # wood panel wall: bevelled panels with grain
    wood = [(40, 28, 20), (56, 38, 28), (68, 48, 34), (84, 60, 42), (104, 76, 54)]
    for y in range(0, 144):
        for x in range(BW):
            k = x // 32; u = x % 32
            base = wood[2] if k % 2 else mix(wood[2], wood[1], .35)
            if u == 0:
                base = wood[0]
            elif u == 1:
                base = wood[4]
            elif u == 31:
                base = wood[1]
            elif math.sin(y * .11 + u * .55 + k * 2.3 + math.sin(y * .025 + k) * 2.4) > .93:
                base = mix(base, wood[0], .5)
            elif math.sin(y * .07 + u * .3 + k * 1.7) > .97:
                base = mix(base, wood[3], .5)
            c.set(x, y, base)
    c.rect(0, 104, 383, 111, (48, 34, 24)); c.rect(0, 104, 383, 105, (110, 78, 54)); c.rect(0, 106, 383, 106, (80, 56, 40))
    c.rect(0, 112, 383, 113, (28, 18, 12))
    # floor planks
    for y in range(144, 192):
        row = (y - 144) // 8
        for x in range(BW):
            iy = (y - 144) % 8
            if iy == 0 or (x + row * 74) % 96 == 0:
                col = (36, 24, 18)
            else:
                col = (62, 42, 30) if row % 2 else (70, 46, 34)
                if iy == 1:
                    col = (86, 60, 42)
                elif math.sin(x * .065 + row * 5 + math.sin(x * .025 + row) * 2) > .9:
                    col = (80, 54, 40)
            c.set(x, y, col)
    # window with rain + neon outside
    wx0, wy0, wx1, wy1 = 120, 12, 264, 96
    grad(c, wy0, wy1, ['#141a30', '#1e1e3c', '#2a2448', '#40284a'], wx0, wx1)
    r = random.Random(2)
    for i in range(14):
        bx = r.randint(wx0, wx1 - 16); bh = r.randint(16, 50)
        c.rect(bx, wy1 - bh, bx + 15, wy1, (24, 24, 40)); c.rect(bx, wy1 - bh, bx + 15, wy1 - bh, (44, 44, 66))
        for wy in range(wy1 - bh + 5, wy1, 7):
            for wx in range(bx + 2, bx + 14, 5):
                if (wx * 5 + wy * 3 + i) % 4 == 0:
                    c.rect(wx, wy, wx + 1, wy + 2, (240, 210, 120)); c.set(wx, wy + 2, (180, 150, 90))
    c.rect(224, 32, 241, 40, (255, 60, 140) if t != 1 else (120, 30, 70))
    if t != 1:
        glow(c, 232, 36, 22, '#ff3c8c', .4)
        c.rect(226, 34, 239, 34, (255, 170, 210))
    for i in range(80):
        x = r.randint(wx0, wx1); y = wy0 + (r.randint(0, 84) + t * 12) % 84
        c.set(x, y, (140, 160, 200)); c.set(x, y + 1, (110, 126, 170)); c.set(x, y + 2, (90, 100, 140))
    for y in range(wy0, wy1 + 1, 8):                                # blinds
        c.line(wx0, y, wx1, y, (196, 176, 132)); c.line(wx0, y + 1, wx1, y + 1, (160, 140, 100)); c.line(wx0, y + 2, wx1, y + 2, (110, 94, 68))
    for (x0, y0, x1, y1) in ((wx0 - 3, wy0 - 3, wx1 + 3, wy0 - 1), (wx0 - 3, wy1 + 1, wx1 + 3, wy1 + 3),
                             (wx0 - 3, wy0, wx0 - 1, wy1), (wx1 + 1, wy0, wx1 + 3, wy1), (191, wy0, 193, wy1)):
        c.rect(x0, y0, x1, y1, (40, 28, 20))
    c.rect(wx0 - 3, wy0 - 3, wx1 + 3, wy0 - 3, (70, 50, 36))
    box(c, wx0 - 8, wy1 + 4, wx1 + 8, wy1 + 8, None, rp=wood); c.rect(wx0 - 8, wy1 + 9, wx1 + 8, wy1 + 10, (30, 20, 14))
    c.line(wx0 + 8, wy0 - 5, wx0 + 8, wy1 + 2, (200, 190, 160)); ell(c, wx0 + 8, wy1 + 3, 1.5, 2, (220, 210, 180))
    # cork board right with notes, photos, red string
    box(c, 288, 20, 368, 80, None, rp=[(70, 44, 24), (96, 62, 36), (120, 80, 46), (150, 106, 64), (180, 134, 88)], bevel=2)
    for y in range(23, 78):
        for x in range(291, 366):
            h = (x * 7 + y * 13 + (x * y) % 7) % 11
            c.set(x, y, (178, 128, 76) if h > 2 else (150, 104, 60) if h else (196, 150, 96))
    notes = ((294, 26, 16, 18, 'p'), (334, 24, 18, 14, 'y'), (306, 54, 18, 18, 'p'), (348, 56, 16, 18, 'n'), (320, 36, 16, 14, 'p'))
    for (x0, y0, w, h, kind) in notes:
        col = {'p': (236, 230, 212), 'y': (232, 222, 150), 'n': (214, 204, 176)}[kind]
        c.rect(x0 + 2, y0 + 2, x0 + w + 2, y0 + h + 2, (110, 72, 40))
        c.rect(x0, y0, x0 + w, y0 + h, col); c.rect(x0, y0, x0 + w, y0, mix(col, (255, 255, 255), .5))
        if kind == 'p':
            c.rect(x0 + 2, y0 + 2, x0 + w - 2, y0 + h - 5, (70, 64, 70))
            c.rect(x0 + 2, y0 + h - 5, x0 + w - 2, y0 + h - 5, (90, 84, 90))
            ell(c, x0 + w / 2, y0 + 7, 3, 3.5, (130, 120, 110)); ell(c, x0 + w / 2, y0 + h - 6, 5, 3, (110, 100, 96), cond=lambda xx, yy, y0=y0, h=h: yy < y0 + h - 5)
            c.rect(x0 + 2, y0 + h - 3, x0 + w - 4, y0 + h - 3, (150, 140, 130))
        else:
            for ly in range(y0 + 3, y0 + h - 1, 3):
                c.line(x0 + 2, ly, x0 + w - 3 - (ly % 4), ly, (120, 110, 100))
    pins = [(300, 30), (342, 28), (314, 58), (354, 60), (328, 40)]
    for (a, b) in ((0, 4), (4, 1), (4, 2), (2, 3), (1, 3)):
        c.line(*pins[a], *pins[b], (200, 30, 40))
    for (px_, py) in pins:
        sphere(c, px_, py, 2, 2, '#d02838')
    # filing cabinet with a fedora on top
    steel = [(36, 42, 38), (54, 62, 56), (72, 82, 74), (100, 112, 102), (130, 142, 130)]
    box(c, 312, 116, 364, 180, None, rp=steel, bevel=2)
    for y in (136, 158):
        c.rect(314, y, 362, y, steel[0]); c.rect(314, y + 1, 362, y + 1, steel[3])
    for y in (122, 143, 165):
        box(c, 330, y, 346, y + 5, '#c8b890'); c.rect(334, y + 8, 342, y + 9, (150, 150, 140)); c.rect(334, y + 8, 342, y + 8, (190, 190, 180))
    hat = [(30, 26, 26), (48, 42, 40), (66, 58, 54), (88, 78, 70), (112, 100, 90)]
    ell(c, 338, 114, 22, 3.4, hat[1]); ell(c, 337, 113, 20, 2.4, hat[2])
    sphere(c, 338, 106, 13, 8, None, rp=hat, cond=lambda x, y: y <= 112)
    c.rect(326, 109, 350, 111, (40, 26, 26)); c.rect(326, 109, 350, 109, (70, 46, 40))
    c.line(333, 99, 338, 102, hat[0]); c.line(338, 102, 343, 99, hat[0])
    # desk + green banker's lamp left
    dw = [(50, 30, 20), (74, 46, 30), (96, 62, 40), (124, 84, 54), (150, 108, 72)]
    box(c, 8, 120, 98, 134, None, rp=dw, bevel=2)
    c.rect(52, 126, 92, 133, dw[1]); c.rect(52, 126, 92, 126, dw[0]); ell(c, 72, 129, 3, 1.4, (200, 170, 100))
    for lx in (16, 80):
        box(c, lx, 135, lx + 10, 176, None, rp=dw)
    glow(c, 50, 118, 62, '#ffd890', .55, 40)
    c.rect(48, 104, 53, 118, (34, 56, 34)); c.rect(48, 104, 49, 118, (60, 90, 60))
    ell(c, 51, 119, 11, 3, (180, 150, 70)); ell(c, 50, 118, 9, 2, (220, 190, 100))
    gl = [(20, 70, 40), (30, 100, 56), (40, 130, 72), (80, 170, 110), (140, 214, 160)]
    c.poly([(32, 104), (70, 104), (62, 88), (40, 88)], gl[2])
    c.poly([(40, 88), (48, 88), (40, 104), (32, 104)], gl[4]); c.poly([(44, 88), (50, 88), (46, 104), (40, 104)], gl[3])
    c.poly([(60, 88), (62, 88), (70, 104), (64, 104)], gl[1])
    c.rect(32, 104, 70, 105, (200, 170, 80)); c.rect(40, 87, 62, 87, (200, 170, 80))
    c.rect(36, 106, 66, 106, (255, 236, 170))
    c.rect(64, 115, 80, 118, (236, 230, 212)); c.rect(66, 113, 82, 114, (220, 212, 190)); c.rect(62, 112, 78, 112, (200, 170, 110))
    box(c, 84, 108, 91, 118, '#c8c8d2')                              # whiskey glass
    c.rect(85, 113, 90, 117, (150, 96, 50)); c.rect(85, 113, 90, 113, (200, 140, 80))
    ell(c, 22, 118, 8, 2.4, (110, 110, 120)); ell(c, 22, 117, 6, 1.4, (70, 70, 80))
    c.rect(24, 116, 31, 117, (230, 226, 220)); c.rect(31, 116, 31, 117, (255, 120, 40)); c.set(32, 116, (255, 200, 120))
    # light stripes from the blinds onto the wall below the window and the floor
    for k in range(6):
        for y in range(120 + k * 10, 123 + k * 10):
            for x in range(104 + k * 8, 288 - k * 8):
                _tint(c, x, y, (255, 220, 160), .16 if y < 144 else .2)
    for k in range(6):
        for y in (150 + k * 8, 151 + k * 8):
            for x in range(112 + k * 16, 280 - k * 4):
                _tint(c, x, y, (255, 220, 160), .22)
    # cigarette smoke curling up from the ashtray
    _smoke(c, 32, 115, 30, t, (156, 150, 144), (112, 108, 106))
    shadow(c); vignette(c, .7)
    return c


def mafia(t):
    c = new()
    # dark red damask wall (half-drop fleur motif, 32-px repeat)
    for y in range(0, 112):
        for x in range(BW):
            ox = (x + (16 if (y // 32) % 2 else 0)) % 32 - 16; oy = y % 32 - 16
            d = abs(ox) + abs(oy) * 1.3
            base = (48, 12, 18)
            if 10 <= d < 12.5 or (abs(ox) < 1.5 and abs(oy) < 6) or (abs(oy) < 1.5 and abs(ox) < 4):
                base = (68, 20, 26)
            elif 12.5 <= d < 14 and oy < 0:
                base = (80, 30, 34)
            elif (ox * ox + (oy + 9) ** 2) < 7 or ((abs(ox) - 4) ** 2 + (oy + 3) ** 2) < 5:
                base = (64, 18, 24)                                 # fleur petals
            c.set(x, y, base)
    for x in range(BW):                                             # crown moulding
        c.set(x, 0, (90, 60, 36)); c.set(x, 1, (130, 92, 56)); c.set(x, 2, (60, 36, 24))
    wood = [(30, 18, 12), (44, 26, 18), (56, 34, 24), (90, 60, 36), (124, 86, 54)]
    c.rect(0, 112, 383, 143, wood[2]); c.rect(0, 112, 383, 113, wood[3]); c.rect(0, 112, 383, 112, wood[4])
    for x in range(0, BW, 48):
        c.rect(x + 8, 120, x + 39, 137, wood[1])
        c.rect(x + 8, 120, x + 39, 120, wood[0]); c.rect(x + 8, 120, x + 8, 137, wood[0])
        c.rect(x + 8, 137, x + 39, 137, wood[3]); c.rect(x + 39, 120, x + 39, 137, wood[3])
        c.rect(x + 12, 124, x + 35, 133, mix(wood[1], wood[2], .5))
    # portrait of the old Don + picture light
    glow(c, 292, 24, 40, '#ffd890', .45, 30)
    gold = [(110, 76, 24), (150, 110, 36), (200, 160, 60), (240, 204, 100), (255, 238, 160)]
    box(c, 264, 20, 320, 88, None, rp=gold, bevel=3)
    c.rect(270, 26, 314, 82, gold[0])
    for k in range(270, 315, 4):                                    # carved bead on the inner frame
        c.set(k, 25, gold[4]); c.set(k + 1, 83, gold[1])
    for (x, y) in ((266, 22), (318, 22), (266, 86), (318, 86)):
        sphere(c, x, y, 2.5, 2.5, None, rp=gold)
    c.rect(271, 27, 313, 81, (34, 26, 22))
    for y in range(27, 82):                                         # painterly backdrop: warm upper-left
        for x in range(271, 314):
            _tint(c, x, y, (90, 60, 40), max(0, .5 - math.hypot(x - 280, y - 34) / 50))
    c.poly([(276, 82), (278, 70), (286, 62), (300, 62), (308, 70), (310, 82)], (22, 20, 26))     # suit
    c.poly([(280, 82), (281, 72), (287, 64), (290, 64)], (40, 38, 46))
    c.poly([(289, 62), (297, 62), (293, 75)], (226, 220, 206)); c.rect(293, 65, 293, 75, (120, 20, 30))
    c.poly([(286, 62), (290, 62), (293, 76), (288, 70)], (14, 12, 18)); c.poly([(297, 62), (300, 62), (298, 70), (293, 76)], (14, 12, 18))
    skin = [(96, 62, 46), (130, 88, 64), (160, 116, 86), (190, 146, 112), (214, 176, 140)]
    sphere(c, 293, 48, 10, 13, None, rp=skin)
    ell(c, 293, 37, 11, 6, (34, 26, 24), cond=lambda x, y: y <= 39)
    c.rect(283, 37, 284, 44, (60, 56, 56)); c.rect(302, 37, 303, 44, (60, 56, 56))   # grey temples
    c.rect(287, 46, 290, 46, (28, 16, 14)); c.rect(296, 46, 299, 46, (28, 16, 14))
    c.rect(287, 44, 290, 44, (60, 40, 32)); c.rect(296, 44, 299, 44, (60, 40, 32))
    c.line(293, 46, 292, 52, skin[1]); c.set(293, 53, skin[1])
    c.rect(288, 56, 298, 56, (80, 46, 36)); c.rect(289, 57, 297, 57, skin[1])
    sphere(c, 304, 70, 2.5, 2.5, '#c01828')
    box(c, 282, 12, 304, 15, None, rp=gold); c.rect(292, 8, 293, 11, gold[1])
    # floor: parquet
    for y in range(144, 192):
        for x in range(BW):
            cell = ((x // 16) + (y // 8)) % 2
            col = (38, 24, 16) if cell else (46, 30, 20)
            if y % 8 == 0:
                col = (26, 16, 10)
            elif y % 8 == 1:
                col = (58, 38, 26) if cell else (64, 42, 28)
            elif x % 16 == 0:
                col = (30, 18, 12)
            c.set(x, y, col)
    # hanging lamp (sways) + light cone
    sw = (-4, 0, 4, 0)[t]
    c.line(192, 0, 192 + sw, 24, (40, 40, 40))
    for y in range(44, 186):
        w = (y - 40) * .55
        for x in range(int(192 + sw - w), int(192 + sw + w) + 1):
            e = abs(x - 192 - sw) / max(1, w)
            _tint(c, x, y, (255, 220, 140), .12 if e < .8 else .06, 16)
    glow(c, 192 + sw, 40, 72, '#ffd890', .45, 32)
    shade = [(16, 50, 28), (26, 80, 44), (36, 110, 60), (70, 150, 90), (120, 196, 140)]
    for y in range(24, 41):
        f = (y - 24) / 16
        hw = 12 + f * 12
        for x in range(int(192 + sw - hw), int(192 + sw + hw) + 1):
            u = (x - (192 + sw - hw)) / (2 * hw)
            c.set(x, y, shade[4] if u < .12 else shade[3] if u < .3 else shade[2] if u < .7 else shade[1] if u < .9 else shade[0])
    c.rect(168 + sw, 40, 216 + sw, 41, (200, 168, 76)); c.rect(180 + sw, 23, 204 + sw, 23, (200, 168, 76))
    c.rect(178 + sw, 42, 206 + sw, 42, (255, 236, 160)); c.rect(184 + sw, 43, 200 + sw, 43, (255, 250, 210))
    # poker table (left) with cards, chips, cigar
    felt = [(16, 60, 32), (24, 84, 46), (34, 110, 60), (48, 136, 76), (70, 160, 96)]
    ell(c, 56, 164, 56, 16, (70, 40, 22)); ell(c, 56, 160, 56, 16, (120, 76, 44))
    ell(c, 56, 159, 54, 14, (150, 100, 60), cond=lambda x, y: y < 152)
    ell(c, 56, 158, 50, 12, felt[1]); ell(c, 56, 157, 47, 10, felt[2])
    ell(c, 46, 154, 22, 4, felt[3])
    c.rect(8, 172, 104, 177, (60, 36, 20)); c.rect(20, 178, 26, 189, (46, 28, 16)); c.rect(86, 178, 92, 189, (46, 28, 16))
    for i, (cx, cy) in enumerate(((30, 152), (46, 156), (70, 152), (58, 160))):
        c.rect(cx, cy, cx + 5, cy + 7, (240, 236, 226)); c.rect(cx + 6, cy + 1, cx + 6, cy + 7, (150, 140, 130))
        c.rect(cx, cy, cx + 5, cy, (255, 255, 250))
        suit = (200, 20, 30) if i % 2 else (20, 20, 20)
        c.rect(cx + 2, cy + 3, cx + 3, cy + 4, suit); c.set(cx + 1, cy + 1, suit)
    for s_, (sx, n) in enumerate(((84, 4), (92, 3), (88, 5))):
        col = ((200, 30, 40), (240, 240, 240), (30, 30, 30), (220, 180, 50))[s_ + 1 if s_ else 0]
        for i in range(n):
            y = 156 - i * 2 - (s_ == 2) * 3
            c.rect(sx, y, sx + 6, y, col); c.rect(sx, y + 1, sx + 6, y + 1, mix(col, (0, 0, 0), .4))
            c.set(sx + 3, y, mix(col, (255, 255, 255), .4))
    ell(c, 20, 156, 6, 2, (80, 80, 90)); ell(c, 20, 155, 4, 1, (50, 50, 60))
    c.rect(20, 154, 30, 155, (120, 80, 50)); c.rect(20, 154, 30, 154, (160, 110, 70)); c.rect(30, 154, 31, 155, (255, 120, 40))
    # side table with whiskey + decanter
    box(c, 320, 136, 362, 140, None, rp=[(50, 30, 18), (70, 44, 26), (90, 58, 34), (120, 82, 50), (150, 108, 70)])
    cyl(c, 336, 141, 343, 176, '#4a2c1a')
    box(c, 328, 172, 351, 176, '#4a2c1a')
    box(c, 328, 124, 335, 135, '#d2c8be'); c.rect(329, 129, 334, 134, (190, 120, 50)); c.rect(329, 129, 334, 129, (240, 190, 120))
    glass = [(120, 70, 30), (160, 100, 50), (190, 130, 70), (230, 190, 140), (250, 236, 210)]
    sphere(c, 352, 126, 8, 9, None, rp=glass)
    c.rect(349, 112, 355, 117, (200, 200, 210)); c.rect(349, 112, 350, 117, (240, 240, 250))
    sphere(c, 352, 109, 3, 3, '#dcdce6')
    c.set(348, 121, (255, 250, 230)); c.set(347, 123, (255, 250, 230))
    # smoke layers drifting (translucent)
    for i in range(6):
        y0 = 52 + (i * 23) % 52; x0 = (60 + i * 64 + t * 8) % (BW + 64) - 32
        for x in range(x0, x0 + 48):
            yy = y0 + math.sin((x - x0) * .13 + i) * 3
            for dy in range(-2, 3):
                _tint(c, x, yy + dy, (130, 110, 110), (.16 if abs(dy) < 2 else .08) * math.sin((x - x0) / 48 * math.pi), 16)
    _smoke(c, 31, 152, 96, t, (140, 132, 130), (110, 102, 104), amp=.12, drift=.02)
    shadow(c); vignette(c, .8)
    return c


_RAW = dict(action_fantasy=action_fantasy, romance=romance, wuxia=wuxia, regression=regression, horror=horror,
            cyber_world=cyber_world, crime=crime, detective=detective, mafia=mafia, mystery=mystery)
SCENES = {k: (lambda t, f=f: fit_palette(f, t)) for k, f in _RAW.items()}     # <=250 colours per 4-frame loop
FRAME_MS = dict(action_fantasy=180, romance=220, wuxia=260, regression=300, horror=[900, 90, 1400, 120],
                cyber_world=150, crime=200, detective=240, mafia=320, mystery=260)
