"""128x128 front-facing 16-bit character rig ("HD art 2", 2026-11-20: hand-drawn natively at 4x the old 32-px grid).

Coordinate conventions (128-space):
  * pixel x covers [x, x+1); the body's centre column is 63.5 (mirror: x -> 127 - x).
  * a 64-space point p (the 2026-11-19 rig) maps to 2 * p + 0.5 here; offsets / lengths / radii simply double.
  * pose offsets (dx, dy, head_dy, cape_sway, hair_sway) and item `at` points are given in 128-space.
  * gender: spec['gender'] 'f' | 'm' (default 'm') -> body shape (shoulders, waist, hips, bust), face (jaw, chin,
    lashes, lips, brows) and sleeves (puffed dress sleeves) differ.
  * hero hair / hats / outfits / items are drawn natively with lib.form() volume shading and lib.lock() strands;
    NPC-only styles (npcgen preview path) are re-rasterised from their old 64-space shapes through S2.
Anchors (128-space): head centre HEAD_C (63.5, 38), eyes rows 38-45, mouth row 52, chin row 58, shoulders
SHOULDER_L/R (44.5, 66.5) / (82.5, 66.5), waist row ~86, feet bottom row 123, back-sword point BACK_AT.
"""
import math
from lib import (Canvas, ramp, mix, hexc, mask_poly, mask_ellipse, mask_capsule, form, lock, paste_lined, bez, relief, gauss)

OUT = (16, 10, 24)
WHITE = (250, 246, 240)
LASH = (30, 18, 26)
EYEW = (214, 206, 214)   # shaded eye-white
LIGHT = (-0.62, -0.78)   # light from the upper left
PUPIL = (18, 10, 22)
GLASS = (36, 30, 44)
HEAD_C = (63.5, 38)
BACK_AT = (79, 103)      # where a weapon slung on the back crosses (genres: dict(kind=..., at=BACK_AT, behind=True))

# ---------------------------------------------------------------- arm poses
# (elbow, hand) for the SCREEN-LEFT arm on the old 32 grid; 128-space point = 4 * p + 2 ... kept as 2 * (64-space) + .5
_ARM32 = {
    'down':    ((9, 19), (9, 22)),
    'hip':     ((8, 19), (11, 21)),
    'up':      ((8, 12), (9, 8)),
    'high':    ((10, 11), (12, 6)),
    'out':     ((7, 16), (4, 16)),
    'out_up':  ((7, 14), (4, 11)),
    'forward': ((10, 19), (13, 19)),
    'chest':   ((10, 20), (13, 18)),
    'mouth':   ((10, 18), (13, 13)),
    'face':    ((10, 16), (12, 11)),
    'front':   ((10, 20), (14, 21)),
    'back':    ((10, 19), (11, 21)),
    'low_out': ((8, 20), (6, 23)),
    'point':   ((8, 16), (5, 14)),
}
ARM = {k: tuple((4 * x + 2.5, 4 * y + 2.5) for x, y in v) for k, v in _ARM32.items()}
SHOULDER_L = (44.5, 66.5)
SHOULDER_R = (82.5, 66.5)
OPEN_HANDS = ('forward', 'out', 'out_up', 'chest', 'face', 'mouth', 'point')


def arm_pts(pose, side):
    e, h = ARM[pose]
    if side == 'R':
        return SHOULDER_R, (127 - e[0], e[1]), (127 - h[0], h[1])
    return SHOULDER_L, e, h


# ---- NPC extensions (npcgen.py preview path). Keyed on spec fields the 10 hero SPECS never set.
# Body builds: column / row surgery on the finished body (rows >= 60), done BEFORE the head is drawn.
BUILDS = {
    'slim':  dict(del_cols=(52, 53, 54, 55, 75, 74, 73, 72)),
    'broad': dict(dup_cols=(48, 49, 50, 51, 79, 78, 77, 76)),
    'child': dict(del_cols=(52, 53, 54, 55, 75, 74, 73, 72), del_rows=tuple(range(72, 80)) + tuple(range(100, 108))),
    'elder': dict(del_rows=(76, 77, 78, 79, 100, 101, 102, 103)),
}
HAT_FLAT = {'spiky': 'short', 'messy': 'short', 'mohawk': 'bald', 'curly': 'short', 'bun': 'short',
            'twin_buns': 'short', 'topknot': 'short', 'undercut': 'short', 'slick': 'short', 'parted': 'short'}
HAT_HIDES_HAIR = ('cowl', 'helmet')


def apply_build(c, build):
    """Return (canvas, rows_removed). Columns are cut/doubled only on body rows (>= 60)."""
    b = BUILDS[build]
    mid = c.w // 2
    for y in range(60, c.h):
        row = c.px[y]
        for x in b.get('del_cols', ()):
            row = ([None] + row[:x] + row[x + 1:]) if x < mid else (row[:x] + row[x + 1:] + [None])
        for x in b.get('dup_cols', ()):
            row = (row[1:x + 1] + row[x:]) if x < mid else (row[:x + 1] + row[x:-1])
        c.px[y] = row
    rows = b.get('del_rows', ())
    for r in rows:
        del c.px[r]
        c.px.insert(0, [None] * c.w)
    return c, len(rows)


# ------------------------------------------------------------------ drawing helpers
class S2:
    """A 64-space view of a 128 canvas: shapes are re-rasterised at 2x (ellipses/polys/lines recomputed)."""
    def __init__(self, c):
        self.c, self.w, self.h = c, 64, 64

    def set(self, x, y, col):
        x, y = int(round(x)), int(round(y))
        self.c.rect(2 * x, 2 * y, 2 * x + 1, 2 * y + 1, col)

    def get(self, x, y):
        return self.c.get(2 * int(round(x)), 2 * int(round(y)))

    def rect(self, x0, y0, x1, y1, col):
        self.c.rect(2 * int(x0), 2 * int(y0), 2 * int(x1) + 1, 2 * int(y1) + 1, col)

    def ellipse(self, cx, cy, rx, ry, col, cond=None):
        self.c.ellipse(2 * cx + .5, 2 * cy + .5, 2 * rx, 2 * ry, col, cond=(lambda x, y: cond(x / 2, y / 2)) if cond else None)

    def poly(self, pts, col):
        self.c.poly([(2 * x + .5, 2 * y + .5) for x, y in pts], col)

    def line(self, x0, y0, x1, y1, col, thick=1):
        self.c.line(2 * x0 + .5, 2 * y0 + .5, 2 * x1 + .5, 2 * y1 + .5, col, 2 * thick)


