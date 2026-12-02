"""kit64 lane F3 -- head / face / neck wear and accessories, hand-built at 64x96 (HD art 2, 2026-11-20).
Contract: docs/features/npc-kit-64.md.  import kit64 as K, then K.reg(PARTS, layer, name, ...).

Layers this lane fills: headwear (h), facewear (h), neck (b), emblem (b: kind='accessory' -- belts, bags, gloves,
bracers, badges, sashes, implants, prostheses; the contract has no separate accessory layer), back (b: wings, tails).
Every part: `at` = the ambiences it belongs to (or ['any']), `g` where it truly reads gendered, plain-word tags and
roles. Legacy 32x48 parts keep their names (their word metadata is carried over by K.legacy()).
Head geometry (full-length art, head group: only the build's height shift): skull ell(32, 21.8, 12.9, 13.2) ->
top y8.6, sides x19.1..44.9; a hair cap adds ~1 px; hairline y14-15; brows y17-20; eye line y23; ears x16..19 /
x44..47 y22..29; chin y35-40. Light from the upper left. Deterministic: no randomness except K.rnd(seed).
"""
import math
import kit64 as K

PARTS = {}
W, H, MID = K.W, K.H, K.MID
SPH, CYL, SLAB = K.SPHERE, K.CYL, K.SLAB


# ================================================================================================ helpers
def sp(left):
    return K._sym_poly(left)


def hpoly(left):
    """symmetric straight-edged shape from its left half (top centre -> round the left -> bottom centre)."""
    return K.poly(sp(left))


def hblob(left, n=5):
    """symmetric smooth shape from its left half."""
    return K.blob(sp(left), n)


def sh(S, slot, dirs=SPH, bias=0.0, cuts=(0.16, 0.42, 0.72, 0.9), deep=True, hi=None):
    return K.shade(set(S), slot, cuts, hi=hi, deep=deep, bias=bias, dirs=dirs) if S else {}


def selout(px, S, dark='3', lit=None):
    """Selective outline: the bottom / right rim pixels of S take the deep tone (separation from what lies under);
    lit = a tone for the upper-left rim (or None to keep the shading)."""
    S = set(S)
    for (x, y) in S:
        t = px.get((x, y))
        if not t or t[0] == 'x':
            continue
        if (x, y + 1) not in S or ((x + 1, y) not in S and x >= MID - 6):
            px[(x, y)] = t[0] + dark
        elif lit and ((x - 1, y) not in S or (x, y - 1) not in S) and x < MID + 4:
            px[(x, y)] = t[0] + lit
    return px


def over(dst, src):
    dst.update(src)
    return dst


def band(S, y0, y1):
    return {p for p in S if y0 <= p[1] <= y1}


def rows_of(S):
    r = {}
    for x, y in S:
        r.setdefault(y, []).append(x)
    return {y: (min(v), max(v)) for y, v in r.items()}


def glint(px, pts, tok):
    for p in pts:
        if p in px:
            px[p] = tok
    return px


def ring_lens(cx, cy, rx, ry):
    return K.ell(cx, cy, rx, ry)


def stripe(S, slot, y0, y1, dirs=SLAB, bias=0.0):
    """a horizontal band of S re-shaded in another slot (hat band, trim)."""
    B = band(S, y0, y1)
    return selout(sh(B, slot, dirs, bias), B)


def dots(pts, tok):
    return {(int(x), int(y)): tok for x, y in pts}


def symd(px):
    """paint dict + its mirror (catch-lights should be added after)."""
    return {**px, **K.mirror(px)}


def gem(cx, cy, slot='g', r=1):
    """a small cut stone: 2x2 or 3x3 with a lit corner."""
    if r <= 1:
        return {(cx, cy): slot + '4', (cx + 1, cy): slot + '1', (cx, cy + 1): slot + '1', (cx + 1, cy + 1): slot + '0'}
    S = K.ell(cx + .5, cy + .5, r + .3, r + .3)
    px = sh(S, slot, cuts=(0.2, 0.4, 0.7, 0.95))
    px[(cx - 1 + (r > 1), cy - 1 + (r > 1))] = slot + '4'
    return px


# registration -----------------------------------------------------------------------------------------------------
def R(layer, name, px=None, at=('any',), tags=(), roles=None, g=None, f=None, m=None, back=None, back_f=None, back_m=None,
      dy=0, **meta):
    """Register a part. px = one drawing (head / face / prop), or f= / m= gendered drawings; back* = rows_back."""
    rec = K.legacy(layer, name)
    old_tags = rec.get('tags', [])
    rec['tags'] = list(dict.fromkeys(list(old_tags) + list(tags)))
    if roles is not None:
        rec['roles'] = list(dict.fromkeys(list(rec.get('roles', [])) + list(roles)))
    rec['at'] = list(at)
    if g is not None:
        rec['g'] = g
    for k, v in (('rows', px), ('rows_f', f), ('rows_m', m), ('rows_back', back), ('rows_back_f', back_f), ('rows_back_m', back_m)):
        if v:
            rec[k] = K.inside(K.shift(v, 0, dy) if dy else v)
    if dy and meta.get('clip'):
        meta['clip'] += dy
    rec.update(meta)
    rec = {k: v for k, v in rec.items() if v is not None and v != ''}
    K.reg(PARTS, layer, name, **rec)


# ================================================================================================ HEADWEAR
# hats sit on the hair cap: band / brim line ~y12-14 (just above the hairline). clip = first hair row kept.

def brim(cx, yb, rx, ry, slot='c', top=0.45, curl=0.0):
    """a hat brim seen from the front, a little from below: a flat lens. The upper half (top surface beyond the
    crown) is lit, the front edge mid, the underside dark. curl > 0 bends the sides up (stetson)."""
    S = set()
    for x in range(int(cx - rx) - 1, int(cx + rx) + 2):
        u = (x + .5 - cx) / rx
        if abs(u) > 1:
            continue
        yc = yb - curl * u ** 4 * 3.0
        h = ry * math.sqrt(max(0.0, 1 - u * u)) + 0.35
        for y in range(int(yc - h) - 1, int(yc + h) + 2):
            if abs(y + .5 - yc) <= h:
                S.add((x, y))
    px = {}
    for (x, y) in S:
        u = (x + .5 - cx) / rx
        yc = yb - curl * u ** 4 * 3.0
        v = (y + .5 - yc)
        if v < -0.3:
            d = '2' if u < 0.2 else '1'
        elif v < 0.7:
            d = '1' if u < 0.55 else '0'
        else:
            d = '0' if u < 0.4 else '3'
        px[(x, y)] = slot + d
    for (x, y) in S:
        if (x, y + 1) not in S:
            px[(x, y)] = slot + '3'
    for (x, y) in S:                                           # the brim's lit front lip, left half
        if (x, y - 1) not in S and x < cx - 2:
            px[(x, y)] = slot + '4' if x < cx - rx * 0.55 else slot + '2'
    return S, K.clean(px)


def crown_shape(left, smooth=True):
    return hblob(left) if smooth else hpoly(left)


def hat(crown_left, yb, brx, bry, slot='c', band_rows=(2, 1), band_slot='a', curl=0.0, smooth=True, crease=None,
        cuts=(0.14, 0.36, 0.70, 0.9), bias=0.0):
    """crown + brim + band. band_rows = (height, gap above brim)."""
    C = crown_shape(crown_left, smooth)
    C = {p for p in C if p[1] <= yb}
    Bs, bpx = brim(32, yb, brx, bry, slot, curl=curl)
    px = dict(bpx)
    cp = sh(C, slot, SPH, bias, cuts)
    selout(cp, C)
    if crease:
        for p in K.path(crease):
            if p in cp:
                cp[p] = slot + '0'
                q = (p[0] - 1, p[1])
                if q in cp and cp[q][1] in '12':
                    cp[q] = slot + '2'
    if band_rows and band_rows[0]:
        hgt, gap = band_rows
        y1 = int(yb) - gap
        B = band(C, y1 - hgt + 1, y1)
        cp.update(sh(B, band_slot, CYL, cuts=(0.1, 0.3, 0.7, 0.92)))
        for (x, y) in B:
            if y == y1 - hgt + 1 and x < 34:
                cp[(x, y)] = band_slot + '2'
    # the crown stands on the brim: its foot overwrites the brim's back half
    for p, t in cp.items():
        if p[1] < yb + 0.5 or p not in Bs:
            px[p] = t
    return C | Bs, px


# --- the legacy brimmed hats ----------------------------------------------------------------------------------------
def _fedora():
    left = [(32, 4.6), (29, 3.6), (25, 3.4), (21.6, 4.6), (19.6, 7.6), (18.8, 11), (18.6, 13.4), (32, 13.6)]
    S, px = hat(left, 13.2, 22.5, 2.3, crease=[(32, 4), (32, 7)], curl=0.25)
    for p in ((23, 6), (24, 7), (40, 6), (39, 7)):            # the front pinches
        if p in px:
            px[p] = 'c0'
    return px


def _tophat():
    left = [(32, 0.8), (21.4, 0.8), (21.0, 2), (21.6, 6), (21.4, 10), (20.4, 13.2), (32, 13.4)]
    S, px = hat(left, 13.0, 19.6, 2.0, band_rows=(3, 1), smooth=False, cuts=(0.12, 0.30, 0.66, 0.9), curl=0.35)
    C = hpoly(left)
    top = {p for p in C if p[1] <= 1}
    for p in top:
        px[p] = 'c1' if p[0] < 34 else 'c0'
    for y in range(3, 10):                                      # the silk sheen: one soft vertical lit strip
        if (25, y) in px:
            px[(25, y)] = 'c2' if 4 <= y <= 8 else px[(25, y)]
    return px


def _bowler():
    left = [(32, 3.4), (27, 3.6), (23.0, 5.0), (20.6, 7.6), (19.6, 10.6), (19.4, 13.4), (32, 13.6)]
    S, px = hat(left, 13.0, 18.6, 1.8, curl=0.6, cuts=(0.10, 0.30, 0.66, 0.9))
    glint(px, [(25, 6), (26, 5), (24, 7)], 'c4')
    return px


def _cowboy():
    left = [(32, 5.4), (29.5, 4.0), (25.5, 3.8), (22.4, 5.0), (20.6, 8.0), (19.8, 11), (19.6, 13.4), (32, 13.6)]
    S, px = hat(left, 13.0, 24.5, 2.6, curl=1.0, crease=[(32, 4.6), (32, 8)], band_slot='w')
    for p in ((22, 6), (23, 7), (41, 6), (40, 7)):
        if p in px:
            px[p] = 'c0'
    return px


def _boater():
    left = [(32, 5.4), (21.2, 5.4), (20.8, 9), (20.6, 12.6), (32, 12.8)]
    S, px = hat(left, 12.6, 21.0, 1.8, smooth=False, band_rows=(3, 1), cuts=(0.1, 0.32, 0.7, 0.9))
    C = hpoly(left)
    for (x, y) in C:                                            # straw weave: soft diagonal ticks on the crown
        if y < 9 and (x + y) % 4 == 0 and px.get((x, y), '')[1:] in ('1', '2'):
            px[(x, y)] = 'c0' if px[(x, y)] == 'c1' else 'c1'
    for (x, y) in S:
        if y >= 12 and (x + 2 * y) % 5 == 0 and px.get((x, y)) in ('c1', 'c2'):
            px[(x, y)] = 'c0' if px[(x, y)] == 'c1' else 'c1'
    return px


def _sunhat():
    left = [(32, 5.0), (27, 4.6), (23, 5.6), (20.8, 8.4), (20.2, 12.6), (32, 12.8)]
    S, px = hat(left, 12.6, 27.0, 3.2, curl=-0.5, band_rows=(2, 1), band_slot='y')
    for (x, y) in S:
        if (x + y) % 4 == 0 and px.get((x, y)) in ('c1', 'c2'):
            px[(x, y)] = 'c0' if px[(x, y)] == 'c1' else 'c1'
    # a ribbon bow on the left of the band
    px.update(K.grid('''
.yy.yy.
yYYyYYy
.yyyyy.
..y.y..
''', {'y': 'y0', 'Y': 'y1'}, 15, 9))
    return px


def _bucket_hat():
    left = [(32, 5.2), (25, 5.0), (21.2, 6.6), (20.0, 10), (19.6, 12.8), (32, 13.0)]
    C = hblob(left)
    px = sh(C, 'c', SPH)
    selout(px, C)
    # the drooping brim: a trapezoid sloping out and down
    B = hpoly([(32, 12.4), (19.6, 12.4), (15.4, 16.4), (15.8, 17.4), (32, 17.0)])
    bp = sh(B, 'c', SLAB, bias=0.15)
    for (x, y) in B:
        if y == 12:
            bp[(x, y)] = 'c3'
        if (x, y + 1) not in B:
            bp[(x, y)] = 'c3'
    for (x, y) in B:                                            # stitched rings on the brim
        if y == 15 and bp[(x, y)][1] != '3' and x % 2 == 0:
            bp[(x, y)] = 'c0'
    for (x, y) in C:
        if y == 9 and x % 2 == 1:
            px[(x, y)] = 'c0'
    px.update(bp)
    return px


def _tricorn():
    """three cocked sides seen from the front: two up-turned wings and a front point dipping over the brow;
    gold braid on the turned-up edge, the crown's dome above."""
    left = [(32, 7.6), (27, 6.2), (22, 4.4), (17.4, 3.0), (14.4, 3.2), (14.8, 5.4), (17.6, 9.6), (22.4, 12.6), (27.6, 14.6), (32, 16.4)]
    S = hpoly(left)
    Cr = hblob([(32, 1.2), (27, 1.6), (23.2, 3.6), (22.0, 6.6), (32, 7.0)]) - S
    px = sh(Cr, 'c', SPH, bias=0.1)
    selout(px, Cr)
    bp = sh(S, 'c', SLAB, bias=0.05)
    for (x, y) in S:                                            # turned-up edge: braid
        if (x, y - 1) not in S:
            bp[(x, y)] = 'a2' if x < 32 else 'a1'
            if (x, y + 1) in S:
                bp[(x, y + 1)] = 'a0' if x < 32 else 'a3'
        elif (x, y + 1) not in S:
            bp[(x, y)] = 'c3'
    for (x, y) in S:                                            # the cocked brim's inner shadow under the braid
        if (x, y - 2) not in S and (x, y - 1) in S and (x, y + 1) in S:
            bp[(x, y)] = 'c3' if x > 30 else 'c0'
    px.update(bp)
    px.update(gem(31, 12, 'g', 2))
    return px


def _conical(tassel=False):
    """the asian conical straw hat (dou li / kasa / non la): a shallow cone with radial straw ribs."""
    left = [(32, 1.6), (30.6, 2.4), (20, 8.6), (11.0, 13.6), (10.6, 14.6), (32, 14.8)]
    S = hpoly(left)
    px = {}
    for (x, y) in S:
        ang = math.atan2(x + .5 - 32, y + .5 - 1.0)              # radial position
        u = (x + .5 - 32) / 22
        d = '2' if u < -0.25 else '1' if u < 0.3 else '0'
        if y >= 13:
            d = '0' if u < 0.5 else '3'
        k = int((ang + 2) * 22)
        if k % 3 == 0 and y < 13 and y > 2:
            d = {'2': '1', '1': '0', '0': '3'}.get(d, d)
        px[(x, y)] = 'c' + d
    for (x, y) in S:
        if (x, y + 1) not in S:
            px[(x, y)] = 'c3'
    for p in ((31, 2), (32, 2), (30, 3)):
        if p in px:
            px[p] = 'c4'
    px = K.clean(px, 1)
    if tassel:                                                  # a cord to the chin and red tassels at the rim
        for y in range(15, 34):
            for x in (19,):
                px[(x - (y > 26), y)] = 'a0' if y % 3 else 'a1'
        for cx in (14, 49):
            px.update(K.grid('''
.a.
aAa
aaa
aAa
.a.
''', {'a': 'y0', 'A': 'y1'}, cx - 1, 14))
    return px


def _sombrero():
    left = [(32, 0.8), (28.6, 1.2), (25.6, 4.2), (23.6, 9), (23.0, 13.0), (32, 13.2)]
    S, px = hat(left, 12.8, 30.5, 3.0, curl=1.2, band_rows=(2, 1), band_slot='a')
    for (x, y) in S:
        if y > 11 and (x % 5 == 0) and px.get((x, y), 'c3')[1] in '12':
            px[(x, y)] = 'a1'
    return px


def _wizard_hat(witch=False):
    """a tall cone on a wide brim; the wizard's tip flops left, the witch's bends right and is creased."""
    spine = [(32, 13.4), (31.6, 9), (30.0, 5.0), (26.6, 2.2), (23.4, 1.6)] if not witch else             [(32, 13.4), (31.4, 9.4), (32.6, 5.2), (36.4, 2.4), (40.6, 2.2)]
    C = K.stroke(spine, 8.4, 0.7)
    C = {p for p in C if p[1] <= 13 and p[1] >= 0}
    Bs, bpx = brim(32, 13.6, 24.0 if witch else 21.0, 2.6, 'c', curl=0.4)
    px = dict(bpx)
    cp = sh(C, 'c', SPH, cuts=(0.12, 0.34, 0.70, 0.9))
    selout(cp, C)
    for p in K.path([(int(x), int(y)) for x, y in spine[1:4]]):     # the fold along the cone
        q = (p[0] + 2, p[1])
        if q in cp and cp[q][1] in '12':
            cp[q] = 'c0'
    B = band(C, 11, 12)
    cp.update(sh(B, 'a', CYL))
    for p, t in cp.items():
        if p[1] < 13.5 or p not in Bs:
            px[p] = t
    if not witch:                                               # stars on the cone
        for (x, y) in ((29, 8), (34, 6), (27, 4)):
            px.update({(x, y): 'g4', (x + 1, y): 'g1', (x, y + 1): 'g1', (x - 1, y): 'g1', (x, y - 1): 'g1'})
    else:
        px.update(gem(31, 11, 'm'))
        for p in ((33, 7), (34, 7), (35, 8)):                    # a crumple
            if p in px:
                px[p] = 'c3'
    return px


def _mitre():
    left = [(32, 0.6), (28, 3.4), (24.2, 7.6), (22.8, 11), (23.0, 13.2), (32, 13.4)]
    S = hpoly(left)
    px = sh(S, 'c', CYL, cuts=(0.1, 0.3, 0.7, 0.9))
    selout(px, S)
    for y in range(1, 14):                                      # the gold orphrey: a vertical band and a lower band
        for x in (31, 32):
            if (x, y) in S:
                px[(x, y)] = 'a2' if x == 31 else 'a1'
    for (x, y) in S:
        if y in (11, 12):
            px[(x, y)] = 'a1' if x < 34 else 'a0'
        if y == 11 and x < 30:
            px[(x, y)] = 'a2'
    for (x, y) in S:                                            # the mitre's split: the two horns
        if y <= 3 and abs(x + .5 - 32) < 1:
            px.pop((x, y), None)
    px.update({(28, 7): 'a1', (29, 6): 'a1', (30, 5): 'a1', (34, 5): 'a0', (35, 6): 'a0', (36, 7): 'a0'})
    px.update(gem(31, 8, 'g'))
    return px


# --- caps ---------------------------------------------------------------------------------------------------------------
def cap_dome(top=6.0, yb=13.0, half=14.6, flat=0.0):
    left = [(32, top), (27, top + 0.3 + flat), (22.4, top + 1.8), (19.4, top + 4.2), (17.8, yb - 2.6), (17.4, yb + 0.4), (32, yb + 0.6)]
    return hblob(left)


def visor(yb, rx, depth, x0=32, slot='c', tilt=0.0):
    """a cap's peak seen from the front: a lens hanging below the band, lit on top, shadowed beneath."""
    S = set()
    for x in range(int(x0 - rx) - 1, int(x0 + rx) + 2):
        u = (x + .5 - x0) / rx
        if abs(u) > 1:
            continue
        d = depth * math.sqrt(1 - u * u) + 0.6
        yc = yb + tilt * u
        for y in range(int(yc) - 1, int(yc + d) + 2):
            if yc - 0.6 <= y + .5 <= yc + d:
                S.add((x, y))
    px = {}
    for (x, y) in S:
        u = (x + .5 - x0) / rx
        top = (x, y - 1) not in S
        bot = (x, y + 1) not in S
        px[(x, y)] = slot + ('3' if bot else ('2' if u < -0.2 else '1') if top else ('1' if u < -0.3 else '0'))
    return S, px


def _baseball_cap():
    C = cap_dome(5.4, 13.2)
    px = sh(C, 'c', SPH)
    selout(px, C)
    for x0, y0, x1, y1 in ((32, 5, 32, 13), (24, 7, 21, 13), (40, 7, 43, 13)):   # panel seams
        for p in K.line(x0, y0, x1, y1):
            if p in px:
                px[p] = 'c0'
    px.update({(31, 5): 'c2', (32, 5): 'c2', (31, 6): 'c1', (32, 6): 'c1'})   # the button
    Vs, vp = visor(13.0, 13.4, 3.6)
    px.update(vp)
    px.update(gem(30, 9, 'g'))
    return px


def _peaked_cap(badge=True, top_w=17.6, yb=12.6, slot='c'):
    """military / police peaked cap: a flat wide top over a band, a short glossy black peak."""
    left = [(32, 4.0), (25, 4.0), (top_w - 0.4 + 32 - 32 - 1.4, 4.6), (top_w - 2.6, 6.2), (19.4, 9.4), (19.0, yb), (32, yb)]
    left = [(32, 4.0), (24, 3.8), (16.4, 4.6), (15.6, 5.8), (19.0, 9.0), (19.0, yb), (32, yb)]
    T = hpoly(left)
    px = sh(T, slot, SLAB, cuts=(0.12, 0.34, 0.72, 0.9))
    selout(px, T)
    for (x, y) in T:
        if y <= 4 and x < 30:
            px[(x, y)] = slot + '2'
    B = band(T, 9, int(yb))
    px.update(sh(B, 'a', CYL))
    for (x, y) in B:
        if y == 9:
            px[(x, y)] = 'a3'
    Vs, vp = visor(yb + 0.6, 12.0, 2.2, slot='x')
    for p in Vs:                                                # patent-black peak with a hard shine
        vp[p] = 'x9'
    for (x, y) in Vs:
        if (x, y - 1) not in Vs and 24 <= x <= 30:
            vp[(x, y)] = 'xc'
        if (x, y + 1) not in Vs:
            vp[(x, y)] = 'x5'
    px.update(vp)
    if badge:
        px.update(K.grid('''
.mm.
mMmm
mmmM
.mm.
''', {'m': 'm1', 'M': 'm4'}, 30, 5))
        px[(31, 6)] = 'm4'
    return px


def _flat_cap():
    left = [(32, 6.2), (25, 6.0), (20.4, 7.4), (18.2, 10.0), (18.0, 13.2), (32, 13.4)]
    C = hblob(left)
    px = sh(C, 'c', SPH, bias=0.05)
    selout(px, C)
    # the cap's front slopes down into a short bill
    Vs, vp = visor(12.6, 13.0, 2.6, tilt=0.0)
    px.update(vp)
    for (x, y) in C:                                            # tweed: soft herringbone ticks
        if y < 12 and (x * 2 + y * 3) % 7 == 0 and px[(x, y)][1] in '12':
            px[(x, y)] = 'c0'
    for p in K.path([(20, 12), (26, 9), (32, 8.5), (38, 9), (44, 12)]):
        if p in px and p[1] < 12:
            px[p] = 'c0'
    return px


def _newsboy():
    left = [(32, 4.6), (24, 4.6), (18.2, 6.4), (16.2, 9.2), (17.4, 12.4), (18.4, 13.2), (32, 13.4)]
    C = hblob(left)
    px = sh(C, 'c', SPH)
    selout(px, C)
    for a in range(8):                                          # 8 panels radiating from the button
        ang = math.pi * (0.1 + a / 7 * 0.8)
        for p in K.path([(32, 5), (32 - 15 * math.cos(ang), 5 + 7 * math.sin(ang))]):
            if p in px and px[p][1] != '3':
                px[p] = 'c0'
    px.update({(31, 4): 'c2', (32, 4): 'c1'})
    Vs, vp = visor(12.8, 11.0, 2.4)
    px.update(vp)
    return px


def _beanie(pom=False, cuff=True, slot='c'):
    C = hblob([(32, 5.6), (26, 5.8), (21.0, 7.6), (18.4, 10.8), (17.4, 14.6), (17.4, 16.0), (32, 16.2)])
    px = sh(C, slot, SPH, cuts=(0.14, 0.38, 0.72, 0.9))
    for (x, y) in C:                                            # knit ribs: vertical columns that follow the dome
        xx = 32 + (x + .5 - 32) * (1.0 + (14 - min(y, 14)) * 0.035)
        if int(xx) % 3 == 0 and y > 6 and px[(x, y)][1] in '12':
            px[(x, y)] = slot + ('1' if px[(x, y)][1] == '2' else '0')
    selout(px, C)
    if cuff:
        B = band(C, 12, 16)
        cp = sh(B, slot, CYL, bias=-0.05)
        for (x, y) in B:
            if y == 12:
                cp[(x, y)] = slot + '3' if x > 30 else slot + '0'
            elif x % 2 == 0 and cp[(x, y)][1] in '12':
                cp[(x, y)] = slot + ('1' if cp[(x, y)][1] == '2' else '0')
        selout(cp, B)
        px.update(cp)
    if pom:
        Pm = K.ell(32, 3.4, 4.0, 3.4)
        pp = sh(Pm, 'a', SPH)
        pp = K.curls(dict((p, 'h' + t[1]) for p, t in pp.items()), Pm, 7, sp=2.6, r=1.4)
        px.update({p: 'a' + t[1] for p, t in pp.items()})
    return px


def _bandana():
    C = hblob([(32, 6.4), (26, 6.4), (21.0, 8.2), (18.4, 11.4), (17.8, 15.2), (32, 14.2)])
    px = sh(C, 'c', SPH)
    selout(px, C)
    for (x, y) in C:                                            # paisley dots
        if (x * 3 + y * 5) % 11 == 0 and px[(x, y)][1] in '120':
            px[(x, y)] = 'a1'
    # the knot and two tails over the left ear
    kn = K.ell(17.2, 14.6, 2.0, 1.8) | K.stroke([(16.6, 15), (13.6, 19.4), (13.0, 22.6)], 1.4, 0.7) | \
        K.stroke([(17.4, 15.6), (16.0, 20), (16.4, 23.6)], 1.3, 0.6)
    kp = sh(kn, 'c', CYL, bias=0.1)
    selout(kp, kn)
    px.update(kp)
    return px


def _headband(slot='y', y0=12, y1=14, knot=True, name=''):
    S = {p for p in K.ell(32, 21.0, 15.0, 14.6) if y0 <= p[1] <= y1} - K.ell(32, 23.4, 9.0, 8.0)
    S = {p for p in K.ell(32, 21.0, 15.0, 14.6) if y0 <= p[1] <= y1}
    px = sh(S, slot, CYL, cuts=(0.1, 0.32, 0.72, 0.9))
    selout(px, S)
    for (x, y) in S:
        if y == y0 and x < 30:
            px[(x, y)] = slot + '2'
    if knot:
        kn = K.stroke([(46, y0 + 1), (49.6, y0 + 6), (50.6, y0 + 11)], 1.4, 0.6) | K.stroke([(46, y0 + 1.5), (47.4, y0 + 7.4), (46.4, y0 + 12)], 1.2, 0.5)
        kp = sh(kn, slot, CYL, bias=0.2)
        selout(kp, kn)
        px.update(kp)
    return px


def _hachimaki():
    px = _headband('u', 12, 14, knot=True)
    px.update(K.grid('''
.nnn.
nnNnn
nnnnn
.nnn.
''', {'n': 'y1', 'N': 'y2'}, 30, 11))
    return px


def _sweatband():
    S = {p for p in K.ell(32, 21.0, 15.0, 14.6) if 12 <= p[1] <= 15}
    px = sh(S, 'c', CYL, cuts=(0.1, 0.32, 0.72, 0.9))
    for (x, y) in S:
        if x % 2 == 0 and px[(x, y)][1] in '12':
            px[(x, y)] = 'c' + ('1' if px[(x, y)][1] == '2' else '0')
    selout(px, S)
    for x in range(20, 44):
        if (x, 13) in px and x not in (22, 23):
            pass
    for (x, y) in S:
        if y == 13 and 24 <= x <= 39:
            px[(x, y)] = 'a1' if x < 34 else 'a0'
    return px


