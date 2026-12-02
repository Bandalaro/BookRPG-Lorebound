"""Tiny pixel-art engine: canvas, hue-shifted colour ramps, primitives, selective outline, form shading.

Canvas() defaults to 128x128 (the title / hero sprite size since the 2026-11-20 "HD art 2" redraw; was 64).
Shared helpers for hand-drawn art at that size: mask_* build pixel sets, form() shades a mask like a lit
volume (light from the upper left) using only the 5 colours of a ramp, lock() draws a tapered, curved,
cross-shaded strand (hair locks, cloth tails, flames), paste_lined() pastes a layer with a 1px inner contour
where it overlaps what is already drawn (arm over torso, head over collar)."""
import colorsys, math, random

W = H = 128


def hexc(h):
    h = h.lstrip('#')
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def ramp(base, n=5):
    """Hue-shifted ramp: shadows drift cool (toward blue), lights drift warm (toward yellow)."""
    r, g, b = [c / 255 for c in hexc(base)] if isinstance(base, str) else [c / 255 for c in base]
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    out = []
    steps = [-2, -1, 0, 1, 2]
    for k in steps:
        if k < 0:
            hh = h + (0.66 - h) * 0.07 * -k if abs(0.66 - h) < 0.5 else h - 0.03 * k
            ss = min(1, s + 0.08 * -k)
            vv = max(0, v * (1 - 0.24 * -k))
        elif k > 0:
            target = 0.14
            hh = h + (target - h) * 0.06 * k
            ss = max(0, s - 0.10 * k)
            vv = min(1, v + (1 - v) * 0.38 * k + 0.04 * k)
        else:
            hh, ss, vv = h, s, v
        rr, gg, bb = colorsys.hsv_to_rgb(hh % 1, ss, vv)
        out.append((int(rr * 255), int(gg * 255), int(bb * 255)))
    return out  # [darkest, dark, base, light, lightest]


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    def __init__(self, w=W, h=H):
        self.w, self.h = w, h
        self.px = [[None] * w for _ in range(h)]

    def copy(self):
        c = Canvas(self.w, self.h)
        c.px = [row[:] for row in self.px]
        return c

    def set(self, x, y, col):
        x, y = int(round(x)), int(round(y))
        if 0 <= x < self.w and 0 <= y < self.h and col is not None:
            self.px[y][x] = col

    def get(self, x, y):
        x, y = int(round(x)), int(round(y))
        if 0 <= x < self.w and 0 <= y < self.h:
            return self.px[y][x]
        return None

    def rect(self, x0, y0, x1, y1, col):
        for y in range(int(y0), int(y1) + 1):
            for x in range(int(x0), int(x1) + 1):
                self.set(x, y, col)

    def ellipse(self, cx, cy, rx, ry, col, cond=None):
        # bounding box only (same pixels as the old full scan)
        for y in range(max(0, int(math.floor(cy - abs(ry))) - 1), min(self.h, int(math.ceil(cy + abs(ry))) + 2)):
            for x in range(max(0, int(math.floor(cx - abs(rx))) - 1), min(self.w, int(math.ceil(cx + abs(rx))) + 2)):
                if ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1.0:
                    if cond is None or cond(x, y):
                        self.set(x, y, col)

    def line(self, x0, y0, x1, y1, col, thick=1):
        n = int(max(abs(x1 - x0), abs(y1 - y0)) * 2) + 1
        for i in range(n + 1):
            t = i / n
            x, y = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
            if thick == 1:
                self.set(x, y, col)
            else:
                for dy in range(thick):
                    for dx in range(thick):
                        self.set(x + dx - (thick - 1) / 2, y + dy - (thick - 1) / 2, col)

    def poly(self, pts, col):
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            for x in range(int(min(xs)), int(max(xs)) + 1):
                if _inside(x + .5, y + .5, pts):
                    self.set(x, y, col)

    def recolor_if(self, fn):
        for y in range(self.h):
            for x in range(self.w):
                c = self.px[y][x]
                if c is not None:
                    n = fn(x, y, c)
                    if n is not None:
                        self.px[y][x] = n

    def shift(self, dx, dy):
        c = Canvas(self.w, self.h)
        for y in range(self.h):
            for x in range(self.w):
                if self.px[y][x] is not None:
                    c.set(x + dx, y + dy, self.px[y][x])
        return c

    def flip(self):
        c = Canvas(self.w, self.h)
        for y in range(self.h):
            c.px[y] = self.px[y][::-1]
        return c

    def paste(self, other, dx=0, dy=0):
        for y in range(other.h):
            for x in range(other.w):
                if other.px[y][x] is not None:
                    self.set(x + dx, y + dy, other.px[y][x])

    def outline(self, dark=(14, 10, 22), sel=0.55):
        """Selective outline: each edge pixel takes a darkened version of the colour it borders."""
        out = self.copy()
        for y in range(self.h):
            for x in range(self.w):
                if self.px[y][x] is None:
                    nb = [self.get(x + dx, y + dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))]
                    nb = [n for n in nb if n is not None]
                    if nb:
                        avg = tuple(sum(n[i] for n in nb) // len(nb) for i in range(3))
                        out.px[y][x] = mix(avg, dark, 1 - (1 - sel) * 0.6)
        return out


def _inside(x, y, pts):
    inside = False
    j = len(pts) - 1
    for i in range(len(pts)):
        xi, yi = pts[i]; xj, yj = pts[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi + 1e-9) + xi):
            inside = not inside
        j = i
    return inside


