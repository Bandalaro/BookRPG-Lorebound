"""Parts kit for rooms.py, part 1: registry, shared helpers, skies / far backs, wall + floor materials, light, fx.

Bake-time only (floats, noise, stage.py / bg.py helpers) - nothing here ships; the apps read rooms/atlas.json.
HD art 2 (2026-11-20): parts bake on a 384x192 canvas (rooms.BW/BH, FLOOR_Y 180). A part = fn(c, t, *args), t = loop
frame 0..3, where c is a Hi surface: the part code keeps its 192x96 coordinates, Hi rasterises its shapes at the native
384x192 resolution, and every helper marked native() (materials, floors, shading, books, barrels, canopies, bg.py /
stage.py helpers ...) draws straight on the native canvas with native-size detail. rooms.bake_part then runs refine()
(1-px native contour on object parts). Registered with
    P(name, cat, kind, tags, fn, *args)
  cat  = report category: back | wall | floor | arch | furn | prop | decor | light | fx
  kind = the SLOT SHAPE it fits (where it is drawn), so any part of a kind can replace any other.
  Slot table, native 384x192 px (192-space code coordinates are half of these):
    sky    full 0..151, opaque                     cloud  sky overlay
    far    horizon -> y 151, opaque                seadeco overlay on a sea horizon
    mid    exterior structure across the back, bottom at y 151
    frame  exterior near frame (side strips x 0..67 / 316..383 + top edge)
    wall   interior back wall 0..151, opaque       floor  y 152..191 (+ lip at 150..151)   rug  floor overlay
    big    back-wall piece, x 0..143 (drawn LEFT; the right slot mirrors it)
    tall   centre piece x 144..243, y 8..151       high   centre, y 12..111          low  centre, y 108..151
    side   floor prop, x 0..71 (drawn LEFT; mirrored for the right, +4 px)
    banner hanging at x 116..143 (mirrored pair)   emblem glyph on a banner          flag  pole at x 52..71
    hang   ceiling light at x 192                  wlight wall light at x 132 (mirrored pair)
    beam   light shafts                            fx     ambient animation
  Cast band (kept clear of solid pixels by rooms._keep / check): x 72..315 (76..311 checked), y >= 152; feet on FLOOR_Y 180.
  tags = genre families / uses; type recipes pull parts by tag (room_types.py).
Faction colours: draw with K1 (primary), K2 (trim), K3 (primary shade) - the runtime swaps them for the owning
faction's palette (rooms.FACTION_*).
"""
import functools, inspect, math, random
from lib import ramp, mix, _inside
import bg as _bg, stage as _stg
from bg import C, dmix
from stage import n2, vn2, gcol, PP, SW

# ======================================================================= HD art 2: 192-space code on a 384x192 canvas
NW, NH = 384, 192            # the baked part canvas (rooms.BW / BH)
BW, BH = 192, 96             # the space the part code below is written in; Hi maps it onto the native canvas


class Hi:
    """A 192x96 drawing surface over a native 384x192 canvas (rooms.bake_part hands every part one).
    Shapes are rasterised at the native resolution: ellipses, polygons and lines get smooth native edges and
    half-pixel positions; rect / set cover whole 2x2 cells. Helpers wrapped with native() (every material,
    shading and texture helper of the kit) draw straight on `n`, the native canvas, at 1-px detail."""
    w, h = BW, BH

    def __init__(self, n):
        self.n = n

    @property
    def px(self):
        return self.n.px

    @px.setter
    def px(self, v):
        self.n.px = v

    def _blk(self, X0, Y0, X1, Y1, col):
        px = self.n.px
        for Y in range(max(0, Y0), min(NH - 1, Y1) + 1):
            row = px[Y]
            for X in range(max(0, X0), min(NW - 1, X1) + 1):
                row[X] = col

    def set(self, x, y, col):
        if col is not None:
            X, Y = math.floor(2 * x + .5), math.floor(2 * y + .5)
            self._blk(X, Y, X + 1, Y + 1, col)

    def get(self, x, y):
        return self.n.get(math.floor(2 * x + .5), math.floor(2 * y + .5))

    def rect(self, x0, y0, x1, y1, col):
        if col is not None:
            self._blk(math.floor(2 * x0 + .5), math.floor(2 * y0 + .5), math.floor(2 * x1 + .5) + 1, math.floor(2 * y1 + .5) + 1, col)

    def ellipse(self, cx, cy, rx, ry, col, cond=None):
        rx, ry = abs(rx), abs(ry)
        if col is None or not rx or not ry:
            return
        px = self.n.px
        for Y in range(max(0, math.floor(2 * (cy - ry)) - 1), min(NH, math.ceil(2 * (cy + ry)) + 3)):
            v = (Y - .5) / 2; dy = ((v - cy) / ry) ** 2
            if dy > 1:
                continue
            for X in range(max(0, math.floor(2 * (cx - rx)) - 1), min(NW, math.ceil(2 * (cx + rx)) + 3)):
                u = (X - .5) / 2
                if ((u - cx) / rx) ** 2 + dy <= 1 and (cond is None or cond(u, v)):
                    px[Y][X] = col

    def line(self, x0, y0, x1, y1, col, thick=1):
        """Distance-based stroke, half-width thick/2 (192 px): a 1-px 192 line is 2 native px wide, smooth diagonals."""
        if col is None:
            return
        hw = thick / 2 - 1e-6; vx, vy = x1 - x0, y1 - y0; L2 = vx * vx + vy * vy
        px = self.n.px
        for Y in range(max(0, math.floor(2 * (min(y0, y1) - hw)) - 1), min(NH, math.ceil(2 * (max(y0, y1) + hw)) + 3)):
            v = (Y - .5) / 2
            for X in range(max(0, math.floor(2 * (min(x0, x1) - hw)) - 1), min(NW, math.ceil(2 * (max(x0, x1) + hw)) + 3)):
                u = (X - .5) / 2
                f = 0 if not L2 else max(0., min(1., ((u - x0) * vx + (v - y0) * vy) / L2))
                if math.hypot(u - x0 - vx * f, v - y0 - vy * f) <= hw:
                    px[Y][X] = col

    def poly(self, pts, col):
        if col is None:
            return
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        px = self.n.px
        for Y in range(max(0, math.floor(2 * min(ys)) - 1), min(NH, math.ceil(2 * max(ys)) + 2)):
            for X in range(max(0, math.floor(2 * min(xs)) - 1), min(NW, math.ceil(2 * max(xs)) + 2)):
                if _inside((X + .5) / 2, (Y + .5) / 2, pts):
                    px[Y][X] = col


def _cond(f):
    return (lambda X, Y: f((X - .5) / 2, (Y - .5) / 2)) if f else f


_CONV = dict(x=lambda v: int(2 * v) if float(v).is_integer() else 2 * v, X=lambda v: int(2 * v + 1) if float(v).is_integer() else 2 * v + 1,
             c=lambda v: 2 * v + .5, i=lambda v: int(math.floor(2 * v + .5)), L=lambda v: 2 * v, f=lambda v: v / 2, n=lambda v: 2 * v, C=_cond,
             P=lambda ps: [(2 * p[0] + .5, 2 * p[1] + .5) for p in ps], T=lambda s: (2 * s[0], 2 * s[1] + 1))


def native(spec='', fn=None):
    """Mark a helper as drawing on the native 384x192 canvas. Called with a Hi surface, its 192-space arguments are
    converted by `spec` ('name:code ...'): x range start 2v, X inclusive range end 2v+1, c centre 2v+.5, i integer
    position round(2v), L length 2v,
    f per-pixel frequency v/2, n count 2v, C cond(x, y) in 192 space, P point list, T (lo, hi) span.
    Called with a native canvas (from another native helper) the arguments pass through untouched."""
    def deco(fn):
        sp = dict(p.split(':') for p in spec.split())
        sig = inspect.signature(fn)

        @functools.wraps(fn)
        def g(c, *a, **k):
            if not isinstance(c, Hi):
                return fn(c, *a, **k)
            b = sig.bind(c.n, *a, **k)
            for name, code in sp.items():
                if b.arguments.get(name) is not None:
                    b.arguments[name] = _CONV[code](b.arguments[name])
            return fn(*b.args, **b.kwargs)
        g.native = True
        return g
    return deco(fn) if fn else deco


# bg.py / stage.py helpers (native 384x192 code) callable from the 192-space part code
grad = native('y0:x y1:X x0:x x1:X', _bg.grad)
ridge = native('base:x amp:L freq:f bottom:X', _bg.ridge)
glow = native('cx:c cy:c r:L ry:L', _bg.glow)
stars = native('n:n ymax:X xmin:x xmax:X', _bg.stars)
bricks = native('x0:x y0:x x1:X y1:X bw:L bh:L', _bg.bricks)
vignette = native('', _bg.vignette)
window_grid = native('x0:x y0:x x1:X y1:X w:L h:L gx:L gy:L', _bg.window_grid)
def tint(c, x, y, col, k):
    """stage.tint; on a Hi surface each of the cell's 4 native pixels is tinted on its own (keeps native texture)."""
    if not isinstance(c, Hi):
        return _stg.tint(c, x, y, col, k)
    X, Y = math.floor(2 * x + .5), math.floor(2 * y + .5)
    for yy in (Y, Y + 1):
        for xx in (X, X + 1):
            _stg.tint(c.n, xx, yy, col, k)



tint_rect = native('x0:x y0:x x1:X y1:X', _stg.tint_rect)
beam = native('top:T bot:T y0:x y1:X', _stg.beam)
flame = native('x:i y:i', _stg.flame)
torch = native('x:i y:i r:L', _stg.torch)
candle = native('x:i y:i glow_r:L', _stg.candle)
smoke = native('x:i y:i spread:L step:L', _stg.smoke)
persp_floor = native('y0:x y1:X vy:x', _stg.persp_floor)
def rockwall(c, x0, y0, x1, y1, base, seed, s=24, cond=None, strata=1., top=4):
    """Native rock / rubble wall (stage.rock_tex's signature): irregular stones 12..24 px (s clamped), each with a
    lit top-left face, a mid face, a shaded lower-right edge and a 1-px dark mortar joint; per-stone tone, stones
    lower in the box a step darker; flat tones only. With cond, the silhouette gets a lit / dark rim."""
    rp = ramp(base); top = max(2, min(4, top))
    s = max(12, min(24, s))
    x0, y0, x1, y1 = int(x0), int(y0), int(x1), int(y1)
    cl = _stg._cells(x0, y0, x1, y1, s * 1.15, s / strata * .85, seed)
    H = max(1, y1 - y0)
    for y in range(y0, y1 + 1):
        row = c.px[y] if 0 <= y < NH else None
        if row is None:
            continue
        for x in range(max(0, x0), min(NW - 1, x1) + 1):
            if cond and not cond(x, y):
                continue
            cell, gap, _, (px, py) = cl[x, y]
            if gap < .75:
                row[x] = rp[0]; continue
            ti = 2 if n2(*cell, seed + 2) < .55 else (1 if n2(*cell, seed + 3) < .5 else 3)
            if (py - y0) / H > .55 + n2(*cell, seed + 5) * .3:
                ti -= 1
            ti = max(1, min(top - 1, ti))
            f = ((x - px) * -.6 + (y - py) * -.8) / s
            if cl[x - 1, y - 1][0] != cell or cl[x - 2, y - 2][1] < .75 and cl[x - 2, y - 2][0] != cell:
                i = ti + 2                                            # lit top-left lip
            elif cl[x + 1, y + 1][0] != cell or cl[x + 2, y + 2][0] != cell:
                i = ti - 1                                            # shaded lower-right edge
            elif f > .22:
                i = ti + 1                                            # lit face
            elif f < -.3:
                i = ti - 1 if n2(*cell, seed + 7) < .6 else ti
            else:
                i = ti
            if gap < 1.6 and i == ti - 1 and cl[x + 1, y + 1][0] != cell:
                i = max(0, ti - 2) if n2(*cell, seed + 8) < .4 else i
            i = max(0, min(top, i))
            if cond:
                if not cond(x - 1, y) or not cond(x, y - 1):
                    i = min(4, top + (not cond(x, y - 1)))
                elif not cond(x + 1, y) or not cond(x, y + 1):
                    i = 0
            row[x] = rp[i]


rock_tex = native('x0:x y0:x x1:X y1:X s:L cond:C', rockwall)
arch_window = native('x0:x y0:x x1:X y1:X', _stg.arch_window)
rect_window = native('x0:x y0:x x1:X y1:X', _stg.rect_window)
shelf = native('x0:x y0:x x1:X y1:X', _stg.shelf)
lamp_post = native('x:i ytop:x ybot:X', _stg.lamp_post)
birds = native('pts:P', _stg.birds)
cloud = native('cx:c cy:c rx:L', _stg.cloud)
motes = native('n:n x0:x x1:X y0:x y1:X', _stg.motes)
peaks = native('base:x amp:L freq:f bottom:X', _stg.peaks)

K1, K2, K3 = (255, 0, 254), (0, 255, 254), (128, 0, 127)
_KEYS = {K1, K2, K3}
EDGED = {'big', 'tall', 'high', 'low', 'side', 'banner', 'emblem', 'flag', 'hang', 'wlight', 'frame', 'mid', 'mid2',
         'vehicle', 'boat', 'seadeco'} | {f'bay{i}' for i in range(4)}


def refine(b, w, kind):
    """Bake-time finish for object parts (rooms.bake_part, after the part is drawn over black (b) and white (w)):
    a 1-px native contour on the silhouette - the shadow side (right / bottom) darkened toward ink, the lit side
    (top / left) given a faint warm rim - so props read crisply against any wall at the native resolution.
    Every part first gets dechecker(): a 192-space dither that Hi drew as 2x2 checker cells becomes a flat mid tone,
    and a lone low-contrast 2x2 fleck (192-space grain / noise) shrinks to one native pixel."""
    dechecker(b.px, w.px)
    if kind not in EDGED:
        return
    bp, wp = b.px, w.px
    op = [[bp[y][x] == wp[y][x] for x in range(NW)] for y in range(NH)]          # opaque where both match
    ink, warm = (14, 10, 22), (255, 240, 210)
    out = []
    for y in range(NH):
        o, ou, od = op[y], op[y - 1] if y else None, op[y + 1] if y < NH - 1 else None
        for x in range(NW):
            if not o[x] or bp[y][x] in _KEYS:
                continue
            r_ = x < NW - 1 and not o[x + 1]
            d_ = od is not None and not od[x]
            l_ = x and not o[x - 1]
            u_ = ou is not None and not ou[x]
            if r_ or d_:
                out.append((x, y, ink, .38 if (r_ and d_) else .3))
            elif l_ or u_:
                out.append((x, y, warm, .14))
    for x, y, col, k in out:
        v = mix(bp[y][x], col, k)
        bp[y][x] = wp[y][x] = v
