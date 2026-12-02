"""kit64 lane F4 -- gear: ARMOR (over the outfit), BACK items (behind the body) and PROPS (weapons, tools, things in
hand). Contract: docs/features/npc-kit-64.md. Hand-drawn at 64x96 in code (shapes + per-pixel tone rules), light from
the upper left, deterministic (no RNG except K.rnd(seed)).

Every prop is drawn round the hand's grip anchor (K.ANCHORS[g]['grip_l' | 'grip_r']), so it gets rows_f and rows_m
(the two bodies hold it at their own hands); a fist is painted over the handle. Props also carry
    slot  main-hand | off-hand | both-hands | back      (extra field, set after K.reg: kit64.META has no 'slot')
    kind  sword blade axe mace spear polearm bow crossbow gun staff wand whip fan shield book tool light instrument ...
Armor parts are built from the bodies' own shapes (K.body_shapes), so each has a female AND a male drawing.
"""
import math
import kit64 as K

PARTS = {}
W, H = K.W, K.H
LX, LY = -0.55, -0.83                                   # towards the light (upper left)
GRIP = {g: {'L': K.ANCHORS[g]['grip_l'], 'R': K.ANCHORS[g]['grip_r']} for g in 'fm'}
_UP, _DN = K._UP, K._DN
_UPC = {'3': '0', '0': '1', '1': '2', '2': '2', '4': '4'}          # one step up, never to the highlight


# ============================================================================================== drawing helpers
def bar(p0, p1, r0, r1=None, slot='m', ramp='42103', round_end=False):
    """A tapered straight bar from p0 to p1 (continuous coords), half-width r0 -> r1. Each pixel's tone comes from
    where it lies ACROSS the bar: ramp[0] on the lit edge (the side facing the upper-left light) .. ramp[-1] on the
    dark edge, so blades, shafts and handles read as round / bevelled forms at any angle."""
    r1 = r0 if r1 is None else r1
    (ax, ay), (bx, by) = p0, p1
    dx, dy = bx - ax, by - ay
    L = math.hypot(dx, dy) or 1.0
    ux, uy = dx / L, dy / L
    nx, ny = -uy, ux
    if nx * LX + ny * LY < 0 or (abs(nx * LX + ny * LY) < 1e-6 and nx > 0):
        nx, ny = -nx, -ny
    R = max(r0, r1) + 1
    out = {}
    for y in range(int(min(ay, by) - R) - 1, int(max(ay, by) + R) + 2):
        for x in range(int(min(ax, bx) - R) - 1, int(max(ax, bx) + R) + 2):
            px, py = x + .5, y + .5
            t = ((px - ax) * ux + (py - ay) * uy) / L
            d = (px - ax) * nx + (py - ay) * ny
            if t < 0 or t > 1:
                if not round_end:
                    continue
                e = min(abs(t), abs(t - 1)) * L
                r = r0 if t < 0 else r1
                if math.hypot(e, d) > r + .01:
                    continue
                t = min(max(t, 0), 1)
            r = r0 + (r1 - r0) * t
            if abs(d) > r + .01:
                continue
            u = (r - d) / (2 * r) if r > 0 else .5          # 0 at the lit edge, 1 at the dark edge
            out[(x, y)] = slot + ramp[min(len(ramp) - 1, max(0, int(u * len(ramp))))]
    return out


_FILL = {}


def fill(S, slot, dirs=K.SPHERE, cuts=(0.16, 0.42, 0.72, 0.9), bias=0.0, deep=True):
    """K.shade, memoised per shape (many pieces repeat across parts and bodies; the shading march is the slow bit)."""
    if not S:
        return {}
    key = (frozenset(S), dirs, tuple(cuts), bias, deep)
    if key not in _FILL:
        _FILL[key] = K.shade(set(S), 'Z', cuts, bias=bias, dirs=dirs, deep=deep)
    return {p: slot + t[1] for p, t in _FILL[key].items()}


def ball(cx, cy, r, slot, ry=None):
    S = K.ell(cx, cy, r, ry or r)
    return K.ball_light(S, slot, cx, cy, max(r, ry or r))


def metal_head(S, slot, o, bevel=True):
    """A forged head (axe, cleaver, halberd) on a 4-tone ramp: a bright honed edge along the outer (o) side with its
    bevel band, a lit top, the mid face, a shadowed lower half, a dark back towards the haft and a deep bottom rim."""
    S = set(S)
    ys = [y for _, y in S]
    y0, y1 = min(ys), max(ys)
    ext = {}
    for x, y in S:
        a, b = ext.get(y, (x, x))
        ext[y] = (min(a, x), max(b, x))
    out = {}
    for (x, y) in S:
        a, b = ext[y]
        d_out = (x - a) if o < 0 else (b - x)
        d_in = (b - x) if o < 0 else (x - a)
        v = (y - y0) / max(y1 - y0, 1)
        if bevel and d_out == 0:
            t = '4' if v < .75 else '2'
        elif bevel and d_out == 1:
            t = '2'
        elif (x, y + 1) not in S:
            t = '3'
        elif (x, y - 1) not in S:
            t = '2'
        elif d_in <= 1:
            t = '0' if d_in == 1 else '3'
        elif bevel and d_out == 2:
            t = '1' if v < .6 else '0'
        else:
            t = '1' if v < .45 else '0'
        out[(x, y)] = slot + t
    return out


def put(dst, *srcs):
    for s in srcs:
        for p, t in s.items():
            if t == '--':
                dst.pop(p, None)
            else:
                dst[p] = t
    return dst


def pts(lst, tok):
    return {p: tok for p in lst}


def line_px(pts_, tok, smooth=True):
    return {p: tok for p in K.path(pts_, smooth)}


def rim(px, S, tok_dark=None, sides='rb'):
    """Darken the shape's edge pixels on its shadow sides (r = right, b = bottom): selective 1px inner outline."""
    for (x, y) in S:
        if (('r' in sides and (x + 1, y) not in S) or ('b' in sides and (x, y + 1) not in S)) and (x, y) in px:
            t = px[(x, y)]
            if t[0] != 'x':
                px[(x, y)] = tok_dark or (t[0] + '3')
    return px


def lit_edge(px, S, sides='lt', step=1):
    for (x, y) in S:
        if (('l' in sides and (x - 1, y) not in S) or ('t' in sides and (x, y - 1) not in S)) and (x, y) in px:
            t = px[(x, y)]
            if t[0] != 'x':
                px[(x, y)] = t[0] + _UP[t[1]]
    return px


def recolor(px, a, b):
    return {p: (b + t[1] if t[0] == a else t) for p, t in px.items()}


def hand_mask(g, side):
    S = K.body_shapes(g)['hand']
    return S if side == 'L' else K.mirror(S)


def fist(px, g, side, gy, wrap=(-3, 4)):
    """Fingers wrapped round the handle: the hand's rows from gy-3 down are repainted as a fist over the prop
    (index finger lit on top, two finger gaps, the pinky's shadowed underside)."""
    S = hand_mask(g, side)
    xs = sorted({x for x, y in S if gy + wrap[0] <= y <= gy + wrap[1]})
    if not xs:
        return px
    x0, x1 = xs[0], xs[-1]
    pat = {-3: '2', -2: '1', -1: '0', 0: '1', 1: '0', 2: '1', 3: '0', 4: '3'}
    for (x, y) in S:
        k = y - gy
        if wrap[0] <= k <= wrap[1]:
            d = pat.get(k, '1')
            if x == x0 and d == '1':
                d = '2'
            if x == x1:
                d = '0' if d != '0' else '3'
            px[(x, y)] = 's' + d
    # the thumb lying over the top of the fist, on the body side
    tx = x1 if side == 'L' else x0
    px[(tx, gy + wrap[0] - 1)] = 's1'
    px[(tx - (1 if side == 'L' else -1), gy + wrap[0] - 1)] = 's1'
    return px


def gloss(px, S, tok, n=1):
    """A short specular streak: the n most upper-left pixels of S take tok."""
    for p in sorted(S, key=lambda q: q[0] * 0.55 + q[1] * 0.83)[:n]:
        px[p] = tok
    return px


def _held(fn, side, grip):
    """fn(gx, gy, s, g) -> px (s = -1 outward to the left for the L hand, +1 for R). Returns rows_f / rows_m.
    fn may also be a list of (fn, side, grip) for things held in both hands (sword and shield, twin blades)."""
    jobs = fn if isinstance(fn, list) else [(fn, side, grip)]
    out = {}
    for g in 'fm':
        px = {}
        for f, sd, gr in jobs:
            gx, gy = GRIP[g][sd]
            put(px, f(gx + .5, gy + .5, -1 if sd == 'L' else 1, g))
            if gr:
                fist(px, g, sd, gy)
        out['rows_' + g] = K.inside({p: t for p, t in px.items() if t != '--'})
    return out


def prop(name, fn, slot='main-hand', kind='tool', grip=True, side=None, at=None, tags=None, roles=None, **meta):
    """Register a held prop (existing legacy names keep their words; new ones bring their own)."""
    side = side or ('R' if slot == 'off-hand' else 'L')
    rec = K.legacy('prop', name)
    if at is not None:
        rec['at'] = at
    rec.setdefault('at', ['any'])
    if tags is not None:
        rec['tags'] = sorted(set(rec.get('tags', [])) | set(tags), key=(rec.get('tags', []) + tags).index)
    if roles is not None:
        rec['roles'] = sorted(set(rec.get('roles', [])) | set(roles), key=(rec.get('roles', []) + roles).index)
    rec.update(meta)
    rec['kind'] = kind
    rec.update(_held(fn, side, grip))
    p = K.reg(PARTS, 'prop', name, **rec)
    p['slot'] = slot
    return p


# ============================================================================================== side-profile drawing
_BODY = {}


def body_mask(g):
    """Where the figure (body + clothes, roughly) is: an outline drawn there separates a prop from the outfit;
    off the figure the compositor's own outline does it."""
    if g not in _BODY:
        S = set()
        for k, v in K.body_shapes(g).items():
            S |= v | K.mirror(v)
        _BODY[g] = K.grow(S, 2)
    return _BODY[g]