# ------------------------------------------------------------------ masks + form shading (HD art 2)
LIGHT3 = (-0.55, -0.68, 0.48)   # upper-left, slightly toward the viewer


def mask_poly(pts):
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    return {(x, y) for y in range(int(min(ys)) - 1, int(max(ys)) + 2) for x in range(int(min(xs)) - 1, int(max(xs)) + 2)
            if _inside(x + .5, y + .5, pts)}


def mask_ellipse(cx, cy, rx, ry, cond=None):
    return {(x, y) for y in range(int(cy - ry) - 1, int(cy + ry) + 2) for x in range(int(cx - rx) - 1, int(cx + rx) + 2)
            if ((x + .5 - cx) / rx) ** 2 + ((y + .5 - cy) / ry) ** 2 <= 1 and (cond is None or cond(x, y))}


def mask_capsule(x0, y0, x1, y1, r0, r1=None):
    """Tapered capsule from (x0,y0) radius r0 to (x1,y1) radius r1."""
    r1 = r0 if r1 is None else r1
    vx, vy = x1 - x0, y1 - y0
    L2 = vx * vx + vy * vy or 1e-9
    R = max(r0, r1)
    out = set()
    for y in range(int(min(y0, y1) - R) - 1, int(max(y0, y1) + R) + 2):
        for x in range(int(min(x0, x1) - R) - 1, int(max(x0, x1) + R) + 2):
            px, py = x + .5, y + .5
            t = max(0, min(1, ((px - x0) * vx + (py - y0) * vy) / L2))
            if math.hypot(px - x0 - vx * t, py - y0 - vy * t) <= r0 + (r1 - r0) * t:
                out.add((x, y))
    return out


