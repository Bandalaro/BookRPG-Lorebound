"""Pixel FX layered on top of sprite frames (128x128 since HD art 2; every position / length / radius is in 128-space).

Callers pass coordinates in the canvas's own space (a 64-space value doubles). particles() keeps the old random
layout (the 32-grid positions, now x4). Glows are smooth ring bands (no dither), mist() loops seamlessly.
New helpers: glow(c, cx, cy, r, col) soft radial light, mist(c, t, frames, ...) wrap-around drifting haze.
"""
import math, random
from lib import Canvas, ramp, mix, hexc, lock, form, mask_ellipse, mask_poly


def C(x):
    return hexc(x) if isinstance(x, str) else x


def sparkle(c, x, y, col='#fff6c0', big=False):
    """Four-point star: white core, long tapering rays, short diagonal glints."""
    col = C(col); core = mix(col, (255, 255, 255), 0.6); deep = mix(col, (40, 30, 60), .3)
    L = 10 if big else 6
    c.rect(x - 1, y - 1, x + 1, y + 1, core); c.set(x, y, (255, 255, 255))
    for k in range(2, L + 1):
        f = k / L
        cc = (255, 255, 255) if f < .35 else (core if f < .6 else (col if f < .85 else deep))
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            c.set(x + dx * k, y + dy * k, cc)
            if k <= L // 3:                                    # rays are 3 px thick near the core
                c.set(x + dx * k + dy, y + dy * k + dx, col); c.set(x + dx * k - dy, y + dy * k - dx, col)
    for k in (2, 3) if big else (2,):
        for dx, dy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
            c.set(x + dx * k, y + dy * k, col if k == 2 else deep)


def slash(c, cx, cy, r, a0, a1, col='#9fe8ff', thick=8):
    """Crescent sword trail: white-hot leading edge, colour body, deep tail edge (smooth bands)."""
    col = C(col)
    deep = mix(col, (40, 20, 60), .35)
    n = int(abs(a1 - a0) * r / 20) + 120
    for i in range(n + 1):
        t = i / n
        a = math.radians(a0 + (a1 - a0) * t)
        w = thick * math.sin(math.pi * t)
        for k in range(int(w * 2) + 1):
            rr = r - k * 0.5
            x, y = cx + math.cos(a) * rr, cy + math.sin(a) * rr
            c.set(x, y, (255, 255, 255) if k <= 2 else (mix(col, (255, 255, 255), .45) if k <= 4 else (col if k < w * 1.5 else deep)))


def line_slash(c, x0, y0, x1, y1, col='#ffffff'):
    col = C(col)
    for dy, cc in ((-4, mix(col, (40, 30, 60), .3)), (-3, mix(col, (255, 255, 255), .5)), (-2, mix(col, (255, 255, 255), .5)),
                   (-1, (255, 255, 255)), (0, (255, 255, 255)), (1, (255, 255, 255)), (2, (255, 255, 255)), (3, col), (4, col)):
        c.line(x0, y0 + dy, x1, y1 + dy, cc)


def crack(c, x, y, seed=1, branches=7, length=32, col='#e8f4ff'):
    """Shattered-glass crack: jagged branches with a dark refraction edge and short side forks."""
    rnd = random.Random(seed)
    col = C(col); dark = (120, 140, 160)
    for b in range(branches):
        a = 2 * math.pi * b / branches + rnd.uniform(-.3, .3)
        px, py = x, y
        for step in range(length):
            if step % 2 == 0:
                a += rnd.uniform(-.45, .45)
            nx, ny = px + math.cos(a), py + math.sin(a)
            c.set(nx, ny, col if step % 5 else (255, 255, 255))
            if step < length * .4:                            # the trunk is 2 px wide near the impact
                c.set(nx + math.cos(a + 1.57), ny + math.sin(a + 1.57), col)
            c.set(nx - math.sin(a), ny + math.cos(a), dark) if rnd.random() < .35 else None
            if rnd.random() < .06:
                qa = a + rnd.choice((-1, 1)) * 1.1
                qx, qy = nx, ny
                for _ in range(rnd.randint(4, 10)):
                    qx += math.cos(qa); qy += math.sin(qa)
                    c.set(qx, qy, mix(col, dark, .4))
            px, py = nx, ny
    for (xx, yy) in mask_ellipse(x, y, 3.2, 3.2):
        c.set(xx, yy, (255, 255, 255))
    c.set(x, y, (200, 220, 240))


