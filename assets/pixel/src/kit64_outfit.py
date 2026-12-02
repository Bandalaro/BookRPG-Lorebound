"""kit64 lane F2 -- the NPC wardrobe at 64x96: torso, lower, sleeves, footwear (dresses, robes, gowns, coats ...).
Contract: docs/features/npc-kit-64.md. Owned by the F2 lane; kit64.atlas() merges PARTS.

Every garment is cut from the base body's own silhouette (K.body_shapes(g)), so the female drawing (rows_f) and the
male one (rows_m) each fit their body exactly; then it is lit from the upper left with a 5-tone ramp (CYL for
hanging cloth), and finished by hand: seams, folds, collars, lapels, buttons, trims, embroidery, belts.
Names of the 32x48 kit (rig_small) are kept, with their word metadata (tags, roles, at, kind, fits, arms ...), so old
saves and the word model still resolve; the new parts add genre tags (`at`) for every ambience.
Deterministic: no randomness except K.rnd(seed).
"""
import math
import kit64 as K
from kit64 import ell, poly, blob, stroke, path, mirror, grow, shrink, edge, shade, clean, CYL, SLAB, SPHERE

PARTS = {}
W, H = K.W, K.H
_UP = {'3': '0', '0': '1', '1': '2', '2': '4', '4': '4'}
_DN = {'4': '2', '2': '1', '1': '0', '0': '3', '3': '3'}

# ================================================================================================ body geometry
_SH = {g: K.body_shapes(g) for g in 'fm'}


def both(S):
    return S | mirror(S)


def T_(g):
    return _SH[g]['torso']


def ARMS(g):
    return both(_SH[g]['arm'] | _SH[g]['hand'])


def ARM(g):
    return _SH[g]['arm']


def HANDS(g):
    return both(_SH[g]['hand'])


def LEGS(g):
    return both(_SH[g]['leg'])


def FEET(g):
    return both(_SH[g]['foot'])


# key rows (full-length art)
WAIST = {'f': 59, 'm': 61}        # narrowest torso row
HIPY = {'f': 68, 'm': 68}
SHY = {'f': 43, 'm': 42}          # shoulder line
WRIST = {'f': 67, 'm': 68}        # last sleeve row before the hand
ELBOW = {'f': 57, 'm': 58}
CROTCH = 72
KNEE = 80
ANKLE = 87


def ext(S, y):
    xs = [x for x, yy in S if yy == y]
    return (min(xs), max(xs)) if xs else None


def rows_of(S, y0, y1):
    return {p for p in S if y0 <= p[1] <= y1}


def X(x):
    """mirror a column."""
    return W - 1 - x


# ================================================================================================ paint helpers
def _runs(xs):
    xs = sorted(xs)
    out, a = [], xs[0]
    for i in range(1, len(xs) + 1):
        if i == len(xs) or xs[i] != xs[i - 1] + 1:
            out.append((a, xs[i - 1]))
            if i < len(xs):
                a = xs[i]
    return out


def cyl(S, slot, cuts=(0.05, 0.30, 0.66, 0.93), bias=0.0, gloss=False):
    """Hanging cloth as an upright cylinder lit from the left, by each row-run's own extent smoothed over 3 rows (no
    stair artefacts): a 1-px highlight only if gloss, a lit band, the base, the shadow side, deep on the far rim."""
    S = set(S)
    if not S:
        return {}
    rows_ = {}
    for x, y in S:
        rows_.setdefault(y, []).append(x)
    run = {}
    for y, xs in rows_.items():
        for a, b in _runs(xs):
            for x in range(a, b + 1):
                run[(x, y)] = (a, b)
    out = {}
    for (x, y) in S:
        a, b = run[(x, y)]
        acc = [run[(x, y + k)] for k in (-1, 0, 1) if (x, y + k) in run]
        sa = sum(r[0] for r in acc) / len(acc)
        sb = sum(r[1] for r in acc) / len(acc)
        u = (x - sa + .5) / max(sb - sa + 1, 1) + bias
        if b - a < 2:
            d = '1' if u < 0.6 else '0'
        elif u < cuts[0]:
            d = '4' if gloss else '2'
        elif u < cuts[1]:
            d = '2'
        elif u < cuts[2]:
            d = '1'
        elif u < cuts[3] or x != b:
            d = '0'
        else:
            d = '3'
        out[(x, y)] = slot + d
    return clean(out, 1)


def lit(S, slot, cuts=None, bias=0.0, dirs=CYL, gloss=False):
    """Default cloth light (cyl); dirs other than CYL use K.shade (puffs, fur, plates)."""
    if not S:
        return {}
    if dirs is CYL:
        return cyl(S, slot, cuts or (0.0, 0.17, 0.62, 0.93), bias, gloss)
    return shade(set(S), slot, cuts or (0.10, 0.34, 0.68, 0.9), bias=bias, dirs=dirs)


def tn(px, pts, d, only_slot=None):
    """Re-tone existing pixels (keep slot)."""
    for p in pts:
        t = px.get(p)
        if t and t[0] != 'x' and (only_slot is None or t[0] == only_slot):
            px[p] = t[0] + d
    return px


def dn(px, pts, n=1):
    for p in pts:
        t = px.get(p)
        if t and t[0] != 'x':
            d = t[1]
            for _ in range(n):
                d = _DN[d]
            px[p] = t[0] + d
    return px


def up(px, pts, n=1):
    for p in pts:
        t = px.get(p)
        if t and t[0] != 'x':
            d = t[1]
            for _ in range(n):
                d = _UP[d]
            px[p] = t[0] + d
    return px


def put(px, pts, tok, only=None):
    for p in pts:
        if only is None or p in only:
            px[p] = tok
    return px


def reslot(px, pts, slot):
    """Same tones, another slot (a trim, a lining, a stripe)."""
    for p in pts:
        t = px.get(p)
        if t and t[0] != 'x':
            px[p] = slot + t[1]
    return px


def P_(pts):
    """A smooth 1-px path through points (list of (x, y))."""
    return path(pts)


def fold(px, pts, depth=1, lit_side=True):
    """A cloth fold: the crease one tone down, its lit ridge (left of it) one tone up."""
    L = P_(pts)
    if lit_side:
        up(px, {(x - 1, y) for x, y in L if (x - 1, y) not in L and (x - 1, y) in px})
    dn(px, {p for p in L if p in px}, depth)
    return px


def seam(px, pts, d='0'):
    return tn(px, {p for p in P_(pts) if p in px}, d)


def hem_dark(px, R, d='0'):
    """bottom edge pixels of R one tone darker (the hem turns under)."""
    tn(px, {(x, y) for x, y in R if (x, y + 1) not in R and (x, y) in px}, d)
    return px


def top_lit(px, R):
    """top edge of R faces the light."""
    for (x, y) in R:
        if (x, y - 1) not in R and (x, y) in px and px[(x, y)][1] in '10':
            px[(x, y)] = px[(x, y)][0] + ('2' if x < 34 else '1')
    return px


def arm_shadow(px, g, R):
    """The arms cast a soft shadow on the cloth right of them (light from the left)."""
    A = ARMS(g)
    tn(px, {(x, y) for x, y in R if (x - 1, y) in A and (x, y) not in A and y > SHY[g] + 1}, '0')
    return px


def buttons(px, x, ys, slot='a'):
    for y in ys:
        px[(x, y)] = slot + '2'
        px[(x, y + 1)] = slot + '0'
    return px


def stripes(px, R, f, d='down'):
    """Pattern by a predicate f(x, y): those pixels one tone down (or reslot if d is a slot letter)."""
    pts = {p for p in R if f(*p) and p in px}
    if d == 'down':
        dn(px, pts)
    elif d == 'up':
        up(px, pts)
    else:
        reslot(px, pts, d)
    return px


def plaid(px, R, sx=5, sy=5, slot2='u'):
    """Tartan / flannel: bands one tone down both ways, crossings two down, a thin accent line in slot2."""
    for (x, y) in R:
        if (x, y) not in px:
            continue
        a, b = (x % sx) < 2, (y % sy) < 2
        if a and b:
            dn(px, [(x, y)], 2)
        elif a or b:
            dn(px, [(x, y)])
        if x % (sx * 2) == sx * 2 - 1 and not b:
            reslot(px, [(x, y)], slot2)
    return px


def fur(px, S, slot, seed, sp=3.0, r=1.6):
    """Clustered tufts on a lit mass (like K.curls, any slot): each clump a lit cap upper left, a shadow lower right."""
    rg = K.rnd(seed)
    S = set(S)
    if not S:
        return px
    xs, ys = [x for x, _ in S], [y for _, y in S]
    C, row, y = [], 0, min(ys) + sp / 2
    while y < max(ys) + sp:
        x = min(xs) + (sp / 2 if row % 2 else 0)
        while x < max(xs) + sp:
            C.append((x + rg.uniform(-0.8, 0.8), y + rg.uniform(-0.8, 0.8)))
            x += sp
        y += sp * 0.86
        row += 1
    base = lit(S, slot, dirs=SPHERE)
    for (x, y) in S:
        cx, cy = min(C, key=lambda c: (c[0] - x - .5) ** 2 + (c[1] - y - .5) ** 2)
        vx, vy = (x + .5 - cx) / r, (y + .5 - cy) / r
        dd, q = -0.6 * vx - 0.8 * vy, math.hypot(vx, vy)
        t = base[(x, y)][1]
        if dd > 0.3 and q < 1.0:
            t = _UP[t]
        elif dd < -0.3 and q > 0.75:
            t = _DN[t]
        base[(x, y)] = slot + t
    # ragged lower edge: every other bottom pixel hangs one lower
    for (x, y) in list(S):
        if (x, y + 1) not in S and x % 3 == 0:
            base[(x, y + 1)] = slot + '0'
    px.update(clean(base, 1))
    return px


def embroider(px, pts, slot='a'):
    """A thin metallic thread line: lit pixels left/top, base elsewhere."""
    L = P_(pts)
    for (x, y) in L:
        if (x, y) in px:
            px[(x, y)] = slot + ('2' if (x - 1, y) not in L and (x, y - 1) not in L else '1')
    return px


def blossom(px, branch, twig, flowers, slot='a', petal='l'):
    """A plum-blossom sprig: a dark branch, a twig, five-petal flowers (petal slot, lit upper-left, a gold heart)."""
    for pts in (branch, twig):
        for p in path(pts):
            if p in px:
                px[p] = 'w0'
    for (cx, cy) in flowers:
        for (dx, dy), d in (((0, -1), '2'), ((-1, 0), '2'), ((1, 0), '1'), ((0, 1), '0')):
            if (cx + dx, cy + dy) in px:
                px[(cx + dx, cy + dy)] = petal + d
        if (cx, cy) in px:
            px[(cx, cy)] = slot + '2'
    return px


def crest(px, cx, cy, slot='u'):
    """a mon: a small disc (4x4) in the 2nd cloth, lit upper left, a dark centre dot."""
    for (x, y) in ell(cx + 1, cy + 1, 1.9, 1.9):
        if (x, y) in px:
            px[(x, y)] = slot + ('2' if (x - cx) + (y - cy) < 1 else '1' if (x - cx) + (y - cy) < 3 else '0')
    if (cx, cy) in px:
        px[(cx + 1 if (cx + 1, cy + 1) in px else cx, cy + 1)] = slot + '3'
    return px


def cloud(px, cx, cy, slot='a'):
    """a tiny auspicious-cloud scroll (5x3)."""
    pts = [(cx - 2, cy), (cx - 1, cy - 1), (cx, cy - 1), (cx + 1, cy), (cx, cy), (cx + 2, cy + 1), (cx - 2, cy + 1), (cx + 1, cy + 1)]
    for p in pts:
        if p in px:
            px[p] = slot + ('2' if p[1] < cy else '0' if p[1] > cy else '1')
    return px


# ================================================================================================ necklines
def neck_cut(g, kind):
    """Pixels a neckline removes from a top (continuous coords, axis x=32)."""
    nk = {'f': (27, 36), 'm': (26, 37)}[g]
    hi = {p for p in grow(T_(g), 2) if p[1] < 39}
    if kind == 'crew':
        return hi | ell(32, 38.6, 5.4, 2.4)
    if kind == 'high':                      # a band collar / mandarin: cloth up the neck to y36
        return {p for p in hi if p[1] < 36 or not (nk[0] <= p[0] <= nk[1])}
    if kind == 'turtle':
        return {p for p in hi if p[1] < 35 or not (nk[0] - 1 <= p[0] <= nk[1] + 1)}
    if kind == 'v':
        return hi | poly([(26.4, 37), (37.6, 37), (32, 47.5)])
    if kind == 'deepv':
        return hi | poly([(25.4, 37), (38.6, 37), (32, 54)])
    if kind == 'scoop':
        return hi | ell(32, 39.2, 8.0, 5.2)
    if kind == 'sweet':                     # sweetheart / low square bodice
        return hi | poly([(23, 37), (41, 37), (41, 45.6), (36, 46.2), (32, 47.6), (28, 46.2), (23, 45.6)])
    if kind == 'square':
        return hi | poly([(25, 37), (39, 37), (39, 45), (25, 45)])
    if kind == 'boat':
        return hi | ell(32, 39.6, 11.5, 2.0)
    if kind == 'off':                       # off the shoulder / strapless: cloth from the bust line
        y = 47 if g == 'f' else 46
        return {p for p in grow(T_(g), 2) if p[1] < y} | ell(32, y, 3.0, 1.2)
    if kind == 'cross':                     # wrapped robe: the left lapel over the right, a deep overlap
        return hi | poly([(27.0, 37), (37.0, 37), (35.2, 41), (30.0, 49.5), (28.6, 44)])
    if kind == 'none':
        return set()
    raise KeyError(kind)


# ================================================================================================ the cutters
def top(g, slot='t', neck='crew', hem=66, fit=1, flare=0.0, open_=0, lapel=0, bias=0.0, drop=0):
    """A top / bodice / coat body. hem = last row; below the hips (hem > 70) it becomes a coat skirt that flares by
    `flare` px a side at the hem; open_ = a front opening (px half-width) showing the 2nd cloth (u) under it."""
    T = T_(g)
    R = grow(T, fit) if fit else set(T)
    R = {p for p in R if p[1] <= min(hem, 72)}
    if hem > 70:                            # the skirt of a coat / tunic: from the hips, flaring to the hem
        e = ext(T, 68)
        x0 = e[0] - fit
        sk = poly([(x0 + 0.5, 64), (32, 64), (32, hem + 1), (x0 - flare, hem + 1), (x0 - flare * 0.4, 72)])
        R |= both(sk)
    R -= neck_cut(g, neck)
    R -= {p for p in ARMS(g) if p[1] >= SHY[g] + 2}
    if drop:                                # a dropped shoulder: lose the top rows over the arms
        R -= {p for p in R if p[1] < SHY[g] + 1 and abs(p[0] + .5 - 32) > 12}
    px = lit(R, slot, bias=bias)
    top_lit(px, R)
    arm_shadow(px, g, R)
    hem_dark(px, R)
    if g == 'f':                            # the bust: a soft under-curve and a lit top on each side
        for s in (1, -1):
            fx = lambda x: x if s == 1 else X(x)
            dn(px, {(fx(x), y) for x, y in P_([(21, 53), (24, 55), (28, 55), (30, 53)]) if (fx(x), y) in R})
            up(px, {(fx(x), y) for x, y in P_([(22, 47), (25, 46), (28, 47)]) if (fx(x), y) in R and s == 1})
    else:
        for x, y in P_([(19, 52), (24, 54), (29, 53)]):
            if (x, y) in R:
                dn(px, [(x, y)])
    if open_:
        cut = {p for p in R if abs(p[0] + .5 - 32) < open_ and p[1] > 38}
        for p in cut:
            px[p] = 'u' + px[p][1]
    return px, R


def sleeve_cut(g, y1, fit=1, y0=None, flare=0.0):
    """One sleeve (the left arm; mirror for the right). y1 = last row; flare = px wider at the hem (bell)."""
    A = ARM(g)
    R = grow(A, fit)
    R = {p for p in R if p[1] <= y1 and (y0 is None or p[1] >= y0)}
    if flare:
        e0 = ext(A, ELBOW[g] - 4)
        e1 = ext(grow(A, 1), min(y1, WRIST[g]))
        yt = ELBOW[g] - 6
        R |= poly([(e0[0] - 0.5, yt), (e0[1] + 1.5, yt), (e1[1] + 1.5 + flare * 0.3, y1 + 1), (e1[0] - flare, y1 + 1)])
    return R


def sleeves(g, y1, slot='t', fit=1, flare=0.0, cuff=0, cuff_slot=None, y0=None, bias=0.0, inner='u'):
    """Both sleeves, lit each as its own cylinder; cuff = rows of band at the hem; a flared sleeve shows its lining."""
    out = {}
    L = sleeve_cut(g, y1, fit, y0, flare)
    for side in ('L', 'R'):
        S = L if side == 'L' else mirror(L)
        px = lit(S, slot, bias=bias)
        top_lit(px, S)
        hem_dark(px, S)
        e = {p for p in S if p[1] > y1 - cuff}
        if cuff:
            reslot(px, e, cuff_slot or slot)
            tn(px, {p for p in e if p[1] == y1 - cuff + 1}, '2')
        if flare > 1:                       # the bell's mouth: lining seen inside the lower edge
            for (x, y) in S:
                if y == y1 and (x - 1, y) in S and (x + 1, y) in S:
                    px[(x, y)] = inner + '3'
        out.update(px)
    return out


def legs_cut(g, hem=ANKLE, fit=1, waist=None, flare=0.0):
    w = WAIST[g] if waist is None else waist
    R = {p for p in grow(T_(g), fit) if p[1] >= w} | {p for p in grow(LEGS(g), fit) if p[1] <= hem}
    if flare:
        for s in (0, 1):
            e = ext(_SH[g]['leg'], min(hem - 1, ANKLE))
            pg = poly([(e[0] - 0.5, KNEE), (e[1] + 1.5, KNEE), (e[1] + 1.6 + flare * 0.3, hem + 1), (e[0] - flare, hem + 1)])
            R |= pg if s == 0 else mirror(pg)
    R = {p for p in R if p[1] <= hem} - HANDS(g) - {p for p in ARMS(g) if p[1] > 60}
    return R


def pants(g, hem=ANKLE, slot='b', fit=1, waist=None, flare=0.0, band=True, fly=True, crease=False, bias=0.0):
    R = legs_cut(g, hem, fit, waist, flare)
    px = lit(R, slot, bias=bias)
    w = WAIST[g] if waist is None else waist
    top_lit(px, R)
    hem_dark(px, R)
    for y in range(CROTCH - 1, hem + 1):    # the inseam
        for x in (31, 32):
            if (x, y) in px:
                px[(x, y)] = slot + ('3' if x == 32 or y < CROTCH + 2 else '0')
    if fly:
        seam(px, [(32, w + 3), (32, CROTCH - 1)])
        dn(px, {(33, y) for y in range(w + 3, CROTCH - 2)})
    if band:
        tn(px, {p for p in R if p[1] == w + 1}, '0')
    if crease:                              # a crease down each leg front, lit on its left
        for s in (1, -1):
            xx = 25 if s == 1 else 38
            for y in range(CROTCH + 3, hem - 1):
                if (xx, y) in px:
                    px[(xx, y)] = slot + ('2' if s == 1 else '0')
    if hem > KNEE + 3:                      # a soft drape fold over each knee, lit on its upper side
        for s in (1, -1):
            f = (lambda x: x) if s == 1 else X
            dn(px, {(f(x), y) for x, y in P_([(23, KNEE - 1), (26, KNEE + 1)]) if (f(x), y) in R})
            up(px, {(f(x), y - 1) for x, y in P_([(23, KNEE - 1), (26, KNEE + 1)]) if (f(x), y - 1) in R and s == 1})
    return px, R


def skirt_cut(g, hem, flare, waist=None, wave=0.0, slit=0):
    w = WAIST[g] if waist is None else waist
    T = T_(g)
    eh = ext(grow(T, 1), HIPY[g])
    ew = ext(grow(T, 1), w)
    xh = eh[0] - flare * 0.15
    pts = [(32, w), (ew[0], w), (eh[0] - 0.4, HIPY[g] - 2), (xh - flare * 0.5, (HIPY[g] + hem) / 2), (eh[0] - flare, hem + 1)]
    if wave:
        n = 7
        x_hem0 = eh[0] - flare
        for i in range(1, n + 1):
            xx = x_hem0 + (32 - x_hem0) * i / n
            pts.append((xx, hem + 1 + (wave if i % 2 else 0)))
    else:
        pts.append((32, hem + 1))
    L = poly(pts)
    R = both(L) - HANDS(g) - {p for p in ARMS(g) if p[1] > 60}
    if slit:
        R -= {(x, y) for x in range(38, 41) for y in range(hem - slit, hem + 2)} - set()
    return R


def skirt(g, hem, flare=3.0, slot='b', waist=None, nfold=4, band=True, wave=0.0, slit=0, bias=0.0):
    R = skirt_cut(g, hem, flare, waist, wave, slit)
    px = cyl(R, slot, (0.0, 0.11, 0.6, 0.93), bias)            # a narrower lit band: wide skirts read as one form
    top_lit(px, R)
    hem_dark(px, R)
    w = WAIST[g] if waist is None else waist
    if band:
        tn(px, {p for p in R if p[1] == w + 1}, '0')
    # fanned folds from the hips to the hem
    eh = ext(R, hem)
    if eh and nfold:
        for i in range(nfold):
            u = (i + 1) / (nfold + 1)
            xh = eh[0] + (eh[1] - eh[0]) * u
            xt = 32 + (xh - 32) * 0.45
            fold(px, [(xt, HIPY[g] - 1), ((xt + xh) / 2, (HIPY[g] + hem) / 2), (xh, hem)])
    return px, R


def foot_cut(g, top=88, fit=1, toe=0.0):
    F = FEET(g)
    R = grow(F, fit) if fit else set(F)
    R = {p for p in R if p[1] <= 93}
    shaft = {p for p in grow(LEGS(g), fit) if top <= p[1] <= 89}
    R |= shaft
    R -= {(x, y) for x in (31, 32) for y in range(top, 94)}    # the legs stay two: no web between the boots
    if toe:
        for s in (1, -1):
            e = ext(_SH[g]['foot'], 92)
            pg = ell(e[0] + 2, 92.4, 3 + toe, 1.6)
            R |= {p for p in (pg if s == 1 else mirror(pg)) if p[1] <= 93}
    return R


def boots(g, top=80, slot='o', fit=1, cuff=0, cuff_slot=None, sole='3', toe=0.0, bias=0.0, laces=0, heel=False):
    R = foot_cut(g, top, fit, toe)
    px = {}
    for s in (0, 1):
        S = {p for p in R if (p[0] < 32) == (s == 0)}
        px.update(lit(S, slot, bias=bias))
    top_lit(px, R)
    for (x, y) in R:
        if y == 93 or (x, y + 1) not in R and y >= 91:
            px[(x, y)] = slot + sole
    # the instep crease where shaft meets foot
    for s in (1, -1):
        fx = (lambda x: x) if s == 1 else X
        fold(px, [(fx(23), 89), (fx(26), 90), (fx(28), 89)] if s == 1 else [(fx(28), 89), (fx(26), 90), (fx(23), 89)])
    if cuff:
        e = {p for p in R if top <= p[1] < top + cuff}
        reslot(px, e, cuff_slot or slot)
        tn(px, {p for p in e if p[1] == top}, '2')
        tn(px, {p for p in e if p[1] == top + cuff - 1}, '0')
    if laces:
        for s in (1, -1):
            xs = (25, 26, 27) if s == 1 else (36, 37, 38)
            for y in range(max(top + 1, 84), 91, 2):
                for x in xs:
                    if (x, y) in px:
                        px[(x, y)] = 'a1' if x == xs[1] else slot + '0'
    if heel:                                # a raised heel: the sole lifts at the back, toe points
        for s in (1, -1):
            for p in ((24, 93), (25, 93), (23, 93)):
                q = p if s == 1 else (X(p[0]), p[1])
                px.pop(q, None)
    return px, R


# ================================================================================================ registry
def legacy(layer, name):
    try:
        import rig_small
        p = rig_small.PARTS.get(f'{layer}/{name}')
    except Exception:
        p = None
    if not p:
        return {}
    d = {}
    for k, v in p.items():
        if k.startswith('rows') or k not in K.META:
            continue
        if v in ('', [], None, 0):
            continue
        d[k] = list(v) if isinstance(v, list) else (dict(v) if isinstance(v, dict) else v)
    d['at'] = list(p.get('at') or []) or ['any']
    return d


def part(layer, name, fn, **meta):
    """Register a garment drawn for both bodies: fn(g) -> px (or (px, R)). Legacy word metadata goes underneath."""
    d = legacy(layer, name)
    for k in ('tags', 'roles'):            # words add up: old words + new words
        if k in meta and k in d:
            meta[k] = list(dict.fromkeys(d[k] + list(meta[k])))
    d.update(meta)
    rf, rm = fn('f'), fn('m')
    rf = rf[0] if isinstance(rf, tuple) else rf
    rm = rm[0] if isinstance(rm, tuple) else rm
    rf, rm = K.inside(rf), K.inside(rm)
    if rf == rm:
        K.reg(PARTS, layer, name, rows=rf, **d)
    else:
        K.reg(PARTS, layer, name, rows_f=rf, rows_m=rm, **d)


def merge(*pxs):
    out = {}
    for p in pxs:
        out.update(p[0] if isinstance(p, tuple) else p)
    return out


# ================================================================================================ details (hand-placed)
def band_rows(px, R, y0, y1, slot, lit_top=True):
    """A horizontal band (belt, waistband, sash) re-slotted over R between rows y0..y1, with its own light."""
    B = {p for p in R if y0 <= p[1] <= y1}
    sub = lit(B, slot)
    if lit_top:
        tn(sub, {p for p in B if p[1] == y0 and sub[p][1] in '10'}, '2')
    tn(sub, {p for p in B if p[1] == y1}, '0')
    px.update(sub)
    return B


def belt(px, R, y, slot='w', buckle='m', h=2, bx=32):
    B = band_rows(px, R, y, y + h - 1, slot)
    if buckle:
        for yy in range(y - 1, y + h + 1):
            for xx in (bx - 2, bx + 1):
                px[(xx, yy)] = buckle + ('2' if xx < bx else '0')
            if yy in (y - 1, y + h):
                for xx in (bx - 1, bx):
                    px[(xx, yy)] = buckle + ('2' if yy == y - 1 else '0')
    return B


def sash(px, R, y, slot='y', h=4, knot=True, tails=8, side=-1):
    """A wide sash with a knot and two hanging tails (side -1 = screen left)."""
    band_rows(px, R, y, y + h - 1, slot)
    if knot:
        kx = 32 + side * 6
        px.update(lit(ell(kx, y + h / 2, 2.2, 2.0), slot, dirs=SPHERE))
        for dx in (-1.2, 1.4):
            T = stroke([(kx + dx * 0.4, y + h), (kx + dx, y + h + tails * 0.5), (kx + dx * 1.3, y + h + tails)], 1.2, 0.9)
            px.update(lit(T, slot))
    return px


def placket(px, R, x0=32, y0=40, y1=66, slot='a', every=4, d='0', btn=True):
    """The front edge: a seam line, buttons every few rows."""
    seam(px, [(x0, y0), (x0, y1)], d)
    if btn:
        for y in range(y0 + 2, y1 - 1, every):
            if (x0 - 1, y) in R:
                px[(x0 - 1, y)] = slot + '2'
                px[(x0 - 1, y + 1)] = slot + '0'
    return px


def shirt_collar(px, g, slot='t', spread=0):
    """A turned-down collar: two lit points either side of the throat, the band behind the neck."""
    for s in (1, -1):
        f = (lambda x: x) if s == 1 else X
        pts = [(26 - spread, 37), (27 - spread, 37), (28, 37), (29, 37), (30, 37), (31, 37), (27 - spread, 38), (28, 38),
               (29, 38), (30, 38), (31, 38), (28, 39), (29, 39), (30, 39), (31, 39), (29, 40), (30, 40), (30, 41)]
        for (x, y) in pts:
            d = '2' if s == 1 and (x < 29 or y == 37) else ('1' if s == 1 else '0')
            px[(f(x), y)] = slot + d
        px[(f(31), 40)] = slot + '3'
    for x in range(28, 36):
        px[(x, 36)] = slot + '0'
    return px