def _dist(mask, cap):
    """Chamfer distance (px) from each mask pixel to the outside, capped at `cap`."""
    d = {p: float(cap) for p in mask}
    for p in mask:
        if any((p[0] + dx, p[1] + dy) not in mask for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
            d[p] = 1.0
    order = sorted(mask, key=lambda p: (p[1], p[0]))
    for seq, nbs in ((order, ((-1, 0, 1), (0, -1, 1), (-1, -1, 1.414), (1, -1, 1.414))),
                     (order[::-1], ((1, 0, 1), (0, 1, 1), (1, 1, 1.414), (-1, 1, 1.414)))):
        for p in seq:
            v = d[p]
            for dx, dy, w in nbs:
                q = d.get((p[0] + dx, p[1] + dy))
                if q is not None and q + w < v:
                    v = q + w
            d[p] = v
    return d


def form(c, mask, R, depth=6.0, light=LIGHT3, cuts=(-.05, .38, .74, .93), cond=None):
    """Shade a pixel set as a rounded volume: height = circular profile of the distance to the edge (up to
    `depth` px), normal from its gradient, Lambert light -> ramp index via `cuts` (R[0]..R[4]).
    Uses only the ramp's colours, so it adds no palette entries."""
    if not mask:
        return
    d = _dist(mask, depth)
    h0 = {p: depth * math.sqrt(max(0.0, 1 - (1 - min(v, depth) / depth) ** 2)) for p, v in d.items()}
    # one 3x3 box blur of the height field: removes stair-step ticks along diagonal / curved edges
    h = {(x, y): sum(h0.get((x + i, y + j), 0.0) for i in (-1, 0, 1) for j in (-1, 0, 1)) / 9 for (x, y) in h0}
    lx, ly, lz = light
    for (x, y), hv in h.items():
        if cond and not cond(x, y):
            continue
        gx = (h.get((x + 1, y), 0) - h.get((x - 1, y), 0)) / 2
        gy = (h.get((x, y + 1), 0) - h.get((x, y - 1), 0)) / 2
        lam = (-gx * lx - gy * ly + lz) / math.sqrt(gx * gx + gy * gy + 1)
        c.set(x, y, R[sum(lam > t for t in cuts)])


def bez(p0, p1, p2, t):
    a = (1 - t) * (1 - t); b = 2 * (1 - t) * t; e = t * t
    return a * p0[0] + b * p1[0] + e * p2[0], a * p0[1] + b * p1[1] + e * p2[1]


def lock(c, p0, ctrl, p1, w0, w1, R, light=(-0.62, -0.78), tipdark=True, cond=None, flat=False):
    """Tapered curved strand (quadratic bezier p0 -> ctrl -> p1), width w0 at the root, w1 at the tip.
    Shaded across its width: lit side R[3], body R[2], shade R[1], far edge R[0]; the tip darkens one step.
    flat=True paints it all R[2] (for masses shaded later)."""
    n = max(8, int(math.hypot(p1[0] - p0[0], p1[1] - p0[1]) * 1.5))
    S = [bez(p0, ctrl, p1, i / n) for i in range(n + 1)]
    rad = [(w0 + (w1 - w0) * i / n) / 2 for i in range(n + 1)]
    xs = [p[0] for p in S]; ys = [p[1] for p in S]; M = max(w0, w1) / 2 + 1
    for y in range(int(min(ys) - M), int(max(ys) + M) + 1):
        for x in range(int(min(xs) - M), int(max(xs) + M) + 1):
            if cond and not cond(x, y):
                continue
            px, py = x + .5, y + .5
            best, bi = 1e9, 0
            for i, (sx, sy) in enumerate(S):
                dd = (px - sx) ** 2 + (py - sy) ** 2
                if dd < best:
                    best, bi = dd, i
            r = rad[bi]
            if best > r * r or r < .35:
                continue
            if flat:
                c.set(x, y, R[2]); continue
            i0, i1 = max(0, bi - 1), min(n, bi + 1)
            tx, ty = S[i1][0] - S[i0][0], S[i1][1] - S[i0][1]
            tl = math.hypot(tx, ty) or 1
            nx, ny = -ty / tl, tx / tl
            if nx * light[0] + ny * light[1] < 0:
                nx, ny = -nx, -ny                       # n points toward the light
            o = (px - S[bi][0]) * nx + (py - S[bi][1]) * ny      # px toward the lit edge
            col = R[2]
            if r - o < 1.5 and r > 1.6:
                col = R[3]                                        # 1-2 px lit rim
            if r + o < 1.3 and r > 1.4:
                col = R[1] if r + o > .6 or r < 2.5 else R[0]     # 1 px shaded far edge
            if r > 3 and abs(o - r * .35) < .5 and bi < n * .6:
                col = R[3]                                        # sheen streak along broad locks
            if tipdark and bi > n * .8:
                col = R[max(0, R.index(col) - 1)] if col in R else col
            c.set(x, y, col)


def paste_lined(dst, layer, dark=(16, 10, 24), t=.55, dx=0, dy=0):
    """Paste layer; its edge pixels that sit over existing pixels of dst get a darkened contour (t toward dark)."""
    for y in range(layer.h):
        for x in range(layer.w):
            p = layer.px[y][x]
            if p is None:
                continue
            X, Y = x + dx, y + dy
            col = p
            for ox, oy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                if layer.get(x + ox, y + oy) is None and dst.get(X + ox, Y + oy) is not None:
                    col = mix(p, dark, t)
                    break
            dst.set(X, Y, col)


def gauss(x, y, cx, cy, sx, sy):
    return math.exp(-((x - cx) / sx) ** 2 - ((y - cy) / sy) ** 2)


def relief(c, mask, R, height, cuts=(-.05, .38, .74, .93), light=LIGHT3, clean=True):
    """Shade a pixel set from an analytic height function height(x, y) (pixel centres, px units): smooth
    normals -> Lambert light -> R[0..4] via `cuts`. clean=True removes single-pixel tone islands (no speckle).
    Uses only the ramp's colours. Returns {pixel: ramp index}."""
    lx, ly, lz = light
    idx = {}
    for (x, y) in mask:
        px, py = x + .5, y + .5
        gx = (height(px + 1, py) - height(px - 1, py)) / 2
        gy = (height(px, py + 1) - height(px, py - 1)) / 2
        lam = (-gx * lx - gy * ly + lz) / math.sqrt(gx * gx + gy * gy + 1)
        idx[(x, y)] = sum(lam > t for t in cuts)
    if clean:
        for p, v in list(idx.items()):
            nb = [idx.get((p[0] + dx, p[1] + dy)) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))]
            nb = [n for n in nb if n is not None]
            if len(nb) >= 3 and v not in nb:
                idx[p] = max(set(nb), key=nb.count)
    for p, v in idx.items():
        c.set(p[0], p[1], R[v])
    return idx


def despeck(c, keep=None):
    """Drop isolated pixels (no 4-neighbour drawn) -- stray specks from masks/strands."""
    for y in range(c.h):
        for x in range(c.w):
            if c.px[y][x] is not None and (keep is None or c.px[y][x] not in keep):
                if all(c.get(x + dx, y + dy) is None for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                    c.px[y][x] = None