# --- helmets -----------------------------------------------------------------------------------------------------------
def metal(S, slot='m', bias=0.0, glint_at=None, dirs=SPH):
    """polished metal: hard 5-tone ramp, a sharp glint arc upper left."""
    px = sh(S, slot, dirs, bias, cuts=(0.10, 0.28, 0.60, 0.86))
    selout(px, S)
    if glint_at:
        x0, y0, n = glint_at
        for k in range(n):
            p = (x0 + k, y0 - (k // 2))
            if p in px:
                px[p] = slot + '4'
    return px


def shell(rx=15.4, ry=15.0, cy=21.4, y_rim=31.0, top=0.0):
    return {p for p in K.ell(32, cy - top / 2, rx, ry + top / 2) if p[1] <= y_rim}


def window(line=15.0, side=31.0, w=0.0):
    return K.face_window(line, side, w)


def rivets(px, pts, slot='m'):
    for (x, y) in pts:
        px[(x, y)] = slot + '4'
        px[(x + 1, y + 1)] = slot + '3'
    return px


def _helmet_open():
    """kettle-style open-face helm: a riveted brow band, cheek guards, a ridge."""
    S = shell(15.4, 15.2, 21.4, 33.0) - window(16.0, 40.0, -0.4)
    S = {p for p in S if not (p[1] > 27 and (p[0] < 16 or p[0] > 47))}
    px = metal(S, glint_at=(22, 9, 6))
    for p in K.line(32, 7, 32, 15):                              # the raised ridge
        px[p] = 'm2'
        px[(p[0] + 1, p[1])] = 'm0'
    B = {p for p in S if 13 <= p[1] <= 15}
    px.update(metal(B, bias=-0.1, dirs=CYL))
    rivets(px, [(22, 14), (27, 14), (36, 14), (41, 14), (19, 22), (19, 27), (44, 22), (44, 27)])
    return px


def _helmet_full():
    """great helm: a flat-topped cylinder, an eye slit, breaths, a cross reinforcement."""
    S = hpoly([(32, 5.6), (22, 5.8), (18.2, 8.6), (17.2, 14), (17.2, 34.4), (19.6, 37.2), (32, 38.0)])
    px = metal(S, dirs=CYL)
    for y in range(9, 34):
        px[(20, y)] = 'm4' if 12 <= y <= 20 else 'm2'
        px[(21, y)] = 'm2'
    for x in range(20, 44):                                       # eye slit
        for y in (22, 23):
            if (x, y) in S and not (31 <= x <= 32):
                px[(x, y)] = 'x5' if y == 22 else 'x9'
    for y in range(9, 37):                                       # the cross band down the middle
        if (31, y) in S:
            px[(31, y)] = 'm2'
            px[(32, y)] = 'm1'
    for (x, y) in [(24, 29), (26, 29), (28, 29), (35, 29), (37, 29), (39, 29), (25, 31), (27, 31), (36, 31), (38, 31)]:
        px[(x, y)] = 'x5'
    for x in range(18, 46):
        if (x, 20) in S:
            px[(x, 20)] = 'm2' if x < 32 else 'm1'
    return px


def _nasal_helm():
    """spangenhelm with a nose guard (norse / norman)."""
    S = shell(15.0, 14.6, 21.6, 18.0)
    S |= {p for p in K.ell(32, 21, 15.6, 15) if 15 <= p[1] <= 17}
    N = {(x, y) for x in (31, 32) for y in range(16, 30)} | {(30, 28), (33, 28), (30, 29), (33, 29)}
    px = metal(S, glint_at=(22, 10, 6))
    for x0, y0, x1, y1 in ((32, 7, 32, 15), (26, 8, 23, 15), (38, 8, 41, 15)):   # the frame
        for p in K.line(x0, y0, x1, y1):
            if p in px:
                px[p] = 'a1' if p[0] <= 32 else 'a0'
    B = {p for p in S if 15 <= p[1] <= 17}
    px.update(sh(B, 'a', CYL))
    np_ = {p: ('m2' if p[0] <= 31 else 'm0') for p in N}
    np_[(31, 29)] = 'm1'
    np_[(32, 29)] = 'm3'
    px.update(np_)
    rivets(px, [(21, 16), (26, 16), (37, 16), (42, 16)], 'a')
    return px


def _horned_helm(wings=False):
    px = _nasal_helm()
    if not wings:
        Hn = K.stroke([(19.0, 13.0), (14.6, 11.0), (11.6, 6.4), (11.8, 2.0)], 2.6, 0.5)
        T = K.shade_t(Hn, CYL)
        hp = {}
        for p, t in T.items():
            hp[p] = 'xf' if t < 0.4 else 'x6' if t < 0.8 else 'xk'
        for (x, y) in Hn:                                        # horn rings
            if y % 3 == 0 and hp[(x, y)] == 'xf':
                hp[(x, y)] = 'x6'
        for (x, y) in Hn:
            if (x, y + 1) not in Hn:
                hp[(x, y)] = 'xk'
        px.update(hp)
        px.update(K.mirror(hp))
    else:
        Wg = set()
        for a, b in [((18, 13), (8, 3)), ((18, 14), (7, 7)), ((18, 15), (8, 11))]:
            Wg |= K.stroke([a, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 - 1.4), b], 1.6, 0.6)
        wp = sh(Wg, 'u', SPH, cuts=(0.2, 0.5, 0.8, 0.95))
        for (x, y) in Wg:
            if (x, y + 1) not in Wg:
                wp[(x, y)] = 'u0'
        px.update(wp)
        px.update(K.mirror(wp))
    return px


def _crested_helm():
    """roman galea: a bowl, cheek plates, a red horsehair crest."""
    S = shell(15.0, 14.8, 21.6, 31.0) - window(16.4, 40.0, -0.6)
    S = {p for p in S if not (p[1] > 26 and (p[0] < 17 or p[0] > 46))}
    px = metal(S, 'm', glint_at=(22, 10, 6))
    B = {p for p in S if 15 <= p[1] <= 16}
    px.update(sh(B, 'a', CYL))
    Cr = hblob([(32, -0.4), (27, -0.2), (22.8, 1.4), (21.0, 4.2), (22.6, 7.6), (32, 8.0)])
    Cr = {p for p in Cr if p[1] >= 0}
    cp = sh(Cr, 'y', SPH)
    for (x, y) in Cr:                                            # horsehair: vertical strands
        if x % 2 == 0 and cp[(x, y)][1] in '12':
            cp[(x, y)] = 'y' + ('1' if cp[(x, y)][1] == '2' else '0')
    selout(cp, Cr)
    px.update(cp)
    for y in range(7, 10):
        px[(31, y)] = 'm1'
        px[(32, y)] = 'm0'
    return px


def _kabuto():
    """samurai kabuto: a ribbed bowl, a flaring shikoro neck guard, fukigaeshi turnbacks and a golden maedate."""
    S = shell(14.8, 14.0, 21.2, 15.0)
    px = sh(S, 'c', SPH, cuts=(0.12, 0.34, 0.68, 0.9))
    for a in range(-5, 6):                                       # bowl plates (suji)
        for p in K.path([(32, 7), (int(32 + a * 2.8), 15)]):
            if p in px and px[p][1] in '124':
                px[p] = 'c0'
    selout(px, S)
    Sk = set()
    for k, (y, half) in enumerate(((15, 17.0), (17, 19.0), (19, 21.0), (21, 22.6))):
        Sk |= {(x, yy) for yy in (y, y + 1) for x in range(int(32 - half), int(32 + half)) if abs(x + .5 - 32) > 11.5 - k * 0.2}
    sp_ = {}
    for (x, y) in Sk:
        top = (x, y - 1) not in Sk
        sp_[(x, y)] = 'c' + ('2' if top and x < 32 else '1' if x < 32 else '0')
        if (x, y + 1) not in Sk:
            sp_[(x, y)] = 'c3'
    for (x, y) in Sk:                                            # lacing (odoshi)
        if (x % 3 == 0) and (x, y + 1) in Sk and (x, y - 1) in Sk:
            sp_[(x, y)] = 'y1'
    px.update(sp_)
    for x in range(18, 46):                                      # the brim (mabizashi)
        px[(x, 15)] = 'c2' if x < 32 else 'c1'
        px[(x, 16)] = 'c3'
    T = {(x, y) for x in range(14, 18) for y in range(13, 18)}   # fukigaeshi: little turnbacks
    tp = {p: ('a1' if p[1] == 13 else 'c1' if p[0] < 16 else 'c0') for p in T}
    tp.update({(14, 13): 'a2', (14, 17): 'c3', (15, 17): 'c3', (16, 17): 'c3', (17, 17): 'c3'})
    px.update(tp)
    px.update(K.mirror(tp))
    M = K.stroke([(31, 14), (27, 9), (24.6, 3.4), (25.4, 0.6)], 1.4, 0.6) | K.stroke([(33, 14), (37, 9), (39.4, 3.4), (38.6, 0.6)], 1.4, 0.6)
    px.update(sh(M, 'a', CYL, cuts=(0.2, 0.45, 0.75, 0.95)))
    px.update(gem(31, 12, 'g'))
    return px


def _hardhat():
    C = cap_dome(6.6, 14.0)
    px = sh(C, 'c', SPH, cuts=(0.10, 0.30, 0.66, 0.9))
    selout(px, C)
    for y in range(7, 14):                                       # moulded ridge
        px[(31, y)] = 'c2'
        px[(32, y)] = 'c0'
    Bs, bp = brim(32, 14.2, 18.6, 1.4, 'c')
    px.update({p: t for p, t in bp.items() if p[1] >= 14})
    glint(px, [(24, 9), (25, 8), (26, 8)], 'c4')
    return px


def _bike_helmet():
    C = hblob([(32, 5.4), (26, 5.6), (21.0, 7.6), (18.0, 11.4), (17.6, 15.4), (19.6, 16.4), (32, 15.6)])
    px = sh(C, 'c', SPH, cuts=(0.1, 0.3, 0.66, 0.9))
    for k in (-8, -3, 3, 8):                                     # vents
        for y in range(7, 12):
            x = int(32 + k * (0.7 + (y - 7) * 0.06))
            if (x, y) in px:
                px[(x, y)] = 'x5' if y < 11 else 'x9'
    selout(px, C)
    for (x, y) in C:
        if y >= 14:
            px[(x, y)] = 'a1' if x < 32 else 'a0'
    glint(px, [(22, 9), (23, 8)], 'c4')
    for y in range(17, 34):                                      # chin strap
        px[(19 + (y > 28), y)] = 'x9'
        px[(44 - (y > 28), y)] = 'x9'
    return px


def _cyber_helmet():
    """full sci helmet: a smooth shell and a glowing visor band, ear pods (noface)."""
    S = hblob([(32, 5.2), (25, 5.4), (19.8, 8.4), (17.0, 14), (16.6, 24), (17.6, 32), (21.6, 37.2), (32, 38.6)])
    px = sh(S, 'c', SPH, cuts=(0.1, 0.3, 0.64, 0.88))
    selout(px, S)
    V = hpoly([(32, 19.4), (22, 19.2), (18.8, 21), (18.8, 25.6), (22, 27.4), (32, 26.6)])
    vp = {}
    for (x, y) in V:
        vp[(x, y)] = 'n2' if y in (20, 21) and x < 32 else 'n1' if y < 25 else 'n0'
    for (x, y) in V:
        if (x, y + 1) not in V:
            vp[(x, y)] = 'n3'
        elif (x, y - 1) not in V:
            vp[(x, y)] = 'n4'
    px.update(vp)
    ep = metal(K.ell(17.2, 25.0, 2.6, 4.0), 'm')
    px.update(ep)
    px.update(K.mirror(ep))
    for y in range(31, 35):
        for x in range(27, 37):
            if (x, y) in S and (x + y) % 2 == 0:
                px[(x, y)] = 'c0'
    glint(px, [(23, 9), (24, 8), (25, 8)], 'c4')
    return px


def _spartan():
    """corinthian helm: one bronze shell with a T-shaped face opening, a horsehair crest."""
    S = hblob([(32, 6.0), (25, 6.2), (20.0, 9.0), (17.4, 15), (17.2, 26), (18.6, 33), (22.4, 38.0), (32, 38.6)])
    T = hpoly([(32, 20.4), (21.8, 20.4), (21.6, 25.6), (28.6, 26.4), (29.0, 39), (32, 39)])
    S -= T
    px = metal(S, 'a', glint_at=(21, 13, 5))
    for (x, y) in S:                                             # the eyebrow ridge
        if y == 19 and 21 <= x <= 42:
            px[(x, y)] = 'a2' if x < 32 else 'a1'
    for (x, y) in T:
        if 20 <= y <= 25 and (x < 29 or x > 34):
            px[(x, y)] = 'x5'
    Cr = hblob([(32, -0.6), (28.4, 0.4), (27.8, 3), (28.6, 8), (32, 8)])
    Cr = {p for p in Cr if p[1] >= 0}
    cp = sh(Cr, 'y', CYL)
    for (x, y) in Cr:
        if x % 2 == 1 and cp[(x, y)][1] in '12':
            cp[(x, y)] = 'y0'
    px.update(cp)
    return px


def _morion():
    """conquistador / pikeman: a crested comb, a brim swept up to points."""
    C = hblob([(32, 6.8), (25.6, 6.8), (21.6, 9.0), (20.4, 12), (20.4, 14.6), (32, 14.8)])
    Cb = hpoly([(32, 1.2), (30.6, 1.6), (29.6, 6.8), (32, 7)])
    S = C | Cb
    px = metal(S, glint_at=(23, 10, 4))
    Br = hpoly([(32, 14.2), (20, 14.2), (14.0, 12.0), (11.6, 9.6), (12.4, 11.8), (16.4, 15.8), (22, 17.0), (32, 17.0)])
    bp = metal(Br, dirs=SLAB)
    for (x, y) in Br:
        if (x, y - 1) not in Br and x < 30:
            bp[(x, y)] = 'm4' if x < 20 else 'm2'
    px.update(bp)
    rivets(px, [(23, 13), (28, 13), (35, 13), (40, 13)])
    return px


def _pickelhaube():
    C = cap_dome(6.4, 14.0)
    px = sh(C, 'w', SPH, cuts=(0.08, 0.26, 0.62, 0.88))
    selout(px, C)
    glint(px, [(23, 8), (24, 8), (22, 9)], 'w4')
    Sp = hpoly([(32, 0.4), (31.2, 1.2), (30.8, 5.2), (29.2, 6.8), (32, 7.0)])
    px.update(metal(Sp))
    Vs, vp = visor(14.2, 12.0, 2.0)
    px.update({p: 'w' + t[1] for p, t in vp.items()})
    px.update(K.grid('''
..mm..
.mMMm.
mMmmMm
.mmmm.
..mm..
''', {'m': 'm1', 'M': 'm2'}, 29, 8))
    return px


def _steel_helmet(kind='brodie'):
    """WWI brodie (flat dish), WWII stahlhelm (coal scuttle), modern combat helmet (kevlar + cover)."""
    if kind == 'brodie':
        C = hblob([(32, 6.6), (25, 6.8), (21.0, 9.0), (19.6, 12.4), (32, 12.6)])
        Bs, bp = brim(32, 13.0, 21.4, 1.6, 'c', curl=-0.3)
        px = dict(bp)
        cp = sh(C, 'c', SPH)
        selout(cp, C)
        px.update({p: t for p, t in cp.items() if p[1] <= 12})
    elif kind == 'stahlhelm':
        S = hblob([(32, 5.6), (25, 5.8), (20.4, 8.4), (18.0, 12.4), (17.4, 16.4), (16.0, 21.6), (14.6, 24.2), (18.6, 23.6), (21.4, 17.8),
                   (26, 16.4), (32, 16.2)])
        px = sh(S, 'c', SPH, cuts=(0.1, 0.3, 0.66, 0.9), bias=-0.06)
        selout(px, S)
        for (x, y) in S:                                         # the rolled rim catches the light
            if (x, y + 1) not in S and (x, y - 1) in S and x < 40:
                px[(x, y - 1)] = 'c2' if x < 30 else 'c1'
        for p in K.path([(17, 16), (19, 13), (23, 9)]):
            if p in px:
                px[p] = 'c4'
        for p in ((19, 15), (44, 15)):
            px[p] = 'c4'
            px[(p[0] + 1, p[1] + 1)] = 'c0'
    else:
        S = hblob([(32, 5.4), (25, 5.6), (20.0, 8.4), (17.8, 12.6), (17.2, 18.4), (17.8, 20.4), (20.6, 18.4), (23, 15.8), (32, 15.4)])
        px = sh(S, 'c', SPH, cuts=(0.12, 0.34, 0.7, 0.9))
        for (x, y) in S:                                         # cloth cover: soft camo blots
            if ((x // 3) * 7 + (y // 2) * 5) % 9 == 0 and px[(x, y)][1] in '120':
                px[(x, y)] = 'u' + px[(x, y)][1]
        selout(px, S)
        G = {(x, y) for x in range(21, 43) for y in (10, 11, 12)}   # goggles on the front, strap
        gp = {p: ('x9' if p[1] != 10 else 'x5') for p in G}
        for cx in (26, 37):
            gp.update({(cx - 2, 11): 'n1', (cx - 1, 11): 'n2', (cx, 11): 'n1', (cx + 1, 11): 'n0', (cx - 2, 12): 'n0',
                       (cx - 1, 12): 'n1', (cx, 12): 'n0', (cx + 1, 12): 'n3'})
        px.update(gp)
        for y in range(19, 33):
            px[(19, y)] = 'x9'
            px[(44, y)] = 'x9'
    return px


def _riot_helmet():
    """riot / motorcycle helmet with a raised smoked visor and a chin bar."""
    S = hblob([(32, 5.2), (25, 5.4), (19.8, 8.4), (17.0, 14), (16.6, 24), (17.8, 31.4), (20.4, 34.6), (23, 32.0), (22, 25), (32, 24)])
    S |= hblob([(32, 31.0), (24, 31.6), (21.6, 34.8), (24, 38.0), (32, 38.6)])
    S -= hpoly([(32, 17.0), (22.4, 17.0), (21.4, 24.4), (23.0, 31.0), (32, 30.4)])
    px = sh(S, 'c', SPH, cuts=(0.1, 0.3, 0.66, 0.9))
    selout(px, S)
    V = hpoly([(32, 11.4), (21.0, 11.6), (19.4, 14.0), (20.6, 17.4), (32, 17.2)])
    vp = {}
    for (x, y) in V:
        vp[(x, y)] = 'x9' if y > 12 else 'xc'
        if y == 12 and x < 30:
            vp[(x, y)] = 'x3'
        if (x, y + 1) not in V:
            vp[(x, y)] = 'x5'
    px.update(vp)
    glint(px, [(22, 8), (23, 7), (24, 7)], 'c4')
    return px


def _space_helmet():
    """a glass bubble over the head with a metal neck ring (scifi): only the rim and glints are drawn."""
    B = K.ell(32, 22.6, 18.6, 18.2)
    E = B - K.shrink(B, 1)
    px = {p: 'x3' if p[0] < 32 and p[1] < 22 else 'xc' for p in E}
    for p in K.path([(19, 16), (20, 12), (23, 8), (27, 6)]):    # the big reflection arc
        px[p] = 'x1'
        q = (p[0] + 1, p[1] + 1)
        if q in B:
            px[q] = 'x3'
    for p in ((41, 33), (42, 32), (43, 30)):
        px[p] = 'x3'
    Rn = {(x, y) for x in range(14, 50) for y in (38, 39, 40, 41)} & K.ell(32, 38, 18.6, 6.2)
    px.update(metal(Rn, dirs=CYL))
    for x in (20, 26, 37, 43):
        if (x, 39) in px:
            px[(x, 39)] = 'n1'
    return px


def _pilot_helmet():
    """mecha / jet pilot helmet: a hard shell, side mics, a tinted visor down to the nose."""
    S = hblob([(32, 5.0), (25, 5.2), (19.8, 8.2), (17.0, 13.6), (16.6, 23.6), (18.4, 30.4), (21.4, 31.4), (22.4, 26), (32, 26)])
    px = sh(S, 'c', SPH, cuts=(0.1, 0.3, 0.66, 0.9))
    selout(px, S)
    for y in range(6, 17):                                       # the coloured stripe down the crown
        for x in (30, 31, 32, 33):
            if (x, y) in px:
                px[(x, y)] = 'a2' if x == 30 else 'a1' if x < 33 else 'a0'
    V = hpoly([(32, 16.4), (21.0, 16.6), (19.8, 20.0), (21.4, 26.4), (26.4, 28.0), (32, 27.0)])
    vp = {}
    for (x, y) in V:
        vp[(x, y)] = 'n0' if y > 19 else 'n1'
        if (x, y + 1) not in V:
            vp[(x, y)] = 'n3'
    for p in K.line(23, 18, 27, 18):
        vp[p] = 'n4'
    for p in K.line(22, 19, 24, 19):
        vp[p] = 'n2'
    px.update(vp)
    mp = metal(K.ell(17.6, 26.0, 2.4, 3.8))
    mp.update({p: 'x9' for p in K.path([(18, 30), (21, 32), (25, 33)])})
    px.update(mp)
    px.update(metal(K.mirror(K.ell(17.6, 26.0, 2.4, 3.8))))
    glint(px, [(22, 9), (23, 8), (24, 8)], 'c4')
    return px


def _diving_helmet():
    """brass hard-hat diving helmet with round ports (noface)."""
    S = K.ell(32, 23.0, 17.4, 17.2)
    S = {p for p in S if p[1] <= 39}
    px = metal(S, 'a', glint_at=(20, 12, 6))
    P1 = K.ell(32, 24.0, 7.4, 7.2)
    for p in P1:
        px[p] = 'x9' if p[0] > 30 or p[1] > 25 else 'xc'
    for (x, y) in P1:                                            # the port grille
        if x in (29, 32, 35):
            px[(x, y)] = 'm0'
    for p in K.edge(P1):
        px[p] = 'm2' if p[0] < 32 and p[1] < 25 else 'm1' if p[0] < 32 else 'm0'
    for p in K.path([(27, 21), (28, 19), (30, 18)]):
        px[p] = 'x1'
    for cx in (19, 44):
        P2 = K.ell(cx + .5, 23.5, 3.0, 3.6)
        for p in P2:
            px[p] = 'x9'
        for p in K.edge(P2):
            px[p] = 'm1'
    Bt = {(x, y) for x in range(16, 48) for y in (37, 38, 39)} & K.grow(S, 1)
    px.update(metal(Bt, dirs=CYL))
    rivets(px, [(18, 38), (24, 38), (31, 38), (38, 38), (44, 38)])
    return px


def _fireman_helmet():
    C = cap_dome(6.0, 14.2) | hpoly([(32, 3.6), (31, 3.8), (30.6, 8), (32, 8)])
    px = sh(C, 'c', SPH, cuts=(0.1, 0.3, 0.66, 0.9))
    selout(px, C)
    Br = hpoly([(32, 13.6), (19, 13.8), (15.6, 15.0), (15.4, 16.2), (19.6, 16.0), (32, 15.6)]) | \
        K.poly([(32, 13.6), (40, 13.6), (46, 14.6), (49, 19.6), (46.4, 19.4), (42, 16.4), (32, 16.2)])
    bp = sh(Br, 'c', SLAB, bias=0.1)
    selout(bp, Br)
    px.update(bp)
    px.update(K.grid('''
.aaaa.
aAAAaa
aAgGaa
aaggaa
.aaaa.
''', {'a': 'a1', 'A': 'a2', 'g': 'g1', 'G': 'g4'}, 29, 8))
    return px


def _football_helmet():
    S = hblob([(32, 5.0), (25, 5.2), (19.8, 8.2), (17.0, 13.6), (16.8, 24), (18.4, 31), (21.0, 32.0), (21.6, 24), (32, 24)])
    px = sh(S, 'c', SPH, cuts=(0.1, 0.3, 0.66, 0.9))
    selout(px, S)
    for y in range(5, 22):
        for x in (31, 32):
            if (x, y) in px:
                px[(x, y)] = 'a1' if x == 31 else 'a0'
    for y in (24, 28, 32):                                       # the facemask bars
        for x in range(20, 44):
            if abs(x + .5 - 32) < 12 - (y - 24) * 0.4:
                px[(x, y)] = 'm1' if x < 32 else 'm0'
    for x in (21, 42):
        for y in range(24, 33):
            px[(x, y)] = 'm0'
    glint(px, [(22, 9), (23, 8)], 'c4')
    return px


def _jingasa():
    """foot-soldier's lacquered war hat: a flat cone, a mon on the front, cords."""
    S = hpoly([(32, 5.6), (24, 8.2), (14.4, 13.4), (14.2, 14.6), (32, 14.6)])
    px = {}
    for (x, y) in S:
        u = (x + .5 - 32) / 18
        px[(x, y)] = 'c' + ('2' if u < -0.3 else '1' if u < 0.3 else '0')
    for (x, y) in S:
        if (x, y + 1) not in S:
            px[(x, y)] = 'c3'
        elif (x, y - 1) not in S and x < 30:
            px[(x, y)] = 'c4'
    px.update(K.grid('''
.ggg.
gGggg
gg.gg
gggg.
.ggg.
''', {'g': 'a1', 'G': 'a2'}, 30, 8))
    for y in range(15, 33):
        px[(20 - (y > 26), y)] = 'u0'
        px[(43 + (y > 26), y)] = 'u0'
    return px


def _kui_plumed():
    """a chinese general's helmet: a round bowl, a spike with a red tassel plume, ear flaps."""
    S = shell(14.6, 14.2, 21.6, 16.0)
    S |= {p for p in K.ell(32, 21, 16.0, 15.4) if 15 <= p[1] <= 26 and (p[0] < 20 or p[0] > 43)}
    px = metal(S, glint_at=(22, 10, 5))
    B = {p for p in S if 14 <= p[1] <= 16}
    px.update(sh(B, 'a', CYL))
    for y in range(3, 9):
        px[(32, y)] = 'm1'
        px[(31, y)] = 'm2'
    Tl = K.ell(32, 2.6, 3.8, 2.6) | K.stroke([(32, 2), (35, 4), (36.4, 8)], 2.0, 1.0)
    Tl = {p for p in Tl if p[1] >= 0}
    tp = sh(Tl, 'y', SPH)
    for (x, y) in Tl:
        if (x + y) % 3 == 0 and tp[(x, y)][1] in '12':
            tp[(x, y)] = 'y0'
    px.update(tp)
    return px


def _pith_helmet():
    C = hblob([(32, 4.8), (26, 5.0), (21.4, 7.4), (19.6, 11.0), (19.4, 13.6), (32, 13.8)])
    Bs, bp = brim(32, 14.0, 20.8, 2.4, 'c', curl=-0.4)
    px = dict(bp)
    cp = sh(C, 'c', SPH)
    selout(cp, C)
    B = band(C, 11, 12)
    cp.update(sh(B, 'a', CYL))
    px.update({p: t for p, t in cp.items() if p[1] < 14 or p not in Bs})
    px.update({(31, 4): 'c2', (32, 4): 'c1', (31, 5): 'c1', (32, 5): 'c0'})
    return px


# --- hoods ----------------------------------------------------------------------------------------------------------------
def hood_shape(top=4.6, shoulder=19.0, y_end=44.0, point=0.0):
    left = [(32, top - point), (27.6, top + 0.4), (21.0, top + 2.6), (16.6, top + 7.0), (14.6, 15), (14.0, 24), (14.4, 32),
            (32 - shoulder, y_end - 4), (32 - shoulder + 1.2, y_end), (32, y_end)]
    if point:
        left = [(32, top - point), (29.0, top + 1.0)] + left[2:]
    return hblob(left)


def face_hole(top=12.6, half=11.6, chin=41.0):
    return hblob([(32, top), (27, top + 0.4), (22.4, top + 2.6), (32 - half, top + 8), (32 - half + 0.2, 28), (22.6, chin - 4),
                  (27, chin - 1), (32, chin)])


def near(S, F, r=1):
    return {p for p in S if any((p[0] + i, p[1] + j) in F for i in range(-r, r + 1) for j in range(-r, r + 1))}


def _hood(slot='c', point=0.0, void=False, rim=None, fur=False, top=4.6):
    S = hood_shape(top=top, point=point)
    Fh = face_hole()
    S -= Fh
    px = sh(S, slot, SPH, cuts=(0.12, 0.36, 0.70, 0.9))
    inner = near(S, Fh, 2)
    for p in inner:                                              # the shadowed opening rim (lining)
        px[p] = slot + ('0' if p[0] < 30 else '3')
    for pts in ([(24, 9), (19, 17), (17, 28)], [(40, 9), (45, 17), (46, 28)]):   # folds from the crown
        for p in K.path(pts):
            if p in px and px[p][1] in '12':
                px[p] = slot + '0'
    for p in K.path([(18, 34), (22, 40), (28, 43)]):
        if p in px and p not in inner:
            px[p] = slot + '0'
    for p in K.path([(46, 34), (42, 40), (36, 43)]):
        if p in px and p not in inner:
            px[p] = slot + '3'
    selout(px, S)
    if rim:
        for p in near(S, Fh, 1):
            px[p] = rim + ('2' if p[0] < 30 and p[1] < 26 else '1' if p[0] < 32 else '0')
    if fur:
        Fr = {p for p in K.grow(Fh, 3) if p not in Fh}
        fp = K.curls(sh(Fr, 'h', SPH), Fr, 11, sp=2.8, r=1.5)
        px.update({p: 'u' + t[1] for p, t in fp.items()})
    if void:
        for p in Fh:
            px[p] = 'x5' if p[1] > 15 else 'x9'
        for p in K.ell(32, 14.6, 10.2, 2.6) & Fh:
            px[p] = 'x9'
        for p in ((26, 24), (27, 24), (36, 24), (37, 24)):          # two faint eyes in the dark
            px[p] = 'n2'
    back = {p: slot + ('0' if p[0] < 32 else '3') for p in hblob([(32, 30), (20, 32), (13.0, 40), (12.4, 50), (32, 52)])}
    return px, back


def _wolf_hood():
    """a wolf pelt worn as a hood: the head with ears and snout over the brow, the fur hanging down the sides."""
    S = hood_shape(top=6.4, shoulder=20, y_end=45)
    Fh = face_hole(14.6, 11.8, 42)
    S -= Fh
    px = K.curls(sh(S, 'h', SPH, cuts=(0.10, 0.34, 0.70, 0.9)), S, 23, sp=3.0, r=1.6)
    px = {p: 'u' + t[1] for p, t in px.items()}
    Hd = hblob([(32, 3.0), (27.4, 3.4), (24.0, 6.4), (24.4, 11.4), (27.4, 14.8), (32, 16.6)])
    hp = sh(Hd, 'u', SPH)
    for (x, y) in Hd:                                            # muzzle lighter
        if y >= 11 and abs(x + .5 - 32) < 3.4:
            hp[(x, y)] = 'u2' if x < 32 else 'u1'
    hp.update({(31, 15): 'x5', (32, 15): 'x5', (31, 16): 'x9', (32, 16): 'x9', (31, 14): 'x9', (32, 14): 'x9'})
    for cx in (27, 35):
        hp.update({(cx, 9): 'x5', (cx + 1, 9): 'x5', (cx, 10): 'x9', (cx + 1, 10): 'n1'})
    Ea = K.poly([(22.4, 7.4), (21.0, -0.4), (26.6, 4.0)])
    ep = sh(Ea, 'u', SPH)
    for p in K.poly([(22.8, 6.0), (22.2, 1.6), (25.0, 4.0)]):
        ep[p] = 'u3'
    hp.update(ep)
    hp.update(K.mirror(ep))
    for p in K.path([(26, 15), (28, 17), (31, 17)]) | K.path([(37, 15), (35, 17), (33, 17)]):   # the upper teeth
        hp[p] = 'xf'
    selout(hp, Hd)
    px.update({p: t for p, t in hp.items() if p[1] >= 0})
    back = {p: 'u0' if p[0] < 32 else 'u3' for p in hblob([(32, 30), (19, 32), (12.4, 42), (11.6, 56), (16, 62), (32, 60)])}
    return px, back


def _coif():
    """mail coif: a ring-mail hood over the head and shoulders, the face open."""
    S = hood_shape(top=6.2, shoulder=17.4, y_end=44)
    Fh = face_hole(14.0, 11.0, 37.6)
    S -= Fh
    px = sh(S, 'm', SPH, cuts=(0.12, 0.34, 0.66, 0.9))
    for (x, y) in S:                                             # rings: a staggered lattice of lit / dark pairs
        if px[(x, y)][1] == '3':
            continue
        ph = (x + (y // 2)) % 2
        if y % 2 == 0 and ph == 0:
            px[(x, y)] = 'm' + {'4': '2', '2': '1', '1': '0', '0': '3'}[px[(x, y)][1]]
        elif y % 2 == 1 and ph == 1:
            px[(x, y)] = 'm' + {'0': '1', '1': '2', '2': '4', '4': '4'}[px[(x, y)][1]]
    for p in near(S, Fh, 1):
        px[p] = 'w1' if p[0] < 32 else 'w0'
    selout(px, S)
    return px


def _hoodie():
    """a modern sweatshirt hood: soft thick fabric, drawstrings hanging from the opening."""
    S = hood_shape(top=6.0, shoulder=18.4, y_end=44)
    Fh = face_hole(13.4, 11.4, 40.0)
    S -= Fh
    px = sh(S, 'c', SPH, cuts=(0.14, 0.40, 0.72, 0.9))
    for p in near(S, Fh, 2):
        px[p] = 'c' + ('2' if p[0] < 30 and p[1] < 28 else '1' if p[0] < 33 else '0')
    for p in near(S, Fh, 1):
        px[p] = 'c0' if p[0] < 32 else 'c3'
    selout(px, S)
    for x in (28, 35):                                           # drawstrings with aglets
        for y in range(40, 50):
            px[(x, y)] = 'a1' if x == 28 else 'a0'
        px[(x, 50)] = 'm1'
        px[(x, 51)] = 'm0'
    return px


def _headscarf(slot='c'):
    """a scarf over the hair, knotted under the chin (headscarf / babushka)."""
    S = hblob([(32, 6.0), (26, 6.2), (20.6, 8.4), (17.6, 13), (16.8, 20), (17.6, 28), (20.4, 34), (24, 37.6), (32, 39.4)])
    Fh = face_hole(13.2, 11.6, 38.0)
    S -= Fh
    px = sh(S, slot, SPH, cuts=(0.14, 0.38, 0.72, 0.9))
    for (x, y) in S:                                             # a small print: dots in rows
        if (x % 4 == 1) and (y % 4 == (x // 4) % 2 * 2) and px[(x, y)][1] in '12':
            px[(x, y)] = 'a1'
    selout(px, S)
    kn = K.ell(32, 39.4, 2.4, 1.8) | K.stroke([(31, 40), (28.6, 44), (27.6, 47)], 1.5, 0.8) | K.stroke([(33, 40), (35, 44.6), (36.6, 47.4)], 1.4, 0.7)
    kp = sh(kn, slot, CYL)
    selout(kp, kn)
    px.update(kp)
    return px


def _hijab():
    """a hijab: wraps the head and neck closely, drapes over the shoulders."""
    S = hood_shape(top=6.6, shoulder=17.0, y_end=47.0)
    Fh = face_hole(13.6, 10.6, 37.2)
    S -= Fh
    px = sh(S, 'c', SPH, cuts=(0.14, 0.40, 0.72, 0.9))
    for pts in ([(21, 33), (25, 40), (32, 44)], [(43, 30), (40, 38), (36, 44)], [(19, 38), (20, 44)]):
        for p in K.path(pts):
            if p in px and px[p][1] in '12':
                px[p] = 'c0'
    for p in near(S, Fh, 1):
        px[p] = 'c2' if p[0] < 30 and p[1] < 26 else 'c1' if p[0] < 32 else 'c0'
    selout(px, S)
    for (x, y) in Fh:                                            # the underscarf band on the brow
        if 13 <= y <= 14:
            px[(x, y)] = 'u1' if x < 34 else 'u0'
    return px


def _keffiyeh():
    """keffiyeh / shemagh held by a black agal: checked cloth framing the face, hanging to the shoulders."""
    S = hood_shape(top=6.2, shoulder=19.2, y_end=46.0)
    Fh = face_hole(14.0, 11.4, 39.0)
    S -= Fh
    px = sh(S, 'c', SPH, cuts=(0.16, 0.42, 0.74, 0.9))
    for (x, y) in S:                                             # the woven check: fine tonal lines, coloured crossings
        if px[(x, y)][1] == '3':
            continue
        lx, ly = x % 4 == 0, y % 4 == 0
        if lx and ly:
            px[(x, y)] = 'a1' if x < 34 else 'a0'
        elif (lx or ly) and px[(x, y)][1] in '124':
            px[(x, y)] = 'c' + {'4': '2', '2': '1', '1': '0'}[px[(x, y)][1]]
    selout(px, S)
    E = K.ell(32, 21.4, 16.4, 15.2)
    Ag = {p for p in E if 9 <= p[1] <= 11} | {p for p in E if 13 <= p[1] <= 14 and abs(p[0] + .5 - 32) > 6}
    for (x, y) in Ag:
        px[(x, y)] = 'x9' if (x, y - 1) in Ag else 'xg'
        if (x, y + 1) not in Ag:
            px[(x, y)] = 'x5'
    return px


def _wimple():
    """a nun's wimple and veil: a white coif framing face and chin, a dark veil over it."""
    V = hood_shape(top=4.8, shoulder=21.0, y_end=48.0)
    Wc = hblob([(32, 10.8), (26, 11.0), (20.6, 13.0), (18.2, 18), (17.6, 26), (18.8, 34), (22.6, 40.6), (27, 43.0), (32, 44.0)])
    Fh = hblob([(32, 13.6), (26.4, 14.0), (22.2, 16.0), (21.4, 22), (21.8, 30), (24.4, 35.6), (28.4, 37.8), (32, 38.2)])
    px = sh(V - Wc, 'k', SPH, cuts=(0.12, 0.36, 0.7, 0.9))
    selout(px, V - Wc)
    wp = sh(Wc - Fh, 'u', SPH, cuts=(0.18, 0.46, 0.8, 0.95), deep=False)
    for p in near(Wc - Fh, Fh, 1):
        wp[p] = 'u0' if p[0] > 30 else 'u1'
    px.update(wp)
    return px


def _veil(bridal=False):
    """a sheer veil from a crown band falling past the shoulders (only its edges and folds drawn: sheer)."""
    S = hood_shape(top=6.4, shoulder=20.4, y_end=50.0) - face_hole(12.6, 12.8, 60)
    px = {}
    for (x, y) in S:
        edge = any((x + i, y + j) not in S for i, j in ((1, 0), (-1, 0), (0, 1), (0, -1)))
        fold = (x + (y // 6)) % 6 == 0 and y > 14
        if edge or fold:
            px[(x, y)] = 'u2' if x < 32 else 'u1'
            if (x, y + 1) not in S:
                px[(x, y)] = 'u0'
        elif y < 14:
            px[(x, y)] = 'u1' if x < 32 else 'u0'
    Bd = {p for p in K.ell(32, 21.0, 15.4, 14.6) if 10 <= p[1] <= 12}
    for p in Bd:
        px[p] = ('l' if bridal else 'a') + ('2' if p[0] < 30 else '1' if p[0] < 36 else '0')
    if bridal:
        for cx in (21, 26, 31, 36, 41):
            px.update(gem(cx, 10, 'l'))
    back = {p: ('u1' if (p[0] + p[1] // 7) % 5 else 'u2') for p in hblob([(32, 28), (18, 30), (11.4, 44), (10.4, 66), (16, 70), (32, 70)])}
    return px, back


# --- crowns, circlets, wreaths -------------------------------------------------------------------------------------------
def head_band(y0, y1, rx=15.2, ry=14.6, cy=21.0):
    """the pixels of a band hugging the head between rows y0..y1 (seen from the front)."""
    return {p for p in K.ell(32, cy, rx, ry) if y0 <= p[1] <= y1}


def _crown():
    """a royal crown: a jewelled band with five fleur points, a velvet cap inside, pearls on the tips."""
    B = head_band(10, 14, 15.0)
    pts = []
    for k, x in enumerate((19.6, 25.6, 32, 38.4, 44.4)):
        h = 7.4 if k == 2 else 5.8 if k in (1, 3) else 4.4
        pts.append(K.poly([(x - 2.2, 10.4), (x, 10.4 - h), (x + 2.2, 10.4)]))
    Pk = set().union(*pts)
    Cap = hblob([(32, 4.6), (26, 5.0), (22, 7.4), (21, 10.4), (32, 10.6)]) - Pk
    px = sh(Cap, 'k', SPH, bias=0.2)
    gp = metal(B | Pk, 'a', glint_at=(20, 11, 3))
    for (x, y) in B:
        if y in (10, 14):
            gp[(x, y)] = 'a2' if x < 32 and y == 10 else 'a0'
    px.update(gp)
    for k, x in enumerate((19.6, 25.6, 32, 38.4, 44.4)):         # pearls on the tips, stones on the band
        h = 7.4 if k == 2 else 5.8 if k in (1, 3) else 4.4
        ty = int(10.4 - h) - 1
        px.update({(int(x) - (x % 1 < .5), ty): 'x1', (int(x), ty): 'x1', (int(x), ty - 1): 'xj'} if False else {(int(x), ty): 'xf', (int(x), ty - 1): 'x1'})
    for x, sl in ((21, 'g'), (26, 'l'), (31, 'g'), (36, 'l'), (41, 'g')):
        px.update(gem(x, 11, sl))
    return px


def _circlet(stone='g', y=13, thin=True):
    B = head_band(y, y + (1 if thin else 2), 15.3)
    px = metal(B, 'm', dirs=CYL)
    for (x, yy) in B:
        if yy == y and x < 31:
            px[(x, yy)] = 'm4' if x < 24 else 'm2'
    px.update(K.grid('''
.m.
mgm
.m.
''', {'m': 'm2', 'g': stone + '1'}, 30, y - 2))
    px[(31, y - 1)] = stone + '4'
    return px


def _tiara():
    B = head_band(11, 12, 15.0)
    Ar = K.poly([(22.4, 11.4), (27, 7.4), (32, 4.0), (37, 7.4), (41.6, 11.4)]) - K.poly([(25.4, 11.6), (28.6, 9.0), (32, 7.2), (35.4, 9.0), (38.6, 11.6)])
    px = metal(B | Ar, 'm', glint_at=(24, 9, 3))
    for (x, y) in Ar:                                            # filigree: a row of tiny diamonds
        if (x + y) % 3 == 0:
            px[(x, y)] = 'x1'
    px.update(gem(31, 5, 'l'))
    px.update({(26, 10): 'x1', (37, 10): 'x1'})
    return px


def _flower_crown():
    """a wreath of small flowers and leaves round the head."""
    px = {}
    L = head_band(10, 13, 15.6)
    lp = sh(L, 'w', CYL)
    px.update({p: 'l' + t[1] if False else t for p, t in lp.items()})
    for (x, y) in L:
        px[(x, y)] = 'w' + ('2' if (x + y) % 3 == 0 and x < 34 else '1' if (x + y) % 3 else '0')
    rg = K.rnd(41)
    for k, x in enumerate(range(18, 47, 4)):
        cx, cy = x + rg.randint(-1, 1), 10 + rg.randint(0, 2)
        F = K.ell(cx + .5, cy + .5, 1.9, 1.7)
        fp = sh(F, 'l', SPH, cuts=(0.25, 0.5, 0.8, 0.95))
        fp[(cx, cy)] = 'a2'
        px.update(fp)
    return px


def _laurel(gold=False):
    """a laurel wreath: paired leaves along a band, meeting at the brow (gold for a victor / emperor)."""
    sl = 'a' if gold else 'w'
    px = {}
    for side in (0, 1):
        lv = {}
        for k in range(7):
            t = k / 6
            x = 30.6 - t * 12.6
            y = 11.0 - math.sin(t * 2.2) * 2.4 + t * 2.6
            Lf = K.stroke([(x + 1.4, y + 0.6), (x - 1.0, y - 1.4)], 1.1, 0.4)
            Lf2 = K.stroke([(x + 1.0, y + 0.8), (x - 1.2, y + 2.4)], 1.0, 0.4)
            for p in Lf:
                lv[p] = sl + ('2' if k % 2 == 0 else '1')
            for p in Lf2:
                lv[p] = sl + '0'
        for p in K.path([(31, 12), (25, 11), (19, 13)]):
            lv.setdefault(p, sl + '3')
        px.update(lv if side == 0 else K.mirror({p: (t[0] + {'2': '1', '1': '0', '0': '3', '3': '3'}[t[1]]) for p, t in lv.items()}))
    return px


def _iron_crown(thorns=False, antlers=False):
    """a dark forged band with spikes (iron crown), a briar of thorns, or antlers (a druid / horned king)."""
    B = head_band(11, 13, 15.2)
    px = metal(B, 'm', bias=0.25, dirs=CYL)
    if thorns:
        px = {}
        for k in range(14):
            x0 = 17 + k * 2.2
            pts = [(x0, 12 + (k % 2)), (x0 + 2.2, 10 + (k % 3)), (x0 + 4.4, 12 + ((k + 1) % 2))]
            for p in K.path([(int(a), int(b)) for a, b in pts]):
                px[p] = 'w0' if p[0] < 32 else 'w3'
        for k, x in enumerate(range(19, 46, 4)):
            px[(x, 9 + k % 2)] = 'w2'
            px[(x + 1, 10 + k % 2)] = 'w0'
        return px
    if antlers:
        A = K.stroke([(21, 11), (17.6, 6), (16.6, 1.6)], 1.3, 0.6) | K.stroke([(18.0, 7), (13.6, 5.0)], 0.9, 0.5) | \
            K.stroke([(17.0, 3.6), (19.6, 0.6)], 0.8, 0.5) | K.stroke([(19.4, 9.4), (22.4, 6.4)], 0.8, 0.5)
        ap = sh(A, 'w', CYL, cuts=(0.2, 0.5, 0.8, 0.95))
        selout(ap, A)
        px.update(ap)
        px.update(K.mirror(ap))
        return px
    for x in range(19, 46, 4):
        Sp = K.poly([(x - 1.2, 11.2), (x + .5, 6.6 if x not in (19, 43) else 8.4), (x + 2.2, 11.2)])
        sp_ = metal(Sp, 'm', bias=0.2)
        px.update(sp_)
    return px


def _mianguan():
    """the chinese emperor's mianguan: a flat board over the head with strings of jade beads hanging front and back."""
    Bd = {(x, y) for x in range(14, 50) for y in (3, 4, 5)}
    px = {p: 'c' + ('2' if p[1] == 3 else '1' if p[1] == 4 else '3') for p in Bd}
    for x in range(14, 50):
        px[(x, 3)] = 'a2' if x < 32 else 'a1'
    Cp = hblob([(32, 5.4), (26, 5.6), (22.4, 7.8), (21.6, 11.6), (32, 11.8)])
    cp = sh(Cp, 'c', SPH, bias=0.1)
    selout(cp, Cp)
    px.update(cp)
    for x in range(15, 49, 3):                                   # bead strings (liu)
        for y in range(6, 13):
            px[(x, y)] = 'g' + ('4' if y % 2 == 0 and x < 32 else '1' if y % 2 == 0 else '0')
    B = head_band(11, 12, 14.8)
    px.update(metal(B, 'a', dirs=CYL))
    px.update({(x, y): 'm1' for x in (31, 32) for y in (2,)})
    return px


def _phoenix_crown():
    """fengguan: an empress / bridal crown of gold filigree, kingfisher-blue enamel and pearls, a phoenix on top."""
    S = hblob([(32, 3.4), (26, 3.8), (21.0, 6.4), (18.4, 10.4), (17.8, 14.0), (32, 14.2)])
    px = metal(S, 'm', glint_at=(22, 7, 4))
    for (x, y) in S:                                             # enamel petals in rows, pearls between
        if px[(x, y)][1] == '3':
            continue
        cx, cy = (x // 4) * 4 + 2 + ((y // 4) % 2) * 2, (y // 4) * 4 + 2
        if (x - cx) ** 2 + (y - cy) ** 2 <= 1:
            px[(x, y)] = 'n2' if (x < cx or y < cy) else 'n0'
        elif (x - cx + 2) % 4 == 0 and (y - cy + 2) % 4 == 0:
            px[(x, y)] = 'x1'
    for (x, y) in S:
        if (x, y + 1) not in S:
            for k in range(0, 1):
                px[(x, y)] = 'x1' if x % 2 else 'xj'
    Ph = K.stroke([(32, 4), (28, 1.6), (25, 1.0)], 1.4, 0.6) | K.stroke([(32, 4), (36, 1.6), (39, 1.0)], 1.4, 0.6)
    px.update(sh({p for p in Ph if p[1] >= 0}, 'm', SPH, cuts=(0.2, 0.45, 0.75, 0.95)))
    px.update(gem(31, 3, 'l'))
    for side in (0, 1):                                          # side tassels of pearls
        tp = {}
        for y in range(14, 30):
            tp[(17, y)] = 'x1' if y % 2 else 'xj'
            if y > 20:
                tp[(15, y - 4)] = 'x1' if y % 2 else 'l1'
        px.update(tp if side == 0 else K.mirror(tp))
    return px


# --- soft / formal hats ----------------------------------------------------------------------------------------------------
def _scholar_hat():
    """futou: the scholar-official's black gauze hat, a rounded back bump and two long flat 'wings'."""
    C = hblob([(32, 6.2), (26, 6.4), (21.6, 8.4), (20.0, 11.6), (19.8, 14.0), (32, 14.2)])
    Bm = hblob([(32, 2.4), (28, 2.6), (25.4, 4.6), (25.4, 7.4), (32, 7.6)])
    S = C | Bm
    px = sh(S, 'c', SPH, cuts=(0.1, 0.3, 0.68, 0.9))
    selout(px, S)
    for (x, y) in Bm:
        if (x, y + 1) not in Bm and (x, y + 1) in C:
            px[(x, y + 1)] = 'c3'
    for side in (0, 1):
        Wg = {(x, y) for x in range(4, 21) for y in (11, 12)}
        wp = {p: 'c' + ('1' if p[1] == 11 else '3') for p in Wg}
        wp.update({(4, 11): 'c0', (4, 12): 'c3'})
        px.update(wp if side == 0 else K.mirror(wp))
    return px


def _guan():
    """the small topknot crown (fa guan) held by a hairpin: a little jade / gold cup on the top of the head."""
    C = hpoly([(32, 3.6), (28.2, 3.8), (27.2, 5.4), (27.6, 9.4), (32, 9.6)])
    px = metal(C, 'g', glint_at=(28, 5, 2))
    for (x, y) in C:
        if y == 7:
            px[(x, y)] = 'g0' if x > 32 else 'g2'
    Pn = {(x, 6) for x in range(22, 43)}
    px.update({p: ('a2' if p[0] < 28 else 'a1' if p[0] < 36 else 'a0') for p in Pn})
    px[(21, 6)] = 'a0'
    px.update({(42, 5): 'l1', (43, 6): 'l1', (42, 7): 'l0'})
    return px


def _gat():
    """the korean gat: a sheer black horsehair hat, a tall crown and a wide flat brim, beaded strap."""
    px = {}
    C = hpoly([(32, 2.0), (27.0, 2.2), (26.4, 4), (26.0, 12.4), (32, 12.6)])
    for (x, y) in C:                                             # sheer: only edge and weave lines
        if (x, y) in K.edge(C) or y % 3 == 0:
            px[(x, y)] = 'c1' if x < 32 else 'c0'
    Bs, bp = brim(32, 12.6, 24.0, 1.6, 'c')
    for (x, y), t in bp.items():
        if (x, y) in K.edge(Bs) or (x + y) % 3 == 0:
            px[(x, y)] = t
    for y in range(14, 40):                                      # bead string under the chin
        x = 19 + int((y - 14) * 0.45)
        px[(x, y)] = 'g1' if y % 2 else 'g4'
        px[(63 - x, y)] = 'g1' if y % 2 else 'g0'
    return px


def _eboshi():
    """the tall black court cap of heian japan, folded forward."""
    S = K.poly([(24, 13.4), (24.6, 6), (28, 1.0), (35.6, 0.4), (38.8, 2.6), (40, 13.4)])
    px = sh(S, 'c', CYL, cuts=(0.1, 0.32, 0.68, 0.9))
    selout(px, S)
    for p in K.path([(29, 3), (33, 6), (35, 12)]):
        if p in px:
            px[p] = 'c3'
    return px


def _turban(dastar=False, gem_=True):
    """wrapped cloth: each wrap a soft tube (lit top edge, shadowed under-edge), the wraps crossing in a V at the brow
    (dastar: rising to a peak)."""
    S = hblob([(32, 2.8 if dastar else 3.8), (26, 3.8), (20.4, 6.0), (17.2, 10.4), (16.8, 14.6), (19.4, 16.4), (32, 15.0)])
    base = sh(S, 'c', SPH, cuts=(0.14, 0.40, 0.72, 0.9))
    px = {}
    up = {'3': '0', '0': '1', '1': '2', '2': '4', '4': '4'}
    dn = {'4': '2', '2': '1', '1': '0', '0': '3', '3': '3'}
    for (x, y) in S:
        v = y + (0.62 if dastar else 0.42) * abs(x + .5 - 32) * (1 if x < 32 else 0.92)
        f = (v / 3.2) % 1.0
        d = base[(x, y)][1]
        if f < 0.28:
            d = up[d]
        elif f > 0.78:
            d = dn[d]
        px[(x, y)] = 'c' + d
    px = K.clean(px, 1)
    selout(px, S)
    if gem_ and not dastar:
        px.update(gem(31, 9, 'g', 2))
        px.update({(32, 6): 'l2', (33, 5): 'l1', (34, 4): 'l1', (35, 3): 'l0'})   # a feather aigrette
    return px


def _fez(kufi=False):
    if kufi:
        S = hblob([(32, 6.4), (25, 6.6), (20.4, 8.8), (18.8, 12.8), (32, 13.4)])
        px = sh(S, 'c', SPH)
        for (x, y) in S:                                         # embroidered rows
            if y % 2 == 0 and (x + y // 2) % 3 == 0:
                px[(x, y)] = 'a1'
        selout(px, S)
        return px
    S = hpoly([(32, 3.4), (24.4, 3.4), (22.0, 13.4), (32, 13.6)])
    px = sh(S, 'c', CYL, cuts=(0.12, 0.36, 0.7, 0.9))
    selout(px, S)
    for y in range(3, 11):                                       # the black tassel
        px[(38 + (y > 6), y)] = 'x9'
    px.update({(38, 3): 'x5', (39, 11): 'x9', (40, 11): 'x9', (39, 12): 'x5'})
    return px


def _beret(tilt=1):
    S = hblob([(32, 6.4), (24, 5.8), (17.2, 7.0), (14.4, 9.8), (16.0, 12.6), (21, 13.6), (32, 13.4)])
    S = {p for p in S}
    if tilt:
        S |= hblob([(44, 8.0), (46.6, 9.6), (45.0, 12.0), (40, 12.6)])
    px = sh(S, 'c', SPH, cuts=(0.14, 0.40, 0.72, 0.9))
    selout(px, S)
    for (x, y) in S:
        if y == 13 and 20 <= x <= 44:
            px[(x, y)] = 'c3'
    px.update({(31, 5): 'c1', (31, 4): 'c0'})                    # the stalk
    return px


def _beret_mil():
    px = _beret()
    px.update(K.grid('''
.mm.
mMgm
mggm
.mm.
''', {'m': 'm1', 'M': 'm4', 'g': 'g1'}, 20, 8))
    return px


def _nurse_cap():
    S = hpoly([(32, 6.4), (24.4, 6.6), (22.6, 11.4), (32, 11.6)])
    px = sh(S, 'u', SLAB, cuts=(0.2, 0.5, 0.8, 0.95), deep=False)
    for (x, y) in S:
        if y == 11:
            px[(x, y)] = 'u0'
    px.update({(31, 8): 'y1', (32, 8): 'y1', (31, 7): 'y1', (31, 9): 'y1', (30, 8): 'y1', (33, 8): 'y0'})
    return px


def _chef_hat():
    Pf = K.ell(32, 5.6, 9.6, 5.2) | K.ell(25.4, 7.4, 4.0, 3.6) | K.ell(38.6, 7.4, 4.0, 3.6)
    Bd = {(x, y) for x in range(22, 42) for y in range(9, 14)}
    px = sh(Pf, 'u', SPH, cuts=(0.18, 0.46, 0.8, 0.95))
    for p in K.path([(28, 3), (27, 6), (28, 9)]) | K.path([(35, 3), (36, 6), (35, 9)]):
        if p in px:
            px[p] = 'u0'
    selout(px, Pf)
    bp = sh(Bd, 'u', CYL, cuts=(0.18, 0.46, 0.8, 0.95))
    for (x, y) in Bd:
        if (x, y + 1) not in Bd:
            bp[(x, y)] = 'u0'
        if x % 3 == 0:
            bp[(x, y)] = 'u' + ('1' if bp[(x, y)][1] in '24' else '0')
    px.update(bp)
    return px


def _feather_cap(cavalier=False):
    """a hunter's / bard's peaked cap with a long feather (cavalier: a wide plumed hat)."""
    if cavalier:
        left = [(32, 4.6), (26, 4.4), (21.6, 6.0), (20.0, 9.0), (19.8, 13.0), (32, 13.2)]
        S, px = hat(left, 13.0, 24.0, 2.6, curl=0.9, band_slot='a')
        Fe = K.stroke([(22, 11), (14.6, 5.0), (8.6, 3.6), (5.4, 6.4)], 3.0, 0.6)
    else:
        S = K.poly([(16.4, 13.4), (20, 7.2), (27, 4.0), (40, 4.6), (49.4, 9.0), (46.4, 11.6), (40, 13.6)])
        px = sh(S, 'c', SPH)
        selout(px, S)
        for (x, y) in S:
            if y == 13:
                px[(x, y)] = 'c3'
        Fe = K.stroke([(40, 9), (46, 3.4), (51.6, 0.8)], 1.8, 0.5)
    fp = sh(Fe, 'l', CYL, cuts=(0.2, 0.5, 0.8, 0.95))
    sp_ = K.path([(int(a), int(b)) for a, b in ([(22, 11), (14, 5), (6, 5)] if cavalier else [(40, 9), (46, 4), (51, 1)])])
    for p in sp_:
        if p in fp:
            fp[p] = 'l4'
    px.update({p: t for p, t in fp.items() if p[1] >= 0})
    return px


def _ushanka():
    C = hblob([(32, 4.8), (25, 5.0), (20.0, 7.4), (17.6, 11.4), (32, 11.6)])
    px = sh(C, 'c', SPH)
    selout(px, C)
    Fu = hblob([(32, 10.0), (24, 10.2), (16.4, 11.0), (14.6, 14), (14.4, 26), (15.4, 30.6), (18.6, 31.0), (19.6, 17.0), (32, 15.2)])
    fp = K.curls(sh(Fu, 'h', SPH), Fu, 5, sp=3.0, r=1.6)
    px.update({p: 'u' + t[1] for p, t in fp.items()})
    for (x, y) in Fu:
        if (x, y + 1) not in Fu:
            px[(x, y)] = 'u3'
    px.update(gem(31, 12, 'g'))
    return px


def _fur_hat():
    """a cylinder of fur (papakha / cossack / steppe)."""
    S = hblob([(32, 2.6), (24, 2.8), (18.8, 4.6), (17.6, 9), (17.4, 14.2), (32, 14.6)])
    px = K.curls(sh(S, 'h', SPH, cuts=(0.12, 0.38, 0.72, 0.9)), S, 3, sp=3.2, r=1.7)
    px = {p: 'u' + t[1] for p, t in px.items()}
    selout(px, S)
    return px


def _goggles_up(scifi=False):
    """brass goggles pushed up on the brow, a leather strap round the head."""
    St = head_band(12, 13, 15.3)
    px = {p: 'w' + ('1' if p[1] == 12 else '0') for p in St}
    for cx in (25.5, 38.5):
        Rr = K.ell(cx, 12.5, 4.6, 4.2)
        Ln = K.ell(cx, 12.5, 3.0, 2.7)
        rp = metal(Rr - Ln, 'm' if scifi else 'a')
        px.update(rp)
        for p in Ln:
            px[p] = ('n' if scifi else 'x') + ('2' if p[0] < cx - .5 and p[1] < 12 else '1' if scifi else '3' if p[1] < 12 and p[0] < cx else 'c')
            if not scifi:
                px[p] = 'x3' if (p[0] < cx and p[1] < 12.5) else 'xc'
        px[(int(cx) - 2, 11)] = 'x1'
    px.update({(31, 12): 'm1', (32, 12): 'm0'})
    return px


def _animal_ears(kind='cat'):
    """an ears headband: cat, fox, wolf or rabbit ears, furry, with a lighter inner ear."""
    px = {}
    Bd = {p for p in head_band(9, 10, 14.6) if abs(p[0] + .5 - 32) < 12}
    if kind == 'rabbit':
        E = K.stroke([(24.4, 9), (23.4, 3), (22.6, -1.6)], 2.4, 1.6)
        I = K.stroke([(24.2, 8), (23.4, 3), (22.8, 0.0)], 0.9, 0.6)
    else:
        big = 1.2 if kind == 'fox' else 1.0
        E = K.poly([(19.4, 11.0), (19.6 - big, 1.4 - big * 2), (27.4, 7.4)])
        I = K.poly([(20.8, 9.4), (20.8 - big * 0.6, 3.6 - big), (25.4, 7.6)])
    E = {p for p in E if p[1] >= 0}
    ep = sh(E, 'h', SPH)
    for p in I:
        if p in E:
            ep[p] = 'l1' if p[0] < 22 else 'l0'
    if kind == 'fox':
        for (x, y) in E:
            if y <= 2:
                ep[(x, y)] = 'x9'
    selout(ep, E)
    px.update(ep)
    px.update(K.mirror({p: (t if t[0] == 'x' else t[0] + {'4': '2', '2': '1', '1': '0', '0': '3', '3': '3'}[t[1]]) for p, t in ep.items()}))
    return px


def _horns(kind='demon'):
    if kind == 'ram':
        Hn = K.stroke([(21, 12), (16.8, 9.6), (13.4, 11.4), (13.4, 15.6), (16.2, 17.6), (18.0, 15.4)], 2.4, 1.0)
    elif kind == 'oni':
        Hn = K.stroke([(25, 10), (24.2, 5.6), (25.8, 2.0)], 2.2, 0.5)
    elif kind == 'dragon':
        Hn = K.stroke([(21, 12), (16.6, 9.4), (13.2, 5.4), (12.4, 1.0)], 2.0, 0.5) | K.stroke([(19, 14), (14.6, 14.0), (11.6, 12.6)], 1.2, 0.4)
    else:
        Hn = K.stroke([(23, 11), (20.6, 6.6), (21.0, 3.0), (23.6, 0.6)], 2.4, 0.5)
    Hn = {p for p in Hn if p[1] >= 0}
    hp = sh(Hn, 'w', CYL, cuts=(0.18, 0.44, 0.76, 0.92))
    ramp = {'demon': dict(zip('42103', ('xi', 'xi', 'xg', 'xh', 'x9'))), 'dragon': dict(zip('42103', ('xk', 'xi', 'xg', 'xh', 'x9'))),
            'ram': dict(zip('42103', ('x1', 'xf', 'xf', 'x6', 'xk'))), 'oni': dict(zip('42103', ('x1', 'xf', 'xf', 'x6', 'xk')))}[kind]
    if kind == 'ram':
        for p in K.path([(19, 10), (16, 10), (14, 12)]):
            if p in hp:
                hp[p] = hp[p][0] + '0'
    for (x, y) in Hn:                                            # growth rings
        if y % 2 == 0 and hp[(x, y)][1] in '12' and kind in ('demon', 'ram'):
            hp[(x, y)] = hp[(x, y)][0] + {'1': '0', '2': '1'}[hp[(x, y)][1]]
    selout(hp, Hn)
    dn = {'4': '2', '2': '1', '1': '0', '0': '3', '3': '3'}
    px = {p: ramp[t[1]] for p, t in hp.items()}
    px.update(K.mirror({p: ramp[dn[t[1]]] for p, t in hp.items()}))
    return px


def _unicorn_horn():
    Hn = K.poly([(29.4, 11.0), (32, -0.4), (34.6, 11.0)])
    Hn = {p for p in Hn if p[1] >= 0}
    px = sh(Hn, 'u', CYL, cuts=(0.2, 0.5, 0.8, 0.95))
    for (x, y) in Hn:
        if (x + y * 2) % 5 == 0:
            px[(x, y)] = 'u0'
    selout(px, Hn)
    ramp = dict(zip('42103', ('x1', 'x1', 'xf', 'x6', 'xk')))
    return {p: ramp[t[1]] for p, t in px.items()}


def _halo(broken=False):
    R_ = K.ell(32, 3.2, 11.6, 2.6) - K.ell(32, 3.2, 9.4, 1.4)
    R_ = {p for p in R_ if p[1] >= 0}
    px = {}
    for (x, y) in R_:
        px[(x, y)] = 'n4' if y <= 2 and x < 32 else 'n2' if y <= 3 else 'n1'
    if broken:
        for (x, y) in list(px):
            if 33 <= x <= 35 or 22 <= x <= 23:
                px.pop((x, y))
        for (x, y) in list(px):
            px[(x, y)] = 'n0' if px[(x, y)] == 'n1' else 'n1'
    return px


def _hairpin(kind='flower'):
    """hair ornaments worn on the left side of the head."""
    px = {}
    if kind == 'flower':
        F = K.ell(19.5, 11.5, 3.4, 3.2)
        fp = sh(F, 'l', SPH, cuts=(0.22, 0.48, 0.8, 0.95))
        for p in K.path([(19, 9), (19, 14)]) | K.path([(17, 11), (22, 11)]):
            if p in fp and fp[p][1] in '12':
                fp[p] = 'l0'
        fp[(19, 11)] = 'a2'
        fp[(20, 11)] = 'a1'
        px.update(fp)
        px.update(sh(K.ell(23.5, 13.5, 1.8, 1.2), 'w', SPH))
    elif kind == 'kanzashi':
        for p in K.path([(14, 16), (19, 12), (26, 6)]):
            px[p] = 'a1' if p[0] < 22 else 'a0'
        F = K.ell(15.5, 15.5, 2.4, 2.2)
        px.update(sh(F, 'l', SPH))
        px[(15, 15)] = 'a2'
        for y in range(18, 25):                                  # dangling strands
            px[(14, y)] = 'm1' if y % 2 else 'l1'
            px[(16, y - 1)] = 'm1' if y % 2 else 'g1'
    elif kind == 'sticks':
        for x0 in (0, 3):
            for p in K.path([(34 + x0, 12), (40 + x0, 5), (44 + x0, 1)]):
                px[p] = 'w1' if x0 == 0 else 'w0'
        px.update({(44, 1): 'g1', (47, 1): 'g1'})
    elif kind == 'jade':
        for p in K.path([(36, 10), (43, 6), (49, 3)]):
            px[p] = 'g1'
        px.update(gem(48, 2, 'g', 2))
        for y in range(4, 13):
            px[(50, y)] = 'y1' if y % 3 else 'g2'
    elif kind == 'butterfly':
        Wg = K.ell(18.0, 10.6, 2.6, 2.2) | K.ell(22.4, 10.6, 2.6, 2.2) | K.ell(18.8, 13.4, 1.8, 1.4) | K.ell(21.6, 13.4, 1.8, 1.4)
        wp = sh(Wg, 'l', SPH)
        for y in range(9, 15):
            wp[(20, y)] = 'x9'
        px.update(wp)
    elif kind == 'clips':
        for y in (11, 14):
            for x in range(18, 23):
                px[(x, y)] = 'a2' if x == 18 else 'a1'
            px[(23, y)] = 'a0'
    elif kind == 'scrunchie':
        S = K.ell(32, 5.2, 4.4, 2.6)
        px = K.curls(sh(S, 'h', SPH), S, 9, sp=2.4, r=1.2)
        px = {p: 'y' + t[1] for p, t in px.items()}
    return px


def _bow(big=False, side=False):
    """a ribbon bow: on top of the head (alice), or a big bow at the back of the head."""
    cx, cy = (19.5, 9.5) if side else (32, 5.6)
    sc = 1.4 if big else 1.0
    Lw = K.blob([(cx, cy), (cx - 4 * sc, cy - 3 * sc), (cx - 7 * sc, cy - 1.6 * sc), (cx - 6.6 * sc, cy + 2.4 * sc), (cx - 3 * sc, cy + 2.4 * sc)])
    Rw = K.blob([(cx, cy), (cx + 4 * sc, cy - 3 * sc), (cx + 7 * sc, cy - 1.6 * sc), (cx + 6.6 * sc, cy + 2.4 * sc), (cx + 3 * sc, cy + 2.4 * sc)])
    Kn = K.ell(cx, cy, 1.8 * sc, 1.8 * sc)
    S = {p for p in (Lw | Rw | Kn) if p[1] >= 0}
    px = sh(S, 'y', SPH, cuts=(0.16, 0.42, 0.74, 0.9))
    for p in K.path([(int(cx - 2 * sc), int(cy)), (int(cx - 5 * sc), int(cy - 1 * sc))]) | K.path([(int(cx + 2 * sc), int(cy)), (int(cx + 5 * sc), int(cy - 1 * sc))]):
        if p in px:
            px[p] = 'y0'
    px.update(sh(Kn, 'y', SPH, bias=-0.15))
    selout(px, S)
    return px


def _hairband(ears=False):
    B = {p for p in K.ell(32, 21.2, 14.8, 14.2) - K.ell(32, 21.6, 13.6, 13.0) if p[1] <= 18}
    B = {p for p in B if p[1] >= 6}
    px = {}
    for (x, y) in B:
        px[(x, y)] = 'y' + ('2' if x < 30 and y < 10 else '1' if x < 36 else '0')
    return px


def _headphones(neck=False, cat=False):
    Bd = {p for p in K.ell(32, 21.0, 16.6, 16.0) - K.ell(32, 21.0, 14.8, 14.2) if p[1] <= 21}
    px = {}
    for (x, y) in Bd:
        px[(x, y)] = 'c' + ('2' if x < 30 and y < 9 else '1' if x < 36 else '0')
    for cx in (15.6, 48.4):
        Cu = K.ell(cx, 24.0, 3.4, 5.0)
        cp = sh(Cu, 'c', SPH, cuts=(0.14, 0.4, 0.72, 0.9))
        selout(cp, Cu)
        px.update(cp)
        px[(int(cx), 24)] = 'n1'
        px[(int(cx), 25)] = 'n0'
    if cat:
        for side in (0, 1):
            E = K.poly([(20.4, 9.6), (19.4, 3.0), (25.6, 7.0)])
            ep = sh(E, 'c', SPH)
            for p in K.poly([(21.2, 8.6), (20.6, 5.0), (24.0, 7.2)]):
                ep[p] = 'n1'
            px.update(ep if side == 0 else K.mirror(ep))
    return px


def _headset():
    px = {}
    Bd = {p for p in K.ell(32, 21.0, 16.4, 15.8) - K.ell(32, 21.0, 15.2, 14.6) if p[1] <= 20}
    for (x, y) in Bd:
        px[(x, y)] = 'x9' if x > 32 else 'xg'
    Cu = K.ell(16.4, 24.0, 2.6, 3.6)
    cp = sh(Cu, 'c', SPH)
    selout(cp, Cu)
    px.update(cp)
    for p in K.path([(16, 27), (18, 32), (23, 34), (27, 33)]):     # the boom mic
        px[p] = 'x9'
    px.update({(27, 33): 'c1', (28, 33): 'c0', (27, 32): 'c2'})
    px.update(sh(K.mirror(Cu), 'c', SPH))
    return px


def _vr_headset():
    S = hpoly([(32, 18.0), (21.0, 18.2), (18.4, 20.2), (18.4, 26.2), (21.0, 28.0), (28.4, 28.0), (30.0, 26.6), (32, 26.6)])
    px = sh(S, 'c', SLAB, cuts=(0.12, 0.36, 0.7, 0.9))
    selout(px, S)
    for x in range(21, 43):
        if (x, 20) in px:
            px[(x, 20)] = 'n1' if x % 3 else 'n2'
    St = head_band(19, 21, 15.6) - S
    px.update({p: 'x9' if p[1] != 19 else 'xg' for p in St})
    St2 = {p for p in K.ell(32, 21.0, 15.2, 14.6) - K.ell(32, 21.0, 14.0, 13.4) if p[1] <= 19 and abs(p[0] - 31.5) < 6}
    px.update({p: 'x9' for p in St2})
    return px


def _implant_crest():
    """a chrome crest implanted along the skull with a blinking antenna."""
    px = {}
    for y in range(4, 14):
        for x in (31, 32):
            px[(x, y)] = 'm' + ('4' if x == 31 and y < 8 else '2' if x == 31 else '0')
        if y % 2 == 0:
            px[(30, y)] = 'm1'
            px[(33, y)] = 'm3'
    for p in K.path([(36, 8), (40, 3), (42, 0)]):
        px[p] = 'm1'
    px.update({(42, 0): 'n2', (43, 0): 'n1', (42, 1): 'n1'})
    for y in (6, 9, 12):
        px[(31, y)] = 'n2'
    return px


def _neural_crown():
    """a circuit circlet: thin chrome band with glowing nodes and traces up the temples."""
    B = head_band(12, 13, 15.3)
    px = metal(B, 'm', dirs=CYL)
    for x in range(18, 46, 4):
        px[(x, 12)] = 'n2'
    for side in (0, 1):
        tr = {}
        for p in K.path([(19, 12), (18, 8), (20, 6), (23, 6)]):
            tr[p] = 'n1'
        tr[(23, 6)] = 'n4'
        px.update(tr if side == 0 else K.mirror(tr))
    px.update(gem(31, 11, 'n'))
    return px


def _fox_mask_side():
    """a festival kitsune mask worn pushed aside on the head."""
    S = K.blob([(38, 4.6), (42, 2.6), (44.6, 0.6), (47.4, 3.0), (51.2, 1.6), (50.8, 7.0), (52.4, 12.6), (48.0, 16.6), (42.0, 13.4), (38.4, 9.0)])
    S = {p for p in S if p[1] >= 0}
    px = sh(S, 'q', SPH, cuts=(0.2, 0.5, 0.8, 0.95))
    selout(px, S)
    for p in K.path([(42, 8), (44, 9), (45, 9)]) | K.path([(48, 8), (50, 8)]):
        px[p] = 'y1'
    px.update({(44, 3): 'y1', (49, 3): 'y1', (47, 14): 'x9', (46, 12): 'y0', (48, 12): 'y0'})
    return px


def _bonnet():
    S = hblob([(32, 6.4), (24.4, 6.4), (18.6, 8.6), (15.6, 13), (15.0, 20), (16.6, 26), (19.4, 27.4), (20.4, 18), (24, 14.6), (32, 14.0)])
    px = sh(S, 'c', SPH, cuts=(0.16, 0.42, 0.74, 0.9))
    for (x, y) in S:                                             # the frilled edge round the face
        if (x, y) in K.edge(S) and (x > 18 and y > 12) and abs(x - 31.5) < 13:
            px[(x, y)] = 'u2' if (x + y) % 2 else 'u1'
    selout(px, S)
    for y in range(26, 37):                                      # ribbons tied under the chin
        px[(20 + (y - 26) // 2, y)] = 'y1'
        px[(43 - (y - 26) // 2, y)] = 'y0'
    px.update(_bow(False, False) and {p: t for p, t in K.shift(_bow(), 0, 31).items() if 34 <= p[1] <= 40 and 25 <= p[0] <= 39})
    return px


def _earmuffs():
    px = {}
    Bd = {p for p in K.ell(32, 21.0, 16.0, 15.4) - K.ell(32, 21.0, 15.0, 14.4) if p[1] <= 20}
    for (x, y) in Bd:
        px[(x, y)] = 'm1' if x < 32 else 'm0'
    for cx in (16.0, 48.0):
        Cu = K.ell(cx, 24.6, 3.6, 4.0)
        cp = K.curls(sh(Cu, 'h', SPH), Cu, int(cx), sp=2.4, r=1.3)
        px.update({p: 'u' + t[1] for p, t in cp.items()})
    return px


def _mortarboard():
    C = hblob([(32, 8.6), (24, 8.8), (20.2, 10.6), (19.4, 13.4), (32, 13.6)])
    px = sh(C, 'c', SPH, bias=0.1)
    selout(px, C)
    Bd = K.poly([(32, 2.6), (14.0, 6.6), (32, 10.0), (50.0, 6.6)])
    bp = {}
    for (x, y) in Bd:
        bp[(x, y)] = 'c' + ('2' if y < 6 and x < 32 else '1' if x < 32 else '0')
    for (x, y) in Bd:
        if (x, y + 1) not in Bd:
            bp[(x, y)] = 'c3'
    px.update(bp)
    for y in range(6, 15):                                       # the tassel
        px[(46, y)] = 'a1'
    px.update({(31, 6): 'a2', (32, 6): 'a1', (45, 15): 'a1', (46, 15): 'a0', (47, 15): 'a0', (45, 16): 'a0', (46, 16): 'a3'})
    for p in K.path([(32, 6), (40, 6), (46, 6)]):
        px[p] = 'a1'
    return px


def _sailor_cap(white=True):
    """a sailor's dixie cup (white=True) or a round naval cap with a ribbon."""
    if white:
        S = hblob([(32, 6.4), (25, 6.6), (20.4, 8.6), (18.6, 12.4), (32, 12.6)])
        px = sh(S, 'u', SPH, cuts=(0.18, 0.46, 0.8, 0.95))
        R_ = hpoly([(32, 11.4), (18.2, 11.6), (17.0, 13.0), (17.6, 14.6), (32, 14.4)])
        rp = sh(R_, 'u', CYL, cuts=(0.18, 0.46, 0.8, 0.95))
        for (x, y) in R_:
            if (x, y + 1) not in R_:
                rp[(x, y)] = 'u0'
        px.update(rp)
        selout(px, S)
        return px
    S = hblob([(32, 4.6), (24, 4.6), (17.6, 6.6), (16.6, 9.0), (19.4, 11.0), (32, 11.4)])
    px = sh(S, 'c', SPH)
    selout(px, S)
    B = hpoly([(32, 11.0), (19.4, 11.0), (19.4, 14.4), (32, 14.4)])
    bp = {p: 'x9' if p[1] != 11 else 'xg' for p in B}
    for x in range(25, 39, 2):
        bp[(x, 13)] = 'a1'
    px.update(bp)
    for y in range(14, 22):                                      # ribbon tails at the back
        px[(44 + (y > 17), y)] = 'x9'
    return px


def _garrison_cap():
    S = K.poly([(18.6, 13.6), (19.4, 9.6), (24, 7.6), (44, 7.0), (45.6, 9.0), (45.0, 13.6)])
    px = sh(S, 'c', SLAB, cuts=(0.12, 0.38, 0.7, 0.9))
    selout(px, S)
    for x in range(19, 45):
        if (x, 11) in px:
            px[(x, 11)] = 'c0' if x > 21 else px[(x, 11)]
    px.update(gem(23, 9, 'm'))
    return px


def _kepi():
    S = hpoly([(32, 4.4), (22.0, 4.4), (21.0, 13.6), (32, 13.6)])
    px = sh(S, 'c', CYL)
    selout(px, S)
    for (x, y) in S:
        if y in (11, 12):
            px[(x, y)] = 'a1' if x < 34 else 'a0'
    Vs, vp = visor(13.8, 10.0, 2.4)
    for p in Vs:
        vp[p] = 'x9' if (p[0], p[1] + 1) in Vs else 'x5'
    px.update(vp)
    px.update(gem(31, 7, 'a'))
    return px


def _captain_hat():
    px = _peaked_cap(badge=False)
    for (x, y), t in list(px.items()):
        if t[0] == 'c':
            px[(x, y)] = 'u' + t[1]
    for p in K.path([(22, 13), (32, 14), (42, 13)]):                 # gold cord on the peak
        px[p] = 'a1'
    px.update(K.grid('''
.a.a.
aagaa
.aaa.
''', {'a': 'a1', 'g': 'g1'}, 29, 5))
    return px


def _bicorne():
    S = K.poly([(9.4, 9.6), (16, 5.4), (24, 2.2), (32, 1.2), (40, 2.2), (48, 5.4), (54.6, 9.6), (48, 12.4), (40, 13.0), (32, 13.6), (24, 13.0), (16, 12.4)])
    px = sh(S, 'c', SLAB, cuts=(0.12, 0.36, 0.7, 0.9))
    for (x, y) in S:
        if (x, y - 1) not in S:
            px[(x, y)] = 'a2' if x < 32 else 'a1'
    selout(px, S)
    px.update(K.grid('''
.yyy.
yYuYy
yuUuy
yYuYy
.yyy.
''', {'y': 'y1', 'Y': 'y2', 'u': 'u1', 'U': 'u2'}, 34, 4))
    return px


def _straw_hat():
    left = [(32, 5.6), (26.6, 5.4), (22.6, 6.6), (21.0, 9.4), (20.8, 12.4), (32, 12.6)]
    S, px = hat(left, 12.6, 22.6, 2.2, band_slot='y', curl=0.2)
    for (x, y) in S:
        if (x + y) % 3 == 0 and px.get((x, y), 'c3')[1] in '12' and px[(x, y)][0] == 'c':
            px[(x, y)] = 'c0' if px[(x, y)][1] == '1' else 'c1'
    for (x, y) in S:                                             # frayed brim edge
        if (x, y + 1) not in S and x % 4 == 0:
            px[(x, y + 1)] = 'c0'
    return px


def _deerstalker():
    S = hblob([(32, 5.2), (25, 5.4), (20.4, 7.6), (18.6, 11.4), (18.4, 14.4), (32, 14.6)])
    px = sh(S, 'c', SPH)
    for (x, y) in S:                                             # check tweed
        if (x % 3 == 0 or y % 3 == 0) and px[(x, y)][1] in '12':
            px[(x, y)] = 'c0' if px[(x, y)][1] == '1' else 'c1'
    selout(px, S)
    Vs, vp = visor(14.2, 9.0, 2.0)
    px.update(vp)
    for side in (0, 1):                                          # ear flaps tied up on top
        F = K.poly([(17.4, 10.4), (16.2, 14.4), (18.8, 16.6), (20.0, 12.0)])
        fp = sh(F, 'c', SPH, bias=0.1)
        px.update(fp if side == 0 else K.mirror(fp))
    px.update({(31, 5): 'w1', (32, 5): 'w0', (31, 4): 'w1'})
    return px


def _aviator_cap():
    S = hblob([(32, 6.0), (25, 6.2), (19.8, 8.6), (17.2, 13), (16.4, 20), (16.8, 28), (19.2, 31.4), (21.0, 26), (21.4, 18), (24, 15), (32, 14.6)])
    px = sh(S, 'w', SPH, cuts=(0.12, 0.38, 0.72, 0.9))
    for p in K.path([(32, 6), (32, 14)]) | K.path([(25, 7), (21, 14)]) | K.path([(39, 7), (43, 14)]):
        if p in px:
            px[p] = 'w0'
    selout(px, S)
    for p in near(S, K.ell(32, 25, 10.5, 11), 1):
        px[p] = 'u2' if p[0] < 30 else 'u1'
    px.update({k: v for k, v in _goggles_up().items()})
    for y in range(28, 34):                                      # unbuckled chin straps
        px[(19, y)] = 'w0'
        px[(44, y)] = 'w3'
    return px


def _miner_helmet():
    px = _hardhat()
    L = K.ell(32, 10.0, 2.6, 2.4)
    lp = metal(L)
    for p in K.ell(32, 10.0, 1.6, 1.4):
        lp[p] = 'n4' if p[0] < 32 else 'n2'
    px.update(lp)
    return px


def _cloche():
    S = hblob([(32, 6.0), (25, 6.0), (19.6, 8.2), (17.0, 13), (16.6, 18.4), (19.2, 17.4), (22.6, 15.6), (32, 15.4)])
    px = sh(S, 'c', SPH, cuts=(0.14, 0.4, 0.72, 0.9))
    selout(px, S)
    B = band(S, 12, 13)
    px.update(sh(B, 'y', CYL))
    px.update(gem(20, 11, 'g'))
    px.update({(19, 8): 'l1', (18, 9): 'l1', (19, 10): 'l0', (17, 8): 'l2'})
    return px


def _pillbox(fascinator=False):
    if fascinator:
        S = K.ell(40.5, 9.5, 4.6, 3.0)
        px = sh(S, 'c', SPH)
        selout(px, S)
        for p in K.path([(42, 8), (48, 2), (51, 0)]) | K.path([(41, 7), (45, 1)]):
            px[p] = 'l1'
        Net = {(x, y) for x in range(34, 45) for y in range(11, 18) if (x + y) % 2 == 0 and (x - 39) ** 2 / 36 + (y - 11) ** 2 / 50 < 1}
        px.update({p: 'x9' for p in Net})
        return px
    S = hpoly([(32, 7.0), (25.6, 7.0), (24.8, 8.2), (25.0, 12.0), (32, 12.2)])
    S = {(x + 4, y) for (x, y) in S}
    px = sh(S, 'c', CYL)
    selout(px, S)
    for (x, y) in S:
        if y == 7:
            px[(x, y)] = 'c2' if x < 36 else 'c1'
    return px


def _jester():
    S = hblob([(32, 6.4), (25, 6.6), (20.4, 8.4), (18.4, 12.0), (18.2, 14.2), (32, 14.4)])
    px = sh(S, 'c', SPH)
    for (x, y) in S:
        if x >= 32:
            px[(x, y)] = 'a' + px[(x, y)][1]
    for side, sl in ((0, 'c'), (1, 'a')):
        Pt = K.stroke([(22, 8), (15, 6), (10.4, 10.0), (9.6, 15.4)], 3.2, 1.0)
        pp = sh(Pt, sl, SPH)
        pp.update(sh(K.ell(9.6, 16.8, 1.8, 1.8), 'm', SPH))
        px.update(pp if side == 0 else K.mirror(pp))
    B = band(S, 13, 14)
    px.update(sh(B, 'y', CYL))
    return px


def _tengai():
    """a komuso's woven basket hat over the whole head (noface)."""
    S = hblob([(32, 4.4), (25, 4.6), (20.0, 7.4), (17.4, 14), (17.0, 24), (18.4, 32), (22.4, 37.6), (32, 38.6)])
    px = sh(S, 'c', SPH, cuts=(0.16, 0.42, 0.72, 0.9))
    for (x, y) in S:
        if (y % 3 == 0 or (x + y) % 6 == 0) and px[(x, y)][1] in '124':
            px[(x, y)] = 'c' + {'4': '2', '2': '1', '1': '0'}[px[(x, y)][1]]
    selout(px, S)
    for x in range(24, 40):
        if x % 2 == 0:
            px[(x, 24)] = 'c3'
    return px


def _mili():
    """a wuxia veiled hat (mili / weimao): a wide bamboo hat; a gauze curtain falls round it, parted in front of the face."""
    px = _conical()
    for side in (0, 1):
        cv = {}
        Cv = K.poly([(11.2, 14.6), (19.6, 14.6), (20.6, 30), (18.6, 42.0), (12.4, 42.0), (11.0, 30)])
        for (x, y) in Cv:
            f = (x * 3 + y // 5) % 5
            cv[(x, y)] = 'u2' if f == 0 else 'u1' if f in (1, 2) else 'u0'
        for (x, y) in Cv:
            if (x + 1, y) not in Cv:
                cv[(x, y)] = 'u2'
            if (x, y + 1) not in Cv:
                cv[(x, y)] = 'u0'
        px.update(cv if side == 0 else K.mirror({p: 'u' + {'2': '1', '1': '0', '0': '3'}[t[1]] for p, t in cv.items()}))
    return px


def _kokoshnik():
    S = K.blob([(32, 1.6), (25.6, 2.6), (20.6, 6.4), (18.2, 11.4), (19.4, 13.6), (32, 12.4), (44.6, 13.6), (45.8, 11.4), (43.4, 6.4), (38.4, 2.6)])
    px = sh(S, 'c', SPH, cuts=(0.14, 0.4, 0.72, 0.9))
    for (x, y) in S:                                             # pearl edge + embroidered gold
        if (x, y) in K.edge(S) and (x, y - 1) not in S:
            px[(x, y)] = 'x1' if x % 2 else 'xj'
        elif (x + y) % 4 == 0 and px[(x, y)][1] in '12':
            px[(x, y)] = 'a1'
    selout(px, S)
    px.update(gem(31, 6, 'g', 2))
    return px


def _skull_cap():
    S = hblob([(32, 7.0), (25, 7.2), (20.6, 9.4), (19.0, 13.0), (32, 13.4)])
    px = sh(S, 'c', SPH)
    selout(px, S)
    return px


def _kippah():
    S = hblob([(32, 6.6), (27, 6.8), (24.4, 8.2), (24.6, 9.4), (32, 9.6)])
    px = sh(S, 'c', SPH)
    for (x, y) in S:
        if y == 9:
            px[(x, y)] = 'a1'
    return px


def _snapback_back():
    """a cap worn backwards: the strap arc on the forehead, the peak sticking up behind."""
    C = cap_dome(5.4, 13.2)
    px = sh(C, 'c', SPH)
    selout(px, C)
    V = hpoly([(32, 1.6), (24, 2.2), (21.6, 4.6), (32, 5.4)])
    vp = sh(V, 'c', SLAB, bias=0.2)
    px.update({p: t for p, t in vp.items() if p[1] >= 0})
    for x in range(27, 37):                                      # the opening + strap over the forehead
        px[(x, 11)] = 'x9'
        px[(x, 12)] = 'x9' if 28 <= x <= 35 else px.get((x, 12), 'c0')
    for x in range(28, 36):
        px[(x, 13)] = 'c3'
    return px


# ================================================================================================ FACEWEAR
# eye boxes L x22..28 / R x35..41 (y20..25, line y23); nose x29..35 y24..31; mouth x27..36 y31..35; ear lobes y28-29.
def lens_frames(shape='round', slot='m', thick=1, lens=None, y0=19, y1=26, xl=(21, 29), bridge=22, temples=True):
    """a pair of spectacles: rims round both eye boxes, a bridge, temple arms to the ears. lens = None (clear glass:
    one glint stroke) or a tone ramp key ('dark', 'tint')."""
    x0, x1 = xl
    cx, cy = (x0 + x1 + 1) / 2, (y0 + y1 + 1) / 2
    rx, ry = (x1 - x0 + 1) / 2, (y1 - y0 + 1) / 2
    if shape == 'round':
        Out = K.ell(cx, cy, rx, ry)
    elif shape == 'square':
        Out = {(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)}
    elif shape == 'cat':
        Out = K.poly([(x0 - 1.4, y0 - 0.4), (x1 + 1, y0 + 0.6), (x1 + 0.6, y1 - 0.4), (cx, y1 + 1), (x0 + 0.4, y1 - 1)])
    elif shape == 'aviator':
        Out = K.blob([(x0, y0 + 0.4), (x1 + 1, y0 + 0.2), (x1 + 0.6, y1 - 1.6), (cx + 1, y1 + 1.2), (x0 + 0.6, y1)])
    elif shape == 'half':
        Out = {(x, y) for x in range(x0, x1 + 1) for y in range(cy.__int__(), y1 + 1)}
    In = K.shrink(Out, thick)
    L = {}
    for p in Out - In:
        L[p] = slot + ('2' if p[1] < cy - 1 else '1' if p[0] < cx else '0')
    if shape == 'half':
        L = {p: t for p, t in L.items() if p[1] > int(cy)}
    if lens == 'dark':
        for p in In:
            L[p] = 'x5' if p[1] > cy - 1 else 'x9'
        for p in K.line(int(x0 + 2), int(y0 + 2), int(x0 + 4), int(y0 + 1)):
            if p in In:
                L[p] = 'xc'
    elif lens == 'tint':
        for p in In:
            L[p] = 'n0' if p[1] > cy else 'n1'
        for p in K.line(int(x0 + 2), int(y0 + 2), int(x0 + 4), int(y0 + 1)):
            if p in In:
                L[p] = 'n4'
    else:
        for p in ((int(x0 + 2), int(y0 + 2)), (int(x0 + 3), int(y0 + 1))):
            if p in In:
                L[p] = 'x1'
    px = dict(L)
    px.update({(63 - x, y): t for (x, y), t in L.items() if t[0] != 'x' or t in ('x5', 'x9')})
    for (x, y), t in L.items():                                   # catch-lights keep upper-left on the right lens too
        if t in ('x1', 'xc', 'n4'):
            px[(x + (63 - x1 - x0), y)] = t
    for x in range(x1 + 1, 63 - x1):
        px[(x, bridge)] = slot + ('1' if x < 32 else '0')
    if temples:
        for x in range(17, x0):
            px[(x, bridge)] = slot + '0'
            px[(63 - x, bridge)] = slot + '3'
    if slot == 'X':                                               # black acetate frames: the fixed dark ramp
        fx = {'4': 'xi', '2': 'xg', '1': 'x9', '0': 'x5', '3': 'x5'}
        px = {p: (fx[t[1]] if t[0] == 'X' else t) for p, t in px.items()}
    return px


def _monocle():
    px = {}
    R_ = K.ell(38.5, 22.5, 4.0, 4.0)
    for p in R_ - K.shrink(R_, 1):
        px[p] = 'a2' if p[1] < 21 else 'a1' if p[0] < 39 else 'a0'
    px.update({(36, 20): 'x1', (37, 20): 'x1'})
    for p in K.path([(41, 26), (43, 31), (42, 37), (39, 42)]):
        px[p] = 'a0'
    return px


def _eyepatch(side='R'):
    P_ = K.blob([(35.4, 20.4), (41.6, 20.0), (42.4, 23.6), (39.6, 26.6), (36.2, 25.6)])
    px = sh(P_, 'w', SPH, bias=0.2)
    px = {p: ('x9' if t[1] in '03' else 'xg' if t[1] in '1' else 'xi') for p, t in px.items()}
    for p in K.path([(19, 15), (27, 19), (36, 21)]) | K.path([(41, 21), (44, 22), (46, 22)]):
        px.setdefault(p, 'x9')
    return px if side == 'R' else K.mirror(px)


def _visor_band():
    S = hpoly([(32, 19.0), (20.0, 19.2), (17.0, 20.6), (17.0, 24.6), (20.0, 26.4), (32, 25.6)])
    px = {}
    for (x, y) in S:
        px[(x, y)] = 'n4' if y == 20 and x < 30 else 'n2' if y < 22 else 'n1' if y < 25 else 'n0'
        if (x, y + 1) not in S:
            px[(x, y)] = 'n3'
    for p in S:
        if p[0] in (17, 46) or (p[0] == 18 or p[0] == 45):
            px[p] = 'm1' if p[0] < 32 else 'm0'
    return px


def _goggles():
    px = {}
    St = {(x, y) for x in range(16, 48) for y in (21, 22)}
    px.update({p: 'w' + ('1' if p[1] == 21 else '0') for p in St})
    for cx in (25.0, 38.0):
        Rr = K.ell(cx, 22.5, 5.0, 4.4)
        Ln = K.shrink(Rr, 1)
        rp = metal(Rr - Ln, 'a')
        for p in Ln:
            rp[p] = 'x3' if (p[0] < cx and p[1] < 22.5) else 'xc'
        rp[(int(cx) - 2, 20)] = 'x1'
        px.update(rp)
    px.update({(31, 22): 'w1', (32, 22): 'w0'})
    return px


def lower_mask(top=26.6, slot='q', point=False):
    """cloth / plate over the nose, mouth and jaw down past the chin (fits every head shape)."""
    left = [(32, top - 0.4), (27, top), (21.0, top + 0.8), (18.0, top + 1.6), (18.2, 31), (20.2, 36.2), (24.0, 40.4), (28.6, 42.2), (32, 42.6 + (3 if point else 0))]
    S = hblob(left)
    px = sh(S, slot, SPH, cuts=(0.16, 0.42, 0.74, 0.9))
    selout(px, S)
    for (x, y) in S:                                             # the nose ridge lifts the cloth
        if y < top + 3.6 and 30 <= x <= 32 and px[(x, y)][1] in '01':
            px[(x, y)] = slot + '2'
    return S, px


def _mask_lower():
    S, px = lower_mask(26.6, 'q', point=True)
    for p in K.path([(22, 33), (27, 36), (32, 37)]) | K.path([(41, 33), (37, 36), (33, 37)]):   # folds
        if p in px:
            px[p] = 'q0'
    return px


def _mask_surgical():
    S = hpoly([(32, 26.4), (21.6, 26.6), (20.6, 30), (22.4, 34.6), (27, 36.4), (32, 36.8)])
    px = sh(S, 'q', SLAB, cuts=(0.18, 0.46, 0.8, 0.95), deep=False)
    for y in (29, 32):                                           # pleats
        for x in range(22, 42):
            if (x, y) in px:
                px[(x, y)] = 'q0'
    for (x, y) in S:
        if (x, y + 1) not in S:
            px[(x, y)] = 'q0'
    for p in K.path([(21, 27), (18, 25), (17, 23)]) | K.path([(22, 33), (19, 30), (17, 28)]):
        px[p] = 'q0'
    for p in K.path([(42, 27), (45, 25), (46, 23)]) | K.path([(41, 33), (44, 30), (46, 28)]):
        px[p] = 'q3'
    return px


def full_mask(top=11.6, chin=38.6, slot='q'):
    S = hblob([(32, top), (25.6, top + 0.4), (21.0, top + 3.0), (19.2, top + 9), (19.4, 27), (21.6, 33), (25.6, chin - 1.6), (32, chin)])
    px = sh(S, slot, SPH, cuts=(0.18, 0.46, 0.78, 0.94))
    selout(px, S)
    return S, px


def eye_holes(px, slant=0, tok='x5', w=5):
    for cx in (25, 38):
        for i in range(w):
            x = cx - w // 2 + i
            yy = 22 + (slant * (i - w // 2) // 3 if cx < 32 else -slant * (i - w // 2) // 3)
            px[(x, yy)] = tok
            px[(x, yy + 1)] = tok
    return px


def _mask_full(kind='plain'):
    S, px = full_mask()
    eye_holes(px)
    if kind == 'kitsune':
        for p in K.path([(21, 20), (25, 19), (28, 21)]) | K.path([(42, 20), (38, 19), (35, 21)]):
            px[p] = 'y1'
        for p in ((26, 13), (37, 13), (25, 14), (38, 14)):
            px[p] = 'y1'
        px.update({(31, 28): 'x9', (32, 28): 'x9', (28, 32): 'y1', (29, 33): 'y1', (34, 33): 'y1', (35, 32): 'y1'})
        for side in (0, 1):
            E = K.poly([(20.2, 15.0), (20.0, 7.0), (25.4, 12.0)])
            ep = sh(E, 'q', SPH)
            for p in K.poly([(21.0, 13.6), (20.8, 9.4), (23.8, 12.2)]):
                ep[p] = 'y1'
            px.update(ep if side == 0 else K.mirror(ep))
    elif kind == 'hannya':
        for p in K.path([(20, 18), (26, 21), (29, 21)]) | K.path([(43, 18), (37, 21), (34, 21)]):
            px[p] = 'x9'
        for x in range(25, 39):                                  # the grinning mouth with fangs
            px[(x, 32)] = 'x9'
            px[(x, 33)] = 'x5' if 27 <= x <= 36 else 'x9'
        px.update({(26, 33): 'x1', (37, 33): 'x1', (26, 34): 'x1', (37, 34): 'x1', (29, 32): 'x1', (34, 32): 'x1'})
        for side in (0, 1):
            Hn = K.stroke([(21.6, 13), (19.0, 8.4), (19.6, 4.6)], 1.8, 0.5)
            hp = {p: ('a2' if p[0] < 20 else 'a1') for p in Hn}
            px.update(hp if side == 0 else K.mirror(hp))
    elif kind == 'theatre':
        for p in K.path([(28, 33), (32, 35), (35, 33)]):
            px[p] = 'x9'
        for p in K.path([(22, 19), (25, 18), (28, 19)]) | K.path([(35, 19), (38, 18), (41, 19)]):
            px[p] = 'q0'
    elif kind == 'hockey':
        for (x, y) in S:
            if (x * 5 + y * 3) % 13 == 0 and px[(x, y)][1] in '124' and not (21 <= y <= 24):
                px[(x, y)] = 'x9'
        for (x, y) in ((24, 15), (39, 15), (21, 28), (42, 28), (31, 36)):
            px[(x, y)] = 'y1'
    return px


def _menpo():
    """samurai menpo: lacquered half mask with a nose piece, a snarling mouth and a moustache."""
    S, px = lower_mask(24.6, 'c')
    for x in range(26, 38):
        px[(x, 33)] = 'x5' if 27 <= x <= 36 else 'c3'
    px.update({(27, 34): 'x1', (36, 34): 'x1', (30, 34): 'x1', (33, 34): 'x1'})
    for p in K.path([(23, 31), (27, 31), (31, 30)]) | K.path([(40, 31), (36, 31), (32, 30)]):
        px[p] = 'u1'
    for p in K.line(29, 25, 31, 25):
        px[p] = 'c2'
    for y in range(38, 44):                                      # the throat guard (yodare-kake)
        for x in range(24, 40):
            px[(x, y)] = 'y' + ('1' if y % 2 == 0 else '0')
    return px


def _domino():
    S = K.blob([(19.6, 20.6), (25.6, 19.0), (31.0, 21.2), (32, 22.6), (33.0, 21.2), (38.4, 19.0), (44.4, 20.6), (43.0, 24.6), (38.4, 26.2),
                (33.4, 24.4), (32, 25.0), (30.6, 24.4), (25.6, 26.2), (21.0, 24.6)])
    px = sh(S, 'q', SPH, cuts=(0.14, 0.4, 0.74, 0.9))
    eye_holes(px, w=4)
    for p in ((25, 22), (38, 22)):
        px[p] = 'x5'
    return px


def _opera_mask():
    px = _domino()
    for p in K.path([(20, 20), (17, 15), (16, 10)]) | K.path([(21, 20), (19, 14), (20, 9)]):
        px[p] = 'l1'
    for (x, y) in list(px):
        if px[(x, y)][0] == 'q' and (x + y) % 4 == 0 and px[(x, y)][1] in '12':
            px[(x, y)] = 'a1'
    return px


def _respirator(gas=False):
    if gas:
        S, px = full_mask(13.0, 38.0, 'w')
        for cx in (25.5, 38.5):
            R_ = K.ell(cx, 22.5, 4.0, 3.8)
            for p in R_:
                px[p] = 'x3' if p[0] < cx and p[1] < 22.5 else 'xc'
            for p in K.edge(R_):
                px[p] = 'm1' if p[0] < cx else 'm0'
        C = K.ell(32, 33.0, 4.4, 4.0)
        cp = metal(C)
        for p in K.ell(32, 33.0, 2.6, 2.2):
            cp[p] = 'm0' if (p[0] + p[1]) % 2 else 'm3'
        px.update(cp)
        Fl = K.ell(32, 39.6, 3.2, 3.0)
        fp = metal(Fl, 'c')
        px.update(fp)
        return px
    S = hpoly([(32, 26.6), (25.0, 27.0), (22.4, 29.4), (23.0, 33.6), (27.4, 36.4), (32, 36.8)])
    px = sh(S, 'q', SPH)
    selout(px, S)
    for cx in (23.0, 41.0):
        F = K.ell(cx, 32.6, 3.2, 3.2)
        fp = metal(F)
        for p in K.ell(cx, 32.6, 1.6, 1.6):
            fp[p] = 'n1' if p[0] < cx else 'n0'
        px.update(fp)
    for p in K.path([(21, 29), (18, 26), (17, 23)]):
        px[p] = 'x9'
        px[(63 - p[0], p[1])] = 'x9'
    return px


def _veil_face():
    S = hpoly([(32, 26.0), (21.0, 26.0), (19.0, 30), (20.4, 37), (25.0, 42.0), (32, 44.6)])
    px = {}
    for (x, y) in S:
        f = (x + y // 4) % 4
        px[(x, y)] = 'u2' if f == 0 else 'u1' if f < 3 else 'u0'
    for (x, y) in S:
        if y == 26:
            px[(x, y)] = 'a1'
    for x in range(21, 43, 3):                                   # a fringe of coins along the top edge
        px[(x, 27)] = 'm4'
        px[(x, 28)] = 'm1'
    for p in K.path([(21, 26), (18, 23), (17, 22)]):
        px[p] = 'a0'
        px[(63 - p[0], p[1])] = 'a0'
    return px


def _head_bandage():
    B = head_band(13, 16, 15.3)
    px = {}
    for (x, y) in B:
        px[(x, y)] = 'xf' if (x + 2 * y) % 5 else 'x6'
        if y == 16:
            px[(x, y)] = 'x6'
    for (x, y) in ((38, 14), (39, 14), (39, 15)):
        px[(x, y)] = 'x2'                                        # a spot of blood
    px.update({(40, 15): 'x7', (38, 15): 'x7'})
    return px


def _cheek_plaster():
    px = {(x, y): ('xf' if y == 27 else 'x6') for x in range(37, 42) for y in (27, 28)}
    px.update({(38, 27): 'xj', (40, 28): 'x6'})
    return px


def _nose_plaster():
    return {(x, 26): ('xf' if x < 33 else 'x6') for x in range(28, 36)} | {(29, 27): 'x6', (34, 27): 'x6'}


def _pipe():
    px = {}
    for p in K.path([(36, 33), (40, 34), (43, 35)]):
        px[p] = 'w0'
    B = {(x, y) for x in range(42, 46) for y in range(30, 36)}
    bp = sh(B, 'w', CYL)
    bp.update({(42, 30): 'x9', (43, 30): 'x9', (44, 30): 'x9', (45, 30): 'x9'})
    px.update(bp)
    for (x, y) in ((44, 27), (45, 25), (44, 23), (45, 21)):
        px[(x, y)] = 'xk'
    return px


def _cigarette(cigar=False):
    px = {}
    if cigar:
        for x in range(34, 41):
            px[(x, 33)] = 'w1'
            px[(x, 34)] = 'w0'
        px.update({(40, 33): 'x6', (40, 34): 'xk', (35, 33): 'y1', (35, 34): 'y0'})
        px.update({(41, 30): 'xk', (42, 28): 'xk', (41, 26): 'xk'})
        return px
    for x in range(34, 40):
        px[(x, 33)] = 'x1' if x < 39 else 'xa'
    px[(34, 33)] = 'x4'
    px.update({(40, 31): 'xk', (41, 29): 'xk', (40, 27): 'xk'})
    return px


def _toothpick(straw=True):
    px = {}
    for p in K.path([(34, 33), (39, 32), (44, 30)]):
        px[p] = 'x4' if straw else 'w2'
    if straw:
        px.update({(44, 29): 'x4', (45, 29): 'xf', (45, 28): 'x4'})
    return px


def _ar_glasses():
    px = lens_frames('square', 'm', 1, 'tint', y0=20, y1=25)
    for x in range(21, 30):
        px[(x, 21)] = 'n2' if x % 2 else px.get((x, 21), 'n1')
    return px


def _earpiece():
    px = {(44, 25): 'x9', (45, 25): 'x9', (44, 26): 'x9', (45, 26): 'n2'}
    for p in K.path([(45, 27), (44, 31), (42, 34)]):
        px[p] = 'xg'
    return px


def _cyber_eye():
    px = {}
    R_ = K.ell(38.5, 22.5, 4.4, 4.0)
    for p in R_ - K.shrink(R_, 1):
        px[p] = 'm2' if p[1] < 21 else 'm1' if p[0] < 39 else 'm0'
    for p in K.ell(38.5, 22.5, 1.6, 1.6):
        px[p] = 'n2'
    px[(38, 22)] = 'n4'
    for p in K.path([(42, 21), (45, 19), (46, 16)]) | K.path([(42, 25), (44, 28)]):
        px[p] = 'm0'
    return px


def _jaw_plate():
    S = hblob([(32, 31.4), (26, 31.8), (21.0, 30.2), (20.0, 33.4), (23.4, 37.6), (28.4, 40.0), (32, 40.4)])
    px = metal(S, 'm', glint_at=(23, 33, 3))
    for y in (33, 35, 37):                                       # the grille
        for x in range(27, 37):
            if (x, y) in px:
                px[(x, y)] = 'm3'
    for (x, y) in ((22, 32), (41, 32)):
        px[(x, y)] = 'n2'
    return px


def _blindfold(slot='y'):
    B = head_band(20, 24, 15.6)
    px = sh(B, slot, CYL, cuts=(0.14, 0.38, 0.72, 0.9))
    for (x, y) in B:
        if y == 20 and x < 30:
            px[(x, y)] = slot + '2'
        if y == 24:
            px[(x, y)] = slot + '3' if x > 30 else slot + '0'
    for p in K.path([(30, 22), (34, 22)]):
        px[p] = slot + '0'
    T = K.stroke([(46, 21), (50, 26), (51, 31)], 1.2, 0.6) | K.stroke([(46, 22), (48, 28), (47, 33)], 1.0, 0.5)
    tp = sh(T, slot, CYL, bias=0.2)
    px.update(tp)
    return px


def _scarf_mask():
    S, px = lower_mask(27.4, 'y')
    for (x, y) in S:                                             # knit rows
        if y % 2 == 0 and px[(x, y)][1] in '12':
            px[(x, y)] = 'y' + ('1' if px[(x, y)][1] == '2' else '0')
    W_ = hblob([(32, 36), (22, 36.4), (17.6, 38.6), (18.4, 43.0), (32, 44.4)])
    wp = sh(W_, 'y', CYL)
    selout(wp, W_)
    px.update(wp)
    return px


def _balaclava():
    S = hblob([(32, 6.4), (25, 6.6), (20.0, 9.0), (17.4, 14), (17.0, 24), (18.2, 32), (21.6, 37.6), (26, 41.0), (32, 42.0)])
    S -= hpoly([(32, 19.0), (21.0, 19.2), (20.6, 26.2), (32, 26.0)])
    px = sh(S, 'q', SPH, cuts=(0.12, 0.38, 0.72, 0.9))
    for (x, y) in S:
        if (x % 3 == 0) and px[(x, y)][1] in '12':
            px[(x, y)] = 'q' + ('1' if px[(x, y)][1] == '2' else '0')
    selout(px, S)
    for x in range(21, 43):
        px[(x, 26)] = 'q3' if (x, 26) in S else px.get((x, 26))
    return {p: t for p, t in px.items() if t}


def _plague_mask():
    S, px = full_mask(12.6, 30.0, 'w')
    Bk = K.poly([(26.4, 25.0), (37.6, 25.0), (33.0, 34.0), (31.6, 42.6), (30.0, 34.0)])
    bp = sh(Bk, 'w', CYL, cuts=(0.14, 0.4, 0.72, 0.9))
    selout(bp, Bk)
    px.update(bp)
    for cx in (25.5, 38.5):
        R_ = K.ell(cx, 21.5, 3.4, 3.2)
        for p in R_:
            px[p] = 'x3' if p[0] < cx and p[1] < 21.5 else 'x9'
        for p in K.edge(R_):
            px[p] = 'a1' if p[0] < cx else 'a0'
    return px


def _skull_mask():
    S, px = lower_mask(26.6, 'q')
    for (x, y) in S:
        px[(x, y)] = 'x9' if px[(x, y)][1] in '03' else 'xg'
    for x in range(24, 40):                                      # printed teeth
        for y in (32, 33, 34):
            if (x, y) in S:
                px[(x, y)] = 'x1' if x % 3 else 'x9'
    px.update({(29, 28): 'x1', (30, 28): 'x1', (33, 28): 'x1', (34, 28): 'x1', (31, 29): 'x9', (32, 29): 'x9'})
    for x in range(22, 42):
        if (x, 30) in S:
            px[(x, 30)] = 'x1' if 23 <= x <= 40 else px[(x, 30)]
    return px


def _oracle_visor():
    """a sci-fi monocular slab over one eye with a scanning line."""
    S = hpoly([(32, 19.0), (22, 19.2), (19.0, 20.4), (19.0, 25.0), (22, 26.4), (32, 26.0)])
    S = {p for p in S if p[0] >= 32} | {(x, y) for (x, y) in S if x >= 31}
    px = {}
    for (x, y) in S:
        px[(x, y)] = 'n1' if y < 23 else 'n0'
        if y == 22:
            px[(x, y)] = 'n4'
    for (x, y) in S:
        if (x + 1, y) not in S:
            px[(x, y)] = 'm0'
    return px


def earrings(kind='stud', slot='m'):
    """earrings on both lobes (the left one lit)."""
    px = {}
    for side in (0, 1):
        e = {}
        x, y = 17, 29
        if kind == 'stud':
            e = {(x, y): slot + '4', (x, y + 1): slot + '1'}
        elif kind == 'hoop':
            for p in K.ell(x + .5, y + 3.0, 2.2, 2.8) - K.ell(x + .5, y + 3.0, 1.2, 1.8):
                e[p] = slot + ('2' if p[0] <= x else '1' if p[1] < y + 3 else '0')
        elif kind == 'dangle':
            e = {(x, y): slot + '1', (x, y + 1): slot + '0', (x, y + 2): slot + '0'}
            e.update(gem(x - 1, y + 3, 'g', 1))
        elif kind == 'pearl':
            e = {(x, y): 'x1', (x, y + 1): 'xj', (x + 1, y + 1): 'xk'}
        elif kind == 'feather':
            e = {(x, y): slot + '1', (x, y + 1): slot + '0'}
            for k, yy in enumerate(range(y + 2, y + 9)):
                e[(x, yy)] = 'l' + ('2' if k < 2 else '1' if k < 5 else '0')
                if 3 <= k <= 5:
                    e[(x - 1, yy)] = 'l1'
        elif kind == 'tassel':
            e = {(x, y): 'g1', (x, y + 1): 'g1'}
            for yy in range(y + 2, y + 8):
                e[(x, yy)] = 'y1'
                e[(x - 1 + (yy % 2), yy)] = 'y0' if yy > y + 3 else 'y1'
        elif kind == 'cuff':
            for yy in range(y - 6, y - 1):
                e[(x - 1, yy)] = slot + ('4' if yy == y - 6 else '1')
            e[(x - 1, y - 3)] = 'n2'
        if side == 1:
            e = {(63 - a, b): (t if t[0] == 'x' else t[0] + {'4': '2', '2': '1', '1': '0', '0': '3', '3': '3'}[t[1]]) for (a, b), t in e.items()}
        px.update(e)
    return px


def _nose_ring(septum=False):
    if septum:
        return {(31, 31): 'm2', (32, 31): 'm1', (30, 30): 'm1', (33, 30): 'm0'}
    return {(34, 29): 'm4', (35, 29): 'm1', (35, 30): 'm0'}


def _lip_ring():
    return {(29, 35): 'm4', (29, 36): 'm1', (30, 36): 'm0'}


def _brow_piercing():
    return {(40, 17): 'm4', (41, 18): 'm1', (40, 19): 'm0'}


def _face_chain():
    px = earrings('stud', 'm')
    for p in K.path([(17, 30), (22, 31), (28, 31)]):
        px[p] = 'm1' if p[0] % 2 else 'm2'
    px.update(_nose_ring())
    for p in K.path([(34, 30), (40, 31), (46, 30)]):
        px[p] = 'm0' if p[0] % 2 else 'm1'
    return px


def _head_mirror():
    px = {}
    St = head_band(12, 13, 15.3)
    px.update({p: 'x9' for p in St})
    M = K.ell(32, 11.5, 4.0, 3.6)
    mp = metal(M)
    for p in K.ell(32, 11.5, 1.0, 1.0):
        mp[p] = 'x9'
    px.update(mp)
    return px


# ================================================================================================ NECK (body group)
# neck f x27.6..36.4 / m x26.4..37.6, y33..41; collarbones ~y41-43; shoulders f y43 x13..50 / m y42 x10..53;
# chest f y45..55 (bust y47..55) / m y44..56. Everything that touches the body is drawn per body (f= / m=).
def NG(g):
    x0, y0, x1, y1 = K.BODY_GEO[g]['neck']
    return x0, x1


def chain(g, drop, slot='m', w=0.0, y_top=39, beads=None):
    """a necklace hanging from the neck sides to `drop` on the chest: a 1-px line with alternating links."""
    x0, x1 = NG(g)
    xl, xr = x0 - 0.6 - w, x1 + 0.4 + w
    pts = [(int(xl), y_top), (int(xl + (32 - xl) * 0.3), int(y_top + (drop - y_top) * 0.62)), (31, drop), (32, drop),
           (int(xr - (xr - 32) * 0.3), int(y_top + (drop - y_top) * 0.62)), (int(xr), y_top)]
    L = K.path(pts[:3]) | K.path(pts[3:]) | {(31, drop), (32, drop)}
    px = {}
    for (x, y) in L:
        if beads:
            px[(x, y)] = beads[(x + y) % len(beads)]
        else:
            px[(x, y)] = slot + ('4' if (x + y) % 2 == 0 and x < 32 else '1' if (x + y) % 2 == 0 else '0')
    return px


def both(fn, *a, **k):
    return dict(f=fn('f', *a, **k), m=fn('m', *a, **k))


def _pendant(g, kind='disc'):
    drop = 48 if g == 'm' else 46
    px = chain(g, drop)
    if kind == 'disc':
        px.update(gem(31, drop + 1, 'g', 2))
    elif kind == 'cross':
        px.update({(31, y): 'm2' for y in range(drop + 1, drop + 7)})
        px.update({(32, y): 'm0' for y in range(drop + 1, drop + 7)})
        px.update({(29, drop + 3): 'm2', (30, drop + 3): 'm2', (33, drop + 3): 'm1', (34, drop + 3): 'm0'})
    elif kind == 'locket':
        L = K.ell(32, drop + 3.5, 2.6, 3.0)
        px.update(metal(L, 'a'))
        px[(31, drop + 3)] = 'a4'
    elif kind == 'amulet':
        A = K.poly([(32, drop + 0.4), (35.6, drop + 4), (32, drop + 8.6), (28.4, drop + 4)])
        px.update(metal(A, 'a'))
        px.update({(31, drop + 4): 'n2', (32, drop + 4): 'n1', (31, drop + 3): 'n4', (32, drop + 5): 'n0'})
    elif kind == 'jade':
        J = K.ell(32, drop + 3.5, 3.0, 3.0) - K.ell(32, drop + 3.5, 1.0, 1.0)
        px.update(sh(J, 'g', SPH, cuts=(0.2, 0.45, 0.75, 0.95)))
        for y in range(drop + 7, drop + 11):
            px[(32, y)] = 'y1'
            px[(31, y)] = 'y0' if y > drop + 8 else 'y1'
    elif kind == 'tooth':
        for k, x in enumerate((28, 30, 32, 34, 36)):
            yy = drop - (1 if x in (28, 36) else 0)
            px.update({(x, yy + 1): 'xf', (x, yy + 2): 'xf', (x, yy + 3): 'x6',
                       (x + 1, yy + 2): 'xh', (x + 1, yy + 3): 'xh', (x, yy + 4): 'xh'})   # dark lower-right rim
    elif kind == 'key':
        px.update({(31, drop + 1): 'a2', (32, drop + 1): 'a1', (30, drop + 2): 'a1', (33, drop + 2): 'a0', (31, drop + 3): 'a0',
                   (32, drop + 3): 'a0'})
        for y in range(drop + 4, drop + 9):
            px[(31, y)] = 'a1'
        px.update({(32, drop + 7): 'a0', (32, drop + 8): 'a1'})
    elif kind == 'whistle':
        px.update({(30, drop + 1): 'm2', (31, drop + 1): 'm4', (32, drop + 1): 'm1', (33, drop + 1): 'm1', (31, drop + 2): 'm1',
                   (32, drop + 2): 'm0', (33, drop + 2): 'm0', (30, drop + 2): 'm1', (34, drop + 1): 'm0'})
    elif kind == 'tags':
        px.update({(31, drop + 1): 'm4', (32, drop + 1): 'm2', (31, drop + 2): 'm2', (32, drop + 2): 'm1', (31, drop + 3): 'm1',
                   (32, drop + 3): 'm0', (33, drop + 2): 'm1', (34, drop + 2): 'm0', (33, drop + 3): 'm0', (34, drop + 3): 'm3'})
    elif kind == 'heart':
        px.update(K.grid('''
gg.gg
gGggg
ggggg
.ggg.
..g..
''', {'g': 'g1', 'G': 'g4'}, 30, drop + 1))
    return px


def _beads(g, slot='g', drop_add=0, big=False, alt=None):
    drop = (49 if g == 'm' else 47) + drop_add
    toks = [slot + '4', slot + '1', slot + '0'] if not alt else alt
    px = chain(g, drop, slot, w=0.6, beads=toks)
    if big:
        for (x, y) in list(px):
            if (x + y) % 3 == 0:
                px[(x + 1, y)] = toks[1]
    return px


def _pearls(g):
    px = _beads(g, alt=['x1', 'xj', 'x1', 'xk'])
    for (x, y) in list(px):                                      # dark lower rim: pearls hold on the palest skin
        if (x, y + 1) not in px:
            px[(x, y + 1)] = 'xh'
    return px


def _rosary(g):
    px = _beads(g, 'w', 2, alt=['w2', 'w0'])
    drop = (51 if g == 'm' else 49)
    for y in range(drop + 1, drop + 6):
        px[(31, y)] = 'w1' if y % 2 else 'w0'
    px.update({(31, y): 'm2' for y in range(drop + 6, drop + 11)})
    px.update({(30, drop + 8): 'm2', (32, drop + 8): 'm1'})
    return px


def _mala(g):
    px = _beads(g, 'w', 4, big=True, alt=['w2', 'w1', 'w0'])
    drop = (53 if g == 'm' else 51)
    px.update(gem(31, drop + 1, 'y', 1))
    for y in range(drop + 3, drop + 7):
        px[(31, y)] = 'y1'
        px[(32, y)] = 'y0'
    return px


def _gold_chain(g, heavy=False):
    px = chain(g, 47 if g == 'f' else 48, 'a', w=0.4)
    if heavy:
        px.update(chain(g, 51 if g == 'f' else 52, 'a', w=1.2, y_top=40))
    return px


def _lei(g):
    drop = 50 if g == 'm' else 48
    px = {}
    x0, x1 = NG(g)
    for k, (cx, cy) in enumerate(K.spline([(x0 - 2, 39), (25, drop - 3), (32, drop), (39, drop - 3), (x1 + 2, 39)], False, 3)):
        F = K.ell(cx, cy, 1.8, 1.6)
        fp = sh(F, 'l' if k % 3 else 'a', SPH, cuts=(0.25, 0.5, 0.8, 0.95))
        px.update(fp)
    return px


def _collar_band(g, slot='w', y0=35, y1=37, spikes=False, bell=False, tag=False, lace=False):
    x0, x1 = NG(g)
    B = {(x, y) for x in range(int(x0) - 1, int(x1) + 2) for y in range(y0, y1 + 1)}
    px = sh(B, slot, CYL, cuts=(0.12, 0.36, 0.7, 0.9))
    for (x, y) in B:
        if y == y0:
            px[(x, y)] = slot + ('2' if x < 32 else '1')
        if y == y1:
            px[(x, y)] = slot + '3' if x > 31 else slot + '0'
    if spikes:
        for x in range(int(x0), int(x1) + 1, 3):
            px.update({(x, y0 - 1): 'm4' if x < 32 else 'm1', (x, y0 + 1): 'm2', (x, y1 + 1): 'm0'})
    if bell:
        Bl = K.ell(32, y1 + 2.6, 2.2, 2.2)
        bp = metal(Bl, 'a')
        bp[(31, y1 + 3)] = 'x9'
        bp[(32, y1 + 3)] = 'x9'
        px.update(bp)
    if tag:
        px.update({(31, y1 + 1): 'm2', (32, y1 + 1): 'm1', (31, y1 + 2): 'm1', (32, y1 + 2): 'm0', (31, y1 + 3): 'm0', (32, y1 + 3): 'm3'})
    if lace:
        for x in range(int(x0) - 1, int(x1) + 2):
            if x % 2 == 0:
                px[(x, y1 + 1)] = slot + '1'
    return px


def _choker(g):
    px = _collar_band(g, 'x', 36, 37)
    px = {p: ('x9' if t[1] in '03' else 'xg') for p, t in px.items()}
    px.update(gem(31, 37, 'g'))
    return px


def _torc(g):
    x0, x1 = NG(g)
    T = K.stroke([(x0 - 0.6, 37.2), (x0 + 1, 40.0), (32, 41.4), (x1 - 1, 40.0), (x1 + 0.6, 37.2)], 1.0, 1.0) - {(x, y) for x in range(30, 34) for y in range(40, 43)}
    px = metal(T, 'a')
    for xx in (int(x0) - 1, int(x1)):
        px.update(sh(K.ell(xx + .5, 37.5, 1.4, 1.4), 'a', SPH))
    return px


def _scarf(g, slot='y', long_=False, tails=True):
    """a scarf wound round the neck: a soft roll, the knot on the left, tails down the chest."""
    x0, x1 = NG(g)
    sw = 2.2 if g == 'm' else 1.6
    Roll = hblob([(32, 34.0), (27, 34.0), (x0 - 2.4, 35.2), (x0 - 3.4 - sw, 38.0), (x0 - 2.4 - sw, 41.4), (27, 42.6), (32, 43.0)])
    px = sh(Roll, slot, CYL, cuts=(0.14, 0.4, 0.72, 0.9))
    for p in K.path([(int(x0) - 2, 38), (32, 39), (int(x1) + 2, 38)]):
        if p in px:
            px[p] = slot + '0'
    selout(px, Roll)
    if tails:
        y_end = 62 if long_ else 54
        T1 = K.stroke([(26.6, 41), (25.4, (41 + y_end) / 2), (25.8, y_end)], 2.4, 2.0)
        T2 = K.stroke([(28.6, 42), (29.6, (42 + y_end) / 2 + 2), (29.0, y_end - 3)], 2.2, 1.8)
        for T, b in ((T2, 0.15), (T1, 0.0)):
            tp = sh(T, slot, CYL, bias=b)
            selout(tp, T)
            px.update(tp)
        for x in range(23, 32):                                  # fringe
            for T, ye in ((T1, y_end), (T2, y_end - 3)):
                if (x, ye) in T and x % 2 == 0:
                    px[(x, ye + 1)] = slot + '0'
    return px


def _shemagh_neck(g):
    px = _scarf(g, 'c', tails=False)
    for p, t in list(px.items()):
        if (p[0] % 3 == 0 or p[1] % 3 == 0) and t[1] in '12':
            px[p] = 'a1' if (p[0] % 3 == 0 and p[1] % 3 == 0) else 'c0'
    x0, x1 = NG(g)
    Fl = K.poly([(24, 42), (40, 42), (32, 52)])                  # the folded triangle on the chest
    fp = sh(Fl, 'c', SLAB)
    selout(fp, Fl)
    for (x, y) in Fl:
        if (x + y) % 3 == 0 and fp[(x, y)][1] in '12':
            fp[(x, y)] = 'c0'
    px.update(fp)
    return px


def _neckerchief(g, sailor=False):
    """a cloth knotted at the throat, the point down the chest (cowboy / scout / sailor)."""
    x0, x1 = NG(g)
    Band = {(x, y) for x in range(int(x0) - 1, int(x1) + 2) for y in (37, 38, 39)}
    bp = sh(Band, 'y', CYL)
    Tri = K.poly([(x0 - 1.4, 39.6), (x1 + 1.4, 39.6), (32, 49.0 if g == 'm' else 47.6)])
    tp = sh(Tri, 'y', SLAB, bias=0.05)
    selout(tp, Tri)
    px = {**bp, **tp}
    Kn = K.ell(32, 40.6, 2.0, 1.6)
    px.update(sh(Kn, 'y', SPH, bias=-0.1))
    if sailor:
        for (x, y) in Tri:
            if (x, y) in K.edge(Tri) and y < 44:
                px[(x, y)] = 'u2'
    return px


def _bowtie(g, slot='y'):
    px = {}
    L = K.poly([(32, 38.4), (27.2, 36.4), (27.2, 41.4)])
    px.update(sh(L | K.mirror(L), slot, SPH, cuts=(0.14, 0.4, 0.74, 0.92)))
    px.update({(31, 38): slot + '2', (32, 38): slot + '1', (31, 39): slot + '1', (32, 39): slot + '0'})
    return px


def _tie(g, slot='y', school=False, ribbon=False):
    if ribbon:                                                   # the sailor-uniform ribbon: a soft bow, two tails
        px = _bowtie(g, slot)
        for x0_, dx in ((29, -0.3), (33, 0.3)):
            T = K.stroke([(x0_ + .5, 40), (x0_ + .5 + dx * 6, 48)], 1.3, 1.0)
            tp = sh(T, slot, CYL)
            selout(tp, T)
            px.update(tp)
        return px
    Kn = K.poly([(29.6, 37.4), (34.4, 37.4), (33.4, 40.6), (30.6, 40.6)])
    Bl = K.poly([(30.6, 40.6), (33.4, 40.6), (34.6, 55.0 if g == 'm' else 53.4), (32, 57.6 if g == 'm' else 56.0), (29.4, 55.0 if g == 'm' else 53.4)])
    px = sh(Bl, slot, CYL, cuts=(0.12, 0.38, 0.7, 0.9))
    if school:
        for (x, y) in Bl:
            if (x + y) % 4 == 0:
                px[(x, y)] = 'a1'
    selout(px, Bl)
    kp = sh(Kn, slot, SPH, bias=-0.05)
    selout(kp, Kn)
    px.update(kp)
    return px


def _bolo(g):
    px = {}
    for x, tok in ((30, 'x9'), (33, 'x9')):
        for y in range(38, 54 if g == 'm' else 52):
            px[(x, y)] = tok
        px[(x, 54 if g == 'm' else 52)] = 'm1'
    S = K.ell(31.5, 41.5, 2.6, 2.2)
    sp_ = metal(S, 'm')
    sp_[(31, 41)] = 'g4'
    sp_[(32, 41)] = 'g1'
    px.update(sp_)
    return px


def _cravat(g, jabot=False):
    S = K.blob([(32, 37.0), (28.6, 37.8), (27.6, 41.0), (28.4, 45.0 if jabot else 43.0), (31, 49.0 if jabot else 46.0), (33, 49.0 if jabot else 46.0),
                (35.6, 45.0 if jabot else 43.0), (36.4, 41.0), (35.4, 37.8)])
    px = sh(S, 'u', SPH, cuts=(0.18, 0.46, 0.78, 0.94), deep=False)
    for pts in ([(30, 39), (29, 44)], [(33, 40), (34, 45)], [(31, 42), (32, 47)]):
        for p in K.path(pts):
            if p in px:
                px[p] = 'u0'
    if jabot:
        for (x, y) in S:
            if y % 3 == 0 and (x, y) in K.edge(S):
                px[(x, y)] = 'u1'
    else:
        px.update(gem(31, 40, 'g'))
    return px


def _ruff(g, lace=False):
    x0, x1 = NG(g)
    R_ = hblob([(32, 33.4), (24, 33.6), (x0 - 6.6, 35.6), (x0 - 7.4, 38.6), (x0 - 5.0, 41.6), (26, 42.8), (32, 43.0)])
    px = {}
    for (x, y) in R_:                                            # pleated: vertical folds lit on the left of each pleat
        f = (x - 15) % 3
        px[(x, y)] = 'u' + ('2' if f == 0 else '1' if f == 1 else '0')
        if (x, y + 1) not in R_:
            px[(x, y)] = 'u0' if x < 32 else 'u3'
        if (x, y - 1) not in R_ and x < 32 and f == 0:
            px[(x, y)] = 'u4'
    if lace:
        px = {p: t for p, t in px.items() if p[1] >= 37}
        for (x, y) in list(px):
            if y >= 41 and (x + y) % 2 == 0:
                px.pop((x, y))
    return px


def _fur_collar(g, stole=False):
    x0, x1 = NG(g)
    sw = 5.0 if g == 'm' else 3.6
    S = hblob([(32, 36.0), (26, 36.2), (x0 - 4 - sw, 38.0), (x0 - 7 - sw, 41.6), (x0 - 5 - sw, 45.0), (24, 45.6), (32, 44.0)])
    if stole:
        S |= K.stroke([(x0 - 6 - sw, 42), (x0 - 7 - sw, 52), (x0 - 6 - sw, 62)], 2.6, 2.0)
    px = K.curls(sh(S, 'h', SPH, cuts=(0.12, 0.4, 0.72, 0.9)), S, 17, sp=3.0, r=1.6)
    return {p: 'u' + t[1] for p, t in px.items()}


def _feather_boa(g):
    x0, x1 = NG(g)
    S = K.stroke([(x0 - 4, 36), (x0 - 7, 42), (x0 - 5, 54), (x0 - 3, 64)], 2.6, 2.2) | K.stroke([(x1 + 4, 36), (x1 + 6, 44), (x1 + 4, 56)], 2.4, 2.0) | \
        K.stroke([(x0 - 4, 36), (32, 39), (x1 + 4, 36)], 2.2, 2.2)
    px = K.curls(sh(S, 'h', SPH), S, 29, sp=2.4, r=1.3)
    return {p: 'l' + t[1] for p, t in px.items()}


def _lanyard(g):
    px = {}
    x0, x1 = NG(g)
    for p in K.path([(int(x0), 38), (29, 46), (31, 52 if g == 'm' else 50)]) | K.path([(int(x1), 38), (34, 46), (32, 52 if g == 'm' else 50)]):
        px[p] = 'y1' if p[0] < 32 else 'y0'
    y = 53 if g == 'm' else 51
    C = {(x, yy) for x in range(28, 36) for yy in range(y, y + 6)}
    cp = {p: 'u1' for p in C}
    for (x, yy) in C:
        if (x, yy) in K.edge(C):
            cp[(x, yy)] = 'u0'
    cp.update({(29, y + 1): 'g1', (30, y + 1): 'g1', (29, y + 2): 'g1', (30, y + 2): 'g0', (32, y + 2): 'x9', (33, y + 2): 'x9', (32, y + 4): 'x9'})
    px.update(cp)
    return px


def _medal(g):
    px = {}
    y = 45 if g == 'm' else 44
    R_ = {(x, yy) for x in (19 + (g == 'f') * 3, 20 + (g == 'f') * 3, 21 + (g == 'f') * 3) for yy in range(y, y + 4)}
    rp = {p: 'y' + ('1' if p[0] % 3 else '2') for p in R_}
    for (x, yy) in R_:
        if x == min(a for a, _ in R_) + 1:
            rp[(x, yy)] = 'a1'
    px.update(rp)
    cx = min(a for a, _ in R_) + 1
    px.update(gem(cx - 1, y + 4, 'a', 2))
    return px


def _stethoscope(g):
    px = {}
    x0, x1 = NG(g)
    for p in K.path([(int(x0) - 1, 37), (int(x0) - 3, 44), (int(x0) - 2, 52)]):
        px[p] = 'x9'
    for p in K.path([(int(x1) + 1, 37), (int(x1) + 3, 44), (int(x1) + 4, 50)]):
        px[p] = 'x9'
    px.update(metal(K.ell(int(x0) - 1.5, 53.5, 1.6, 1.6)))
    px.update({(int(x1) + 4, 51): 'm1', (int(x1) + 5, 51): 'm0'})
    return px


def _satchel_strap(g, camera=False):
    """a strap across the chest from the right shoulder to the left hip (the bag itself sits at the hip)."""
    sx = 41 if g == 'f' else 43
    S = K.stroke([(sx + 3, 41.6), (32, 54), (19.6 if g == 'm' else 21.6, 66)], 1.4, 1.4)
    px = sh(S, 'w', SLAB, cuts=(0.1, 0.36, 0.7, 0.9))
    selout(px, S)
    if camera:
        C = {(x, y) for x in range(27, 37) for y in range(50, 57)}
        cp = metal(C, 'c', dirs=SLAB)
        L = K.ell(32, 53.5, 2.6, 2.6)
        for p in L:
            cp[p] = 'x9' if p[0] > 31 or p[1] > 53 else 'x3'
        for p in K.edge(L):
            cp[p] = 'm1'
        cp.update({(28, 50): 'x9', (29, 50): 'x9', (35, 51): 'x1'})
        px.update(cp)
    else:
        B = {(x, y) for x in range(14 if g == 'm' else 16, 24 if g == 'm' else 26) for y in range(63, 71)}
        bp = sh(B, 'w', SPH, cuts=(0.12, 0.38, 0.7, 0.9))
        for (x, y) in B:
            if y == 63:
                bp[(x, y)] = 'w2'
            if y == 66:
                bp[(x, y)] = 'w3'
        selout(bp, B)
        bp[(min(a for a, _ in B) + 4, 67)] = 'm2'
        px.update(bp)
    return px


def _headphones_neck(g):
    px = {}
    x0, x1 = NG(g)
    Bd = K.stroke([(x0 - 3, 40), (32, 44.6), (x1 + 3, 40)], 0.8, 0.8)
    px.update({p: 'c0' if p[1] > 43 else 'c1' for p in Bd})
    for cx in (x0 - 3.2, x1 + 3.2):
        Cu = K.ell(cx, 39.0, 3.0, 2.6)
        cp = sh(Cu, 'c', SPH)
        selout(cp, Cu)
        px.update(cp)
    return px


def _neck_port(g):
    x0, x1 = NG(g)
    px = {}
    for y in range(35, 41):
        px[(int(x1) - 2, y)] = 'm1'
        px[(int(x1) - 1, y)] = 'm0'
    px.update({(int(x1) - 2, 37): 'n2', (int(x1) - 2, 38): 'n1'})
    for p in K.path([(int(x1) - 1, 41), (int(x1) + 3, 44), (int(x1) + 6, 43)]):
        px[p] = 'x9'
    return px


def _bell(g):
    return _collar_band(g, 'y', 36, 37, bell=True)


def _gorget_collar(g):
    """a stiff high collar (vampire / high-collar coat), standing up behind the neck."""
    x0, x1 = NG(g)
    L = K.poly([(x0 - 1.0, 41.6), (x0 - 4.4, 30.0), (x0 - 7.6, 27.6), (x0 - 7.4, 38.0), (x0 - 4.6, 43.4)])
    lp = sh(L, 'k', SPH)
    for (x, y) in L:
        if (x + 1, y) not in L:
            lp[(x, y)] = 'u1'
    px = dict(lp)
    px.update(K.mirror({p: t[0] + {'4': '2', '2': '1', '1': '0', '0': '3', '3': '3'}[t[1]] for p, t in lp.items()}))
    return px


def _shell_necklace(g):
    drop = 48 if g == 'm' else 46
    px = chain(g, drop, 'y', beads=['y1', 'y0'])
    for k, x in enumerate(range(27, 38, 3)):
        px.update({(x, drop - abs(x - 32) // 3 + 1): 'xf', (x + 1, drop - abs(x - 32) // 3 + 1): 'x1', (x, drop - abs(x - 32) // 3 + 2): 'x6'})
    return px


def _talisman(g):
    """an ofuda / paper talisman strip on a cord."""
    drop = 47 if g == 'm' else 45
    px = chain(g, drop, 'y', beads=['y1', 'y0'])
    T = {(x, y) for x in (31, 32, 33) for y in range(drop + 1, drop + 10)}
    tp = {p: 'xf' if p[0] < 33 else 'x6' for p in T}
    for y in range(drop + 2, drop + 9, 2):
        tp[(32, y)] = 'x2'
    px.update(tp)
    return px


# ================================================================================================ ACCESSORIES (emblem layer)
# The contract has no separate accessory layer: body accessories ride the `emblem` layer (drawn over armor, under the
# cloak / neck / props) with kind='accessory'; F4 already draws bracers, vambraces, gun belts, bandoliers and baldrics
# as armor, so they are not repeated here. Every piece is cut from the body's own silhouette (f= / m= drawings).
_BS = {}


def BS(g):
    if g not in _BS:
        _BS[g] = K.body_shapes(g)
    return _BS[g]


def AN(g):
    return K.ANCHORS[g]


def limb_side(S, side):
    return S if side == 'L' else K.mirror(S)


def rows_in(S, y0, y1):
    return {p for p in S if y0 <= p[1] <= y1}


def wear(S, r=1):
    """the silhouette grown over the clothes."""
    return K.grow(S, r)


def belt_y(g):
    return 62 if g == 'f' else 64


def _belt(g, slot='w', buckle='m', h=2, studs=False, chain_=False, rope=False, wide=False):
    y = belt_y(g) - (1 if wide else 0)
    hh = h + (2 if wide else 0)
    B = rows_in(wear(BS(g)['torso'], 1), y, y + hh - 1)
    px = {}
    for (x, yy) in B:
        px[(x, yy)] = slot + ('2' if yy == y and x < 32 else '1' if x < 40 else '0')
        if yy == y + hh - 1:
            px[(x, yy)] = slot + ('0' if x < 32 else '3')
    xs = [x for x, _ in B]
    px[(min(xs), y)] = slot + '1'
    if rope:
        for (x, yy) in B:
            px[(x, yy)] = slot + ('2' if (x + yy) % 3 == 0 else '1' if (x + yy) % 3 == 1 else '0')
        for y2 in range(y + hh, y + hh + 9):                      # hanging knotted ends
            px[(29, y2)] = slot + ('1' if y2 % 2 else '2')
            px[(31, y2 - 1)] = slot + ('0' if y2 % 2 else '1')
        px.update({(28, y + hh + 9): slot + '0', (29, y + hh + 9): slot + '0', (30, y + hh + 8): slot + '0', (31, y + hh + 8): slot + '3'})
        return px
    if chain_:
        px = {}
        for (x, yy) in B:
            if yy == y:
                px[(x, yy)] = 'm' + ('4' if x % 2 == 0 and x < 34 else '2' if x % 2 == 0 else '0')
        for k, x in enumerate(range(min(xs) + 2, max(xs) - 1, 3)):
            sag = int(2.4 * math.sin(math.pi * (x - min(xs)) / (max(xs) - min(xs))))
            px[(x, y + 1 + sag)] = 'm1'
        return px
    bw = 3 if not wide else 4
    for x in range(31 - bw // 2 - 1, 33 + bw // 2):              # the buckle
        for yy in range(y - (1 if not wide else 0), y + hh + (0 if wide else 1)):
            edge_ = x in (31 - bw // 2 - 1, 32 + bw // 2) or yy in (y - (1 if not wide else 0), y + hh - (1 if wide else 0))
            if edge_:
                px[(x, yy)] = buckle + ('4' if x < 32 and yy <= y else '1' if x < 32 else '0')
    if studs:
        for (x, yy) in B:
            if yy == y and x % 3 == 0 and abs(x - 32) > 3:
                px[(x, yy)] = 'm4'
                px[(x, yy + 1)] = 'm0'
    return px


def _obi(g, slot='y'):
    """a wide obi sash with an obijime cord (silk)."""
    y = belt_y(g) - 4
    B = rows_in(wear(BS(g)['torso'], 1), y, y + 5)
    px = sh(B, slot, CYL, cuts=(0.12, 0.38, 0.72, 0.9))
    for (x, yy) in B:
        if yy == y:
            px[(x, yy)] = slot + ('2' if x < 34 else '1')
        if yy == y + 5:
            px[(x, yy)] = slot + '3'
    for (x, yy) in B:                                            # the obijime cord across the middle
        if yy == y + 3:
            px[(x, yy)] = 'a1' if x < 34 else 'a0'
    px.update(gem(31, y + 2, 'g'))
    return px


def _waist_sash(g, slot='y', tails=True):
    """a broad cloth sash wound round the waist, knotted on the left hip with hanging ends (desert / silk / pirate)."""
    y = belt_y(g) - 2
    B = rows_in(wear(BS(g)['torso'], 1), y, y + 3)
    px = sh(B, slot, CYL)
    for (x, yy) in B:
        if (x + yy * 2) % 5 == 0 and px[(x, yy)][1] in '12':
            px[(x, yy)] = slot + '0'
    selout(px, B)
    if tails:
        xs = min(x for x, _ in B) + 3
        T = K.stroke([(xs, y + 3), (xs - 0.6, y + 9), (xs + 0.4, y + 14)], 1.8, 1.4) | K.stroke([(xs + 3, y + 3), (xs + 3.6, y + 8), (xs + 3.0, y + 11)], 1.5, 1.2)
        tp = sh(T, slot, CYL, bias=0.1)
        selout(tp, T)
        px.update(tp)
        px.update(sh(K.ell(xs + 1.5, y + 2.5, 2.2, 1.8), slot, SPH, bias=-0.1))
    return px


def _cummerbund(g):
    y = belt_y(g) - 4
    B = rows_in(wear(BS(g)['torso'], 1), y, y + 4)
    px = {}
    for (x, yy) in B:
        px[(x, yy)] = 'y' + ('2' if (yy - y) % 2 == 0 and x < 32 else '1' if (yy - y) % 2 == 0 else '0')
    return px


def pouch_px(x0, y0, w, h, slot='w', flap=True, buckle='m'):
    P_ = {(x, y) for x in range(x0, x0 + w) for y in range(y0, y0 + h)}
    px = sh(P_, slot, SPH, cuts=(0.12, 0.38, 0.72, 0.9))
    if flap:
        for x in range(x0, x0 + w):
            px[(x, y0)] = slot + '2' if x < x0 + w - 1 else slot + '1'
            px[(x, y0 + 1)] = slot + '1' if x < x0 + w - 1 else slot + '0'
            px[(x, y0 + 2)] = slot + '3'
        if buckle:
            px[(x0 + w // 2, y0 + 2)] = buckle + '4'
    selout(px, P_)
    return px


def _belt_pouches(g, kind='pouch'):
    px = _belt(g)
    y = belt_y(g)
    T = wear(BS(g)['torso'], 1)
    xl = min(x for x, yy in T if yy == y) + 1
    xr = max(x for x, yy in T if yy == y) - 1
    if kind == 'pouch':
        px.update(pouch_px(xl - 1, y + 1, 5, 6))
    elif kind == 'pouches':
        px.update(pouch_px(xl - 1, y + 1, 5, 6))
        px.update(pouch_px(xr - 4, y + 1, 5, 5, 'w', True))
        px.update(pouch_px(36, y + 1, 4, 4, 'w', True, None))
    elif kind == 'purse':
        P_ = K.ell(xl + 1.5, y + 5.5, 2.6, 3.0)
        pp = sh(P_, 'y', SPH)
        pp.update({(xl + 1, y + 2): 'a1', (xl + 2, y + 2): 'a0'})
        px.update(pp)
        px.update({(xl + 1, y + 1): 'y0', (xl + 2, y + 1): 'y0'})
    elif kind == 'potions':
        for k, cx in enumerate((xl + 1, xl + 5, xr - 2)):
            V = K.ell(cx + .5, y + 6.0, 1.6, 2.0) | {(cx, y + 2), (cx, y + 3), (cx + 1, y + 2), (cx + 1, y + 3)}
            vp = {}
            for (x, yy) in V:
                vp[(x, yy)] = 'n' + ('2' if x <= cx and yy < y + 6 else '1' if yy < y + 7 else '0') if yy > y + 3 else 'x6'
            vp[(cx, y + 5)] = 'x1'
            vp[(cx, y + 1)] = 'w1'
            vp[(cx + 1, y + 1)] = 'w0'
            px.update(vp)
    elif kind == 'keys':
        R_ = K.ell(xl + 2.5, y + 4.5, 2.4, 2.4) - K.ell(xl + 2.5, y + 4.5, 1.4, 1.4)
        px.update({p: 'm1' if p[0] < xl + 3 else 'm0' for p in R_})
        for k, x in enumerate((xl + 1, xl + 3, xl + 5)):
            for yy in range(y + 6, y + 10 + (k % 2)):
                px[(x, yy)] = 'a1' if k != 1 else 'm2'
            px[(x + 1, y + 9 + (k % 2))] = 'a0' if k != 1 else 'm0'
    elif kind == 'tools':
        px.update(pouch_px(xl - 1, y + 1, 6, 7, 'w', False))
        for x, tk in ((xl, 'm2'), (xl + 2, 'w2'), (xl + 4, 'y1')):
            for yy in range(y - 2, y + 2):
                px[(x, yy)] = tk
        px.update(pouch_px(xr - 5, y + 1, 6, 6, 'w', False))
        px.update({(xr - 4, y - 1): 'm2', (xr - 3, y - 1): 'm2', (xr - 4, y): 'm1'})
    elif kind == 'grimoire':
        for p in K.path([(xl + 2, y + 1), (xl + 1, y + 5)]):
            px[p] = 'm1'
        Bk = {(x, yy) for x in range(xl - 2, xl + 5) for yy in range(y + 6, y + 14)}
        bp = sh(Bk, 'k', SLAB, cuts=(0.12, 0.38, 0.72, 0.9))
        for (x, yy) in Bk:
            if x == xl - 2:
                bp[(x, yy)] = 'a1'
        bp.update(gem(xl + 1, y + 9, 'g'))
        selout(bp, Bk)
        px.update(bp)
    elif kind == 'utility':
        for k, x0 in enumerate((xl - 1, xl + 5, xr - 9, xr - 4)):
            px.update(pouch_px(x0, y, 4, 5, 'q', True, 'm' if k % 2 else None))
    elif kind == 'fanny':
        P_ = K.blob([(25, y - 1), (39, y - 1), (40.4, y + 3), (37, y + 6), (27, y + 6), (23.6, y + 3)])
        pp = sh(P_, 'y', SPH, cuts=(0.12, 0.4, 0.72, 0.9))
        for p in K.path([(25, y + 1), (32, y + 2), (39, y + 1)]):
            pp[p] = 'm1'
        selout(pp, P_)
        px.update(pp)
    return px


def _gloves(g, kind='leather', side='both'):
    """gloves over the hands (and wrists / forearms for the long ones), shaded per finger rim."""
    A = AN(g)
    px = {}
    for sd in ('L', 'R'):
        if side != 'both' and sd != side:
            continue
        H_ = limb_side(BS(g)['hand'], sd)
        Ar = limb_side(BS(g)['arm'], sd)
        top = {'leather': A['wrist_y'] - 3, 'fingerless': A['wrist_y'] - 2, 'opera': A['elbow_y'] + 2, 'lace': A['wrist_y'] - 2,
               'white': A['wrist_y'] - 2, 'work': A['wrist_y'] - 4, 'wraps': A['wrist_y'] - 5, 'cyber': A['wrist_y'] - 6,
               'mittens': A['wrist_y'] - 3, 'gauntlet': A['wrist_y'] - 6}[kind]
        S = wear(H_, 0 if kind != 'mittens' else 1) | rows_in(wear(Ar, 1 if kind in ('work', 'cyber') else 0), top, 90)
        slot = {'leather': 'w', 'fingerless': 'w', 'opera': 'y', 'lace': 'u', 'white': 'u', 'work': 'c', 'wraps': 'u',
                'cyber': 'q', 'mittens': 'c', 'gauntlet': 'm'}[kind]
        gp = sh(S, slot, CYL, cuts=(0.14, 0.4, 0.72, 0.9))
        if sd == 'R':
            gp = {p: t[0] + {'4': '2', '2': '1', '1': '0', '0': '0', '3': '3'}[t[1]] for p, t in gp.items()}
        y1 = max(y for _, y in H_)
        xs = sorted({x for x, _ in H_})
        if kind in ('leather', 'white', 'cyber', 'lace', 'opera', 'work', 'gauntlet'):
            for x in ((xs[0] + 2, xs[0] + 4) if sd == 'L' else (xs[-1] - 2, xs[-1] - 4)):   # finger gaps
                for y in range(y1 - 3, y1 + 1):
                    if (x, y) in gp:
                        gp[(x, y)] = slot + '3'
        if kind == 'fingerless':
            for (x, y) in list(gp):
                if y >= y1 - 2:
                    gp.pop((x, y))
            for (x, y) in gp:
                if y == y1 - 3:
                    gp[(x, y)] = slot + '3'
        if kind in ('leather', 'work', 'gauntlet', 'white'):                       # cuff
            for (x, y) in S:
                if y in (top, top + 1):
                    gp[(x, y)] = slot + ('2' if y == top else '0')
        if kind == 'lace':
            for (x, y) in S:
                if (x + y) % 2 == 0 and y > top + 1:
                    gp[(x, y)] = 'u0'
                if y == top:
                    gp[(x, y)] = 'u1' if x % 2 else 'u2'
        if kind == 'wraps':
            for (x, y) in S:
                gp[(x, y)] = 'u' + ('2' if (y * 2 + x) % 5 == 0 else '1' if (y * 2 + x) % 5 < 3 else '0')
            for (x, y) in list(gp):
                if y >= y1 - 1:
                    gp.pop((x, y))
        if kind == 'cyber':
            for (x, y) in S:
                if (y - top) % 4 == 2:
                    gp[(x, y)] = 'q3'
            for p in K.path([(xs[len(xs) // 2], top + 1), (xs[len(xs) // 2], y1 - 2)]):
                if p in gp:
                    gp[p] = 'n2'
        if kind == 'gauntlet':
            gp = metal(S, 'm', dirs=CYL)
            for (x, y) in S:
                if (y - top) % 3 == 0:
                    gp[(x, y)] = 'm3'
        px.update(gp)
    return px


def _wrist(g, kind='watch', side='L'):
    A = AN(g)
    px = {}
    sides = ('L', 'R') if side == 'both' else (side,)
    for sd in sides:
        Ar = limb_side(BS(g)['arm'], sd)
        y = A['wrist_y'] - 2
        B = rows_in(wear(Ar, 0), y, y + (1 if kind not in ('wristband', 'shackle') else 2))
        xs = sorted({x for x, _ in B})
        if kind == 'watch':
            px.update({p: 'x9' for p in B})
            cx = xs[len(xs) // 2]
            px.update({(cx - 1, y - 1): 'm2', (cx, y - 1): 'm1', (cx + 1, y - 1): 'm0', (cx - 1, y): 'x1', (cx, y): 'xj', (cx + 1, y): 'm0',
                       (cx - 1, y + 1): 'm1', (cx, y + 1): 'm0', (cx + 1, y + 1): 'm3'})
        elif kind == 'smartwatch':
            px.update({p: 'x9' for p in B})
            cx = xs[len(xs) // 2]
            px.update({(cx - 1, y - 1): 'x9', (cx, y - 1): 'x9', (cx + 1, y - 1): 'x9', (cx - 1, y): 'n2', (cx, y): 'n1', (cx + 1, y): 'x9',
                       (cx - 1, y + 1): 'n1', (cx, y + 1): 'n0', (cx + 1, y + 1): 'x9'})
        elif kind in ('bangles', 'jade'):
            for k in range(2 if kind == 'bangles' else 1):
                for x in xs:
                    px[(x, y + k * 2)] = ('a' if kind == 'bangles' else 'g') + ('4' if x == xs[0] else '1' if x < xs[-1] else '0')
        elif kind == 'beads':
            for x in xs:
                px[(x, y)] = 'w' + ('2' if x % 2 else '0')
        elif kind == 'wristband':
            px.update({p: 'y' + ('2' if p[0] == xs[0] else '1' if p[0] < xs[-1] else '0') for p in B})
        elif kind == 'shackle':
            px.update(metal(B, 'm', dirs=CYL))
            for k, yy in enumerate(range(y + 3, y + 9)):
                px[(xs[len(xs) // 2] + (k % 2), yy)] = 'm1' if k % 2 else 'm2'
        elif kind == 'spiked':
            px.update({p: 'w' + ('1' if p[0] < xs[-1] else '0') for p in B})
            for x in xs[::2]:
                px[(x, y - 1)] = 'm4'
    return px


def _armband(g, kind='band', side='L'):
    """a band round the upper arm: mourning band, police / red-cross brassard, a viking arm ring."""
    A = AN(g)
    Ar = limb_side(BS(g)['arm'], side)
    y = A['elbow_y'] - 8
    B = rows_in(wear(Ar, 1), y, y + (3 if kind != 'ring' else 1))
    xs = sorted({x for x, _ in B})
    if kind == 'ring':
        return metal(B, 'a', dirs=CYL)
    px = sh(B, 'y' if kind != 'cross' else 'u', CYL)
    if kind == 'cross':
        cx = xs[len(xs) // 2]
        px.update({(cx, y + 1): 'x2', (cx, y + 2): 'x2', (cx - 1, y + 1): 'x2', (cx + 1, y + 1): 'x2', (cx, y): 'x2'})
    return px


def _badge(g, kind='police'):
    """a badge on the left breast (screen right)."""
    A = AN(g)
    cx, cy = (40, 48) if g == 'm' else (39, 46)
    px = {}
    if kind == 'police':
        S = K.poly([(cx - 2.6, cy - 2.4), (cx + .5, cy - 3.4), (cx + 3.6, cy - 2.4), (cx + 3.0, cy + 1.6), (cx + .5, cy + 3.6), (cx - 2.0, cy + 1.6)])
        px = metal(S, 'a')
        px[(cx, cy)] = 'g1'
    elif kind == 'star':
        S = set()
        for k in range(5):
            a = -math.pi / 2 + k * 2 * math.pi / 5
            S |= K.stroke([(cx + .5, cy + .5), (cx + .5 + 3.6 * math.cos(a), cy + .5 + 3.6 * math.sin(a))], 0.9, 0.5)
        px = metal(S, 'a')
        px[(cx, cy)] = 'a4'
    elif kind == 'name':
        S = {(x, y) for x in range(cx - 3, cx + 4) for y in range(cy - 1, cy + 2)}
        px = {p: 'x1' for p in S}
        for x in range(cx - 2, cx + 3):
            px[(x, cy)] = 'x9' if x % 2 else 'xk'
        for p in S:
            if p[1] == cy - 1:
                px[p] = 'g1'
    elif kind == 'pin':
        S = K.ell(cx + .5, cy + .5, 2.0, 2.0)
        px = sh(S, 'g', SPH)
        px[(cx - 1, cy - 1)] = 'g4'
    elif kind == 'brooch':
        S = K.ell(cx + .5, cy + .5, 2.4, 2.8)
        px = metal(S, 'a')
        px.update(gem(cx, cy, 'g'))
    elif kind == 'corsage':
        for k, (dx, dy) in enumerate(((0, 0), (2, 1), (-1, 2))):
            px.update(sh(K.ell(cx + dx + .5, cy + dy + .5, 1.8, 1.6), 'l', SPH, cuts=(0.25, 0.5, 0.8, 0.95)))
        px.update({(cx - 2, cy + 3): 'w1', (cx - 3, cy + 4): 'w0'})
    elif kind == 'crest':
        S = K.poly([(cx - 3, cy - 3), (cx + 4, cy - 3), (cx + 4, cy + 1), (cx + .5, cy + 4.6), (cx - 3, cy + 1)])
        px = sh(S, 'y', SLAB)
        for p in K.edge(S):
            px[p] = 'a1'
        px[(cx, cy)] = 'a4'
    elif kind == 'rank':
        for k in range(3):
            for x in range(cx - 2, cx + 3):
                px[(x, cy - 2 + k * 2 - abs(x - cx) // 2)] = 'a1' if x < cx + 1 else 'a0'
    elif kind == 'buttons':
        for k, (dx, dy, sl) in enumerate(((0, 0, 'g'), (3, 1, 'y'), (1, 3, 'l'))):
            px.update(sh(K.ell(cx + dx + .5, cy + dy + .5, 1.3, 1.3), sl, SPH))
    return px


def _sash(g, slot='y', royal=True):
    """a sash worn over the right shoulder to the left hip."""
    sx = 41 if g == 'f' else 44
    S = K.stroke([(sx + 2, 41.4), (32, 55), (20.6 if g == 'm' else 22.0, 66)], 2.8, 2.8)
    S &= wear(BS(g)['torso'], 2) | wear(limb_side(BS(g)['arm'], 'R'), 1)
    px = sh(S, slot, SLAB, cuts=(0.1, 0.34, 0.7, 0.9))
    for (x, y) in S:
        if (x - 1, y + 1) not in S or (x + 1, y - 1) not in S:
            px[(x, y)] = 'a1' if royal else slot + '0'
    if royal:
        px.update(gem(20 if g == 'm' else 22, 62, 'a', 2))
    return px


def _cyber_arm(g, side='L', bare=False):
    """a cybernetic arm: plated metal over the arm and hand, joint rings, glowing seams."""
    A = AN(g)
    Ar = limb_side(BS(g)['arm'], side)
    H_ = limb_side(BS(g)['hand'], side)
    S = Ar | H_
    px = metal(S, 'm', dirs=CYL)
    for (x, y) in S:
        if y in (A['elbow_y'] - 1, A['elbow_y'], A['wrist_y']):
            px[(x, y)] = 'q3'
        if y == A['elbow_y'] + 1 or y == A['wrist_y'] + 1:
            px[(x, y)] = 'q1'
    xs = sorted({x for x, _ in Ar})
    mid = {y: sorted(x for x, yy in Ar if yy == y) for y in range(A['shoulder_y'] + 3, A['wrist_y'])}
    for y, xx in mid.items():                                     # a glowing seam down the forearm / upper arm
        if xx and y % 1 == 0 and y not in (A['elbow_y'] - 1, A['elbow_y'], A['elbow_y'] + 1):
            x = xx[len(xx) // 2]
            px[(x, y)] = 'n2' if y % 3 else 'n4'
    y1 = max(y for _, y in H_)
    hx = sorted({x for x, _ in H_})
    for x in (hx[0] + 2, hx[0] + 4) if side == 'L' else (hx[-1] - 2, hx[-1] - 4):
        for y in range(y1 - 3, y1 + 1):
            if (x, y) in px:
                px[(x, y)] = 'm3'
    if side == 'R':
        px = {p: t[0] + {'4': '2', '2': '1', '1': '1', '0': '0', '3': '3'}[t[1]] if t[0] == 'm' else t for p, t in px.items()}
    return px


def _cyber_legs(g):
    A = AN(g)
    px = {}
    for sd in ('L', 'R'):
        L = rows_in(limb_side(BS(g)['leg'], sd), A['knee_y'] - 1, 88) | limb_side(BS(g)['foot'], sd)
        lp = metal(L, 'm', dirs=CYL)
        for (x, y) in L:
            if y in (A['knee_y'], A['knee_y'] + 1, 88):
                lp[(x, y)] = 'q3' if y != A['knee_y'] + 1 else 'q1'
        xs = sorted({x for x, _ in L if x})
        for y in range(A['knee_y'] + 3, 87):
            xx = sorted(x for x, yy in L if yy == y)
            if xx:
                lp[(xx[len(xx) // 2], y)] = 'n2' if y % 3 else 'n4'
        if sd == 'R':
            lp = {p: t[0] + {'4': '2', '2': '1', '1': '1', '0': '0', '3': '3'}[t[1]] if t[0] == 'm' else t for p, t in lp.items()}
        px.update(lp)
    return px


def _hook_hand(g, side='L'):
    A = AN(g)
    H_ = limb_side(BS(g)['hand'], side)
    xs = sorted({x for x, _ in H_})
    y0 = min(y for _, y in H_)
    cx = (xs[0] + xs[-1]) / 2
    Cf = K.poly([(xs[0] - 1, y0 - 2), (xs[-1] + 2, y0 - 2), (xs[-1] + 1.4, y0 + 9.6), (xs[0] - 0.4, y0 + 9.6)])
    px = sh(Cf, 'w', CYL, cuts=(0.12, 0.38, 0.72, 0.9))
    for (x, y) in Cf:
        if y in (y0 - 2, y0 + 8):
            px[(x, y)] = 'm1' if x < cx else 'm0'
    Hk = K.stroke([(cx + .5, y0 + 9.6), (cx + .5, y0 + 13), (cx - 2.4, y0 + 15.4), (cx - 4.0, y0 + 13.4)], 0.8, 0.6)
    px.update(metal(Hk))
    return px


def _chest_port(g):
    cx, cy = (32, 50) if g == 'm' else (32, 46)
    R_ = K.ell(cx, cy, 3.0, 3.0)
    px = metal(R_)
    for p in K.ell(cx, cy, 1.6, 1.6):
        px[p] = 'n2' if p[0] < cx and p[1] < cy else 'n1'
    px[(cx - 1, cy - 1)] = 'n4'
    for p in K.path([(cx + 3, cy), (cx + 7, cy + 3), (cx + 8, cy + 8)]) | K.path([(cx - 3, cy), (cx - 7, cy + 2)]):
        px[p] = 'n0'
    return px


def _arm_circuits(g):
    A = AN(g)
    px = {}
    for sd in ('L', 'R'):
        Ar = limb_side(BS(g)['arm'], sd)
        for y in range(A['shoulder_y'] + 4, A['wrist_y'] - 1):
            xx = sorted(x for x, yy in Ar if yy == y)
            if not xx:
                continue
            x = xx[len(xx) // 3] if sd == 'L' else xx[2 * len(xx) // 3]
            px[(x, y)] = 'n1' if y % 5 else 'n4'
            if y % 7 == 0:
                px[(x + (1 if sd == 'L' else -1), y)] = 'n1'
                px[(x + (2 if sd == 'L' else -2), y)] = 'n0'
    return px


def _rings(g, signet=False):
    px = {}
    for sd in ('L',) if signet else ('L', 'R'):
        H_ = limb_side(BS(g)['hand'], sd)
        y1 = max(y for _, y in H_)
        xs = sorted({x for x, _ in H_})
        for x in (xs[0] + 1, xs[0] + 3) if sd == 'L' else (xs[-1] - 1,):
            px[(x, y1 - 3)] = 'a4' if not signet else 'a1'
            if signet:
                px[(x + 1, y1 - 3)] = 'g1'
    return px


def _shoulder_holster(g):
    px = {}
    sx0, sx1 = (17, 46) if g == 'f' else (15, 48)
    for p in K.path([(sx0 + 2, 43), (sx0 + 3, 52), (sx0 + 4, 56)]) | K.path([(sx1 - 2, 43), (sx1 - 3, 52), (sx1 - 4, 56)]):
        px[p] = 'w0'
    for p in K.path([(sx0 + 4, 55), (32, 54), (sx1 - 4, 55)]):
        px[p] = 'w1'
    G_ = {(x, y) for x in range(sx1 - 6, sx1 - 2) for y in range(51, 59)}
    gp = sh(G_, 'w', CYL)
    gp.update({(sx1 - 5, 50): 'x9', (sx1 - 4, 50): 'x9', (sx1 - 5, 49): 'xg'})
    px.update(gp)
    return px


def _handbag(g, kind='handbag'):
    A = AN(g)
    gx, gy = A['grip_l']
    if kind == 'handbag':                                        # hangs from the forearm crook
        B = K.blob([(gx - 4, gy - 9), (gx + 3, gy - 9), (gx + 3.6, gy - 3), (gx - 4.6, gy - 3)])
        px = sh(B, 'y', SPH, cuts=(0.12, 0.38, 0.72, 0.9))
        for (x, y) in B:
            if y == gy - 9:
                px[(x, y)] = 'y2'
        selout(px, B)
        for p in K.path([(gx - 3, gy - 9), (gx - 1, gy - 13), (gx + 1, gy - 13), (gx + 2, gy - 9)]):
            px[p] = 'y0'
        px[(gx - 1, gy - 7)] = 'a4'
        return px
    B = {(x, y) for x in range(gx - 4, gx + 4) for y in range(gy - 2, gy + 8)}       # tote: hangs from the shoulder
    px = sh(B, 'u', CYL, cuts=(0.14, 0.4, 0.72, 0.9))
    selout(px, B)
    for p in K.path([(gx - 3, gy - 2), (gx - 1, 50), (gx + 1, 44)]) | K.path([(gx + 2, gy - 2), (gx + 3, 52), (gx + 3, 44)]):
        px.setdefault(p, 'u0')
    return px


def _anklet(g, bells=False):
    px = {}
    for sd in ('L', 'R'):
        L = limb_side(BS(g)['leg'], sd)
        B = rows_in(wear(L, 0), 86, 86)
        for (x, y) in B:
            px[(x, y)] = 'a' + ('4' if x % 2 else '1')
            if bells and x % 3 == 0:
                px[(x, y + 1)] = 'a2'
    return px


def _arm_wraps(g):
    """cloth wrappings round both forearms and hands (fighter / mummy)."""
    return _gloves(g, 'wraps')
# ================================================================================================ BACK: wings and tails
# wholly behind the body (back layer, body group). One drawing fits both bodies.
def _wings(kind='feather'):
    px = {}
    if kind == 'feather':
        Wg = K.blob([(26, 46), (20, 38), (12, 30), (4.4, 28.6), (2.0, 34), (3.6, 44), (6.6, 54), (10.6, 62), (15.6, 64), (20, 58), (25, 52)])
        wp = sh(Wg, 'u', SPH, cuts=(0.16, 0.42, 0.74, 0.92))
        for k in range(5):                                       # rows of feathers: scalloped edges, each lit on top
            cyl = 36 + k * 6
            for x in range(2, 27):
                y = int(cyl + (26 - x) * 0.18 + 1.4 * math.sin(x * 1.3))
                if (x, y) in wp and (x, y + 1) in wp:
                    wp[(x, y)] = 'u0'
                    if (x, y - 1) in wp:
                        wp[(x, y - 1)] = 'u2' if wp[(x, y - 1)][1] in '1' else wp[(x, y - 1)]
        for p in K.path([(4, 30), (3, 40), (6, 52), (11, 62)]):  # primaries
            if p in wp:
                wp[p] = 'u3'
        selout(wp, Wg)
        px.update(wp)
    elif kind == 'bat':
        bones = [((25, 46), (14, 30)), ((14, 30), (3, 26)), ((14, 30), (4, 40)), ((14, 30), (8, 52)), ((14, 30), (16, 58))]
        Mem = K.poly([(25, 46), (14, 30), (3, 26), (5.6, 33), (4, 40), (7.6, 44.6), (8, 52), (12.4, 53), (16, 58), (21, 54)])
        mp = sh(Mem, 'k', SPH, cuts=(0.12, 0.38, 0.72, 0.9))
        for (a, b) in bones:
            for p in K.line(a[0], a[1], b[0], b[1]):
                mp[p] = 'k2' if p[1] < 40 else 'k1'
        mp.update({(14, 29): 'k4', (13, 29): 'k2', (14, 28): 'k2', (13, 28): 'xf'})
        selout(mp, Mem)
        px.update(mp)
    elif kind == 'fairy':
        root = (25.0, 44.0)
        for (cx, cy, rx, ry, rot, veins) in ((13, 33, 11.6, 5.0, 0.75, ((14, 34), (7, 27), (4, 30))),
                                             (16, 52, 7.6, 3.6, -0.55, ((16, 52), (11, 56)))):
            E = {(x, y) for y in range(int(cy - 12), int(cy + 12)) for x in range(int(cx - 12), int(cx + 12))
                 if (((x + .5 - cx) * math.cos(rot) + (y + .5 - cy) * math.sin(rot)) / rx) ** 2 +
                 ((-(x + .5 - cx) * math.sin(rot) + (y + .5 - cy) * math.cos(rot)) / ry) ** 2 <= 1}
            far = max(math.hypot(x - root[0], y - root[1]) for (x, y) in E)
            near = min(math.hypot(x - root[0], y - root[1]) for (x, y) in E)
            for (x, y) in E:                                     # soft radial ramp: lit near the body, deeper out
                t = (math.hypot(x - root[0], y - root[1]) - near) / (far - near)
                px[(x, y)] = 'n1' if t < 0.42 else 'n0'
            for (vx, vy) in veins:                               # veins fan out from the wing root
                for p in K.path([(int(cx + (root[0] - cx) * 0.8), int(cy + (root[1] - cy) * 0.8)),
                                 (int((cx + vx) / 2), int((cy + vy) / 2) - 1), (vx, vy)]):
                    if p in E and p not in K.edge(E):
                        px[p] = 'n2'
            for p in K.edge(E):
                px[p] = 'n2' if p[1] < cy else 'n1'
        px.update({(10, 30): 'n4', (11, 30): 'n4', (13, 51): 'n4'})
    elif kind == 'mech':
        for k, (x0, y0, x1, y1) in enumerate(((24, 44, 6, 30), (24, 47, 4, 40), (24, 50, 6, 50), (24, 53, 10, 60))):
            P_ = K.stroke([(x0, y0), (x1, y1)], 2.0, 1.6, smooth=False)
            pp = metal(P_, 'm', dirs=SLAB)
            for p in K.path([(x1 + 1, y1), (x1 + 4, y1 + 1)]):
                pp[p] = 'n2'
            px.update(pp)
        J = K.ell(25, 47, 3.0, 4.0)
        px.update(metal(J, 'q'))
        for y in range(44, 50):
            px[(25, y)] = 'n1'
    elif kind == 'dragon':                                       # raised high so the membrane clears the arm
        sho, wrist = (24, 42), (13, 14)
        tips = [(3, 18), (1.6, 30), (3.6, 42)]
        Mem = K.poly([sho, wrist] + tips + [(14, 48), (22, 47)])
        for (A, B) in zip(tips, tips[1:] + [(14, 48)]):          # scallop: a concave arc between each pair of fingers
            mx, my = (A[0] + B[0]) / 2, (A[1] + B[1]) / 2
            ox, oy = mx - wrist[0], my - wrist[1]
            ol = math.hypot(ox, oy)
            R = math.hypot(B[0] - A[0], B[1] - A[1]) / 2 * 1.2
            c = (mx + ox / ol * R * 0.8, my + oy / ol * R * 0.8)
            Mem -= {p for p in Mem if math.hypot(p[0] + .5 - c[0], p[1] + .5 - c[1]) < R}
        mp = sh(Mem, 'w', SPH, cuts=(0.12, 0.38, 0.72, 0.9))
        selout(mp, Mem)
        for t in tips[1:]:                                       # finger bones, lit one tone up
            for p in K.line(wrist[0], wrist[1], int(t[0]), int(t[1])):
                mp[p] = 'w2'
        for p in K.line(sho[0], sho[1], wrist[0], wrist[1]) | K.line(wrist[0], wrist[1], 3, 18):   # arm and leading finger
            mp[p] = 'w4' if p[1] < 24 else 'w2'
        mp.update({(12, 12): 'xf', (11, 11): 'xf', (12, 11): 'x6', (13, 13): 'w4',   # thumb claw at the wrist
                   (2, 30): 'x6', (3, 42): 'x6'})
        px.update(mp)
    out = dict(px)
    out.update(K.mirror({p: (t if t[0] in 'xn' else t[0] + {'4': '2', '2': '1', '1': '0', '0': '3', '3': '3'}[t[1]]) for p, t in px.items()}))
    return out


def _tail(kind='cat'):
    """drawn at the right hip, behind the body: the root hides behind the leg, the tail swings out below the hand and
    rises clear of the arm (>= 3 px gap on the average bodies), so it reads from its outline alone."""
    if kind == 'cat':                                            # a long S that rises beside the arm, tip curled in
        pts, r0, r1, slot = [(33, 70), (41, 82), (49, 90), (56, 89), (59.6, 80), (59.4, 68), (58.6, 59), (56.4, 54.6)], 2.4, 2.0, 'h'
    elif kind == 'fox':
        pts, r0, r1, slot = [(33, 70), (42, 80), (51, 87), (57, 82), (58.4, 70), (57, 58)], 2.6, 4.6, 'h'
    elif kind == 'wolf':                                         # hangs low and out, away from the leg
        pts, r0, r1, slot = [(33, 68), (40, 76), (47, 81), (54, 85), (61, 88.6)], 2.4, 2.0, 'h'
    elif kind == 'demon':
        pts, r0, r1, slot = [(33, 70), (41, 82), (49, 90), (56, 89), (59.6, 80), (59.4, 68), (59, 61)], 1.8, 1.2, 'k'
    else:   # dragon / lizard: thick at the root, sweeps out and up beside the leg
        pts, r0, r1, slot = [(33, 66), (42, 80), (50, 89), (56, 88), (59.4, 79), (59.6, 68)], 4.6, 1.0, 'w'
    S = K.stroke(pts, r0, r1)
    if kind == 'wolf':                                           # a long bushy plume, fullest past the hand, angled out
        a = math.atan2(3.0, 9.0)
        S |= {(x, y) for y in range(74, 95) for x in range(40, 63)
              if (((x + .5 - 54.4) * math.cos(a) + (y + .5 - 83.6) * math.sin(a)) / 8.6) ** 2 +
              ((-(x + .5 - 54.4) * math.sin(a) + (y + .5 - 83.6) * math.cos(a)) / 4.4) ** 2 <= 1}
    S = {p for p in S if 1 <= p[0] <= 62 and 1 <= p[1] <= 94}
    px = sh(S, slot, CYL, cuts=(0.14, 0.4, 0.72, 0.9))
    if kind in ('fox', 'wolf'):
        px = K.curls(px, S, 5 if kind == 'fox' else 9, sp=3.0, r=1.6)
        tip = {p for p in S if math.hypot(p[0] - pts[-1][0], p[1] - pts[-1][1]) < 4.2}
        for p in tip:
            if kind == 'fox':
                px[p] = 'x1' if px[p][1] in '24' else 'xf'
            elif px[p][1] in '12':                               # wolf: a darker tip
                px[p] = slot + '0'
    if kind == 'demon':
        Sp = K.poly([(59.2, 62.4), (55.2, 58.4), (56.0, 56.6), (59.0, 52.0), (62.0, 56.6), (62.8, 58.4)])
        sp_px = sh(Sp, 'k', SPH, cuts=(0.12, 0.38, 0.72, 0.9))
        selout(sp_px, Sp)
        sp_px[(58, 55)] = 'k4'
        px.update(sp_px)
        S |= Sp
    if kind == 'dragon':
        line = K.spline(pts, False, 8)
        n = len(line)
        for i in range(n - 1):                                   # scale bands across the tail, lit on the upper side
            if i % 5:
                continue
            (x0, y0), (x1, y1) = line[i], line[i + 1]
            dx, dy = x1 - x0, y1 - y0
            d = math.hypot(dx, dy) or 1
            nx, ny = -dy / d, dx / d                             # normal
            r = r0 + (r1 - r0) * i / n
            for t in range(-int(r), int(r) + 1):
                p = (int(x0 + nx * t), int(y0 + ny * t))
                if p in px and px[p][1] in '12':
                    px[p] = slot + '0'
    selout(px, S)
    if kind == 'dragon':                                         # dorsal ridge: plates on the convex (outer) side,
        for i in range(4, n - 10, 5):                            # drawn after the rim so they stay lit
            (x0, y0), (x1, y1) = line[i], line[i + 1]
            dx, dy = x1 - x0, y1 - y0
            d = math.hypot(dx, dy) or 1
            tx, ty = dx / d, dy / d
            nx, ny = ty, -tx
            if nx * (x0 - 50) + ny * (y0 - 76) < 0:              # point away from the curve's centre
                nx, ny = -nx, -ny
            r = r0 + (r1 - r0) * i / n
            P = K.poly([(x0 + nx * (r - .6) - tx * 1.6, y0 + ny * (r - .6) - ty * 1.6),
                        (x0 + nx * (r + 2.4), y0 + ny * (r + 2.4)),
                        (x0 + nx * (r - .6) + tx * 1.6, y0 + ny * (r - .6) + ty * 1.6)])
            for (x, y) in P:
                if 1 <= x <= 62 and (x, y) not in S:
                    px[(x, y)] = slot + '2'
            tip = (int(x0 + nx * (r + 1.9)), int(y0 + ny * (r + 1.9)))
            if tip in px and tip not in S:
                px[tip] = slot + '4'
    return px


# --- more men's wear (balances the gendered pieces) ------------------------------------------------------------------------
def _homburg(porkpie=False):
    if porkpie:
        left = [(32, 6.2), (22.0, 6.2), (21.4, 9), (21.0, 13.0), (32, 13.2)]
        S, px = hat(left, 13.0, 19.6, 1.6, smooth=False, band_rows=(2, 1), curl=0.5, crease=None)
        for (x, y) in hpoly(left):
            if y == 6:
                px[(x, y)] = 'c3' if 23 <= x <= 40 else px.get((x, y), 'c1')
        return px
    left = [(32, 4.6), (29, 3.6), (24, 3.8), (21.6, 5.6), (20.4, 9), (20.0, 13.2), (32, 13.4)]
    S, px = hat(left, 13.0, 20.6, 1.8, curl=1.0, crease=[(32, 4), (32, 8)])
    return px


def _biretta(zucchetto=False):
    if zucchetto:
        S = hblob([(32, 7.4), (27.4, 7.6), (24.6, 9.0), (24.4, 10.4), (32, 10.6)])
        px = sh(S, 'y', SPH)
        px.update({(31, 7): 'y2', (32, 7): 'y1'})
        return px
    S = hpoly([(32, 4.6), (21.4, 4.6), (20.4, 13.2), (32, 13.4)])
    px = sh(S, 'c', CYL)
    for (x, y) in S:                                             # three ridges (horns)
        if x in (24, 32, 40) and y < 9:
            px[(x, y)] = 'c2'
        if x in (25, 33, 41) and y < 9:
            px[(x, y)] = 'c3'
    for x in (24, 32, 40):
        px[(x, 3)] = 'c1'
        px[(x, 2)] = 'c2'
    selout(px, S)
    P_ = K.ell(32, 2.6, 2.2, 1.8)
    px.update(sh(P_, 'y', SPH))
    return px


def _nemes():
    """the striped nemes headcloth of a pharaoh, the lappets falling to the chest, a gold uraeus on the brow."""
    S = hblob([(32, 6.0), (25, 6.2), (19.4, 8.6), (16.6, 13.6), (15.2, 20), (14.6, 26), (13.0, 34), (14.4, 44), (19.4, 46.6), (19.6, 36),
               (20.6, 26), (21.0, 17), (24, 14.4), (32, 13.8)])
    px = sh(S, 'c', SPH, cuts=(0.14, 0.4, 0.72, 0.9))
    for (x, y) in S:                                             # stripes
        if (y + (0 if y < 20 else x // 6)) % 3 == 0 and px[(x, y)][1] in '124':
            px[(x, y)] = 'a' + ('1' if px[(x, y)][1] != '1' else '0')
    selout(px, S)
    B = head_band(13, 14, 15.0) & S
    px.update(metal(B, 'm', dirs=CYL))
    px.update({(31, 10): 'm4', (32, 10): 'm1', (31, 11): 'm1', (32, 11): 'm0', (31, 12): 'g1', (32, 12): 'g0', (31, 9): 'm2'})
    return px


def _shako(bearskin=False):
    if bearskin:
        S = hblob([(32, 0.4), (25, 0.6), (20.4, 3.4), (18.4, 9), (18.0, 16), (19.4, 18.4), (32, 18.0)])
        px = K.curls(sh(S, 'h', SPH, cuts=(0.12, 0.38, 0.72, 0.9)), S, 13, sp=2.8, r=1.5)
        px = {p: 'c' + t[1] for p, t in px.items()}
        for y in range(19, 36):                                  # chin strap
            px[(20 + (y > 28), y)] = 'm1'
            px[(43 - (y > 28), y)] = 'm0'
        return px
    S = hpoly([(32, 1.6), (21.0, 1.6), (22.4, 13.4), (32, 13.6)])
    px = sh(S, 'c', CYL, cuts=(0.12, 0.36, 0.7, 0.9))
    selout(px, S)
    for (x, y) in S:
        if y in (2, 3):
            px[(x, y)] = 'a1' if x < 34 else 'a0'
    Vs, vp = visor(13.8, 10.0, 2.2)
    for p in Vs:
        vp[p] = 'x9' if (p[0], p[1] + 1) in Vs else 'x5'
    px.update(vp)
    px.update(gem(31, 7, 'm', 2))
    Pl = K.ell(32, 0.8, 1.8, 1.6)
    px.update({p: t for p, t in sh(Pl, 'y', SPH).items() if p[1] >= 0})
    return px


def _pince_nez():
    px = {}
    for cx in (25.5, 38.5):
        R_ = K.ell(cx, 23.0, 3.0, 2.6)
        for p in R_ - K.shrink(R_, 1):
            px[p] = 'm2' if p[1] < 22 else 'm1' if p[0] < cx else 'm0'
        px[(int(cx) - 1, 22)] = 'x1'
    for x in range(29, 35):
        px[(x, 23 - (1 if 30 <= x <= 33 else 0))] = 'm1'
    for p in K.path([(41, 24), (43, 29), (42, 34)]):
        px[p] = 'x9'
    return px


def _suspenders(g):
    px = {}
    sx0, sx1 = (21, 42) if g == 'f' else (20, 43)
    y1 = belt_y(g) + 1
    for x0, x1 in ((sx0 + 1, 27), (sx1 - 1, 36)):
        for p in K.path([(x0, 42), ((x0 + x1) // 2, 52), (x1, y1)]):
            px[p] = 'y1' if x0 < 32 else 'y0'
            px[(p[0] + (1 if x0 < 32 else -1), p[1])] = 'y0' if x0 < 32 else 'y3'
        px[(x1, y1)] = 'm4'
        px[(x1, y1 - 1)] = 'm1'
    return px


def _pocket_watch(g):
    px = {}
    y = belt_y(g) - 3
    for p in K.path([(28, y), (31, y + 2), (35, y + 1), (38, y - 1)]):
        px[p] = 'a1' if p[0] % 2 else 'a4'
    W_ = K.ell(38.5, y + 1.5, 2.2, 2.2)
    wp = metal(W_, 'a')
    wp[(38, y + 1)] = 'x1'
    px.update(wp)
    return px


def _sleeve_garters(g):
    A = AN(g)
    px = {}
    for sd in ('L', 'R'):
        Ar = limb_side(BS(g)['arm'], sd)
        B = rows_in(wear(Ar, 1), A['elbow_y'] - 6, A['elbow_y'] - 5)
        px.update({p: 'y' + ('2' if p[1] == A['elbow_y'] - 6 else '0') for p in B})
    return px


def _sporran(g):
    px = _belt(g)
    y = belt_y(g) + 2
    S = K.blob([(28.6, y), (35.4, y), (36.4, y + 6), (34.4, y + 10), (29.6, y + 10), (27.6, y + 6)])
    sp_ = K.curls(sh(S, 'h', SPH), S, 31, sp=2.6, r=1.4)
    sp_ = {p: 'w' + t[1] for p, t in sp_.items()}
    Fl = {(x, yy) for x in range(29, 35) for yy in range(y, y + 3)}
    sp_.update(metal(Fl, 'm', dirs=SLAB))
    for x in (30, 33):
        for yy in range(y + 4, y + 10):
            sp_[(x, yy)] = 'x9' if yy < y + 9 else 'xf'
    px.update(sp_)
    return px


# ================================================================================================ registry: headwear
HW = 'headwear'
R(HW, 'fedora', _fedora(), ['noir', 'manor', 'frontier', 'modern'], ['fedora', 'trilby', 'felt', 'brim'], ['detective', 'gangster', 'reporter'], clip=12, dy=2)
R(HW, 'tophat', _tophat(), ['manor', 'noir'], ['top hat', 'silk', 'stovepipe'], ['magician', 'gentleman'], clip=12, dy=2)
R(HW, 'bowler', _bowler(), ['manor', 'noir'], ['derby', 'round'], ['clerk', 'banker'], clip=12, dy=2)
R(HW, 'cowboy', _cowboy(), ['frontier', 'desert'], ['cowboy', 'stetson', 'ten-gallon'], ['rancher', 'gunslinger', 'sheriff', 'outlaw'], clip=12, dy=2)
R(HW, 'boater', _boater(), ['manor', 'noir', 'sea'], ['skimmer'], ['gentleman', 'gondolier'], clip=11, dy=2)
R(HW, 'sunhat', _sunhat(), ['manor', 'frontier', 'modern', 'sea'], ['wide brim', 'summer', 'beach'], ['lady', 'gardener'], g='f', clip=11, dy=2)
R(HW, 'bucket_hat', _bucket_hat(), ['modern', 'school'], ['fishing', 'festival'], ['fisher', 'student'], clip=12, dy=1)
R(HW, 'tricorn', _tricorn(), ['manor', 'sea'], ['tricorne', 'pirate', 'cocked'], ['captain', 'pirate', 'admiral'], clip=11, dy=1)
R(HW, 'conical', _conical(), ['silk'], ['dou li', 'non la', 'rice hat', 'kasa', 'bamboo'], ['farmer', 'wanderer', 'ronin'], clip=12)
R(HW, 'douli_tassel', _conical(True), ['silk'], ['douli', 'tassel', 'bamboo hat', 'wuxia'], ['swordsman', 'wanderer', 'xia'], clip=12)
R(HW, 'sombrero', _sombrero(), ['frontier', 'desert'], ['sombrero', 'straw', 'wide brim'], ['vaquero', 'mariachi'], clip=12, dy=2)
R(HW, 'wizard_hat', _wizard_hat(), ['castle', 'occult'], ['wizard', 'pointed', 'starry'], ['wizard', 'mage', 'sorcerer'], clip=12, dy=1)
R(HW, 'witch_hat', _wizard_hat(True), ['occult', 'castle', 'manor'], ['witch', 'pointed', 'hat', 'crooked'], ['witch', 'hag'], g='f', clip=12, dy=1)
R(HW, 'mitre', _mitre(), ['castle', 'manor'], ['bishop', 'pope'], ['bishop', 'cleric'], g='m', clip=12, dy=2)
R(HW, 'baseball_cap', _baseball_cap(), ['modern', 'neon', 'school'], ['baseball', 'ball cap', 'snapback'], ['athlete', 'student'], clip=12, dy=1)
R(HW, 'peaked_cap', _peaked_cap(), ['manor', 'noir', 'modern', 'neon', 'sea'], ['officer', 'police', 'military', 'visor cap'], ['officer', 'police', 'soldier', 'captain'], clip=10)
R(HW, 'flat_cap', _flat_cap(), ['manor', 'noir', 'modern'], ['flat', 'tweed', 'paddy'], ['worker', 'driver'], clip=12, dy=1)
R(HW, 'newsboy', _newsboy(), ['noir', 'manor', 'modern'], ['newsboy', 'baker boy', 'cap', 'eight panel'], ['newsie', 'urchin', 'reporter'], clip=12, dy=1)
R(HW, 'beanie', _beanie(), ['modern', 'noir', 'neon', 'north', 'school'], ['knit', 'toque', 'watch cap'], ['dockworker', 'skater'], clip=12)
R(HW, 'knit_pom', _beanie(True), ['modern', 'north', 'school'], ['bobble', 'winter'], ['skier', 'child'], clip=12)
R(HW, 'bandana', _bandana(), ['any'], ['do-rag', 'head kerchief', 'pirate'], ['pirate', 'biker'], clip=13)
R(HW, 'headband', _headband(), ['any'], ['band', 'tied'], ['fighter', 'martial artist'], clip=0)
R(HW, 'hachimaki', _hachimaki(), ['silk', 'school'], ['hachimaki', 'rising sun', 'headband'], ['student', 'samurai', 'fighter'], clip=0)
R(HW, 'sweatband', _sweatband(), ['modern', 'school'], ['terry', 'gym'], ['athlete', 'tennis'], clip=0)
R(HW, 'helmet_open', _helmet_open(), ['castle', 'north', 'silk'], ['helm', 'kettle', 'steel', 'open-faced', 'bascinet'], ['guard', 'soldier', 'knight'], clip=99)
R(HW, 'helmet_full', _helmet_full(), ['castle'], ['great helm', 'visored', 'closed helm', 'bucket helm'], ['knight', 'crusader'], clip=99, noface=1)
R(HW, 'nasal_helm', _nasal_helm(), ['north', 'castle'], ['spangenhelm', 'norman', 'viking', 'nose guard'], ['raider', 'huscarl', 'soldier'], clip=99)
R(HW, 'horned_helm', _horned_helm(), ['north', 'castle', 'occult'], ['horns', 'viking', 'barbarian'], ['berserker', 'warlord'], clip=99)
R(HW, 'winged_helm', _horned_helm(True), ['north', 'castle'], ['wings', 'valkyrie'], ['valkyrie', 'champion'], clip=99)
R(HW, 'crested_helm', _crested_helm(), ['castle', 'desert'], ['galea', 'roman', 'centurion', 'plume', 'crest'], ['legionary', 'centurion'], clip=99)
R(HW, 'kabuto', _kabuto(), ['silk'], ['samurai', 'kuwagata', 'maedate', 'lacquer'], ['samurai', 'daimyo', 'general'], clip=99)
R(HW, 'hardhat', _hardhat(), ['modern', 'neon'], ['hard hat', 'construction', 'safety'], ['builder', 'engineer', 'miner'], clip=12)
R(HW, 'bike_helmet', _bike_helmet(), ['modern', 'neon', 'school'], ['bicycle', 'cycling', 'vented'], ['cyclist', 'courier'], clip=13)
R(HW, 'cyber_helmet', _cyber_helmet(), ['neon', 'scifi'], ['visor helmet', 'full face', 'tactical', 'cyber'], ['enforcer', 'trooper', 'netrunner'], clip=99, noface=1)
R(HW, 'spartan_helm', _spartan(), ['castle', 'desert'], ['corinthian', 'greek', 'hoplite', 'spartan', 'bronze', 'plume'], ['hoplite', 'spartan', 'gladiator'], clip=99, noface=1, rare=1)
R(HW, 'morion', _morion(), ['castle', 'desert', 'sea'], ['comb morion', 'conquistador', 'cabasset'], ['conquistador', 'pikeman', 'guard'], clip=13, rare=1)
R(HW, 'pickelhaube', _pickelhaube(), ['manor', 'noir'], ['spiked helmet', 'prussian'], ['officer', 'soldier'], clip=13, rare=1)
R(HW, 'brodie_helmet', _steel_helmet('brodie'), ['noir', 'manor'], ['tin hat', 'trench', 'ww1', 'brodie'], ['soldier', 'tommy'], clip=12)
R(HW, 'stahlhelm', _steel_helmet('stahlhelm'), ['noir', 'modern'], ['coal scuttle', 'ww2', 'steel helmet'], ['soldier'], clip=14)
R(HW, 'combat_helmet', _steel_helmet('combat'), ['modern', 'neon', 'scifi'], ['kevlar', 'ballistic', 'tactical', 'military helmet', 'camo'], ['soldier', 'marine', 'mercenary', 'operator'], clip=14)
R(HW, 'riot_helmet', _riot_helmet(), ['modern', 'neon'], ['motorcycle', 'riot', 'visor', 'full face'], ['riot police', 'biker', 'racer'], clip=99)
R(HW, 'space_helmet', _space_helmet(), ['scifi'], ['space', 'bubble', 'astronaut', 'eva', 'glass dome'], ['astronaut', 'spacer'], clip=0, rare=1)
R(HW, 'pilot_helmet', _pilot_helmet(), ['scifi', 'modern'], ['pilot', 'mecha', 'jet', 'flight helmet', 'plugsuit'], ['pilot', 'mech pilot', 'ace'], clip=99)
R(HW, 'diving_helmet', _diving_helmet(), ['sea', 'manor'], ['diving', 'brass', 'diver', 'hard hat diver'], ['diver'], clip=99, noface=1, rare=1)
R(HW, 'fireman_helmet', _fireman_helmet(), ['modern', 'manor'], ['fire helmet', 'firefighter'], ['firefighter'], clip=13, rare=1)
R(HW, 'football_helmet', _football_helmet(), ['school', 'modern'], ['american football', 'gridiron', 'facemask'], ['athlete', 'quarterback', 'jock'], clip=99, rare=1)
R(HW, 'jingasa', _jingasa(), ['silk'], ['jingasa', 'lacquered hat', 'ashigaru'], ['foot soldier', 'ashigaru', 'guard'], clip=13)
R(HW, 'plumed_helm', _kui_plumed(), ['silk'], ['kui', 'general', 'plume', 'tassel', 'red tassel'], ['general', 'guard', 'soldier'], clip=99)
R(HW, 'pith_helmet', _pith_helmet(), ['desert', 'frontier', 'manor'], ['pith', 'safari', 'sun helmet', 'topi'], ['explorer', 'archaeologist', 'colonial'], clip=13)
_h, _b = _hood()
R(HW, 'hood', _h, ['any'], ['hood', 'hooded', 'cloth hood'], ['ranger', 'thief', 'pilgrim'], back=_b, clip=12)
_h, _b = _hood('k', void=True)
R(HW, 'hood_void', _h, ['occult', 'castle'], ['faceless', 'shadowed', 'dark hood', 'cultist'], ['cultist', 'wraith', 'reaper'], back=_b, clip=99, noface=1)
_h, _b = _hood('k', top=5.0)
R(HW, 'cowl', _h, ['castle', 'occult', 'silk', 'manor'], ['monk', 'friar', 'deep hood'], ['monk', 'friar', 'acolyte'], back=_b, clip=12)
_h, _b = _hood('c', point=3.6, rim='a')
R(HW, 'hood_pointed', _h, ['castle', 'occult', 'north'], ['pointed hood', 'assassin', 'liripipe', 'chaperon'], ['assassin', 'ranger', 'executioner'], back=_b, clip=12)
_h, _b = _wolf_hood()
R(HW, 'wolf_hood', _h, ['north', 'frontier', 'occult'], ['wolf pelt', 'wolf head', 'beast hood'], ['berserker', 'shaman', 'hunter'], back=_b, clip=12)
R(HW, 'mail_coif', _coif(), ['castle', 'north'], ['chainmail', 'coif', 'mail hood', 'aventail'], ['knight', 'man-at-arms', 'crusader'], clip=99)
R(HW, 'hoodie_hood', _hoodie(), ['modern', 'neon', 'school', 'noir'], ['hoodie', 'sweatshirt', 'hood up', 'drawstring'], ['hacker', 'skater', 'student', 'runner'], clip=12)
_h, _b = _hood('c', top=5.0, fur=True)
R(HW, 'parka_hood', _h, ['north', 'modern'], ['parka', 'fur-trimmed', 'arctic', 'snorkel hood'], ['explorer', 'trapper'], back=_b, clip=12)
R(HW, 'headscarf', _headscarf(), ['any'], ['kerchief', 'babushka', 'scarf tied under chin'], ['peasant', 'grandmother'], g='f', clip=99)
R(HW, 'hijab', _hijab(), ['desert', 'modern', 'manor', 'silk'], ['hijab', 'khimar', 'covered hair'], ['student', 'scholar'], g='f', clip=99)
R(HW, 'keffiyeh', _keffiyeh(), ['desert'], ['shemagh', 'ghutra', 'agal', 'checked', 'kufiya'], ['nomad', 'sheikh', 'raider'], g='m', clip=99)
R(HW, 'wimple', _wimple(), ['castle', 'manor', 'occult'], ['nun', 'habit', 'coif', 'veil'], ['nun', 'abbess', 'sister'], g='f', clip=99)
_h, _b = _veil()
R(HW, 'veil', _h, ['castle', 'manor', 'occult', 'desert', 'silk'], ['sheer', 'mourning', 'lace veil'], ['priestess', 'widow', 'dancer'], back=_b, g='f', clip=0)
_h, _b = _veil(True)
R(HW, 'bridal_veil', _h, ['manor', 'castle', 'modern'], ['bridal', 'wedding', 'tulle'], ['bride'], back=_b, g='f', clip=0, rare=1)
R(HW, 'crown', _crown(), ['castle', 'manor'], ['crown', 'royal', 'gold', 'jewelled'], ['king', 'queen', 'monarch', 'prince'], clip=11, rare=1)
R(HW, 'circlet', _circlet(), ['castle', 'silk', 'occult', 'neon'], ['band', 'silver', 'gem'], ['elf', 'mage', 'noble'], clip=0)
R(HW, 'tiara', _tiara(), ['manor', 'castle', 'modern'], ['diadem', 'princess', 'diamonds'], ['princess', 'lady', 'queen'], g='f', clip=0, rare=1)
R(HW, 'flower_crown', _flower_crown(), ['castle', 'manor', 'silk', 'occult', 'modern'], ['flowers', 'garland', 'wreath', 'blossoms'], ['druid', 'maiden', 'bride'], g='f', clip=0)
R(HW, 'laurel', _laurel(), ['castle', 'desert', 'occult'], ['laurel', 'olive', 'wreath', 'leaves'], ['poet', 'victor', 'druid'], clip=0)
R(HW, 'gold_laurel', _laurel(True), ['castle', 'desert'], ['golden laurel', 'emperor', 'caesar', 'victory'], ['emperor', 'senator', 'champion'], clip=0, rare=1)
R(HW, 'iron_crown', _iron_crown(), ['north', 'castle', 'occult'], ['iron', 'spiked crown', 'warlord'], ['warlord', 'jarl', 'dark lord'], clip=0, rare=1)
R(HW, 'thorn_crown', _iron_crown(thorns=True), ['occult', 'castle'], ['thorns', 'briar', 'martyr'], ['martyr', 'witch', 'fae'], clip=0, rare=1)
R(HW, 'antler_crown', _iron_crown(antlers=True), ['north', 'occult', 'castle'], ['antlers', 'stag', 'horned king', 'druid'], ['druid', 'shaman', 'fae lord'], clip=0, rare=1)
R(HW, 'mianguan', _mianguan(), ['silk'], ['emperor', 'mian', 'bead curtain', 'imperial'], ['emperor', 'heavenly lord'], g='m', clip=99, rare=1)
R(HW, 'phoenix_crown', _phoenix_crown(), ['silk'], ['fengguan', 'phoenix', 'empress', 'bridal crown', 'pearls'], ['empress', 'consort', 'bride'], g='f', clip=99, rare=1)
R(HW, 'scholar_hat', _scholar_hat(), ['silk'], ['futou', 'official hat', 'winged hat', 'gauze'], ['magistrate', 'minister', 'scholar'], g='m', clip=13)
R(HW, 'guan', _guan(), ['silk'], ['topknot crown', 'fa guan', 'hairpiece', 'jade crown'], ['young master', 'cultivator', 'scholar'], clip=0)
R(HW, 'gat', _gat(), ['silk'], ['gat', 'joseon', 'horsehair hat', 'korean'], ['nobleman', 'yangban', 'scholar'], g='m', clip=12, rare=1)
R(HW, 'eboshi', _eboshi(), ['silk'], ['court cap', 'heian', 'lacquered cap'], ['courtier', 'onmyoji', 'priest'], g='m', clip=10, rare=1)
R(HW, 'turban', _turban(), ['castle', 'frontier', 'silk', 'desert'], ['wrapped', 'jewelled turban', 'aigrette'], ['sultan', 'vizier', 'merchant'], clip=13)
R(HW, 'dastar', _turban(True, False), ['desert', 'modern'], ['dastar', 'pagri', 'peaked turban'], ['guardian', 'elder'], g='m', clip=13)
R(HW, 'fez', _fez(), ['desert', 'manor', 'noir'], ['fez', 'tarboosh', 'tassel'], ['merchant', 'bellhop', 'scholar'], clip=12)
R(HW, 'kufi', _fez(True), ['desert', 'modern'], ['kufi', 'taqiyah', 'prayer cap', 'embroidered cap'], ['elder', 'imam'], g='m', clip=12)
R(HW, 'beret', _beret(), ['manor', 'noir', 'modern', 'school'], ['french', 'artist', 'painter'], ['artist', 'painter', 'student'], clip=12)
R(HW, 'military_beret', _beret_mil(), ['modern', 'noir', 'neon'], ['beret', 'commando', 'insignia'], ['soldier', 'commando', 'officer'], clip=12)
R(HW, 'nurse_cap', _nurse_cap(), ['manor', 'modern', 'noir'], ['nurse', 'red cross'], ['nurse', 'healer', 'medic'], g='f', clip=0, rare=1)
R(HW, 'chef_hat', _chef_hat(), ['any'], ['toque', 'chef', 'cook'], ['chef', 'cook', 'baker'], clip=12, rare=1)
R(HW, 'feather_cap', _feather_cap(), ['castle', 'manor'], ['feathered cap', 'hunting cap', 'bard cap', 'robin hood'], ['bard', 'hunter', 'archer'], clip=12)
R(HW, 'cavalier_hat', _feather_cap(True), ['manor', 'castle', 'sea'], ['plumed hat', 'musketeer', 'cavalier', 'wide brim'], ['musketeer', 'duelist', 'swashbuckler'], g='m', clip=14, dy=1)
R(HW, 'ushanka', _ushanka(), ['north', 'modern', 'frontier', 'manor'], ['trapper', 'fur flaps', 'russian'], ['trapper', 'soldier'], clip=12)
R(HW, 'fur_hat', _fur_hat(), ['north', 'castle', 'desert'], ['papakha', 'cossack', 'astrakhan', 'steppe'], ['cossack', 'khan', 'boyar'], clip=13)
R(HW, 'goggles_up', _goggles_up(), ['neon', 'frontier', 'modern', 'manor'], ['goggles', 'brass goggles', 'steampunk', 'aviator goggles'], ['tinker', 'engineer', 'airship pilot'], clip=0)
R(HW, 'tech_goggles', _goggles_up(True), ['neon', 'scifi'], ['smart goggles', 'hud', 'lenses'], ['hacker', 'scout'], clip=0)
R(HW, 'animal_ears', _animal_ears(), ['modern', 'neon', 'occult', 'school'], ['cat ears', 'nekomimi', 'kemonomimi'], ['catgirl', 'beastfolk'], clip=0)
R(HW, 'fox_ears', _animal_ears('fox'), ['silk', 'occult', 'school'], ['fox ears', 'kitsune', 'huli jing'], ['kitsune', 'fox spirit'], clip=0)
R(HW, 'bunny_ears', _animal_ears('rabbit'), ['modern', 'school', 'occult'], ['rabbit ears', 'bunny'], ['bunny', 'beastfolk'], clip=0)
R(HW, 'horns', _horns(), ['occult'], ['demon horns', 'devil', 'tiefling'], ['demon', 'tiefling', 'devil'], clip=0)
R(HW, 'ram_horns', _horns('ram'), ['occult', 'north', 'desert'], ['curled horns', 'ram', 'satyr'], ['satyr', 'beastman', 'shaman'], clip=0)
R(HW, 'oni_horns', _horns('oni'), ['silk', 'occult'], ['oni', 'ogre horns', 'yokai'], ['oni', 'yokai'], clip=0)
R(HW, 'dragon_horns', _horns('dragon'), ['occult', 'castle', 'silk'], ['dragon horns', 'draconic', 'dragonborn'], ['dragonkin', 'half-dragon'], clip=0, rare=1)
R(HW, 'unicorn_horn', _unicorn_horn(), ['occult', 'castle'], ['horn', 'unicorn', 'spiral horn'], ['fae'], clip=0, rare=1)
R(HW, 'halo', _halo(), ['occult', 'castle', 'scifi'], ['halo', 'angel', 'holy', 'glow ring'], ['angel', 'saint', 'priest'], clip=0)
R(HW, 'broken_halo', _halo(True), ['occult'], ['fallen', 'cracked halo', 'fallen angel'], ['fallen angel'], clip=0, rare=1)
R(HW, 'hairpin_flower', _hairpin(), ['silk', 'manor', 'sea', 'modern'], ['flower in hair', 'hibiscus', 'blossom pin'], ['dancer', 'maiden'], g='f', clip=0)
R(HW, 'kanzashi', _hairpin('kanzashi'), ['silk'], ['kanzashi', 'dangling hairpin', 'buyao', 'hair ornament'], ['geisha', 'courtesan', 'princess'], g='f', clip=0)
R(HW, 'hair_sticks', _hairpin('sticks'), ['silk', 'modern'], ['hair sticks', 'chopsticks in hair', 'pins'], ['cultivator', 'scholar'], clip=0)
R(HW, 'jade_hairpin', _hairpin('jade'), ['silk'], ['jade', 'zan', 'hairpin', 'jade pin'], ['cultivator', 'young master', 'lady'], clip=0)
R(HW, 'butterfly_clip', _hairpin('butterfly'), ['modern', 'school', 'silk'], ['butterfly', 'hair clip'], ['student', 'idol'], g='f', clip=0)
R(HW, 'hair_clips', _hairpin('clips'), ['modern', 'school', 'neon'], ['bobby pins', 'barrettes', 'hairclips'], ['student'], clip=0)
R(HW, 'scrunchie', _hairpin('scrunchie'), ['modern', 'school'], ['scrunchie', 'hair tie'], ['student'], g='f', clip=0)
R(HW, 'bow_ribbon', _bow(), ['manor', 'modern', 'school'], ['bow', 'ribbon', 'hair bow'], ['schoolgirl', 'maid'], g='f', clip=0)
R(HW, 'big_bow', _bow(True), ['school', 'manor', 'modern', 'occult'], ['big bow', 'lolita', 'idol'], ['idol', 'magical girl'], g='f', clip=0)
R(HW, 'side_bow', _bow(False, True), ['school', 'modern', 'manor'], ['side bow', 'ribbon'], ['student'], g='f', clip=0)
R(HW, 'hairband', _hairband(), ['school', 'manor', 'modern'], ['alice band', 'hairband', 'headband'], ['student', 'lady'], g='f', clip=0)
R(HW, 'headphones', _headphones(), ['modern', 'neon', 'school', 'scifi'], ['headphones', 'music', 'over-ear'], ['dj', 'gamer', 'student'], clip=0)
R(HW, 'cat_headphones', _headphones(cat=True), ['neon', 'school', 'modern'], ['cat-ear headphones', 'streamer', 'led ears'], ['streamer', 'gamer', 'idol'], clip=0)
R(HW, 'headset', _headset(), ['modern', 'neon', 'scifi'], ['headset', 'boom mic', 'comms'], ['operator', 'dispatcher', 'pilot'], clip=0)
R(HW, 'vr_headset', _vr_headset(), ['neon', 'scifi', 'modern'], ['vr', 'goggles', 'visor', 'virtual reality'], ['gamer', 'netrunner', 'hacker'], clip=0)
R(HW, 'implant_crest', _implant_crest(), ['neon', 'scifi'], ['chrome', 'antenna', 'skull implant', 'cyberware'], ['netrunner', 'cyborg'], clip=0)
R(HW, 'neural_crown', _neural_crown(), ['neon', 'scifi'], ['circuit', 'neural link', 'data crown', 'interface'], ['netrunner', 'psion', 'ai priest'], clip=0)
R(HW, 'fox_mask', _fox_mask_side(), ['silk', 'occult', 'school'], ['kitsune mask', 'festival mask', 'mask on head'], ['festival-goer', 'shrine maiden'], clip=0)
R(HW, 'bonnet', _bonnet(), ['manor', 'frontier'], ['bonnet', 'poke bonnet', 'ribbons', 'frilled'], ['governess', 'farmwife', 'maid'], g='f', clip=99)
R(HW, 'earmuffs', _earmuffs(), ['modern', 'north', 'school'], ['earmuffs', 'fluffy', 'winter'], ['skater', 'student'], clip=0)
R(HW, 'mortarboard', _mortarboard(), ['school', 'modern', 'manor'], ['graduation cap', 'academic', 'tassel'], ['graduate', 'professor', 'scholar'], clip=12, rare=1)
R(HW, 'sailor_cap', _sailor_cap(), ['sea', 'modern'], ['dixie cup', 'navy', 'white cap'], ['sailor', 'seaman'], clip=12)
R(HW, 'naval_cap', _sailor_cap(False), ['sea', 'manor', 'north'], ['ribbon cap', 'navy cap', 'russian sailor'], ['sailor', 'marine'], clip=12)
R(HW, 'garrison_cap', _garrison_cap(), ['noir', 'modern', 'manor'], ['side cap', 'forage cap', 'garrison'], ['soldier', 'stewardess', 'pilot'], clip=0)
R(HW, 'kepi', _kepi(), ['manor', 'desert', 'frontier'], ['kepi', 'legionnaire', 'cavalry'], ['legionnaire', 'officer', 'gendarme'], clip=12)
R(HW, 'captain_hat', _captain_hat(), ['sea', 'modern', 'manor'], ['captain', 'skipper', 'white cap', 'yacht'], ['captain', 'skipper', 'admiral'], clip=10)
R(HW, 'bicorne', _bicorne(), ['sea', 'manor'], ['bicorne', 'napoleon', 'admiral hat', 'cockade'], ['admiral', 'general', 'emperor'], g='m', clip=11, rare=1)
R(HW, 'straw_hat', _straw_hat(), ['sea', 'frontier', 'modern', 'silk'], ['straw hat', 'farmer', 'summer', 'pirate straw'], ['farmer', 'fisher', 'pirate'], clip=12, dy=1)
R(HW, 'deerstalker', _deerstalker(), ['noir', 'manor'], ['deerstalker', 'sherlock', 'detective hat', 'tweed'], ['detective', 'hunter'], clip=13)
R(HW, 'aviator_cap', _aviator_cap(), ['noir', 'manor', 'frontier', 'modern'], ['flying helmet', 'leather cap', 'aviator', 'biggles'], ['pilot', 'aviator', 'barnstormer'], clip=99)
R(HW, 'miner_helmet', _miner_helmet(), ['frontier', 'modern', 'noir'], ['headlamp', 'lamp', 'mining helmet'], ['miner', 'spelunker'], clip=12)
R(HW, 'cloche', _cloche(), ['noir', 'manor'], ['cloche', 'flapper', '1920s', 'bell hat'], ['flapper', 'socialite', 'jazz singer'], g='f', clip=99)
R(HW, 'pillbox_hat', _pillbox(), ['noir', 'manor', 'modern'], ['pillbox', 'stewardess', 'small hat'], ['socialite', 'stewardess', 'bellhop'], clip=0)
R(HW, 'fascinator', _pillbox(True), ['manor', 'noir', 'modern'], ['fascinator', 'netting', 'feathers', 'cocktail hat'], ['socialite', 'heiress', 'widow'], g='f', clip=0)
R(HW, 'jester_hat', _jester(), ['castle', 'manor', 'occult'], ['jester', 'fool', 'bells', 'motley'], ['jester', 'fool', 'harlequin'], clip=13, rare=1)
R(HW, 'tengai', _tengai(), ['silk', 'occult'], ['basket hat', 'komuso', 'woven hat', 'faceless'], ['monk', 'wanderer'], g='m', clip=99, noface=1, rare=1)
R(HW, 'mili_veil_hat', _mili(), ['silk'], ['veiled hat', 'mili', 'weimao', 'wuxia veil', 'gauze curtain'], ['swordswoman', 'wanderer', 'lady'], clip=12)
R(HW, 'kokoshnik', _kokoshnik(), ['north', 'manor'], ['kokoshnik', 'russian', 'tsarina', 'pearled'], ['tsarina', 'boyarina', 'bride'], g='f', clip=11, rare=1)
R(HW, 'skull_cap', _skull_cap(), ['any'], ['skullcap', 'coif cap', 'cap'], ['monk', 'scholar', 'worker'], clip=12)
R(HW, 'kippah', _kippah(), ['modern', 'manor', 'desert'], ['kippah', 'yarmulke'], ['rabbi', 'scholar'], g='m', clip=0)
R(HW, 'cap_backwards', _snapback_back(), ['modern', 'school', 'neon'], ['backwards cap', 'snapback', 'reversed'], ['skater', 'gamer', 'delinquent'], clip=12)

# ================================================================================================ registry: facewear
FW = 'facewear'
R(FW, 'glasses_round', lens_frames('round', 'm'), ['modern', 'manor', 'noir', 'neon', 'occult', 'school'], ['round glasses', 'spectacles', 'wire-rimmed'], ['scholar', 'librarian', 'student'])
R(FW, 'glasses_square', lens_frames('square', 'c', 1, y0=20, y1=25), ['modern', 'manor', 'noir', 'neon', 'school'], ['square glasses', 'horn-rimmed', 'thick-rimmed'], ['clerk', 'nerd', 'teacher'])
R(FW, 'glasses_half', lens_frames('half', 'm'), ['manor', 'modern', 'noir', 'castle'], ['half-moon', 'reading glasses', 'pince-nez'], ['elder', 'professor', 'judge'], age='elder')
R(FW, 'glasses_cat', lens_frames('cat', 'c', 1, y0=19, y1=25), ['noir', 'manor', 'modern'], ['cat-eye glasses', 'retro', 'winged glasses'], ['secretary', 'librarian'], g='f')
R(FW, 'shades', lens_frames('square', 'X', 1, 'dark', y0=20, y1=25), ['modern', 'noir', 'neon'], ['sunglasses', 'dark glasses', 'wayfarers'], ['bodyguard', 'agent', 'gangster'])
R(FW, 'aviators', lens_frames('aviator', 'a', 1, 'dark', y0=20, y1=26), ['modern', 'noir', 'neon', 'desert'], ['aviator sunglasses', 'mirrored', 'teardrop'], ['pilot', 'cop', 'biker'])
R(FW, 'round_shades', lens_frames('round', 'm', 1, 'dark'), ['neon', 'modern', 'occult'], ['round sunglasses', 'tinted', 'blind'], ['fortune teller', 'musician', 'blind master'])
R(FW, 'monocle', _monocle(), ['manor', 'noir'], ['monocle', 'eyeglass'], ['aristocrat', 'villain', 'scholar'], g='m')
R(FW, 'eyepatch', _eyepatch(), ['any'], ['eye patch', 'one-eyed'], ['pirate', 'veteran', 'mercenary'])
R(FW, 'visor', _visor_band(), ['neon', 'scifi'], ['visor', 'hud visor', 'cyber shades', 'band visor'], ['netrunner', 'pilot', 'android'])
R(FW, 'goggles', _goggles(), ['neon', 'frontier', 'manor', 'north'], ['goggles', 'steampunk', 'welding', 'snow goggles'], ['tinker', 'mechanic', 'alchemist'])
R(FW, 'ar_glasses', _ar_glasses(), ['neon', 'scifi', 'modern'], ['smartglasses', 'ar', 'hud glasses'], ['hacker', 'analyst'])
R(FW, 'oracle_visor', _oracle_visor(), ['scifi', 'neon'], ['monocular', 'scanner', 'targeting eyepiece', 'scouter'], ['sniper', 'scout', 'android'])
R(FW, 'cyber_eye', _cyber_eye(), ['neon', 'scifi'], ['cybernetic eye', 'optic implant', 'glowing eye'], ['cyborg', 'merc'])
R(FW, 'mask_lower', _mask_lower(), ['any'], ['bandana mask', 'face cloth', 'bandit mask', 'covered face'], ['bandit', 'outlaw', 'ninja', 'thug'])
R(FW, 'mask_surgical', _mask_surgical(), ['modern', 'neon', 'occult', 'school'], ['surgical mask', 'face mask', 'medical mask'], ['doctor', 'nurse', 'idol'])
R(FW, 'mask_full', _mask_full(), ['silk', 'occult', 'castle'], ['mask', 'porcelain mask', 'blank mask'], ['assassin', 'cultist', 'performer'])
R(FW, 'kitsune_mask', _mask_full('kitsune'), ['silk', 'occult'], ['fox mask', 'kitsune', 'festival mask'], ['shinobi', 'spirit', 'performer'])
R(FW, 'hannya_mask', _mask_full('hannya'), ['silk', 'occult'], ['hannya', 'demon mask', 'oni mask', 'noh'], ['assassin', 'demon hunter', 'yakuza'], rare=1)
R(FW, 'theatre_mask', _mask_full('theatre'), ['manor', 'occult', 'castle'], ['theatre mask', 'tragedy', 'smiling mask'], ['actor', 'phantom'])
R(FW, 'hockey_mask', _mask_full('hockey'), ['modern', 'noir', 'occult'], ['hockey mask', 'goalie', 'slasher'], ['slasher', 'vigilante'], rare=1)
R(FW, 'menpo', _menpo(), ['silk'], ['menpo', 'mempo', 'samurai mask', 'face guard'], ['samurai', 'ronin', 'warlord'])
R(FW, 'domino', _domino(), ['manor', 'noir', 'castle', 'modern'], ['domino mask', 'eye mask', 'vigilante'], ['vigilante', 'thief', 'masked hero'])
R(FW, 'opera_mask', _opera_mask(), ['manor', 'occult'], ['masquerade', 'venetian', 'carnival mask', 'feathered mask'], ['noble', 'masquerader', 'spy'])
R(FW, 'respirator', _respirator(), ['neon', 'frontier', 'modern', 'scifi'], ['respirator', 'filter mask', 'rebreather'], ['scavenger', 'exterminator', 'raider'])
R(FW, 'gas_mask', _respirator(True), ['modern', 'noir', 'neon', 'scifi'], ['gas mask', 'hazmat', 'ww1', 'apocalypse'], ['soldier', 'scavenger', 'plague doctor'], rare=1)
R(FW, 'plague_mask', _plague_mask(), ['castle', 'occult', 'manor'], ['plague doctor', 'beak mask', 'bird mask'], ['plague doctor', 'physician'], rare=1)
R(FW, 'skull_mask', _skull_mask(), ['modern', 'neon', 'occult'], ['skull mask', 'skull bandana', 'printed jaw'], ['gang member', 'soldier', 'rider'])
R(FW, 'veil_face', _veil_face(), ['silk', 'frontier', 'desert'], ['face veil', 'yashmak', 'coin veil'], ['dancer', 'princess'], g='f')
R(FW, 'scarf_mask', _scarf_mask(), ['north', 'modern', 'frontier', 'desert'], ['scarf', 'muffler', 'pulled up scarf'], ['traveller', 'raider'])
R(FW, 'balaclava', _balaclava(), ['modern', 'neon', 'north', 'noir'], ['balaclava', 'ski mask', 'masked'], ['robber', 'commando', 'operator'])
R(FW, 'jaw_plate', _jaw_plate(), ['neon', 'scifi'], ['jaw implant', 'mouth grille', 'chrome jaw'], ['cyborg', 'enforcer'])
R(FW, 'blindfold', _blindfold(), ['silk', 'occult'], ['blindfold', 'eye bandage', 'cloth over eyes'], ['blind swordsman', 'seer', 'prisoner'])
R(FW, 'head_bandage', _head_bandage(), ['any'], ['bandage', 'bandaged head', 'wounded'], ['patient', 'veteran', 'brawler'])
R(FW, 'cheek_plaster', _cheek_plaster(), ['school', 'modern'], ['plaster', 'band-aid', 'bandage on cheek'], ['delinquent', 'brawler', 'kid'])
R(FW, 'nose_plaster', _nose_plaster(), ['school', 'modern', 'frontier'], ['nose plaster', 'band-aid on nose', 'broken nose'], ['brawler', 'boxer'])
R(FW, 'pipe', _pipe(), ['manor', 'noir', 'castle', 'frontier', 'north'], ['pipe', 'smoking pipe', 'briar'], ['detective', 'grandfather', 'sailor'], g='m')
R(FW, 'cigarette', _cigarette(), ['modern', 'noir', 'neon'], ['cigarette', 'smoking', 'smoke'], ['detective', 'gangster', 'mechanic'])
R(FW, 'cigar', _cigarette(True), ['noir', 'manor', 'frontier'], ['cigar', 'stogie'], ['boss', 'tycoon', 'gunslinger'], g='m')
R(FW, 'straw_in_mouth', _toothpick(True), ['frontier', 'desert'], ['wheat straw', 'chewing straw', 'stalk'], ['farmhand', 'drifter', 'cowboy'])
R(FW, 'toothpick', _toothpick(False), ['noir', 'modern', 'frontier'], ['toothpick', 'senbon'], ['tough', 'gambler', 'ninja'])
R(FW, 'earpiece', _earpiece(), ['modern', 'neon', 'noir', 'scifi'], ['earpiece', 'comms', 'radio earbud'], ['bodyguard', 'agent', 'operator'])
R(FW, 'earrings_studs', earrings('stud'), ['any'], ['earrings', 'studs', 'ear studs'], [])
R(FW, 'earrings_hoops', earrings('hoop', 'a'), ['any'], ['hoop earrings', 'hoops', 'gold hoops'], ['pirate', 'dancer', 'fortune teller'])
R(FW, 'earrings_dangle', earrings('dangle', 'm'), ['manor', 'castle', 'silk', 'modern', 'noir'], ['drop earrings', 'gem earrings', 'dangling earrings'], ['lady', 'noble'], g='f')
R(FW, 'earrings_pearl', earrings('pearl'), ['manor', 'noir', 'modern', 'sea'], ['pearl earrings', 'pearls'], ['lady', 'socialite'], g='f')
R(FW, 'earrings_feather', earrings('feather', 'm'), ['frontier', 'occult', 'modern'], ['feather earrings', 'boho'], ['shaman', 'wanderer'])
R(FW, 'earrings_tassel', earrings('tassel'), ['silk', 'desert'], ['tassel earrings', 'jade earrings'], ['dancer', 'lady'], g='f')
R(FW, 'ear_cuff', earrings('cuff', 'm'), ['neon', 'scifi', 'modern', 'occult'], ['ear cuff', 'ear implant', 'elf cuff'], ['netrunner', 'elf', 'idol'])
R(FW, 'nose_ring', _nose_ring(), ['modern', 'neon', 'frontier', 'desert', 'occult'], ['nose ring', 'nose stud', 'piercing'], ['punk', 'rebel'])
R(FW, 'septum_ring', _nose_ring(True), ['modern', 'neon', 'occult'], ['septum', 'bull ring', 'piercing'], ['punk', 'witch'])
R(FW, 'lip_ring', _lip_ring(), ['modern', 'neon'], ['lip ring', 'lip piercing'], ['punk'])
R(FW, 'brow_piercing', _brow_piercing(), ['modern', 'neon'], ['eyebrow piercing', 'brow ring'], ['punk', 'rocker'])
R(FW, 'face_chain', _face_chain(), ['neon', 'occult', 'desert'], ['face chain', 'nose chain', 'chained piercings'], ['punk', 'priestess', 'dancer'], rare=1)
R(FW, 'head_mirror', _head_mirror(), ['manor', 'modern'], ['head mirror', 'doctor', 'ent'], ['doctor', 'physician'], rare=1)

# ================================================================================================ registry: neck
NK = 'neck'
R(NK, 'pendant', at=['any'], tags=['necklace', 'pendant', 'gem pendant'], roles=[], **both(_pendant))
R(NK, 'cross_pendant', at=['castle', 'manor', 'modern', 'noir', 'occult', 'frontier'], tags=['cross', 'crucifix', 'holy symbol'], roles=['priest', 'nun', 'paladin', 'hunter'], **both(_pendant, 'cross'))
R(NK, 'locket', at=['manor', 'noir', 'castle', 'modern'], tags=['locket', 'keepsake'], roles=['widow', 'heiress'], g='f', **both(_pendant, 'locket'))
R(NK, 'amulet', at=['occult', 'castle', 'desert'], tags=['amulet', 'talisman', 'charm', 'glowing amulet'], roles=['mage', 'witch', 'warlock'], **both(_pendant, 'amulet'))
R(NK, 'jade_pendant', at=['silk'], tags=['jade', 'bi disc', 'jade pendant', 'tassel'], roles=['cultivator', 'noble', 'young master'], **both(_pendant, 'jade'))
R(NK, 'tooth_necklace', at=['frontier', 'north', 'occult', 'desert'], tags=['fang necklace', 'claw necklace', 'trophy'], roles=['hunter', 'shaman', 'barbarian'], **both(_pendant, 'tooth'))
R(NK, 'key_necklace', at=['manor', 'occult', 'modern', 'school'], tags=['key', 'key on a string'], roles=['heir', 'keeper'], **both(_pendant, 'key'))
R(NK, 'whistle', at=['school', 'modern', 'sea'], tags=['whistle', 'coach'], roles=['coach', 'lifeguard', 'referee', 'bosun'], **both(_pendant, 'whistle'))
R(NK, 'dog_tags', at=['modern', 'noir', 'neon', 'scifi'], tags=['dog tags', 'id tags', 'military'], roles=['soldier', 'veteran', 'marine'], **both(_pendant, 'tags'))
R(NK, 'heart_pendant', at=['modern', 'school', 'manor'], tags=['heart necklace', 'heart'], roles=['idol', 'sweetheart'], g='f', **both(_pendant, 'heart'))
R(NK, 'beads', at=['silk', 'occult', 'frontier', 'desert'], tags=['beads', 'bead necklace'], roles=['priest', 'shaman', 'mage'], **both(_beads))
R(NK, 'pearl_necklace', at=['manor', 'noir', 'modern', 'sea'], tags=['pearls', 'string of pearls'], roles=['socialite', 'lady', 'heiress'], g='f', **both(_pearls))
R(NK, 'rosary', at=['castle', 'manor', 'noir', 'occult'], tags=['rosary', 'prayer beads', 'crucifix'], roles=['nun', 'priest', 'exorcist'], **both(_rosary))
R(NK, 'mala', at=['silk', 'occult'], tags=['mala', 'prayer beads', 'buddhist beads', 'big beads'], roles=['monk', 'abbot', 'exorcist'], **both(_mala))
R(NK, 'gold_chain', at=['modern', 'noir', 'neon', 'manor'], tags=['gold chain', 'chain', 'bling'], roles=['gangster', 'rapper', 'boss'], **both(_gold_chain))
R(NK, 'heavy_chains', at=['modern', 'neon', 'noir'], tags=['chains', 'layered chains', 'bling'], roles=['rapper', 'boss', 'kingpin'], **both(_gold_chain, True))
R(NK, 'lei', at=['sea', 'modern'], tags=['lei', 'flower garland', 'hawaiian'], roles=['tourist', 'islander', 'dancer'], **both(_lei))
R(NK, 'shell_necklace', at=['sea', 'frontier'], tags=['shells', 'shell necklace', 'puka'], roles=['islander', 'surfer', 'castaway'], **both(_shell_necklace))
R(NK, 'talisman', at=['silk', 'occult'], tags=['ofuda', 'paper talisman', 'charm', 'seal'], roles=['exorcist', 'taoist priest', 'onmyoji'], **both(_talisman))
R(NK, 'torc', at=['north', 'castle'], tags=['torc', 'torque', 'celtic', 'neck ring'], roles=['chieftain', 'druid', 'warrior'], **both(_torc))
R(NK, 'choker', at=['modern', 'neon', 'occult', 'noir'], tags=['choker', 'velvet choker', 'gem choker'], roles=['goth', 'singer'], **both(_choker))
R(NK, 'spiked_collar', at=['modern', 'neon', 'occult'], tags=['spiked collar', 'studded', 'punk'], roles=['punk', 'thug', 'biker'], **both(_collar_band, 'w', 35, 37, spikes=True))
R(NK, 'leather_collar', at=['modern', 'neon', 'occult'], tags=['collar', 'tag collar', 'leather collar'], roles=['punk', 'slave', 'pet'], **both(_collar_band, 'w', 35, 37, tag=True))
R(NK, 'lace_collar', at=['manor', 'occult'], tags=['lace collar', 'lace choker', 'gothic lolita'], roles=['doll', 'lady'], g='f', **both(_collar_band, 'u', 36, 37, lace=True))
R(NK, 'bell', at=['silk', 'modern', 'occult', 'school'], tags=['bell', 'bell collar', 'ribbon bell'], roles=['catgirl', 'shrine maiden'], g='f', **both(_bell))
R(NK, 'scarf', at=['modern', 'manor', 'frontier', 'neon', 'north', 'school', 'noir'], tags=['scarf', 'neck scarf', 'wool scarf'], roles=['student', 'traveller'], **both(_scarf))
R(NK, 'long_scarf', at=['north', 'modern', 'school', 'noir', 'silk'], tags=['long scarf', 'flowing scarf', 'trailing scarf'], roles=['hero', 'wanderer', 'aviator'], **both(_scarf, 'y', True))
R(NK, 'shemagh_neck', at=['desert', 'modern'], tags=['shemagh', 'keffiyeh scarf', 'tactical scarf'], roles=['soldier', 'nomad', 'mercenary'], **both(_shemagh_neck))
R(NK, 'neckerchief', at=['frontier', 'sea', 'modern'], tags=['neckerchief', 'bandana', 'kerchief', 'scout scarf'], roles=['cowboy', 'scout', 'ranch hand'], **both(_neckerchief))
R(NK, 'sailor_kerchief', at=['sea', 'school'], tags=['sailor scarf', 'sailor collar tie', 'navy kerchief'], roles=['sailor', 'student'], **both(_neckerchief, True))
R(NK, 'bowtie', at=['manor', 'noir', 'modern'], tags=['bow tie', 'black tie', 'dicky bow'], roles=['butler', 'waiter', 'magician', 'gentleman'], **both(_bowtie))
R(NK, 'tie', at=['modern', 'noir', 'neon', 'manor'], tags=['necktie', 'tie', 'business'], roles=['salaryman', 'agent', 'detective', 'office worker'], **both(_tie))
R(NK, 'school_tie', at=['school'], tags=['school tie', 'striped tie', 'uniform tie'], roles=['student', 'prefect'], **both(_tie, 'y', True))
R(NK, 'school_ribbon', at=['school'], tags=['sailor ribbon', 'uniform ribbon', 'seifuku bow'], roles=['schoolgirl', 'student'], g='f', **both(_tie, 'y', False, True))
R(NK, 'bolo_tie', at=['frontier', 'desert'], tags=['bolo tie', 'string tie', 'western'], roles=['rancher', 'sheriff', 'gambler'], g='m', **both(_bolo))
R(NK, 'cravat', at=['manor', 'noir'], tags=['cravat', 'ascot', 'stock tie'], roles=['aristocrat', 'gentleman', 'vampire'], **both(_cravat))
R(NK, 'jabot', at=['manor', 'castle', 'sea'], tags=['jabot', 'lace frill', 'frilled cravat'], roles=['noble', 'judge', 'pirate captain'], **both(_cravat, True))
R(NK, 'ruff', at=['manor', 'castle'], tags=['ruff', 'elizabethan', 'millstone collar'], roles=['noble', 'courtier', 'clown'], **both(_ruff))
R(NK, 'fur_collar', at=['north', 'manor', 'castle'], tags=['fur collar', 'fur trim', 'mantle fur'], roles=['jarl', 'noble', 'merchant'], **both(_fur_collar))
R(NK, 'fur_stole', at=['manor', 'noir'], tags=['fur stole', 'mink', 'fox stole'], roles=['socialite', 'diva', 'heiress'], g='f', **both(_fur_collar, True))
R(NK, 'feather_boa', at=['noir', 'manor', 'modern'], tags=['boa', 'feather boa', 'showgirl'], roles=['showgirl', 'diva', 'drag queen'], g='f', **both(_feather_boa))
R(NK, 'high_collar', at=['occult', 'manor', 'castle'], tags=['high collar', 'stand-up collar', 'vampire collar'], roles=['vampire', 'sorcerer', 'villain'], **both(_gorget_collar))
R(NK, 'lanyard', at=['modern', 'neon', 'school', 'scifi'], tags=['lanyard', 'id badge', 'pass', 'keycard'], roles=['official', 'scientist', 'staff', 'reporter'], **both(_lanyard))
R(NK, 'medal', at=['manor', 'noir', 'castle', 'neon', 'modern'], tags=['medal', 'decoration', 'ribbon bar'], roles=['officer', 'veteran', 'hero'], **both(_medal))
R(NK, 'stethoscope', at=['modern', 'manor', 'noir', 'neon'], tags=['stethoscope', 'doctor'], roles=['doctor', 'medic', 'nurse'], rare=1, **both(_stethoscope))
R(NK, 'satchel', at=['any'], tags=['satchel', 'shoulder bag', 'messenger bag', 'crossbody'], roles=['courier', 'scholar', 'student', 'traveller'], **both(_satchel_strap))
R(NK, 'camera', at=['modern', 'noir'], tags=['camera', 'photographer'], roles=['reporter', 'photographer', 'tourist'], rare=1, **both(_satchel_strap, True))
R(NK, 'headphones_neck', at=['modern', 'neon', 'school'], tags=['headphones round neck', 'dj'], roles=['dj', 'student', 'gamer'], **both(_headphones_neck))
R(NK, 'neck_port', at=['neon', 'scifi'], tags=['neck jack', 'data port', 'cable', 'cyberware'], roles=['netrunner', 'decker', 'android'], **both(_neck_port))

# ================================================================================================ registry: accessories (emblem)
AC = 'emblem'


def A_(name, fn, *a, at=('any',), tags=(), roles=(), g='', **meta):
    R(AC, name, at=list(at), tags=list(tags), roles=list(roles), g=g, kind='accessory', f=fn('f', *a), m=fn('m', *a), **meta)


A_('leather_belt', _belt, at=['any'], tags=['belt', 'leather belt', 'buckle'], roles=['traveller', 'worker'])
A_('wide_belt', _belt, 'w', 'a', 2, False, False, False, True, at=['castle', 'frontier', 'desert', 'sea', 'occult'], tags=['wide belt', 'girdle', 'corset belt', 'big buckle'], roles=['pirate', 'adventurer', 'warrior'])
A_('studded_belt', _belt, 'w', 'm', 2, True, at=['modern', 'neon', 'occult'], tags=['studded belt', 'punk belt'], roles=['punk', 'biker', 'rocker'])
A_('chain_belt', _belt, 'm', 'm', 2, False, True, at=['neon', 'occult', 'modern', 'desert'], tags=['chain belt', 'hip chain'], roles=['dancer', 'punk', 'idol'])
A_('rope_belt', _belt, 'u', 'u', 2, False, False, True, at=['castle', 'silk', 'occult', 'frontier'], tags=['rope belt', 'cord', 'cincture', 'monk belt'], roles=['monk', 'friar', 'pilgrim', 'peasant'])
A_('obi', _obi, at=['silk'], tags=['obi', 'kimono sash', 'obijime'], roles=['geisha', 'samurai', 'shrine maiden'])
A_('waist_sash', _waist_sash, at=['desert', 'silk', 'sea', 'castle', 'frontier'], tags=['sash', 'waist sash', 'cloth belt', 'cummerbund sash'], roles=['pirate', 'dancer', 'swordsman', 'bandit'])
A_('cummerbund', _cummerbund, at=['manor', 'noir'], tags=['cummerbund', 'black tie', 'formal'], roles=['gentleman', 'waiter', 'groom'], g='m')
A_('belt_pouch', _belt_pouches, 'pouch', at=['castle', 'frontier', 'north', 'desert', 'silk', 'sea'], tags=['pouch', 'belt pouch', 'purse pouch'], roles=['adventurer', 'merchant', 'thief'])
A_('belt_pouches', _belt_pouches, 'pouches', at=['castle', 'frontier', 'north', 'desert'], tags=['pouches', 'adventurer belt', 'kit'], roles=['adventurer', 'ranger', 'scout'])
A_('coin_purse', _belt_pouches, 'purse', at=['castle', 'manor', 'silk', 'desert'], tags=['coin purse', 'money bag', 'drawstring purse'], roles=['merchant', 'noble', 'pickpocket'])
A_('potion_belt', _belt_pouches, 'potions', at=['castle', 'occult', 'frontier', 'manor'], tags=['potions', 'vials', 'alchemist belt', 'flasks'], roles=['alchemist', 'apothecary', 'witch'])
A_('key_ring', _belt_pouches, 'keys', at=['castle', 'manor', 'noir', 'occult'], tags=['keys', 'key ring', 'jailer keys'], roles=['jailer', 'housekeeper', 'janitor', 'steward'])
A_('tool_belt', _belt_pouches, 'tools', at=['modern', 'frontier', 'neon', 'manor'], tags=['tool belt', 'tools', 'hammer', 'wrench'], roles=['carpenter', 'mechanic', 'engineer', 'builder'])
A_('grimoire_chain', _belt_pouches, 'grimoire', at=['occult', 'castle'], tags=['spellbook', 'grimoire on chain', 'tome at hip'], roles=['wizard', 'warlock', 'scholar'])
A_('utility_belt', _belt_pouches, 'utility', at=['modern', 'neon', 'scifi', 'noir'], tags=['utility belt', 'tactical belt', 'pouches'], roles=['vigilante', 'operator', 'police'])
A_('fanny_pack', _belt_pouches, 'fanny', at=['modern', 'school'], tags=['fanny pack', 'bum bag', 'waist bag'], roles=['tourist', 'runner', 'courier'])
A_('leather_gloves', _gloves, 'leather', at=['any'], tags=['gloves', 'leather gloves', 'riding gloves'], roles=['rider', 'thief', 'driver', 'assassin'])
A_('fingerless_gloves', _gloves, 'fingerless', at=['modern', 'neon', 'frontier', 'noir', 'school'], tags=['fingerless gloves', 'mitts', 'cut gloves'], roles=['hacker', 'street fighter', 'biker'])
A_('opera_gloves', _gloves, 'opera', at=['manor', 'noir', 'modern'], tags=['opera gloves', 'evening gloves', 'long gloves', 'satin gloves'], roles=['diva', 'socialite', 'lady'], g='f')
A_('lace_gloves', _gloves, 'lace', at=['manor', 'occult', 'noir'], tags=['lace gloves', 'gothic', 'mourning gloves'], roles=['widow', 'doll', 'lady'], g='f')
A_('white_gloves', _gloves, 'white', at=['manor', 'noir', 'modern', 'school'], tags=['white gloves', 'cotton gloves', 'butler gloves'], roles=['butler', 'magician', 'chauffeur', 'conductor'])
A_('work_gloves', _gloves, 'work', at=['modern', 'frontier', 'north'], tags=['work gloves', 'heavy gloves', 'thick gloves'], roles=['worker', 'smith', 'farmer', 'welder'])
A_('hand_wraps', _gloves, 'wraps', at=['any'], tags=['hand wraps', 'arm wraps', 'boxing wraps', 'bandaged hands', 'tape'], roles=['boxer', 'monk', 'brawler', 'martial artist'])
A_('cyber_gloves', _gloves, 'cyber', at=['neon', 'scifi'], tags=['tech gloves', 'haptic gloves', 'glowing gloves'], roles=['netrunner', 'hacker', 'pilot'])
A_('mittens', _gloves, 'mittens', at=['north', 'modern', 'school'], tags=['mittens', 'wool mittens', 'winter gloves'], roles=['child', 'trapper'])
A_('gauntlets', _gloves, 'gauntlet', at=['castle', 'north', 'occult'], tags=['plate gauntlets', 'steel gloves', 'iron fist'], roles=['knight', 'paladin', 'warlord'])
A_('wristwatch', _wrist, 'watch', at=['modern', 'noir', 'manor', 'neon'], tags=['watch', 'wristwatch'], roles=['agent', 'officer', 'businessman'])
A_('smartwatch', _wrist, 'smartwatch', at=['modern', 'neon', 'scifi', 'school'], tags=['smartwatch', 'wrist computer', 'wrist display'], roles=['hacker', 'athlete'])
A_('bangles', _wrist, 'bangles', 'both', at=['desert', 'silk', 'modern', 'occult'], tags=['bangles', 'bracelets', 'gold bracelets'], roles=['dancer', 'fortune teller', 'princess'], g='f')
A_('jade_bangle', _wrist, 'jade', 'L', at=['silk'], tags=['jade bracelet', 'jade bangle'], roles=['lady', 'cultivator'])
A_('bead_bracelet', _wrist, 'beads', 'L', at=['silk', 'occult', 'modern', 'frontier'], tags=['bead bracelet', 'prayer bracelet', 'wrist mala'], roles=['monk', 'traveller'])
A_('wristbands', _wrist, 'wristband', 'both', at=['modern', 'school', 'neon'], tags=['wristbands', 'sweatbands', 'sport bands'], roles=['athlete', 'tennis player', 'gamer'])
A_('shackles', _wrist, 'shackle', 'both', at=['castle', 'occult', 'frontier', 'sea', 'desert'], tags=['shackles', 'manacles', 'broken chains', 'cuffs'], roles=['prisoner', 'slave', 'escaped convict'])
A_('spiked_bracelets', _wrist, 'spiked', 'both', at=['modern', 'neon', 'occult', 'north'], tags=['spiked bracelets', 'studded wristbands', 'punk'], roles=['punk', 'metalhead', 'raider'])
A_('mourning_band', _armband, 'band', 'L', at=['manor', 'noir', 'modern'], tags=['armband', 'black armband', 'brassard'], roles=['mourner', 'officer', 'prefect'])
A_('medic_armband', _armband, 'cross', 'L', at=['modern', 'noir', 'castle', 'manor'], tags=['red cross', 'medic armband', 'brassard'], roles=['medic', 'field medic', 'nurse'])
A_('arm_ring', _armband, 'ring', 'L', at=['north', 'castle', 'desert'], tags=['arm ring', 'armlet', 'bicep band', 'oath ring'], roles=['jarl', 'warrior', 'dancer'])
A_('police_badge', _badge, 'police', at=['modern', 'noir', 'neon'], tags=['badge', 'police badge', 'shield'], roles=['cop', 'detective', 'officer'])
A_('sheriff_star', _badge, 'star', at=['frontier', 'desert'], tags=['tin star', 'sheriff badge', 'marshal star'], roles=['sheriff', 'marshal', 'deputy'])
A_('name_tag', _badge, 'name', at=['modern', 'school', 'neon'], tags=['name tag', 'name badge', 'staff tag'], roles=['clerk', 'waiter', 'staff', 'student'])
A_('pin_badge', _badge, 'pin', at=['modern', 'school', 'neon', 'noir'], tags=['pin', 'button badge', 'enamel pin'], roles=['student', 'activist'])
A_('button_pins', _badge, 'buttons', at=['modern', 'school', 'neon'], tags=['pins', 'badges', 'flair', 'buttons'], roles=['punk', 'otaku', 'student'])
A_('brooch', _badge, 'brooch', at=['manor', 'castle', 'noir', 'silk'], tags=['brooch', 'cameo', 'jewelled pin'], roles=['lady', 'noble', 'grandmother'], g='f')
A_('corsage', _badge, 'corsage', at=['manor', 'modern', 'school', 'noir'], tags=['corsage', 'boutonniere', 'flower pin'], roles=['prom date', 'groom', 'bride'])
A_('school_crest', _badge, 'crest', at=['school', 'manor'], tags=['school crest', 'blazer badge', 'emblem'], roles=['student', 'prefect'])
A_('rank_chevrons', _badge, 'rank', at=['modern', 'scifi', 'noir', 'sea'], tags=['rank', 'chevrons', 'insignia', 'stripes'], roles=['sergeant', 'officer', 'captain'])
A_('royal_sash', _sash, 'y', True, at=['castle', 'manor'], tags=['sash', 'royal sash', 'order', 'pageant sash'], roles=['prince', 'princess', 'king', 'ambassador'])
A_('shoulder_sash', _sash, 'y', False, at=['silk', 'desert', 'sea', 'frontier'], tags=['shoulder sash', 'cloth sash', 'baldric cloth'], roles=['swordsman', 'warrior', 'pilgrim'])
A_('cyber_arm', _cyber_arm, 'L', at=['neon', 'scifi'], tags=['cyber arm', 'cybernetic arm', 'robotic arm', 'chrome arm', 'prosthetic arm'], roles=['cyborg', 'merc', 'veteran'])
A_('cyber_arm_right', _cyber_arm, 'R', at=['neon', 'scifi'], tags=['cyber arm', 'right arm prosthetic', 'mechanical arm'], roles=['cyborg', 'merc', 'veteran'])
A_('cyber_legs', _cyber_legs, at=['neon', 'scifi'], tags=['cyber legs', 'prosthetic legs', 'robotic legs', 'blade legs'], roles=['cyborg', 'runner'], rare=1)
A_('hook_hand', _hook_hand, 'L', at=['sea', 'frontier', 'noir'], tags=['hook', 'hook hand', 'prosthetic hook', 'missing hand'], roles=['pirate', 'captain', 'veteran'], rare=1)
A_('chest_port', _chest_port, at=['neon', 'scifi'], tags=['chest port', 'arc reactor', 'power core', 'implant'], roles=['cyborg', 'android', 'inventor'])
A_('arm_circuits', _arm_circuits, at=['neon', 'scifi', 'occult'], tags=['glowing lines', 'circuit tattoo', 'subdermal lights', 'runes glowing'], roles=['android', 'netrunner', 'rune mage'])
A_('rings', _rings, at=['any'], tags=['rings', 'gold rings', 'jewelled rings'], roles=['noble', 'merchant', 'boss'])
A_('signet_ring', _rings, True, at=['manor', 'castle', 'noir', 'silk'], tags=['signet ring', 'seal ring', 'family ring'], roles=['noble', 'heir', 'don'])
A_('shoulder_holster', _shoulder_holster, at=['noir', 'modern', 'neon'], tags=['shoulder holster', 'holster', 'concealed pistol'], roles=['detective', 'agent', 'hitman'])
A_('handbag', _handbag, 'handbag', at=['manor', 'noir', 'modern'], tags=['handbag', 'purse', 'clutch'], roles=['socialite', 'lady', 'secretary'], g='f')
A_('tote_bag', _handbag, 'tote', at=['modern', 'school'], tags=['tote bag', 'shopping bag', 'book bag'], roles=['student', 'shopper', 'librarian'])
A_('anklets', _anklet, at=['desert', 'silk', 'sea', 'modern'], tags=['anklets', 'ankle chain', 'ankle bracelet'], roles=['dancer', 'islander'])
A_('bell_anklets', _anklet, True, at=['desert', 'silk', 'occult'], tags=['bell anklets', 'ghungroo', 'ankle bells'], roles=['dancer', 'priestess'])

# ================================================================================================ registry: back (wings, tails)
# F4 (kit64_gear) owns the plain feathered / bat / cyber wings; this lane adds fairy + dragon wings and the tails.
# (_wings('feather' | 'bat' | 'mech') stay drawable for the merge lane but are not registered.)
BK = 'back'
R(BK, 'wings_fairy', _wings('fairy'), ['occult', 'castle', 'modern'], ['fairy wings', 'insect wings', 'glowing wings', 'pixie'], ['fairy', 'fae', 'sprite'], rare=1)
R(BK, 'wings_dragon', _wings('dragon'), ['occult', 'castle', 'silk'], ['dragon wings', 'wyvern wings', 'scaled wings'], ['dragonkin', 'half-dragon'], rare=1)
R(BK, 'tail_cat', _tail('cat'), ['modern', 'occult', 'school', 'neon'], ['cat tail', 'tail', 'neko'], ['catgirl', 'beastfolk', 'tabaxi'])
R(BK, 'tail_fox', _tail('fox'), ['silk', 'occult', 'school'], ['fox tail', 'kitsune tail', 'fluffy tail'], ['kitsune', 'fox spirit'])
R(BK, 'tail_wolf', _tail('wolf'), ['north', 'occult', 'frontier'], ['wolf tail', 'bushy tail', 'werewolf'], ['werewolf', 'beastfolk'])
R(BK, 'tail_demon', _tail('demon'), ['occult'], ['demon tail', 'devil tail', 'spade tail'], ['demon', 'tiefling', 'imp'])
R(BK, 'tail_dragon', _tail('dragon'), ['occult', 'castle', 'silk', 'desert'], ['dragon tail', 'lizard tail', 'scaled tail'], ['dragonkin', 'lizardfolk', 'naga'])

# men's wear (balance)
R(HW, 'homburg', _homburg(), ['noir', 'manor'], ['homburg', 'felt hat', 'statesman hat'], ['statesman', 'banker', 'mob boss'], g='m', clip=12, dy=2)
R(HW, 'porkpie', _homburg(True), ['noir', 'modern'], ['porkpie', 'pork pie hat', 'jazz hat'], ['jazzman', 'gambler', 'hipster'], g='m', clip=12, dy=2)
R(HW, 'biretta', _biretta(), ['castle', 'manor', 'occult'], ['biretta', 'priest hat', 'clerical cap'], ['priest', 'cardinal', 'exorcist'], g='m', clip=12)
R(HW, 'zucchetto', _biretta(True), ['castle', 'manor'], ['zucchetto', 'skullcap', 'cardinal cap'], ['cardinal', 'bishop', 'pope'], g='m', clip=0)
R(HW, 'nemes', _nemes(), ['desert'], ['nemes', 'pharaoh', 'striped headdress', 'uraeus'], ['pharaoh', 'god-king', 'priest'], g='m', clip=99, rare=1)
R(HW, 'shako', _shako(), ['manor', 'castle'], ['shako', 'plumed shako', 'hussar'], ['soldier', 'hussar', 'drummer'], g='m', clip=13)
R(HW, 'bearskin', _shako(True), ['manor'], ['bearskin', 'guards hat', 'busby'], ['royal guard', 'grenadier'], g='m', clip=99, rare=1)
R(FW, 'pince_nez', _pince_nez(), ['manor', 'noir', 'castle'], ['pince-nez', 'nose spectacles', 'clip glasses'], ['professor', 'accountant', 'doctor'], g='m')
A_('suspenders', _suspenders, at=['noir', 'manor', 'modern', 'frontier'], tags=['suspenders', 'braces', 'galluses'], roles=['bartender', 'newsie', 'worker', 'banker'], g='m')
A_('pocket_watch', _pocket_watch, at=['manor', 'noir', 'frontier', 'castle'], tags=['pocket watch', 'watch chain', 'fob'], roles=['gentleman', 'conductor', 'banker'], g='m')
A_('sleeve_garters', _sleeve_garters, at=['frontier', 'noir', 'manor'], tags=['sleeve garters', 'arm garters'], roles=['bartender', 'card dealer', 'clerk'], g='m')
A_('sporran', _sporran, at=['north', 'castle', 'manor'], tags=['sporran', 'highland', 'kilt pouch', 'scottish'], roles=['highlander', 'piper', 'clansman'], g='m', rare=1)
