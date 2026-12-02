"""Extra quit animations for CRIME (Vince "Crowbar" Doyle): getaway, lookout, deal, lights out, coin flip.
128x128 (HD art 2): every prop is drawn natively at 128 (pose offsets via genres_b.P, 32-grid x4)."""
import functools
import math
import random
from lib import Canvas, ramp, mix, mask_ellipse, mask_poly, mask_capsule, form, lock, relief, gauss, bez, _dist
from rig import capsule, sball, OUT
from genres_b import F, P, prop, bill, fit_items, tube, cap_h, chain, sculpt
import fx

BAR = lambda ang=-50: dict(kind='crowbar', hand='R', angle=ang)
RED, BLUE = '#ff3040', '#3a5cff'


def _ol(c):
    return c.outline(OUT)


def dumpster(c, x0=72, y0=88, lid=0):
    """Green alley dumpster 56 px wide (x0..x0+55), body y0+6..y0+34, lid opened `lid` px at the back."""
    g = ramp('#3e7058')

    def d(L):
        body = mask_poly([(x0, y0 + 6), (x0 + 55, y0 + 6), (x0 + 51, y0 + 35), (x0 + 4, y0 + 35)])
        for (x, y) in body:
            u = (x - x0) / 55
            col = g[3] if u < .07 else (g[1] if u > .86 else g[2])
            if (x - x0 - 12) % 10 in (0, 1) and x0 + 8 < x < x0 + 48 and y0 + 11 < y < y0 + 31:
                col = g[1] if (x - x0 - 12) % 10 == 0 else g[3]               # pressed ribs: shade + lit edge
            L.set(x, y, col)
        L.line(x0 + 4, y0 + 34, x0 + 51, y0 + 34, g[0]); L.line(x0 + 3, y0 + 30, x0 + 52, y0 + 30, g[1])
        for k, (rx, ry) in enumerate(((x0 + 9, y0 + 22), (x0 + 41, y0 + 13), (x0 + 30, y0 + 27))):   # rust streaks
            L.line(rx, ry, rx + 1, ry + 6 + k * 2, (126, 76, 44)); L.set(rx, ry, (156, 96, 54))
        L.rect(x0 + 20, y0 + 15, x0 + 33, y0 + 20, (214, 204, 164)); L.line(x0 + 20, y0 + 15, x0 + 33, y0 + 15, (244, 236, 206))
        L.line(x0 + 22, y0 + 17, x0 + 31, y0 + 17, (120, 110, 90)); L.line(x0 + 22, y0 + 19, x0 + 28, y0 + 19, (150, 140, 110))
        L.poly([(x0 - 2, y0 + 6 - lid), (x0 + 57, y0 + 6 - lid), (x0 + 57, y0 + 3), (x0 - 2, y0 + 3 + (lid > 0))], g[1])
        L.rect(x0 - 2, y0, x0 + 57, y0 + 4, g[2]); L.line(x0 - 2, y0, x0 + 57, y0, g[4]); L.line(x0 - 2, y0 + 4, x0 + 57, y0 + 4, g[0])
        for hx in (x0 + 10, x0 + 44):                                   # lid hinges / handles
            L.rect(hx, y0 + 1, hx + 3, y0 + 3, g[3])
        for wx in (x0 + 8, x0 + 44):                                    # caster wheels
            sball(L, wx + 2, y0 + 38, 3.2, 3.2, ramp('#3a3840'), spec=.6)
            L.rect(wx, y0 + 35, wx + 4, y0 + 35, (60, 60, 70))
    prop(c, d)


def siren(c, k, amt=.32):
    """Police light spill on the sprite: blue frames tint it and rim its right edge; red ones use the screen tint."""
    if k % 2:
        fx.tint(c, BLUE, amt * .75)
        for y in range(c.h):
            for x in range(c.w - 1, 0, -1):
                if c.px[y][x] is not None:
                    c.px[y][x] = mix(c.px[y][x], (140, 170, 255), .55)
                    if c.px[y][x - 1] is not None:
                        c.px[y][x - 1] = mix(c.px[y][x - 1], (120, 150, 240), .3)
                    break
    return c


