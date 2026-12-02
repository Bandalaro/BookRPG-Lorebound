"""kit64 -- the 64x96 NPC parts kit (HD art 2, 2026-11-20). Contract: docs/features/npc-kit-64.md.

Successor of rig_small.py (32x48, kept untouched as the legacy kit). Same idea: every part is drawn once as
palette-slot tokens, tagged with plain words, baked to a JSON atlas, recoloured and stacked by `compose()`.
New here: two base bodies (female / male) with their own anchors, gendered drawings per part (rows_f / rows_m),
5-tone shading ramps, an `armor` layer over the outfit, a `cloak` layer over the armor, body ink, and a
registry that merges the wardrobe lanes' modules:

    kit64_outfit.py (F2)   kit64_head.py (F3)   kit64_gear.py (F4)      each: PARTS = {"layer/name": record}

API (the bake / ports use only these):
    atlas()                 -> dict (format 'npc-atlas/3'), every registered part incl. the lanes' modules
    write_atlas(path)
    compose(spec, at)       -> H rows of W (r,g,b)|None      spec = {g, build, parts:{layer:name}, pal:{slot:'#rrggbb'}}
    reg(PARTS, layer, name, **record)   validate + store a part (lanes use this)
    rows(px)                -> 96 strings of 64 two-char tokens from a {(x, y): token} dict
Authoring toolkit (lanes may use it): ell, poly, blob, stroke, spline, mirror, shade, paint, grid, put_grid ...

Determinism: no RNG at all except `rnd(seed)` (random.Random with a fixed seed); integer maths in compose().
"""
import json, math, os, random

# ================================================================================================ the contract
W, H = 64, 96
MID = 32                     # mirror axis in continuous coords: pixel x <-> 63 - x
OUT = (16, 10, 24)           # outline tint (compose blends it with the neighbours)
BODY_TOP = 38                # column surgery of a build touches only body-group rows >= this
FOOT_TOP = 88                # a long skirt / robe (`clipfoot`) hides footwear rows above this
# palette slots (letter -> what the runtime palette colours). r and i are DERIVED from the skin when the spec has none.
SLOTS = 'shetubocamkpynqglwrizv'
SLOT_NAMES = dict(s='skin', h='hair', e='eye iris', t='top cloth', u='2nd cloth / lining', b='bottom cloth',
                  o='boots', c='hat', a='accent / trim', m='metal', k='cape / cloak', p='prop', y='tie / sash',
                  n='neon / glow', q='mask', g='emblem', l='flower', w='wood / leather', r='rouge: lips, blush (derived)',
                  i='ink: tattoos (derived)', z='stubble (derived)', v='stubble fade (derived)')
SHADES = '01234'             # 0 dark, 1 base, 2 light, 3 deep (darkest), 4 highlight (lightest)
FIXED = {'0': (30, 18, 26), '1': (250, 246, 240), '2': (206, 48, 60), '3': (170, 220, 240), '4': (255, 207, 90),
         '5': (12, 8, 18), '6': (176, 176, 190), '7': (150, 70, 70), '8': (90, 160, 80), '9': (36, 30, 44),
         'a': (255, 140, 50), 'b': (92, 36, 40), 'c': (120, 130, 160), 'd': (140, 28, 40), 'e': (232, 120, 140),
         'f': (236, 224, 196),
         # new in kit64
         'g': (72, 66, 84), 'h': (52, 46, 62), 'i': (98, 92, 110),       # underwear neutral ramp (dark / deeper / light)
         'j': (222, 214, 222), 'k': (150, 146, 164),                      # eye white shade, cool grey
         'l': (58, 34, 38), 'm': (120, 52, 58)}                           # scar tissue dark, mid
# derived slots: base = skin + (target - skin) * num / 256
DERIVED = {'r': ((186, 64, 80), 104), 'i': ((34, 42, 76), 168), 'z': ((58, 52, 62), 76), 'v': ((58, 52, 62), 38)}

# z-order. group 'b' = body (gets the build's column / row surgery), 'h' = head (only shifted by the build's height)
LAYERS = [('back', 'b'),                                    # wholly behind the body: quiver, sword on back, wings
          ('body', 'b'), ('head', 'h'),                     # base body (rows_f / rows_m), head shape (jaw)
          ('tattoo', 'b'), ('nose', 'h'), ('feature', 'h'), ('mark', 'h'), ('ink', 'h'),
          ('mouth', 'h'), ('eyes', 'h'), ('brows', 'h'), ('facial', 'h'), ('hair', 'h'),
          ('lower', 'b'), ('torso', 'b'), ('sleeves', 'b'), ('footwear', 'b'),
          ('armor', 'b'), ('emblem', 'b'), ('cloak', 'b'),
          ('neck', 'b'), ('headwear', 'h'), ('facewear', 'h'), ('prop', 'b')]
GROUP = dict(LAYERS)
# the BACK PASS: before `body`, each chosen part's `rows_back` is drawn, deepest first (a cape behind long hair)
BACK_ORDER = ['prop', 'back', 'cloak', 'armor', 'torso', 'sleeves', 'lower', 'footwear', 'neck', 'headwear', 'hair']
# the LOCKS PASS: right after `footwear`, the hair's `rows_locks` (long locks lying over the chest / shoulders)
LOCKS_AFTER = 'footwear'
RIM = ['emblem', 'prop']     # body px touching these layers darken once (c*5>>3): badges and held things read
AMBIENCES = ['castle', 'frontier', 'manor', 'modern', 'neon', 'noir', 'north', 'occult', 'sea', 'silk',
             'scifi', 'school', 'desert']          # last three new in kit64 (mecha / sci-fi, school life, desert)

# anchors of the two base bodies, full-length art (the `average` build then removes 4 leg rows: feet stay put,
# everything above moves down 4). x = pixel column (screen left = the figure's right side; we say L / R = screen).
ANCHORS = {
    'm': dict(head=(19, 9, 44, 35), eye_y=23, eye_l=(23, 28), eye_r=(35, 40), brow_y=(18, 20), nose=(29, 25, 34, 30),
              mouth=(28, 32, 35, 33), ear_l=(16, 22, 18, 29), ear_r=(45, 22, 47, 29), chin_y=35, jaw=(20, 29, 43, 29),
              neck=(26, 33, 37, 42), shoulder_y=42, shoulder=(10, 53), chest=(15, 44, 48, 56), waist=(19, 60, 44, 63),
              hips=(18, 64, 45, 71), crotch_y=72, arm_l=(9, 44, 16, 70), arm_r=(47, 44, 54, 70), elbow_y=58,
              wrist_y=70, hand_l=(8, 71, 15, 78), hand_r=(48, 71, 55, 78), grip_l=(11, 75), grip_r=(52, 75),
              knee_y=80, leg_l=(19, 72, 31, 88), leg_r=(32, 72, 44, 88), ankle_y=88, foot_l=(17, 89, 30, 93),
              foot_r=(33, 89, 46, 93)),
    'f': dict(head=(19, 9, 44, 35), eye_y=23, eye_l=(23, 28), eye_r=(35, 40), brow_y=(18, 20), nose=(29, 25, 34, 30),
              mouth=(28, 32, 35, 33), ear_l=(16, 22, 18, 29), ear_r=(45, 22, 47, 29), chin_y=35, jaw=(21, 28, 42, 28),
              neck=(27, 33, 36, 42), shoulder_y=43, shoulder=(13, 50), chest=(17, 45, 46, 55), waist=(21, 57, 42, 61),
              hips=(16, 63, 47, 71), crotch_y=72, arm_l=(12, 45, 18, 69), arm_r=(45, 45, 51, 69), elbow_y=57,
              wrist_y=69, hand_l=(11, 70, 17, 77), hand_r=(46, 70, 52, 77), grip_l=(14, 74), grip_r=(49, 74),
              knee_y=80, leg_l=(18, 72, 31, 88), leg_r=(32, 72, 45, 88), ankle_y=88, foot_l=(19, 89, 30, 93),
              foot_r=(33, 89, 44, 93)),
}

# builds: column / row surgery on body-group layers. Ops run in list order; a col < 32 moves the cols LEFT of it,
# a col >= 32 the cols RIGHT of it. del_rows: the row goes, everything above moves down one. dup_rows: the row is
# doubled, everything above moves up one. Head-group layers shift down by len(del_rows) - len(dup_rows).
# col_rows [y0, y1] limits the column surgery to those rows. The art is drawn at full (tall-1) leg length.
_LEG = [76, 77, 84, 85]
BUILDS = {
    'average': {'del_rows': _LEG},
    'tall':    {'dup_rows': [60, 78, 86]},                                                        # 7 over average
    'slim':    {'del_cols': [25, 25, 38, 38], 'del_rows': _LEG},                                  # 4 narrower
    'broad':   {'dup_cols': [25, 25, 25, 38, 38, 38], 'del_rows': _LEG},                          # 6 wider
    'brawny':  {'dup_cols': [24, 24, 24, 24, 39, 39, 39, 39], 'col_rows': [38, 57], 'del_rows': _LEG},   # V: shoulders 8 wider
    'heavy':   {'dup_cols': [25, 25, 25, 25, 38, 38, 38, 38], 'col_rows': [50, 93], 'del_rows': _LEG},   # belly / hips / legs 8 wider
    'stout':   {'dup_cols': [25, 25, 25, 38, 38, 38], 'del_rows': _LEG + [55, 56, 66]},           # 6 wider, 3 shorter
    'squat':   {'dup_cols': [25, 25, 38, 38], 'del_rows': _LEG + [74, 75, 80, 82, 83, 86]},       # 4 wider, very short legs
    'small':   {'del_rows': _LEG + [52, 53, 75, 82]},                                             # 4 shorter
    'petite':  {'del_cols': [25, 25, 38, 38], 'del_rows': _LEG + [52, 53, 58, 66, 75, 82]},       # narrow, 6 shorter
    'child':   {'del_cols': [24, 25, 26, 37, 38, 39], 'del_rows': _LEG + [46, 50, 53, 56, 59, 64, 68, 74, 75, 79, 82, 86]},  # 12 shorter
    'elder':   {'del_rows': _LEG + [48, 49], 'del_cols': [25, 38]},                               # stooped, a bit thinner
}

PARTS = {}    # "layer/name" -> record (see reg)
CATS = {}     # layer -> [names] in registration order

# fields of a part record --------------------------------------------------------------------------------------------
ROW_FIELDS = ('rows', 'rows_back', 'rows_locks')                 # each may come as X, X_f, X_m
META = {'tags': list, 'roles': list, 'at': list, 'g': str, 'age': str, 'kind': str, 'fits': str, 'arms': str,
        'clip': int, 'clipfoot': int, 'onepiece': int, 'noface': int, 'livery': int, 'rare': int, 'pal': dict,
        'r32': str, 'weight': int, 'hides': list, 'note': str}


def rows(px):
    """{(x, y): token} -> H strings of W two-char tokens ('..' = empty)."""
    return [''.join(px.get((x, y), '..') for x in range(W)) for y in range(H)]


def _valid_tok(t):
    return t == '..' or (len(t) == 2 and ((t[0] == 'x' and t[1] in FIXED) or (t[0] in SLOTS and t[1] in SHADES)))


def reg(store, layer, name, **rec):
    """Validate a part and put it in `store` ('layer/name' -> record). Row fields accept a px dict or a row list.
    `at` must be ['any'] or ambience words; g '' | 'f' | 'm' (who may get it from the seed; words override)."""
    assert layer in GROUP, layer
    key = f'{layer}/{name}'
    assert key not in store, key
    out = {}
    for f, v in rec.items():
        base = f[:-2] if f.endswith(('_f', '_m')) else f
        if base in ROW_FIELDS:
            r = rows(v) if isinstance(v, dict) else list(v)
            assert len(r) == H and all(len(s) == 2 * W for s in r), (key, f)
            assert all(_valid_tok(s[i:i + 2]) for s in r for i in range(0, 2 * W, 2)), (key, f)
            out[f] = r
        else:
            assert base in META, (key, f)
            out[f] = v
    assert any(f in out for f in ('rows', 'rows_f', 'rows_m', 'rows_back', 'rows_back_f', 'rows_back_m')), key
    out.setdefault('tags', [])
    out.setdefault('roles', [])
    out.setdefault('at', ['any'])
    assert out['at'] == ['any'] or all(a in AMBIENCES for a in out['at']), (key, out['at'])
    assert out.get('g', '') in ('', 'f', 'm'), key
    store[key] = out
    return out


def P(layer, name, **rec):
    """Register one of THIS module's parts."""
    reg(PARTS, layer, name, **rec)
    CATS.setdefault(layer, []).append(name)


# ================================================================================================ authoring toolkit
# Shapes are sets of (x, y) pixels; geometry is given in continuous coordinates (pixel x covers [x, x+1), its centre
# is x + .5; the mirror axis is x = 32). Paint = {(x, y): token}.
def rnd(seed):
    return random.Random(seed)


def ell(cx, cy, rx, ry):
    return {(x, y) for y in range(int(cy - ry) - 1, int(cy + ry) + 2) for x in range(int(cx - rx) - 1, int(cx + rx) + 2)
            if ((x + .5 - cx) / rx) ** 2 + ((y + .5 - cy) / ry) ** 2 <= 1.0}


def poly(pts):
    """Pixels whose centre lies inside the polygon (even-odd)."""
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    out = set()
    n = len(pts)
    for y in range(int(min(ys)) - 1, int(max(ys)) + 2):
        cy = y + .5
        cross = []
        for i in range(n):
            (x0, y0), (x1, y1) = pts[i], pts[(i + 1) % n]
            if (y0 <= cy < y1) or (y1 <= cy < y0):
                cross.append(x0 + (cy - y0) * (x1 - x0) / (y1 - y0))
        cross.sort()
        for a, b in zip(cross[::2], cross[1::2]):
            for x in range(int(math.floor(a)) - 1, int(math.ceil(b)) + 1):
                if a <= x + .5 < b:
                    out.add((x, y))
    return out


def spline(pts, closed=True, n=6):
    """Catmull-Rom through the points -> a dense polyline."""
    m = len(pts)
    out = []
    rng = range(m) if closed else range(m - 1)
    for i in rng:
        p0 = pts[(i - 1) % m] if closed else pts[max(i - 1, 0)]
        p1, p2 = pts[i], pts[(i + 1) % m] if closed else pts[i + 1]
        p3 = pts[(i + 2) % m] if closed else pts[min(i + 2, m - 1)]
        for k in range(n):
            t = k / n
            t2, t3 = t * t, t * t * t
            out.append(tuple(.5 * (2 * p1[j] + (-p0[j] + p2[j]) * t + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t2 +
                                   (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * t3) for j in (0, 1)))
    if not closed:
        out.append(tuple(pts[-1]))
    return out


def blob(pts, n=6):
    """A smooth closed shape through the points."""
    return poly(spline(pts, True, n))


def _dseg(px, py, a, b):
    (ax, ay), (bx, by) = a, b
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / L))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def stroke(pts, r0, r1=None, smooth=True):
    """A tapered stroke (radius r0 -> r1) along a curve through pts."""
    r1 = r0 if r1 is None else r1
    line = spline(pts, False, 8) if smooth and len(pts) > 2 else [tuple(p) for p in pts]
    xs, ys = [p[0] for p in line], [p[1] for p in line]
    R = max(r0, r1)
    out = set()
    L = len(line) - 1
    for y in range(int(min(ys) - R) - 1, int(max(ys) + R) + 2):
        for x in range(int(min(xs) - R) - 1, int(max(xs) + R) + 2):
            for i in range(max(L, 1)):
                a, b = line[i], line[min(i + 1, L)]
                r = r0 + (r1 - r0) * (i / max(L, 1))
                if _dseg(x + .5, y + .5, a, b) <= r:
                    out.add((x, y))
                    break
    return out


def line(x0, y0, x1, y1):
    """1-px Bresenham line (pixel coords)."""
    out, dx, dy = set(), abs(x1 - x0), -abs(y1 - y0)
    sx, sy, err = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1), abs(x1 - x0) - abs(y1 - y0)
    while True:
        out.add((x0, y0))
        if (x0, y0) == (x1, y1):
            return out
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x0 += sx
        if e2 <= dx:
            err += dx
            y0 += sy


def path(pts, smooth=True):
    """1-px line along a smooth curve through pixel-centre points."""
    pl = spline([(x + .5, y + .5) for x, y in pts], False, 10) if smooth and len(pts) > 2 else [(x + .5, y + .5) for x, y in pts]
    out = set()
    q = [(int(math.floor(x)), int(math.floor(y))) for x, y in pl]
    for a, b in zip(q, q[1:]):
        out |= line(a[0], a[1], b[0], b[1])
    return thin(out)


def thin(S):
    """Remove the corner pixels that make a 1-px line look doubled ('L' elbows)."""
    S = set(S)
    for (x, y) in sorted(S):
        if (x, y) not in S:
            continue
        for dx, dy in ((1, 0), (-1, 0)):
            for ey in (1, -1):
                if (x + dx, y) in S and (x, y + ey) in S and (x + dx, y + ey) not in S:
                    n = sum((x + i, y + j) in S for i in (-1, 0, 1) for j in (-1, 0, 1)) - 1
                    if n == 2:
                        S.discard((x, y))
    return S


def mirror(S):
    if isinstance(S, dict):
        return {(W - 1 - x, y): t for (x, y), t in S.items()}
    return {(W - 1 - x, y) for x, y in S}


def sym(S):
    """The shape plus its mirror image."""
    return S | mirror(S) if not isinstance(S, dict) else {**S, **mirror(S)}


def edge(S, out=True):
    """Boundary pixels of S (4-neighbour)."""
    return {(x, y) for x, y in S if any((x + i, y + j) not in S for i, j in ((1, 0), (-1, 0), (0, 1), (0, -1)))}


def grow(S, r=1):
    for _ in range(r):
        S = S | {(x + i, y + j) for x, y in S for i, j in ((1, 0), (-1, 0), (0, 1), (0, -1))}
    return S


def shrink(S, r=1):
    for _ in range(r):
        S = S - edge(S)
    return S


LIGHT = (-0.55, -0.83)        # unit vector towards the light (upper left)


def _march(S, x, y, dx, dy, cap=40):
    n, fx, fy = 0, x + .5, y + .5
    while n < cap:
        fx += dx
        fy += dy
        if (int(math.floor(fx)), int(math.floor(fy))) not in S:
            return n
        n += 1
    return n


def shade_t(S, dirs=((-0.55, -0.83, 1.0), (-1.0, 0.0, 0.6), (0.0, -1.0, 0.5), (-0.83, -0.55, 0.6))):
    """t per pixel: 0 on the lit (upper-left) side of the shape, 1 on the far side (form-following, no dither)."""
    T = {}
    for (x, y) in S:
        acc = wsum = 0.0
        for dx, dy, w in dirs:
            a, b = _march(S, x, y, dx, dy), _march(S, x, y, -dx, -dy)
            acc += w * (a + .5) / (a + b + 1.0)
            wsum += w
        T[(x, y)] = acc / wsum
    return T


def lambert(S, slot, cy, ry, L=(-0.48, -0.56, 0.68), cuts=(0.93, 0.80, 0.30, 0.04)):
    """Round-form shading: the normal comes from each row's own extent (x) and a vertical ellipse (y), lit by L.
    cuts = lower bounds of (4 highlight, 2 light, 1 base, 0 dark); below -> 3 deep, only on the rim."""
    rows_ = {}
    for x, y in S:
        rows_.setdefault(y, []).append(x)
    ed, out = edge(S), {}
    for (x, y) in S:
        xs = rows_[y]
        a, b = min(xs), max(xs) + 1
        nx = (x + .5 - (a + b) / 2) / max((b - a) / 2, 1)
        ny = max(-1.0, min(1.0, (y + .5 - cy) / ry))
        nx, ny = nx * 0.92, ny * 0.7
        nz = math.sqrt(max(0.0, 1 - nx * nx - ny * ny))
        v = nx * L[0] + ny * L[1] + nz * L[2]
        d = '4' if v >= cuts[0] else '2' if v >= cuts[1] else '1' if v >= cuts[2] else '0' if (v >= cuts[3] or (x, y) not in ed) else '3'
        out[(x, y)] = slot + d
    return clean(out)


SPHERE = ((-0.55, -0.83, 1.0), (-1.0, 0.0, 0.6), (0.0, -1.0, 0.5), (-0.83, -0.55, 0.6))
CYL = ((-1.0, 0.0, 1.0), (-0.92, -0.4, 0.35))          # upright cylinders: limbs, torso, hanging cloth
SLAB = ((0.0, -1.0, 1.0), (-0.4, -0.92, 0.4))          # lying shapes: brims, belts, shoulders


