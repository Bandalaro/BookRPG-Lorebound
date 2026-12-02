"""Genres 6-10: cyber world, crime, detective, mafia, mystery.

HD art 2 (2026-11-20): every frame is drawn on the 128x128 canvas. Pose offsets (dx, dy, head_dy, ...) are still
authored on the old 32-grid and multiplied by 4 in P() below; every coordinate written here (item `at` points,
props, effects) is native 128-space. The prop helpers here (holo panel, bills, smoke wisps, flames, dark eyes)
are shared with quits_<world>.py of these five worlds.
"""
import math
from lib import Canvas, ramp, mix, mask_ellipse, mask_poly, mask_capsule, form, lock, relief, gauss
from rig import Rig, arm_pts, OUT, sball, LASH, WHITE, PUPIL
from closeup import closeup
from specs import SPECS
from genres_a import F
import fx


def P(**kw):
    """Pose dict; offsets authored on the old 32-grid -> x4 in 128-space."""
    for k in ('dx', 'dy', 'head_dy', 'cape_sway', 'hair_sway'):
        if k in kw:
            kw[k] *= 4
    return kw


def hand(pose, side='R'):
    """Where the rig puts a hand for an arm pose (128-space)."""
    return arm_pts(pose, side)[2]


def prop(c, draw):
    """Draw a prop on its own layer, give it the rig's selective outline, lay it over c."""
    L = Canvas(c.w, c.h)
    draw(L)
    c.paste(L.outline(OUT))
    return c