def revolver(c, hx, hy, ang):
    """Snub revolver gripped at (hx, hy), barrel along ang degrees; returns the muzzle point."""
    a = math.radians(ang); ux, uy = math.cos(a), math.sin(a); px, py = -uy, ux
    g = ramp('#4a4a56'); w = ramp('#7a4a2a')

    def d(L):
        form(L, mask_capsule(hx - px * 1, hy - py * 1, hx - ux * 3 + px * 7, hy - uy * 3 + py * 7, 2.6, 2.2), w, 2.5)   # grip
        form(L, mask_capsule(hx, hy, hx + ux * 7, hy + uy * 7, 3.2), g, 3)                      # frame
        sball(L, hx + ux * 5, hy + uy * 5, 3.6, 3.6, g, spec=.7)                                 # cylinder
        form(L, mask_capsule(hx + ux * 7, hy + uy * 7, hx + ux * 16, hy + uy * 16, 1.6), g, 2)  # barrel
        L.set(hx + ux * 16, hy + uy * 16, g[4]); L.set(hx + ux * 5 - px * 2, hy + uy * 5 - py * 2, g[4])
    prop(c, d)
    return hx + ux * 18, hy + uy * 18


def burst(c, x, y, s=1):
    """Shot / bulb-pop flash: white core, eight tapered flame spikes (long on the axes)."""
    for ang in range(0, 360, 45):
        L = (9 if ang % 90 == 0 else 5) * s
        a = math.radians(ang)
        lock(c, (x, y), (x + math.cos(a) * L * .5, y + math.sin(a) * L * .5), (x + math.cos(a) * L, y + math.sin(a) * L),
             2.4 * s, .5, [(255, 130, 40), (255, 170, 60), (255, 210, 90), (255, 240, 170), (255, 255, 240)], tipdark=False)
    for (xx, yy) in mask_ellipse(x, y, 2.4 * s, 2.4 * s):
        c.set(xx, yy, (255, 255, 255))