def shade(S, slot, cuts=(0.16, 0.42, 0.72, 0.9), hi=None, deep=True, bias=0.0, T=None, dirs=SPHERE):
    """Form shading of a shape with one slot's ramp: highlight / light / base / dark / deep by t (shade_t).
    cuts = upper bounds of (4 highlight, 2 light, 1 base, 0 dark); beyond -> 3 deep (only on the far rim if deep).
    bias shifts the whole shape darker (+) or lighter (-). dirs: SPHERE (default), CYL or SLAB."""
    T = T or shade_t(S, dirs)
    out = {}
    ed = edge(S)
    for p, t in T.items():
        t += bias
        if t < cuts[0]:
            d = '4' if hi is not False else '2'
        elif t < cuts[1]:
            d = '2'
        elif t < cuts[2]:
            d = '1'
        elif t < cuts[3] or not deep or p not in ed:
            d = '0'
        else:
            d = '3'
        out[p] = slot + d
    return clean(out)


def clean(px, passes=2):
    """Remove lone pixels: a token with no equal 4-neighbour whose neighbours agree takes theirs."""
    px = dict(px)
    for _ in range(passes):
        ch = {}
        for (x, y), t in px.items():
            nb = [px.get((x + i, y + j)) for i, j in ((1, 0), (-1, 0), (0, 1), (0, -1))]
            if t in nb or None in nb:
                continue
            best = max(set(nb), key=nb.count)
            if nb.count(best) >= 3:
                ch[(x, y)] = best
        px.update(ch)
    return px


def paint(dst, src, tok=None, only=None):
    """Lay src (a set with tok, or a paint dict) onto dst; only = restrict to these pixels."""
    if tok is not None:
        src = {p: tok for p in src}
    for p, t in src.items():
        if only is None or p in only:
            if t == '--':
                dst.pop(p, None)
            else:
                dst[p] = t
    return dst


def tone(px, S, digit):
    """Re-shade the pixels of S that px has, keeping each one's slot."""
    for p in S:
        if p in px and px[p][0] != 'x':
            px[p] = px[p][0] + digit
    return px


def grid(txt, legend, x0, y0, mirror_to=None):
    """ASCII drawing -> paint. Each char maps through legend ('.' / ' ' = nothing). mirror_to=x: also mirrored,
    so the grid's column 0 lands at (W-1-x0); keys in legend '*' list chars NOT mirrored (catch-lights)."""
    out = {}
    lines = [l for l in txt.strip('\n').split('\n')]
    for j, ln in enumerate(lines):
        for i, ch in enumerate(ln):
            if ch in '. ':
                continue
            out[(x0 + i, y0 + j)] = legend[ch]
    return out


def put_eyes(txt, legend, x0, y0, keep='c', shift=None):
    """A left-eye grid at (x0, y0) and its mirror for the right eye; chars in `keep` (catch-lights) are not mirrored
    but shifted by the same offset, so the light stays upper-left on both eyes."""
    L = grid(txt, legend, x0, y0)
    lines = txt.strip('\n').split('\n')
    w = max(len(l) for l in lines)
    R = {}
    for j, ln in enumerate(lines):
        for i, ch in enumerate(ln):
            if ch in '. ':
                continue
            if ch in keep:
                continue
            R[(W - 1 - (x0 + i), y0 + j)] = legend[ch]
    dx = (W - 1 - (x0 + w - 1)) - x0 if shift is None else shift
    for j, ln in enumerate(lines):
        for i, ch in enumerate(ln):
            if ch in keep:
                R[(x0 + i + dx, y0 + j)] = legend[ch]
    return {**L, **R}


def shift(px, dx, dy):
    return {(x + dx, y + dy): t for (x, y), t in px.items()}


def inside(px):
    return {p: t for p, t in px.items() if 0 <= p[0] < W and 0 <= p[1] < H}


# ================================================================================================ compositor (port this)
def hexrgb(h):
    h = h.lstrip('#')
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def shades(rgb):
    """5-tone ramp, indexed by the token digit: 0 dark, 1 base, 2 light, 3 deep, 4 highlight. Shadows drift cool,
    lights warm (hue-shifted ramps). Integers only."""
    r, g, b = rgb
    return ((r * 178 >> 8, g * 170 >> 8, b * 190 >> 8),
            (r, g, b),
            (r + ((255 - r) * 96 >> 8), g + ((255 - g) * 84 >> 8), b + ((255 - b) * 60 >> 8)),
            (r * 112 >> 8, g * 102 >> 8, b * 138 >> 8),
            (r + ((255 - r) * 176 >> 8), g + ((255 - g) * 160 >> 8), b + ((255 - b) * 118 >> 8)))


def _derive(skin, target, num):
    return tuple(s + ((t - s) * num >> 8) for s, t in zip(skin, target))


def _grid(rws):
    return [[None if r[i:i + 2] == '..' else r[i:i + 2] for i in range(0, 2 * W, 2)] for r in rws]


def _build(g, b, top):
    y0, y1 = b.get('col_rows', (top, H - 1))
    for y in range(max(top, y0), y1 + 1):
        row = g[y]
        for x in b.get('del_cols', ()):
            row = ([None] + row[:x] + row[x + 1:]) if x < W // 2 else (row[:x] + row[x + 1:] + [None])
        for x in b.get('dup_cols', ()):
            row = (row[1:x + 1] + row[x:]) if x < W // 2 else (row[:x + 1] + row[x:-1])
        g[y] = row
    for r in b.get('del_rows', ()):
        del g[r]
        g.insert(0, [None] * W)
    for r in b.get('dup_rows', ()):
        g.insert(r, list(g[r]))
        del g[0]
    return g


def field(p, f, g):
    """A part's row field for presentation g: f_f for 'f', f_m for 'm' and 'x', else plain f."""
    return p.get(f + ('_f' if g == 'f' else '_m')) or p.get(f)