def lapels(px, R, g, slot, y_bot=50, w=3, notch=True, peak=False):
    """Lapels folded back along the V opening of R (rows 38..y_bot): the left one faces the light, the right one is
    in half shade; a dark roll line on their outer side, a notch where collar meets lapel."""
    for y in range(37, y_bot + 1):
        xs = [x for x, yy in R if yy == y and x < 32]
        if not xs:
            continue
        e = max(xs)                          # the V's edge on the left
        ww = w if y < y_bot - 2 else max(1, w - (y - y_bot + 3))
        for k in range(ww):
            for (x, d) in ((e - k, '2' if k < ww - 1 else '1'), (X(e - k), '1' if k < ww - 1 else '0')):
                if (x, y) in R:
                    px[(x, y)] = slot + d
        for x in (e - ww, X(e - ww)):
            if (x, y) in R:
                px[(x, y)] = slot + '3'
    if notch:
        for y in (42, 43):
            xs = [x for x, yy in R if yy == y and x < 32]
            if xs:
                e = max(xs)
                for x in (e - 1, X(e - 1)):
                    px[(x, y + (1 if peak and x > 32 else 0))] = slot + '3'
    return px


def v_front(px, R, slot, y0, y1, xs0=26.5, xs1=32.0, collar=True):
    """The shirt seen in a jacket's V: its own light, a collar at the throat."""
    pts = poly([(xs0, y0), (2 * 32 - xs0, y0), (xs1 + 0.01, y1)]) - R
    pts = {p for p in pts if p[1] >= 37}
    sub = lit(pts, slot)
    px.update(sub)
    if collar:
        for s in (1, -1):
            f = (lambda x: x) if s == 1 else X
            for (x, y) in ((29, 37), (30, 37), (30, 38), (31, 38), (31, 39)):
                if (f(x), y) in pts:
                    px[(f(x), y)] = slot + ('4' if s == 1 else '1')
    return pts


def tie(px, y0, y1, slot='y', w=1.6):
    T = stroke([(32, y0), (32, y1 - 3)], w * 0.6, w) | poly([(32 - w - 0.4, y1 - 3), (32 + w + 0.4, y1 - 3), (32, y1 + 1)])
    sub = lit(T, slot)
    for x in (31, 32):
        sub[(x, y0)] = slot + ('2' if x == 31 else '1')
        sub[(x, y0 + 1)] = slot + '0'
    px.update(sub)
    return px


def pocket(px, x0, y0, w=4, h=3, slot=None, flap=True):
    for x in range(x0, x0 + w):
        for y in range(y0, y0 + h):
            if (x, y) in px:
                t = px[(x, y)]
                if y == y0 and flap:
                    px[(x, y)] = (slot or t[0]) + '2'
                elif y == y0 + 1 and flap:
                    px[(x, y)] = (slot or t[0]) + '0'
                elif x in (x0, x0 + w - 1) or y == y0 + h - 1:
                    px[(x, y)] = (slot or t[0]) + '0'
    return px


def hem_trim(px, R, slot='a', rows=1, which='bottom'):
    if which == 'bottom':
        E = {(x, y) for x, y in R if any((x, y + k) not in R for k in range(1, rows + 1))}
    elif which == 'front':
        E = {(x, y) for x, y in R if abs(x + .5 - 32) < rows + 0.6}
    else:
        E = {(x, y) for x, y in R if any((x, y - k) not in R for k in range(1, rows + 1)) and abs(x + .5 - 32) < 9}
    reslot(px, E, slot)
    return E


def front_line(px, R, x=32, y0=39, y1=93, d='3'):
    seam(px, [(x, y0), (x, y1)], d)
    up(px, {(x - 1, y) for y in range(y0, y1 + 1) if (x - 1, y) in R})
    return px


def zipper(px, R, y0, y1, slot='m'):
    for y in range(y0, y1 + 1):
        if (32, y) in R:
            px[(32, y)] = slot + ('2' if y % 2 else '0')
            if (31, y) in px:
                px[(31, y)] = px[(31, y)][0] + '0'
    return px


def cross_collar(px, g, slot='u', w=2.4, y_end=50):
    """The crossed collar of a robe (hanfu / kimono / gi): the wearer's left over right, a broad band."""
    A = stroke([(37.5, 36.5), (34.5, 42), (30.0, 49.0), (27.5, y_end)], w * 0.5, w * 0.5)
    B = stroke([(26.5, 36.5), (29.0, 41.0), (31.5, 45.5)], w * 0.5, w * 0.5)
    px.update(lit(B, slot, bias=0.15))
    px.update(lit(A, slot))
    for (x, y) in path([(37.5 + w * 0.5, 37), (34.5 + w * 0.5, 42.5), (30.0 + w * 0.5, 49.5)]):
        if (x, y) in px and (x, y) not in A:
            px[(x, y)] = px[(x, y)][0] + '3'                         # the overlap's shadow
    return A | B


def hood_back(g, slot='t'):
    """A hood lying down round the neck and over the shoulders (behind the head)."""
    S = poly([(19, 40), (22, 36.5), (27, 35), (37, 35), (42, 36.5), (45, 40), (40, 40.5), (32, 41.5), (24, 40.5)])
    sub = lit(S, slot, dirs=SLAB)
    for x in range(26, 38):
        if (x, 40) in sub:
            sub[(x, 40)] = slot + '3'
    return sub


def stripe_rows(px, R, every=4, h=1, slot=None, y0=0):
    for (x, y) in R:
        if (y - y0) % every < h and (x, y) in px:
            if slot:
                px[(x, y)] = slot + px[(x, y)][1]
            else:
                dn(px, [(x, y)], 2)
    return px


def knit(px, R, every=2):
    """Rib-knit: faint vertical ribs (every other column one tone down on the lit and base tones only)."""
    for (x, y) in R:
        if x % every == 0 and (x, y) in px and px[(x, y)][1] in '21':
            dn(px, [(x, y)])
    return px


def fringe_edge(px, R, slot, n=3, step=2):
    """Leather fringe hanging from the bottom edge of R."""
    for (x, y) in list(R):
        if (x, y + 1) not in R and x % step == 0:
            for k in range(1, n + 1):
                px[(x, y + k)] = slot + ('1' if k < n else '0')
    return px