def glitch(c, seed=1, amt=8, rows=6):
    """Horizontal tear strips shifted by up to amt px, each with a clean chromatic tint (no per-pixel noise)."""
    rnd = random.Random(seed)
    W, H = c.w, c.h
    out = c.copy()
    for _ in range(rows):
        y0 = rnd.randint(0, H // 4 - 2) * 4; hgt = rnd.randint(1, 3) * 4; dx = rnd.randint(-amt, amt)
        for y in range(y0, min(H, y0 + hgt)):
            row = c.px[y]
            new = [None] * W
            for x in range(W):
                sx = x - dx
                if 0 <= sx < W:
                    new[x] = row[sx]
            for x in range(W):
                if new[x] is not None:
                    r, g, b = new[x]
                    new[x] = (min(255, r + 70), g, max(0, b - 30)) if dx > 0 else (r, min(255, g + 30), min(255, b + 80))
            # colour fringes: the strip's leading edge pixels go pure channel
            for x in range(W):
                if new[x] is not None and (x == 0 or new[x - 1] is None):
                    new[x] = (255, 40, 90) if dx > 0 else (40, 220, 255)
            out.px[y] = new
    return out


def noise(c, density=.15, seed=1, col=None):
    """TV static (deliberately grainy)."""
    rnd = random.Random(seed)
    for y in range(c.h):
        for x in range(c.w):
            if rnd.random() < density:
                v = rnd.choice((52, 92, 132, 172, 212, 240))
                c.set(x, y, C(col) if col else (v, v, v + 8 if v < 245 else v))


def darken(c, t=.5, to=(8, 6, 14)):
    c.recolor_if(lambda x, y, p: mix(p, to, t))


def tint(c, col, t=.4):
    col = C(col)
    c.recolor_if(lambda x, y, p: mix(p, col, t))


def fill(c, col, under=True):
    col = C(col)
    for y in range(c.h):
        for x in range(c.w):
            if c.px[y][x] is None or not under:
                c.px[y][x] = col


def _outside_dist(c, dist):
    """Chamfer distance (px) from every empty pixel to the nearest drawn one, up to dist."""
    INF = 1e9
    d = [[0.0 if c.px[y][x] is not None else INF for x in range(c.w)] for y in range(c.h)]
    for passes in ((range(c.h), range(c.w), ((-1, 0, 1), (0, -1, 1), (-1, -1, 1.414), (1, -1, 1.414))),
                   (range(c.h - 1, -1, -1), range(c.w - 1, -1, -1), ((1, 0, 1), (0, 1, 1), (1, 1, 1.414), (-1, 1, 1.414)))):
        ys, xs, nbs = passes
        for y in ys:
            row = d[y]
            for x in xs:
                v = row[x]
                if v == 0:
                    continue
                for dx, dy, w in nbs:
                    xx, yy = x + dx, y + dy
                    if 0 <= xx < c.w and 0 <= yy < c.h and d[yy][xx] + w < v:
                        v = d[yy][xx] + w
                row[x] = v
    return d


def aura(c, col, dist=8, seed=0, dither=True):
    """Glow hugging the silhouette in smooth bands: bright rim, colour body, deep fringe (dither kept for the API,
    no longer used: HD art 2 bans dotty halos)."""
    col = ramp(col) if isinstance(col, str) else col
    d = _outside_dist(c, dist)
    for y in range(c.h):
        for x in range(c.w):
            v = d[y][x]
            if 0 < v <= dist:
                f = v / dist
                c.px[y][x] = col[4] if v <= 1.2 else (col[3] if f <= .4 else (col[2] if f <= .72 else col[1]))


def glow(c, cx, cy, r, col, levels=4, under=True):
    """Soft radial light: concentric bands from white-hot centre to deep edge (ramp tones, no dither).
    under=True only fills empty pixels (light behind the sprite)."""
    R = ramp(col) if isinstance(col, str) else col
    tones = [R[4], R[3], R[2], R[1]][:levels]
    for (x, y) in mask_ellipse(cx, cy, r, r):
        if under and c.get(x, y) is not None:
            continue
        f = math.hypot(x + .5 - cx, y + .5 - cy) / r
        c.set(x, y, tones[min(levels - 1, int(f ** .8 * levels))])


def mist(c, t, frames=16, y0=None, y1=None, col=(200, 206, 220), under=True, seed=3):
    """Low haze built from soft overlapping wisps (lobes with wavy edges) that drift at different speeds.
    Seamless: travelling wisps move a whole number of canvas widths per loop and wrap around x; the others
    sway on a sine of the loop phase -> frame `frames` == frame 0 and the left/right edges meet.
    Density of the overlapping lobes -> 3 tones (thin edge, body, dense core); no full-width bands."""
    W = c.w
    y0 = int(c.h * .62) if y0 is None else y0
    y1 = c.h if y1 is None else y1
    rnd = random.Random(seed)
    ph = 2 * math.pi * (t % frames) / frames
    col = C(col)
    tones = (mix(col, (0, 0, 0), .5), mix(col, (0, 0, 0), .28), col)
    span = y1 - y0
    wisps = []
    for i in range(9):
        v = (1, -1, 2, 0, 0, 1, 0, -1, 0)[i]                     # periods per loop (0 = sway in place)
        wisps.append((rnd.uniform(0, W), y0 + span * rnd.uniform(.3, .95), rnd.uniform(16, 34), span * rnd.uniform(.12, .24),
                      v, rnd.uniform(4, 10), rnd.uniform(0, 6.283), rnd.uniform(4, 7)))
    for y in range(y0 - 4, y1):
        for x in range(W):
            if under and c.get(x, y) is not None:
                continue
            dsum = 0.0
            for cx0, cy, rx, ry, v, amp, p0, wl in wisps:
                cx = cx0 + (v * W * ph / (2 * math.pi) if v else amp * math.sin(ph + p0))
                dx = (x + .5 - cx + W / 2) % W - W / 2                  # wrap: periodic in x
                rye = ry * (1 + .35 * math.sin(2 * math.pi * round(W / (wl * 6)) * (x + .5 - cx) / W + p0))
                q = (dx / rx) ** 2 + ((y + .5 - cy) / rye) ** 2
                if q < 1:
                    dsum += (1 - q) ** 1.5
            if dsum > .14:
                c.set(x, y, tones[0] if dsum < .36 else (tones[1] if dsum < .75 else tones[2]))


GLYPHS = ['111101101101111', '010110010010111', '111001111100111', '111001011001111', '101101111001001',
          '111100111001111', '110001111010100', '011100110100011', '101010111010101', '111010010010110',
          '100111101111001', '010111010101101']


def glyph(c, x, y, k, col):
    """3x5 code glyph number k at top-left (x, y)."""
    g = GLYPHS[k % len(GLYPHS)]
    for j, ch in enumerate(g):
        if ch == '1':
            c.set(x + j % 3, y + j // 3, col)


def particles(c, kind, seed=0, n=8, t=0):
    """Same random layout as the 32-px version (positions x4), drawn with 128-px detail."""
    rnd = random.Random(seed)
    W, H = c.w, c.h
    k = max(1, W // 64)                                        # 2 at 128
    for i in range(n):
        x = rnd.randint(0, 31) * 2 * k
        y0 = rnd.randint(0, 31) * 2 * k
        if kind == 'ember':
            y = (y0 - t * 4 * k) % H; x += int(math.sin(t + i) * 2 * k)
            hot = (255, 230, 120) if i % 2 else (255, 170, 60)
            for (xx, yy) in mask_ellipse(x + 1.5, y + 1.5, 2, 2):
                c.set(xx, yy, hot if (xx - x) + (yy - y) < 2 else ((255, 140, 50) if (xx - x) + (yy - y) < 3 else (230, 100, 40)))
            c.set(x + 1, y + 1, (255, 250, 210))
            c.line(x + 1, y + 4, x + 1 + (i % 3) - 1, y + 7, (150, 50, 30)) if i % 3 == 0 else None
        elif kind == 'petal':
            y = (y0 + t * 4 * k) % H; x = (x + t * 2 * k) % W
            lock(c, (x, y), (x + 3, y - 1), (x + 6, y + 2), 3.6, 1.2, [(200, 90, 130), (220, 100, 140), (240, 120, 160), (255, 170, 200), (255, 220, 235)])
            c.set(x + 1, y, (255, 230, 240))
        elif kind == 'rain':                  # slanted streak, 2-tone gradient, a splash where it lands
            y = (y0 + t * 8 * k) % H
            L = 5 + (i * 3) % 4                                     # 5..8 px
            for j in range(L):
                c.set(x - j * .35, y - j, (200, 222, 252) if j < L * .45 else (120, 146, 196))
            if i % 2 == 0:
                sy = H - 3 - (i % 3) * 3
                ph = (t + i) % 3
                sc = ((210, 228, 255), (150, 176, 220), (110, 132, 180))[ph]
                for ox, oy in ((-2 - ph, 0), (2 + ph, 0), (-1 - ph, -1 - (ph == 1)), (1 + ph, -1 - (ph == 1))):
                    c.set(x + ox, sy + oy, sc)
                c.line(x - 3, sy + 1, x + 3, sy + 1, (90, 110, 150)) if ph == 0 else None
        elif kind == 'leaf':
            y = (y0 + t * 4 * k) % H; x = (x - t * 2 * k) % W
            lock(c, (x, y), (x + 3, y - 2), (x + 7, y + 2), 4, 1, [(60, 100, 60), (70, 120, 70), (110, 170, 90), (160, 210, 120), (200, 235, 160)])
            c.line(x + 1, y + .5, x + 6, y + 1.5, (70, 120, 70))
        elif kind == 'page':
            y = (y0 - t * 4 * k) % H; x = (x + t * 2 * k) % W
            c.rect(x, y, x + 7, y + 5, (230, 222, 200)); c.rect(x, y + 6, x + 7, y + 6, (190, 180, 160)); c.line(x + 7, y, x + 7, y + 6, (200, 190, 170))
            for j in (1, 3):
                c.line(x + 1, y + j, x + 5, y + j, (150, 140, 130))
        elif kind == 'code':                  # glyph stream: white-hot head, 4-step fading green tail
            y = (y0 + t * 6 * k) % H
            tail = ((214, 255, 236), (90, 255, 170), (0, 210, 120), (0, 150, 90), (0, 96, 62))
            for j, col in enumerate(tail):
                glyph(c, x, y - j * 6, i * 7 + j * 3 + (t if j == 0 else 0), col)
        elif kind == 'qi':
            y = (y0 - t * 4 * k) % H
            for (xx, yy) in mask_ellipse(x + 1.5, y + 1.5, 2.2, 2.2):
                c.set(xx, yy, (200, 255, 245) if (xx - x) + (yy - y) < 2 else ((140, 255, 230) if (xx - x) + (yy - y) < 4 else (80, 200, 190)))
        elif kind == 'smoke':
            y = (y0 - t * 2 * k) % H
            for j, (ox, oy, r) in enumerate(((0, 0, 2.6), (3, -2, 2.2), (5, -5, 1.6))):
                for (xx, yy) in mask_ellipse(x + ox + 1, y + oy + 1, r, r * .8):
                    c.set(xx, yy, (180, 180, 190) if yy < y + oy else ((150, 150, 160) if j < 2 else (128, 128, 140)))
        elif kind == 'heart':
            x = rnd.choice((rnd.randint(1, 7), rnd.randint(25, 30))) * 2 * k
            y = (y0 - t * 4 * k) % H
            heart(c, x, y)
        elif kind == 'cash':
            y = (y0 + t * 4 * k) % H
            c.rect(x, y, x + 11, y + 6, (110, 190, 100)); c.rect(x, y, x + 11, y, (170, 230, 150))
            c.ellipse(x + 5.5, y + 3.5, 2, 2, (200, 240, 180)); c.rect(x, y + 6, x + 11, y + 6, (70, 130, 70))
            c.set(x + 1, y + 1, (200, 240, 180)); c.set(x + 10, y + 5, (90, 160, 90))
        elif kind == 'dust':
            y = (y0 + t * 2 * k) % H
            c.rect(x, y, x + 1, y + 1, (180, 170, 150)); c.set(x + 2, y + 2, (140, 132, 120)) if i % 2 else None


def heart(c, x, y, col='#ff5a8a'):
    """Pixel heart ~16x14 with volume and a shine; (x, y) ~ the old 32-px anchor x4 (top-left-ish of the left lobe)."""
    r = ramp(col)
    cx = x + 4
    m = mask_ellipse(cx - 3.6, y + 4, 4.4, 4.2) | mask_ellipse(cx + 4.6, y + 4, 4.4, 4.2) | \
        mask_poly([(cx - 8, y + 5), (cx + 9, y + 5), (cx + .5, y + 14)])
    form(c, m, r, 4, cuts=(-.2, .3, .72, .93))
    c.rect(cx - 6, y + 2, cx - 5, y + 3, (255, 255, 255)); c.set(cx - 4, y + 2, r[4])


def clock_ring(c, cx=63.5, cy=63.5, r=56, col='#e8c040', hand_a=0, hand_b=90, alpha_only=False):
    """Golden clock face: double rim (lit upper-left), 12 tick marks (long at the quarters), two hands, a hub."""
    rc = ramp(col)
    for i in range(720):
        a = 2 * math.pi * i / 720
        lit = math.cos(a) * -.62 + math.sin(a) * -.78
        c.set(cx + math.cos(a) * r, cy + math.sin(a) * r, rc[3] if lit > .3 else rc[2])
        c.set(cx + math.cos(a) * (r - 1), cy + math.sin(a) * (r - 1), rc[2] if lit > 0 else rc[1])
        c.set(cx + math.cos(a) * (r - 2.5), cy + math.sin(a) * (r - 2.5), rc[1])
    for k in range(12):
        a = 2 * math.pi * k / 12
        L = 8 if k % 3 == 0 else 4
        w = 2 if k % 3 == 0 else 1
        c.line(cx + math.cos(a) * (r - 5), cy + math.sin(a) * (r - 5),
               cx + math.cos(a) * (r - 5 - L), cy + math.sin(a) * (r - 5 - L), rc[4], w)
    for ang, L, colr, w in ((hand_a, r - 12, rc[3], 3), (hand_b, r - 22, rc[4], 2)):
        a = math.radians(ang - 90)
        c.line(cx, cy, cx + math.cos(a) * L, cy + math.sin(a) * L, colr, w)
    for (x, y) in mask_ellipse(cx, cy, 3, 3):
        c.set(x, y, rc[4] if (x - cx) + (y - cy) < 0 else rc[2])


def muzzle(c, x, y, d=1):
    """Muzzle flash: white-hot core, star spikes, orange tongue."""
    ramp_ = ((255, 255, 236), (255, 255, 210), (255, 236, 130), (255, 210, 90), (255, 170, 60), (255, 120, 40), (240, 80, 30))
    for i in range(14):
        cc = ramp_[min(6, i // 2)]
        hw = 3 - abs(i - 4) * .45 if i < 10 else .5
        for j in range(-int(hw), int(hw) + 1):
            c.set(x + d * i, y + j, cc)
    for k in range(1, 6):
        c.set(x + d * 4, y - k, ramp_[min(6, k + 1)]); c.set(x + d * 4, y + k, ramp_[min(6, k + 1)])
        c.set(x + d * (4 + k * .7), y - k * .7, ramp_[min(6, k + 2)]); c.set(x + d * (4 + k * .7), y + k * .7, ramp_[min(6, k + 2)])


def bullet_hole(c, x, y, seed=0):
    crack(c, x, y, seed=seed, branches=5, length=16)
    for (xx, yy) in mask_ellipse(x + .5, y + .5, 4.4, 4.4):
        dd = (xx - x) + (yy - y)
        c.set(xx, yy, (90, 90, 100) if dd < -4 else ((200, 210, 220) if dd > 5 else (20, 16, 24)))
    for (xx, yy) in mask_ellipse(x + .5, y + .5, 2.4, 2.4):
        c.set(xx, yy, (0, 0, 0))


def handprint(c, x, y, col='#8a0e18'):
    """Bloody palm + four fingers + thumb, with smear trails (~22 x 36)."""
    col = C(col); dk = mix(col, (40, 0, 0), .5); lt = mix(col, (255, 80, 80), .25)
    R = [dk, dk, col, lt, lt]
    form(c, mask_ellipse(x + 7, y + 17, 8, 7.2), R, 3, cuts=(-.5, .2, .85, 2))
    for i, h in enumerate((14, 16, 16, 12)):
        fx_ = x + 1 + i * 4
        form(c, mask_ellipse(fx_ + .5, y + 12 - h / 2, 1.8, h / 2), R, 1.5, cuts=(-.5, .2, .85, 2))
    lock(c, (x + 15, y + 18), (x + 19, y + 15), (x + 21, y + 11), 3.6, 2.2, R, tipdark=False)
    c.line(x + 4, y + 24, x + 4, y + 32, col); c.line(x + 8, y + 24, x + 10, y + 34, dk); c.rect(x + 9, y + 35, x + 10, y + 36, dk)
    c.set(x + 6, y + 16, dk); c.set(x + 10, y + 20, dk)


def drip(c, x, y, L, col='#a0101c'):
    col = C(col)
    hi = mix(col, (255, 90, 90), .3); dk = mix(col, (40, 0, 0), .35)
    c.line(x, y, x, y + L, col); c.line(x + 1, y, x + 1, y + L, dk); c.set(x, y + L // 3, hi)
    for (xx, yy) in mask_ellipse(x + 1, y + L + 2.5, 2.2, 2.6):
        c.set(xx, yy, hi if (xx - x) + (yy - y - L) < 2 else (col if (xx - x) + (yy - y - L) < 4 else dk))


def split(c, y, dx=8):
    """Slice the frame horizontally at y and slide the halves apart (wuxia 'screen cut')."""
    out = Canvas(c.w, c.h)
    for yy in range(c.h):
        for xx in range(c.w):
            p = c.px[yy][xx]
            if p is None:
                continue
            if yy < y:
                out.set(xx - dx, yy, p)
            else:
                out.set(xx + dx, yy + 4, p)
    for k, cc in ((-1, (200, 255, 250)), (0, (255, 255, 255)), (1, (255, 255, 255)), (2, (200, 255, 250)), (3, (120, 220, 210))):
        out.line(0, y + k, c.w - 1, y + k, cc)
    return out


def ghost(base, layer, t=.5):
    """Afterimage: paste a faded copy of layer under base."""
    out = Canvas(base.w, base.h)
    for y in range(base.h):
        for x in range(base.w):
            if layer.px[y][x] is not None:
                out.px[y][x] = mix(layer.px[y][x], (120, 200, 255), t)
    out.paste(base)
    return out


def bars(c, n=16, col=(0, 0, 0)):
    """Letterbox / cinematic bars."""
    c.rect(0, 0, c.w - 1, n - 1, col); c.rect(0, c.h - n, c.w - 1, c.h - 1, col)


if __name__ == '__main__':      # self-check: mist loops seamlessly, everything draws on a 128 canvas
    a, b = Canvas(), Canvas()
    mist(a, 0); mist(b, 16)
    assert a.px == b.px, 'mist must loop: frame 16 == frame 0'
    m = Canvas(); mist(m, 3)
    col0 = [m.px[y][0] for y in range(m.h)]; colW = [m.px[y][m.w - 1] for y in range(m.h)]
    assert sum(p is not None for p in col0) - sum(p is not None for p in colW) in (-2, -1, 0, 1, 2), 'mist seam'
    c = Canvas()
    for kind in ('ember', 'petal', 'rain', 'leaf', 'page', 'code', 'qi', 'smoke', 'heart', 'cash', 'dust'):
        particles(c, kind, 3, 6, 2)
    sparkle(c, 64, 64, big=True); slash(c, 64, 64, 50, -100, 70); crack(c, 50, 50, 3, 7, 30); clock_ring(c, hand_a=30)
    muzzle(c, 20, 20); bullet_hole(c, 90, 90); handprint(c, 10, 70); drip(c, 100, 10, 20); heart(c, 30, 30)
    glow(c, 64, 64, 20, '#ffd060'); aura(c, '#ff8a2a'); glitch(c, 3); split(c, 60); bars(c)
    print('fx ok')