def compose(spec, at, outline=True):
    """spec = {'g': 'f'|'m'|'x', 'build': str, 'parts': {layer: name}, 'pal': {slot: '#rrggbb'}} -> H rows of W (r,g,b)|None.
    body defaults to 'base', head to 'oval', nose to 'straight'. g 'x' draws the male body and every part's male / neutral drawing."""
    g = spec.get('g') or 'x'
    pal = {k: shades(hexrgb(v)) for k, v in spec['pal'].items()}
    skin = hexrgb(spec['pal'].get('s', '#d8a888'))
    for k, (tgt, num) in at['derived'].items():
        if k not in pal:
            pal[k] = shades(_derive(skin, tuple(tgt), num))
    fixed = at['fixed']
    parts = dict(spec['parts'])
    parts.setdefault('body', 'base')
    parts.setdefault('head', 'oval')
    parts.setdefault('nose', 'straight')
    P = at['parts']
    hw = P.get(f"headwear/{parts.get('headwear')}", {})
    lw = P.get(f"lower/{parts.get('lower')}", {})
    b = at['builds'][spec.get('build', 'average')]
    dy = len(b.get('del_rows', ())) - len(b.get('dup_rows', ()))
    group = dict(at['layers'])
    # the draw list: back pass, then the layers (the hair's locks after `locks_after`)
    todo = [(L, 'rows_back') for L in at['back_order']]
    for L, _ in at['layers']:
        todo.append((L, 'rows'))
        if L == at['locks_after']:
            todo.append(('hair', 'rows_locks'))
    out = [[None] * W for _ in range(H)]
    for layer, f in todo:
        name = parts.get(layer)
        if not name or (hw.get('noface') and layer in ('facial', 'facewear', 'ink')):
            continue
        p = P.get(f'{layer}/{name}')
        if p is None:
            continue
        rws = field(p, f, g)
        if not rws:
            continue
        gr = _grid(rws)
        if layer == 'hair' and f == 'rows' and hw.get('clip'):
            gr = [[None] * W if y < hw['clip'] else row for y, row in enumerate(gr)]
        if layer == 'footwear' and lw.get('clipfoot'):
            gr = [[None] * W if y < at['foot_top'] else row for y, row in enumerate(gr)]
        if group[layer] == 'b':
            gr = _build(gr, b, at['body_top'])
        elif dy > 0:
            gr = [[None] * W for _ in range(dy)] + gr[:H - dy]
        elif dy:
            gr = gr[-dy:] + [[None] * W for _ in range(-dy)]
        if layer in at['rim'] and f == 'rows':
            for y in range(H):
                for x in range(W):
                    if out[y][x] is not None and not gr[y][x] and any(
                            0 <= x + i < W and 0 <= y + j < H and gr[y + j][x + i] for i, j in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                        out[y][x] = tuple(c * 5 >> 3 for c in out[y][x])
        for y in range(H):
            for x in range(W):
                t = gr[y][x]
                if t:
                    out[y][x] = tuple(fixed[t[1]]) if t[0] == 'x' else pal[t[0]][int(t[1])]
    if not outline:
        return out
    res = [row[:] for row in out]
    for y in range(H):
        for x in range(W):
            if out[y][x] is None:
                nb = [out[y + j][x + i] for i, j in ((1, 0), (-1, 0), (0, 1), (0, -1))
                      if 0 <= x + i < W and 0 <= y + j < H and out[y + j][x + i] is not None]
                if nb:
                    res[y][x] = tuple((sum(n[k] for n in nb) // len(nb) * 69 + OUT[k] * 187) >> 8 for k in range(3))
    return res

# ================================================================================================ ART: base bodies
# Light from the upper left. Skin = slot s (5 tones). The body wears a plain neutral undergarment (fixed g / h / i),
# so a figure is decent whatever the outfit layers leave bare. Arms lie OVER the torso with a contact shadow.
def _ramp_fixed(px, light='xi', base='xg', dark='xh'):
    m = {'4': light, '2': light, '1': base, '0': dark, '3': dark}
    return {p: m[t[1]] for p, t in px.items()}


def _over(dst, src, shadow='s0'):
    """Lay a shaded piece over dst; skin of dst that touches the piece (but is not covered) takes a contact shadow."""
    S = set(src)
    for (x, y) in list(dst):
        if (x, y) in S:
            continue
        if any((x + i, y + j) in S for i, j in ((1, 0), (-1, 0), (0, 1))) and dst[(x, y)][0] == 's':
            dst[(x, y)] = shadow
    dst.update(src)
    return dst


SKIN_CUTS = (0.07, 0.30, 0.70, 0.93)


def _skin(S, bias=0.0, cuts=SKIN_CUTS, dirs=SPHERE):
    return shade(S, 's', cuts, bias=bias, dirs=dirs)


def limb(S, cuts=(0.22, 0.58, 0.86), lit_rim=True):
    """Upright-cylinder skin shading by each row's own extent (u = 0 at the left rim, 1 at the right): light / base /
    dark bands that follow the limb's outline exactly, so a tapering limb has no stair or ring artefacts; deep only on
    the right rim pixel."""
    rows_ = {}
    for x, y in S:
        rows_.setdefault(y, []).append(x)
    ext = {y: (min(v), max(v)) for y, v in rows_.items()}
    sm = {y: tuple(sum(ext[k][i] for k in (y - 1, y, y + 1) if k in ext) / sum(k in ext for k in (y - 1, y, y + 1))
                   for i in (0, 1)) for y in ext}           # extents smoothed over 3 rows: no zigzag terminator
    out = {}
    for (x, y) in S:
        a, b = ext[y]
        sa, sb = sm[y]
        u = (x - sa + .5) / (sb - sa + 1)
        d = '2' if u < cuts[0] else '1' if u < cuts[1] else '0' if u < cuts[2] else '0'
        if x == b and b - a >= 3:
            d = '3'
        if x == a and not lit_rim and b - a >= 3:
            d = '1'
        out[(x, y)] = 's' + d
    return clean(out)


def _sym_poly(left):
    """left-half outline from a point on the axis (or near the top), round the left side, to a point on the axis
    -> the full symmetric polygon."""
    right = [(2 * MID - x, y) for x, y in reversed(left[:-1])]
    return left + right


BODY_GEO = {
    'm': dict(
        torso=[(27.5, 35), (26.6, 38.4), (22, 39.7), (17, 40.9), (14.2, 42.4), (14.0, 45.5), (15.4, 49), (16.4, 53),
               (17.4, 57), (18.8, 60.5), (19.1, 63.5), (18.5, 66.5), (18.7, 70.5), (21.5, 73), (27.5, 73.6), (32, 74)],
        delt=(14.4, 46.0, 4.5, 5.0), upper=[(13.6, 47.5), (13.2, 52), (12.8, 57.4)], ur=(3.2, 2.6),
        fore=[(12.7, 58.0), (12.3, 62.5), (11.9, 69.2)], fr=(2.9, 2.1),
        hand=[(9.9, 69.4), (13.9, 69.4), (14.9, 72.4), (14.7, 76.0), (13.4, 78.6), (11.4, 79.0), (9.6, 77.4), (9.0, 73.4)],
        thumb=[(13.6, 71.2), (14.6, 76.4)],
        thigh=[(18.9, 69.5), (25, 70.6), (31.7, 71.4), (31.3, 76), (30.0, 80.4), (22.2, 80.6), (19.8, 76)],
        knee=(26.0, 81.4, 3.7, 1.9),
        calf=[(22.2, 81.4), (29.6, 81.4), (29.5, 85), (28.6, 88.4), (23.6, 88.4), (21.8, 85.2)],
        foot=[(23.6, 87.8), (28.8, 87.8), (29.6, 90.6), (29.8, 93.7), (19.4, 93.9), (18.4, 92.6), (20.4, 90.6), (23.0, 89.6)],
        under=[(32, 63.6), (25.5, 63.4), (19.2, 62.8), (18.3, 66.0), (18.4, 70.0), (19.4, 73.6), (23.5, 74.8), (29.6, 75.0), (32, 75.6)],
        top=None, neck=(26.4, 33, 37.6, 42),
        arm_o=[(14.4, 41.5), (10.6, 45), (10.2, 49), (10.0, 53), (10.2, 56.6), (10.7, 58.0), (10.2, 59.4), (9.6, 61.5), (9.7, 64.5),
               (10.2, 67.5), (10.6, 69.8), (13.4, 69.8), (13.9, 67), (14.8, 63), (15.4, 60.4), (15.1, 58.4), (15.7, 56.8), (16.6, 52.5),
               (16.9, 48), (17.6, 45)],
        leg_o=[(18.9, 69.5), (19.3, 73), (20.2, 77), (21.2, 80.2), (21.4, 82), (21.1, 84.2), (22.0, 86.6), (23.4, 88.6), (28.4, 88.6),
               (29.0, 86), (29.6, 83.4), (30.2, 81), (30.8, 78), (31.6, 74), (31.8, 71.2), (25, 70.6)]),
    'f': dict(
        torso=[(28.4, 35), (27.9, 38.8), (23.6, 40.6), (19.6, 41.9), (17.4, 43.4), (17.3, 46.2), (18.4, 49.8), (19.3, 53.2),
               (20.7, 56.4), (21.9, 59.2), (21.0, 62.2), (18.4, 65.2), (16.7, 68.4), (16.9, 71.2), (20, 73.2), (27, 73.6), (32, 73.9)],
        delt=(18.3, 46.0, 3.3, 3.9), upper=[(17.6, 47.4), (17.1, 52), (16.6, 56.4)], ur=(2.5, 2.2),
        fore=[(16.5, 57.2), (16.1, 62), (15.6, 68.0)], fr=(2.3, 1.7),
        hand=[(13.8, 68.2), (17.2, 68.2), (18.0, 71.2), (17.8, 74.6), (16.6, 77.2), (14.9, 77.6), (13.6, 76.0), (13.2, 72.0)],
        thumb=[(17.2, 69.8), (17.8, 74.6)],
        thigh=[(16.9, 68.6), (24, 70.3), (31.7, 71.2), (31.3, 76), (30.0, 80.4), (22.6, 80.6), (19.6, 76.4)],
        knee=(26.1, 81.4, 3.4, 1.8),
        calf=[(22.8, 81.4), (29.5, 81.4), (29.3, 85), (28.4, 88.4), (24.4, 88.4), (22.4, 85.2)],
        foot=[(24.4, 87.8), (28.6, 87.8), (29.3, 90.6), (29.4, 93.7), (21.2, 93.9), (20.4, 92.8), (22.2, 90.8), (24.0, 89.8)],
        under=[(32, 64.4), (26, 64.2), (20.4, 63.4), (17.6, 66.4), (16.9, 70.6), (19.6, 73.0), (23.5, 74.4), (29.6, 74.8), (32, 75.4)],
        top=[(32, 47.6), (26, 46.6), (20.6, 46.6), (19.4, 49.6), (20.0, 53.4), (23.0, 55.0), (27.4, 55.0), (32, 54.4)],
        neck=(27.6, 33, 36.4, 42),
        arm_o=[(18.3, 42.2), (15.0, 46), (14.9, 50), (14.6, 54), (14.6, 56.2), (15.0, 57.2), (14.4, 59), (14.1, 61.5), (14.2, 64.5),
               (14.0, 68.4), (17.3, 68.4), (17.6, 65), (18.4, 61.5), (18.8, 59), (18.5, 57.4), (18.9, 55.6), (19.7, 52), (20.1, 48),
               (20.4, 45.6)],
        leg_o=[(16.9, 68.6), (17.8, 72), (19.4, 76), (21.4, 80.0), (21.8, 82), (21.6, 84.2), (22.6, 86.6), (24.2, 88.6), (28.2, 88.6),
               (28.9, 86), (29.4, 83.4), (30.0, 81), (30.8, 77.6), (31.6, 73.6), (31.8, 71.2), (24, 70.3)]),
}


def body_shapes(g):
    """The silhouettes of one base body: dict piece -> pixel set (left pieces; mirror for the right)."""
    G = BODY_GEO[g]
    s = {'torso': blob(_sym_poly(G['torso']), 4)}
    nx0, ny0, nx1, ny1 = G['neck']
    s['neck'] = {(x, y) for x in range(int(nx0), int(nx1) + 1) for y in range(ny0, ny1)}
    s['arm'] = ell(*G['delt']) | blob(G['arm_o'], 4)               # one piece: deltoid, elbow notch, forearm taper
    s['hand'] = blob(G['hand'], 5)
    s['leg'] = blob(G['leg_o'], 4)                                 # one tapered piece: thigh, knee, calf bulge, ankle
    s['foot'] = blob(G['foot'], 5)
    return s


def _hand(g, side):
    """A relaxed hanging hand seen from the front: back of the hand lit on its outer side, the thumb lying in front on
    the body side, three finger gaps at the tips, a knuckle row."""
    G = BODY_GEO[g]
    S = body_shapes(g)['hand']
    hp = _skin(S, bias=0.05, dirs=CYL)
    xs = sorted({x for x, _ in S})
    y0, y1 = min(y for _, y in S), max(y for _, y in S)
    th = stroke(G['thumb'], 1.1, 0.9, smooth=False)
    for p in th:
        if p in S:
            hp[p] = 's1'
    for (x, y) in th:                                              # the thumb's own edge towards the fingers
        if (x - 1, y) in S and (x - 1, y) not in th:
            hp[(x - 1, y)] = 's0'
    kn = y0 + 4
    for x in xs:                                                   # the knuckle ridge, lit on the outer side
        if (x, kn) in S and (x, kn) not in th:
            hp[(x, kn)] = 's2' if x <= xs[0] + 2 else 's1'
            if (x, kn + 1) in S and (x, kn + 1) not in th:
                hp[(x, kn + 1)] = 's0' if x > xs[0] + 2 else 's1'
    for x in (xs[0] + 2, xs[0] + 4):                               # finger gaps, notched into the tips
        for y in range(kn + 3, y1 + 1):
            if (x, y) in S:
                hp[(x, y)] = 's0'
        if (x, y1) in S and (x, y1 - 1) in S:
            hp[(x, y1)] = '--'
    for x in xs:                                                   # the fingertips' rim
        if (x, y1) in S and hp.get((x, y1)) != '--':
            hp[(x, y1)] = 's0'
    hp = {p: t for p, t in hp.items() if t != '--'}
    return hp if side == 'L' else mirror(hp)


def draw_body(g):
    G, S = BODY_GEO[g], body_shapes(g)
    px = {}
    neck = S['neck'] | mirror(S['neck'])
    paint(px, _skin(neck, bias=0.08, dirs=CYL))
    for (x, y) in neck:                                            # the head's shadow on the neck
        if y <= 37:
            px[(x, y)] = 's3' if y <= 35 and x > 29 else 's0'
    torso = S['torso']
    tp = _skin(torso, bias=0.0, dirs=CYL)
    for (x, y), t in list(tp.items()):                             # lower torso slightly darker (light from above)
        if y >= 64 and t[1] in '24':
            tp[(x, y)] = 's1'
    for (x, y) in torso:                                           # the shoulders' top plane faces the light: one clean lit edge
        if (x, y - 1) not in torso and (x, y - 1) not in neck:
            tp[(x, y)] = 's2' if x < 36 else 's1'
            if (x, y + 1) in tp and tp[(x, y + 1)][1] in '03':
                tp[(x, y + 1)] = 's1' if x < 36 else 's0'
    paint(px, tp)
    for f in ((lambda q: q), mirror):
        _over(px, limb(f(S['leg']), (0.2, 0.55, 0.84) if f is mirror else (0.24, 0.62, 0.88)))
        fp = _skin(f(S['foot']), bias=-0.04, dirs=SLAB)
        for (x, y) in f(S['foot']):
            if (x, y + 1) not in f(S['foot']):
                fp[(x, y)] = 's0'                                  # sole
        _over(px, fp)
    cb = [(21, 41), (24, 40), (27, 40), (29, 41)] if g == 'm' else [(23, 42), (25, 41), (28, 41), (30, 42)]
    for (x, y) in path(cb):                                        # collarbones: a lit ridge, its shadow under it
        for q in ((x, y), (63 - x, y)):
            px[q] = 's2'
            px[(q[0], q[1] + 1)] = 's0'
    if g == 'm':
        for (x, y) in path([(18, 51), (22, 53), (27, 53), (30, 52)]):   # the pecs' lower edge
            px[(x, y)] = 's0'
            px[(63 - x, y)] = 's0'
        for y in range(48, 53):                                    # the soft groove between the pecs
            px[(32, y)] = 's0'
        px[(31, 61)] = px[(32, 61)] = 's0'
        px[(31, 62)] = 's3'
        for (x, y) in path([(23, 57), (25, 61), (27, 63)]):
            px[(x, y)] = 's1'
        for (x, y) in path([(40, 57), (38, 61), (36, 63)]):
            px[(x, y)] = 's0'
    else:
        px[(31, 60)] = px[(32, 60)] = 's0'
        px[(31, 61)] = 's3'
        for (x, y) in path([(21, 61), (22, 64), (22, 67)]):
            px[(x, y)] = 's1'
        for (x, y) in path([(42, 61), (41, 64), (41, 67)]):
            px[(x, y)] = 's0'
    legs = S['leg'] | mirror(S['leg'])
    under = blob(_sym_poly(G['under']), 4) & (torso | legs)
    paint(px, _ramp_fixed(shade(under, 's', (0.1, 0.3, 0.72, 0.95), dirs=CYL)))
    band = {(x, y) for (x, y) in under if (x, y - 1) not in under}
    paint(px, band, 'xh')
    for (x, y) in under:                                           # the legs' split
        if x in (31, 32) and y >= 70:
            px[(x, y)] = 'xh'
    if G['top']:
        top = blob(_sym_poly(G['top']), 4) & torso
        tp = _ramp_fixed(shade(top, 's', (0.1, 0.3, 0.7, 0.95), dirs=CYL))
        for (x, y) in path([(21, 52), (25, 54), (29, 54), (31, 52)]):  # the cups' lower curve
            if (x, y) in top:
                tp[(x, y)] = 'xh'
            if (63 - x, y) in top:
                tp[(63 - x, y)] = 'xh'
        for y in range(49, 54):
            tp[(31, y)] = tp[(32, y)] = 'xh'
        paint(px, tp)
        for (x, y) in top:                                         # a soft shadow under the band
            if (x, y + 1) in torso and (x, y + 1) not in top:
                px[(x, y + 1)] = 's0'
    ky = 80 if g == 'm' else 80                                    # one knee mark: a lit cap, a small shadow under it
    for f, lit in (((lambda q: q), True), (mirror, False)):
        L = f(S['leg'])
        xs = sorted(x for (x, y) in L if y == ky)
        kx = (xs[0] + xs[-1]) // 2 if lit else (xs[0] + xs[-1] + 1) // 2
        if lit:
            px[(kx - 1, ky)] = px[(kx, ky)] = 's2'
        px[(kx, ky + 2)] = px[(kx + (1 if lit else -1), ky + 2)] = 's0'
    for side in ('L', 'R'):
        f = (lambda q: q) if side == 'L' else mirror
        arm = f(S['arm'])
        a = limb(arm, (0.26, 0.64, 0.9) if side == 'L' else (0.14, 0.5, 0.82))
        ey = 58 if g == 'm' else 57
        ax = sorted(x for (x, y) in arm if y == ey)
        if ax:                                                     # the elbow: a crease inside, a lit point outside
            xi = ax[-1] - 1 if side == 'L' else ax[0] + 1
            a[(xi, ey)] = 's0'
            a[(ax[0] + 1, ey - 1) if side == 'L' else (ax[-1] - 1, ey - 1)] = 's2' if side == 'L' else 's1'
        _over(px, a)
        _over(px, _hand(g, side))
    return inside(px)


P('body', 'base', rows_f=draw_body('f'), rows_m=draw_body('m'), tags=[], note='the base body; compose picks f / m by g')


# ================================================================================================ ART: faces
# Eye boxes: left eye x22..28 y20..25 (drawn), the right one is its mirror with the catch-light kept upper-left.
# Female drawings add an upswept lash at the outer corner and a heavier lid; lips take the derived rouge slot r.
_LEG = None


def legacy(layer, name):
    """Plain-word metadata of the same-named 32x48 part (tags, roles, at, g, age, r32, rare) so the word model keeps
    working; at [] becomes ['any']."""
    global _LEG
    if _LEG is None:
        try:
            import rig_small
            _LEG = rig_small.PARTS
        except Exception:
            _LEG = {}
    p = _LEG.get(f'{layer}/{name}')
    if not p:
        return {}
    d = {k: (list(p[k]) if isinstance(p[k], list) else p[k]) for k in ('tags', 'roles', 'g', 'age', 'r32', 'rare') if p.get(k)}
    d['at'] = list(p.get('at') or []) or ['any']
    return d


def LP(layer, name, **rec):
    """P() with the legacy part's word metadata underneath (rec wins)."""
    d = legacy(layer, name)
    d.update(rec)
    P(layer, name, **d)


EYE_LEG = dict(L='x0', W='x1', w='xj', c='x1', i='e0', I='e1', J='e2', P='x5', s='s0', k='xk', d='s2', n='n1', N='n2')
EYES = {   # name: (grid rows from y20, x22..28; lid row index for the lash)
    'open':   ('''
.......
..LLLLL
.LwciiW
..wIPJw
...ss..''', 1),
    'narrow': ('''
.......
.......
.LLLLLL
..wiPiw
...sss.''', 2),
    'happy':  ('''
.......
.......
...LLL.
..L...L
.......''', 2),
    'closed': ('''
.......
.......
.......
.LLLLLL
...sss.''', 3),
    'big':    ('''
..LLLL.
.LwciiL
.wIIiiW
.wIPPJw
..wJJw.
...ss..''', 0),
    'tired':  ('''
.......
..sssss
.LLLLLL
..wiPiw
..sssss
...ss..''', 2),
    'sharp':  ('''
L......
.LLLLLL
..wciiL
...IPJ.
.......''', 1),
    'glow':   ('''
.......
..LLLL.
.LJJJJL
..JIIJ.
...ss..''', 1),
    'lashes': ('''
L.LLLL.
.LwciiL
.wIIiiW
.wIPPJw
..wJJw.
...ss..''', 0),
    'dot':    ('''
.......
.......
...PP..
...PP..''', 2),
    'blank':  ('''
.......
..LLLL.
.LwwwwL
..wkkw.
...ss..''', 1),
    'wide':   ('''
..LLLL.
.LwwwwW
.wwcIiw
.wwIPJw
..wwww.''', 0),
    'almond': ('''
.......
...LLLL
.LLwciL
...wIPJ
....ss.''', 1),
    'hooded': ('''
..sssss
.......
.LLLLLL
..wcPiw
...ss..''', 2),
    'round':  ('''
.......
..LLL..
.LwciL.
.wIPJw.
..www..''', 1),
    'sleepy': ('''
.......
.......
.LLLLLL
.LwIPJw
..sss..''', 2),
    'fierce': ('''
LL.....
.LLLLL.
..LciiL
...IPJ.
.......''', 1),
    'gentle': ('''
.......
..LLLL.
.LwciiL
..wIPJ.
..sddds''', 1),
}


def _eye_px(txt, g, lid):
    px = put_eyes(txt, EYE_LEG, 22, 20)
    if g == 'f' and 'L' in txt:                     # lashes: the lid runs one further out and sweeps up
        for side in (0, 1):
            fx = (lambda x: x) if side == 0 else (lambda x: W - 1 - x)
            row = [x for x in range(22, 29) if (x, 20 + lid) in px and px[(x, 20 + lid)] == 'x0'] or [23]
            ox = min(row)
            px[(fx(ox - 1), 20 + lid)] = 'x0'
            px[(fx(ox - 2), 19 + lid)] = 'x0'
            if (ox, 19 + lid) not in px:
                px[(fx(ox), 19 + lid)] = 'x0'
    return px


for _n, (_t, _lid) in EYES.items():
    _rec = {'rows_f': _eye_px(_t, 'f', _lid), 'rows_m': _eye_px(_t, 'm', _lid)}
    if _n == 'lashes':
        _rec = {'rows': _eye_px(_t, 'f', _lid)}
    LP('eyes', _n, **_rec)
# the asymmetric ones
_open = put_eyes(EYES['open'][0], EYE_LEG, 22, 20)
_wink = {p: t for p, t in _open.items() if p[0] < 32}
_wink.update(mirror(grid('''
.......
.......
...LLL.
..L...L
.......''', EYE_LEG, 22, 20)))
LP('eyes', 'wink', rows=_wink)
_cy = {p: t for p, t in _open.items() if p[0] < 32}
_cy.update(mirror(grid('''
..NNNN.
.NnnnnN
.nNNnnn
..nnnn.
...ss..''', EYE_LEG, 22, 20)))
LP('eyes', 'cyber', rows=_cy)

# ---- brows: a curve per left brow (outer, middle, inner); male 2 px thick, female 1 px with a fuller inner end
BROWS = {
    'flat': [(22, 19), (25, 18), (29, 18)], 'stern': [(22, 18), (26, 18), (29, 20)], 'soft': [(22, 19), (25, 18), (29, 19)],
    'thick': [(22, 19), (25, 18), (29, 18)], 'arched': [(22, 20), (25, 17), (29, 18)], 'thin': [(23, 18), (26, 18), (29, 18)],
    'bushy': [(21, 19), (25, 18), (29, 18)], 'worried': [(22, 19), (26, 18), (29, 17)], 'angry': [(22, 17), (26, 18), (29, 20)],
    'unibrow': [(22, 19), (25, 18), (29, 18)], 'scarred': [(22, 19), (25, 18), (29, 18)], 'short': [(24, 18), (26, 18), (28, 18)],
    'long': [(21, 20), (25, 18), (30, 18)], 'slanted': [(22, 20), (25, 19), (29, 17)], 'feathered': [(22, 19), (25, 17), (29, 18)],
}


def _brow(name, g):
    pts = BROWS[name]
    c = path(pts)
    px = {}
    thick = 2 if g == 'm' else 1
    if name in ('thick', 'bushy'):
        thick += 1
    if name == 'thin':
        thick = 1
    for (x, y) in c:
        px[(x, y)] = 'h0'
        for k in range(1, thick):
            px[(x, y + k)] = 'h3' if k == thick - 1 else 'h0'
    xs = sorted({x for x, _ in c})
    px[(xs[0], [y for x, y in c if x == xs[0]][0])] = 'h1'               # the outer tip fades
    if g == 'f' and thick == 1:
        yi = [y for x, y in c if x == xs[-1]][0]
        px[(xs[-1], yi + 1)] = 'h0'                                     # a fuller inner end
    if name == 'bushy':
        for (x, y) in list(px):
            if (x + y) % 3 == 0:
                px[(x, y - 1)] = 'h1'
    if name == 'feathered':
        for (x, y) in c:
            if x % 2 == 0:
                px[(x, y - 1)] = 'h1'
    if name == 'scarred':
        for y in range(16, 22):
            px.pop((25, y), None)
    out = dict(px)
    out.update(mirror(px))
    if name == 'unibrow':
        for x in range(30, 34):
            out[(x, 19)] = 'h1'
            if g == 'm':
                out[(x, 18)] = 'h0'
    return out


for _n in BROWS:
    LP('brows', _n, rows_f=_brow(_n, 'f'), rows_m=_brow(_n, 'm'))
_r = _brow('flat', 'm')
_r.update(mirror(shift({p: t for p, t in _brow('arched', 'm').items() if p[0] < 32}, 0, -1)))
_rf = _brow('flat', 'f')
_rf.update(mirror(shift({p: t for p, t in _brow('arched', 'f').items() if p[0] < 32}, 0, -1)))
LP('brows', 'raised', rows_f=_rf, rows_m=_r)

# ---- mouths: grid x27..36 from y31. U upper lip, O lower lip, H lip light (rouge on her, skin on him)
MOUTHS = {
    'neutral': '''
...UUUU...
..LLLLLL..
...OHOO...''',
    'wide': '''
..UUUUUU..
.LLLLLLLL.
..OOHOOO..''',
    'open': '''
...UUUU...
...LDDL...
...LDDL...
....OO....''',
    'grin': '''
..UUUUUU..
.LTTTTTTL.
..LLLLLL..
...OOOO...''',
    'dot': '''
....UU....
....LL....
....OO....''',
    'frown': '''
...UUUU...
...LLLL...
..L....L..
...OHO....''',
    'smirk': '''
.....UUUL.
...LLLLL..
....OHO...''',
    'lips': '''
...UUUU...
..UULLUU..
...OHHO...
....OO....''',
    'smile': '''
..L....L..
...LLLL...
....OH....''',
    'pout': '''
....UU....
...ULLU...
...OHHO...
....OO....''',
    'teeth': '''
..UUUUUU..
.LTTTTTTL.
.LTTTTTTL.
..OOOOOO..''',
    'small': '''
....UU....
....LL....
....HO....''',
    'laugh': '''
..UUUUUU..
.LTTTTTTL.
.LDDDDDDL.
..LDDDDL..
...OOOO...''',
    'sneer': '''
...UUUU.U.
..LLLLTTL.
...OHOO...''',
}


def _mouth(txt, g):
    f = g == 'f'
    leg = dict(L='r3', l='s0', D='xb', T='x1', s='s0', U='r0' if f else 's1', O='r1' if f else 's2', H='r2' if f else 's4')
    if f:
        leg['L'] = 'r3'
    return grid(txt, leg, 27, 31)


for _n, _t in MOUTHS.items():
    if _n == 'lips':
        LP('mouth', _n, rows=_mouth(_t, 'f'))
    else:
        LP('mouth', _n, rows_f=_mouth(_t, 'f'), rows_m=_mouth(_t, 'm'))


# ---- noses: x29..35 y24..31, built from a few measures. The region is repainted in base skin first, so a nose
# replaces the head's default one.
NOSES = {   # name: (bridge top y, tip y, tip half-width, flare, hook, upturn)
    'straight': (24, 28, 1, 0, 0, 0), 'button': (26, 28, 1, 0, 0, 1), 'aquiline': (24, 29, 1, 0, 1, 0),
    'broad': (25, 28, 2, 1, 0, 0), 'long': (24, 30, 1, 0, 0, 0), 'upturned': (25, 27, 1, 0, 0, 1),
    'flat': (26, 28, 2, 1, 0, 0), 'roman': (24, 29, 1, 0, 2, 0), 'pointed': (24, 29, 0, 0, 0, 0),
    'crooked': (24, 28, 1, 0, 0, 0), 'small': (26, 28, 0, 0, 0, 0), 'wide': (25, 29, 2, 2, 0, 0),
}


def _nose(name):
    top, tip, hw, flare, hook, up = NOSES[name]
    px = {}
    bx = 31
    for y in range(top, tip):
        dx = 1 if (name == 'crooked' and y >= (top + tip) // 2) else 0
        px[(bx + dx, y)] = 's2'
        px[(bx + 1 + dx, y)] = 's1'
        if hook and y >= tip - 1 - hook:
            px[(bx + 2 + dx, y)] = 's0'
    tx = bx + (1 if name == 'crooked' else 0)
    px[(tx, tip)] = 's4'
    for k in range(1, hw + 1):
        px[(tx - k, tip)] = 's2'
        px[(tx + k, tip)] = 's1'
    px[(tx + hw + 1, tip)] = 's0'
    px[(tx + hw + 1, tip - 1)] = 's0'
    for x in range(tx - hw, tx + hw + 2):                       # the underside
        px[(x, tip + 1)] = 's0'
    px[(tx - hw - 1, tip + 1)] = 's1'
    if up:
        px[(tx - 1, tip + 1)] = 's3'
        px[(tx + 1, tip + 1)] = 's3'
    else:
        px[(tx + 1, tip + 1)] = 's3'
    if flare:
        px[(tx - hw - 1, tip)] = 's0'
        px[(tx + hw + 2, tip)] = 's0'
        if flare > 1:
            px[(tx - hw - 2, tip + 1)] = 's0'
            px[(tx + hw + 2, tip + 1)] = 's3'
    return px


for _n in NOSES:
    P('nose', _n, rows=_nose(_n), tags=['nose', _n])


# ---- features: structure in skin tones (the right side of the face is in shadow, so its marks go one darker)
def _sp(pts, tl='s0', tr='s0', smooth=True):
    S = path(pts, smooth) if len(pts) > 1 else set(pts)
    out = {p: tl for p in S}
    out.update({p: tr for p in mirror(S)})
    return out


FEATURES = {
    'cheekbones':    lambda: {**_sp([(20, 29), (23, 30), (25, 30)], 's0', 's0'), **_sp([(21, 27), (23, 28)], 's2', 's2')},
    'eye_bags':      lambda: _sp([(24, 26), (25, 27), (28, 27)], 's0', 's0'),
    'crows_feet':    lambda: {**_sp([(21, 21), (20, 20)]), **_sp([(21, 23), (20, 23)]), **_sp([(21, 25), (20, 26)])},
    'laugh_lines':   lambda: _sp([(28, 28), (27, 30), (27, 32), (28, 33)], 's0', 's0'),
    'forehead_lines': lambda: {**{(x, 14): 's0' for x in range(25, 39)}, **{(x, 16): 's0' for x in range(27, 37)}},
    'dimples':       lambda: _sp([(26, 32)], 's0', 's0'),
    'double_chin':   lambda: {**{(x, 37): 's1' for x in range(27, 37)}, **{(x, 38): 's0' for x in range(27, 37)}, (26, 37): 's0', (37, 37): 's3'},
    'sunken':        lambda: {**_sp([(21, 28), (22, 29), (22, 31)], 's0', 's0'), **_sp([(23, 29), (23, 30)], 's0', 's0')},
    'hollow_eyes':   lambda: {**_sp([(23, 19), (28, 19)], 's0', 's0', False), **_sp([(23, 26), (28, 26)], 's3', 's3', False)},
    'brow_ridge':    lambda: {**_sp([(22, 17), (29, 17)], 's2', 's2', False), **_sp([(22, 20), (29, 20)], 's0', 's0', False)},
    'cleft_chin':    lambda: {(31, 35): 's0', (32, 35): 's0', (31, 34): 's1'},
    'jowls':         lambda: _sp([(22, 31), (23, 33), (25, 35)], 's0', 's0'),
    'deep_wrinkles': lambda: {**_sp([(28, 28), (27, 31), (28, 33)], 's3', 's3'), **{(x, 14): 's0' for x in range(25, 39)},
                              **{(x, 16): 's0' for x in range(26, 38)}, **_sp([(21, 21), (20, 20)]), **_sp([(21, 24), (20, 25)]),
                              **_sp([(24, 26), (28, 27)], 's0', 's0')},
    'sharp_cheeks':  lambda: {**_sp([(20, 28), (22, 30), (24, 31)], 's3', 's3'), **_sp([(21, 26), (22, 27)], 's4', 's2')},
    'soft_cheeks':   lambda: _sp([(21, 28), (22, 29), (23, 29)], 's2', 's2'),
    'button_chin':   lambda: {(30, 33): 's2', (31, 33): 's2', (32, 34): 's1', (33, 34): 's0', (30, 35): 's0', (33, 35): 's0'},
    'temple_veins':  lambda: {**_sp([(20, 15), (20, 17), (21, 19)], 'i0', 'i0')},
    'scowl_lines':   lambda: {(30, 18): 's0', (30, 19): 's0', (33, 18): 's0', (33, 19): 's0'},
}
_FAGE = {'crows_feet': 'adult elder', 'deep_wrinkles': 'elder', 'jowls': 'adult elder', 'forehead_lines': 'adult elder',
         'double_chin': 'adult elder', 'temple_veins': 'elder'}
for _n, _f in FEATURES.items():
    _rec = dict(rows=_f(), tags=[_n.replace('_', ' ').split()[0], _n.replace('_', '')])
    if _n in _FAGE:
        _rec['age'] = _FAGE[_n]
    P('feature', _n, **_rec)


# ================================================================================================ ART: hair
# A hair style is built from shapes, back to front: a CAP (the hair hugging the skull, minus the face window under
# its hairline), LOCKS (tapered strokes: fringes, side locks, spikes, tails), BLOBS (buns, puffs, volume). Each
# shape is shaded on its own (round shapes lit as spheres, hanging locks as cylinders), laid over the earlier ones
# with a dark contact line (clumps read), then strand lines and a sheen are added. Front pixels below y40 outside
# the head go to rows_locks (they lie over the clothes); `back` shapes go to rows_back (behind the body).
HCX, HCY = 32, 20.6


def hcap(v=0.8, line=15.0, side=22.0, top=0.0, window=True, cut=None):
    """The hair hugging the skull. v = volume (px), line = hairline y at the middle, side = how far it comes down
    in front of the ears, top = extra height on the crown."""
    S = ell(HCX, HCY - top / 2, 13.6 + v, 13.4 + v + top / 2)
    S = {p for p in S if p[1] <= side + 0.5 or (p[0] < 19 or p[0] > 44) and p[1] <= side + 2}
    if window:
        S -= face_window(line, side)
    if cut is not None:
        S = {p for p in S if p[1] <= cut}
    return S


def face_window(line=15.0, side=22.0, w=0.0):
    left = [(32, 60), (20.4 - w, 60), (20.4 - w, side), (20.8 - w, line + 4.5), (22.6, line + 1.8), (26.5, line + 0.4), (32, line)]
    return poly(_sym_poly(list(reversed(left))))


def lock(pts, r0=2.0, r1=0.6):
    return stroke(pts, r0, r1)


def ball_light(S, slot, cx, cy, r, L=(-0.5, -0.6, 0.62), cuts=(0.80, 0.36, -0.12)):
    """Shading by a fixed sphere's normal (centre cx, cy, radius r): every lock, spike and tail on the head is lit
    as part of one round volume. cuts = lower bounds of (2 light, 1 base, 0 dark); below -> 3 on the rim, else 0."""
    ed, out = edge(S), {}
    for (x, y) in S:
        nx, ny = (x + .5 - cx) / r, (y + .5 - cy) / r
        d = math.hypot(nx, ny)
        if d > 1:
            nx, ny, d = nx / d, ny / d, 1.0
        nz = math.sqrt(max(0.0, 1 - d * d))
        v = nx * L[0] + ny * L[1] + nz * L[2]
        out[(x, y)] = slot + ('2' if v >= cuts[0] else '1' if v >= cuts[1] else '0' if (v >= cuts[2] or (x, y) not in ed) else '3')
    return clean(out)


class Hair:
    """Collects shapes in draw order, then shades them as ONE mass (lambert, light upper left), so the hair reads as a
    volume; each later lock casts a thin dark contact line on the hair to its right / below (clumps). Balls (buns,
    curls) keep their own sphere shading. Ops queued before done(): strands, sheen, paint. After done() the front /
    back dicts may be edited directly."""

    def __init__(self):
        self.ents, self.ops, self.front, self.back, self._done = [], [], {}, {}, False
        self.light = (32, 15.0, 17.0)               # the sphere the front mass is lit by (beards use a lower one)

    def add(self, S, kind='cyl', back=False, bias=0.0, sheen=False, spine=None, tex=True, line='h0'):
        if S:
            self.ents.append((set(S), kind, back, bias, spine if tex else None))
        return self

    def strands(self, pts_list, tok='h0', back=False):
        self.ops.append(('strands', pts_list, tok, back))
        return self

    def sheen(self, y0=10, x0=23, x1=31, arc=0.18):
        self.ops.append(('sheen', y0, x0, x1, arc))
        return self

    def paint(self, px, back=False):
        self.ops.append(('paint', px, back))
        return self

    def done(self):
        if self._done:
            return self
        self._done = True
        for back in (False, True):
            ents = [e for e in self.ents if e[2] == back]
            if not ents:
                continue
            mass = set().union(*[e[0] for e in ents])
            if back:
                px = shade(mass, 'h', (0.04, 0.16, 0.58, 0.92), dirs=CYL, bias=0.12)
            else:
                px = ball_light(mass, 'h', *self.light)
            seen = set()
            for S, kind, _, bias, spine in ents:
                if kind == 'ball':
                    px.update(shade(S, 'h', (0.10, 0.32, 0.68, 0.9), bias=bias))
                elif bias:
                    for p in S:
                        if px[p][1] in '124':
                            px[p] = 'h0' if bias > 0.2 else 'h1'
                if seen:
                    tip = S
                    if spine:                        # only a lock's outer half casts the line: roots melt into the cap
                        (rx, ry), (ex, ey) = spine[0], spine[-1]
                        L2 = ((ex - rx) ** 2 + (ey - ry) ** 2) * 0.2
                        tip = {(x, y) for (x, y) in S if (x - rx) ** 2 + (y - ry) ** 2 > L2}
                    for (x, y) in tip:
                        for q in ((x + 1, y), (x, y + 1)):
                            if q in seen and q not in S and px[q][1] != '3':
                                px[q] = 'h3' if px[q][1] == '0' else 'h0'
                if spine:
                    pl = sorted(path(spine), key=lambda p: p[1])
                    for (x, y) in pl[len(pl) // 3:-2]:
                        if (x, y) in S and px[(x, y)][1] in '12':
                            px[(x, y)] = 'h1' if px[(x, y)][1] == '2' else 'h0'
                seen |= S
            (self.back if back else self.front).update(px)
        for op in self.ops:
            if op[0] == 'strands':
                _, pl, tok, back = op
                dst = self.back if back else self.front
                for pts in pl:
                    for p in path(pts):
                        if p in dst and dst[p][1] in '124':
                            dst[p] = tok
            elif op[0] == 'sheen':
                _, y0, x0, x1, arc = op
                for x in range(x0, x1 + 1):
                    y = int(round(y0 + arc * (x - (x0 + x1) / 2) ** 2 / 2))
                    for p, t in (((x, y), 'h4'), ((x, y + 1), 'h2')):
                        if p in self.front and self.front[p][1] in '1204':
                            self.front[p] = t
            elif op[0] == 'paint':
                (self.back if op[2] else self.front).update(op[1])
        return self

    def rec(self):
        self.done()
        front, locks = {}, {}
        for (x, y), t in self.front.items():
            if y >= 40 and not (24 <= x <= 39 and y <= 42):
                locks[(x, y)] = t
            else:
                front[(x, y)] = t
        r = {'rows': inside(front)}
        if self.back:
            r['rows_back'] = inside(self.back)
        if locks:
            r['rows_locks'] = inside(locks)
        return r


def fringe(h, ends, y0=7.0, r0=2.6, r1=0.7, spine=True):
    """Locks from the crown to their tips: ends = [(x_tip, y_tip, x_root_offset)]."""
    for xt, yt, dx in ends:
        xr = xt + dx
        pts = [(xr, y0), ((xr + xt) / 2 + (xt - xr) * 0.15, (y0 + yt) / 2), (xt, yt)]
        h.add(lock(pts, r0, r1), 'cyl', spine=pts if spine else None)
    return h


def blunt(h, y_end, x0=20.6, x1=43.4, jag=1, line=13):
    """Straight-cut bangs from the hairline to y_end with a softly jagged edge."""
    S = {(x, y) for x in range(int(x0), int(x1) + 1) for y in range(line, y_end + 1 + (jag if (x // 2) % 2 else 0))}
    h.add(S & grow(hcap(1.2, 30, 30, window=False), 2), 'cyl')
    for x in range(int(x0) + 2, int(x1), 3):
        h.strands([[(x, line + 1), (x, y_end - 1)]])
    return h


def side_curtain(h, y_end, x_out=18.0, w=3.2, back=False, wave=0.0, sides=(0, 1), y0=14.0):
    for sd in sides:
        f = (lambda x: x) if sd == 0 else (lambda x: 2 * MID - x)
        pts = [(f(x_out + 2.2), y0), (f(x_out + 0.6 + wave), (y0 + y_end) / 2 - 4), (f(x_out + 1.2 - wave), (y0 + y_end) / 2 + 4), (f(x_out + 1.6), y_end)]
        h.add(lock(pts, w, w * 0.45), 'cyl', back=back, spine=pts)
    return h


def mass_back(h, y_end, half=15.5, bot_half=None, wave=0.0, cy=21.0):
    """A hanging curtain of hair behind the head and body (rows_back)."""
    bot_half = half - 1.5 if bot_half is None else bot_half
    left = [(32, cy - 13), (32 - half + 2, cy - 9), (32 - half, cy), (32 - half - wave, (cy + y_end) / 2), (32 - bot_half, y_end - 2),
            (32 - bot_half + 3, y_end), (32, y_end + 0.5)]
    S = blob(_sym_poly(left), 5)
    h.add(S, 'cyl', back=True)
    h.strands([[(x, cy + 8), (x + (x - 32) / 8, y_end - 2)] for x in range(int(32 - bot_half) + 2, int(32 + bot_half) - 1, 3)],
              'h3', back=True)
    return h


def braid(h, x, y0, y1, w=2.2, back=False, tie=True):
    """A plaited rope: alternating lobes."""
    y = y0
    k = 0
    while y < y1:
        cx = x + (0.6 if k % 2 else -0.6)
        h.add(ell(cx, y + 1.6, w, 1.9), 'ball', back=back, tex=False)
        y += 2.6
        k += 1
    if tie:
        h.paint({**{(xx, int(y1) + 1): 'a1' for xx in range(int(x - 1), int(x + 2))},
                 **{(xx, int(y1) + 2): 'a0' for xx in range(int(x - 1), int(x + 2))}}, back)
    return h


def tie_band(h, cx, cy, w=2, back=False):
    px = {}
    for x in range(int(cx - w / 2), int(cx + w / 2) + 1):
        px[(x, int(cy))] = 'a2' if x == int(cx - w / 2) else 'a1'
        px[(x, int(cy) + 1)] = 'a0'
    return h.paint(px, back)


_UP = {'3': '0', '0': '1', '1': '2', '2': '4', '4': '4'}
_DN = {'4': '2', '2': '1', '1': '0', '0': '3', '3': '3'}


def curls(px, S, seed, sp=3.6, r=1.9, lo=-0.3, hi=0.3):
    """Clustered curl clumps over an already lit mass: S is cut into cells of ~sp px round jittered centres; in each
    cell the upper-left pixels step one tone up and the lower-right ones one tone down, so every 3-5 px curl has its
    own lit cap and shadow on top of the one-volume light (no single-pixel speckle)."""
    rg = rnd(seed)
    xs, ys = [x for x, _ in S], [y for _, y in S]
    C = []
    row = 0
    y = min(ys) + sp / 2
    while y < max(ys) + sp:
        x = min(xs) + (sp / 2 if row % 2 else 0)
        while x < max(xs) + sp:
            C.append((x + rg.uniform(-0.9, 0.9), y + rg.uniform(-0.9, 0.9)))
            x += sp
        y += sp * 0.86
        row += 1
    out = dict(px)
    for (x, y) in S:
        if (x, y) not in px or px[(x, y)][0] != 'h':
            continue
        cx, cy = min(C, key=lambda c: (c[0] - x - .5) ** 2 + (c[1] - y - .5) ** 2)
        vx, vy = (x + .5 - cx) / r, (y + .5 - cy) / r
        d = -0.6 * vx - 0.8 * vy
        q = math.hypot(vx, vy)
        t = px[(x, y)][1]
        if d > hi and q < 1.0:
            out[(x, y)] = 'h' + _UP[t]                       # the curl's lit cap
        elif d < lo and q > 0.75:
            out[(x, y)] = 'h' + _DN[t]                       # its thin shadow crescent
    return clean(out, 2)


HAIRS = {}


def hair(name, **meta):
    def deco(fn):
        HAIRS[name] = (fn, meta)
        return fn
    return deco


# ----------------------------------------------------------------------------------------------- short styles
@hair('short')
def _h_short():
    h = Hair().add(hcap(0.9, 14.5, 21.5), 'cap')
    fringe(h, [(22.5, 18.5, 3), (26, 17, 2), (30, 16.5, 1), (35, 17, 0), (39.5, 17.5, -2), (42, 19.5, -3)], y0=9, r0=2.4, r1=0.8)
    return h.sheen(10, 22, 31)


@hair('crop', g='m')
def _h_crop():
    h = Hair().add(hcap(0.3, 13.5, 21.0), 'cap')
    h.strands([[(x, 10), (x + 1, 14)] for x in range(22, 42, 3)], 'h0')
    return h.sheen(10, 23, 30)


@hair('buzz')
def _h_buzz():
    h = Hair().add(hcap(-0.1, 13.5, 20.5), 'cap').done()
    for (x, y), t in list(h.front.items()):          # stubble texture: a fine stipple of the scalp's own tones
        if (x * 3 + y * 5) % 4 == 0:
            h.front[(x, y)] = 's0'
    return h


@hair('spiky')
def _h_spiky():
    h = Hair().add(hcap(1.0, 15.5, 21.5), 'cap')
    for ang, ln, r in ((-150, 9, 2.6), (-125, 10, 2.8), (-100, 11, 2.8), (-75, 11, 2.8), (-52, 10, 2.6), (-30, 9, 2.4), (-170, 7, 2.2), (-8, 7, 2.2)):
        a = math.radians(ang)
        x0, y0 = 32 + 8 * math.cos(a), 16 + 8 * math.sin(a)
        pts = [(x0, y0), (x0 + ln * math.cos(a), y0 + ln * math.sin(a))]
        h.add(lock(pts, r, 0.4), 'cyl', spine=pts)
    fringe(h, [(23, 20, 3), (27, 19, 2), (31, 20, 0), (36, 19, -1), (41, 20, -3)], y0=10, r0=2.4, r1=0.5)
    return h.sheen(9, 22, 30)


@hair('messy')
def _h_messy():
    h = Hair().add(hcap(1.4, 15.5, 22.0), 'cap')
    for pts, r in (([(26, 8), (21, 4), (19, 6)], 2.2), ([(36, 8), (40, 3), (43, 5)], 2.2), ([(30, 7), (31, 2)], 2.0),
                   ([(20, 12), (15, 13), (14, 16)], 2.0), ([(44, 12), (49, 14), (49, 18)], 2.0)):
        h.add(lock(pts, r, 0.5), 'cyl', spine=pts)
    fringe(h, [(21.5, 20, 3), (25, 18.5, 4), (29, 20, 1), (33, 18, -1), (37.5, 20.5, -2), (42, 19.5, -4)], y0=9, r0=2.4, r1=0.6)
    return h.sheen(10, 22, 30)


@hair('parted')
def _h_parted():
    h = Hair().add(hcap(1.0, 14.5, 22.0), 'cap')
    fringe(h, [(21, 19, 9), (24, 17, 8), (28, 16, 7), (32, 15.5, 6)], y0=8, r0=2.6, r1=0.8)
    fringe(h, [(42.5, 19.5, -4), (39.5, 16.5, -3)], y0=8, r0=2.4, r1=0.8)
    h.strands([[(38, 7), (38, 14)]], 'h3')                 # the part line
    return h.sheen(10, 22, 30)


@hair('slick', g='m')
def _h_slick():
    h = Hair().add(hcap(0.6, 13.0, 21.0), 'cap')
    h.strands([[(x, 9), (x - 3, 19)] for x in range(25, 46, 3)], 'h0')
    return h.sheen(9, 22, 33, 0.12)


@hair('swept_back')
def _h_swept_back():
    h = Hair().add(hcap(1.0, 12.5, 21.5), 'cap')
    h.strands([[(x, 8), (x - 4, 21)] for x in range(25, 47, 3)], 'h0')
    side_curtain(h, 34, x_out=18.5, w=2.4, back=True)
    return h.sheen(9, 22, 33, 0.12)


@hair('undercut')
def _h_undercut():
    h = Hair().add({p for p in hcap(0.1, 14, 22) if p[1] >= 13}, 'cap', bias=0.3)
    top = {p for p in hcap(2.0, 15, 22) if p[1] <= 14}
    h.add(top, 'cap')
    fringe(h, [(24, 16, 7), (28, 15, 6), (33, 13, 4)], y0=6, r0=2.8, r1=1.0)
    return h.sheen(7, 21, 30)


@hair('side_shave')
def _h_side_shave():
    h = Hair().add({p for p in hcap(0.1, 14, 22) if p[0] > 34}, 'cap', bias=0.3)
    h.add({p for p in hcap(1.6, 14.5, 23) if p[0] <= 36}, 'cap')
    fringe(h, [(20, 23, 6), (23, 20, 7), (27, 17, 7), (31, 16, 6), (34, 14, 4)], y0=7, r0=2.6, r1=0.8)
    return h.sheen(9, 20, 29)


@hair('mohawk')
def _h_mohawk():
    h = Hair().add(hcap(-0.1, 13.5, 20.5), 'cap', bias=0.45)
    crest = blob([(28.5, 14), (27.5, 6), (29, 0.5), (32, -1), (35, 0.5), (36.5, 6), (35.5, 14)], 5)
    h.add({p for p in crest if p[1] >= 0}, 'cyl')
    h.strands([[(31, 1), (31, 12)], [(33, 1), (34, 12)]], 'h0').done()
    for (x, y), t in list(h.front.items()):
        if (x * 3 + y * 5) % 4 == 0 and not (28 <= x <= 36):
            h.front[(x, y)] = 's0'
    return h


@hair('bald', g='m')
def _h_bald():
    return Hair().paint({(26, 11): 's4', (27, 11): 's4', (25, 12): 's4', (28, 12): 's2'})   # the scalp's shine


@hair('balding', g='m', age='elder adult')
def _h_balding():
    h = Hair()
    ring = {p for p in hcap(0.8, 15, 23, window=False) if p[1] >= 16 and (p[0] <= 21 or p[0] >= 42)}
    h.add(ring, 'cyl')
    return h.paint({(26, 11): 's4', (27, 11): 's4'})


@hair('widow_peak', g='m')
def _h_widow_peak():
    h = Hair().add(hcap(0.7, 12.5, 21.5), 'cap')
    peak = poly([(29.5, 12), (34.5, 12), (32, 16.5)])
    h.add(peak, 'cyl')
    h.strands([[(x, 8), (x - 2, 14)] for x in range(25, 44, 3)])
    return h.sheen(9, 22, 31)


@hair('flat_top', g='m')
def _h_flat_top():
    S = {(x, y) for x in range(19, 45) for y in range(3, 13)} | hcap(0.5, 13.5, 21.5)
    S = {p for p in S if not (p[1] < 6 and (p[0] < 20 or p[0] > 43))}
    h = Hair().add(S - face_window(13.5, 21.5), 'cyl').done()
    for x in range(20, 44):
        h.front[(x, 3)] = 'h4' if x < 30 else 'h2'
    return h


@hair('pompadour', g='m')
def _h_pompadour():
    h = Hair().add(hcap(0.8, 13.5, 21.5), 'cap')
    roll = blob([(20.5, 12), (21.5, 5), (26, 1.5), (34, 1.5), (40, 3.5), (43, 8), (41, 12), (32, 9), (24, 12)], 5)
    h.add(roll, 'ball')
    h.strands([[(25, 4), (35, 3)], [(23, 8), (37, 6)]], 'h0')
    return h.sheen(3, 24, 33, 0.1)


@hair('curly')
def _h_curly():
    h = Hair().add(hcap(1.6, 15.5, 22), 'cap')
    r = rnd(11)
    for _ in range(26):
        a = r.uniform(math.pi * 0.95, math.pi * 2.05)
        d = r.uniform(11.0, 14.0)
        cx, cy = 32 + d * math.cos(a), 19 + d * 0.95 * math.sin(a)
        if cy > 21:
            continue
        h.add(ell(cx, cy, 2.4, 2.2), 'cyl', tex=False)
    for x0 in (22, 26, 30, 34, 38, 42):
        h.add(ell(x0, 16.5 + (x0 % 3) * 0.5, 2.3, 2.2), 'cyl', tex=False)
    h.done()
    h.front = curls(h.front, set(h.front), 11)
    return h


@hair('afro')
def _h_afro():
    S = blob([(32, 0.5), (22, 2), (14.5, 8), (12.5, 17), (14.5, 25), (19.5, 28), (21, 21), (26, 16), (32, 15.5),
              (38, 16), (43, 21), (44.5, 28), (49.5, 25), (51.5, 17), (49.5, 8), (42, 2)], 6)
    S -= face_window(16, 22)
    h = Hair()
    h.light = (32, 13.0, 19.0)
    h.add({p for p in S if p[1] >= 0}, 'cyl').done()
    h.front = curls(h.front, set(h.front), 5, sp=4.2, r=2.2)
    return h


@hair('afro_puffs', g='f')
def _h_afro_puffs():
    h = Hair().add(hcap(0.6, 14.5, 21.5), 'cap')
    h.strands([[(32, 8), (32, 14)]], 'h3')
    for cx in (17, 47):
        h.add(ell(cx, 8, 6.5, 6.0), 'ball', tex=False)
        tie_band(h, cx + (3 if cx < 32 else -4), 13)
    return h


@hair('cornrows')
def _h_cornrows():
    h = Hair().add(hcap(0.4, 13.5, 21.5), 'cap').done()
    for (x, y), t in list(h.front.items()):
        tt = max(0.0, (y - 9) / 11)
        x0 = (x + .5 + 32 * tt / 6) / (1 + tt / 6)            # the row's x at the crown (rows fan out to the nape)
        u = (x0 - 19.0) % 4.0
        if u < 1.0:
            h.front[(x, y)] = 'h3'                            # the parting between two rows
            continue
        k = (y + int((x0 - 19.0) // 4.0)) % 3                 # lobes (phase staggered row to row): a V of light, then the tuck under the next lobe
        c = int(u - 1.0)                                      # 0, 1, 2 across the row
        base = t[1]
        d = (_UP[base], _UP[base], base, _UP[base], base, _DN[base], _DN[base], _DN[base], _DN[base])[k * 3 + c]   # a lobe lit upper-left
        h.front[(x, y)] = 'h' + d
    return h


@hair('dreads')
def _h_dreads():
    h = Hair().add(hcap(1.2, 15, 22), 'cap')
    for x0, y1 in ((17, 40), (20, 44), (23, 30), (41, 30), (44, 44), (47, 40), (14.5, 34), (49.5, 34)):
        pts = [(x0 + (2 if x0 < 32 else -2), 14), (x0, (14 + y1) / 2), (x0 + (0.5 if x0 < 32 else -0.5), y1)]
        h.add(lock(pts, 1.6, 1.3), 'cyl', spine=pts)
    for x0 in (24, 28, 32, 36, 40):
        pts = [(x0, 9), (x0 + 0.5, 15), (x0, 19)]
        h.add(lock(pts, 1.6, 1.2), 'cyl', spine=pts)
    mass_back(h, 46, 16.5, 15.5)
    return h


@hair('bowl')
def _h_bowl():
    h = Hair().add(hcap(1.4, 18, 23), 'cap')
    blunt(h, 18, 19.0, 45.0, jag=0, line=12)
    return h.sheen(9, 22, 32)


@hair('bob', g='f')
def _h_bob():
    h = Hair().add(hcap(1.2, 14.5, 23), 'cap')
    side_curtain(h, 33, x_out=16.0, w=3.6, y0=12)
    fringe(h, [(21.5, 21, 5), (25, 18.5, 5), (29, 17, 4), (33.5, 16.5, 2), (38, 17.5, 0), (42.5, 21, -3)], y0=8, r0=2.6, r1=0.8)
    mass_back(h, 34, 15.5, 14.5)
    return h.sheen(10, 22, 31)


@hair('pixie')
def _h_pixie():
    h = Hair().add(hcap(0.8, 14.5, 22), 'cap')
    fringe(h, [(21, 21, 8), (24, 19, 8), (27.5, 18, 7), (31, 17, 6)], y0=8, r0=2.4, r1=0.6)
    h.add(lock([(44, 15), (45, 21), (44.5, 24)], 1.6, 0.6), 'cyl')
    return h.sheen(10, 22, 30)


@hair('tuft')
def _h_tuft():
    h = _h_short()
    for pts in ([(31, 8), (29, 2), (25, 1)], [(34, 8), (36, 3), (39, 2)]):
        h.add(lock(pts, 2.2, 0.5), 'cyl', spine=pts)
    return h


@hair('windswept')
def _h_windswept():
    h = Hair().add(hcap(1.0, 15, 22), 'cap')
    for y, ln in ((7, 12), (10, 13), (13, 11), (16, 9)):
        pts = [(28, y + 1), (40, y - 1), (44 + ln / 2, y - 2)]
        h.add(lock(pts, 2.4, 0.5), 'cyl', spine=pts)
    fringe(h, [(22, 20, 5), (26, 18, 6), (30, 17, 6)], y0=9, r0=2.4, r1=0.6)
    return h.sheen(9, 21, 29)


@hair('fringe_eye')
def _h_fringe_eye():
    h = Hair().add(hcap(1.0, 14.5, 22), 'cap')
    fringe(h, [(21, 24, 10), (24, 25, 9), (27.5, 25.5, 8), (30.5, 23, 6), (33, 19, 5)], y0=8, r0=3.0, r1=1.0)
    fringe(h, [(42, 20, -3)], y0=9, r0=2.4, r1=0.8)
    return h.sheen(10, 22, 30)


@hair('curtains')
def _h_curtains():
    h = Hair().add(hcap(1.0, 14.5, 22.5), 'cap')
    fringe(h, [(21, 22, 9), (24.5, 19, 8), (28.5, 17, 4)], y0=8, r0=2.6, r1=0.8)
    fringe(h, [(43, 22, -9), (39.5, 19, -8), (35.5, 17, -4)], y0=8, r0=2.6, r1=0.8)
    h.strands([[(32, 7), (32, 14)]], 'h3')
    return h.sheen(10, 22, 30)


@hair('shaggy')
def _h_shaggy():
    h = Hair().add(hcap(1.4, 15.5, 24), 'cap')
    for x0, y1 in ((18, 30), (21, 27), (43, 27), (46, 30)):
        pts = [(x0 + (2 if x0 < 32 else -2), 14), (x0, y1)]
        h.add(lock(pts, 2.2, 0.6), 'cyl', spine=pts)
    fringe(h, [(21.5, 21, 3), (25, 19.5, 2), (28.5, 21, 1), (32, 19, 0), (35.5, 21, -1), (39, 19.5, -2), (42.5, 21.5, -3)], y0=9, r0=2.4, r1=0.6)
    return h.sheen(10, 22, 30)


@hair('mullet')
def _h_mullet():
    h = _h_short()
    mass_back(h, 40, 14.5, 13.5)
    for x0 in (18.5, 45.5):
        pts = [(x0, 20), (x0 + (-0.5 if x0 < 32 else 0.5), 30), (x0, 37)]
        h.add(lock(pts, 2.0, 1.0), 'cyl', back=True)
    return h


# ----------------------------------------------------------------------------------------------- long styles
def _long(h, y_end, half=16.0, wave=0.0, front=True, f_out=16.6, f_w=3.4, y0=13):
    mass_back(h, y_end, half, half - 1.5, wave)
    if front:
        side_curtain(h, min(y_end - 4, 52), x_out=f_out, w=f_w, wave=wave, y0=y0)
    return h


@hair('long_straight')
def _h_long_straight():
    h = Hair().add(hcap(1.2, 14.5, 23), 'cap')
    _long(h, 60)
    fringe(h, [(21.5, 20, 6), (25, 18, 6), (29, 16.5, 5), (34, 16.5, 2), (38.5, 17.5, 0), (42.5, 20, -3)], y0=8, r0=2.6, r1=0.8)
    return h.sheen(10, 22, 31)


@hair('long_wavy', g='f')
def _h_long_wavy():
    h = Hair().add(hcap(1.4, 14.5, 23), 'cap')
    _long(h, 56, 17, wave=1.6)
    fringe(h, [(21, 21, 9), (24.5, 18.5, 8), (28.5, 17, 6)], y0=8, r0=2.8, r1=0.8)
    fringe(h, [(42.5, 21, -6), (38.5, 18, -4)], y0=8, r0=2.6, r1=0.8)
    return h.sheen(10, 22, 31)


@hair('long_curly')
def _h_long_curly():
    h = Hair().add(hcap(1.8, 15, 23), 'cap')
    mass_back(h, 54, 18.5, 17, wave=1.0)
    r = rnd(7)
    for sd in (0, 1):
        for k in range(8):
            y = 18 + k * 4
            x = (16.0 - (k % 2) * 1.2) if sd == 0 else (48.0 + (k % 2) * 1.2)
            h.add(ell(x, y, 2.6, 2.3), 'cyl', tex=False)
    for x0 in (22, 26, 30, 34, 38, 42):
        h.add(ell(x0, 15.5 + r.random(), 2.4, 2.3), 'cyl', tex=False)
    h.done()
    h.front = curls(h.front, set(h.front), 7)
    return h


@hair('long_parted')
def _h_long_parted():
    h = Hair().add(hcap(1.2, 14, 23), 'cap')
    _long(h, 60, 16)
    fringe(h, [(21, 22, 11), (24, 19, 10), (28, 17, 9)], y0=8, r0=2.8, r1=0.8)
    h.strands([[(37, 7), (37, 13)]], 'h3')
    return h.sheen(10, 22, 31)


@hair('hime', g='f', at=['silk', 'manor', 'school'])
def _h_hime():
    h = Hair().add(hcap(1.4, 14.5, 23), 'cap')
    blunt(h, 18, 20.0, 44.0, line=12)
    for sd in (0, 1):                                   # the cheek-length side locks, cut straight
        x0 = 17.0 if sd == 0 else 43.0
        S = {(x, y) for x in range(int(x0), int(x0) + 4) for y in range(15, 32)}
        h.add(S, 'cyl')
    mass_back(h, 62, 16)
    return h.sheen(9, 22, 31)


@hair('horror_long', at=['occult'])
def _h_horror_long():
    h = Hair().add(hcap(1.2, 10, 22), 'cap')
    curtain = {(x, y) for x in range(19, 46) for y in range(12, 46)} & blob([(19, 12), (45, 12), (46, 44), (18, 44)], 2)
    gap = blob([(27.5, 16), (32, 14.5), (36.5, 16), (37.5, 30), (36, 40), (28, 40), (26.5, 30)], 4)
    h.add(curtain - gap, 'cyl', bias=0.15)
    for x in range(20, 46, 3):
        h.strands([[(x, 14), (x + (1 if x % 2 else -1), 44)]], 'h3')
    mass_back(h, 66, 16)
    h.done()
    for x in range(19, 46):                              # ragged ends
        if x % 3 == 0:
            for y in (44, 45):
                h.front.pop((x, y), None)
    return h


@hair('wild_mane')
def _h_wild_mane():
    h = Hair().add(hcap(2.2, 15.5, 23), 'cap')
    for ang, ln in ((-160, 8), (-135, 9), (-110, 8), (-80, 9), (-55, 9), (-30, 8), (-12, 8), (-178, 7), (175, 8), (5, 8)):
        a = math.radians(ang)
        x0, y0 = 32 + 11 * math.cos(a), 18 + 11 * math.sin(a)
        pts = [(x0, y0), (x0 + ln * math.cos(a), y0 + ln * math.sin(a) + 2)]
        h.add(lock(pts, 3.0, 0.6), 'cyl', spine=pts)
    mass_back(h, 50, 19, 17, wave=1.5)
    fringe(h, [(22, 20, 3), (26.5, 19, 2), (31, 19.5, 0), (36, 19, -2), (41.5, 20, -3)], y0=9, r0=2.6, r1=0.6)
    h.done()
    h.front = curls(h.front, {p for p in h.front if p[1] < 16 or abs(p[0] + .5 - 32) > 11}, 9, sp=4.4, r=2.3)
    return h


@hair('lob')
def _h_lob():
    h = Hair().add(hcap(1.2, 14.5, 23), 'cap')
    side_curtain(h, 40, x_out=16.2, w=3.6, y0=12)
    mass_back(h, 42, 15.5, 15)
    fringe(h, [(21, 21, 8), (25, 18.5, 7), (29, 17, 5)], y0=8, r0=2.6, r1=0.8)
    fringe(h, [(42.5, 21, -5)], y0=8, r0=2.4, r1=0.8)
    return h.sheen(10, 22, 31)


@hair('half_up')
def _h_half_up():
    h = Hair().add(hcap(1.2, 14.5, 23), 'cap')
    _long(h, 56, 16)
    h.add(ell(32, 6, 4.2, 3.2), 'ball', tex=False)
    tie_band(h, 32, 8.6, 4)
    fringe(h, [(22, 20, 5), (26, 18, 5)], y0=9, r0=2.4, r1=0.8)
    return h.sheen(11, 22, 30)


@hair('bangs')
def _h_bangs():
    h = Hair().add(hcap(1.2, 14.5, 23), 'cap')
    blunt(h, 19, 20.0, 44.0, line=12)
    side_curtain(h, 30, x_out=16.6, w=3.0, y0=14)
    mass_back(h, 34, 15.5)
    return h.sheen(9, 22, 31)


# ----------------------------------------------------------------------------------------------- tied styles
@hair('ponytail')
def _h_ponytail():
    h = Hair().add(hcap(0.9, 14, 22), 'cap')
    fringe(h, [(22, 19, 6), (26, 17, 6), (30, 16, 5)], y0=8, r0=2.4, r1=0.7)
    h.strands([[(x, 8), (x + 3, 18)] for x in range(33, 44, 3)])
    tail = [(42, 12), (47, 17), (48, 28), (46, 38)]
    h.add(lock(tail, 3.4, 1.2), 'cyl', back=True)
    tie_band(h, 44, 13, 3, back=True)
    return h.sheen(10, 22, 30)


@hair('high_ponytail')
def _h_high_ponytail():
    h = Hair().add(hcap(0.9, 14, 22), 'cap')
    fringe(h, [(22, 20, 4), (26, 18, 4), (30, 16.5, 3), (35, 17, 0), (40, 18, -2)], y0=9, r0=2.4, r1=0.7)
    tail = [(38, 4), (45, 3), (49, 10), (50, 22), (48, 34)]
    h.add(lock(tail, 3.6, 1.2), 'cyl', back=True)
    tie_band(h, 38, 4, 3)
    return h.sheen(10, 22, 30)


@hair('low_ponytail')
def _h_low_ponytail():
    h = Hair().add(hcap(0.8, 13.5, 22), 'cap')
    h.strands([[(x, 8), (x - 1, 19)] for x in range(24, 42, 3)])
    tail = [(32, 30), (32.5, 42), (32, 54)]
    h.add(lock(tail, 3.4, 1.4), 'cyl', back=True)
    return h.sheen(10, 22, 30)


@hair('side_tail', g='f')
def _h_side_tail():
    h = Hair().add(hcap(1.0, 14.5, 22), 'cap')
    fringe(h, [(21.5, 20, 4), (25.5, 18, 4), (29.5, 17, 3), (34, 17, 1), (38.5, 18, -1), (42.5, 20, -3)], y0=9, r0=2.4, r1=0.7)
    tail = [(20, 14), (15, 18), (13.5, 28), (15, 40)]
    h.add(lock(tail, 3.6, 1.2), 'cyl', spine=tail)
    tie_band(h, 18, 15, 3)
    return h.sheen(10, 22, 30)


@hair('twin_tails', g='f')
def _h_twin_tails():
    h = Hair().add(hcap(1.0, 14.5, 22), 'cap')
    fringe(h, [(21.5, 20, 4), (25.5, 18, 4), (29.5, 17, 3), (34, 17, 1), (38.5, 18, -1), (42.5, 20, -3)], y0=9, r0=2.4, r1=0.7)
    for sd in (0, 1):
        f = (lambda x: x) if sd == 0 else (lambda x: 2 * MID - x)
        tail = [(f(21), 10), (f(15), 13), (f(12.5), 26), (f(14), 44)]
        h.add(lock(tail, 3.6, 1.0), 'cyl', back=True)
        tie_band(h, f(19.5) - (1 if sd else 0), 11, 2)
    return h.sheen(10, 22, 30)


@hair('pigtails', g='f')
def _h_pigtails():
    h = Hair().add(hcap(0.9, 14.5, 22), 'cap')
    fringe(h, [(22, 20, 4), (26, 18, 3), (30.5, 17, 2), (35, 17.5, 0), (40, 19, -2)], y0=9, r0=2.4, r1=0.7)
    h.strands([[(32, 7), (32, 14)]], 'h3')
    braid(h, 17.5, 22, 38)
    braid(h, 46.5, 22, 38)
    return h.sheen(10, 22, 30)


@hair('braids', g='f')
def _h_braids():
    h = Hair().add(hcap(0.9, 14.5, 22), 'cap')
    fringe(h, [(22, 20, 4), (26, 18, 3), (30.5, 17, 2), (35, 17.5, 0), (40, 19, -2)], y0=9, r0=2.4, r1=0.7)
    braid(h, 18.0, 20, 50)
    braid(h, 46.0, 20, 50)
    return h.sheen(10, 22, 30)


@hair('single_braid')
def _h_single_braid():
    h = Hair().add(hcap(0.9, 14, 22), 'cap')
    fringe(h, [(22, 19, 5), (26, 17, 5), (30, 16, 4)], y0=8, r0=2.4, r1=0.7)
    braid(h, 32, 30, 58, back=True)
    return h.sheen(10, 22, 30)


@hair('side_braid')
def _h_side_braid():
    h = Hair().add(hcap(1.0, 14.5, 22), 'cap')
    fringe(h, [(22, 20, 6), (26, 18, 6), (30, 17, 5), (36, 17, 0), (41, 19, -3)], y0=8, r0=2.4, r1=0.7)
    braid(h, 18.5, 18, 48)
    return h.sheen(10, 22, 30)


@hair('bun')
def _h_bun():
    h = Hair().add(hcap(0.8, 13.5, 22), 'cap')
    h.strands([[(x, 9), (32 + (x - 32) // 3, 4)] for x in range(22, 43, 3)])
    h.add(ell(32, 3.5, 5.2, 4.0), 'ball', tex=False)
    h.strands([[(29, 2), (35, 5)]], 'h0')
    return h.sheen(9, 22, 30)


@hair('low_bun')
def _h_low_bun():
    h = Hair().add(hcap(0.8, 13.5, 22), 'cap')
    h.strands([[(x, 9), (x, 19)] for x in range(24, 41, 3)])
    h.add(ell(32, 29, 6.0, 4.2), 'ball', back=True, tex=False)
    side_curtain(h, 27, x_out=18.6, w=1.4, y0=17)
    return h.sheen(9, 22, 30)


@hair('twin_buns', g='f')
def _h_twin_buns():
    h = Hair().add(hcap(0.9, 14.5, 22), 'cap')
    fringe(h, [(22, 20, 4), (26, 18, 3), (30.5, 17, 2), (35, 17.5, 0), (40, 19, -2)], y0=9, r0=2.4, r1=0.7)
    for cx in (21, 43):
        h.add(ell(cx, 5, 4.6, 4.2), 'ball', tex=False)
        h.strands([[(cx - 2, 3), (cx + 2, 6)]], 'h0')
    return h.sheen(11, 24, 30)


@hair('topknot')
def _h_topknot():
    h = Hair().add(hcap(0.6, 13, 21.5), 'cap')
    h.strands([[(x, 9), (32 + (x - 32) // 3, 4)] for x in range(22, 43, 3)])
    h.add(ell(32, 3.6, 3.2, 3.0), 'ball', tex=False)
    tie_band(h, 32, 6, 4)
    return h.sheen(9, 22, 29)


@hair('queue', g='m', at=['silk'])
def _h_queue():
    h = Hair().add({p for p in hcap(0.3, 12, 21.5) if p[1] >= 10}, 'cap', bias=0.3)
    h.add({p for p in hcap(0.7, 12, 21.5) if p[1] < 10}, 'cap')
    braid(h, 32, 30, 62, back=True, w=1.8)
    return h


@hair('half_shaved_long')
def _h_half_shaved_long():
    h = Hair().add({p for p in hcap(0.1, 14, 22) if p[0] < 26}, 'cap', bias=0.35)
    h.add({p for p in hcap(1.4, 14.5, 23) if p[0] >= 24}, 'cap')
    fringe(h, [(30, 19, -6), (35, 21, -7), (40, 24, -8), (44, 30, -9)], y0=7, r0=2.8, r1=0.9)
    side_curtain(h, 44, x_out=16.4, w=3.0, sides=(1,), y0=16)
    return h.sheen(9, 26, 34)


# ----------------------------------------------------------------------------------------------- new in kit64
# her own (11), his own (10), anyone's (7) -- on top of the 55 above (which are mostly anyone's)
@hair('drill_curls', g='f', at=['manor', 'school'], tags=['ringlets', 'drills', 'curls', 'ojou'])
def _h_drill_curls():
    h = Hair().add(hcap(1.2, 14.5, 22.5), 'cap')
    fringe(h, [(22, 20, 4), (26, 18, 3), (30.5, 17, 2), (35, 17.5, 0), (40, 19, -2)], y0=9, r0=2.4, r1=0.7)
    for cx in (15.5, 48.5):
        for k in range(6):                                 # a spiral drill: stacked, shrinking coils
            r = 3.6 - k * 0.35
            h.add(ell(cx + (0.6 if k % 2 else -0.6), 18 + k * 4.2, r, 2.4), 'ball', tex=False)
    return h.sheen(10, 22, 30)


@hair('french_braid', g='f', tags=['braid', 'french'])
def _h_french_braid():
    h = Hair().add(hcap(0.8, 13.5, 22), 'cap')
    braid(h, 32, 3, 12, w=2.0, tie=False)
    braid(h, 32, 24, 50, back=True)
    return h.sheen(10, 22, 29)


@hair('crown_braid', g='f', at=['north', 'castle', 'manor'], tags=['braid', 'crown', 'coronet'])
def _h_crown_braid():
    h = Hair().add(hcap(0.8, 14.5, 22), 'cap')
    for k in range(11):                                    # a plait laid over the crown, ear to ear
        a = math.radians(200 + k * 14)
        h.add(ell(32 + 13.2 * math.cos(a), 17 + 10.5 * math.sin(a), 2.3, 2.0), 'ball', tex=False)
    return h


@hair('beehive', g='f', at=['noir', 'modern', 'manor'], tags=['beehive', 'updo', 'retro'])
def _h_beehive():
    h = Hair().add(hcap(1.0, 14, 22), 'cap')
    h.add(blob([(21, 12), (21.5, 3), (26, -2), (38, -2), (42.5, 3), (43, 12), (32, 9)], 5), 'ball')
    h.strands([[(24, 8), (30, 0)], [(33, 0), (40, 7)]], 'h0')
    fringe(h, [(22, 19, 7), (26, 17, 6)], y0=10, r0=2.6, r1=0.8)
    return h


@hair('finger_waves', g='f', at=['noir', 'manor'], tags=['waves', 'finger', 'bob', 'flapper'])
def _h_finger_waves():
    h = Hair().add(hcap(0.6, 13, 24), 'cap')
    for sd in (0, 1):
        f = (lambda x: x) if sd == 0 else (lambda x: 2 * MID - x)
        h.add(lock([(f(20), 14), (f(18), 20), (f(19.5), 27)], 2.4, 1.6), 'cyl')
    for y in (10, 14, 18):                                 # the S-waves pressed into the cap
        h.strands([[(21, y + 2), (26, y - 1), (31, y + 1), (36, y - 1), (42, y + 2)]], 'h0')
        h.strands([[(21, y + 1), (26, y - 2), (31, y)]], 'h2')
    return h


@hair('victory_rolls', g='f', at=['noir', 'modern'], tags=['rolls', 'victory', 'pinup', 'retro'])
def _h_victory_rolls():
    h = Hair().add(hcap(0.8, 13.5, 22), 'cap')
    for cx in (25, 39):
        h.add(ell(cx, 8, 5.0, 4.4), 'ball', tex=False)
        h.strands([[(cx - 2, 7), (cx + 2, 9)]], 'h0')
    mass_back(h, 36, 15, 15, wave=1.0)
    return h


@hair('long_layered', g='f', tags=['long', 'layered', 'layers'])
def _h_long_layered():
    h = Hair().add(hcap(1.4, 14.5, 23), 'cap')
    mass_back(h, 58, 17, 15)
    for sd in (0, 1):
        f = (lambda x: x) if sd == 0 else (lambda x: 2 * MID - x)
        for x0, y1, r in ((17.5, 30, 3.0), (16.5, 42, 2.8), (17.2, 52, 2.4)):
            pts = [(f(x0 + 2.5), 15), (f(x0), (15 + y1) / 2), (f(x0 + 1.0), y1)]
            h.add(lock(pts, r, 0.6), 'cyl', spine=pts)
    fringe(h, [(21.5, 21, 8), (25, 19, 7), (28.5, 17.5, 6), (37, 17.5, -2), (42, 21, -5)], y0=8, r0=2.6, r1=0.7)
    return h.sheen(10, 22, 31)


@hair('chignon', g='f', at=['manor', 'castle', 'noir', 'modern'], tags=['chignon', 'bun', 'updo', 'elegant'])
def _h_chignon():
    h = Hair().add(hcap(0.9, 13.5, 22), 'cap')
    h.strands([[(x, 9), (x + (x - 32) // 5, 19)] for x in range(23, 42, 3)])
    h.add(ell(32, 31, 7.0, 4.8), 'ball', back=True, tex=False)
    h.add(lock([(20.5, 16), (19.5, 23), (20.5, 28)], 1.2, 0.5), 'cyl')
    return h.sheen(10, 22, 30)


@hair('bantu_knots', g='f', tags=['knots', 'bantu'])
def _h_bantu_knots():
    h = Hair().add(hcap(0.3, 13.5, 21.5), 'cap', bias=0.15)
    for cx, cy in ((24, 9), (32, 6), (40, 9), (20, 15), (44, 15), (28, 12), (36, 12)):
        h.add(ell(cx, cy, 2.6, 2.4), 'ball', tex=False)
    return h


@hair('ringlets', g='f', at=['manor', 'castle'], tags=['ringlets', 'curls', 'long'])
def _h_ringlets():
    h = Hair().add(hcap(1.4, 14.5, 23), 'cap')
    mass_back(h, 50, 16, 15)
    for x0 in (14.5, 17.5, 46.5, 49.5):
        for k in range(5 if x0 in (17.5, 46.5) else 6):
            h.add(ell(x0 + (0.5 if k % 2 else -0.5), 20 + k * 4.4, 1.9, 2.3), 'ball', tex=False)
    fringe(h, [(22, 20, 6), (26, 18, 5), (30, 17, 3)], y0=8, r0=2.4, r1=0.7)
    return h.sheen(10, 22, 30)


@hair('side_swept_long', g='f', tags=['long', 'swept', 'side'])
def _h_side_swept_long():
    h = Hair().add(hcap(1.4, 14.5, 23), 'cap')
    mass_back(h, 56, 16.5, 15)
    fringe(h, [(20, 25, 12), (23, 22, 12), (26.5, 19, 11), (30, 17, 9)], y0=7, r0=3.0, r1=0.8)
    side_curtain(h, 58, x_out=15.6, w=3.8, sides=(0,), y0=16, wave=1.2)
    side_curtain(h, 34, x_out=16.6, w=2.4, sides=(1,), y0=15)
    return h.sheen(9, 24, 33)


@hair('quiff', g='m', at=['modern', 'noir', 'school'], tags=['quiff', 'short'])
def _h_quiff():
    h = Hair().add(hcap(0.3, 13.5, 21.0), 'cap', bias=0.25)
    h.add(blob([(23, 13), (22, 7), (26, 2.5), (33, 1.5), (39, 4), (41, 9), (37, 11), (29, 11)], 5), 'cyl')
    h.strands([[(27, 4), (37, 6)], [(25, 8), (36, 9)]], 'h0')
    return h.sheen(3, 26, 34, 0.1)


@hair('man_bun', g='m', tags=['bun', 'manbun', 'tied'])
def _h_man_bun():
    h = Hair().add(hcap(0.9, 13.5, 22), 'cap')
    h.strands([[(x, 10), (32 + (x - 32) // 2, 5)] for x in range(23, 42, 3)])
    h.add(ell(32, 4.2, 4.4, 3.4), 'ball', tex=False)
    tie_band(h, 32, 7, 3)
    h.add(lock([(20.5, 15), (19.5, 22), (20.5, 26)], 1.3, 0.5), 'cyl')
    return h.sheen(10, 22, 30)


@hair('chonmage', g='m', at=['silk'], tags=['chonmage', 'samurai', 'topknot'])
def _h_chonmage():
    h = Hair().add({p for p in hcap(0.6, 13.5, 22) if p[0] < 24 or p[0] > 39 or p[1] > 14}, 'cap')
    h.paint({(x, y): 's2' for x in range(26, 38) for y in (10, 11) if (x + y) % 3 == 0})
    h.add(lock([(32, 11), (32.5, 5), (30.5, 1.5)], 2.2, 1.6), 'cyl')       # the folded queue on the crown
    tie_band(h, 32, 8, 3)
    return h


@hair('crew_cut', g='m', at=['modern', 'scifi', 'frontier'], tags=['crew', 'military', 'short'])
def _h_crew_cut():
    h = Hair().add(hcap(0.4, 13.5, 20.5), 'cap')
    h.add({(x, y) for x in range(23, 41) for y in range(6, 9)} & grow(hcap(0.8, 13, 20.5, window=False)), 'cyl')
    h.strands([[(x, 8), (x, 12)] for x in range(22, 43, 2)], 'h0')
    return h


@hair('side_part', g='m', at=['modern', 'noir', 'manor'], tags=['parted', 'side', 'neat', 'short'])
def _h_side_part():
    h = Hair().add(hcap(0.8, 13.5, 21.5), 'cap')
    h.strands([[(26, 7), (26, 13)]], 'h3')
    h.strands([[(x, 8), (x + 4, 15)] for x in range(28, 44, 3)], 'h0')
    return h.sheen(9, 27, 36, 0.12)


@hair('spiky_anime', g='m', at=['school', 'scifi', 'silk'], tags=['spiky', 'anime', 'shonen'])
def _h_spiky_anime():
    h = Hair().add(hcap(1.2, 15.5, 22), 'cap')
    for ang, ln, r in ((-165, 10, 3.0), (-140, 12, 3.2), (-115, 13, 3.4), (-90, 12, 3.2), (-62, 13, 3.4), (-38, 12, 3.2),
                       (-14, 10, 3.0), (175, 8, 2.6), (5, 8, 2.6)):
        a = math.radians(ang)
        x0, y0 = 32 + 9 * math.cos(a), 17 + 9 * math.sin(a)
        pts = [(x0, y0), (x0 + ln * math.cos(a), y0 + ln * math.sin(a) - 1)]
        h.add(lock(pts, r, 0.3), 'cyl', spine=pts)
    fringe(h, [(22, 22, 4), (26.5, 21, 2), (31, 23, 0), (35.5, 20, -2), (41, 22, -4)], y0=10, r0=2.8, r1=0.3)
    return h.sheen(9, 22, 30)


@hair('slick_long', g='m', at=['noir', 'manor', 'occult', 'castle'], tags=['slick', 'long', 'swept'])
def _h_slick_long():
    h = Hair().add(hcap(0.8, 12.5, 21.5), 'cap')
    h.strands([[(x, 8), (x - 3, 21)] for x in range(25, 47, 3)], 'h0')
    mass_back(h, 46, 15, 13)
    return h.sheen(9, 22, 33, 0.12)


@hair('comb_over', g='m', age='adult elder', at=['modern', 'noir'], tags=['combover', 'thinning', 'balding'])
def _h_comb_over():
    h = Hair().add({p for p in hcap(0.5, 15, 23, window=False) if p[1] >= 16 and (p[0] <= 21 or p[0] >= 42)}, 'cyl')
    for y in (11, 13, 15):
        h.add(lock([(22, y + 1), (32, y - 1), (43, y + 1)], 0.7, 0.6, ), 'cyl', tex=False)
    return h


@hair('receding', g='m', age='adult elder', tags=['receding', 'thinning', 'short'])
def _h_receding():
    h = Hair().add(hcap(0.6, 10.5, 22), 'cap')
    h.strands([[(x, 7), (x, 11)] for x in range(25, 40, 3)], 'h0')
    return h.paint({(22, 14): 's2', (23, 13): 's2', (41, 13): 's1', (42, 14): 's1'})


@hair('viking_braids', g='m', at=['north', 'castle', 'frontier'], tags=['braid', 'viking', 'shaved', 'warrior'])
def _h_viking_braids():
    h = Hair().add({p for p in hcap(0.1, 14, 22) if p[0] < 25 or p[0] > 38}, 'cap', bias=0.35)
    h.add({p for p in hcap(1.4, 14, 22) if 25 <= p[0] <= 38}, 'cap')
    braid(h, 32, 26, 52, back=True)
    braid(h, 21.5, 16, 34, w=1.6)
    return h


@hair('pageboy', tags=['pageboy', 'bob', 'bowl'])
def _h_pageboy():
    h = Hair().add(hcap(1.4, 17, 25), 'cap')
    blunt(h, 17, 20.0, 44.0, jag=0, line=12)
    for sd in (0, 1):
        x0 = 16.5 if sd == 0 else 43.5
        h.add({(x, y) for x in range(int(x0), int(x0) + 4) for y in range(14, 30)} | ell(x0 + 2, 29.5, 2.4, 1.6), 'cyl')
    return h.sheen(9, 22, 31)


@hair('wolf_cut', tags=['wolf', 'shag', 'layered', 'messy'])
def _h_wolf_cut():
    h = Hair().add(hcap(1.8, 15.5, 24), 'cap')
    for x0, y1 in ((16, 34), (18.5, 30), (45.5, 30), (48, 34)):
        pts = [(x0 + (2 if x0 < 32 else -2), 14), (x0 + (-1 if x0 < 32 else 1), y1)]
        h.add(lock(pts, 2.6, 0.4), 'cyl', spine=pts)
    mass_back(h, 40, 16, 15, wave=1.5)
    fringe(h, [(21.5, 22, 3), (25, 20, 2), (28.5, 22, 1), (32, 20, 0), (35.5, 22, -1), (39, 20, -2), (42.5, 22.5, -3)], y0=9, r0=2.6, r1=0.4)
    return h.sheen(9, 22, 30)


@hair('asym_bob', at=['neon', 'modern', 'scifi'], tags=['asymmetric', 'bob', 'undercut'])
def _h_asym_bob():
    h = Hair().add({p for p in hcap(0.1, 14, 22) if p[0] > 36}, 'cap', bias=0.35)
    h.add({p for p in hcap(1.4, 14.5, 23) if p[0] <= 38}, 'cap')
    fringe(h, [(20, 32, 6), (23, 28, 7), (27, 24, 8), (31, 20, 7), (35, 17, 4)], y0=7, r0=3.0, r1=1.0)
    side_curtain(h, 36, x_out=16.0, w=3.6, sides=(0,), y0=14)
    return h.sheen(9, 20, 30)


@hair('ahoge', tags=['ahoge', 'cowlick', 'short', 'anime'])
def _h_ahoge():
    h = _h_short()
    pts = [(31, 8), (30, 2), (33, -0.5), (36, 1)]
    h.add(lock(pts, 1.5, 0.4), 'cyl')
    return h


@hair('liberty_spikes', at=['neon', 'modern', 'noir'], tags=['spikes', 'punk', 'liberty'])
def _h_liberty_spikes():
    h = Hair().add(hcap(0.2, 13.5, 21.0), 'cap', bias=0.3)
    for ang in (-160, -140, -120, -100, -80, -60, -40, -20):
        a = math.radians(ang)
        x0, y0 = 32 + 10 * math.cos(a), 18 + 10 * math.sin(a)
        pts = [(x0, y0), (x0 + 11 * math.cos(a), y0 + 11 * math.sin(a))]
        h.add(lock(pts, 2.2, 0.2), 'cyl', spine=pts)
    return h


@hair('locs_long', tags=['locs', 'dreadlocks', 'long'])
def _h_locs_long():
    h = Hair().add(hcap(1.4, 15, 22), 'cap')
    mass_back(h, 58, 17, 15)
    for x0, y1 in ((15, 54), (17.5, 58), (20.5, 46), (43.5, 46), (46.5, 58), (49, 54)):
        pts = [(x0 + (2 if x0 < 32 else -2), 14), (x0, (14 + y1) / 2), (x0 + (0.8 if x0 < 32 else -0.8), y1)]
        h.add(lock(pts, 1.5, 1.3), 'cyl', spine=pts)
    for x0 in (23, 27, 31, 35, 39):
        pts = [(x0, 9), (x0 + 0.5, 15), (x0 - 0.5, 20)]
        h.add(lock(pts, 1.5, 1.1), 'cyl', spine=pts)
    return h


@hair('twists', tags=['twists', 'coils', 'short'])
def _h_twists():
    h = Hair().add(hcap(1.6, 15.5, 22), 'cap')
    for k in range(13):
        a = math.radians(190 + k * 13)
        x0, y0 = 32 + 12 * math.cos(a), 17 + 11 * math.sin(a)
        pts = [(x0, y0), (x0 + 4 * math.cos(a), y0 + 4 * math.sin(a) + 2.5)]
        h.add(lock(pts, 1.6, 1.0), 'cyl', spine=pts)
    return h



def _reg_hair():
    for n, (fn, meta) in HAIRS.items():
        rec = fn().rec()
        tg = meta.pop('tags', None)
        d = dict(meta)
        if tg:
            d['tags'] = tg
        LP('hair', n, **rec, **d)


_reg_hair()


# ================================================================================================ ART: head shapes
# The head layer is the skull + ears + jaw in skin tones. Hair, faces and features lie on it. Every shape has a male
# jaw (wider, squarer chin, a jaw-corner shadow) and a female one (narrower, softer, smaller chin); the 8 shapes differ
# by 3-6 px in outline. Light: a curved falloff from the upper left -- a lit forehead and cheekbone, a wide mid tone
# over the face (eye sockets and mouth stay mid on BOTH sides), shadow only on a crescent along the right cheek / jaw
# and under the chin.
SKULL = (32, 21.8, 12.9, 13.2)          # cx, cy, rx, ry
HEADS = {   # name -> (male left-half jaw outline from the cheek to the chin centre, female one, skull rx add, skull top add)
    'oval':    ([(19.2, 21), (19.3, 26), (20.1, 30.2), (22.0, 33.4), (25.4, 35.6), (28.6, 36.2), (32, 36.3)],
                [(19.6, 21), (19.9, 26), (21.2, 29.6), (23.8, 32.8), (27.4, 35.0), (30.2, 35.7), (32, 35.8)], 0, 0),
    'round':   ([(18.0, 21), (17.8, 26.5), (18.6, 30.4), (20.8, 33.0), (24.4, 34.6), (28.6, 35.2), (32, 35.3)],
                [(18.2, 21), (18.1, 26.5), (19.0, 30.2), (21.4, 32.8), (25.2, 34.4), (29.2, 35.0), (32, 35.1)], 1.0, 0),
    'square':  ([(18.4, 21), (18.3, 31.4), (19.0, 33.8), (20.6, 35.4), (26.0, 36.4), (32, 36.4)],
                [(18.8, 21), (18.8, 30.4), (19.8, 33.0), (22.4, 35.0), (27.6, 35.8), (32, 35.9)], 0.6, 0),
    'long':    ([(19.9, 21), (20.0, 29.0), (20.9, 33.4), (22.8, 36.8), (25.8, 39.0), (29.0, 40.0), (32, 40.2)],
                [(20.1, 21), (20.3, 28.6), (21.4, 33.0), (23.6, 36.4), (26.8, 38.6), (29.8, 39.6), (32, 39.8)], -0.8, 1.2),
    'heart':   ([(18.0, 21), (18.4, 24.8), (19.8, 28.4), (22.6, 31.8), (26.4, 34.9), (29.8, 37.0), (31.4, 37.7), (32, 37.8)],
                [(18.1, 21), (18.6, 24.6), (20.3, 28.2), (23.4, 31.8), (27.2, 34.8), (30.3, 36.8), (31.5, 37.4), (32, 37.5)], 1.0, 0),
    'angular': ([(18.6, 21), (18.3, 25.8), (19.4, 27.6), (20.6, 28.4), (21.0, 31.2), (23.2, 34.2), (27.0, 36.2), (32, 36.6)],
                [(18.8, 21), (18.5, 25.6), (19.6, 27.4), (21.0, 28.4), (21.6, 31.0), (24.2, 34.0), (28.4, 35.8), (32, 36.0)], 0.2, 0),
    'broad':   ([(17.0, 21), (16.8, 29.0), (17.4, 32.6), (19.6, 35.2), (24.0, 36.6), (32, 36.8)],
                [(17.4, 21), (17.3, 28.4), (18.2, 32.0), (20.8, 34.6), (25.4, 36.0), (32, 36.2)], 1.6, 0),
    'gaunt':   ([(19.6, 21), (19.4, 25.4), (20.8, 27.6), (21.8, 30.4), (22.2, 32.6), (24.4, 35.6), (28.2, 37.4), (32, 37.6)],
                [(19.8, 21), (19.6, 25.2), (21.0, 27.4), (22.2, 30.2), (22.8, 32.4), (25.0, 35.2), (28.8, 36.8), (32, 37.0)], -1.0, 0.6),
}
SHARP = {'angular', 'square', 'heart', 'gaunt'}      # drawn with straight segments (corners, notches, a pointed chin)
BEARD_JAW = [(17.9, 21), (17.8, 29.0), (18.8, 32.6), (22.4, 35.4), (27.0, 36.4), (32, 36.5)]   # the beards' fit (fixed)


def _head_px(jaw, rx_add=0.0, top=0.0, sharp=False):
    cx, cy, rx, ry = SKULL
    skull = {p for p in ell(cx, cy - top / 2, rx + rx_add, ry + top / 2) if p[1] <= 27}
    outline = _sym_poly([(jaw[0][0], 14)] + jaw)
    J = poly(outline) if sharp else blob(outline, 5)
    return skull | {p for p in J if p[1] >= 18}


def head_shape(name, g):
    jm, jf, rx_add, top = HEADS[name]
    S = _head_px(jf if g == 'f' else jm, rx_add, top, name in SHARP)
    while True:                                        # no 1-2 px nub on the crown
        y0 = min(y for _, y in S)
        r = {p for p in S if p[1] == y0}
        if len(r) > 3:
            return S
        S -= r


def ear_shapes(rx_add=0.0):
    e = ell(17.6 - rx_add, 25.6, 1.9, 3.7)
    return e, mirror(e)


def head_light(S, name, g):
    """Skin tones of a head shape: base everywhere, a curved shadow crescent on the right / under the chin (its width
    follows the outline, so the terminator curves), a lit upper-left rim, forehead and cheekbone."""
    px = {}
    for (x, y) in S:
        nr = _march(S, x, y, 0.94, 0.34)              # px to the right-hand rim
        nd = _march(S, x, y, 0.0, 1.0)                # px to the bottom rim
        nl = _march(S, x, y, -0.6, -0.8)              # px to the upper-left rim
        d = '1'
        if nl < 2 and y < 24 and x < 34:
            d = '2'
        if (x + .5 - 27.5) ** 2 / 42 + (y + .5 - 14.5) ** 2 / 16 <= 1:
            d = '2'
        if (x + .5 - 26.5) ** 2 / 9 + (y + .5 - 12.8) ** 2 / 3.2 <= 1:
            d = '4'
        if (x + .5 - 22.4) ** 2 / 3.6 + (y + .5 - 27.4) ** 2 / 1.0 <= 1:
            d = '2'                                    # cheekbone
        shadow = nr < 3 or (y >= 29 and nd < (2 if g == 'm' else 1)) or (y >= 31 and nr < 5 and x > 34)
        if shadow:
            d = '0'
        if (nr < 1 and x >= 34) or (nd < 1 and y >= 29 and x >= 33):
            d = '3'
        px[(x, y)] = 's' + d
    if name in ('gaunt', 'angular'):                   # hollow under the cheekbone
        for p in ell(22.8, 30.8, 1.3, 1.9):
            if p in S:
                px[p] = 's0'
                px[(63 - p[0], p[1])] = 's3' if (63 - p[0], p[1]) in S else px.get((63 - p[0], p[1]))
        for p in ell(22.0, 27.2, 1.7, 0.9):
            if p in S:
                px[p] = 's4' if name == 'angular' else 's2'
    if name == 'round':                                # full, soft cheeks
        for p in ell(23.4, 29.0, 2.4, 1.6):
            if p in S and px[p] == 's1':
                px[p] = 's2'
    xb = {x: max(y for (xx, y) in S if xx == x) for x in (29, 30, 31, 32)}
    if g == 'm':                                       # a squared chin: lit pad, shadowed under-side
        px[(30, xb[30] - 2)] = px[(31, xb[31] - 2)] = 's2'
        for x in (32, 33):
            if (x, xb[min(x, 32)] - 2) in S:
                px[(x, xb[min(x, 32)] - 2)] = 's1'
        for (x, y) in S:                               # the jaw corner on the lit side
            if 30 <= y <= 35 and x < 26 and (x - 1, y) not in S and (x, y + 1) in S:
                px[(x + 1, y)] = 's1' if px[(x + 1, y)] == 's2' else px[(x + 1, y)]
    else:
        px[(30, xb[30] - 2)] = 's2'
    return {p: t for p, t in clean(px).items() if t}


def draw_head(name, g):
    S = head_shape(name, g)
    px = head_light(S, name, g)
    el, er = ear_shapes(HEADS[name][2])
    for e, lit in ((el, True), (er, False)):
        ep = _skin(e, bias=-0.1 if lit else 0.2)
        ys = sorted({y for _, y in e})
        xs = sorted({x for x, _ in e})
        xin = xs[-1] if lit else xs[0]
        for y in ys[2:-2]:                                   # the inner fold of the ear
            ep[(xin - 1 if lit else xin + 1, y)] = 's0'
        for y in ys:
            if (xin, y) in e:
                ep[(xin, y)] = 's0' if lit else 's3'         # where the ear meets the head
        px.update({p: t for p, t in ep.items() if p not in S})
    return inside(px)


for _hn in HEADS:
    P('head', _hn, rows_f=draw_head(_hn, 'f'), rows_m=draw_head(_hn, 'm'), tags=[_hn], note='head shape (jaw); default oval')


# ================================================================================================ ART: marks, ink, tattoos, beards
# mark (h): what life left on a face -- scars, freckles, moles, blush, burns, plus the 18 legacy names.
# ink  (h): face tattoos and paint (slot i = ink under the skin, derived from the skin; a = coloured paint).
# tattoo (b): body ink on arms, hands and neck, drawn per body (rows_f / rows_m); sleeves cover it, as they should.
# facial (h): beards and moustaches, his by default (g='m'); her own words can still ask for one.
def _pts(lst, tok):
    return {p: tok for p in lst}


def _sl(pts, tok):
    return {p: tok for p in path(pts)}


MARKS = {
    'scar_cheek':   lambda: {**_sl([(41, 24), (39, 27), (37, 30)], 'xm'), **_pts([(42, 24), (40, 27), (38, 30)], 's2')},
    'scar_eye':     lambda: {**_sl([(25, 15), (25, 20)], 'xm'), **_sl([(26, 25), (26, 29)], 'xm'), (26, 15): 's2', (27, 26): 's2'},
    'freckles':     lambda: _pts([(23, 27), (25, 28), (27, 27), (24, 29), (36, 27), (38, 28), (40, 27), (39, 29), (30, 26), (34, 26)], 's0'),
    'blush':        lambda: sym({(x, y): 'r2' for x in range(22, 26) for y in (28, 29)}),
    'facepaint':    lambda: sym({(x, 27): 'a1' for x in range(22, 28)} | {(x, 28): 'a0' for x in range(23, 27)}),
    'tattoo':       lambda: {**_sl([(20, 14), (20, 18), (21, 22)], 'i0'), (21, 16): 'i0', (21, 19): 'i0', (19, 20): 'i0'},
    'mole':         lambda: {(39, 30): 'x0', (38, 30): 's0'},
    'wrinkles':     lambda: {**{(x, 14): 's0' for x in range(25, 39)}, **_sp([(21, 21), (20, 20)]), **_sp([(21, 24), (20, 25)]),
                             **_sp([(28, 28), (27, 31)], 's0', 's0')},
    'forehead_mark': lambda: {(31, 16): 'x2', (32, 16): 'x2', (31, 17): 'xd', (32, 17): 'x2'},
    'tear_mark':    lambda: {(24, 27): 'n2', (24, 28): 'n1', (23, 29): 'n1', (24, 29): 'n0'},
    'cyber_lines':  lambda: {**_sl([(43, 19), (43, 26), (40, 29), (37, 29)], 'n1'), (43, 22): 'n2', (40, 29): 'n2'},
    'stitches':     lambda: {**_sl([(36, 28), (42, 26)], 'xm'), **_pts([(37, 27), (37, 29), (39, 26), (39, 28), (41, 25), (41, 27)], 'x0')},
    'bandaid':      lambda: {**{(x, y): 'xf' for x in range(21, 26) for y in (27, 28, 29)}, (23, 28): 'x6', (21, 29): 'x6', (25, 27): 'x6'},
    'port':         lambda: {(19, 22): 'm2', (20, 22): 'm1', (19, 23): 'm1', (20, 23): 'm0', (20, 24): 'n1'},
    'warpaint':     lambda: {**sym({**_sl([(21, 26), (26, 29)], 'a1'), **_sl([(21, 28), (25, 30)], 'a1')}),
                             **{(31, y): 'a1' for y in range(22, 27)}, **{(32, y): 'a0' for y in range(22, 27)}},
    'burn':         lambda: {**{p: 'xm' for p in blob([(37, 21), (43, 21), (44, 28), (40, 31), (36, 28)], 3)},
                             **_pts([(38, 23), (41, 24), (39, 27), (42, 27)], 'xl'), **_pts([(37, 22), (38, 25)], 's2')},
    'circuit':      lambda: {**_sl([(20, 14), (20, 19), (23, 22)], 'n1'), **_sl([(21, 24), (22, 27)], 'n1'), (20, 14): 'n2', (23, 22): 'n2', (22, 27): 'n2'},
    'rosy':         lambda: sym({**{(x, y): 'r1' for x in range(21, 27) for y in (28, 29, 30)}, **{(x, 27): 'r2' for x in range(22, 26)}}),
    'freckles_heavy': lambda: _pts([(22, 26), (24, 27), (26, 26), (23, 28), (25, 29), (27, 28), (21, 28), (29, 26), (30, 27), (33, 26),
                                    (34, 27), (36, 26), (38, 27), (40, 26), (37, 28), (39, 29), (41, 28), (35, 29), (28, 29), (42, 26)], 's0'),
    'beauty_mark':  lambda: {(27, 33): 'x0'},
    'scar_lip':     lambda: {**_sl([(34, 29), (35, 35)], 'xm'), (35, 29): 's2'},
    'scar_brow':    lambda: {**_sl([(25, 16), (24, 21)], 'xm'), (26, 16): 's2'},
    'scar_nose':    lambda: {**_sl([(28, 26), (35, 25)], 'xm'), **_pts([(29, 25), (33, 24)], 's2')},
    'scar_x':       lambda: {**_sl([(36, 26), (41, 31)], 'xm'), **_sl([(41, 26), (36, 31)], 'xm'), (36, 25): 's2'},
    'birthmark':    lambda: {p: 'r0' for p in blob([(20, 13), (25, 12), (26, 16), (22, 19), (20, 17)], 3)},
    'black_eye':    lambda: {**{p: 'i1' for p in ell(37.5, 23, 5.2, 4.0) if p[1] >= 20}, **{p: 'i0' for p in ell(37.5, 25.5, 4, 1.5)}},
    'scratches':    lambda: {**_sl([(21, 25), (24, 30)], 'x7'), **_sl([(23, 24), (26, 29)], 'x7'), **_sl([(25, 25), (27, 28)], 'x7')},
    'sunburn':      lambda: {**sym({(x, y): 'r1' for x in range(22, 27) for y in (27, 28)}), **{(x, y): 'r2' for x in (30, 31, 32) for y in (26, 27, 28)}},
}
_MAT = {'facepaint': ['castle', 'frontier', 'occult', 'neon'], 'tattoo': ['modern', 'neon', 'frontier', 'occult'],
        'forehead_mark': ['silk', 'occult'], 'tear_mark': ['neon', 'modern'], 'cyber_lines': ['neon', 'scifi'],
        'stitches': ['occult'], 'bandaid': ['modern', 'school'], 'port': ['neon', 'scifi'], 'warpaint': ['north', 'frontier', 'castle'],
        'circuit': ['neon', 'scifi'], 'rosy': ['north']}
_MTAGS = {'freckles_heavy': ['freckles', 'freckled'], 'beauty_mark': ['mole', 'beauty'], 'scar_lip': ['scar', 'scarred'],
          'scar_brow': ['scar', 'scarred'], 'scar_nose': ['scar', 'scarred'], 'scar_x': ['scar', 'scarred'], 'birthmark': ['birthmark'],
          'black_eye': ['bruise', 'bruised', 'blackeye'], 'scratches': ['scratch', 'scratched', 'clawed'], 'sunburn': ['sunburned', 'sunburnt']}
for _n, _f in MARKS.items():
    _rec = dict(rows=_f())
    if _n in _MAT:
        _rec['at'] = _MAT[_n]
    if _n in _MTAGS:
        _rec['tags'] = _MTAGS[_n]
    LP('mark', _n, **_rec)


# ---- ink: face tattoos and paint
def _star(cx, cy, tok='i0'):
    return {(cx, cy - 1): tok, (cx - 1, cy): tok, (cx, cy): tok, (cx + 1, cy): tok, (cx - 1, cy + 1): tok, (cx + 1, cy + 1): tok}


INK = {   # name: (draw, at, tags)
    'tribal_cheek': (lambda: {**_sl([(20, 24), (23, 27), (22, 30), (25, 33)], 'i0'), **_sl([(22, 23), (25, 26)], 'i0'), (24, 29): 'i0'},
                     ['frontier', 'north', 'sea', 'neon'], ['tribal', 'tattoo']),
    'sect_seal':    (lambda: {**{p: 'i0' for p in edge(ell(32, 14.5, 3.2, 3.2))}, (31, 14): 'i1', (32, 15): 'i1', (32, 14): 'i0', (31, 15): 'i0'},
                     ['silk', 'occult'], ['seal', 'sect', 'tattoo', 'brand']),
    'gang_tears':   (lambda: {(24, 27): 'i0', (24, 28): 'i0', (23, 29): 'i0', (24, 29): 'i1', (25, 30): 'i0', (25, 31): 'i0'},
                     ['modern', 'noir', 'neon'], ['teardrop', 'tears', 'gang', 'tattoo']),
    'barcode':      (lambda: {(x, y): 'i0' for x in (40, 41, 43, 45) for y in range(20, 25) if (x, y) not in ((45, 20),)},
                     ['neon', 'scifi', 'modern'], ['barcode', 'tattoo']),
    'runes_brow':   (lambda: {**_sl([(23, 13), (23, 16)], 'i0'), **_sl([(24, 13), (25, 15)], 'i0'), **_sl([(39, 13), (40, 16)], 'i0'),
                              **_sl([(41, 13), (41, 16)], 'i0'), (40, 14): 'i0'}, ['north', 'occult', 'castle'], ['runes', 'rune', 'tattoo']),
    'clan_bars':    (lambda: sym({(x, y): 'i0' for x in range(21, 25) for y in (27, 29, 31)}), ['frontier', 'north', 'silk'], ['clan', 'bars', 'tattoo']),
    'dots_under_eye': (lambda: sym({(x, 27): 'i0' for x in range(22, 28, 2)}), ['occult', 'frontier', 'neon'], ['dots', 'tattoo']),
    'chin_lines':   (lambda: {(x, y): 'i0' for x in (29, 31, 32, 34) for y in range(34, 37)}, ['north', 'frontier', 'sea'], ['moko', 'chin', 'tattoo']),
    'spiral_temple': (lambda: _sl([(21, 19), (19, 17), (20, 14), (23, 15), (23, 18), (21, 18)], 'i0'), ['occult', 'frontier', 'sea'], ['spiral', 'tattoo']),
    'third_eye':    (lambda: {**{p: 'i0' for p in edge(ell(32, 14, 3.5, 2.0))}, (31, 14): 'i1', (32, 14): 'i1'}, ['occult', 'silk'], ['eye', 'third', 'tattoo']),
    'crescent_brow': (lambda: _sl([(20, 15), (19, 18), (20, 21), (22, 22)], 'i0'), ['occult', 'silk', 'north'], ['crescent', 'moon', 'tattoo']),
    'lotus_forehead': (lambda: {(31, 14): 'a1', (32, 14): 'a1', (30, 15): 'a1', (33, 15): 'a1', (31, 15): 'a2', (32, 15): 'a0', (29, 16): 'a1',
                                (34, 16): 'a0', (30, 16): 'a1', (31, 16): 'a1', (32, 16): 'a1', (33, 16): 'a1'}, ['silk', 'occult'], ['lotus', 'tattoo']),
    'star_cheek':   (lambda: _star(39, 28), ['modern', 'neon', 'noir'], ['star', 'tattoo']),
    'thorn_eye':    (lambda: {**_sl([(21, 19), (21, 26), (24, 29), (28, 29)], 'i0'), (20, 21): 'i0', (20, 24): 'i0', (22, 28): 'i0', (26, 30): 'i0'},
                     ['occult', 'neon'], ['thorn', 'thorns', 'tattoo']),
    'cross_cheek':  (lambda: {(23, 27): 'i0', (23, 28): 'i0', (23, 29): 'i0', (23, 30): 'i0', (22, 28): 'i0', (24, 28): 'i0'},
                     ['noir', 'modern', 'occult'], ['cross', 'tattoo']),
    'oni_lines':    (lambda: sym({**_sl([(24, 26), (23, 30), (24, 33)], 'x2'), **_sl([(26, 26), (26, 29)], 'xd')}), ['silk', 'occult'], ['oni', 'kabuki', 'paint']),
    'scales_temple': (lambda: {p: 'i0' for x0 in (40, 42) for y0 in (17, 19, 21) for p in ((x0 + (y0 // 2) % 2, y0), (x0 + 1 + (y0 // 2) % 2, y0 + 1))},
                      ['silk', 'occult'], ['scales', 'dragon', 'tattoo']),
    'full_moko':    (lambda: sym({**_sl([(21, 23), (24, 26), (28, 27)], 'i0'), **_sl([(20, 26), (24, 29), (28, 30)], 'i0'),
                                  **_sl([(22, 31), (26, 33), (29, 36)], 'i0'), **_sl([(24, 15), (29, 17)], 'i0')}), ['north', 'frontier', 'sea'],
                     ['moko', 'tribal', 'tattoo']),
}
for _n, (_f, _at, _tg) in INK.items():
    P('ink', _n, rows=_f(), at=_at, tags=_tg)


# ---- body tattoos: placed on each body's own arms / hands / neck
def _region(g, piece, side, y0, y1):
    S = body_shapes(g)[piece]
    S = S if side == 'L' else mirror(S)
    return {p for p in S if y0 <= p[1] <= y1}


def _arm_rows(g):
    return {'delt': (42, 50) if g == 'm' else (43, 49), 'upper': (46, 56) if g == 'm' else (46, 55),
            'fore': (59, 68) if g == 'm' else (58, 67), 'wrist': (67, 69) if g == 'm' else (66, 68), 'hand': (70, 76) if g == 'm' else (69, 75)}


def _band(g, side, part, rows=2, tok='i0', at=0):
    y0 = _arm_rows(g)[part][0] + at
    return {p: tok for p in _region(g, 'arm', side, y0, y0 + rows - 1)}


def _pattern(g, side, part, fn, tok='i0'):
    y0, y1 = _arm_rows(g)[part]
    S = _region(g, 'arm' if part != 'hand' else 'hand', side, y0, y1)
    xs = lambda y: sorted(x for x, yy in S if yy == y)
    out = {}
    for (x, y) in S:
        row = xs(y)
        u = (x - row[0]) / max(len(row) - 1, 1)        # 0..1 across the limb
        if side == 'R':
            u = 1 - u
        if fn(u, y - y0, len(row)):
            out[(x, y)] = tok
    return out


def _both(fn):
    return lambda g: {**fn(g, 'L'), **fn(g, 'R')}


TATTOOS = {   # name: (draw(g) -> px, at, tags)
    'band_upper':   (lambda g: _band(g, 'L', 'upper', 2, at=3), ['any'], ['armband', 'band', 'tattoo']),
    'band_double':  (lambda g: {**_band(g, 'L', 'upper', 1, at=2), **_band(g, 'L', 'upper', 1, at=5)}, ['any'], ['band', 'tattoo']),
    'band_fore':    (lambda g: _band(g, 'R', 'fore', 2, at=5), ['any'], ['band', 'tattoo']),
    'wrist_rings':  (_both(lambda g, sd: _band(g, sd, 'wrist', 1)), ['any'], ['wrist', 'tattoo']),
    'sleeve_tribal': (lambda g: {**_pattern(g, 'L', 'upper', lambda u, t, w: math.sin(t * 0.9 + u * 6.0) > 0.45),
                       **_pattern(g, 'L', 'delt', lambda u, t, w: math.sin(t * 0.8 + u * 5.0) > 0.4),
                       **_pattern(g, 'L', 'fore', lambda u, t, w: math.sin(t * 0.9 - u * 6.0) > 0.5)},
                      ['frontier', 'north', 'sea', 'modern', 'neon'], ['sleeve', 'tribal', 'tattoo', 'tattooed']),
    'sleeves_full': (_both(lambda g, sd: {**_pattern(g, sd, 'delt', lambda u, t, w: (t + int(u * 4)) % 3 != 0),
                                          **_pattern(g, sd, 'upper', lambda u, t, w: math.sin(t * 0.7 + u * 7) > 0.0),
                                          **_pattern(g, sd, 'fore', lambda u, t, w: math.sin(t * 0.7 - u * 7) > 0.1)}),
                     ['modern', 'neon', 'noir', 'frontier'], ['sleeves', 'tattooed', 'tattoo']),
    'dragon_sleeve': (lambda g: {**_pattern(g, 'R', 'upper', lambda u, t, w: abs(u - 0.5 - 0.35 * math.sin(t * 0.6)) < 0.22, 'i0'),
                                 **_pattern(g, 'R', 'fore', lambda u, t, w: abs(u - 0.5 - 0.35 * math.sin(t * 0.6 + 2)) < 0.22, 'i0'),
                                 **_pattern(g, 'R', 'upper', lambda u, t, w: abs(u - 0.5 - 0.35 * math.sin(t * 0.6)) < 0.08 and t % 2 == 0, 'a0'),
                                 **_pattern(g, 'R', 'delt', lambda u, t, w: t > 3 and abs(u - 0.5) < 0.3, 'i0')},
                      ['silk', 'noir', 'modern'], ['dragon', 'sleeve', 'tattoo', 'yakuza']),
    'serpent_fore': (lambda g: _pattern(g, 'L', 'fore', lambda u, t, w: abs(u - 0.5 - 0.38 * math.sin(t * 0.9)) < 0.2), ['occult', 'silk', 'noir'],
                     ['serpent', 'snake', 'tattoo']),
    'rose_shoulder': (lambda g: {**_pattern(g, 'L', 'delt', lambda u, t, w: 2 <= t <= 6 and 0.25 < u < 0.75, 'x2'),
                                 **_pattern(g, 'L', 'delt', lambda u, t, w: t in (3, 5) and 0.4 < u < 0.6, 'xd'),
                                 **_pattern(g, 'L', 'upper', lambda u, t, w: 3 <= t <= 6 and abs(u - 0.5) < 0.14, 'x8')},
                      ['modern', 'noir', 'frontier', 'sea'], ['rose', 'flower', 'tattoo']),
    'thorn_band':   (lambda g: {**_band(g, 'R', 'upper', 1, at=4), **_pattern(g, 'R', 'upper', lambda u, t, w: t in (3, 5) and int(u * 6) % 2 == 0)},
                     ['occult', 'modern', 'noir'], ['thorns', 'thorn', 'tattoo']),
    'rune_band':    (lambda g: _pattern(g, 'L', 'fore', lambda u, t, w: 2 <= t <= 5 and (int(u * 5) % 2 == 0 or t in (2, 5))), ['north', 'occult'],
                     ['runes', 'rune', 'tattoo']),
    'barcode_fore': (lambda g: _pattern(g, 'R', 'fore', lambda u, t, w: 2 <= t <= 6 and int(u * 7) % 2 == 0), ['neon', 'scifi', 'modern'],
                     ['barcode', 'tattoo']),
    'script_fore':  (lambda g: _pattern(g, 'L', 'fore', lambda u, t, w: t % 2 == 0 and 2 <= t <= 8 and int(u * 9 + t) % 3 != 0), ['modern', 'noir', 'frontier'],
                     ['script', 'words', 'tattoo']),
    'flames_fore':  (_both(lambda g, sd: _pattern(g, sd, 'fore', lambda u, t, w: t > 3 and abs(u - 0.5) < (t - 3) * 0.07 + 0.05 * math.sin(u * 20), 'x2')),
                     ['modern', 'neon', 'frontier'], ['flames', 'fire', 'tattoo']),
    'waves_band':   (lambda g: _pattern(g, 'R', 'fore', lambda u, t, w: 1 <= t <= 4 and abs(t - 2.5 - math.sin(u * 9)) < 0.7), ['sea', 'silk'],
                     ['waves', 'wave', 'tattoo']),
    'chain_band':   (lambda g: _pattern(g, 'L', 'upper', lambda u, t, w: t in (3, 4) and int(u * 6 + t) % 2 == 0), ['modern', 'noir'], ['chain', 'tattoo']),
    'clan_shoulder': (lambda g: _pattern(g, 'R', 'delt', lambda u, t, w: 2 <= t <= 6 and (abs(u - 0.5) < 0.1 or t == 4 and 0.2 < u < 0.8)),
                      ['frontier', 'north', 'silk', 'castle'], ['clan', 'mark', 'tattoo']),
    'sect_hand':    (lambda g: _pattern(g, 'L', 'hand', lambda u, t, w: 1 <= t <= 4 and 0.2 < u < 0.8 and (t in (1, 4) or u < 0.35 or u > 0.65)),
                     ['silk', 'occult'], ['seal', 'sect', 'hand', 'tattoo']),
    'knuckle_dots': (_both(lambda g, sd: _pattern(g, sd, 'hand', lambda u, t, w: t == 4 and int(u * 6) % 2 == 1)), ['modern', 'noir', 'neon'],
                     ['knuckles', 'gang', 'tattoo']),
    'star_hand':    (lambda g: _pattern(g, 'R', 'hand', lambda u, t, w: (t == 2 and 0.4 < u < 0.6) or (t == 3 and 0.2 < u < 0.8) or (t == 4 and (u < 0.4 or u > 0.6) and 0.2 < u < 0.8)),
                     ['modern', 'noir', 'neon'], ['star', 'gang', 'tattoo']),
    'barcode_neck': (lambda g: {(x, y): 'i0' for x in (37, 38, 40) for y in range(37, 41)}, ['neon', 'scifi', 'modern'], ['barcode', 'neck', 'tattoo']),
    'script_neck':  (lambda g: {(x, 39): 'i0' for x in range(28, 36) if x % 3 != 0}, ['modern', 'noir'], ['script', 'neck', 'tattoo']),
    'star_throat':  (lambda g: _star(32, 39), ['modern', 'noir', 'neon'], ['star', 'neck', 'gang', 'tattoo']),
    'web_neck':     (lambda g: {**{(x, y): 'i0' for (x, y) in path([(36, 37), (38, 41)]) | path([(36, 37), (39, 37)]) | path([(36, 37), (36, 41)])},
                                (37, 39): 'i0', (38, 38): 'i0'}, ['noir', 'modern', 'neon'], ['web', 'spiderweb', 'neck', 'tattoo']),
    'rose_neck':    (lambda g: {**{p: 'x2' for p in ell(37.5, 39, 1.8, 1.5)}, (37, 39): 'xd', (36, 41): 'x8', (35, 41): 'x8'},
                     ['modern', 'noir'], ['rose', 'neck', 'tattoo']),
    'numbers_neck': (lambda g: {(x, y): 'i0' for x, y in ((27, 38), (27, 39), (27, 40), (29, 38), (30, 38), (30, 39), (29, 40), (29, 39))},
                     ['modern', 'noir', 'neon'], ['numbers', 'gang', 'neck', 'tattoo']),
    'collar_runes': (lambda g: {(x, 41 - (abs(x - 32) // 4)): 'i0' for x in range(25, 39) if x % 2 == 0}, ['north', 'occult'], ['runes', 'neck', 'tattoo']),
}
for _n, (_f, _at, _tg) in TATTOOS.items():
    P('tattoo', _n, rows_f=_f('f'), rows_m=_f('m'), at=_at, tags=_tg)


# ---- beards and moustaches (slot h). An area = the male jaw grown out, below a cheek line that rises to the
# sideburns, minus the mouth; moustaches are blobs under the nose. Lit as the lower part of a sphere.
_JAW = None


def _jaw(grow_=1):
    global _JAW
    if _JAW is None:
        _JAW = _head_px(BEARD_JAW, 1.2)
    return grow(_JAW, grow_) if grow_ else set(_JAW)


def beard_area(side_top=22.0, mid_top=29.0, drop=0.0, grow_=1, wide=13.5, x_min=0.0, mouth=True, cut_mid=False):
    """Pixels of the face below the cheek line y = mid_top + (side_top - mid_top) * (|x-32| / wide)^2, down to the chin
    (+ drop px, rounded), with a hole for the mouth."""
    J = _jaw(grow_)
    out = set()
    for (x, y) in J:
        u = min(abs(x + .5 - 32) / wide, 1.0)
        if y + .5 >= mid_top + (side_top - mid_top) * u * u and abs(x + .5 - 32) >= x_min:
            out.add((x, y))
    if drop:
        out |= {p for p in ell(32, 36, 9.0 + drop * 0.3, drop + 1.2) if p[1] >= 34 and (not x_min or abs(p[0] + .5 - 32) >= x_min)}
    if mouth:
        out -= ell(32, 32.4, 4.0, 1.3)
    if cut_mid:
        out -= {p for p in out if abs(p[0] + .5 - 32) < cut_mid and p[1] < 34}
    return out


def tash(w=5.0, droop=1.0, thick=1.6, y=30.6, up=0.0):
    """A moustache under the nose: two tapered strokes from the middle out (and down by droop, or up)."""
    left = [(31.8, y), (32 - w * 0.55, y + 0.2 + droop * 0.4 - up * 0.3), (32 - w, y + droop - up)]
    S = stroke(left, thick, max(thick * 0.45, 0.6))
    return S | mirror(S)


def _beard(*shapes, strands=True, light=(33, 31.0, 11.0)):
    h = Hair()
    h.light = light
    for S in shapes:
        h.add(S, 'cyl')
    h.done()
    if strands and len(h.front) > 60:                  # full beards: clustered tufts, not a dotted speckle
        h.front = curls(h.front, set(h.front), 31, sp=3.4, r=1.8, lo=-0.4, hi=0.45)
    return {p: t for p, t in h.front.items() if 0 <= p[1] < H}


def _stubble(area, heavy=False):
    """Stubble: the derived slot z (skin pulled ~30% toward a cool grey: a hair-shadow, not a dirty slab), with a soft
    1 px fade in v (half as strong) along the cheek line; the lips and the chin's lit pad stay clear, and the jaw's
    underside goes one darker (z0) only for the heavier five-o'clock."""
    area = set(area) - ell(30.6, 34.4, 1.6, 0.9) - ell(32, 32.4, 4.6, 1.6)
    lit = draw_head('oval', 'm')                       # follow the face's own light: z keeps the skin's tone digit
    area &= head_shape('oval', 'm')                    # never wider than the narrowest jaw it may sit on
    out = {}
    for (x, y) in area:
        d = {'2': '1', '4': '1'}.get(lit.get((x, y), 's1')[1], lit.get((x, y), 's1')[1])
        top = (x, y - 1) not in area
        side = (x - 1, y) not in area or (x + 1, y) not in area
        bot = (x, y + 1) not in area and y >= 33
        out[(x, y)] = ('v' + d) if (top or (side and y < 31)) else ('z' + ('3' if d in '03' else '0') if heavy and bot else 'z' + d)
    return out


BEARDS = {
    'stubble':     lambda: _stubble(beard_area(24, 30.5, grow_=0)),
    'five_oclock': lambda: _stubble(beard_area(23, 30.0, grow_=0, mouth=True), heavy=True),
    'moustache':   lambda: _beard(tash(4.6, 0.6, 1.4)),
    'pencil':      lambda: {**{(x, 31): 'h0' for x in range(28, 36) if x not in (31, 32)}, (31, 31): 'h1', (32, 31): 'h1'},
    'chevron':     lambda: _beard(tash(5.0, 1.0, 1.9)),
    'walrus':      lambda: _beard(tash(5.6, 2.4, 2.3, y=30.8)),
    'handlebar':   lambda: _beard(tash(6.5, -0.2, 1.3, up=2.6)),
    'droop':       lambda: _beard(tash(4.4, 3.4, 1.3)),
    'fu_manchu':   lambda: _beard(tash(4.0, 1.0, 1.1) | sym(stroke([(28, 31.5), (27.6, 36), (28, 40)], 1.0, 0.5))),
    'horseshoe':   lambda: _beard(tash(4.4, 1.0, 1.4) | sym(stroke([(27.6, 31.5), (27.4, 35.5)], 1.2, 1.0))),
    'imperial':    lambda: _beard(tash(5.4, -0.2, 1.3, up=1.6) | ell(32, 35.5, 1.2, 1.6)),
    'wispy':       lambda: _beard(tash(3.8, 2.6, 0.8) | stroke([(32, 34), (31.6, 38), (32.4, 42)], 1.0, 0.5)),
    'goatee':      lambda: _beard(tash(4.4, 0.8, 1.3) | (beard_area(30, 33.5, drop=1.0, wide=6.0, grow_=1) & ell(32, 35, 4.2, 4.0))),
    'soul_patch':  lambda: _beard(ell(32, 34.6, 1.3, 1.0)),
    'chin_beard':  lambda: _beard(beard_area(31, 33.5, drop=2.0, wide=7.0) & ell(32, 36, 5.5, 4.5)),
    'van_dyke':    lambda: _beard(tash(5.0, 0.4, 1.3, up=0.8) | (ell(32, 37, 2.6, 3.2) - ell(32, 32.5, 4, 1.3))),
    'anchor':      lambda: _beard(tash(4.8, 0.6, 1.3) | (beard_area(32, 33.5, drop=2.5, wide=8.0) & ell(32, 36.5, 6, 3.5)) | stroke([(32, 34), (32, 39)], 1.4, 0.8)),
    'circle':      lambda: _beard(tash(4.4, 1.2, 1.3) | sym(stroke([(28, 31.6), (28.2, 34.6), (32, 36.0)], 1.1, 1.1))),
    'chinstrap':   lambda: _beard(beard_area(21, 33.5, grow_=1) - shrink(_jaw(0), 2)),
    'mutton':      lambda: _beard(beard_area(21, 29, x_min=7.0, mouth=False) | tash(5.2, 0.8, 1.4)),
    'sideburns':   lambda: _beard({p for p in beard_area(21, 27, x_min=9.5, mouth=False) if p[1] <= 29}),
    'short_beard': lambda: _beard(beard_area(22, 30.5, drop=0.6) | tash(4.6, 0.8, 1.4)),
    'full':        lambda: _beard(beard_area(22, 30.0, drop=2.0) | tash(5.0, 1.0, 1.6)),
    'boxed':       lambda: _beard(beard_area(23, 30.5, drop=3.0, wide=13) | tash(4.8, 0.8, 1.5)),
    'garibaldi':   lambda: _beard(beard_area(22, 30.0, drop=4.5, grow_=2) | ell(32, 38.5, 8.5, 5.0) | tash(5.4, 1.2, 1.8)),
    'long':        lambda: _beard(beard_area(22, 30.0, drop=2.0) | blob([(25, 34), (39, 34), (37, 42), (32, 47), (27, 42)], 4) | tash(5.0, 1.2, 1.6)),
    'bushy':       lambda: _beard(beard_area(21, 29.5, drop=4.0, grow_=2) | ell(32, 38, 10, 5.5) | tash(5.8, 1.4, 2.2)),
    'braided':     lambda: _beard(beard_area(22, 30.0, drop=2.0) | tash(5.0, 1.2, 1.6) |
                                  set().union(*[ell(cx + (0.5 if k % 2 else -0.5), 38 + k * 2.4, 1.6, 1.4) for cx in (29, 35) for k in range(4)])) |
                   {(x, 47): 'a1' for x in (28, 29, 34, 35)},
    'forked':      lambda: _beard(beard_area(22, 30.0, drop=2.0) | tash(5.0, 1.0, 1.6) | stroke([(29.5, 35), (28.5, 41), (27.5, 45)], 2.0, 0.6) |
                                  stroke([(34.5, 35), (35.5, 41), (36.5, 45)], 2.0, 0.6)),
    'ducktail':    lambda: _beard(beard_area(22, 30.5, drop=2.0) | poly([(25, 35), (39, 35), (32, 44)]) | tash(4.8, 0.8, 1.5)),
}
_BAT = {'braided': ['north', 'castle'], 'bushy': ['north', 'castle', 'frontier'], 'mutton': ['manor', 'frontier', 'noir'],
        'handlebar': ['manor', 'frontier', 'noir'], 'fu_manchu': ['silk'], 'wispy': ['silk'], 'imperial': ['manor', 'castle'],
        'garibaldi': ['castle', 'north', 'frontier', 'sea'], 'pencil': ['noir', 'manor'], 'walrus': ['frontier', 'north', 'manor'],
        'van_dyke': ['manor', 'castle', 'occult'], 'forked': ['north', 'castle', 'occult']}
_BTAGS = {'five_oclock': ['stubble', 'shadow'], 'pencil': ['moustache', 'pencil', 'thin'], 'chevron': ['moustache', 'chevron'],
          'walrus': ['moustache', 'walrus'], 'fu_manchu': ['moustache', 'fumanchu'], 'horseshoe': ['moustache', 'horseshoe'],
          'imperial': ['moustache', 'imperial'], 'soul_patch': ['soulpatch', 'tuft'], 'van_dyke': ['goatee', 'vandyke'],
          'anchor': ['beard', 'anchor'], 'circle': ['goatee', 'circle'], 'chinstrap': ['beard', 'chinstrap'], 'sideburns': ['sideburns'],
          'boxed': ['beard', 'boxed', 'trimmed'], 'garibaldi': ['beard', 'big', 'round'], 'forked': ['beard', 'forked'],
          'ducktail': ['beard', 'pointed', 'ducktail']}
for _n, _f in BEARDS.items():
    _rec = dict(rows=_f(), g='m')
    if _n in _BAT:
        _rec['at'] = _BAT[_n]
    if _n in _BTAGS:
        _rec['tags'] = _BTAGS[_n]
    LP('facial', _n, **_rec)


# ================================================================================================ registry + atlas
LANES = ('kit64_outfit', 'kit64_head', 'kit64_gear')     # F2 outfit, F3 head / face wear, F4 gear / armor / props


def all_parts():
    """This module's parts + every lane module's PARTS (imported lazily, so a lane may `import kit64 as K`)."""
    import importlib
    parts, cats = dict(PARTS), {k: list(v) for k, v in CATS.items()}
    for mod in LANES:
        try:
            m = importlib.import_module(mod)
        except ModuleNotFoundError as e:
            if e.name != mod:
                raise
            continue
        for key, rec in getattr(m, 'PARTS', {}).items():
            assert key not in parts, f'{mod}: {key} already registered'
            parts[key] = rec
            layer, name = key.split('/', 1)
            cats.setdefault(layer, []).append(name)
    return parts, cats


def atlas():
    parts, cats = all_parts()
    cats = dict(cats)
    cats['build'] = list(BUILDS)
    return {'format': 'npc-atlas/3', 'w': W, 'h': H, 'outline': list(OUT), 'body_top': BODY_TOP, 'foot_top': FOOT_TOP,
            'layers': [list(l) for l in LAYERS], 'back_order': BACK_ORDER, 'locks_after': LOCKS_AFTER,
            'fixed': {k: list(v) for k, v in FIXED.items()}, 'derived': {k: [list(t), n] for k, (t, n) in DERIVED.items()},
            'slots': SLOTS, 'shades': SHADES, 'ambiences': AMBIENCES, 'anchors': ANCHORS,
            'builds': BUILDS, 'rim': RIM, 'categories': cats, 'parts': parts}


def write_atlas(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(atlas(), fh, separators=(',', ':'), sort_keys=True)


# ================================================================================================ self-check
def silhouette(g, build):
    """Opaque pixels of the bare body (+ default head) under a build: what tells builds apart."""
    at = atlas()
    img = compose({'g': g, 'build': build, 'parts': {}, 'pal': {'s': '#d8a882'}}, at, outline=False)
    return {(x, y) for y in range(H) for x in range(W) if img[y][x]}


def demo():
    at = atlas()
    json.dumps(at)                                                   # serialisable
    for key, p in at['parts'].items():                              # every part valid and inside the canvas
        layer = key.split('/')[0]
        assert layer in GROUP, key
        for f, v in p.items():
            if f.split('_')[0] == 'rows':
                assert len(v) == H and all(len(r) == 2 * W for r in v), key
    toks = {r[i:i + 2] for p in at['parts'].values() for f, v in p.items() if f.startswith('rows') for r in v for i in range(0, 2 * W, 2)}
    assert len(toks) <= 254, len(toks)                              # pxb/1 token atlas: 255 = transparent
    for g in ('f', 'm'):                                            # builds: each >= 2 px from every other in w or h
        box = {}
        for b in BUILDS:
            S = silhouette(g, b)
            xs, ys = [x for x, _ in S], [y for _, y in S]
            box[b] = (max(xs) - min(xs), max(ys) - min(ys), len(S))
        names = list(BUILDS)
        for i, a in enumerate(names):
            for c in names[i + 1:]:
                (wa, ha, na), (wc, hc, nc) = box[a], box[c]
                assert abs(wa - wc) >= 2 or abs(ha - hc) >= 2 or abs(na - nc) >= 120, (g, a, c, box[a], box[c])
    # x = the male body and the male / neutral drawings, never the female ones
    sp = {'build': 'average', 'parts': {'eyes': 'open', 'mouth': 'neutral'}, 'pal': {'s': '#d8a882', 'e': '#3a6fd8', 'h': '#5a3a28'}}
    assert compose(dict(sp, g='x'), at) == compose(dict(sp, g='m'), at) != compose(dict(sp, g='f'), at)
    # every lane part a female or male figure can wear renders
    full = {k: '#808080' for k in SLOTS if k not in DERIVED}
    full['s'] = '#d8a882'
    for key in at['parts']:
        layer, name = key.split('/', 1)
        if layer in ('body',):
            continue
        for g in ('f', 'm'):
            compose({'g': g, 'build': 'average', 'parts': {layer: name}, 'pal': full}, at)
    print('kit64 ok:', {k: len(v) for k, v in at['categories'].items()}, 'tokens', len(toks))


if __name__ == '__main__':
    demo()