def fit(canvases, n):
    """Palette budget: map every pixel of these canvases onto one shared <= n colour palette (median cut, no
    dither, deterministic). A world's 4 menu animations take 110, its quits_<world>.py 140 -> the baked sprite
    document stays <= 250 colours (pxb/1: index 255 = transparent)."""
    from PIL import Image
    cvs = list({id(cv): cv for cv in canvases}.values())               # a canvas reused by two frames maps once
    cnt = {}
    for cv in cvs:
        for row in cv.px:
            for p in row:
                if p is not None:
                    cnt[p] = cnt.get(p, 0) + 1
    if len(cnt) <= n:
        return
    cols = sorted(cnt)
    data = [c for c in cols for _ in range(1 + int(math.sqrt(cnt[c])))]   # weight: sqrt(frequency)
    strip = Image.new('RGB', (len(data), 1))
    strip.putdata(data)
    q = strip.quantize(colors=n, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    pal = q.getpalette()
    one = Image.new('RGB', (len(cols), 1)); one.putdata(cols)
    idx = list(one.quantize(palette=q, dither=Image.Dither.NONE).getdata())
    lut = {c: tuple(pal[3 * i:3 * i + 3]) for c, i in zip(cols, idx)}
    for cv in cvs:
        cv.px = [[lut[p] if p is not None else None for p in row] for row in cv.px]


def fit_anims(A, n=110):
    fit([f['cv'] for fr in A.values() for f in fr], n)


def fit_items(items, n=140):
    fit([f['cv'] for it in items for f in it['frames']], n)
    return items


GLASS_LT, GLASS_DK = (226, 238, 250), (40, 46, 62)


def glass_hit(c, x, y, seed=0, rays=5, length=30):
    """A bullet hit on the screen glass: a few long, gently bending cracks radiating from the hole, each a
    light line with a dark edge on its lower-right side, one fork per ray, a couple of web arcs, a clean hole.
    No stray dots (replaces fx.bullet_hole in this lane)."""
    import random
    rnd = random.Random(seed * 31 + 7)

    def seg(px, py, a, n):
        for i in range(n):
            px, py = px + math.cos(a), py + math.sin(a)
            nx, ny = -math.sin(a), math.cos(a)
            if nx + ny < 0:
                nx, ny = -nx, -ny                       # the dark edge sits on the side away from the light
            c.set(px + nx, py + ny, GLASS_DK)
            c.set(px, py, GLASS_LT)
        return px, py, a
    ends = []
    for k in range(rays):
        a = 2 * math.pi * k / rays + rnd.uniform(-.35, .35)
        n = int(length * rnd.uniform(.55, 1.0))
        mx, my, ma = seg(x + math.cos(a) * 3, y + math.sin(a) * 3, a, int(n * .45))
        seg(mx, my, ma + rnd.uniform(-.3, .3), n - int(n * .45))                 # one bend
        if k % 2 == 0:
            seg(mx, my, ma + rnd.choice((-1, 1)) * rnd.uniform(.5, .7), int(n * .25))   # one fork
        ends.append(a)
    for k in (0,):                                                                 # one web arc
        a0, a1 = ends[k], ends[(k + 1) % rays] + (2 * math.pi if k + 1 == rays else 0)
        r = 7 + k
        for i in range(int((a1 - a0) * r) + 1):
            a = a0 + (a1 - a0) * i / max(1, (a1 - a0) * r)
            c.set(x + math.cos(a) * r, y + math.sin(a) * r, GLASS_LT)
            c.set(x + math.cos(a) * (r + 1), y + math.sin(a) * (r + 1), GLASS_DK)
    for (xx, yy) in mask_ellipse(x + .5, y + .5, 3.6, 3.6):                      # crushed ring + hole
        c.set(xx, yy, (200, 212, 228) if (xx - x) + (yy - y) > 2 else (24, 20, 30))
    for (xx, yy) in mask_ellipse(x + .5, y + .5, 2.2, 2.2):
        c.set(xx, yy, (2, 2, 6))


# ------------------------------------------------------------------ sculpted close-ups (hands, gloves)
def cap_h(x0, y0, x1, y1, r0, r1=None, z=0.0):
    """Analytic height of a tapered cylinder (x0,y0)->(x1,y1): z + round profile, falling off outside."""
    r1 = r0 if r1 is None else r1
    vx, vy = x1 - x0, y1 - y0
    L2 = vx * vx + vy * vy or 1e-9

    def h(px, py):
        t = max(0.0, min(1.0, ((px - x0) * vx + (py - y0) * vy) / L2))
        d = math.hypot(px - x0 - vx * t, py - y0 - vy * t)
        r = r0 + (r1 - r0) * t
        return z + math.sqrt(r * r - d * d) if d < r else z - (d - r) * 1.5
    return h


def chain(pts, radii, z=0.0):
    """A jointed limb (finger): consecutive tapered capsules -> list of (mask, height) parts."""
    out = []
    for (a, b), r0, r1 in zip(zip(pts, pts[1:]), radii, radii[1:]):
        out.append((mask_capsule(a[0], a[1], b[0], b[1], r0, r1), cap_h(a[0], a[1], b[0], b[1], r0, r1, z)))
    return out


def tube(x0, y0, x1, y1, r0, r1):
    """Cut tube (sleeve / cuff) from an open end at (x0,y0): mask + per-pixel (s along, a = -1..1 across, r)."""
    vx, vy = x1 - x0, y1 - y0
    ln = math.hypot(vx, vy); ux, uy = vx / ln, vy / ln
    geo = {}
    for (x, y) in mask_capsule(x0, y0, x1, y1, r0, r1):
        px, py = x + .5 - x0, y + .5 - y0
        s = px * ux + py * uy
        if s < 0:
            continue
        r = r0 + (r1 - r0) * min(1, s / ln)
        geo[(x, y)] = (s, max(-1, min(1, (px * -uy + py * ux) / r)), r)
    return geo


def sculpt(L, groups, R, bumps=(), cuts=(-.2, .3, .74, 1.5), seam=None, k=1.6, ramps=None):
    """Shade overlapping volumes as one sculpted surface. groups: list (back to front) of lists of
    (mask, height) parts; inside a group the heights blend with a smooth max (k), so knuckles/finger roots
    merge softly, and a later group covers an earlier one with a 1px `seam` contact line (fingers read apart).
    bumps: (cx, cy, sx, sy, amp) gaussians (knuckles, tendons; amp < 0 = creases). Only R's colours.
    ramps: optional ramp per group (seam='auto' = that group's darkest tone).
    Returns {pixel: group index} so callers can add details per volume."""
    own = {}
    for gi, g in enumerate(groups):
        for m, _ in g:
            for p in m:
                own[p] = gi
    bump = lambda x, y: sum(a * gauss(x, y, cx, cy, sx, sy) for cx, cy, sx, sy, a in bumps)
    for gi, g in enumerate(groups):
        hs = [h for _, h in g]

        def H(x, y, hs=hs):
            m = max(h(x, y) for h in hs)
            return m + k * math.log(sum(math.exp((h(x, y) - m) / k) for h in hs)) + bump(x, y)
        relief(L, {p for p, o in own.items() if o == gi}, ramps[gi] if ramps else R, H, cuts=cuts)
    if seam is not None:
        for (x, y), o in own.items():
            if any(own.get((x + dx, y + dy), -1) > o for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                L.set(x, y, (ramps[o] if ramps else R)[0] if seam == 'auto' else seam)
    return own


CY = ramp('#00f0ff')
PK = ramp('#ff2fa0')
FLAME = [(214, 70, 30), (250, 130, 40), (255, 190, 70), (255, 236, 150), (255, 252, 226)]
SMOKE = [(92, 90, 104), (124, 122, 136), (158, 156, 168), (194, 192, 202), (222, 220, 228)]
MINT = ramp('#7affc8')


# ------------------------------------------------------------------ shared props
def holo(c, x0, y0, w, h, t=0, prog=None, beam=None, chart=True):
    """Holo-panel: scanlined glass, header strip with a status light, rows of code glyphs, a bar chart or a
    loading bar (prog 0..1), bright corner brackets, and an optional fan of light from the fingertips `beam`."""
    L = Canvas(c.w, c.h)
    if beam:
        bx, by = beam
        for k in range(9):
            tx = x0 + 2 + (w - 4) * k / 8
            L.line(bx, by, tx, y0 + h, (0, 150, 176) if k in (0, 8) else (0, 84, 104))
    for y in range(y0, y0 + h):
        for x in range(x0, x0 + w):
            L.set(x, y, (10, 64, 86) if (y - y0) % 3 == 0 else (6, 44, 62))
    L.rect(x0 + 1, y0 + 1, x0 + w - 2, y0 + 6, (0, 104, 132))
    for k in range(max(0, min(5, (w - 12) // 4))):
        fx.glyph(L, x0 + 3 + k * 4, y0 + 1, k * 3 + 1, CY[4])
    L.rect(x0 + w - 6, y0 + 2, x0 + w - 4, y0 + 4, PK[3]); L.set(x0 + w - 6, y0 + 2, PK[4])
    bottom = y0 + h - (11 if (chart and h >= 22) or prog is not None else 3)
    for r in range(y0 + 9, bottom - 4, 7):
        for k in range((w - 6) // 4):
            if (k * 5 + r + t * 3) % 7 < 5:
                fx.glyph(L, x0 + 3 + k * 4, r, k + r + t, CY[3] if k % 3 else CY[2])
    if prog is not None:
        y = y0 + h - 8
        L.rect(x0 + 3, y, x0 + w - 4, y + 4, (2, 22, 32))
        L.rect(x0 + 3, y, x0 + w - 4, y, CY[2]); L.rect(x0 + 3, y + 4, x0 + w - 4, y + 4, CY[1])
        fill = int((w - 8) * prog)
        if fill > 0:
            L.rect(x0 + 5, y + 1, x0 + 4 + fill, y + 3, PK[2]); L.rect(x0 + 5, y + 1, x0 + 4 + fill, y + 1, PK[4])
            L.set(x0 + 4 + fill, y + 2, (255, 255, 255))
    elif chart and h >= 22:
        for k in range((w - 8) // 3):
            bh = 2 + (k * 5 + t * 2) % 6
            L.rect(x0 + 4 + k * 3, y0 + h - 3 - bh, x0 + 5 + k * 3, y0 + h - 3, PK[3] if k % 4 == 1 else CY[2])
            L.set(x0 + 4 + k * 3, y0 + h - 3 - bh, CY[4] if k % 4 != 1 else PK[4])
    for x in range(x0, x0 + w):
        L.set(x, y0, CY[3]); L.set(x, y0 + h - 1, CY[2])
    for y in range(y0, y0 + h):
        L.set(x0, y, CY[3]); L.set(x0 + w - 1, y, CY[2])
    for (cx, cy, sx, sy) in ((x0 - 2, y0 - 2, 1, 1), (x0 + w + 1, y0 - 2, -1, 1), (x0 - 2, y0 + h + 1, 1, -1), (x0 + w + 1, y0 + h + 1, -1, -1)):
        for k in range(5):
            L.set(cx + sx * k, cy, CY[4]); L.set(cx, cy + sy * k, CY[4])
    c.paste(L)
    return c


def bill(L, cx, cy, ang=0, flip=False):
    """A banknote 20x10 centred at (cx, cy), turned by ang degrees; flip shows the paler back."""
    a = math.radians(ang)
    ux, uy, vx, vy = math.cos(a), math.sin(a), -math.sin(a), math.cos(a)
    pt = lambda s, t: (cx + ux * s + vx * t, cy + uy * s + vy * t)
    g = ramp('#7ab866') if not flip else ramp('#a6cc8e')
    m = mask_poly([pt(-10, -5), pt(10, -5), pt(10, 5), pt(-10, 5)])
    for (x, y) in m:
        s = (x + .5 - cx) * ux + (y + .5 - cy) * uy
        t = (x + .5 - cx) * vx + (y + .5 - cy) * vy
        col = g[2]
        if abs(s) > 8.2 or abs(t) > 3.4:
            col = g[3] if t < 0 or s < 0 else g[1]                     # printed border, lit top / left
        elif (s / 3.4) ** 2 + (t / 2.8) ** 2 <= 1:
            col = g[1] if not flip else g[3]                           # portrait oval
            if (s / 2) ** 2 + ((t + .6) / 1.5) ** 2 <= 1 and not flip:
                col = g[0]
        elif abs(s) > 6 and abs(t) < 2:
            col = g[3]                                                  # corner numerals
        L.set(x, y, col)


def flutter(c, seed=0, n=4, t=0):
    """Banknotes tumbling down (seeded layout, like fx.particles): each one turns as it falls and sways."""
    import random
    rnd = random.Random(seed)

    def d(L):
        for i in range(n):
            x = rnd.randint(4, 120); y0 = rnd.randint(0, 127); a0 = rnd.randint(0, 180)
            y = (y0 + t * 9) % 136 - 6
            bill(L, x + math.sin(t * .9 + i) * 5, y, a0 + t * (40 + i * 13), flip=(t + i) % 3 == 0)
    return prop(c, d)


PARCH = [(150, 128, 96), (196, 176, 138), (226, 210, 176), (242, 232, 206), (252, 246, 228)]


def page(L, cx, cy, ang=0, curl=0.0):
    """A loose parchment page 12x15 turned by ang degrees, ink lines, folded lower corner; curl 0..1 bends it
    (the lit half narrows)."""
    a = math.radians(ang)
    ux, uy, vx, vy = math.cos(a), math.sin(a), -math.sin(a), math.cos(a)
    pt = lambda s, t: (cx + ux * s + vx * t, cy + uy * s + vy * t)
    w = 6 * (1 - .4 * curl)
    for (x, y) in mask_poly([pt(-w, -7.5), pt(w, -7.5), pt(w, 4), pt(w - 3.5, 7.5), pt(-w, 7.5)]):
        s = (x + .5 - cx) * ux + (y + .5 - cy) * uy
        t = (x + .5 - cx) * vx + (y + .5 - cy) * vy
        col = PARCH[3] if s < w * (.2 - curl * .6) else PARCH[2]
        if s > w - 1.2 or t > 6.4:
            col = PARCH[1]
        elif abs(s) < w - 1.6 and -5.5 < t < 4 and int(t + 7.5) % 3 == 0 and (s + 7 * curl) % 9 < 7:
            col = (120, 108, 120)                                       # lines of faded ink
        if s > w - 3.5 and t > 4 - (s - w + 3.5) and s + t > w + 3:
            col = PARCH[1]
        L.set(x, y, col)
    for (x, y) in mask_poly([pt(w - 3.5, 7.5), pt(w, 4), pt(w - 3.5, 4)]):
        L.set(x, y, PARCH[4])                                           # the dog-ear folded over


def pages(c, seed=0, n=4, t=0, up=True):
    """Loose pages drifting (upward by default), turning slowly as they go."""
    import random
    rnd = random.Random(seed)

    def d(L):
        for i in range(n):
            x = rnd.randint(4, 124); y0 = rnd.randint(0, 127); a0 = rnd.randint(-40, 40)
            y = (y0 + (-1 if up else 1) * t * 8) % 140 - 8
            ph = t * .7 + i
            page(L, x + math.sin(ph) * 6, y, a0 + math.sin(ph) * 30, abs(math.sin(ph * 1.3)))
    return prop(c, d)


def gunfire(c, x, y, k=0):
    """Tommy-gun muzzle blast pointing right from (x, y): white core, flame tongue, star spikes, brass flying."""
    lock(c, (x, y), (x + 9, y - (k % 2)), (x + 20 + 3 * (k % 2), y), 11, 1, FLAME[1:] + [(255, 255, 255)], tipdark=False)
    lock(c, (x + 1, y), (x + 6, y), (x + 12, y), 5, 1, [FLAME[3], FLAME[4], (255, 255, 255), (255, 255, 255), (255, 255, 255)], tipdark=False)
    for sgn in (-1, 1):
        lock(c, (x + 5, y), (x + 8, y + sgn * 4), (x + 11, y + sgn * (9 - 2 * (k % 2))), 3, .5, FLAME[1:] + [(255, 255, 255)], tipdark=False)
    br = ramp('#e0b040')
    for j in range(2):                                                  # spent casings kicked up out of the receiver
        ex, ey = x - 26 + j * 5 + k * 2, y - 8 - j * 6 - k * 3
        c.rect(ex, ey, ex + 2, ey + 1, br[3]); c.set(ex + 2, ey + 1, br[1])


def cash_stack(L, cx, cy, n=4, band=True):
    """Banded stack of notes seen from slightly above; (cx, cy) = top centre."""
    g = ramp('#7ab866')
    bot = cy + 5 + n
    for y in range(cy + 5, bot + 1):                                    # the paper edges of the stack: pale, fine lines
        for x in range(cx - 10, cx + 11):
            L.set(x, y, (196, 214, 176) if (y - cy) % 2 else g[2])
        L.set(cx + 10, y, g[0]); L.set(cx - 10, y, g[3])
    L.line(cx - 10, bot, cx + 10, bot, g[0])
    bill(L, cx, cy, 0)
    if band:
        b = ramp('#e8d8a8')
        L.rect(cx - 2, cy - 5, cx + 2, bot, b[2])
        L.line(cx - 2, cy - 5, cx - 2, bot, b[4]); L.line(cx + 2, cy - 5, cx + 2, bot, b[0])
        L.line(cx - 2, cy + 5, cx + 2, cy + 5, b[0])


def wisp(c, x, y, t=0, n=34, seed=0, lean=1.0):
    """Curling smoke ribbon rising from (x, y): thin at the source, widening and breaking into soft puffs."""
    for s in range(n):
        f = s / max(1, n - 1)
        yy = y - s * 1.3
        xx = x + math.sin(s * .19 - t * .9 + seed) * (1 + s * .14) + s * .12 * lean
        r = .7 + f * 3.2
        if f > .55 and (s + seed + t) % 9 in (0, 1, 2):
            continue                                                    # the column tears apart near the top
        tone = 3 if f < .3 else (2 if f < .7 else 1)
        for (px, py) in mask_ellipse(xx, yy, r, r * .9):
            if c.get(px, py) is None or c.get(px, py) in SMOKE:
                lit = (px + .5 - xx) + (py + .5 - yy) < -r * .4
                c.set(px, py, SMOKE[min(4, tone + 1)] if lit else SMOKE[tone])


def flame(c, x, y, s=1.0, k=0):
    """Small licking flame whose base is at (x, y), height ~11*s; k = flicker phase."""
    sw = (k % 3 - 1) * 1.2 * s
    lock(c, (x, y), (x - 2 * s + sw, y - 6 * s), (x + sw * 1.4, y - 12 * s), 6 * s, .6, FLAME[:2] + FLAME[1:4], tipdark=False)
    lock(c, (x, y - 1), (x - 1 * s + sw * .5, y - 4 * s), (x + sw * .8, y - 8 * s), 3.2 * s, .5, FLAME[2:5] + [(255, 255, 255)] * 2, tipdark=False)
    c.rect(x - 1, y - 1, x, y, (120, 150, 255))                         # blue root


def zippo(L, x, y, open_=True):
    """Brushed-chrome lighter, body top-left at (x, y), 8x11; open lid tipped back to the right."""
    m = ramp('#a8b0c0')
    form(L, {(i, j) for i in range(x, x + 8) for j in range(y, y + 11)}, m, 3, cuts=(-.3, .25, .75, .95))
    L.line(x, y + 3, x + 7, y + 3, m[0]); L.line(x + 1, y + 1, x + 1, y + 9, m[4])
    if open_:
        L.poly([(x + 7, y - 1), (x + 12, y - 6), (x + 13, y - 5), (x + 8, y + 1)], m[1])
        L.line(x + 8, y - 1, x + 12, y - 5, m[3])
        L.rect(x + 2, y - 3, x + 5, y - 1, m[1]); L.set(x + 3, y - 2, (40, 40, 50)); L.set(x + 4, y - 3, (40, 40, 50))


def dark_eyes(c, cx, cy, sep, s=1.0, k=1.0, slant=0):
    """Two glowing almond eyes in the dark: white-mint core, mint body, deep teal fringe; k dims them."""
    for side in (-1, 1):
        ex = cx + side * sep / 2
        rx, ry = 4.6 * s, 2.2 * s
        for (x, y) in mask_ellipse(ex, cy, rx + 2.4, ry + 2.4):
            if c.get(x, y) is None:
                c.set(x, y, mix((4, 10, 12), (20, 70, 58), k))
        for (x, y) in mask_ellipse(ex, cy, rx + 1.2, ry + 1.2):
            c.set(x, y, mix((4, 10, 12), (40, 140, 110), k))
        for (x, y) in mask_ellipse(ex, cy, rx, ry):
            if slant and (y + .5 - cy) * 1.0 < -side * slant * (x + .5 - ex) / rx * ry - ry * .2:
                continue                                                # menacing lid cut toward the nose
            d = ((x + .5 - ex) / rx) ** 2 + ((y + .5 - cy) / ry) ** 2
            c.set(x, y, mix((10, 30, 26), (220, 255, 240) if d < .25 else MINT[3], k))
        c.set(ex - rx * .4, cy - ry * .3, mix((10, 30, 26), (255, 255, 255), k))


# =============================================================== CYBER WORLD
def cyber_world():
    R = Rig(SPECS['cyber_world'])
    A = {}
    tip = lambda pose: (hand(pose)[0], hand(pose)[1] - 5)
    fr = []
    c = R.draw(P(arms=('hip', 'down'))); fx.particles(c, 'rain', 1, 6, 0)
    fr.append(F(c, 400))
    c = R.draw(P(arms=('hip', 'out'), expr='smirk')); holo(c, 98, 40, 16, 12, 0, beam=tip('out'), chart=False)
    fx.particles(c, 'rain', 1, 6, 1)
    fr.append(F(c, 180, say='Jacking in...'))
    c = R.draw(P(arms=('hip', 'out_up'), expr='smirk')); holo(c, 92, 14, 28, 22, 1, beam=tip('out_up'))
    fx.particles(c, 'rain', 1, 6, 2)
    fr.append(F(c, 180))
    for i in range(3):
        c = Canvas(); fx.particles(c, 'code', 4, 12, i)
        c.paste(R.draw(P(arms=('hip', 'out_up'), expr='neutral', glow='#00f0ff')))
        holo(c, 88, 8, 36, 28, 2 + i, beam=tip('out_up'))
        if i == 1:
            c = fx.glitch(c, i, 12, 5)
        fr.append(F(c, 140, ['glitch'] if i == 1 else None))
    c = R.draw(P(arms=('point', 'hip'), expr='grin', glow='#00f0ff')); fx.aura(c, '#00f0ff', 4)
    fr.append(F(c, 120, ['flash']))
    c = R.draw(P(arms=('point', 'hip'), expr='grin', glow='#00f0ff')); fx.particles(c, 'rain', 1, 6, 4)
    fr.append(F(c, 220))
    c = R.draw(P(arms=('hip', 'hip'), expr='grin')); fx.particles(c, 'rain', 1, 6, 5)
    fr.append(F(c, 700, say='Connection established. Welcome to the Grid, choom.'))
    A['new_game'] = fr

    fr = []
    for i in range(7):
        c = R.draw(P(arms=('hip', 'out_up'), expr='neutral' if i < 6 else 'smirk'))
        holo(c, 86, 12, 36, 26, i, prog=i / 6, beam=tip('out_up'))
        fx.particles(c, 'rain', 2, 6, i)
        fr.append(F(c, 160, say='Decrypting save shard...' if i == 0 else None))
    c = R.draw(P(arms=('hip', 'out_up'), expr='grin', glow='#00f0ff'))
    holo(c, 86, 12, 36, 26, 7, prog=1, beam=tip('out_up'))
    fr.append(F(fx.glitch(c, 7, 8, 3), 600, ['glitch'], say='Memory restored. Ghost still in the shell.'))
    A['load_game'] = fr

    fr = []
    for i in range(6):
        up = i % 3 == 0
        pose = 'out_up' if up else 'out'
        c = R.draw(P(arms=('hip', pose), expr=('neutral', 'neutral', 'closed', 'smirk', 'neutral', 'neutral')[i]))
        if up:
            holo(c, 94, 16, 24, 20, i, beam=tip(pose))
        else:
            holo(c, 96, 32, 22, 18, i, beam=tip(pose), chart=False)
        fx.particles(c, 'rain', 5, 6, i)
        if i == 4:
            c = fx.glitch(c, i, 8, 2)
        fr.append(F(c, 350 if i != 2 else 130))
    A['settings'] = fr

    fr = []
    c = R.draw(P(arms=('hip', 'down'), expr='shock'))
    fr.append(F(c, 500, say='Disconnecting? Cute.'))
    c = R.draw(P(arms=('hip', 'forward'), expr='grin', glow='#ff2fa0')); fx.aura(c, '#ff2fa0', 4)
    fr.append(F(c, 500, say='Your firewall is made of tissue paper, by the way.'))
    for i in range(3):
        c = Canvas(); fx.particles(c, 'code', 8 + i, 18, i)
        c.paste(R.draw(P(arms=('forward', 'forward'), expr='menace', glow='#ff2fa0', dy=0)))
        fr.append(F(fx.glitch(c, 20 + i, 20, 8), 110, ['glitch']))
    cu = Canvas(); fx.particles(cu, 'code', 30, 20, 0); cu.paste(closeup(R, 'menace', '#00f0ff'))
    fr.append(F(cu, 900, ['shake', 'glitch'], say='I\'m in your terminal now. Nice $HOME directory.'))
    c = fx.glitch(cu, 31, 24, 12); fx.noise(c, .1, 4, '#00f0ff')
    fr.append(F(c, 1000, ['glitch', 'invert', 'static'], say='rm -rf ~/ ...relax. Just kidding. This time.'))
    A['quit'] = fr
    fit_anims(A)
    return dict(
        id='cyber_world', title='CYBER WORLD', character=SPECS['cyber_world']['name'],
        scene=('A rain-slick rooftop in Neo-Kowloon 2099. Holo-billboards flicker in pink and cyan, drones streak past, '
               'and a waterfall of green code pours down the skyscraper behind. Black, magenta, electric cyan.'),
        sprite_desc=('NYX-07 - netrunner with an undercut and neon-pink hair edge, cyan cyber-eyes, chrome cybernetic '
                     'right arm with glowing joints, black techwear jacket with neon piping.'),
        actions={
            'new_game': 'Flicks open a holo-panel with the chrome arm, code rain floods the background, her eyes light cyan and she points at you - connection established.',
            'load_game': 'A holo-panel loading bar fills pink pixel by pixel; she grins as the save shard decrypts with a glitch.',
            'settings': 'Idle loop: swiping and tapping a small holo-panel, neon flicker, occasional glitch.',
            'quit': 'Reaches through the screen with the cyber arm, glitches into your terminal, and a code-rain close-up threatens your home directory.',
        },
        anims=A,
        dialogue=dict(
            new_game=['Jacking in...', 'Connection established. Welcome to the Grid, choom.'],
            load_game=['Decrypting save shard...', 'Memory restored. Ghost still in the shell.'],
            settings=dict(
                enter=['Tweaking your config? I already did. You\'re welcome.', 'Settings menu. Basically my living room.'],
                volume_up=['Crank it. Let the synthwave bleed.'],
                volume_down=['Stealth mode. ICE can\'t hear us now.'],
                difficulty=['Hard mode = more black ICE. Delicious.', 'Easy? I\'ll overclock you later.'],
                controls=['Rebinding keys? Your keyboard is running a 2019 driver, btw.'],
                text_speed=['Text at 9600 baud? Let\'s go faster.'],
                idle=['*taps holo-panel*', 'Your CPU is at 34%. Bored?', 'Nice wallpaper. Saw it through your desktop.'],
                back=['Re-routing to main.'],
            ),
            quit=['Disconnecting? Cute.', 'Your firewall is made of tissue paper, by the way.',
                  'I\'m in your terminal now. Nice $HOME directory.', 'rm -rf ~/ ...relax. Just kidding. This time.'],
        ))


# =============================================================== CRIME
def crowbar_swing(c, t=1.0):
    """Full-frame red crowbar slicing down across the close-up, with a pale motion smear behind it."""
    r = ramp('#c03a2a')
    for k in range(1, 4):                                               # smear arcs trailing up-right
        a0 = -10 - k * 8
        for s in range(0, 120, 2):
            ang = math.radians(a0 + s * .2)
            x = 132 - s * .55 + k * 6; y = -6 + s * .8 - k * 5
            c.set(x, y, mix((255, 240, 230), (180, 140, 150), k / 4))
            if k == 1:
                c.set(x + 1, y, (255, 250, 245))
    form(c, mask_capsule(126, -6, 72, 84, 4.2), r, 4.5, cuts=(-.2, .3, .72, .93))
    c.line(118, 2, 82, 62, r[4])
    m = mask_capsule(72, 84, 64, 92, 4.4, 3.4) | mask_capsule(64, 92, 54, 90, 3.4, 2.2)   # the hooked claw
    form(c, m, r, 3.5, cuts=(-.2, .3, .72, .93))
    c.line(52, 88, 55, 92, r[0]); c.line(53, 91, 56, 89, (40, 10, 10))
    return c


def crime():
    R = Rig(SPECS['crime'])
    A = {}
    bar = lambda ang=80, hand='R': dict(kind='crowbar', hand=hand, angle=ang)
    fr = []
    for i in range(4):
        arm = 'front' if i % 2 else 'chest'
        c = R.draw(P(arms=('front', arm), items=[bar(-15 if i % 2 else -35)], expr='neutral'))
        fx.particles(c, 'rain', 3, 7, i)
        fr.append(F(c, 200, say='Alright. Here\'s the job.' if i == 0 else None))
    c = R.draw(P(arms=('down', 'down'), items=[bar(80)], expr='neutral', dx=-1)); fx.particles(c, 'rain', 3, 7, 4)
    fr.append(F(c, 250))
    c = R.draw(P(arms=('down', 'down'), items=[bar(80)], expr='neutral', dx=1)); fx.particles(c, 'rain', 3, 7, 5)
    fr.append(F(c, 250, say='In, out, nobody gets hurt.'))
    c = R.draw(P(arms=('down', 'up'), items=[bar(-55)], expr='angry', dy=-1)); fx.particles(c, 'rain', 3, 7, 6)
    fr.append(F(c, 120))
    c = R.draw(P(arms=('down', 'up'), items=[bar(-55)], expr='angry')); fx.particles(c, 'rain', 3, 7, 7)
    fr.append(F(c, 700, say='...Mostly nobody.'))
    A['new_game'] = fr

    fr = []
    cx, cy = 63, 80
    sk = R.skin
    for i in range(6):
        c = R.draw(P(arms=('front', 'front'), expr='neutral', head_dy=1))
        flutter(c, 4, 2 + i // 2, i); fx.particles(c, 'rain', 3, 6, i)

        def d(L, i=i):
            cash_stack(L, cx, cy, 4 - i // 3)
            ph = i % 3                                                   # his thumb peels one note off the top: R -> L
            if ph == 1:
                bill(L, cx + 2, cy - 7, -70, flip=True)
            elif ph == 2:
                bill(L, cx - 9, cy - 2, -160)
        prop(c, d)
        for tx, ty in ((cx - 10, cy + 3), (cx + 9 - (i % 3 == 1) * 4, cy + 1)):   # thumbs over the stack
            form(c, mask_capsule(tx, ty + 4, tx + (2 if tx < cx else -2), ty, 2.1), sk, 2.5)
        fr.append(F(c, 180, say='Counting the take from last time...' if i == 0 else None))
    c = R.draw(P(arms=('down', 'up'), items=[bar(-55)], expr='smile'))
    flutter(c, 5, 5, 6)
    fr.append(F(c, 700, say='It\'s all here. Back to work.'))
    A['load_game'] = fr

    fr = []
    for i in range(6):
        c = R.draw(P(arms=('hip', 'up' if i % 2 else 'out_up'), items=[bar(-50 if i % 2 else -40)],
                     expr=('neutral', 'neutral', 'closed', 'neutral', 'angry', 'neutral')[i], dx=0))
        fx.particles(c, 'rain', 6, 7, i)
        fr.append(F(c, 380 if i != 2 else 120))
    A['settings'] = fr

    fr = []
    c = R.draw(P(arms=('hip', 'up'), items=[bar(-50)], expr='neutral'))
    fr.append(F(c, 500, say='Whoa whoa whoa. Where you think you\'re going?'))
    c = R.draw(P(arms=('point', 'up'), items=[bar(-50)], expr='angry', legs='stepR'))
    fr.append(F(c, 600, say='You know the face. You know the crew.'))
    c = R.draw(P(arms=('point', 'out_up'), items=[bar(-80)], expr='angry', legs='stepL', dy=1))
    fr.append(F(c, 500, say='And I know your IP. Real chatty little thing.'))
    cu = closeup(R, 'angry')
    fr.append(F(cu, 600, say='Nobody walks out on a job half done.'))
    fr.append(F(crowbar_swing(cu.copy()), 100))
    c = cu.copy(); fx.crack(c, 70, 66, 21, 9, 72); fx.crack(c, 26, 26, 22, 5, 32)
    fr.append(F(c, 1000, ['flash', 'shake', 'crack'], say='Oops. Your screen slipped.'))
    A['quit'] = fr
    fit_anims(A)
    return dict(
        id='crime', title='CRIME', character=SPECS['crime']['name'],
        scene=('A rain-drowned alley behind a pawn shop at 3 AM. A buzzing red "PAWN" sign half-burnt out, puddles '
               'reflecting police lights two streets away, a getaway van idling. Wet blues, sodium orange, red neon.'),
        sprite_desc=('Vince "Crowbar" Doyle - grey knit beanie, dark bandana mask over the lower face, olive hoodie, '
                     'jeans and worn boots, never without a red crowbar.'),
        actions={
            'new_game': 'Taps the crowbar into his palm while explaining the job, glances left and right, then raises the crowbar - let\'s go.',
            'load_game': 'Counts a stack of cash as bills flutter around him, then shoulders the crowbar, satisfied.',
            'settings': 'Idle loop: crowbar resting on his shoulder, shifting weight, glaring now and then.',
            'quit': 'Steps up pointing at you, gets in your face, and swings the crowbar straight into the screen - it shatters.',
        },
        anims=A,
        dialogue=dict(
            new_game=['Alright. Here\'s the job.', 'In, out, nobody gets hurt.', '...Mostly nobody.'],
            load_game=['Counting the take from last time...', 'It\'s all here. Back to work.'],
            settings=dict(
                enter=['Fiddling with dials? Make it fast, cops do rounds at 3:15.', 'Change what you want. Don\'t touch my cut.'],
                volume_up=['Turn it up, cover the noise of the drill.'],
                volume_down=['Quiet. Good. Walls got ears.'],
                difficulty=['Hard mode means more heat. I like heat.', 'Easy? What, you scared of a little jail time?'],
                controls=['Just make sure "run" is easy to reach.'],
                text_speed=['Talk fast. We don\'t got all night.'],
                idle=['*taps crowbar on palm*', 'You hear sirens? ...Nah.', 'Nice house you got there. Lot of windows.'],
                back=['Back to the job.'],
            ),
            quit=['Whoa whoa whoa. Where you think you\'re going?', 'You know the face. You know the crew.',
                  'And I know your IP. Real chatty little thing.', 'Nobody walks out on a job half done.', 'Oops. Your screen slipped.'],
        ))


# =============================================================== DETECTIVE
def giant_eye(R, look=0.0):
    """The magnifier pressed to the screen: brass rim, glass, one huge watchful eye (look shifts the iris)."""
    big = Canvas()
    form(big, mask_capsule(100, 100, 124, 124, 9, 8), ramp('#5a3a28'), 8)          # walnut handle
    for k in (106, 112, 118):
        big.line(k - 6, k + 6, k + 6, k - 6, ramp('#5a3a28')[0])
    br = ramp('#c89a48')
    ring = mask_ellipse(63.5, 63.5, 58, 58) - mask_ellipse(63.5, 63.5, 49, 49)
    relief(big, ring, br, lambda x, y: 6 * math.sqrt(max(0, 1 - ((math.hypot(x - 63.5, y - 63.5) - 53.5) / 4.6) ** 2)))
    for a in range(0, 360, 30):                                                     # rivets
        x = 63.5 + math.cos(math.radians(a)) * 53.5; y = 63.5 + math.sin(math.radians(a)) * 53.5
        big.set(x, y, br[4]); big.set(x + 1, y + 1, br[0])
    lens = mask_ellipse(63.5, 63.5, 49, 49)
    for (x, y) in lens:
        dd = (x - 63.5) + (y - 63.5)
        big.set(x, y, (164, 214, 234) if dd < -40 else ((140, 196, 222) if dd < 30 else (118, 174, 204)))
    # the eye: skin modelled as a socket (brow ridge, eyeball bulge, lid crease), seen through tinted glass
    gl = (140, 196, 222)
    sk = [mix(s, gl, .22) for s in R.skin]
    skin = {(x, y) for (x, y) in lens if y > 24}
    hgt = lambda x, y: (9 * gauss(x, y, 63.5, 67, 36, 22) + 5 * gauss(x, y, 63.5, 34, 60, 8)
                        - 4 * gauss(x, y, 63.5, 47, 40, 5))
    relief(big, skin, sk, hgt, cuts=(-.25, .3, .72, 1.5))
    brow = ramp(SPECS['detective']['hair'])
    for k in range(9):                                                              # eyebrow: tapered hair strokes
        x0 = 26 + k * 8.5
        y0 = 36 - 6 * math.sin(math.pi * (k + .5) / 9) + (2 if k > 6 else 0)
        lock(big, (x0, y0 + 3), (x0 + 5, y0 - 1), (x0 + 11, y0 + (1 if k < 5 else 3)), 4.2 - k * .25, 1.2, brow, cond=lambda x, y: (x, y) in lens)
    for k in range(56):                                                             # upper lid crease
        x = 36 + k
        u = (x - 63.5) / 28
        big.set(x, 66 - math.sqrt(max(0, 1 - u * u)) * 22, sk[0])
    ew = mask_ellipse(63.5, 66, 30, 15)
    for (x, y) in ew:
        u = (x + .5 - 63.5) / 30
        lid = 66 - math.sqrt(max(0, 1 - u * u)) * 15
        big.set(x, y, (196, 186, 200) if y < lid + 5 or abs(u) > .8 else WHITE)   # lid shadow on the white
    ix = 63.5 + look * 10
    ir = ramp(SPECS['detective']['eye'])
    for (x, y) in mask_ellipse(ix, 65, 13, 13):
        if (x, y) not in ew:
            continue
        a = math.atan2(y + .5 - 65, x + .5 - ix); r = math.hypot(x + .5 - ix, y + .5 - 65) / 13
        col = ir[1] if y < 58 else (ir[3] if r > .55 and y > 69 else ir[2])
        if int((a + 3.2) * 9) % 3 == 0 and .35 < r < .9:
            col = ir[max(0, ir.index(col) - 1)] if col in ir else col          # striations
        if r > .9:
            col = ir[0]
        big.set(x, y, col)
    for (x, y) in mask_ellipse(ix, 65, 5.4, 5.8):
        if (x, y) in ew:
            big.set(x, y, PUPIL)
    big.rect(ix - 7, 58, ix - 4, 61, (255, 255, 255)); big.set(ix + 5, 70, (230, 240, 250))
    for k in range(64):                                                             # heavy upper lid + lashes
        x = 33.5 + k * 60 / 63
        u = (x - 63.5) / 30
        y = 66 - math.sqrt(max(0, 1 - u * u)) * 15
        big.rect(x, y - 2, x, y, LASH)
        big.set(x, y - 3, mix(sk[0], (120, 170, 200), .3))
        if k % 6 == 3 and abs(u) > .3:
            big.line(x, y - 2, x + 3 * u, y - 6, LASH)
    for k in range(60):                                                             # lower lid line
        x = 35 + k * 57 / 59
        u = (x - 63.5) / 30
        big.set(x, 66 + math.sqrt(max(0, 1 - u * u)) * 15, mix(sk[0], (90, 60, 70), .4))
    big.line(30, 24, 44, 12, (236, 250, 255), 3); big.line(38, 28, 46, 20, (206, 236, 248), 2)   # glass glare
    big.line(90, 100, 98, 94, (206, 236, 248), 2)
    return big.outline((16, 10, 24))


def detective():
    R = Rig(SPECS['detective'])
    A = {}
    mag = lambda ang=-60, eye=False, r=2.6: dict(kind='magnifier', hand='R', angle=ang, eye=eye, r=r)
    book = lambda: dict(kind='notebook', hand='L', at=(58.5, 90.5))
    fr = []
    c = R.draw(P(arms=('hip', 'down'), expr='neutral')); fx.particles(c, 'rain', 1, 4, 0)
    fr.append(F(c, 400))
    for i, ang in enumerate((-80, -95, -110, -95, -115, -135)):
        c = R.draw(P(arms=('hip', 'out' if i < 3 else 'up'), items=[mag(ang)], expr='neutral' if i < 5 else 'smirk'))
        fx.particles(c, 'dust', 2, 5, i)
        fr.append(F(c, 160, say='Hmm. Fingerprints. Cigarette ash. A dropped cufflink...' if i == 0 else None))
    c = R.draw(P(arms=('front', 'chest'), items=[book()], expr='smirk'))
    fr.append(F(c, 400, say='A new case lands on my desk.'))
    c = R.draw(P(arms=('hip', 'face'), expr='smirk'))
    fr.append(F(c, 700, say='Let\'s find out who did it.'))
    A['new_game'] = fr

    fr = []
    for i in range(6):
        c = R.draw(P(arms=('front', 'chest'), items=[book()], expr='neutral', head_dy=1))
        ph = i % 3
        if ph:                                                         # a page lifts and turns over the spine
            sx, top, bot = 54, 78, 88                                     # spine of the open notebook
            ex = (64, 46)[ph - 1]; lift = (7, 3)[ph - 1]                   # free edge mid-turn, then flopping left

            def d(L, ex=ex, lift=lift, ph=ph):
                L.poly([(sx, top), (ex, top - lift), (ex, bot - lift), (sx, bot)], PARCH[3] if ph == 1 else PARCH[2])
                L.line(ex, top - lift, ex, bot - lift, PARCH[1] if ph == 1 else PARCH[4])
                for k in range(3):
                    y = top + 2 + k * 3
                    L.line(sx + (2 if ex > sx else -2), y, ex - (3 if ex > sx else -3), y - lift * .8, (120, 116, 140))
            prop(c, d)
        fr.append(F(c, 150, say='Case file... page 47... where were we?' if i == 0 else None))
    c = R.draw(P(arms=('hip', 'point'), expr='smirk'))
    fr.append(F(c, 700, say='Ah. Right. The butler had an alibi. The cat did not.'))
    A['load_game'] = fr

    fr = []
    for i in range(6):
        arms = ('hip', 'face') if i == 4 else ('hip', 'down')
        c = R.draw(P(arms=arms, expr=('neutral', 'neutral', 'closed', 'neutral', 'smirk', 'neutral')[i], head_dy=1 if i == 4 else 0))
        fx.particles(c, 'rain', 5, 4, i)
        fr.append(F(c, 400 if i != 2 else 120))
    A['settings'] = fr

    fr = []
    c = R.draw(P(arms=('hip', 'down'), expr='shock'))
    fr.append(F(c, 500, say='Leaving the scene of a crime?'))
    c = R.draw(P(arms=('hip', 'forward'), items=[mag(-90, True, 3.2)], expr='neutral'))
    fr.append(F(c, 600, say='Hold still. Let me take a closer look at you.'))
    fr.append(F(giant_eye(R, -.4), 450, ['shake'], say='Shifty eyes. Sweaty palms. Hand on the mouse...'))
    fr.append(F(giant_eye(R, .5), 450))
    c = R.draw(P(arms=('front', 'chest'), items=[book()], expr='smirk'))
    fr.append(F(c, 700, say='*scribbles* "Suspect: the one holding the controller."'))
    cu = closeup(R, 'angry')
    fr.append(F(cu, 700, ['dim'], say='Don\'t leave town. I know where your save file lives.'))
    c = cu.copy(); fx.muzzle(c, 106, 106, 1); fx.bullet_hole(c, 90, 38, 3)
    fr.append(F(c, 900, ['flash', 'shake'], say='*click* That was a warning shot.'))
    A['quit'] = fr
    fit_anims(A)
    return dict(
        id='detective', title='DETECTIVE', character=SPECS['detective']['name'],
        scene=('A smoke-filled 1940s detective office. Rain streaks the window, neon from the street bleeds through '
               'the blinds in stripes, a desk lamp lights a cork board of red-string clues. Sepia, amber, deep shadow.'),
        sprite_desc=('Inspector Hale - brown fedora with a black band casting shadow over the eyes, tan trench coat, '
                     'white shirt and maroon tie, magnifying glass in hand, notebook in the coat pocket.'),
        actions={
            'new_game': 'Sweeps the magnifying glass across the scene, lifts it with a smirk, jots in his notebook, and tips his hat.',
            'load_game': 'Flips through his case notebook, finds the page, and points at you - "where were we".',
            'settings': 'Idle loop: hand on hip, rain outside, occasionally touches the brim of his fedora.',
            'quit': 'Puts the magnifier against the screen - a giant eye stares at you - writes YOU down as the suspect, then a close-up warning shot cracks the glass.',
        },
        anims=A,
        dialogue=dict(
            new_game=['Hmm. Fingerprints. Cigarette ash. A dropped cufflink...', 'A new case lands on my desk.', 'Let\'s find out who did it.'],
            load_game=['Case file... page 47... where were we?', 'Ah. Right. The butler had an alibi. The cat did not.'],
            settings=dict(
                enter=['Checking the evidence locker, eh?', 'Go ahead, adjust. Every detail matters.'],
                volume_up=['Louder. I want to hear every lie clearly.'],
                volume_down=['Quieter. Suspects talk more when it\'s quiet.'],
                difficulty=['Hard mode: fewer clues, more liars. My kind of town.', 'Easy mode? Even rookies close cases.'],
                controls=['Rebinding keys... suspicious. What are you hiding?'],
                text_speed=['Read it slow. The truth hides in the details.'],
                idle=['*adjusts fedora*', 'The rain never stops in this city.', 'You\'ve been on this menu 40 seconds. Noted.'],
                back=['Back to the case.'],
            ),
            quit=['Leaving the scene of a crime?', 'Hold still. Let me take a closer look at you.',
                  'Shifty eyes. Sweaty palms. Hand on the mouse...', '*scribbles* "Suspect: the one holding the controller."',
                  'Don\'t leave town. I know where your save file lives.', '*click* That was a warning shot.'],
        ))


# =============================================================== MAFIA
CIGAR_TIP = (81, 50)


def dropped_cigar(c, x=76, y=110, t=0):
    """The lit cigar lying on the floor, ember still glowing, a thin wisp rising."""
    def d(L):
        form(L, mask_capsule(x, y, x + 14, y - 1, 1.8), ramp('#8a5230'), 2)
        L.line(x + 4, y - 2, x + 4, y + 1, (200, 40, 40)); L.line(x + 5, y - 2, x + 5, y + 1, (150, 28, 30))
        L.rect(x + 14, y - 2, x + 16, y, (255, 140, 50)); L.set(x + 15, y - 2, (255, 230, 140)); L.set(x + 16, y - 1, (190, 190, 196))
    prop(c, d)
    wisp(c, x + 16, y - 3, t, 24, 2)


def mafia():
    R = Rig(SPECS['mafia'])
    A = {}
    gun = lambda: dict(kind='tommygun', hand='R', angle=0)
    tx, ty = CIGAR_TIP
    fr = []
    for i, (ex, ms, say) in enumerate((('neutral', 500, None), ('smirk', 400, 'So. You came to see the Don.'))):
        c = R.draw(P(arms=('hip', 'down'), expr=ex, cigar=True)); wisp(c, tx + 2, ty - 3, i, 30 + i * 6)
        fr.append(F(c, ms, say=say))
    c = R.draw(P(arms=('hip', 'forward'), expr='smirk', cigar=True)); wisp(c, tx + 2, ty - 3, 2, 40)
    fr.append(F(c, 600, say='Shake my hand.'))
    c = R.draw(P(arms=('hip', 'forward'), expr='smile', cigar=True)); wisp(c, tx + 2, ty - 3, 3, 40)
    c.rect(tx - 1, ty - 2, tx + 2, ty + 1, (255, 170, 60)); c.rect(tx, ty - 1, tx + 1, ty, (255, 250, 210))   # he draws: ember flares
    fr.append(F(c, 400))
    c = R.draw(P(arms=('chest', 'hip'), expr='smile', cigar=True)); wisp(c, tx + 2, ty - 3, 4, 46)
    fr.append(F(c, 800, say='Welcome to the family. From now on, you owe me a favor.'))
    A['new_game'] = fr

    fr = []
    c = R.draw(P(arms=('hip', 'mouth'), expr='closed'))
    prop(c, lambda L: zippo(L, 76, 54, False))
    fr.append(F(c, 400, say='Ah. You remember the family.'))
    for k in range(2):
        c = R.draw(P(arms=('hip', 'mouth'), expr='closed', cigar=True))
        prop(c, lambda L: zippo(L, 76, 54))
        flame(c, 84, 50, 1.0, k)
        fr.append(F(c, 140))
    for i in range(3):
        c = R.draw(P(arms=('hip', 'down'), expr='smirk', cigar=True)); wisp(c, tx + 2, ty - 3, i, 26 + i * 8)
        fr.append(F(c, 260))
    c = R.draw(P(arms=('hip', 'chest'), expr='smirk', cigar=True)); wisp(c, tx + 2, ty - 3, 3, 50)
    fr.append(F(c, 700, say='Business continues, as always.'))
    A['load_game'] = fr

    fr = []
    for i in range(6):
        c = R.draw(P(arms=('hip', 'chest' if i in (3, 4) else 'down'), expr=('neutral', 'smirk', 'closed', 'neutral', 'neutral', 'smirk')[i], cigar=True))
        wisp(c, tx + 2, ty - 3, i * 1.05, 40)
        fr.append(F(c, 420 if i != 2 else 130))
    A['settings'] = fr

    fr = []
    c = R.draw(P(arms=('hip', 'down'), expr='neutral', cigar=True)); wisp(c, tx + 2, ty - 3, 0, 40)
    fr.append(F(c, 600, say='You\'re leaving? Without saying goodbye?'))
    c = R.draw(P(arms=('hip', 'down'), expr='angry')); dropped_cigar(c)
    fr.append(F(c, 700, say='That\'s... disrespectful.'))
    c = R.draw(P(arms=('front', 'front'), items=[gun()], expr='menace')); dropped_cigar(c, t=1)
    fr.append(F(c, 500, say='In this family, nobody walks out.'))
    holes = ((20, 22), (62, 112), (110, 30))
    mx, my = hand('front')[0] + 36, hand('front')[1] - 2
    for i in range(3):
        c = R.draw(P(arms=('front', 'front'), items=[gun()], expr='menace', dx=(-1) ** i))
        gunfire(c, mx, my, i)
        for k in range(i + 1):
            glass_hit(c, *holes[k], k, length=26)
        fr.append(F(c, 90, ['flash', 'shake']))
    cu = closeup(R, 'menace')
    for k in range(3):
        glass_hit(cu, *holes[k], k, length=30)
    wisp(cu, 100, 120, 0, 40, 1, -1); wisp(cu, 20, 124, 2, 36, 3)
    fr.append(F(cu, 1000, ['crack'], say='Nobody. Capisce?'))
    A['quit'] = fr
    fit_anims(A)
    return dict(
        id='mafia', title='MAFIA', character=SPECS['mafia']['name'],
        scene=('The back room of Trattoria Bellini after closing. One green-shaded lamp swings over a poker table, '
               'cigar smoke curls through the light, a portrait of the old Don watches from the wall. Black, deep red, gold, wood brown.'),
        sprite_desc=('Don Salvatore - slicked-back black hair, scar over the right eye, stubble, pinstripe black suit with '
                     'a red tie and red rose pin, black leather gloves, cigar always lit. Tommy gun under the table.'),
        actions={
            'new_game': 'Puffs his cigar, smirks, and extends a gloved hand for you to shake - welcome to the family.',
            'load_game': 'Lights a fresh cigar with a flick of flame, exhales slow smoke, and nods - business continues.',
            'settings': 'Idle loop: smoking, adjusting his tie, a slow knowing smirk.',
            'quit': 'The cigar drops. He lifts a tommy gun and rakes the screen - bullet holes stay in the glass during the close-up "Capisce?".',
        },
        anims=A,
        dialogue=dict(
            new_game=['So. You came to see the Don.', 'Shake my hand.', 'Welcome to the family. From now on, you owe me a favor.'],
            load_game=['Ah. You remember the family.', 'Business continues, as always.'],
            settings=dict(
                enter=['You want to change things? Ask nicely.', 'Adjust what you like. The family adjusts too.'],
                volume_up=['Louder. Let the whole city hear who\'s in charge.'],
                volume_down=['Quiet. Good. Business is best done quietly.'],
                difficulty=['Hard? I respect that.', 'Easy? Hm. My nephew plays on easy.'],
                controls=['Keys, buttons... in my day we just used our fists.'],
                text_speed=['Don\'t rush the Don.'],
                idle=['*puffs cigar*', 'Nice family you got. Shame if something happened to your save data.', 'You still owe me that favor.'],
                back=['Back to business.'],
            ),
            quit=['You\'re leaving? Without saying goodbye?', 'That\'s... disrespectful.', 'In this family, nobody walks out.', 'Nobody. Capisce?'],
        ))


# =============================================================== MYSTERY
def mystery():
    R = Rig(SPECS['mystery'])
    A = {}
    lan = lambda lit=True: dict(kind='lantern', hand='R', lit=lit)
    lan_hi = lambda: dict(kind='lantern', hand='R')
    book = lambda col='#3a2a5a': dict(kind='book', hand='L', at=(62.5, 90.5), color=col)
    fr = []
    c = R.draw(P(arms=('down', 'down'), items=[lan()], expr='closed')); pages(c, 1, 3, 0)
    fr.append(F(c, 500))
    c = R.draw(P(arms=('down', 'down'), items=[lan()], expr='neutral')); pages(c, 1, 3, 1)
    fr.append(F(c, 300, say='Ah. A new reader.'))
    c = R.draw(P(arms=('front', 'up'), items=[lan_hi(), book()], expr='neutral'))
    pages(c, 1, 5, 2)
    fr.append(F(c, 300))
    for i in range(3):
        c = R.draw(P(arms=('front', 'up'), items=[lan_hi(), book()], expr='grin'))
        fx.aura(c, '#ffcf5a', 3 + (i % 2), i); pages(c, 1, 6 + i * 2, 3 + i)
        fr.append(F(c, 220))
    c = R.draw(P(arms=('down', 'down'), items=[lan()], expr='neutral')); pages(c, 1, 6, 7)
    fr.append(F(c, 700, say='Every story here is unfinished. Yours begins now.'))
    A['new_game'] = fr

    fr = []
    cols = ('#3a2a5a', '#2a4a5a', '#5a2a34', '#2a5a3a', '#4a3a24')
    for i in range(5):
        c = R.draw(P(arms=('front', 'down'), items=[lan(), book(cols[i])], expr='neutral'))
        pages(c, 2, 4 + i, i)
        fr.append(F(c, 200, say='Shelf 9... row 13... volume of you.' if i == 0 else None))
    c = R.draw(P(arms=('front', 'down'), items=[lan(), book()], expr='grin'))
    fx.aura(c, '#7affc8', 4)
    fr.append(F(c, 700, ['flash'], say='Found it. Your bookmark is right where you left it.'))
    A['load_game'] = fr

    fr = []
    for i in range(6):
        sway = (0, 2, 4, 2, 0, -2)[i]
        c = R.draw(P(arms=('down', 'down'), items=[dict(kind='lantern', hand='R', at=(89.5 + sway, 90.5))],
                     expr=('neutral', 'neutral', 'closed', 'neutral', 'neutral', 'grin')[i]))
        pages(c, 8, 3, i)
        fr.append(F(c, 400 if i != 2 else 120))
    A['settings'] = fr

    fr = []
    c = R.draw(P(arms=('down', 'down'), items=[lan()], expr='neutral'))
    fr.append(F(c, 600, say='Closing the book before the last chapter?'))
    c = R.draw(P(arms=('down', 'down'), items=[lan(False)], expr='neutral')); fx.darken(c, .5)
    fr.append(F(c, 600, ['dim'], say='Very well. Let me dim the lights for you.'))
    eyes = Canvas(); dark_eyes(eyes, 63.5, 42, 22, .8, .8)
    fr.append(F(eyes, 900, ['blackout'], say='...'))
    eyes2 = Canvas(); dark_eyes(eyes2, 63.5, 50, 40, 1.5, 1.0, slant=1)
    fr.append(F(eyes2, 600, ['blackout']))
    cu = closeup(R, 'menace', '#7affc8')
    fr.append(F(cu, 900, ['shake'], say='Close the window if you like.'))
    c = cu.copy(); fx.darken(c, .35)
    fr.append(F(c, 1100, ['dim'], say='I\'ll still be there... in the reflection of your black screen.'))
    A['quit'] = fr
    fit_anims(A)
    return dict(
        id='mystery', title='MYSTERY', character=SPECS['mystery']['name'],
        scene=('An endless spiral library lost in fog. Shelves climb into darkness, lanterns float on their own, '
               'loose pages drift upward, and somewhere a clock with no hands ticks. Midnight blue, candle gold, ghost-mint.'),
        sprite_desc=('The Archivist - a tall figure in a deep navy hooded cloak; inside the hood is only darkness and two '
                     'mint-green glowing eyes. Carries a brass lantern and an untitled book. Gold clasp at the collar.'),
        actions={
            'new_game': 'Eyes open in the hood; raises the lantern high (it flares gold) and opens a blank book as pages swirl upward.',
            'load_game': 'Flips through book after book, then the eyes and the grin glow mint - your bookmark is found.',
            'settings': 'Idle loop: lantern swaying gently, pages drifting, a slow blink in the dark.',
            'quit': 'The lantern goes out. Only the eyes remain... closer... then a grinning close-up promises it lives in your black screen\'s reflection.',
        },
        anims=A,
        dialogue=dict(
            new_game=['Ah. A new reader.', 'Every story here is unfinished. Yours begins now.'],
            load_game=['Shelf 9... row 13... volume of you.', 'Found it. Your bookmark is right where you left it.'],
            settings=dict(
                enter=['Rearranging the shelves? Mind the dust.', 'Some settings are better left... unsettled.'],
                volume_up=['Louder. Let the books whisper.'],
                volume_down=['Softer. Listen. Do you hear the pages turning on their own?'],
                difficulty=['Harder riddles, fewer answers. Delightful.', 'Easier? Every mystery still ends the same.'],
                controls=['Change the keys. The doors here open for other reasons.'],
                text_speed=['Read slowly. The words change if you rush.'],
                idle=['*the lantern flickers*', 'There is a book here with your name on it. It\'s not finished.', 'Who is standing behind you in the reflection?'],
                back=['Return to the story.'],
            ),
            quit=['Closing the book before the last chapter?', 'Very well. Let me dim the lights for you.', '...',
                  'Close the window if you like.', 'I\'ll still be there... in the reflection of your black screen.'],
        ))