def chain_mail(px, R, slot='m'):
    """Rings: a regular staggered grid of lit ring tops and dark ring gaps over the metal light."""
    for (x, y) in R:
        if (x, y) in px:
            t = px[(x, y)][1]
            if (x + (y // 2) % 2) % 2 == 0 and y % 2 == 0:
                px[(x, y)] = slot + _UP[t]
            elif y % 2 == 1 and x % 2 == 0:
                px[(x, y)] = slot + _DN[t]
    return px


def plates(px, R, slot='m', step=4, y0=44, y1=70):
    """Horizontal lames: each plate lit at its top, a dark gap at its bottom."""
    for (x, y) in R:
        if y0 <= y <= y1 and (x, y) in px:
            k = (y - y0) % step
            if k == 0:
                px[(x, y)] = slot + _UP[px[(x, y)][1]]
            elif k == step - 1:
                px[(x, y)] = slot + '3'
    return px


def scales(px, R, slot='m', w=4, h=3):
    """Lamellar / scale rows: small plates in staggered rows, each lit upper left, laced at the bottom."""
    for (x, y) in R:
        if (x, y) not in px:
            continue
        row = y // h
        xx = (x + (w // 2 if row % 2 else 0)) % w
        yy = y % h
        t = px[(x, y)][1]
        if yy == h - 1 or xx == w - 1:
            px[(x, y)] = slot + _DN[t]
        elif yy == 0 and xx == 0:
            px[(x, y)] = slot + _UP[t]
    return px


def studs(px, R, every=4, slot='m'):
    for (x, y) in R:
        if (x % every == 1) and (y % every == 1) and (x, y) in px and (x, y + 1) in R:
            px[(x, y)] = slot + '4'
            px[(x, y + 1)] = slot + '0'
    return px


def apron_shape(g, y0, y1, half=8.5, bib=False):
    S = poly([(32 - half, y0), (32 + half, y0), (32 + half + 1.5, y1 + 1), (32 - half - 1.5, y1 + 1)])
    if bib:
        S |= poly([(26, 44), (38, 44), (38.6, y0 + 1), (25.4, y0 + 1)])
    return S


def neckband(px, R, slot=None, d='0'):
    """the rim of a neckline: one row darker (the cloth turns in)."""
    E = {(x, y) for x, y in R if (x, y - 1) not in R and 36 <= y <= 56 and abs(x + .5 - 32) < 12}
    for p in E:
        if p in px:
            px[p] = (slot or px[p][0]) + d
    return E


def on(px, R, sub):
    """lay sub over px, clipped to R."""
    for p, t in sub.items():
        if p in R:
            px[p] = t
    return px


# ================================================================================================ CATALOGUE

# ---------------------------------------------------------------------------------------------- tops: basics, modern
def _shirt(g):
    px, R = top(g, neck='v', hem=67)
    shirt_collar(px, g)
    placket(px, R, 32, 44, 66, slot='t', every=5)
    pocket(px, 23, 47, 4, 4) if g == 'm' else None
    fold(px, [(23, 60), (26, 63)])
    fold(px, [(41, 58), (38, 62)])
    return px


part('torso', 'shirt', _shirt, tags=['shirt', 'buttoned', 'collared'])


def _tee(g):
    px, R = top(g, neck='crew', hem=67)
    neckband(px, R)
    fold(px, [(22, 61), (25, 64)])
    fold(px, [(42, 59), (39, 63)])
    return px


part('torso', 'tee', _tee, tags=['tshirt', 't-shirt'])


def _tank(g):
    px, R = top(g, neck='scoop', hem=67, drop=1)
    S = {p for p in R if abs(p[0] + .5 - 32) > (9.5 if g == 'f' else 11.0) and p[1] < 52}   # wide armholes
    for p in S:
        px.pop(p, None)
    R -= S
    neckband(px, R)
    fold(px, [(41, 58), (38, 63)])
    return px


part('torso', 'tank', _tank, tags=['tank', 'tanktop', 'vest', 'sleeveless'])


def _vest(g):
    px, R = top(g, neck='deepv', hem=65)
    u = v_front(px, R, 'u', 38, 56, 26.0)
    shirt_collar(px, g, 'u')
    for (x, y) in u:
        if x in (31, 32) and y > 40:
            px[(x, y)] = 'u0'
    placket(px, R, 32, 55, 65, slot='a', every=3)
    for s in (1, -1):                       # the waistcoat's pointed front hem
        f = (lambda x: x) if s == 1 else X
        for k in range(3):
            q = (f(31 - k), 66 + (2 - k) // 1 - 1)
            px[q] = 't0'
    pocket(px, 22, 58, 4, 2, flap=True)
    pocket(px, 38, 58, 4, 2, flap=True)
    return px


part('torso', 'vest', _vest, tags=['vest', 'waistcoat'])


def _coat(g):
    px, R = top(g, neck='v', hem=82, flare=3)
    v_front(px, R, 'u', 38, 50, 27.0)
    lapels(px, R, g, 't', 50)
    front_line(px, R, 32, 50, 82)
    buttons(px, 30, (52, 57, 62))
    pocket(px, 21, 66, 5, 3)
    pocket(px, 38, 66, 5, 3)
    fold(px, [(24, 72), (22, 81)])
    fold(px, [(40, 72), (42, 81)])
    return px


part('torso', 'coat', _coat, tags=['coat', 'overcoat', 'greatcoat'])


def _suit(g):
    px, R = top(g, neck='deepv', hem=70, flare=1)
    v_front(px, R, 'u', 38, 54, 26.5)
    if g == 'm':
        tie(px, 38, 53)
    else:
        for (x, y) in poly([(29, 38), (35, 38), (32, 47)]):
            px[(x, y)] = 's1'               # her suit: an open collar, the throat bare
    lapels(px, R, g, 't', 54)
    front_line(px, R, 32, 54, 70)
    buttons(px, 30, (57, 62))
    pocket(px, 21, 63, 5, 2)
    pocket(px, 38, 63, 5, 2)
    pocket(px, 37, 47, 4, 2) if g == 'm' else None
    return px


part('torso', 'suit', _suit, tags=['suit', 'business', 'formal'])


def _jacket_open(g):
    px, R = top(g, neck='v', hem=68, open_=4)
    neckband(px, {p for p in R if abs(p[0] + .5 - 32) < 4})
    for s in (1, -1):
        f = (lambda x: x) if s == 1 else X
        for y in range(39, 69):
            q = (f(28), y)
            if q in R:
                px[q] = 't2' if s == 1 else 't0'
            q = (f(29), y)
            if q in R:
                px[q] = 't3'
    pocket(px, 21, 61, 4, 3)
    pocket(px, 39, 61, 4, 3)
    return px


part('torso', 'jacket_open', _jacket_open, tags=['jacket', 'open'])


def _hoodie(g):
    px, R = top(g, neck='crew', hem=68)
    px.update(hood_back(g))
    for x in (29, 34):                       # drawstrings
        for y in range(41, 49):
            px[(x, y)] = 'u1' if y < 48 else 'u0'
    pk = poly([(23, 58), (41, 58), (43, 67), (21, 67)])      # kangaroo pocket
    for (x, y) in pk:
        if (x, y) in px and ((x, y - 1) not in pk or (x - 1, y) not in pk or (x + 1, y) not in pk):
            px[(x, y)] = 't0'
    band_rows(px, R, 66, 68, 't')
    return px


part('torso', 'hoodie', _hoodie, tags=['hoodie', 'hooded', 'sweatshirt'])


def _sweater(g):
    px, R = top(g, neck='crew', hem=68, fit=2)
    knit(px, R)
    band_rows(px, R, 66, 68, 't')
    neckband(px, R)
    return px


part('torso', 'sweater', _sweater, tags=['sweater', 'jumper', 'pullover', 'knit'])


def _turtleneck(g):
    px, R = top(g, neck='turtle', hem=67)
    knit(px, R)
    for y in (37, 38):
        tn(px, {p for p in R if p[1] == y}, '1' if y == 37 else '0')
    return px


part('torso', 'turtleneck', _turtleneck)


def _blouse(g):
    px, R = top(g, neck='v', hem=64, fit=2)
    shirt_collar(px, g, 'u', spread=1)
    for y in range(44, 60, 3):
        buttons(px, 31, (y,), 'u')
    for k, xx in enumerate((24, 27, 37, 40)):
        fold(px, [(xx, 56), (xx + (1 if xx < 32 else -1), 64)])
    return px


part('torso', 'blouse', _blouse, tags=['blouse', 'shirt'])


def _shirt_tie(g):
    px, R = top(g, neck='v', hem=66)
    shirt_collar(px, g)
    tie(px, 38, 56)
    pocket(px, 37, 47, 4, 4)
    fold(px, [(23, 60), (26, 63)])
    return px


part('torso', 'shirt_tie', _shirt_tie, tags=['shirt', 'tie', 'necktie', 'office'])


def _polo(g):
    px, R = top(g, neck='v', hem=67)
    shirt_collar(px, g)
    placket(px, R, 32, 41, 48, slot='t', every=3)
    return px


part('torso', 'polo', _polo)


def _cardigan(g):
    px, R = top(g, neck='deepv', hem=69, fit=2, open_=0)
    v_front(px, R, 'u', 38, 54, 26.0)
    knit(px, R)
    neckband(px, R)
    for y in range(55, 68, 3):
        buttons(px, 31, (y,))
    seam(px, [(32, 54), (32, 69)])
    pocket(px, 22, 62, 4, 3, flap=False)
    pocket(px, 38, 62, 4, 3, flap=False)
    return px


part('torso', 'cardigan', _cardigan)


def _apron(g):
    px, R = top(g, neck='crew', hem=65, slot='u')
    A = apron_shape(g, 54, 78, 9.0, bib=True)
    sub = lit(A, 't')
    px.update(sub)
    for s in (1, -1):                        # straps over the shoulders
        f = (lambda x: x) if s == 1 else X
        for (x, y) in path([(26, 44), (25, 40), (24, 38)]):
            px[(f(x), y)] = 't1' if s == 1 else 't0'
    band_rows(px, A | R, 57, 58, 't')
    pocket(px, 27, 64, 10, 5, flap=False)
    hem_dark(px, A)
    return px


part('torso', 'apron', _apron, tags=['apron', 'smock'])


def _overalls(g):
    px, R = top(g, neck='crew', hem=66, slot='u')
    bib = poly([(25, 47), (39, 47), (40, 66), (24, 66)])
    px.update(lit(bib, 't'))
    for s in (1, -1):
        f = (lambda x: x) if s == 1 else X
        for (x, y) in path([(26, 47), (25, 42), (24, 38)]):
            for q in ((f(x), y), (f(x + 1), y)):
                px[q] = 't1' if s == 1 else 't0'
        px[(f(26), 48)] = 'm2'
        px[(f(26), 49)] = 'm0'
    pocket(px, 28, 51, 8, 5, flap=False)
    return px


part('torso', 'overalls', _overalls, tags=['overalls', 'dungarees', 'bib'])


def _rags(g):
    px, R = top(g, neck='scoop', hem=68)
    rg = K.rnd(7)
    for (x, y) in list(R):                   # torn hem: notches hang unevenly
        if (x, y + 1) not in R and rg.random() < 0.35:
            px.pop((x, y), None)
            px.pop((x, y - 1), None)
    for c in ((24, 55), (38, 49), (29, 62)):             # patches
        for (x, y) in poly([(c[0], c[1]), (c[0] + 4, c[1]), (c[0] + 4, c[1] + 3), (c[0], c[1] + 3)]):
            if (x, y) in px:
                px[(x, y)] = 'u' + px[(x, y)][1]
    fold(px, [(22, 52), (27, 58)])
    fold(px, [(40, 54), (36, 64)])
    return px


part('torso', 'rags', _rags, tags=['rags', 'ragged', 'tattered', 'patched'])


def _tunic(g):
    px, R = top(g, neck='v', hem=74, flare=2)
    for (x, y) in path([(29, 38), (32, 46), (35, 38)]):
        if (x, y) in px:
            px[(x, y)] = 'a1'
    for y in (41, 43, 45):                   # the lacing
        px[(31, y)] = 'w1'
        px[(32, y)] = 'w0'
    belt(px, R, 62, 'w', 'm')
    hem_trim(px, R, 'a', 1)
    fold(px, [(24, 66), (22, 74)])
    fold(px, [(40, 66), (42, 74)])
    return px


part('torso', 'tunic', _tunic)


def _labcoat(g):
    px, R = top(g, neck='v', hem=84, flare=3)
    v_front(px, R, 'u', 38, 50, 27.0)
    lapels(px, R, g, 't', 50, w=3)
    front_line(px, R, 32, 50, 84)
    buttons(px, 30, (52, 58, 64))
    pocket(px, 37, 46, 4, 3, flap=False)
    pocket(px, 21, 68, 5, 4, flap=False)
    pocket(px, 38, 68, 5, 4, flap=False)
    px[(38, 45)] = 'n1'
    px[(39, 45)] = 'y1'                      # pens in the breast pocket
    return px


part('torso', 'labcoat', _labcoat, tags=['labcoat', 'lab', 'whitecoat'])


def _chef(g):
    px, R = top(g, neck='high', hem=70)
    for y in range(41, 66, 4):               # double row of knotted buttons
        for x in (28, 35):
            px[(x, y)] = 'u1'
            px[(x, y + 1)] = 'u0'
    seam(px, [(37, 38), (37, 66)])
    return px


part('torso', 'chef_coat', _chef, tags=['chef', 'whites', 'cook'])


def _scrubs(g):
    px, R = top(g, neck='v', hem=67, fit=2)
    neckband(px, R)
    pocket(px, 22, 48, 5, 4, flap=False)
    pocket(px, 22, 60, 5, 4, flap=False)
    pocket(px, 38, 60, 5, 4, flap=False)
    return px


part('torso', 'scrubs', _scrubs)


def _coveralls(g):
    px, R = top(g, neck='v', hem=67)
    shirt_collar(px, g)
    zipper(px, R, 41, 67)
    pocket(px, 22, 47, 5, 4)
    pocket(px, 37, 47, 5, 4)
    belt(px, R, 60, 't', None)
    return px


part('torso', 'coveralls', _coveralls)


def _hivis(g):
    px, R = top(g, neck='v', hem=66, slot='y')
    stripe_rows(px, {p for p in R if p[1] in (55, 56, 61, 62)}, 1, 1, 'x')
    for (x, y) in R:
        if y in (55, 61):
            px[(x, y)] = 'x6'
        elif y in (56, 62):
            px[(x, y)] = 'xk'
    for s in (1, -1):
        f = (lambda x: x) if s == 1 else X
        for y in range(40, 55):
            for x in (25, 26):
                if (f(x), y) in R:
                    px[(f(x), y)] = 'x6' if x == 25 else 'xk'
    zipper(px, R, 41, 66)
    return px


part('torso', 'hivis', _hivis, tags=['hivis', 'high-visibility', 'safety', 'reflective'], pal={'y': '#e8e030'})


def _utility_vest(g):
    px, R = top(g, neck='v', hem=67, slot='u')
    shirt_collar(px, g, 'u')
    V = {p for p in R if abs(p[0] + .5 - 32) > 3 and p[1] > 41 and abs(p[0] + .5 - 32) < (12 if g == 'f' else 14)}
    on(px, V, lit(V, 't'))
    for (x0, y0) in ((21, 50), (21, 58), (38, 50), (38, 58)):
        pocket(px, x0, y0, 5, 5)
    return px


part('torso', 'utility_vest', _utility_vest)


def _windbreaker(g):
    px, R = top(g, neck='high', hem=68, fit=2)
    zipper(px, R, 38, 68)
    for (x, y) in R:                         # a colour-block yoke across the chest
        if 46 <= y <= 49 and (x, y) in px:
            px[(x, y)] = 'u' + px[(x, y)][1]
    band_rows(px, R, 67, 68, 't')
    return px


part('torso', 'windbreaker', _windbreaker)


def _track(g):
    px, R = top(g, neck='high', hem=67)
    zipper(px, R, 38, 67)
    for s in (1, -1):                        # the stripes down the front
        f = (lambda x: x) if s == 1 else X
        for y in range(41, 66):
            if (f(27), y) in R:
                px[(f(27), y)] = 'u2' if s == 1 else 'u1'
    band_rows(px, R, 66, 67, 't')
    return px


part('torso', 'track_jacket', _track)


def _jersey(g):
    px, R = top(g, neck='v', hem=68)
    neckband(px, R, 'u')
    for (x, y) in poly([(28, 49), (36, 49), (36, 58), (28, 58)]):     # a big number
        if (x in (28, 29, 35, 36) or y in (49, 50, 53, 57, 58)) and (x, y) in px and not (x in (35, 36) and 50 < y < 53) and not (x in (28, 29) and 53 < y < 57):
            px[(x, y)] = 'u1' if x < 32 else 'u0'
    return px


part('torso', 'jersey', _jersey, tags=['jersey', 'sports', 'team'])


def _denim(g):
    px, R = top(g, neck='v', hem=67)
    shirt_collar(px, g)
    for (x, y) in R:                         # the yoke seams and top-stitching
        if y == 45 and (x, y) in px:
            px[(x, y)] = 't0'
    placket(px, R, 32, 45, 67, slot='m', every=5)
    pocket(px, 22, 47, 5, 4)
    pocket(px, 37, 47, 5, 4)
    band_rows(px, R, 65, 67, 't')
    return px


part('torso', 'denim_jacket', _denim)


def _leather(g):
    px, R = top(g, neck='v', hem=67, slot='t')
    px.update({p: t for p, t in lit(R, 't', gloss=True).items()})
    for (x, y) in path([(26, 38), (29, 44), (24, 50)]):          # the asymmetric biker lapel + zip
        if (x, y) in R:
            px[(x, y)] = 't3'
    for (x, y) in path([(37, 39), (35, 50), (36, 66)]):
        if (x, y) in R:
            px[(x, y)] = 'm1' if y % 2 else 'm0'
    for (x, y) in path([(22, 56), (27, 52)]):
        px[(x, y)] = 'm2'
    belt(px, R, 64, 't', 'm', 2, bx=26)
    return px


part('torso', 'leather_jacket', _leather, tags=['leather', 'biker', 'motorcycle', 'jacket'])


def _bomber(g):
    px, R = top(g, neck='high', hem=67, fit=2)
    for y in (37, 38):
        reslot(px, {p for p in R if p[1] == y}, 'u')
    zipper(px, R, 39, 64)
    band_rows(px, R, 64, 67, 'u')
    knit(px, {p for p in R if p[1] >= 64})
    pocket(px, 37, 46, 4, 2)
    return px


part('torso', 'bomber', _bomber)


def _flannel(g):
    px, R = top(g, neck='v', hem=68)
    plaid(px, R, 5, 5, 'y')
    shirt_collar(px, g)
    placket(px, R, 32, 44, 68, slot='t', every=5)
    return px


part('torso', 'flannel', _flannel, tags=['flannel', 'plaid', 'checked', 'lumberjack'])


def _puffer(g):
    px, R = top(g, neck='high', hem=68, fit=3)
    sub = {}
    for k in range(6):                       # quilted baffles, each lit as a small pillow
        y0 = 40 + k * 5
        S = {p for p in R if y0 <= p[1] < y0 + 5}
        sub.update(lit(S, 't', dirs=SLAB))
    px.update(sub)
    zipper(px, R, 38, 68)
    return px


part('torso', 'puffer', _puffer)


def _rescue(g):
    px, R = top(g, neck='high', hem=67, fit=2)
    zipper(px, R, 38, 67)
    for (x, y) in R:
        if y in (58, 59):
            px[(x, y)] = 'x6' if y == 58 else 'xk'
    for (x, y) in ((24, 48), (23, 49), (24, 49), (25, 49), (24, 50)):   # a small cross badge
        px[(x, y)] = 'x1'
    return px


part('torso', 'rescue_jacket', _rescue, tags=['rescue', 'paramedic', 'ems', 'jacket'])


def _security(g):
    px, R = top(g, neck='v', hem=66)
    shirt_collar(px, g)
    placket(px, R, 32, 44, 66, slot='t', every=5)
    pocket(px, 22, 47, 5, 4)
    pocket(px, 37, 47, 5, 4)
    for s in (1, -1):                        # epaulettes
        f = (lambda x: x) if s == 1 else X
        for x in range(19, 25):
            px[(f(x), 42 if g == 'f' else 41)] = 't2' if s == 1 else 't1'
    return px


part('torso', 'security', _security)


def _officer(g):
    px, R = top(g, neck='v', hem=67)
    shirt_collar(px, g)
    tie(px, 38, 52, 'b')
    placket(px, R, 32, 52, 67, slot='a', every=4)
    pocket(px, 22, 47, 5, 4)
    pocket(px, 37, 47, 5, 4)
    belt(px, R, 63, 'w', 'm')
    return px


part('torso', 'officer', _officer, tags=['uniform', 'police', 'officer', 'cop'])

# ---------------------------------------------------------------------------------------------- tops: the rest of the 32-kit names
def bodice(g, neck='sweet', hem=None, slot='t', fit=1):
    hem = hem or WAIST[g] + 2
    px, R = top(g, slot=slot, neck=neck, hem=hem, fit=fit)
    neckband(px, R, d='0')
    return px, R


def _dress_bodice(g):
    px, R = bodice(g, 'scoop')
    for (x, y) in path([(26, WAIST[g] - 6), (32, WAIST[g] + 1), (38, WAIST[g] - 6)]):   # princess seams meet at the waist
        if (x, y) in px:
            px[(x, y)] = 't0'
    band_rows(px, R, WAIST[g], WAIST[g] + 1, 'a')
    return px


part('torso', 'dress_bodice', _dress_bodice, tags=['dress', 'frock', 'sundress'])


def _gown_bodice(g):
    px, R = bodice(g, 'off', hem=WAIST[g] + 3)
    for (x, y) in R:                          # a pointed basque waist and a jewelled neckline
        if y >= WAIST[g] + 1 and abs(x + .5 - 32) > 6 - (y - WAIST[g]) * 2:
            px.pop((x, y), None)
    top_e = {(x, y) for x, y in R if (x, y - 1) not in R and (x, y) in px}
    reslot(px, top_e, 'a')
    for (x, y) in top_e:
        if x % 3 == 0:
            px[(x, y)] = 'a4'
    for (x, y) in path([(32, 50), (32, WAIST[g] + 2)]):
        px[(x, y)] = 't3'
    return px


part('torso', 'gown_bodice', _gown_bodice, tags=['gown', 'ballgown', 'dress'])


def _corset(g):
    px, R = top(g, slot='u', neck='scoop', hem=WAIST[g] + 3)
    C = {p for p in R if 47 <= p[1] <= WAIST[g] + 3 and abs(p[0] + .5 - 32) < (11 if g == 'f' else 13) - max(0, p[1] - 56) * 0.4}
    px.update(lit(C, 't', gloss=True))
    for xx in (25, 29, 34, 38):               # boning
        seam(px, [(xx, 49), (xx, WAIST[g] + 2)])
    for y in range(49, WAIST[g] + 2, 2):      # front lacing
        px[(31, y)] = 'a1'
        px[(32, y + 1)] = 'a0'
    hem_dark(px, C)
    return px


part('torso', 'corset', _corset, tags=['corset', 'bodice', 'laced', 'stays'])


def robe_top(g, neck='cross', slot='t', hem=72, collar='u', sash_slot='y', flare=1.5, sash_h=4):
    px, R = top(g, slot=slot, neck=neck, hem=hem, flare=flare, fit=2)
    if neck == 'cross':
        cross_collar(px, g, collar)
    if sash_slot:
        sash(px, R, WAIST[g] - 2, sash_slot, sash_h, knot=False)
    fold(px, [(24, 50), (22, 58)])
    fold(px, [(41, 52), (42, 58)])
    return px, R


part('torso', 'robe_cross', lambda g: robe_top(g)[0], tags=['robe', 'hanfu', 'crossed'])


def _robe_plain(g):
    px, R = robe_top(g, 'v', sash_slot=None)
    for (x, y) in path([(28.5, 38), (32, 46)]) | path([(35.5, 38), (32, 46)]):
        if (x, y) in px:
            px[(x, y)] = 'u1'
    belt(px, R, WAIST[g], 'y', None, 2)
    for (x, y) in path([(31, WAIST[g] + 2), (30, WAIST[g] + 12)]):     # the cord's hanging end
        px[(x, y)] = 'y1'
    return px


part('torso', 'robe_plain', _robe_plain, tags=['robe', 'vestments', 'habit'])


def _kimono(g):
    px, R = robe_top(g, sash_slot='y', sash_h=6)
    for (cx, cy) in ((24, 47), (39, 52), (26, 66), (40, 68), (33, 70)):   # a few round family crests
        crest(px, cx, cy)
    sash(px, R, WAIST[g] + 1, 'a', 1, knot=False)          # the obijime cord
    return px


part('torso', 'kimono', _kimono, tags=['kimono', 'yukata', 'robe', 'obi'])


def _gi(g):
    px, R = robe_top(g, slot='t', collar='t', sash_slot=None, hem=70)
    belt(px, R, WAIST[g] + 1, 'b', None, 2)
    for k, x in enumerate((28, 36)):          # the knotted belt ends
        for y in range(WAIST[g] + 3, WAIST[g] + 9):
            px[(x + (y - WAIST[g]) // 4 * (1 if k else -1), y)] = 'b1' if k == 0 else 'b0'
    return px


part('torso', 'gi', _gi, tags=['gi', 'dogi', 'karategi', 'martial'])


def _armor_plate(g):
    px, R = top(g, slot='m', neck='high', hem=68, fit=2)
    px.update(lit(R, 'm', gloss=True))
    C = ell(32, 50, 12 if g == 'f' else 14, 9)          # the breastplate's rounded chest
    for (x, y) in R:
        if (x, y) in C and y < 56:
            px[(x, y)] = 'm' + _UP[px[(x, y)][1]] if x < 30 else px[(x, y)]
    seam(px, [(32, 40), (32, 58)], '3')
    plates(px, R, 'm', 4, 58, 68)
    for (x, y) in R:
        if (x, y - 1) not in R or y == 57:
            px[(x, y)] = 'a1' if x < 34 else 'a0'
    return px


part('torso', 'armor_plate', _armor_plate, tags=['armor', 'plate', 'breastplate', 'cuirass'])


def _armor_leather(g):
    px, R = top(g, slot='w', neck='crew', hem=68, fit=2)
    for y in (50, 58):
        for (x, yy) in R:
            if yy == y:
                px[(x, y)] = 'w0'
    for (x, y) in R:
        if y in (45, 53, 61) and x % 5 == 2:
            px[(x, y)] = 'm2'
    for s in (1, -1):                         # side buckles
        for y in (52, 60):
            px[(25 if s == 1 else 38, y)] = 'm1'
    return px


part('torso', 'armor_leather', _armor_leather, tags=['armor', 'jerkin', 'leather', 'cuirbouilli'])


def _chainmail(g):
    px, R = top(g, slot='m', neck='crew', hem=72, fit=2, flare=1)
    chain_mail(px, R)
    hem_dark(px, R, '3')
    return px


part('torso', 'chainmail', _chainmail, tags=['armor', 'chainmail', 'mail', 'hauberk'])


def _lamellar(g):
    px, R = top(g, slot='m', neck='crew', hem=70, fit=2)
    px.update(lit(R, 'm', gloss=True))
    scales(px, R, 'm', 4, 3)
    for y in (WAIST[g], WAIST[g] + 1):
        reslot(px, {p for p in R if p[1] == y}, 'y')
    for (x, y) in R:
        if (x, y - 1) not in R:
            px[(x, y)] = 'y1'
    return px


part('torso', 'lamellar', _lamellar, tags=['armor', 'lamellar', 'scale', 'cuirass'])


def _gambeson(g):
    px, R = top(g, slot='t', neck='high', hem=72, fit=3, flare=1)
    for (x, y) in R:                          # quilted vertical channels
        if x % 3 == 0 and (x, y) in px:
            px[(x, y)] = 't' + _DN[px[(x, y)][1]]
        elif x % 3 == 1 and (x, y) in px and px[(x, y)][1] in '01':
            px[(x, y)] = 't' + _UP[px[(x, y)][1]]
    front_line(px, R, 32, 38, 72)
    belt(px, R, WAIST[g] + 1, 'w', 'm')
    return px


part('torso', 'gambeson', _gambeson, tags=['armor', 'gambeson', 'padded', 'aketon'])


def _tabard(g, split=False):
    px, R = top(g, slot='u', neck='crew', hem=66)
    T = poly([(23, 40), (41, 40), (42, 80), (22, 80)]) - neck_cut(g, 'crew')
    sub = lit(T, 't')
    if split:                                 # quartered: one half in the 2nd colour
        for (x, y) in T:
            if (x >= 32) != (y >= 58):
                sub[(x, y)] = 'k' + sub[(x, y)][1]
    hem_trim(sub, T, 'a', 1)
    hem_dark(sub, T)
    px.update(sub)
    belt(px, T | R, WAIST[g] + 1, 'w', 'm')
    return px


part('torso', 'tabard', _tabard, tags=['tabard', 'surcoat', 'heraldic'])
part('torso', 'tabard_split', lambda g: _tabard(g, True), tags=['tabard', 'quartered', 'livery'])


def _uniform_double(g):
    px, R = top(g, neck='high', hem=67)
    for y in range(42, 64, 5):
        for x in (27, 36):
            px[(x, y)] = 'a2'
            px[(x, y + 1)] = 'a0'
    for y in (37, 38):
        reslot(px, {p for p in R if p[1] == y}, 'a')
    belt(px, R, WAIST[g] + 1, 'w', 'a')
    return px


part('torso', 'uniform_double', _uniform_double, tags=['uniform', 'doublebreasted', 'military', 'dress'])


def _uniform_sash(g):
    px, R = top(g, neck='high', hem=67)
    S = stroke([(22, 43), (32, 53), (42, 65)], 2.2, 2.2) & R
    px.update(lit(S, 'y'))
    for (x, y) in path([(21.5, 43), (32, 53.5), (42, 65.5)]):
        if (x + 2, y) in px:
            px[(x + 2, y)] = 'y3' if (x + 2, y) not in S else px[(x + 2, y)]
    placket(px, R, 32, 39, 66, 'a', 4)
    for s in (1, -1):                         # epaulettes with fringe
        f = (lambda x: x) if s == 1 else X
        for x in range(18 if g == 'f' else 15, 25):
            px[(f(x), SHY[g] - 1)] = 'a2'
            px[(f(x), SHY[g])] = 'a1' if x % 2 else 'a0'
    return px


part('torso', 'uniform_sash', _uniform_sash, tags=['uniform', 'sash', 'regalia', 'dress'])


def _cloak_wrap(g):
    px, R = top(g, slot='k', neck='high', hem=76, fit=3, flare=4)
    for (x, y) in path([(25, 38), (32, 76)]):
        for q in ((x, y), (x + 1, y)):
            if q in px:
                px[q] = 'k3' if q[0] == x + 1 else 'k2'
    fold(px, [(22, 52), (20, 74)])
    fold(px, [(40, 50), (43, 75)])
    fold(px, [(35, 54), (37, 75)])
    return px


part('torso', 'cloak_wrap', _cloak_wrap, tags=['shroud', 'wrapped', 'mantle'])


def _poncho(g):
    S = poly([(32, 36), (18, 44), (8, 60), (14, 66), (32, 70), (50, 66), (56, 60), (46, 44)]) if g == 'm' else \
        poly([(32, 37), (20, 44), (11, 60), (16, 66), (32, 70), (48, 66), (53, 60), (44, 44)])
    S -= neck_cut(g, 'crew')
    px = lit(S, 't')
    for (x, y) in S:                          # woven bands
        if y in (55, 56, 61, 62):
            px[(x, y)] = ('a' if y in (55, 61) else 'y') + px[(x, y)][1]
        elif y == 58 and x % 4 < 2:
            px[(x, y)] = 'u' + px[(x, y)][1]
    fringe_edge(px, S, 'a', 2, 2)
    hem_dark(px, S)
    return px


part('torso', 'poncho', _poncho, tags=['poncho', 'serape', 'blanket'])


def _doublet(g):
    px, R = top(g, neck='high', hem=WAIST[g] + 5, fit=2)
    for (x, y) in R:                          # pointed waist, slashed panels
        if y > WAIST[g] + 1 and abs(x + .5 - 32) > 8 - (y - WAIST[g]) * 2:
            px.pop((x, y), None)
        elif (x - 22) % 6 in (0, 1) and 45 <= y <= 56 and (x, y) in px:
            px[(x, y)] = 'u' + px[(x, y)][1]
    placket(px, R, 32, 39, WAIST[g] + 5, 'a', 3)
    for y in (37, 38):
        reslot(px, {p for p in R if p[1] == y}, 'u')
    return px


part('torso', 'doublet', _doublet, tags=['doublet', 'jerkin', 'slashed'])


def _trench(g):
    px, R = top(g, neck='v', hem=84, flare=4, fit=2)
    v_front(px, R, 'u', 38, 48, 27.5)
    lapels(px, R, g, 't', 48, w=4)
    for y in range(49, 64, 4):                # double-breasted
        for x in (27, 36):
            px[(x, y)] = 'w1'
    front_line(px, R, 34, 48, 84)
    belt(px, R, WAIST[g] + 1, 't', 'm', 2, bx=33)
    for s in (1, -1):                          # storm flap and epaulettes
        f = (lambda x: x) if s == 1 else X
        for x in range(19, 25):
            px[(f(x), SHY[g])] = 't2' if s == 1 else 't1'
    fold(px, [(24, 68), (21, 83)])
    fold(px, [(40, 68), (43, 83)])
    return px


part('torso', 'trench', _trench, tags=['trenchcoat', 'trench', 'macintosh', 'coat'])


def _cyber_jacket(g):
    px, R = top(g, neck='high', hem=66, fit=2)
    px.update(lit(R, 't', gloss=True))
    for (x, y) in path([(26, 39), (36, 52), (36, 66)]):     # asymmetric closure lit by a neon piping
        if (x, y) in px:
            px[(x, y)] = 'n1'
            if (x + 1, y) in px:
                px[(x + 1, y)] = 't3'
    for (x, y) in R:
        if (x, y - 1) not in R or (x, y + 1) not in R:
            px[(x, y)] = 'n0'
    for s in (1, -1):
        f = (lambda x: x) if s == 1 else X
        for y in range(44, 50):
            px[(f(21), y)] = 'm1'
    return px


part('torso', 'cyber_jacket', _cyber_jacket, tags=['jacket', 'cyberpunk', 'neon', 'synth'])


def _bodysuit(g):
    px, R = top(g, neck='turtle', hem=72, fit=0)
    px.update(lit(R, 't', gloss=True))
    for s in (1, -1):                          # panel lines curving over the form
        f = (lambda x: x) if s == 1 else X
        for (x, y) in path([(23, 42), (26, 54), (24, 66), (28, 72)]):
            if (f(x), y) in px:
                px[(f(x), y)] = 'n1' if s == 1 else 'n0'
    return px


part('torso', 'bodysuit', _bodysuit, tags=['bodysuit', 'catsuit', 'plugsuit', 'skinsuit'])


def _qipao(g):
    px, R = top(g, neck='high', hem=72, fit=1)
    px.update(lit(R, 't', gloss=True))
    for (x, y) in path([(36, 37), (34, 41), (40, 44)]):    # the curved pankou opening, frog buttons
        if (x, y) in px:
            px[(x, y)] = 'a1'
    for q in ((35, 41), (39, 43), (40, 47)):
        px[q] = 'a2'
    blossom(px, [(22, 68), (25, 61), (24, 55), (27, 50)], [(25, 61), (28, 58)], ((27, 50), (28, 58), (24, 55), (22, 64)))
    for (x, y) in R:
        if y == 37 or (y <= 38 and (x, y - 1) not in R):
            px[(x, y)] = 'a1'
    return px


part('torso', 'qipao', _qipao, tags=['qipao', 'cheongsam', 'mandarin', 'dress'])


def _harness(g):
    px = {}
    T = grow(T_(g), 1)
    for pts in ([(22, 39), (28, 52), (32, 54)], [(42, 39), (36, 52), (32, 54)], [(32, 54), (32, 64)], [(19, 58), (45, 58)]):
        S = stroke(pts, 1.1, 1.1, smooth=False) & T
        px.update(lit(S, 'w', dirs=SLAB))
    for q in ((31, 53), (32, 53), (31, 54), (32, 54), (31, 55), (32, 55)):
        px[q] = 'm2' if q[0] == 31 else 'm0'
    return px


part('torso', 'harness', _harness, tags=['harness', 'straps', 'shirtless'])


def _stole(g):
    px, R = robe_top(g, 'high', sash_slot=None, hem=74)
    for s in (1, -1):                          # the stole: two embroidered bands hanging from the neck
        f = (lambda x: x) if s == 1 else X
        S = {(f(x), y) for (x, y) in poly([(26, 38), (30, 38), (30, 74), (26, 74)])}
        sub = lit(S, 'k')
        for (x, y) in S:
            if y % 8 == 3 and (x, y) in sub:
                sub[(x, y)] = 'a2'
            if (x, y + 1) not in S:
                sub[(x, y)] = 'a1'
        px.update(sub)
    return px


part('torso', 'stole', _stole, tags=['stole', 'vestment', 'priestly'])


def _bandolier(g):
    px, R = top(g, neck='crew', hem=66)
    S = stroke([(23, 41), (32, 52), (42, 64)], 1.8, 1.8) & R
    px.update(lit(S, 'w'))
    for (x, y) in path([(23, 41), (32, 52), (42, 64)]):
        if (x - y) % 3 == 0:
            for q in ((x, y - 1), (x + 1, y - 1)):
                px[q] = 'm2' if q[0] == x else 'm0'
    return px


part('torso', 'bandolier', _bandolier, tags=['bandolier', 'ammo', 'cartridges'])


def _fur_collar(g):
    px, R = top(g, neck='v', hem=78, fit=2, flare=2)
    front_line(px, R, 32, 46, 78)
    S = {p for p in grow(T_(g), 3) if 36 <= p[1] <= 44} - ell(32, 37, 4, 3)
    fur(px, S, 'u', 5)
    return px


part('torso', 'fur_collar', _fur_collar, tags=['fur', 'coat', 'furcollar'])


def _sailor(g):
    px, R = top(g, neck='v', hem=66)
    C = {p for p in R if p[1] <= 46 and abs(p[0] + .5 - 32) > 3} | {p for p in R if p[1] <= 42}
    reslot(px, C, 'u')
    for (x, y) in R:
        if (x, y) in C and ((x, y + 1) not in C or (x, y + 2) not in C):
            px[(x, y)] = 'a1'
    tie(px, 46, 54, 'y', 1.4)
    return px


part('torso', 'sailor', _sailor, tags=['middy', 'sailor', 'seifuku'])


def _shinobi(g):
    px, R = robe_top(g, slot='t', collar='t', sash_slot='t', hem=70)
    for (x, y) in R:
        if y in (44, 52) and abs(x + .5 - 32) > 7:
            px[(x, y)] = 't3'
    return px


part('torso', 'shinobi', _shinobi, tags=['shinobi', 'ninja', 'shozoku'])


def _cassock(g):
    px, R = top(g, neck='high', hem=74, fit=2, flare=1)
    for y in range(39, 74, 2):
        px[(32, y)] = 'u2'
    for x in (30, 31, 32, 33):
        px[(x, 37)] = 'x1'                     # the white tab collar
    belt(px, R, WAIST[g], 'k', None, 3)
    return px


part('torso', 'cassock', _cassock, tags=['cassock', 'soutane', 'clerical'])


def _blazer(g):
    px, R = top(g, neck='deepv', hem=69)
    v_front(px, R, 'u', 37, 52, 26.5)
    lapels(px, R, g, 't', 52)
    front_line(px, R, 32, 52, 69)
    buttons(px, 30, (55,))
    pocket(px, 37, 46, 4, 2)
    pocket(px, 21, 62, 5, 2)
    pocket(px, 38, 62, 5, 2)
    return px


part('torso', 'blazer', _blazer)


def _parka(g):
    px, R = top(g, neck='high', hem=76, fit=3, flare=2)
    S = {p for p in grow(T_(g), 3) if 35 <= p[1] <= 41} - ell(32, 36, 5, 3)
    fur(px, S, 'u', 9)
    zipper(px, R, 42, 76)
    pocket(px, 21, 62, 5, 5)
    pocket(px, 38, 62, 5, 5)
    band_rows(px, R, WAIST[g], WAIST[g] + 1, 't')
    return px


part('torso', 'parka', _parka)


def _raincoat(g):
    px, R = top(g, neck='v', hem=80, fit=2, flare=3)
    px.update(lit(R, 't', gloss=True))
    shirt_collar(px, g)
    for y in range(44, 76, 6):
        px[(31, y)] = 'x5'
        px[(31, y + 1)] = 'x9'
    front_line(px, R, 32, 42, 80)
    return px


part('torso', 'raincoat', _raincoat)


def _pinafore(g):
    px, R = top(g, slot='u', neck='crew', hem=WAIST[g] + 2)
    A = poly([(25, 46), (39, 46), (39, WAIST[g] + 3), (25, WAIST[g] + 3)])
    px.update(lit(A, 't'))
    for s in (1, -1):
        f = (lambda x: x) if s == 1 else X
        for (x, y) in path([(26, 46), (24, 41)]):
            px[(f(x), y)] = 't1'
            px[(f(x - 1), y)] = 't2' if s == 1 else 't0'
        for (x, y) in ((24, 41), (23, 42), (25, 42)):                      # ruffled straps
            px[(f(x), y)] = 'a1'
    return px


part('torso', 'pinafore', _pinafore)


def _fur_vest(g):
    px, R = top(g, neck='deepv', hem=66, fit=2, drop=1)
    S = {p for p in R if abs(p[0] + .5 - 32) > 3}
    S -= {p for p in S if abs(p[0] + .5 - 32) > (10 if g == 'f' else 12) and p[1] < 50}
    out = {}
    fur(out, S, 'u', 17, 3.2)
    return out


part('torso', 'fur_vest', _fur_vest, tags=['fur', 'vest', 'pelt', 'hide'])


def _fur_coat(g):
    px, R = top(g, neck='high', hem=82, fit=3, flare=4)
    out = {}
    fur(out, R, 't', 23, 3.4)
    front_line(out, R, 32, 40, 82)
    belt(out, R, WAIST[g] + 1, 'w', 'm')
    return out


part('torso', 'fur_coat', _fur_coat)


def _studded(g):
    px, R = top(g, slot='w', neck='crew', hem=68, fit=2)
    studs(px, R, 4)
    belt(px, R, WAIST[g] + 1, 'w', 'm')
    return px


part('torso', 'studded', _studded)


def _chrome_plate(g):
    px, R = top(g, slot='m', neck='high', hem=68, fit=2)
    px.update(lit(R, 'm', gloss=True))
    for (x, y) in R:
        if y in (46, 56) or x in (25, 38) and 46 < y < 56:
            px[(x, y)] = 'm3'
    for (x, y) in path([(28, 51), (36, 51)]):
        px[(x, y)] = 'n2'
    plates(px, R, 'm', 4, 58, 68)
    return px


part('torso', 'chrome_plate', _chrome_plate, tags=['armor', 'plate', 'chrome', 'exoskeleton'])


def _techwear(g):
    px, R = top(g, neck='high', hem=70, fit=2)
    for pts in ([(20, 44), (44, 64)], [(44, 44), (20, 64)]):
        S = stroke(pts, 0.8, 0.8, smooth=False) & R
        for p in S:
            px[p] = 'a' + px[p][1]
    for q in ((32, 54), (31, 54), (32, 53), (31, 53)):
        px[q] = 'm2' if q[1] == 53 else 'm0'
    pocket(px, 22, 60, 5, 5)
    px[(40, 47)] = 'n2'
    return px


part('torso', 'techwear', _techwear)


def _corp_suit(g):
    px, R = top(g, neck='deepv', hem=70)
    px.update(lit(R, 't', gloss=True))
    v_front(px, R, 'u', 37, 54, 27)
    lapels(px, R, g, 't', 54, w=2)
    front_line(px, R, 32, 54, 70)
    for (x, y) in R:                           # a thin glowing seam on the lapel edge
        if y < 54 and (x, y) in px and px[(x, y)] == 't3':
            px[(x, y)] = 'n0'
    return px


part('torso', 'corp_suit', _corp_suit)


def _daopao(g):
    px, R = robe_top(g, sash_slot='y', hem=74)
    for (x, y) in R:                           # a taiji roundel on the chest
        d2 = (x + .5 - 38) ** 2 + (y + .5 - 50) ** 2
        if d2 < 10:
            px[(x, y)] = 'x1' if (x < 38) == (y < 50) else 'x0'
    hem_trim(px, R, 'u', 2)
    return px


part('torso', 'daopao', _daopao, tags=['robe', 'daoist', 'taoist', 'daopao'])


def _silk_robe(g):
    px, R = robe_top(g, sash_slot='a', hem=74)
    px.update({p: t for p, t in lit(R, 't', gloss=True).items() if p in px and px[p][0] == 't'})
    cross_collar(px, g, 'u')
    for cx, cy in ((24, 50), (40, 60), (26, 68), (38, 46)):
        cloud(px, cx, cy)
    sash(px, R, WAIST[g] - 2, 'a', 4, knot=False)
    return px


part('torso', 'silk_robe', _silk_robe, tags=['robe', 'embroidered', 'brocade', 'silk'])


def _monk_wrap(g):
    px, R = top(g, neck='none', hem=72, fit=2)
    S = poly([(14, 44), (24, 38), (36, 37), (44, 41), (48, 46), (48, 74), (16, 74)]) if g == 'm' else \
        poly([(17, 45), (25, 38), (36, 37), (43, 41), (46, 46), (46, 74), (18, 74)])
    keep = {p for p in R if p in S or p[1] > 50}
    bare = {p for p in R if p not in keep}
    for p in bare:
        px.pop(p, None)
    for (x, y) in path([(23, 39), (34, 52), (44, 70)]):
        if (x, y) in px:
            px[(x, y)] = 't3'
    fold(px, [(30, 56), (26, 70)])
    return px


part('torso', 'monk_wrap', _monk_wrap, tags=['robe', 'kasaya', 'monk', 'saffron'])


def _wrap_dress(g):
    px, R = top(g, neck='deepv', hem=WAIST[g] + 2)
    for (x, y) in path([(26, 38), (36, 56), (38, WAIST[g] + 2)]):
        if (x + 1, y) in px:
            px[(x + 1, y)] = 't3'
    sash(px, R, WAIST[g], 't', 2, knot=True, tails=7, side=1)
    return px


part('torso', 'wrap_dress', _wrap_dress)


def _evening_gown(g):
    px, R = top(g, neck='off', hem=WAIST[g] + 2)
    px.update(lit(R, 't', gloss=True))
    for (x, y) in R:
        if (x, y - 1) not in R:
            px[(x, y)] = 't2' if x < 34 else 't1'
    for (x, y) in ((28, 48), (35, 51), (25, 55), (38, 57)):     # sequins catching the light
        if (x, y) in px:
            px[(x, y)] = 't4'
    return px


part('torso', 'evening_gown', _evening_gown, tags=['gown', 'evening', 'dress', 'cocktail'])

# ---------------------------------------------------------------------------------------------- NEW tops, by ambience
def N(name, fn, at, kind='top', arms='sleeve', g='', tags=(), roles=(), **kw):
    """A new part (no legacy twin): genre tags, who wears it, which lowers fit, which sleeves come with it."""
    part('torso', name, fn, at=list(at), kind=kind, arms=arms, g=g, tags=list(tags), roles=list(roles), **kw)


# ---- silk (wuxia / xianxia / dynasty)
def _hanfu(g):
    px, R = robe_top(g, slot='t', collar='u', sash_slot='y', hem=74, sash_h=5)
    hem_trim(px, R, 'u', 2)
    return px


N('hanfu', _hanfu, ['silk'], 'robe', 'wide', tags=['hanfu', 'robe', 'jiaoling', 'traditional'], livery=1, onepiece=1)


def _ruqun(g):
    px, R = top(g, neck='cross', hem=WAIST[g] - 4, fit=1)
    cross_collar(px, g, 'u', 2.0, WAIST[g] - 6)
    S = {p for p in grow(T_(g), 2) if WAIST[g] - 6 <= p[1] <= WAIST[g] - 2}            # the high-tied skirt band
    px.update(lit(S, 'y'))
    sash(px, S, WAIST[g] - 5, 'y', 3, knot=True, tails=12, side=1)
    return px


N('ruqun', _ruqun, ['silk'], 'dress', 'wide', g='f', tags=['ruqun', 'hanfu', 'ruqun', 'qixiong'], onepiece=1)


def _changshan(g):
    px, R = top(g, neck='high', hem=78, fit=2, flare=1)
    for (x, y) in path([(36, 37), (37, 41), (44, 45)]):
        if (x, y) in px:
            px[(x, y)] = 'a1'
    for q in ((37, 39), (40, 43), (43, 45), (44, 52), (44, 58)):
        if q in px:
            px[q] = 'a2'
    for (x, y) in R:
        if y in (37, 38) or (x, y + 1) not in R:
            px[(x, y)] = 'u' + px[(x, y)][1]
    fold(px, [(26, 66), (24, 78)])
    return px


N('changshan', _changshan, ['silk', 'noir'], 'robe', 'sleeve cuffs', g='m', tags=['changshan', 'changpao', 'mandarin', 'gown'],
  roles=['scholar', 'merchant', 'official'], onepiece=1, livery=1)


def _wuxia(g):
    px, R = robe_top(g, slot='t', collar='u', sash_slot=None, hem=74, flare=2)
    belt(px, R, WAIST[g] - 1, 'w', 'm', 3)
    for (x, y) in path([(24, WAIST[g] + 2), (22, 74)]) | path([(40, WAIST[g] + 2), (42, 74)]):   # side slits
        if (x, y) in px:
            px[(x, y)] = 't3'
    return px


N('wuxia_robe', _wuxia, ['silk'], 'robe', 'bracers sleeve', tags=['wuxia', 'swordsman', 'martial', 'robe', 'jianghu'],
  roles=['guard', 'hunter', 'thug'], livery=1, onepiece=1)


def _sect(g):
    px, R = robe_top(g, slot='t', collar='a', sash_slot='u', hem=74, sash_h=4)
    for (x, y) in R:                         # the sect's cloud hem
        if (x, y) in px and y >= 70 and ((x + (y - 70) * 2) % 6 < 2):
            px[(x, y)] = 'a' + px[(x, y)][1]
    for (x, y) in ((39, 47), (40, 46), (41, 47), (40, 48), (40, 47)):                  # sect crest
        px[(x, y)] = 'a2' if (x, y) == (40, 47) else 'a1'
    return px


N('sect_robe', _sect, ['silk'], 'robe', 'wide sleeve', tags=['sect', 'disciple', 'uniform', 'robe', 'cultivator', 'xianxia'],
  roles=['guard', 'mage', 'scholar'], livery=1, onepiece=1)


def _jeogori(g):
    px, R = top(g, neck='cross', hem=52, fit=1)
    for (x, y) in path([(27, 38), (31, 45), (33, 51)]):
        for q in ((x, y), (x + 1, y)):
            if q in px:
                px[q] = 'x1' if q[0] == x else 'xj'
    sash(px, R, 48, 'y', 2, knot=True, tails=14, side=1)
    return px


N('jeogori', _jeogori, ['silk'], 'dress', 'sleeve cuffs', g='f', tags=['hanbok', 'jeogori', 'goreum'], onepiece=0)


def _haori(g):
    px, R = top(g, neck='v', hem=72, fit=3, open_=5)
    for (x, y) in R:
        if abs(x + .5 - 32) < 5 and (x, y) in px:
            px[(x, y)] = 'u' + px[(x, y)][1]
    for s in (1, -1):
        f = (lambda x: x) if s == 1 else X
        for y in range(38, 73):
            q = (f(27), y)
            if q in R:
                px[q] = 'a1' if s == 1 else 'a0'
    for q in ((27, 54), (36, 54), (28, 54), (35, 54)):
        px[q] = 'x1'
    return px


N('haori', _haori, ['silk'], 'top', 'wide', tags=['haori', 'jacket', 'samurai'], roles=['noble', 'guard', 'official'], livery=1)


def _martial_vest(g):
    px, R = top(g, neck='v', hem=68, fit=1, drop=1)
    S = {p for p in R if abs(p[0] + .5 - 32) > (10 if g == 'f' else 12) and p[1] < 52}
    for p in S:
        px.pop(p, None)
    for y in range(42, 64, 4):               # frog closures
        for x in (30, 31, 32, 33):
            px[(x, y)] = 'a1' if x < 32 else 'a0'
    belt(px, R - S, WAIST[g] + 1, 'y', None, 3)
    return px


N('kungfu_vest', _martial_vest, ['silk'], 'top', 'bare bandaged', tags=['kungfu', 'vest', 'sleeveless', 'monk'],
  roles=['thug', 'guard', 'athlete'])


def _xianxia(g):
    px, R = robe_top(g, slot='t', collar='u', sash_slot='a', hem=74, sash_h=3, flare=3)
    px.update({p: t for p, t in lit(R, 't', gloss=True).items() if px.get(p, '..')[0] == 't'})
    cross_collar(px, g, 'u', 2.0)
    for (x, y) in R:                         # translucent over-layer: a lighter gauze band at the hem
        if y >= 66 and (x, y) in px and px[(x, y)][0] == 't':
            px[(x, y)] = 'u' + px[(x, y)][1]
    for cx, cy in ((25, 70), (39, 68)):
        cloud(px, cx, cy)
    return px


N('xianxia_gown', _xianxia, ['silk'], 'robe', 'wide', g='f', tags=['xianxia', 'immortal', 'fairy', 'gown', 'flowing', 'hanfu'],
  roles=['noble', 'mage', 'performer'], onepiece=1)


# ---- castle (medieval / fantasy)
def _kirtle(g):
    px, R = bodice(g, 'square')
    for y in range(41, WAIST[g], 2):          # front lacing
        px[(31, y)] = 'w1'
        px[(32, y + 1)] = 'w0'
    for (x, y) in R:
        if (x, y - 1) not in R and abs(x + .5 - 32) < 9:
            px[(x, y)] = 'u2'
    return px


N('kirtle', _kirtle, ['castle', 'north', 'frontier'], 'dress', 'sleeve_alt puff rolled', g='f', tags=['kirtle', 'dress', 'peasant', 'laced'],
  roles=['commoner', 'servant', 'merchant'], onepiece=1)


def _surcoat(g):
    px, R = top(g, slot='u', neck='crew', hem=66)
    chain_mail(px, R, 'u')
    T = poly([(21, 41), (43, 41), (45, 82), (19, 82)]) - neck_cut(g, 'crew') - HANDS(g)
    T -= {p for p in ARMS(g) if p[1] > SHY[g] + 2}
    sub = lit(T, 't')
    for (x, y) in T:                         # a big heraldic cross
        if (30 <= x <= 33 and 44 <= y <= 66) or (25 <= x <= 38 and 50 <= y <= 53):
            sub[(x, y)] = 'k' + sub[(x, y)][1]
    hem_dark(sub, T)
    px.update(sub)
    belt(px, T | R, WAIST[g] + 1, 'w', 'm')
    for (x, y) in path([(32, 70), (32, 82)]):
        px[(x, y)] = 't3'
    return px


N('surcoat', _surcoat, ['castle'], 'armor', 'sleeve gauntlets', g='m', tags=['surcoat', 'crusader', 'knight', 'templar', 'heraldic'],
  roles=['guard', 'noble'], livery=1)


def _jerkin(g):
    px, R = top(g, slot='w', neck='v', hem=72, fit=2, flare=1)
    for y in range(41, 60, 3):
        px[(30, y)] = 'u1'
        px[(33, y)] = 'u1'
        px[(31, y + 1)] = 'u0'
        px[(32, y + 1)] = 'u0'
    belt(px, R, WAIST[g] + 1, 'w', 'm')
    fold(px, [(23, 64), (21, 72)])
    return px


N('jerkin', _jerkin, ['castle', 'frontier', 'north'], 'top', 'sleeve_alt rolled bracers', tags=['jerkin', 'leather', 'laced', 'tunic'],
  roles=['hunter', 'commoner', 'guard', 'thug'])


def _bliaut(g):
    px, R = top(g, neck='crew', hem=WAIST[g] + 4, fit=1)
    for (x, y) in R:                          # pleated chest, a low girdle
        if 44 < y < WAIST[g] and x % 2 == 0 and (x, y) in px:
            px[(x, y)] = 't' + _DN[px[(x, y)][1]]
    neckband(px, R, 'a')
    G = stroke([(20, WAIST[g] + 1), (32, WAIST[g] + 4), (44, WAIST[g] + 1)], 1.0, 1.0)
    px.update(lit(G, 'a'))
    for (x, y) in path([(31, WAIST[g] + 5), (30, WAIST[g] + 18)]):
        px[(x, y)] = 'a1'
    return px


N('bliaut', _bliaut, ['castle'], 'dress', 'wide', g='f', tags=['bliaut', 'gown', 'girdle', 'medieval', 'lady'],
  roles=['noble', 'performer'], onepiece=1, livery=1)


def _peasant_blouse(g):
    px, R = top(g, slot='u', neck='boat', hem=64, fit=2)
    for (x, y) in R:                          # gathered neckline: little creases under a drawstring
        if (x, y - 1) not in R and (x, y + 1) in R and x % 2 == 0:
            px[(x, y + 1)] = 'u0'
    neckband(px, R, 'u')
    C = {p for p in R if 50 <= p[1] <= WAIST[g] + 2 and abs(p[0] + .5 - 32) < 11}
    px.update(lit(C, 't'))
    for y in range(51, WAIST[g] + 1, 2):
        px[(31, y)] = 'w1'
        px[(32, y + 1)] = 'w0'
    return px


N('peasant_blouse', _peasant_blouse, ['castle', 'frontier', 'sea', 'manor'], 'top', 'puff short rolled', g='f',
  tags=['peasant', 'blouse', 'bodice', 'chemise', 'tavern', 'barmaid'], roles=['commoner', 'servant', 'merchant'])


def _houppelande(g):
    px, R = top(g, neck='high', hem=78, fit=3, flare=4)
    for (x, y) in R:                          # organ-pipe folds below the belt
        if y > WAIST[g] + 2 and (x + 1) % 4 == 0 and (x, y) in px:
            px[(x, y)] = 't' + _DN[px[(x, y)][1]]
    belt(px, R, WAIST[g] - 2, 'w', 'a')
    S = {p for p in grow(T_(g), 3) if 36 <= p[1] <= 40} - ell(32, 36, 5, 3)
    fur(px, S, 'u', 4)
    hem_trim(px, R, 'u', 2)
    return px


N('houppelande', _houppelande, ['castle', 'manor'], 'robe', 'wide', tags=['houppelande', 'gown', 'robe', 'furred', 'burgher'],
  roles=['noble', 'merchant', 'official', 'scholar'], onepiece=1, livery=1)


# ---- manor (regency / victorian / steampunk)
def _tailcoat(g):
    px, R = top(g, neck='deepv', hem=WAIST[g] + 2)
    v_front(px, R, 'u', 37, 52, 26.5)
    tie(px, 38, 41, 'x', 1.0)
    for q in ((30, 38), (34, 38), (31, 39), (33, 39)):
        px[q] = 'x1'                          # the white cravat bow
    lapels(px, R, g, 't', 52, w=2)
    for y in (53, 57):
        px[(28, y)] = 'a2'
        px[(35, y)] = 'a2'
    T = both(poly([(20, WAIST[g]), (27, WAIST[g]), (25, 84), (21, 85), (18.5, 80)]))
    sub = lit(T, 't')
    hem_dark(sub, T)
    px.update({p: t for p, t in sub.items() if p not in px})
    return px


N('tailcoat', _tailcoat, ['manor', 'noir'], 'top', 'sleeve cuffs', g='m', tags=['tailcoat', 'tails', 'formal', 'butler', 'gentleman', 'regency'],
  roles=['noble', 'servant', 'performer'], livery=1)


def _frock(g):
    px, R = top(g, neck='deepv', hem=82, fit=2, flare=2)
    v_front(px, R, 'u', 37, 50, 26.5)
    tie(px, 38, 45, 'y', 1.2)
    lapels(px, R, g, 't', 50, w=3)
    front_line(px, R, 32, 50, 82)
    for y in (52, 56, 60):
        px[(30, y)] = 'a2'
    belt(px, R, WAIST[g], 't', None, 1)
    return px


N('frock_coat', _frock, ['manor', 'occult', 'frontier', 'noir'], 'top', 'sleeve cuffs', g='m',
  tags=['frockcoat', 'frock', 'victorian', 'gentleman', 'steampunk'], roles=['noble', 'official', 'scholar', 'merchant'], livery=1)


def _riding_habit(g):
    px, R = top(g, neck='high', hem=WAIST[g] + 6, fit=1)
    for (x, y) in R:
        if y > WAIST[g] + 1 and abs(x + .5 - 32) > 5 + (y - WAIST[g]) * 1.5:
            px.pop((x, y), None)
    for y in range(40, WAIST[g] + 1, 3):
        for x in (28, 35):
            px[(x, y)] = 'a2'
    for x in range(29, 35):                   # jabot
        for y in range(37, 41):
            px[(x, y)] = 'x1' if (x + y) % 2 else 'xj'
    return px


N('riding_habit', _riding_habit, ['manor', 'castle', 'frontier'], 'dress', 'sleeve cuffs', g='f',
  tags=['riding', 'habit', 'jacket', 'victorian', 'equestrian'], roles=['noble', 'hunter'], livery=1)


def _empire(g):
    px, R = top(g, slot='t', neck='sweet', hem=WAIST[g] + 2, fit=1)
    band_rows(px, R, 50, 51, 'y')
    for xx in (26, 30, 34, 38):                 # the skirt falls from under the bust
        fold(px, [(xx, 53), (xx + (1 if xx < 32 else -1) * 2, WAIST[g] + 2)])
    for (x, y) in R:
        if (x, y - 1) not in R and abs(x + .5 - 32) < 10:
            px[(x, y)] = 'u2'
    return px


N('empire_bodice', _empire, ['manor'], 'dress', 'puff gloves_long short', g='f', tags=['empire', 'regency', 'gown', 'highwaisted', 'muslin'],
  roles=['noble', 'performer'], onepiece=1)


def _bustle(g):
    px, R = top(g, neck='high', hem=WAIST[g] + 4, fit=1)
    for (x, y) in R:
        if y > WAIST[g] + 1 and abs(x + .5 - 32) > 6 - (y - WAIST[g]) * 1.5:
            px.pop((x, y), None)
    for y in range(40, WAIST[g] + 3, 2):
        px[(32, y)] = 'a2'
    for (x, y) in R:                          # vertical pin-tucks and a lace collar
        if x in (27, 37) and 44 < y < WAIST[g]:
            px[(x, y)] = 't0'
        if y in (37, 38):
            px[(x, y)] = 'x1' if (x + y) % 2 else 'xj'
    return px


N('bustle_bodice', _bustle, ['manor', 'occult', 'noir'], 'dress', 'sleeve cuffs puff', g='f',
  tags=['victorian', 'bustle', 'bodice', 'highcollar', 'steampunk', 'governess'], roles=['noble', 'servant', 'scholar'], onepiece=1)


def _hussar(g):
    px, R = top(g, neck='high', hem=66, fit=1)
    for y in range(41, 64, 3):                # frogging: braid bars across the chest
        for x in range(25, 39):
            if (x, y) in px and abs(x + .5 - 32) > 1:
                px[(x, y)] = 'a2' if x < 32 else 'a1'
        px[(25, y)] = 'a0'
        px[(38, y)] = 'a0'
    for y in (37, 38):
        reslot(px, {p for p in R if p[1] == y}, 'a')
    belt(px, R, WAIST[g] + 1, 'y', 'a')
    return px


N('hussar', _hussar, ['manor', 'castle'], 'top', 'sleeve cuffs', tags=['hussar', 'dolman', 'military', 'braided', 'cavalry', 'uniform'],
  roles=['guard', 'noble', 'official'], livery=1)


def _maid(g):
    px, R = bodice(g, 'crew', hem=WAIST[g] + 2)
    A = poly([(26, 46), (38, 46), (38, WAIST[g] + 2), (26, WAIST[g] + 2)])
    px.update(lit(A, 'u'))
    for (x, y) in R:                          # frilled bib edge and a white collar
        if ((x, y) in A and ((x - 1, y) not in A or (x + 1, y) not in A or (x, y - 1) not in A)):
            px[(x, y)] = 'x1' if y % 2 else 'xj'
        if (x, y - 1) not in R and abs(x + .5 - 32) < 8:
            px[(x, y)] = 'x1'
    return px


N('maid_dress', _maid, ['manor', 'modern', 'castle'], 'dress', 'puff short sleeve', g='f', tags=['maid', 'uniform', 'apron', 'frilled'],
  roles=['servant'], onepiece=1, livery=1)


# ---- modern / school
def _crop(g):
    px, R = top(g, neck='scoop', hem=55, fit=0)
    neckband(px, R)
    return px


N('crop_top', _crop, ['modern', 'neon'], 'top', 'bare short', g='f', tags=['crop', 'croptop', 'midriff'], roles=['performer', 'athlete'])


def _camisole(g):
    px, R = top(g, neck='off', hem=WAIST[g] + 4, fit=1)
    px.update(lit(R, 't', gloss=True))
    for s in (1, -1):
        f = (lambda x: x) if s == 1 else X
        for y in range(39, 47):
            px[(f(25), y)] = 't1'
    for (x, y) in R:
        if (x, y - 1) not in R:
            px[(x, y)] = 'x1' if x % 2 else 'xj'
    return px


N('camisole', _camisole, ['modern', 'noir', 'manor'], 'top', 'bare', g='f', tags=['camisole', 'cami', 'slip', 'silk', 'lace'])


def _power_suit(g):
    px, R = top(g, neck='deepv', hem=68, fit=1)
    v_front(px, R, 'u', 37, 52, 27, collar=False)
    lapels(px, R, g, 't', 52, w=3, peak=True)
    for s in (1, -1):                          # padded shoulders
        f = (lambda x: x) if s == 1 else X
        for x in range(16, 24):
            px[(f(x), SHY[g] - 1)] = 't2' if s == 1 else 't1'
    front_line(px, R, 32, 52, 68)
    buttons(px, 30, (55,))
    belt(px, R, WAIST[g], 't', None, 1)
    return px


N('power_suit', _power_suit, ['modern', 'noir', 'neon'], 'top', 'sleeve cuffs', g='f', tags=['suit', 'pantsuit', 'business', 'executive'],
  roles=['official', 'merchant', 'noble', 'reporter'], livery=1)


def _henley(g):
    px, R = top(g, neck='crew', hem=67, fit=1)
    neckband(px, R)
    placket(px, R, 32, 39, 47, 't', 3)
    return px


N('henley', _henley, ['modern', 'frontier'], 'top', 'rolled sleeve', g='m', tags=['henley', 'shirt', 'casual'], roles=['worker', 'commoner'])


def _varsity(g):
    px, R = top(g, neck='high', hem=67, fit=2)
    for y in (37, 38, 66, 67):
        for (x, yy) in R:
            if yy == y:
                px[(x, y)] = 'u' + ('0' if (x % 2 and y > 60) else px[(x, y)][1])
    for y in range(40, 65, 4):
        px[(31, y)] = 'x1'
    for (x, y) in ((24, 47), (25, 47), (24, 48), (24, 49), (25, 49), (24, 50), (24, 51), (25, 51)):
        px[(x, y)] = 'u1'                    # a letter patch
    return px


N('varsity_jacket', _varsity, ['modern', 'school'], 'top', 'sleeve_alt sleeve', tags=['varsity', 'letterman', 'jacket', 'college'],
  roles=['athlete', 'scholar'])


def _sailor_fuku(g):
    px, R = top(g, neck='v', hem=62, fit=1)
    C = {p for p in R if (p[1] <= 44 and abs(p[0] + .5 - 32) > 2) or p[1] <= 41}
    reslot(px, C, 'u')
    for (x, y) in R:
        if (x, y) in C and ((x, y + 2) not in C) and (x, y + 1) in C:
            px[(x, y)] = 'x1'
    sash(px, R, 44, 'y', 2, knot=True, tails=7, side=0)
    return px


N('sailor_fuku', _sailor_fuku, ['school', 'modern'], 'top', 'sleeve short', g='f', tags=['seifuku', 'sailor', 'school', 'uniform', 'schoolgirl', 'student'],
  roles=['scholar'], livery=1)


def _gakuran(g):
    px, R = top(g, neck='high', hem=68, fit=1)
    for y in range(40, 66, 5):
        px[(31, y)] = 'a2'
        px[(31, y + 1)] = 'a0'
    for y in (37, 38):
        reslot(px, {p for p in R if p[1] == y}, 't')
        tn(px, {p for p in R if p[1] == y}, '0' if y == 38 else '2')
    front_line(px, R, 32, 39, 68)
    return px


N('gakuran', _gakuran, ['school', 'modern'], 'top', 'sleeve', g='m', tags=['gakuran', 'school', 'uniform', 'student', 'schoolboy', 'delinquent'],
  roles=['scholar', 'thug'], livery=1)


def _school_blazer(g):
    px, R = top(g, neck='deepv', hem=68, fit=1)
    v_front(px, R, 'u', 37, 52, 26.5)
    if g == 'm':
        tie(px, 38, 52, 'y')
    else:
        for q in ((30, 40), (31, 40), (32, 40), (33, 40), (29, 41), (34, 41), (31, 41), (32, 41)):
            px[q] = 'y1' if q[0] < 32 else 'y0'                     # a ribbon bow
    lapels(px, R, g, 't', 52, w=2)
    front_line(px, R, 32, 52, 68)
    buttons(px, 30, (55, 60))
    for (x, y) in ((38, 46), (39, 46), (40, 46), (38, 47), (40, 47), (39, 48)):
        px[(x, y)] = 'a1'                    # school crest
    return px


N('school_blazer', _school_blazer, ['school', 'modern', 'manor'], 'top', 'sleeve', tags=['blazer', 'school', 'uniform', 'academy', 'student'],
  roles=['scholar'], livery=1)


def _sweater_vest(g):
    px, R = top(g, slot='u', neck='v', hem=66)
    shirt_collar(px, g, 'u')
    V = {p for p in R if p[1] >= 41 and abs(p[0] + .5 - 32) < (10 if g == 'f' else 12)} - neck_cut(g, 'deepv')
    sub = lit(V, 't')
    knit(sub, V)
    for (x, y) in V:                          # argyle diamonds
        if (abs((x % 8) - 4) + abs((y % 8) - 4)) == 4:
            sub[(x, y)] = 'a' + sub[(x, y)][1]
    px.update(sub)
    return px


N('sweater_vest', _sweater_vest, ['school', 'modern', 'manor'], 'top', 'sleeve_alt sleeve', tags=['sweatervest', 'argyle', 'school', 'preppy', 'knit'],
  roles=['scholar'])


def _gym(g):
    px, R = top(g, neck='crew', hem=66)
    neckband(px, R, 'u')
    for (x, y) in R:
        if y in (64, 65):
            px[(x, y)] = 'u' + px[(x, y)][1]
    for (x, y) in ((37, 47), (38, 47), (39, 47), (37, 48), (39, 48)):
        px[(x, y)] = 'u1'                    # name tag
    return px


N('gym_shirt', _gym, ['school', 'modern'], 'top', 'short', tags=['gym', 'pe', 'sports', 'school', 'tshirt'], roles=['athlete', 'scholar'])


# ---- neon (cyberpunk)
def _synth_crop(g):
    px, R = top(g, neck='high', hem=54, fit=2)
    px.update(lit(R, 't', gloss=True))
    for (x, y) in R:
        if (x, y + 1) not in R or (x, y - 1) not in R:
            px[(x, y)] = 'n1'
    zipper(px, R, 39, 54)
    return px


N('synth_jacket', _synth_crop, ['neon', 'modern'], 'top', 'sleeve chrome_arms', g='f', tags=['cropped', 'jacket', 'vinyl', 'synth', 'cyberpunk'],
  roles=['thug', 'performer'])


def _armored_coat(g):
    px, R = top(g, neck='high', hem=84, fit=2, flare=3)
    px.update(lit(R, 't', gloss=True))
    for (x, y) in R:
        if 40 <= y <= 56 and abs(x + .5 - 32) < 10 and (x, y) in px:
            px[(x, y)] = 'm' + px[(x, y)][1]
    plates(px, {p for p in R if p[0] != 32}, 'm', 4, 40, 56)
    front_line(px, R, 33, 56, 84)
    for y in range(58, 84, 6):
        px[(34, y)] = 'n1'
    return px


N('armored_coat', _armored_coat, ['neon', 'scifi'], 'top', 'sleeve gauntlets', tags=['coat', 'armored', 'longcoat', 'kevlar', 'ballistic', 'duster'],
  roles=['guard', 'thug', 'hunter'], livery=1)


def _mesh(g):
    px, R = top(g, neck='crew', hem=60, fit=0)
    out = {}
    for (x, y), t in px.items():
        if (x + y) % 2 == 0 or (x, y + 1) not in R or (x, y - 1) not in R:
            out[(x, y)] = t
    return out


N('mesh_top', _mesh, ['neon', 'modern'], 'top', 'bare', tags=['mesh', 'fishnet', 'netting', 'punk', 'club'], roles=['performer', 'thug'])


def _cyber_vest(g):
    px, R = top(g, neck='v', hem=66, fit=2, drop=1)
    S = {p for p in R if abs(p[0] + .5 - 32) > (10 if g == 'f' else 12) and p[1] < 52}
    for p in S:
        px.pop(p, None)
    R -= S
    scales(px, R, 't', 5, 4)
    for q in ((24, 50), (39, 50), (24, 58), (39, 58)):
        px[q] = 'n2'
    return px


N('kevlar_vest', _cyber_vest, ['neon', 'modern', 'scifi'], 'armor', 'bare sleeve tattooed', tags=['kevlar', 'vest', 'bulletproof', 'ballistic', 'tactical', 'flak'],
  roles=['guard', 'thug'], livery=1)


def _neon_dress(g):
    px, R = top(g, neck='off', hem=WAIST[g] + 2, fit=0)
    px.update(lit(R, 't', gloss=True))
    for (x, y) in path([(21, 47), (32, 56), (43, 47)]):
        if (x, y) in px:
            px[(x, y)] = 'n2'
    for (x, y) in R:
        if (x, y - 1) not in R:
            px[(x, y)] = 'n1'
    return px


N('neon_dress', _neon_dress, ['neon'], 'dress', 'bare gloves_long', g='f', tags=['dress', 'latex', 'vinyl', 'club', 'glowing'],
  roles=['performer', 'noble'], onepiece=1)


# ---- noir
def _flapper(g):
    px, R = top(g, neck='scoop', hem=WAIST[g] + 8, fit=2)
    for (x, y) in R:                          # beaded rows of fringe
        if y > 52 and (y - 53) % 4 == 0 and (x, y) in px:
            px[(x, y)] = 'a' + px[(x, y)][1]
        elif y > 53 and x % 2 == 0 and (x, y) in px:
            px[(x, y)] = 't' + _DN[px[(x, y)][1]]
    neckband(px, R, 'a')
    return px


N('flapper_dress', _flapper, ['noir', 'manor'], 'dress', 'bare gloves_long', g='f', tags=['flapper', 'fringe', 'beaded', 'roaring', 'jazz', 'dress'],
  roles=['performer', 'noble'], onepiece=1)


def _pinstripe(g):
    px, R = top(g, neck='deepv', hem=70, fit=2)
    for (x, y) in R:
        if x % 4 == 1 and (x, y) in px:
            px[(x, y)] = 't' + _UP[px[(x, y)][1]]
    v_front(px, R, 'u', 37, 54, 26.5)
    tie(px, 38, 53, 'y')
    lapels(px, R, g, 't', 54, w=3, peak=True)
    for y in (56, 61):
        for x in (28, 35):
            px[(x, y)] = 'x9'
    px[(38, 46)] = 'x1'
    px[(39, 46)] = 'x1'                      # pocket square
    return px


N('pinstripe_suit', _pinstripe, ['noir', 'modern'], 'top', 'sleeve cuffs', g='m', tags=['pinstripe', 'suit', 'doublebreasted', 'mobster', 'gangster', 'zoot'],
  roles=['thug', 'merchant', 'noble', 'official'], livery=1)


def _cocktail(g):
    px, R = top(g, neck='v', hem=WAIST[g] + 2, fit=0)
    px.update(lit(R, 't', gloss=True))
    for s in (1, -1):
        f = (lambda x: x) if s == 1 else X
        for (x, y) in path([(28, 38), (31, 46)]):
            px[(f(x), y)] = 't2' if s == 1 else 't0'
    band_rows(px, R, WAIST[g], WAIST[g] + 1, 't')
    px[(37, WAIST[g])] = 'a4'
    return px


N('cocktail_dress', _cocktail, ['noir', 'modern', 'manor'], 'dress', 'bare gloves_long', g='f', tags=['cocktail', 'dress', 'littleblackdress', 'satin', 'femmefatale'],
  roles=['performer', 'noble'], onepiece=1)


def _dame_coat(g):
    px, R = top(g, neck='v', hem=80, fit=2, flare=4)
    S = {p for p in grow(T_(g), 3) if 36 <= p[1] <= 42} - ell(32, 37, 4, 3)
    fur(px, S, 'u', 13)
    belt(px, R, WAIST[g] - 1, 't', 'a', 2, bx=33)
    front_line(px, R, 33, 43, 80)
    fold(px, [(24, WAIST[g] + 3), (21, 80)])
    return px


N('dame_coat', _dame_coat, ['noir', 'manor', 'modern'], 'top', 'sleeve gloves', g='f', tags=['coat', 'furcollar', 'belted', 'wrapcoat', 'dame'],
  roles=['noble', 'performer', 'reporter'], livery=1)


def _shirt_vest(g):
    px, R = top(g, neck='v', hem=66, slot='u')
    shirt_collar(px, g, 'u')
    V = {p for p in R if p[1] >= 41} - neck_cut(g, 'deepv')
    V -= {p for p in V if abs(p[0] + .5 - 32) > (11 if g == 'f' else 13)}
    px.update(lit(V, 't'))
    for y in range(47, 66, 3):
        px[(31, y)] = 'a2'
    tie(px, 38, 47, 'y', 1.2)
    for (x, y) in path([(28, 52), (33, 55)]):
        px[(x, y)] = 'a1'                    # watch chain
    return px


N('waistcoat_shirt', _shirt_vest, ['noir', 'manor', 'frontier'], 'top', 'rolled sleeve_alt cuffs', g='m',
  tags=['waistcoat', 'shirtsleeves', 'vest', 'watchchain', 'bartender'], roles=['merchant', 'servant', 'thug'])


# ---- north
def _viking(g):
    px, R = top(g, neck='v', hem=74, fit=2, flare=2)
    for (x, y) in path([(28, 38), (32, 46), (36, 38)]):
        px[(x, y)] = 'a1'
    for (x, y) in R:                          # woven tablet band on the hem
        if y in (72, 73) and (x, y) in px:
            px[(x, y)] = ('a' if (x // 2) % 2 else 'y') + px[(x, y)][1]
    belt(px, R, WAIST[g] + 1, 'w', 'm')
    return px


N('norse_tunic', _viking, ['north', 'castle'], 'top', 'sleeve bracers fur_cuffs', tags=['viking', 'norse', 'tunic', 'kyrtill'], roles=['guard', 'hunter', 'commoner'],
  livery=1)


def _apron_dress(g):
    px, R = top(g, slot='u', neck='crew', hem=66)
    A = {p for p in R if p[1] >= 46} | {p for p in grow(T_(g), 1) if 46 <= p[1] <= WAIST[g] + 4}
    A -= HANDS(g) | {p for p in ARMS(g) if p[1] > SHY[g] + 2}
    px.update(lit(A, 't'))
    for s in (1, -1):                          # the oval tortoise brooches and the bead string between
        cx = 26 if s == 1 else 37
        px.update(lit(ell(cx + 0.5, 47.5, 2.0, 1.6), 'm', dirs=SPHERE))
    for (x, y) in path([(27, 50), (32, 53), (37, 50)]):
        px[(x, y)] = 'a2' if x % 2 else 'y1'
    return px


N('apron_dress', _apron_dress, ['north'], 'dress', 'sleeve_alt fur_cuffs', g='f', tags=['hangerock', 'apron', 'dress', 'norse', 'viking', 'brooches'],
  roles=['commoner', 'merchant', 'noble'], onepiece=1)


def _gakti(g):
    px, R = top(g, neck='high', hem=74, fit=2, flare=2)
    for (x, y) in R:
        if (y in (37, 38) or (x, y + 1) not in R or (x, y + 2) not in R or 46 <= y <= 47) and (x, y) in px:
            px[(x, y)] = ('y' if (x // 2 + y) % 3 else 'a') + px[(x, y)][1]
    belt(px, R, WAIST[g] + 1, 'w', 'm')
    return px


N('gakti', _gakti, ['north'], 'robe', 'sleeve fur_cuffs', tags=['gakti', 'tunic', 'embroidered', 'reindeer', 'herder'], roles=['hunter', 'commoner'],
  livery=1)


# ---- occult
def _habit(g):
    px, R = top(g, neck='high', hem=74, fit=2, flare=2)
    W_ = {p for p in R | ell(32, 38, 6, 2) if p[1] <= 47} & (blob([(22.5, 37), (41.5, 37), (40.5, 44), (32, 48.4), (23.5, 44)], 4))
    for (x, y) in W_:                         # the white guimpe: a rounded starched bib, lit upper left
        e = (x, y + 1) not in W_ or (x + 1, y) not in W_
        px[(x, y)] = 'xk' if e and x >= 30 else 'xj' if (x > 35 or y > 44) else 'x1'
    belt(px, R, WAIST[g], 'w', None, 2)
    for (x, y) in path([(30, WAIST[g] + 2), (29, WAIST[g] + 14)]):   # rosary
        px[(x, y)] = 'w1' if y % 2 else 'a1'
    px[(29, WAIST[g] + 15)] = 'a2'
    return px


N('nun_habit', _habit, ['occult', 'castle', 'manor'], 'robe', 'wide sleeve', g='f', tags=['nun', 'habit', 'sister', 'convent', 'abbess'],
  roles=['priest', 'healer'], onepiece=1, livery=1)


def _witch(g):
    px, R = bodice(g, 'sweet', hem=WAIST[g] + 3)
    for y in range(46, WAIST[g] + 2, 2):
        px[(31, y)] = 'a1'
        px[(32, y + 1)] = 'a0'
    for (x, y) in R:
        if (x, y - 1) not in R:
            px[(x, y)] = 'u1'
    px[(36, 49)] = 'a4'                      # a moonstone
    return px


N('witch_dress', _witch, ['occult', 'castle'], 'dress', 'bell wide sleeve', g='f', tags=['witch', 'coven', 'dress', 'hedgewitch', 'sorceress'],
  roles=['mage', 'healer'], onepiece=1)


def _cultist(g):
    px, R = robe_top(g, 'v', slot='k', collar='k', sash_slot=None, hem=76, flare=3)
    px.update(hood_back(g, 'k'))
    belt(px, R, WAIST[g], 'w', None, 2)
    for (x, y) in R:                          # sigil embroidered down the front
        if x in (31, 32) and 48 <= y <= 74 and y % 5 == 0:
            for q in ((x, y), (x - 1, y + 1), (x + 1, y + 1)):
                px[q] = 'n1' if q[0] in (31, 32) else 'a1'
    return px


N('cultist_robe', _cultist, ['occult'], 'robe', 'wide sleeve', tags=['cultist', 'cult', 'hooded', 'robe', 'acolyte', 'ritual'],
  roles=['priest', 'mage', 'thug'], onepiece=1, livery=1)


def _mourning(g):
    px, R = bodice(g, 'high', hem=WAIST[g] + 3)
    Y = {p for p in R if p[1] < 46 and abs(p[0] + .5 - 32) < 9 and p[1] > 37}
    for (x, y) in Y:                          # a sheer yoke: the skin seen through it, one tone darker, a lace scallop
        px[(x, y)] = 's0' if x < 36 else 's3'
    for (x, y) in Y:
        if (x, y + 1) not in Y:
            px[(x, y)] = 't2' if x % 3 else 't1'
            if x % 3 == 1:
                px[(x, y - 1)] = 't1'
    for y in range(46, WAIST[g] + 2, 3):
        px[(32, y)] = 'x0'
    px[(31, 47)] = 'x6'
    px[(31, 48)] = 'x9'                      # cameo
    return px


N('mourning_dress', _mourning, ['occult', 'manor', 'noir'], 'dress', 'sleeve gloves_long', g='f', tags=['mourning', 'widow', 'gothic', 'lace', 'victorian', 'black'],
  roles=['noble'], onepiece=1, pal={'t': '#24202a'})


def _gothic_coat(g):
    px, R = top(g, neck='high', hem=84, fit=2, flare=4)
    S = {p for p in R if p[1] <= 40}
    for (x, y) in poly([(19, 34), (28, 37), (36, 37), (45, 34), (44, 41), (20, 41)]):
        px[(x, y)] = 'k' + ('2' if x < 30 else '1' if x < 36 else '0')        # the tall turned-up collar
    for y in range(42, 64, 4):
        for x in (28, 35):
            px[(x, y)] = 'm2'
            px[(x + (1 if x < 32 else -1), y)] = 'm0'
    front_line(px, R, 32, 42, 84)
    return px


N('gothic_coat', _gothic_coat, ['occult', 'manor', 'neon'], 'top', 'sleeve cuffs', tags=['gothic', 'longcoat', 'vampire', 'hunter', 'coat', 'highcollar'],
  roles=['hunter', 'noble', 'mage'], livery=1)


# ---- sea
def _pirate_coat(g):
    px, R = top(g, neck='deepv', hem=82, fit=2, flare=4, open_=5)
    v_front(px, R, 'u', 37, 52, 26.0)
    for s in (1, -1):                          # big turned-back cuffs of lapel, gold trim, buttons
        f = (lambda x: x) if s == 1 else X
        for y in range(38, 82):
            q = (f(27), y)
            if q in R:
                px[q] = 'a1' if s == 1 else 'a0'
        for y in range(46, 66, 5):
            px[(f(25), y)] = 'a2'
    hem_trim(px, R, 'a', 1)
    sash(px, R, WAIST[g], 'y', 3, knot=True, tails=9, side=-1)
    return px


N('pirate_coat', _pirate_coat, ['sea'], 'top', 'cuffs sleeve rolled', tags=['pirate', 'frockcoat', 'captain', 'buccaneer', 'coat'],
  roles=['sailor', 'thug', 'noble'], livery=1)


def _breton(g):
    px, R = top(g, neck='boat', hem=67)
    stripe_rows(px, {p for p in R if p[1] >= 42}, 4, 2, 'u')
    neckband(px, R)
    return px


N('breton_shirt', _breton, ['sea', 'modern'], 'top', 'sleeve striped', tags=['breton', 'striped', 'marinière', 'sailor', 'stripes'], roles=['sailor', 'commoner'])


def _captain(g):
    px, R = top(g, neck='deepv', hem=72, fit=2)
    v_front(px, R, 'u', 37, 50, 26.5)
    tie(px, 38, 49, 'b')
    lapels(px, R, g, 't', 50, w=2)
    for y in range(52, 70, 5):
        for x in (27, 36):
            px[(x, y)] = 'a2'
    for s in (1, -1):
        f = (lambda x: x) if s == 1 else X
        for x in range(16 if g == 'm' else 19, 25):
            px[(f(x), SHY[g])] = 'a2' if s == 1 else 'a1'
            px[(f(x), SHY[g] + 1)] = 'a0'
    return px


N('captain_coat', _captain, ['sea', 'manor', 'modern'], 'top', 'sleeve cuffs', tags=['captain', 'naval', 'officer', 'admiral', 'reefer'],
  roles=['sailor', 'official', 'guard'], livery=1)


def _pirate_blouse(g):
    px, R = top(g, slot='u', neck='deepv', hem=64, fit=3)
    for (x, y) in path([(29, 39), (31, 50)]) | path([(34, 39), (32, 50)]):
        px[(x, y)] = 'w1'
    C = {p for p in R if 50 <= p[1] <= WAIST[g] + 3 and abs(p[0] + .5 - 32) < 11}
    px.update(lit(C, 't'))
    sash(px, R, WAIST[g] + 1, 'y', 3, knot=True, tails=8, side=1)
    return px


N('pirate_blouse', _pirate_blouse, ['sea', 'frontier', 'castle'], 'top', 'puff rolled', tags=['pirate', 'blouse', 'billowy', 'lacedup', 'corset', 'swashbuckler'],
  roles=['sailor', 'thug', 'performer'])


def _pea(g):
    px, R = top(g, neck='v', hem=72, fit=2, flare=1)
    v_front(px, R, 'u', 38, 46, 28)
    lapels(px, R, g, 't', 46, w=4)
    for y in range(48, 68, 5):
        for x in (27, 36):
            px[(x, y)] = 'x9'
            px[(x, y + 1)] = 'x5'
    front_line(px, R, 34, 46, 72)
    return px


N('pea_coat', _pea, ['sea', 'modern', 'noir', 'north'], 'top', 'sleeve', tags=['peacoat', 'pea', 'reefer', 'doublebreasted', 'wool'], roles=['sailor', 'worker'],
  livery=1)


def _naval(g):
    px, R = top(g, neck='v', hem=66, fit=1)
    C = {p for p in R if (p[1] <= 45 and abs(p[0] + .5 - 32) > 2) or p[1] <= 41}
    reslot(px, C, 'u')
    for (x, y) in R:
        if (x, y) in C and (x, y + 1) not in C:
            px[(x, y)] = 'x1'
    tie(px, 44, 50, 'b', 1.0)
    return px


N('naval_jumper', _naval, ['sea', 'modern'], 'top', 'sleeve', tags=['navy', 'seaman', 'jumper', 'uniform', 'naval'], roles=['sailor', 'guard'], livery=1)


# ---- frontier
def _cowboy(g):
    px, R = top(g, neck='v', hem=66)
    shirt_collar(px, g)
    for s in (1, -1):                          # the pointed western yoke
        f = (lambda x: x) if s == 1 else X
        for (x, y) in path([(18, 46), (24, 47), (27, 50), (30, 46)]):
            if (f(x), y) in px:
                px[(f(x), y)] = 'u1' if s == 1 else 'u0'
    for y in range(44, 66, 4):
        px[(31, y)] = 'x1'
    return px


N('cowboy_shirt', _cowboy, ['frontier'], 'top', 'rolled sleeve', g='m', tags=['western', 'cowboy', 'yoke', 'pearlsnap', 'rancher'],
  roles=['hunter', 'commoner', 'worker'])


def _duster(g):
    px, R = top(g, neck='v', hem=88, fit=2, flare=5, open_=4)
    v_front(px, R, 'u', 38, 50, 27.5)
    shirt_collar(px, g, 't', 1)
    S = {p for p in R if SHY[g] - 2 <= p[1] <= 47}               # the shoulder cape
    sub = lit(S, 't', dirs=SLAB)
    hem_dark(sub, S, '3')
    px.update(sub)
    fold(px, [(23, 62), (20, 87)])
    fold(px, [(41, 62), (44, 87)])
    return px


N('duster', _duster, ['frontier', 'desert', 'neon'], 'top', 'sleeve gloves', tags=['duster', 'longcoat', 'gunslinger', 'drifter', 'coat'],
  roles=['hunter', 'thug', 'guard'], livery=1)


def _prairie(g):
    px, R = bodice(g, 'high', hem=WAIST[g] + 2)
    for (x, y) in R:                          # calico print: tiny sprigs
        if (x * 3 + y * 7) % 11 == 0 and (x, y) in px:
            px[(x, y)] = 'u' + px[(x, y)][1]
    for (x, y) in R:
        if y in (37, 38):
            px[(x, y)] = 'x1' if (x + y) % 2 else 'xj'
    for y in range(41, WAIST[g], 3):
        px[(32, y)] = 'x1'
    return px


N('prairie_bodice', _prairie, ['frontier', 'manor'], 'dress', 'puff sleeve', g='f', tags=['prairie', 'calico', 'homestead', 'pioneer', 'gingham'],
  roles=['commoner', 'healer', 'scholar'], onepiece=1)


def _saloon(g):
    px, R = top(g, slot='t', neck='sweet', hem=WAIST[g] + 3, fit=1)
    px.update(lit(R, 't', gloss=True))
    for (x, y) in R:
        if (x, y - 1) not in R:
            px[(x, y)] = 'x0' if x % 2 else 'x9'           # black lace edge
    for y in range(47, WAIST[g] + 2, 2):
        px[(31, y)] = 'x0'
        px[(32, y + 1)] = 'x9'
    return px


N('saloon_dress', _saloon, ['frontier', 'noir'], 'dress', 'bare short gloves_long', g='f', tags=['saloon', 'cancan', 'showgirl', 'dancehall', 'corset'],
  roles=['performer', 'merchant'], onepiece=1)


def _buckskin(g):
    px, R = top(g, slot='w', neck='v', hem=72, fit=2, flare=1)
    fringe_edge(px, R, 'w', 3)
    for s in (1, -1):                          # fringed chest yoke
        f = (lambda x: x) if s == 1 else X
        for x in range(18, 30, 2):
            for k in range(3):
                px[(f(x), 47 + k + (x - 18) // 4)] = 'w0' if k == 2 else 'w2'
    for (x, y) in ((31, 46), (32, 48), (31, 50)):
        px[(x, y)] = 'a1'
    return px


N('buckskin', _buckskin, ['frontier'], 'top', 'sleeve bracers', tags=['buckskin', 'fringed', 'leather', 'frontiersman', 'trapper', 'deerskin'],
  roles=['hunter', 'commoner'])


def _sheriff_vest(g):
    px, R = top(g, slot='u', neck='v', hem=66)
    shirt_collar(px, g, 'u')
    V = {p for p in R if p[1] >= 41 and abs(p[0] + .5 - 32) > 2 and abs(p[0] + .5 - 32) < (11 if g == 'f' else 13)}
    px.update(lit(V, 'w'))
    pocket(px, 22, 50, 4, 2)
    for (x, y) in ((38, 47), (37, 48), (38, 48), (39, 48), (38, 49), (37, 50), (39, 50)):
        px[(x, y)] = 'a2' if y < 49 else 'a1'              # a tin star
    return px


N('sheriff_vest', _sheriff_vest, ['frontier'], 'top', 'rolled sleeve', tags=['sheriff', 'marshal', 'deputy', 'lawman', 'vest', 'star'],
  roles=['guard', 'official'])


# ---- desert
def _thobe(g):
    px, R = top(g, neck='crew', hem=78, fit=2, flare=1)
    placket(px, R, 32, 39, 48, 'a', 3)
    neckband(px, R, 'a')
    return px


N('thobe', _thobe, ['desert'], 'robe', 'sleeve', g='m', tags=['thobe', 'thawb', 'dishdasha', 'kandura', 'robe'], roles=['merchant', 'commoner', 'noble'],
  onepiece=1, pal={'t': '#ece6da'})


def _kaftan(g):
    px, R = top(g, neck='v', hem=78, fit=3, flare=2)
    for (x, y) in R:                          # embroidered plastron and hem
        if (abs(x + .5 - 32) < 4 and y < 56) or (x, y + 2) not in R:
            if (x, y) in px and (x + y) % 2 == 0:
                px[(x, y)] = 'a' + px[(x, y)][1]
    belt(px, R, WAIST[g], 'y', None, 2)
    return px


N('kaftan', _kaftan, ['desert', 'silk', 'modern'], 'robe', 'wide bell', tags=['kaftan', 'caftan', 'jalabiya', 'abaya', 'embroidered'],
  roles=['merchant', 'noble', 'commoner'], onepiece=1)


def _desert_wrap(g):
    px, R = top(g, neck='high', hem=74, fit=3, flare=3)
    for pts in ([(20, 40), (44, 66)], [(44, 40), (34, 54)]):               # wrapped layers of gauze
        for (x, y) in path(pts):
            if (x, y) in px:
                px[(x, y)] = 't3'
                if (x - 1, y) in px:
                    px[(x - 1, y)] = 't2'
    belt(px, R, WAIST[g], 'w', None, 3)
    return px


N('desert_wrap', _desert_wrap, ['desert', 'frontier', 'scifi'], 'robe', 'arm_wraps sleeve', tags=['wraps', 'nomad', 'bedouin', 'tuareg', 'dune', 'wanderer'],
  roles=['hunter', 'merchant', 'commoner'], onepiece=1)


def _bisht(g):
    px, R = top(g, slot='u', neck='crew', hem=78, fit=2)
    O = (poly([(17, 41), (29, 37), (29, 92), (13, 92)]) if g == 'm' else poly([(19, 42), (29, 37), (29, 92), (15, 92)]))
    O = both(O) - HANDS(g)
    O = {p for p in O if p[1] <= 86}
    sub = lit(O, 't')
    for (x, y) in O:
        if (x, y) in sub and ((x + 1, y) not in O or (x - 1, y) not in O) and abs(x + .5 - 32) < 6:
            sub[(x, y)] = 'a2' if x < 32 else 'a1'
    hem_dark(sub, O)
    px.update(sub)
    return px


N('bisht', _bisht, ['desert'], 'robe', 'wide', g='m', tags=['bisht', 'cloak', 'sheikh', 'emir', 'gold', 'trim'], roles=['noble', 'official', 'merchant'],
  onepiece=1, livery=1)


def _dancer(g):
    px, R = top(g, neck='sweet', hem=53, fit=0)
    for (x, y) in R:
        if (x, y + 1) not in R:
            for k in range(1, 3):
                if x % 2 == 0:
                    px[(x, y + k)] = 'a2' if k == 1 else 'a0'      # coin fringe
    return px


N('dancer_top', _dancer, ['desert', 'silk'], 'top', 'bare wide', g='f', tags=['dancer', 'bellydance', 'coins', 'choli'], roles=['performer'])


# ---- scifi
def _flight(g):
    px, R = top(g, neck='high', hem=67, fit=1)
    zipper(px, R, 38, 67)
    pocket(px, 22, 46, 5, 4)
    pocket(px, 37, 46, 5, 4)
    for (x, y) in ((38, 41), (39, 41), (40, 41), (38, 42), (39, 42), (40, 42)):
        px[(x, y)] = 'y1' if y == 41 else 'u1'           # mission patch
    belt(px, R, WAIST[g], 't', 'm')
    return px


N('flight_suit', _flight, ['scifi', 'modern', 'neon'], 'top', 'sleeve gloves', tags=['flightsuit', 'pilot', 'jumpsuit', 'aviator', 'astronaut'],
  roles=['worker', 'guard', 'courier'], onepiece=1, livery=1)


def _spacesuit(g):
    px, R = top(g, neck='turtle', hem=70, fit=3)
    sub = {}
    for k, (y0, y1) in enumerate(((36, 46), (47, 56), (57, 64), (65, 70))):
        S = {p for p in R if y0 <= p[1] <= y1}
        sub.update(lit(S, 't', dirs=SLAB))
    px.update(sub)
    C = poly([(26, 46), (38, 46), (38, 54), (26, 54)])       # the chest control unit
    px.update(lit(C, 'm', dirs=SLAB))
    for q in ((28, 49), (30, 49), (33, 50), (35, 51)):
        px[q] = 'n2' if q[0] < 32 else 'y1'
    for (x, y) in poly([(24, 36), (40, 36), (40, 39), (24, 39)]):
        px[(x, y)] = 'm' + ('2' if x < 30 else '1' if x < 36 else '0')        # helmet ring
    return px


N('space_suit', _spacesuit, ['scifi'], 'armor', 'gloves sleeve', tags=['spacesuit', 'eva', 'pressure', 'astronaut', 'vacsuit'], roles=['worker', 'scholar'],
  onepiece=1)


def _star_tunic(g):
    px, R = top(g, neck='crew', hem=68, fit=1)
    for (x, y) in R:
        if y < 46 and (x, y) in px:
            px[(x, y)] = 'u' + px[(x, y)][1]                # colour-block shoulders = department colour
    for (x, y) in R:
        if y == 46:
            px[(x, y)] = 'x9'
    for (x, y) in ((24, 49), (25, 48), (26, 49), (25, 50), (25, 49)):
        px[(x, y)] = 'a2' if (x, y) == (25, 48) else 'a1'   # insignia
    return px


N('starship_uniform', _star_tunic, ['scifi'], 'top', 'sleeve', tags=['starfleet', 'crew', 'uniform', 'starship', 'officer', 'tunic'],
  roles=['official', 'guard', 'scholar', 'healer', 'worker'], livery=1)


def _plugsuit(g):
    px, R = top(g, neck='turtle', hem=72, fit=0)
    px.update(lit(R, 't', gloss=True))
    for (x, y) in R:
        if (37 <= y <= 39) or (x in (24, 39) and 48 < y < 60):
            px[(x, y)] = 'm' + px[(x, y)][1]
    for s in (1, -1):
        cx = 24 if s == 1 else 39
        px.update(lit(ell(cx + 0.5, 46, 2.4, 2.0), 'u', dirs=SPHERE))
    px[(31, 52)] = 'n2'
    px[(32, 52)] = 'n1'
    return px


N('pilot_suit', _plugsuit, ['scifi', 'neon'], 'top', 'gloves sleeve', tags=['plugsuit', 'mecha', 'pilot', 'bodysuit', 'interface'],
  roles=['guard', 'athlete'], onepiece=1, livery=1)


def _exo(g):
    px, R = top(g, slot='u', neck='high', hem=68, fit=1)
    F = {p for p in R if abs(p[0] + .5 - 32) < 10 and 44 <= p[1] <= 62}
    px.update(lit(F, 'm', gloss=True))
    for y in range(44, 63, 3):
        for x in (31, 32):
            px[(x, y)] = 'm3'
    for (x, y) in path([(23, 44), (23, 62)]) | path([(40, 44), (40, 62)]):
        px[(x, y)] = 'n1' if y % 3 else 'm3'
    return px


N('exo_frame', _exo, ['scifi', 'neon'], 'armor', 'chrome_arms gauntlets sleeve', tags=['exosuit', 'exoskeleton', 'powerarmor', 'mech', 'frame', 'marine'],
  roles=['guard', 'worker'], livery=1)

# ---------------------------------------------------------------------------------------------- sleeves
def _elbow_fold(px, g, s=1):
    for side in (1, -1):
        f = (lambda x: x) if side == 1 else X
        e = ext(ARM(g), ELBOW[g])
        if e:
            fold(px, [(f(e[0] + 1), ELBOW[g] - 1), (f(e[1]), ELBOW[g] + 1)] if side == 1 else [(f(e[1]), ELBOW[g] + 1), (f(e[0] + 1), ELBOW[g] - 1)])
    return px


def _sleeve(g):
    px = sleeves(g, WRIST[g], cuff=2)
    return _elbow_fold(px, g)


part('sleeves', 'sleeve', _sleeve, tags=['sleeves', 'longsleeve'])
part('sleeves', 'sleeve_alt', lambda g: _elbow_fold(sleeves(g, WRIST[g], slot='u', cuff=2), g), tags=['sleeves', 'undershirt'])
part('sleeves', 'short', lambda g: sleeves(g, 50 if g == 'f' else 51, cuff=1), tags=['short', 'shortsleeve'])


def _bare(g):
    """sleeveless: only the armhole binding at the shoulder"""
    px = {}
    for side in (1, -1):
        f = (lambda x: x) if side == 1 else X
        e = ext(T_(g), SHY[g] + 1)
        for k, y in enumerate(range(SHY[g] - 1, SHY[g] + 2)):
            x = (e[0] + 4 + k) if g == 'f' else (e[0] + 5 + k)
            px[(f(x), y)] = 't0'
    return px


part('sleeves', 'bare', _bare)


def _rolled(g):
    y1 = ELBOW[g] - 1
    px = sleeves(g, y1)
    for side in (1, -1):                     # the roll: a thick lit band with a crease
        L = {p for p in sleeve_cut(g, y1 + 1, 2) if p[1] >= y1 - 2}
        S = L if side == 1 else mirror(L)
        sub = lit(S, 't', dirs=SLAB)
        tn(sub, {p for p in S if p[1] == y1 - 1}, '0')
        px.update(sub)
    return px


part('sleeves', 'rolled', _rolled, tags=['rolled', 'rolledup'])
part('sleeves', 'wide', lambda g: sleeves(g, WRIST[g] + 5, flare=6, cuff=2, cuff_slot='u'), tags=['wide', 'hanging', 'flowing'])


def _puff(g):
    px = sleeves(g, WRIST[g], cuff=2, cuff_slot='u')
    for side in (1, -1):
        A = ARM(g)
        e = ext(A, SHY[g] + 4)
        S = ell(e[0] + (e[1] - e[0]) / 2 + 0.5, SHY[g] + 4.5, 4.6, 5.2)
        S = S if side == 1 else mirror(S)
        sub = lit(S, 't', dirs=SPHERE)
        for (x, y) in S:                     # gathers: short vertical creases into the band
            if y > SHY[g] + 5 and x % 2 == 0:
                sub[(x, y)] = 't' + _DN[sub[(x, y)][1]]
        px.update(sub)
    return px


part('sleeves', 'puff', _puff, tags=['puffed', 'puff', 'gigot'])


def _cuffs(g):
    px = sleeves(g, WRIST[g], cuff=4, cuff_slot='u')
    for side in (1, -1):
        f = (lambda x: x) if side == 1 else X
        e = ext(ARM(g), WRIST[g] - 2)
        px[(f(e[0] + 1), WRIST[g] - 2)] = 'a2'
    return _elbow_fold(px, g)


part('sleeves', 'cuffs', _cuffs, tags=['cuffs', 'cufflinks'])


def _striped(g):
    px = sleeves(g, WRIST[g], cuff=2)
    S = sleeve_cut(g, WRIST[g] - 2)
    stripe_rows(px, both(S), 4, 2, 'u')
    return px


part('sleeves', 'striped', _striped)


def _gloves_hand(g, slot='w', y0=None, gloss=False):
    """gloves: the hand shape (+ wrist) in leather / cloth, with the finger gaps of the body kept."""
    out = {}
    for side in (1, -1):
        Hd = _SH[g]['hand'] if side == 1 else mirror(_SH[g]['hand'])
        A = ARM(g) if side == 1 else mirror(ARM(g))
        S = Hd | {p for p in grow(A, 1) if p[1] >= (y0 or WRIST[g] - 1)}
        sub = lit(S, slot, gloss=gloss)
        kn = min(y for _, y in Hd) + 4
        xs = sorted({x for x, y in Hd})
        for x in (xs[0] + 2, xs[0] + 4):
            for y in range(kn + 3, max(y for _, y in Hd) + 1):
                if (x, y) in sub:
                    sub[(x, y)] = slot + '3'
        for x in xs:
            if (x, kn) in sub:
                sub[(x, kn)] = slot + '2'
        out.update(sub)
    return out


part('sleeves', 'gloves', lambda g: merge(sleeves(g, WRIST[g], cuff=2), _gloves_hand(g)), tags=['gloves', 'gloved'])
part('sleeves', 'gloves_long', lambda g: _gloves_hand(g, 'u', 46 if g == 'f' else 45, gloss=True), tags=['gloves', 'opera', 'evening'])


def _bracers(g):
    px = sleeves(g, WRIST[g], cuff=0)
    for side in (1, -1):
        A = ARM(g) if side == 1 else mirror(ARM(g))
        S = {p for p in grow(A, 1) if ELBOW[g] + 2 <= p[1] <= WRIST[g]}
        sub = lit(S, 'w')
        for y in (ELBOW[g] + 4, WRIST[g] - 2):              # buckled straps
            for p in S:
                if p[1] == y:
                    sub[p] = 'a1' if sub[p][1] in '24' else 'a0'
        px.update(sub)
    return px


part('sleeves', 'bracers', _bracers, tags=['bracers', 'vambraces', 'armguards'])


def _gauntlets(g):
    px = sleeves(g, WRIST[g], slot='u')
    for side in (1, -1):
        A = ARM(g) if side == 1 else mirror(ARM(g))
        Hd = _SH[g]['hand'] if side == 1 else mirror(_SH[g]['hand'])
        S = {p for p in grow(A, 1) if ELBOW[g] + 1 <= p[1]} | grow(Hd, 0)
        sub = lit(S, 'm', gloss=True)
        plates(sub, S, 'm', 3, ELBOW[g] + 1, WRIST[g] + 7)
        px.update(sub)
    return px


part('sleeves', 'gauntlets', _gauntlets, tags=['gauntlets', 'armored', 'plate'])


def _pauldrons(g):
    px = sleeves(g, WRIST[g], slot='u')
    for side in (1, -1):
        A = ARM(g)
        e = ext(A, SHY[g] + 3)
        cx = (e[0] + e[1]) / 2 + 0.5
        S = set()
        for k in range(3):                    # three stacked lames, each a shallow dome
            S |= {p for p in ell(cx - 0.4, SHY[g] + 2 + k * 3.2, 6.2 - k * 0.4, 3.4)}
        S = {p for p in S if p[1] >= SHY[g] - 2}
        S = S if side == 1 else mirror(S)
        sub = lit(S, 'm', dirs=SPHERE)
        for k in range(1, 3):
            for (x, y) in S:
                if y == int(SHY[g] + 2 + k * 3.2) - 3 and (x, y - 1) in S:
                    sub[(x, y)] = 'm3'
        px.update(sub)
    return px


part('sleeves', 'pauldrons', _pauldrons, tags=['pauldrons', 'spaulders', 'shoulderplates'])


def _cyber_arm(g):
    out = {}
    for side in (1, -1):
        A = ARM(g) if side == 1 else mirror(ARM(g))
        Hd = _SH[g]['hand'] if side == 1 else mirror(_SH[g]['hand'])
        S = {p for p in A if p[1] >= ELBOW[g] - 3} | Hd
        sub = lit(S, 'm', gloss=True)
        e = ext(S, ELBOW[g] + 3)
        for y in range(ELBOW[g], WRIST[g] + 1, 4):           # panel seams and a glowing line
            for p in S:
                if p[1] == y:
                    sub[p] = 'm3'
        for y in range(ELBOW[g] + 1, WRIST[g]):
            q = ((e[0] + 1) if side == 1 else (e[1] - 1), y)
            if q in sub:
                sub[q] = 'n2' if y % 4 == 1 else 'n1'
        if side == 1:                        # one prosthetic arm (the left); `chrome_arms` is both
            out.update(sub)
    return out


part('sleeves', 'cyber_arm', _cyber_arm, tags=['prosthetic', 'implant', 'cyberarm', 'cybernetic', 'robotic'])


def _chrome_arms(g):
    out = {}
    for side in (1, -1):
        A = ARM(g) if side == 1 else mirror(ARM(g))
        Hd = _SH[g]['hand'] if side == 1 else mirror(_SH[g]['hand'])
        S = A | Hd
        sub = lit(S, 'm', gloss=True)
        for y in (SHY[g] + 6, ELBOW[g], WRIST[g]):
            for p in S:
                if p[1] == y:
                    sub[p] = 'm3'
        for y in range(SHY[g] + 7, WRIST[g], 2):
            e = ext(S, y)
            if e:
                sub[((e[0] + e[1]) // 2, y)] = 'n1'
        out.update(sub)
    return out


part('sleeves', 'chrome_arms', _chrome_arms, tags=['prosthetic', 'implant', 'chrome', 'cybernetic'])


def _bandaged(g):
    out = {}
    for side in (1, -1):
        A = ARM(g) if side == 1 else mirror(ARM(g))
        S = {p for p in A if ELBOW[g] + 1 <= p[1] <= WRIST[g] + 2}
        S |= {p for p in (_SH[g]['hand'] if side == 1 else mirror(_SH[g]['hand'])) if p[1] <= WRIST[g] + 5}
        for (x, y) in S:                     # wrapped strips: diagonal bands
            out[(x, y)] = 'xf' if (y + (x // 2)) % 3 else 'x6'
    return out


part('sleeves', 'bandaged', _bandaged, tags=['bandaged', 'wrapped', 'bandages'])


def _armband(g):
    px = sleeves(g, 50 if g == 'f' else 51)
    for side in (1, -1):
        A = ARM(g) if side == 1 else mirror(ARM(g))
        S = {p for p in grow(A, 1) if 47 <= p[1] <= 49}
        px.update(lit(S, 'y'))
    return px


part('sleeves', 'armband', _armband, tags=['armband', 'brassard'])


def _tattooed(g):
    px = sleeves(g, 50 if g == 'f' else 51)
    for side in (1, -1):
        A = ARM(g) if side == 1 else mirror(ARM(g))
        for (x, y) in A:
            if 52 <= y <= WRIST[g] and math.sin(y * 0.7 + x * 1.3) > 0.35:
                px[(x, y)] = 'i0'
    return px


part('sleeves', 'tattooed', _tattooed, tags=['tattoo', 'tattooed', 'inked'])


def _fur_cuffs(g):
    px = sleeves(g, WRIST[g])
    for side in (1, -1):
        A = ARM(g) if side == 1 else mirror(ARM(g))
        S = {p for p in grow(A, 2) if WRIST[g] - 4 <= p[1] <= WRIST[g]}
        fur(px, S, 'u', 11 + side)
    return px


part('sleeves', 'fur_cuffs', _fur_cuffs, tags=['fur', 'furtrim'])

# ---------------------------------------------------------------------------------------------- NEW sleeves
def NS(name, fn, at, g='', tags=(), **kw):
    part('sleeves', name, fn, at=list(at), g=g, tags=list(tags), **kw)


NS('bell', lambda g: sleeves(g, WRIST[g] + 3, flare=4, cuff=1, cuff_slot='a'), ['manor', 'occult', 'castle', 'desert'],
   tags=['bell', 'flared', 'trumpet'])


def _water(g):
    """xianxia 'water sleeves': very long and wide, hanging past the hands, a lining edge."""
    px = sleeves(g, WRIST[g] + 9, flare=8, cuff=2, cuff_slot='u')
    for side in (1, -1):
        f = (lambda x: x) if side == 1 else X
        e = ext(ARM(g), ELBOW[g])
        fold(px, [(f(e[0] - 2), ELBOW[g] + 2), (f(e[0] - 5), WRIST[g] + 7)] if side == 1 else [(f(e[0] - 5), WRIST[g] + 7), (f(e[0] - 2), ELBOW[g] + 2)])
    return px


NS('water_sleeves', _water, ['silk'], tags=['water', 'flowing', 'long', 'trailing', 'hanfu'])


def _juliet(g):
    px = sleeves(g, WRIST[g], cuff=0)
    for side in (1, -1):
        A = ARM(g)
        e = ext(A, SHY[g] + 4)
        S = ell((e[0] + e[1]) / 2 + 0.5, SHY[g] + 5, 4.0, 4.6)
        S = S if side == 1 else mirror(S)
        px.update(lit(S, 't', dirs=SPHERE))
    for side in (1, -1):                          # point over the back of the hand
        f = (lambda x: x) if side == 1 else X
        e = ext(_SH[g]['hand'], WRIST[g] + 1)
        for k in range(3):
            for x in range(e[0] + k, e[1] + 1 - k):
                px[(f(x), WRIST[g] + 1 + k)] = 't0' if k == 2 else 't1'
    return px


NS('juliet', _juliet, ['castle', 'manor', 'occult'], g='f', tags=['juliet', 'medieval', 'pointed', 'renaissance'])


def _cap(g):
    px = sleeves(g, SHY[g] + 5, cuff=1, cuff_slot='a')
    return px


NS('cap', _cap, ['any'], tags=['cap', 'capsleeve', 'shortsleeve'])


def _slashed(g):
    px = _puff(g)
    for side in (1, -1):
        A = ARM(g)
        e = ext(A, SHY[g] + 4)
        S = ell((e[0] + e[1]) / 2 + 0.5, SHY[g] + 4.5, 4.6, 5.2)
        S = S if side == 1 else mirror(S)
        for (x, y) in S:
            if x % 3 == 0 and (x, y) in px:
                px[(x, y)] = 'u' + px[(x, y)][1]
    return px


NS('slashed', _slashed, ['castle', 'manor'], tags=['slashed', 'puffed', 'landsknecht', 'renaissance'])


def _fingerless(g):
    px = merge(sleeves(g, WRIST[g], cuff=1), _gloves_hand(g))
    for side in (1, -1):
        Hd = _SH[g]['hand'] if side == 1 else mirror(_SH[g]['hand'])
        kn = min(y for _, y in Hd) + 5
        for (x, y) in Hd:
            if y > kn:
                px.pop((x, y), None)
            elif y == kn:
                px[(x, y)] = 'w0'
    return px


NS('fingerless', _fingerless, ['neon', 'modern', 'frontier', 'sea'], tags=['fingerless', 'gloves', 'mitts', 'punk'])


def _ruffled(g):
    px = sleeves(g, WRIST[g], cuff=0, slot='u')
    for side in (1, -1):
        A = ARM(g) if side == 1 else mirror(ARM(g))
        S = {p for p in grow(A, 2) if WRIST[g] - 1 <= p[1] <= WRIST[g] + 2}
        sub = lit(S, 'u')
        for (x, y) in S:
            if (x + y) % 2 == 0:
                sub[(x, y)] = 'u2'
        px.update(sub)
    return px


NS('ruffled', _ruffled, ['sea', 'manor', 'castle'], tags=['ruffled', 'lace', 'frilled', 'jabot', 'cuffs'])


def _arm_wraps(g):
    px = {}
    for side in (1, -1):
        A = ARM(g) if side == 1 else mirror(ARM(g))
        S = {p for p in grow(A, 1) if ELBOW[g] - 1 <= p[1] <= WRIST[g] + 1}
        sub = lit(S, 'u')
        for (x, y) in S:
            if (y * 2 + x) % 5 == 0:
                sub[(x, y)] = 'u0'
            elif (y * 2 + x) % 5 == 1:
                sub[(x, y)] = 'u2' if side == 1 else 'u1'
        px.update(sub)
    return px


NS('arm_wraps', _arm_wraps, ['silk', 'desert', 'frontier'], tags=['wraps', 'wrapped', 'handwraps', 'bandages', 'fighter'])


def _lace(g):
    px = sleeves(g, WRIST[g] + 1, flare=2)
    out = {}
    for (x, y), t in px.items():
        if (x + y) % 2 == 0 or y > WRIST[g] - 1 or y < SHY[g] + 2:
            out[(x, y)] = t
    return out


NS('lace_sleeves', _lace, ['occult', 'manor', 'noir'], g='f', tags=['lace', 'sheer', 'gothic', 'mesh'])


def _fur_sleeves(g):
    px = sleeves(g, WRIST[g], fit=2)
    out = {}
    for side in (1, -1):
        S = {p for p in px if (p[0] < 32) == (side == 1)}
        fur(out, S, 't', 31 + side, 3.0)
    return out


NS('fur_sleeves', _fur_sleeves, ['north', 'frontier'], tags=['fur', 'pelt', 'hide', 'furry'])


def _mesh_sleeves(g):
    out = {}
    for (x, y), t in sleeves(g, WRIST[g], fit=0).items():
        if (x + y) % 2 == 0:
            out[(x, y)] = t
    return out


NS('mesh_sleeves', _mesh_sleeves, ['neon', 'modern'], tags=['mesh', 'fishnet', 'netted', 'punk'])


def _suit_sleeves(g):
    px = sleeves(g, WRIST[g], fit=2, slot='t')
    for side in (1, -1):
        A = ARM(g)
        for cy, r in ((SHY[g] + 4, 4.4), (ELBOW[g], 2.8)):
            e = ext(A, int(cy))
            S = ell((e[0] + e[1]) / 2 + 0.5, cy, r, r * 0.9)
            S = S if side == 1 else mirror(S)
            px.update(lit(S, 'm', dirs=SPHERE))
    return merge(px, _gloves_hand(g, 'm'))


NS('suit_sleeves', _suit_sleeves, ['scifi'], tags=['spacesuit', 'armored', 'joints', 'pressure'])


def _leather_sleeves(g):
    px = sleeves(g, WRIST[g], slot='w', cuff=2)
    for side in (1, -1):
        f = (lambda x: x) if side == 1 else X
        e = ext(ARM(g), SHY[g] + 6)
        for y in range(SHY[g] + 2, WRIST[g], 4):
            q = (f(e[0] + 1), y)
            if q in px:
                px[q] = 'm2'
    return _elbow_fold(px, g)


NS('leather_sleeves', _leather_sleeves, ['frontier', 'neon', 'modern', 'north', 'castle'], tags=['leather', 'studded', 'biker'])


def _sleeve_robe(g):
    px = sleeves(g, WRIST[g] + 2, flare=3, cuff=2, cuff_slot='a')
    return px


NS('robe_sleeves', _sleeve_robe, ['occult', 'castle', 'desert', 'silk'], tags=['robe', 'loose', 'trimmed'])

# ---------------------------------------------------------------------------------------------- lower
part('lower', 'pants', lambda g: pants(g), tags=['pants', 'trousers'])


def _jeans(g):
    px, R = pants(g, crease=False)
    for s in (1, -1):                        # top-stitched pockets and side seams
        f = (lambda x: x) if s == 1 else X
        for (x, y) in path([(21, WAIST[g] + 3), (25, WAIST[g] + 6)]):
            if (f(x), y) in px:
                px[(f(x), y)] = 'a0'
        seam(px, [(f(ext(LEGS(g), 76)[0] + 1), 74), (f(ext(LEGS(g), 86)[0] + 1), 86)])
    px[(26, WAIST[g] + 1)] = 'm2'
    belt(px, R, WAIST[g], 'w', 'm', 2)
    return px


part('lower', 'jeans', _jeans, tags=['jeans', 'denim'])
part('lower', 'slacks', lambda g: pants(g, fit=1, crease=True), tags=['slacks', 'trousers', 'dress'])
part('lower', 'baggy', lambda g: pants(g, fit=2, flare=1.5, crease=False), tags=['pants', 'baggy', 'loose', 'wide'])


def _shorts(g):
    px, R = pants(g, hem=76, crease=False)
    return px


part('lower', 'shorts', _shorts)


def _cargo(g):
    px, R = pants(g, fit=2, crease=False)
    for s in (1, -1):
        f = (lambda x: x) if s == 1 else X
        x0 = 19 if g == 'f' else 19
        pocket(px, f(x0) if s == 1 else f(x0) - 4, 75, 5, 5)
    belt(px, R, WAIST[g], 'w', 'm')
    return px


part('lower', 'cargo', _cargo)


def _leggings(g):
    px, R = pants(g, fit=0, crease=False, fly=False)
    return px


part('lower', 'leggings', _leggings)


def _track_pants(g):
    px, R = pants(g, fit=2, crease=False, fly=False)
    for s in (1, -1):
        f = (lambda x: x) if s == 1 else X
        for y in range(WAIST[g] + 2, ANKLE):
            e = ext(R, y)
            if e:
                q = (e[0] + 1, y) if s == 1 else (e[1] - 1, y)
                if q in px:
                    px[q] = 'u2' if s == 1 else 'u1'
    band_rows(px, R, ANKLE - 2, ANKLE, 'b')
    return px


part('lower', 'track_pants', _track_pants)


def _work_pants(g):
    px, R = pants(g, fit=2, crease=False)
    for s in (1, -1):                        # knee pads
        S = ell(26, KNEE, 3.4, 2.4)
        S = S if s == 1 else mirror(S)
        px.update(lit(S, 'w', dirs=SPHERE))
    belt(px, R, WAIST[g], 'w', 'm')
    return px


part('lower', 'work_pants', _work_pants)


def _stripes(g):
    px, R = pants(g, fit=1, crease=False)
    for (x, y) in R:
        if (x // 2) % 2 == 0 and (x, y) in px and y > WAIST[g] + 1:
            px[(x, y)] = 'u' + px[(x, y)][1]
    return px


part('lower', 'stripes', _stripes)


def _torn(g):
    px, R = pants(g, hem=82, crease=False)
    rg = K.rnd(5)
    for (x, y) in list(R):
        if (x, y + 1) not in R and rg.random() < 0.45:
            px.pop((x, y), None)
    for c in ((24, 78), (38, 74)):
        for (x, y) in ell(c[0], c[1], 1.6, 1.0):
            px[(x, y)] = 's1'
    return px


part('lower', 'torn', _torn, tags=['rags', 'torn', 'ripped'])


# skirts
part('lower', 'skirt_short', lambda g: skirt(g, 76, 2.5, nfold=3), tags=['skirt', 'miniskirt'])
part('lower', 'skirt_long', lambda g: skirt(g, 91, 6.0, nfold=4), clipfoot=1, tags=['skirt', 'long'])


def _pleated(g):
    px, R = skirt(g, 79, 3.5, nfold=0)
    for (x, y) in R:                         # knife pleats: a dark crease every 3 px, its lit ridge
        if y > HIPY[g] - 4 and (x, y) in px:
            k = (x - 1) % 3
            if k == 0:
                px[(x, y)] = 'b' + _DN[px[(x, y)][1]]
            elif k == 1 and y > HIPY[g]:
                px[(x, y)] = 'b' + _UP[px[(x, y)][1]]
    return px


part('lower', 'skirt_pleated', _pleated)


def _pencil(g):
    px, R = skirt(g, 81, -1.0, nfold=0)
    seam(px, [(38, 76), (38, 81)])
    return px


part('lower', 'pencil_skirt', _pencil)


def _tiered(g):
    px, R = skirt(g, 91, 8.0, nfold=4, wave=1)
    for yy in (74, 82):                      # the ruffled tiers
        for (x, y) in R:
            if y == yy:
                px[(x, y)] = 'b0'
            if y == yy + 1 and (x, y) in px:
                px[(x, y)] = 'b2' if x % 3 else 'b1'
    return px


part('lower', 'tiered_skirt', _tiered, clipfoot=1)


def _gown_skirt(g):
    px, R = skirt(g, 92, 11.0, nfold=6)
    hem_trim(px, R, 'a', 1)
    return px


part('lower', 'gown_skirt', _gown_skirt, clipfoot=1, tags=['gown', 'ballgown', 'skirt'])


def _robe_long(g):
    px, R = skirt(g, 92, 3.5, nfold=3)
    front_line(px, R, 32, WAIST[g] + 2, 92)
    return px


part('lower', 'robe_long', _robe_long, clipfoot=1)


def _robe_split(g):
    px, R = skirt(g, 92, 4.0, nfold=2)
    for (x, y) in poly([(32, 74), (33, 74), (36, 93), (28, 93)]):         # the front split shows the trousers (u)
        if (x, y) in px:
            px[(x, y)] = 'u' + ('0' if x > 32 else '1')
    hem_trim(px, R, 'a', 1)
    return px


part('lower', 'robe_split', _robe_split, clipfoot=1)


def _coat_tails(g):
    px, R = pants(g)
    T = both(poly([(21, 64), (30, 64), (28, 84), (22, 86), (18.5, 82)]))
    sub = lit(T, 't')
    hem_dark(sub, T)
    px.update(sub)
    return px


part('lower', 'coat_tails', _coat_tails, tags=['tails', 'tailcoat'])


def _tunic_hem(g):
    px, R = pants(g, fit=0, crease=False, fly=False)
    S = skirt_cut(g, 76, 2.0)
    sub = lit(S, 't')
    hem_dark(sub, S)
    for (x, y) in path([(32, 70), (32, 77)]):
        if (x, y) in sub:
            sub[(x, y)] = 't3'
    px.update(sub)
    return px


part('lower', 'tunic_hem', _tunic_hem)


def _hakama(g):
    px, R = pants(g, fit=2, flare=5, crease=False, fly=False, hem=92)
    for (x, y) in R:                          # the hakama's deep pleats
        if y > WAIST[g] + 4 and (x, y) in px and x % 4 == 1:
            px[(x, y)] = 'b' + _DN[px[(x, y)][1]]
    band_rows(px, R, WAIST[g], WAIST[g] + 2, 'b')
    return px


part('lower', 'hakama', _hakama, clipfoot=1)


def _loincloth(g):
    px = {}
    S = both(poly([(26, WAIST[g] + 2), (32, WAIST[g] + 2), (32, 84), (28, 84)]))
    px.update(lit(S, 'b'))
    B = {p for p in grow(T_(g), 1) if WAIST[g] + 1 <= p[1] <= WAIST[g] + 3}
    belt(px, B, WAIST[g] + 1, 'w', None, 3)
    fold(px, [(29, 72), (30, 83)])
    return px


part('lower', 'loincloth', _loincloth)


def _apron_long(g):
    px, R = pants(g)
    A = apron_shape(g, WAIST[g] + 1, 86, 9.0)
    sub = lit(A, 'u')
    hem_dark(sub, A)
    for pts in ([(28, WAIST[g] + 4), (26, 86)], [(35, WAIST[g] + 4), (37, 86)], [(31, 70), (31, 86)]):
        fold(sub, pts)
    px.update(sub)
    band_rows(px, A | R, WAIST[g], WAIST[g] + 1, 'u')
    for (x, y) in path([(39, WAIST[g] + 1), (41, WAIST[g] + 8)]) | path([(40, WAIST[g] + 1), (43, WAIST[g] + 7)]):
        px[(x, y)] = 'u1'                       # the apron strings' bow
    return px


part('lower', 'apron_long', _apron_long)


def _kilt(g):
    px, R = skirt(g, 80, 3.0, nfold=0)
    plaid(px, R, 4, 4, 'y')
    for (x, y) in R:
        if y > HIPY[g] and x % 3 == 0 and (x, y) in px:
            px[(x, y)] = px[(x, y)][0] + _DN[px[(x, y)][1]]
    belt(px, R, WAIST[g], 'w', 'm')
    # sporran
    S = blob([(29, 66), (35, 66), (35.4, 71), (32, 73), (28.6, 71)], 4)
    px.update(lit(S, 'w', dirs=SPHERE))
    return px


part('lower', 'kilt', _kilt, tags=['kilt', 'tartan', 'plaid'])


def _chaps(g):
    px, R = pants(g, crease=False, slot='b')
    for s in (1, -1):
        S = {p for p in grow(_SH[g]['leg'], 2) if CROTCH - 2 <= p[1] <= ANKLE}
        S = S if s == 1 else mirror(S)
        S -= {p for p in S if (p[0] > 28 if s == 1 else p[0] < 35)}
        sub = lit(S, 'w')
        px.update(sub)
        fringe_edge(px, {p for p in S}, 'w', 0)
        for y in range(CROTCH, ANKLE, 2):
            e = ext(S, y)
            if e:
                q = (e[0] - 1, y) if s == 1 else (e[1] + 1, y)
                px[q] = 'w0'
    belt(px, R, WAIST[g], 'w', 'm')
    return px


part('lower', 'chaps', _chaps)


def _cyber_legs(g):
    px, R = pants(g, fit=0, crease=False, fly=False, slot='m')
    px.update(lit(R, 'm', gloss=True))
    for y in (KNEE - 1, KNEE + 1):
        for (x, yy) in R:
            if yy == y:
                px[(x, y)] = 'm3'
    for s in (1, -1):
        for y in range(CROTCH + 2, ANKLE, 3):
            q = (23, y) if s == 1 else (40, y)
            if q in px:
                px[q] = 'n1'
    return px


part('lower', 'cyber_legs', _cyber_legs)


def _fur_wrap(g):
    px, R = pants(g, crease=False)
    S = skirt_cut(g, 78, 2.5)
    fur(px, S, 'u', 21)
    belt(px, S, WAIST[g], 'w', None)
    return px


part('lower', 'fur_wrap', _fur_wrap)


def _tasset(g):
    px, R = pants(g, crease=False)
    S = skirt_cut(g, 78, 3.0)
    px.update(lit(S, 'm', gloss=True))
    plates(px, S, 'm', 4, WAIST[g] + 2, 80)
    front_line(px, S, 32, WAIST[g] + 3, 79)
    return px


part('lower', 'tasset', _tasset)


def _cuisses(g):
    px, R = pants(g, crease=False, slot='u')
    for s in (1, -1):
        S = {p for p in grow(_SH[g]['leg'], 1) if CROTCH - 2 <= p[1] <= ANKLE - 1}
        S = S if s == 1 else mirror(S)
        sub = lit(S, 'm', gloss=True)
        plates(sub, S, 'm', 5, CROTCH - 2, ANKLE)
        K_ = ell(26 if s == 1 else 38, KNEE, 3.0, 2.4)
        sub.update(lit(K_, 'm', dirs=SPHERE))
        px.update(sub)
    return px


part('lower', 'cuisses', _cuisses)


def _tech_pants(g):
    px, R = pants(g, fit=1, crease=False)
    for s in (1, -1):
        f = (lambda x: x) if s == 1 else X
        for y in (74, 82):                   # strapped thighs and shins
            for x in range(20, 30):
                if (f(x), y) in px:
                    px[(f(x), y)] = 'a1' if s == 1 else 'a0'
        px[(f(21), 75)] = 'n1'
    return px


part('lower', 'tech_pants', _tech_pants)

# ---------------------------------------------------------------------------------------------- NEW lower
def NL(name, fn, at, fits='top', g='', tags=(), **kw):
    part('lower', name, fn, at=list(at), fits=fits, g=g, tags=list(tags), **kw)


# silk
def _mamian(g):
    px, R = skirt(g, 91, 7.0, nfold=0)
    for (x, y) in R:                          # the horse-face skirt: flat front panel, pleated sides, a woven hem band
        if abs(x + .5 - 32) > 5 and x % 3 == 0 and y > WAIST[g] + 3 and (x, y) in px:
            px[(x, y)] = 'b' + _DN[px[(x, y)][1]]
        if y >= 86 and (x, y) in px:
            px[(x, y)] = 'a' + px[(x, y)][1]
    for (x, y) in path([(27, 72), (27, 86)]) | path([(36, 72), (36, 86)]):
        px[(x, y)] = 'b3'
    return px


NL('hanfu_skirt', _mamian, ['silk'], 'top dress robe', g='f', tags=['mamianqun', 'ruqun', 'pleated', 'hanfu', 'skirt'], clipfoot=1)


def _qipao_skirt(g):
    px, R = skirt(g, 90, 0.5, nfold=0)
    px.update({p: t for p, t in lit(R, 'b', gloss=True).items()})
    for (x, y) in R:                          # the high side slit shows the leg
        if 41 <= x <= 44 and y >= 76 and (x, y) in px:
            px.pop((x, y))
    for (x, y) in R:
        if (x, y) in px and ((x + 1, y) not in px or (x, y + 1) not in R) and x > 32:
            px[(x, y)] = 'a1'
    return px


NL('qipao_skirt', _qipao_skirt, ['silk', 'noir'], 'robe dress top', g='f', tags=['qipao', 'cheongsam', 'slit', 'skirt'], clipfoot=1)


def _wide_pants(g):
    px, R = pants(g, fit=2, flare=3, hem=89)
    band_rows(px, R, 86, 89, 'b')
    sash(px, R, WAIST[g], 'y', 3, knot=False)
    return px


NL('kungfu_pants', _wide_pants, ['silk', 'desert'], 'top robe armor', tags=['kungfu', 'wide', 'loose', 'martial', 'pants', 'trousers'])


# castle / manor
def _hose(g):
    px, R = pants(g, fit=0, fly=False)
    for (x, y) in R:
        if x >= 32 and y > CROTCH - 1 and (x, y) in px:
            px[(x, y)] = 'u' + px[(x, y)][1]   # parti-coloured legs
    T = skirt_cut(g, 72, 1.0)
    px.update({p: t for p, t in lit(T, 'b').items()})
    return px


NL('hose', _hose, ['castle'], 'top armor', g='m', tags=['hose', 'tights', 'particoloured', 'jester', 'medieval'])


def _breeches(g):
    px, R = pants(g, hem=KNEE + 2, fit=1)
    band_rows(px, R, KNEE, KNEE + 2, 'b')
    for s in (1, -1):
        px[(23 if s == 1 else 40, KNEE + 1)] = 'a2'
    L = {p for p in LEGS(g) if KNEE + 3 <= p[1] <= ANKLE}
    sub = lit(L, 'u')
    px.update(sub)
    return px


NL('breeches', _breeches, ['manor', 'castle', 'sea', 'frontier'], 'top armor', tags=['breeches', 'kneebreeches', 'stockings', 'culottes', 'riding'])


def _bustle_skirt(g):
    px, R = skirt(g, 91, 6.0, nfold=4)
    D = {p for p in both(poly([(19, WAIST[g] + 1), (32, WAIST[g] + 1), (32, 74), (23, 77), (17, 72)]))}   # the draped overskirt
    sub = lit(D, 'u')
    hem_dark(sub, D)
    fold(sub, [(24, 66), (28, 74)])
    fold(sub, [(40, 66), (36, 74)])
    px.update(sub)
    return px


NL('bustle_skirt', _bustle_skirt, ['manor', 'noir', 'occult'], 'dress top', g='f', tags=['bustle', 'victorian', 'draped', 'overskirt', 'skirt'], clipfoot=1)


def _crinoline(g):
    px, R = skirt(g, 92, 14.0, nfold=7, wave=1)
    for yy in (78, 86):
        for (x, y) in R:
            if y == yy:
                px[(x, y)] = 'a1'
    return px


NL('crinoline', _crinoline, ['manor', 'castle'], 'dress', g='f', tags=['crinoline', 'hoopskirt', 'ballgown', 'belle', 'antebellum'], clipfoot=1)


# noir / modern
def _flapper_skirt(g):
    px, R = skirt(g, 79, 1.5, nfold=0)
    for (x, y) in R:
        if y > 70 and x % 2 == 0 and (x, y) in px:
            px[(x, y)] = 'b' + _DN[px[(x, y)][1]]
    fringe_edge(px, R, 'a', 3, 2)
    return px


NL('flapper_skirt', _flapper_skirt, ['noir', 'manor'], 'dress top', g='f', tags=['flapper', 'fringe', 'beaded', 'charleston'])


def _wide_leg(g):
    px, R = pants(g, fit=2, flare=3.5, crease=True, waist=WAIST[g] - 2)
    band_rows(px, R, WAIST[g] - 2, WAIST[g], 'b')
    for y in (WAIST[g] - 1,):
        px[(29, y)] = 'a2'
        px[(34, y)] = 'a2'
    return px


NL('wide_trousers', _wide_leg, ['noir', 'modern', 'manor'], 'top', g='f', tags=['wideleg', 'palazzo', 'highwaisted', 'trousers', 'sailor'])


def _pinstripe_pants(g):
    px, R = pants(g, fit=1, crease=True)
    for (x, y) in R:
        if x % 4 == 1 and (x, y) in px and y > WAIST[g] + 1:
            px[(x, y)] = 'b' + _UP[px[(x, y)][1]]
    return px


NL('pinstripe_trousers', _pinstripe_pants, ['noir', 'modern'], 'top', tags=['pinstripe', 'trousers', 'suit', 'mobster'])


def _scrub_pants(g):
    px, R = pants(g, fit=2, fly=False)
    for y in range(WAIST[g] + 2, WAIST[g] + 7):
        px[(32, y)] = 'u1' if y % 2 else 'u0'
    pocket(px, 20, 76, 4, 4, flap=False)
    return px


NL('scrub_pants', _scrub_pants, ['modern', 'scifi'], 'top', tags=['scrubs', 'hospital', 'drawstring', 'medical'], roles=['healer'])


def _denim_skirt(g):
    px, R = skirt(g, 78, 2.0, nfold=0)
    seam(px, [(32, WAIST[g] + 2), (32, 78)], '0')
    for y in range(WAIST[g] + 4, 77, 4):
        px[(31, y)] = 'm2'
    belt(px, R, WAIST[g], 'w', 'm')
    return px


NL('denim_skirt', _denim_skirt, ['modern', 'frontier'], 'top', g='f', tags=['denim', 'jeanskirt', 'skirt', 'casual'])


# school
def _school_skirt(g):
    px = _pleated(g)
    R = skirt_cut(g, 79, 3.5)
    plaid(px, R, 6, 6, 'y')
    return px


NL('school_skirt', _school_skirt, ['school', 'modern'], 'top', g='f', tags=['school', 'plaid', 'pleated', 'uniform', 'skirt', 'tartan'])


def _school_trousers(g):
    px, R = pants(g, fit=1, crease=True)
    belt(px, R, WAIST[g], 'w', 'm')
    return px


NL('school_trousers', _school_trousers, ['school', 'modern'], 'top', g='m', tags=['school', 'uniform', 'trousers', 'slacks'])


def _gym_shorts(g):
    px, R = pants(g, hem=75, fit=2, fly=False)
    for s in (1, -1):
        for y in range(WAIST[g] + 2, 76):
            e = ext(R, y)
            if e:
                px[(e[0] + 1, y) if s == 1 else (e[1] - 1, y)] = 'u1'
    return px


NL('gym_shorts', _gym_shorts, ['school', 'modern'], 'top', tags=['gym', 'shorts', 'sports', 'running', 'pe'], roles=['athlete'])


# neon / scifi
def _mini(g):
    px, R = skirt(g, 73, 0.5, nfold=0)
    px.update(lit(R, 'b', gloss=True))
    for (x, y) in R:
        if (x, y + 1) not in R:
            px[(x, y)] = 'n1'
    belt(px, R, WAIST[g], 'm', None, 2)
    L = {p for p in LEGS(g) if 74 <= p[1] <= ANKLE}        # fishnet tights
    for (x, y) in L:
        if (x + y) % 2 == 0:
            px[(x, y)] = 'x0'
    return px


NL('mini_skirt', _mini, ['neon', 'modern'], 'top dress', g='f', tags=['miniskirt', 'vinyl', 'latex', 'fishnets', 'club'])


def _flight_pants(g):
    px, R = pants(g, fit=1, fly=False)
    for s in (1, -1):
        f = (lambda x: x) if s == 1 else X
        pocket(px, f(19) if s == 1 else f(19) - 4, 74, 5, 5)
    band_rows(px, R, ANKLE - 1, ANKLE, 'b')
    return px


NL('flight_pants', _flight_pants, ['scifi', 'modern', 'neon'], 'top armor', tags=['flightsuit', 'jumpsuit', 'pilot', 'utility'])


def _armored_legs(g):
    px, R = pants(g, fit=1, fly=False, slot='u')
    for s in (1, -1):
        for cy, r in ((76, 3.6), (KNEE, 3.0), (85, 3.0)):
            S = ell(26 if s == 1 else 38, cy, r, 2.4)
            px.update(lit(S, 'm', dirs=SPHERE))
    return px


NL('armored_pants', _armored_legs, ['scifi', 'neon'], 'top armor', tags=['armored', 'padded', 'tactical', 'kneepads', 'mecha'])


# north / frontier / sea
def _fur_trousers(g):
    px, R = pants(g, fit=2, fly=False)
    out = dict(px)
    fur(out, {p for p in R if p[1] >= CROTCH}, 'b', 41, 3.0)
    for s in (1, -1):                          # cross-gartered shins
        f = (lambda x: x) if s == 1 else X
        for (x, y) in path([(22, 81), (28, 85)]) | path([(28, 81), (22, 85)]):
            out[(f(x), y)] = 'w1'
    return out


NL('fur_trousers', _fur_trousers, ['north'], 'top armor', tags=['fur', 'trousers', 'crossgartered', 'viking', 'leggings'])


def _prairie_skirt(g):
    px, R = skirt(g, 91, 6.5, nfold=4)
    for (x, y) in R:
        if (x * 3 + y * 7) % 11 == 0 and (x, y) in px:
            px[(x, y)] = 'u' + px[(x, y)][1]
    hem_trim(px, R, 'u', 2)
    return px


NL('prairie_skirt', _prairie_skirt, ['frontier', 'manor'], 'dress top', g='f', tags=['prairie', 'calico', 'gingham', 'skirt', 'homestead'], clipfoot=1)


def _saloon_skirt(g):
    px, R = skirt(g, 84, 8.0, nfold=4, wave=1)
    for (x, y) in R:                          # layered petticoat ruffles
        if y >= 81 and (x, y) in px:
            px[(x, y)] = 'u' + ('2' if (x + y) % 2 else '1')
    return px


NL('saloon_skirt', _saloon_skirt, ['frontier', 'noir'], 'dress', g='f', tags=['cancan', 'petticoat', 'ruffled', 'saloon', 'skirt'])


def _sailor_pants(g):
    px, R = pants(g, fit=1, flare=4, crease=False, fly=False)
    for (x, y) in poly([(27, WAIST[g] + 2), (37, WAIST[g] + 2), (37, WAIST[g] + 9), (27, WAIST[g] + 9)]):   # the front flap
        if (x, y) in px and ((x in (27, 36)) or y in (WAIST[g] + 9,)):
            px[(x, y)] = 'b0'
    for q in ((28, WAIST[g] + 3), (35, WAIST[g] + 3), (28, WAIST[g] + 7), (35, WAIST[g] + 7)):
        px[q] = 'a2'
    return px


NL('sailor_pants', _sailor_pants, ['sea', 'modern'], 'top', tags=['bellbottoms', 'flared', 'sailor', 'navy', 'trousers'])


def _pirate_breeches(g):
    px, R = pants(g, hem=KNEE + 3, fit=2, flare=1.5, fly=False)
    sash(px, R, WAIST[g], 'y', 3, knot=True, tails=10, side=-1)
    rg = K.rnd(17)
    for (x, y) in list(R):
        if (x, y + 1) not in R and rg.random() < 0.4:
            px.pop((x, y), None)
    return px


NL('pirate_breeches', _pirate_breeches, ['sea'], 'top armor', tags=['pirate', 'breeches', 'sash', 'ragged', 'buccaneer'])


# desert / occult
def _harem(g):
    px, R = pants(g, fit=3, flare=1, fly=False, hem=89)
    for s in (1, -1):                          # gathered at the ankle: billow then cuff
        S = {p for p in R if (p[0] < 32) == (s == 1) and 86 <= p[1] <= 89}
        S2 = {p for p in grow({q for q in LEGS(g) if 86 <= q[1] <= 89}, 1) if (p[0] < 32) == (s == 1)}
        for p in S - S2:
            px.pop(p, None)
        for p in S2:
            px[p] = 'a1' if p[1] % 2 else 'a0'
    sash(px, R, WAIST[g], 'y', 3, knot=False)
    return px


NL('harem_pants', _harem, ['desert', 'silk'], 'top robe', tags=['harem', 'sirwal', 'shalwar', 'billowing', 'pants'])


def _thobe_skirt(g):
    px, R = skirt(g, 92, 2.0, nfold=2)
    return px


NL('thobe_skirt', _thobe_skirt, ['desert'], 'robe', tags=['thobe', 'robe', 'long'], clipfoot=1)


def _witch_skirt(g):
    px, R = skirt(g, 90, 6.0, nfold=4)
    for (x, y) in list(R):                    # the jagged handkerchief hem
        if (x, y + 1) not in R and (x // 3) % 2 == 0:
            for k in range(1, 3):
                px[(x, y + k)] = 'b0' if k == 2 else 'b1'
    for (x, y) in R:
        if (x, y) in px and y > 80 and ((x + y) % 5 == 0):
            px[(x, y)] = 'k' + px[(x, y)][1]
    return px


NL('witch_skirt', _witch_skirt, ['occult', 'castle'], 'dress top', g='f', tags=['witch', 'tattered', 'layered', 'handkerchief', 'skirt'], clipfoot=1)


def _habit_skirt(g):
    px, R = skirt(g, 92, 3.0, nfold=3)
    return px


NL('habit_skirt', _habit_skirt, ['occult', 'castle', 'manor'], 'robe dress', tags=['habit', 'nun', 'monk', 'long', 'plain'], clipfoot=1)


def _ritual_robe(g):
    px, R = skirt(g, 92, 5.0, nfold=4)
    for (x, y) in R:
        if y in (88, 89) and (x, y) in px:
            px[(x, y)] = 'a' + px[(x, y)][1]
        if y == 86 and x % 4 == 0 and (x, y) in px:
            px[(x, y)] = 'n1'
    return px


NL('ritual_robe', _ritual_robe, ['occult'], 'robe', tags=['ritual', 'robe', 'runed', 'ceremonial'], clipfoot=1)

# ---------------------------------------------------------------------------------------------- footwear
part('footwear', 'boots', lambda g: boots(g, 82, cuff=2), tags=['boots'])
part('footwear', 'tall_boots', lambda g: boots(g, 75, cuff=2), tags=['boots', 'kneeboots', 'tall'])
part('footwear', 'shoes', lambda g: boots(g, 89), tags=['shoes'])
part('footwear', 'work_boots', lambda g: boots(g, 84, laces=1, toe=0.6), tags=['boots', 'workboots'])
part('footwear', 'loafers', lambda g: merge(boots(g, 90)), tags=['loafers', 'shoes'])


def _sandals(g):
    px = {}
    F = FEET(g)
    for (x, y) in F:
        if y == 93:
            px[(x, y)] = 'w0'
        elif y in (90,) or (y == 91 and x % 3 == 0):
            px[(x, y)] = 'w1'
    for s in (1, -1):                        # the ankle strap
        for x in range(23, 29):
            q = (x, 88) if s == 1 else (X(x), 88)
            px[q] = 'w1' if s == 1 else 'w0'
    return px


part('footwear', 'sandals', _sandals)


def _barefoot(g):
    px = {}
    for s in (1, -1):                        # dust on the soles, a toe line
        e = ext(_SH[g]['foot'], 93)
        for x in range(e[0], e[1] + 1):
            q = (x, 93) if s == 1 else (X(x), 93)
            px[q] = 's3'
    return px


part('footwear', 'barefoot', _barefoot)


def _greaves(g):
    px, R = boots(g, 77, slot='o')
    for s in (1, -1):
        S = {p for p in grow(_SH[g]['leg'], 1) if 77 <= p[1] <= 89}
        S = S if s == 1 else mirror(S)
        sub = lit(S, 'm', gloss=True)
        e = ext(S, 82)
        sub.update(lit(ell((e[0] + e[1]) / 2 + 0.5, 78, 3.4, 2.4), 'm', dirs=SPHERE))
        px.update(sub)
    return px


part('footwear', 'greaves', _greaves)


def _sneakers(g):
    px, R = boots(g, 89, slot='o', toe=0.6, laces=1)
    for (x, y) in R:
        if y >= 92:
            px[(x, y)] = 'x1' if y == 92 else 'x6'
    return px


part('footwear', 'sneakers', _sneakers)


def _high_tops(g):
    px, R = boots(g, 85, slot='o', toe=0.6, laces=1)
    for (x, y) in R:
        if y >= 92:
            px[(x, y)] = 'x1' if y == 92 else 'x6'
    for s in (1, -1):
        e = ext(R, 87)
        q = ((e[0] + 1) if s == 1 else X(e[0] + 1), 87)
        px[q] = 'a1'
    return px


part('footwear', 'high_tops', _high_tops)


def _heels(g):
    px, R = boots(g, 90, heel=True, toe=0.4)
    return px


part('footwear', 'heels', _heels)


def _flats(g):
    px, R = boots(g, 91)
    return px


part('footwear', 'flats', _flats)


def _wraps(g):
    px = {}
    for s in (1, -1):
        S = {p for p in _SH[g]['leg'] if 80 <= p[1] <= 88} | _SH[g]['foot']
        S = S if s == 1 else mirror(S)
        sub = lit(S, 'u')
        for (x, y) in S:
            if (y + x // 2) % 3 == 0:
                sub[(x, y)] = 'u0'
        px.update(sub)
    return px


part('footwear', 'wraps', _wraps)


def _cyber_boots(g):
    px, R = boots(g, 78, slot='o', toe=0.6)
    for (x, y) in R:
        if y in (84, 92):
            px[(x, y)] = 'm1'
    for s in (1, -1):
        q = (24, 86) if s == 1 else (39, 86)
        px[q] = 'n2'
    return px


part('footwear', 'cyber_boots', _cyber_boots)


def _fur_boots(g):
    px, R = boots(g, 80, toe=0.8, fit=2)
    S = {p for p in R if 80 <= p[1] <= 83}
    fur(px, S, 'u', 3)
    return px


part('footwear', 'fur_boots', _fur_boots)


def _rain_boots(g):
    px, R = boots(g, 79, fit=2, toe=0.6)
    for p, t in lit(R, 'o', gloss=True).items():
        px[p] = t if t[1] != '3' else px.get(p, t)
    return px


part('footwear', 'rain_boots', _rain_boots)


def _buckle_shoes(g):
    px, R = boots(g, 90)
    for s in (1, -1):
        for q in ((25, 90), (26, 90), (25, 91), (26, 91)):
            qq = q if s == 1 else (X(q[0]), q[1])
            px[qq] = 'a2' if q[1] == 90 else 'a0'
    px.update({(x, y): 'u1' for (x, y) in both({p for p in _SH[g]['leg'] if 82 <= p[1] <= 89})})
    return px


part('footwear', 'buckle_shoes', _buckle_shoes)


def _cloth_shoes(g):
    px, R = boots(g, 89, slot='o')
    for (x, y) in R:
        if y == 93:
            px[(x, y)] = 'x1'
    return px


part('footwear', 'cloth_shoes', _cloth_shoes)

# ---------------------------------------------------------------------------------------------- NEW footwear
def NF(name, fn, at, g='', tags=(), **kw):
    part('footwear', name, fn, at=list(at), g=g, tags=list(tags), **kw)


def _cowboy_boots(g):
    px, R = boots(g, 78, toe=0.8)
    for s in (1, -1):                          # stitched shaft scrolls and a heel
        f = (lambda x: x) if s == 1 else X
        for (x, y) in path([(23, 80), (25, 83), (27, 80)]):
            if (f(x), y) in px:
                px[(f(x), y)] = 'a1'
        for x in range(23, 27):
            px[(f(x), 78)] = 'o2' if (x % 2) else 'o0'           # pull-tab notch
    return px


NF('cowboy_boots', _cowboy_boots, ['frontier', 'desert', 'modern'], tags=['cowboy', 'western', 'boots', 'spurs'])


def _riding_boots(g):
    px, R = boots(g, 74, fit=1)
    for p, t in lit(R, 'o', gloss=True).items():
        if t[1] == '4':
            px[p] = t
    for (x, y) in R:
        if y in (74, 75):
            px[(x, y)] = 'w' + ('2' if y == 74 else '1')
    return px


NF('riding_boots', _riding_boots, ['manor', 'castle', 'noir'], tags=['riding', 'jackboots', 'polished', 'kneehigh', 'boots'])


def _mary_janes(g):
    px, R = boots(g, 91)
    for s in (1, -1):
        f = (lambda x: x) if s == 1 else X
        for x in range(23, 29):
            px[(f(x), 90)] = 'o1' if s == 1 else 'o0'
    px.update({p: 'x1' if p[1] % 2 else 'xj' for p in both({q for q in _SH[g]['leg'] if 82 <= q[1] <= 88})})
    return px


NF('mary_janes', _mary_janes, ['school', 'manor', 'modern'], g='f', tags=['maryjanes', 'strap', 'kneesocks', 'school', 'shoes'])


def _oxfords(g):
    px, R = boots(g, 90, laces=1)
    for p, t in lit(R, 'o', gloss=True).items():
        if t[1] == '4':
            px[p] = t
    return px


NF('oxfords', _oxfords, ['noir', 'modern', 'manor', 'school'], tags=['oxfords', 'brogues', 'dressshoes', 'wingtips'])


def _geta(g):
    px = {}
    for s in (1, -1):
        e = ext(_SH[g]['foot'], 93)
        for x in range(e[0] - 1, e[1] + 2):
            q = (x, 93) if s == 1 else (X(x), 93)
            px[q] = 'w1'
            if x in (e[0], e[1]):
                px[(q[0], 94)] = 'w0'
        for (x, y) in path([(e[0] + 2, 92), (e[0] + 4, 90), (e[1] - 1, 92)]):
            px[(x, y) if s == 1 else (X(x), y)] = 'y1'
    for (x, y) in both({q for q in _SH[g]['leg'] if 84 <= q[1] <= 89} | {q for q in _SH[g]['foot'] if q[1] <= 92}):
        px.setdefault((x, y), 'x1' if y < 92 else 'xj')       # tabi socks
    return px


NF('geta', _geta, ['silk'], tags=['geta', 'tabi', 'clogs', 'zori', 'sandals'])


def _cloud_boots(g):
    px, R = boots(g, 79, slot='o')
    for (x, y) in R:
        if y >= 92:
            px[(x, y)] = 'x1' if y == 92 else 'xj'
    for s in (1, -1):
        cloud(px, 26 if s == 1 else 37, 84)
    return px


NF('silk_boots', _cloud_boots, ['silk'], tags=['chaoxue', 'boots', 'official', 'whitesoled', 'wuxia'])


def _jika(g):
    px, R = boots(g, 82, slot='o', fit=0)
    for s in (1, -1):                          # the split toe
        e = ext(_SH[g]['foot'], 92)
        x = e[0] + 2 if s == 1 else X(e[0] + 2)
        px[(x, 92)] = 'o3'
        px[(x, 93)] = 'o3'
    for (x, y) in R:
        if 82 <= y <= 87 and y % 2 == 0:
            px[(x, y)] = 'o0'
    return px


NF('tabi_boots', _jika, ['silk', 'modern'], tags=['tabi', 'jikatabi', 'ninja', 'splittoe'])


def _moccasins(g):
    px, R = boots(g, 87, slot='w')
    fringe_edge(px, {p for p in R if p[1] <= 88}, 'w', 2, 2)
    for s in (1, -1):
        px[(26, 91) if s == 1 else (37, 91)] = 'y1'
        px[(27, 91) if s == 1 else (36, 91)] = 'a1'
    return px


NF('moccasins', _moccasins, ['frontier'], tags=['moccasins', 'beaded', 'soft', 'hide'])


def _poulaines(g):
    px, R = boots(g, 88, toe=2.0)
    return px


NF('poulaines', _poulaines, ['castle'], tags=['poulaines', 'pointed', 'turnshoes', 'medieval', 'crakows'])


def _sea_boots(g):
    px, R = boots(g, 76, fit=2, cuff=4, toe=0.4)
    return px


NF('bucket_boots', _sea_boots, ['sea', 'castle', 'manor'], tags=['bucket', 'cavalier', 'pirate', 'folded', 'boots', 'musketeer'])


def _deck_shoes(g):
    px, R = boots(g, 90, laces=0)
    for (x, y) in R:
        if y == 93:
            px[(x, y)] = 'x1'
        elif y == 90 and x % 2:
            px[(x, y)] = 'w1'
    return px


NF('deck_shoes', _deck_shoes, ['sea', 'modern'], tags=['deck', 'boatshoes', 'loafers', 'canvas'])


def _mukluks(g):
    px, R = boots(g, 79, fit=2, toe=0.8)
    out = dict(px)
    fur(out, {p for p in R if p[1] <= 82}, 'u', 61)
    for (x, y) in R:
        if y in (86, 87) and (x + y) % 3 == 0:
            out[(x, y)] = 'y1'
    return out


NF('mukluks', _mukluks, ['north'], tags=['mukluks', 'kamik', 'furlined', 'snow', 'boots'])


def _combat(g):
    px, R = boots(g, 80, laces=1, toe=0.6)
    for (x, y) in R:
        if y >= 92:
            px[(x, y)] = 'o3'
    return px


NF('combat_boots', _combat, ['modern', 'neon', 'scifi', 'noir'], tags=['combat', 'military', 'jackboots', 'docmartens', 'tactical', 'boots'])


def _platform(g):
    px, R = boots(g, 76, toe=0.6)
    px.update(lit(R, 'o', gloss=True))
    for (x, y) in R:
        if y >= 91:
            px[(x, y)] = 'm' + ('2' if y == 91 else '0')
        if y == 80:
            px[(x, y)] = 'n1'
    return px


NF('platform_boots', _platform, ['neon', 'modern'], g='f', tags=['platform', 'thighhigh', 'stiletto', 'vinyl', 'boots'])


def _mag(g):
    px, R = boots(g, 80, fit=2, toe=0.8)
    for (x, y) in R:
        if y >= 91:
            px[(x, y)] = 'm' + ('2' if y == 91 else '3')
        elif y == 84:
            px[(x, y)] = 'm1'
    for s in (1, -1):
        px[(24, 87) if s == 1 else (39, 87)] = 'n2'
    return px


NF('mag_boots', _mag, ['scifi'], tags=['magboots', 'magnetic', 'spaceboots', 'eva'])


def _desert_sandals(g):
    px = _sandals(g)
    for s in (1, -1):
        f = (lambda x: x) if s == 1 else X
        for (x, y) in path([(23, 89), (28, 84)]) | path([(28, 89), (23, 84)]):
            px[(f(x), y)] = 'w1'
    return px


NF('strap_sandals', _desert_sandals, ['desert', 'castle', 'silk'], tags=['sandals', 'gladiator', 'strapped', 'caligae'])


def _babouche(g):
    px, R = boots(g, 90, toe=1.4, slot='y')
    for s in (1, -1):
        e = ext(R, 92)
        q = (e[0] - 1, 91) if s == 1 else (X(e[0] - 1), 91)
        px[q] = 'y2'
        px[(25, 90) if s == 1 else (38, 90)] = 'a2'
    return px


NF('babouche', _babouche, ['desert', 'silk'], tags=['babouche', 'slippers', 'curledtoe', 'pointed'])


def _witch_boots(g):
    px, R = boots(g, 80, toe=1.5, laces=1, heel=True)
    return px


NF('witch_boots', _witch_boots, ['occult', 'manor'], tags=['witch', 'buttonboots', 'pointed', 'victorian', 'laceup'])


def _pumps(g):
    px, R = boots(g, 91, heel=True, toe=0.6)
    px.update({p: t for p, t in lit(R, 'o', gloss=True).items() if t[1] == '4'})
    return px


NF('pumps', _pumps, ['noir', 'modern', 'manor'], g='f', tags=['pumps', 'stilettos', 'highheels', 'tstrap'])

# ---------------------------------------------------------------------------------------------- NEW men's pieces (balance)
def _tuxedo(g):
    px, R = top(g, neck='deepv', hem=68)
    v_front(px, R, 'u', 37, 55, 26.0)
    for (x, y) in ((30, 38), (31, 39), (33, 39), (34, 38), (32, 39), (31, 38), (33, 38)):
        px[(x, y)] = 'x0' if (x, y) != (32, 39) else 'x9'          # bow tie
    for y in (44, 48, 52):
        px[(32, y)] = 'x9'                                          # shirt studs
    lapels(px, R, g, 't', 55, w=3, peak=True)
    for (x, y) in R:                                                # satin-faced lapels
        if px.get((x, y), '..')[1] in '2' and y < 55 and abs(x + .5 - 32) < 9:
            px[(x, y)] = 't4'
    front_line(px, R, 32, 55, 68)
    buttons(px, 30, (58,), 'x')
    return px


N('tuxedo', _tuxedo, ['noir', 'modern', 'manor'], 'top', 'sleeve cuffs', g='m', tags=['tuxedo', 'dinnerjacket', 'blacktie', 'bowtie', 'formal'],
  roles=['noble', 'performer', 'servant'], livery=1)


def _zoot(g):
    px, R = top(g, neck='deepv', hem=78, fit=3, flare=2)
    v_front(px, R, 'u', 37, 56, 25.5)
    tie(px, 38, 55, 'y', 1.8)
    lapels(px, R, g, 't', 56, w=4, peak=True)
    front_line(px, R, 32, 56, 78)
    for (x, y) in path([(36, 58), (40, 64), (38, 72)]):             # the watch chain loop
        px[(x, y)] = 'a2' if y % 2 else 'a1'
    return px


N('zoot_suit', _zoot, ['noir'], 'top', 'sleeve cuffs', g='m', tags=['zoot', 'suit', 'swing', 'jazz', 'drape'], roles=['performer', 'thug'], livery=1)


def _smoking(g):
    px, R = top(g, neck='deepv', hem=68, fit=2)
    v_front(px, R, 'u', 37, 52, 26.0)
    for (x, y) in R:                                                # quilted shawl collar
        if y < 56 and (x, y) in px and abs(x + .5 - 32) < 10 and abs(x + .5 - 32) > 1 + (y - 37) * 0.35 - 3 and \
                abs(x + .5 - 32) < 5 + (y - 37) * 0.35:
            px[(x, y)] = 'a' + px[(x, y)][1]
    sash(px, R, WAIST[g], 'a', 2, knot=True, tails=7, side=-1)
    return px


N('smoking_jacket', _smoking, ['manor', 'noir'], 'top', 'sleeve cuffs', g='m', tags=['smokingjacket', 'velvet', 'shawlcollar', 'lounging', 'robe'],
  roles=['noble', 'scholar'])


def _mao(g):
    px, R = top(g, neck='high', hem=68)
    for y in range(40, 66, 5):
        px[(31, y)] = 'a2'
    for (x0, y0) in ((22, 47), (37, 47), (22, 59), (37, 59)):
        pocket(px, x0, y0, 5, 4)
    front_line(px, R, 32, 39, 68)
    return px


N('mao_suit', _mao, ['silk', 'modern', 'scifi'], 'top', 'sleeve', g='m', tags=['mao', 'zhongshan', 'tunicsuit', 'cadre', 'party'],
  roles=['official', 'scholar', 'guard'], livery=1)


def _sherwani(g):
    px, R = top(g, neck='high', hem=82, fit=1, flare=2)
    for y in range(40, 70, 4):
        px[(31, y)] = 'a2'
        px[(31, y + 1)] = 'a0'
    for (x, y) in R:                                                # brocade butis
        if (x * 5 + y * 3) % 31 == 0 and (x, y) in px and abs(x + .5 - 32) > 3 and y < 76:
            px[(x, y)] = 'a2'
            if (x, y + 1) in px:
                px[(x, y + 1)] = 'a0'
        if y in (37, 38) or (x, y + 1) not in R:
            px[(x, y)] = 'a' + px[(x, y)][1]
    front_line(px, R, 32, 39, 82)
    return px


N('sherwani', _sherwani, ['desert', 'silk', 'manor'], 'robe', 'sleeve', g='m', tags=['sherwani', 'achkan', 'brocade', 'wedding', 'prince'],
  roles=['noble', 'merchant'], onepiece=0, livery=1)


def _kurta(g):
    px, R = top(g, neck='high', hem=78, fit=2, flare=1)
    placket(px, R, 32, 38, 49, 't', 3)
    for (x, y) in R:
        if y in (37, 38):
            px[(x, y)] = 't' + ('2' if x < 32 else '0')
    fold(px, [(24, 66), (22, 78)])
    return px


N('kurta', _kurta, ['desert', 'silk', 'modern'], 'top', 'sleeve rolled', g='m', tags=['kurta', 'tunic', 'longshirt', 'cotton'], roles=['commoner', 'merchant', 'scholar'])


def _open_shirt(g):
    px, R = top(g, neck='deepv', hem=66, fit=2, open_=0)
    S = {p for p in R if abs(p[0] + .5 - 32) < 4 and p[1] > 40}
    for p in S:
        px.pop(p, None)
    shirt_collar(px, g, 't', 1)
    for (x, y) in R - S:
        if abs(x + .5 - 32) in (4.5,) and y > 40:
            px[(x, y)] = 't2' if x < 32 else 't3'
    return px


N('open_shirt', _open_shirt, ['sea', 'frontier', 'modern', 'silk'], 'top', 'rolled sleeve', g='m', tags=['openshirt', 'unbuttoned', 'chest', 'loose'],
  roles=['sailor', 'thug', 'performer'])


def _kamishimo(g):
    px, R = robe_top(g, slot='u', collar='u', sash_slot=None, hem=70)
    V = poly([(12, 40), (24, 39), (28, 52), (36, 52), (40, 39), (52, 40), (49, 46), (39, 47), (37, 68), (27, 68), (25, 47), (15, 46)]) if g == 'm' else \
        poly([(15, 41), (24, 40), (28, 52), (36, 52), (40, 40), (49, 41), (47, 46), (39, 47), (37, 68), (27, 68), (25, 47), (17, 46)])
    sub = lit(V, 't', dirs=SLAB)
    hem_dark(sub, V, '3')
    px.update(sub)
    for q in ((26, 43), (37, 43)):
        crest(px, *q)
    return px


N('kamishimo', _kamishimo, ['silk'], 'robe', 'wide', g='m', tags=['kamishimo', 'kataginu', 'samurai', 'formal', 'edo'], roles=['noble', 'official', 'guard'],
  livery=1)


def _samue(g):
    px, R = robe_top(g, slot='t', collar='t', sash_slot=None, hem=68)
    for (x, y) in ((27, WAIST[g] - 2), (36, WAIST[g] - 2)):
        for k in range(4):
            px[(x + (k if x < 32 else -k), y + k // 2)] = 'w1'
    return px


N('samue', _samue, ['silk', 'modern'], 'top', 'sleeve rolled', g='m', tags=['samue', 'workwear', 'monk', 'potter', 'craftsman'], roles=['worker', 'smith', 'priest'])


def _toga(g):
    px, R = top(g, slot='t', neck='boat', hem=80, fit=2, flare=3)
    for (x, y) in R:                                                # bare right shoulder
        if x > 34 and y < 50 - (x - 34) * 0.2:
            px.pop((x, y), None)
    for pts in ([(20, 42), (34, 52), (44, 64)], [(19, 52), (32, 60), (44, 70)], [(22, 66), (32, 72), (42, 78)]):
        fold(px, pts, 1)
    hem_trim(px, {p for p in R if p in px}, 'k', 2)
    return px


N('toga', _toga, ['castle', 'desert'], 'robe', 'bare', g='m', tags=['toga', 'roman', 'senator', 'draped', 'himation', 'chiton'],
  roles=['noble', 'official', 'scholar'], onepiece=1, livery=1)


def _friar(g):
    px, R = robe_top(g, 'crew', slot='t', sash_slot=None, hem=76, flare=2)
    px.update(hood_back(g, 't'))
    S = {p for p in grow(T_(g), 2) if 39 <= p[1] <= 48}            # the scapular's shoulder cape
    sub = lit(S, 't', dirs=SLAB, bias=-0.05)
    hem_dark(sub, S, '3')
    px.update(sub)
    belt(px, R, WAIST[g], 'x', None, 1)
    for (x, y) in path([(28, WAIST[g] + 1), (27, WAIST[g] + 16)]):
        px[(x, y)] = 'xf' if y % 3 else 'x6'                       # the knotted cord
    return px


N('friar_habit', _friar, ['castle', 'occult', 'manor'], 'robe', 'wide sleeve', g='m', tags=['friar', 'monk', 'habit', 'cowl', 'abbot', 'brother'],
  roles=['priest', 'healer', 'scholar'], onepiece=1, livery=1)


def _pirate_vest(g):
    px, R = top(g, neck='deepv', hem=66, fit=2, drop=1)
    S = {p for p in R if abs(p[0] + .5 - 32) > 12 and p[1] < 52}
    for p in S:
        px.pop(p, None)
    for (x, y) in R:
        if abs(x + .5 - 32) < 3 and y > 44 and (x, y) in px:
            px[(x, y)] = 's1'
    for y in range(46, 64, 4):
        px[(29, y)] = 'a2'
        px[(34, y)] = 'a2'
    sash(px, R - S, WAIST[g] + 1, 'y', 3, knot=True, tails=8, side=1)
    return px


N('pirate_vest', _pirate_vest, ['sea', 'frontier', 'desert'], 'top', 'bare tattooed arm_wraps', g='m', tags=['pirate', 'vest', 'bare', 'corsair', 'deckhand'],
  roles=['sailor', 'thug'])


def _suspenders(g):
    px, R = top(g, neck='v', hem=66, slot='u')
    shirt_collar(px, g, 'u')
    for s in (1, -1):
        f = (lambda x: x) if s == 1 else X
        for (x, y) in path([(25, 41), (26, 52), (27, 66)]):
            px[(f(x), y)] = 'w1' if s == 1 else 'w0'
            px[(f(x + 1), y)] = 'w0' if s == 1 else 'w3'
    return px


N('suspenders', _suspenders, ['noir', 'frontier', 'modern', 'manor'], 'top', 'rolled sleeve_alt', g='m', tags=['suspenders', 'braces', 'shirtsleeves', 'newsboy'],
  roles=['worker', 'reporter', 'commoner'])


def _wifebeater(g):
    px, R = top(g, neck='scoop', hem=67, fit=0, drop=1)
    S = {p for p in R if abs(p[0] + .5 - 32) > 9.5 and p[1] < 54}
    for p in S:
        px.pop(p, None)
    R -= S
    knit(px, R)
    neckband(px, R)
    return px


N('ribbed_tank', _wifebeater, ['modern', 'noir', 'neon', 'frontier'], 'top', 'bare tattooed', g='m', tags=['tanktop', 'ribbed', 'undershirt', 'singlet', 'muscle'],
  roles=['thug', 'worker'])


def _norfolk(g):
    px, R = top(g, neck='v', hem=72, fit=1)
    v_front(px, R, 'u', 38, 48, 27)
    lapels(px, R, g, 't', 48)
    plaid(px, R, 6, 6, 'u')
    for s in (1, -1):                                               # box pleats
        f = (lambda x: x) if s == 1 else X
        seam(px, [(f(25), 44), (f(25), 72)])
    belt(px, R, WAIST[g], 't', 'w')
    pocket(px, 20, 63, 5, 4)
    pocket(px, 38, 63, 5, 4)
    return px


N('hunting_jacket', _norfolk, ['manor', 'north', 'frontier'], 'top', 'sleeve', g='m', tags=['norfolk', 'tweed', 'hunting', 'shooting', 'country'],
  roles=['hunter', 'noble', 'scholar'])


def _chieftain(g):
    px, R = top(g, slot='w', neck='deepv', hem=66, fit=2, drop=1)
    S = {p for p in R if abs(p[0] + .5 - 32) > 12 and p[1] < 50}
    for p in S:
        px.pop(p, None)
    M = {p for p in grow(T_(g), 3) if 37 <= p[1] <= 45}
    fur(px, M, 'u', 71, 3.4)
    studs(px, R - S - M, 5)
    belt(px, R - S, WAIST[g] + 1, 'w', 'm', 3)
    return px


N('chieftain_vest', _chieftain, ['north', 'castle', 'frontier'], 'top', 'bare bracers tattooed', g='m', tags=['chieftain', 'barbarian', 'fur', 'mantle', 'jarl', 'warlord'],
  roles=['noble', 'guard', 'thug'])


def _mech_jump(g):
    px, R = top(g, neck='high', hem=67, fit=1)
    for (x, y) in R:
        if 44 <= y <= 50 and (x, y) in px:
            px[(x, y)] = 'u' + px[(x, y)][1]
    zipper(px, R, 38, 67)
    pocket(px, 37, 52, 5, 4)
    for q in ((22, 54), (23, 54), (24, 54)):
        px[q] = 'n1'
    belt(px, R, WAIST[g], 'w', 'm')
    return px


N('mech_jumpsuit', _mech_jump, ['scifi', 'neon', 'modern'], 'top', 'rolled sleeve gloves', g='m', tags=['jumpsuit', 'mechanic', 'engineer', 'deckcrew', 'technician'],
  roles=['worker', 'smith'], onepiece=1, livery=1)


# lower, footwear, sleeves for men
def _lederhosen(g):
    px, R = pants(g, hem=KNEE + 1, fit=1, slot='w')
    for (x, y) in poly([(27, WAIST[g] + 2), (37, WAIST[g] + 2), (36, WAIST[g] + 10), (28, WAIST[g] + 10)]):
        if (x, y) in px and (x in (27, 36) or y == WAIST[g] + 2):
            px[(x, y)] = 'a1'                                       # the embroidered front flap
    L = {p for p in LEGS(g) if KNEE + 2 <= p[1] <= ANKLE}
    sub = lit(L, 'u')
    knit(sub, L)
    px.update(sub)
    return px


NL('lederhosen', _lederhosen, ['north', 'castle', 'manor'], 'top', g='m', tags=['lederhosen', 'leather', 'shorts', 'alpine', 'kneesocks'])


def _board(g):
    px, R = pants(g, hem=78, fit=2, fly=False)
    for (x, y) in R:
        if (x * 2 + y) % 9 < 2 and (x, y) in px and y > WAIST[g] + 3:
            px[(x, y)] = 'u' + px[(x, y)][1]
    for (x, y) in ((31, WAIST[g] + 2), (32, WAIST[g] + 3), (31, WAIST[g] + 4)):
        px[(x, y)] = 'x1'
    return px


NL('board_shorts', _board, ['sea', 'modern'], 'top', g='m', tags=['boardshorts', 'swimtrunks', 'beach', 'surf'], roles=['sailor', 'athlete'])


def _cargo_shorts(g):
    px, R = pants(g, hem=79, fit=2)
    for s in (1, -1):
        x0 = 19 if s == 1 else 40
        pocket(px, x0, 72, 5, 5)
    belt(px, R, WAIST[g], 'w', 'm')
    return px


NL('cargo_shorts', _cargo_shorts, ['modern', 'frontier', 'desert'], 'top', g='m', tags=['cargoshorts', 'shorts', 'safari', 'hiking'])


def _dhoti(g):
    px, R = pants(g, hem=86, fit=3, flare=1, fly=False)
    for pts in ([(26, WAIST[g] + 2), (30, 74), (32, 86)], [(38, WAIST[g] + 2), (35, 76), (34, 86)], [(22, 70), (24, 84)]):
        fold(px, pts)
    hem_trim(px, R, 'a', 1)
    return px


NL('dhoti', _dhoti, ['desert', 'silk'], 'top robe', g='m', tags=['dhoti', 'veshti', 'wrapped', 'loincloth', 'mundu'], roles=['commoner', 'priest'])


def _pteruges(g):
    px, R = pants(g, crease=False, fit=0, slot='u')
    S = skirt_cut(g, 78, 2.0)
    sub = lit(S, 'w')
    for (x, y) in S:                                                # leather strips with brass studs
        if x % 3 == 0 and y > WAIST[g] + 3:
            sub[(x, y)] = 'w3'
        if y == 76 and x % 3 == 1:
            sub[(x, y)] = 'a2'
    px.update(sub)
    belt(px, S, WAIST[g], 'w', 'a', 3)
    return px


NL('pteruges', _pteruges, ['castle', 'desert'], 'top armor', g='m', tags=['pteruges', 'gladiator', 'roman', 'legionary', 'strips', 'leatherskirt'],
   roles=['guard', 'athlete'])


def _tux_trousers(g):
    px, R = pants(g, fit=1, crease=True)
    for s in (1, -1):
        for y in range(WAIST[g] + 2, ANKLE):
            e = ext(R, y)
            if e:
                q = (e[0] + 1, y) if s == 1 else (e[1] - 1, y)
                if q in px:
                    px[q] = 'b4' if s == 1 else 'b2'                # satin side stripe
    return px


NL('tux_trousers', _tux_trousers, ['noir', 'manor', 'modern'], 'top', g='m', tags=['tuxedo', 'formal', 'satinstripe', 'trousers'])


def _engineer(g):
    px, R = boots(g, 78, fit=1, toe=0.6)
    for s in (1, -1):
        e = ext(R, 79)
        q = ((e[0] + 1), 79) if s == 1 else (X(e[0] + 1), 79)
        px[q] = 'm2'
    for (x, y) in R:
        if y == 88:
            px[(x, y)] = 'w1'
    return px


NF('engineer_boots', _engineer, ['modern', 'neon', 'frontier'], g='m', tags=['engineer', 'biker', 'buckled', 'harness', 'boots'])


def _jackboots(g):
    px, R = boots(g, 73, fit=1)
    px.update({p: t for p, t in lit(R, 'o', gloss=True).items() if t[1] == '4'})
    return px


NF('jackboots', _jackboots, ['noir', 'manor', 'castle', 'north'], g='m', tags=['jackboots', 'cavalry', 'officer', 'hessian', 'polished'])


def _brogues(g):
    px, R = boots(g, 90, laces=1)
    for (x, y) in R:
        if y == 91 and x % 2:
            px[(x, y)] = 'o0'                                       # perforated toe cap
    return px


NF('brogues', _brogues, ['noir', 'manor', 'modern'], g='m', tags=['brogues', 'wingtips', 'spectators', 'derby'])


def _garters(g):
    px = sleeves(g, WRIST[g], slot='u', cuff=2)
    for side in (1, -1):
        A = ARM(g) if side == 1 else mirror(ARM(g))
        px.update(lit({p for p in grow(A, 1) if 49 <= p[1] <= 50}, 'y'))
    return px


NS('sleeve_garters', _garters, ['noir', 'frontier', 'manor'], g='m', tags=['garters', 'armbands', 'shirtsleeves', 'bartender', 'dealer'])


def _vambrace(g):
    px = {}
    for side in (1, -1):
        A = ARM(g) if side == 1 else mirror(ARM(g))
        S = {p for p in grow(A, 1) if ELBOW[g] + 1 <= p[1] <= WRIST[g]}
        sub = lit(S, 'w')
        studs(sub, S, 3)
        px.update(sub)
    return px


NS('studded_bracers', _vambrace, ['north', 'castle', 'frontier', 'desert'], g='m', tags=['bracers', 'studded', 'barbarian', 'gladiator', 'armguards'])


# who wears what by default (the seed): these older pieces are men's cuts
for _k in ('torso/doublet', 'lower/kilt', 'torso/kungfu_vest'):
    PARTS[_k]['g'] = 'm'

# ---------------------------------------------------------------------------------------------- genre tags for the 32-kit names
# The legacy parts keep their old ambiences; these add the new ones (school / scifi / desert) and fill thin ambiences,
# so every ambience has its own wardrobe. Parts at ['any'] stay genre-neutral basics.
GENRE_ADD = {
    'school': ['torso/blazer', 'torso/cardigan', 'torso/sweater', 'torso/jersey', 'torso/track_jacket', 'torso/polo', 'torso/sailor',
               'torso/hoodie', 'torso/shirt_tie', 'torso/tee', 'lower/skirt_pleated', 'lower/slacks', 'lower/track_pants', 'lower/shorts',
               'footwear/loafers', 'footwear/sneakers', 'footwear/flats', 'footwear/high_tops', 'sleeves/striped'],
    'scifi': ['torso/bodysuit', 'torso/coveralls', 'torso/labcoat', 'torso/techwear', 'torso/chrome_plate', 'torso/utility_vest', 'torso/scrubs',
              'torso/corp_suit', 'lower/tech_pants', 'lower/cyber_legs', 'lower/leggings', 'lower/cargo', 'lower/work_pants',
              'footwear/cyber_boots', 'footwear/work_boots', 'sleeves/cyber_arm', 'sleeves/chrome_arms', 'sleeves/gauntlets'],
    'desert': ['torso/poncho', 'torso/tunic', 'torso/robe_plain', 'torso/cloak_wrap', 'torso/bandolier', 'torso/vest', 'torso/harness',
               'torso/armor_leather', 'lower/baggy', 'lower/loincloth', 'lower/robe_long', 'lower/robe_split', 'lower/cargo', 'lower/torn',
               'footwear/sandals', 'footwear/wraps', 'footwear/boots', 'sleeves/bracers', 'sleeves/wide'],
    'sea': ['torso/vest', 'torso/bandolier', 'torso/flannel', 'torso/coat', 'torso/tunic', 'torso/corset', 'lower/torn', 'lower/baggy',
            'lower/shorts', 'footwear/tall_boots', 'footwear/barefoot', 'footwear/boots', 'sleeves/rolled', 'sleeves/striped'],
    'north': ['torso/gambeson', 'torso/armor_leather', 'torso/cloak_wrap', 'torso/tunic', 'torso/sweater', 'lower/baggy', 'lower/kilt',
              'footwear/boots', 'footwear/wraps', 'sleeves/bracers'],
    'occult': ['torso/robe_plain', 'torso/corset', 'torso/dress_bodice', 'torso/coat', 'torso/cloak_wrap', 'torso/vest', 'lower/skirt_long',
               'lower/robe_long', 'footwear/tall_boots', 'footwear/buckle_shoes', 'sleeves/gloves_long', 'sleeves/wide'],
    'noir': ['torso/shirt', 'torso/vest', 'torso/blouse', 'torso/turtleneck', 'lower/skirt_long', 'footwear/loafers', 'footwear/heels',
             'sleeves/cuffs', 'sleeves/gloves'],
    'frontier': ['torso/corset', 'torso/shirt', 'torso/coat', 'lower/skirt_long', 'lower/pants', 'footwear/tall_boots',
                 'sleeves/rolled'],
    'castle': ['lower/skirt_long', 'lower/pants', 'footwear/boots', 'footwear/shoes'],
    'manor': ['lower/skirt_long', 'lower/pants', 'footwear/shoes', 'sleeves/cuffs'],
    'silk': ['lower/pants', 'lower/skirt_long', 'footwear/cloth_shoes', 'sleeves/bracers'],
    'modern': ['lower/pants', 'footwear/shoes', 'footwear/boots'],
    'neon': ['lower/pants', 'footwear/boots', 'sleeves/gloves'],
}
for _amb, _keys in GENRE_ADD.items():
    for _k in _keys:
        _r = PARTS[_k]
        if _r['at'] != ['any'] and _amb not in _r['at']:
            _r['at'] = _r['at'] + [_amb]

# who the seed may hand a piece to (words still override): skirts, gowns, heels are hers by default in the 32 kit
# already; these new-cut men's pieces balance them.
for _k in ('torso/harness', 'lower/hose'):
    PARTS[_k]['g'] = 'm'


# the lower a one-piece top is drawn to go with (dress bodice -> its skirt). npcgen may prefer it when the words
# don't choose a lower; any lower whose `fits` names the top's `kind` still works.
PAIRS = {'evening_gown': 'gown_skirt', 'gown_bodice': 'gown_skirt', 'qipao': 'qipao_skirt', 'ruqun': 'hanfu_skirt', 'jeogori': 'hanfu_skirt',
         'flapper_dress': 'flapper_skirt', 'saloon_dress': 'saloon_skirt', 'prairie_bodice': 'prairie_skirt', 'bustle_bodice': 'bustle_skirt',
         'witch_dress': 'witch_skirt', 'nun_habit': 'habit_skirt', 'friar_habit': 'habit_skirt', 'cultist_robe': 'ritual_robe', 'thobe': 'thobe_skirt',
         'empire_bodice': 'skirt_long', 'kirtle': 'tiered_skirt', 'cocktail_dress': 'pencil_skirt', 'neon_dress': 'mini_skirt',
         'sailor_fuku': 'school_skirt', 'gakuran': 'school_trousers', 'maid_dress': 'skirt_short', 'mourning_dress': 'bustle_skirt',
         'bliaut': 'skirt_long', 'apron_dress': 'skirt_long', 'dress_bodice': 'skirt_long', 'wrap_dress': 'skirt_long', 'corset': 'skirt_long',
         'pinafore': 'skirt_long', 'tuxedo': 'tux_trousers', 'pinstripe_suit': 'pinstripe_trousers', 'zoot_suit': 'pinstripe_trousers',
         'kamishimo': 'hakama', 'samue': 'kungfu_pants', 'kimono': 'robe_long', 'hanfu': 'hanfu_skirt', 'xianxia_gown': 'hanfu_skirt',
         'changshan': 'robe_long', 'sect_robe': 'robe_long', 'wuxia_robe': 'kungfu_pants', 'gi': 'kungfu_pants', 'kaftan': 'robe_long',
         'scrubs': 'scrub_pants', 'flight_suit': 'flight_pants', 'pilot_suit': 'leggings', 'space_suit': 'armored_pants', 'toga': 'robe_long',
         'sherwani': 'pants', 'kurta': 'harem_pants', 'bisht': 'thobe_skirt', 'desert_wrap': 'harem_pants', 'houppelande': 'robe_long'}
for _t, _l in PAIRS.items():
    assert f'torso/{_t}' in PARTS and f'lower/{_l}' in PARTS, (_t, _l)


def census():
    """counts per layer, per ambience, per gender (the contact sheets print it)."""
    from collections import Counter
    lay, amb, gen = Counter(), Counter(), Counter()
    for k, r in PARTS.items():
        lay[k.split('/')[0]] += 1
        for a in r['at']:
            amb[a] += 1
        gen[r.get('g') or 'shared'] += 1
    return dict(lay), dict(amb), dict(gen)


def demo():
    """self-check: every top's `arms` words name real sleeves, every part has genre tags, gendered body-huggers have both
    drawings; prints a hash of all parts (two runs must match: deterministic)."""
    sl = {k.split('/')[1] for k in PARTS if k.startswith('sleeves/')}
    for k, r in PARTS.items():
        assert r['at'] and (r['at'] == ['any'] or all(a in K.AMBIENCES for a in r['at'])), k
        if k.startswith('torso/'):
            for a in r.get('arms', '').split():
                assert a in sl or a in ('sleeve',), (k, a)
        if k.split('/')[0] in ('torso', 'lower', 'sleeves'):
            assert ('rows_f' in r and 'rows_m' in r) or 'rows' in r, k
    import hashlib, json
    h = hashlib.sha1(json.dumps(PARTS, sort_keys=True).encode()).hexdigest()
    print(len(PARTS), 'parts ok', census(), 'sha1', h)       # run twice: the same sha1 = deterministic
    return h


if __name__ == '__main__':
    demo()