class Z:
    """Draw old 32-grid shapes at 4x on a 128 canvas (or 2x on an S2 view), re-rasterised."""
    def __init__(self, c):
        self.c = c
        self.k = 4 if not isinstance(c, S2) and c.w >= 128 else 2

    def set(self, x, y, col):
        k = self.k; x, y = int(round(x)), int(round(y))
        self.c.rect(k * x, k * y, k * x + k - 1, k * y + k - 1, col)

    def get(self, x, y):
        return self.c.get(int(round(x)) * self.k, int(round(y)) * self.k)

    def rect(self, x0, y0, x1, y1, col):
        k = self.k
        self.c.rect(k * int(x0), k * int(y0), k * int(x1) + k - 1, k * int(y1) + k - 1, col)

    def ellipse(self, cx, cy, rx, ry, col, cond=None):
        k = self.k
        self.c.ellipse(k * cx + k / 4, k * cy + k / 4, k * rx, k * ry, col,
                       cond=(lambda x, y: cond(x // k, y // k)) if cond else None)

    def poly(self, pts, col):
        self.c.poly([(self.k * x, self.k * y) for x, y in pts], col)

    def line(self, x0, y0, x1, y1, col, thick=1):
        k = self.k
        self.c.line(k * x0 + k / 4, k * y0 + k / 4, k * x1 + k / 4, k * y1 + k / 4, col, k * thick)


def sball(c, cx, cy, rx, ry, R, cond=None, hi=0.5, lo=-0.3, deep=-0.8, spec=None):
    """Shaded ellipse: light from the upper left -> R[3] rim, R[2] body, R[1] / R[0] shadow side."""
    if isinstance(c, S2):
        return sball(c.c, 2 * cx + .5, 2 * cy + .5, 2 * rx, 2 * ry, R,
                     cond=(lambda x, y: cond(x / 2, y / 2)) if cond else None, hi=hi, lo=lo, deep=deep, spec=spec)
    for y in range(max(0, int(cy - ry - 1)), min(c.h, int(cy + ry + 2))):
        for x in range(max(0, int(cx - rx - 1)), min(c.w, int(cx + rx + 2))):
            nx, ny = (x - cx) / rx, (y - cy) / ry
            r2 = nx * nx + ny * ny
            if r2 > 1 or (cond and not cond(x, y)):
                continue
            d = nx * LIGHT[0] + ny * LIGHT[1]
            col = R[2]
            if d > hi:
                col = R[3]
            elif d < deep and r2 > .45:
                col = R[0]
            elif d < lo:
                col = R[1]
            if spec and d > spec and r2 > .3:
                col = R[4]
            c.set(x, y, col)


def capsule(c, x0, y0, x1, y1, w, R, light=LIGHT, lo=None, cap=True):
    """Thick limb/segment with cylindrical shading across its width."""
    if isinstance(c, S2):
        return capsule(c.c, 2 * x0 + .5, 2 * y0 + .5, 2 * x1 + .5, 2 * y1 + .5, 2 * w, R, light, lo, cap)
    r = w / 2
    vx, vy = x1 - x0, y1 - y0
    L2 = vx * vx + vy * vy or 1e-9
    for y in range(max(0, int(min(y0, y1) - r - 1)), min(c.h, int(max(y0, y1) + r + 2))):
        for x in range(max(0, int(min(x0, x1) - r - 1)), min(c.w, int(max(x0, x1) + r + 2))):
            px, py = x + .5, y + .5
            t = ((px - x0) * vx + (py - y0) * vy) / L2
            if not cap and (t < 0 or t > 1):
                continue
            t = max(0, min(1, t))
            dx, dy = px - (x0 + vx * t), py - (y0 + vy * t)
            dd = math.hypot(dx, dy)
            if dd > r:
                continue
            k = (dx * light[0] + dy * light[1]) / r
            col = R[3] if k > .45 else (R[1] if k < -.25 else R[2])
            if lo is not None and k < -.7:
                col = lo
            c.set(x, y, col)


def clump(c, bx0, by0, bx1, by1, tx, ty, R, edge=True):
    """A hair clump / spike: triangle base (bx0,by0)-(bx1,by1), tip (tx,ty); lit left edge, shaded right."""
    c.poly([(bx0, by0), (bx1, by1), (tx, ty)], R[2])
    if edge:
        c.line(bx0 + (tx - bx0) * .15, by0 + (ty - by0) * .15, tx, ty, R[3])
        c.line((bx1 + tx) / 2, (by1 + ty) / 2, tx, ty, R[1])


def limb(c, a, b, r0, r1, R, depth=None):
    """A shaded limb segment (tapered capsule) using form shading (cylindrical, lit upper-left)."""
    m = mask_capsule(a[0], a[1], b[0], b[1], r0, r1)
    form(c, m, R, depth or max(r0, r1) + .5, cuts=(-.1, .35, .78, .97))
    return m


def stamp(c, x0, y0, rows, cmap, flip=False):
    """Paint a hand-authored pixel template: rows of chars, '.' = skip, others looked up in cmap."""
    for j, row in enumerate(rows):
        if flip:
            row = row[::-1]
        for i, ch in enumerate(row):
            if ch != '.' and ch != ' ':
                col = cmap.get(ch)
                if col is not None:
                    c.set(x0 + i, y0 + j, col)


def rot_ellipse(cx, cy, a, b, ux, uy):
    """Pixel set of an ellipse with semi-axis a along (ux,uy) and b across it."""
    out = set()
    R = max(a, b) + 1
    for y in range(int(cy - R), int(cy + R) + 1):
        for x in range(int(cx - R), int(cx + R) + 1):
            px, py = x + .5 - cx, y + .5 - cy
            s, t = px * ux + py * uy, -px * uy + py * ux
            if (s / a) ** 2 + (t / b) ** 2 <= 1:
                out.add((x, y))
    return out


def flatpaint(c, mask, col):
    for x, y in mask:
        c.set(x, y, col)


def dark_ramp(R):
    """Same material one step into shadow (for the far / back side)."""
    return [R[0], R[0], R[1], R[2], R[3]]



# ------------------------------------------------------------------------- rig
class Rig:
    def __init__(self, spec):
        self.s = spec
        self.f = spec.get('gender') == 'f'
        self.skin = ramp(spec.get('skin', '#f0c39b'))
        self.hair = ramp(spec.get('hair', '#4a2f27'))
        self.eye = ramp(spec.get('eye', '#3a6fd8'))
        self.top = ramp(spec.get('top', '#3c5aa6'))
        self.bottom = ramp(spec.get('bottom', '#2f2b3a'))
        self.boots = ramp(spec.get('boots', '#4b3328'))
        self.accent = ramp(spec.get('accent', '#d8a83a'))
        self.cape = ramp(spec['cape']) if spec.get('cape') else None
        self.metal = ramp(spec.get('metal', '#b9c3cf'))
        self.hatc = ramp(spec.get('hat_color', spec.get('hair', '#333')))
        self.cloak = ramp(spec.get('cloak', spec.get('top', '#3c5aa6')))

    # ------------------------------------------------------------ full body
    def draw(self, pose=None, fx_behind=None):
        p = dict(arms=('down', 'down'), legs='stand', expr='neutral', items=[],
                 dx=0, dy=0, glow=None, head_dy=0, blush=False, lean=0)
        p.update(pose or {})
        L = Canvas(128, 128)
        self._back(L, p)
        for it in p['items']:
            if it.get('behind'):
                draw_item(L, self, it, p)
        self._legs(L, p)
        self._torso(L, p)
        # an arm raised to head height (hat brim, cigar, overhead grip) is drawn over the head, the rest under it
        high = {sd for sd, i in (('L', 0), ('R', 1)) if p['arms'][i] and ARM[p['arms'][i]][1][1] < 62}
        for sd in ('L', 'R'):
            if sd not in high:
                self._arm(L, p, sd)
        self._over_arms(L, p)
        build = self.s.get('build')
        if build in BUILDS:  # npc: props first, squash/stretch the body, then the head on top
            for it in p['items']:
                if not it.get('behind'):
                    draw_item(L, self, it, p)
            L, down = apply_build(L, build)
            p['head_dy'] += down
            self._head(L, p)
            for sd in high:
                self._arm(L, p, sd)
            return L.outline(OUT).shift(p['dx'], p['dy'])
        self._head(L, p)
        for sd in sorted(high):
            self._arm(L, p, sd)
        for it in p['items']:
            if not it.get('behind'):
                draw_item(L, self, it, p)
        return L.outline(OUT).shift(p['dx'], p['dy'])

    # back layer: cape / long hair / cloak / tails
    def _back(self, c, p):
        st = self.s.get('hair_style')
        hd = p['head_dy']
        h = self.hair
        D, d, B, Lt, LL = h
        if self.cape:
            cr = self.cape
            sw = p.get('cape_sway', 0)
            hem = lambda x: 117 + (3 if (x // 5) % 3 == 1 else 0) - (2 if (x // 7) % 4 == 0 else 0)
            pts = [(40, 60), (87, 60), (99 + sw, 112), (28 + sw, 112)]
            m = mask_poly(pts) | {(x, y) for x in range(29 + sw, 99 + sw) for y in range(108, hem(x - sw))}
            form(c, m, cr, 10, cuts=(-.1, .3, .72, .95))
            # folds fan out from the shoulders: valley (dark) + ridge (lit) pairs
            for x0, x1, ridge in ((50, 40, True), (58, 54, False), (69, 73, False), (78, 88, False), (55, 47, True)):
                for k in range(0, 52):
                    t = k / 51
                    x = x0 + (x1 + sw - x0) * t + math.sin(t * 3) * 1.2
                    y = 64 + 52 * t
                    if (int(x), int(y)) in m:
                        c.set(x, y, cr[0] if not ridge else cr[1])
                        if ridge:
                            c.set(x - 1, y, cr[3])
            # lining shows at the hem edge
            for x in range(29 + sw, 99 + sw):
                y = hem(x - sw) - 1
                if c.get(x, y) is not None:
                    c.set(x, y, self.accent[1] if (x // 5) % 3 != 1 else cr[0])
        if st == 'long_wavy':
            back = [D, D, d, B, Lt]
            m = set()
            for y in range(int(15 + hd), int(94 + hd)):
                yy = y - hd
                if yy < 40:     # dome around the skull
                    half = 25.5 * math.sqrt(max(0, 1 - ((40 - yy) / 25.5) ** 2))
                else:           # falling sides, gently flaring, wavy, rounded ends
                    half = 25.5 + min(4, (yy - 40) * .12) - max(0, yy - 84) ** 2 * .22
                for sgn in (-1, 1):
                    wv = 2.0 * math.sin(yy / 5.2 + (0 if sgn < 0 else 2.4)) * min(1, max(0, yy - 40) / 10)
                    for x in range(int(63.5 + sgn * (half + wv)) if sgn < 0 else 64, int(64 + (half + wv)) if sgn > 0 else 64):
                        m.add((x, y))
            form(c, m, back, 9)
            for x0 in (40, 45, 50, 77, 82, 87):          # wavy strand grooves
                pts = [(x0 + 2.2 * math.sin(y / 5.5) + (x0 - 63) * .04 * (y - 40) / 10, y + hd) for y in range(42, 92)]
                for (x, y) in pts:
                    if (int(x), int(y)) in m:
                        c.set(x, y, D if x0 > 63 else d)
            for cx, cy, sgn in ((40, 92, -1), (50, 95, -1), (78, 95, 1), (87, 92, 1)):   # curled ends
                lock(c, (cx, cy - 10 + hd), (cx + 6 * sgn, cy + hd), (cx + 1 * sgn, cy + 5 + hd), 7, 1.5, back)
        if st == 'horror_long':
            m = set()
            for y in range(int(16 + hd), int(110 + hd)):
                yy = y - hd
                half = 24 * math.sqrt(max(0, 1 - ((40 - yy) / 24) ** 2)) if yy < 40 else 24 + min(5, (yy - 40) * .1)
                for x in range(int(63.5 - half), int(64.5 + half)):
                    if yy < 96 + (x * 7) % 9 + (x * 3) % 5:     # ragged, uneven ends
                        m.add((x, y))
            form(c, m, [D, D, D, d, B], 8, cuts=(-.2, .5, .9, 2))
            for x in range(41, 88, 4):
                c.line(x, 46 + hd, x + (x % 3) - 1, 94 + hd + (x * 5) % 7, D)
            for x in range(41, 88, 7):
                lock(c, (x, 92 + hd), (x + 1, 100 + hd), (x - 1 + (x % 3), 107 + hd + (x % 4)), 4, 1, [D, D, D, d, B])
        if st == 'topknot':
            sw = p.get('hair_sway', 0)
            lock(c, (79, 26 + hd), (88 + sw * .4, 50 + hd), (85 + sw, 86 + hd), 9, 2, h)
            lock(c, (81, 30 + hd), (89 + sw * .4, 55 + hd), (88 + sw, 80 + hd), 4, 1, [D, D, d, d, B])
        if st == 'hood' or self.s.get('cloak'):
            cl = self.cloak
            m = mask_poly([(36, 48), (91, 48), (103, 122), (24, 122)])
            form(c, m, dark_ramp(cl), 10)
            for x0, x1 in ((44, 32), (82, 94), (72, 80)):
                c.line(x0, 60, x1, 120, cl[0])
        if st == 'long_straight':
            m = mask_poly([(40, 26 + hd), (87, 26 + hd), (89, 88 + hd), (38, 88 + hd)])
            form(c, m, dark_ramp(h), 8)
            for x in range(40, 88, 5):
                c.line(x, 50 + hd, x, 86 + hd, D)
        if st == 'ponytail':
            sw = p.get('hair_sway', 0)
            lock(c, (84, 24 + hd), (100 + sw * .5, 34 + hd), (96 + sw, 72 + hd), 10, 3, h)
            c.rect(86, 20 + hd, 92, 26 + hd, self.accent[2]); c.rect(86, 20 + hd, 92, 21 + hd, self.accent[4])

    # ------------------------------------------------------------- legs
    def _legs(self, c, p):
        b, bo, m, sk, a = self.bottom, self.boots, self.metal, self.skin, self.accent
        style = self.s.get('top_style')
        legs = p['legs']
        oL, oR = {'stand': (0, 0), 'stepL': (-4, 0), 'stepR': (0, 4), 'wide': (-4, 4), 'crouch': (0, 0)}[legs]
        crouch = legs == 'crouch'
        ay = 110 if crouch else 114
        fem = self.f
        if style == 'dress':
            self._skirt(c, oL, oR, ay)
            return
        hx = (53.5, 73.5) if fem else (54, 73)
        knees = ((hx[0] + oL / 2 - (5 if crouch else 0), 100 if crouch else 102),
                 (hx[1] + oR / 2 + (5 if crouch else 0), 100 if crouch else 102))
        ankles = ((hx[0] + oL, ay), (hx[1] + oR, ay))
        rt, rk, ra = (6.2, 5.0, 4.2) if fem else (6.6, 5.6, 4.6)
        pel = mask_poly([(47, 84), (80, 84), (81, 96), (64, 98), (46, 96)])
        form(c, pel, b, 7)
        for i in (0, 1):
            R = b if i == 0 else b
            limb(c, (hx[i], 90), knees[i], rt, rk, R)
            limb(c, knees[i], ankles[i], rk, ra, R)
            kx, ky = knees[i]
            c.line(kx - 2, ky - 1, kx + 1, ky, b[1]); c.line(kx - 1, ky + 2, kx + 2, ky + 2, b[1])
            c.set(kx - 2, ky + 1, b[3])
        c.line(64, 88, 64, 96, b[0])                       # fly seam
        for i, (ax, ay_) in enumerate(ankles):
            self._boot(c, ax, ay_, i)
        if style == 'armor':
            for i, (kx, ky) in enumerate(knees):
                ax, ay_ = ankles[i]
                g = mask_poly([(kx - 5, ky + 3), (kx + 5, ky + 3), (ax + 5, ay_ - 1), (ax - 5, ay_ - 1)])
                form(c, g, m if i == 0 else dark_ramp(m), 4, cuts=(-.1, .3, .7, .9))
                c.line(kx, ky + 4, ax, ay_ - 2, m[3] if i == 0 else m[2])
                sball(c, kx, ky, 5.2, 4.2, m if i == 0 else dark_ramp(m), spec=.75)
                c.set(kx - 2, ky - 2, m[4])
            for i, x0 in enumerate((47, 66)):             # tassets
                t = mask_poly([(x0, 86), (x0 + 14, 86), (x0 + 14 + (1 if i else -1), 97), (x0 - (1 if not i else -1), 97)])
                form(c, t, m if i == 0 else dark_ramp(m), 3, cuts=(-.1, .3, .7, .9))
                c.line(x0, 91, x0 + 14, 91, m[0]); c.line(x0, 92, x0 + 14, 92, m[3])
                c.rect(x0 + 6, 88, x0 + 7, 89, a[3])
        if style == 'robe':
            t = self.top
            sk_ = mask_poly([(46, 84), (81, 84), (87, 115), (40, 115)])
            form(c, sk_, t, 10)
            split = mask_poly([(61, 92), (66, 92), (70, 115), (57, 115)])
            form(c, split, self.bottom, 3)
            for x0, x1 in ((52, 46), (58, 56), (75, 81), (70, 74)):
                c.line(x0, 90, x1, 113, t[1])
            c.line(51, 90, 45, 113, t[3])
            for x in range(40, 88):
                if c.get(x, 114) is not None:
                    c.set(x, 114, a[1]); c.set(x, 113, a[2])
        elif style == 'coat':
            t = self.top
            for i, (x0, x1, R) in enumerate(((47, 62, t), (65, 80, dark_ramp(t)))):
                q = mask_poly([(x0, 84), (x1, 84), (x1 + (2 if i else 1), 110), (x0 - (3 if not i else 0), 110)])
                form(c, q, R, 6)
                c.line(x0 + 4, 90, x0 + 2, 109, R[1]); c.line(x1 - 3, 92, x1 - 2, 109, R[1])
                for x in range(x0 - 3, x1 + 3):
                    if c.get(x, 109) is not None:
                        c.set(x, 109, R[1])
            c.line(48, 86, 45, 108, t[3])
        elif style == 'cloak':
            cl = self.cloak
            q = mask_poly([(42, 84), (85, 84), (93, 119), (34, 119)])
            form(c, q, cl, 9)
            c.line(63, 86, 62, 118, cl[0]); c.line(64, 86, 64, 118, cl[1])
            c.line(46, 90, 38, 117, cl[3]); c.line(80, 90, 88, 117, cl[0]); c.line(72, 92, 76, 117, cl[1])

    def _boot(self, c, ax, ay, i):
        bo = self.boots
        R = bo if i == 0 else dark_ramp(bo)
        out = -1 if i == 0 else 1
        m = mask_poly([(ax - 5.5, ay - 6), (ax + 5.5, ay - 6), (ax + 5.8, ay + 3), (ax - 5.8, ay + 3)])
        m |= mask_ellipse(ax + out * 1.2, ay + 5.5, 7.6, 4.2)
        form(c, m, R, 4, cuts=(-.15, .3, .72, .93))
        for x in range(int(ax - 8), int(ax + 9)):          # sole + welt
            for y in range(int(ay + 6), int(ay + 10)):
                if (x, y) in m and (x, y + 1) not in m:
                    c.set(x, y, R[0])
                    if (x, y - 1) in m:
                        c.set(x, y - 1, R[1])
        c.line(ax - 5, ay - 6, ax + 5, ay - 6, R[3])       # cuff
        c.line(ax - 5, ay - 5, ax + 5, ay - 5, R[1])
        c.set(ax + out * 1.2 - 3, ay + 3, R[4]); c.set(ax + out * 1.2 - 2, ay + 3, R[4])   # toe shine

    def _skirt(self, c, oL, oR, ay):
        t, a, sk, bo = self.top, self.accent, self.skin, self.boots
        frill = bool(self.s.get('flower'))
        hem = (lambda x: 112 + (1 if (x % 6) in (2, 3) else 0)) if frill else \
              (lambda x: 112 + (3 if (x * 7) % 11 < 3 else 0) - (2 if (x * 5) % 13 < 2 else 0))
        # legs below the skirt
        for i, x in enumerate((56 + oL, 71 + oR)):
            limb(c, (x, 104), (x, ay), 3.4, 3.0, sk if i == 0 else dark_ramp(sk))
        m = mask_poly([(52, 78), (75, 78), (96, 112), (31, 112)])
        m |= {(x, y) for x in range(31, 97) for y in range(105, hem(x) + 1) if (x, 105) in m or 33 <= x <= 94}
        m = {q for q in m if q[1] <= hem(q[0])}
        if frill:   # petticoat lace peeking under the hem
            for x in range(34, 94):
                for y in (hem(x) + 1, hem(x) + 2):
                    if x % 4 != 0 or y == hem(x) + 1:
                        c.set(x, y, (246, 240, 244) if x % 4 else (214, 206, 214))
        form(c, m, t, 13, cuts=(-.1, .32, .72, .96))
        folds = ((57, 46), (61, 55), (66, 72), (70, 81), (74, 90))
        for x0, x1 in folds:
            for k in range(30):
                tt = k / 29
                x, y = x0 + (x1 - x0) * tt, 82 + 30 * tt
                if (int(x), int(y)) in m:
                    c.set(x, y, t[1] if x0 > 60 else t[2])
                    if x0 < 63:
                        c.set(x - 1, y, t[3])
        c.line(54, 82, 37, 110, t[4])
        for x in range(31, 97):
            y = hem(x)
            if (x, y) in m:
                if frill:
                    c.set(x, y, a[3] if x % 3 else a[2]); c.set(x, y - 1, a[2] if x % 3 == 1 else c.get(x, y - 1))
                else:
                    c.set(x, y, t[1])
        for i, x in enumerate((56 + oL, 71 + oR)):       # little shoes
            R = bo if i == 0 else dark_ramp(bo)
            q = mask_ellipse(x + (-1 if i == 0 else 1), ay + 6, 5.6, 3.6)
            form(c, q, R, 3)
            c.line(x - 3, ay + 3, x + 3, ay + 3, R[0])
            c.set(x - 2 + (-1 if i == 0 else 1), ay + 5, R[4])


    # ------------------------------------------------------------- torso
    def _torso_mask(self):
        if self.f:
            return mask_poly([(54, 59), (73, 59), (80, 62), (83, 67), (79, 71), (75, 74), (73, 80), (78, 85), (81, 91),
                              (46, 91), (49, 85), (54, 80), (52, 74), (48, 71), (44, 67), (47, 62)])
        return mask_poly([(52, 58), (75, 58), (84, 62), (87, 67), (84, 72), (80, 76), (79, 91), (48, 91), (47, 76),
                          (43, 72), (40, 67), (43, 62)])

    def _neck(self, c):
        sk = self.skin
        x0, x1 = (58, 69) if self.f else (57, 70)
        m = {(x, y) for x in range(x0, x1 + 1) for y in range(50, 64)}
        form(c, m, sk, 4, cuts=(-.2, .5, 2, 2))
        for x in range(x0, x1 + 1):                       # shadow under the jaw
            for y in (52, 53, 54, 55):
                c.set(x, y, sk[0] if y < 54 or x > 66 else sk[1])
        if not self.f:
            c.line(66, 56, 67, 61, sk[0])                 # neck muscle hint

    def _torso(self, c, p):
        t, a, sk = self.top, self.accent, self.skin
        st = self.s.get('top_style')
        fem = self.f
        self._neck(c)
        tm = self._torso_mask()
        form(c, tm, t, 9, cuts=(-.1, .33, .74, .95))
        if fem and st not in ('armor', 'cloak'):           # bust: soft under-curves + a lit top
            for sgn, R_ in ((-1, t), (1, t)):
                cx = 63.5 + sgn * 6.5
                for k in range(-5, 6):
                    x, y = cx + k, 72.5 + (k * k) / 14
                    if (int(x), int(y)) in tm:
                        c.set(x, y, t[1] if sgn > 0 or k > 1 else t[2])
                c.line(cx - 4, 67, cx - 1, 66, t[3])
        if st == 'armor':
            m, bo = self.metal, self.boots
            plate = mask_poly([(48, 63), (79, 63), (82, 70), (79, 80), (74, 86), (53, 86), (48, 80), (45, 70)])
            form(c, plate, m, 7, cuts=(-.15, .28, .66, .9))
            for sgn in (-1, 1):                           # pec plate edges
                for k in range(14):
                    x = 63.5 + sgn * (2 + k); y = 77 - (k / 13) ** 2 * 4
                    c.set(x, y, m[0]); c.set(x, y - 1, m[3] if sgn < 0 else m[2])
            for y, col in ((81, m[0]), (82, m[3]), (84, m[0])):
                for x in range(48, 80):
                    if (x, y) in plate:
                        c.set(x, y, col)
            for x, col in ((61, a[4]), (62, a[3]), (63, a[2]), (64, a[2]), (65, a[1]), (66, a[0])):   # gold ridge
                c.line(x, 66, x, 85, col)
            for x in range(50, 78):                       # gold neckline trim
                y = 63 + (abs(x - 63.5) / 14) ** 2 * 1.5
                c.set(x, y, a[3]); c.set(x, y + 1, a[2]); c.set(x, y + 2, a[1])
            sball(c, 63.5, 67.5, 2.4, 2.4, ramp('#d8303c'), spec=.6)
            for x, y in ((51, 68), (76, 68), (51, 79), (76, 79)):
                c.set(x, y, m[4]); c.set(x + 1, y + 1, m[0]); c.set(x + 1, y, m[2]); c.set(x, y + 1, m[1])
            c.rect(47, 86, 80, 89, bo[2]); c.line(47, 86, 80, 86, bo[3]); c.line(47, 89, 80, 89, bo[0])   # belt
            c.rect(59, 85, 68, 90, a[2]); c.rect(61, 87, 66, 88, bo[0]); c.line(59, 85, 68, 85, a[4]); c.line(59, 90, 68, 90, a[0])
        elif st == 'robe':
            under = mask_poly([(56, 58), (71, 58), (64, 76)])
            form(c, under, ramp(self.s.get('shirt', '#f4f0e6')), 3)
            # right lapel (under), then left lapel over it (left over right)
            c.poly([(70, 58), (75, 59), (62, 80), (58, 78)], a[1])
            c.line(70, 58, 59, 78, a[0])
            c.poly([(52, 59), (57, 58), (73, 82), (68, 84)], a[2])
            c.line(53, 59, 69, 83, a[3]); c.line(52, 60, 68, 84, a[4]); c.line(57, 58, 73, 81, a[1])
            for x0, x1 in ((50, 48), (77, 79)):
                c.line(x0, 66, x1, 82, t[1])
            c.line(51, 63, 49, 70, t[4])
            sash = {(x, y) for x in range(46, 82) for y in range(80, 88) if (x, y) in tm or y >= 86}
            form(c, sash, a, 3)
            c.line(46, 80, 81, 80, a[3]); c.line(46, 87, 81, 87, a[0])
            sball(c, 69, 83.5, 3.6, 3.2, a, spec=.6)       # knot + tails
            lock(c, (69, 86), (71, 92), (68, 99), 4, 2, a)
            lock(c, (71, 86), (75, 92), (74, 97), 3.5, 1.5, dark_ramp(a))
        elif st in ('coat', 'suit'):
            sh = ramp(self.s.get('shirt', '#d8d2c0')); ti = ramp(self.s.get('tie', '#7a2a2a'))
            v = mask_poly([(56, 58), (71, 58), (66, 84), (61, 84)])
            form(c, v, sh, 3, cuts=(-.3, .3, .9, 2))
            c.line(57, 59, 61, 63, sh[1]); c.line(70, 59, 66, 63, sh[0])     # collar points
            knot = mask_poly([(60.5, 60), (66.5, 60), (65.5, 65), (61.5, 65)])
            form(c, knot, ti, 2)
            blade = mask_poly([(61.5, 65), (65.5, 65), (67.5, 80), (63.5, 85), (59.5, 80)])
            form(c, blade, ti, 3)
            c.line(63, 66, 62, 70, ti[1])
            if st == 'suit' and self.s.get('pinstripe'):
                for x in range(47, 82, 4):
                    for y in range(60, 92):
                        if (x, y) in tm and c.get(x, y) in (t[1], t[2], t[3]) and not (55 <= x <= 72 and y < 86):
                            c.set(x, y, t[3] if x < 63 else t[2])
            # lapels (notched for the coat, peaked for the suit)
            L1 = [(50, 59), (57, 58), (62, 82), (58, 82), (54, 70)] if st == 'coat' else [(49, 60), (56, 58), (61, 84), (55, 73), (48, 66)]
            R1 = [(127 - x, y) for x, y in L1]
            form(c, mask_poly(L1), t, 3, cuts=(-.3, .1, .6, .9))
            form(c, mask_poly(R1), dark_ramp(t), 3)
            c.line(L1[1][0], L1[1][1], L1[2][0], L1[2][1], t[4]); c.line(R1[1][0], R1[1][1], R1[2][0], R1[2][1], t[0])
            if st == 'coat':
                c.set(53, 68, OUT); c.set(54, 68, t[0]); c.set(74, 68, OUT); c.set(73, 68, t[0])        # notches
                c.line(62, 82, 63, 91, t[0]); c.line(65, 82, 64, 91, t[0])
                if self.s.get('hat') == 'fedora':            # trench: buttons + belt
                    for x, y in ((55, 76), (72, 76), (55, 83), (72, 83)):
                        sball(c, x, y, 1.6, 1.6, ramp(self.s.get('accent', '#2a2420')))
                    c.rect(47, 86, 80, 89, t[1]); c.line(47, 86, 80, 86, t[3]); c.line(47, 89, 80, 89, t[0])
                    c.rect(60, 85, 67, 90, a[2]); c.rect(62, 87, 65, 88, t[2])
                c.line(49, 80, 54, 80, t[0]); c.line(73, 80, 78, 80, t[0])      # pocket flaps
            else:
                for y in (84, 89):
                    sball(c, 63.5, y, 1.5, 1.5, t, spec=.3)
                r = ramp(self.s.get('accent', '#c82030'))       # rose boutonniere + leaf
                sball(c, 52.5, 68.5, 2.8, 2.6, r, spec=.7); c.line(51, 68, 53, 69, r[0]); c.set(53, 67, r[4])
                c.line(54, 71, 56, 72, (60, 120, 60)); c.set(55, 71, (90, 160, 80))
                for k in range(5):                              # pocket square
                    c.set(71 + k, 72 - (k % 2) * 2, sh[3]); c.set(71 + k, 73, sh[2] if k % 2 else sh[3])
                c.line(70, 74, 77, 74, t[0])
        elif st == 'jacket':
            sh = ramp(self.s.get('shirt', '#1e1e28'))
            n = ramp(self.s.get('neon', '#00f0ff'))
            inner = mask_poly([(57, 62), (70, 62), (71, 91), (56, 91)])
            form(c, inner, sh, 4)
            if fem:
                for sgn in (-1, 1):
                    for k in range(-3, 4):
                        c.set(63.5 + sgn * 4 + k, 71 + k * k / 6, sh[1])
            for x, R_ in ((56, a), (71, a)):                  # zipper tapes
                c.line(x, 62, x, 84, R_[2]); c.line(x + (1 if x < 63 else -1), 62, x + (1 if x < 63 else -1), 84, R_[1])
            for y in range(64, 84, 3):
                c.set(56, y, a[4])
            c.line(48, 84, 79, 84, t[0]); c.line(48, 85, 79, 85, t[1])   # cropped hem
            col = mask_poly([(50, 54), (77, 54), (78, 63), (49, 63)]) - {(x, y) for x in range(57, 71) for y in range(54, 62)}
            form(c, col, t, 3, cuts=(-.3, .2, .6, .9))
            c.line(50, 54, 57, 54, n[3]); c.line(70, 54, 77, 54, n[2])
            c.rect(47, 74, 53, 75, n[3]); c.set(47, 74, n[4]); c.rect(75, 72, 80, 72, n[2])
            c.poly([(61, 73), (66, 73), (63.5, 78)], n[2]); c.set(63, 74, n[4])
            c.rect(52, 87, 75, 90, (26, 24, 32)); c.rect(61, 87, 66, 90, n[3]); c.set(61, 87, n[4])
            for (x, y) in tm:                             # rim light along the jacket silhouette
                if 62 <= y <= 90 and (x - 1, y) not in tm and x < 64:
                    c.set(x, y, t[4] if fem else t[3])
                elif 62 <= y <= 90 and (x + 1, y) not in tm and x > 64:
                    c.set(x, y, n[1] if fem else t[2])
        elif st == 'hoodie':
            ring = mask_ellipse(63.5, 61, 19, 6.5) - mask_ellipse(63.5, 59.5, 10.5, 3.6)
            form(c, ring, t, 4, cuts=(-.2, .3, .72, .95))
            c.ellipse(63.5, 59.5, 10.5, 3.6, t[0], cond=lambda x, y: y >= 59)
            pouch = mask_poly([(52, 77), (75, 77), (79, 89), (48, 89)])
            form(c, pouch, dark_ramp(t), 3)
            c.line(52, 77, 75, 77, t[0]); c.line(52, 77, 48, 88, t[0]); c.line(75, 77, 79, 88, t[0])
            c.line(53, 78, 50, 87, t[3]); c.line(64, 78, 64, 88, t[0])
            for x0, x1, R_ in ((58, 57, a), (69, 70, dark_ramp(a))):
                c.line(x0, 64, x1, 75, R_[2]); c.rect(x1 - 1, 76, x1, 78, R_[3]); c.set(x1 - 1, 76, R_[4])
            for x in range(47, 81):
                for y in (89, 90, 91):
                    if (x, y) in tm:
                        c.set(x, y, t[0] if x % 2 else t[1])
            c.line(50, 66, 48, 80, t[3]); c.line(78, 66, 79, 80, t[0])
        elif st == 'dress':
            self._dress_top(c, tm)
        elif st == 'cloak':
            cl = self.cloak
            q = mask_poly([(46, 56), (81, 56), (90, 70), (88, 92), (39, 92), (37, 70)])
            form(c, q, cl, 9)
            c.line(63, 66, 63, 91, cl[0]); c.line(64, 66, 64, 91, cl[1])
            c.line(50, 62, 46, 90, cl[3]); c.line(77, 62, 81, 90, cl[0]); c.line(72, 64, 75, 90, cl[1])
            sball(c, 63.5, 62.5, 4.6, 4.2, a, spec=.6)
            sball(c, 63.5, 62.5, 1.8, 1.8, ramp('#7ae0c0'), spec=.3)
            c.line(56, 60, 59, 62, a[1]); c.line(71, 60, 68, 62, a[0])
        elif st in ('rags', 'tunic', 'vest', 'apron', 'uniform', 'tee'):
            self._torso_npc(S2(c), st, p)

    def _dress_top(self, c, tm):
        t, a, sk = self.top, self.accent, self.skin
        frill = bool(self.s.get('flower'))
        if frill:   # off-shoulder sweetheart neckline: bare shoulders and collarbones
            nl = lambda x: 66 + 2.5 * math.sin(abs(x - 63.5) / 7.5 * math.pi) * (abs(x - 63.5) < 15)
            skin = {(x, y) for (x, y) in tm if y < nl(x)}
            form(c, skin, sk, 5, cuts=(-.2, .35, .85, 2))
            c.line(54, 61, 60, 63, sk[1]); c.line(67, 63, 73, 61, sk[0])          # collarbones
            c.line(55, 60, 59, 62, sk[3])
            for x in range(46, 82):
                y = nl(x)
                if (x, int(y)) in tm:
                    c.set(x, y, WHITE if x % 3 else EYEW)
                    if x % 3 == 1:
                        c.set(x, y + 1, a[3])
            # bow at the neckline
            sball(c, 60, 68, 3.2, 2.4, a, spec=.6); sball(c, 67, 68, 3.2, 2.4, dark_ramp(a))
            c.rect(62, 67, 65, 69, a[1]); c.set(63, 67, a[4])
            lock(c, (62, 70), (61, 73), (60, 76), 2.2, 1, a); lock(c, (65, 70), (66, 73), (67, 76), 2.2, 1, dark_ramp(a))
            c.line(48, 74, 50, 79, t[1]); c.line(79, 74, 77, 79, t[0])            # bodice seams
        else:       # plain nightgown, round high collar
            c.ellipse(63.5, 59, 6.5, 2.6, sk[1], cond=lambda x, y: y >= 58)
            for x in range(55, 73):
                c.set(x, 59 + 2.6 * math.sqrt(max(0, 1 - ((x - 63.5) / 8) ** 2)), t[1])
            c.line(52, 66, 51, 88, t[1]); c.line(75, 66, 77, 88, t[0]); c.line(58, 70, 57, 88, t[1])
        sash = {(x, y) for (x, y) in tm if 78 <= y <= 81}
        form(c, sash, a, 2) if frill else flatpaint(c, sash, t[1])
        if frill:
            sball(c, 58, 79, 4, 2.8, a, spec=.6); sball(c, 69, 79, 4, 2.8, dark_ramp(a))
            c.rect(62, 77, 65, 81, a[1]); c.line(62, 77, 65, 77, a[4])
            lock(c, (62, 81), (59, 85), (58, 90), 3, 1.5, a); lock(c, (65, 81), (68, 85), (70, 89), 3, 1.5, dark_ramp(a))

    def _over_arms(self, c, p):
        """Pieces that sit on top of the upper arms (pauldrons, puffed sleeves are drawn with the arm)."""
        if self.s.get('top_style') == 'armor':
            m, a = self.metal, self.accent
            for sgn, R_ in ((-1, m), (1, dark_ramp(m))):
                cx = 63.5 + sgn * 21.5
                q = mask_ellipse(cx, 65, 9, 6.5, cond=lambda x, y: y < 70) | mask_ellipse(cx + sgn * .5, 70, 8.6, 4)
                form(c, q, R_, 5, cuts=(-.15, .28, .66, .9))
                for k in range(-9, 10):
                    x = cx + k
                    y = 69.5 + (k / 10) ** 2 * -2.5
                    if (int(x), int(y)) in q:
                        c.set(x, y, R_[0])
                    yb = 74 - (k / 10) ** 2 * 3
                    if (int(x), int(yb)) in q:
                        c.set(x, yb, a[2] if sgn < 0 else a[1])
                c.set(cx - 4 * (1 if sgn < 0 else -1), 61, R_[4]); c.set(cx - 3 * (1 if sgn < 0 else -1), 61, R_[4])
                c.set(cx, 66, R_[0]); c.set(cx - 1, 65, R_[4])

    # ------------------------------------------------------------- arms
    def _arm(self, c, p, side):
        pose = p['arms'][0 if side == 'L' else 1]
        if pose is None:
            return
        s, e, h = arm_pts(pose, side)
        if self.f:
            s = (s[0] + (3 if side == 'L' else -3), s[1] + 1)
        st = self.s.get('top_style')
        sl = self.cloak if st == 'cloak' else self.top
        bare = st == 'dress' or self.s.get('bare_arms')
        if bare:
            sl = self.skin
        if self.s.get('sleeve'):
            sl = ramp(self.s['sleeve'])
        L = Canvas(128, 128)
        R = sl if side == 'L' else dark_ramp(sl)
        ux, uy = h[0] - e[0], h[1] - e[1]
        n = math.hypot(ux, uy) or 1
        ux, uy = ux / n, uy / n
        wrist = (h[0] - ux * 3, h[1] - uy * 3)
        ru, rf, rw = (4.6, 4.0, 3.2) if self.f else (5.6, 4.8, 3.9)
        limb(L, s, e, ru, rf + .2, R)
        limb(L, e, wrist, rf, rw, R)
        # elbow crease on the inner side of the bend
        bx, by = (s[0] + h[0]) / 2 - e[0], (s[1] + h[1]) / 2 - e[1]
        bl = math.hypot(bx, by)
        if bl > 1.5:
            bx, by = bx / bl, by / bl
            L.set(e[0] + bx * (rf - 1), e[1] + by * (rf - 1), R[0]); L.set(e[0] + bx * (rf - 2), e[1] + by * (rf - 2), R[1])
        if st == 'dress' and self.s.get('flower'):           # puffed short sleeve
            q = mask_ellipse(s[0], s[1] + 1, 6.4, 5.6)
            form(L, q, self.top if side == 'L' else dark_ramp(self.top), 4)
            for k in range(-5, 6, 2):
                L.set(s[0] + k, s[1] + 6, self.accent[3])
        elif st == 'tee':
            limb(L, e, wrist, rf, rw, self.skin if side == 'L' else dark_ramp(self.skin))
            q = mask_capsule(s[0], s[1], s[0] + (e[0] - s[0]) * .55, s[1] + (e[1] - s[1]) * .55, ru + .6)
            form(L, q, R, 4)
        if st in ('coat', 'suit', 'jacket', 'robe', 'hoodie', 'cloak') and not bare:
            cuffc = {'jacket': self.accent, 'coat': ramp(self.s.get('shirt', '#e8e2d6')), 'suit': ramp(self.s.get('shirt', '#e8e2d6'))}.get(st, R)
            if st == 'robe':        # wide sleeve mouth
                q = mask_capsule(wrist[0] - ux * 5, wrist[1] - uy * 5, wrist[0] - ux * 1, wrist[1] - uy * 1, rf + .5, rf + 2.6)
                form(L, q, R, 3)
                for k in range(-4, 5):
                    L.set(wrist[0] - ux * 1 - uy * k, wrist[1] - uy * 1 + ux * k, self.accent[2])
            elif st == 'hoodie' or st == 'cloak':
                q = mask_capsule(wrist[0] - ux * 3, wrist[1] - uy * 3, wrist[0], wrist[1], rw + 1.2)
                form(L, q, R, 2)
            else:
                q = mask_capsule(wrist[0] - ux * 1.5, wrist[1] - uy * 1.5, wrist[0] + ux * .5, wrist[1] + uy * .5, rw + .7)
                form(L, q, cuffc if side == 'L' else dark_ramp(cuffc), 2)
        if self.s.get('gauntlet'):
            g = self.metal if side == 'L' else dark_ramp(self.metal)
            q = mask_capsule(e[0] + ux * 2, e[1] + uy * 2, wrist[0], wrist[1], rf + .8, rw + 1.4)
            form(L, q, g, 3, cuts=(-.15, .28, .66, .9))
            sball(L, e[0], e[1], 4.2, 4.2, g, spec=.7)
            for k in (.35, .65):
                px, py = e[0] + (wrist[0] - e[0]) * k, e[1] + (wrist[1] - e[1]) * k
                for j in range(-3, 4):
                    L.set(px - uy * j, py + ux * j, g[0])
        if self.s.get('cyber_arm') and side == 'R':
            nn = ramp(self.s.get('neon', '#00f0ff'))
            mt = self.metal
            limb(L, s, e, ru, rf + .2, dark_ramp(mt)); limb(L, e, wrist, rf, rw, mt)
            mx, my = (s[0] + e[0]) / 2, (s[1] + e[1]) / 2
            L.line(mx - 4, my, mx + 4, my, mt[0])
            sball(L, e[0], e[1], 3.4, 3.4, nn, spec=.5); L.set(e[0], e[1], WHITE)
            fx_, fy_ = (e[0] + wrist[0]) / 2, (e[1] + wrist[1]) / 2
            L.line(fx_ - uy * 2.5, fy_ + ux * 2.5, fx_ + uy * 2.5, fy_ - ux * 2.5, nn[3])
            L.line(e[0] + ux * 3, e[1] + uy * 3, wrist[0] - ux, wrist[1] - uy, mt[0])
        hs = ramp(self.s['gloves']) if self.s.get('gloves') else self.skin
        if self.s.get('cyber_arm') and side == 'R':
            hs = self.metal
        if self.s.get('gauntlet'):
            hs = self.metal
        holds = any(it.get('hand', 'R') == side and not it.get('behind') and it.get('kind') not in ('pack', 'straps', 'holo', 'cigar')
                    for it in p.get('items', []))
        kind = 'fist' if holds else ('point' if pose == 'point' else ('open' if pose in OPEN_HANDS else 'relaxed'))
        self._hand(L, h, (ux, uy), kind, side, hs if side == 'L' else dark_ramp(hs))
        paste_lined(c, L)

    def _hand(self, c, h, u, kind, side, hs):
        """Hand with fingers: kind fist | relaxed | open | point. u = forearm direction (elbow -> hand)."""
        ux, uy = u
        vx, vy = -uy, ux                                   # across the hand; thumb on +v
        want = 1 if side == 'L' else -1                    # thumb toward the body's centre line
        if abs(vx) < .3:
            if vy > 0:
                vx, vy = -vx, -vy
        elif vx * want < 0:
            vx, vy = -vx, -vy
        hx, hy = h
        big = 1.0 if not self.f else .88
        if kind in ('fist', 'relaxed'):
            pc = (hx + ux * 1.2, hy + uy * 1.2)
            m = rot_ellipse(pc[0], pc[1], 4.4 * big, 3.9 * big, ux, uy)
            form(c, m, hs, 3, cuts=(-.2, .3, .75, .95))
            # finger creases across the knuckles
            for k in (-1.5, 0, 1.5):
                for t in (2.2, 3.2) if kind == 'fist' else (2.6, 3.6):
                    c.set(pc[0] + ux * t + vx * k, pc[1] + uy * t + vy * k, hs[1])
            tb = mask_capsule(pc[0] + vx * 3 - ux, pc[1] + vy * 3 - uy, pc[0] + vx * 3.2 + ux * 1.8, pc[1] + vy * 3.2 + uy * 1.8, 1.5 * big)
            form(c, tb, hs, 1.5, cuts=(-.2, .3, .75, 2))
            c.set(pc[0] + vx * 2 + ux * 1.6, pc[1] + vy * 2 + uy * 1.6, hs[0])
            return
        pc = (hx + ux * .5, hy + uy * .5)
        m = rot_ellipse(pc[0], pc[1], 3.6 * big, 3.7 * big, ux, uy)
        if kind == 'point':
            m |= rot_ellipse(pc[0] + ux * 2.4, pc[1] + uy * 2.4, 2.6, 3.4, ux, uy)
            m |= mask_capsule(pc[0] + ux * 3 + vx * 1.6, pc[1] + uy * 3 + vy * 1.6, pc[0] + ux * 9 + vx * 1.6, pc[1] + uy * 9 + vy * 1.6, 1.25)
        else:
            for k, L_ in ((-2.3, 5.2), (-.8, 6.6), (.75, 7.2), (2.2, 6.4)):
                spread = 1.25 if kind == 'open' else 1.05
                m |= mask_capsule(pc[0] + ux * 2.5 + vx * k, pc[1] + uy * 2.5 + vy * k,
                                  pc[0] + ux * L_ * big + vx * k * spread, pc[1] + uy * L_ * big + vy * k * spread, 1.05)
        m |= mask_capsule(pc[0] + vx * 2.6 - ux, pc[1] + vy * 2.6 - uy, pc[0] + vx * 5.4 + ux * 2.4, pc[1] + vy * 5.4 + uy * 2.4, 1.3)
        form(c, m, hs, 2, cuts=(-.2, .3, .75, .95))
        if kind == 'open':                                 # gaps between the fingers
            for k in (-1.55, -.02, 1.5):
                for t in (4.6, 5.4):
                    q = (int(pc[0] + ux * t + vx * k * 1.2), int(pc[1] + uy * t + vy * k * 1.2))
                    if c.get(*q) is not None:
                        c.set(q[0], q[1], hs[0])
        c.set(pc[0] + vx * .5 + ux * .5, pc[1] + vy * .5 + uy * .5, hs[1])   # palm crease


    # --------------------------------------------------------------- head
    def _jaw(self, y, hd):
        """Half-width of the face at row y (head centre row 38 + hd)."""
        yy = y - hd
        if yy <= 42:
            r2 = 18.5 ** 2 - (yy + .5 - 38) ** 2
            return math.sqrt(r2) if r2 > 0 else -1
        if yy > 58.5:
            return -1
        t = (yy - 42) / 16.5
        return (18.2 - 10.5 * t ** 1.45) if self.f else (18.4 - 9.0 * t ** 1.9)

    def _head(self, c, p):
        hd = p['head_dy']
        H = Canvas(128, 128)
        sk = self.skin
        st = self.s.get('hair_style')
        hat = self.s.get('hat')
        # ears first (behind the face edge)
        for ex, R_ in ((44.5, sk), (82.5, dark_ramp(sk))):
            q = mask_ellipse(ex, 43 + hd, 3.2, 5.2)
            form(H, q, R_, 2)
            sgn = -1 if ex < 63 else 1
            H.line(ex + sgn * .5, 41 + hd, ex + sgn * .5, 45 + hd, R_[1]); H.set(ex - sgn * .5, 46 + hd, R_[0])
            if self.f:
                H.set(ex, 48 + hd, self.accent[3]); H.set(ex, 49 + hd, self.accent[2])     # earring
        face = {(x, y) for y in range(int(18 + hd), int(60 + hd)) for x in range(40, 88)
                if self._jaw(y, hd) >= 0 and abs(x + .5 - 63.5) <= self._jaw(y, hd)}
        self.face_px = face
        form(H, face, sk, 12, cuts=(-.6, .02, .9, 2))
        for (x, y) in face:                                # anime shading: far-side band, jaw underside
            hw = self._jaw(y, hd)
            if x + .5 - 63.5 > hw * .62 and y - hd > 30:
                H.set(x, y, sk[1])
            if y - hd >= 55 and x > 60:
                H.set(x, y, sk[1])
        H.line(48, 48 + hd, 50, 50 + hd, sk[3]); H.set(49, 47 + hd, sk[4])     # lit cheekbone
        self._face(H, p, hd)
        if hat and self.s.get('npc'):
            st = HAT_FLAT.get(st, st)
        if hat not in HAT_HIDES_HAIR:
            self._hair(H, st, hd, p)
        if hat:
            self._hat(H, hat, hd, p)
        if self.s.get('glasses'):
            self._glasses(S2(H), self.s['glasses'], hd // 2)
        self._hair_shadow(H, hd)
        if st not in ('hood', 'horror_long') and hat not in ('hood', 'cowl'):
            for x0, sd in ((47, 'L'), (72, 'R')):
                self._brow(H, x0, 37 + hd, sd, p['expr'])
        paste_lined(c, H)

    def _hair_shadow(self, c, hd):
        """Hair / hat casts a 2-px shadow on the face just below it (skin steps down one ramp tone)."""
        sk = self.skin
        face = self.face_px
        for x in range(40, 88):
            for y in range(int(16 + hd), int(48 + hd)):
                if (x, y) in face and c.get(x, y) in sk and c.get(x, y - 1) is not None and c.get(x, y - 1) not in sk and (x, y - 1) in face:
                    for k in (0, 1):
                        q = c.get(x, y + k)
                        if q in sk and q != sk[0]:
                            c.set(x, y + k, sk[max(0, sk.index(q) - (1 if k else 2))] if x > 62 or k else sk[1])
                    break
        for (x, y) in face:                                # side contour where hair meets the cheek
            q = c.get(x, y)
            if q in sk and y - hd > 28:
                for ox in (-1, 1):
                    nb = c.get(x + ox, y)
                    if nb is not None and nb not in sk and (x + ox, y) not in face or (nb is not None and nb not in sk and (x + ox, y) in face and nb in self.hair):
                        c.set(x, y, sk[1] if ox < 0 else sk[0])

    # eye templates for the SCREEN-LEFT eye (outer corner = column 0); the right eye is mirrored
    EYES = {
        'open_f': ["...LLLL..", ".LLLLLLLL", "LLw11111L", ".LW2hh22W", "..W3hpp3W", "..W3ppp3W", "..W44p44w", "..w45554.", "...SSSS.."],
        'open_m': [".........", "..LLLLLL.", ".Lw11111L", "..W2hh22W", "..W3hpp3W", "..W3ppp3W", "..W44p44w", "..w44444.", "....SSS.."],
        'shock':  ["..LLLLL..", ".LLLLLLL.", "LwwwwwwwL", ".WWW212W.", ".WWW3p3W.", ".WWW454W.", ".WWWWWWW.", "..WWWWW..", "...SSS..."],
        'crazy':  ["..LLLLL..", ".LLLLLLL.", "LwwwwwwwL", ".rWWW2WW.", ".WWW2p2W.", ".WWWW2WW.", ".WWWWWWr.", "..rWWWW..", "...SSS..."],
        'closed': [".........", ".........", ".........", ".........", ".........", "LL.....LL", ".LLLLLLL.", "..sssss..", "........."],
        'happy':  [".........", ".........", ".........", "...LLL...", ".LLsssLL.", "LL.....LL", ".........", ".........", "........."],
    }
    BROWS = {   # (dx, dy) polyline outer -> inner, relative to (eye x0, eye y0 - 5)
        'neutral': ((-1, 1), (2, -1), (6, -1), (9, 0)),
        'angry': ((-1, -2), (4, 0), (9, 3)),
        'sad': ((-1, 2), (4, 0), (9, -2)),
        'shock': ((-1, 0), (3, -3), (9, -2)),
    }

    def _eye(self, c, x0, y0, side, expr, iris, glow):
        sk = self.skin
        flip = side == 'R'
        dark_mouth = (80, 26, 34)
        cm = {'L': LASH, 'W': WHITE, 'w': EYEW, '1': iris[0], '2': iris[1], '3': iris[2], '4': iris[3], '5': iris[4],
              'p': iris[4] if glow else PUPIL, 'h': WHITE, 's': sk[1], 'S': sk[0], 'r': (226, 110, 120)}
        if expr in ('closed', 'happy'):
            key = expr
        elif expr == 'shock':
            key = 'shock'
        elif expr == 'crazy':
            key = 'crazy'
        else:
            key = 'open_f' if self.f else 'open_m'
        rows = list(self.EYES[key])
        if expr in ('smile', 'grin') and key.startswith('open'):      # cheeks push the lower lid up
            rows[7] = "..ssssss."; rows[8] = "........."
        stamp(c, x0, y0, rows, cm, flip)
        X = (lambda i: x0 + (8 - i)) if flip else (lambda i: x0 + i)
        if expr in ('angry', 'menace'):                 # heavy lid slanting down to the inner corner
            for i in range(9):
                for r in range(2, int(2 + i * 2.4 / 8) + 1):
                    c.set(X(i), y0 + r, LASH)
            for i in range(2, 8):
                c.set(X(i), y0 + 9, sk[1])
        elif expr == 'sad':                             # lid droops at the outer corner, wet shine
            for i in range(9):
                for r in range(2, int(2 + (8 - i) * 1.8 / 8) + 1):
                    c.set(X(i), y0 + r, LASH)
            c.set(X(5), y0 + 7, WHITE)
        elif expr == 'smirk' and side == 'R':
            for i in range(9):
                c.set(X(i), y0 + 2, LASH)
        if self.f and key.startswith('open'):           # extra outer lashes
            c.set(X(0), y0, LASH); c.set(X(-1), y0 + 1, LASH); c.set(X(-1), y0 + 3, LASH)

    def _brow(self, c, x0, y0, side, expr):
        """Brows go on top of the fringe (anime convention) so expressions always read."""
        flip = side == 'R'
        X = (lambda i: x0 + (8 - i)) if flip else (lambda i: x0 + i)
        br = mix(self.hair[0], LASH, .5)
        bkey = {'angry': 'angry', 'menace': 'angry', 'sad': 'sad', 'shock': 'shock', 'crazy': 'shock'}.get(expr, 'neutral')
        pts = self.BROWS[bkey]
        by = y0 - 5
        for (ax, ay), (bx, by_) in zip(pts, pts[1:]):
            for k in range(0, 11):
                t = k / 10
                xi, yi = ax + (bx - ax) * t, ay + (by_ - ay) * t
                c.set(X(xi), by + yi, br)
                if not self.f and xi > 2:
                    c.set(X(xi), by + yi + 1, br)
        if self.f:
            c.set(X(8), by + pts[-1][1] + 1, br)

    MOUTHS = {
        'neutral': ["SSSSSS", ".ssss."],
        'smile': ["S......S", ".SSSSSS.", "..ssss.."],
        'smirk': [".......S", "SSSSSSS.", ".sss...."],
        'happy': ["S........S", ".DTTTTTTD.", ".DDDDDDDD.", "..DDGGDD..", "...ssss..."],
        'grin': ["S..........S", ".TTtTTtTTtT.", ".DDDDDDDDDD.", "..tTTTTTTt..", "...ssssss..."],
        'menace': ["S............S", ".TTTtTTTtTTTT.", ".DTDDDDDDDDTD.", "..DDDDDDDDDD..", "...tTTTTTTt...", "....ssssss...."],
        'crazy': ["S............S", ".TTTtTTTTtTTT.", ".DDDDDDDDDDDD.", "..DDDGGGGDDD..", "...DDGGGGDD...", "....ssssss...."],
        'shock': ["..SSSS..", ".DDDDDD.", "DDDDDDDD", "DDDGGDDD", ".DDGGDD.", "..ssss.."],
        'angry': ["..SSSS..", ".S....S.", "S......S"],
        'sad': [".SSSSS.", "S.....S"],
        'whisper': ["DD"],
    }

    def _face(self, c, p, hd):
        expr = p['expr']
        sk = self.skin
        glow = p.get('glow')
        iris = ramp(glow) if glow else self.eye
        y0 = 37 + hd
        self._eye(c, 47, y0, 'L', expr, iris, glow)
        self._eye(c, 72, y0, 'R', expr, iris, glow)
        # nose: lit bridge, shaded side, tip
        if self.f:
            c.set(63, 46 + hd, sk[3]); c.set(64, 48 + hd, sk[1]); c.set(65, 48 + hd, sk[0])
        else:
            c.line(65, 43 + hd, 65, 47 + hd, sk[1]); c.set(63, 45 + hd, sk[3]); c.set(63, 46 + hd, sk[3])
            c.set(64, 48 + hd, sk[0]); c.set(65, 48 + hd, sk[0]); c.set(62, 48 + hd, sk[1])
        lip = mix(sk[1], (214, 84, 104), .45) if self.f else sk[1]
        mk = {'neutral': 'neutral', 'closed': 'smile', 'smile': 'smile', 'smirk': 'smirk', 'happy': 'happy', 'grin': 'grin',
              'menace': 'menace', 'crazy': 'crazy', 'shock': 'shock', 'angry': 'angry', 'sad': 'sad'}.get(expr, 'neutral')
        rows = self.MOUTHS[mk]
        cm = {'S': sk[0] if not self.f else mix(sk[0], (170, 50, 70), .3), 's': lip, 'D': (80, 26, 34), 'T': WHITE,
              't': (200, 196, 200), 'G': (196, 90, 100)}
        w = len(rows[0])
        stamp(c, 64 - w // 2, 51 + hd, rows, cm)
        if p.get('blush'):
            pk = mix(sk[2], (236, 120, 140), .5); pk2 = mix(sk[2], (214, 90, 118), .75)
            for bx in (52, 75):
                c.ellipse(bx, 49 + hd, 4.2, 1.6, pk)
                for k in range(3):
                    c.line(bx - 2 + k * 2, 50 + hd, bx - 1 + k * 2, 48 + hd, pk2)
        if p.get('tear'):
            tc = (150, 210, 255)
            c.line(49, 45 + hd, 48, 55 + hd, tc); c.set(50, 47 + hd, (230, 245, 255))
            c.rect(47, 56 + hd, 49, 57 + hd, (110, 180, 245))
        if self.s.get('scar'):
            c.line(77, 29 + hd, 83, 49 + hd, (190, 80, 84)); c.line(78, 29 + hd, 84, 49 + hd, sk[0])
            for k in range(4):
                c.line(77 + k * 1.6, 32 + hd + k * 5, 80 + k * 1.6, 31 + hd + k * 5, mix(sk[2], (255, 220, 220), .35))
        if self.s.get('mask'):
            mkr = ramp(self.s['mask'])
            q = {(x, y) for (x, y) in self.face_px if y >= 46 + hd} | {(x, y) for x in range(52, 76) for y in range(56, 66)}
            form(c, q, mkr, 6, cuts=(-.3, .25, .8, 2))
            c.line(45, 46 + hd, 82, 46 + hd, mkr[3])
            fold = [mkr[0], mkr[0], mkr[1], mkr[2], mkr[2]]
            lock(c, (61, 48 + hd), (57, 54 + hd), (55, 62 + hd), 2.4, 1, fold, tipdark=False)   # tension folds from the nose
            lock(c, (66, 48 + hd), (70, 54 + hd), (72, 62 + hd), 2.4, 1, fold, tipdark=False)
            c.line(62, 47 + hd, 63, 50 + hd, mkr[3]); c.line(58, 59 + hd, 69, 59 + hd, mkr[1])   # bridge light, sag fold
        if p.get('cigar'):
            m = 52 + hd
            br_ = ramp('#8a5230')
            q = mask_capsule(68, m, 80, m - 1, 1.6)
            form(c, q, br_, 2)
            c.line(74, m - 2, 74, m + 1, (200, 40, 40)); c.line(75, m - 2, 75, m + 1, (150, 28, 30))
            c.rect(80, m - 2, 82, m, (255, 140, 50)); c.set(82, m - 2, (255, 230, 140)); c.set(83, m - 1, (200, 200, 200))
            c.set(84, m - 3, (170, 170, 180)); c.set(85, m - 5, (150, 150, 162)); c.set(85, m - 6, (150, 150, 162))
            c.set(84, m - 8, (130, 130, 144))
        if self.s.get('visor') or self.s.get('monocle') or self.s.get('beard'):
            self._face_npc(S2(c), p, hd // 2)


    # ------------------------------------------------------------- hair
    def _cap(self, c, hd, ymax=32, rx=21.5, ry=19.5, cy=36, sides=46, R=None, depth=9, cuts=(-.25, .3, .72, .95)):
        """The hair mass hugging the skull (+ side panels over the temples), volume-shaded."""
        R = R or self.hair
        m = mask_ellipse(63.5, cy + hd, rx, ry, cond=lambda x, y: y <= ymax + hd)
        if sides:
            m |= {(x, y) for y in range(int(26 + hd), int(sides + hd)) for x in list(range(42, 47)) + list(range(81, 86))
                  if ((x + .5 - 63.5) / rx) ** 2 + ((y + .5 - cy - hd) / (ry + 8)) ** 2 <= 1}
        form(c, m, R, depth, cuts=cuts)
        return m

    def _ring(self, c, hd, cy=36, rx=21.5, ry=19.5, a0=200, a1=262, k=.72, cond=None):
        """Anime 'angel ring' highlight, broken into strand segments."""
        D, d, B, Lt, LL = self.hair
        for i, ang in enumerate(range(a0, a1)):
            if (ang // 5) % 4 == 3:
                continue
            a = math.radians(ang)
            x, y = 63.5 + rx * k * math.cos(a), cy + hd + ry * k * math.sin(a)
            if cond is None or cond(x, y):
                c.set(x, y, LL if (ang // 5) % 4 == 1 else Lt)
                c.set(x + .7, y + 1, B)

    def _hair(self, c, st, hd, p):
        h = self.hair
        D, d, B, Lt, LL = h
        hr = dark_ramp(h)
        if st == 'hood':
            return
        if st == 'spiky':
            tips = ((42.5, 10.5), (54.5, 2.5), (63.5, 5), (70.5, 2.5), (86.5, 10.5), (34.5, 22.5), (94.5, 22.5))
            for tx, ty in tips:
                rx_, ry_ = 63.5 + (tx - 63.5) * .38, 30
                sg = -1 if tx < 63.5 else 1
                lock(c, (rx_, ry_ + hd), ((rx_ + tx) / 2 - sg * 2, (ry_ + ty) / 2 + 3 + hd), (tx, ty + hd), 15, 1, h if tx < 70 else hr)
            self._cap(c, hd, ymax=31)
            self._ring(c, hd, a0=205, a1=250)
            for bx, tip, lean in ((47, 41, -3), (55, 38, -2), (63, 37, 1), (71, 38, 2), (79, 41, 3)):
                lock(c, (bx, 21 + hd), (bx + lean * .2, 30 + hd), (bx + lean, tip + hd), 12, 1, h if bx < 68 else hr)
            for bx, tip in ((51, 33), (67, 32)):          # short tufts between the big locks
                lock(c, (bx, 23 + hd), (bx, 28 + hd), (bx + 1, tip + hd), 6, 1, h)
            lock(c, (44, 28 + hd), (41, 40 + hd), (43, 51 + hd), 7, 1, h)
            lock(c, (83, 28 + hd), (86, 40 + hd), (84, 51 + hd), 7, 1, hr)
        elif st == 'long_wavy':
            self._cap(c, hd, ymax=33, sides=0)
            self._ring(c, hd, a0=210, a1=290)
            for p0, ct, p1, w0, w1, R_ in (((44, 30), (40, 46), (45, 62), 9, 7, h), ((45, 62), (49, 74), (42, 88), 7, 2, h),
                                           ((83, 30), (87, 46), (82, 62), 9, 7, hr), ((82, 62), (78, 74), (85, 88), 7, 2, hr)):
                lock(c, (p0[0], p0[1] + hd), (ct[0], ct[1] + hd), (p1[0], p1[1] + hd), w0, w1, R_)
            c.line(43, 34 + hd, 41, 46 + hd, Lt); c.line(42, 47 + hd, 44, 58 + hd, Lt)
            # side-swept bangs from a part over the right eye
            for p0, ct, p1, w0, R_ in (((72, 18), (58, 20), (45, 40), 12, h), ((71, 19), (58, 27), (52, 43), 10, h),
                                       ((74, 19), (66, 30), (61, 38), 8, h), ((76, 19), (82, 26), (83, 40), 9, hr),
                                       ((80, 21), (86, 30), (86, 45), 7, hr)):
                lock(c, (p0[0], p0[1] + hd), (ct[0], ct[1] + hd), (p1[0], p1[1] + hd), w0, 1, R_)
            for k in range(6):
                c.set(66 - k * 3, 20 + hd + k * .4, LL if k % 2 else Lt)
            if self.s.get('flower'):
                f = ramp(self.s['flower'])
                fx_, fy_ = 84.5, 21.5 + hd
                lock(c, (fx_ - 2, fy_ + 3), (fx_ - 6, fy_ + 7), (fx_ - 8, fy_ + 5), 3.5, 1, ramp('#5aa050'))
                for ang in range(-90, 270, 72):
                    a = math.radians(ang)
                    sball(c, fx_ + math.cos(a) * 3.4, fy_ + math.sin(a) * 3.4, 2.8, 2.8, f, spec=.75)
                for ang in range(-54, 306, 72):
                    a = math.radians(ang)
                    c.line(fx_ + math.cos(a) * 1.5, fy_ + math.sin(a) * 1.5, fx_ + math.cos(a) * 4, fy_ + math.sin(a) * 4, f[1])
                sball(c, fx_, fy_, 1.7, 1.7, ramp('#ffd860'), spec=.5)
        elif st == 'topknot':
            self._cap(c, hd, ymax=30, cuts=(-.3, .25, .62, .88))
            sball(c, 63.5, 11 + hd, 9, 7.2, h, spec=.72)
            c.line(56, 9 + hd, 71, 9 + hd, d); c.line(58, 13 + hd, 69, 13 + hd, d)
            c.rect(58, 17 + hd, 69, 19 + hd, D); c.line(58, 17 + hd, 69, 17 + hd, self.accent[1])
            a = self.accent
            c.line(68, 7 + hd, 88, 12 + hd, a[3], 2); c.line(68, 6 + hd, 87, 11 + hd, a[4])
            sball(c, 89, 12.5 + hd, 2.4, 2.4, a, spec=.6)
            lock(c, (63, 19 + hd), (52, 21 + hd), (45, 42 + hd), 12, 2, h)
            lock(c, (64, 19 + hd), (75, 21 + hd), (82, 42 + hd), 12, 2, hr)
            c.line(63, 18 + hd, 63, 24 + hd, D); c.line(64, 18 + hd, 64, 24 + hd, D)
            for k in range(3):
                c.line(60 - k * 4, 22 + hd, 50 - k * 2, 38 + hd, d)
                c.line(68 + k * 4, 22 + hd, 77 + k * 2, 38 + hd, D)
            c.line(55, 21 + hd, 47, 33 + hd, Lt)
            lock(c, (47, 34 + hd), (42, 48 + hd), (44, 62 + hd), 3.4, 1, h)
        elif st == 'messy':
            for p0, p1, w in (((48, 26), (36.5, 16.5), 11), ((80, 26), (90.5, 16.5), 11), ((60, 22), (56.5, 2.5), 12),
                              ((54, 24), (44.5, 8.5), 11), ((72, 24), (82.5, 8.5), 11)):
                ct = ((p0[0] + p1[0]) / 2 + 2, (p0[1] + p1[1]) / 2 + 2)
                lock(c, (p0[0], p0[1] + hd), (ct[0], ct[1] + hd), (p1[0], p1[1] + hd), w, 1, h if p1[0] < 66 else hr)
            self._cap(c, hd, ymax=31)
            self._ring(c, hd, a0=215, a1=255)
            lock(c, (66, 18 + hd), (68, 6 + hd), (77, 1 + hd), 3.4, 1, h)          # ahoge
            for bx, tip in ((45, 38), (50, 41), (55, 36), (61, 40), (67, 36), (73, 41), (78, 37), (83, 42)):
                tx = bx + (-3 if bx < 63 else 3)
                lock(c, (bx, 22 + hd), (bx, 30 + hd), (tx, tip + hd), 8, 1, h if bx < 68 else hr)
            s_ = ramp(self.s.get('streak', '#e8e8f0'))
            lock(c, (57, 19 + hd), (53, 28 + hd), (51, 40 + hd), 5, 1, s_)
            lock(c, (54, 12 + hd), (55, 16 + hd), (57, 21 + hd), 4, 4, s_, tipdark=False)
        elif st == 'horror_long':
            self._cap(c, hd, ymax=34, R=[D, D, d, B, Lt], cuts=(-.2, .55, .9, .99))
            for x in list(range(41, 61, 3)) + list(range(73, 89, 3)):
                R_ = [D, D, d, d, B] if (x // 3) % 2 else [D, D, D, d, B]
                lock(c, (x, 22 + hd), (x + (1 if x < 63 else -1), 44 + hd), (x + (x % 3) - 1, 62 + (x * 7) % 9 + hd), 4.6, 2.2, R_, tipdark=False)
            c.line(44, 18 + hd, 52, 15 + hd, Lt)
            ey = ramp(p['glow']) if p.get('glow') else self.eye
            stamp(c, 62, 38 + hd, [".LLLLLL..", "LwWWWWWwL", "WWW2h2WWW", "WWW3p3WWW", "WWW454WWr", ".wWWWWWw.", "..SSSSS.."],
                  {'L': LASH, 'W': (226, 224, 226), 'w': EYEW, '2': ey[1], '3': ey[2], '4': ey[3], '5': ey[4], 'h': WHITE,
                   'p': ey[4] if p.get('glow') else PUPIL, 'r': (200, 60, 70), 'S': self.skin[0]})
            c.line(60, 22 + hd, 60, 66 + hd, D); c.line(71, 22 + hd, 72, 66 + hd, D)
        elif st == 'undercut':
            shaved = mix(D, self.skin[1], .3)
            m = mask_ellipse(63.5, 36 + hd, 21, 19.5, cond=lambda x, y: y <= 32 + hd)
            m |= {(x, y) for y in range(int(26 + hd), int(42 + hd)) for x in list(range(42, 46)) + list(range(82, 86))}
            flatpaint(c, m, shaved)
            for (x, y) in m:
                if x > 76:
                    c.set(x, y, mix(D, self.skin[0], .3))
            top = mask_poly([(44, 26 + hd), (49, 15 + hd), (62, 10 + hd), (77, 12 + hd), (87, 20 + hd), (89, 32 + hd),
                             (85, 46 + hd), (80, 33 + hd), (66, 26 + hd), (52, 27 + hd)])
            form(c, top, h, 7)
            for p0, ct, p1, w0 in (((48, 19), (70, 12), (87, 34), 7), ((53, 24), (72, 20), (85, 44), 6), ((46, 25), (60, 22), (74, 28), 5)):
                lock(c, (p0[0], p0[1] + hd), (ct[0], ct[1] + hd), (p1[0], p1[1] + hd), w0, 1, h)
            n = ramp(self.s.get('neon', '#ff2fa0'))
            lock(c, (50, 16 + hd), (70, 11 + hd), (88, 27 + hd), 3, 1, n, tipdark=False)
            c.line(56, 14 + hd, 66, 12 + hd, n[4])
            if self.f:
                lock(c, (84, 30 + hd), (89, 46 + hd), (84, 60 + hd), 7, 1, hr)
        elif st == 'short':
            self._cap(c, hd, ymax=31, sides=44)
            self._ring(c, hd, a0=215, a1=255)
            for bx in (46, 53, 60, 67, 74, 81):
                lock(c, (bx, 23 + hd), (bx, 29 + hd), (bx + (2 if bx > 63 else -2), 34 + hd), 9, 1, h if bx < 68 else hr)
        elif st == 'slick':
            peak = lambda x: 26 + 3.5 * max(0, 1 - abs(x + .5 - 63.5) / 7)
            sk_ = self.skin
            m = mask_ellipse(63.5, 35 + hd, 21, 19.5, cond=lambda x, y: y <= (peak(x) if 48 < x < 79 else 36) + hd)
            m |= {(x, y) for y in range(int(28 + hd), int(45 + hd)) for x in list(range(42, 46)) + list(range(82, 86))}
            form(c, m, h, 9, cuts=(-.3, .15, .55, .85))
            for x0, col in ((47, Lt), (51, LL), (55, Lt), (60, B), (68, d), (74, D), (79, D)):   # combed-back sheen
                for k in range(24):
                    x, y = bez((x0, peak(x0) + hd - .5), (x0 + (x0 - 63.5) * .25, 21 + hd), (63.5 + (x0 - 63.5) * .5, 15 + hd), k / 23)
                    if (int(x), int(y)) in m:
                        c.set(x, y, col)
            sh = [mix(sk_[1], D, .14), mix(sk_[2], D, .12)]
            for (x, y) in self.face_px:                    # flat five-o'clock shadow on the jaw (no speckle)
                yy = y - hd
                if yy >= 49 and c.get(x, y) in sk_ and abs(x + .5 - 63.5) > 3.5 - (yy - 55) * 2 and not (55 <= x <= 72 and 50 <= yy <= 54):
                    c.set(x, y, sh[0] if c.get(x, y) in (sk_[0], sk_[1]) else sh[1])
        else:
            self._hair_npc(S2(c), st, hd // 2)

    # ------------------------------------------------------------- hats
    def _hat(self, c, hat, hd, p):
        hc = self.hatc
        sk = self.skin
        if hat not in ('fedora', 'beanie', 'hood'):
            return self._hat_npc(S2(c), hat, hd // 2)
        if hat == 'fedora':
            band = self.accent
            for x in range(42, 47):                       # hair at the temples under the brim
                c.line(x, 28 + hd, x, 42 + hd, self.hair[2])
            for x in range(81, 86):
                c.line(x, 28 + hd, x, 42 + hd, self.hair[1])
            brim = mask_ellipse(63.5, 25 + hd, 34, 6.4)
            form(c, brim, hc, 5, cuts=(-.4, .2, .7, .93))
            c.ellipse(63.5, 26.4 + hd, 33, 5, hc[0], cond=lambda x, y: y >= 28 + hd)
            top = lambda x: 8 + 2.2 * math.exp(-((x + .5 - 63.5) / 3.2) ** 2) - 1.5 * (abs(x + .5 - 63.5) / 19) ** 2 \
                + 2.5 * max(0, abs(x + .5 - 63.5) - 15) / 4
            crown = {(x, y) for x in range(45, 83) for y in range(int(4 + hd), int(25 + hd))
                     if y >= top(x) + hd and abs(x + .5 - 63.5) <= 18.5 - max(0, 14 + hd - y) * .25}
            def crown_h(x, y):
                u = max(-1.0, min(1.0, (x - 63.5) / 19.5))
                v = 9 * math.sqrt(1 - u * u)
                v -= 2.0 * math.exp(-((x - 63.5) / 1.7) ** 2) * max(0.0, min(1.0, (17 + hd - y) / 4))
                v -= .5 * abs(x - 63.5) / 19.5 * max(0.0, (13 + hd - y) / 6)    # crown tapers in at the top
                return v
            relief(c, crown, hc, crown_h, cuts=(-.25, .25, .66, .9))
            bm = {(x, y) for (x, y) in crown if 17 + hd <= y <= 22 + hd}
            form(c, bm, band, 2, cuts=(-.3, .3, .8, 2))
            c.rect(48, 17 + hd, 52, 22 + hd, band[1]); c.line(48, 17 + hd, 52, 17 + hd, band[3])
            c.line(49, 9 + hd, 54, 8 + hd, hc[4])
            for x in range(31, 97):                       # brim front edge catches the light
                y = 25 + hd + 6.4 * math.sqrt(max(0, 1 - ((x + .5 - 63.5) / 34) ** 2))
                if x < 64:
                    c.set(x, y - 1, hc[3])
        elif hat == 'beanie':
            for x in range(42, 47):
                c.line(x, 30 + hd, x, 44 + hd, self.hair[2])
            for x in range(81, 86):
                c.line(x, 30 + hd, x, 44 + hd, self.hair[1])
            dome = mask_ellipse(63.5, 30 + hd, 22.5, 22, cond=lambda x, y: y <= 26 + hd)
            form(c, dome, hc, 9)
            for x in range(44, 84, 4):
                for (xx, yy) in dome:
                    if xx == x and yy > 10 + hd:
                        c.set(xx, yy, hc[1] if c.get(xx, yy) != hc[0] else hc[0])
            cuff = mask_poly([(41, 23 + hd), (86, 23 + hd), (87, 33 + hd), (40, 33 + hd)])
            form(c, cuff, dark_ramp(hc), 3, cuts=(-.4, .2, .7, .95))
            for x in range(41, 87, 2):
                c.line(x, 24 + hd, x, 32 + hd, hc[0] if x % 4 == 1 else hc[1])
            c.line(41, 23 + hd, 86, 23 + hd, hc[3]); c.line(40, 33 + hd, 87, 33 + hd, hc[0])
            c.line(50, 12 + hd, 58, 9 + hd, hc[4]); c.line(48, 15 + hd, 51, 13 + hd, hc[3])
        elif hat == 'hood':
            cl = self.cloak
            void = lambda x, y: ((x + .5 - 63.5) / 18.5) ** 2 + ((y + .5 - 45 - hd) / 19.5) ** 2 <= 1
            hood = mask_ellipse(63.5, 38 + hd, 30, 31, cond=lambda x, y: y <= 64 + hd) | mask_poly(
                [(56, 3 + hd), (71, 3 + hd), (82, 14 + hd), (45, 14 + hd)])
            hood = {q for q in hood if not void(*q)}
            form(c, hood, cl, 11)
            rim = {q for q in mask_ellipse(63.5, 45 + hd, 21, 22) if not void(*q) and q[1] < 60 + hd}
            for q in rim:
                c.set(q[0], q[1], cl[0] if q[0] > 60 else cl[1])
            c.line(38, 30 + hd, 50, 10 + hd, cl[3]); c.line(41, 32 + hd, 52, 13 + hd, cl[4])
            for (x, y) in mask_ellipse(63.5, 45 + hd, 18.5, 19.5):
                yy = y - 25 - hd
                c.set(x, y, (24, 18, 34) if yy < 3 else ((16, 12, 24) if yy < 9 else (10, 8, 16)))
            g = ramp(p['glow']) if p.get('glow') else self.eye
            ex = p['expr']
            for x0, side in ((52, 'L'), (69, 'R')):
                if ex in ('closed',):
                    c.line(x0, 46 + hd, x0 + 6, 46 + hd, g[1]); continue
                if ex == 'happy':
                    for k in range(7):
                        c.set(x0 + k, 46 + hd - (3 - abs(k - 3)) * .7, g[3])
                    continue
                q = mask_ellipse(x0 + 3.5, 45.5 + hd, 4.2, 2.3)
                for (x, y) in q:
                    dd = ((x + .5 - x0 - 3.5) / 4.2) ** 2 + ((y + .5 - 45.5 - hd) / 2.3) ** 2
                    c.set(x, y, g[4] if dd < .3 else (g[3] if dd < .65 else g[2]))
                if ex in ('menace', 'angry', 'crazy'):     # slanted, angrier
                    for k in range(9):
                        yy = 43 + hd + (k / 8 * 3 if side == 'L' else (8 - k) / 8 * 3)
                        c.set(x0 - 1 + k, yy, (16, 12, 24)); c.set(x0 - 1 + k, yy - 1, (16, 12, 24))
            if ex in ('menace', 'grin', 'crazy'):
                for x in range(54, 74):
                    yy = 54 + hd - (abs(x + .5 - 63.5) / 10) ** 2 * 2.5
                    c.set(x, yy, (220, 214, 204) if x % 3 else (150, 140, 144))
                    c.set(x, yy + 1, (220, 214, 204) if x % 3 == 1 else (60, 20, 30))
                    c.set(x, yy + 2, (60, 20, 30))


    # ------------------------------------------------ NPC-only parts (npcgen preview): old 64-space code on S2
    def _torso_npc(self, c, st, p):
        t, a, sk = self.top, self.accent, self.skin
        z = Z(c)
        if st == 'rags':
            z.rect(12, 15, 19, 16, sk[2])
            for x in range(11, 21, 3):
                z.set(x, 22, None); z.set(x + 1, 21, t[0])
            c.line(24, 36, 37, 43, t[1]); c.line(25, 36, 38, 43, t[0])
        elif st == 'tunic':
            z.rect(14, 15, 17, 15, sk[2]); z.set(15, 16, sk[1]); z.set(16, 16, sk[1])
            z.set(13, 15, t[3]); z.set(18, 15, t[1])
            z.rect(11, 21, 20, 24, t[2]); z.rect(11, 21, 11, 24, t[3]); z.rect(19, 21, 20, 24, t[1])
            z.rect(11, 24, 20, 24, a[1]); z.rect(11, 24, 13, 24, a[2])
            z.rect(11, 20, 20, 20, self.boots[2]); z.rect(11, 20, 12, 20, self.boots[3]); z.rect(15, 20, 16, 20, a[4])
            c.line(26, 33, 25, 39, t[1]); c.line(37, 33, 38, 39, t[1])
        elif st == 'vest':
            sh = ramp(self.s.get('shirt', '#e0d8c4'))
            z.poly([(14, 15), (18, 15), (17, 19), (15, 19)], sh[2]); z.set(14, 15, sh[3])
            z.line(13, 15, 15, 19, t[3]); z.line(18, 15, 16, 19, t[0])
            z.rect(15, 20, 16, 22, t[1])
            c.set(31, 41, a[4]); c.set(31, 45, a[3]); c.set(25, 39, a[2]); c.set(27, 39, a[2])
        elif st == 'apron':
            ap = ramp(self.s.get('apron', '#e6dfcc'))
            z.rect(14, 15, 17, 15, sk[2])
            z.line(13, 15, 13, 17, ap[1]); z.line(18, 15, 18, 17, ap[1])
            z.rect(13, 17, 18, 21, ap[2]); z.rect(12, 21, 19, 26, ap[2])
            z.rect(13, 17, 13, 21, ap[3]); z.rect(12, 21, 12, 26, ap[3]); z.rect(19, 21, 19, 26, ap[1])
            z.rect(12, 26, 19, 26, ap[1]); z.rect(11, 20, 20, 20, ap[1]); z.rect(15, 23, 17, 24, ap[1])
            c.line(29, 44, 28, 51, ap[1]); c.line(35, 44, 36, 51, ap[1])
        elif st == 'uniform':
            z.rect(13, 15, 18, 15, a[2]); z.set(13, 15, a[3]); z.rect(15, 15, 16, 15, sk[1])
            c.line(31, 32, 31, 41, t[1])
            for bx, by in ((27, 35), (27, 39), (36, 35), (36, 39)):
                c.rect(bx, by, bx + 1, by + 1, a[2]); c.set(bx, by, a[4])
            z.rect(11, 21, 20, 21, self.boots[1]); z.rect(15, 21, 16, 21, a[3])
            z.rect(10, 15, 11, 15, a[3]); z.rect(20, 15, 21, 15, a[2])
        elif st == 'tee':
            c.ellipse(31.5, 30.5, 4.5, 2.5, sk[2]); c.set(31, 32, sk[1]); c.set(32, 32, sk[1])
            c.line(26, 30, 28, 33, t[3]); c.line(37, 30, 35, 33, t[1])
            c.rect(28, 36, 35, 39, a[2]); c.rect(28, 36, 35, 36, a[4]); c.rect(28, 39, 35, 39, a[1])
            c.line(25, 40, 27, 44, t[1]); c.line(38, 40, 36, 44, t[1])

    def _face_npc(self, c, p, hd):
        sk = self.skin
        y0 = 18 + hd
        m = 26 + hd
        if self.s.get('visor'):
            n = ramp(self.s['visor'])
            c.rect(21, y0, 42, y0 + 3, n[2]); c.rect(21, y0, 42, y0, n[4]); c.line(24, y0 + 2, 28, y0 + 1, n[4])
        if self.s.get('monocle'):
            c.ellipse(37.5, y0 + 2.5, 3, 3, self.accent[3], cond=lambda x, y: ((x - 37.5) / 2.2) ** 2 + ((y - y0 - 2.5) / 2.2) ** 2 > 1)
        beard = self.s.get('beard')
        if beard:
            hr = self.hair
            z = Z(c)
            h2 = hd / 2
            if beard == 'stubble':
                sc = mix(sk[1], hr[1], 0.4)
                for y in range(26 + hd, 30 + hd):
                    for x in range(24, 40):
                        if (x + y) % 2 == 0 and c.get(x, y) in (sk[1], sk[2]):
                            c.set(x, y, sc)
            if beard in ('moustache', 'goatee'):
                c.rect(28, 25 + hd, 35, 26 + hd, hr[1]); c.rect(28, 25 + hd, 31, 25 + hd, hr[2])
                c.set(27, 27 + hd, hr[1]); c.set(36, 27 + hd, hr[0])
            if beard == 'goatee':
                c.rect(30, 29 + hd, 33, 31 + hd, hr[2]); c.rect(32, 29 + hd, 33, 31 + hd, hr[1])
            if beard in ('full', 'long'):
                z.rect(11, 10 + h2, 11, 13 + h2, hr[2]); z.rect(20, 10 + h2, 20, 13 + h2, hr[1])
                z.rect(12, 12 + h2, 19, 14 + h2, hr[2]); z.rect(13, 15 + h2, 18, 15 + h2, hr[1])
                z.rect(17, 12 + h2, 19, 14 + h2, hr[1])
                for x in range(24, 40, 3):
                    c.line(x, 25 + hd, x + 1, 30 + hd, hr[3] if x < 32 else hr[0])
                c.rect(30, m, 33, m, sk[0])
            if beard == 'long':
                z.poly([(12, 15 + h2), (20, 15 + h2), (18, 21 + h2), (14, 21 + h2)], hr[2])
                z.poly([(17, 15 + h2), (20, 15 + h2), (18, 21 + h2), (17, 21 + h2)], hr[1])
                z.rect(15, 21 + h2, 16, 22 + h2, hr[1])
                for x in (28, 31, 34):
                    c.line(x, 32 + hd, x + 1, 42 + hd, hr[3] if x < 32 else hr[0])

    def _glasses(self, c, kind, hd):
        y0 = 18 + hd
        if kind == 'round':
            for x0 in (22, 34):
                c.ellipse(x0 + 3.5, y0 + 2.5, 3.8, 3.4, GLASS, cond=lambda x, y, x0=x0: ((x - x0 - 3.5) / 2.8) ** 2 + ((y - y0 - 2.5) / 2.4) ** 2 > 1)
                c.set(x0 + 2, y0 + 1, (214, 238, 248))
            c.rect(29, y0 + 1, 34, y0 + 1, GLASS); c.rect(19, y0 + 1, 22, y0 + 1, GLASS); c.rect(41, y0 + 1, 44, y0 + 1, GLASS)
        elif kind == 'shades':
            c.rect(22, y0, 29, y0 + 4, GLASS); c.rect(34, y0, 41, y0 + 4, GLASS)
            c.set(22, y0 + 4, None); c.set(29, y0 + 4, None); c.set(34, y0 + 4, None); c.set(41, y0 + 4, None)
            c.rect(20, y0, 43, y0, GLASS)
            c.line(24, y0 + 3, 26, y0 + 1, (120, 120, 150)); c.line(36, y0 + 3, 38, y0 + 1, (120, 120, 150))
        elif kind == 'eyepatch':
            c.ellipse(37.5, y0 + 2.5, 3.6, 3.2, GLASS); c.line(20, y0 - 6, 35, y0, GLASS); c.line(40, y0, 43, y0 - 2, GLASS)
            c.set(36, y0 + 1, (70, 64, 80))

    def _hair_npc(self, c, st, hd):
        D, d, B, Lt, LL = self.hair
        sk = self.skin
        z = Z(c)
        h = hd / 2

        def cap(rx=6.0, ry=4.6, ymax=7, col=B, dark=d):
            z.ellipse(15.5, 7.5 + h, rx, ry, col, cond=lambda x, y: y <= ymax + h)
            z.ellipse(15.5, 7.5 + h, rx, ry, dark, cond=lambda x, y: x >= 19 and y <= ymax + h)
            c.line(24, 8 + hd, 29, 6 + hd, Lt)

        def sides(y1=10):
            z.rect(10, 7 + h, 10, y1 + h, B); z.rect(21, 7 + h, 21, y1 + h, d)

        if st == 'bald':
            c.line(25, 10 + hd, 28, 9 + hd, sk[4]); c.set(24, 12 + hd, sk[3]); c.set(29, 9 + hd, sk[3])
        elif st == 'balding':
            z.rect(10, 7 + h, 10, 11 + h, B); z.rect(21, 7 + h, 21, 11 + h, d)
            z.rect(11, 6 + h, 11, 8 + h, B); z.rect(20, 6 + h, 20, 8 + h, d)
            z.set(9, 9 + h, B); z.set(22, 9 + h, d)
            c.line(25, 10 + hd, 28, 9 + hd, sk[4])
        elif st == 'bob':
            cap(6.4, 5.0)
            z.rect(11, 6 + h, 20, 7 + h, B); z.rect(19, 6 + h, 20, 7 + h, d)
            z.rect(9, 7 + h, 10, 14 + h, B); z.rect(21, 7 + h, 22, 14 + h, d)
            z.set(11, 14 + h, B); z.set(11, 13 + h, B); z.set(20, 14 + h, d); z.set(20, 13 + h, d)
            for x in range(24, 40, 3):
                c.line(x, 12 + hd, x, 15 + hd, D)
            c.line(19, 18 + hd, 19, 26 + hd, Lt)
        elif st == 'ponytail':
            cap()
            z.poly([(10, 5 + h), (18, 4 + h), (13, 8 + h), (10, 9 + h)], B)
            z.poly([(18, 4 + h), (21, 5 + h), (21, 8 + h), (19, 7 + h)], d)
            sides(11)
            c.line(22, 12 + hd, 27, 9 + hd, Lt)
        elif st == 'bun':
            cap(6.0, 4.8)
            sball(c, 31.5, 4.5 + hd, 5.4, 4, self.hair, spec=.7)
            z.poly([(10, 5 + h), (15, 4 + h), (12, 8 + h), (10, 9 + h)], B)
            z.poly([(16, 4 + h), (21, 5 + h), (21, 9 + h), (19, 8 + h)], d)
            sides(10)
        elif st == 'twin_buns':
            cap(6.0, 4.6)
            sball(c, 19.5, 7.5 + hd, 4.8, 4.8, self.hair, spec=.7); sball(c, 43.5, 7.5 + hd, 4.8, 4.8, [D, D, d, B, Lt])
            z.set(11, 5 + h, self.accent[3]); z.set(20, 5 + h, self.accent[2])
            z.rect(11, 6 + h, 20, 6 + h, B)
            for x in (11, 13, 14, 17, 18, 20):
                z.set(x, 7 + h, B if x < 17 else d)
            sides(11)
        elif st == 'braids':
            cap(6.0, 4.7)
            z.poly([(10, 5 + h), (15, 4 + h), (12, 8 + h), (10, 9 + h)], B)
            z.poly([(16, 4 + h), (21, 5 + h), (21, 9 + h), (19, 8 + h)], d)
            c.line(31, 7 + hd, 31, 11 + hd, D)
            for y in range(16, 42, 3):                                   # plaited segments
                for x0, R in ((16, (Lt, B, d)), (44, (B, d, D))):
                    c.rect(x0, y + hd, x0 + 3, y + 2 + hd, R[1]); c.set(x0, y + hd, R[0]); c.rect(x0 + 1, y + 2 + hd, x0 + 3, y + 2 + hd, R[2])
            c.rect(16, 42 + hd, 19, 43 + hd, self.accent[3]); c.rect(44, 42 + hd, 47, 43 + hd, self.accent[2])
            c.rect(17, 44 + hd, 18, 45 + hd, B); c.rect(45, 44 + hd, 46, 45 + hd, d)
        elif st == 'mohawk':
            sh = mix(sk[1], D, 0.45)
            cap(5.6, 4.2, 6, sh, mix(sk[0], D, 0.5))
            for k, x in enumerate(range(28, 36, 2)):
                clump(c, x - .5, 15 + hd, x + 2.5, 15 + hd, x + 1, 0 + hd + (k % 2), self.hair if x < 32 else [D, D, d, B, Lt])
            c.rect(30, 14 + hd, 33, 17 + hd, B)
        elif st == 'curly':
            for k, (x, y) in enumerate(((17, 9), (22, 4), (28, 2), (35, 2), (41, 4), (46, 9), (16, 16), (47, 16), (24, 9), (31, 7), (38, 9),
                                         (19, 19), (44, 19), (27, 13), (35, 13))):
                sball(c, x + .5, y + hd + .5, 3.6, 3.4, self.hair if x < 34 else [D, D, d, B, Lt], hi=.4, spec=.85)
        elif st == 'long_straight':
            cap(6.2, 4.8)
            z.rect(11, 6 + h, 20, 7 + h, B); z.rect(19, 6 + h, 20, 7 + h, d)
            z.rect(9, 7 + h, 10, 20 + h, B); z.rect(21, 7 + h, 22, 20 + h, d)
            c.rect(18, 18 + hd, 18, 33 + hd, Lt)
            for x in range(23, 41, 3):
                c.line(x, 12 + hd, x, 15 + hd, D if x > 31 else d)
        elif st == 'parted':
            cap(6.0, 4.7)
            z.poly([(10, 5 + h), (18, 4 + h), (14, 8 + h), (10, 9 + h)], B)
            z.poly([(18, 4 + h), (21, 5 + h), (21, 9 + h), (19, 8 + h)], d)
            c.line(37, 7 + hd, 35, 13 + hd, D)
            sides(10)

    def _hat_npc(self, c, hat, hd):
        hc, a, m, sk = self.hatc, self.accent, self.metal, self.skin
        z = Z(c)
        h = hd / 2

        def shade_face(y):
            for x in range(20, 44):
                for yy in (2 * y + hd, 2 * y + 1 + hd):
                    if c.get(x, yy) in (sk[2], sk[3], sk[4]):
                        c.set(x, yy, sk[1])

        if hat == 'helmet':
            sball(c, 31.5, 14.5 + hd, 13.2, 12, m, cond=lambda x, y: y <= 15 + hd, spec=.75)
            z.rect(9, 7 + h, 22, 8 + h, m[1]); z.rect(9, 7 + h, 20, 7 + h, m[3]); c.rect(18, 17 + hd, 45, 17 + hd, m[0])
            z.rect(9, 9 + h, 10, 12 + h, m[2]); z.rect(21, 9 + h, 22, 12 + h, m[1])
            z.set(10, 13 + h, m[1]); z.set(21, 13 + h, m[0])
            c.rect(30, 18 + hd, 33, 23 + hd, m[2]); c.rect(30, 18 + hd, 30, 23 + hd, m[3])        # nasal
            for x in (21, 27, 36, 42):
                c.set(x, 15 + hd, m[0])                                                          # rivets
            z.rect(15, 0 + h, 16, 2 + h, a[2]); c.rect(30, 0 + hd, 31, 1 + hd, a[4])
        elif hat == 'conical':
            z.poly([(15, 0 + h), (17, 0 + h), (26, 7 + h), (6, 7 + h)], hc[2])
            z.poly([(15, 0 + h), (16, 0 + h), (11, 7 + h), (6, 7 + h)], hc[3])
            z.poly([(17, 1 + h), (18, 1 + h), (26, 7 + h), (22, 7 + h)], hc[1])
            for k in range(-6, 7, 2):                                                           # weave ribs
                c.line(32, 1 + hd, 32 + k * 3.3, 14 + hd, hc[1] if k else hc[3])
            z.rect(6, 7 + h, 25, 7 + h, hc[0]); c.set(31, 0 + hd, hc[4])
            shade_face(8)
        elif hat == 'cap':
            sball(c, 31.5, 13.7 + hd, 13, 9.6, hc, cond=lambda x, y: y <= 13 + hd)
            c.rect(20, 12 + hd, 43, 13 + hd, hc[1]); c.ellipse(27, 15 + hd, 9, 1.8, hc[0]); c.ellipse(27, 14.6 + hd, 8.5, 1.2, hc[1])
            c.rect(30, 8 + hd, 33, 11 + hd, a[3]); c.set(30, 8 + hd, a[4]); c.set(33, 11 + hd, a[1])
            c.line(31, 4 + hd, 31, 12 + hd, hc[1])
            shade_face(8)
        elif hat == 'tophat':
            z.rect(11, 0 + h, 20, 5 + h, hc[2]); z.rect(11, 0 + h, 12, 5 + h, hc[3]); z.rect(19, 0 + h, 20, 5 + h, hc[1])
            z.rect(11, 0 + h, 20, 0 + h, hc[3]); c.line(24, 2 + hd, 24, 8 + hd, hc[4])
            z.rect(11, 4 + h, 20, 5 + h, a[2]); z.rect(11, 4 + h, 12, 4 + h, a[3]); z.rect(19, 4 + h, 20, 5 + h, a[1])
            c.ellipse(31.5, 13.5 + hd, 16, 1.8, hc[2]); c.ellipse(24, 13 + hd, 7, 1, hc[3]); c.rect(18, 15 + hd, 45, 15 + hd, hc[0])
            shade_face(8)
        elif hat == 'crown':
            z.rect(11, 3 + h, 20, 5 + h, a[2]); z.rect(11, 5 + h, 20, 5 + h, a[1]); z.rect(19, 3 + h, 20, 4 + h, a[1])
            for x in (22, 31, 41):
                clump(c, x - 2.5, 7 + hd, x + 2.5, 7 + hd, x, 0 + hd, a)
                c.set(x, 1 + hd, a[4])
            c.rect(24, 7 + hd, 27, 7 + hd, a[4])
            c.rect(30, 7 + hd, 33, 9 + hd, (214, 48, 70)); c.set(30, 7 + hd, (255, 140, 150))
        elif hat == 'headband':
            c.rect(20, 12 + hd, 43, 14 + hd, a[2]); c.rect(20, 12 + hd, 25, 12 + hd, a[3]); c.rect(38, 13 + hd, 43, 14 + hd, a[1])
            capsule(c, 44, 14 + hd, 49, 21 + hd, 2.4, a); capsule(c, 44, 16 + hd, 47, 25 + hd, 2, [a[0], a[0], a[1], a[2], a[3]])
        elif hat == 'bandana':
            sball(c, 31.5, 14.9 + hd, 12.6, 10, hc, cond=lambda x, y: y <= 13 + hd)
            c.rect(20, 12 + hd, 43, 13 + hd, hc[1])
            for x, y in ((24, 8), (30, 6), (36, 10), (28, 10), (34, 6), (40, 8)):
                c.set(x, y + hd, hc[4]); c.set(x + 1, y + hd + 1, hc[3])
            capsule(c, 44, 13 + hd, 48, 17 + hd, 3, hc); capsule(c, 45, 16 + hd, 47, 21 + hd, 2.4, [hc[0], hc[0], hc[1], hc[2], hc[3]])
        elif hat == 'witch':
            z.poly([(10, 5 + h), (22, 5 + h), (20, 0 + h), (17, 0 + h)], hc[2])
            z.poly([(10, 5 + h), (13, 5 + h), (18, 0 + h), (17, 0 + h)], hc[3])
            z.poly([(19, 2 + h), (21, 2 + h), (22, 5 + h), (20, 5 + h)], hc[1])
            capsule(c, 40, 1 + hd, 45, 3 + hd, 2.4, hc)
            z.rect(11, 4 + h, 20, 4 + h, a[2]); c.rect(30, 8 + hd, 33, 9 + hd, a[4])
            c.ellipse(31.5, 12 + hd, 18, 3.2, hc[1]); c.ellipse(31.5, 11.4 + hd, 17.2, 2.4, hc[2]); c.ellipse(24, 11 + hd, 8, 1.2, hc[3])
            c.rect(18, 15 + hd, 45, 15 + hd, hc[0])
            shade_face(8)
        elif hat == 'cowl':
            face = lambda x, y: ((x - 31.5) / 9.8) ** 2 + ((y - 21.3 - hd) / 9.4) ** 2 <= 1.0
            sball(c, 31.5, 17.7 + hd, 14.6, 15.2, hc, cond=lambda x, y: not face(x, y))
            c.ellipse(31.5, 21.3 + hd, 11.8, 11.4, hc[0], cond=lambda x, y: not face(x, y) and y <= 24 + hd)
            c.line(20, 10 + hd, 26, 4 + hd, hc[3]); c.set(28, 4 + hd, hc[4])
            z.rect(11, 15 + h, 20, 16 + h, hc[2]); z.rect(18, 15 + h, 20, 16 + h, hc[1])
            z.rect(11, 17 + h, 20, 17 + h, hc[1]); c.rect(30, 32 + hd, 33, 33 + hd, a[3]); c.set(30, 32 + hd, a[4])
            shade_face(6); shade_face(7)



# --------------------------------------------------------------------- items
def _hand(p, side):
    return arm_pts(p['arms'][0 if side == 'L' else 1], side)[2]


def _flames(c, x, y, ux, uy, n, g, seed=0):
    """Little licking flames along a direction: tapered locks leaning up."""
    for i in range(n):
        k = (i * 7 + seed) % 5
        L = 4 + k
        lock(c, (x, y), (x + ux * L * .5 + (k - 2) * .4, y + uy * L * .5 - L * .4), (x + ux * L + (k - 2) * .6, y + uy * L - L * .7),
             2.6, .6, g, tipdark=False)


def _blade(c, hx, hy, ux, uy, L, wdt, col, a, grip, guard, glow=None, kind=''):
    px, py = -uy, ux
    gr = ramp(grip)
    # grip with wrap bands + pommel
    limb(c, (hx - ux * 10, hy - uy * 10), (hx, hy), 2.4, 2.4, gr)
    for k in (2, 5, 8):
        c.line(hx - ux * k - px * 2, hy - uy * k - py * 2, hx - ux * k + px * 2, hy - uy * k + py * 2, gr[0])
    sball(c, hx - ux * 12, hy - uy * 12, 2.6, 2.6, a, spec=.6)
    # crossguard with a gem
    q = mask_capsule(hx + ux * 2 - px * guard, hy + uy * 2 - py * guard, hx + ux * 2 + px * guard, hy + uy * 2 + py * guard, 2.2)
    form(c, q, a, 2.5, cuts=(-.2, .3, .7, .9))
    sx, sy = hx + ux * 4.5, hy + uy * 4.5
    ex, ey = hx + ux * L, hy + uy * L
    hw = wdt / 2
    bl = mask_poly([(sx - px * hw, sy - py * hw), (sx + px * hw, sy + py * hw), (ex + px * hw * .75, ey + py * hw * .75),
                    (ex + ux * wdt * 1.1, ey + uy * wdt * 1.1), (ex - px * hw * .75, ey - py * hw * .75)])
    for (x, y) in bl:                                    # two-plane blade: lit bevel / shaded bevel / edge glint
        s = ((x + .5 - sx) * px + (y + .5 - sy) * py) / max(hw, 1)
        lit = s * (px * LIGHT[0] + py * LIGHT[1]) > 0
        col_ = col[3] if lit else col[1]
        if abs(s) > .72:
            col_ = col[4] if lit else col[2]
        c.set(x, y, col_)
    if wdt >= 6:   # fuller
        c.line(sx + ux * 3, sy + uy * 3, ex - ux * 10, ey - uy * 10, col[0])
        c.line(sx + ux * 3 + px * .9, sy + uy * 3 + py * .9, ex - ux * 10 + px * .9, ey - uy * 10 + py * .9, col[2])
    c.line(sx, sy, sx + ux * 8, sy + uy * 8, col[4])
    c.set(ex + ux * wdt * .7, ey + uy * wdt * .7, col[4])
    sball(c, hx + ux * 2, hy + uy * 2, 1.8, 1.8, ramp('#e0303c') if kind == 'greatsword' else a, spec=.4)
    if glow:
        g = ramp(glow)
        for t in range(6, int(L) - 2, 7):
            for sgn in (1, -1):
                _flames(c, sx + ux * t + px * (hw + 1) * sgn, sy + uy * t + py * (hw + 1) * sgn, px * sgn, py * sgn, 1, g, t)
        for (x, y) in bl:
            if (x * 3 + y) % 9 == 0:
                c.set(x, y, g[4])


def draw_item(c, rig, it, p):
    kind = it['kind']
    side = it.get('hand', 'R')
    hx, hy = it.get('at') or _hand(p, side)
    ang = math.radians(it.get('angle', -90))
    ux, uy = math.cos(ang), math.sin(ang)
    m = rig.metal
    a = rig.accent
    if kind in ('greatsword', 'jian', 'knife', 'blade'):
        L = {'greatsword': 60, 'jian': 52, 'knife': 24, 'blade': 36}[kind]
        wdt = {'greatsword': 10, 'jian': 5, 'knife': 6, 'blade': 6}[kind]
        guard = {'greatsword': 12, 'jian': 8, 'knife': 4, 'blade': 6}[kind]
        _blade(c, hx, hy, ux, uy, L, wdt, ramp(it.get('color', '#c8d2de')), a, it.get('grip', '#5a3a2a'), guard, it.get('glow'), kind)
        if kind == 'jian':   # red tassel off the pommel
            tx, ty = hx - ux * 13, hy - uy * 13
            lock(c, (tx, ty), (tx + 1, ty + 8), (tx + 2, ty + 16), 2.4, 3.6, ramp('#c8303c'), tipdark=False)
            c.rect(tx - 1, ty + 2, tx + 2, ty + 3, (240, 200, 90))
    elif kind == 'rose':
        g = ramp('#4a8a48')
        c.line(hx, hy, hx + ux * 18, hy + uy * 18, g[2]); c.line(hx + 1, hy, hx + ux * 18 + 1, hy + uy * 18, g[1])
        for t in (6, 12):
            c.set(hx + ux * t - uy * 1.5, hy + uy * t + ux * 1.5, g[0])            # thorns
        lock(c, (hx + ux * 8, hy + uy * 8), (hx + ux * 9 + 4, hy + uy * 9 - 1), (hx + ux * 7 + 7, hy + uy * 7 + 1), 3.4, .6, g)
        rx, ry = hx + ux * 22, hy + uy * 22
        r = ramp(it.get('color', '#d8304a'))
        sball(c, rx, ry, 5.4, 5, r, spec=.75)
        for k in range(10):                               # spiral petals
            aa = k * .9
            c.set(rx + math.cos(aa) * k * .42, ry + math.sin(aa) * k * .38, r[0])
        c.line(rx - 4, ry + 3, rx - 1, ry + 5, r[1]); c.line(rx + 2, ry + 4, rx + 4, ry + 2, r[0])
    elif kind == 'letter':
        e = ramp('#f2e6d0')
        q = {(x, y) for x in range(int(hx - 10), int(hx + 10)) for y in range(int(hy - 8), int(hy + 7))}
        form(c, q, e, 2, cuts=(-.4, .2, .8, 2))
        c.line(hx - 10, hy - 8, hx, hy, e[1]); c.line(hx + 9, hy - 8, hx, hy, e[1])
        c.line(hx - 10, hy + 6, hx - 2, hy + 1, e[1]); c.line(hx + 9, hy + 6, hx + 2, hy + 1, e[0])
        sball(c, hx, hy, 2.6, 2.6, ramp('#c83048'), spec=.6)
    elif kind == 'watch':
        g = ramp(it.get('color', '#d8b048'))
        cx, cy = hx + 2, hy - 10
        sball(c, cx, cy, 10, 10, g, spec=.72)
        c.ellipse(cx, cy, 7.4, 7.4, (236, 232, 220))
        c.ellipse(cx + 1, cy + 1, 7, 7, (212, 206, 196), cond=lambda x, y: (x - cx) + (y - cy) > 6)
        for k in range(12):
            aa = 2 * math.pi * k / 12
            r0 = 5 if k % 3 == 0 else 5.8
            c.line(cx + math.cos(aa) * r0, cy + math.sin(aa) * r0, cx + math.cos(aa) * 6.6, cy + math.sin(aa) * 6.6, (60, 50, 60))
        c.line(cx, cy, cx, cy - 5, (30, 20, 30)); c.line(cx, cy, cx + 4, cy + 1, (180, 30, 40))
        c.set(cx, cy, g[4])
        sball(c, cx, cy - 12, 2.2, 2, g, spec=.6); c.rect(cx - 1, cy - 16, cx + 1, cy - 14, g[3])
        for k in range(8):                                 # chain links
            t = k / 7
            x, y = cx - 10 + (hx - 4 - cx + 10) * t, cy + 6 + (hy + 8 - cy - 6) * t + math.sin(t * 3) * 2
            c.set(x, y, g[3] if k % 2 else g[1]); c.set(x + 1, y, g[2])
    elif kind == 'lantern':
        g = ramp(it.get('glow', '#ffcf5a'))
        lit = it.get('lit', True)
        c.line(hx, hy, hx, hy + 6, m[1])
        c.ellipse(hx, hy - 1, 3, 3, m[1], cond=lambda x, y: (x - hx) ** 2 + (y - hy + 1) ** 2 >= 3)
        q = mask_poly([(hx - 9, hy + 10), (hx + 9, hy + 10), (hx + 5, hy + 7), (hx - 5, hy + 7)])
        form(c, q, m, 2)
        glass = {(x, y) for x in range(int(hx - 7), int(hx + 8)) for y in range(int(hy + 11), int(hy + 27))}
        for (x, y) in glass:
            dd = math.hypot(x - hx, (y - hy - 19) * .8)
            c.set(x, y, (g[4] if dd < 3 else (g[3] if dd < 6 else g[2])) if lit else ((60, 60, 70) if dd > 3 else (80, 74, 70)))
        if lit:
            lock(c, (hx, hy + 22), (hx - 1, hy + 18), (hx + .5, hy + 14), 3, .6, [g[3], g[3], g[4], (255, 255, 240), (255, 255, 255)], tipdark=False)
        for x in (hx - 8, hx, hx + 7):
            c.line(x, hy + 11, x, hy + 26, m[0] if x != hx - 8 else m[2])
        q = mask_poly([(hx - 9, hy + 27), (hx + 9, hy + 27), (hx + 9, hy + 31), (hx - 9, hy + 31)])
        form(c, q, m, 2)
    elif kind == 'revolver':
        g = ramp('#3a3a44'); w = ramp('#7a4a2a')
        dd = 1 if ux >= 0 else -1
        X = lambda a_, b_: (min(hx + dd * a_, hx + dd * b_), max(hx + dd * a_, hx + dd * b_))
        q = mask_poly([(hx - 3 * dd, hy), (hx + 2 * dd, hy), (hx + 1 * dd, hy + 8), (hx - 4 * dd, hy + 8)])
        form(c, q, w, 2)
        x0, x1 = X(0, 18)
        form(c, {(x, y) for x in range(int(x0), int(x1) + 1) for y in range(int(hy - 4), int(hy - 1))}, g, 2)
        sball(c, hx + dd * 4, hy - 1.5, 3.2, 3, g, spec=.7)
        c.line(hx + dd * 2, hy - 1, hx + dd * 6, hy - 1, g[0]); c.set(hx + dd * 18, hy - 5, g[4]); c.set(hx - dd * 1, hy - 5, g[3])
    elif kind == 'tommygun':
        g = ramp('#2e2e36'); w = ramp('#7a4a2a')
        dd = 1 if ux >= 0 else -1
        X = lambda a_, b_: (min(hx + dd * a_, hx + dd * b_), max(hx + dd * a_, hx + dd * b_))
        x0, x1 = X(-18, 0)
        form(c, mask_poly([(x0, hy), (x1, hy - 1), (x1, hy + 5), (x0, hy + 8)]), w, 3)                    # stock
        x0, x1 = X(0, 34)
        form(c, {(x, y) for x in range(int(x0), int(x1) + 1) for y in range(int(hy - 4), int(hy + 2))}, g, 3)   # receiver
        x0, x1 = X(20, 34)
        for x in range(int(x0), int(x1) + 1, 2):
            c.line(x, hy - 3, x, hy + 1, g[0])                                                          # cooling fins
        c.set(hx + dd * 34, hy - 2, g[4])
        sball(c, hx + dd * 12, hy + 8, 7, 7, g, spec=.7)                                               # drum
        c.ellipse(hx + dd * 12, hy + 8, 3.6, 3.6, g[1]); c.set(hx + dd * 12, hy + 8, g[4])
        x0, x1 = X(24, 28)
        form(c, {(x, y) for x in range(int(x0), int(x1) + 1) for y in range(int(hy + 2), int(hy + 10))}, w, 2)   # foregrip
    elif kind == 'crowbar':
        r = ramp('#b83a2a')
        limb(c, (hx, hy), (hx + ux * 36, hy + uy * 36), 2.2, 2.2, r)
        c.line(hx + ux * 4 - uy, hy + uy * 4 + ux, hx + ux * 14 - uy, hy + uy * 14 + ux, r[4])
        ex, ey = hx + ux * 36, hy + uy * 36
        lock(c, (ex, ey), (ex - uy * 4 + ux * 3, ey + ux * 4 + uy * 3), (ex - uy * 8 - ux * 1, ey + ux * 8 - uy * 1), 4.4, 2.6, r)
        lock(c, (hx, hy), (hx - ux * 4, hy - uy * 4), (hx - ux * 4 + uy * 4, hy - uy * 4 - ux * 4), 4.4, 2, r)   # claw
        c.set(hx - ux * 4 + uy * 4, hy - uy * 4 - ux * 4, r[0])
    elif kind == 'magnifier':
        g = ramp('#c89a48')
        limb(c, (hx - ux * 2, hy - uy * 2), (hx + ux * 12, hy + uy * 12), 2.4, 2.0, ramp('#5a3a28'))
        cx, cy = hx + ux * 22, hy + uy * 22
        r = it.get('r', 2.6) * 4
        sball(c, cx, cy, r, r, g, spec=.7)
        for (x, y) in mask_ellipse(cx, cy, r - 2.6, r - 2.6):
            dd = (x + .5 - cx) + (y + .5 - cy)
            c.set(x, y, (186, 226, 244) if dd < -r * .3 else ((150, 204, 228) if dd < r * .5 else (124, 180, 210)))
        c.line(cx - r * .55, cy - r * .1, cx - r * .1, cy - r * .55, (240, 250, 255))
        c.line(cx - r * .45, cy + r * .1, cx + r * .1, cy - r * .45, (214, 238, 250))
        if it.get('eye'):
            stamp(c, int(cx - 4), int(cy - 3), [".LLLLLLL.", "LWW232WWL", "WWW3p3WWW", ".WW454WW.", "..SSSSS.."],
                  {'L': LASH, 'W': WHITE, '2': rig.eye[1], '3': rig.eye[2], '4': rig.eye[3], '5': rig.eye[4], 'p': PUPIL,
                   'S': rig.skin[0]})
    elif kind == 'notebook':
        b = ramp('#7a2a2a')
        form(c, {(x, y) for x in range(int(hx - 8), int(hx + 7)) for y in range(int(hy - 13), int(hy + 3))}, b, 2)
        c.rect(hx - 4, hy - 12, hx + 6, hy - 2, (236, 230, 212)); c.line(hx + 6, hy - 12, hx + 6, hy - 2, (200, 190, 170))
        for y in range(int(hy - 10), int(hy - 3), 2):
            c.line(hx - 2, y, hx + 4, y, (130, 130, 160))
        for y in range(int(hy - 12), int(hy + 2), 2):
            c.set(hx - 8, y, (200, 200, 210))           # spiral binding
        c.line(hx + 7, hy - 14, hx + 2, hy - 6, (60, 60, 80))
    elif kind == 'holo':
        n = ramp(rig.s.get('neon', '#00f0ff'))
        x0, y0 = it.get('at', (hx - 12, hy - 36))
        w, hgt = it.get('size', (28, 20))
        x0, y0 = int(x0), int(y0)
        for y in range(y0, y0 + hgt):
            for x in range(x0, x0 + w):
                if x in (x0, x0 + w - 1) or y in (y0, y0 + hgt - 1):
                    c.set(x, y, n[3] if (x + y) % 9 else n[4])
                elif y % 3 == 0 and (x * 7 + y * 3) % 11 < 6 and x0 + 3 <= x < x0 + w - 3:
                    c.set(x, y, n[1])                       # rows of data
        if w > 10 and hgt > 10:
            for k in range(0, w - 8, 2):                  # little bar chart
                bh = 2 + (k * 5) % 7
                c.line(x0 + 4 + k, y0 + hgt - 3, x0 + 4 + k, y0 + hgt - 3 - bh, n[2] if k % 4 else n[4])
        for (x, y) in ((x0, y0), (x0 + w - 1, y0), (x0, y0 + hgt - 1), (x0 + w - 1, y0 + hgt - 1)):
            c.set(x, y, (255, 255, 255))
    elif kind == 'cigar':
        pass
    elif kind == 'doll':
        cloth = ramp('#c8b8a8')
        sball(c, hx, hy - 12, 6, 6, ramp('#ecdccd'), spec=.8)
        form(c, mask_poly([(hx - 5, hy - 6), (hx + 5, hy - 6), (hx + 6, hy + 9), (hx - 6, hy + 9)]), cloth, 3)
        c.rect(hx - 3, hy - 14, hx - 2, hy - 13, (20, 10, 10)); c.rect(hx + 2, hy - 14, hx + 3, hy - 13, (20, 10, 10))   # button eyes
        for k in range(-2, 3):
            c.set(hx + k, hy - 9, (120, 40, 40)); c.set(hx + k, hy - 10 + (k % 2), (120, 40, 40)) if k % 2 else None
        lock(c, (hx - 5, hy - 17), (hx - 8, hy - 10), (hx - 7, hy - 3), 3, 1.5, ramp('#3a2622'))
        lock(c, (hx + 5, hy - 17), (hx + 8, hy - 10), (hx + 7, hy - 3), 3, 1.5, ramp('#3a2622'))
        c.line(hx - 5, hy - 18, hx + 5, hy - 18, (40, 25, 25))
        c.rect(hx, hy + 2, hx + 1, hy + 4, (150, 20, 30)); c.set(hx + 2, hy + 6, (110, 10, 20))
    elif kind == 'book':
        b = ramp(it.get('color', '#3a2a5a'))
        form(c, {(x, y) for x in range(int(hx - 10), int(hx + 9)) for y in range(int(hy - 12), int(hy + 5))}, b, 3)
        c.rect(hx + 9, hy - 10, hx + 10, hy + 4, (236, 230, 212)); c.line(hx + 10, hy - 6, hx + 10, hy + 4, (200, 190, 170))
        c.line(hx - 10, hy - 12, hx - 10, hy + 4, b[0]); c.line(hx - 8, hy - 12, hx - 8, hy + 4, b[3])
        sball(c, hx, hy - 4, 3.6, 3.6, a, spec=.6)
        for k in range(4):
            aa = k * math.pi / 2 + math.pi / 4
            c.line(hx + math.cos(aa) * 4, hy - 4 + math.sin(aa) * 4, hx + math.cos(aa) * 6.5, hy - 4 + math.sin(aa) * 6.5, a[2])
        c.rect(hx - 9, hy - 11, hx + 8, hy - 11, a[1]); c.rect(hx - 9, hy + 3, hx + 8, hy + 3, a[1])
    # ---- npc props (old 64-space layouts re-rasterised at 128)
    elif kind in ('spear', 'staff'):
        w = ramp(it.get('wood', '#7a5236'))
        limb(c, (hx, 19), (hx, 122), 2.2, 2.2, w)
        if kind == 'spear':
            col = ramp(it.get('color', '#c8d2de'))
            form(c, mask_poly([(hx - 5, 19), (hx + .5, 0), (hx + 6, 19)]), col, 3)
            c.rect(hx - 2, 19, hx + 2, 21, col[1])
            lock(c, (hx + 1, 23), (hx + 3, 28), (hx + 4, 33), 2.4, 1.4, ramp('#c8303c'))
        else:
            sball(c, hx + .5, 11, 6.8, 6.8, a, spec=.7)
    elif kind == 'cane':
        w = ramp(it.get('wood', '#5a3a2a'))
        limb(c, (hx, hy - 2), (hx, 122), 2, 2, w)
        limb(c, (hx - 8, hy - 4), (hx, hy - 6), 2.2, 2.2, a)
    elif kind == 'club':
        w = ramp(it.get('wood', '#6a4a30'))
        limb(c, (hx, hy), (hx + ux * 16, hy + uy * 16), 2.4, 3, w)
        limb(c, (hx + ux * 16, hy + uy * 16), (hx + ux * 36, hy + uy * 36), 4, 5.4, w)
        for t in (22, 28, 33):
            c.set(hx + ux * t + 2, hy + uy * t, m[3]); c.set(hx + ux * t + 3, hy + uy * t, m[1])
    elif kind == 'pack':
        pk = ramp(it.get('color', '#8a6a44'))
        sball(c, 63.5, 73.5, 34.4, 25.6, pk)
        c.rect(32, 44, 95, 55, pk[3]); c.rect(32, 54, 95, 55, pk[1]); c.rect(88, 44, 95, 55, pk[1])
    elif kind == 'straps':
        pk = ramp(it.get('color', '#8a6a44'))
        c.rect(48, 60, 51, 87, pk[1]); c.rect(76, 60, 79, 87, pk[0]); c.rect(48, 72, 51, 73, pk[3]); c.rect(76, 72, 79, 73, pk[2])