class Prof:
    """An object seen side-on, drawn in its own frame: u along it (rear -> front), v across it (negative = its top).
    Pieces are polygons / ellipses in (u, v). Each pixel takes its tone from where it lies across its piece, the side
    that faces the light (upper left) brightest, so a gun or a lute reads as a turned form at any angle. render()
    adds a 1px dark outline where the object lies over the figure."""

    def __init__(self, origin, d, n):
        self.o, self.d, self.n = origin, d, n
        self.flip = n[0] * LX + n[1] * LY > 0                         # +v faces the light: bright at +v
        self.flipu = d[0] * LX + d[1] * LY > 0
        self.px = {}
        self.own = {}
        self.k = 0

    def xy(self, u, v):
        return (self.o[0] + u * self.d[0] + v * self.n[0], self.o[1] + u * self.d[1] + v * self.n[1])

    def uv(self, x, y):
        dx, dy = x + .5 - self.o[0], y + .5 - self.o[1]
        return (dx * self.d[0] + dy * self.d[1], dx * self.n[0] + dy * self.n[1])

    def _paint(self, S, slot, ramp, along=False):
        if not S:
            return set()
        self.k += 1
        S = set(S)
        ax = self.d if along else self.n
        sg = -1 if (self.flipu if along else self.flip) else 1
        lx, ly = -ax[0] * sg, -ax[1] * sg                                  # across the piece, towards the light
        st = (int(math.copysign(1, lx)), 0) if abs(lx) > abs(ly) else (0, int(math.copysign(1, ly)))
        vals = {p: self.uv(*p)[0 if along else 1] * sg for p in S}         # small = lit side
        lo, hi = min(vals.values()), max(vals.values())
        inner = ramp[1:-1] if len(ramp) > 2 else ramp
        for p, v in vals.items():
            lit = (p[0] + st[0], p[1] + st[1]) not in S
            dark = (p[0] - st[0], p[1] - st[1]) not in S
            if lit and dark:
                t = ramp[len(ramp) // 2]
            elif lit:                                                      # clean 1px edges that follow the stair
                t = ramp[0]
            elif dark:
                t = ramp[-1]
            else:
                f = (v - lo) / (hi - lo) if hi > lo else .5
                t = inner[min(len(inner) - 1, int(f * len(inner)))]
            self.px[p] = slot + t
            self.own[p] = self.k
        return S

    def poly(self, pts_, slot, ramp='42103', smooth=False, along=False):
        q = [self.xy(u, v) for u, v in pts_]
        return self._paint(K.blob(q, 4) if smooth else K.poly(q), slot, ramp, along)

    def rect(self, u0, u1, v0, v1, slot, ramp='42103'):
        return self.poly([(u0, v0), (u1, v0), (u1, v1), (u0, v1)], slot, ramp)

    def ell(self, uc, vc, ru, rv, slot, ramp='4210'):
        S = {p for p in K.ell(*self.xy(uc, vc), max(ru, rv) + 1, max(ru, rv) + 1)
             if ((self.uv(*p)[0] - uc) / ru) ** 2 + ((self.uv(*p)[1] - vc) / rv) ** 2 <= 1.0}
        return self._paint(S, slot, ramp)

    def ring(self, uc, vc, ru, rv, w, tok):
        for p in K.ell(*self.xy(uc, vc), max(ru, rv) + 1, max(ru, rv) + 1):
            u, v = self.uv(*p)
            r = math.hypot((u - uc) / ru, (v - vc) / rv)
            if 1.0 - w / max(ru, rv) <= r <= 1.0:
                self.px[p] = tok
                self.own[p] = -1
        return self

    def dot(self, u, v, tok):
        x, y = self.xy(u, v)
        self.px[(int(math.floor(x)), int(math.floor(y)))] = tok
        return self

    def seg(self, u0, v0, u1, v1, tok):
        a, b = self.xy(u0, v0), self.xy(u1, v1)
        for p in K.line(int(math.floor(a[0])), int(math.floor(a[1])), int(math.floor(b[0])), int(math.floor(b[1]))):
            self.px[p] = tok
        return self

    def grain(self, S, slot, seed=0, step=1.7):
        """Wood grain: broken darker lines running along the piece."""
        for p in S:
            if p not in self.px or self.px[p][0] != slot:
                continue
            u, v = self.uv(*p)
            w = v + .55 * math.sin(u * .45 + seed)
            if abs((w / step) % 1 - .5) < .17 and int(u / 4 + seed + w) % 3:
                self.px[p] = slot + _DN[self.px[p][1]]
        return self

    def render(self, g, outline='x9', cut=None):
        px = dict(self.px)
        for p in cut or ():
            px.pop(p, None)
        if outline:
            B, core = body_mask(g), set(px)
            for (x, y) in core:
                for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    if q not in core and q in B and 0 < q[0] < W - 1 and 0 < q[1] < H - 1:
                        px[q] = outline
        return px


def arm_cut(g, side, gy):
    """The forearm above the fist: an object held low passes behind it."""
    S = K.body_shapes(g)['arm']
    S = S if side == 'L' else K.mirror(S)
    return {p for p in S if p[1] < gy - 3}


def fit_angle(build, angles):
    """The first angle (degrees) whose drawing stays inside the canvas margins (col 2..61, row 2..93); if none
    does, the one that spills least."""
    best = None
    for a in angles:
        P = build(a)
        xs = [p[0] for p in P.px]
        ys = [p[1] for p in P.px]
        spill = max(0, 2 - min(xs)) + max(0, max(xs) - (W - 3)) + max(0, 2 - min(ys)) + max(0, max(ys) - (H - 3))
        if not spill:
            return P
        if best is None or spill < best[0]:
            best = (spill, P)
    return best[1]




# ============================================================================================== PROPS: blades
def _sword(blade=34, width=1.6, deg=14, guard=4.5, grip_len=6, pommel=1.4, tip=0.2, ramp='4421033',
           guard_slot='a', grip_slot='w', curve=0.0, fuller=True, tassel=False, ring=False, blade_slot='m'):
    def fn(gx, gy, s, g):
        px = {}
        a = math.radians(deg)
        ux, uy = s * math.sin(a), -math.cos(a)
        G1 = (gx + ux * 4.2, gy + uy * 4.2)                              # the guard sits on top of the fist
        G0 = (gx - ux * max(grip_len - 4, 3.2), gy - uy * max(grip_len - 4, 3.2))   # grip end below the fist
        put(px, bar(G0, G1, 0.9, 0.9, grip_slot, '2103'))
        for k in range(1, grip_len, 2):                                    # leather wrap
            q = (G0[0] + ux * k, G0[1] + uy * k)
            px[(int(q[0]), int(q[1]))] = grip_slot + '3'
        if pommel:
            put(px, ball(G0[0] - ux * 1.0, G0[1] - uy * 1.0, pommel, guard_slot))
        if ring:
            put(px, {p: guard_slot + '1' for p in K.edge(K.ell(G0[0] - ux * 2.5, G0[1] - uy * 2.5, 2.2, 2.2))})
        nx, ny = -uy, ux
        put(px, bar((G1[0] - nx * guard, G1[1] - ny * guard), (G1[0] + nx * guard, G1[1] + ny * guard), 0.95, 0.95,
                    guard_slot, '4103', round_end=True))
        B0 = (G1[0] + ux * 1.2, G1[1] + uy * 1.2)
        if curve:
            n = 8
            pts_ = [(B0[0] + ux * blade * i / n + s * curve * (i / n) ** 2 * (-1),
                     B0[1] + uy * blade * i / n) for i in range(n + 1)]
            for i in range(n):
                r0 = width - (width - tip) * (i / n) ** 3
                r1 = width - (width - tip) * ((i + 1) / n) ** 3
                put(px, bar(pts_[i], pts_[i + 1], r0, r1, blade_slot, ramp))
            tipp = pts_[-1]
        else:
            B1 = (B0[0] + ux * blade, B0[1] + uy * blade)
            body = bar(B0, (B0[0] + ux * (blade - 5), B0[1] + uy * (blade - 5)), width, width, blade_slot, ramp)
            put(px, body, bar((B0[0] + ux * (blade - 5.2), B0[1] + uy * (blade - 5.2)), B1, width, tip, blade_slot, ramp))
            tipp = B1
            if fuller:                                                     # the fuller: a dark groove down the middle
                for k in range(2, int(blade * .62)):
                    q = (B0[0] + ux * k + nx * 0.0, B0[1] + uy * k)
                    p = (int(math.floor(q[0])), int(math.floor(q[1])))
                    if p in px:
                        px[p] = blade_slot + '0'
        tx, ty = int(tipp[0]), int(tipp[1])
        if (tx, ty) in px:
            px[(tx, ty)] = blade_slot + '4'
        if tassel:
            for k in range(5):
                px[(int(G0[0] - ux * 2) + (0 if k < 2 else -s * (k - 1) // 2), int(G0[1] + k + 1))] = 'y' + ('2' if k < 2 else '1')
        return px
    return fn


def _knife(blade=11, width=1.3, deg=168, grip_len=5, guard=1.6, curve=0.0, ramp='42103', guard_slot='m', grip_slot='w'):
    """A short blade held point-down (deg ~ 180 = straight down)."""
    return _sword(blade, width, deg, guard, grip_len, 0.9, 0.2, ramp, guard_slot, grip_slot, curve, fuller=False)


def _axe(shaft=24, deg=10, head='bearded', size=1.0, slot='m', haft='w', spike=False):
    def fn(gx, gy, s, g):
        px = {}
        a = math.radians(deg)
        ux, uy = s * math.sin(a), -math.cos(a)
        nx, ny = -uy, ux
        A = (gx - ux * 4, gy - uy * 4)
        B = (gx + ux * shaft, gy + uy * shaft)
        put(px, bar(A, B, 1.0, 0.9, haft, '2103', round_end=True))
        # the head sits outward of the haft's top
        c = (B[0] - ux * 3.5, B[1] - uy * 3.5)
        o = s                                                           # outward sign in x
        k = size
        if head == 'bearded':
            poly = [(c[0], c[1] - 4 * k), (c[0] + o * 5 * k, c[1] - 5.5 * k), (c[0] + o * 8 * k, c[1] - 6.5 * k),
                    (c[0] + o * 8.8 * k, c[1] - 1 * k), (c[0] + o * 8 * k, c[1] + 4.5 * k), (c[0] + o * 4 * k, c[1] + 2.5 * k),
                    (c[0], c[1] + 2 * k)]
        elif head == 'broad':
            poly = [(c[0], c[1] - 3 * k), (c[0] + o * 6 * k, c[1] - 7 * k), (c[0] + o * 9 * k, c[1] - 7.5 * k),
                    (c[0] + o * 10 * k, c[1]), (c[0] + o * 9 * k, c[1] + 7.5 * k), (c[0] + o * 6 * k, c[1] + 7 * k),
                    (c[0], c[1] + 3 * k)]
        elif head == 'double':
            poly = [(c[0] - o * 8 * k, c[1] - 7 * k), (c[0], c[1] - 2.5 * k), (c[0] + o * 8 * k, c[1] - 7 * k),
                    (c[0] + o * 9.5 * k, c[1]), (c[0] + o * 8 * k, c[1] + 7 * k), (c[0], c[1] + 2.5 * k),
                    (c[0] - o * 8 * k, c[1] + 7 * k), (c[0] - o * 9.5 * k, c[1])]
        else:                                                           # hatchet
            poly = [(c[0], c[1] - 2.5 * k), (c[0] + o * 5 * k, c[1] - 3.5 * k), (c[0] + o * 6.5 * k, c[1] + .5 * k),
                    (c[0] + o * 5 * k, c[1] + 3.5 * k), (c[0], c[1] + 2 * k)]
        S = K.blob(poly, 3)
        hp = metal_head(S, slot, o)
        if head == 'double':
            hp2 = metal_head({q for q in S if (q[0] + .5 - c[0]) * o < 0}, slot, -o)
            hp.update(hp2)
        put(px, hp)
        if spike:
            put(px, bar((B[0], B[1] + 1), (B[0] + ux * 4, B[1] + uy * 4), 1.0, 0.1, slot, '4210'))
        put(px, bar((c[0] - ux * 2.5, c[1] - uy * 2.5), (c[0] + ux * 2.5, c[1] + uy * 2.5), 1.4, 1.4, slot, '2103'))   # socket
        for k in (4.5, 6.5, 8.5):                                       # leather wrap under the head
            q = (c[0] - ux * k, c[1] - uy * k)
            for dx in (-1, 0, 1):
                if (int(q[0]) + dx, int(q[1])) in px:
                    px[(int(q[0]) + dx, int(q[1]))] = 'u' + ('2' if dx < 0 else '1' if dx == 0 else '0')
        return px
    return fn


def _polearm(head='spear', top=5, bottom=93, deg=5, haft='w', slot='m', tassel=False):
    def fn(gx, gy, s, g):
        px = {}
        a = math.radians(deg)
        ux, uy = s * math.sin(a), -math.cos(a)
        up = (gy - top - 10) / math.cos(a)
        T = (gx + ux * up, gy + uy * up)
        dn = (bottom - gy) / math.cos(a)
        Bt = (gx - ux * dn, gy - uy * dn)
        put(px, bar(Bt, T, 0.95, 0.95, haft, '2103'))
        nx, ny = -uy, ux
        o = s
        if head == 'spear':
            put(px, bar(T, (T[0] + ux * 11, T[1] + uy * 11), 1.9, 0.1, slot, '442103'))
            put(px, bar((T[0] - ux * 1, T[1] - uy * 1), (T[0] + ux * 1.2, T[1] + uy * 1.2), 1.3, 1.3, 'a', '4103'))
        elif head == 'harpoon':
            put(px, bar(T, (T[0] + ux * 9, T[1] + uy * 9), 1.3, 0.1, slot, '42103'))
            for k, d in ((3, 1), (3, -1)):
                b0 = (T[0] + ux * k, T[1] + uy * k)
                put(px, bar(b0, (b0[0] + nx * d * 2.6 - ux * 3, b0[1] + ny * d * 2.6 - uy * 3), .7, .2, slot, '210'))
            put(px, line_px([(int(T[0]), int(T[1]) + 2), (int(T[0]) - 3 * o, int(T[1]) + 8), (int(T[0]) - o, int(T[1]) + 16)], 'x6'))
        elif head in ('halberd', 'guandao', 'glaive', 'scythe', 'naginata', 'trident', 'lance'):
            if head == 'halberd':
                put(px, bar(T, (T[0] + ux * 9, T[1] + uy * 9), 1.3, 0.1, slot, '42103'))
                c = (T[0] - ux * 2, T[1] - uy * 2)
                S = K.blob([(c[0], c[1] - 4), (c[0] + o * 4, c[1] - 6), (c[0] + o * 7.5, c[1] - 6.5), (c[0] + o * 7, c[1] + 1),
                            (c[0] + o * 5, c[1] + 5), (c[0], c[1] + 2)], 3)
                hp = fill(S, slot, K.SLAB)
                for (x, y) in S:
                    if (x + o, y) not in S:
                        hp[(x, y)] = slot + '4'
                put(px, hp, bar((c[0], c[1] - 1), (c[0] - o * 4.5, c[1] + 1.5), 1.0, 0.2, slot, '2103'))
            elif head in ('guandao', 'glaive', 'naginata'):
                big = {'guandao': 1.0, 'glaive': 0.8, 'naginata': 0.7}[head]
                c = (T[0], T[1] + 2)
                L = 17 * big + 4
                pts_ = [(c[0] - o * 0.6, c[1]), (c[0] + o * 3.8 * big, c[1] - L * .35), (c[0] + o * 3.2 * big, c[1] - L * .75),
                        (c[0] + o * 0.6, c[1] - L), (c[0] - o * 1.2, c[1] - L * .55), (c[0] - o * 1.0, c[1] - 2)]
                S = K.blob(pts_, 4)
                hp = fill(S, slot, K.CYL)
                for (x, y) in S:
                    if (x + o, y) not in S:
                        hp[(x, y)] = slot + ('4' if y < c[1] - 3 else '2')
                rim(hp, S, sides='r' if o < 0 else '')
                put(px, hp)
                if head == 'guandao':                                   # the dragon notch and the red tassel
                    put(px, ball(c[0] - o * 1.6, c[1] - L * .4, 1.2, slot))
                    for k in range(6):
                        px[(int(c[0]) - o * (1 + k // 3), int(c[1]) + 2 + k)] = 'y' + ('2' if k % 3 == 0 else '1')
                        px[(int(c[0]) - o * (2 + k // 3), int(c[1]) + 2 + k)] = 'y0'
                put(px, bar((c[0] - 2.4, c[1] + 1), (c[0] + 2.4, c[1] + 1), 1.0, 1.0, 'a', '4103', round_end=True))
            elif head == 'scythe':
                c = T
                bl = K.stroke([(c[0], c[1] + 1), (c[0] - o * 6, c[1] - 1), (c[0] - o * 12, c[1] + 3), (c[0] - o * 15, c[1] + 9)], 1.6, 0.2)
                hp = fill(bl, slot, K.SLAB)
                for (x, y) in bl:
                    if (x, y - 1) not in bl:
                        hp[(x, y)] = slot + '4'
                put(px, hp)
            elif head == 'trident':
                put(px, bar((T[0] - 4, T[1] + 1), (T[0] + 4, T[1] + 1), 0.9, 0.9, slot, '4103', round_end=True))
                for dx in (-3.6, 0, 3.6):
                    put(px, bar((T[0] + dx, T[1] + 1), (T[0] + dx + ux * 8, T[1] - 8 + (0 if dx == 0 else 1.5)), 0.85, 0.15, slot, '4210'))
            elif head == 'lance':
                put(px, bar(T, (T[0] + ux * 12, T[1] + uy * 12), 2.2, 0.1, slot, '442103'))
                put(px, bar((T[0], T[1] + 8), (T[0], T[1] + 2), 3.2, 1.2, 'a', '4210'))
        if tassel:
            for k in range(5):
                px[(int(T[0]) - o, int(T[1]) + 2 + k)] = 'y' + ('2' if k < 2 else '1')
        return px
    return fn


# ============================================================================================== registration: blades
def reg_blades():
    prop('sword', _sword(blade=30, width=1.6, deg=14), kind='sword', tags=['sword', 'longsword', 'arming sword', 'blade'],
         at=['castle', 'manor', 'frontier'])
    prop('longsword', _sword(blade=36, width=1.7, deg=11, grip_len=8, guard=5), kind='sword',
         tags=['longsword', 'bastard sword', 'sword'], roles=['guard', 'knight'], at=['castle'], slot='both-hands', rare=1)
    prop('greatsword', _sword(blade=46, width=2.3, deg=8, grip_len=10, guard=6.5, pommel=1.8), kind='sword',
         tags=['greatsword', 'claymore', 'zweihander', 'two-handed sword'], roles=['guard', 'knight', 'mercenary'],
         at=['castle', 'north'], slot='both-hands', rare=1)
    prop('jian', _sword(blade=34, width=1.25, deg=10, guard=2.8, grip_len=6, pommel=1.1, tassel=True, ramp='442103'),
         kind='sword', tags=['jian', 'straight sword', 'sword'], roles=['swordsman', 'cultivator', 'scholar'], at=['silk'])
    prop('dao', _sword(blade=29, width=2.0, deg=16, guard=2.6, grip_len=6, pommel=1.0, curve=4.5, tip=0.3, ramp='442103',
                       tassel=True), kind='sword', tags=['dao', 'saber', 'broadsword'], roles=['guard', 'bandit', 'swordsman'], at=['silk'])
    prop('katana', _sword(blade=34, width=1.4, deg=12, guard=2.2, grip_len=9, pommel=0.8, curve=3.0, tip=0.2, ramp='442103',
                          guard_slot='a', grip_slot='y'), kind='sword', tags=['katana', 'tachi', 'nihonto'],
         roles=['samurai', 'ronin', 'swordsman'], at=['silk', 'neon'])
    prop('scimitar', _sword(blade=27, width=2.0, deg=22, guard=3.6, grip_len=6, curve=7.0, tip=0.3, ramp='442103'),
         kind='sword', tags=['scimitar', 'shamshir', 'saber'], at=['frontier', 'silk', 'castle', 'desert', 'sea'])
    prop('cutlass', _sword(blade=24, width=2.1, deg=18, guard=3.2, grip_len=5, curve=4.0, tip=0.4, ring=True, ramp='442103'),
         kind='sword', tags=['cutlass', 'saber', 'sword'], roles=['pirate', 'sailor'], at=['sea'], rare=1)
    prop('rapier', _sword(blade=38, width=0.75, deg=14, guard=3.0, grip_len=5, pommel=1.2, ring=True, fuller=False, ramp='421'),
         kind='sword', tags=['rapier', 'epee', 'smallsword', 'foil'], roles=['duelist', 'noble', 'musketeer'], at=['manor', 'castle'], rare=1)
    prop('sabre', _sword(blade=31, width=1.4, deg=15, guard=3.0, grip_len=5, curve=3.2, ring=True, fuller=False),
         kind='sword', tags=['sabre', 'saber', 'cavalry sword'], roles=['officer', 'cavalry', 'soldier'], at=['manor', 'frontier', 'north'], rare=1)
    prop('khopesh', _sword(blade=20, width=2.3, deg=26, guard=1.5, grip_len=5, curve=8.0, tip=1.0), kind='sword',
         tags=['khopesh', 'sickle sword'], at=['desert'], rare=1)
    prop('dagger', _knife(blade=12, width=1.4, deg=172, guard=2.4, grip_len=5, guard_slot='a'), kind='blade',
         tags=['dagger', 'knife', 'dirk'], at=['any'])
    prop('stiletto', _knife(blade=13, width=0.8, deg=176, guard=2.0, grip_len=5, ramp='421'), kind='blade',
         tags=['stiletto', 'switchblade', 'knife'], roles=['assassin', 'thug'], at=['noir', 'modern', 'manor'], rare=1)
    prop('combat_knife', _knife(blade=11, width=1.5, deg=174, guard=1.8, grip_len=5, guard_slot='m', grip_slot='u'),
         kind='blade', tags=['combat knife', 'bowie', 'knife', 'machete'], roles=['soldier', 'hunter', 'survivor'],
         at=['modern', 'frontier', 'scifi'], rare=1)
    prop('tanto', _knife(blade=11, width=1.3, deg=172, guard=1.2, grip_len=6, curve=0.8, grip_slot='y'), kind='blade',
         tags=['tanto', 'kunai', 'knife'], roles=['ninja', 'assassin'], at=['silk'], rare=1)
    prop('cleaver', _cleaver, kind='blade', tags=['cleaver', 'knife', 'butcher'])
    prop('machete', _sword(blade=22, width=2.0, deg=170, guard=0.8, grip_len=5, pommel=0.8, curve=1.5, tip=1.2, fuller=False,
                           grip_slot='u'), kind='blade', tags=['machete', 'parang', 'kukri'], roles=['survivor', 'bandit'],
         at=['frontier', 'modern', 'desert'], rare=1)
    prop('energy_sword', _energy(blade=34, width=1.5), kind='sword', tags=['energy sword', 'lightsaber', 'plasma blade',
         'beam sword'], roles=['knight', 'pilot'], at=['scifi', 'neon'], rare=1)
    prop('mono_katana', _energy(blade=30, width=1.2, curve=2.5, hilt='katana'), kind='sword',
         tags=['monoblade', 'mono katana', 'thermal katana', 'vibro blade', 'cyber katana'], roles=['samurai', 'merc', 'netrunner'],
         at=['neon'], rare=1)


def _cleaver(gx, gy, s, g):
    """A butcher's cleaver hanging from the fist: the handle in the hand, a squared blade below with a thick dark
    spine on the inner side, the bright edge outward, the hanging hole."""
    px = {}
    put(px, bar((gx, gy - 4), (gx, gy + 4), 1.0, 1.0, 'w', '2103'))
    put(px, bar((gx, gy + 1), (gx, gy + 2), 1.2, 1.2, 'm', '20'))           # the bolster
    x0 = gx + s * 1.2
    S = K.poly([(x0, gy + 3), (x0 - s * 6.0, gy + 3), (x0 - s * 6.6, gy + 11.5), (x0 + s * .4, gy + 11)])
    put(px, metal_head(S, 'm', s))
    px[(int(x0 - s * 1.8), int(gy) + 5)] = 'x9'
    return px


def _energy(blade=34, width=1.5, curve=0.0, hilt='saber'):
    def fn(gx, gy, s, g):
        px = {}
        a = math.radians(10)
        ux, uy = s * math.sin(a), -math.cos(a)
        G0 = (gx - ux * 4, gy - uy * 4)
        G1 = (gx + ux * 4, gy + uy * 4)
        put(px, bar(G0, G1, 1.1, 1.1, 'm', '4210'))
        put(px, bar((G1[0] - ux * 1.5, G1[1] - uy * 1.5), G1, 1.4, 1.4, 'a' if hilt == 'saber' else 'q', '4103'))
        n = 8
        pts_ = [(G1[0] + ux * blade * i / n - s * curve * (i / n) ** 2, G1[1] + uy * blade * i / n) for i in range(n + 1)]
        for i in range(n):
            put(px, bar(pts_[i], pts_[i + 1], width + 0.6, width + 0.6 - (0.9 if i == n - 1 else 0), 'n', '1001'))
        for i in range(n):
            put(px, bar(pts_[i], pts_[i + 1], width * 0.45, width * 0.45 - (0.3 if i == n - 1 else 0), 'n', '4'))
        return px
    return fn


def reg_heavy():
    prop('axe', _axe(shaft=22, deg=-4, head='bearded'), kind='axe', tags=['axe', 'battle axe', 'woodaxe'])
    prop('hatchet', _axe(shaft=15, deg=-2, head='hatchet', size=1.3), kind='axe', tags=['hatchet', 'tomahawk', 'hand axe'],
         roles=['woodcutter', 'scout', 'hunter'], at=['frontier', 'north'], rare=1)
    prop('greataxe', _axe(shaft=40, deg=-3, head='double', size=1.0), kind='axe', tags=['greataxe', 'battleaxe', 'labrys'],
         slot='both-hands')
    prop('dane_axe', _axe(shaft=44, deg=-3, head='broad', size=.95), kind='axe', tags=['dane axe', 'long axe', 'bardiche'],
         roles=['viking', 'huscarl', 'raider'], at=['north'], slot='both-hands', rare=1)
    prop('club', _club, kind='mace')
    prop('mace', _mace('flanged'), kind='mace', tags=['mace', 'flanged mace', 'cudgel'], roles=['guard', 'priest', 'knight'],
         at=['castle', 'occult'], rare=1)
    prop('morningstar', _mace('spiked'), kind='mace', tags=['morningstar', 'spiked mace', 'flail'], roles=['guard', 'brute'],
         at=['castle', 'north', 'occult'], rare=1)
    prop('warhammer', _mace('hammer'), kind='mace', tags=['warhammer', 'war hammer', 'maul', 'lucerne'], roles=['knight', 'dwarf'],
         at=['castle', 'north'], rare=1)
    prop('hammer', _tool_hammer, kind='tool')
    prop('spear', _polearm('spear', top=4), kind='spear', slot='both-hands')
    prop('halberd', _polearm('halberd', top=5), kind='polearm', slot='both-hands')
    prop('glaive', _polearm('glaive', top=6), kind='polearm', slot='both-hands')
    prop('guandao', _polearm('guandao', top=4), kind='polearm', tags=['guandao', 'kwan dao', 'yanyuedao', 'crescent blade'],
         roles=['general', 'guard'], at=['silk'], slot='both-hands', rare=1)
    prop('naginata', _polearm('naginata', top=6), kind='polearm', tags=['naginata', 'polearm'], roles=['warrior nun', 'samurai'],
         at=['silk'], slot='both-hands', rare=1)
    prop('qiang', _polearm('spear', top=4, tassel=True), kind='spear', tags=['qiang', 'spear', 'red-tasselled spear', 'yari'],
         roles=['soldier', 'guard'], at=['silk'], slot='both-hands', rare=1)
    prop('harpoon', _polearm('harpoon', top=8), kind='spear', slot='both-hands')
    prop('trident', _polearm('trident', top=6), kind='spear', tags=['trident', 'fork', 'trishula'], roles=['gladiator', 'sailor'],
         at=['sea', 'occult'], slot='both-hands', rare=1)
    prop('scythe', _polearm('scythe', top=4), kind='polearm', tags=['scythe', 'war scythe', 'reaper'], roles=['reaper', 'farmer', 'cultist'],
         at=['occult', 'castle', 'frontier'], slot='both-hands', rare=1)
    prop('lance', _polearm('lance', top=2), kind='spear', tags=['lance', 'pike', 'pilum'], roles=['knight', 'cavalry'],
         at=['castle'], slot='both-hands', rare=1)


def _club(gx, gy, s, g):
    px = {}
    a = math.radians(12)
    ux, uy = s * math.sin(a), -math.cos(a)
    A, B = (gx - ux * 4, gy - uy * 4), (gx + ux * 20, gy + uy * 20)
    put(px, bar(A, B, 1.0, 2.6, 'w', '4421033', round_end=True))
    for k in (9, 14, 18):                                                # knots
        q = (A[0] + ux * k, A[1] + uy * k)
        px[(int(q[0] + s * 0.5), int(q[1]))] = 'w3'
    return px


def _mace(head):
    def fn(gx, gy, s, g):
        px = {}
        a = math.radians(10)
        ux, uy = s * math.sin(a), -math.cos(a)
        A, B = (gx - ux * 4, gy - uy * 4), (gx + ux * 20, gy + uy * 20)
        put(px, bar(A, B, 0.95, 0.95, 'w', '2103'))
        put(px, ball(A[0], A[1] + 1, 1.2, 'm'))
        c = (B[0] + ux * 2, B[1] + uy * 2)
        if head == 'flanged':
            S = K.blob([(c[0], c[1] - 5.5), (c[0] + 3.4, c[1] - 2), (c[0] + 3.2, c[1] + 2.5), (c[0], c[1] + 4),
                        (c[0] - 3.2, c[1] + 2.5), (c[0] - 3.4, c[1] - 2)], 3)
            hp = fill(S, 'm', K.CYL)
            for x in (int(c[0]) - 2, int(c[0]), int(c[0]) + 2):
                for y in range(int(c[1]) - 3, int(c[1]) + 3):
                    if (x, y) in S:
                        hp[(x, y)] = 'm' + ('4' if x < c[0] - 1 else '2' if x < c[0] else '0')
            put(px, hp)
        elif head == 'spiked':
            put(px, ball(c[0], c[1], 3.4, 'm'))
            for dx, dy in ((0, -1), (1, -.6), (-1, -.6), (1, .5), (-1, .5), (0, 1)):
                L = math.hypot(dx, dy)
                put(px, bar((c[0] + dx / L * 3, c[1] + dy / L * 3), (c[0] + dx / L * 5.6, c[1] + dy / L * 5.6), .8, .1, 'm', '420'))
        else:
            S = K.poly([(c[0] - 5, c[1] - 3), (c[0] + 4, c[1] - 3), (c[0] + 4, c[1] + 2.5), (c[0] - 5, c[1] + 2.5)])
            hp = _block(S, 'm')
            put(px, hp, bar((c[0] - 5, c[1] - .2), (c[0] - 8.5 * 1, c[1] - .2), 1.2, 0.2, 'm', '4210'))
        return px
    return fn


def _block(S, slot, top='2', face='1', low='0', edge_l='4', rim_='3'):
    """A metal / wooden block seen from the front, turned like a short cylinder: lit top band, mid face, shadowed
    lower band, deep bottom and right rims, the lit left end with a strike-face seam beside it."""
    S = set(S)
    ys = [y for _, y in S]
    xs = [x for x, _ in S]
    y0, y1, x0 = min(ys), max(ys), min(xs)
    out = {}
    for (x, y) in S:
        v = (y - y0) / max(y1 - y0, 1)
        if (x + 1, y) not in S or (x, y + 1) not in S:
            t = rim_
        elif (x - 1, y) not in S:
            t = edge_l if v < .6 else top
        elif x == x0 + 1:
            t = low
        elif (x, y - 1) not in S or v < .3:
            t = top
        else:
            t = face if v < .65 else low
        out[(x, y)] = slot + t
    return out


def _tool_hammer(gx, gy, s, g):
    px = {}
    put(px, bar((gx, gy + 4), (gx + s * 1.5, gy - 14), 1.0, 0.9, 'w', '2103', round_end=True))
    c = (gx + s * 1.6, gy - 15)
    S = K.poly([(c[0] - 4.5, c[1] - 2), (c[0] + 4, c[1] - 2), (c[0] + 4, c[1] + 2), (c[0] - 4.5, c[1] + 2)])
    hp = _block(S, 'm')
    put(px, hp)
    return px


# ============================================================================================== PROPS: ranged
def _bow(top=26, bot=17, depth=7.0, recurve=False, slot='w', string='xf', grip_off=0.0, wrap='u'):
    """A bow held at rest, upright at the side: the limbs one smooth arc (circle through the tips) bowing in
    towards the body, the string a straight 1px line out at the tips. recurve: the tips flick out past the string
    line. grip_off: the hand sits this far below the arc's apex (the yumi's grip is a third of the way up)."""
    def fn(gx, gy, s, g):
        o = s                                                               # outward
        y0, y1 = gy - top, min(gy + bot, H - 4)
        yc = gy - grip_off                                                  # the arc's apex
        Lh = max(yc - y0, y1 - yc)
        R = (Lh * Lh + depth * depth) / (2 * depth)

        def xc(y):
            off = R - math.sqrt(max(R * R - (y - yc) ** 2, 0))
            if recurve:
                e = abs(y - yc) / Lh - .8
                if e > 0:
                    off += 9.0 * e * e * Lh / 10
            return gx + o * (off + 2.2)                                    # the grip lies in the fist's outer half

        def half(y):
            return 1.55 - .85 * abs(y - yc) / Lh

        px, S = {}, set()
        for y in range(int(y0) - 1, int(y1) + 2):
            cy = y + .5
            if not (y0 <= cy <= y1):
                continue
            c = xc(cy)
            slope = abs(xc(cy + .5) - xc(cy - .5))
            w = half(cy) * math.sqrt(1 + slope * slope)
            for x in range(int(c - w) - 1, int(c + w) + 2):
                if abs(x + .5 - c) <= w:
                    S.add((x, y))
        for (x, y) in S:                                                    # a turned limb: lit left, dark right
            lft, rgt = (x - 1, y) not in S, (x + 1, y) not in S
            t = '1'
            if lft and not rgt:
                t = '2'
            elif rgt and not lft:
                t = '0'
            elif lft and rgt:
                t = '2' if (x, y - 1) not in S or y < gy else '1'
            px[(x, y)] = slot + t
        if slot == 'w':                                                     # a little grain along the limbs
            for (x, y) in S:
                if px[(x, y)] == 'w1' and (y * 7 + x * 3) % 11 == 0:
                    px[(x, y)] = 'w0'
        tt, tb = (int(math.floor(xc(y0 + .5))), int(y0)), (int(math.floor(xc(y1 - .5))), int(y1) - 1)
        for p in K.line(tt[0], tt[1] + 1, tb[0], tb[1] - 1):
            if p not in S:
                px[p] = string
        for p in (tt, tb):                                                  # horn nocks
            px[p] = 'u2' if slot != 'u' else 'x1'
        for y in list(range(int(gy) - 6, int(gy) - 3)) + list(range(int(gy) + 5, int(gy) + 7)):
            for x in range(int(xc(y + .5) - 1.8), int(xc(y + .5) + 2.2)):   # the wrapped grip above and below the fist
                if (x, y) in S:
                    px[(x, y)] = wrap + ('2' if (x + y) % 2 == 0 else '0')
        return px
    return fn


def _crossbow(gx, gy, s, g):
    """Carried at the side, nose down: wooden tiller with its trigger lever, the curved steel prod across the
    front, the string drawn back to the nut, a bolt in the groove, the foot stirrup."""
    def draw(P):
        tl = P.poly([(-4, -1.9), (12, -1.8), (19, -1.3), (19, 1.3), (12, 1.8), (-4, 1.9)], 'w', '42103')
        P.grain(tl, 'w', 3, 1.2)
        P.rect(-4.4, -3.4, -2.0, 2.0, 'm', '2103')                           # butt plate
        P.seg(-1, 2.3, 6, 2.3, 'm0')                                          # the long trigger lever
        pts_ = [(16.6 + 2.6 * (1 - t * t), 8.6 * t) for t in [-1 + k / 6 for k in range(13)]]
        P.poly([(u - 1.0, v) for u, v in pts_] + [(u + 1.0, v) for u, v in reversed(pts_)], 'm', '4213', along=True)   # the prod
        P.ring(20.6, 0, 2.0, 2.2, .8, 'm0')                                   # stirrup
        P.seg(16.2, -8.2, 9.2, -1.0, 'xk').seg(16.2, 8.2, 9.2, 1.0, 'xk')     # the string, drawn back
        P.rect(8.2, 9.8, -2.0, 2.0, 'm', '2103')                              # the nut
        P.rect(9.8, 21.5, -.5, .5, 'w', '2')                                  # the bolt, its head, its fletching
        P.poly([(21.5, -1.1), (24, 0), (21.5, 1.1)], 'm', '4210')
        P.poly([(10, -.5), (12.6, -.5), (11.4, -1.8)], 'p', '21')
        P.poly([(10, .5), (12.6, .5), (11.4, 1.8)], 'p', '10')

    def ax(a, o):
        t = math.radians(a)
        return (-o * math.sin(t), math.cos(t)), (math.cos(t), o * math.sin(t))
    P = _fit_prof(gx, gy, s, g, draw, 1.0, range(10, 50, 3), ax)
    return P.render(g)


# ---- guns: side profiles in their own frame (u rear -> muzzle, v across, negative = the gun's top)
def _stock(P, u1, slot='w', butt=3.6, top=-2.0, wrist=1.4, seed=1, pad='q'):
    """A shoulder stock from the butt (u 0) to the wrist (u1): straight comb on top, the belly sloping up."""
    pts_ = [(0, top), (u1, top + .3), (u1, wrist), (u1 * .7, wrist + .5), (u1 * .2, butt - .5), (0, butt)]
    S = P.poly(pts_, slot, '42103')
    if slot == 'w':
        P.grain(S, 'w', seed)
    P.rect(-.3, .9, top, butt, pad, '2103')                              # the butt pad
    return S


def _grip(P, u0, u1, slot='q', rake=.8, depth=4.4, v0=1.0):
    P.poly([(u0, v0), (u1, v0), (u1 - rake, v0 + depth), (u0 - rake - .2, v0 + depth - .3)], slot, '2103')


def _guard(P, u0, v0, tok, w=2.6):
    """The trigger guard: a small hook under the frame, in front of the grip."""
    P.seg(u0, v0, u0 + .4, v0 + 1.6, tok).seg(u0 + .4, v0 + 1.6, u0 + w, v0 + 1.6, tok)


def _gp_rifle(P):                                                        # bolt-action hunting rifle
    _stock(P, 12, 'w', seed=1)
    P.rect(11.6, 20, -2.1, 1.0, 'm', '42103')                             # receiver
    P.rect(13.5, 17.5, -1.3, -.5, 'm', '3')                               # the loading port
    P.ell(16.6, 1.9, 1.1, 1.0, 'm', '420')                                # bolt knob
    P.seg(15.6, .6, 16.4, 1.5, 'm0')
    fs = P.poly([(19.5, -.4), (29, -.4), (30, .6), (28.5, 2.0), (19.5, 2.2)], 'w', '42103')
    P.grain(fs, 'w', 3)
    P.rect(19.5, 38, -2.1, -.3, 'm', '4213')                              # barrel
    P.rect(36.6, 37.8, -3.0, -2.1, 'm', '20')                             # front sight


def _gp_carbine(P):                                                      # lever-action, brass receiver
    _stock(P, 11, 'w', butt=3.2, seed=2)
    P.rect(10.8, 17.4, -2.1, 1.6, 'a', '42103')
    P.seg(12.2, -.2, 15.6, -.2, 'a0')
    P.ring(13.4, 3.4, 2.8, 2.0, .9, 'm0')                                 # the lever loop
    fs = P.poly([(17.2, -.5), (24.5, -.5), (24.5, 1.8), (17.2, 2.0)], 'w', '42103')
    P.grain(fs, 'w', 4)
    P.rect(17.2, 33, -2.1, -.4, 'm', '4213')
    P.rect(17.2, 31, -.4, .7, 'm', '10')                                  # magazine tube
    for u in (25, 30):
        P.rect(u, u + 1.0, -2.3, .9, 'a', '421')
    P.rect(31.6, 32.8, -3.0, -2.1, 'm', '20')


def _gp_shotgun(P):                                                      # pump action: barrel over tube, ribbed forend
    _stock(P, 11.5, 'w', butt=3.8, seed=5)
    P.rect(11.2, 18.6, -2.4, 1.6, 'q', '42103')
    P.seg(13, -1.0, 16.6, -1.0, 'q3')                                     # ejection port
    P.rect(18.4, 35.5, -2.5, -.7, 'm', '4213')                            # barrel
    P.rect(18.4, 33, -.6, 1.0, 'm', '210')                                # magazine tube
    P.rect(21, 28.6, -1.1, 2.3, 'w', '42103')                             # the pump, ribbed
    for u in (22.4, 24.0, 25.6, 27.2):
        P.seg(u, -.6, u, 1.8, 'w3')
    P.rect(33.6, 35.5, -.6, 1.1, 'm', '20')                               # tube cap
    P.dot(35, -3.0, 'x1')                                                 # bead sight


def _gp_musket(P):                                                       # full stock to the muzzle, brass bands, flint lock
    S = P.poly([(0, -1.9), (7, -2.0), (12, -1.4), (35, -.6), (35, 1.2), (12, 1.6), (9, 2.0), (3, 3.3), (0, 3.6)], 'w', '42103')
    P.grain(S, 'w', 6)
    P.rect(-.3, .9, -1.9, 3.6, 'a', '2103')
    P.rect(11, 41, -2.1, -.5, 'm', '4213')
    for u in (20, 27.5, 34):
        P.rect(u, u + 1.0, -2.3, 1.4, 'a', '421')
    P.rect(11.6, 15.6, -.7, .9, 'm', '210')                               # lock plate
    P.poly([(11.8, -1.8), (11.0, -4.0), (12.8, -3.7), (13.4, -1.8)], 'm', '420')   # the cock
    P.rect(14.6, 15.6, -2.9, -2.0, 'm', '2')                              # frizzen
    P.seg(15.5, 1.2, 34, .6, 'w4')                                        # ramrod


def _gp_blunderbuss(P):
    _stock(P, 10.5, 'w', butt=3.4, seed=7)
    fs = P.poly([(10.4, -.4), (22, -.4), (22, 1.4), (10.4, 1.8)], 'w', '42103')
    P.grain(fs, 'w', 8)
    P.rect(10.4, 27, -2.2, -.3, 'a', '4213')
    P.poly([(26, -2.2), (31, -4.0), (31, 1.6), (26, -.3)], 'a', '42103')
    P.seg(30.6, -3.0, 30.6, .8, 'x5')                                     # the bell's mouth
    P.rect(10.8, 14, -.6, .8, 'm', '210')
    P.poly([(11.0, -1.9), (10.2, -4.0), (12.0, -3.7), (12.6, -1.9)], 'm', '420')
    for u in (18, 23.5):
        P.rect(u, u + 1.0, -2.4, 1.6, 'a', '421')


def _gp_smg(P):                                                          # folded wire stock, box magazine
    P.rect(0, 8, -1.8, -.9, 'm', '21')
    P.rect(0, 8, 1.5, 2.4, 'm', '10')
    P.rect(0, 1.3, -1.8, 2.4, 'q', '2103')
    P.rect(7, 19.5, -2.3, 1.5, 'q', '42103')                              # receiver
    P.seg(13, -1.3, 16, -1.3, 'q3')                                       # ejection port
    P.ell(10.2, -2.8, 1.0, .8, 'm', '420')                                # cocking knob
    P.poly([(12.0, 1.5), (15.0, 1.5), (15.6, 9.6), (12.6, 9.8)], 'q', '2103', along=True)   # box magazine
    P.rect(12.4, 15.6, 8.8, 10.0, 'q', '3')
    P.rect(19.5, 26, -1.5, 0, 'm', '4213')                                # barrel, shroud
    P.rect(19.2, 21.4, -2.0, .6, 'q', '210')
    P.rect(24.4, 25.4, -2.6, -1.5, 'q', '1')


def _gp_assault(P):                                                      # polymer furniture, curved magazine, rail
    P.poly([(0, -1.9), (10, -1.9), (11, -1.4), (11, 1.4), (4, 2.8), (0, 3.4)], 'q', '42103')
    P.rect(-.3, .9, -1.9, 3.4, 'q', '3')
    P.rect(10.6, 21.5, -2.3, 1.4, 'q', '42103')                            # receiver
    P.rect(11.5, 19.5, -3.5, -2.3, 'q', '210')                             # top rail, teeth
    for u in (12.4, 14.4, 16.4, 18.4):
        P.dot(u, -3.4, 'q3')
    P.seg(15, -1.1, 18.5, -1.1, 'q3')
    P.poly([(15.0, 1.4), (18.4, 1.4), (20.2, 5.0), (22.8, 8.6), (19.6, 10.0), (16.8, 5.8)], 'q', '2103', smooth=True, along=True)
    P.rect(21.5, 30, -2.0, 1.2, 'q', '42103')                              # handguard, vents
    for u in (23, 25.2, 27.4):
        P.rect(u, u + 1.1, -.7, .4, 'q', '3')
    P.rect(30, 36, -1.2, .2, 'm', '4213')
    P.rect(31.2, 32.4, -3.4, -1.2, 'q', '21')                              # front sight post
    P.rect(34.6, 36.8, -1.6, .6, 'q', '2103')                              # muzzle brake


def _gp_sniper(P):                                                       # cheek riser, heavy barrel, scope, bipod
    P.poly([(0, -2.2), (3.5, -2.2), (4.6, -3.2), (9, -3.2), (10, -2.1), (12.8, -1.7), (12.8, 1.3), (9.5, 1.7), (3, 3.4), (0, 3.6)],
           'q', '42103')
    P.rect(-.3, .9, -2.2, 3.6, 'q', '3')
    P.rect(12.6, 21, -2.0, 1.2, 'm', '42103')
    P.ell(18, 2.1, 1.0, .9, 'm', '420')                                   # bolt knob
    P.rect(13.8, 15.0, -3.2, -2.0, 'q', '0')                              # scope rings
    P.rect(19.0, 20.2, -3.2, -2.0, 'q', '0')
    P.rect(11, 24, -4.8, -3.1, 'q', '4213')                               # scope tube, bells, turret
    P.poly([(10, -5.6), (12.8, -5.0), (12.8, -3.0), (10, -2.4)], 'q', '4213')
    P.poly([(21.5, -5.0), (25, -6.0), (25, -2.0), (21.5, -3.0)], 'q', '4213')
    P.rect(16.2, 17.6, -6.0, -4.8, 'q', '21')
    P.dot(25.3, -5.0, 'x3').dot(25.3, -4.2, 'x1').dot(25.3, -3.3, 'x3')   # lens glint
    P.rect(21, 39, -1.8, -.1, 'm', '4213')                                # heavy barrel
    P.rect(37.2, 39.8, -2.3, .4, 'q', '2103')                             # muzzle brake
    P.rect(25.6, 27.6, -.2, .9, 'q', '0')                                 # bipod, legs splayed
    P.seg(26, .8, 23, 5.6, 'q1')
    P.seg(27.2, .8, 30.4, 5.6, 'q0')


def _gp_tommy(P):                                                        # wooden stock, finned barrel, drum, fore grip
    _stock(P, 10.5, 'w', butt=3.4, seed=9)
    P.rect(10.4, 20.5, -2.2, 1.4, 'q', '42103')
    P.ell(14.2, -2.9, .9, .8, 'm', '42')
    P.ell(16, 5.0, 4.0, 3.9, 'q', '42103')                               # the drum
    P.ring(16, 5.0, 4.0, 3.9, .9, 'q3')
    P.ell(16, 5.0, 1.2, 1.2, 'm', '20')
    P.poly([(22.4, 1.0), (24.8, 1.0), (25.2, 5.8), (22.8, 6.0)], 'w', '2103')    # fore grip
    P.rect(20.5, 31, -1.9, .4, 'm', '4213')                               # finned barrel
    for u in range(21, 30, 2):
        P.seg(u + .5, -2.2, u + .5, .6, 'm0')
    P.rect(30.8, 33.6, -1.7, .2, 'm', '4210')                             # compensator


def _gp_laser(P):                                                        # sleek shell, tech panel, glow line, emitter
    P.poly([(0, -1.2), (8, -2.8), (25, -3.0), (31, -1.6), (32.5, -.9), (32.5, .9), (25, 1.9), (13, 1.9), (5, 3.0), (0, 3.2)], 'q',
           '42103', smooth=True)
    P.rect(13, 24, -2.5, -.9, 'm', '421')
    P.seg(13, -.8, 24, -.8, 'q3')
    P.rect(4.4, 9.2, -.7, 1.0, 'n', '421')                                # power cell window
    P.seg(13, .8, 28, .5, 'n2')
    for u in (15, 19.5, 24):
        P.dot(u, .7, 'n4')
    P.rect(31.6, 34.6, -1.1, .9, 'm', '4210')
    P.dot(34.9, -.2, 'n4')


# handguns: grip in the fist, the barrel pointing forward and down
def _gp_pistol(P, slot='q'):
    _grip(P, -.6, 3.2, slot, rake=1.0, depth=6.6, v0=.6)
    P.rect(-.4, 12.5, -2.1, .6, slot, '42103')                            # slide, rear serrations
    for u in (.6, 1.8):
        P.seg(u, -1.6, u, .1, slot + '3')
    P.seg(4, -.7, 10.5, -.7, slot + '0')                                  # the slide / frame line
    P.rect(3.4, 9.6, .6, 1.8, slot, '210')                                # dust cover
    _guard(P, 3.4, 1.6, slot + '0', 2.4)
    P.dot(12.2, -.8, 'x5')
    P.rect(10.8, 12, -2.9, -2.1, slot, '2')


def _gp_cyber(P):
    _gp_pistol(P)
    P.seg(1.6, -1.3, 11.4, -1.3, 'n2')
    P.dot(12.4, -.8, 'n4').dot(1.4, 3.0, 'n2')


def _gp_revolver(P):
    P.poly([(-.8, .2), (2.8, 0), (2.6, 2.6), (1.8, 7.0), (-2.2, 6.6), (-1.2, 2.6)], 'w', '42103', smooth=True)
    P.rect(-.4, 4.0, -2.0, .9, 'm', '2103')                               # frame
    P.poly([(-.2, -1.9), (-2.2, -3.5), (-.6, -3.6), (1.2, -2.0)], 'm', '210')   # hammer spur
    P.rect(3.6, 8.4, -3.0, 2.2, 'm', '42103')                             # the cylinder, fluted
    P.seg(4.2, -1.3, 7.8, -1.3, 'm3')
    P.seg(4.2, .6, 7.8, .6, 'm3')
    P.rect(8.2, 16, -1.6, -.2, 'm', '2103')                               # barrel, ejector rod
    P.rect(8.4, 13.2, -.1, .9, 'm', '30')
    P.rect(14.8, 16, -2.5, -1.6, 'm', '1')
    _guard(P, 3.0, 2.0, 'm0', 2.2)


def _gp_flintlock(P):
    P.poly([(5, -.7), (-.4, -.4), (-3.0, 5.0), (-.8, 7.0), (2.2, 2.8), (5.6, 1.6)], 'w', '42103', smooth=True)
    P.ell(-2.0, 6.2, 1.7, 1.6, 'a', '4210')                              # butt cap
    fs = P.poly([(4.6, -.4), (14.6, -.4), (14.6, 1.6), (4.6, 1.9)], 'w', '42103')
    P.grain(fs, 'w', 2)
    P.rect(3.2, 17, -2.0, -.3, 'm', '2103')
    P.poly([(16.2, -2.1), (19.2, -3.3), (19.2, 1.1), (16.2, -.1)], 'm', '42103')   # flared muzzle
    P.rect(13.6, 14.6, -2.2, 1.8, 'a', '41')                              # the barrel band
    P.rect(2.2, 5.6, -.7, .9, 'm', '210')                                 # lock plate, the cock
    P.poly([(2.2, -1.8), (1.4, -4.2), (3.4, -3.9), (3.9, -1.8)], 'm', '420')
    _guard(P, 3.2, 1.6, 'a0', 2.8)


def _gp_derringer(P):
    P.rect(2.6, 9.4, -2.3, -.7, 'm', '4210')                              # two stacked barrels
    P.rect(2.6, 9.4, -.6, .9, 'm', '210')
    P.rect(-.4, 3.2, -2.3, 1.4, 'a', '42103')
    P.poly([(-.4, .9), (2.8, 1.1), (2.6, 3.4), (1.0, 6.0), (-2.0, 5.6), (-1.0, 2.4)], 'u', '4210', smooth=True)
    P.dot(.6, -2.8, 'a2').dot(9.6, -1.5, 'x5').dot(9.6, .1, 'x5')


def _gp_blaster(P):
    P.poly([(0, -2.7), (10, -2.9), (12, -1.8), (12, 1.8), (3, 2.0), (0, 1.2)], 'q', '42103', smooth=True)
    _grip(P, -.4, 3.0, 'q', rake=1.0, depth=6.4, v0=1.2)
    P.rect(2.4, 7, -1.6, -.1, 'n', '421')                                 # the cyan cell
    for u in (8.2, 9.6):
        P.seg(u, -2.6, u, 1.6, 'q3')
    P.rect(11.8, 15.4, -1.6, .9, 'm', '4210')                             # emitter
    P.seg(13.4, -1.8, 13.4, 1.1, 'm0')
    P.dot(15.6, -.4, 'n4')
    _guard(P, 3.4, 1.8, 'q0')


_GUNS = {  # kind: (draw, length behind the grip point, preferred angle: long guns below the horizontal, handguns off vertical)
    'rifle': (_gp_rifle, 12.6, 38), 'carbine': (_gp_carbine, 12.0, 38), 'shotgun': (_gp_shotgun, 12.2, 38),
    'musket': (_gp_musket, 13.0, 38), 'blunderbuss': (_gp_blunderbuss, 11.4, 38), 'smg': (_gp_smg, 9.6, 42),
    'assault_rifle': (_gp_assault, 12.0, 38), 'sniper_rifle': (_gp_sniper, 13.2, 38), 'tommy_gun': (_gp_tommy, 11.4, 38),
    'laser_rifle': (_gp_laser, 11.6, 38),
    'pistol': (_gp_pistol, 1.2, 34), 'cyber_pistol': (_gp_cyber, 1.2, 34), 'revolver': (_gp_revolver, 0.6, 34),
    'flintlock': (_gp_flintlock, 0.4, 34), 'derringer': (_gp_derringer, 0.8, 30), 'blaster': (_gp_blaster, 1.2, 34)}
_HANDGUNS = ('pistol', 'cyber_pistol', 'revolver', 'flintlock', 'derringer', 'blaster')


def _gun(kind):
    """Long guns at the low ready, right side up: the hand on the pistol grip / wrist, the stock tucked back past
    the hip (behind the forearm), the barrel slanting down across the thighs and out past the far knee.
    Handguns: grip in the fist, barrel forward and down. Every gun is drawn side-on (see Prof) and turned as close
    to its preferred angle as the canvas allows."""
    draw, ug, a0 = _GUNS[kind]
    hand = kind in _HANDGUNS

    def fn(gx, gy, s, g):
        o = s

        def build(a):
            ph = math.radians(a)
            if hand:                                                       # right side up, pointing out and down:
                d = (o * math.cos(ph), math.sin(ph))                       # the grip runs down through the fist, the
                n = (-o * math.sin(ph), math.cos(ph))                      # slide leaves its top, the butt peeks below
                org = (gx - ug * d[0] - 3.4 * n[0], gy + .5 - ug * d[1] - 3.4 * n[1])
            else:
                d = (-o * math.cos(ph), math.sin(ph))                      # muzzle across the body, down
                n = (o * math.sin(ph), math.cos(ph))                       # underside down: magazine hangs
                org = (gx - ug * d[0] - 4.0 * n[0], gy + .5 - ug * d[1] - 4.0 * n[1])
            P = Prof(org, d, n)
            draw(P)
            return P
        P = fit_angle(build, range(a0, 82, 3) if hand else range(a0, 70, 2))
        return P.render(g, cut=None if hand else arm_cut(g, 'L' if s < 0 else 'R', int(gy)))
    return fn


def reg_ranged():
    prop('bow', _bow(), kind='bow', slot='both-hands', tags=['bow', 'shortbow', 'hunting bow'])
    prop('longbow', _bow(top=33, bot=17, depth=7.5), kind='bow', slot='both-hands', tags=['longbow', 'warbow', 'bow'],
         roles=['archer', 'ranger', 'hunter'], at=['castle', 'frontier', 'north'], rare=1)
    prop('recurve_bow', _bow(top=22, bot=15, depth=5.5, recurve=True), kind='bow', slot='both-hands',
         tags=['recurve bow', 'composite bow', 'horse bow', 'bow'], roles=['archer', 'rider', 'nomad'], at=['silk', 'desert', 'north'], rare=1)
    prop('yumi', _bow(top=36, bot=12, depth=7.0, grip_off=8, wrap='p'), kind='bow', slot='both-hands', tags=['yumi', 'daikyu', 'bow'],
         roles=['archer', 'samurai'], at=['silk'], rare=1)
    prop('crossbow', _crossbow, kind='crossbow', slot='both-hands', tags=['crossbow', 'arbalest', 'bolt'],
         roles=['guard', 'hunter', 'soldier'], at=['castle', 'occult', 'frontier'], rare=1)
    prop('pistol', _gun('pistol'), kind='gun', tags=['pistol', 'handgun', 'glock', 'sidearm', 'gun'])
    prop('revolver', _gun('revolver'), kind='gun', tags=['revolver', 'six-shooter', 'colt', 'gun'],
         roles=['gunslinger', 'sheriff', 'detective', 'outlaw'], at=['frontier', 'noir'], rare=1)
    prop('derringer', _gun('derringer'), kind='gun', tags=['derringer', 'pocket pistol', 'gun'], roles=['gambler', 'noble', 'spy'],
         at=['manor', 'noir', 'frontier'], rare=1)
    prop('flintlock', _gun('flintlock'), kind='gun', tags=['flintlock', 'pistol', 'blackpowder pistol'], roles=['pirate', 'officer', 'duelist'],
         at=['sea', 'manor'], rare=1)
    prop('blaster', _gun('blaster'), kind='gun')
    prop('cyber_pistol', _gun('cyber_pistol'), kind='gun', tags=['smart gun', 'smartgun', 'cyber pistol', 'tech pistol', 'gun'],
         roles=['merc', 'netrunner', 'enforcer'], at=['neon', 'scifi'], rare=1)
    prop('rifle', _gun('rifle'), kind='gun', slot='both-hands', tags=['rifle', 'hunting rifle', 'winchester', 'gun'])
    prop('carbine', _gun('carbine'), kind='gun', slot='both-hands', tags=['carbine', 'lever-action', 'service rifle', 'gun'],
         roles=['soldier', 'ranger', 'cowboy'], at=['frontier', 'north'], rare=1)
    prop('shotgun', _gun('shotgun'), kind='gun', slot='both-hands', tags=['shotgun', 'scattergun', 'double-barrel', 'gun'],
         roles=['farmer', 'guard', 'survivor', 'cop'], at=['frontier', 'modern', 'noir'], rare=1)
    prop('musket', _gun('musket'), kind='gun', slot='both-hands', tags=['musket', 'bayonet', 'arquebus', 'gun'],
         roles=['soldier', 'musketeer', 'redcoat'], at=['manor', 'sea'], rare=1)
    prop('blunderbuss', _gun('blunderbuss'), kind='gun', slot='both-hands', tags=['blunderbuss', 'gun'], roles=['pirate', 'coachman'],
         at=['sea', 'manor'], rare=1)
    prop('tommy_gun', _gun('tommy_gun'), kind='gun', slot='both-hands', tags=['tommy gun', 'thompson', 'chicago typewriter',
         'submachine gun', 'gun'], roles=['gangster', 'mobster', 'hitman'], at=['noir'], rare=1)
    prop('smg', _gun('smg'), kind='gun', slot='both-hands', tags=['smg', 'uzi', 'submachine gun', 'machine pistol', 'gun'],
         roles=['merc', 'gangster', 'soldier'], at=['modern', 'neon'], rare=1)
    prop('assault_rifle', _gun('assault_rifle'), kind='gun', slot='both-hands', tags=['assault rifle', 'ak', 'ar-15', 'm4', 'gun'],
         roles=['soldier', 'merc', 'swat'], at=['modern', 'neon', 'scifi'], rare=1)
    prop('sniper_rifle', _gun('sniper_rifle'), kind='gun', slot='both-hands', tags=['sniper rifle', 'scope', 'marksman rifle', 'gun'],
         roles=['sniper', 'assassin', 'soldier'], at=['modern', 'scifi', 'neon'], rare=1)
    prop('laser_rifle', _gun('laser_rifle'), kind='gun', slot='both-hands', tags=['laser rifle', 'plasma rifle', 'pulse rifle',
         'energy rifle', 'gun'], roles=['trooper', 'marine', 'soldier'], at=['scifi', 'neon'], rare=1)


# ============================================================================================== PROPS: staves, magic
def _staff(head, top=8, deg=3, haft='w', bottom=93):
    def fn(gx, gy, s, g):
        px = {}
        o = s
        a = math.radians(deg)
        ux, uy = o * math.sin(a), -math.cos(a)
        up = (gy - top) / math.cos(a)
        T = (gx + ux * up, gy + uy * up)
        dn = (bottom - gy) / math.cos(a)
        Bt = (gx - ux * dn, gy - uy * dn)
        if head == 'gnarled':
            pts_ = [Bt, (gx - o * .3, gy), (T[0] - o * .6, T[1] + 14), (T[0] + o * .8, T[1] + 5), (T[0] - o * 1.5, T[1] + 1)]
            put(px, fill(K.stroke(pts_, 1.0, 1.4), haft, K.CYL))
            for dy in (20, 34, 50):
                px[(int(gx - ux * 0) + (0 if dy % 2 else 1) * 0, int(T[1]) + dy)] = haft + '3'
            # a crystal caught in the roots of the head
            c = (T[0] + o * .2, T[1] - 1.5)
            S = K.poly([(c[0], c[1] - 4.5), (c[0] + 2.2, c[1] - .5), (c[0], c[1] + 2.5), (c[0] - 2.2, c[1] - .5)])
            hp = fill(S, 'n', K.SPHERE)
            gloss(hp, S, 'n4', 2)
            put(px, hp, line_px([(int(c[0]) - 3, int(c[1])), (int(c[0]) - 2, int(c[1]) + 3), (int(c[0]), int(c[1]) + 4)], haft + '0'))
            put(px, line_px([(int(c[0]) + 3, int(c[1])), (int(c[0]) + 2, int(c[1]) + 3)], haft + '1'))
            return px
        put(px, bar(Bt, T, 0.95, 0.95, haft, '2103'))
        if head == 'orb':
            put(px, bar((T[0] - 2.6, T[1] + 1.5), (T[0] + 2.6, T[1] + 1.5), .9, .9, 'a', '4103', round_end=True))
            put(px, line_px([(int(T[0]) - 3, int(T[1]) + 1), (int(T[0]) - 3, int(T[1]) - 4)], 'a1'),
                line_px([(int(T[0]) + 3, int(T[1]) + 1), (int(T[0]) + 3, int(T[1]) - 4)], 'a0'))
            put(px, ball(T[0] + .5, T[1] - 3, 2.6, 'n'))
        elif head == 'crozier':
            hook = K.stroke([(T[0], T[1] + 2), (T[0], T[1] - 4), (T[0] + o * 2, T[1] - 7.5), (T[0] + o * 5, T[1] - 6.5),
                             (T[0] + o * 5.6, T[1] - 3), (T[0] + o * 3.6, T[1] - 1.5)], 1.0, 0.7)
            put(px, fill(hook, 'a', K.SPHERE))
            px[(int(T[0] + o * 3.6), int(T[1] - 1))] = 'a4'
        elif head == 'rings':
            c = (T[0], T[1] - 3)
            ringS = K.ell(c[0], c[1], 3.6, 4.8) - K.ell(c[0], c[1], 2.4, 3.6)
            put(px, fill(ringS, 'a', K.SPHERE))
            for dx, dy in ((-3.6, 1.5), (3.6, 1.5), (-3.2, -1.5), (3.2, -1.5)):
                put(px, {q: 'a2' if dx < 0 else 'a0' for q in K.edge(K.ell(c[0] + dx, c[1] + dy, 1.4, 1.4))})
            put(px, bar((c[0], c[1] - 5), (c[0], c[1] - 7.5), .9, .2, 'a', '41'))
        elif head == 'bo':
            for y0 in (int(T[1]), int(Bt[1]) - 3):
                put(px, bar((T[0] + 0 if y0 == int(T[1]) else Bt[0], y0), (T[0] if y0 == int(T[1]) else Bt[0], y0 + 3), 1.2, 1.2, 'a', '4103'))
        elif head == 'quarter':
            for t in (.02, .98):
                q = (Bt[0] + (T[0] - Bt[0]) * t, Bt[1] + (T[1] - Bt[1]) * t)
                put(px, bar((q[0], q[1] - 1.6), (q[0], q[1] + 1.6), 1.25, 1.25, 'm', '4103'))
        elif head == 'skull':
            c = (T[0], T[1] - 3)
            put(px, fill(K.ell(c[0], c[1], 3.2, 3.0) | K.poly([(c[0] - 2, c[1] + 1), (c[0] + 2, c[1] + 1), (c[0] + 1.6, c[1] + 4.2),
                                                                 (c[0] - 1.6, c[1] + 4.2)]), 'u', K.SPHERE, cuts=(0.2, 0.5, 0.8, 0.95)))
            px[(int(c[0]) - 1, int(c[1]))] = px[(int(c[0]) + 1, int(c[1]))] = 'x5'
            px[(int(c[0]) - 1, int(c[1]) + 1)] = 'n2'
            px[(int(c[0]) + 1, int(c[1]) + 1)] = 'n1'
            px[(int(c[0]), int(c[1]) + 3)] = 'u3'
            for k in range(3):
                px[(int(c[0]) - o * (2 + k), int(c[1]) + 4 + k * 2)] = 'k1'
                px[(int(c[0]) - o * (2 + k), int(c[1]) + 5 + k * 2)] = 'k0'
        elif head == 'moon':
            c = (T[0], T[1] - 4)
            S = K.ell(c[0], c[1], 4.2, 4.2) - K.ell(c[0] + 2.0, c[1] - 1.4, 3.6, 3.6)
            put(px, fill(S, 'a', K.SPHERE))
            put(px, ball(c[0] + 1.6, c[1] - .6, 1.1, 'n'))
        elif head == 'cyber':
            put(px, bar(Bt, T, 1.15, 1.15, 'q', '4103'))
            for k in range(14, int(gy - T[1]), 9):
                px[(int(T[0] + ux * -k * 0) , int(T[1] + k))] = 'n2'
            c = (T[0], T[1] - 2)
            S = K.poly([(c[0] - 2.6, c[1] + 2), (c[0], c[1] - 4), (c[0] + 2.6, c[1] + 2)])
            put(px, fill(S, 'm', K.SLAB))
            put(px, ball(c[0], c[1], 1.3, 'n'))
        return px
    return fn


def _wand(kind='wand'):
    def fn(gx, gy, s, g):
        px = {}
        o = s
        a = math.radians(26)
        ux, uy = o * math.sin(a), -math.cos(a)
        A, B = (gx - ux * 3.5, gy - uy * 3.5), (gx + ux * 15, gy + uy * 15)
        if kind == 'wand':
            put(px, bar(A, (gx + ux * 4, gy + uy * 4), 1.0, .9, 'w', '2103'), bar((gx + ux * 4, gy + uy * 4), B, .8, .55, 'w', '210'))
            put(px, ball(B[0], B[1], 1.2, 'n'))
            put(px, pts([(int(B[0] + o * 2), int(B[1]) - 2)], 'n2'))
        elif kind == 'rune':
            put(px, bar(A, B, 1.0, .7, 'u', '42103'))
            for k in (6, 9, 12):
                px[(int(A[0] + ux * k), int(A[1] + uy * k))] = 'n2'
        return px
    return fn


def _orb_held(slot='n', size=3.6, stand=False):
    def fn(gx, gy, s, g):
        px = {}
        c = (gx + s * 1.5, gy - 4.5 - size)
        put(px, ball(c[0], c[1], size, slot))
        if stand:
            put(px, bar((c[0] - size * .7, c[1] + size - .3), (c[0] + size * .7, c[1] + size - .3), 1.1, 1.1, 'a', '4103', round_end=True))
        S = K.ell(c[0], c[1], size, size)
        cx, cy = int(c[0] - size * .4), int(c[1] - size * .4)
        px[(cx, cy)] = slot + '4'
        px[(cx + 1, cy)] = slot + '4'
        return px
    return fn


def _flame(px, c, h=6.0, w=2.2):
    """A torch / candle flame: hot core, warm body, a dark-red tip (fixed colours, no glow dots)."""
    S = K.blob([(c[0], c[1] - h), (c[0] + w * .7, c[1] - h * .45), (c[0] + w, c[1] - .3), (c[0], c[1] + w * .55),
                (c[0] - w, c[1] - .3), (c[0] - w * .7, c[1] - h * .45)], 4)
    for (x, y) in S:
        dx, dy = (x + .5 - c[0]) / max(w, 1), (y + .5 - (c[1] - h * .3)) / max(h, 1)
        r = math.hypot(dx * 1.1, dy * 1.6)
        px[(x, y)] = 'x1' if r < .35 else 'x4' if r < .7 else 'xa'
    top = min(S, key=lambda q: q[1])
    px[top] = 'x2'
    return px


def reg_staves():
    prop('staff', _staff('quarter'), kind='staff', slot='both-hands', tags=['staff', 'quarterstaff', 'walking staff', 'pole'],
         roles=['monk', 'traveller', 'pilgrim', 'shepherd'], at=['any'])
    prop('staff_orb', _staff('orb', top=10), kind='staff', slot='both-hands')
    prop('gnarled_staff', _staff('gnarled', top=9), kind='staff', slot='both-hands', tags=['gnarled staff', 'wizard staff', 'druid staff',
         'magic staff', 'staff'], roles=['wizard', 'druid', 'mage', 'witch', 'hermit'], at=['castle', 'occult', 'north'], rare=1)
    prop('crozier', _staff('crozier', top=11), kind='staff', slot='both-hands')
    prop('ring_staff', _staff('rings', top=10), kind='staff', slot='both-hands', tags=['khakkhara', 'monk staff'])
    prop('bo_staff', _staff('bo', top=6, deg=2), kind='staff', slot='both-hands', tags=['bo', 'gun', 'cudgel', 'monk staff', 'staff'],
         roles=['monk', 'martial artist', 'disciple'], at=['silk'], rare=1)
    prop('skull_staff', _staff('skull', top=10), kind='staff', slot='both-hands', tags=['skull staff', 'necromancer staff', 'bone staff'],
         roles=['necromancer', 'shaman', 'cultist', 'witch doctor'], at=['occult'], rare=1)
    prop('moon_staff', _staff('moon', top=10), kind='staff', slot='both-hands', tags=['moon staff', 'sceptre', 'scepter', 'priestess staff'],
         roles=['priestess', 'oracle', 'magical girl', 'sorceress'], at=['occult', 'castle', 'school'], rare=1)
    prop('tech_staff', _staff('cyber', top=9, haft='q'), kind='staff', slot='both-hands', tags=['shock staff', 'stun staff', 'tech staff',
         'power staff'], roles=['enforcer', 'guard', 'technomancer'], at=['neon', 'scifi'], rare=1)
    prop('wand', _wand('wand'), kind='wand')
    prop('rune_wand', _wand('rune'), kind='wand', tags=['bone wand', 'rune wand', 'wand'], roles=['witch', 'shaman', 'necromancer'],
         at=['occult', 'north'], rare=1)
    prop('crystal_ball', _orb_held('n', 3.8, stand=True), kind='magic', grip=False)
    prop('orb', _orb_held('n', 2.8), kind='magic', grip=False, tags=['orb', 'sphere', 'pearl', 'spirit orb'],
         roles=['mage', 'oracle', 'cultivator'], at=['occult', 'silk', 'castle'], rare=1)
    prop('fireball', _fire_hand, kind='magic', grip=False, tags=['fire', 'fireball', 'flame', 'pyromancer', 'spell'],
         roles=['mage', 'pyromancer', 'sorcerer'], at=['occult', 'castle', 'silk', 'school'], rare=1)
    prop('qi_palm', _qi_hand, kind='magic', grip=False, tags=['qi', 'chi', 'aura', 'energy', 'spell', 'ki'],
         roles=['cultivator', 'monk', 'esper'], at=['silk', 'school', 'scifi'], rare=1)
    prop('torch', _torch, kind='light')


def _fire_hand(gx, gy, s, g):
    px = {}
    _flame(px, (gx + s * 1.0, gy - 5.5), h=9.0, w=3.2)
    return px


def _qi_hand(gx, gy, s, g):
    px = {}
    c = (gx + s * 1.0, gy - 6.0)
    S = K.ell(c[0], c[1], 3.4, 3.4)
    ring = K.ell(c[0], c[1], 4.6, 4.6) - K.ell(c[0], c[1], 3.6, 3.6)
    put(px, {q: 'n0' for q in ring if (q[0] + q[1]) % 3}, ball(c[0], c[1], 3.0, 'n'))
    return px


def _torch(gx, gy, s, g):
    px = {}
    a = math.radians(14)
    ux, uy = s * math.sin(a), -math.cos(a)
    A, B = (gx - ux * 4, gy - uy * 4), (gx + ux * 15, gy + uy * 15)
    put(px, bar(A, B, 0.9, 1.3, 'w', '2103'))
    put(px, bar((B[0] - ux * 2.5, B[1] - uy * 2.5), (B[0] + ux * .5, B[1] + uy * .5), 1.9, 1.9, 'u', '2103'))   # pitch rag
    _flame(px, (B[0] + ux * 2.4, B[1] + uy * 2.4), h=8.5, w=2.8)
    return px


# ============================================================================================== PROPS: tools, things
def _hang(body_fn, handle=3.0):
    """Things carried by a handle or bail: a loop through the fist, the body below it."""
    def fn(gx, gy, s, g):
        px = {}
        put(px, body_fn(gx, int(gy + handle + 3), s, g))
        put(px, line_px([(int(gx) - 2, int(gy) + handle + 3), (int(gx) - 1, int(gy) - 3), (int(gx) + 1, int(gy) - 3), (int(gx) + 2, int(gy) + handle + 3)], 'm0', smooth=True))
        return px
    return fn


def _box(x0, y0, x1, y1, slot, dirs=K.SLAB, cuts=(0.12, 0.4, 0.75, 0.92)):
    S = {(x, y) for x in range(int(x0), int(x1)) for y in range(int(y0), int(y1))}
    hp = fill(S, slot, dirs, cuts)
    lit_edge(hp, S, 'lt')
    rim(hp, S)
    return S, hp


def _lantern(gx, top, s, g):
    px = {}
    put(px, bar((gx - 3.5, top + .5), (gx + 3.5, top + .5), .9, .9, 'm', '4103', round_end=True))
    S, glass = _box(gx - 2.8, top + 1, gx + 2.8, top + 9, 'x')
    for (x, y) in S:
        r = math.hypot(x + .5 - gx, (y + .5 - top - 5) * .8)
        px[(x, y)] = 'x1' if r < 1.3 else 'x4' if r < 2.4 else 'xa'
    for y in range(top + 1, top + 9):
        px[(int(gx - 3), y)] = 'm1'
        px[(int(gx + 2.5), y)] = 'm3'
    put(px, bar((gx - 3.5, top + 9.5), (gx + 3.5, top + 9.5), .9, .9, 'm', '4103', round_end=True))
    return px


def _lantern_fn(gx, gy, s, g):
    px = _lantern(gx, int(gy) + 3, s, g)
    put(px, line_px([(int(gx) - 2, int(gy) + 3), (int(gx) - 1, int(gy) - 2), (int(gx) + 1, int(gy) - 2), (int(gx) + 2, int(gy) + 3)], 'm2'))
    return px


def _paper_lantern(gx, gy, s, g):
    px = {}
    a = math.radians(30)
    ux, uy = s * math.sin(a), -math.cos(a)
    T = (gx + ux * 13, gy + uy * 13)
    put(px, bar((gx - ux * 3, gy - uy * 3), T, .8, .7, 'w', '210'))
    c = (T[0] + s * 1, T[1] + 7)
    put(px, line_px([(int(T[0]), int(T[1])), (int(c[0]), int(c[1]) - 5)], 'w0'))
    S = K.ell(c[0], c[1], 3.4, 4.0)
    for (x, y) in S:
        r = math.hypot(x + .5 - c[0], (y + .5 - c[1]) * .85)
        px[(x, y)] = 'y4' if r < 1.4 else 'y2' if r < 2.6 else 'y1'
        if (y - int(c[1])) % 2 == 0 and r > 1.8:
            px[(x, y)] = 'y0'
    for x in range(int(c[0]) - 1, int(c[0]) + 2):
        px[(x, int(c[1]) - 4)] = px[(x, int(c[1]) + 4)] = 'x9'
    px[(int(c[0]), int(c[1]) + 5)] = 'y0'
    px[(int(c[0]), int(c[1]) + 6)] = 'y1'
    return px


def _book(cover='p', thick=2, w=8, h=11, clasp=False, chain=False, glyph=False):
    """A book held by its top edge, spine towards the body, hanging beside the leg."""
    def fn(gx, gy, s, g):
        px = {}
        x0 = gx - (w - 2.5 if s < 0 else 2.5)
        y0 = gy - 2
        S = {(x, y) for x in range(int(x0), int(x0 + w)) for y in range(int(y0), int(y0 + h))}
        hp = fill(S, cover, K.SLAB, (0.1, 0.35, 0.8, 0.95))
        lit_edge(hp, S, 'lt')
        put(px, hp)
        # pages on the fore-edge (outward), the spine on the body side
        fx = int(x0) if s < 0 else int(x0 + w - 1)
        sx = int(x0 + w - 1) if s < 0 else int(x0)
        for y in range(int(y0) + 1, int(y0 + h) - 1):
            px[(fx, y)] = 'xf' if y % 2 else 'x1'
            px[(sx, y)] = cover + '0'
        for x in range(int(x0), int(x0 + w)):
            px[(x, int(y0 + h) - 1)] = cover + '3' if x != fx else 'xf'
        if clasp:
            put(px, bar((fx - s * 0, y0 + h / 2 - 1), (fx - s * 2.5, y0 + h / 2 - 1), .8, .8, 'a', '41'))
        if glyph:
            c = (x0 + w / 2, y0 + h / 2)
            put(px, {q: 'a2' for q in K.edge(K.ell(c[0], c[1], 2.3, 2.3))})
            px[(int(c[0]), int(c[1]))] = 'a4'
        if chain:
            for k in range(5):
                px[(int(sx - s * 0) + (1 if s < 0 else -1) * 0, int(y0 + h) + k)] = 'm2' if k % 2 else 'm0'
        return px
    return fn


def _scroll(gx, gy, s, g):
    px = {}
    put(px, bar((gx - 1, gy - 4), (gx - 1, gy + 9), 1.8, 1.8, 'u', '421033', round_end=True))
    for y in (int(gy) - 5, int(gy) + 9):
        put(px, bar((gx - 1, y), (gx - 1, y + 1), 1.0, 1.0, 'w', '210'))
    px[(int(gx) - 1, int(gy) + 3)] = 'y1'
    px[(int(gx) - 2, int(gy) + 3)] = 'y2'
    return px


def _fan_open(gx, gy, s, g):
    """An open folding fan held up beside the shoulder: ribs fanning out, a painted leaf, lit upper-left."""
    px = {}
    c = (gx + s * .5, gy - 2)
    R0, R1 = 4.0, 13.5
    for (x, y) in K.ell(c[0], c[1], R1, R1):
        dx, dy = x + .5 - c[0], y + .5 - c[1]
        r = math.hypot(dx, dy)
        ang = math.degrees(math.atan2(dx * s, -dy))                     # 0 = straight up, + = outward
        if not (-25 <= ang <= 70) or r > R1:
            continue
        if r < R0:
            if abs((ang + 25) % 10.5) < 2.5:
                px[(x, y)] = 'w1'
            continue
        k = int((ang + 25) // 10.5)
        shade_ = '2' if k % 2 == 0 else '1'
        if r > R1 - 1.2:
            shade_ = '0'
        px[(x, y)] = 'l' + shade_
    for k in range(10):                                                 # the ribs
        ang = math.radians(-25 + k * 10.5)
        q = (int(c[0] + s * math.sin(ang) * (R1 - .7)), int(c[1] - math.cos(ang) * (R1 - .7)))
        px[q] = 'w0'
    for (x, y) in K.ell(c[0] + s * 5, c[1] - 7, 2.2, 1.6):              # a painted blossom
        if (x, y) in px and px[(x, y)][0] == 'l':
            px[(x, y)] = 'y1'
    return px


def _fan_closed(gx, gy, s, g):
    px = {}
    put(px, bar((gx, gy + 3), (gx + s * 2, gy - 12), 1.0, 1.5, 'w', '4210'))
    px[(int(gx), int(gy) + 4)] = 'y1'
    px[(int(gx), int(gy) + 5)] = 'y0'
    return px


def _cane(head='crook', slot='w'):
    def fn(gx, gy, s, g):
        px = {}
        put(px, bar((gx + s * .2, gy - 3), (gx + s * 2.5, 93), .9, .8, slot, '2103'))
        if head == 'crook':
            put(px, fill(K.stroke([(gx, gy - 2), (gx, gy - 5), (gx - s * 2, gy - 7), (gx - s * 4.5, gy - 6), (gx - s * 5, gy - 3.5)], .95, .8), slot, K.SPHERE))
        elif head == 'knob':
            put(px, ball(gx, gy - 4.5, 1.8, 'a'))
        return px
    return fn


def reg_tools():
    prop('lantern', _lantern_fn, kind='light', grip=True)
    prop('paper_lantern', _paper_lantern, kind='light', tags=['paper lantern', 'lantern', 'festival'], roles=['guide', 'night watch'],
         at=['silk'], rare=1)
    prop('candle', _candle, kind='light', grip=False)
    prop('book', _book('p'), kind='book')
    prop('grimoire', _book('k', w=9, h=12, clasp=True, glyph=True, chain=True), kind='book', tags=['grimoire', 'spellbook', 'tome',
         'necronomicon', 'book of shadows'], roles=['mage', 'warlock', 'cultist', 'witch'], at=['occult', 'castle'], rare=1)
    prop('bible', _book('q', w=7, h=10, glyph=True), kind='book', tags=['bible', 'prayer book', 'scripture', 'holy book', 'missal'],
         roles=['priest', 'nun', 'preacher', 'exorcist'], at=['occult', 'manor', 'frontier', 'castle'], rare=1)
    prop('notebook', _book('a', w=6, h=8), kind='book')
    prop('textbook', _book('t', w=8, h=10), kind='book', tags=['textbook', 'schoolbook', 'homework', 'manga'],
         roles=['student', 'teacher'], at=['school', 'modern'], rare=1)
    prop('scroll', _scroll, kind='book')
    prop('fan', _fan_open, kind='fan', grip=True)
    prop('war_fan', _fan_closed, kind='fan', tags=['tessen', 'war fan', 'folding fan', 'iron fan'], roles=['strategist', 'geisha',
         'scholar'], at=['silk'], rare=1)
    prop('cane', _cane('crook'), kind='tool')
    prop('walking_stick', _cane('knob'), kind='tool', tags=['walking stick', 'gentleman cane', 'sword cane'], roles=['gentleman',
         'noble', 'detective'], at=['manor', 'noir'], rare=1)
    prop('umbrella', _umbrella, kind='tool')
    prop('magnifier', _magnifier, kind='tool', tags=['magnifying glass', 'magnifier', 'lens', 'loupe'], roles=['detective',
         'investigator', 'scholar', 'jeweller'], at=['noir', 'manor', 'modern'])
    prop('briefcase', _hang(lambda gx, top, s, g: _case(gx, top, 'w', 11, 8)), kind='tool', grip=True)
    prop('suitcase', _hang(lambda gx, top, s, g: _case(gx, top, 'p', 12, 10, straps=True)), kind='tool',
         tags=['suitcase', 'luggage', 'valise', 'travel case'], roles=['traveller', 'tourist', 'migrant'], at=['modern', 'noir', 'manor'], rare=1)
    prop('medkit', _hang(lambda gx, top, s, g: _case(gx, top, 'u', 10, 7, cross=True)), kind='tool', grip=True)
    prop('toolbox', _hang(lambda gx, top, s, g: _case(gx, top, 'p', 12, 6, lid=True)), kind='tool', grip=True)
    prop('bag', _hang(lambda gx, top, s, g: _sack(gx, top, 'u')), kind='tool', grip=True)
    prop('coin_pouch', _hang(lambda gx, top, s, g: _sack(gx, top, 'w', small=True), handle=0.5), kind='tool', grip=True)
    prop('bucket', _hang(lambda gx, top, s, g: _bucket(gx, top)), kind='tool', grip=True)
    prop('phone', _phone, kind='tool', grip=False, tags=['phone', 'smartphone', 'mobile', 'cell phone', 'cellphone'])
    prop('tablet', _tablet, kind='tool', grip=False)
    prop('camera', _camera, kind='tool', grip=False, tags=['camera', 'photographer', 'polaroid', 'dslr'],
         roles=['photographer', 'reporter', 'tourist', 'paparazzi'], at=['modern', 'noir', 'school'])
    prop('clipboard', _clipboard, kind='tool', grip=False)
    prop('mic', _mic, kind='tool')
    prop('megaphone', _megaphone, kind='tool')
    prop('coffee', _coffee, kind='drink', grip=False)
    prop('mug', _mug, kind='drink', grip=False)
    prop('teacup', _cup('tea'), kind='drink', grip=False, tags=['teacup', 'tea', 'cup', 'porcelain'], roles=['noble', 'host', 'butler'],
         at=['manor', 'silk'])
    prop('bottle', _bottle('wine'), kind='drink')
    prop('flask', _bottle('flask'), kind='drink')
    prop('potion', _potion, kind='drink', grip=False, tags=['potion', 'elixir', 'vial', 'philtre'], roles=['alchemist', 'healer', 'witch'],
         at=['castle', 'occult'], rare=1)
    prop('gourd', _gourd, kind='drink')
    prop('cigarette', _cigarette, kind='tool', grip=False, tags=['cigarette', 'smoking', 'smoke'], roles=['detective', 'thug', 'singer'],
         at=['noir', 'modern', 'neon'], rare=1)
    prop('cigar', _smoke('cigar'), kind='tool', grip=False, tags=['cigar', 'smoking'], roles=['boss', 'mobster', 'tycoon'],
         at=['noir', 'manor', 'frontier'], rare=1)
    prop('pipe', _smoke('pipe'), kind='tool', grip=False, tags=['pipe', 'tobacco pipe', 'smoking'], roles=['detective', 'professor', 'old salt'],
         at=['manor', 'noir', 'sea', 'frontier'], rare=1)


def _candle(gx, gy, s, g):
    px = {}
    c = gx + s * 1.0
    put(px, bar((c - 3, gy - 2.5), (c + 3, gy - 2.5), .9, .9, 'a', '4103', round_end=True))
    put(px, bar((c, gy - 3), (c, gy - 10), 1.2, 1.2, 'x', 'ff1'))
    S = {q for q, t in px.items() if t[0] == 'x'}
    for (x, y) in S:
        px[(x, y)] = 'x1' if x < c else 'xf'
    px[(int(c), int(gy) - 11)] = 'x9'
    _flame(px, (c, gy - 12.5), h=4.0, w=1.5)
    return px


def _magnifier(gx, gy, s, g):
    px = {}
    a = math.radians(24)
    ux, uy = s * math.sin(a), -math.cos(a)
    A, B = (gx - ux * 3, gy - uy * 3), (gx + ux * 8, gy + uy * 8)
    put(px, bar(A, B, 1.0, 1.0, 'w', '2103'))
    c = (B[0] + ux * 4.4, B[1] + uy * 4.4)
    ring = K.ell(c[0], c[1], 4.2, 4.2) - K.ell(c[0], c[1], 3.0, 3.0)
    put(px, fill(ring, 'a', K.SPHERE))
    for (x, y) in K.ell(c[0], c[1], 3.0, 3.0):
        px[(x, y)] = 'x3' if (x + .5 - c[0]) + (y + .5 - c[1]) < -1.6 else 'xc'
    return px


def _case(gx, top, slot, w, h, cross=False, lid=False, straps=False):
    px = {}
    S, hp = _box(gx - w / 2, top, gx + w / 2, top + h, slot)
    put(px, hp)
    if cross:
        c = (int(gx), int(top + h / 2))
        for k in (-1, 0, 1):
            px[(c[0] + k, c[1])] = px[(c[0], c[1] + k)] = 'x2'
    if lid:
        for x in range(int(gx - w / 2), int(gx + w / 2)):
            px[(x, top + 2)] = slot + '3'
        px[(int(gx), top + 3)] = 'm2'
    if straps:
        for x in (int(gx - w / 4), int(gx + w / 4)):
            for y in range(top, top + h):
                px[(x, y)] = 'w1' if y % 4 else 'm2'
    if slot == 'w':
        px[(int(gx) - 2, top + 1)] = px[(int(gx) + 1, top + 1)] = 'a2'
    return px


def _sack(gx, top, slot, small=False):
    px = {}
    r = 3.0 if small else 4.6
    c = (gx, top + r + (2 if small else 3))
    S = K.blob([(gx - 1.5, top), (gx + 1.5, top), (gx + r * .7, c[1] - r * .6), (gx + r, c[1] + r * .3), (gx + r * .6, c[1] + r),
                (gx - r * .6, c[1] + r), (gx - r, c[1] + r * .3), (gx - r * .7, c[1] - r * .6)], 4)
    put(px, fill(S, slot, K.SPHERE))
    for x in range(int(gx) - 2, int(gx) + 2):
        px[(x, top + 2)] = 'y1' if small else slot + '3'
    if small:
        px[(int(gx) + 1, int(c[1]))] = 'a2'
    else:
        put(px, line_px([(int(gx) - 1, top + 4), (int(gx) - 2, top + 8)], slot + '0'))
    return px


def _bucket(gx, top):
    px = {}
    S = K.poly([(gx - 4.5, top + 1), (gx + 4.5, top + 1), (gx + 3.5, top + 10), (gx - 3.5, top + 10)])
    hp = fill(S, 'w', K.CYL)
    for y in (top + 3, top + 8):
        for x in range(int(gx) - 5, int(gx) + 5):
            if (x, y) in S:
                hp[(x, y)] = 'm2' if x < gx - 1 else 'm1' if x < gx + 2 else 'm0'
    for x in range(int(gx) - 4, int(gx) + 4):
        hp[(x, top + 1)] = 'w3'
    put(px, hp)
    return px


def _tablet(gx, gy, s, g):
    px = {}
    x0 = gx - (8 if s < 0 else 1)
    S, hp = _box(x0, gy - 6, x0 + 9, gy + 7, 'q')
    for x in range(int(x0) + 1, int(x0) + 8):
        for y in range(int(gy) - 5, int(gy) + 6):
            hp[(x, y)] = 'n2' if y < gy - 3 and x < x0 + 4 else 'n1' if (y - int(gy)) % 3 else 'n0'
    put(px, hp)
    fist(px, g, 'L' if s < 0 else 'R', int(gy), wrap=(-1, 3))
    return px


def _camera(gx, gy, s, g):
    px = {}
    x0 = gx - (7 if s < 0 else 1)
    S, hp = _box(x0, gy - 2, x0 + 8, gy + 4, 'q')
    put(px, hp)
    put(px, ball(x0 + 4, gy + 1, 2.0, 'm'))
    px[(int(x0 + 4), int(gy + 1))] = 'x5'
    px[(int(x0 + 1), int(gy - 3))] = 'q1'
    px[(int(x0 + 2), int(gy - 3))] = 'q1'
    put(px, line_px([(int(x0), int(gy) - 1), (int(x0) + 4, int(gy) - 9), (int(x0) + 8, int(gy) - 1)], 'w0'))  # strap
    fist(px, g, 'L' if s < 0 else 'R', int(gy), wrap=(1, 4))
    return px


def _clipboard(gx, gy, s, g):
    px = {}
    x0 = gx - (8 if s < 0 else 1)
    S, hp = _box(x0, gy - 7, x0 + 9, gy + 6, 'w')
    put(px, hp)
    for x in range(int(x0) + 1, int(x0) + 8):
        for y in range(int(gy) - 5, int(gy) + 6):
            px[(x, y)] = 'x1' if (y - int(gy)) % 2 or x in (int(x0) + 1, int(x0) + 7) else 'xk'
    for x in range(int(x0) + 3, int(x0) + 6):
        px[(x, int(gy) - 7)] = 'm2'
        px[(x, int(gy) - 6)] = 'm0'
    fist(px, g, 'L' if s < 0 else 'R', int(gy), wrap=(0, 4))
    return px


def _mic(gx, gy, s, g):
    px = {}
    put(px, bar((gx, gy + 4), (gx + s * 1.5, gy - 6), 1.0, 1.1, 'q', '4103'))
    put(px, ball(gx + s * 1.8, gy - 8.2, 2.1, 'm'))
    for (x, y) in K.ell(gx + s * 1.8, gy - 8.2, 2.1, 2.1):
        if (x + y) % 2 == 0 and px.get((x, y), 'm4')[1] != '4':
            px[(x, y)] = 'm0'
    return px


def _megaphone(gx, gy, s, g):
    px = {}
    put(px, bar((gx, gy + 3), (gx, gy - 2), 1.0, 1.0, 'q', '210'))
    S = K.poly([(gx - 1.5, gy - 3), (gx + 1.5, gy - 3), (gx + 5, gy - 14), (gx - 5, gy - 14)])
    hp = fill(S, 'p', K.CYL)
    for x in range(int(gx) - 5, int(gx) + 6):
        if (x, int(gy) - 14) in S:
            hp[(x, int(gy) - 14)] = 'x1' if x < gx else 'xk'
        if (x, int(gy) - 9) in S:
            hp[(x, int(gy) - 9)] = 'x1' if x < gx - 1 else 'xk'
    put(px, hp)
    return px


def _cup(kind):
    def fn(gx, gy, s, g):
        px = {}
        c = gx + s * .5
        if kind == 'tea':
            S = K.blob([(c - 3.4, gy - 6), (c + 3.4, gy - 6), (c + 2.4, gy - 3), (c, gy - 2.2), (c - 2.4, gy - 3)], 4)
            put(px, fill(S, 'x', K.SPHERE))
            for (x, y) in S:
                px[(x, y)] = 'x1' if x < c else 'xk'
            for x in range(int(c) - 3, int(c) + 4):
                if (x, int(gy) - 6) in S:
                    px[(x, int(gy) - 6)] = 'w0'
            for x in range(int(c) - 4, int(c) + 5):
                px[(x, int(gy) - 2)] = 'x1' if x < c else 'xk'
            px[(int(c) - 1, int(gy) - 4)] = 'g1'
        return px
    return fn


def _bottle(kind):
    def fn(gx, gy, s, g):
        px = {}
        c = gx + s * .2
        if kind == 'wine':
            S = K.blob([(c - 1, gy - 12), (c + 1, gy - 12), (c + 1.2, gy - 8), (c + 2.6, gy - 5), (c + 2.6, gy + 8), (c - 2.6, gy + 8),
                        (c - 2.6, gy - 5), (c - 1.2, gy - 8)], 3)
            hp = fill(S, 'k', K.CYL)
            put(px, hp)
            for y in range(int(gy) + 1, int(gy) + 6):
                for x in range(int(c) - 2, int(c) + 2):
                    if (x, y) in S:
                        px[(x, y)] = 'xf' if x < c else 'x6'
            px[(int(c) - 1, int(gy) - 4)] = 'k4'
            put(px, bar((c, gy - 12.5), (c, gy - 10.5), 1.0, 1.0, 'p', '20'))
        elif kind == 'flask':
            S = K.blob([(c - .8, gy - 8), (c + .8, gy - 8), (c + 1, gy - 5), (c + 3.8, gy - 1), (c + 3.4, gy + 4), (c, gy + 5),
                        (c - 3.4, gy + 4), (c - 3.8, gy - 1), (c - 1, gy - 5)], 4)
            for (x, y) in S:
                px[(x, y)] = 'x3' if y < gy - 2 else ('n1' if x < c + 1 else 'n0')
            gloss(px, S, 'x1', 2)
            put(px, bar((c, gy - 9), (c, gy - 8), 1.0, 1.0, 'w', '20'))
            fist(px, g, 'L' if s < 0 else 'R', int(gy), wrap=(-2, 1))
        return px
    return fn


def _gourd(gx, gy, s, g):
    px = {}
    c = gx + s * .5
    put(px, ball(c, gy + 9, 4.0, 'a'), ball(c, gy + 2.5, 2.8, 'a'))
    put(px, bar((c, gy - 1), (c, gy - 3), .9, .9, 'w', '20'))
    for x in range(int(c) - 2, int(c) + 3):
        px[(x, int(gy) + 5)] = 'y1' if x < c else 'y0'
    return px


def _smoke(kind):
    def fn(gx, gy, s, g):
        px = {}
        o = s
        tip = (gx + o * 1, gy - 4)
        if kind == 'cigar':
            put(px, bar((gx - o * 1, gy - 3.5), (gx + o * 5, gy - 4.5), .9, .9, 'w', '210'))
            px[(int(gx + o * 5), int(gy - 5))] = 'xa'
            px[(int(gx + o * 6), int(gy - 7))] = 'xk'
            px[(int(gx + o * 6), int(gy - 9))] = 'xk'
        else:
            put(px, bar((gx - o * .5, gy - 3), (gx + o * 3, gy - 3.5), .6, .6, 'q', '1'))
            put(px, fill(K.poly([(gx + o * 3, gy - 7), (gx + o * 6, gy - 7), (gx + o * 5.5, gy - 3), (gx + o * 3.5, gy - 3)]), 'w', K.CYL))
            px[(int(gx + o * 4.5), int(gy - 10))] = 'xk'
        fist(px, g, 'L' if s < 0 else 'R', int(gy), wrap=(-2, 4))
        return px
    return fn


# ============================================================================================== PROPS: hand-pixelled things
def sprite(art, legend, ax, ay, gx, gy, s):
    """Pixel art typed as text: each character maps through `legend` to a token (others are empty). Art pixel
    (ax, ay) lands on the grip point; drawn for the left hand (outward = left), mirrored for the right."""
    out = {}
    for j, r in enumerate(art.strip('\n').split('\n')):
        for i, ch in enumerate(r):
            if ch in legend:
                out[(int(gx) + (i - ax) * (1 if s < 0 else -1), int(gy) + j - ay)] = legend[ch]
    return out


_TEDDY = """
........DdbD..
........Dbbd..
..DD....Dbbd..
.DlbD..DbbbD..
.DbmbDDdbbbD..
..DbllllbbbdD.
.DbllhllllbbD.
.DbllklllkbbD.
.DbleellleebD.
.DbllmMMmlbbD.
.DbbmMeemmbbD.
..DbbmmmmbbD..
...DDbbbbdD...
..DbllllbbbD..
.DbbbMMMmbbdD.
DdblMMMMmmbbdD
DdbbMMMMmmbddD
.DdbbmmmmbbdD.
..DbbbbbbbbD..
.DbbbD..DbbbD.
.DlbbD..DlbbD.
.DMmmD..DMmmD.
..DDD....DDD..
"""


def _teddy(gx, gy, s, g):
    """A teddy bear held up by one paw: round ears, muzzle, button eyes, belly patch, felt foot pads."""
    lg = {'D': 'w3', 'd': 'w0', 'b': 'w1', 'l': 'w2', 'h': 'w4', 'm': 'u1', 'M': 'u2', 'e': 'x5', 'k': 'x1'}
    return sprite(_TEDDY, lg, 9, -2, gx, gy, s)


_DOLL = """
.....Ss...
.....ts...
...jhhHj..
..jhHHhhj.
..jhSSShhj
.jhsSsSShj
.jhkesekhj
.jhsrSrshj
..jtsttsj.
..j.kWWk.j
...LWWWWl.
..LLlRllqq
..LlllllqQ
.LLlRlllqQ
.LllllllqQ
.WWWkWWWkk
..WkWkWkk.
...s...t..
...s...t..
...e...e..
"""


def _doll(gx, gy, s, g):
    """A porcelain doll held by her raised arm: ringlets, painted eyes and cheeks, a lace collar and hem."""
    lg = {'j': 'h0', 'h': 'h1', 'H': 'h2', 's': 's1', 'S': 's2', 't': 's0', 'e': 'x5', 'k': 'x1', 'r': 'r1',
          'W': 'x1', 'L': 'l2', 'l': 'l1', 'R': 'l4', 'q': 'l0', 'Q': 'l3'}
    return sprite(_DOLL, lg, 5, -3, gx, gy, s)


_PHONE = """
.DDDDD.
DDDoDDD
DnaaabD
DaaabbD
DabBbcD
DabbbcD
DbBbbcD
DbbbccD
DbbcccD
DDDDDDD
.DDDDD.
"""


def _phone(gx, gy, s, g):
    """A smartphone held up, screen to the viewer: bezel, camera dot, a glare on the glass, two message bubbles."""
    lg = {'D': 'q3', 'o': 'x5', 'n': 'x1', 'a': 'n2', 'b': 'n1', 'B': 'n4', 'c': 'n0'}
    px = sprite(_PHONE, lg, 3, 9, gx, gy, s)
    fist(px, g, 'L' if s < 0 else 'R', int(gy), wrap=(0, 4))
    return px


_COFFEE = """
...AB...
.AAAABB.
CBBBBBBC
.UUuuuv.
.UUuuuvv
.SSsssst
.SSsssst
.SSsssst
.UUuuuvv
..Uuuuv.
..Uuuuv.
..Uuuvv.
...vvv..
"""


def _coffee(gx, gy, s, g):
    """A takeaway coffee: domed lid with the sip nub, paper cup, cardboard sleeve."""
    lg = {'A': 'x1', 'B': 'xk', 'C': 'x6', 'U': 'u2', 'u': 'u1', 'v': 'u0', 'S': 'w2', 's': 'w1', 't': 'w0'}
    px = sprite(_COFFEE, lg, 4, 6, gx, gy, s)
    fist(px, g, 'L' if s < 0 else 'R', int(gy), wrap=(-1, 3))
    return px


_MUG = """
..fFffFg...
.fFffffgg..
DWWwwwwdD..
DWwwwwwdDMM
DMMmmmmMDM.M
DWwwwwwdD..M
DWwwwwwdD..M
DWwwwwwdDMM.
DMMmmmmMD...
DWwwwwwdD...
.DDDDDDD....
"""


def _mug(gx, gy, s, g):
    """A tankard held by its handle: foam head, staves and two iron hoops."""
    lg = {'f': 'x1', 'F': 'xf', 'g': 'xk', 'D': 'w3', 'W': 'w2', 'w': 'w1', 'd': 'w0', 'M': 'm2', 'm': 'm0'}
    px = sprite(_MUG, lg, 10, 5, gx, gy, s)
    fist(px, g, 'L' if s < 0 else 'R', int(gy), wrap=(-1, 3))
    return px


def _potion(gx, gy, s, g):
    """A round-bottomed flask held by the neck: cork, glass neck, coloured draught with a meniscus, glass rim light."""
    px = {}
    c = gx + s * .3
    bulb = K.ell(c, gy + 8.5, 4.6, 4.4)
    neck = {(x, y) for x in range(int(c) - 1, int(c) + 1) for y in range(int(gy) - 4, int(gy) + 5)}
    lvl = gy + 6.2
    for (x, y) in bulb | neck:
        if y + .5 < lvl:
            px[(x, y)] = 'x3'
        else:
            px[(x, y)] = 'l1'
    put(px, K.ball_light({p for p in bulb if p[1] + .5 >= lvl}, 'l', c, gy + 8.5, 4.6))
    for (x, y) in bulb:
        if (x, y - 1) not in bulb | neck or (x - 1, y) not in bulb or (x + 1, y) not in bulb or (x, y + 1) not in bulb:
            px[(x, y)] = 'xc' if px[(x, y)] == 'x3' else px[(x, y)][0] + ('3' if x > c else '2')
    for x in range(int(c) - 3, int(c) + 4):
        if (x, int(lvl)) in bulb:
            px[(x, int(lvl))] = 'l4' if x < c else 'l2'                    # the meniscus
    for p in ((int(c) - 3, int(gy) + 7), (int(c) - 3, int(gy) + 8), (int(c) - 2, int(gy) + 6)):
        px[p] = 'x1'                                                       # glass light, upper left
    put(px, bar((c - .5, gy - 6.5), (c - .5, gy - 4.2), 1.4, 1.4, 'w', '2103'))   # the cork
    fist(px, g, 'L' if s < 0 else 'R', int(gy), wrap=(-2, 2))
    return px


def _cigarette(gx, gy, s, g):
    """A cigarette between the fingers: white paper, tan filter, glowing tip, a thin curl of smoke."""
    px = {}
    o = s
    y = int(gy) - 1
    x0 = int(gx) + o * 1
    for k in range(5):
        px[(x0 + o * k, y)] = 'xf' if k < 2 else 'x1'
    px[(x0 + o * 5, y)] = 'x6'                                            # ash
    px[(x0 + o * 6, y)] = 'xa'                                            # ember
    for k, (dx, dy) in enumerate(((6, -2), (7, -3), (7, -4), (6, -5), (6, -6), (7, -7), (8, -8))):
        px[(x0 + o * dx, y + dy)] = 'xk' if k < 4 else 'xc'
    fist(px, g, 'L' if s < 0 else 'R', int(gy), wrap=(-2, 4))
    return px


_LAPTOP = """
QQQQQQQQQQQQQ.
QNNNNNNNNNNNQ.
QNngnnnnnnnoQ.
QNnBBBBnnnnoQ.
QNnnnnnnnnnoQ.
QNnBBBnnnnooQ.
QNnnnnnBBnooQ.
QNnnnnnnnoooQ.
QQQQQQQQQQQQQ.
.MmmmmmmmmmmmM
.MkmkmkmkmkmmM
MmkmkmkmkmkmmM
MmmmmmmmmmmmmM
.ddddddddddddd
"""


def _laptop(gx, gy, s, g):
    """A laptop held half-open by its base: screen with a glare and lines of text, keyboard rows, the base's edge."""
    lg = {'Q': 'q3', 'N': 'q0', 'n': 'n1', 'g': 'n4', 'B': 'n2', 'o': 'n0', 'M': 'm1', 'm': 'm2', 'k': 'q0', 'd': 'm3'}
    px = sprite(_LAPTOP, lg, 1, 10, gx, gy, s)
    fist(px, g, 'L' if s < 0 else 'R', int(gy), wrap=(0, 4))
    return px


def _ball(gx, gy, s, g):
    """A sports ball against the hip under the hand: a lit sphere with two curved seams."""
    px = {}
    c = (gx - s * 4.5, gy + 1.5)
    S = K.ell(c[0], c[1], 5.6, 5.6)
    put(px, K.ball_light(S, 'p', c[0], c[1], 5.6))
    put(px, {p: 'p3' for p in K.path([(int(c[0]) - 5, int(c[1]) - 1), (int(c[0]) - 1, int(c[1]) + 1), (int(c[0]) + 5, int(c[1]))])
             if p in S})
    put(px, {p: 'p3' for p in K.path([(int(c[0]) - 1, int(c[1]) - 5), (int(c[0]) + 1, int(c[1]) - 1), (int(c[0]), int(c[1]) + 5)])
             if p in S})
    fist(px, g, 'L' if s < 0 else 'R', int(gy), wrap=(-2, 4))
    return px


def _fit_prof(gx, gy, s, g, draw, u_hand, angles, axis):
    """A Prof object held at u_hand on its axis; axis(a, o) -> (d, n) for angle a; first angle that fits."""
    def build(a):
        d, n = axis(a, s)
        P = Prof((gx - u_hand * d[0], gy + .5 - u_hand * d[1]), d, n)
        draw(P)
        return P
    return fit_angle(build, angles)


def _guitar_draw(P):
    """Acoustic guitar along u (0 = tail): lower and upper bouts, sound hole, bridge, pickguard, neck, headstock."""
    body = P.poly([(0, -6.2), (3, -7.0), (7, -6.2), (9.5, -4.6), (12, -5.4), (15.5, -4.4), (16.5, 0), (15.5, 4.4), (12, 5.4),
                   (9.5, 4.6), (7, 6.2), (3, 7.0), (0, 6.2), (-.6, 0)], 'a', '42103', smooth=True)
    for p in K.edge(body):                                                 # the binding
        P.px[p] = 'w0'
    P.ring(11.2, 0, 2.3, 2.3, 1.0, 'w3')
    P.ell(11.2, 0, 1.4, 1.4, 'w', '3')                                    # sound hole
    P.rect(3.6, 5.0, -3.0, 3.0, 'w', '2103')                              # bridge
    P.poly([(12.6, 1.4), (15, 1.2), (15, 3.8), (13, 3.4)], 'w', '210')   # pickguard
    P.rect(15.5, 33, -1.2, 1.2, 'w', '4213')                              # neck, fretboard
    for u in (19, 22, 25, 28, 31):
        P.seg(u, -1.0, u, 1.0, 'm2')
    P.seg(5, 0, 33, 0, 'xk')                                             # strings
    P.poly([(33, -1.6), (38, -2.2), (38.6, 0), (38, 2.2), (33, 1.6)], 'q', '4210')   # headstock, pegs
    for u in (34.6, 36.6):
        P.dot(u, -2.6, 'm4').dot(u, 2.4, 'm2')


def _lute_draw(P):
    """Lute along u: pear-shaped bowl, carved rosette, short fretted neck, pegbox bent back."""
    P.poly([(0, -4.0), (3, -6.6), (8, -7.0), (12.5, -5.4), (16, -2.6), (17.5, 0), (16, 2.6), (12.5, 5.4), (8, 7.0), (3, 6.6),
            (0, 4.0), (-1, 0)], 'w', '42103', smooth=True)
    for k, v in ((4, -4.6), (7, -5.4), (10, -4.6)):                       # staves of the bowl
        P.seg(k - 2, v * .55, k + 4, v, 'w0')
    P.ring(10.6, 0, 2.6, 2.6, .9, 'w3')
    P.ell(10.6, 0, 1.6, 1.6, 'a', '20')                                   # the rosette
    P.dot(10.6, 0, 'w3')
    P.rect(3.2, 4.4, -3.2, 3.2, 'w', '3')
    P.rect(17, 28, -1.2, 1.2, 'w', '4213')
    for u in (19.5, 22, 24.5):
        P.seg(u, -1.0, u, 1.0, 'u1')
    P.seg(4, 0, 28, 0, 'xk')
    P.poly([(28, -1.4), (31.5, -3.4), (33, -2.4), (29.4, 1.4)], 'w', '4210')   # pegbox, bent back
    for u in (29.5, 31):
        P.dot(u, -3.4, 'u2')


def _across(a, o):
    """An instrument held by the neck: neck up and out towards the hand, the body down across the thighs."""
    t = math.radians(a)
    return (o * math.cos(t), -math.sin(t)), (math.sin(t), o * math.cos(t))


def _guitar_held(gx, gy, s, g):
    P = _fit_prof(gx, gy, s, g, _guitar_draw, 28.5, range(24, 70, 3), _across)
    return P.render(g)


def _lute_held(gx, gy, s, g):
    P = _fit_prof(gx, gy, s, g, _lute_draw, 24.0, range(24, 70, 3), _across)
    return P.render(g)


def _violin_draw(P):
    """Violin along u (0 = the tail): waisted body with f-holes, bridge, black fingerboard and tailpiece, scroll."""
    P.poly([(0, -4.7), (2.6, -5.5), (5.7, -4.7), (7.3, -3.4), (9.1, -4.4), (12.5, -4.2), (13.8, 0), (12.5, 4.2), (9.1, 4.4),
            (7.3, 3.4), (5.7, 4.7), (2.6, 5.5), (0, 4.7), (-.8, 0)], 'p', '42103', smooth=True)
    P.rect(1.3, 6.8, -1.0, 1.0, 'q', '30')                                # tailpiece
    P.seg(6.8, -2.6, 6.8, 2.6, 'u2')                                       # bridge
    for v in (-2.6, 2.6):                                                  # f-holes
        P.seg(4.7, v, 8.8, v * 1.04, 'x5')
    P.rect(7.0, 21.5, -1.2, 1.2, 'q', '210')                               # fingerboard
    P.rect(13.8, 21.5, -1.0, 1.0, 'p', '210')                              # neck
    P.ell(22.9, 0, 1.8, 2.0, 'p', '4210')                                  # the scroll
    P.dot(22.9, 0, 'p3').dot(21.3, -1.8, 'q1').dot(21.3, 1.8, 'q1')


def _violin_held(gx, gy, s, g):
    """Held by the neck, hanging at the side, scroll above the fist."""
    def ax(a, o):
        t = math.radians(a)
        return (o * math.sin(t), -math.cos(t)), (math.cos(t), o * math.sin(t))
    P = _fit_prof(gx, gy, s, g, _violin_draw, 19.5, range(10, 50, 3), ax)
    return P.render(g)


def _violin_bow(gx, gy, s, g):
    """The bow in the other hand, tip down and out: stick, pale hair, the frog under the fist."""
    px = {}
    a, b = (gx - s * .5, gy - 4), (gx + s * 7, gy + 19)
    put(px, line_px([(int(a[0]), int(a[1])), (int(b[0]), int(b[1]))], 'w0', smooth=False))
    put(px, line_px([(int(a[0]) - s, int(a[1]) + 3), (int(b[0]) - s, int(b[1]))], 'xf', smooth=False))
    put(px, bar((gx - s * .6, gy + 2), (gx + s * .2, gy + 5), 1.0, 1.0, 'q', '210'))
    px[(int(b[0]), int(b[1]) + 1)] = 'x1'
    return px


def _umbrella(gx, gy, s, g):
    """A closed umbrella: crook handle over the fist, the furled canopy with its rib folds and tie strap, ferrule."""
    def draw(P):
        P.rect(-1, 30, -.5, .5, 'm', '20')                                 # shaft and ferrule
        P.poly([(4, 0), (6, -2.8), (10, -3.2), (18, -2.0), (24, -.6), (26, 0), (24, .6), (18, 2.0), (10, 3.2), (6, 2.8)],
               'k', '42103', smooth=True)
        for v0, v1 in ((-2.6, -1.4), (-1.0, .2), (.8, 1.6)):                # folds
            P.seg(7, v0, 23, v1 * .4, 'k0')
        P.rect(12.5, 14, -3.6, 3.6, 'k', '3')                              # the tie strap and its button
        P.dot(13.2, -3.0, 'm4')
        P.rect(3.0, 4.2, -1.2, 1.2, 'm', '21')
        P.dot(30.3, 0, 'm4')

    def ax(a, o):
        t = math.radians(a)
        return (-o * math.sin(t), math.cos(t)), (math.cos(t), o * math.sin(t))
    P = _fit_prof(gx, gy, s, g, draw, 0.0, range(10, 30, 2), ax)
    px = P.render(g)
    put(px, fill(K.stroke([(gx, gy - 2), (gx, gy - 5), (gx - s * 2, gy - 7), (gx - s * 4.2, gy - 6.2), (gx - s * 4.6, gy - 4)], 1.0, .9),
                 'w', K.SPHERE))
    return px


# ============================================================================================== ARMOR (over the outfit)
# Every piece is cut from the body's own silhouette (grown over the clothes), so the female and male drawings fit their
# bodies; materials are tone rules laid over a form-shaded base: plate (rolled lip, ridge, lames), mail (ring rows),
# scale, lamellar (laced plates), quilted cloth, leather (edge stitching), fur (clumped curls), bone (fixed bone
# ramp), tactical fabric (webbing rows) and tech plates (seams + glow lines).
_MC = {}


def M(g):
    """Masks of body g: torso, both arms (+ hands), both legs, feet; cached."""
    if g not in _MC:
        S = K.body_shapes(g)
        arms = S['arm'] | K.mirror(S['arm'])
        hands = S['hand'] | K.mirror(S['hand'])
        legs = S['leg'] | K.mirror(S['leg'])
        feet = S['foot'] | K.mirror(S['foot'])
        _MC[g] = dict(torso=S['torso'], arms=arms, armL=S['arm'], hands=hands, legs=legs, legL=S['leg'], feet=feet,
                      A=K.ANCHORS[g], G=K.BODY_GEO[g])
    return _MC[g]


def rows_in(S, y0, y1):
    return {(x, y) for x, y in S if y0 <= y <= y1}


def chest(g, y0, y1, out=2, neck=(6.2, 3.6), arms_out=1, cy=37.6):
    """The torso between the arms, grown `out` px over the clothes, rows y0..y1, a neck opening cut at the top."""
    m = M(g)
    S = rows_in(K.grow(m['torso'], out), y0, y1) - K.grow(m['arms'] | m['hands'], arms_out)
    if neck:
        S -= K.ell(32, cy, neck[0], neck[1])
    return S


def shoulder(g, side, rx=5.6, ry=4.4, dy=0.0, dx=0.0):
    """A dome over the shoulder / deltoid (L screen side; mirror for R)."""
    m = M(g)
    cx, cy = m['G']['delt'][0] - 0.6 + dx, m['G']['delt'][1] - 1.6 + dy
    S = K.ell(cx, cy, rx, ry)
    S = {(x, y) for x, y in S if y <= cy + ry * .55}
    return S if side == 'L' else K.mirror(S)


def forearm(g, y0=None, y1=None, out=1):
    m = M(g)
    e = m['A']['elbow_y']
    S = rows_in(K.grow(m['arms'], out), (y0 or e + 2), (y1 or m['A']['wrist_y']))
    return S


def upper_arm(g, y0=None, y1=None, out=1):
    m = M(g)
    return rows_in(K.grow(m['arms'], out), y0 or 44, y1 or m['A']['elbow_y'] - 1)


def thighs(g, y0=70, y1=79, out=1):
    return rows_in(K.grow(M(g)['legs'], out), y0, y1)


def hips(g, y0, y1, out=2, flare=1):
    """A skirt of plates / tassets round the hips (follows the hip line, flares a little)."""
    m = M(g)
    S = rows_in(K.grow(m['torso'] | rows_in(m['legs'], 0, y1), out), y0, y1) - K.grow(m['arms'] | m['hands'], 1)
    for k in range(flare):
        S |= {(x + (-1 if x < 32 else 1), y) for x, y in S if y > (y0 + y1) / 2}
    return S - K.grow(m['arms'] | m['hands'], 1)


def sides(S):
    """S split at the mirror axis into (left, right)."""
    return {p for p in S if p[0] < 32}, {p for p in S if p[0] >= 32}


# ---------------------------------------------------------------------------------------------- material rules
def mat_plate(S, slot='m', ridge=True, lip=True, g='m', bust=True, cuts=(0.14, 0.38, 0.7, 0.9), dirs=K.CYL):
    """Polished plate: cylinder light, a bright rolled lip on the top edge, a deep rim below, a centre ridge (lit
    left face / dark right face); the female breastplate gets two sculpted cups, the male one a pectoral ridge."""
    px = fill(S, slot, dirs, cuts)
    if not S:
        return px
    ys = [y for _, y in S]
    y0 = min(ys)
    if lip:
        for (x, y) in S:
            if (x, y - 1) not in S:
                px[(x, y)] = slot + ('4' if x < 36 else '2')
                if (x, y + 1) in S:
                    px[(x, y + 1)] = slot + '0'
    if ridge:
        for (x, y) in S:
            if x == 31 and (x, y - 1) in S and px.get((x, y), '')[1:] not in ('',):
                px[(x, y)] = slot + '2'
            if x == 32 and (x, y - 1) in S:
                px[(x, y)] = slot + ('1' if px[(x, y)][1] in '24' else '0')
    if bust and g == 'f':
        for cx in (26.0, 38.0):
            D = K.ell(cx, 50.6, 5.2, 4.2) & S
            if D:
                L = K.lambert(D, slot, 49.6, 4.6)
                px.update(L)
                for (x, y) in D:
                    if (x, y + 1) not in D and (x, y + 1) in S:
                        px[(x, y + 1)] = slot + '3' if x > 31 else slot + '0'
    elif bust and g == 'm':
        for (x, y) in K.path([(20, 52), (24, 54), (29, 54), (31, 53)]):
            for q in ((x, y), (63 - x, y)):
                if q in S and px[q][1] not in '3':
                    px[q] = slot + '0'
    rim(px, S, sides='b')
    return px


def lames(px, S, slot, step=3, y0=None, y1=None, start=0):
    """Horizontal plate lames: each band's top row lit, a dark seam under the band above."""
    ys = [y for _, y in S]
    y0 = min(ys) if y0 is None else y0
    y1 = max(ys) if y1 is None else y1
    for (x, y) in S:
        if y0 <= y <= y1:
            k = (y - y0 - start) % step
            if k == 0:
                px[(x, y)] = slot + ('3' if x > 40 else '0')
            elif k == 1:
                px[(x, y)] = slot + ('4' if x < 26 else '2' if x < 40 else '1')
    return px


def mat_form(S, slot, g='m'):
    """The form ramp under a textured material: cylinder light, then one step darker down the right flank, at the
    far left rim, in the shadow under the chest and in the last rows above the hem."""
    px = fill(S, slot, K.CYL, (0.03, 0.2, 0.56, 0.84), bias=.12)
    if not S:
        return px
    cb = K.ANCHORS.get(g, K.ANCHORS['m'])['chest'][3]
    yb = max(y for _, y in S)
    ext = {}
    for x, y in S:
        a, b = ext.get(y, (x, x))
        ext[y] = (min(a, x), max(b, x))
    for (x, y) in S:
        a, b = ext[y]
        t = px[(x, y)][1]
        if x >= b - 2 or x == a:
            t = _DN[t]
        if cb <= y <= cb + 2 or y >= yb - 2:
            t = _DN[t]
        px[(x, y)] = slot + t
    return px


def mat_mail(S, slot='m', base=None, g='m'):
    """Riveted mail over the form ramp: staggered rows of rings, each ring a 2px lit arc on top and a shadowed gap
    beside it -- one tone step either way, so the rows read and the form stays."""
    px = base or mat_form(S, slot, g)
    for (x, y) in S:
        row = y // 2
        u = (x + (2 if row % 2 else 0)) % 4
        t = px[(x, y)][1]
        if y % 2 == 0 and u in (1, 2):
            px[(x, y)] = slot + _UPC[t]
        elif y % 2 == 1 and u == 0:
            px[(x, y)] = slot + _DN[t]
    return px


def mat_scale(S, slot='m', w=4, h=3, base=None, g='m'):
    """Overlapping scales over the form ramp: staggered half-ovals, a lit cap pixel, a 1px shadow lip under each
    scale's rounded edge (one tone step)."""
    px = base or mat_form(S, slot, g)
    for (x, y) in S:
        band = y // h
        u = (x + ((w // 2) if band % 2 else 0)) % w
        v = y % h
        t = px[(x, y)][1]
        if v == h - 1 and 0 < u < w - 1:
            px[(x, y)] = slot + _DN[t]
        elif v == h - 2 and u in (0, w - 1):
            px[(x, y)] = slot + _DN[t]
        elif v == 0 and u == 1:
            px[(x, y)] = slot + _UPC[t]
    return px


def mat_lamellar(S, slot='m', lace='y', w=2, h=4, base=None):
    """Lamellar: bands of narrow vertical plates (seams every w px), a lacing row on each band's top."""
    px = base or fill(S, slot, K.CYL, (0.12, 0.38, 0.72, 0.9))
    for (x, y) in S:
        v = y % h
        t = px[(x, y)][1]
        if v == 0:
            px[(x, y)] = lace + ('1' if x % 2 else '2' if x < 32 else '0')
        elif v == h - 1:
            px[(x, y)] = slot + _DN[t]
        elif x % w == 0:
            px[(x, y)] = slot + _DN[t]
        elif v == 1 and t in '01':
            px[(x, y)] = slot + _UP[t]
    return px


def mat_quilt(S, slot='t', step=3, base=None):
    """Quilted padding: vertical stitched channels, each puffed (lit left half, shadowed seam)."""
    px = base or fill(S, slot, K.CYL, (0.12, 0.38, 0.72, 0.9))
    for (x, y) in S:
        t = px[(x, y)][1]
        k = x % step
        if k == 0:
            px[(x, y)] = slot + _DN[t]
        elif k == 1 and t in '01':
            px[(x, y)] = slot + _UP[t]
    for (x, y) in S:
        if y % 6 == 0 and x % step == 0:
            px[(x, y)] = slot + '3'
    return px


def mat_leather(S, slot='w', stitch=True, base=None):
    px = base or fill(S, slot, K.CYL, (0.14, 0.4, 0.74, 0.92))
    if stitch:
        inner = K.shrink(S, 1)
        for (x, y) in K.edge(inner):
            if (x + y) % 2 == 0 and px[(x, y)][1] in '102':
                px[(x, y)] = slot + _UP[px[(x, y)][1]]
    rim(px, S, sides='b')
    return px


def mat_fur(S, slot='u', seed=1):
    """Fur: lit as one soft mass, then clumped into curls with K.curls (drawn in h, recoloured)."""
    base = recolor(K.shade(set(S), 'h', (0.16, 0.42, 0.72, 0.9), dirs=K.SPHERE), 'h', 'h')
    cur = K.curls(base, set(S), seed, sp=3.2, r=1.7)
    for (x, y) in S:                                                     # ragged lower edge
        if (x, y + 1) not in S and (x * 7 + seed) % 3 == 0:
            cur[(x, y)] = 'h3'
    return recolor(cur, 'h', slot)


def mat_bone(S, kind='plate'):
    """Bone: the fixed bone ramp (x1 highlight, xf base, x6 shade, xk deep), cylinder lit."""
    T = K.shade_t(set(S), K.CYL)
    m = {}
    for p, t in T.items():
        m[p] = 'x1' if t < .2 else 'xf' if t < .6 else 'x6' if t < .88 else 'xk'
    for (x, y) in S:
        if (x, y + 1) not in S:
            m[(x, y)] = 'xk'
    return m


def mat_tech(S, slot='q', seams='n', step=6, base=None, glow=True):
    """Tech plates: smooth slab light, panel seams (dark) every step rows, thin glow lines on some seams."""
    px = base or fill(S, slot, K.CYL, (0.14, 0.42, 0.75, 0.92))
    lit_edge(px, S, 'lt')
    ys = [y for _, y in S]
    y0 = min(ys)
    for (x, y) in S:
        if (y - y0) % step == step - 1 and (x, y - 1) in S and (x, y + 1) in S:
            px[(x, y)] = slot + '3'
            if glow and seams and 26 <= x <= 37 and (y - y0) // step % 2 == 0:
                px[(x, y)] = seams + '2'
    rim(px, S, sides='rb')
    return px


def mat_webbing(px, S, slot='q', y0=None, y1=None, step=3):
    """MOLLE webbing: dark horizontal strap rows with a lit edge, slots cut every 4 px."""
    ys = [y for _, y in S]
    y0 = min(ys) if y0 is None else y0
    y1 = max(ys) if y1 is None else y1
    for (x, y) in S:
        if y0 <= y <= y1 and (y - y0) % step == 0:
            px[(x, y)] = slot + ('0' if x % 4 else '3')
            if (x, y - 1) in S and y - 1 >= y0:
                px[(x, y - 1)] = slot + ('2' if x < 32 else '1') if px[(x, y - 1)][0] == slot else px[(x, y - 1)]
    return px


def pouch(px, x0, y0, w, h, slot='q', flap=True):
    S = {(x, y) for x in range(x0, x0 + w) for y in range(y0, y0 + h)}
    hp = _block(S, slot)
    if flap:
        for x in range(x0, x0 + w):
            hp[(x, y0 + 1)] = slot + '3'
        hp[(x0 + w // 2, y0 + 2)] = 'm2'
    px.update(hp)
    return S




def buckle(px, x, y, slot='a'):
    for q, t in (((x, y), '4'), ((x + 1, y), '2'), ((x, y + 1), '2'), ((x + 1, y + 1), '0')):
        px[q] = slot + t
    return px


def rivets(px, S, ys, n=4, slot='m', split=True):
    """Rows of rivets: on each row y, n per half (or n across), evenly inside the row; each a highlight pixel with
    its shadow pixel below right."""
    for y in ys:
        xs = sorted(x for x, yy in S if yy == y)
        if len(xs) < 4:
            continue
        spans = [[x for x in xs if x < 31], [x for x in xs if x > 32]] if split else [xs]
        for sp in spans:
            if len(sp) < 4:
                continue
            a, b = sp[0] + 1.5, sp[-1] - 1.5
            for k in range(n):
                x = int(round(a + (b - a) * (k + .5) / n))
                if (x, y) in S and (x + 1, y + 1) in S:
                    px[(x, y)] = slot + '4'
                    px[(x + 1, y + 1)] = slot + '3'
    return px


def glow_line(px, pts_, tok='n2'):
    for p in K.path(pts_):
        px[p] = tok
    return px




# ---------------------------------------------------------------------------------------------- composite pieces
def pc_cuirass(g, y0=40, y1=None, slot='m', **kw):
    y1 = y1 or (62 if g == 'f' else 64)
    S = chest(g, y0, y1, **{k: v for k, v in kw.items() if k in ('out', 'neck', 'cy')})
    return S, mat_plate(S, slot, g=g, **{k: v for k, v in kw.items() if k in ('ridge', 'lip', 'bust')})


def pc_pauldrons(g, slot='m', rx=5.6, ry=4.4, bands=3, dy=0.0, trim=None):
    """Domed shoulder plates: a lit sphere cap over each deltoid, its lames curving down round the dome, a trim rim."""
    px = {}
    m = M(g)
    for side in ('L', 'R'):
        cx, cy = m['G']['delt'][0] - 1.0, m['G']['delt'][1] - 1.0 + dy
        if side == 'R':
            cx = 64 - cx
        S = {(x, y) for (x, y) in K.ell(cx, cy, rx, ry + 1.2) if y <= cy + ry * .75}
        p = K.lambert(S, slot, cy, ry + 1.2)
        top = min(y for _, y in S)
        h = max(2.0, (cy + ry * .75 - top) / bands)
        for (x, y) in S:
            u = (x + .5 - cx) / rx
            v = (y + .5 - top - 1.2 * u * u * h) / h               # lames bend down round the dome
            k = v - math.floor(v)
            if 1 <= v < bands and k < 1 / h + .01:
                p[(x, y)] = slot + '3'
            elif 1 <= v < bands and k < 2 / h + .01:
                p[(x, y)] = slot + _UP[p[(x, y)][1]]
        for (x, y) in S:
            if (x, y + 1) not in S:
                p[(x, y)] = (trim + ('2' if x < 32 else '0')) if trim else slot + '3'
        put(px, p)                       # each drawn in place (not mirrored): the light stays upper left on both
    return px


def pc_vambraces(g, slot='m', kind='plate', y0=None):
    S = forearm(g, y0)
    if kind == 'plate':
        px = fill(S, slot, K.CYL, (0.18, 0.45, 0.75, 0.92))
        for (x, y) in S:
            if (x, y - 1) not in S:
                px[(x, y)] = slot + '4' if x < 32 else slot + '2'
            if (x, y + 1) not in S:
                px[(x, y)] = slot + '3'
    else:
        px = mat_leather(S, slot)
        ys = sorted({y for _, y in S})
        for y in (ys[1], ys[-3]):
            for x in range(64):
                if (x, y) in S:
                    px[(x, y)] = 'w0' if slot != 'w' else 'a1'
    return px


def pc_greaves(g, slot='m', y0=79, kind='plate'):
    S = rows_in(K.grow(M(g)['legs'], 1), y0, 88)
    px = fill(S, slot, K.CYL, (0.18, 0.45, 0.75, 0.92))
    for (x, y) in S:
        if (x, y - 1) not in S:
            px[(x, y)] = slot + '4' if x < 32 else slot + '2'
    if kind == 'plate':                                                  # the knee cop: a small domed plate
        for cx in (25.5, 37.5):
            put(px, K.lambert(K.ell(cx, y0 + 1.5, 3.0, 2.2), slot, y0 + 1, 2.4))
    else:
        for (x, y) in S:
            if (y - y0) % 3 == 1:
                px[(x, y)] = slot + '0'
    rim(px, S, sides='b')
    return px


def pc_tassets(g, slot='m', y0=None, y1=None, n=3, mat='plate'):
    y0 = y0 or (62 if g == 'f' else 64)
    y1 = y1 or 73
    S = hips(g, y0, y1, out=2, flare=1)
    if mat == 'plate':
        px = fill(S, slot, K.CYL, (0.14, 0.4, 0.72, 0.9))
        lames(px, S, slot, step=max(2, (y1 - y0 + 1) // n), y0=y0)
    elif mat == 'lamellar':
        px = mat_lamellar(S, slot)
    elif mat == 'scale':
        px = mat_scale(S, slot, g=g)
    else:
        px = mat_leather(S, slot)
    for (x, y) in S:                                                     # split front / side flaps
        if x in (24, 39) and y > y0 + 1:
            px[(x, y)] = slot + '3'
    rim(px, S, sides='b')
    return px


def pc_gorget(g, slot='m'):
    S = (K.ell(32, 39.5, 8.5, 3.6) - K.ell(32, 37.6, 5.8, 2.8)) | (K.ell(32, 40.5, 6.0, 1.8) - K.ell(32, 39.0, 4.2, 1.6))
    px = K.lambert(S, slot, 38.5, 3.6)
    for (x, y) in S:
        if (x, y + 1) not in S:
            px[(x, y)] = slot + '3'
    return px


def pc_belt(g, y, slot='w', buckle_slot='a', w=2):
    m = M(g)
    S = rows_in(K.grow(m['torso'], 2), y, y + w - 1) - K.grow(m['arms'] | m['hands'], 1)
    px = {}
    for (x, y_) in S:
        px[(x, y_)] = slot + ('2' if y_ == y and x < 36 else '1' if x < 40 else '0')
    rim(px, S, sides='b')
    for k in range(3):
        for j in range(w):
            px[(30 + k, y + j)] = buckle_slot + ('4' if k == 0 and j == 0 else '2' if k < 2 else '0')
    px[(31, y + (w - 1) // 2)] = slot + '3'
    return px


def pc_cross_strap(g, slot='w', y_top=41, y_bot=68, w=1.2, left_to_right=True, ramp='42103'):
    """A strap / baldric from one shoulder to the opposite hip."""
    m = M(g)
    x_sh = 22 if g == 'f' else 20
    x_hp = 42 if g == 'f' else 43
    a, b = ((x_sh, y_top), (x_hp, y_bot)) if left_to_right else ((63 - x_sh, y_top), (63 - x_hp, y_bot))
    S = bar(a, b, w, w, slot, ramp)
    S = {p: t for p, t in S.items() if p not in K.grow(m['arms'] | m['hands'], 1)}
    return S


# ---------------------------------------------------------------------------------------------- the armor recipes
ARMOR = {}


def armor(name, at, tags, roles=(), weight=1, arms='', **meta):
    """Decorator: fn(g) -> px; registered with rows_f / rows_m (one drawing per body)."""
    def deco(fn):
        ARMOR[name] = (fn, dict(at=list(at), tags=list(tags), roles=list(roles), weight=weight, arms=arms, **meta))
        return fn
    return deco


def reg_armor():
    for name, (fn, meta) in ARMOR.items():
        rec = dict(meta)
        rec['kind'] = 'armor'
        rec['rows_f'] = K.inside(fn('f'))
        rec['rows_m'] = K.inside(fn('m'))
        p = K.reg(PARTS, 'armor', name, **rec)
        p['slot'] = 'body'


# castle ---------------------------------------------------------------------------------------
@armor('gambeson', ['castle', 'north', 'frontier'], ['gambeson', 'aketon', 'padded jack', 'arming doublet', 'quilted armor'],
       ['guard', 'soldier', 'squire', 'militia'], weight=1, livery=1)
def _gambeson(g):
    S = chest(g, 40, 72, out=2, neck=(5.4, 3.4))
    px = mat_quilt(S, 't')
    for (x, y) in S:                                                     # a standing collar, a hem band
        if y >= 71:
            px[(x, y)] = 't' + ('0' if y == 72 else '1')
    put(px, {p: 't' + ('2' if p[0] < 32 else '1') for p in K.edge(K.ell(32, 38.6, 6.6, 3.6)) & K.ell(32, 40, 8, 3)})
    put(px, mat_quilt(upper_arm(g, 44, M(g)['A']['elbow_y'] + 1, out=2), 't'))
    return px


@armor('chainmail', ['castle', 'north', 'desert', 'occult'], ['chainmail', 'mail', 'hauberk', 'byrnie', 'chain shirt',
       'coat of mail', 'chain mail'], ['guard', 'soldier', 'knight', 'crusader'], weight=2, livery=1)
def _chainmail(g):
    S = chest(g, 40, 76, out=2, neck=(5.0, 3.0)) | upper_arm(g, 43, M(g)['A']['elbow_y'] + 2, out=2)
    S |= rows_in(K.grow(M(g)['legs'], 2), 72, 76) - K.grow(M(g)['hands'], 1)
    px = mat_mail(S, 'm', g=g)
    coif = K.ell(32, 39.6, 8.6, 3.4) - K.ell(32, 37.4, 5.2, 2.6)
    put(px, mat_mail(coif, 'm', base=K.lambert(coif, 'm', 38.6, 3.4)))
    for (x, y) in S:                                                     # the hem: a dark row, split at the front
        if (x, y + 1) not in S:
            px[(x, y)] = 'm3'
        if x in (31, 32) and y >= 73:
            px.pop((x, y), None)
    return px


@armor('breastplate', ['castle', 'manor', 'frontier'], ['breastplate', 'cuirass', 'chest plate', 'plastron'],
       ['guard', 'soldier', 'conquistador', 'officer'], weight=2, livery=1)
def _breastplate(g):
    S, px = pc_cuirass(g, 41, 60 if g == 'f' else 62)
    put(px, pc_cross_strap(g, 'w', 41, 46, .8), pc_cross_strap(g, 'w', 41, 46, .8, False))
    return px


@armor('plate_cuirass', ['castle'], ['plate cuirass', 'cuirass', 'plate armor', 'breastplate and backplate', 'plate'],
       ['knight', 'guard', 'man-at-arms'], weight=3, livery=1, arms='pauldrons gauntlets sleeve')
def _plate_cuirass(g):
    px = {}
    S, cp = pc_cuirass(g, 41)
    put(px, cp, pc_tassets(g, 'm', n=3), pc_pauldrons(g, 'm', 5.0, 3.8, bands=2))
    put(px, pc_belt(g, (62 if g == 'f' else 64), 'w'))
    return px


@armor('full_plate', ['castle'], ['full plate', 'plate armor', 'suit of armor', 'harness', 'knight armor', 'plate armour'],
       ['knight', 'paladin', 'champion'], weight=3, livery=1, arms='gauntlets', hides=['sleeves'])
def _full_plate(g):
    px = {}
    S, cp = pc_cuirass(g, 40)
    put(px, cp, pc_tassets(g, 'm', n=3), pc_vambraces(g, 'm'), mat_plate(upper_arm(g, 47, None, 1), 'm', ridge=False, lip=False, bust=False))
    put(px, pc_greaves(g, 'm', 78), pc_gorget(g, 'm'))
    th = thighs(g, 73, 78, 1) - K.grow(M(g)['hands'], 1)
    put(px, lames(fill(th, 'm', K.CYL), th, 'm', 3, 73))
    put(px, pc_pauldrons(g, 'm', 6.4, 5.0, bands=3, trim='a'))
    put(px, pc_belt(g, (62 if g == 'f' else 64), 'w'))
    return px


@armor('pauldrons', ['castle', 'north', 'occult', 'neon'], ['pauldrons', 'spaulders', 'shoulder plates', 'shoulder guards'],
       ['guard', 'warrior', 'gladiator'], weight=1)
def _pauldrons(g):
    return pc_pauldrons(g, 'm', 6.0, 4.8, bands=3, trim='a')


@armor('brigandine', ['castle', 'frontier', 'north'], ['brigandine', 'coat of plates', 'jack of plates', 'studded coat'],
       ['mercenary', 'soldier', 'sergeant'], weight=2, livery=1)
def _brigandine(g):
    """Cloth-covered plates: horizontal bands with a stitched seam, three rivets per plate, the front opening."""
    S = chest(g, 41, 70, out=2, neck=(5.6, 3.6))
    px = mat_form(S, 't', g)
    lames(px, S, 't', step=6, y0=44)
    rivets(px, S, range(46, 70, 6), 3, 'a')
    for (x, y) in S:
        if x in (31, 32):
            px[(x, y)] = 't0' if x == 32 else 't1'
    put(px, pc_belt(g, 62 if g == 'f' else 64, 'w'))
    rim(px, S, sides='b')
    return px


@armor('scale_mail', ['castle', 'desert', 'silk', 'occult'], ['scale mail', 'scale armor', 'scale armour', 'lorica squamata',
       'dragon scale'], ['soldier', 'guard', 'warrior'], weight=2)
def _scale_mail(g):
    S = chest(g, 40, 73, out=2, neck=(5.6, 3.4)) | upper_arm(g, 44, M(g)['A']['elbow_y'] - 2, 2)
    px = mat_scale(S, 'm', g=g)
    put(px, pc_belt(g, 62 if g == 'f' else 64, 'w'))
    return px


@armor('leather_armor', ['castle', 'frontier', 'north', 'desert'], ['leather armor', 'studded leather',
       'leather jerkin', 'cuir bouilli', 'leather armour'], ['rogue', 'thief', 'hunter', 'scout', 'ranger', 'bandit'], weight=1)
def _leather_armor(g):
    """Boiled leather: the form ramp, edge stitching, studs only along the front seam and the neckline."""
    S = chest(g, 41, 70, out=2, neck=(5.8, 3.4))
    px = mat_leather(S, 'w', base=mat_form(S, 'w', g))
    inner = K.shrink(S, 1)
    for (x, y) in S:
        if x == 32 and (x, y - 1) in S:
            px[(x, y)] = 'w3'
    for y in range(46, 68, 4):                                           # studs beside the front seam
        for x in (30, 34):
            if (x, y) in inner and (x + 1, y + 1) in S:
                px[(x, y)] = 'm4'
                px[(x + 1, y + 1)] = 'm0'
    top = {}
    for (x, y) in inner:
        if x not in top or y < top[x]:
            top[x] = y
    for x, y in top.items():                                             # and along the neckline
        if x % 4 == 1 and abs(x - 32) > 3:
            px[(x, y)] = 'm4'
    put(px, pc_belt(g, 62 if g == 'f' else 64, 'w', 'm'), pc_vambraces(g, 'w', 'leather'))
    sh = pc_pauldrons(g, 'w', 4.6, 3.4, bands=1)
    put(px, sh)
    return px


@armor('vambraces', ['any'], ['vambraces', 'bracers', 'arm guards', 'gauntlets', 'wrist guards'], ['warrior', 'archer', 'fighter'],
       weight=0)
def _vambraces(g):
    return pc_vambraces(g, 'm', 'plate')


@armor('bracers', ['frontier', 'silk', 'north', 'desert', 'castle'], ['bracers', 'leather bracers', 'wrist wraps', 'arm wraps'],
       ['archer', 'martial artist', 'ranger', 'monk'], weight=0)
def _bracers(g):
    return pc_vambraces(g, 'w', 'leather')


@armor('greaves', ['castle', 'occult', 'desert'], ['greaves', 'shin guards', 'leg armor', 'sabatons'], ['knight', 'soldier'], weight=1)
def _greaves(g):
    return pc_greaves(g, 'm', 79)


@armor('gorget', ['castle', 'manor'], ['gorget', 'neck guard', 'bevor'], ['officer', 'knight'], weight=0)
def _gorget(g):
    return pc_gorget(g, 'm')


@armor('cuirassier', ['manor', 'castle', 'north'], ['cuirassier', 'cuirass', 'polished breastplate', 'cavalry armor'],
       ['cavalry', 'officer', 'hussar', 'guard'], weight=2, livery=1)
def _cuirassier(g):
    S, px = pc_cuirass(g, 42, 60 if g == 'f' else 62, ridge=True)
    for (x, y) in S:                                                     # a brass edge all round
        if any((x + i, y + j) not in S for i, j in ((1, 0), (-1, 0), (0, 1), (0, -1))):
            px[(x, y)] = 'a' + ('2' if x < 32 else '1' if (x + 1, y) in S else '0')
    sh = {}
    for side in ('L', 'R'):
        q = shoulder(g, side, 4.0, 2.6, -1.0)
        sh.update({p: 'a' + ('2' if p[1] < min(y for _, y in q) + 2 else '0') for p in q})
    put(px, sh)
    return px


@armor('lorica', ['castle', 'desert'], ['lorica segmentata', 'segmented armor', 'legionary armor', 'roman armor', 'banded mail'],
       ['legionary', 'centurion', 'soldier'], weight=2, livery=1)
def _lorica(g):
    S = chest(g, 41, 66 if g == 'f' else 67, out=2, neck=(5.6, 3.4))
    px = fill(S, 'm', K.CYL, (0.14, 0.4, 0.72, 0.9))
    lames(px, S, 'm', 3, 50)
    for (x, y) in S:
        if y < 50 and x in (31, 32):
            px[(x, y)] = 'a1'
    put(px, pc_pauldrons(g, 'm', 5.4, 4.6, bands=3))
    # the pteruges: hanging leather strips over the hips
    st = hips(g, 67, 76, out=1, flare=0) - K.grow(M(g)['hands'], 1)
    sp = {}
    for (x, y) in st:
        k = x % 3
        sp[(x, y)] = 'w' + ('3' if k == 0 else '2' if k == 1 and y < 74 else '1')
        if y == 76 and k != 0:
            sp[(x, y)] = 'a1'
    put(px, sp)
    return px


@armor('gladiator', ['desert', 'castle'], ['gladiator', 'manica', 'arm guard', 'galerus'], ['gladiator', 'pit fighter', 'arena'],
       weight=1, rare=1)
def _gladiator(g):
    px = {}
    m = M(g)
    arm = rows_in(K.grow(m['armL'], 1), 42, m['A']['wrist_y'])
    put(px, lames(fill(arm, 'm', K.CYL), arm, 'm', 3))
    sh = K.ell(m['G']['delt'][0] - 1, m['G']['delt'][1] - 3, 6.5, 4.0)
    sh = {p for p in sh if p[1] <= m['G']['delt'][1] - 1}
    put(px, K.lambert(sh, 'm', m['G']['delt'][1] - 4, 4))
    put(px, pc_cross_strap(g, 'w', 42, 66, 1.0), pc_belt(g, 64 if g == 'm' else 62, 'w', 'a', 3))
    return px


# north / occult -------------------------------------------------------------------------------
@armor('fur_and_bone', ['north', 'occult', 'frontier'], ['fur and bone', 'barbarian', 'fur armor', 'tribal armor', 'hide',
       'bone necklace'], ['barbarian', 'shaman', 'hunter', 'berserker', 'tribal'], weight=1)
def _fur_and_bone(g):
    px = {}
    m = M(g)
    # a hide harness: a broad strap over one shoulder and a wide belt
    put(px, pc_cross_strap(g, 'w', 41, 66, 1.6, True, '421033'), pc_belt(g, 63 if g == 'm' else 61, 'w', 'a', 3))
    # fur mantle over both shoulders
    fur = (K.ell(32, 42.0, 19.5 if g == 'm' else 17.0, 5.4) - K.ell(32, 37.0, 6.4, 4.2))
    fur = {p for p in fur if p[1] >= 37}
    put(px, mat_fur(fur, 'u', 3))
    # bone plates: two tusks on the chest, a skull pauldron
    for x0 in (26, 37):
        tusk = bar((x0, 47), (x0 + (2 if x0 < 32 else -2), 53), 1.1, .3, 'x', '1f6k')
        put(px, tusk)
    sk = shoulder(g, 'L', 4.4, 3.8, -.5)
    put(px, mat_bone(sk))
    c = (sum(x for x, _ in sk) / len(sk), sum(y for _, y in sk) / len(sk))
    px[(int(c[0]) - 1, int(c[1]))] = 'x5'
    px[(int(c[0]) + 1, int(c[1]))] = 'x5'
    px[(int(c[0]), int(c[1]) + 2)] = 'xk'
    put(px, pc_vambraces(g, 'w', 'leather'))
    return px


@armor('hide_armor', ['north', 'frontier', 'desert'], ['hide armor', 'hide jerkin', 'pelt', 'rawhide', 'buckskin armor'],
       ['hunter', 'trapper', 'raider', 'wildling'], weight=1)
def _hide_armor(g):
    S = chest(g, 41, 72, out=2, neck=(6.0, 3.6))
    px = mat_leather(S, 'w', stitch=False)
    for (x, y) in S:                                                     # patched hide: lacing down the front
        if x in (31, 32) and y % 3 == 0:
            px[(x, y)] = 'u1' if x == 31 else 'u0'
    edge_ = {(x, y) for (x, y) in S if (x, y + 1) not in S}
    for (x, y) in edge_:                                                 # ragged hem
        if x % 3 == 0:
            px.pop((x, y), None)
    fur = (K.ell(32, 40.6, 11.5, 3.8) - K.ell(32, 37.2, 6.0, 3.6))
    put(px, mat_fur({p for p in fur if p[1] >= 38}, 'u', 7))
    return px


@armor('ring_byrnie', ['north'], ['byrnie', 'ring mail', 'viking mail', 'mail shirt'], ['viking', 'huscarl', 'jarl'], weight=2)
def _ring_byrnie(g):
    S = chest(g, 41, 72, out=2, neck=(5.6, 3.4)) | upper_arm(g, 44, 50, 2)
    px = mat_mail(S, 'm', g=g)
    put(px, pc_belt(g, 62 if g == 'f' else 64, 'w', 'a', 2))
    for (x, y) in S:
        if (x, y + 1) not in S:
            px[(x, y)] = 'w1'
    return px


@armor('bone_armor', ['occult', 'north'], ['bone armor', 'ossuary armor', 'skeletal armor', 'ribcage', 'necromancer armor'],
       ['necromancer', 'cultist', 'death knight', 'shaman'], weight=2, rare=1)
def _bone_armor(g):
    px = {}
    m = M(g)
    # ribs: curved bone bars on a dark leather back
    S = chest(g, 42, 63, out=1, neck=(5.4, 3.4))
    put(px, fill(S, 'w', K.CYL, (0.1, 0.3, 0.5, 0.8), bias=0.2))
    for i, y in enumerate(range(46, 62, 3)):
        w_ = 9.5 - abs(i - 2) * 0.6
        for sgn in (-1, 1):
            rib = K.stroke([(32 + sgn * 1.2, y), (32 + sgn * w_ * .6, y - .8), (32 + sgn * w_, y + 1.2)], .75, .55)
            put(px, {p: t for p, t in mat_bone(rib).items() if p in S})
    sp = {(x, y) for x in (31, 32) for y in range(42, 63)}
    put(px, {p: ('x1' if p[0] == 31 and p[1] % 3 else 'xf' if p[0] == 31 else 'x6' if p[1] % 3 else 'xk') for p in sp})
    for side in ('L', 'R'):                                               # skull pauldrons
        sk = shoulder(g, side, 4.8, 4.2, -.4)
        put(px, mat_bone(sk))
        c = (sum(x for x, _ in sk) // len(sk), sum(y for _, y in sk) // len(sk))
        for dx in (-1, 1):
            px[(c[0] + dx, c[1])] = 'x5'
        px[(c[0], c[1] + 2)] = 'x6'
    return px


@armor('ritual_harness', ['occult'], ['ritual armor', 'cultist harness', 'sigil harness', 'ritual straps', 'occult harness'],
       ['cultist', 'warlock', 'witch hunter', 'exorcist'], weight=0)
def _ritual_harness(g):
    px = {}
    put(px, pc_cross_strap(g, 'w', 41, 68, 1.0), pc_cross_strap(g, 'w', 41, 68, 1.0, False))
    put(px, pc_belt(g, 63 if g == 'm' else 61, 'w', 'a', 2))
    c = (32, 53)                                                          # the sigil medallion where the straps cross
    ring = K.ell(c[0], c[1], 3.4, 3.4)
    put(px, K.lambert(ring, 'a', c[1] - .5, 3.4))
    for p in K.edge(K.ell(c[0], c[1], 2.0, 2.0)):
        px[p] = 'g1'
    px[(c[0], c[1])] = 'n2'
    return px


@armor('demon_plate', ['occult'], ['demon armor', 'black plate', 'infernal armor', 'death knight', 'cursed armor', 'dark knight'],
       ['dark knight', 'death knight', 'warlord', 'demon'], weight=3, rare=1)
def _demon_plate(g):
    px = {}
    S, cp = pc_cuirass(g, 41, slot='q')
    put(px, cp, pc_tassets(g, 'q', n=3), pc_vambraces(g, 'q'), pc_greaves(g, 'q', 79))
    for side in ('L', 'R'):                                               # spiked pauldrons
        sh = shoulder(g, side, 6.2, 4.8, -.4)
        put(px, K.lambert(sh, 'q', min(y for _, y in sh) + 4, 6))
        top = min(sh, key=lambda p: (p[1], p[0] if side == 'L' else -p[0]))
        for k, dx in enumerate((-2, 1, 4)):
            x0 = top[0] + (dx if side == 'L' else -dx)
            put(px, bar((x0, top[1] + 1), (x0 - (2 if side == 'L' else -2), top[1] - 4 + k), .9, .1, 'q', '2103'))
    for y in range(46, 60, 4):                                            # the ember seams
        for x in range(26, 38):
            if (x, y) in S and px[(x, y)][1] in '03':
                px[(x, y)] = 'x2' if 29 <= x <= 34 else 'xd'
    return px


@armor('paladin_plate', ['castle', 'occult'], ['paladin armor', 'holy armor', 'templar armor', 'white plate', 'crusader'],
       ['paladin', 'templar', 'crusader', 'holy knight'], weight=3, rare=1, livery=1)
def _paladin_plate(g):
    px = _full_plate(g)
    # a gilded sunburst on the breast
    c = (32, 50)
    for k in range(8):
        a = k * math.pi / 4
        for r in (2.4, 3.4, 4.2):
            q = (int(c[0] + math.cos(a) * r + .5), int(c[1] + math.sin(a) * r * .9 + .5))
            if q in px:
                px[q] = 'a2' if q[0] < 32 else 'a1'
    put(px, ball(c[0], c[1], 1.8, 'a'))
    return px


# silk ------------------------------------------------------------------------------------------
@armor('lamellar', ['silk', 'north', 'desert'], ['lamellar', 'lamellar cuirass', 'laced armor', 'lamellar armor', 'mingguang'],
       ['soldier', 'general', 'guard', 'cavalry'], weight=2, livery=1)
def _lamellar(g):
    S = chest(g, 41, 66 if g == 'f' else 67, out=2, neck=(5.6, 3.4))
    px = mat_lamellar(S, 'm', 'y')
    put(px, pc_tassets(g, 'm', 66 if g == 'f' else 67, 77, mat='lamellar'))
    put(px, pc_pauldrons(g, 'm', 5.8, 4.6, bands=3, trim='y'))
    put(px, pc_belt(g, 61 if g == 'f' else 63, 'y', 'a', 2))
    return px


@armor('samurai_do', ['silk'], ['samurai armor', 'do', 'o-yoroi', 'yoroi', 'sode', 'kusazuri', 'lacquered armor'],
       ['samurai', 'general', 'daimyo', 'warrior'], weight=3, livery=1)
def _samurai_do(g):
    px = {}
    S = chest(g, 42, 64 if g == 'f' else 65, out=2, neck=(5.8, 3.8))
    do = fill(S, 't', K.CYL, (0.14, 0.4, 0.72, 0.9))
    lames(do, S, 't', 4, 54)                                              # lacquered plates, laced bands
    for (x, y) in S:
        if (y - 54) % 4 == 2 and y > 54 and x % 3 == 0:
            do[(x, y)] = 'y1'
        if y < 54 and (x, y - 1) not in S:
            do[(x, y)] = 'a2'
    put(px, do)
    for side in ('L', 'R'):                                               # sode: flat rectangular shoulder boards
        m = M(g)
        x0, x1 = (m['A']['arm_l'][0] - 2, m['A']['arm_l'][2] + 1)
        sode = {(x, y) for x in range(x0, x1 + 1) for y in range(42, 54)}
        if side == 'R':
            sode = K.mirror(sode)
        sp = mat_lamellar(sode, 't', 'y', w=8, h=3)
        for (x, y) in sode:
            if (x, y + 1) not in sode:
                sp[(x, y)] = 'y0'
        put(px, sp)
    ku = hips(g, 64 if g == 'f' else 65, 78, out=2, flare=1)              # kusazuri: hanging tassets
    kp = mat_lamellar(ku, 't', 'y', w=7, h=3)
    for (x, y) in ku:
        if x in (23, 31, 32, 40):
            kp[(x, y)] = 't3'
    put(px, kp)
    put(px, pc_belt(g, 63 if g == 'f' else 64, 'y', 'y', 1))
    return px


@armor('ashigaru_do', ['silk'], ['ashigaru armor', 'okegawa do', 'foot soldier armor', 'jingasa'], ['ashigaru', 'foot soldier'],
       weight=2, livery=1)
def _ashigaru_do(g):
    S = chest(g, 42, 64 if g == 'f' else 65, out=2, neck=(5.8, 3.8))
    px = fill(S, 't', K.CYL, (0.14, 0.4, 0.72, 0.9))
    lames(px, S, 't', 4, 50)
    rivets(px, S, range(51, 72, 5), 4, 'a')
    ku = hips(g, 65, 74, out=2, flare=1)
    put(px, mat_lamellar(ku, 't', 'y', w=5, h=3))
    return px


@armor('wuxia_vest', ['silk'], ['wuxia vest', 'leather vest', 'martial vest', 'jianghu armor', 'swordsman vest'],
       ['swordsman', 'wanderer', 'bandit', 'martial artist', 'cultivator'], weight=1)
def _wuxia_vest(g):
    px = {}
    S = chest(g, 42, 66, out=2, neck=(7.4, 7.0), cy=40)
    S = {(x, y) for (x, y) in S if not (abs(x + .5 - 32) < (66 - y) * .18 and y < 58)}   # an open crossed front
    lp = mat_leather(S, 'w')
    for (x, y) in S:
        if abs(abs(x + .5 - 32) - (66 - y) * .18) < 1 and y < 58:
            lp[(x, y)] = 'w0' if x > 32 else 'w2'
    put(px, lp, pc_belt(g, 61 if g == 'f' else 63, 'y', 'y', 3), pc_vambraces(g, 'w', 'leather'))
    tail = bar((35, 64), (37, 72), 1.0, .7, 'y', '210')
    put(px, tail)
    return px


@armor('mingguang', ['silk'], ['mingguang', 'bright armor', 'mirror armor', 'tang armor', 'general armor'],
       ['general', 'warlord', 'officer'], weight=3, rare=1, livery=1)
def _mingguang(g):
    px = _lamellar(g)
    for cx in (25.5, 38.5):                                              # the two round breast mirrors
        D = K.ell(cx, 49.5, 4.2, 4.2)
        put(px, K.lambert(D, 'a', 48.8, 4.2))
        for p in K.edge(D):
            px[p] = 'a0' if p[0] > cx else 'a2'
    return px


@armor('mirror_mail', ['desert', 'silk'], ['char-aina', 'mirror armor', 'mamluk armor', 'mail and plate', 'saracen armor'],
       ['mamluk', 'emir', 'cavalry', 'ghazi'], weight=2, rare=1)
def _mirror_mail(g):
    S = chest(g, 41, 74, out=2, neck=(5.4, 3.2)) | upper_arm(g, 44, M(g)['A']['elbow_y'], 2)
    px = mat_mail(S, 'm', g=g)
    plate = {(x, y) for x in range(26, 38) for y in range(46, 58)} & S
    pp = mat_plate(plate, 'm', ridge=False, lip=True, bust=False)
    for (x, y) in plate:
        if any((x + i, y + j) not in plate for i, j in ((1, 0), (-1, 0), (0, 1), (0, -1))):
            pp[(x, y)] = 'a' + ('2' if x < 32 else '0')
    put(px, pp, pc_belt(g, 62 if g == 'f' else 64, 'y', 'a', 2))
    return px


@armor('desert_wraps', ['desert'], ['desert armor', 'leather scale', 'wrapped armor', 'nomad armor', 'tuareg'],
       ['nomad', 'raider', 'caravan guard', 'scout'], weight=1)
def _desert_wraps(g):
    S = chest(g, 42, 68, out=2, neck=(5.8, 3.6))
    px = mat_scale(S, 'w', 3, 2, g=g)
    put(px, pc_cross_strap(g, 'u', 41, 68, 1.8, True, '4210'), pc_cross_strap(g, 'u', 41, 68, 1.4, False, '4210'))
    put(px, pc_belt(g, 62 if g == 'f' else 64, 'u', 'a', 3))
    return px


# sea / frontier / noir -------------------------------------------------------------------------
@armor('pirate_leather', ['sea', 'frontier'], ['pirate leather', 'leather vest', 'buccaneer', 'corsair vest', 'baldric'],
       ['pirate', 'buccaneer', 'privateer', 'swashbuckler'], weight=1)
def _pirate_leather(g):
    px = {}
    S = chest(g, 44, 66, out=2, neck=(7.6, 8.0), cy=40)                     # an open-front vest
    S = {(x, y) for (x, y) in S if abs(x + .5 - 32) > 2.5}
    put(px, mat_leather(S, 'w'))
    for y in range(50, 64, 4):                                            # laced front
        px[(29, y)] = px[(34, y)] = 'm2'
    put(px, pc_cross_strap(g, 'p', 41, 70, 1.6, True, '42103'))
    put(px, pc_belt(g, 63 if g == 'm' else 61, 'w', 'a', 3))
    return px


@armor('baldric', ['sea', 'castle', 'manor', 'frontier'], ['baldric', 'sword belt', 'sash belt', 'shoulder belt'],
       ['musketeer', 'pirate', 'officer', 'swordsman'], weight=0)
def _baldric(g):
    px = pc_cross_strap(g, 'w', 41, 70, 1.5, True, '421033')
    buckle(px, 27 if g == 'f' else 26, 50)
    return px


@armor('bandolier', ['frontier', 'desert', 'modern', 'noir'], ['bandolier', 'cartridge belt', 'ammo belt', 'gun belt'],
       ['gunslinger', 'bandit', 'revolutionary', 'outlaw', 'soldier'], weight=0)
def _bandolier(g):
    px = pc_cross_strap(g, 'w', 41, 70, 1.6, True, '421033')
    for (x, y), t in list(px.items()):                                     # brass cartridges along the strap
        if (x + y) % 3 == 0 and t[1] in '21':
            px[(x, y)] = 'a2'
            if (x, y - 1) in px:
                px[(x, y - 1)] = 'a4'
    put(px, pc_belt(g, 66 if g == 'm' else 64, 'w', 'm', 2))
    return px


@armor('gun_belt', ['frontier', 'noir'], ['gun belt', 'holster', 'gunbelt', 'six-gun rig', 'quick-draw'],
       ['gunslinger', 'sheriff', 'outlaw', 'cowboy'], weight=0)
def _gun_belt(g):
    px = pc_belt(g, 67 if g == 'm' else 66, 'w', 'm', 2)
    m = M(g)
    hx = (m['A']['hips'][0] + 1)                                          # a holster on the hip, the gun butt out
    hol = {(x, y) for x in range(hx, hx + 4) for y in range(68, 77)}
    hp = mat_leather(hol, 'w', False)
    put(px, hp, bar((hx + 1.5, 69), (hx + 1, 65), 1.2, 1.0, 'w', '2103'))
    for x in range(hx, hx + 4):
        px[(x, 68)] = 'w3'
    return px


@armor('shoulder_holster', ['noir', 'modern'], ['shoulder holster', 'holster', 'detective rig', 'harness'],
       ['detective', 'agent', 'hitman', 'bodyguard', 'cop'], weight=0)
def _shoulder_holster(g):
    px = {}
    m = M(g)
    put(px, pc_cross_strap(g, 'w', 42, 58, .7, True, '210'), pc_cross_strap(g, 'w', 42, 58, .7, False, '210'))
    x0 = (m['A']['chest'][2] - 4)                                         # the holster under the left armpit
    hol = {(x, y) for x in range(x0, x0 + 4) for y in range(50, 58)}
    put(px, mat_leather(hol, 'w', False))
    put(px, bar((x0 + 2, 50), (x0 + 1, 47), 1.1, 1.0, 'm', '210'))
    return px


# modern ----------------------------------------------------------------------------------------
@armor('kevlar_vest', ['modern', 'noir', 'neon'], ['kevlar vest', 'bulletproof vest', 'body armor', 'flak vest', 'vest'],
       ['cop', 'soldier', 'agent', 'bodyguard', 'merc'], weight=1, livery=1)
def _kevlar_vest(g):
    S = chest(g, 42, 64 if g == 'f' else 66, out=2, neck=(7.0, 5.0), cy=39)
    px = fill(S, 'q', K.CYL, (0.14, 0.42, 0.75, 0.92))
    lit_edge(px, S, 'lt')
    for (x, y) in S:                                                      # side straps and the trauma panel seam
        if (x, y) in S and y in (55, 60) and (x < 23 or x > 40):
            px[(x, y)] = 'q3'
    pan = {(x, y) for x in range(26, 38) for y in range(46, 55)} & S
    for (x, y) in K.edge(pan):
        px[(x, y)] = 'q0'
    rim(px, S, sides='rb')
    return px


@armor('plate_carrier', ['modern', 'neon', 'scifi'], ['plate carrier', 'tactical vest', 'chest rig', 'molle', 'combat vest',
       'swat vest'], ['soldier', 'swat', 'merc', 'operator', 'special forces'], weight=2, livery=1)
def _plate_carrier(g):
    S = chest(g, 42, 66 if g == 'f' else 67, out=2, neck=(7.0, 5.0), cy=39)
    px = fill(S, 't', K.CYL, (0.14, 0.42, 0.75, 0.92))
    lit_edge(px, S, 'lt')
    mat_webbing(px, S, 't', 56, 66, 3)
    for x0 in (23, 28, 33, 38):                                           # magazine pouches across the belly
        if (x0, 57) in S and (x0 + 3, 57) in S:
            pouch(px, x0, 56, 4, 6, 't')
    put(px, pc_cross_strap(g, 't', 41, 44, .9), pc_cross_strap(g, 't', 41, 44, .9, False))
    for (x, y) in K.edge({(x, y) for x in range(27, 37) for y in range(46, 52)} & S):
        px[(x, y)] = 't0'
    rim(px, S, sides='rb')
    return px


@armor('police_vest', ['modern', 'noir', 'school'], ['police vest', 'hi-vis vest', 'stab vest', 'security vest', 'cop vest'],
       ['cop', 'police', 'security', 'guard', 'officer'], weight=1, livery=1)
def _police_vest(g):
    S = chest(g, 42, 65 if g == 'f' else 67, out=2, neck=(7.0, 5.4), cy=39)
    px = fill(S, 'q', K.CYL, (0.14, 0.42, 0.75, 0.92))
    for (x, y) in S:                                                      # the reflective bands
        if y in (55, 56, 61, 62):
            px[(x, y)] = 'x1' if x < 26 else 'xj' if x < 40 else 'xk'
    for x in range(27, 37):                                               # the chest badge panel
        for y in range(47, 51):
            if (x, y) in S:
                px[(x, y)] = 'g2' if y == 47 else 'g1' if x < 36 else 'g0'
    for x in (24, 39):
        for y in range(43, 66):
            if (x, y) in S and px[(x, y)][0] == 'q':
                px[(x, y)] = 'q3'
    rim(px, S, sides='rb')
    return px


@armor('riot_armor', ['modern', 'neon', 'noir'], ['riot armor', 'riot gear', 'riot police', 'shoulder pads', 'shin guards'],
       ['riot cop', 'enforcer', 'guard', 'trooper'], weight=3, livery=1)
def _riot_armor(g):
    px = {}
    S = chest(g, 42, 64 if g == 'f' else 66, out=2, neck=(6.2, 4.0))
    put(px, mat_tech(S, 'q', None, step=7, glow=False))
    put(px, pc_pauldrons(g, 'q', 6.0, 4.6, bands=2), pc_vambraces(g, 'q'), pc_greaves(g, 'q', 79))
    for (x, y) in K.edge({(x, y) for x in range(27, 37) for y in range(47, 54)}):
        px[(x, y)] = 'g1'
    return px


@armor('life_vest', ['sea', 'modern'], ['life jacket', 'life vest', 'buoyancy aid', 'cork vest', 'float vest'],
       ['sailor', 'fisher', 'coast guard', 'rescuer'], weight=0, rare=1)
def _life_vest(g):
    S = chest(g, 42, 64 if g == 'f' else 65, out=2, neck=(7.4, 6.0), cy=39)
    S = {(x, y) for (x, y) in S if abs(x + .5 - 32) > 1.6}
    px = mat_quilt(S, 'y', 4)
    for (x, y) in S:
        if y in (52, 59):
            px[(x, y)] = 'q1'
    buckle(px, 31, 52, 'm')
    buckle(px, 31, 59, 'm')
    return px


# neon / scifi ----------------------------------------------------------------------------------
@armor('cyber_plates', ['neon'], ['cyber armor', 'subdermal plates', 'chrome plates', 'synth armor', 'cyberware armor'],
       ['merc', 'street samurai', 'enforcer', 'solo'], weight=2)
def _cyber_plates(g):
    px = {}
    S = chest(g, 43, 60 if g == 'f' else 62, out=1, neck=(6.0, 3.8))
    put(px, mat_tech(S, 'm', 'n', 6))
    for side in ('L', 'R'):
        sh = shoulder(g, side, 4.8, 3.6, -.2)
        put(px, mat_tech(sh, 'm', None, 3, K.lambert(sh, 'm', min(y for _, y in sh) + 3, 4.0), False))
    fa = forearm(g)
    put(px, mat_tech(fa, 'm', 'n', 5))
    px = deepen(px, g)
    glow_line(px, [(32, 44), (32, 58)], 'n1')
    return px


@armor('exo_frame', ['neon', 'scifi', 'modern'], ['exo-frame', 'exoskeleton', 'exosuit', 'power loader', 'servo frame', 'exo'],
       ['worker', 'soldier', 'mech', 'loader'], weight=2, rare=1)
def _exo_frame(g):
    px = {}
    m = M(g)
    G = m['G']
    # struts down the outside of each arm and leg, joints at shoulder, elbow, hip, knee
    for side in ('L', 'R'):
        f = (lambda q: q) if side == 'L' else (lambda q: (63 - q[0], q[1]))
        sx = G['delt'][0] - 3.6
        e = m['A']['elbow_y']
        arm = [(sx + 0.6, 44), (sx, e), (sx + .8, m['A']['wrist_y'] - 1)]
        lx = m['A']['hips'][0] + 1.5
        leg = [(lx, 66), (lx + 2.4, 80), (lx + 4.4, 87)]
        for a, b in zip(arm, arm[1:]):
            put(px, bar(f(a), f(b), .9, .9, 'm', '4210'))
        for a, b in zip(leg, leg[1:]):
            put(px, bar(f(a), f(b), 1.0, 1.0, 'm', '4210'))
        for j in (arm[0], arm[1], leg[0], leg[1]):
            put(px, ball(f(j)[0], f(j)[1], 1.8, 'a'))
            px[(int(f(j)[0]), int(f(j)[1]))] = 'q3'
    # the spine pack and a hip frame
    put(px, pc_belt(g, 64 if g == 'm' else 63, 'q', 'm', 2))
    sp = {(x, y) for x in range(29, 35) for y in range(40, 45)}
    put(px, mat_tech(sp, 'q', 'n', 3))
    put(px, pc_cross_strap(g, 'q', 41, 47, 1.0), pc_cross_strap(g, 'q', 41, 47, 1.0, False))
    return px


def deepen(px, g, slot='m'):
    """Heavier shadows for pale plate: one step down on the right half and below the chest, the right edge of each
    plate deep."""
    cb = K.ANCHORS[g]['chest'][3]
    out = dict(px)
    for (x, y), t in px.items():
        if t[0] != slot:
            continue
        d = t[1]
        if x >= 34:
            d = _DN[d]
        if y >= cb + 3:
            d = _DN[d]
        r = px.get((x + 1, y))
        if r is None or r[0] != slot:
            d = '3' if d in '03' else '0'
        out[(x, y)] = slot + d
    return out


@armor('power_armor', ['scifi', 'neon'], ['power armor', 'power armour', 'mech suit', 'space marine', 'battle suit', 'mjolnir'],
       ['marine', 'trooper', 'paladin', 'mech pilot'], weight=3, rare=1, livery=1, hides=['sleeves', 'lower', 'footwear'])
def _power_armor(g):
    px = {}
    m = M(g)
    S = chest(g, 40, 68, out=3, neck=(5.2, 3.0))
    put(px, mat_tech(S, 'm', 'n', 7, mat_plate(S, 'm', g=g, ridge=True, lip=True, bust=False)))
    for x0, x1 in ((27, 31), (33, 37)):                                     # a chest vent pair
        for y in (53, 55):
            for x in range(x0, x1):
                px[(x, y)] = 'm3'
    put(px, pc_pauldrons(g, 'm', 7.6, 6.0, bands=2, trim='g'))
    arm = K.grow(m['arms'], 2) - rows_in(K.grow(m['arms'], 2), 0, 46)
    ap = mat_tech(arm, 'm', None, 6, None, False)
    put(px, ap)
    legs = rows_in(K.grow(m['legs'], 2), 69, 88) - K.grow(m['hands'], 1)
    put(px, mat_tech(legs, 'm', None, 6, None, False))
    put(px, pc_greaves(g, 'm', 78))
    px = deepen(px, g)
    glow_line(px, [(32, 60), (32, 66)], 'n2')
    return px


@armor('trooper_armor', ['scifi'], ['trooper armor', 'space armor', 'clone armor', 'combat armor', 'marine armor', 'hardsuit'],
       ['trooper', 'marine', 'soldier', 'clone'], weight=2, livery=1)
def _trooper_armor(g):
    px = {}
    S = chest(g, 41, 62 if g == 'f' else 64, out=2, neck=(5.6, 3.4))
    put(px, mat_tech(S, 'u', None, 9, fill(S, 'u', K.CYL, (0.18, 0.5, 0.8, 0.94)), False))
    for (x, y) in K.edge({(x, y) for x in range(27, 37) for y in range(46, 53)} & S):   # the chest plate's raised panel
        px[(x, y)] = 'u0' if x > 31 or y == 52 else 'u4'
    put(px, pc_pauldrons(g, 'u', 5.4, 4.2, bands=1), pc_vambraces(g, 'u'), pc_greaves(g, 'u', 79))
    put(px, pc_belt(g, 63 if g == 'f' else 65, 'q', 'm', 2))
    return px


@armor('pilot_suit', ['scifi', 'neon', 'school'], ['pilot suit', 'plugsuit', 'flight suit armor', 'mecha pilot', 'interface suit'],
       ['pilot', 'mech pilot', 'cadet'], weight=1, rare=1)
def _pilot_suit(g):
    px = {}
    S = chest(g, 42, 52, out=1, neck=(5.2, 3.0))
    put(px, mat_tech(S, 'm', 'n', 5, mat_plate(S, 'm', g=g, ridge=False, lip=True), True))
    ring = K.ell(32, 40.4, 8.0, 2.8) - K.ell(32, 39.4, 5.6, 2.0)
    put(px, K.lambert(ring, 'q', 39.8, 2.6))
    for side in ('L', 'R'):
        sh = shoulder(g, side, 3.8, 2.6, -1.4)
        put(px, mat_tech(sh, 'm', None, 3, None, False))
    fa = forearm(g, M(g)['A']['wrist_y'] - 3)
    put(px, mat_tech(fa, 'm', None, 2, None, False))
    for x in range(30, 34):
        px[(x, 47)] = 'n2'
    return px


@armor('neon_harness', ['neon'], ['neon harness', 'led straps', 'glow harness', 'cyber harness', 'rave harness'],
       ['dancer', 'runner', 'hacker', 'idol'], weight=0)
def _neon_harness(g):
    px = {}
    put(px, pc_cross_strap(g, 'q', 41, 68, .9, True, '210'), pc_cross_strap(g, 'q', 41, 68, .9, False, '210'))
    for (x, y), t in list(px.items()):
        if t[1] == '2':
            px[(x, y)] = 'n2'
    put(px, pc_belt(g, 63 if g == 'm' else 61, 'q', 'n', 2))
    c = (32, 53)
    for p in K.edge(K.ell(c[0], c[1], 2.4, 2.4)):
        px[p] = 'n1'
    px[c] = 'n4'
    return px


# school / manor ----------------------------------------------------------------------------------
@armor('kendo_bogu', ['school', 'silk', 'modern'], ['kendo armor', 'bogu', 'do', 'tare', 'kote', 'kendo'],
       ['kendoka', 'student', 'club member', 'swordsman'], weight=1)
def _kendo_bogu(g):
    px = {}
    S = chest(g, 45, 63 if g == 'f' else 64, out=2, neck=None)
    do = fill(S, 'q', K.CYL, (0.12, 0.36, 0.7, 0.9))
    for (x, y) in S:                                                      # the lacquered do: a gloss arc, a rim band
        if (x, y - 1) not in S:
            do[(x, y)] = 'w2' if x < 36 else 'w1'
            if (x, y + 1) in S:
                do[(x, y + 1)] = 'w1' if x < 36 else 'w0'
    for (x, y) in K.path([(22, 50), (27, 48), (32, 47.5)]):
        if (x, y) in S:
            do[(x, y)] = 'q2'
    put(px, do)
    ta = hips(g, 64 if g == 'f' else 65, 76, out=2, flare=0)               # the tare: five padded flaps
    tp = mat_quilt(ta, 'b', 2)
    for (x, y) in ta:
        if x in (23, 28, 35, 40):
            tp[(x, y)] = 'b3'
    put(px, tp)
    m = M(g)
    kote = rows_in(K.grow(m['arms'] | m['hands'], 1), m['A']['elbow_y'] + 5, 79)  # padded gloves
    put(px, mat_quilt(kote, 'b', 2), {p: 'y1' for p in rows_in(kote, m['A']['wrist_y'] - 1, m['A']['wrist_y'] - 1)})
    put(px, pc_cross_strap(g, 'u', 42, 46, .6), pc_cross_strap(g, 'u', 42, 46, .6, False))
    return px


@armor('fencing_plastron', ['manor', 'school', 'modern'], ['fencing jacket', 'plastron', 'fencing gear', 'epee jacket'],
       ['fencer', 'duelist', 'student'], weight=0, rare=1)
def _fencing_plastron(g):
    S = chest(g, 41, 63 if g == 'f' else 65, out=2, neck=(4.6, 2.6))
    px = {}
    T = K.shade_t(S, K.CYL)
    for p, t in T.items():
        px[p] = 'x1' if t < .45 else 'xj' if t < .8 else 'xk'
    for y in range(41, 64):                                               # the side zip line
        if (40, y) in S:
            px[(40, y)] = 'x6'
    for (x, y) in S:
        if (x, y + 1) not in S:
            px[(x, y)] = 'x6'
    return px


@armor('sports_pads', ['school', 'modern'], ['shoulder pads', 'football pads', 'hockey pads', 'gridiron', 'sports armor'],
       ['athlete', 'jock', 'quarterback', 'player'], weight=1)
def _sports_pads(g):
    px = {}
    for side in ('L', 'R'):
        sh = shoulder(g, side, 7.4, 5.0, -1.2, (1.6 if side == 'L' else 1.6))
        put(px, K.lambert(sh, 't', min(y for _, y in sh) + 3, 5.4))
        for (x, y) in sh:
            if (x, y + 1) not in sh:
                px[(x, y)] = 't3'
    cp = chest(g, 41, 47, out=2, neck=(5.6, 3.4))
    put(px, fill(cp, 't', K.SLAB))
    for (x, y) in cp:
        if (x, y + 1) not in cp:
            px[(x, y)] = 'u1'
    return px


@armor('chest_rig', ['modern', 'desert', 'frontier'], ['chest rig', 'webbing', 'load bearing vest', 'ammo pouches', 'harness'],
       ['soldier', 'insurgent', 'survivor', 'rebel'], weight=0)
def _chest_rig(g):
    px = {}
    put(px, pc_cross_strap(g, 't', 41, 56, 1.1), pc_cross_strap(g, 't', 41, 56, 1.1, False))
    for x0 in (22, 27, 32, 37):
        pouch(px, x0 - (0 if x0 < 32 else 0), 54, 5, 6, 't')
    put(px, pc_belt(g, 61 if g == 'f' else 62, 't', 'q', 2))
    return px


# ============================================================================================== PROPS: shields (off hand)
def _shield_face(cx, cy, r, slot='w', boss=True, planks=False, rim_s='m', charge=None):
    """A round shield face-on: a shallow dome (lit upper left), plank seams, a metal rim, a domed boss."""
    px = {}
    S = K.ell(cx, cy, r, r)
    face = K.lambert(S, slot, cy, r * 1.1, cuts=(0.95, 0.78, 0.32, 0.05))
    if planks:
        for (x, y) in S:
            if (x - int(cx) + 1) % 4 == 0:
                face[(x, y)] = slot + _DN[face[(x, y)][1]]
    if charge == 'cross':
        for (x, y) in S:
            if abs(x + .5 - cx) < 1.6 or abs(y + .5 - cy) < 1.6:
                face[(x, y)] = 'g' + ('2' if x + y < cx + cy else '1' if x + y < cx + cy + r * .6 else '0')
    if charge == 'swirl':
        for k in range(3):
            a0 = k * 2.094
            for i in range(10):
                a = a0 + i * .22
                rr = 1.5 + i * .65
                q = (int(cx + math.cos(a) * rr), int(cy + math.sin(a) * rr))
                if q in face:
                    face[q] = 'g1'
    put(px, face)
    ring = S - K.ell(cx, cy, r - 1.3, r - 1.3)
    put(px, K.lambert(ring, rim_s, cy, r * 1.1))
    for (x, y) in ring:
        if x + y > cx + cy + r * .7:
            px[(x, y)] = rim_s + '3' if (x + 1, y) not in S or (x, y + 1) not in S else rim_s + '0'
    if boss:
        put(px, ball(cx, cy, max(2.0, r * .2), 'm'))
    return px


def _heater(cx, top, half, h, slot='p', livery=True, rim_s='m', charge='chevron'):
    """A heater / kite shield: flat top, gently curved sides down to a point; a painted charge."""
    px = {}
    pts_ = [(cx - half, top), (cx + half, top), (cx + half, top + h * .38), (cx + half * .55, top + h * .78), (cx, top + h),
            (cx - half * .55, top + h * .78), (cx - half, top + h * .38)]
    S = K.blob(pts_, 4) | K.poly([(cx - half, top), (cx + half, top), (cx + half, top + 3), (cx - half, top + 3)])
    face = fill(S, slot, K.CYL, (0.12, 0.36, 0.7, 0.9))
    if charge == 'chevron':
        for (x, y) in S:
            d = (y + .5 - top - h * .25) - abs(x + .5 - cx) * .8
            if 0 <= d < 3.2:
                face[(x, y)] = 'g' + ('2' if x < cx - 1 else '1' if x < cx + 2 else '0')
    elif charge == 'cross':
        for (x, y) in S:
            if abs(x + .5 - cx) < 1.6 or abs(y + .5 - top - h * .36) < 1.6:
                face[(x, y)] = 'g' + ('2' if x < cx - 1 else '1' if x < cx + 2 else '0')
    put(px, face)
    for (x, y) in K.edge(S):
        px[(x, y)] = rim_s + ('4' if x < cx and y < top + 3 else '2' if x < cx else '0' if y < top + h * .7 else '3')
    return px


def _shield_fn(kind):
    def fn(gx, gy, s, g):
        cx, cy = gx + s * 1.0, gy - 6
        if kind == 'round':
            return _shield_face(cx, cy, 9.5, 'w', boss=True, planks=True, rim_s='m', charge='swirl')
        if kind == 'buckler':
            return _shield_face(cx, cy + 3, 5.2, 'm', boss=True, rim_s='a')
        if kind == 'heater':
            return _heater(cx, cy - 10, 8.5, 22, 'p', charge='chevron')
        if kind == 'kite':
            return _heater(cx, cy - 14, 7.5, 30, 'p', charge='cross')
        if kind == 'tower':
            px = {}
            S = {(x, y) for x in range(int(cx - 9), int(cx + 9)) for y in range(int(cy - 15), int(cy + 17))}
            face = K.lambert(S, 'p', cy, 30, cuts=(0.95, 0.8, 0.3, 0.05))
            put(px, face)
            for (x, y) in K.edge(S):
                px[(x, y)] = 'a' + ('2' if x < cx else '0')
            for (x, y) in K.ell(cx, cy, 2.6, 2.6):
                px[(x, y)] = 'a2' if x < cx else 'a0'
            for k in range(-12, 13, 6):                                   # gilded thunderbolts
                if k:
                    put(px, line_px([(int(cx) - 6, int(cy) + k), (int(cx) - 3, int(cy) + k - 1)], 'a1'),
                        line_px([(int(cx) + 3, int(cy) + k - 1), (int(cx) + 6, int(cy) + k)], 'a1'))
            return px
        if kind == 'riot':
            px = {}
            S = {(x, y) for x in range(int(cx - 9), int(cx + 9)) for y in range(int(cy - 16), int(cy + 16))}
            for (x, y) in S:
                px[(x, y)] = 'x3' if (x - y) % 9 in (0, 1) and x < cx else 'xc'
            for (x, y) in K.edge(S):
                px[(x, y)] = 'q' + ('2' if x < cx else '0')
            for x in range(int(cx - 7), int(cx + 7)):
                for y in range(int(cy - 12), int(cy - 9)):
                    px[(x, y)] = 'q1' if y < cy - 10 else 'q0'
            for x in range(int(cx - 5), int(cx + 5), 2):
                px[(x, int(cy - 11))] = 'x1'
            return px
        if kind == 'energy':
            px = {}
            ring = K.ell(cx, cy, 10, 11) - K.ell(cx, cy, 8.8, 9.8)
            for (x, y) in ring:
                px[(x, y)] = 'n2' if x + y < cx + cy else 'n1'
            for k in range(-8, 9, 4):
                for (x, y) in K.ell(cx, cy, 8.8, 9.8):
                    if abs((x + .5 - cx) + (y + .5 - cy) * .0 - k) < .5 and abs(y + .5 - cy) < 7:
                        px[(x, y)] = 'n0'
            put(px, ball(cx, cy, 2.0, 'm'))
            return px
        if kind == 'pavise':
            return _heater(cx, cy - 14, 9.5, 30, 'u', charge='cross', rim_s='w')
        return {}
    return fn


def reg_shields():
    prop('shield', _shield_fn('heater'), slot='off-hand', kind='shield', grip=False, tags=['shield', 'heater shield', 'knight shield'])
    prop('round_shield', _shield_fn('round'), slot='off-hand', kind='shield', grip=False, tags=['round shield', 'viking shield',
         'targe', 'shield'], at=['north', 'castle'])
    prop('kite_shield', _shield_fn('kite'), slot='off-hand', kind='shield', grip=False, tags=['kite shield', 'norman shield', 'shield'],
         roles=['knight', 'crusader', 'guard'], at=['castle', 'occult'], rare=1)
    prop('buckler', _shield_fn('buckler'), slot='off-hand', kind='shield', grip=False, tags=['buckler', 'small shield', 'parrying shield'],
         roles=['duelist', 'swordsman', 'mercenary'], at=['castle', 'manor', 'desert'], rare=1)
    prop('tower_shield', _shield_fn('tower'), slot='off-hand', kind='shield', grip=False, tags=['tower shield', 'scutum', 'great shield',
         'shield wall'], roles=['legionary', 'guard', 'defender', 'tank'], at=['castle', 'desert'], rare=1)
    prop('riot_shield', _shield_fn('riot'), slot='off-hand', kind='shield', grip=False, tags=['riot shield', 'police shield',
         'ballistic shield'], roles=['riot cop', 'swat', 'enforcer'], at=['modern', 'neon', 'noir'], rare=1)
    prop('energy_shield', _shield_fn('energy'), slot='off-hand', kind='shield', grip=False, tags=['energy shield', 'force field',
         'hard light shield', 'barrier'], roles=['trooper', 'paladin', 'guardian'], at=['scifi', 'neon'], rare=1)
    prop('pavise', _shield_fn('pavise'), slot='off-hand', kind='shield', grip=False, tags=['pavise', 'mantlet', 'large shield'],
         roles=['crossbowman', 'militia'], at=['castle'], rare=1)


def reg_combos():
    """Things held in both hands at once (one prop part): main hand L + off hand R."""
    sw, dg = _sword(blade=30, width=1.6, deg=14), _knife(blade=12, width=1.4, deg=172, guard=2.4, grip_len=5, guard_slot='a')
    prop('sword_shield', [(sw, 'L', True), (_shield_fn('heater'), 'R', False)], slot='both-hands', kind='sword',
         tags=['sword and shield', 'sword', 'shield'], roles=['knight', 'guard', 'soldier', 'paladin'], at=['castle', 'occult'])
    prop('axe_shield', [(_axe(shaft=22, deg=-4, head='bearded'), 'L', True), (_shield_fn('round'), 'R', False)], slot='both-hands',
         kind='axe', tags=['axe and shield', 'viking', 'axe', 'shield'], roles=['viking', 'raider', 'huscarl'], at=['north'])
    prop('spear_shield', [(_polearm('spear', top=4), 'L', True), (_shield_fn('round'), 'R', False)], slot='both-hands', kind='spear',
         tags=['spear and shield', 'hoplite', 'spear', 'shield'], roles=['hoplite', 'spearman', 'guard'], at=['castle', 'north', 'desert'])
    prop('mace_shield', [(_mace('flanged'), 'L', True), (_shield_fn('kite'), 'R', False)], slot='both-hands', kind='mace',
         tags=['mace and shield', 'mace', 'shield'], roles=['cleric', 'templar', 'paladin'], at=['castle', 'occult'], rare=1)
    prop('gladius_scutum', [(_sword(blade=18, width=1.9, deg=16, guard=2.0, grip_len=5), 'L', True), (_shield_fn('tower'), 'R', False)],
         slot='both-hands', kind='sword', tags=['gladius', 'scutum', 'legionary', 'short sword'], roles=['legionary', 'gladiator'],
         at=['castle', 'desert'], rare=1)
    prop('rapier_dagger', [(_sword(blade=38, width=.75, deg=14, guard=3.0, grip_len=5, pommel=1.2, ring=True, fuller=False, ramp='421'), 'L', True),
                           (dg, 'R', True)], slot='both-hands', kind='sword', tags=['rapier and dagger', 'main gauche', 'florentine'],
         roles=['duelist', 'swashbuckler', 'musketeer'], at=['manor', 'sea'], rare=1)
    prop('dual_daggers', [(dg, 'L', True), (dg, 'R', True)], slot='both-hands', kind='blade', tags=['dual daggers', 'twin daggers',
         'two knives', 'daggers'], roles=['rogue', 'assassin', 'thief'], at=['any'], rare=1)
    prop('dual_swords', [(_sword(blade=28, width=1.5, deg=15, curve=2.5, ramp='442103'), 'L', True),
                         (_sword(blade=28, width=1.5, deg=15, curve=2.5, ramp='442103'), 'R', True)], slot='both-hands', kind='sword',
         tags=['dual swords', 'twin swords', 'dual wield', 'two swords'], roles=['dual wielder', 'blademaster', 'swordsman'], at=['any'], rare=1)
    prop('twin_dao', [(_sword(blade=26, width=2.0, deg=16, guard=2.6, curve=4.5, tip=.3, ramp='442103', tassel=True), 'L', True),
                      (_sword(blade=26, width=2.0, deg=16, guard=2.6, curve=4.5, tip=.3, ramp='442103', tassel=True), 'R', True)],
         slot='both-hands', kind='sword', tags=['twin dao', 'butterfly swords', 'twin sabers', 'dual dao'], roles=['swordsman', 'bandit'],
         at=['silk'], rare=1)
    prop('dual_pistols', [(_gun('pistol'), 'L', True), (_gun('pistol'), 'R', True)], slot='both-hands', kind='gun',
         tags=['dual pistols', 'akimbo', 'two guns', 'twin pistols'], roles=['gunslinger', 'gangster', 'merc'], at=['modern', 'noir', 'neon'], rare=1)
    prop('dual_revolvers', [(_gun('revolver'), 'L', True), (_gun('revolver'), 'R', True)], slot='both-hands', kind='gun',
         tags=['two revolvers', 'twin six-shooters', 'akimbo revolvers'], roles=['gunslinger', 'outlaw'], at=['frontier'], rare=1)
    prop('sai_pair', [(_sai, 'L', True), (_sai, 'R', True)], slot='both-hands', kind='blade', tags=['sai', 'twin sai', 'jitte'],
         roles=['martial artist', 'ninja', 'constable'], at=['silk'], rare=1)
    prop('lantern_staff', [(_staff('quarter'), 'L', True), (_lantern_fn, 'R', True)], slot='both-hands', kind='staff',
         tags=['staff and lantern', 'pilgrim', 'night walker'], roles=['pilgrim', 'hermit', 'night watch', 'wanderer'],
         at=['castle', 'occult', 'silk', 'north'], rare=1)


def _sai(gx, gy, s, g):
    px = {}
    put(px, bar((gx, gy - 4), (gx, gy + 4), 1.0, 1.0, 'w', '2103'))
    put(px, bar((gx, gy + 4), (gx + s * .5, gy + 17), .9, .3, 'm', '4210'))
    for d in (-1, 1):
        put(px, line_px([(int(gx), int(gy) + 4), (int(gx) + d * 3, int(gy) + 6), (int(gx) + d * 3, int(gy) + 9)], 'm2' if d < 0 else 'm0'))
    return px


# ============================================================================================== PROPS: more things
def _long_tool(head, top=34, deg=6, haft='w'):
    """Work tools on a long haft held at the side, head up (broom head down)."""
    def fn(gx, gy, s, g):
        px = {}
        a = math.radians(deg)
        ux, uy = s * math.sin(a), -math.cos(a)
        T = (gx + ux * (gy - top) / math.cos(a), top)
        Bt = (gx - ux * (93 - gy) / math.cos(a), 93 if head not in ('broom',) else 86)
        o = s
        put(px, bar(Bt, T, .95, .95, haft, '2103'))
        if head == 'broom':
            S = K.poly([(Bt[0] - 1.5, Bt[1] - 1), (Bt[0] + 1.5, Bt[1] - 1), (Bt[0] + 4.5, 94), (Bt[0] - 4.5, 94)])
            bp = fill(S, 'a', K.CYL)
            for (x, y) in S:
                if (x - int(Bt[0])) % 2 == 0 and y > Bt[1] + 1:
                    bp[(x, y)] = 'a0'
            put(px, bp)
            for x in range(int(Bt[0]) - 2, int(Bt[0]) + 3):
                px[(x, int(Bt[1]) + 1)] = 'y1'
        elif head == 'hoe':
            put(px, bar((T[0], T[1] + 1), (T[0] + o * 6, T[1] + 4), 1.1, 1.4, 'm', '4210'))
        elif head == 'pickaxe':
            put(px, fill(K.stroke([(T[0] - o * 8, T[1] + 4), (T[0] - o * 4, T[1] + .5), (T[0], T[1]), (T[0] + o * 4, T[1] + .5),
                                   (T[0] + o * 8, T[1] + 4)], 1.4, .4), 'm', K.SLAB))
            put(px, bar((T[0], T[1] - 1.5), (T[0], T[1] + 2), 1.4, 1.4, 'm', '4103'))
        elif head == 'shovel':
            S = K.blob([(T[0] - 3.4, T[1]), (T[0] + 3.4, T[1]), (T[0] + 3.2, T[1] - 6), (T[0], T[1] - 9.5), (T[0] - 3.2, T[1] - 6)], 4)
            put(px, metal_head(S, 'm', o, bevel=False))
            put(px, bar((T[0], T[1] + 3), (T[0], T[1]), 1.2, 1.4, 'm', '4103'))
        elif head == 'rake':
            put(px, bar((T[0] - 5, T[1]), (T[0] + 5, T[1]), .8, .8, 'm', '410', round_end=True))
            for x in range(int(T[0]) - 5, int(T[0]) + 6, 2):
                put(px, line_px([(x, int(T[1])), (x, int(T[1]) - 3)], 'm1'))
        elif head == 'pitchfork':
            put(px, bar((T[0] - 3.5, T[1] + 1), (T[0] + 3.5, T[1] + 1), .8, .8, 'm', '410', round_end=True))
            for dx in (-3.2, 0, 3.2):
                put(px, bar((T[0] + dx, T[1] + 1), (T[0] + dx * 1.15, T[1] - 7), .7, .2, 'm', '420'))
        elif head == 'placard':
            S = {(x, y) for x in range(int(T[0]) - 9, int(T[0]) + 9) for y in range(int(T[1]) - 12, int(T[1]))}
            bp = _block(S, 'u', top='2', face='1', low='1')
            for y in range(int(T[1]) - 9, int(T[1]) - 2, 3):
                for x in range(int(T[0]) - 6, int(T[0]) + 6):
                    if (x * 5 + y) % 7 != 0:
                        bp[(x, y)] = 'p1'
            put(px, bp)
        elif head == 'fishing_rod':
            px = {}
            tipp = (gx + o * 14, 18)
            put(px, bar((gx - o * .5, gy + 5), tipp, .9, .4, haft, '210'))
            put(px, ball(gx - o * 1.6, gy + 1, 1.4, 'm'))
            ln = [(int(tipp[0]), int(tipp[1])), (int(tipp[0]) + o * 2, 40), (int(tipp[0]) + o * 1, 70)]
            put(px, line_px(ln, 'xk'))
            px[(int(tipp[0]) + o * 1, 71)] = 'x2'
            px[(int(tipp[0]) + o * 1, 72)] = 'x1'
        elif head == 'net':
            S = K.ell(T[0] + o * 1, T[1] - 4, 5.5, 6.5)
            for (x, y) in S:
                if (x + y) % 3 == 0 or (x - y) % 3 == 0:
                    px[(x, y)] = 'u1'
            for p in K.edge(S):
                px[p] = 'w1'
        return px
    return fn


def _whip(gx, gy, s, g):
    px = {}
    put(px, bar((gx, gy - 4), (gx, gy + 4), 1.0, .9, 'w', '42103'))
    for k, r in enumerate((5.5, 4.4, 3.4)):                                 # the coiled lash
        ring = K.ell(gx + s * 2.5, gy + 10 + k * .6, r, r * .75) - K.ell(gx + s * 2.5, gy + 10 + k * .6, r - .9, r * .75 - .9)
        put(px, {p: 'w' + ('2' if p[1] < gy + 10 else '1' if p[0] < gx + s * 2.5 else '0') for p in ring})
    put(px, line_px([(int(gx + s * 2.5 + 5 * s), int(gy) + 12), (int(gx) + s * 9, int(gy) + 17)], 'w0'))
    return px


def _nunchaku(gx, gy, s, g):
    px = {}
    put(px, bar((gx, gy - 4), (gx, gy + 5), 1.0, 1.0, 'w', '42103'))
    put(px, line_px([(int(gx), int(gy) + 5), (int(gx) + s * 2, int(gy) + 7)], 'm1'))
    put(px, bar((gx + s * 2, gy + 7), (gx + s * 4, gy + 16), 1.0, 1.0, 'w', '42103'))
    return px


def _sickle(chain=False):
    def fn(gx, gy, s, g):
        px = {}
        put(px, bar((gx, gy + 4), (gx + s * .5, gy - 5), 1.0, 1.0, 'w', '2103'))
        bl = K.stroke([(gx + s * .5, gy - 5), (gx + s * 4, gy - 9), (gx + s * 8, gy - 8), (gx + s * 9.5, gy - 4)], 1.3, .3)
        hp = fill(bl, 'm', K.SLAB)
        for (x, y) in bl:
            if (x, y + 1) not in bl:
                hp[(x, y)] = 'm4'
        put(px, hp)
        if chain:
            for k in range(8):
                px[(int(gx) - s * (k // 3), int(gy) + 5 + k)] = 'm2' if k % 2 else 'm0'
            put(px, ball(gx - s * 2.5, gy + 14, 1.6, 'm'))
        return px
    return fn


def _flail(gx, gy, s, g):
    px = {}
    a = math.radians(14)
    ux, uy = s * math.sin(a), -math.cos(a)
    B = (gx + ux * 13, gy + uy * 13)
    put(px, bar((gx - ux * 4, gy - uy * 4), B, 1.0, 1.0, 'w', '2103'))
    for k in range(6):
        px[(int(B[0]) + s * (1 + k // 2), int(B[1]) + k)] = 'm2' if k % 2 else 'm0'
    c = (B[0] + s * 4.5, B[1] + 9)
    put(px, ball(c[0], c[1], 3.0, 'm'))
    for dx, dy in ((0, -1), (1, 0), (-1, 0), (0, 1)):
        put(px, bar((c[0] + dx * 2.6, c[1] + dy * 2.6), (c[0] + dx * 4.4, c[1] + dy * 4.4), .7, .1, 'm', '420'))
    return px


def _chakram(gx, gy, s, g):
    px = {}
    c = (gx + s * 1.5, gy - 7)
    ring = K.ell(c[0], c[1], 6.0, 6.0) - K.ell(c[0], c[1], 4.0, 4.0)
    put(px, K.lambert(ring, 'm', c[1], 6.0))
    for p in K.edge(K.ell(c[0], c[1], 6.0, 6.0)):
        if p[0] + p[1] < c[0] + c[1]:
            px[p] = 'm4'
    return px


def _bat(kind):
    def fn(gx, gy, s, g):
        px = {}
        a = math.radians(12)
        ux, uy = s * math.sin(a), -math.cos(a)
        A = (gx - ux * 4, gy - uy * 4)
        if kind == 'baseball':
            put(px, bar(A, (gx + ux * 24, gy + uy * 24), .9, 2.0, 'w', '4421033', round_end=True))
            put(px, bar(A, (gx + ux * 3, gy + uy * 3), 1.1, 1.0, 'q', '210'))
        elif kind == 'bokken':
            n = 6
            pts_ = [(gx + ux * (4 + 28 * i / n) - s * 2.0 * (i / n) ** 2, gy + uy * (4 + 28 * i / n)) for i in range(n + 1)]
            put(px, bar(A, pts_[0], 1.0, 1.0, 'w', '2103'))
            for i in range(n):
                put(px, bar(pts_[i], pts_[i + 1], 1.3, 1.3 - (.9 if i == n - 1 else 0), 'w', '442103'))
            put(px, bar((pts_[0][0] - 2.2, pts_[0][1]), (pts_[0][0] + 2.2, pts_[0][1]), .8, .8, 'q', '210', round_end=True))
        elif kind == 'shinai':
            T = (gx + ux * 32, gy + uy * 32)
            put(px, bar(A, (gx + ux * 6, gy + uy * 6), 1.1, 1.1, 'u', '4210'))
            put(px, bar((gx + ux * 6, gy + uy * 6), T, 1.3, 1.0, 'a', '44210'))
            for k in (14, 24):
                q = (gx + ux * k, gy + uy * k)
                px[(int(q[0]), int(q[1]))] = 'u1'
            put(px, bar((gx + ux * 5 - 2, gy + uy * 5), (gx + ux * 5 + 2, gy + uy * 5), .7, .7, 'q', '21'))
        elif kind == 'racket':
            put(px, bar(A, (gx + ux * 9, gy + uy * 9), .9, .9, 'u', '210'))
            c = (gx + ux * 15, gy + uy * 15)
            ring = K.ell(c[0], c[1], 4.6, 6.0) - K.ell(c[0], c[1], 3.6, 5.0)
            put(px, K.lambert(ring, 'p', c[1], 6.0))
            for (x, y) in K.ell(c[0], c[1], 3.6, 5.0):
                if x % 2 == 0 or y % 2 == 0:
                    px[(x, y)] = 'xj'
        elif kind == 'crowbar':
            put(px, bar(A, (gx + ux * 22, gy + uy * 22), .9, .9, 'p', '4210'))
            put(px, line_px([(int(gx + ux * 22), int(gy + uy * 22)), (int(gx + ux * 22) - s * 2, int(gy + uy * 22) - 2),
                             (int(gx + ux * 22) - s * 3, int(gy + uy * 22))], 'p1'))
        elif kind == 'pipe':
            put(px, bar(A, (gx + ux * 22, gy + uy * 22), 1.2, 1.2, 'm', '42103'))
        elif kind == 'baton':
            put(px, bar(A, (gx + ux * 15, gy + uy * 15), .95, .95, 'q', '4210'))
            put(px, bar(A, (gx + ux * 3, gy + uy * 3), 1.2, 1.2, 'q', '210'))
        elif kind == 'stun_baton':
            put(px, bar(A, (gx + ux * 15, gy + uy * 15), 1.0, 1.0, 'q', '4210'))
            put(px, bar((gx + ux * 9, gy + uy * 9), (gx + ux * 15, gy + uy * 15), .5, .5, 'n', '4'))
            px[(int(gx + ux * 16), int(gy + uy * 16))] = 'n4'
        elif kind == 'tonfa':
            put(px, bar((gx, gy - 4), (gx, gy + 3), .9, .9, 'w', '2103'))
            put(px, bar((gx + s * .5, gy + 3), (gx + s * .5, gy - 17), 1.3, 1.3, 'w', '42103', round_end=True))
        return px
    return fn


def _small(kind):
    """Small things in a loose hand: fingers in front of them."""
    def fn(gx, gy, s, g):
        px = {}
        c = (gx + s * 1.0, gy)
        if kind == 'key':
            put(px, {p: 'a1' for p in K.edge(K.ell(c[0], c[1] - 5, 2.0, 2.0))})
            put(px, bar((c[0], c[1] - 3), (c[0], c[1] + 6), .6, .6, 'a', '21'))
            px[(int(c[0]) - s, int(c[1]) + 5)] = 'a1'
            px[(int(c[0]) - s, int(c[1]) + 3)] = 'a1'
        elif kind == 'letter':
            S = {(x, y) for x in range(int(c[0]) - 4, int(c[0]) + 4) for y in range(int(c[1]) - 6, int(c[1]) - 1)}
            for (x, y) in S:
                px[(x, y)] = 'x1' if x < c[0] + 1 else 'xj'
            put(px, line_px([(int(c[0]) - 4, int(c[1]) - 6), (int(c[0]), int(c[1]) - 3), (int(c[0]) + 3, int(c[1]) - 6)], 'xk'))
            px[(int(c[0]), int(c[1]) - 3)] = 'x2'
        elif kind == 'map':
            S = {(x, y) for x in range(int(c[0]) - 5, int(c[0]) + 5) for y in range(int(c[1]) - 8, int(c[1]) + 1)}
            for (x, y) in S:
                px[(x, y)] = 'xf' if (x // 3 + y // 3) % 2 else 'x1'
            put(px, line_px([(int(c[0]) - 3, int(c[1]) - 6), (int(c[0]), int(c[1]) - 3), (int(c[0]) + 3, int(c[1]) - 5)], 'x7'))
            px[(int(c[0]) + 3, int(c[1]) - 5)] = 'x2'
        elif kind == 'compass':
            put(px, K.lambert(K.ell(c[0], c[1] - 4, 3.0, 3.0), 'a', c[1] - 4, 3.0))
            for (x, y) in K.ell(c[0], c[1] - 4, 2.0, 2.0):
                px[(x, y)] = 'x1'
            px[(int(c[0]), int(c[1]) - 5)] = 'x2'
            px[(int(c[0]), int(c[1]) - 4)] = 'xk'
        elif kind == 'spyglass':
            put(px, bar((gx, gy + 3), (gx + s * 3, gy - 12), 1.0, 1.5, 'a', '42103'))
            put(px, bar((gx + s * 2.6, gy - 10), (gx + s * 3.2, gy - 13), 1.7, 1.7, 'a', '4210'))
        elif kind == 'holy_symbol':
            for y in range(int(c[1]) - 9, int(c[1]) + 1):
                px[(int(c[0]), y)] = 'a2' if y < c[1] - 5 else 'a1'
            for x in range(int(c[0]) - 2, int(c[0]) + 3):
                px[(x, int(c[1]) - 7)] = 'a2' if x <= c[0] else 'a0'
            put(px, line_px([(int(c[0]), int(c[1]) - 9), (int(c[0]) - s * 3, int(c[1]) - 12)], 'm1'))
        elif kind == 'rosary':
            for k in range(9):
                q = (int(c[0] + math.sin(k * .7) * 2.5), int(c[1] + 1 + k * 1.1))
                px[q] = 'w2' if k % 2 else 'w0'
            for y in range(int(c[1]) + 11, int(c[1]) + 15):
                px[(int(c[0]), y)] = 'a1'
            px[(int(c[0]) - 1, int(c[1]) + 12)] = px[(int(c[0]) + 1, int(c[1]) + 12)] = 'a1'
        elif kind == 'skull':
            S = K.ell(c[0], c[1] - 5, 3.6, 3.4) | {(x, y) for x in range(int(c[0]) - 2, int(c[0]) + 2) for y in range(int(c[1]) - 3, int(c[1]))}
            put(px, mat_bone(S))
            px[(int(c[0]) - 2, int(c[1]) - 5)] = px[(int(c[0]) + 1, int(c[1]) - 5)] = 'x5'
            px[(int(c[0]) - 1, int(c[1]) - 4)] = 'x5'
        elif kind == 'rose':
            put(px, line_px([(int(c[0]), int(c[1]) + 4), (int(c[0]) + s, int(c[1]) - 6)], 'x8'))
            put(px, ball(c[0] + s, c[1] - 8, 2.1, 'l'))
            px[(int(c[0]) + s, int(c[1]) - 8)] = 'l0'
            px[(int(c[0]) - s, int(c[1]) - 3)] = 'x8'
        elif kind == 'quill':
            put(px, bar((gx, gy + 2), (gx + s * 4, gy - 12), .4, .4, 'x', 'k'))
            vane = K.stroke([(gx + s * 1.5, gy - 4), (gx + s * 3, gy - 9), (gx + s * 4.5, gy - 13)], 1.4, .5)
            put(px, {p: ('x1' if p[0] * -s < (gx + s * 3) * -s else 'xj') for p in vane})
        elif kind == 'paintbrush':
            put(px, bar((gx, gy + 3), (gx + s * 3, gy - 10), .7, .7, 'w', '20'))
            put(px, bar((gx + s * 3, gy - 10), (gx + s * 3.5, gy - 13), .9, .3, 'p', '21'))
        elif kind == 'syringe':
            put(px, bar((gx, gy - 3), (gx, gy + 6), 1.0, 1.0, 'x', '1j3'))
            for y in range(int(gy) + 1, int(gy) + 6):
                px[(int(gx), y)] = 'n1'
            put(px, line_px([(int(gx), int(gy) + 7), (int(gx), int(gy) + 10)], 'm2'))
            put(px, bar((gx - 1.5, gy - 4), (gx + 1.5, gy - 4), .6, .6, 'x', 'k'))
        elif kind == 'spray_can':
            put(px, bar((c[0], c[1] - 2), (c[0], c[1] - 10), 1.6, 1.6, 'n', '42103'))
            put(px, bar((c[0], c[1] - 10.5), (c[0], c[1] - 12), .8, .8, 'x', 'k'))
            px[(int(c[0]) + s * 2, int(c[1]) - 13)] = 'n2'
        elif kind == 'grenade':
            put(px, ball(c[0], c[1] - 4, 2.6, 'q'))
            for (x, y) in K.ell(c[0], c[1] - 4, 2.6, 2.6):
                if (x + y) % 3 == 0 and px[(x, y)][1] != '4':
                    px[(x, y)] = 'q0'
            put(px, line_px([(int(c[0]), int(c[1]) - 7), (int(c[0]) + s * 2, int(c[1]) - 8)], 'm1'))
        elif kind == 'detonator':
            S = {(x, y) for x in range(int(c[0]) - 2, int(c[0]) + 2) for y in range(int(c[1]) - 6, int(c[1]))}
            put(px, _block(S, 'q'))
            px[(int(c[0]), int(c[1]) - 7)] = 'x2'
            px[(int(c[0]) - 1, int(c[1]) - 4)] = 'n2'
        elif kind == 'chalice':
            S = K.poly([(c[0] - 3, c[1] - 9), (c[0] + 3, c[1] - 9), (c[0] + 2, c[1] - 6), (c[0] + .6, c[1] - 5), (c[0] + .6, c[1] - 2),
                        (c[0] + 2, c[1] - 1), (c[0] - 2, c[1] - 1), (c[0] - .6, c[1] - 2), (c[0] - .6, c[1] - 5), (c[0] - 2, c[1] - 6)])
            put(px, fill(S, 'a', K.CYL))
            px[(int(c[0]) - 1, int(c[1]) - 8)] = 'g2'
        elif kind == 'mirror':
            put(px, bar((gx, gy + 3), (gx + s * .5, gy - 4), .8, .8, 'a', '210'))
            ring = K.ell(gx + s * .8, gy - 8, 3.2, 4.0)
            put(px, {p: 'a1' for p in K.edge(ring)})
            for p in ring - K.edge(ring):
                px[p] = 'x3' if p[0] + p[1] < gx + gy - 9 else 'xc'
        elif kind == 'taser':
            S = {(x, y) for x in range(int(c[0]) - 1, int(c[0]) + 2) for y in range(int(c[1]) + 2, int(c[1]) + 9)}
            put(px, _block(S, 'p'))
            px[(int(c[0]), int(c[1]) + 9)] = 'n4'
        elif kind == 'hologram':
            for y in range(int(c[1]) - 16, int(c[1]) - 3):
                w_ = (y - (c[1] - 16)) * .45
                for x in range(int(c[0] - w_), int(c[0] + w_) + 1):
                    if (x + y) % 2 == 0 or y % 3 == 0:
                        px[(x, y)] = 'n0' if y % 3 else 'n2'
            put(px, ball(c[0], c[1] - 12, 2.4, 'n'))
        elif kind == 'talisman':
            S = {(x, y) for x in range(int(c[0]) - 1, int(c[0]) + 3) for y in range(int(c[1]) - 2, int(c[1]) + 10)}
            for (x, y) in S:
                px[(x, y)] = 'x4' if x < c[0] + 1 else 'a1'
            for y in range(int(c[1]), int(c[1]) + 9, 2):
                px[(int(c[0]), y)] = 'x2'
                px[(int(c[0]) + 1, y + 1)] = 'xd'
        elif kind == 'bouquet':
            put(px, {p: 'x8' for p in K.poly([(c[0] - 1, c[1] + 1), (c[0] + 1, c[1] + 1), (c[0] + 2, c[1] + 7), (c[0] - 2, c[1] + 7)])})
            for dx, dy in ((-2.5, -4), (1.5, -6), (2.8, -2.6), (-.5, -2), (-3.5, -1)):
                put(px, ball(c[0] + dx, c[1] + dy, 1.6, 'l'))
                px[(int(c[0] + dx), int(c[1] + dy))] = 'y2'
        elif kind == 'tray':
            put(px, bar((c[0] - 8, c[1] - 1.5), (c[0] + 7, c[1] - 1.5), .9, .9, 'm', '4103', round_end=True))
            put(px, {p: ('x1' if p[0] < c[0] - 2 else 'xj') for p in K.poly([(c[0] - 4, c[1] - 7), (c[0] - 1, c[1] - 7), (c[0] - 1.6, c[1] - 2), (c[0] - 3.4, c[1] - 2)])})
            put(px, ball(c[0] + 3, c[1] - 4, 2.0, 'k'))
        elif kind == 'parcel':
            S = {(x, y) for x in range(int(c[0]) - 5, int(c[0]) + 5) for y in range(int(c[1]) - 6, int(c[1]) + 3)}
            hp = _block(S, 'u')
            for (x, y) in S:
                if x == int(c[0]) or y == int(c[1]) - 2:
                    hp[(x, y)] = 'w1'
            put(px, hp)
        elif kind == 'horn':
            put(px, fill(K.stroke([(c[0], c[1] + 3), (c[0] + s * 1, c[1] - 3), (c[0] + s * 4, c[1] - 7), (c[0] + s * 8, c[1] - 8)], .8, 2.2), 'u', K.CYL))
            put(px, bar((c[0] + s * 3, c[1] - 6.5), (c[0] + s * 3.8, c[1] - 7.5), 1.6, 1.6, 'a', '410'))
        elif kind == 'flute':
            put(px, bar((gx - s * 1, gy + 8), (gx + s * 3, gy - 12), .8, .8, 'w', '4210'))
            for k in (2, 5, 8):
                px[(int(gx + s * (3 - k * .2)), int(gy) - 12 + k * 2)] = 'w3'
        elif kind == 'drum':
            S = K.ell(c[0] - s * 1, c[1] + 6, 5.0, 4.4)
            put(px, fill(S, 'p', K.CYL))
            for (x, y) in K.ell(c[0] - s * 1, c[1] + 3, 5.0, 1.6):
                px[(x, y)] = 'xf' if x < c[0] else 'x6'
        return px
    return fn


def reg_more():
    prop('broom', _long_tool('broom', top=38), kind='tool')
    prop('hoe', _long_tool('hoe', top=40), kind='tool')
    prop('pickaxe', _long_tool('pickaxe', top=46, deg=10), kind='tool')
    prop('shovel', _long_tool('shovel', top=44), kind='tool')
    prop('rake', _long_tool('rake', top=40), kind='tool', tags=['rake', 'farm tool'], roles=['farmer', 'gardener'], at=['any'], rare=1)
    prop('pitchfork', _long_tool('pitchfork', top=36), kind='tool', tags=['pitchfork', 'hayfork', 'farm tool'],
         roles=['farmer', 'peasant', 'angry mob'], at=['castle', 'frontier', 'occult'], rare=1)
    prop('placard', _long_tool('placard', top=30), kind='tool')
    prop('fishing_rod', _long_tool('fishing_rod'), kind='tool')
    prop('net', _long_tool('net', top=46), kind='tool', tags=['net', 'fishing net', 'butterfly net', 'landing net'],
         roles=['fisher', 'bug catcher', 'kid'], at=['sea', 'school'], rare=1)
    prop('whip', _whip, kind='whip', tags=['whip', 'bullwhip', 'lash', 'scourge'], roles=['adventurer', 'slaver', 'tamer', 'dominatrix'],
         at=['frontier', 'desert', 'occult'], rare=1)
    prop('nunchaku', _nunchaku, kind='blunt', tags=['nunchaku', 'nunchucks', 'flail sticks'], roles=['martial artist'], at=['silk', 'modern'], rare=1)
    prop('sickle', _sickle(), kind='blade', tags=['sickle', 'kama', 'reaping hook'], roles=['farmer', 'druid', 'ninja'],
         at=['castle', 'silk', 'occult', 'frontier'], rare=1)
    prop('kusarigama', _sickle(chain=True), kind='blade', tags=['kusarigama', 'chain sickle', 'chain weapon'], roles=['ninja', 'assassin'],
         at=['silk'], rare=1)
    prop('flail', _flail, kind='mace', tags=['flail', 'ball and chain', 'morning star flail'], roles=['knight', 'brute', 'executioner'],
         at=['castle', 'occult'], rare=1)
    prop('chakram', _chakram, kind='thrown', tags=['chakram', 'war quoit', 'throwing ring', 'ring blade'], roles=['warrior princess', 'assassin'],
         at=['desert', 'silk'], rare=1)
    prop('baseball_bat', _bat('baseball'), kind='blunt', tags=['baseball bat', 'bat', 'slugger'], roles=['thug', 'delinquent', 'athlete', 'survivor'],
         at=['modern', 'school', 'noir'], rare=1)
    prop('bokken', _bat('bokken'), kind='sword', tags=['bokken', 'wooden sword', 'bokuto', 'practice sword'], roles=['student', 'kendoka', 'swordsman'],
         at=['school', 'silk'], rare=1)
    prop('shinai', _bat('shinai'), kind='sword', tags=['shinai', 'bamboo sword', 'kendo'], roles=['kendoka', 'student', 'club member'],
         at=['school'], rare=1)
    prop('tennis_racket', _bat('racket'), kind='tool', tags=['tennis racket', 'racket', 'badminton'], roles=['athlete', 'student', 'club member'],
         at=['school', 'modern', 'manor'], rare=1)
    prop('crowbar', _bat('crowbar'), kind='blunt', tags=['crowbar', 'pry bar', 'tire iron'], roles=['burglar', 'survivor', 'scientist'],
         at=['modern', 'noir', 'neon'], rare=1)
    prop('lead_pipe', _bat('pipe'), kind='blunt', tags=['lead pipe', 'pipe', 'iron bar'], roles=['thug', 'survivor', 'plumber'],
         at=['modern', 'noir', 'neon'], rare=1)
    prop('baton', _bat('baton'), kind='blunt')
    prop('stun_baton', _bat('stun_baton'), kind='blunt', tags=['stun baton', 'shock baton', 'shock stick', 'taser baton'],
         roles=['enforcer', 'riot cop', 'guard'], at=['neon', 'scifi'], rare=1)
    prop('tonfa', _bat('tonfa'), kind='blunt', tags=['tonfa', 'side-handle baton'], roles=['martial artist', 'police'], at=['silk', 'modern'], rare=1)
    prop('wrench', _wrench, kind='tool')
    prop('key', _small('key'), kind='tool', tags=['key', 'skeleton key', 'keys'], roles=['jailer', 'butler', 'landlord'], at=['any'])
    prop('letter', _small('letter'), kind='paper', tags=['letter', 'envelope', 'message', 'invitation'], roles=['courier', 'messenger', 'butler'], at=['any'])
    prop('map', _small('map'), kind='paper', tags=['map', 'treasure map', 'chart'], roles=['explorer', 'navigator', 'pirate'], at=['any'])
    prop('compass', _small('compass'), kind='tool', tags=['compass', 'pocket watch', 'astrolabe'], roles=['navigator', 'explorer'], at=['sea', 'frontier', 'manor'])
    prop('spyglass', _small('spyglass'), kind='tool', tags=['spyglass', 'telescope', 'monocular'], roles=['captain', 'navigator', 'lookout'],
         at=['sea', 'manor'], rare=1)
    prop('holy_symbol', _small('holy_symbol'), kind='holy', tags=['holy symbol', 'crucifix', 'cross', 'ankh', 'amulet'],
         roles=['priest', 'exorcist', 'nun', 'cleric', 'vampire hunter'], at=['occult', 'castle', 'manor', 'frontier'])
    prop('rosary', _small('rosary'), kind='holy', tags=['rosary', 'prayer beads', 'mala', 'juzu'], roles=['nun', 'monk', 'priest'],
         at=['occult', 'silk', 'manor'])
    prop('skull', _small('skull'), kind='magic', tags=['skull', 'yorick', 'memento mori'], roles=['necromancer', 'witch', 'actor'],
         at=['occult'], rare=1)
    prop('rose', _small('rose'), kind='flower', tags=['rose', 'flower', 'single flower', 'red rose'], roles=['lover', 'suitor', 'gentleman thief'],
         at=['manor', 'modern', 'noir', 'castle', 'school'])
    prop('quill', _small('quill'), kind='tool', tags=['quill', 'feather pen', 'pen', 'scribe'], roles=['scribe', 'scholar', 'clerk', 'poet'],
         at=['castle', 'manor', 'occult', 'silk'])
    prop('paintbrush', _small('paintbrush'), kind='tool', tags=['paintbrush', 'brush', 'calligraphy brush', 'painter'],
         roles=['painter', 'artist', 'calligrapher'], at=['any'])
    prop('syringe', _small('syringe'), kind='tool', tags=['syringe', 'injector', 'hypo', 'needle', 'stim'], roles=['doctor', 'medic', 'junkie',
         'mad scientist'], at=['modern', 'neon', 'scifi'], rare=1)
    prop('spray_can', _small('spray_can'), kind='tool', tags=['spray can', 'graffiti', 'spray paint'], roles=['tagger', 'artist', 'punk'],
         at=['neon', 'modern'], rare=1)
    prop('grenade', _small('grenade'), kind='thrown', tags=['grenade', 'frag', 'bomb'], roles=['soldier', 'terrorist', 'demolitionist'],
         at=['modern', 'scifi', 'neon'], rare=1)
    prop('detonator', _small('detonator'), kind='tool', tags=['detonator', 'trigger', 'remote', 'dead man switch'], roles=['bomber', 'villain'],
         at=['modern', 'neon', 'noir'], rare=1)
    prop('chalice', _small('chalice'), kind='holy', tags=['chalice', 'goblet', 'grail', 'cup'], roles=['priest', 'king', 'cultist'],
         at=['castle', 'occult', 'manor'], rare=1)
    prop('hand_mirror', _small('mirror'), kind='tool', tags=['hand mirror', 'mirror', 'compact'], roles=['noble', 'courtesan', 'witch'],
         at=['manor', 'silk', 'occult', 'castle'], rare=1)
    prop('teddy_bear', _teddy, kind='toy', tags=['teddy bear', 'plush', 'stuffed animal', 'plushie'], roles=['child', 'kid', 'student'],
         at=['modern', 'school', 'occult'], age='child')
    prop('doll', _doll, kind='toy', tags=['doll', 'poppet', 'voodoo doll', 'puppet'], roles=['child', 'witch', 'puppeteer'],
         at=['occult', 'manor', 'modern'], rare=1)
    prop('ball', _ball, kind='toy', grip=False, tags=['ball', 'football', 'basketball', 'volleyball', 'soccer ball'], roles=['athlete', 'child', 'student'],
         at=['school', 'modern'])
    prop('laptop', _laptop, kind='tool', grip=False, tags=['laptop', 'computer', 'notebook computer', 'cyberdeck'], roles=['hacker', 'student',
         'office worker', 'netrunner'], at=['modern', 'neon', 'school'])
    prop('taser', _small('taser'), kind='gun', tags=['taser', 'stun gun', 'shocker'], roles=['cop', 'security', 'guard'], at=['modern', 'neon'], rare=1)
    prop('hologram', _small('hologram'), kind='tool', grip=False)
    prop('talisman', _small('talisman'), kind='magic', grip=False)
    prop('bouquet', _small('bouquet'), kind='flower', grip=False)
    prop('tray', _small('tray'), kind='tool', grip=False)
    prop('parcel', _small('parcel'), kind='tool', grip=False)
    prop('horn', _small('horn'), kind='instrument', grip=False)
    prop('violin', [(_violin_held, 'L', True), (_violin_bow, 'R', True)], slot='both-hands', kind='instrument', tags=['violin', 'fiddle', 'viola'], roles=['musician', 'bard', 'fiddler'],
         at=['manor', 'frontier', 'castle', 'noir'], rare=1)
    prop('flute', _small('flute'), kind='instrument', tags=['flute', 'dizi', 'shakuhachi', 'pan pipes', 'recorder'], roles=['musician', 'bard',
         'shepherd', 'monk'], at=['silk', 'castle', 'school'], rare=1)
    prop('hand_drum', _small('drum'), kind='instrument', tags=['drum', 'hand drum', 'tambourine', 'bodhran'], roles=['musician', 'shaman', 'bard'],
         at=['north', 'desert', 'frontier', 'occult'], rare=1)
    prop('lute', _lute_held, kind='instrument', tags=['lute', 'mandolin', 'pipa', 'oud'], roles=['bard', 'minstrel', 'performer'],
         at=['castle', 'silk', 'manor', 'desert'], rare=1)
    prop('guitar', _guitar_held, kind='instrument')


def _wrench(gx, gy, s, g):
    px = {}
    a = math.radians(14)
    ux, uy = s * math.sin(a), -math.cos(a)
    T = (gx + ux * 14, gy + uy * 14)
    put(px, bar((gx - ux * 4, gy - uy * 4), T, 1.0, 1.0, 'm', '4210'))
    jaw = K.ell(T[0], T[1] - 1, 2.8, 2.6) - K.ell(T[0] + s * .6, T[1] - 2.4, 1.3, 1.6)
    put(px, K.lambert(jaw, 'm', T[1] - 1, 2.6))
    return px


# ============================================================================================== BACK (behind the body)
# The `back` layer is drawn before the body, so only what shows round the silhouette counts: a cape's flare beyond
# the arms and its collar behind the neck, a quiver's arrows over the shoulder, a hilt above it, wings spread wide.
BACKS = {}


def back(name, **meta):
    def deco(fn):
        BACKS[name] = (fn, meta)
        return fn
    return deco


STRAPS = {'pack': ('w', 'm'), 'backpack': ('q', 'm'), 'school_bag': ('q', 'a'), 'tank': ('q', 'm'), 'jetpack': ('q', 'n')}


def _straps(g, slot, buckle):
    """Two shoulder straps seen from the front: over the collarbone, down the chest to the armpit, a buckle each."""
    A = K.ANCHORS[g]
    nx0, _, nx1, _ = A['neck']
    cx0, _, cx1, cy1 = A['chest']
    sy = A['shoulder_y']
    px = {}
    for side in (-1, 1):
        top = (nx0 - 2.5, sy - 2) if side < 0 else (nx1 + 3.5, sy - 2)
        mid = (cx0 + 4.5, sy + 7) if side < 0 else (cx1 - 3.5, sy + 7)
        bot = (cx0 + 1.5, cy1 + 3) if side < 0 else (cx1 - .5, cy1 + 3)
        S = K.stroke([top, mid, bot], 1.4, 1.2)
        for (x, y) in S:
            lft = (x - 1, y) not in S
            px[(x, y)] = slot + ('2' if lft else '0' if (x + 1, y) not in S else '1')
        by = sy + 9
        xs = sorted(x for x, y in S if y == by)
        if xs:
            for x in range(xs[0] - 1, xs[-1] + 2):                        # the buckle / slider
                for y in (by, by + 1):
                    px[(x, y)] = buckle + ('4' if x == xs[0] - 1 and y == by else '2' if y == by else '0')
    return px


def reg_back():
    for name, (fn, meta) in BACKS.items():
        rec = K.legacy('back', name)
        for k_, v in meta.items():
            if k_ in ('tags', 'roles') and k_ in rec:
                rec[k_] = rec[k_] + [w for w in v if w not in rec[k_]]
            else:
                rec[k_] = v
        rec.setdefault('at', ['any'])
        rec['rows_f'] = K.inside(fn('f'))
        rec['rows_m'] = K.inside(fn('m'))
        p = K.reg(PARTS, 'back', name, **rec)
        p['slot'] = 'back'
        if name in STRAPS:
            sl, bk = STRAPS[name]
            K.reg(PARTS, 'emblem', 'straps_' + name, at=list(rec['at']), tags=['straps', name.replace('_', ' ') + ' straps'],
                  kind='straps', rows_f=_straps('f', sl, bk), rows_m=_straps('m', sl, bk),
                  note='front straps of back/%s: draw together with it' % name)
            p['front'] = 'emblem/straps_' + name


def drape(top_y, bot_y, top_half, bot_half, slot='k', folds=5.0, seed=0, wave=1.4, bias=0.1, tatter=0, collar=True,
          lining=None):
    """A hanging cloth behind the body: a trapezoid from the shoulders down, folds fanning out (lit ridge, shadowed
    valley), the hem waving, the inside in shadow, the outer edges lit (left) / deep (right)."""
    pts_ = [(32 - top_half, top_y), (32 + top_half, top_y), (32 + bot_half, bot_y), (32 - bot_half, bot_y)]
    S = set()
    rg = K.rnd(seed)
    for y in range(int(top_y), int(bot_y) + 3):
        t = (y - top_y) / max(bot_y - top_y, 1)
        half = top_half + (bot_half - top_half) * (t ** 0.8)
        for x in range(int(32 - half) - 1, int(32 + half) + 2):
            if abs(x + .5 - 32) <= half:
                ph = (x + .5 - 32) / (1 + t * (bot_half / max(top_half, 1) - 1)) * (math.pi * folds / max(top_half * 2, 1))
                hem = bot_y + wave * math.sin(ph * 1.0 + .4)
                if tatter:
                    hem -= (tatter if (int((x + .5 - 32) / 2.2) + seed) % 3 == 0 else 0)
                if y <= hem:
                    S.add((x, y))
    px = fill(S, slot, K.CYL, (0.1, 0.32, 0.66, 0.9), bias=bias)
    for (x, y) in S:
        t = (y - top_y) / max(bot_y - top_y, 1)
        if t < .08:
            continue
        ph = (x + .5 - 32) / (1 + t * (bot_half / max(top_half, 1) - 1)) * (math.pi * folds / max(top_half * 2, 1))
        v = math.sin(ph)
        d = px[(x, y)][1]
        if v > .72:
            px[(x, y)] = slot + _UP[d]
        elif v < -.8:
            px[(x, y)] = slot + _DN[d]
    for (x, y) in S:
        if (x - 1, y) not in S:
            px[(x, y)] = slot + '2'
        elif (x + 1, y) not in S:
            px[(x, y)] = slot + '3'
        elif (x, y + 1) not in S:
            px[(x, y)] = (lining or slot) + ('1' if lining else '3')
    if collar:                                                            # the collar line behind the neck
        for x in range(int(32 - top_half), int(32 + top_half) + 1):
            if (x, int(top_y)) in px:
                px[(x, int(top_y))] = slot + ('4' if x < 30 else '2' if x < 36 else '1')
    return K.clean(px, 1)


@back('cape', at=['castle', 'manor', 'silk', 'occult'], tags=['cape', 'cloak'], roles=['noble', 'knight', 'hero'])
def _b_cape(g):
    return drape(36, 84, 14.5, 26.5, 'k', folds=5, seed=1)


@back('cloak_long', tags=['cloak', 'traveling cloak', 'long cloak'], roles=['ranger', 'wanderer'])
def _b_cloak_long(g):
    px = drape(36, 91, 15, 28, 'k', folds=6, seed=2, bias=.14)
    hood = K.ell(32, 37.6, 11.5, 4.6)                                     # the hood bunched behind the neck
    put(px, {p: t for p, t in fill(hood, 'k', K.SLAB, (0.2, 0.45, 0.75, 0.92)).items() if p[1] <= 40})
    return px


@back('tattered', tags=['tattered cloak', 'ragged cape', 'rags'], roles=['beggar', 'wraith', 'wanderer'])
def _b_tattered(g):
    return drape(36, 86, 14, 27, 'k', folds=4, seed=3, tatter=4, bias=.15)


@back('vampire_cape', tags=['vampire cape', 'high collar', 'dracula'], roles=['vampire', 'count', 'magician'])
def _b_vampire(g):
    px = drape(36, 88, 15, 28, 'k', folds=4, seed=4, bias=.05, lining='y')
    # a stiff high collar flaring up beside the head, the red lining showing inside it
    for side in (-1, 1):
        col = K.poly([(32 + side * 9, 41), (32 + side * 21, 24), (32 + side * 23.5, 27), (32 + side * 14, 41)])
        cp = {}
        for (x, y) in col:
            inner = abs(x + .5 - 32) < 9 + (41 - y) * .62
            cp[(x, y)] = ('y1' if side < 0 else 'y0') if inner else ('k2' if side < 0 else 'k0')
        for (x, y) in K.edge(col):
            cp[(x, y)] = 'k3' if side > 0 else 'k1'
        put(px, cp)
    return px


@back('mantle', tags=['mantle', 'short cape', 'shoulder cape', 'capelet'], roles=['noble', 'official', 'priest'])
def _b_mantle(g):
    px = drape(38, 60, 15.5, 20, 'k', folds=6, seed=5, wave=0.8)
    for (x, y) in list(px):
        if (x, y + 1) not in px:
            px[(x, y)] = 'a1'
    return px


@back('fur_mantle', tags=['fur mantle', 'fur collar', 'pelt'], roles=['jarl', 'chieftain', 'hunter'])
def _b_fur_mantle(g):
    S = {p for p in K.ell(32, 43, 21.5 if g == 'm' else 19.5, 7.5) if p[1] >= 36}
    return mat_fur(S, 'w', 11)


@back('fur_cloak', tags=['fur cloak', 'bearskin', 'wolf pelt'], roles=['viking', 'ranger', 'hunter'])
def _b_fur_cloak(g):
    px = drape(38, 87, 15, 27, 'k', folds=5, seed=6, bias=.12)
    S = {p for p in K.ell(32, 42.5, 21.0 if g == 'm' else 19.0, 6.6) if p[1] >= 36}
    put(px, mat_fur(S, 'w', 12))
    return px


@back('scarf_tails', tags=['scarf', 'long scarf', 'scarf tails', 'muffler'], roles=['ninja', 'hero', 'drifter'])
def _b_scarf(g):
    px = {}
    for k, (dx, ln, ph) in enumerate(((7, 30, 0.0), (11, 24, 1.3))):
        line_pts = [(32 + 9 + i * .55 + 1.6 * math.sin(i * .35 + ph), 40 + i * .95) for i in range(ln)]
        st = K.stroke([(x, y) for x, y in line_pts[::4]], 1.9 - k * .3, 1.4 - k * .3)
        put(px, fill(st, 'a', K.CYL))
        tail = line_pts[-1]
        for j in range(3):
            px[(int(tail[0]) - 1 + j, int(tail[1]) + 1 + (j % 2))] = 'a0'
    return px


@back('banner', tags=['banner', 'sashimono', 'standard', 'flag'], roles=['standard bearer', 'ashigaru', 'herald'])
def _b_banner(g):
    px = {}
    put(px, bar((50.5, 6), (47.5, 44), .9, .9, 'w', '2103'))
    fl = {(x, y) for x in range(51, 61) for y in range(7, 30)}
    fl = {(x, y) for (x, y) in fl if y <= 28 + (1 if x % 3 == 0 else 0) and x <= 60}
    fp = fill(fl, 'a', K.CYL)
    for (x, y) in fl:                                                     # cloth waves: soft vertical bands
        if (x - 51) % 4 == 3:
            fp[(x, y)] = 'a' + _DN[fp[(x, y)][1]]
    put(px, fp)
    put(px, {p: 'g1' for p in K.ell(56, 16, 2.6, 2.6)}, {p: 'g2' for p in K.ell(55.6, 15.4, 1.0, 1.0)})
    put(px, bar((50, 6.5), (61, 6.5), .8, .8, 'w', '210'))
    return px


@back('pack', tags=['pack', 'knapsack', 'bedroll', 'travel pack'], roles=['traveller', 'merchant', 'adventurer'])
def _b_pack(g):
    """Canvas pack: its rolled blanket and lid rise over the shoulders (front straps: emblem/straps_pack)."""
    px = {}
    w_ = 15 if g == 'm' else 13
    S = K.blob([(32 - w_ + 2, 31), (32 + w_ - 2, 31), (32 + w_, 36), (32 + w_, 66), (32 - w_, 66), (32 - w_, 36)], 4)
    put(px, fill(S, 'u', K.CYL, (0.12, 0.36, 0.7, 0.9)))
    rim(px, S)
    roll = K.ell(32, 30.0, w_ + 4, 3.6)                                   # a bedroll strapped on top
    rp = K.lambert(roll, 'k', 30.0, 3.6)
    for x in (32 - w_ + 3, 32 + w_ - 4):
        for y in range(26, 35):
            if (x, y) in rp:
                rp[(x, y)] = 'w0'
    put(px, rp)
    rim(px, roll)
    return px


@back('backpack', tags=['backpack', 'rucksack', 'school bag', 'daypack'], roles=['student', 'hiker', 'courier'])
def _b_backpack(g):
    """Rucksack: padded top with a grab loop showing over the shoulders, zip line (front straps: emblem/straps_backpack)."""
    px = {}
    w_ = 14 if g == 'm' else 12
    S = K.blob([(32 - w_ + 4, 28), (32 + w_ - 4, 28), (32 + w_, 35), (32 + w_, 66), (32 - w_, 66), (32 - w_, 35)], 4)
    hp = fill(S, 'c', K.CYL, (0.12, 0.38, 0.7, 0.9))
    for (x, y) in S:
        if (x, y - 1) not in S:
            hp[(x, y)] = 'c2'
        elif y == 33 and (x, y - 3) in S:
            hp[(x, y)] = 'c3'                                              # the zip round the lid
    put(px, hp)
    rim(px, S)
    put(px, {q: 'q1' for q in K.edge(K.ell(32, 26.5, 3.0, 2.2)) if q[1] < 28})   # grab loop
    return px


@back('school_bag', at=['school'], tags=['randoseru', 'school bag', 'satchel', 'book bag'], roles=['student', 'child', 'pupil'])
def _b_school_bag(g):
    """Randoseru: a stiff black box whose rounded lid and gold clasp edge show above the shoulders (front straps:
    emblem/straps_school_bag)."""
    px = {}
    S = K.blob([(19, 29), (45, 29), (46, 34), (46, 63), (18, 63), (18, 34)], 4)
    hp = fill(S, 'q', K.CYL, (0.12, 0.38, 0.7, 0.9))
    for (x, y) in S:
        if (x, y - 1) not in S or (x, y - 2) not in S:
            hp[(x, y)] = 'q4' if x < 32 else 'q2'                          # the lid's lacquer shine
    for (x, y) in K.edge(S):
        hp[(x, y)] = 'q0' if x > 32 else 'q2'
    put(px, hp)
    for x in range(20, 45):
        if (x, 31) in S:
            px[(x, 31)] = 'a2' if x < 32 else 'a0'                         # the lid's metal edge
    return px


@back('basket', tags=['basket', 'back basket', 'herb basket', 'pannier'], roles=['farmer', 'herbalist', 'merchant'])
def _b_basket(g):
    px = {}
    S = K.poly([(15, 38), (49, 38), (46, 66), (18, 66)])
    hp = fill(S, 'w', K.CYL)
    for (x, y) in S:                                                      # woven: alternating over / under bands
        band = (y - 38) // 3
        if (y - 38) % 3 == 2:
            hp[(x, y)] = 'w3'
        elif ((x // 3) + band) % 2:
            hp[(x, y)] = 'w' + _DN[hp[(x, y)][1]]
    put(px, hp)
    for k, (x, y) in enumerate(((19, 35), (24, 33), (40, 34), (45, 36))):  # herbs poking out
        put(px, line_px([(x, 38), (x - 1 + k % 2 * 2, y)], 'x8'))
        px[(x - 1 + k % 2 * 2, y - 1)] = 'x8'
    return px


@back('quiver', tags=['quiver', 'arrows'], roles=['archer', 'ranger', 'hunter'])
def _b_quiver(g):
    px = {}
    a, b = (45.5, 33), (24, 70)
    put(px, bar(a, b, 3.2, 2.8, 'w', '4421033'))
    for k, dx in enumerate((-2.0, -.4, 1.2, 2.6)):                          # fletchings over the right shoulder
        tip = (a[0] + dx + 2.6, a[1] - 7 + (k % 2) * 1.5)
        put(px, bar((a[0] + dx, a[1] + 1), tip, .5, .5, 'w', '1'))
        put(px, bar((tip[0] - .6, tip[1] + 1), (tip[0] + .6, tip[1] - 2.6), 1.0, .4, 'x', '1f6'))
    put(px, bar((a[0] - 3.2, a[1] + 2), (a[0] + 3.2, a[1] + 2), 1.0, 1.0, 'a', '4103'))
    return px


def _hilt_back(px, base, tip, guard=4.0, grip=7, slot_g='a', grip_s='w', blade_s='m', blade_w=1.5, tassel=False):
    """A sword slung on the back: the hilt over the shoulder, the scabbard tip showing at the other hip."""
    ux, uy = tip[0] - base[0], tip[1] - base[1]
    L = math.hypot(ux, uy)
    ux, uy = ux / L, uy / L
    G = (base[0] + ux * grip, base[1] + uy * grip)
    put(px, bar(G, tip, blade_w + .3, blade_w, 'w', '421033'))             # scabbard
    put(px, bar(base, G, .95, .95, grip_s, '2103'))
    for k in range(1, grip, 2):
        px[(int(base[0] + ux * k), int(base[1] + uy * k))] = grip_s + '3'
    put(px, ball(base[0] - ux, base[1] - uy, 1.3, slot_g))
    nx, ny = -uy, ux
    put(px, bar((G[0] - nx * guard, G[1] - ny * guard), (G[0] + nx * guard, G[1] + ny * guard), .95, .95, slot_g, '4103',
                round_end=True))
    put(px, bar((tip[0] - ux * 3, tip[1] - uy * 3), tip, blade_w + .5, blade_w + .3, slot_g, '4103'))   # chape
    if tassel:
        for k in range(5):
            px[(int(base[0]) - 1, int(base[1]) + 1 + k)] = 'y' + ('2' if k < 2 else '1')
    return px


@back('sword_back', tags=['sword on back', 'sheathed sword', 'scabbard'], roles=['swordsman', 'mercenary'])
def _b_sword_back(g):
    return _hilt_back({}, (17, 30), (47, 78))


@back('greatsword_back', tags=['greatsword on back', 'claymore', 'zweihander', 'buster sword'], roles=['mercenary', 'berserker'])
def _b_greatsword_back(g):
    return _hilt_back({}, (44, 22), (31, 92), guard=6, grip=10, blade_w=3.0)


@back('twin_swords', tags=['twin swords', 'dual swords', 'two swords'], roles=['dual wielder', 'assassin', 'swordsman'])
def _b_twin_swords(g):
    px = _hilt_back({}, (16, 31), (46, 75), guard=3.2, grip=6, blade_w=1.2)
    return _hilt_back(px, (47, 31), (17, 75), guard=3.2, grip=6, blade_w=1.2)


@back('katana_back', at=['silk', 'neon'], tags=['katana on back', 'ninjato', 'sheathed katana', 'saya'],
      roles=['ninja', 'samurai', 'ronin', 'street samurai'])
def _b_katana_back(g):
    return _hilt_back({}, (17, 30), (48, 76), guard=2.2, grip=8, slot_g='a', grip_s='y', blade_w=1.2)


@back('jian_back', at=['silk'], tags=['jian on back', 'sword on back', 'sheathed jian'], roles=['swordsman', 'cultivator', 'wanderer'])
def _b_jian_back(g):
    return _hilt_back({}, (46, 30), (17, 76), guard=2.6, grip=6, blade_w=1.1, tassel=True)


@back('round_shield', tags=['round shield', 'shield on back', 'targe'], roles=['viking', 'warrior'])
def _b_round_shield(g):
    """Slung high: the rim arcs above both shoulders beside the head, a thick metal band."""
    px = _shield_face(32, 46, 20.5, 'w', boss=True, planks=True, rim_s='m', charge='swirl')
    S = K.ell(32, 46, 20.5, 20.5)
    band = S - K.shrink(S, 2)
    for (x, y) in band:
        px[(x, y)] = 'm' + ('4' if x + y < 70 and (x, y) in K.edge(S) else '2' if x < 32 else '0')
    for (x, y) in K.edge(S):
        if x >= 32:
            px[(x, y)] = 'm3'
    for a in range(0, 360, 30):                                            # rim rivets
        q = (int(32 + 19.4 * math.cos(math.radians(a))), int(46 + 19.4 * math.sin(math.radians(a))))
        if q[1] < 44:
            px[q] = 'm4' if q[0] < 32 else 'm1'
    return px


@back('bow_back', at=['castle', 'frontier', 'north', 'silk'], tags=['bow on back', 'slung bow', 'longbow'], roles=['archer', 'ranger'])
def _b_bow_back(g):
    px = {}
    st = K.stroke([(53, 21), (47, 40), (38, 60), (25, 80), (16, 88)], 1.3, 1.0)
    put(px, fill(st, 'w', K.CYL))
    put(px, line_px([(51, 21), (16, 86)], 'xk', smooth=False))
    return px


@back('rifle_back', at=['frontier', 'modern', 'north', 'desert'], tags=['slung rifle', 'rifle on back', 'long gun'],
      roles=['soldier', 'hunter', 'survivor'])
def _b_rifle_back(g):
    px = {}
    put(px, bar((49, 20), (36, 58), .8, .8, 'm', '410'), bar((36, 58), (26, 84), 2.0, 2.4, 'w', '421033'))
    put(px, bar((40.5, 48), (34, 64), 1.4, 1.4, 'w', '42103'))
    return px


@back('lute', tags=['lute', 'mandolin', 'instrument'], roles=['bard', 'minstrel'])
def _b_lute(g):
    px = {}
    put(px, bar((50, 20), (42, 44), 1.1, 1.1, 'w', '2103'))
    put(px, bar((51, 17), (49.5, 22), 1.5, 1.4, 'w', '4103'))
    for k in range(3):
        px[(52, 18 + k * 2)] = 'x1'
    body = K.ell(36, 56, 9.5, 11.5)
    put(px, K.lambert(body, 'w', 54, 11))
    put(px, {p: 'x9' for p in K.ell(38, 52, 2.2, 2.2)})
    return px


@back('guitar_back', tags=['guitar', 'guitar case', 'acoustic guitar'], roles=['musician', 'busker', 'rock star'])
def _b_guitar(g):
    px = {}
    put(px, bar((51, 14), (43, 42), 1.3, 1.3, 'w', '2103'))
    put(px, bar((52, 10), (50.5, 16), 1.8, 1.6, 'q', '4103'))
    body = K.ell(37, 52, 9.0, 7.6) | K.ell(33, 63, 11.5, 9.2)
    put(px, fill(body, 'a', K.SPHERE))
    put(px, {p: 'x9' for p in K.ell(36, 55, 2.4, 2.4)})
    return px


@back('guitar_case', at=['modern', 'school'], tags=['guitar case', 'instrument case', 'gig bag'], roles=['musician', 'student', 'busker'])
def _b_guitar_case(g):
    px = {}
    S = K.stroke([(50, 12), (44, 40)], 2.6, 2.6) | K.ell(37, 62, 12.5, 15)
    hp = fill(S, 'q', K.CYL, (0.14, 0.4, 0.74, 0.92))
    for p in K.path([(49, 14), (43, 40), (38, 50), (34, 72)]):
        if p in hp:
            hp[p] = 'm2'
    put(px, hp)
    return px


@back('wings', tags=['wings', 'angel wings', 'feathered wings'], roles=['angel', 'seraph', 'harpy'])
def _b_wings(g):
    """Feathered wings: a lit arm (covert) band, then three tiers of primaries fanning out and down, each feather its
    own lit ridge and shadowed underside."""
    px = {}
    for side in (-1, 1):
        root = (32 + side * 6, 46)
        wrist = (32 + side * 25, 22)
        # the wing arm (coverts)
        arm = K.stroke([root, (32 + side * 16, 32), wrist], 3.4, 2.2)
        # primaries: long feathers from the wrist / arm down and out
        feathers = []
        for i in range(9):
            t = i / 8
            base = (root[0] + (wrist[0] - root[0]) * (1 - t * .9), root[1] + (wrist[1] - root[1]) * (1 - t * .9) - 0)
            ang = math.radians(-8 + t * 34)
            L = 22 + 20 * t
            tip = (base[0] + side * math.sin(ang) * L * .55, base[1] + math.cos(ang) * L)
            feathers.append((base, tip, 2.3 - t * .4))
        for base, tip, r in feathers[::-1]:
            put(px, bar(base, tip, r, .6, 'k', '442103' if side < 0 else '421033', round_end=True))
        put(px, fill(arm, 'k', K.SPHERE))
        for (x, y) in K.edge(arm):
            if (x, y + 1) not in arm:
                px[(x, y)] = 'k0'
    return px


@back('bat_wings', at=['occult'], tags=['bat wings', 'demon wings', 'dragon wings', 'leathery wings'],
      roles=['demon', 'succubus', 'incubus', 'vampire', 'gargoyle'])
def _b_bat_wings(g):
    px = {}
    for side in (-1, 1):
        root = (32 + side * 6, 46)
        wrist = (32 + side * 24, 18)
        tips = [(32 + side * 30, 40), (32 + side * 27, 56), (32 + side * 19, 64)]
        mem = K.poly([root, wrist] + tips + [(32 + side * 9, 60)])
        mp = fill(mem, 'k', K.CYL, (0.1, 0.3, 0.6, 0.85), bias=.15)
        # scalloped trailing edge between the finger bones
        put(px, mp)
        for t in tips:
            put(px, bar(wrist, t, .9, .5, 'k', '2103'))
        put(px, bar(root, wrist, 1.6, 1.2, 'k', '42103'), bar(wrist, (wrist[0] + side * 1.5, wrist[1] - 4), 1.0, .2, 'k', '420'))
        for a_, b_ in zip(tips, tips[1:] + [(32 + side * 9, 60)]):
            mid = ((a_[0] + b_[0]) / 2, (a_[1] + b_[1]) / 2)
            for p in K.ell(mid[0] - side * 1.5, mid[1] - 1.5, 3.0, 2.4):
                px.pop(p, None)
    return px


@back('cyber_wings', at=['neon', 'scifi'], tags=['cyber wings', 'mech wings', 'jet wings', 'thruster wings', 'drone wings'],
      roles=['android', 'pilot', 'angel'])
def _b_cyber_wings(g):
    px = {}
    for side in (-1, 1):
        for i, (dy, L) in enumerate(((0, 26), (8, 22), (16, 17))):
            a = (32 + side * 8, 42 + dy * .5)
            b = (32 + side * (8 + L), 20 + dy)
            put(px, bar(a, b, 1.8 - i * .2, 1.2, 'm', '442103' if side < 0 else '421033'))
            put(px, bar((a[0] + side * 4, a[1] - 2), (b[0] - side * 1, b[1] + 1.4), .45, .45, 'n', '4'))
    return px


@back('tank', tags=['tank', 'air tank', 'oxygen tank', 'canister', 'scuba'], roles=['diver', 'firefighter', 'exterminator'])
def _b_tank(g):
    """Twin air tanks: domed shaded cylinders rising over the shoulders, valves and the hose
    (front straps: emblem/straps_tank)."""
    px = {}
    for cx in (24, 40):
        S = K.stroke([(cx, 31), (cx, 66)], 5.0, 5.0)
        hp = fill(S, 'm', K.CYL, (0.18, 0.45, 0.76, 0.92))
        for (x, y) in S:
            if (x, y - 2) not in S:
                hp[(x, y)] = 'm4' if x < cx - 1 else 'm2' if x < cx + 2 else 'm0'
        put(px, hp)
        rim(px, S)
        put(px, bar((cx, 26), (cx, 23), 1.4, 1.4, 'q', '4103'))
        put(px, bar((cx - 2.5, 23), (cx + 2.5, 23), .8, .8, 'y', '210', round_end=True))   # the valve knob
    put(px, line_px([(24, 22), (28, 19), (34, 19), (40, 22)], 'q1'))
    put(px, line_px([(40, 22), (46, 26), (49, 32)], 'q0'))
    return px


@back('jetpack', at=['scifi', 'neon'], tags=['jetpack', 'jet pack', 'rocket pack', 'thrusters'], roles=['pilot', 'trooper', 'rocketeer'])
def _b_jetpack(g):
    """Twin thruster pods standing above the shoulders, nozzles and flame showing between hand and leg
    (front straps: emblem/straps_jetpack)."""
    px = {}
    for cx in (17, 47):
        S = K.stroke([(cx, 26), (cx, 68)], 4.2, 3.6)
        put(px, mat_tech(S, 'm', None, 6, fill(S, 'm', K.CYL, (0.18, 0.45, 0.76, 0.92)), False))
        rim(px, S)
        for (x, y) in S:
            if (x, y - 2) not in S:
                px[(x, y)] = 'q2' if x < cx else 'q0'                      # a dark nose cap
        cone = K.poly([(cx - 3, 69), (cx + 3, 69), (cx + 2.2, 73), (cx - 2.2, 73)])
        put(px, fill(cone, 'q', K.CYL))
        for x in range(cx - 2, cx + 3):
            px[(x, 73)] = 'n2'
        _flame(px, (cx, 77), h=4.0, w=1.8)
    put(px, bar((17, 36), (47, 36), 1.2, 1.2, 'q', '2103'))              # the frame bar behind the neck
    return px


@back('cables', tags=['cables', 'wires', 'cyberdeck', 'data cables'], roles=['netrunner', 'hacker', 'android'])
def _b_cables(g):
    px = {}
    for k, (x0, x1, y1) in enumerate(((24, 12, 78), (28, 18, 86), (36, 46, 84), (40, 52, 74))):
        pth = [(x0, 44), ((x0 + x1) // 2 + (3 if k < 2 else -3), 58), (x1, y1)]
        for p in K.path(pth):
            px[p] = 'q1'
            px[(p[0] + 1, p[1])] = 'q0'
        px[(x1, y1)] = 'n2'
        px[(x1, y1 + 1)] = 'm1'
    return px


@back('umbrella_back', at=['silk'], tags=['oil-paper umbrella', 'parasol', 'umbrella on back'], roles=['scholar', 'courtesan', 'wanderer'])
def _b_umbrella_back(g):
    px = {}
    put(px, bar((46, 8), (24, 78), .8, .8, 'w', '210'))
    S = K.poly([(46, 10), (49, 16), (36, 60), (31, 58)])
    put(px, fill(S, 'l', K.CYL))
    for p in K.path([(46, 11), (34, 58)]):
        px[p] = 'l0'
    return px


@back('gourd_back', at=['silk', 'desert'], tags=['gourd', 'wine gourd', 'water gourd'], roles=['drunken master', 'wanderer', 'monk'])
def _b_gourd(g):
    px = {}
    put(px, ball(47, 66, 6.5, 'a'), ball(47.5, 55, 4.4, 'a'))
    for x in range(44, 51):
        px[(x, 59)] = 'y1' if x < 48 else 'y0'
    put(px, bar((47.5, 50), (47.5, 48), 1.0, 1.0, 'w', '20'))
    put(px, line_px([(47, 50), (40, 44), (24, 41)], 'y1'))
    return px


@back('shield_back', at=['castle', 'occult'], tags=['kite shield', 'heater shield', 'shield on back'], roles=['knight', 'crusader', 'guard'])
def _b_shield_back(g):
    """A heater shield slung high: its flat top and steel-rimmed corners stand above the shoulders either side
    of the head, the painted chevron peeking out."""
    px = _heater(32, 25, 19, 46, 'k', livery=True)
    top = {(x, y) for (x, y) in px if y < 28}
    for (x, y) in top:
        px[(x, y)] = 'm' + ('4' if y == 25 and x < 32 else '2' if x < 32 else '0')
    return px


# ============================================================================================== reg everything
def register():
    reg_blades()
    reg_heavy()
    reg_ranged()
    reg_staves()
    reg_tools()
    reg_shields()
    reg_combos()
    reg_more()
    reg_armor()
    reg_back()


register()