def dechecker(bp, wp):
    """2x2-cell checkers -> flat mid tone; isolated low-contrast 2x2 flecks -> a single native pixel (see refine)."""
    W2, H2 = NW // 2, NH // 2
    G = [[None] * W2 for _ in range(H2)]
    for j in range(H2):
        Y = 2 * j
        b0, b1, w0, w1 = bp[Y], bp[Y + 1], wp[Y], wp[Y + 1]
        for i in range(W2):
            X = 2 * i
            a = b0[X]
            if a == w0[X] and a == b0[X + 1] == b1[X] == b1[X + 1] == w0[X + 1] == w1[X] == w1[X + 1] and a not in _KEYS:
                G[j][i] = a
    rep = []
    for j in range(1, H2 - 1):
        gu, g, gd = G[j - 1], G[j], G[j + 1]
        for i in range(1, W2 - 1):
            a = g[i]
            if a is None:
                continue
            n4 = (gu[i], gd[i], g[i - 1], g[i + 1])
            dg = (gu[i - 1], gu[i + 1], gd[i - 1], gd[i + 1])
            for o in n4:
                if o is not None and o != a and sum(v == o for v in n4) >= 3:
                    if sum(v == a for v in dg) >= 2:
                        rep.append((i, j, tuple((p + q) // 2 for p, q in zip(a, o)), None))
                    elif sum(v == o for v in n4) == 4 and all(v == o for v in dg) and sum(abs(p - q) for p, q in zip(a, o)) < 110:
                        rep.append((i, j, o, a))
                    break
    for i, j, col, dot in rep:
        X, Y = 2 * i, 2 * j
        for yy in (Y, Y + 1):
            for xx in (X, X + 1):
                bp[yy][xx] = wp[yy][xx] = col
        if dot:
            bp[Y][X] = wp[Y][X] = dot


KIT = {}
FAMILIES = ('fantasy', 'noble', 'rustic', 'sacred', 'wuxia', 'modern', 'cyber', 'horror', 'nautical', 'nature',
            'desert', 'snow', 'under')


def P(name, cat, kind, tags, fn, *a, **k):
    assert name not in KIT, name
    KIT[name] = dict(fn=fn, a=a, k=k, cat=cat, kind=kind, tags=set(tags.split()))
    return name


def PV(prefix, cat, kind, tags, fn, variants):
    """{'key': args tuple | kwargs dict} -> ['prefix.key', ...]"""
    return [P(f'{prefix}.{key}', cat, kind, tags, fn, **v) if isinstance(v, dict) else P(f'{prefix}.{key}', cat, kind, tags, fn, *v)
            for key, v in variants.items()]


def flipped(fn):
    """Part written for the right side -> left-zone part."""
    def g(c, t, *a, **k):
        c.px = [r[::-1] for r in c.px]
        fn(c, t, *a, **k)
        c.px = [r[::-1] for r in c.px]
    return g


def ring(c, cx, cy, r, col, a0=0., a1=2 * math.pi):
    n = max(8, int(r * 8))
    for i in range(n + 1):
        a = a0 + (a1 - a0) * i / n
        c.set(cx + math.cos(a) * r, cy + math.sin(a) * r, col)


def hi(col, k=.3):
    return mix(C(col), (255, 240, 210), k)


def dk(col, k=.3):
    return mix(C(col), (10, 8, 24), k)


@native('x0:x y0:x x1:X y1:X')
def box(c, x0, y0, x1, y1, col, top=True):
    """Lit box: face, 1-px top highlight + a softer second row, 1-px right shade, a dark bottom edge."""
    col = C(col)
    c.rect(x0, y0, x1, y1, col)
    if top:
        c.rect(x0, y0, x1, y0, hi(col, .32)); c.rect(x0, y0 + 1, x1 - 1, y0 + 1, hi(col, .12))
        c.rect(x0, y0 + 1, x0, y1 - 1, hi(col, .1))
    c.rect(x1, y0 + 1, x1, y1, dk(col, .3)); c.rect(x1 - 1, y0 + 2, x1 - 1, y1, dk(col, .12))
    if y1 - y0 > 4:
        c.rect(x0, y1, x1, y1, dk(col, .35))


# ======================================================================= shared native drawing helpers (kit-local)
def _q(f, n, x, y):
    """f in 0..1 -> band index 0..n: solid bands, a short 25% / 50% / 75% ordered-dither ramp only at each band edge."""
    v = max(0., min(1., f)) * n
    i = int(v); fr = v - i
    th = (.62, .74, .86)
    if fr > th[2] or (fr > th[1] and (x + y) % 2 == 0) or (fr > th[0] and x % 2 == 0 and y % 2 == 0):
        i += 1
    return min(i, n)


def _at(stops, f):
    n = len(stops) - 1
    tt = max(0., min(1., f)) * n
    i = min(int(tt), n - 1)
    return mix(stops[i], stops[i + 1], tt - i)


def bmix(x, y, a, b, f, n=4):
    """Banded a -> b mix (16-bit: flat steps, dither only where two steps meet)."""
    return mix(C(a), C(b), _q(f, n, x, y) / n)


def bcol(stops, f, x, y, n=None):
    stops = [C(s) for s in stops]
    n = n or max(2, (len(stops) - 1) * 3)
    return _at(stops, _q(f, n, x, y) / n)


@native('y0:x y1:X x0:x x1:X')
def vgrad(c, y0, y1, stops, x0=0, x1=NW - 1, n=None):
    """Vertical banded gradient (native): about one step per 6 rows, 1-px dither seams."""
    n = n or max(len(stops) - 1, int(y1 - y0) // 6)
    st = [C(s) for s in stops]
    for y in range(int(y0), int(y1) + 1):
        f = (y - y0) / max(1, y1 - y0)
        row = c.px[y] if 0 <= y < NH else None
        if row is None:
            continue
        for x in range(max(0, int(x0)), min(NW - 1, int(x1)) + 1):
            row[x] = _at(st, _q(f, n, x, y) / n)


@native('x0:x y0:x x1:X y1:X bw:L bh:L')
def brickwall(c, x0, y0, x1, y1, base, mortar=None, bw=24, bh=12, seed=0, chip=.04):
    """Bevelled masonry at native size: per-brick tone and soft mottling, lit top / left bevel (2 px: bright then
    soft), shaded bottom / right, the odd chipped corner and hairline crack. Mortar recessed with a lit lower lip."""
    rp = ramp(C(base))
    mortar = C(mortar) if mortar else rp[0]
    ml = mix(mortar, rp[1], .45)
    for y in range(int(y0), int(y1) + 1):
        row = (y - y0) // bh
        v = (y - y0) % bh
        off = (bw // 2) * (row % 2)
        for x in range(int(x0), int(x1) + 1):
            u = (x - x0 + off) % bw
            bid = ((x - x0 + off) // bw) * 131 + row * 71
            if v == 0 or u == 0:
                c.set(x, y, ml if v == 0 and u and n2(x // 2, y, seed + 7) < .35 else mortar)
                continue
            r_ = n2(bid, 3, seed)
            tone = rp[2] if r_ < .55 else mix(rp[2], rp[1], .6) if r_ < .82 else mix(rp[2], rp[3], .5) if r_ < .95 else rp[1]
            m = vn2(x + bid * 7, y, 5, seed)                          # soft mottling inside the brick
            if m > .7:
                tone = mix(tone, rp[3], .22)
            elif m < .25:
                tone = mix(tone, rp[1], .22)
            if v == 1 or u == 1:
                tone = mix(tone, rp[4], .5)
            elif v == 2 or u == 2:
                tone = mix(tone, rp[4], .18)
            elif v == bh - 1 or u == bw - 1:
                tone = mix(tone, rp[0], .55)
            elif v == bh - 2 or u == bw - 2:
                tone = mix(tone, rp[0], .2)
            elif n2(x, y, seed) < .025:
                tone = mix(tone, rp[0], .3)
            if chip and n2(bid, 9, seed) < chip and u >= bw - 5 and v <= 3 + (bw - u) // 3:
                tone = mortar if u + v > bw - 3 else mix(mortar, rp[1], .5)
            if n2(bid, 13, seed) < chip * 1.5 and abs(u - bw // 2 - round(math.sin(v * .9 + bid) * 1.5)) == 0 and 2 < v < bh - 2:
                tone = mix(tone, rp[0], .5)                           # hairline crack
            c.set(x, y, tone)


@native('y0:x y1:X vy:x cx:c')
def pfloor(c, y0, y1, a, b, seam, mode='planks', k=5, vy=None, rows=3, fade=(10, 8, 18), fk=.3, seed=0, cx=NW / 2):
    """One-point perspective floor drawn at native size (vanishing point (cx, vy)): 1-px seams, a lit bevel on each
    board / tile, grain streaks and the odd knot along the boards, per-tile tone and a soft reflection on tiles."""
    a, b = C(a), C(b)
    seam = C(seam) if seam is not None else None
    vy = y0 - 56 if vy is None else vy
    R = rows * 160
    for y in range(int(y0), int(y1) + 1):
        d = y - vy
        sh = fk * (1 - (y - y0) / max(1, y1 - y0))
        row = c.px[y]
        for x in range(NW):
            u = (x - cx) / d * k
            iu = math.floor(u); fu = u - iu
            v = R / d
            if mode == 'planks':
                col = a if n2(iu, 0, seed) < .5 else b
                col = mix(col, hi(col, .3), .25) if n2(iu, 3, seed) < .2 else mix(col, seam, .12) if n2(iu, 3, seed) > .85 else col
                vv = v + n2(iu, 1, seed) * 3
                fv = vv - math.floor(vv)
                if fu < k / d or fv < R / d / d:
                    col = seam
                elif fu < 2.2 * k / d or fv < 2.2 * R / d / d:
                    col = hi(col, .16)
                elif fu > 1 - 1.4 * k / d:
                    col = dk(col, .14)
                else:
                    g = (fu * 9 + vn2(iu * 31, vv * 24, 3, seed) * 2.2 + n2(iu, 2, seed) * 3) % 1
                    if g < .07:
                        col = mix(col, seam, .32)
                    elif g < .12:
                        col = mix(col, seam, .14)
                    elif .55 < g < .6:
                        col = hi(col, .07)
                    kn = n2(iu, math.floor(vv), seed + 9)
                    if kn < .12:
                        kx, ky = .3 + kn * 3, .5
                        e = ((fu - kx) * d / k / 2.2) ** 2 + ((fv - ky) * d * d / R / 1.3) ** 2
                        if e < 1:
                            col = mix(col, seam, .55 if e < .35 else .25)
            else:
                iv = math.floor(v); fv = v - iv
                col = a if (iu + iv) % 2 else b
                t_ = n2(iu, iv, seed + 5)
                col = mix(col, hi(col, .25), .3) if t_ < .15 else mix(col, dk(col, .2), .3) if t_ > .88 else col
                if seam is None and (fu < k / d * .5 or fu > 1 - k / d * .5):
                    col = mix(a, b, .5)                   # one intermediate tone along the receding tile edges
                elif seam is not None and (fu < k / d * .9 or fv < R / d / d * .9):
                    col = seam
                elif seam is not None and (fv < R / d / d * 2.2 or fu < k / d * 2):
                    col = hi(col, .14)
                elif fu > 1 - k / d * 1.1 or fv > 1 - R / d / d * 1.1:
                    col = dk(col, .1)
                elif .3 < fu < .45 and .25 < fv < .4:
                    col = hi(col, .05)
            row[x] = mix(col, fade, sh)


def puff(c, cx, cy, rx, col, shade, rim=None):
    """16-bit cloud: shaded underside, body, a warm lit crown."""
    col, shade = C(col), C(shade)
    rim = rim or hi(col, .35)
    lobes = ((0, 0, 1, .3), (-.35, -.2, .45, .32), (.2, -.27, .42, .34), (.6, -.04, .3, .22), (-.7, .02, .3, .18))
    for dx, dy, sx, sy in lobes:
        c.ellipse(cx + dx * rx, cy + dy * rx, sx * rx, sy * rx, shade)
    for dx, dy, sx, sy in lobes:
        c.ellipse(cx + dx * rx - 1, cy + dy * rx - 2, sx * rx * .94, sy * rx * .8, col)
    for dx, dy, sx, sy in lobes[1:3]:
        c.ellipse(cx + dx * rx - 2, cy + dy * rx - 3, sx * rx * .6, sy * rx * .45, rim)


def fir(c, x, base, h, col, lit=None, snow=None):
    """Small far conifer: tiers, a lit left edge, optional snow on the tier tops."""
    col = C(col); lit = lit or hi(col, .2)
    c.rect(x, base - 1, x, base, dk(col, .3))
    for i in range(h):
        y = base - 2 - h + i
        w = (i % 4 + 1) * .5 + i * .22
        c.rect(x - w, y, x + w, y, col)
        c.set(x - w, y, lit)
        if snow and i % 4 == 0:
            c.rect(x - w, y, x, y, snow)


# ======================================================================= sky / cloud
def sky(c, t, stops, y1=60, sun=None, starn=0):
    vgrad(c, 0, y1, stops, 0, 191)
    c.rect(0, y1 + 1, 191, 75, C(stops[-1]))
    if starn:
        stars(c, starn, 4, 22, t)
    if sun:
        x, y, r, col, gr, gk = sun
        glow(c, x, y, gr, col, gk)
        if r:
            c.ellipse(x, y, r, r, C(col))
            c.ellipse(x - r * .2, y - r * .2, r * .62, r * .62, hi(col, .5))
            c.set(x - r * .4, y - r * .45, (255, 255, 250))


PV('sky', 'back', 'sky', 'eve', sky, dict(
    eve=(['#34406e', '#6a6890', '#c48c8a', '#f2b47c'], 60, (140, 52, 0, '#ffd08a', 60, .45)),
    gold=(['#5a6aa0', '#b09aa8', '#f0c090', '#ffe0a0'], 56, (60, 46, 8, '#ffecb4', 52, .5)),
    rose=(['#3a3464', '#7a5a8a', '#d0808c', '#f4a890'], 56, (100, 52, 0, '#ffc0a0', 60, .4)),
    dusk=(['#24285a', '#4a3e78', '#a8607a', '#f09a6a'], 60, None, 24),
    ember=(['#2a1c3a', '#6a2c4a', '#c0503c', '#f0903a'], 60, (96, 60, 0, '#ffb060', 68, .4))))
PV('sky', 'back', 'sky', 'day', sky, dict(
    day=(['#5a86c8', '#8ab0dc', '#c6daec', '#ecf0f0'], 60),
    noon=(['#4a7ec4', '#7aa6dc', '#c2dcf0'], 56),
    soft=(['#7aa6d6', '#a8c4e0', '#e8d8c0', '#f4c89a'], 60),
    pale=(['#8ab6dc', '#b4d0e6', '#e4ecee'], 52),
    hot=(['#5e94d4', '#8ab6e0', '#e6d6b0', '#f4cc90'], 52, (152, 18, 8, '#fffadc', 48, .6)),
    mint=(['#dcefe2', '#b8dcc8', '#8cbfa6'], 52)))
PV('sky', 'back', 'sky', 'grey', sky, dict(
    grey=(['#5a6274', '#808a9a', '#a8aeb8', '#c8c4c0'], 60),
    cold=(['#8ea4c4', '#b4c4da', '#dce4ee'], 56),
    fog=(['#7a8698', '#9aa6b4', '#c0c8cc'], 48)))
PV('sky', 'back', 'sky', 'night', sky, dict(
    night=(['#0c1030', '#1c2250', '#34386c'], 60, (148, 18, 8, '#f4ecd0', 28, .35), 44),
    smog=(['#1a1030', '#3a1a4a', '#6a2a5a', '#a04a5a'], 60),
    toxic=(['#10201c', '#1e3a30', '#3a5a40', '#6a7a4a'], 60),
    blood=(['#1a0c14', '#3a1220', '#6a1c28', '#a03a30'], 60, (48, 20, 10, '#ffd0b0', 32, .4), 20)))


def clouds(c, t, pts, col, shade, sp=1.):
    for cx, cy, rx in pts:
        puff(c, cx + PP[t] * sp, cy, rx, col, shade)


_cl = dict(a=((32, 16, 20), (120, 10, 16), (168, 24, 14)), b=((60, 12, 24), (144, 20, 18)), c=((16, 22, 14), (88, 8, 18), (180, 14, 16)))
for _k, _v in _cl.items():
    P(f'cloud.eve.{_k}', 'back', 'cloud', 'eve', clouds, _v, '#e8a8a0', '#b8808c')
    P(f'cloud.day.{_k}', 'back', 'cloud', 'day', clouds, _v, '#ffffff', '#c8d4e4')
    P(f'cloud.grey.{_k}', 'back', 'cloud', 'grey', clouds, _v, '#c8ccd4', '#9aa2b0')
P('cloud.night.wisp', 'back', 'cloud', 'night', clouds, ((40, 24, 24), (140, 12, 18)), '#3a3e6a', '#2a2c54', .6)
P('cloud.night.stars', 'back', 'cloud', 'night', lambda c, t: stars(c, 52, 9, 32, t))


# ======================================================================= far backs (fill horizon..75)
@native('y0:x y1:X')
def haze(c, y0, y1, col, k=.35, before=None):
    """Atmospheric depth (native): the layer fades into the distance colour toward y0 in 4 flat bands with 1-px
    seams. before = a snapshot of the canvas taken before the layer was drawn: only the layer's own pixels are
    hazed (never the sky behind it)."""
    col = C(col)
    for y in range(max(0, int(y0)), min(NH - 1, int(y1)) + 1):
        f = 1 - (y - y0) / max(1, y1 - y0)
        row = c.px[y]
        for x in range(NW):
            if before is None or row[x] != before[y][x]:
                q = _q(f, 4, x, y) / 4
                if q > 0 and row[x] is not None:
                    row[x] = mix(row[x], col, k * q)


def snap(c):
    return [r[:] for r in c.px]


BAYER4 = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]


def far_peaks(c, t, seed=4, col='#7a74a0', snow='#f0dce0', base=52, amp=24, col2=None, seed2=5, freq=.025):
    b4 = snap(c)
    peaks(c, base, amp, seed, col, snow=snow, snow_k=.4, freq=freq, bottom=75)
    haze(c, base - 4, base + 10, mix(C(col), (230, 220, 240), .5), .25, b4)
    if col2:
        peaks(c, base + 14, amp * .55, seed2, col2, snow=snow and mix(C(snow), C(col2), .15), snow_k=.3, freq=freq * 1.5, bottom=75)


def far_valley(c, t, pk=(4, '#7a74a0', '#f0dce0'), land=('#6a7c74', '#5a7058', '#4a6248'), seed=8, river=True):
    b4 = snap(c)
    peaks(c, 42, 18, pk[0], pk[1], snow=pk[2], snow_k=.35, freq=.025, bottom=44)
    haze(c, 30, 44, mix(C(pk[1]), (230, 226, 240), .5), .3, b4)
    vgrad(c, 42, 75, list(land), 0, 191)
    r = random.Random(seed)
    base = C(land[1])
    for i in range(90):
        fx_, fy = r.randint(0, 184), r.randint(46, 73)
        w = r.randint(4, 9) + (fy - 46) // 5
        fc = mix(base, r.choice(((220, 210, 90), (90, 150, 70), (150, 110, 60))), .4)
        c.rect(fx_, fy, fx_ + w, fy + (fy > 60), fc)
        c.rect(fx_, fy + 1 + (fy > 60), fx_ + w, fy + 1 + (fy > 60), dk(base, .25))
    if river:
        for x in range(BW):
            y = 52 + math.sin(x * .045 + seed) * 5 + x * .02
            c.set(x, y, (200, 220, 236)); c.set(x, y + 1, (150, 176, 210)); c.set(x, y + 2, (110, 140, 184))
    for i in range(8):
        hx_ = r.randint(8, 180); hy = r.randint(46, 58)
        c.rect(hx_, hy, hx_ + 3, hy + 1, (210, 200, 180)); c.set(hx_ + 3, hy + 1, (160, 150, 136))
        c.rect(hx_ - 1, hy - 1, hx_ + 4, hy - 1, (150, 70, 60)); c.rect(hx_, hy - 2, hx_ + 3, hy - 2, (176, 90, 72))


def far_sea(c, t, stops=('#7a8cb8', '#4a6494', '#2e4672'), sunx=60, glint=(255, 220, 160), rip=(150, 170, 210), y0=48, rock_=False):
    hz = int(y0 + (PP[t] if rock_ else 0))
    for y in range(hz, 76):
        f = (y - hz) / (75 - y0)
        for x in range(BW):
            col = bcol(stops, f, x, y, 6)
            near = sunx is not None and abs(x - sunx) < 6 + (y - y0) * .8
            if near and y % 2 == 0 and (x + (y * 7) % 13 + t * 3) % 9 < 3:
                col = glint if abs(x - sunx) < 3 + (y - y0) * .5 else mix(glint, col, .45)
            elif y % 3 == 0 and (x + (y * 13) % 31 + t * 3) % 31 < 2 + (y - hz) // 10:
                col = rip if not near else glint
            elif y % 3 == 1 and (x + (y * 13) % 31 + t * 3 + 1) % 31 < 2 + (y - hz) // 10:
                col = dk(bcol(stops, f, x, y, 6), .2)
            c.set(x, y, col)
    c.rect(0, hz, 191, hz, mix(C(stops[0]), (255, 255, 255), .35))


def far_pines(c, t, far='#5a7a80', mid='#3e5e5a', near='#2a443e', mist=True):
    b4 = snap(c)
    ridge(c, 42, 12, 12, far, .035, bottom=75)
    haze(c, 30, 50, hi(far, .4), .25, b4)
    ridge(c, 50, 10, 14, mid, .055, bottom=75, top_col=hi(mid, .12))
    r = random.Random(5)
    for i in range(70):
        x = r.randint(0, 191); y = r.randint(50, 68)
        fir(c, x, y + 6, 8 + r.randint(0, 4), near, mix(C(near), (200, 230, 200), .25))
    c.rect(0, 68, 191, 75, C(near))
    if mist:
        fx_mist(c, t, (44, 54), (210, 224, 226), .3)


def far_plain(c, t, land=('#b8a878', '#a09462', '#8a8052'), city=True):
    vgrad(c, 40, 75, list(land), 0, 191)
    haze(c, 40, 50, hi(land[0], .5), .3)
    r = random.Random(2)
    for i in range(100):
        x, y = r.randint(0, 184), r.randint(44, 73)
        w = r.randint(4, 10) + (y - 44) // 6
        c.rect(x, y, x + w, y, mix(C(land[1]), r.choice(((230, 210, 120), (110, 150, 70), (150, 110, 70))), .5))
    for x in range(BW):
        y = 68 - (x - 20) * .18 if x > 20 else 68
        if 42 <= y <= 75:
            c.set(x, y, hi(land[0], .5)); c.set(x, y + 1, hi(land[0], .3))
    if city:
        x = 104
        for w, h in ((6, 8), (4, 16), (8, 10), (4, 20), (6, 12), (10, 6), (4, 14)):
            bc = (110, 100, 120)
            c.rect(x, 42 - h, x + w, 42, bc); c.rect(x, 42 - h, x, 42, (136, 126, 146)); c.rect(x + w, 42 - h, x + w, 42, (92, 84, 104))
            c.set(x + w // 2, 42 - h - 1, (150, 60, 60)); c.set(x + w // 2, 42 - h - 2, (150, 60, 60))
            for wy in range(42 - h + 3, 40, 3):
                if (wy + x + (t if w == 4 else 0)) % 4:
                    c.set(x + 2, wy, (255, 220, 140))
            x += w + 2
        c.rect(100, 40, 160, 43, (96, 88, 106)); c.rect(100, 40, 160, 40, (120, 112, 130))


def far_skyline(c, t, seed=5, col=(86, 82, 112), lit='#f0d090', dark='#6a6690', hmin=20, hmax=40, base=75, p=.25, neon=False):
    r = random.Random(seed)
    col = C(col)
    x = 0
    while x < BW:
        w = r.randint(10, 18); h = r.randint(hmin, hmax)
        c.rect(x, base - h, x + w, base, col)
        c.rect(x, base - h, x, base, hi(col, .12)); c.rect(x + w, base - h, x + w, base, dk(col, .2))
        c.rect(x, base - h, x + w, base - h, hi(col, .2))
        window_grid(c, x + 2, base + 3 - h, x + w - 2, base - 2, lit, dark, x, p, t=t)
        top = r.random()
        if top < .25:
            c.rect(x + 2, base - h - 3, x + 5, base - h - 1, dk(col, .15))               # water tank / roof box
        elif top < .45:
            c.rect(x + w // 2, base - h - 6, x + w // 2, base - h - 1, dk(col, .1))      # antenna
        if neon and r.random() < .6:
            nc = r.choice(((255, 47, 160), (0, 220, 255), (255, 200, 60)))
            if r.random() < .5:
                on = (t + x) % 4
                c.rect(x + 2, base - h + 6, x + 3, base - h + 18, nc if on else dk(nc, .6))
                if on:
                    c.rect(x + 2, base - h + 6, x + 2, base - h + 18, hi(nc, .4))
            else:
                c.rect(x + 2, base - h - 1, x + w - 2, base - h - 1, nc); c.rect(x + 2, base - h - 2, x + w - 2, base - h - 2, dk(nc, .4))
            c.rect(x + w // 2, base - h - 8, x + w // 2, base - h - 2, (40, 36, 60)); c.set(x + w // 2, base - h - 9, (255, 60, 60) if t % 2 else (90, 30, 40))
        x += w + 2


@native('base:x rmin:L rmax:L')
def canopy(c, base, rmin, rmax, seed, col, gap=1.3, trunks=False):
    """A row of tree crowns on a solid band (native): each crown a lit ellipsoid with a ragged leafy edge and
    leaf-clump texture (4 ramp tones, light from the upper left); crowns overlap front over back."""
    r = random.Random(seed)
    col = C(col); rp = ramp(col)
    crowns = []
    x = -rmax + r.randint(0, rmax)
    while x < NW + rmax:
        rr = r.uniform(rmin * .75, rmax * 1.25)
        lobes = [(0, 0, 1.)] + [(r.uniform(-.75, .75), r.uniform(-.55, .05), r.uniform(.45, .72)) for _ in range(r.randint(2, 4))]
        crowns.append((x, base - rr * .55 + r.randint(-5, 5), rr, lobes))
        x += rr * gap * r.uniform(.75, 1.25)
    if trunks:
        for cx, cy, rr, _ in crowns:
            c.rect(cx - 2, cy, cx + 1, 151, rp[0]); c.rect(cx - 2, cy, cx - 2, 151, rp[1])
    c.rect(0, base + 4, NW - 1, 151, rp[1])
    back = [(cx + rr * .9, cy - rr * .35, rr * .8, lb) for cx, cy, rr, lb in crowns[::2]]
    for layer, items in ((1, back), (0, crowns)):                     # darker clusters behind, then the front row
        for cx, cy, rr, lobes in items:
            ry = rr * .8
            for y in range(max(0, int(cy - ry * 1.6) - 3), min(152, int(cy + ry) + 4)):
                for xx in range(max(0, int(cx - rr * 1.8) - 3), min(NW, int(cx + rr * 1.8) + 4)):
                    best = None
                    for lx, ly, ls in lobes:
                        nx, ny = (xx - cx - lx * rr) / (rr * ls), (y - cy - ly * rr) / (ry * ls)
                        d = nx * nx + ny * ny
                        if d <= 1 + (vn2(xx, y, 3, seed + layer) - .5) * .45 and (best is None or d < best[0]):
                            best = (d, nx, ny)
                    if best is None:
                        continue
                    d, nx, ny = best
                    L = -.5 * nx - .62 * ny + .55 * math.sqrt(max(0., 1 - d)) + (vn2(xx, y * 1.3, 2.6, seed + 1) - .5) * .5 - layer * .55
                    i = 0 if L < -.3 else 1 if L < .1 else 2 if L < .5 else 3 if L < .85 else 4
                    if not layer and d > .72 and -.5 * nx - .62 * ny > .45:
                        i = 4                                             # rim light on the upper-left edge
                    c.px[y][xx] = rp[i]


def far_forest(c, t, far, mid, near, seed=31):
    b4 = snap(c)
    canopy(c, 40, 4, 7, seed, far, 1.2)
    haze(c, 28, 46, hi(far, .3), .25, b4)
    canopy(c, 52, 6, 10, seed + 2, mid, 1.4, trunks=True)
    canopy(c, 66, 7, 11, seed + 4, near, 1.3)


def far_karst(c, t, col='#7a9a9a', col2='#567a78', seed=3):
    """Wuxia: tall thin misty peaks + a pagoda."""
    for i, (sd, cc, base, amp) in enumerate(((seed, col, 60, 44), (seed + 5, col2, 68, 32))):
        rp = ramp(cc)
        r = random.Random(sd)
        for k in range(7):
            cx = r.randint(0, 191); h = r.randint(int(amp * .5), amp); w = r.randint(8, 16)
            for y in range(base - h, 76):
                ww = w * (.35 + .65 * min(1, (y - (base - h)) / (h * .8))) + math.sin(y * .45 + k) * 1.4
                c.rect(cx - ww, y, cx + ww, y, rp[2]); c.rect(cx - ww, y, cx - ww * .4, y, rp[3]); c.set(cx + ww, y, rp[1])
                c.set(cx - ww, y, rp[4])
                if y % 9 == k % 9:
                    c.rect(cx - ww * .2, y, cx + ww * .5, y, rp[1])
            c.rect(cx - 4, base - h - 2, cx + 2, base - h, mix(rp[2], (40, 90, 60), .5)); c.set(cx - 2, base - h - 3, mix(rp[2], (60, 120, 80), .5))
        c.rect(0, base + 4, 191, 75, rp[2])
        fx_mist(c, t, (base - 12 + i * 4, base - 4, base + 2), (236, 242, 240), .5)
    for i, y in enumerate((28, 34, 40)):
        c.rect(140 - 2 * i, y, 152 + 2 * i, y + 1, (150, 50, 46)); c.set(139 - 2 * i, y - 1, (150, 50, 46)); c.set(153 + 2 * i, y - 1, (150, 50, 46))
        c.rect(142, y + 2, 150, y + 5, (220, 210, 190)); c.rect(145, y + 3, 147, y + 5, (90, 60, 50))
    c.rect(146, 22, 146, 27, (150, 50, 46))


def far_dunes(c, t, mesas=True, a='#e0b878', b='#d8a868', top='#f2d49a', rockc=(186, 130, 120)):
    c.rect(0, 52, 191, 75, C(a))
    b4 = snap(c)
    if mesas:
        for x0, x1, tp in ((8, 48, 34), (60, 80, 40), (120, 148, 38)):
            c.poly([(x0, 54), (x0 + 6, tp), (x1 - 6, tp), (x1, 54)], rockc)
            c.poly([(x0 + (x1 - x0) * .62, tp), (x1 - 6, tp), (x1, 54), (x0 + (x1 - x0) * .7, 54)], dk(rockc, .2))
            c.rect(x0 + 6, tp, x1 - 6, tp, hi(rockc)); c.rect(x0 + 6, tp + 1, x1 - 6, tp + 1, hi(rockc, .12))
            for y in range(tp + 4, 54, 5):
                c.line(x0 + 8, y, x1 - 8, y, dk(rockc, .14))
        haze(c, 30, 54, mix(C(a), (255, 240, 220), .4), .25, b4)
    ridge(c, 56, 8, 2, a, .02, top_col=top, bottom=75)
    ridge(c, 66, 10, 4, b, .03, top_col=top, bottom=75)
    for y in range(60, 76, 3):
        for x in range(BW):
            if math.sin(x * .12 + y * 1.3) > .82:
                c.set(x, y, dk(b, .1))


def pine(c, x, base, h, far=0.):
    """Conifer for 192x96 scenes (h ~ 14..28): trunk, stepped tiers lit on the left, snow on each tier."""
    col = mix((40, 70, 64), (150, 170, 190), far); snow = mix((244, 248, 252), (190, 200, 216), far)
    lit = mix(col, (150, 200, 170), .25); sh = dk(col, .25)
    c.rect(x, base - 3, x, base, mix((70, 50, 40), (150, 170, 190), far))
    for i in range(h):
        w = (i * .45) + .5 - (i % 5) * .35
        y = base - h - 3 + i
        c.rect(x - w, y, x + w, y, col)
        c.rect(x + w * .4, y, x + w, y, sh)
        c.set(x - w, y, lit)
        if i % 5 == 0:
            c.rect(x - w, y, x + w * .3, y, snow)
        elif i % 5 == 1:
            c.rect(x - w, y, x - w * .3, y, snow)


def far_snow(c, t, seed=6, pk='#8a9ab8', pines=True):
    b4 = snap(c)
    peaks(c, 48, 20, seed, pk, snow='#eef2f8', snow_k=.6, freq=.025, bottom=75)
    haze(c, 40, 62, (230, 236, 248), .3, b4)
    ridge(c, 62, 8, 3, '#dfe7f2', .035, top_col='#ffffff', bottom=75)
    if pines:
        for x in (60, 72, 116, 128, 140):
            pine(c, x, 66, 14, .55)
    vgrad(c, 68, 75, ['#e4ecf6', '#dce6f2'], 0, 191)


def far_hills(c, t, a='#7aa078', b='#5e8a5c', mill=False, land=('#7a9c58', '#6a8c4c')):
    ridge(c, 54, 12, 7, a, .03, bottom=75, top_col=hi(a, .2))
    r = random.Random(7)
    for i in range(14):
        x = r.randint(0, 191); y = 50 + r.randint(0, 10)
        if c.get(x, y) == C(a):
            c.ellipse(x, y, 2.5, 2, dk(a, .25)); c.set(x - 1, y - 1, hi(a, .2))
    ridge(c, 62, 8, 8, b, .05, bottom=75, top_col=hi(b, .2))
    vgrad(c, 68, 75, list(land), 0, 191)
    if mill:
        c.poly([(120, 62), (132, 62), (130, 42), (122, 42)], (200, 190, 170)); c.poly([(127, 62), (132, 62), (130, 42), (127, 42)], (170, 160, 144))
        c.poly([(120, 42), (126, 34), (132, 42)], (130, 70, 60)); c.rect(125, 54, 127, 61, (90, 70, 56))
        a_ = t * math.pi / 8
        for k in range(4):
            aa = a_ + k * math.pi / 2
            ex, ey = 126 + math.cos(aa) * 12, 42 + math.sin(aa) * 12
            c.line(126, 42, ex, ey, (110, 84, 60))
            c.line(126 + math.cos(aa) * 4 - math.sin(aa) * 2, 42 + math.sin(aa) * 4 + math.cos(aa) * 2, ex - math.sin(aa) * 2, ey + math.cos(aa) * 2, (220, 210, 190))
        c.set(126, 42, (60, 46, 36))
        for i in range(16):
            x, y = r.randint(0, 180), r.randint(62, 73)
            c.rect(x, y, x + r.randint(8, 18), y, r.choice(((210, 190, 90), (110, 150, 70), (160, 120, 70))))


def far_volcano(c, t, seed=17, col='#4a3a44', fire='#ff6a30', cx=100, front='#2e262e'):
    peaks(c, 60, 40, seed, col, freq=.0175, bottom=75)
    glow(c, cx, 20, 32, fire, (.4, .5, .45, .55)[t])
    for k, dx in enumerate((-6, 5)):
        x = cx + dx
        for y in range(22, 50):
            x += math.sin(y * .5 + k * 2) * .6 + (dx > 0) * .25 - (dx < 0) * .25
            on = (y + t * 3 + k) % 6
            c.set(x, y, (255, 160, 60) if on > 2 else (255, 96, 40)); c.set(x + 1, y, (190, 60, 30))
    smoke(c, cx, 16, t, 5, (90, 80, 90), .5, 5, 6)
    ridge(c, 66, 6, 9, front, .05, bottom=75, top_col=hi(front, .15))


def far_ruins(c, t, col=(70, 66, 84), glowc=None, seed=41):
    """Broken skyline: wasteland / cursed city."""
    r = random.Random(seed)
    col = C(col)
    x = 0
    while x < BW:
        w = r.randint(8, 18); h = r.randint(10, 40)
        for xx in range(x, x + w + 1):
            top = 75 - h + int(n2(xx // 2, 0, 7) * 10)
            c.rect(xx, top, xx, 75, col if xx > x else hi(col, .12))
            c.set(xx, top, hi(col, .2))
        for fy in range(75 - h + 10, 75, 8):
            c.rect(x + 1, fy, x + w - 1, fy, dk(col, .25))
        if r.random() < .4:
            gx = x + 2 + r.randint(0, max(0, w - 6))
            c.rect(gx, 75 - h + 12, gx + 1, 75 - h + 14, glowc or dk(col, .5))
        if r.random() < .3:
            c.line(x + w, 75 - h + 12, x + w + 5, 75 - h + 8, dk(col, .1))
        x += w + r.randint(2, 8)
    ridge(c, 70, 6, 5, dk(col, .3), .05, bottom=75, top_col=dk(col, .15))


def far_graves(c, t):
    ridge(c, 56, 16, 13, '#2a2c44', .025, bottom=75, top_col='#34365a')
    for x, h in ((24, 18), (68, 14), (140, 20), (176, 12)):
        c.rect(x, 60 - h, x + 1, 60, (20, 18, 30))
        for k, (dx, dy) in enumerate(((-6, -4), (6, -6), (-4, -10), (4, -12), (-8, -1))):
            y0 = 60 - h + 6 + (k % 2) * 2
            c.line(x, y0, x + dx, y0 + dy + 4, (20, 18, 30))
            c.line(x + dx, y0 + dy + 4, x + dx + (1 if dx > 0 else -1) * 2, y0 + dy + 2, (20, 18, 30))
    for i, x in enumerate(range(12, 184, 18)):
        y = 60 + (x * 7) % 10
        if i % 3 == 1:
            c.rect(x + 2, y - 8, x + 3, y, (70, 72, 90)); c.rect(x, y - 6, x + 5, y - 5, (70, 72, 90)); c.set(x + 2, y - 8, (96, 98, 118))
        else:
            c.rect(x, y - 6, x + 4, y, (70, 72, 90)); c.rect(x + 1, y - 7, x + 3, y - 7, (70, 72, 90))
            c.rect(x, y - 6, x, y, (96, 98, 118)); c.rect(x + 4, y - 6, x + 4, y, (52, 54, 70))
    ridge(c, 68, 4, 3, '#1c1e30', .06, bottom=75)
    fx_mist(c, t, (62, 70), (150, 160, 190), .3)


def far_castle(c, t):
    far_hills(c, t, '#6a8a70', '#507a54')
    s = (120, 116, 136); sl, sd = hi(s, .2), dk(s, .2)
    c.rect(68, 32, 120, 55, s); c.rect(60, 24, 70, 55, s); c.rect(118, 20, 128, 55, s); c.rect(90, 16, 98, 32, s)
    for x0, y0, w in ((60, 24, 10), (118, 20, 10), (90, 16, 8)):
        c.poly([(x0 - 2, y0), (x0 + w / 2, y0 - 10), (x0 + w + 2, y0)], (120, 60, 70))
        c.poly([(x0 + w / 2, y0 - 10), (x0 + w + 2, y0), (x0 + w / 2, y0)], (96, 46, 58))
        c.rect(x0, y0, x0, 55, sl); c.rect(x0 + w, y0, x0 + w, 55, sd)
        c.set(x0 + w / 2, y0 - 11, (220, 200, 120))
    for x in range(70, 118, 6):
        c.rect(x, 29, x + 2, 31, s)
    for y in range(38, 55, 6):
        c.rect(70, y, 117, y, dk(s, .08))
    for i, (x, y) in enumerate(((64, 32), (122, 28), (94, 22), (80, 40), (106, 42))):
        lit = (i + t) % 4
        c.rect(x, y, x + 1, y + 2, (255, 220, 140) if lit else (60, 54, 72))
        if lit:
            c.set(x, y, (255, 246, 200))
    c.rect(68, 32, 68, 55, sl); c.poly([(91, 55), (91, 46), (94, 43), (97, 46), (97, 55)], (60, 50, 60))


def far_terraces(c, t):
    """Wuxia / east: terraced fields stepping up a hillside."""
    b4 = snap(c)
    ridge(c, 44, 12, 9, '#7a9e8c', .025, bottom=75, top_col='#9ab8a6')
    haze(c, 30, 50, (220, 236, 230), .25, b4)
    for i, y in enumerate(range(48, 76, 6)):
        fc = (96, 150, 90) if i % 2 else (120, 170, 100)
        for x in range(BW):
            off = math.sin(x * .035 + i) * 4
            c.rect(x, y + off, x, y + off + 6, fc)
            c.set(x, y + off, mix(fc, (190, 226, 230), .55) if (x + i * 7 + t * 3) % 23 else (240, 250, 250))
            c.set(x, y + off + 6, dk(fc, .3))


def far_megacity(c, t):
    far_skyline(c, t, 9, (30, 26, 56), '#40e0ff', '#241e48', 28, 60, 75, .3, True)
    far_skyline(c, t, 12, (18, 16, 38), '#ff4fa0', '#14122c', 12, 32, 75, .2, True)
    for y in (28, 44):
        x = (t * 18 + y * 5) % 220 - 16
        c.rect(x, y, x + 6, y, (255, 240, 200)); c.rect(x + 1, y + 1, x + 5, y + 1, (60, 56, 80)); c.set(x - 1, y, (255, 80, 80))


def far_factory(c, t, body=(74, 72, 86), stack=(90, 70, 70), lit=(255, 210, 120), lay=0, band=(190, 60, 50), fume=(150, 150, 160)):
    body, stack = C(body), C(stack)
    c.rect(0, 52, 191, 75, dk(body, .2))
    for x0, w, h in (((4, 40, 18), (60, 52, 24), (128, 60, 16)), ((0, 60, 24), (68, 36, 14), (112, 76, 28)), ((8, 28, 30), (44, 80, 16), (132, 52, 22)))[lay]:
        c.rect(x0, 60 - h, x0 + w, 75, body); c.rect(x0, 60 - h, x0 + w, 60 - h, hi(body, .25))
        for sx in range(x0, x0 + w - 6, 8):                         # sawtooth roof
            c.poly([(sx, 60 - h), (sx + 6, 60 - h - 4), (sx + 6, 60 - h)], dk(body, .1)); c.set(sx + 6, 60 - h - 4, hi(body, .3))
        for i, x in enumerate(range(x0 + 4, x0 + w - 4, 8)):
            on = (i + x0) % 3
            c.rect(x, 66 - h, x + 3, 69 - h, lit if on else dk(body, .45))
            if on:
                c.rect(x, 66 - h, x + 3, 66 - h, hi(lit, .4))
        c.rect(x0, 60 - h, x0, 75, hi(body, .1)); c.rect(x0 + w, 60 - h, x0 + w, 75, dk(body, .25))
    for x, h in (((24, 32), (88, 44), (100, 36), (160, 28)), ((16, 44), (44, 32), (128, 50), (176, 36)), ((20, 48), (72, 28), (116, 34), (148, 40), (168, 30)))[lay]:
        c.rect(x, 60 - h, x + 4, 60, stack); c.rect(x, 60 - h, x, 60, hi(stack, .15)); c.rect(x + 4, 60 - h, x + 4, 60, dk(stack, .2))
        c.rect(x, 60 - h + 3, x + 4, 60 - h + 5, band); c.rect(x - 1, 60 - h, x + 5, 60 - h, dk(stack, .3))
        smoke(c, x + 2, 56 - h, t, 5, fume, .45, 4, 6)


P('far.peaks.rose', 'back', 'far', 'peaks fantasy', far_peaks)
P('far.peaks.blue', 'back', 'far', 'peaks fantasy snow', far_peaks, 2, '#7a86a8', '#f4f6fa', 52, 36, '#5e6880', 5, .0225)
P('far.peaks.grey', 'back', 'far', 'peaks wuxia', far_peaks, 21, '#8aa0b4', None, 48, 24, '#6e8698', 22, .03)
P('far.peaks.bare', 'back', 'far', 'peaks desert', far_peaks, 13, '#a0786a', None, 52, 24, '#8a6456', 3)
P('far.peaks.dark', 'back', 'far', 'peaks horror', far_peaks, 8, '#3a3852', '#8a8ca8', 52, 32, '#2a2840', 6)
P('far.valley', 'back', 'far', 'valley fantasy', far_valley)
P('far.valley.green', 'back', 'far', 'valley fantasy', far_valley, (9, '#6a7a9a', '#eef2f8'), ('#7a8a6a', '#6a7a52', '#56663e'), 3)
P('far.valley.dry', 'back', 'far', 'valley desert', far_valley, (13, '#a0786a', None), ('#b09a70', '#a08a5c', '#8a744a'), 6, False)
P('far.sea.blue', 'back', 'far', 'sea nautical', far_sea)
P('far.sea.teal', 'back', 'far', 'sea nautical', far_sea, ('#7ab0b0', '#3e7e86', '#245a66'), 60, (255, 236, 190), (170, 220, 214))
P('far.sea.steel', 'back', 'far', 'sea nautical', far_sea, ('#8a94a8', '#5a6680', '#3a4660'), None, (236, 232, 220), (176, 186, 204))
P('far.sea.deep', 'back', 'far', 'sea ship nautical', far_sea, ('#3a6aa4', '#284e86', '#1e3c6c'), None, (210, 230, 250), (210, 230, 250), 52, True)
P('far.sea.night', 'back', 'far', 'sea ship nautical horror', far_sea, ('#2a3460', '#1a2248', '#101634'), 148, (244, 236, 208), (90, 104, 150), 52, True)
P('far.pines', 'back', 'far', 'woods fantasy snow', far_pines)
P('far.pines.dark', 'back', 'far', 'woods horror', far_pines, '#3a4660', '#262e44', '#161c2c')
P('far.plain.city', 'back', 'far', 'plain fantasy', far_plain)
P('far.plain.grass', 'back', 'far', 'plain fantasy rustic', far_plain, ('#8ab070', '#76a05e', '#628a4e'), False)
P('far.plain.dust', 'back', 'far', 'plain desert', far_plain, ('#c8a070', '#b48c5e', '#9a764e'), False)
P('far.skyline.dusk', 'back', 'far', 'skyline modern', far_skyline)
P('far.skyline.b', 'back', 'far', 'skyline modern', far_skyline, 11)
P('far.skyline.day', 'back', 'far', 'skyline modern', far_skyline, 13, (126, 140, 164), '#dfe8f4', '#9aa8c0', 16, 44, 75, .3)
P('far.skyline.night', 'back', 'far', 'skyline modern nightcity', far_skyline, 9, (52, 46, 80), '#ffd890', '#3a3460', 16, 48, 75, .35)
P('far.skyline.neon', 'back', 'far', 'skyline cyber nightcity', far_megacity)
P('far.skyline.neon2', 'back', 'far', 'skyline cyber nightcity', far_skyline, 21, (26, 22, 50), '#ff4fa0', '#1c183c', 24, 56, 75, .3, True)
P('far.skyline.neon3', 'back', 'far', 'skyline cyber nightcity', far_skyline, 33, (18, 34, 44), '#7affc8', '#122630', 20, 52, 75, .3, True)
P('far.skyline.neon4', 'back', 'far', 'skyline cyber nightcity', far_skyline, 47, (40, 26, 38), '#ffb040', '#2a1a28', 28, 60, 75, .25, True)
_fp = dict(green=('#7aa892', '#5a8c6e', '#3e6e4a'), gold=('#c8b47a', '#9a9a5a', '#6a7a40'), mist=('#8aa0b0', '#647e8c', '#44606a'),
           autumn=('#d09860', '#b0703c', '#7a4a2a'), deep=('#4a8672', '#2e6654', '#1e4a3c'), night=('#2e3a5a', '#1e2a44', '#141c30'))
for _k, _v in _fp.items():
    P(f'far.forest.{_k}', 'back', 'far', 'forest nature' + (' horror' if _k == 'night' else ''), far_forest, *_v)
    P(f'far.forest.{_k}2', 'back', 'far', 'forest nature' + (' horror' if _k == 'night' else ''), far_forest, *_v, 44)
P('far.karst', 'back', 'far', 'karst wuxia', far_karst)
P('far.karst.blue', 'back', 'far', 'karst wuxia', far_karst, '#8a98b8', '#64729a', 11)
P('far.karst.gold', 'back', 'far', 'karst wuxia', far_karst, '#b8a888', '#8a7c64', 7)
P('far.dunes', 'back', 'far', 'dunes desert', far_dunes)
P('far.dunes.open', 'back', 'far', 'dunes desert', far_dunes, False)
P('far.dunes.red', 'back', 'far', 'dunes desert', far_dunes, True, '#c88a60', '#b87850', '#e0a878', (140, 80, 80))
P('far.snow', 'back', 'far', 'snowfar snow', far_snow)
P('far.snow.open', 'back', 'far', 'snowfar snow', far_snow, 15, '#9aa6c4', False)
P('far.hills', 'back', 'far', 'hills rustic fantasy', far_hills)
P('far.hills.mill', 'back', 'far', 'hills rustic', far_hills, '#8aa878', '#6e945c', True)
P('far.hills.autumn', 'back', 'far', 'hills rustic wuxia', far_hills, '#c09a60', '#a07a44', False, ('#9a9050', '#8a8044'))
P('far.volcano', 'back', 'far', 'volcano horror desert', far_volcano)
P('far.volcano.twin', 'back', 'far', 'volcano horror desert', far_volcano, 23, '#54404a', '#ff8a30', 60)
P('far.volcano.ash', 'back', 'far', 'volcano horror desert', far_volcano, 31, '#5a565e', '#ffc070', 132, '#3a363c')
P('far.volcano.black', 'back', 'far', 'volcano horror', far_volcano, 11, '#2e2630', '#ff4020', 84, '#1c161c')
P('far.volcano.left', 'back', 'far', 'volcano horror desert', far_volcano, 5, '#5a3c3c', '#ff7a20', 36, '#3a2626')
P('far.volcano.right', 'back', 'far', 'volcano horror', far_volcano, 41, '#44364e', '#ffa040', 156, '#2a2032')
P('far.volcano.violet', 'back', 'far', 'volcano horror magic', far_volcano, 29, '#3a3048', '#ff5a90', 116, '#241c30')
P('far.volcano.rust', 'back', 'far', 'volcano desert', far_volcano, 37, '#6a4638', '#ffd060', 68, '#4a2c22')
P('far.ruins', 'back', 'far', 'wasteland horror', far_ruins)
P('far.ruins.toxic', 'back', 'far', 'wasteland cyber', far_ruins, (40, 56, 50), (160, 255, 120))
P('far.ruins.red', 'back', 'far', 'wasteland horror', far_ruins, (88, 58, 56), (255, 130, 60), 57)
P('far.ruins.pale', 'back', 'far', 'wasteland modern', far_ruins, (116, 114, 128), None, 73)
P('far.ruins.night', 'back', 'far', 'wasteland cyber horror', far_ruins, (34, 32, 52), (255, 80, 120), 29)
P('far.graves', 'back', 'far', 'graves horror', far_graves)
P('far.castle', 'back', 'far', 'hills fantasy noble', far_castle)
P('far.terraces', 'back', 'far', 'terraces wuxia rustic', far_terraces)
P('far.factory', 'back', 'far', 'factory modern under', far_factory)
P('far.factory.rust', 'back', 'far', 'factory modern horror', far_factory, (104, 74, 62), (72, 58, 58), (255, 190, 110), 1, (220, 200, 190), (170, 150, 140))
P('far.factory.night', 'back', 'far', 'factory modern cyber', far_factory, (42, 46, 66), (60, 58, 80), (255, 226, 150), 2, (255, 80, 70), (110, 114, 140))
P('far.factory.pale', 'back', 'far', 'factory modern', far_factory, (150, 152, 160), (120, 110, 110), (250, 240, 200), 1, (200, 70, 60), (220, 220, 226))
P('far.factory.green', 'back', 'far', 'factory cyber horror', far_factory, (58, 76, 70), (50, 60, 58), (190, 255, 140), 2, (230, 220, 90), (150, 190, 150))


# sea overlays (docks)
def sd_ship(c, t):
    hull = (60, 56, 72)
    c.poly([(122, 40), (154, 40), (150, 47), (126, 47)], hull); c.rect(124, 40, 152, 40, hi(hull, .2)); c.rect(126, 46, 150, 47, dk(hull, .3))
    c.rect(132, 30, 140, 39, hull); c.rect(132, 30, 140, 30, hi(hull, .2)); c.rect(136, 22, 136, 29, hull)
    for x in range(133, 140, 3):
        c.set(x, 33, (255, 220, 140))
    c.rect(176, 24, 182, 48, (226, 220, 214)); c.rect(176, 24, 176, 48, (246, 242, 236)); c.rect(182, 24, 182, 48, (190, 184, 180))
    c.rect(176, 32, 182, 35, (190, 60, 60)); c.rect(176, 41, 182, 43, (190, 60, 60)); c.rect(174, 20, 184, 23, hull)
    if t % 2 == 0:
        glow(c, 179, 18, 18, '#fff4b0', .6, 8)
        c.poly([(181, 16), (191, 10), (191, 22)], (255, 240, 180))
    c.rect(177, 16, 181, 19, (255, 240, 180) if t % 2 == 0 else (150, 130, 90)); c.rect(176, 15, 182, 15, hull)


def sd_island(c, t):
    c.poly([(100, 48), (116, 34), (132, 30), (152, 36), (168, 48)], (84, 92, 110)); c.poly([(132, 30), (152, 36), (168, 48), (140, 48)], (70, 78, 96))
    c.poly([(116, 48), (132, 38), (156, 48)], (70, 110, 90)); c.line(116, 48, 132, 38, (96, 140, 110))
    c.rect(136, 18, 142, 33, (150, 144, 150)); c.rect(136, 18, 136, 33, (180, 174, 180))
    for y in (22, 28):
        c.rect(136, y, 142, y + 1, (170, 70, 60))
    c.rect(134, 16, 144, 17, (110, 104, 116)); c.rect(138, 13, 140, 15, (255, 220, 140) if t != 3 else (90, 80, 70))
    for px_, py in ((112, 38), (158, 40)):
        c.rect(px_, py - 8, px_, py, (70, 56, 50)); c.set(px_ + 1, py - 4, (70, 56, 50))
        for dx, dy in ((-4, 1), (4, 1), (-3, -1), (3, -1)):
            c.line(px_, py - 8, px_ + dx, py - 8 + dy + 1, (60, 110, 80))


def sd_town(c, t):
    r = random.Random(17)
    x = 88
    while x < 190:
        w, h = r.randint(6, 12), r.randint(6, 18)
        bc = (88, 80, 108)
        c.rect(x, 48 - h, x + w, 48, bc); c.rect(x, 48 - h, x, 48, hi(bc, .12))
        if r.random() < .5:
            c.poly([(x - 2, 48 - h), (x + w / 2, 48 - h - 6), (x + w + 2, 48 - h)], (110, 70, 76)); c.line(x - 2, 48 - h, x + w / 2, 48 - h - 6, (140, 90, 92))
        window_grid(c, x + 2, 51 - h, x + w - 2, 46, '#ffd890', '#5e587c', x, .4, gx=3, gy=4, t=t)
        x += w + 2
    c.rect(84, 46, 191, 48, (70, 64, 90)); c.rect(84, 46, 191, 46, (96, 90, 116))


def sd_fleet(c, t):
    for i, (x, y, s) in enumerate(((104, 48, 2), (132, 52, 2.8), (168, 46, 1.6))):
        yy = y + PP[(t + i) % 4] * .8
        c.poly([(x, yy), (x + 12 * s, yy), (x + 11 * s, yy + 2), (x + s, yy + 2)], (70, 50, 44)); c.rect(x, yy, x + 12 * s, yy, (100, 74, 60))
        c.rect(x + 6 * s, yy - 14 * s, x + 6 * s, yy, (70, 50, 44))
        sail = (240, 232, 214) if i != 1 else (200, 90, 70)
        c.poly([(x + 6 * s + 1, yy - 12 * s), (x + 14 * s + 1, yy - 2), (x + 6 * s + 1, yy - 2)], sail)
        c.line(x + 6 * s + 1, yy - 12 * s, x + 6 * s + 1, yy - 2, hi(sail, .3))
        c.poly([(x + 6 * s - 1, yy - 10 * s), (x + 6 * s - 1, yy - 2), (x + 1 * s, yy - 2)], dk(sail, .1))


def sd_cliffs(c, t):
    rock_tex(c, 112, 8, 191, 52, '#7a6e72', 31, 10, cond=lambda x, y: y > 52 - (x - 112) * .55 + math.sin(x * .3) * 3 and y > 12 + math.sin(x * .2) * 4)
    for x in range(120, 192):
        if (x + t * 2) % 10 < 4:
            c.set(x, 52, (220, 232, 244)); c.set(x + 1, 53, (180, 200, 222))
    c.rect(172, 4, 176, 16, (150, 144, 150)); c.rect(172, 4, 172, 16, (186, 180, 186)); c.rect(173, 6, 175, 8, (255, 220, 140))
    c.rect(171, 3, 177, 3, (90, 84, 96))


def sd_junk(c, t):
    """Eastern junk with battened sails."""
    y = 50 + PP[t] * .8
    hull = (90, 56, 44)
    c.poly([(116, y), (160, y), (154, y + 6), (122, y + 6)], hull); c.rect(156, y - 6, 162, y, hull); c.rect(112, y - 3, 118, y, hull)
    c.rect(118, y, 158, y, hi(hull, .25)); c.rect(122, y + 5, 154, y + 6, dk(hull, .3))
    for mx, h in ((128, 24), (144, 30)):
        c.rect(mx, y - h, mx, y, (60, 44, 36))
        for i in range(2, h - 1, 2):
            sc = (190, 70, 50) if i % 4 else (150, 50, 38)
            c.rect(mx - 6 - i // 8, y - h + i, mx + 8, y - h + i, sc)
        c.rect(mx - 6, y - h + 2, mx - 6, y - 3, (130, 44, 34))


for _n, _f, _tg in (('ship', sd_ship, 'nautical fantasy'), ('island', sd_island, 'nautical fantasy desert'), ('town', sd_town, 'nautical fantasy modern'),
                    ('fleet', sd_fleet, 'nautical fantasy'), ('cliffs', sd_cliffs, 'nautical fantasy snow'), ('junk', sd_junk, 'nautical wuxia')):
    P(f'seadeco.{_n}', 'back', 'seadeco', _tg, _f)


# ======================================================================= fx
def fx_motes(c, t, n, seed, x0, x1, y0, y1, col=(255, 240, 200), k=.6):
    motes(c, t, n, seed, x0, x1, y0, y1, col, k)


def fx_leaves(c, t, seed, n, cols):
    r = random.Random(seed)
    for i in range(n):
        x = (r.randint(0, 191) + t * 4 + SW[(t + i) % 4] * 2) % BW; y = (r.randint(0, 94) + t * 6) % 95
        col = cols[i % len(cols)]
        c.set(x, y, col); c.set(x + (1 if (t + i) % 2 else -1), y + 1, dk(col, .25))
        if i % 3 == 0:
            c.set(x + 1, y, hi(col, .3))


def fx_drift(c, t, seed, n, y0, y1, sp, col, tail_col=None):
    r = random.Random(seed)
    for i in range(n):
        x = (r.randint(0, 191) + t * sp) % BW; y = r.randint(y0, y1) + SW[(t + i) % 4] * 2
        c.set(x, y, col)
        if i % 3 == 0:
            c.set(x + 1, y, col)
        if tail_col:
            c.set(x - 1, y, tail_col); c.set(x - 2, y, tail_col) if i % 2 else None


def fx_rain(c, t, seed=23, n=60, col=(190, 210, 240), k=.5):
    r = random.Random(seed)
    for i in range(n):
        x0, y0 = r.randint(0, 191), r.randint(0, 95)
        ln = 4 + i % 3
        for j in range(ln):
            kk = k * (1 - j / (ln + 1) * .6)
            tint(c, (x0 - j // 2) % BW, (y0 + t * 24 - j) % BH, col, kk)
        if i % 7 == 0:
            sy = (y0 + t * 24) % BH
            if sy > 78:
                tint(c, x0 - 1, 93, col, k * .7); tint(c, x0 + 1, 93, col, k * .7)


def fx_snowfall(c, t, seed=16, n=68):
    r = random.Random(seed)
    for i in range(n):
        x = (r.randint(0, 191) + SW[(t + i) % 4] * 2 + t * 2) % BW; y = (r.randint(0, 95) + t * 4) % BH
        if i % 5 == 0:                                            # near flakes: a soft plus
            c.set(x, y, (255, 255, 255)); c.set(x - 1, y, (220, 228, 240)); c.set(x + 1, y, (220, 228, 240))
            c.set(x, y - 1, (220, 228, 240)); c.set(x, y + 1, (220, 228, 240))
        else:
            c.set(x, y, (255, 255, 255) if i % 3 else (220, 228, 240))


def fx_mist(c, t, ys, col=(236, 242, 246), k=.4):
    """Wisps: noise-shaped banks that drift sideways 4 px a frame."""
    for y0 in ys:
        for x in range(BW):
            v = vn2(x + t * 4 + y0 * 7, y0, 22, 3)
            h = (v - .3) * 9                                         # wisp half-thickness here
            if h <= 0:
                continue
            off = (vn2(x + t * 4, y0 + 50, 30, 5) - .5) * 4
            for dy in range(-int(h) - 1, int(h) + 2):
                f = 1 - abs(dy) / (h + 1)
                if f > 0:
                    dtint(c, x, y0 + off + dy, col, k * min(1, f * 1.4))


def fx_fireflies(c, t, seed, n, x0, x1, y0, y1, col='#d8ff70'):
    r = random.Random(seed)
    for i in range(n):
        x = r.randint(x0, x1) + SW[(t + i) % 4] * 2; y = r.randint(y0, y1) + SW[(t + i * 2 + 1) % 4] * 2
        if (t + i) % 4 != 3:
            glow(c, x, y, 6, col, .5); c.set(x, y, hi(col, .5)); c.set(x + 1, y, hi(col, .2))


def fx_birds(c, t, pts, col=(40, 36, 50)):
    birds(c, t, pts, col)


def fx_beams(c, t, shafts, col='#fff6c8', k=.18, y0=8):
    sh = (k - .02, k + .02, k, k + .04)[t]
    for i, (a, b) in enumerate(shafts):
        beam(c, a, b, y0, 95, col, sh * (1 - .2 * i))
        for j in range(3):                                         # dust caught in the shaft
            f = ((j * 37 + t * 9 + i * 13) % 80) / 80
            x = a[0] + (b[0] - a[0]) * f + (a[1] - a[0]) * ((j * 7 + t) % 10) / 10
            tint(c, x, y0 + (95 - y0) * f, col, .5)


def fx_embers(c, t, x, y, seed=3, n=8, spread=8, cols=((255, 200, 90), (255, 140, 50))):
    r = random.Random(seed)
    for i in range(n):
        yy = y - (i * 6 + t * 4) % 48; xx = x + r.randint(-spread, spread) + SW[(t + i) % 4] * 2
        c.set(xx, yy, cols[i % 2])
        tint(c, xx, yy + 1, cols[1], .5)


def fx_smoke(c, t, x, y, n=5, col=(200, 200, 206), k=.4, spread=2.4, step=6):
    smoke(c, x, y, t, n, col, k, spread, step)


def fx_haze(c, t, y0=56, y1=79, col=(160, 120, 200), k=.12):
    for y in range(y0, y1 + 1):
        for x in range(BW):
            v = vn2(x + t * 6, y * 2, 18, 7)
            if v > .45:
                dtint(c, x, y, col, k * min(1, (v - .45) * 5))


def fx_drip(c, t, x=124, col=(190, 230, 250)):
    dy = (16, 36, 60, 88)[t]
    c.set(x, dy, col); c.set(x, dy + 1, hi(col, .3)); c.set(x, dy - 1, dk(col, .35)); c.set(x, dy - 2, dk(col, .55))
    if t == 3:
        for dx, yy in ((-4, 86), (-6, 84), (4, 86), (6, 85)):
            c.set(x + dx, yy, col)


def fx_sparks(c, t, pts, col=(160, 230, 255)):
    for i, (x, y) in enumerate(pts):
        if (t + i) % 4 == 0:
            glow(c, x, y, 8, col, .5)
            for dx, dy in ((0, 0), (1, 1), (2, 2), (-1, 2), (-2, 4), (3, -1), (5, -2), (1, 4)):
                c.set(x + dx, y + dy, (255, 255, 255) if abs(dx) + abs(dy) < 4 else C(col))


def fx_bats(c, t, pts=((60, 16), (76, 22), (132, 12)), col=(24, 20, 34)):
    for i, (bx, by) in enumerate(pts):
        x = bx + PP[(t + i) % 4] * 4; y = by + SW[(t + i) % 4] * 2
        up = (t + i) % 2
        c.rect(x, y, x + 1, y + 1, col); c.set(x, y - 1, col); c.set(x + 1, y - 1, col)
        for s in (-1, 1):
            xo = x if s < 0 else x + 1
            if up:
                c.set(xo + s, y - 1, col); c.set(xo + 2 * s, y - 2, col); c.set(xo + 3 * s, y - 3, col); c.set(xo + 3 * s, y - 2, col)
            else:
                c.set(xo + s, y, col); c.set(xo + 2 * s, y + 1, col); c.set(xo + 3 * s, y + 1, col); c.set(xo + 4 * s, y + 2, col)


def fx_scan(c, t, col=(0, 220, 255), k=.1):
    """Cyber: a soft scanline sweeping down + flicker pixels."""
    y = 12 + t * 20
    tint_rect(c, 0, y - 1, 191, y - 1, col, k * .5); tint_rect(c, 0, y, 191, y + 2, col, k); tint_rect(c, 0, y + 3, 191, y + 3, col, k * .5)
    r = random.Random(t)
    for i in range(16):
        x, yy = r.randint(0, 191), r.randint(0, 74)
        tint(c, x, yy, col, .5)
        if i % 3 == 0:
            tint(c, x + 1, yy, col, .3)


P('fx.motes.warm', 'fx', 'fx', 'indoor warm fantasy noble rustic', fx_motes, 16, 6, 40, 156, 24, 88, (255, 220, 150), .5)
P('fx.motes.pale', 'fx', 'fx', 'indoor sacred study modern', fx_motes, 20, 4, 40, 156, 12, 88)
P('fx.motes.gold', 'fx', 'fx', 'indoor noble sacred wuxia', fx_motes, 14, 8, 40, 152, 12, 80, (255, 220, 140), .5)
P('fx.haze.warm', 'fx', 'fx', 'indoor warm rustic', fx_mist, (52, 62), (190, 170, 150), .16)
P('fx.haze.club', 'fx', 'fx', 'club cyber', fx_haze)
P('fx.haze.green', 'fx', 'fx', 'sewer horror under', fx_haze, 60, 80, (120, 200, 120), .12)
P('fx.leaves', 'fx', 'fx', 'outdoor nature forest', lambda c, t: (fx_leaves(c, t, 7, 20, ((200, 170, 70), (200, 170, 70), (170, 90, 40))), motes(c, t, 14, 9, 48, 148, 20, 80, (255, 255, 210), .5)))
P('fx.leaves.red', 'fx', 'fx', 'outdoor nature wuxia', fx_leaves, 21, 14, ((230, 160, 60), (200, 80, 60)))
P('fx.petals', 'fx', 'fx', 'outdoor nature wuxia noble', fx_leaves, 11, 20, ((250, 200, 210), (255, 240, 240)))
P('fx.fireflies', 'fx', 'fx', 'outdoor nature forest horror', fx_fireflies, 5, 14, 40, 152, 28, 80)
P('fx.wisps', 'fx', 'fx', 'horror crypt cave under', fx_fireflies, 9, 9, 40, 152, 20, 72, '#80e0ff')
P('fx.mist.low', 'fx', 'fx', 'outdoor nature horror wuxia nautical', fx_mist, (60, 70), (226, 240, 236), .28)
P('fx.mist.high', 'fx', 'fx', 'outdoor wuxia snow', fx_mist, (40, 48), (236, 242, 246), .4)
P('fx.mist.sea', 'fx', 'fx', 'outdoor nautical', fx_mist, (50, 66), (230, 226, 230), .25)
P('fx.birds', 'fx', 'fx', 'outdoor sky fantasy', fx_birds, ((60, 20), (72, 24), (140, 16)))
P('fx.birds.two', 'fx', 'fx', 'outdoor sky fantasy rustic', fx_birds, ((80, 16), (90, 20)))
P('fx.gulls', 'fx', 'fx', 'outdoor nautical', fx_birds, ((88, 24), (100, 30)), (240, 240, 240))
P('fx.gulls.three', 'fx', 'fx', 'outdoor nautical', fx_birds, ((40, 20), (128, 28), (140, 22)), (240, 240, 240))
P('fx.crows', 'fx', 'fx', 'outdoor horror', fx_birds, ((48, 12), (116, 18), (128, 14)), (16, 14, 22))
P('fx.bats', 'fx', 'fx', 'horror cave crypt', fx_bats)
P('fx.snowwind', 'fx', 'fx', 'outdoor snow peaks', fx_drift, 12, 36, 4, 88, 10, (240, 244, 250), (200, 210, 224))
P('fx.snowfall', 'fx', 'fx', 'outdoor snow', fx_snowfall)
P('fx.rain', 'fx', 'fx', 'outdoor storm wet', fx_rain)
P('fx.rain.heavy', 'fx', 'fx', 'outdoor storm wet', fx_rain, 31, 96, (200, 216, 240), .6)
P('fx.sand', 'fx', 'fx', 'outdoor desert', fx_drift, 14, 32, 68, 92, 12, (250, 226, 180), (226, 196, 150))
P('fx.ash', 'fx', 'fx', 'outdoor horror volcano', fx_drift, 8, 28, 8, 88, 6, (120, 110, 110))
P('fx.steam.vent', 'fx', 'fx', 'street modern under cyber', fx_smoke, 60, 80, 5, (200, 200, 210), .35, 3.2)
P('fx.drip', 'fx', 'fx', 'cave sewer under crypt', fx_drip)
P('fx.drip.green', 'fx', 'fx', 'sewer cyber', fx_drip, 60, (160, 255, 140))
P('fx.sparks', 'fx', 'fx', 'cyber tech under', fx_sparks, ((44, 24), (140, 40), (100, 12)))
P('fx.scan', 'fx', 'fx', 'cyber tech', fx_scan)
P('fx.scan.red', 'fx', 'fx', 'cyber tech horror', fx_scan, (255, 60, 80), .08)
P('fx.embers.air', 'fx', 'fx', 'forge warm volcano', fx_embers, 96, 80, 6, 18, 80)
P('fx.sparkle', 'fx', 'fx', 'club', lambda c, t: [(tint(c, x, y, (255, 255, 255), .8), i % 4 == 0 and [tint(c, x + dx, y + dy, (255, 255, 255), .45) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))])
                                                  for r in [random.Random(t)] for i, (x, y) in enumerate([(r.randint(0, 191), r.randint(0, 74)) for _ in range(26)])])

_B = lambda n, *a: P('beam.' + n, 'light', 'beam', 'beam', fx_beams, *a)
_B('two', (((48, 60), (68, 92)), ((112, 120), (128, 148))))
_B('one', (((80, 96), (60, 104)),), '#fff6c8', .16)
_B('right', (((132, 144), (100, 132)), ((60, 66), (36, 52))))
_B('wide', (((88, 104), (80, 116)),), '#fff4d0', .13, 0)
_B('cold', (((40, 52), (60, 84)), ((140, 148), (112, 132))), '#c8e0ff', .14)
_B('window', (((80, 112), (88, 140)),), '#fff6d8', .18, 62)


def grade(c, t, col, k):
    tint_rect(c, 0, 0, 191, 95, col, k)


GRADES = [None] + [P(f'grade.{n}', 'fx', 'grade', 'grade', grade, col, k) for n, col, k in (
    ('warm', (255, 170, 90), .10), ('cool', (90, 140, 255), .10), ('dim', (8, 6, 24), .16), ('moss', (120, 210, 130), .08), ('rose', (255, 120, 150), .08))]
VIG = {k: P(f'vig.{k}', 'fx', 'vig', 'vig', lambda c, t, k=k: vignette(c, k / 100)) for k in (20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70)}


# ======================================================================= wall materials (0..75)
def dtint(c, x, y, col, k, steps=6):
    """tint() with the strength posterised to 1/16 steps: smooth flat bands, no dither dots (steps is kept for callers).
    On a Hi surface each native pixel of the cell is tinted on its own."""
    if isinstance(c, Hi):
        X, Y = math.floor(2 * x + .5), math.floor(2 * y + .5)
        for yy in (Y, Y + 1):
            for xx in (X, X + 1):
                dtint(c.n, xx, yy, col, k, steps)
        return
    q = round(k * 16) / 16
    if q > 0:
        _stg.tint(c, int(round(x)), int(round(y)), col, q)


@native('y1:L')
def ceiling_shade(c, k=.45, y1=112, col=(20, 16, 30)):
    """Smooth falloff under the ceiling (native): fine flat bands with 1-px seams, darkest at the top."""
    col = C(col)
    for y in range(0, int(y1) + 1):
        f = (1 - y / max(1, y1)) ** 2.2
        row = c.px[y]
        for x in range(NW):
            q = _q(f, 8, x, y) / 8
            if q and row[x] is not None:
                row[x] = mix(row[x], col, k * q)


def _knot(c, kx, ky, rx, ry, base, seam):
    """Wood knot (native): dark heart, a ring, grain bending round it."""
    for y in range(int(ky - ry * 1.8), int(ky + ry * 1.8) + 1):
        for x in range(int(kx - rx * 1.6), int(kx + rx * 1.6) + 1):
            d = ((x - kx) / rx) ** 2 + ((y - ky) / ry) ** 2
            if d < .3:
                c.set(x, y, mix(seam, (10, 8, 18), .3))
            elif d < .7:
                c.set(x, y, dk(base, .3))
            elif d < 1.05:
                c.set(x, y, hi(base, .12) if y < ky else dk(base, .15))
            elif d < 2.2 and abs(d - 1.7) < .12:
                c.set(x, y, mix(c.get(x, y) or base, seam, .25))


def _nail(c, x, y, col):
    c.set(x, y, dk(col, .55)); c.set(x - 1, y - 1, hi(col, .35)); c.set(x + 1, y + 1, dk(col, .3))


@native()
def w_planks(c, t, a=(92, 60, 38), b=(84, 54, 34), seam=(52, 34, 24), h=(110, 76, 48), rail=True, pw=12):
    """Vertical board wall (native): per-board tone, wavy grain lines, lit left bevel / shaded right edge, staggered
    butt joints with nails, knots, a ceiling beam and a chair rail."""
    a, b, seam, h = C(a), C(b), C(seam), C(h)
    PW = pw * 2
    for x in range(NW):
        p = x // PW; u = x % PW
        base = a if p % 2 else b
        base = mix(base, h, .25) if n2(p, 5) < .25 else mix(base, seam, .15) if n2(p, 6) < .25 else base
        jy = 40 + int(n2(p, 7) * 80)
        for y in range(152):
            tone = vn2(p * 9, y, 40, 3)
            col = mix(base, h, .2) if tone > .64 else mix(base, seam, .1) if tone < .3 else base
            g = (u / PW * 3.2 + vn2(p * 53, y, 30, 4) * 1.8 + math.sin(y * .035 + p * 1.7) * .3) % 1
            if g < .05:
                col = mix(col, seam, .38)
            elif g < .1:
                col = mix(col, seam, .16)
            elif .52 < g < .56:
                col = mix(col, h, .22)
            if u == 0:
                col = seam
            elif u == 1:
                col = hi(base, .22)
            elif u == 2:
                col = hi(base, .08)
            elif u == PW - 1:
                col = dk(base, .3)
            elif u == PW - 2:
                col = dk(base, .12)
            if u and y == jy:
                col = seam
            elif u and y == jy + 1:
                col = hi(base, .16)
            elif u and y == jy - 1:
                col = dk(base, .18)
            c.px[y][x] = col
        if u == PW // 2:
            if n2(p, 11) < .35:
                _knot(c, x + int(n2(p, 13) * 6) - 3, 16 + int(n2(p, 12) * 100), 2.6, 1.7, base, seam)
            for ny in (jy - 5, jy + 5):
                _nail(c, x - PW // 2 + 5, ny, base); _nail(c, x + PW // 2 - 6, ny, base)
    c.rect(0, 0, NW - 1, 9, dk(seam, .12)); c.rect(0, 0, NW - 1, 0, dk(seam, .4)); c.rect(0, 10, NW - 1, 11, dk(seam, .4))
    c.rect(0, 8, NW - 1, 8, mix(seam, h, .3))
    ceiling_shade(c, .3, 80)
    if rail:
        rc = mix(a, seam, .7)
        c.rect(0, 36, NW - 1, 43, rc); c.rect(0, 36, NW - 1, 36, hi(h, .2)); c.rect(0, 37, NW - 1, 38, mix(rc, h, .45))
        c.rect(0, 41, NW - 1, 42, dk(rc, .15)); c.rect(0, 43, NW - 1, 43, dk(seam, .4)); c.rect(0, 44, NW - 1, 45, dk(seam, .15))
        for x in range(16, NW, 64):
            _nail(c, x, 40, rc)


@native()
def w_bricks(c, t, base='#7c7686', mortar='#3c3646', seed=11, wains=None, bw=16, bh=8, dark=.45, moss=None):
    brickwall(c, 0, 0, NW - 1, 151, base, mortar, bw=bw * 2, bh=bh * 2, seed=seed)
    ceiling_shade(c, dark, 112)
    if moss:
        moss = C(moss); mr = ramp(moss)
        for y in range(152):
            for x in range(NW):
                v = vn2(x, y, 24, 5)
                if v > .6 and n2(x, y, 2) < .4 + (v - .6) * 3:
                    col = mr[2] if n2(x // 2, y // 2, 3) < .7 else mr[1]
                    if vn2(x, y - 2, 24, 5) <= .6:
                        col = mr[3] if n2(x, y, 4) < .6 else mr[4]
                    c.set(x, y, col)
                    if v > .66 and y < 151 and vn2(x, y + 2, 24, 5) <= .6 and n2(x, y, 6) < .3:
                        c.set(x, y + 1, mr[0])
    if wains:
        wains = C(wains); wr = ramp(wains)
        for x in range(NW):
            u = x % 20
            for y in range(124, 152):
                g = vn2(x * .3, y * 2 + x // 20 * 40, 4, 7)
                col = wr[1] if g < .3 else wr[2]
                col = dk(wains, .4) if u == 0 else hi(wains, .18) if u == 1 else dk(wains, .15) if u == 19 else col
                c.px[y][x] = col
        c.rect(0, 118, NW - 1, 123, wr[3]); c.rect(0, 118, NW - 1, 118, wr[4]); c.rect(0, 119, NW - 1, 119, hi(wains, .3))
        c.rect(0, 122, NW - 1, 123, wr[1]); c.rect(0, 124, NW - 1, 124, wr[0]); c.rect(0, 116, NW - 1, 117, mix(wr[0], (10, 8, 18), .3))


@native()
def w_timber(c, t, plaster=(214, 196, 160), beam_=(74, 48, 32)):
    """Half-timbered wall (native): mottled plaster with fine cracks, oak posts / rails / braces with grain, pegs."""
    plaster, beam_ = C(plaster), C(beam_)
    pd = mix(plaster, (150, 130, 100), .5)
    for y in range(152):
        row = c.px[y]
        for x in range(NW):
            v = vn2(x, y, 28, 3) * .7 + vn2(x, y, 8, 9) * .15
            col = bmix(x, y, plaster, pd, v)
            if n2(x, y, 5) < .012:
                col = dk(col, .08)
            row[x] = col
    br = ramp(beam_)
    for x in range(0, NW, 128):                                      # diagonal braces (under the posts)
        for (x0, x1) in ((x + 14, x + 60), (x + 116, x + 74)):
            for k in range(-3, 4):
                c.line(x0 + k, 112, x1 + k, 48, br[1] if k == 3 else br[3] if k == -3 else br[2])
            for y in range(50, 111, 9):
                f = (112 - y) / 64
                gx = x0 + (x1 - x0) * f
                c.set(gx + (y // 9) % 3 - 1, y, br[1])
    for x in range(0, NW, 64):
        _stg.timber(c, x, 0, x + 11, 151, beam_, x, True)
    for y in (0, 40, 116):
        _stg.timber(c, 0, y, NW - 1, y + 7, beam_, y + 3, False)
        tint_rect(c, 0, y + 8, NW - 1, y + 9, (40, 30, 20), .25)
    for x in range(0, NW, 64):
        tint_rect(c, x + 12, 0, x + 13, 151, (40, 30, 20), .2)
        for y in (3, 43, 119):
            c.rect(x + 4, y + 1, x + 6, y + 3, br[0]); c.set(x + 4, y + 1, br[4])
    lo = mix(beam_, (120, 84, 54), .5); lr = ramp(lo)
    for x in range(NW):
        for y in range(124, 152):
            k = x % 16
            col = lr[1] if k == 0 else lr[3] if k == 1 else lr[2] if n2(x // 16, y // 3, 4) > .2 else lr[1]
            c.px[y][x] = col
    c.rect(0, 124, NW - 1, 125, lr[4]); c.rect(0, 126, NW - 1, 126, lr[0])
    ceiling_shade(c, .3, 60)


@native()
def w_plaster(c, t, a=(196, 170, 140), b=(184, 158, 130), skirt=(160, 132, 104), stripe=6, ceil=None):
    """Painted plaster (native): fine pin-stripe wallpaper of two tones, soft damp mottling, a moulded skirting."""
    a, b, skirt = C(a), C(b), C(skirt)
    S = stripe * 2
    for y in range(152):
        row = c.px[y]
        for x in range(NW):
            u = x % S
            col = a if (x // S) % 2 else (b if u % 2 == 0 or S >= 64 else mix(a, b, .5))
            m = vn2(x, y, 26, 4)
            if m > .7:
                col = mix(col, dk(b, .12), .4 if m > .78 else .2)
            elif m < .22:
                col = mix(col, hi(a, .2), .25)
            row[x] = col
    sk = ramp(skirt)
    c.rect(0, 120, NW - 1, 151, sk[2]); c.rect(0, 120, NW - 1, 120, sk[4]); c.rect(0, 121, NW - 1, 122, sk[3])
    c.rect(0, 126, NW - 1, 126, sk[1]); c.rect(0, 127, NW - 1, 127, sk[3]); c.rect(0, 118, NW - 1, 119, dk(a, .22))
    c.rect(0, 150, NW - 1, 151, sk[0])
    for x in range(NW):
        if n2(x // 3, 1, 8) < .3:
            c.set(x, 135 + int(n2(x // 3, 2, 8) * 10), sk[1])
    if ceil:
        ceil = C(ceil)
        c.rect(0, 0, NW - 1, 9, ceil); c.rect(0, 10, NW - 1, 11, hi(ceil, .3)); c.rect(0, 12, NW - 1, 12, dk(a, .25))
        c.rect(0, 13, NW - 1, 13, dk(a, .1))
    ceiling_shade(c, .22, 80)


@native()
def w_twotone(c, t, top=(214, 230, 224), low=(150, 196, 190), line=(120, 170, 166), rail=(190, 196, 200), ceil=(236, 240, 240), split=44):
    top, low, line, rail, ceil = C(top), C(low), C(line), C(rail), C(ceil)
    S = split * 2
    for y in range(152):
        row = c.px[y]
        for x in range(NW):
            v = vn2(x, y, 40, 2)
            row[x] = bmix(x, y, top, dk(top, .05), v * .5) if y < S else bmix(x, y, low, dk(low, .08), v * .7)
    c.rect(0, S + 6, NW - 1, S + 7, line); c.rect(0, S, NW - 1, S + 3, rail); c.rect(0, S, NW - 1, S, hi(rail, .5))
    c.rect(0, S + 1, NW - 1, S + 1, hi(rail, .2)); c.rect(0, S + 4, NW - 1, S + 5, dk(rail, .3)); c.rect(0, S - 1, NW - 1, S - 1, dk(top, .08))
    c.rect(0, 0, NW - 1, 9, ceil); c.rect(0, 10, NW - 1, 10, dk(ceil, .1)); c.rect(0, 11, NW - 1, 11, dk(ceil, .22))
    c.rect(0, 142, NW - 1, 151, dk(low, .3)); c.rect(0, 142, NW - 1, 142, hi(low, .15)); c.rect(0, 143, NW - 1, 143, dk(low, .15))
    for x in range(0, NW, 96):                                       # wall sockets / scuffs
        sx = x + 40 + int(n2(x, 1, 3) * 30)
        c.rect(sx, 128, sx + 6, 137, hi(low, .4)); c.rect(sx + 2, 131, sx + 2, 133, dk(low, .5)); c.rect(sx + 4, 131, sx + 4, 133, dk(low, .5))
        c.rect(sx + 6, 129, sx + 6, 137, dk(low, .1))
    ceiling_shade(c, .18, 72)


@native()
def w_drapes(c, t, a=(96, 20, 30), b=(140, 34, 44), top=(60, 14, 22), tass=(180, 140, 50)):
    """Heavy curtains (native): rounded folds shaded with a 5-tone ramp, sheen on the fold crests, a scalloped
    pelmet with gold cord and tassels."""
    a, b, top, tass = C(a), C(b), C(top), C(tass)
    rp = [dk(a, .35), a, mix(a, b, .5), b, hi(b, .22)]
    for y in range(148):
        row = c.px[y]
        for x in range(NW):
            s = math.sin(x * .1375 + math.sin(y * .025 + x * .01) * .3)
            L = (s + 1) * 2 - .3 * (1 - y / 148) ** 4
            i = max(0, min(4, int(L))); f = L - i
            col = rp[i] if f < .7 or i == 4 or (x + y) % 2 else rp[i + 1]
            if s > .93 and (y + x // 46) % 23 > 4:
                col = rp[4]
            row[x] = col
    tr = ramp(tass)
    for x in range(NW):                                              # scalloped pelmet
        yb = 16 + int(abs(math.sin(x * math.pi / 48)) * 8)
        for y in range(0, yb + 1):
            g = vn2(x, y, 6, 2)
            c.px[y][x] = top if g > .3 else dk(top, .15)
        c.set(x, yb, hi(top, .3)); c.set(x, yb - 1, hi(top, .12)); c.set(x, yb + 1, dk(a, .45)); c.set(x, yb + 2, dk(a, .2))
        c.set(x, 6, tr[2] if x % 4 else tr[4]); c.set(x, 7, tr[1])
    for x in range(0, NW, 48):
        c.rect(x, 18, x + 2, 28, tr[2]); c.rect(x, 18, x, 28, tr[4])
        c.rect(x - 3, 29, x + 5, 31, tr[3]); c.rect(x - 2, 32, x + 4, 36, tr[2])
        for k in range(-2, 5, 2):
            c.rect(x + k, 32, x + k, 37, tr[1])
        c.set(x - 1, 30, tr[4])
    c.rect(0, 148, NW - 1, 151, top)
    ceiling_shade(c, .2, 60)


@native()
def w_temple(c, t, stops=('#5a4a46', '#8a7466', '#a28a76'), line=(120, 100, 86), top=(60, 48, 42)):
    """Dressed ashlar (native): banded gradient courses, 1-px joints with a lit lip, worn arrises, chips."""
    vgrad(c, 0, 151, list(stops), 0, NW - 1)
    line, top = C(line), C(top)
    for i, y in enumerate(range(16, 151, 24)):
        c.rect(0, y, NW - 1, y, line); c.rect(0, y + 1, NW - 1, y + 1, hi(line, .3)); c.rect(0, y - 1, NW - 1, y - 1, dk(line, .1))
        for x in range((i % 2) * 48, NW, 96):
            c.rect(x, y + 2, x, min(151, y + 23), line); c.rect(x + 1, y + 2, x + 1, min(151, y + 23), hi(line, .2))
            c.rect(x - 1, y + 2, x - 1, min(151, y + 23), dk(line, .08))
        for x in range(NW):
            v = vn2(x, y * 3, 14, 6)
            if v > .7 and y + 22 <= 151:
                c.set(x, y + 3 + int(n2(x // 4, y, 4) * 18), dk(line, .1))
            if n2(x, y, 3) < .03 and y + 20 <= 151:
                yy = y + 4 + int(n2(x, y, 4) * 14)
                c.set(x, yy, dk(line, .2)); c.set(x + 1, yy + 1, hi(line, .25))
    c.rect(0, 0, NW - 1, 7, top); c.rect(0, 8, NW - 1, 8, hi(top, .25)); c.rect(0, 9, NW - 1, 9, dk(top, .2))


@native()
def w_rock(c, t, base='#463e54', seed=51, s=18, dark=.5, strata=None):
    rock_tex(c, 0, 0, NW - 1, 151, base, seed, s * 2)
    if strata:
        for y in range(20, 151, 28):
            for x in range(NW):
                if n2(x // 12, y, seed) < .7:
                    yy = y + int(math.sin(x * .05 + y) * 6)
                    _stg.tint(c, x, yy, strata, .38); _stg.tint(c, x, yy + 1, strata, .22); _stg.tint(c, x, yy + 2, strata, .1)
    for y in range(152):
        for x in range(NW):
            d = abs(x - 192) / 192
            dtint(c, x, y, (10, 8, 16), min(dark, d * d * dark + (.25 * max(0, 1 - y / 24))))
    r = random.Random(seed)
    rp = ramp(base)
    for i in range(20):
        x = r.randint(0, NW - 1); h = r.randint(12, 40)
        c.poly([(x - 8, 0), (x + 8, 0), (x, h)], rp[2])
        c.line(x - 5, 0, x - 1, h - 4, rp[3]); c.line(x - 4, 0, x - 1, h - 8, rp[4])
        c.line(x + 6, 0, x + 1, h - 5, rp[1]); c.line(x + 7, 0, x + 2, h - 8, rp[0])
        c.set(x, h, rp[3]); c.set(x, h + 1, mix(rp[3], (255, 255, 255), .3))


@native()
def w_metal(c, t, base=(70, 78, 96), lit=(0, 220, 255), pw=32, rivets=True, stripe=None):
    """Riveted plate wall (native): brushed panels, 1-px seams with a lit lip, domed rivets, a lit strip, mid rail."""
    base = C(base); b2 = dk(base, .18); PW = pw * 2
    for y in range(152):
        row = c.px[y]
        for x in range(NW):
            col = bmix(x, y, base, b2, y / 240 + ((x // PW) % 2) * .25)
            if n2(x // 9, y, 3) < .1:
                col = hi(col, .05)
            elif n2(x // 13, y, 4) < .06:
                col = dk(col, .06)
            row[x] = col
    for x in range(0, NW, PW):
        c.rect(x, 0, x, 151, dk(base, .5)); c.rect(x + 1, 0, x + 1, 151, hi(base, .22)); c.rect(x - 1, 0, x - 1, 151, dk(base, .2))
        if rivets:
            for y in (12, 80, 136):
                for rx in (x + 10, x + PW - 10):
                    c.rect(rx - 1, y - 1, rx + 1, y + 1, base)
                    c.set(rx - 1, y - 1, hi(base, .55)); c.set(rx, y - 1, hi(base, .35)); c.set(rx - 1, y, hi(base, .35))
                    c.set(rx + 1, y + 1, dk(base, .45)); c.set(rx + 1, y, dk(base, .25)); c.set(rx, y + 1, dk(base, .25))
                    c.set(rx + 2, y + 2, dk(base, .2))
    c.rect(0, 0, NW - 1, 7, dk(base, .5)); c.rect(0, 8, NW - 1, 8, dk(base, .3))
    c.rect(0, 88, NW - 1, 89, dk(base, .45)); c.rect(0, 90, NW - 1, 91, mix(base, b2, .5)); c.rect(0, 90, NW - 1, 90, hi(base, .3))
    c.rect(0, 92, NW - 1, 92, hi(base, .12)); c.rect(0, 93, NW - 1, 93, dk(base, .25))
    if lit:
        lit = C(lit)
        tint_rect(c, 0, 8, NW - 1, 23, lit, .1); tint_rect(c, 0, 10, NW - 1, 19, lit, .1)
        for x in range(0, NW):
            on = (x + t * 8) % 48 > 8
            c.set(x, 12, dk(lit, .3) if on else dk(lit, .6)); c.set(x, 13, hi(lit, .5) if on else dk(lit, .5))
            c.set(x, 14, lit if on else dk(lit, .55)); c.set(x, 15, dk(lit, .25) if on else dk(lit, .6))
    if stripe:
        stripe = C(stripe)
        for y in range(136, 152):
            for x in range(NW):
                col = stripe if ((x + y) // 12) % 2 else (30, 30, 34)
                if (x + y) % 12 == 0:
                    col = hi(col, .15) if col == stripe else dk(col, .2)
                c.px[y][x] = col
        c.rect(0, 134, NW - 1, 135, dk(base, .4)); c.rect(0, 136, NW - 1, 136, hi(stripe, .3))


@native()
def w_led(c, t):
    vgrad(c, 0, 151, ['#120a22', '#1e1036', '#2a1446'], 0, NW - 1)
    pal = [(255, 47, 160), (0, 220, 255), (255, 200, 60), (140, 80, 255)]
    for y in range(16, 96, 12):
        for x in range(8, 376, 12):
            k = (x // 12 + y // 12 + t) % 4
            on = (x * 7 + y * 3 + t * 5) % 5
            col = pal[k] if on else (40, 24, 60)
            c.rect(x, y, x + 3, y + 3, mix(col, (18, 10, 34), .25))
            c.rect(x, y, x + 2, y + 2, col)
            c.set(x, y, mix(col, (255, 255, 255), .55) if on else col)
            c.rect(x + 3, y + 1, x + 3, y + 3, mix(col, (18, 10, 34), .6)); c.rect(x + 1, y + 3, x + 3, y + 3, mix(col, (18, 10, 34), .6))
            if on:
                for dx, dy in ((-1, 1), (4, 1), (1, -1), (1, 4)):
                    _stg.tint(c, x + dx, y + dy, col, .18)
    c.rect(0, 104, NW - 1, 107, (60, 30, 90)); c.rect(0, 104, NW - 1, 104, (130, 70, 180)); c.rect(0, 105, NW - 1, 105, (100, 54, 150))


@native()
def w_glass(c, t, stops=('#8ab4e2', '#b2d0ec', '#dce8f2'), city=(126, 140, 164), lit='#dfe8f4', dark='#9aa8c0', frame=(90, 96, 108),
            wall=(196, 200, 206), seed=13, p=.3):
    """Window wall with a skyline behind it (office / penthouse / corp tower), native."""
    wall, frame, city = C(wall), C(frame), C(city)
    c.rect(0, 0, NW - 1, 151, wall); c.rect(0, 0, NW - 1, 13, hi(wall, .5)); c.rect(0, 14, NW - 1, 14, dk(wall, .15))
    vgrad(c, 24, 113, list(stops), 8, 375)
    r = random.Random(seed)
    x = 8
    while x < 376:
        w = r.randint(16, 32); h = r.randint(24, 72)
        cr = ramp(city)
        c.rect(x, 112 - h, min(375, x + w), 113, city); c.rect(x, 112 - h, x, 113, hi(city, .15)); c.rect(min(375, x + w), 112 - h, min(375, x + w), 113, dk(city, .15))
        c.rect(x, 112 - h, min(375, x + w), 112 - h, hi(city, .25))
        if r.random() < .4:
            c.rect(x + w // 2, 112 - h - 8, x + w // 2, 112 - h - 1, dk(city, .1))
        _bg.window_grid(c, x + 3, 117 - h, min(372, x + w - 3), 109, lit, dark, x, p, w=3, h=3, gx=6, gy=7, t=t)
        x += w + r.randint(2, 5)
    for y in range(24, 114):                                         # reflections: two soft diagonal sheens
        for x in range(8, 376):
            q = (x + y) % 80
            if q < 5 or q == 9:
                _stg.tint(c, x, y, (255, 255, 255), .16 if q < 5 else .1)
    fr = ramp(frame)
    for xx in range(8, 376, 52):
        c.rect(xx, 24, xx + 3, 113, fr[2]); c.rect(xx, 24, xx, 113, fr[4]); c.rect(xx + 3, 24, xx + 3, 113, fr[1])
    c.rect(4, 20, 379, 23, fr[2]); c.rect(4, 20, 379, 20, fr[3]); c.rect(4, 114, 379, 120, hi(frame, .5)); c.rect(4, 114, 379, 114, hi(frame, .7))
    c.rect(4, 120, 379, 121, dk(frame, .25)); c.rect(4, 122, 379, 122, dk(wall, .2))
    c.rect(0, 140, NW - 1, 151, dk(wall, .15)); c.rect(0, 140, NW - 1, 140, hi(wall, .2))


@native()
def w_shoji(c, t, frame=(96, 60, 40), paper=(236, 226, 200), low=(120, 76, 50)):
    """Paper screens in a dark wood grid (native): fibrous paper, warm backlight, thin lattice, framed panels."""
    frame, paper, low = C(frame), C(paper), C(low)
    lat = mix(frame, paper, .45); fr = ramp(frame)
    for y in range(152):
        row = c.px[y]
        for x in range(NW):
            col = bmix(x, y, paper, dk(paper, .12), vn2(x, y, 36, 2) * .6)
            if n2(x, y // 3, 9) < .03:
                col = dk(col, .05)
            row[x] = col
            if 44 <= y < 80 and (x // 16) % 2 == 0 and abs(x - 192) < 120:
                row[x] = mix(col, (255, 240, 200), .1)
    for x in range(0, NW, 16):
        c.rect(x, 0, x + 1, 116, lat); c.rect(x + 1, 0, x + 1, 116, mix(lat, paper, .4))
    for y in range(20, 116, 20):
        c.rect(0, y, NW - 1, y + 1, lat); c.rect(0, y + 1, NW - 1, y + 1, mix(lat, paper, .4))
    for x in range(0, NW, 32):
        c.rect(x, 0, x + 2, 116, fr[2]); c.rect(x, 0, x, 116, fr[3]); c.rect(x + 2, 0, x + 2, 116, fr[1])
    for y in (0, 2, 40, 80, 116):
        c.rect(0, y, NW - 1, y + 2, fr[2]); c.rect(0, y, NW - 1, y, fr[3]); c.rect(0, y + 2, NW - 1, y + 2, fr[1])
    for x in range(0, NW, 96):
        c.rect(x, 0, x + 7, 151, dk(frame, .2)); c.rect(x, 0, x, 151, hi(frame, .2)); c.rect(x + 7, 0, x + 7, 151, dk(frame, .45))
        for y in range(4, 151, 11):
            c.set(x + 3 + (y // 11) % 2, y, dk(frame, .35))
    lr = ramp(low)
    c.rect(0, 120, NW - 1, 151, lr[2]); c.rect(0, 120, NW - 1, 120, lr[4]); c.rect(0, 121, NW - 1, 122, lr[3])
    for x in range(16, NW, 48):
        c.rect(x, 128, x + 31, 143, lr[1]); c.rect(x, 128, x + 31, 128, lr[0]); c.rect(x, 128, x, 143, lr[0])
        c.rect(x + 1, 143, x + 31, 143, lr[3]); c.rect(x + 31, 129, x + 31, 143, lr[3])
        c.rect(x + 14, 134, x + 17, 137, lr[0]); c.set(x + 14, 134, lr[4])
    tint_rect(c, 0, 0, NW - 1, 16, (20, 14, 20), .35)


@native()
def w_lacquer(c, t, wood=(120, 36, 34), trim=(200, 160, 60), panel=(96, 28, 30)):
    """Red lacquer hall wall (native): glossy lacquer, a painted green-gold frieze, lattice panels with gilt roundels."""
    wood, trim, panel = C(wood), C(trim), C(panel)
    for y in range(152):
        row = c.px[y]
        for x in range(NW):
            col = bmix(x, y, wood, hi(wood, .08), vn2(x, y, 48, 4) * .5)
            if (x + y * 2) % 140 < 3:
                col = hi(col, .1)
            row[x] = col
    tr = ramp(trim)
    c.rect(0, 0, NW - 1, 20, (36, 70, 70))
    for x in range(0, NW, 16):                                       # painted frieze
        c.ellipse(x + 5, 8, 3, 3, tr[2]); c.ellipse(x + 5, 8, 1.5, 1.5, (60, 110, 100)); c.set(x + 4, 6, tr[4])
        c.rect(x + 11, 12, x + 14, 15, (60, 110, 100)); c.set(x + 11, 12, (110, 170, 150))
        c.rect(x, 17, x + 15, 17, (24, 50, 52))
    c.rect(0, 20, NW - 1, 23, tr[2]); c.rect(0, 20, NW - 1, 20, tr[4]); c.rect(0, 21, NW - 1, 21, tr[3]); c.rect(0, 23, NW - 1, 23, tr[1])
    c.rect(0, 24, NW - 1, 25, dk(wood, .45))
    pr = ramp(panel)
    for x0 in range(8, NW, 64):
        c.rect(x0 - 2, 34, x0 + 49, 113, dk(wood, .4)); c.rect(x0 - 2, 34, x0 + 49, 34, dk(wood, .55))
        c.rect(x0, 36, x0 + 47, 111, pr[2])
        for k in range(0, 48, 12):
            c.rect(x0 + k, 36, x0 + k + 1, 111, pr[0]); c.rect(x0 + k + 2, 36, x0 + k + 2, 111, pr[3])
        for y in range(36, 112, 12):
            c.rect(x0, y, x0 + 47, y + 1, pr[0]); c.rect(x0, y + 2, x0 + 47, y + 2, pr[3])
        c.rect(x0, 36, x0 + 47, 36, hi(panel, .25))
        c.ellipse(x0 + 23.5, 71.5, 11, 11, tr[1]); c.ellipse(x0 + 23.5, 71.5, 10, 10, tr[2]); c.ellipse(x0 + 22.5, 70.5, 7, 7, tr[3])
        c.ellipse(x0 + 23.5, 71.5, 5, 5, dk(trim, .4)); c.ellipse(x0 + 23.5, 71.5, 2.5, 2.5, tr[3]); c.set(x0 + 20, 66, tr[4]); c.set(x0 + 21, 65, tr[4])
    for x0 in range(0, NW, 64):
        c.rect(x0, 24, x0 + 5, 151, dk(wood, .15)); c.rect(x0, 24, x0, 151, hi(wood, .3)); c.rect(x0 + 5, 24, x0 + 5, 151, dk(wood, .4))
    c.rect(0, 120, NW - 1, 151, dk(wood, .3)); c.rect(0, 120, NW - 1, 123, tr[2]); c.rect(0, 120, NW - 1, 120, tr[4]); c.rect(0, 123, NW - 1, 123, tr[1])
    ceiling_shade(c, .25, 72)


@native()
def w_bamboo(c, t, a=(150, 160, 90), b=(126, 140, 76)):
    """Bamboo culm wall (native): rounded culms lit from the left, swollen nodes with a ring, lashed rails."""
    a, b = C(a), C(b)
    for x in range(NW):
        k = x // 12; u = x % 12
        col = a if k % 2 else b
        rp = ramp(col)
        L = .6 + 3.2 * max(0., math.cos((u / 11 - .32) * math.pi * .95))
        for y in range(152):
            i = min(4, int(L)); f = L - i
            cc = rp[i] if f < .6 or i == 4 or (x + y) % 2 else rp[i + 1]
            if n2(k, y // 6, 3) < .08 and 2 < u < 9:
                cc = mix(cc, rp[0], .25)
            c.px[y][x] = cc
        if u == 0:
            c.rect(x, 0, x, 151, rp[0])
    for x in range(0, NW, 12):
        k = x // 12
        for y in range((x * 5) % 36, 152, 36):
            col = a if k % 2 else b
            c.rect(x + 1, y, x + 11, y, dk(b, .45)); c.rect(x + 1, y + 1, x + 11, y + 1, hi(a, .3)); c.rect(x + 2, y + 2, x + 10, y + 2, hi(col, .12))
            c.rect(x + 1, y - 1, x + 11, y - 1, dk(col, .15)); c.set(x + 3, y - 2, dk(b, .25))
    for y0 in (0, 72, 144):
        c.rect(0, y0, NW - 1, y0 + 7, (70, 60, 40)); c.rect(0, y0, NW - 1, y0, (120, 100, 66)); c.rect(0, y0 + 1, NW - 1, y0 + 1, (96, 80, 52))
        c.rect(0, y0 + 7, NW - 1, y0 + 7, (44, 36, 24))
        for x in range(0, NW, 8):
            c.line(x + 1, y0 + 2, x + 4, y0 + 5, (96, 80, 52)); c.set(x + 2, y0 + 2, (130, 110, 74))


@native()
def w_logs(c, t, wood=(110, 76, 50)):
    """Log cabin wall (native): round logs shaded top-to-bottom, bark streaks, clay chinking, sawn log ends."""
    wood = C(wood); rp = ramp(wood)
    for y in range(152):
        k = y % 24; lg = y // 24
        L = .5 + 2.7 * max(0., math.cos((k / 21 - .3) * math.pi * .95))
        for x in range(NW):
            i = min(4, int(L)); f = L - i
            cc = rp[i] if f < .82 or i == 4 or (x + y) % 2 else rp[i + 1]
            if 4 < k < 18:
                g = vn2(x * .12 + lg * 50, k * 2.5, 3, 3)
                if g < .22:
                    cc = mix(cc, rp[0], .3)
                elif g > .8:
                    cc = mix(cc, rp[4], .12)
            if k >= 21:
                cc = mix(wood, (150, 136, 112), .55) if n2(x // 4, y, 5) < .6 else mix(wood, (120, 108, 90), .5)
                if k == 21:
                    cc = dk(rp[0], .3)
            c.px[y][x] = cc
    for x in (2, 381):
        for y in range(10, 152, 24):
            c.ellipse(x, y, 9, 10, rp[0]); c.ellipse(x, y, 8, 9, hi(wood, .35)); c.ellipse(x, y, 5, 6, hi(wood, .22))
            c.ellipse(x, y, 2.5, 3, hi(wood, .3)); c.set(x, y, dk(wood, .3))
            for rr in (3.8, 6.6):
                for a_ in range(0, 360, 12):
                    an = math.radians(a_)
                    c.set(x + math.cos(an) * rr, y + math.sin(an) * rr * 1.1, hi(wood, .12))


@native()
def w_tent(c, t, a=(196, 176, 136), b=(170, 150, 112), pole=(96, 66, 44)):
    """Canvas tent wall (native): sagging folds radiating from the pole, stitched seams, guy-line shadows."""
    a, b, pole = C(a), C(b), C(pole)
    for y in range(152):
        row = c.px[y]
        for x in range(NW):
            f = (math.sin((x + (y * .3) * (1 if x < 192 else -1)) * .125) + 1) / 2
            col = bmix(x, y, a, b, f)
            if f > .96:
                col = hi(a, .15)
            elif f < .05:
                col = dk(b, .1)
            if n2(x // 2, y // 2, 4) < .02:
                col = dk(col, .06)
            row[x] = col
    for x in range(NW):
        yy = int(abs(x - 192) * .12)
        c.rect(x, 0, x, yy, dk(b, .35)); c.set(x, yy + 1, dk(b, .2)); c.set(x, yy + 2, dk(b, .08))
    for x in range(0, NW, 96):
        for y in range(int(abs(x - 192) * .12) + 4, 152, 6):
            c.set(x, y, dk(b, .28)); c.set(x + 1, y + 1, hi(a, .1))
    pr = ramp(pole)
    c.rect(188, 0, 195, 151, pr[2]); c.rect(188, 0, 189, 151, pr[3]); c.rect(188, 0, 188, 151, pr[4]); c.rect(195, 0, 195, 151, pr[0])
    c.rect(194, 0, 194, 151, pr[1])
    for y in range(8, 152, 15):
        c.set(191, y, pr[1])
    c.rect(0, 144, NW - 1, 151, dk(b, .3)); c.rect(0, 144, NW - 1, 144, dk(b, .15))


@native()
def w_damask(c, t, a=(110, 40, 56), b=(134, 56, 70), wains=(70, 44, 34), trim=(200, 160, 70)):
    """Damask wallpaper over panelling (native): a flock medallion repeat (lit on its upper edges), gilt picture
    rail, raised-and-fielded panels below."""
    a, b, wains, trim = C(a), C(b), C(wains), C(trim)
    bh = hi(b, .14); bd = mix(a, b, .5)
    for y in range(120):
        row = c.px[y]
        for x in range(NW):
            u, v = (x % 32) - 16, (y % 32) - 16
            u2, v2 = ((x + 16) % 32) - 16, ((y + 16) % 32) - 16
            au = abs(u)
            m = (abs(au + abs(v) - 12) <= 1) or (au <= 2 and abs(v) <= 9 and au + abs(v) <= 9) or \
                (abs(v) <= 1 and 4 <= au <= 9) or ((au - 6) ** 2 + (v + 6) ** 2 <= 5) or ((au - 6) ** 2 + (v - 6) ** 2 <= 4)
            m2 = abs(u2) + abs(v2) <= 2
            col = bh if m2 else b if m else a
            if m and not ((abs(au + abs(v - 1) - 12) <= 1) or (au <= 2 and abs(v - 1) <= 9 and au + abs(v - 1) <= 9)):
                col = bh
            elif not m and ((abs(au + abs(v + 1) - 12) <= 1) or (au <= 2 and abs(v + 1) <= 9)):
                col = bd if v > 0 else col
            row[x] = col
    tr = ramp(trim)
    c.rect(0, 0, NW - 1, 11, dk(a, .4)); c.rect(0, 12, NW - 1, 15, tr[2]); c.rect(0, 12, NW - 1, 12, tr[4]); c.rect(0, 13, NW - 1, 13, tr[3])
    c.rect(0, 15, NW - 1, 15, tr[1]); c.rect(0, 16, NW - 1, 17, dk(a, .3))
    wr = ramp(wains)
    c.rect(0, 120, NW - 1, 151, wr[2]); c.rect(0, 120, NW - 1, 120, wr[4]); c.rect(0, 121, NW - 1, 122, wr[3]); c.rect(0, 116, NW - 1, 119, tr[2])
    c.rect(0, 116, NW - 1, 116, tr[4]); c.rect(0, 119, NW - 1, 119, tr[0])
    for x in range(8, NW, 48):
        c.rect(x, 128, x + 32, 145, wr[1]); c.rect(x + 3, 131, x + 29, 142, wr[2])
        c.rect(x, 128, x + 32, 128, wr[0]); c.rect(x, 128, x, 145, wr[0]); c.rect(x + 1, 145, x + 32, 145, wr[3]); c.rect(x + 32, 129, x + 32, 145, wr[3])
        c.rect(x + 3, 131, x + 29, 131, wr[3]); c.rect(x + 3, 131, x + 3, 142, wr[3]); c.rect(x + 4, 142, x + 29, 142, wr[1]); c.rect(x + 29, 132, x + 29, 142, wr[1])
    ceiling_shade(c, .25, 72)


@native()
def w_concrete(c, t, base=(124, 124, 130), stain=(84, 90, 92), stripe=None, pipes=True):
    """Cast concrete (native): cloudy mottling, fine aggregate speckle, board-form joints, tie holes, rain streaks."""
    base, stain = C(base), C(stain)
    for y in range(152):
        row = c.px[y]
        for x in range(NW):
            col = bmix(x, y, base, dk(base, .2), vn2(x, y, 40, 4) * .9)
            nn = n2(x, y, 6)
            if nn < .025:
                col = dk(col, .18)
            elif nn > .985:
                col = hi(col, .12)
            row[x] = col
    for x in range(0, NW, 96):
        c.rect(x, 0, x, 151, dk(base, .32)); c.rect(x + 1, 0, x + 1, 151, hi(base, .12))
    for y in (48, 100):
        c.rect(0, y, NW - 1, y, dk(base, .2)); c.rect(0, y + 1, NW - 1, y + 1, hi(base, .06))
    for x in range(24, NW, 48):
        for y in (24, 74, 124):
            c.rect(x - 1, y - 1, x + 1, y + 1, dk(base, .45)); c.set(x - 1, y - 1, dk(base, .6))
            c.rect(x - 1, y + 2, x + 2, y + 2, hi(base, .15)); c.rect(x + 2, y - 1, x + 2, y + 1, hi(base, .1))
    for x in range(NW):
        h = int(vn2(x, 0, 20, 8) * 36)
        for y in range(h):
            _stg.tint(c, x, y, stain, .35 * (1 - y / max(1, h) * .5))
        if n2(x // 2, 0, 9) < .06:
            for y in range(h, h + 12 + int(n2(x // 2, 1, 9) * 28)):
                _stg.tint(c, x, y, stain, .28)
    if stripe:
        stripe = C(stripe)
        c.rect(0, 104, NW - 1, 119, stripe); c.rect(0, 104, NW - 1, 104, hi(stripe)); c.rect(0, 105, NW - 1, 105, hi(stripe, .12))
        c.rect(0, 119, NW - 1, 119, dk(stripe, .3))
        for x in range(NW):
            if n2(x, 3, 2) < .08:
                c.set(x, 106 + int(n2(x, 4, 2) * 12), dk(stripe, .15))
    if pipes:
        _hpipe(c, 20, (90, 96, 104))
        for x in range(40, NW, 88):
            c.rect(x, 16, x + 7, 31, (60, 64, 72)); c.rect(x, 16, x + 7, 16, (130, 134, 142)); c.rect(x, 17, x, 31, (100, 104, 112))
            c.rect(x + 2, 29, x + 5, 31, (40, 42, 48))
        _hpipe(c, 34, (110, 80, 70), 4)


def _hpipe(c, y, col, h=8):
    """Horizontal pipe (native): cylinder shading across its height, flange joints."""
    rp = ramp(col)
    for k in range(h):
        L = .4 + 3.5 * max(0., math.cos((k / max(1, h - 1) - .3) * math.pi * .95))
        c.rect(0, y + k, NW - 1, y + k, rp[min(4, int(L + .5))])
    for x in range(30, NW, 120):
        c.rect(x, y - 1, x + 3, y + h, rp[1]); c.rect(x, y - 1, x, y + h, rp[3]); c.rect(x + 3, y - 1, x + 3, y + h, rp[0])


@native()
def w_tiles(c, t, a=(226, 232, 230), b=(206, 216, 214), grout=(170, 182, 180), band=(60, 140, 120), s=8, grime=None):
    """Glazed tiles (native): 1-px grout, bevelled tile edges, a glaze glint, a coloured border course, grime."""
    a, b, grout = C(a), C(b), C(grout)
    S = s * 2
    for y in range(152):
        row = c.px[y]
        for x in range(NW):
            u, v = x % S, y % S
            base = a if (x // S + y // S) % 2 else b
            if n2(x // S, y // S, 7) < .12:
                base = mix(base, grout, .15)
            col = grout if u == 0 or v == 0 else hi(base, .3) if v == 1 or u == 1 else dk(base, .08) if u == S - 1 or v == S - 1 else base
            if (u, v) in ((3, 3), (4, 3), (3, 4)):
                col = (255, 255, 255)
            elif u + v == S and 2 < u < S - 2:
                col = hi(base, .06)
            row[x] = col
    if band:
        band = C(band); br = ramp(band)
        c.rect(0, 80, NW - 1, 95, br[2]); c.rect(0, 80, NW - 1, 80, br[4]); c.rect(0, 81, NW - 1, 81, br[3]); c.rect(0, 95, NW - 1, 95, br[0])
        c.rect(0, 94, NW - 1, 94, br[1])
        for x in range(0, NW, 16):
            c.rect(x, 82, x, 93, br[1]); c.rect(x + 1, 82, x + 1, 93, br[3])
            c.set(x + 8, 87, br[4]); c.set(x + 7, 88, br[3]); c.set(x + 9, 88, br[3]); c.set(x + 8, 89, br[1])
    if grime:
        for y in range(152):
            for x in range(NW):
                v = vn2(x, y, 28, 6)
                if v > .6:
                    _stg.tint(c, x, y, grime, .2 + (.2 if v > .7 else 0) + (.12 if v > .78 else 0))
    c.rect(0, 0, NW - 1, 5, dk(grout, .3)); c.rect(0, 6, NW - 1, 6, dk(grout, .15))


@native()
def w_hull(c, t, wood=(104, 70, 46)):
    """Ship interior (native): curved strakes with treenails and grain, heavy ribs with knees."""
    wood = C(wood); rp = ramp(wood)
    for y in range(152):
        r_ = y // 20; v = y % 20
        col = wood if r_ % 2 else dk(wood, .1)
        for x in range(NW):
            cc = dk(wood, .45) if v == 0 else hi(col, .2) if v == 1 else hi(col, .07) if v == 2 else dk(col, .18) if v == 19 else col
            g = vn2(x * .15 + r_ * 70, v * 3, 3, 2)
            if 3 <= v <= 17 and g < .2:
                cc = mix(cc, rp[0], .28)
            if v and (x + r_ * 74) % 128 == 0:
                cc = dk(wood, .45)
            if v and (x + r_ * 74) % 128 == 1:
                cc = hi(col, .1)
            c.px[y][x] = cc
        for x in range(8 + r_ * 22 % 60, NW, 60):
            if v == 10:
                c.set(x, y, dk(wood, .55)); c.set(x - 1, y - 1, hi(wood, .1))
    for x in range(24, NW, 80):
        _stg.timber(c, x, 0, x + 11, 151, dk(wood, .3), x, True)
        c.poly([(x + 12, 12), (x + 30, 12), (x + 12, 30)], dk(wood, .4)); c.line(x + 12, 30, x + 30, 12, hi(wood, .12))
        c.line(x + 13, 13, x + 26, 13, dk(wood, .25))
    c.rect(0, 0, NW - 1, 13, dk(wood, .5)); c.rect(0, 14, NW - 1, 14, dk(wood, .25)); c.rect(0, 12, NW - 1, 12, dk(wood, .3))
    ceiling_shade(c, .3, 80)


@native()
def w_ice(c, t, base='#8ab4d4', seed=61, ice=(200, 230, 250), n=24):
    rock_tex(c, 0, 0, NW - 1, 151, base, seed, 32)
    for y in range(152):                                             # glassy streaks
        for x in range(NW):
            if (x * 2 + y) % 90 < 2 and vn2(x, y, 20, seed) > .5:
                _stg.tint(c, x, y, (255, 255, 255), .22)
    for y in range(152):
        for x in range(NW):
            if (x * 3 + y * 5) % 197 == 0 and n2(x, y, seed) < .6:
                tw = (x + t) % 3
                c.set(x, y, (250, 254, 255) if tw else ice)
                if not tw:
                    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (2, 0), (-2, 0), (0, 2), (0, -2)):
                        _stg.tint(c, x + dx, y + dy, (255, 255, 255), .45 if abs(dx) + abs(dy) == 1 else .2)
    r = random.Random(seed - 57)
    ir = ramp(ice)
    for i in range(n):
        x = r.randint(0, NW - 1); h = r.randint(16, 48)
        c.poly([(x - 6, 0), (x + 6, 0), (x, h)], ir[2])
        c.line(x - 4, 0, x - 1, h - 4, ir[4]); c.line(x - 3, 0, x, h - 10, (250, 254, 255))
        c.line(x + 4, 0, x + 1, h - 6, ir[1]); c.line(x + 5, 0, x + 2, h - 12, ir[0])
        c.set(x, h + 2, (240, 250, 255)) if (t + i) % 4 == 0 else None


@native()
def w_sandstone(c, t, base='#c8a878', glyph=(150, 110, 70), band=(60, 110, 130)):
    brickwall(c, 0, 0, NW - 1, 151, base, dk(base, .3), bw=48, bh=24, seed=5, chip=.1)
    band, glyph = C(band), C(glyph)
    br = ramp(band)
    c.rect(0, 24, NW - 1, 35, br[2]); c.rect(0, 24, NW - 1, 24, br[4]); c.rect(0, 25, NW - 1, 25, br[3]); c.rect(0, 35, NW - 1, 35, br[0])
    for x in range(0, NW, 12):
        c.rect(x + 2, 28, x + 7, 31, (210, 180, 90)); c.rect(x + 2, 28, x + 7, 28, (240, 214, 130)); c.rect(x + 7, 29, x + 7, 31, (160, 130, 60))
    h = Hi(c)
    r = random.Random(12)
    gl = hi(glyph, .35)
    for y in (24, 38, 52):
        for x in range(6, 186, 10):
            k = r.randint(0, 5)
            if k == 0:                                                 # ankh
                ring(h, x + 2, y + 1.5, 1.6, glyph); h.rect(x, y + 4, x + 4, y + 4, glyph); h.rect(x + 2, y + 3, x + 2, y + 8, glyph)
            elif k == 1:                                               # eye
                h.ellipse(x + 2, y + 3, 3, 1.4, glyph); h.set(x + 2, y + 3, gl); h.line(x + 1, y + 5, x, y + 8, glyph)
            elif k == 2:                                               # bird
                h.rect(x + 1, y + 2, x + 3, y + 5, glyph); h.set(x + 4, y + 2, glyph); h.line(x + 1, y + 6, x, y + 8, glyph); h.line(x + 3, y + 6, x + 3, y + 8, glyph)
            elif k == 3:                                               # reeds
                h.rect(x, y, x, y + 8, glyph); h.rect(x + 3, y + 2, x + 3, y + 8, glyph); h.set(x + 1, y, glyph); h.set(x + 4, y + 2, glyph)
            elif k == 4:                                               # water
                for yy in (y + 3, y + 6):
                    for xx in range(x, x + 5):
                        h.set(xx, yy + (xx % 2), glyph)
    for y in range(40, 128):                                           # carved: 1-px lit lower lip, dark upper lip
        for x in range(NW):
            p = c.px[y][x]
            if p == glyph:
                q = c.px[y + 1][x]
                if q != glyph:
                    c.px[y + 1][x] = gl
                q = c.px[y - 1][x]
                if q not in (glyph, gl):
                    c.px[y - 1][x] = dk(q, .25)
    tint_rect(c, 0, 0, NW - 1, 16, (30, 20, 20), .35)


@native()
def w_crypt(c, t, base='#5a5a6a'):
    brickwall(c, 0, 0, NW - 1, 151, base, dk(base, .5), bw=40, bh=20, seed=9, chip=.12)
    b = C(base); h = Hi(c)
    for x0 in range(8, BW, 46):
        c.rect(2 * x0, 48, 2 * x0 + 55, 83, (18, 16, 26)); c.rect(2 * x0, 48, 2 * x0 + 55, 51, dk(b, .3)); c.rect(2 * x0, 84, 2 * x0 + 55, 87, hi(b, .25))
        c.rect(2 * x0, 84, 2 * x0 + 55, 84, hi(b, .45))
        c.rect(2 * x0 - 2, 48, 2 * x0 - 1, 87, dk(b, .2)); c.rect(2 * x0 + 56, 48, 2 * x0 + 57, 87, hi(b, .15))
        for y in range(52, 84):                                          # niche depth: darker toward the back
            for x in range(2 * x0 + 1, 2 * x0 + 55):
                if y < 58 or x < 2 * x0 + 6:
                    _stg.tint(c, x, y, (0, 0, 0), .3)
        sx, sy = 2 * x0 + 17, 73                                          # skull (native)
        c.ellipse(sx, sy, 7, 6, (200, 194, 180)); c.ellipse(sx - 1, sy - 1, 5, 4, (226, 220, 206)); c.ellipse(sx - 2, sy - 3, 2, 1.5, (246, 242, 230))
        c.rect(sx - 4, sy + 4, sx + 4, sy + 7, (186, 180, 166)); c.rect(sx - 3, sy + 7, sx + 3, sy + 7, (150, 144, 132))
        for dx in (-3, 3):
            c.ellipse(sx + dx, sy + 1, 1.8, 2, (30, 26, 36))
        c.rect(sx, sy + 3, sx, sy + 4, (60, 52, 60))
        for k in range(-3, 4, 2):
            c.set(sx + k, sy + 6, (110, 104, 100))
        for k, by in enumerate((78, 80)):                                 # bones
            c.rect(2 * x0 + 28, by, 2 * x0 + 50, by + 1, (196, 190, 176)); c.rect(2 * x0 + 28, by, 2 * x0 + 50, by, (226, 220, 206))
            c.ellipse(2 * x0 + 27, by + .5, 2, 1.6, (210, 204, 190)); c.ellipse(2 * x0 + 51, by + .5, 2, 1.6, (210, 204, 190))
    ceiling_shade(c, .5, 60, (10, 8, 20))
    web = (150, 150, 166)
    h.line(0, 0, 18, 14, web, .6); h.line(0, 10, 12, 0, web, .6); h.line(6, 0, 6, 12, web, .6); h.line(0, 6, 16, 6, web, .6)
    for rr in (5, 10, 14):
        for a_ in range(0, 91, 2):
            an = math.radians(a_)
            c.set(math.cos(an) * rr * 2, math.sin(an) * rr * 2 * (1 + .05 * math.sin(a_ * .2)), web)


@native()
def w_greenhouse(c, t, stops=('#8ab4e2', '#b2d0ec', '#dce8f2')):
    vgrad(c, 0, 151, list(stops), 0, NW - 1)
    fr = (230, 236, 236)
    r = random.Random(8)
    for i in range(110):
        x, y = r.randint(0, NW - 1), r.randint(0, 140)
        lc = r.choice(((90, 160, 90), (70, 140, 80), (110, 176, 96)))
        c.line(x, 0 if y < 48 else y - 24, x + r.randint(-8, 8), y, (60, 130, 70))
        _orbN(c, x, y, r.randint(4, 7), r.randint(3, 5), lc)
    for y in range(152):
        for x in range(NW):
            if (x // 48 + y // 48) % 2 == 0:
                _stg.tint(c, x, y, (255, 255, 255), .12)
            if (x + y) % 96 < 3:
                _stg.tint(c, x, y, (255, 255, 255), .2)
    for x in range(0, NW, 48):
        c.rect(x, 0, x + 3, 151, fr); c.rect(x + 3, 0, x + 3, 151, (170, 180, 182)); c.rect(x, 0, x, 151, (255, 255, 255))
    for y in (0, 48, 96, 144):
        th = 7 if y in (0, 144) else 3
        c.rect(0, y, NW - 1, y + th, fr); c.rect(0, y + th, NW - 1, y + th, (170, 180, 182)); c.rect(0, y, NW - 1, y, (255, 255, 255))


def _orbN(c, cx, cy, rx, ry, col):
    """Small lit leaf clump / ball on a native canvas (light upper-left, 4 tones)."""
    rp = ramp(col)
    for y in range(int(cy - ry) - 1, int(cy + ry) + 2):
        for x in range(int(cx - rx) - 1, int(cx + rx) + 2):
            nx, ny = (x - cx) / rx, (y - cy) / ry; d = nx * nx + ny * ny
            if d <= 1:
                L = -.5 * nx - .6 * ny + .6 * math.sqrt(1 - d)
                c.set(x, y, rp[1] if L < -.1 else rp[2] if L < .35 else rp[3] if L < .7 else rp[4])


@native()
def w_station(c, t, stops=('#c8d0d8', '#a8b4c0', '#8a96a6'), glass=(230, 240, 250), iron=(60, 64, 74), post=(70, 74, 86)):
    """Train shed (native): glazed roof grid, iron arches with a riveted web, columns with capitals."""
    vgrad(c, 0, 151, list(stops), 0, NW - 1)
    iron, post = C(iron), C(post)
    for x in range(NW):
        for y in range(0, 48):
            if (x // 32 + y // 16) % 2 == 0:
                _stg.tint(c, x, y, glass, .3)
            if x % 32 == 0 or y % 16 == 0:
                _stg.tint(c, x, y, iron, .45)
            elif x % 32 == 1 or y % 16 == 1:
                _stg.tint(c, x, y, (255, 255, 255), .15)
    for cx in (-32, 96, 224, 352):
        for rr in range(56, 65):
            for a_ in range(0, 361):
                an = math.pi + a_ / 360 * math.pi
                col = hi(iron, .3) if rr == 64 else dk(iron, .3) if rr == 56 else iron
                c.set(cx + 64 + math.cos(an) * rr, 48 + math.sin(an) * rr, col)
        for a_ in range(6, 180, 12):
            an = math.pi + math.radians(a_)
            c.set(cx + 64 + math.cos(an) * 60, 48 + math.sin(an) * 60, hi(iron, .45))
    c.rect(0, 48, NW - 1, 55, iron); c.rect(0, 48, NW - 1, 48, hi(iron, .35)); c.rect(0, 55, NW - 1, 55, dk(iron, .3))
    for x in range(0, NW, 12):
        c.line(x, 50, x + 6, 54, hi(iron, .15)); c.line(x + 6, 50, x, 54, dk(iron, .15))
    pr = ramp(post)
    for x in range(0, NW, 64):
        c.rect(x, 48, x + 7, 151, pr[2]); c.rect(x, 48, x + 1, 151, pr[3]); c.rect(x, 48, x, 151, pr[4]); c.rect(x + 7, 48, x + 7, 151, pr[0])
        c.rect(x + 6, 48, x + 6, 151, pr[1])
        c.rect(x - 3, 56, x + 10, 61, pr[2]); c.rect(x - 3, 56, x + 10, 56, pr[4]); c.rect(x - 3, 61, x + 10, 61, pr[0])
        c.rect(x - 2, 144, x + 9, 151, pr[1]); c.rect(x - 2, 144, x + 9, 144, pr[3])


@native()
def w_servers(c, t, base=(26, 30, 44), led=((0, 220, 255), (60, 255, 140), (255, 180, 60))):
    """Wall of rack units (native): bevelled 1U faces, vent slots, blinking leds with a soft halo."""
    base = C(base)
    c.rect(0, 0, NW - 1, 151, base)
    for x0 in range(4, NW, 48):
        c.rect(x0, 8, x0 + 39, 147, hi(base, .08)); c.rect(x0, 8, x0, 147, hi(base, .22)); c.rect(x0 + 39, 8, x0 + 39, 147, dk(base, .35))
        c.rect(x0, 8, x0 + 39, 10, hi(base, .25)); c.rect(x0, 147, x0 + 39, 147, dk(base, .4))
        for y in range(16, 144, 12):
            c.rect(x0 + 2, y, x0 + 37, y, dk(base, .45)); c.rect(x0 + 2, y + 1, x0 + 37, y + 1, hi(base, .14))
            c.rect(x0 + 2, y + 2, x0 + 2, y + 10, hi(base, .1))
            for k in range(3):
                h_ = (x0 * 7 + y * 13 + k * 5 + t * (3 + k)) % 11
                if h_ < 6:
                    lc = led[(x0 + y + k) % 3] if h_ < 4 else dk(led[k % 3], .6)
                    lx, ly = x0 + 6 + k * 6, y + 6
                    c.rect(lx, ly, lx + 1, ly + 1, lc)
                    if h_ < 4:
                        c.set(lx, ly, hi(lc, .5))
                        for dx, dy in ((-1, 0), (2, 0), (0, -1), (0, 2), (1, -1), (1, 2)):
                            _stg.tint(c, lx + dx, ly + dy, lc, .25)
            for vx in range(x0 + 24, x0 + 35, 3):
                c.rect(vx, y + 4, vx + 1, y + 8, dk(base, .55)); c.rect(vx, y + 9, vx + 1, y + 9, hi(base, .15))
    tint_rect(c, 0, 0, NW - 1, 151, led[0], .05)


@native()
def w_cavehole(c, t, base='#463e54', seed=51, stops=('#c8dce4', '#8aa8bc', '#56687e'), rim=(150, 180, 200)):
    """Cave wall with a distant opening to daylight (the stage.py cave), native."""
    OX, OY, RX, RY = 192, 88, 52, 40
    dop = lambda x, y: ((x - OX) / RX) ** 2 + ((y - OY) / RY) ** 2
    c.rect(0, 0, NW - 1, 151, dk(base, .2))
    for y in range(152):
        for x in range(NW):
            d = dop(x, y)
            if d < 1.6:
                c.px[y][x] = bcol(list(stops), d / 1.6, x, y, 8)
    rock_tex(c, 0, 0, NW - 1, 151, base, seed, 36, cond=lambda x, y: dop(x, y) > 1 + vn2(x, y, 12, 9) * .9)
    for y in range(152):
        for x in range(NW):
            d = dop(x, y)
            if 1 < d < 2.4:
                _stg.tint(c, x, y, rim, round(.3 * (2.4 - d) / 1.4 * 6) / 6)
            elif d > 2.4:
                dtint(c, x, y, (10, 8, 16), min(.55, (d - 2.4) * .06))
    r = random.Random(3)
    rp = ramp(base)
    for i in range(24):
        x = r.randint(0, NW - 1); h = r.randint(16, 48)
        c.poly([(x - 8, 0), (x + 8, 0), (x, h)], rp[2])
        c.line(x - 5, 0, x - 1, h - 4, rp[3]); c.line(x + 6, 0, x + 1, h - 5, rp[1]); c.line(x + 7, 0, x + 2, h - 8, rp[0])


@native()
def w_sewer(c, t, base='#5a6252', slime=(110, 170, 80)):
    brickwall(c, 0, 0, NW - 1, 151, base, dk(base, .5), bw=28, bh=12, seed=2, chip=.08)
    slime = C(slime); sr = ramp(slime)
    for y in range(152):
        for x in range(NW):
            dtint(c, x, y, (8, 12, 10), min(.6, abs(x - 192) / 192 * .5 + (.3 * max(0, 1 - y / 24))))
    for x0 in range(0, NW, 36):
        if not (x0 // 36) % 3:
            continue
        x = x0 + int(n2(x0, 1) * 16)
        w = 6 + int(n2(x0, 2) * 12)
        for i in range(w):                                           # a sheet of slime off the ledge, ragged lower edge
            h = 8 + int(vn2(x0 * 3 + i, 0, 3, 3) * 20) + (16 if abs(i - w // 2) <= 1 else 0)
            for y in range(88, min(132, 88 + h) + 1):
                c.set(x + i, y, sr[3] if i == 0 else sr[2] if i < w * .4 else sr[1])
            c.set(x + i, min(132, 88 + h), sr[0]); c.set(x + i, min(132, 88 + h) + 1, dk(slime, .5))
        c.rect(x, 88, x + w - 1, 88, sr[4]); c.rect(x, 89, x + w - 1, 89, sr[3])
        yd = 112 + (t * 6 + x0) % 20
        if yd < 134:
            c.rect(x + w // 2, yd, x + w // 2, yd + 1, sr[4])
    c.rect(0, 80, NW - 1, 87, (70, 76, 70)); c.rect(0, 80, NW - 1, 80, (130, 136, 126)); c.rect(0, 81, NW - 1, 81, (100, 106, 98))
    c.rect(0, 86, NW - 1, 87, (44, 48, 44))
    for x in range(0, NW, 40):
        c.rect(x, 82, x, 85, (56, 60, 56))
    c.rect(0, 136, NW - 1, 151, dk(base, .45)); c.rect(0, 136, NW - 1, 136, dk(base, .2)); c.rect(0, 137, NW - 1, 137, dk(base, .35))


W = lambda n, tags, fn, *a, **k: P('wall.' + n, 'wall', 'wall', tags, fn, *a, **k)
W('planks.oak', 'rustic tavern fantasy home', w_planks)
W('planks.dark', 'rustic tavern fantasy horror', w_planks, (70, 46, 34), (62, 40, 30), (36, 24, 18), (96, 66, 46))
W('planks.red', 'rustic tavern fantasy wuxia', w_planks, (110, 58, 40), (98, 50, 36), (56, 28, 22), (140, 84, 54))
W('planks.grey', 'rustic shack nautical horror', w_planks, (104, 100, 96), (92, 88, 86), (56, 52, 54), (136, 132, 124), False, 10)
W('planks.pale', 'rustic home wuxia modern', w_planks, (170, 136, 96), (158, 124, 88), (110, 84, 60), (200, 168, 124), False, 16)
W('stone.grey', 'stone fantasy castle military', w_bricks)
W('stone.wains', 'stone fantasy tavern castle', w_bricks, '#7c7686', '#3c3646', 11, (84, 54, 34))
W('stone.sand', 'stone fantasy desert castle sacred', w_bricks, '#a8946e', '#5a4a34', 4)
W('stone.dark', 'stone dungeon horror military under', w_bricks, '#4e4a5c', '#1e1a28', 6, None, 16, 8, .6)
W('stone.moss', 'stone dungeon ruin horror under', w_bricks, '#66706a', '#2a322e', 8, None, 16, 8, .5, (70, 120, 70))
W('brick.red', 'brick tavern modern street shop', w_bricks, '#8a5a4a', '#3a2420', 3, (70, 46, 34), 12, 6)
W('brick.alley', 'brick modern alley under', w_bricks, '#5c3c36', '#22161a', 7, None, 12, 6, .6)
W('brick.loft', 'brick modern home shop club', w_bricks, '#9a6a54', '#4a2c24', 5, None, 12, 6, .25)
W('timber', 'rustic tavern fantasy home shop', w_timber)
W('timber.grey', 'rustic fantasy home shop horror', w_timber, (170, 172, 168), (50, 44, 48))
W('plaster.tan', 'home modern', w_plaster)
W('plaster.blue', 'home modern medical', w_plaster, (160, 180, 196), (150, 170, 186), (120, 140, 160))
W('plaster.green', 'home modern rustic', w_plaster, (170, 190, 160), (160, 180, 150), (124, 140, 112), 8)
W('plaster.white', 'home modern shop sacred desert', w_plaster, (232, 226, 212), (222, 216, 202), (190, 176, 156), 192)
W('plaster.dirty', 'home horror modern shack', w_plaster, (150, 146, 126), (136, 132, 112), (96, 92, 80), 10, (90, 86, 76))
W('twotone.mint', 'medical modern', w_twotone)
W('twotone.blue', 'police office modern', w_twotone, (150, 164, 182), (96, 110, 132), (70, 82, 100), (70, 82, 100), (200, 206, 214), 40)
W('twotone.grey', 'office modern school', w_twotone, (196, 200, 206), (166, 172, 182), (140, 146, 156), (210, 214, 220), (230, 232, 236), 52)
W('twotone.cream', 'school office modern shop', w_twotone, (236, 226, 200), (150, 110, 80), (110, 80, 56), (190, 150, 110), (246, 240, 224), 48)
W('twotone.olive', 'military police modern under', w_twotone, (150, 156, 130), (90, 100, 76), (60, 68, 52), (60, 68, 52), (170, 176, 150), 44)
W('drapes.red', 'noble drapes fantasy', w_drapes)
W('drapes.blue', 'noble drapes fantasy', w_drapes, (24, 36, 96), (40, 60, 140), (16, 22, 60), (190, 196, 210))
W('drapes.purple', 'noble drapes fantasy club', w_drapes, (64, 24, 90), (96, 44, 130), (40, 14, 56))
W('drapes.green', 'noble drapes fantasy', w_drapes, (20, 70, 50), (36, 104, 72), (12, 44, 32))
W('drapes.black', 'noble drapes horror', w_drapes, (30, 26, 38), (52, 46, 62), (16, 14, 22), (150, 30, 40))
W('drapes.faction', 'noble drapes sect faction', w_drapes, K3, K1, (24, 18, 28), K2)
W('temple.warm', 'sacred temple fantasy', w_temple)
W('temple.pale', 'sacred temple noble', w_temple, ('#8a8a96', '#b4b4be', '#d0ccc8'), (150, 150, 160), (90, 90, 104))
W('temple.dark', 'sacred temple horror', w_temple, ('#2a2434', '#463a4e', '#5a4a5a'), (80, 66, 84), (20, 16, 26))
W('temple.jade', 'sacred temple wuxia', w_temple, ('#3a5a50', '#5a8272', '#7aa08c'), (100, 140, 120), (30, 46, 40))
W('rock.violet', 'cave under', w_rock)
W('rock.brown', 'cave mine under desert', w_rock, '#5a4a3e', 23, 16, .5, (150, 110, 70))
W('rock.grey', 'cave mine under snow', w_rock, '#5a5e68', 37, 18, .45)
W('rock.ember', 'cave volcano horror under', w_rock, '#4a3030', 29, 16, .55, (255, 110, 40))
W('rock.hole', 'cave under', w_cavehole)
W('rock.hole.warm', 'cave desert under', w_cavehole, '#5a4a3e', 23, ('#ffe8b0', '#e0b070', '#8a6a4a'), (230, 190, 130))
W('rock.hole.night', 'cave horror under', w_cavehole, '#34344a', 19, ('#5a6a9a', '#34406e', '#1e2444'), (110, 130, 190))
W('metal.blue', 'tech cyber ship-scifi lab', w_metal)
W('metal.grey', 'tech cyber industrial under', w_metal, (96, 98, 104), None, 24)
W('metal.dark', 'tech cyber horror', w_metal, (40, 42, 56), (255, 60, 80), 32)
W('metal.white', 'tech lab medical cyber ship-scifi', w_metal, (196, 204, 214), (90, 230, 200), 48, False)
W('metal.hazard', 'tech industrial under cyber', w_metal, (84, 84, 80), None, 32, True, (236, 190, 50))
W('metal.rust', 'industrial under horror nautical', w_metal, (110, 70, 54), None, 20)
W('led', 'club cyber', w_led)
W('glass.day', 'office modern corp', w_glass)
W('glass.dusk', 'office modern corp home', w_glass, ('#3a3e74', '#8a6a90', '#e89a7a'), (60, 56, 90), '#ffd890', '#46426e', (60, 56, 70), (70, 66, 80), 6, .4)
W('glass.neon', 'corp cyber', w_glass, ('#1a1030', '#3a1a4a', '#6a2a5a'), (22, 20, 44), '#40e0ff', '#1a1838', (40, 44, 60), (30, 32, 46), 9, .35)
W('shoji', 'wuxia east home tea', w_shoji)
W('shoji.dark', 'wuxia east sect', w_shoji, (40, 30, 30), (226, 214, 180), (60, 40, 36))
W('lacquer.red', 'wuxia sect noble east', w_lacquer)
W('lacquer.black', 'wuxia sect horror east', w_lacquer, (40, 34, 40), (190, 50, 50), (28, 24, 30))
W('lacquer.jade', 'wuxia sect sacred east', w_lacquer, (40, 96, 80), (220, 190, 100), (30, 76, 64))
W('lacquer.faction', 'wuxia sect faction east', w_lacquer, K3, K2, (40, 30, 36))
W('bamboo', 'wuxia east rustic tea', w_bamboo)
W('bamboo.dry', 'wuxia east rustic desert', w_bamboo, (190, 170, 110), (166, 146, 90))
W('logs', 'rustic cabin snow home', w_logs)
W('logs.dark', 'rustic cabin horror', w_logs, (70, 52, 44))
W('tent.canvas', 'camp military desert', w_tent)
W('tent.red', 'camp noble desert shop', w_tent, (170, 60, 50), (140, 44, 40))
W('tent.hide', 'camp snow rustic', w_tent, (150, 120, 90), (124, 96, 70), (60, 44, 36))
W('damask.red', 'mansion noble horror', w_damask)
W('damask.green', 'mansion noble study', w_damask, (40, 76, 60), (56, 96, 76))
W('damask.blue', 'mansion noble', w_damask, (50, 60, 100), (70, 82, 126), (60, 46, 40), (210, 210, 220))
W('damask.faded', 'mansion horror', w_damask, (96, 92, 84), (112, 108, 98), (50, 44, 42), (140, 130, 100))
W('concrete', 'industrial under modern garage', w_concrete)
W('concrete.stripe', 'industrial under modern garage transit', w_concrete, (130, 130, 134), (84, 90, 92), (236, 190, 50), False)
W('concrete.dark', 'industrial under horror cyber', w_concrete, (70, 72, 82), (40, 50, 48))
W('tiles.white', 'lab medical modern', w_tiles)
W('tiles.green', 'transit medical modern', w_tiles, (150, 190, 170), (136, 176, 156), (96, 130, 116), (236, 230, 210))
W('tiles.grime', 'horror medical under transit', w_tiles, (190, 196, 180), (174, 180, 164), (120, 126, 112), (110, 60, 50), 8, (70, 80, 50))
W('tiles.blue', 'lab cyber bath', w_tiles, (150, 190, 220), (136, 176, 208), (90, 124, 160), None, 12)
W('hull', 'ship nautical', w_hull)
W('hull.dark', 'ship nautical horror', w_hull, (70, 50, 44))
W('ice', 'snow cave', w_ice)
W('ice.deep', 'cave snow', w_ice, '#5a86b8', 67, (170, 210, 240), 32)
W('ice.pale', 'cave snow', w_ice, '#b4d0e0', 71, (226, 240, 250), 16)
W('ice.violet', 'cave snow', w_ice, '#8a94cc', 63, (212, 220, 252), 24)
W('sandstone', 'desert tomb sacred', w_sandstone)
W('sandstone.dark', 'desert tomb horror', w_sandstone, '#8a7460', (60, 44, 36), (150, 40, 40))
W('crypt', 'crypt horror under', w_crypt)
W('crypt.green', 'crypt horror under', w_crypt, '#4e5e58')
W('greenhouse', 'garden noble modern', w_greenhouse)
W('station', 'transit modern', w_station)
W('station.brick', 'transit modern', w_station, ('#c8a890', '#b08c74', '#8e6c58'), (250, 236, 210), (70, 50, 44), (86, 62, 54))
W('station.night', 'transit modern', w_station, ('#3a4460', '#2e3650', '#222840'), (130, 150, 200), (22, 24, 34), (30, 32, 44))
W('station.green', 'transit modern', w_station, ('#b8d0c0', '#98b4a4', '#7a9888'), (236, 250, 240), (40, 74, 60), (48, 84, 68))
W('servers', 'tech cyber server', w_servers)
W('servers.red', 'tech cyber server horror', w_servers, (36, 22, 30), ((255, 60, 80), (255, 180, 60), (255, 255, 255)))
W('sewer', 'sewer under', w_sewer)
W('sewer.blue', 'sewer under cyber', w_sewer, '#4e5a68', (90, 170, 160))
W('sewer.brick', 'sewer under', w_sewer, '#7a5e4c', (130, 150, 70))
W('sewer.pale', 'sewer under', w_sewer, '#8a8c80', (96, 130, 84))
W('sewer.red', 'sewer under horror', w_sewer, '#6a4a44', (150, 60, 50))


# ======================================================================= floor materials (76..95, lip at 75)
@native()
def lip(c, col):
    """Wall foot (native rows 150-151) + a soft contact shadow on the first floor rows."""
    col = C(col)
    c.rect(0, 150, NW - 1, 151, col); c.rect(0, 150, NW - 1, 150, hi(col, .15))
    tint_rect(c, 0, 152, NW - 1, 152, (10, 8, 18), .32); tint_rect(c, 0, 153, NW - 1, 153, (10, 8, 18), .16)


@native()
def floor(c, t, a, b, seam, lip_, mode='planks', k=5, rows=3, fk=.3, vy=None, seed=0):
    pfloor(c, 152, 191, a, b, seam, mode=mode, k=k, vy=None if vy is None else vy * 2, rows=rows, fk=fk, seed=seed)
    if lip_:
        lip(c, lip_)


def pebble(c, x, y, rx, dark, light, v=.5):
    """One stone on the ground (native): 3 tones (shadow / body / lit top-left), a 1-px highlight, contact shadow."""
    ry = rx * (.5 + v * .2); body = mix(dark, light, .3 + v * .15); lit = mix(dark, light, .62); sh = mix(dark, (10, 8, 18), .25)
    for yy in range(int(y - ry) - 1, int(y + ry) + 3):
        for xx in range(int(x - rx) - 1, int(x + rx) + 3):
            if 152 <= yy < NH and 0 <= xx < NW and ((xx - x - .8) / rx) ** 2 + ((yy - y - 1.2) / ry) ** 2 <= 1:
                c.set(xx, yy, mix(c.get(xx, yy), (10, 8, 18), .22))       # contact shadow, offset down-right
    for yy in range(int(y - ry) - 1, int(y + ry) + 2):
        for xx in range(int(x - rx) - 1, int(x + rx) + 2):
            nx, ny = (xx - x) / rx, (yy - y) / ry
            if nx * nx + ny * ny <= 1:
                L = -.55 * nx - .8 * ny
                c.set(xx, yy, lit if L > .45 else body if L > -.35 else sh)
    if rx > 2.2:
        c.set(x - rx * .35, y - ry * .5, mix(lit, (255, 255, 255), .3))


@native()
def floor_rough(c, t, stops, lip_, dark, light, seed=5, pd=.05, pl=.03, path=None, ripple=None):
    """Earth / grass / sand / snow / rock ground (native): banded tone toward the back, pebbles with a lit top and a
    shadow, light specks, optional ripples and a worn path in perspective with a ragged edge."""
    vgrad(c, 152, 191, stops, 0, NW - 1)
    dark, light = C(dark), C(light)
    for y in range(152, 192):                                         # soft ground mottling
        for x in range(NW):
            v = vn2(x, y * 2, 14, seed + 4)
            if v > .7:
                c.set(x, y, mix(c.get(x, y), light, .1))
            elif v < .25:
                c.set(x, y, mix(c.get(x, y), dark, .14))
    r = random.Random(seed)
    for i in range(int(pd * NW * 1.6)):                               # hand-sized pebbles: lit top-left, shadow, contact
        x, y = r.randint(4, NW - 5), r.randint(156, 189)
        pebble(c, x, y, (1.6 + r.random() * 2.6) * (.55 + (y - 152) / 52), dark, light, r.random())
    for i in range(int(pl * NW * 2.2)):                               # small grain clusters (2-3 px), not lone specks
        x, y = r.randint(2, NW - 4), r.randint(154, 189)
        n = 2 + (r.random() < .4)
        for k in range(n):
            c.set(x + k, y - (k == 1 and n == 3), light if k < n - 1 else mix(light, c.get(x + k, y), .5))
        c.set(x + 1, y + 1, mix(dark, c.get(x + 1, y + 1), .45))
    if ripple:
        ripple = C(ripple)
        for y in range(152, 192, 3):
            for x in range(NW):
                s = math.sin(x * .075 + y * .425)
                if s > .78:
                    c.set(x, y, ripple)
                    if s > .92:
                        c.set(x, y + 1, hi(ripple, .3))
                elif s < -.9:
                    c.set(x, y, mix(c.get(x, y), (255, 255, 255), .1))
    if path:
        a, b, edge, w0, slope = path
        a, b = C(a), C(b)
        for y in range(152, 192):
            w = 2 * w0 + (y - 152) * slope + (vn2(y, 0, 4, seed) - .5) * 3
            for x in range(int(192 - w), int(192 + w) + 1):
                col = bmix(x, y, a, b, vn2(x, y * 2, 5, seed) * .9)
                if n2(x, y, seed + 5) < .006:
                    col = hi(a, .25)
                elif n2(x // 3, y, seed + 6) < .008:
                    col = dk(b, .2)
                c.set(x, y, col)
            if edge:
                edge = C(edge)
                for s in (-1, 1):
                    ex = 192 + s * (w + 1)
                    c.set(ex, y, edge)
                    if (y + int(ex)) % 3 == 0:
                        c.set(ex + s, y, edge); c.set(ex + 2 * s, y, dk(edge, .15)); c.set(ex, y - 1, hi(edge, .2))
    if lip_:
        lip(c, lip_)


@native()
def floor_dance(c, t):
    pal = [(255, 47, 160), (0, 220, 255), (255, 200, 60), (140, 80, 255)]
    for y in range(152, 192):
        d = y - 96
        for x in range(NW):
            uu = (x - 192) / d * 3; vv = 240 / d
            u = math.floor(uu); v = math.floor(vv)
            lit = (u + v) % 2
            col = pal[(u + v + t) % 4] if lit else (24, 16, 40)
            fu, fv = uu % 1, vv % 1
            seam = fu < 3 / d or fv < 240 / d / d * .9
            f = .45 + (191 - y) * .0075
            if lit and abs(fu - .5) < .22 and abs(fv - .5) < .3:
                f -= .2                                                   # bright tile centre
            if lit and fu < 6 / d:
                f -= .12                                                  # lit tile edge
            c.px[y][x] = (12, 8, 20) if seam else mix(col, (16, 10, 28), f)
    lip(c, (60, 30, 90))


@native()
def floor_water(c, t, walk='#5a5e58', water=('#3a5a4a', '#24402e'), glint=(150, 200, 150), lip_=(40, 44, 40)):
    """Sewer / canal (native): stone walkways left + right, channel in the middle with drifting glints."""
    pfloor(c, 152, 191, walk, dk(walk, .1), dk(walk, .4), mode='tiles', k=3, rows=4, fk=.25)
    w0, w1 = C(water[0]), C(water[1]); glint = C(glint)
    for y in range(160, 192):
        w = 56 + (y - 160) * 2.2
        for x in range(int(192 - w), int(192 + w) + 1):
            col = bmix(x, y, w0, w1, (y - 160) / 32)
            q = (x * 3 + y * 7 + t * 12) % 76
            if q < 3 and y % 2 == 0:
                col = glint if q < 2 else mix(glint, col, .5)
            elif (x + y * 9 + t * 8) % 58 == 0:
                col = hi(w0, .2)
            elif math.sin(x * .1 + y * .9 + t * 1.6) > .9:
                col = mix(col, w0, .5) if col == w1 else hi(col, .08)
            c.px[y][x] = col
        for s in (-1, 1):
            c.set(192 + s * (w + 1), y, dk(walk, .5)); c.set(192 + s * (w + 2), y, dk(walk, .3))
            c.set(192 + s * (w + 3), y, hi(walk, .15))
    lip(c, lip_)


@native()
def floor_hex(c, t, base=(30, 34, 50), line=(0, 220, 255)):
    base, line = C(base), C(line)
    for y in range(152, 192):
        d = y - 96
        for x in range(NW):
            u = (x - 192) / d * 3; v = 240 / d
            fu, fv = u % 1, v % 1
            seam = fu < 3 / d or fv < 240 / d / d * .8
            pulse = (math.floor(u) + math.floor(v) + t) % 7 == 0
            col = mix(line, base, .35 + (191 - y) * .01) if seam else (hi(base, .12) if pulse else base)
            if not seam and fu < 6 / d:
                col = mix(col, line, .14)
            elif not seam and fv < 240 / d / d * 1.8:
                col = mix(col, line, .08)
            c.px[y][x] = col
    lip(c, mix(line, base, .3))


@native()
def floor_grate(c, t, base=(70, 74, 84), glowc=None):
    base = C(base)
    for y in range(152, 192):
        d = y - 96
        for x in range(NW):
            u = (x - 192) / d * 6
            fu = u % 1
            hole = (math.floor(u) % 2 == 0) and (y // 4) % 2 == 0 and fu > .12
            if hole:
                col = mix(C(glowc), (10, 10, 16), .5 + (191 - y) * .01) if glowc else dk(base, .6)
                if y % 4 == 0:
                    col = dk(col, .25)
            else:
                col = mix(base, (10, 8, 18), (191 - y) * .0075)
                if (y // 4) % 2 == 1 and y % 4 == 1:
                    col = hi(col, .14)
                elif (y // 4) % 2 == 1 and y % 4 == 3:
                    col = dk(col, .12)
                elif fu < .12:
                    col = hi(col, .08)
            c.px[y][x] = col
    lip(c, hi(base, .25)); c.rect(0, 152, NW - 1, 153, dk(base, .4))


@native()
def floor_tatami(c, t, a=(196, 186, 120), b=(180, 170, 106), edge=(50, 70, 50)):
    pfloor(c, 152, 191, a, b, edge, mode='tiles', k=1.5, rows=2, fk=.15)
    for y in range(152, 192):                                         # woven rush rows
        for x in range(NW):
            if y % 2 == 0 and (x // 2 + y // 2) % 3 == 0:
                _stg.tint(c, x, y, (120, 110, 60), .16)
            elif y % 4 == 1:
                _stg.tint(c, x, y, (255, 250, 210), .05)
    lip(c, dk(edge, .2))


@native()
def floor_gloss(c, t, a, b, seam, lip_, shine=(255, 255, 255)):
    pfloor(c, 152, 191, a, b, seam, mode='tiles', k=3, rows=3, fk=.15)
    lip(c, lip_)
    for x in range(32, 352, 2):
        if x % 128 < 64:
            _stg.tint(c, x, 164, shine, .4); _stg.tint(c, x + 1, 165, shine, .2)
    for x0 in (80, 304):                                              # soft reflections of the lights above
        for y in range(156, 188):
            for x in range(x0 - 7, x0 + 8):
                f = 1 - abs(x - x0) / 8
                _stg.tint(c, x, y, shine, .2 * f * (1 - (y - 156) / 32))


@native()
def floor_platform(c, t, a='#a8a49c', b='#9c988e', seam='#7a766e', line=(230, 200, 60)):
    pfloor(c, 152, 191, a, b, seam, mode='tiles', k=3, rows=4, fk=.1)
    line = C(line); lr = ramp(line)
    c.rect(0, 150, NW - 1, 151, lr[3]); c.rect(0, 152, NW - 1, 155, lr[2]); c.rect(0, 155, NW - 1, 155, lr[1])
    for x in range(0, NW, 6):                                         # tactile dots
        for yy in (153,):
            c.set(x, yy, lr[4]); c.set(x + 1, yy + 1, lr[0])
    for x in range(0, NW, 8):
        c.set(x, 158, hi(a, .3)); c.set(x + 4, 160, hi(a, .3))


@native()
def floor_lava(c, t, seed=3):
    floor_rough(c, t, ['#3a2a2c', '#2e2024', '#22181c'], (30, 20, 22), (20, 14, 16), (90, 60, 56), 7, .08, .03)
    for y in range(156, 192):
        for x in range(NW):
            v = vn2(x, y * 2.2, 20, seed)
            if .47 < v < .53 and not 120 < x < 264:
                c.set(x, y, (255, 150, 50) if (x // 2 + y // 2 + t) % 3 else (255, 90, 30))
                if .492 < v < .508:
                    c.set(x, y, (255, 230, 140))
            elif .44 < v < .56 and not 120 < x < 264:
                _stg.tint(c, x, y, (255, 90, 30), .35)
    tint_rect(c, 0, 152, NW - 1, 191, (255, 90, 30), .08)


def asphalt_tex(c, seed, base, wet=False):
    """Asphalt (native): broad tonal patches, a few patched rectangles, hairline cracks (dark line with a lit lower
    lip) and the odd 2-3 px aggregate cluster. Sparse and structured: no per-pixel speckle."""
    rp = ramp(C(base))
    for y in range(152, 192):
        row = c.px[y]
        for x in range(NW):
            v = vn2(x, y * 2.4, 46, seed + 6)
            if v > .68:
                row[x] = mix(row[x], rp[3], .22)
            elif v < .3:
                row[x] = mix(row[x], rp[1], .4)
    r = random.Random(seed)
    for i in range(3):                                                # tar patches
        x0, y0 = r.randint(0, NW - 60), r.randint(158, 182)
        w, h = r.randint(24, 56), r.randint(4, 8)
        for y in range(y0, min(191, y0 + h) + 1):
            for x in range(x0, x0 + w + 1):
                if ((x - x0 - w / 2) / (w / 2)) ** 2 + ((y - y0 - h / 2) / (h / 2 + 1)) ** 2 < .8 + vn2(x, y * 2, 6, seed) * .4:
                    c.set(x, y, mix(c.get(x, y), rp[0], .3))
    for i in range(5):                                                # hairline cracks
        x, y = r.uniform(0, NW), r.uniform(156, 188)
        dx = r.choice((-1, 1))
        for k in range(r.randint(14, 40)):
            if not (153 <= y <= 190 and 0 <= x < NW):
                break
            c.set(x, y, rp[0]); c.set(x, y + 1, mix(c.get(int(x), int(y) + 1), rp[4], .25))
            x += dx * (1 + (r.random() < .3)); y += r.choice((-1, 0, 0, 1)) * .7
            if r.random() < .08:                                      # short branch
                bx, by = x, y
                for _ in range(r.randint(3, 7)):
                    bx += dx; by += 1
                    if 0 <= bx < NW and by <= 191:
                        c.set(bx, by, mix(rp[0], c.get(int(bx), int(by)), .4))
    for i in range(46):                                               # aggregate clusters
        x, y = r.randint(2, NW - 4), r.randint(154, 190)
        lc = mix(rp[3], rp[4], .3) if not wet else mix(rp[3], (200, 210, 240), .2)
        c.set(x, y, lc); c.set(x + 1, y, rp[3])
        if r.random() < .5:
            c.set(x, y - 1, rp[3])
        c.set(x + 1, y + 1, rp[1])


@native()
def floor_asphalt(c, t, stops, lip_, base, seed=3, wet=False):
    vgrad(c, 152, 191, stops, 0, NW - 1)
    asphalt_tex(c, seed, base, wet)
    if lip_:
        lip(c, lip_)


@native()
def floor_road(c, t, kerb=(150, 150, 156)):
    vgrad(c, 152, 191, ['#3e3e48', '#4a4a54'], 0, NW - 1)
    asphalt_tex(c, 4, (68, 68, 78))
    for x in range(-16, NW, 56):
        c.rect(x, 172, x + 24, 175, (220, 210, 160)); c.rect(x, 172, x + 24, 172, (240, 232, 200)); c.rect(x, 175, x + 24, 175, (190, 180, 136))
    kerb = C(kerb); kr = ramp(kerb)
    c.rect(0, 148, NW - 1, 151, kr[2]); c.rect(0, 148, NW - 1, 148, kr[4]); c.rect(0, 149, NW - 1, 149, kr[3]); c.rect(0, 152, NW - 1, 153, dk(kerb, .5))
    for x in range(0, NW, 32):
        c.rect(x, 148, x, 151, kr[0]); c.rect(x + 1, 148, x + 1, 151, kr[3])


@native()
def cobble(c, t, base, mortar, edge, seed):
    """Rounded setts in rows that shrink toward the back (native): each sett lit on its upper-left, shaded below."""
    rp = ramp(C(base)); mortar = C(mortar)
    y = 191
    row = 0
    while y >= 152:
        h = 6 + (y - 152) // 7
        w = h * 2 + 2
        off = (row * 9) % w
        for yy in range(max(152, y - h + 1), y + 1):
            v = y - yy
            for x in range(NW):
                u = (x + off) % w
                sid = (x + off) // w * 17 + row * 31
                cu, cv = (u - w / 2) / (w / 2), (v - h / 2) / (h / 2)
                d = cu * cu + cv * cv
                if v == h - 1 or u == 0 or d > 1.08:
                    col = mortar if v == h - 1 or u == 0 or d > 1.3 else mix(mortar, rp[1], .5)
                else:
                    r_ = n2(sid, row, seed)
                    col = rp[2] if r_ < .6 else rp[1] if r_ < .85 else rp[3]
                    L = -.5 * cu + .7 * cv          # v counts up from the bottom edge: cv > 0 is the top
                    if L > .5:
                        col = mix(col, rp[4], .35)
                    elif L > .2:
                        col = mix(col, rp[3], .3)
                    elif L < -.5:
                        col = mix(col, rp[0], .45)
                    elif L < -.25:
                        col = mix(col, rp[1], .3)
                c.px[yy][x] = col
        y -= h
        row += 1
    tint_rect(c, 0, 152, NW - 1, 161, (10, 8, 18), .2)
    lip(c, edge)


@native()
def neon_puddles(c, t):
    """Neon on wet asphalt (native): solid elliptical pools (dark wet asphalt, a lit far rim) holding horizontal
    reflection streaks of the sign colour in 3 tones, wavering one pixel per frame."""
    for i, (cx, cy, rx, ry) in enumerate(((52, 164, 40, 6), (150, 182, 54, 8), (262, 170, 46, 7), (350, 186, 30, 5))):
        col = ((255, 47, 160), (0, 220, 255), (255, 200, 60), (255, 47, 160))[i]
        tones = (mix(col, (20, 16, 34), .62), mix(col, (20, 16, 34), .3), mix(col, (255, 255, 255), .25))
        for y in range(cy - ry, min(191, cy + ry) + 1):
            for x in range(max(0, cx - rx - 2), min(NW - 1, cx + rx + 2) + 1):
                e = ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 + (vn2(x, y * 3, 9, i) - .5) * .35
                if e > 1:
                    continue
                pc = (18, 16, 30) if e < .82 else (40, 36, 56)
                if y <= cy - ry + 1 and e > .55:
                    pc = (70, 66, 92)
                v = (y - cy) / ry
                wv = SW[(y + t) % 4]
                Ls = rx * (.4 + .5 * n2(y, i, 7)) * (1 - abs(v) * .45)
                dx_ = abs(x - cx - wv * (1 if y % 2 else -1))
                if y % 2 == 0 and dx_ < Ls and e < .85:             # horizontal reflection streaks, 3 tones
                    pc = tones[2] if dx_ < Ls * .35 and abs(v) < .6 else tones[1] if dx_ < Ls * .75 else tones[0]
                elif dx_ < Ls * .5 and e < .85:
                    pc = tones[0]
                c.set(x, y, pc)


F = lambda n, tags, fn, *a, **k: P('floor.' + n, 'floor', 'floor', tags, fn, *a, **k)
WOODS = dict(oak=('#6a4430', '#5e3c2a', '#3a2418', (42, 28, 20)), dark=('#4a3228', '#40291f', '#241610', (26, 16, 12)),
             pale=('#a07a56', '#94704e', '#6a4c34', (110, 86, 62)), red=('#7a4030', '#6c3628', '#3c1c16', (46, 24, 18)),
             grey=('#7a7068', '#6e645c', '#463e38', (52, 46, 42)), deck=('#a07850', '#946e48', '#5a4028', (90, 58, 38)),
             pier=('#8a6648', '#7c5a40', '#4a3424', (60, 42, 30)))
STONES = dict(grey=('#6e6872', '#625c68', '#3a3442', (44, 38, 50)), sand=('#b8a888', '#a89878', '#7a6c54', (96, 84, 66)),
              dark=('#4a3a3c', '#3e3034', '#241a1e', (30, 20, 24)), pale=('#d4c8b8', '#bcae9c', '#8a7c6c', (90, 76, 66)),
              blue=('#6a7488', '#5c667a', '#3a4254', (44, 50, 64)), moss=('#6a7a64', '#5c6c58', '#3a4638', (40, 48, 40)),
              plaza=('#b4aea4', '#a6a096', '#7e786e', (126, 120, 110)), walk=('#9a9690', '#908c86', '#6a6660', (180, 176, 170)),
              lino=('#8c8e86', '#7a7c76', '#5a5c58', (60, 66, 76)), carpet=('#7a8090', '#727888', '#5e6474', (100, 104, 114)))
_wt = dict(oak='wood rustic tavern fantasy home', dark='wood rustic horror tavern mansion', pale='wood home modern wuxia shop', red='wood noble mansion wuxia',
           grey='wood nautical shack horror', deck='wood ship nautical', pier='wood pier nautical')
for _k, _v in WOODS.items():
    F('wood.' + _k, _wt[_k], floor, *_v, k=5 if _k != 'pier' else 4, fk=.3 if _k not in ('deck', 'pier') else .2, vy=48 if _k == 'pier' else None)
_st = dict(grey='stone fantasy castle military street', sand='stone desert fantasy sacred', dark='stone noble horror dungeon', pale='stone sacred noble temple',
           blue='stone fantasy snow tech', moss='stone ruin nature dungeon sewer', plaza='stone wuxia street plaza', walk='stone street modern',
           lino='lino modern police office', carpet='lino office modern corp')
for _k, _v in STONES.items():
    F('tile.' + _k, _st[_k], floor, *_v, mode='tiles', k=3, rows=4, fk=.2)
F('check.bw', 'check noble mansion modern shop', floor, '#d8d4cc', '#3a3640', None, (60, 56, 66), mode='tiles', k=3, rows=4, fk=.2)
F('check.red', 'check tavern noble shop', floor, '#c8b8a0', '#8a3030', None, (70, 40, 40), mode='tiles', k=3, rows=4, fk=.2)
F('check.green', 'check medical shop modern', floor, '#c8ccb8', '#3c6a54', None, (50, 70, 60), mode='tiles', k=3, rows=4, fk=.2)
F('gloss.mint', 'gloss medical lab modern', floor_gloss, '#dfe6e4', '#d2dad8', '#b8c2c0', (120, 160, 156))
F('gloss.white', 'gloss lab corp cyber noble', floor_gloss, '#e8e8ee', '#d8d8e2', '#b0b0c0', (150, 150, 166))
F('gloss.black', 'gloss corp cyber club noble', floor_gloss, '#2a2a38', '#22222e', '#14141c', (70, 70, 90), (140, 160, 255))
F('straw', 'dirt rustic tavern farm dungeon', floor_rough, ['#8a7048', '#7a6240', '#6a5438'], (48, 36, 24), (70, 54, 34), (200, 176, 110), 9, .07, .07)
F('dirt', 'dirt rustic camp mine farm', floor_rough, ['#7a6250', '#6a5444', '#5a4638'], (44, 34, 28), (60, 46, 38), (150, 130, 110), 4)
F('dirt.road', 'ground rustic village fantasy', floor_rough, ['#7a9c58', '#6a8c4c', '#5e8044'], None, (80, 110, 60), (240, 220, 90), 3, .03, .015,
  ((176, 150, 110), (156, 130, 94), None, 24, 3.4))
F('grass.path', 'ground forest nature', floor_rough, ['#4c7a3c', '#3e6a32', '#2e5228'], None, (40, 90, 44), (110, 160, 80), 2, .04, .03,
  ((150, 120, 80), (128, 100, 64), (90, 110, 60), 12, 2.4))
F('grass.wide', 'ground forest nature rustic', floor_rough, ['#46703a', '#3a6030', '#2c4c26'], None, (36, 80, 40), (100, 150, 76), 6, .04, .03,
  ((166, 140, 100), (140, 116, 80), (80, 100, 56), 24, 3.2))
F('grass.meadow', 'ground nature rustic garden', floor_rough, ['#5a8a40', '#4a7a36', '#3a622c'], None, (240, 220, 90), (230, 120, 150), 11, .03, .03)
F('grass.dark', 'ground forest horror nature', floor_rough, ['#2e5a40', '#244a34', '#1a3828'], None, (20, 50, 36), (70, 110, 80), 8, .05, .03,
  ((96, 90, 70), (80, 74, 58), (50, 80, 50), 12, 2.0))
F('leaves', 'ground forest nature wuxia', floor_rough, ['#7a6a34', '#6a5a2c', '#544822'], None, (200, 120, 40), (220, 170, 60), 23, .08, .06,
  ((120, 90, 60), (104, 76, 50), (140, 90, 40), 12, 2.4))
F('moss', 'ground forest ruin nature swamp', floor_rough, ['#3e6e4e', '#32603e', '#244a30'], None, (30, 70, 50), (120, 170, 110), 13, .05, .04)
F('swamp', 'ground swamp horror nature', floor_rough, ['#3a4a34', '#2e3e2c', '#243224'], None, (60, 90, 70), (120, 150, 90), 17, .1, .03)
F('sand', 'ground desert', floor_rough, ['#e4b474', '#dca868', '#cc9a5e'], None, (196, 140, 84), (250, 226, 180), 6, .0, .02, None, (196, 140, 84))
F('sand.red', 'ground desert', floor_rough, ['#c88a60', '#b87850', '#a46a46'], None, (150, 90, 60), (230, 180, 140), 6, .0, .02, None, (150, 90, 60))
F('sand.beach', 'ground nautical desert', floor_rough, ['#ecd8a8', '#e0c894', '#d0b882'], (240, 250, 255), (190, 170, 130), (255, 250, 236), 5, .02, .04)
F('snow', 'ground snow', floor_rough, ['#e4ecf6', '#d0dcec', '#bccce2'], None, (160, 176, 200), (255, 255, 255), 8, .015, .05)
F('snow.path', 'ground snow', floor_rough, ['#dfe7f2', '#ccd8ea', '#b8c8e0'], None, (150, 166, 190), (255, 255, 255), 9, .01, .05,
  ((190, 200, 216), (176, 188, 206), (236, 242, 250), 10, 2.2))
F('ice', 'ground snow cave', floor_gloss, '#a8d0e8', '#98c4e0', '#7aa8cc', (220, 240, 250))
F('rock', 'rockfloor cave mine under', floor_rough, ['#4a4454', '#423c4c', '#383242'], (34, 30, 40), (30, 26, 36), (96, 90, 108), 57, .06, .04,
  ((80, 84, 96), (70, 74, 86), None, 12, 2.6))
F('rock.brown', 'rockfloor cave mine desert under', floor_rough, ['#6a5a4a', '#5e4e40', '#504236'], (44, 36, 30), (50, 40, 34), (150, 130, 110), 31, .06, .04)
F('rock.path', 'ground peaks rockfloor', floor_rough, ['#8a7c6e', '#76695c', '#5e5248'], None, (60, 52, 46), (170, 156, 140), 5, .04, .03,
  ((150, 136, 118), (132, 118, 102), None, 12, 2))
F('gravel', 'roof modern industrial', floor_rough, ['#4e4a54', '#5a5660'], (70, 64, 74), (40, 38, 44), (78, 74, 82), 4, .06, .06)
F('asphalt', 'asphalt modern alley street under', floor_asphalt, ['#2a2a32', '#1e1e26'], (44, 40, 46), (40, 40, 48), 3)
F('asphalt.neon', 'asphalt cyber alley street', lambda c, t: (floor_asphalt(c, t, ['#1e1c2e', '#16141f'], (60, 30, 90), (36, 32, 52), 3, True),
                                                            neon_puddles(c, t)))
F('road', 'asphalt modern street', floor_road)
F('cobble', 'stone street fantasy rustic', cobble, '#6e6a72', '#44404a', (50, 46, 54), 3)
F('cobble.warm', 'stone street fantasy desert wuxia', cobble, '#9a8468', '#5a4a3a', (70, 58, 46), 6)
F('dance', 'club cyber', floor_dance)
F('water', 'sewer under', floor_water)
F('water.toxic', 'sewer cyber under', floor_water, '#4a4e5a', ('#3a6a30', '#284a20'), (180, 255, 120))
F('water.canal', 'canal nautical wuxia', floor_water, '#a09a90', ('#3a6a8a', '#2a4e6e'), (190, 220, 240), (120, 114, 104))
F('hex', 'tech cyber ship-scifi', floor_hex)
F('hex.red', 'tech cyber horror', floor_hex, (40, 26, 34), (255, 60, 80))
F('grate', 'tech industrial under cyber ship-scifi', floor_grate)
F('grate.glow', 'tech cyber industrial volcano', floor_grate, (60, 60, 70), (255, 120, 40))
F('tatami', 'wuxia east tea home', floor_tatami)
F('tatami.dark', 'wuxia east sect', floor_tatami, (150, 140, 96), (136, 126, 84), (40, 30, 30))
F('platform', 'transit modern', floor_platform)
F('platform.dark', 'transit modern cyber under', floor_platform, '#5e5e68', '#54545e', '#3a3a44', (236, 190, 50))
F('lava', 'volcano horror under', floor_lava)
F('lava.veins', 'volcano horror under', floor_lava, 11)


# rugs / floor overlays
@native()
def carpet(c, t, col, trim, w0=16, slope=1.1):
    """Runner in perspective (native): pile with a soft centre sheen, woven border (trim, dark line, inner stripe),
    a repeating lozenge down the middle."""
    col, trim = C(col), C(trim)
    for y in range(152, 192):
        w = 2 * w0 + (y - 152) * slope
        for x in range(int(192 - w), int(192 + w) + 1):
            f = abs(x - 192) / max(1, w)
            cc = hi(col, .06) if f < .25 and (x + y) % 2 else col
            if n2(x, y, 3) < .04:
                cc = dk(col, .08)
            c.px[y][x] = cc
        for s in (-1, 1):
            c.set(192 + s * w, y, trim); c.set(192 + s * (w - 1), y, hi(trim, .2) if s < 0 else trim)
            c.set(192 + s * (w - 2), y, dk(trim, .35))
            if w > 24:
                c.set(192 + s * (w - 6), y, mix(col, trim, .5)); c.set(192 + s * (w - 7), y, mix(col, trim, .25))
        k = (y - 152) % 10
        dw = 4 - abs(k - 4) if k < 9 else -1
        if dw >= 0:
            c.rect(192 - dw * 2, y, 192 + dw * 2, y, mix(col, trim, .4))
            c.set(192 - dw * 2, y, mix(col, trim, .7)); c.set(192 + dw * 2, y, mix(col, trim, .7))
    tint_rect(c, 192 - 2 * w0, 152, 192 + 2 * w0, 154, (10, 8, 18), .25)


def rug(c, t, a, b, rx=60, cy=86):
    a, b = C(a), C(b)
    c.ellipse(96, cy + 1, rx, 8, dk(a, .35))
    c.ellipse(96, cy, rx, 8, a); c.ellipse(96, cy, rx - 2, 7, hi(a, .1)); c.ellipse(96, cy, rx - 4, 6.4, a)
    c.ellipse(96, cy, rx - 8, 6, b); c.ellipse(96, cy, rx - 12, 4.6, mix(a, b, .5)); c.ellipse(96, cy, rx - 20, 4, a)
    c.ellipse(96, cy, rx - 26, 2.2, b)
    for i in range(0, 360, 20):
        an = math.radians(i)
        c.set(96 + math.cos(an) * (rx - 6), cy + math.sin(an) * 6.2, hi(b, .3))


def rug_rect(c, t, a, b, w=52):
    a, b = C(a), C(b)
    for y in range(80, 94):
        ww = w + (y - 80) * 1.6
        c.rect(96 - ww, y, 96 + ww, y, a)
        if y in (80, 93):
            c.rect(96 - ww, y, 96 + ww, y, b)
        elif y in (81, 92):
            c.rect(96 - ww + 2, y, 96 + ww - 2, y, dk(a, .25))
        c.set(96 - ww, y, b); c.set(96 + ww, y, b); c.set(96 - ww + 2, y, b); c.set(96 + ww - 2, y, b)
        for x in range(int(96 - ww) + 6, int(96 + ww) - 4, 12):
            if y in (84, 89):
                c.set(x, y, b); c.set(x + 1, y, hi(b, .2))
            elif y in (85, 88):
                c.set(x - 1, y, b); c.set(x + 2, y, b)
        if y == 86:
            c.rect(96 - 6, y, 96 + 6, y, b)
    for x in range(int(96 - w - 20) + 1, int(96 + w + 20), 2):           # fringe
        c.set(x, 94, hi(b, .35))
    for x in range(int(96 - w) + 1, int(96 + w), 2):
        c.set(x, 79, hi(b, .35))


def puddle(c, t, x, rx, col, glint):
    col, glint = C(col), C(glint)
    c.ellipse(x, 88, rx, 3.6, col); c.ellipse(x - rx * .1, 87.6, rx * .8, 2.4, hi(col, .08))
    c.ellipse(x, 88, rx, 3.6, dk(col, .2), cond=lambda xx, yy: ((xx - x) / rx) ** 2 + ((yy - 88) / 3.6) ** 2 > .8 and yy > 88)
    for xx in range(int(x - rx) + 2, int(x + rx) - 1):
        if (xx + t * 2) % 8 < 2:
            c.set(xx, 88, glint)
    c.rect(x - rx * .4, 87, x - rx * .1, 87, mix(col, glint, .5))


def floor_mark(c, t, kind):
    if kind == 'circle':                                         # ritual / training circle
        for i in range(160):
            a = i * math.pi / 80
            c.set(96 + math.cos(a) * 48, 86 + math.sin(a) * 6.8, (220, 200, 140)); c.set(96 + math.cos(a) * 46, 86 + math.sin(a) * 6.4, (180, 160, 110))
            c.set(96 + math.cos(a) * 32, 86 + math.sin(a) * 4.4, (200, 180, 120))
        for k in range(8):
            a = k * math.pi / 4
            c.line(96 + math.cos(a) * 33, 86 + math.sin(a) * 4.6, 96 + math.cos(a) * 45, 86 + math.sin(a) * 6.3, (190, 170, 116))
    elif kind == 'rune':
        k = (.5, .7, .9, .7)[t]
        for i in range(160):
            a = i * math.pi / 80
            tint(c, round(96 + math.cos(a) * 44), round(86 + math.sin(a) * 6.4), (120, 220, 255), k)
            tint(c, round(96 + math.cos(a) * 40), round(86 + math.sin(a) * 5.8), (120, 220, 255), k * .6)
        for i in range(5):
            a = i * 2 * math.pi / 5
            a2 = (i + 2) * 2 * math.pi / 5
            for s in range(48):
                f = s / 47
                tint(c, round(96 + (math.cos(a) * (1 - f) + math.cos(a2) * f) * 40), round(86 + (math.sin(a) * (1 - f) + math.sin(a2) * f) * 5.8), (120, 220, 255), k * .8)
            tint(c, round(96 + math.cos(a) * 44), round(86 + math.sin(a) * 6.4), (230, 250, 255), k)
    elif kind == 'hazard':
        for y0 in (78, 92):
            for y in (y0, y0 + 1):
                for x in range(40, 154):
                    c.set(x, y, (236, 190, 50) if ((x + y) // 6) % 2 else (30, 30, 34))
    elif kind == 'blood':
        c.ellipse(104, 88, 14, 3, (110, 20, 26)); c.ellipse(100, 87.4, 8, 1.6, (140, 30, 34)); c.ellipse(80, 84, 6, 1.8, (110, 20, 26))
        c.set(92, 86, (110, 20, 26)); c.set(90, 85, (110, 20, 26)); c.set(120, 90, (110, 20, 26))
    elif kind == 'cracks':
        for x0, y0, pts in ((60, 80, ((8, 2), (14, 6), (24, 8), (30, 11))), (120, 84, ((-10, 2), (-18, 6), (-22, 10)))):
            px_, py = x0, y0
            for dx, dy in pts:
                c.line(px_, py, x0 + dx, y0 + dy, (20, 16, 24)); c.line(px_, py + 1, x0 + dx, y0 + dy + 1, (110, 100, 110)); px_, py = x0 + dx, y0 + dy
            c.line(x0 + pts[1][0], y0 + pts[1][1], x0 + pts[1][0] + 4, y0 + pts[1][1] + 5, (20, 16, 24))


RG = lambda n, tags, fn, *a: P('rug.' + n, 'floor', 'rug', tags, fn, *a)
RG('oval.red', 'cozy tavern home mansion', rug, (150, 60, 56), (186, 100, 80), 52)
RG('oval.green', 'cozy tavern home study', rug, (60, 100, 76), (96, 140, 100), 52)
RG('oval.blue', 'cozy home study noble', rug, (60, 76, 130), (96, 116, 170), 44)
RG('oval.rose', 'cozy home modern', rug, (150, 80, 70), (180, 110, 90), 60)
RG('rect.persian', 'cozy mansion noble study desert', rug_rect, (130, 40, 50), (220, 180, 90))
RG('rect.navy', 'cozy mansion noble study office', rug_rect, (40, 50, 96), (200, 200, 210))
RG('rect.east', 'wuxia east tea', rug_rect, (150, 50, 44), (230, 200, 120), 44)
RG('rect.faction', 'faction sect noble', rug_rect, K1, K2, 48)
RG('carpet.red', 'runner noble sacred castle', carpet, (150, 26, 38), (220, 180, 70))
RG('carpet.blue', 'runner noble castle', carpet, (36, 56, 130), (200, 206, 220))
RG('carpet.purple', 'runner noble sacred', carpet, (90, 40, 120), (220, 180, 70))
RG('carpet.green', 'runner noble wuxia', carpet, (30, 96, 66), (220, 180, 70))
RG('carpet.black', 'runner noble horror', carpet, (34, 30, 44), (170, 30, 40))
RG('carpet.thin', 'runner castle sacred fantasy', carpet, (140, 30, 40), (210, 170, 70), 10, .9)
RG('carpet.faction', 'runner faction sect noble', carpet, K1, K2)
RG('puddle', 'wet alley modern under street', puddle, 104, 24, (40, 44, 58), (150, 136, 100))
RG('puddle.cave', 'wet cave under sewer', puddle, 120, 20, (60, 80, 100), (170, 200, 220))
RG('puddle.neon', 'wet cyber alley', puddle, 88, 26, (50, 30, 80), (255, 80, 180))
for _k in ('circle', 'rune', 'hazard', 'blood', 'cracks'):
    RG('mark.' + _k, dict(circle='wuxia sect training sacred', rune='magic sacred horror crypt', hazard='industrial tech garage',
                          blood='horror dungeon', cracks='ruin horror under desert')[_k], floor_mark, _k)


# ======================================================================= light
def lantern(c, t, x=96, col='#ffc070', r=36, body=(60, 40, 26)):
    sx = x + SW[t] * 1.4
    body = C(body); lc = mix(C(col), (255, 255, 255), .2)
    c.line(x, 0, sx, 12, (40, 30, 24))
    glow(c, sx, 19, r + t % 2 * 2, col, .5, r * .72)
    c.rect(sx - 1, 11, sx + 1, 12, body)                             # ring
    c.rect(sx - 4, 13, sx + 4, 14, body); c.rect(sx - 3, 13, sx + 3, 13, hi(body, .3))
    c.rect(sx - 4, 15, sx + 4, 23, body)
    c.rect(sx - 3, 15, sx + 3, 22, lc); c.rect(sx - 3, 15, sx - 2, 22, hi(lc, .3))
    c.rect(sx, 15, sx, 22, body)                                     # middle bar
    c.ellipse(sx + .5, 19, 1.4, 2.4, (255, 245, 210)); c.set(sx, 18, (255, 255, 240))
    c.rect(sx - 4, 23, sx + 4, 24, body); c.rect(sx - 2, 25, sx + 2, 25, dk(body, .3))


def chandelier(c, t, x=96, metal=(70, 46, 30), crystal=False):
    metal = C(metal)
    c.rect(x, 0, x, 8, (40, 30, 24))
    for y in range(1, 8, 2):
        c.set(x + 1, y, (70, 56, 44))
    glow(c, x, 12, 44 + t % 2 * 2, '#ffc878' if not crystal else '#fff0d0', .5, 28)
    c.line(x, 8, x - 18, 16, metal); c.line(x, 8, x + 18, 16, metal); c.line(x, 9, x - 10, 16, metal); c.line(x, 9, x + 10, 16, metal)
    c.rect(x - 20, 16, x + 20, 18, metal); c.rect(x - 20, 16, x + 20, 16, hi(metal)); c.rect(x - 20, 18, x + 20, 18, dk(metal))
    c.ellipse(x, 19, 3, 2, metal); c.set(x - 1, 18, hi(metal))
    for i, dx in enumerate((-18, -6, 6, 18)):
        c.rect(x + dx - 1, 15, x + dx + 1, 15, hi(metal, .2))
        c.rect(x + dx, 9, x + dx, 14, (236, 226, 200)); c.set(x + dx - 1, 10, (255, 250, 236))
        fx_ = x + dx + SW[(t + i) % 4] * ((t + i) % 2)
        c.set(fx_, 7, (255, 210, 110)); c.set(x + dx, 8, (255, 240, 170)); c.set(fx_, 6, (255, 180, 80)) if (t + i) % 2 else None
        if crystal:
            c.rect(x + dx, 19, x + dx, 22 + i % 2 * 2, (220, 240, 255)); c.set(x + dx, 23 + i % 2 * 2, (255, 255, 255) if (t + i) % 2 else (170, 200, 230))
            c.set(x + dx + 3, 21, (200, 230, 255)); c.set(x + dx + 3, 22, (255, 255, 255) if (t + i + 1) % 2 else (170, 200, 230))


def paper_lantern(c, t, x=96, col=(220, 50, 40), n=1):
    col = C(col)
    for i in range(n):
        xx = x + (i - (n - 1) / 2) * 24
        s = SW[(t + i) % 4]
        c.line(xx, 0, xx + s, 10, (40, 30, 26))
        glow(c, xx + s, 16, 18, mix(col, (255, 200, 120), .5), .45)
        cx = xx + s
        c.ellipse(cx, 16, 5.2, 6, col)
        c.ellipse(cx - 1, 15, 3, 4.4, mix(col, (255, 220, 150), .35)); c.ellipse(cx - 1, 15, 1.4, 2.6, (255, 230, 170))
        for yy in (12, 15, 18, 21):
            c.rect(cx - 4, yy, cx + 4, yy, dk(col, .25)) if yy != 15 else None
        c.ellipse(cx, 16, 5.2, 6, dk(col, .3), cond=lambda px, py, cx=cx: ((px - cx) / 5.2) ** 2 + ((py - 16) / 6) ** 2 > .75 and px > cx)
        c.rect(cx - 2, 9, cx + 2, 10, (60, 40, 30)); c.rect(cx - 2, 22, cx + 2, 23, (60, 40, 30))
        c.rect(cx, 24, cx, 28, (220, 180, 70)); c.rect(cx - 1, 27, cx + 1, 28, (200, 160, 60))


def panels(c, t, xs=(32, 96, 160), w=14, col=(250, 252, 255), off=(200, 204, 210), flick=2):
    col, off = C(col), C(off)
    for i, x in enumerate(xs):
        on = not (i == flick and t == 3)
        c.rect(x - w - 1, 1, x + w + 1, 5, (110, 114, 122))
        c.rect(x - w, 2, x + w, 4, col if on else off)
        if on:
            c.rect(x - w, 2, x + w, 2, (255, 255, 255))
            for xx in range(x - w + 4, x + w - 3, 8):
                c.set(xx, 4, dk(col, .08))
            glow(c, x, 6, 28, col, .22, 18)


def bulb(c, t, x=96, col='#ffd890', off_t=2):
    on = t != off_t
    c.rect(x, 0, x, 11, (40, 40, 44))
    c.poly([(x - 2, 11), (x + 2, 11), (x + 7, 15), (x - 7, 15)], (50, 50, 56)); c.rect(x - 7, 15, x + 7, 15, (30, 30, 36)); c.line(x - 2, 11, x - 6, 14, (90, 90, 100))
    if on:
        glow(c, x, 18, 30, col, .5, 22)
        for y in range(20, 76):
            w = (y - 20) * .55
            for xx in range(int(x - w), int(x + w) + 1):
                tint(c, xx, y, (255, 220, 150), .1 if abs(xx - x) < w * .7 else .05)
    c.ellipse(x, 17, 2.4, 2, (255, 236, 180) if on else (90, 84, 70)); c.set(x - 1, 16, (255, 255, 240) if on else (120, 112, 96))


def spots(c, t, cols=('#ff2fa0', '#00dcff')):
    angs = ((-28, 20), (-12, 32), (8, 36), (24, 12))[t]
    for i, (sx, col) in enumerate(((24, cols[0]), (168, cols[1]))):
        cx = 96 + angs[i]
        beam(c, (sx - 2, sx + 2), (cx - 16, cx + 16), 4, 95, col, .22)
        c.rect(sx - 4, 0, sx + 4, 3, (40, 40, 50)); c.rect(sx - 4, 0, sx + 4, 0, (70, 70, 84)); c.rect(sx - 2, 4, sx + 2, 4, C(col)); c.set(sx, 4, (255, 255, 255))


def disco(c, t):
    c.line(96, 0, 96, 6, (90, 90, 100))
    glow(c, 96, 12, 24, '#c0a0ff', .25)
    for y in range(6, 19):
        for x in range(90, 103):
            if ((x - 96) / 6) ** 2 + ((y - 12) / 6) ** 2 <= 1:
                tile = (x // 2 + y // 2 + t) % 4
                col = (200, 200, 220) if tile == 0 else (150, 150, 172) if tile == 1 else (110, 110, 134) if tile == 2 else (176, 176, 196)
                if x % 2 == 0 or y % 2 == 0:
                    col = dk(col, .2)
                if x + y < 102 and tile == 0:
                    col = (255, 255, 255)
                c.set(x, y, col)
    for dx, dy in ((-3, -2), (2, 0), (0, 3), (-4, 2), (4, -2)):
        if (dx + dy + t) % 2 == 0:
            c.set(96 + dx, 12 + dy, (255, 255, 255))


def neon_tube(c, t, col=(0, 220, 255), y=6, x0=40, x1=152):
    col = C(col)
    on = t != 1
    c.rect(x0 - 2, y - 2, x0 - 1, y + 1, (60, 60, 70)); c.rect(x1 + 1, y - 2, x1 + 2, y + 1, (60, 60, 70))
    c.rect(x0, y, x1, y + 1, col if on else dk(col, .6))
    if on:
        c.rect(x0, y, x1, y, hi(col, .5))
        tint_rect(c, x0, y - 2, x1, y + 4, col, .3); glow(c, (x0 + x1) / 2, y + 4, (x1 - x0) * .5, col, .2, 24)


def orb(c, t, x=96, col='#80c0ff'):
    k = (.45, .6, .7, .6)[t]
    y = 18 + PP[t]
    glow(c, x, y, 32, col, k, 24)
    c.ellipse(x, y, 5, 5, C(col)); c.ellipse(x - 1, y - 1, 3.6, 3.6, hi(col, .4)); c.ellipse(x - 2, y - 2, 1.4, 1.4, (255, 255, 255))
    for i in range(3):
        a = (t * 2 + i * 2.1)
        c.set(x + math.cos(a) * 8, y + math.sin(a) * 3, hi(col, .5))


def alarm(c, t, x=96):
    c.rect(x - 5, 0, x + 5, 2, (50, 50, 56)); c.rect(x - 5, 2, x + 5, 2, (80, 80, 90))
    on = t % 2 == 0
    c.ellipse(x, 4.5, 3.4, 3, (255, 60, 50) if on else (120, 30, 30)); c.set(x - 1, 3, (255, 200, 190) if on else (150, 60, 60))
    if on:
        glow(c, x, 6, 36, '#ff3030', .35, 24)


def sconce(c, t, x=66, y=40, r=20, kind='torch'):
    if kind == 'torch':
        torch(c, x, y, t, x, r)
    elif kind == 'candle':
        c.rect(x - 4, y + 6, x + 4, y + 6, (150, 120, 60)); c.rect(x - 4, y + 6, x + 4, y + 6, (190, 160, 90))
        c.rect(x - 4, y + 7, x + 4, y + 7, (110, 86, 40)); c.rect(x, y + 7, x, y + 11, (150, 120, 60)); c.rect(x - 2, y + 11, x + 2, y + 12, (130, 100, 50))
        c.rect(x - 4, y + 4, x - 4, y + 5, (150, 120, 60)); c.rect(x + 4, y + 4, x + 4, y + 5, (150, 120, 60))
        candle(c, x - 3, y, t, 0, 10); candle(c, x + 3, y - 2, t, 2, 10)
    elif kind == 'lamp':                                         # modern wall lamp
        glow(c, x, y, 18, '#ffe8b0', .4)
        c.poly([(x - 6, y + 4), (x + 6, y + 4), (x + 4, y - 4), (x - 4, y - 4)], (240, 226, 190)); c.line(x - 6, y + 4, x - 4, y - 4, (255, 246, 220))
        c.rect(x - 6, y + 4, x + 6, y + 4, (255, 240, 200)); c.rect(x + 3, y - 3, x + 4, y + 3, (214, 196, 160))
        c.rect(x, y + 5, x, y + 8, (80, 76, 70)); c.rect(x - 2, y + 9, x + 2, y + 9, (80, 76, 70))
    elif kind == 'neon':
        on = (t + x) % 4 != 1
        nc = (255, 80, 160) if on else (90, 40, 70)
        c.rect(x, y - 12, x + 1, y + 10, nc)
        if on:
            c.rect(x, y - 12, x, y + 10, (255, 200, 230)); glow(c, x, y, 16, '#ff50a0', .4)
        c.rect(x - 1, y - 13, x + 2, y - 13, (60, 60, 70)); c.rect(x - 1, y + 11, x + 2, y + 11, (60, 60, 70))
    elif kind == 'red':                                          # wuxia red lantern on a bracket
        c.rect(x - 7, y - 12, x, y - 11, (60, 40, 30)); c.rect(x, y - 13, x + 1, y - 9, (60, 40, 30)); s = SW[(t + x) % 4] * .8
        lx = x - 6 + s
        c.line(x - 6, y - 11, lx, y - 7, (40, 30, 26))
        glow(c, lx, y - 2, 16, '#ff7050', .4)
        c.ellipse(lx, y - 2, 4.6, 5.4, (220, 50, 40)); c.ellipse(lx - 1, y - 3, 2.6, 3.6, (240, 110, 70)); c.ellipse(lx - 1, y - 3, 1.2, 1.8, (255, 200, 130))
        c.rect(lx - 2, y - 8, lx + 2, y - 7, (60, 40, 30)); c.rect(lx - 2, y + 3, lx + 2, y + 4, (60, 40, 30))
        c.rect(lx, y + 5, lx, y + 9, (220, 180, 70))
    else:                                                        # glowing crystal
        k = (.4, .55, .65, .55)[(t + x) % 4]
        glow(c, x, y, 18, '#60e0ff', k)
        c.poly([(x - 3, y + 6), (x + 3, y + 6), (x + 1, y - 8), (x - 1, y - 8)], (110, 220, 250)); c.line(x - 1, y + 5, x - 1, y - 6, (210, 250, 255))
        c.line(x + 2, y + 5, x + 1, y - 6, (70, 170, 220))
        c.poly([(x + 3, y + 6), (x + 7, y + 6), (x + 5, y - 1)], (90, 200, 240)); c.poly([(x - 3, y + 6), (x - 6, y + 6), (x - 5, y + 1)], (90, 200, 240))
        c.rect(x - 7, y + 7, x + 7, y + 8, (70, 66, 80))


L = lambda n, kind, tags, fn, *a: P('light.' + n, 'light', kind, tags, fn, *a)
L('lantern', 'hang', 'rustic tavern fantasy nautical ship camp', lantern)
L('lantern.dim', 'hang', 'rustic horror dungeon mine under', lantern, 96, '#e09050', 26, (40, 34, 30))
L('lantern.green', 'hang', 'horror sewer crypt under', lantern, 96, '#90e0a0', 28, (40, 50, 44))
L('chandelier', 'hang', 'tavern fantasy castle noble', chandelier)
L('chandelier.iron', 'hang', 'castle fantasy horror dungeon', chandelier, 96, (50, 50, 60))
L('chandelier.crystal', 'hang', 'noble mansion club', chandelier, 96, (200, 170, 80), True)
L('paper.red', 'hang', 'wuxia east tea sect', paper_lantern)
L('paper.three', 'hang', 'wuxia east tea sect shop', paper_lantern, 96, (220, 50, 40), 3)
L('paper.white', 'hang', 'wuxia east sacred horror', paper_lantern, 96, (230, 226, 210), 2)
L('paper.faction', 'hang', 'wuxia east sect faction', paper_lantern, 96, K1, 3)
L('panels', 'hang', 'modern office medical police lab school', panels)
L('panels.flicker', 'hang', 'modern horror medical under transit', panels, (32, 96, 160), 16, (255, 255, 250), (150, 156, 156), 1)
L('panels.cyan', 'hang', 'tech cyber lab ship-scifi', panels, (40, 96, 152), 18, (190, 250, 255), (90, 130, 140))
L('bulb', 'hang', 'modern alley shack under garage horror', bulb)
L('bulb.cold', 'hang', 'modern under industrial horror', bulb, 96, '#c8e0ff', 1)
L('spots', 'hang', 'club', spots)
L('spots.gold', 'hang', 'club noble', spots, ('#ffd060', '#ff8040'))
L('disco', 'hang', 'club', disco)
L('neon.cyan', 'hang', 'cyber tech club', neon_tube)
L('neon.pink', 'hang', 'cyber club', neon_tube, (255, 60, 170))
L('neon.amber', 'hang', 'cyber industrial under', neon_tube, (255, 170, 50), 6, 20, 172)
L('orb.blue', 'hang', 'magic study sacred', orb)
L('orb.violet', 'hang', 'magic horror crypt', orb, 96, '#c080ff')
L('orb.gold', 'hang', 'magic sacred wuxia', orb, 96, '#ffd070')
L('alarm', 'hang', 'tech industrial military under cyber', alarm)
L('glow.warm', 'hang', 'noble sacred castle', lambda c, t: glow(c, 96, 4, 52, '#ffd080', (.3, .36, .32, .38)[t], 20))
L('glow.cold', 'hang', 'noble sacred snow horror', lambda c, t: glow(c, 96, 4, 52, '#b0d0ff', (.3, .36, .32, .38)[t], 20))
for _k, _tg in (('torch', 'fantasy castle dungeon cave rustic'), ('candle', 'noble mansion sacred study horror tavern'), ('lamp', 'modern home office shop'),
                ('neon', 'cyber club alley'), ('red', 'wuxia east sect tea'), ('crystal', 'magic cave tech snow')):
    L('wall.' + _k, 'wlight', _tg, sconce, 66, 40, 20, _k)