def lamp(c, lit=True, broken=False):
    """Cobra-head street lamp at the right edge; lit = pool of light on the ground + a few rays."""
    m = ramp('#4a5060')
    if lit:                                                              # pool of light where he stands (behind)
        for (x, y) in mask_ellipse(70, 122, 44, 5):
            if c.get(x, y) is None:
                c.set(x, y, (92, 80, 56) if ((x + .5 - 70) / 44) ** 2 + ((y + .5 - 122) / 5) ** 2 > .45 else (126, 108, 70))

    def d(L):
        form(L, {(x, y) for x in range(116, 121) for y in range(10, 128)}, m, 3)                # pole
        form(L, {(x, y) for x in range(112, 125) for y in range(116, 128)}, m, 3)               # base
        L.line(112, 117, 124, 117, m[4])
        form(L, mask_capsule(96, 8, 118, 8, 2.4), m, 2.5)                                        # arm
        form(L, mask_poly([(90, 10), (112, 10), (108, 19), (94, 19)]), m, 3)                    # cobra head
        if not broken:
            L.rect(95, 19, 107, 21, (255, 236, 170) if lit else (90, 90, 100))
            if lit:
                L.rect(97, 19, 105, 19, (255, 255, 236))
        else:
            for (x, y) in ((95, 20), (99, 21), (103, 20), (106, 21)):
                L.set(x, y, (150, 160, 180)); L.set(x + 1, y + 1, (100, 110, 130))
    prop(c, d)
    if lit:
        for k, (x1, col) in enumerate(((58, (96, 86, 62)), (78, (110, 98, 68)), (98, (96, 86, 62)))):
            for t in range(0, 100, 1):                                   # faint rays, only through empty air
                x = 101 + (x1 - 101) * t / 100; y = 23 + 96 * t / 100
                if c.get(x, y) is None and (t // 6) % 3 != 2:
                    c.set(x, y, col)


def rim_only(c, col=(255, 70, 80), dark=.85):
    """Night silhouette lit only from the right (the PAWN neon): body near black, right edge red."""
    src = c.copy()
    fx.darken(c, dark)
    for y in range(c.h):
        run = 0
        for x in range(c.w - 1, -1, -1):
            if src.px[y][x] is not None:
                if run < 3:
                    c.px[y][x] = mix(src.px[y][x], col, (.75, .5, .25)[run])
                run += 1
            else:
                run = 0
    return c


def hood(c, up=1.0):
    """Olive hood pulled up over the beanie (up = 1 full, .5 halfway), shaded with folds; shadows the eyes."""
    t = ramp('#4a5a3a')
    top = 2 + (1 - up) * 24
    cy = 36 + (1 - up) * 12
    ry = cy - top + 1
    m = {(x, y) for (x, y) in mask_ellipse(63.5, cy, 36, ry) if y < 66}
    hole = mask_ellipse(63.5, 44 + (1 - up) * 8, 24.5, 21)
    m -= {p for p in hole if p[1] > 18 + (1 - up) * 16}
    L = Canvas()
    form(L, m, t, 9, cuts=(-.15, .35, .75, .94))
    for (a, b, e) in (((44, 8), (38, 26), (34, 46)), ((84, 10), (92, 28), (94, 48)), ((63, 3), (58, 10), (54, 18))):
        lock(L, a, b, e, 2.4, 1, [t[0], t[0], t[1], t[1], t[2]], tipdark=False, cond=lambda x, y: (x, y) in m)   # folds
    for x in range(40, 88):                                              # inner rim in deep shadow
        u = (x - 63.5) / 24.5
        y = 44 + (1 - up) * 8 - 21 * math.sqrt(max(0, 1 - u * u))
        if y > 18 + (1 - up) * 16:
            L.set(x, y, t[0]); L.set(x, y + 1, mix(t[0], (10, 10, 16), .4))
    c.paste(_ol(L))
    if up > .9:
        for y in range(22, 42):
            for x in range(40, 88):
                p = c.get(x, y)
                if p is not None and (x, y) not in m:
                    c.set(x, y, mix(p, (20, 20, 30), .5 if y < 34 else .25))
    return c


def cash_wad(c, cx, cy, tilt=0):
    """A fat banded wad tumbling past the camera (~60 px wide)."""
    g = ramp('#6aae5a')

    def d(L):
        for k in range(4):
            y = cy + 12 - k * 4
            L.poly([(cx - 30, y - 8 + tilt), (cx + 30, y - 8 - tilt), (cx + 30, y + 4 - tilt), (cx - 30, y + 4 + tilt)], g[1 + (k % 2)])
            L.line(cx - 30, y + 4 + tilt, cx + 30, y + 4 - tilt, (200, 220, 180))
        top = mask_poly([(cx - 30, cy - 12 + tilt), (cx + 30, cy - 12 - tilt), (cx + 30, cy - tilt), (cx - 30, cy + tilt)])
        for (x, y) in top:
            L.set(x, y, g[3])
        for (x, y) in mask_ellipse(cx + 12, cy - 6, 8, 4.6):
            L.set(x, y, g[2])
        for (x, y) in mask_ellipse(cx + 12, cy - 6.5, 4.6, 2.8):
            L.set(x, y, g[1])
        L.line(cx - 26, cy - 10 + tilt, cx - 18, cy - 10 + tilt * .8, g[4]); L.line(cx + 18, cy - 2 - tilt, cx + 26, cy - 2 - tilt, g[1])
        for (sx, sy) in ((cx - 24, cy - 8), (cx + 24, cy - 4)):
            L.rect(sx - 1, sy - 1, sx + 1, sy + 1, g[4])
        b = ramp('#e8d6a6')
        L.rect(cx - 6, cy - 14, cx + 2, cy + 14, b[2]); L.line(cx - 6, cy - 14, cx - 6, cy + 14, b[4]); L.line(cx + 2, cy - 14, cx + 2, cy + 14, b[0])
        L.rect(cx - 4, cy - 2, cx, cy + 2, (180, 60, 50)); L.set(cx - 4, cy - 2, (230, 120, 100))
    prop(c, d)


def coin(c, x, y, phase, r=6):
    """Spinning coin: phase 0 = face-on, growing phase turns it edge-on; a glint rides the rim."""
    g = ramp('#e0b040')
    w = max(1.2, r * abs(math.cos(phase)))

    def d(L):
        if w > 2.4:
            sball(L, x, y, w, r, g, spec=.7)
            for (xx, yy) in mask_ellipse(x, y, w * .6, r * .6):
                L.set(xx, yy, g[2] if (xx - x) + (yy - y) < 0 else g[3])
        else:
            L.rect(x - 1, y - r, x + 1, y + r, g[1]); L.line(x - 1, y - r, x - 1, y + r, g[3]); L.line(x + 1, y - r + 1, x + 1, y + r - 1, g[0])
    prop(c, d)
    c.set(x + 3, y - r - 2, (255, 255, 230)); c.set(x + 4, y - r - 3, (255, 250, 200)); c.set(x + 5, y - r - 2, (255, 250, 200))


def big_coin(shine=0):
    """Close-up of the coin landed heads: milled rim, bead ring, an embossed profile with a curl of hair."""
    g = ramp('#f2b632')
    g[0] = mix(g[0], (120, 56, 18), .6); g[1] = mix(g[1], (176, 100, 30), .5)
    cx, cy, R = 63.5, 50, 44
    L = Canvas()
    disk = mask_ellipse(cx, cy, R, R)
    relief(L, disk, g, lambda x, y: 4 * math.sqrt(max(0, 1 - ((math.hypot(x - cx, y - cy) - (R - 3.5)) / 3.6) ** 2))
           if math.hypot(x - cx, y - cy) > R - 7 else -1.5 + .02 * (x - cx) * 0)
    for k in range(120):                                                  # milled edge + bead ring
        a = 2 * math.pi * k / 120
        L.set(cx + math.cos(a) * (R - .6), cy + math.sin(a) * (R - .6), g[0] if k % 2 else g[3])
        if k % 3 == 0:
            L.set(cx + math.cos(a) * (R - 8.4), cy + math.sin(a) * (R - 8.4), g[4] if math.sin(a) + math.cos(a) < 0 else g[1])
    # the profile in relief: soft-edged plateau + modelling (cranium, cheek, ear, brow), hair radiating from a whorl
    prof = [(60, 22), (54, 27), (51, 33), (49, 37), (50, 40), (47, 44), (44, 48), (45, 50), (47, 51), (48, 53),
            (46, 55), (48, 57), (47, 59), (48, 63), (52, 67), (60, 68), (64, 67), (61, 70), (61, 76), (80, 76),
            (78, 70), (84, 62), (88, 50), (86, 36), (80, 27), (70, 22)]
    head = mask_poly(prof)
    dd = _dist(head, 4)
    hair = lambda x, y: (y < 47 and x > 55 + (y - 24) * .5) or (x > 77 and y < 68)
    bumps = ((72, 40, 16, 15, 2.2), (57, 54, 5, 5, 1.0), (70, 51, 3, 4.5, 1.8), (52, 38, 3, 2, .7), (54, 42, 2.5, 1.6, -.7), (64, 63, 8, 5, .5))

    def H(x, y):
        p = (int(x), int(y))
        if p not in head:
            return 0.0
        h = 5 * math.sqrt(max(0, 1 - (1 - min(dd[p], 4) / 4) ** 2)) + sum(a * gauss(x, y, *b) for *b, a in bumps)
        if hair(*p) and math.hypot(x - 70, y - 51) > 5:
            h += .7 * math.sin(math.atan2(y - 51, x - 70) * 15 + math.hypot(x - 70, y - 51) * .25)
        return h
    relief(L, head, g, H, cuts=(-.35, .05, .44, .9))
    for t in [i / 9 for i in range(10)]:                                   # laurel wreath over the crown
        sx, sy = bez((55, 31), (78, 18), (86, 58), t)
        tx, ty = bez((55, 31), (78, 18), (86, 58), min(1, t + .05))
        ux, uy = tx - sx, ty - sy; n = math.hypot(ux, uy) or 1; ux, uy = ux / n, uy / n
        for side in (-1, 1):
            ex, ey = sx - ux * 4 + uy * side * 3.4, sy - uy * 4 - ux * side * 3.4
            lock(L, (sx, sy), ((sx + ex) / 2 + uy * side, (sy + ey) / 2 - ux * side), (ex, ey), 2.8, .8,
                 [g[0], g[1], g[2], g[3], g[4]], tipdark=False)
    L.line(52, 41, 55, 41, g[0]); L.line(52, 40, 55, 40, g[3]); L.set(53, 42, g[1])   # eye: lit lid, dark lash line
    lock(L, (68, 46), (73, 50), (69, 56), 2.4, 1.2, [g[0], g[0], g[1], g[3], g[4]], tipdark=False)   # ear rim
    L.line(47, 56, 49, 56, g[1])                                                # lips parting
    L.line(62, 77, 79, 77, g[0]); L.line(62, 75, 79, 75, g[3])                  # truncated bust: lit lip, shadow
    FONT = {'L': '100100100100111', 'I': '111010010010111', 'B': '110101110101110', 'E': '111100110100111',
            'R': '110101110101101', 'T': '111010010010010', 'Y': '101101010010010'}
    for i, ch in enumerate('LIBERTY'):                                         # legend round the left rim
        a = math.radians(128 + i * 17)
        lx, ly = cx + math.cos(a) * 30 - 1.5, cy + math.sin(a) * 30 - 2.5
        for j, b in enumerate(FONT[ch]):
            if b == '1':
                L.set(lx + j % 3 + 1, ly + j // 3 + 1, g[1]); L.set(lx + j % 3, ly + j // 3, g[4])
    L = _ol(L)
    if shine:
        fx.sparkle(L, 36, 20, '#fff6c0', shine > 1)
    return L


@functools.lru_cache(maxsize=1)
def handshake_art():
    """Vince's hand (olive hoodie, left) wraps the back of yours (navy sleeve, right): his four fingers come
    over the top of your hand and curl down across it, nails at the tips; his thumb crosses over the top;
    your fingertips peek out under the heel of his hand."""
    sk = ramp('#b8845e'); yk = ramp('#f0c6a6')
    S = 1.32
    T = lambda x, y: (64 + (x - 66) * S, 60 + (y - 58) * S)
    Ch = lambda pts, rs: chain([T(*p) for p in pts], [r * S for r in rs])
    Cap = lambda a, b, r0, r1: (mask_capsule(*T(*a), *T(*b), r0 * S, r1 * S), cap_h(*T(*a), *T(*b), r0 * S, r1 * S))
    hd = ramp('#4a5a3a'); ys = ramp('#3e4c74')
    c = Canvas()
    # sleeves: cut tubes with soft folds (no flat stripes); his hoodie cuff is ribbed in relief
    for (x0, y0, x1, y1, r0, r1), R_, rib in (((34, 62, -34, 92, 16, 20), hd, True), ((106, 62, 170, 84, 15, 19), ys, False)):
        tb = tube(x0, y0, x1, y1, r0, r1)
        hh = {p: 9 * math.sqrt(max(0, 1 - a * a)) + (.7 * math.cos(s * 2.0) if rib and s < 9 else 1.2 * math.sin(s * .28 + a * 1.6) * min(1, s / 8))
              for p, (s, a, r) in tb.items()}
        relief(c, set(tb), R_, lambda x, y, hh=hh: hh.get((int(x), int(y)), -2), cuts=(-.25, .3, .72, .97))
        for p, (s, a, r) in tb.items():
            if s < 1.5:
                c.set(*p, R_[1] if a > -.4 else R_[3])                          # turned edge at the opening
    # back -> front: your fingertips | his hand body | your hand | his fingers | his thumb
    mine_tips = [Ch([(64, 74), (54, 79), (46, 77)], (4.4, 4.0, 3.6)), Ch([(66, 80), (57, 85), (50, 83)], (4.2, 3.8, 3.4))]
    his_body = [Cap((36, 60), (58, 47), 12, 10), Cap((40, 66), (58, 60), 9, 8)]
    yours = []
    for k in range(4):
        a, b = (104, 54 + k * 4), (74, 44 + k * 9)
        yours.append(Cap(a, b, 8.5, 7.5))
    yours.append(Cap((100, 62), (114, 62), 13, 13))
    fingers = (((54, 58), (68, 63), (74, 71), (73, 79), (4.6, 4.2, 3.8, 3.3)),
               ((56, 51), (72, 56), (79, 66), (79, 75), (5.2, 4.8, 4.3, 3.7)),
               ((58, 44), (76, 49), (84, 59), (85, 69), (5.4, 5.0, 4.5, 3.9)),
               ((60, 37), (79, 41), (89, 51), (91, 61), (5.4, 5.0, 4.5, 3.9)))
    thumb = Ch([(50, 44), (62, 34), (76, 31), (86, 33)], (6.6, 5.6, 4.8, 4.2))
    fingers = [tuple(T(*p) for p in f[:4]) + (f[4],) for f in fingers]
    groups = mine_tips + [his_body, yours] + [Ch(f[:4], f[4]) for f in fingers] + [thumb]
    ramps = [yk, yk, sk, yk] + [sk] * 5
    bumps = [(f[0][0] + 1, f[0][1] - 1, 3.4, 3.4, 2.4) for f in fingers] + \
            [(f[1][0], f[1][1], 2.6, 2.6, 1.4) for f in fingers] + [(f[2][0], f[2][1], 2.2, 2.2, .9) for f in fingers] + \
            [T(84, 52) + (4, 4, 1.6), T(86, 62) + (4, 4, 1.2)]                          # your knuckles under his fingers
    own = sculpt(c, groups, None, bumps, cuts=(-.12, .36, .72, .95), seam='auto', ramps=ramps)
    hi = mix(sk[4], (255, 236, 220), .3)
    for gi, f in zip((5, 6, 7, 8), fingers):
        (x1, y1), (x2, y2), (x3, y3) = f[1], f[2], f[3]
        ux, uy = x3 - x2, y3 - y2; n = math.hypot(ux, uy); ux, uy = ux / n, uy / n
        nx, ny = x3 - ux * 3.4, y3 - uy * 3.4                                   # nail on the curled-down tip
        for (x, y) in mask_ellipse(nx, ny, 3.2, 2.8):
            if own.get((x, y)) == gi:
                d = (x + .5 - nx) * -uy + (y + .5 - ny) * ux
                c.set(x, y, mix(sk[3], (236, 186, 176), .5) if d < .8 else mix(sk[2], (200, 140, 130), .4))
        for (jx, jy), (ax, ay), (bx, by) in (((x1, y1), f[0], f[2]), ((x2, y2), f[1], f[3])):   # joint creases
            ux, uy = bx - ax, by - ay; n = math.hypot(ux, uy); ux, uy = ux / n, uy / n
            for q in (-1.5, 0, 1.5):
                p = (round(jx - uy * q - ux * 1.2 - .5), round(jy + ux * q - uy * 1.2 - .5))
                if own.get(p) == gi:
                    c.set(*p, sk[1])
        kx, ky = f[0]
        c.line(kx - 1, ky - 3, kx + 2, ky - 3, hi)                              # knuckle highlight
    c.line(*T(63, 30), *T(72, 28), hi)                                         # thumb sheen + nail
    tx, ty = T(84.5, 32)
    for (x, y) in mask_ellipse(tx, ty, 3, 2.8):
        if own.get((x, y)) == 9:
            c.set(x, y, mix(sk[3], (236, 186, 176), .5) if x + y < tx + ty else sk[2])
    c.set(tx - 1, ty - 1, hi)
    return _ol(c)


def handshake(cash=None, bills=0):
    """Close-up handshake: his olive sleeve + hand from the left wraps over yours (navy sleeve) from the right."""
    c = handshake_art().copy()
    if cash:
        cash_wad(c, *cash)
    rnd = random.Random(bills * 7 + 1)
    if bills:
        prop(c, lambda L: [bill(L, rnd.randint(8, 120), rnd.randint(4, 124), rnd.randint(0, 180), i % 2 == 1) for i in range(bills)])
    return c


def neon_eyes(c, xs=(39, 64), y=41):
    """Two eyes catching the red neon in the dark: lit lower lid line + a hot glint."""
    for x in xs:
        for (xx, yy) in mask_ellipse(x + 4.5, y, 4.6, 1.6):
            c.set(xx, yy, (150, 30, 44) if yy < y else (255, 90, 100))
        c.rect(x + 5, y - 1, x + 6, y, (255, 200, 200))


def build(R):
    out = []

    # 1 ---- GETAWAY: sirens, vaults the dumpster, gone; the lights fade out
    fr = []
    c = Canvas(); c.paste(R.draw(P(arms=('hip', 'up'), items=[BAR(-50)], expr='shock', dx=-5))); dumpster(c)
    fr.append(F(c, 550, ['red_tint'], say='Hear that? That\'s my cue.'))
    c = Canvas(); c.paste(siren(R.draw(P(arms=('back', 'forward'), legs='stepR', items=[BAR(-20)], expr='angry', dx=-3, dy=1)), 1)); dumpster(c)
    fr.append(F(c, 300, say='Don\'t wait up, partner.'))
    c = Canvas(); c.paste(R.draw(P(arms=('front', 'forward'), legs='crouch', items=[BAR(10)], expr='angry', dx=1, dy=2))); dumpster(c)
    fr.append(F(c, 220, ['red_tint']))
    c = Canvas(); dumpster(c); c.paste(siren(R.draw(P(arms=('out_up', 'out'), legs='wide', items=[BAR(-120)], expr='grin', dx=6, dy=-6)), 1))
    fr.append(F(c, 260))
    c = Canvas(); c.paste(R.draw(P(arms=('down', 'down'), expr='closed', dx=12, dy=12))); dumpster(c, lid=4)
    fr.append(F(c, 600, ['red_tint'], say='Tell \'em you never saw me.'))
    c = Canvas(); dumpster(c, lid=2); siren(c, 1, .2)
    fr.append(F(c, 300, ['fade_black:35']))
    c = Canvas(); dumpster(c)
    fr.append(F(c, 300, ['red_tint', 'fade_black:70']))
    fr.append(F(Canvas(), 900, ['fade_black:100']))
    out.append(dict(frames=fr, lines=['Hear that? That\'s my cue.', 'Don\'t wait up, partner.', 'Tell \'em you never saw me.'],
                    action='Police lights wash the alley red and blue; he vaults the dumpster, ducks out of sight, and the lights fade to black.'))

    # 2 ---- LOOKOUT: flips up his hood and melts into the rain
    fr = []
    c = R.draw(P(arms=('hip', 'up'), items=[BAR(-50)], expr='neutral')); fx.particles(c, 'rain', 11, 8, 0)
    fr.append(F(c, 600, say='Rain\'s picking up. Good cover.'))
    c = R.draw(P(arms=('face', 'face'), expr='closed')); hood(c, .5); fx.particles(c, 'rain', 11, 10, 1)
    fr.append(F(c, 250))
    c = R.draw(P(arms=('down', 'down'), expr='neutral')); hood(c); fx.particles(c, 'rain', 11, 12, 2)
    fr.append(F(c, 700, say='I\'ll keep watch. You get some sleep.'))
    for i, (fade, eras, fxs) in enumerate(((.35, .2, ['dim']), (.6, .5, ['dim', 'letterbox:35']), (.8, .8, ['dim', 'letterbox:70']))):
        c = R.draw(P(arms=('down', 'down'), expr='closed' if i else 'neutral')); hood(c)
        fx.tint(c, (30, 36, 56), fade)
        rnd = random.Random(i)
        for y in range(0, 128, 2):                                         # rain washes him out in 2x2 flecks
            for x in range(0, 128, 2):
                if rnd.random() < eras * (.4 + .6 * ((y + 2 * x) % 14) / 13):
                    for dy in (0, 1):
                        for dx in (0, 1):
                            c.px[y + dy][x + dx] = None
        fx.particles(c, 'rain', 11 + i, 18 + i * 6, 3 + i)
        fr.append(F(c, 450, fxs, say='Nobody gets past me tonight.' if i == 1 else None))
    c = Canvas(); fx.particles(c, 'rain', 14, 26, 7)
    fr.append(F(c, 900, ['dim', 'letterbox:100']))
    out.append(dict(frames=fr, lines=['Rain\'s picking up. Good cover.', 'I\'ll keep watch. You get some sleep.', 'Nobody gets past me tonight.'],
                    action='Flips his hood up over the beanie, promises to keep watch, and dissolves into the rain as the letterbox closes.'))

    # 3 ---- DEAL: handshake close-up, a wad of cash drops past the camera, iris
    fr = []
    c = R.draw(P(arms=('hip', 'forward'), items=[], expr='smile'))
    fr.append(F(c, 600, say='C\'mere. Square deal.'))
    fr.append(F(handshake(), 700, say='You did good tonight, kid.'))
    fr.append(F(handshake((88, -4, 2)), 160, say='Your cut.'))
    fr.append(F(handshake((84, 48, -2), 2), 160, ['shake']))
    fr.append(F(handshake((88, 104, 2), 5), 500, say='Spend it slow. Stay outta trouble.'))
    fr.append(F(handshake(None, 7), 400, ['iris:45']))
    fr.append(F(handshake(None, 4), 350, ['iris:80']))
    fr.append(F(Canvas(), 800, ['blackout', 'iris:100']))
    out.append(dict(frames=fr, lines=['C\'mere. Square deal.', 'You did good tonight, kid.', 'Your cut.', 'Spend it slow. Stay outta trouble.'],
                    action='Offers his hand - a close-up handshake - and a fat banded wad of cash tumbles past the camera as the iris closes.'))

    # 4 ---- LIGHTS OUT: shoots out the street lamp; only the PAWN neon rims him, then black
    fr = []
    gx, gy = 101, 47                                                         # his raised gun hand ('out_up', dx=-3)
    c = R.draw(P(arms=('hip', 'up'), items=[BAR(-50)], expr='neutral', dx=-3)); fx.tint(c, (255, 220, 150), .12); lamp(c)
    fr.append(F(c, 600, say='Too much light on this street.'))
    c = R.draw(P(arms=('hip', 'out_up'), expr='angry', dx=-3)); fx.tint(c, (255, 220, 150), .12); lamp(c); revolver(c, gx - 2, gy - 4, -62)
    fr.append(F(c, 500, say='Bad for business.'))
    c = R.draw(P(arms=('hip', 'out_up'), expr='angry', dx=-3)); lamp(c, False, True); tx, ty = revolver(c, gx - 2, gy - 4, -62); burst(c, tx, ty, 1)
    burst(c, 101, 21, 2)
    fr.append(F(c, 120, ['flash', 'shake']))
    c = R.draw(P(arms=('hip', 'out_up'), expr='neutral', dx=-3)); rim_only(c, dark=.6); lamp(c, False, True); revolver(c, gx - 2, gy - 4, -62)
    for i, (x, y) in enumerate(((94, 32), (104, 44), (110, 26), (98, 56), (90, 68), (106, 72))):   # falling glass
        c.line(x, y, x + 1, y + 2, (200, 210, 230) if i % 2 else (150, 160, 190)); c.set(x, y, (240, 246, 255))
    fx.darken(c, .3)
    fr.append(F(c, 700, ['dim'], say='There. Much better.'))
    c = R.draw(P(arms=('hip', 'up'), items=[BAR(-50)], expr='neutral', dx=-3)); rim_only(c)
    fr.append(F(c, 800, ['blackout'], say='Now nobody saw nothin\'. Not even you.'))
    c = Canvas(); neon_eyes(c, (35, 60))
    fr.append(F(c, 500, ['blackout']))
    fr.append(F(Canvas(), 900, ['blackout']))
    out.append(dict(frames=fr, lines=['Too much light on this street.', 'Bad for business.', 'There. Much better.', 'Now nobody saw nothin\'. Not even you.'],
                    action='Draws a revolver and shoots out the street lamp - glass rains down, only the red PAWN neon rims his silhouette, then his eyes, then black.'))

    # 5 ---- COIN FLIP: "Heads, you come back." - it lands heads, close on the coin, iris
    fr = []
    c = R.draw(P(arms=('hip', 'chest'), items=[], expr='smile')); coin(c, 76, 70, 0)
    fr.append(F(c, 600, say='Tell you what. Let\'s flip for it.'))
    c = R.draw(P(arms=('hip', 'up'), expr='smile')); coin(c, 88, 16, 1.4)
    fr.append(F(c, 160, say='Heads, you come back.'))
    for i, (y, ph) in enumerate(((2, .8), (4, 2.4), (22, 1.5))):
        c = R.draw(P(arms=('hip', 'up' if i < 2 else 'out_up'), expr='neutral' if i != 1 else 'closed')); coin(c, 90, y + 6, ph)
        fr.append(F(c, 160, say='Tails... you come back anyway.' if i == 1 else None))
    c = R.draw(P(arms=('chest', 'chest'), expr='grin'))
    form(c, mask_ellipse(63, 71, 9, 4), R.skin, 3); coin(c, 63, 68, 0, 4)       # slapped on the back of his hand
    fr.append(F(c, 500, ['shake']))
    fr.append(F(big_coin(2), 700, say='Heads. Told ya. See you tomorrow.'))
    fr.append(F(big_coin(1), 400, ['iris:55']))
    fr.append(F(Canvas(), 800, ['blackout', 'iris:100']))
    out.append(dict(frames=fr, lines=['Tell you what. Let\'s flip for it.', 'Heads, you come back.', 'Tails... you come back anyway.', 'Heads. Told ya. See you tomorrow.'],
                    action='Flips a gold coin - it spins high over his head, he slaps it on the back of his hand - a close-up shows heads, and the iris closes on it.'))
    return fit_items(out)
