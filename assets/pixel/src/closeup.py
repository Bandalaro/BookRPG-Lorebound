"""Big 128x128 close-up face for fourth-wall-breaking 'quit' finales (hand-drawn natively, HD art 2 2026-11-20).

Layout (128-space): face centre x 63.5, eyes 23 px wide (rows ~37-59; L x 30-52, R x 75-97), nose 52-72,
mouth row ~80 (f 79), chin row ~99 (f ~95), shoulders fill the bottom rows (row 116 is >= 96 px wide:
build.is_focus() relies on that).
The face is shaded by relief(): an analytic height field (skull/jaw cylinder + gaussian brow ridge, sockets,
temples, cheekbones, nose, muzzle, lips, chin) lit from the upper left, quantised to the 5-tone skin ramp.
gender 'f' (spec) -> V-tapered lower face with a small round chin, slimmer neck (~70%) with collarbones,
softer jaw shadow, heavier lashes with flicks, tinted lips, thinner brows; 'm' -> square jaw, neck muscles,
adam's apple.
"""
import math
from lib import Canvas, ramp, mix, mask_poly, mask_ellipse, mask_capsule, form, lock, relief, gauss, despeck
from rig import OUT, WHITE, PUPIL, sball, capsule, clump, dark_ramp, flatpaint

LASH = (28, 16, 24)
EYEW = (214, 206, 214)
DARK = (80, 26, 34)
CX, CY = 63.5, 53
EW = 23                      # eye width (px); was 19
EYE_X = (30, 75)             # left eye x0, right eye x0
EYE_Y = 37

# jaw half-width profiles below the skull circle: (row, half-width)
_PROF_M = [(60, 37.2), (66, 36.8), (72, 35.8), (78, 34.0), (83, 31.6), (87, 28.8), (90.5, 25.4), (93.5, 21.0),
           (96, 16.6), (97.8, 12.4), (99, 7.0), (99.6, 0)]
_PROF_F = [(58, 35.4), (62, 34.9), (66, 33.6), (70, 31.4), (74, 28.4), (78, 24.8), (82, 20.8), (85.5, 16.9),
           (88.5, 13.0), (91, 9.4), (93, 6.0), (94.4, 2.6), (95, 0)]


def st_closed(expr):
    return expr in ('closed', 'happy')


def _hw(y, fem):
    """Face half-width at (fractional) row y; < 0 outside."""
    prof = _PROF_F if fem else _PROF_M
    R = 35.8 if fem else 37.5
    if y < prof[0][0]:
        r2 = R * R - (y - CY) ** 2
        return math.sqrt(r2) if r2 > 0 else -1
    for (y0, w0), (y1, w1) in zip(prof, prof[1:]):
        if y <= y1:
            t = (y - y0) / (y1 - y0)
            t = t * t * (3 - 2 * t) * .35 + t * .65          # slight ease: rounds the facet joints
            return w0 + (w1 - w0) * t
    return -1


def _chin_y(fem):
    return (_PROF_F if fem else _PROF_M)[-1][0]


def _face_h(fem, my):
    """Height field of the face (px)."""
    yb = _chin_y(fem)
    s = 1 if fem else 1.15

    def h(x, y):
        hw = max(_hw(y, fem), 1.5)
        u = max(-1.0, min(1.0, (x - CX) / (hw + 2.5)))
        v = 24 * math.sqrt(1 - u * u)
        if y > yb - 13:                                    # the jaw plane turns under at the chin
            v *= math.sqrt(max(0.0, 1 - ((y - (yb - 13)) / 14.5) ** 2))
        if y < 30:                                         # forehead turns back toward the crown
            v *= math.sqrt(max(0.0, 1 - ((30 - y) / 26) ** 2))
        for sg in (-1, 1):
            ex = CX + sg * 12.5
            v += 2.6 * gauss(x, y, ex, 36, 9, 3.4)                         # brow ridge
            v -= 2.0 * gauss(x, y, ex, 47, 9, 5)                           # eye socket
            v -= 3.0 * gauss(x, y, CX + sg * 31, 40, 4.5, 8)               # temple
            cy_ = 61 if fem else 62
            v += (2.2 if fem else 2.6) * gauss(x, y, CX + sg * 21, cy_, 8 if fem else 9, 6 if y < cy_ else 13)  # cheekbone
            if not fem:
                v -= 1.0 * gauss(x, y, CX + sg * 26, 76, 7, 7)             # cheek hollow
                v += 1.4 * gauss(x, y, CX + sg * 27, 88, 3.5, 4)           # jaw angle
            v += 1.6 * gauss(x, y, CX + sg * 4.6, 69.5, 2.2, 1.9)          # nose wing
        ridge = max(0.0, min(1.0, (y - 47) / 17))
        v += 6.0 * ridge ** 1.3 * math.exp(-((x - CX) / 2.5) ** 2) * (y < 69.5 or math.exp(-((y - 69.5) / 1.6) ** 2))
        v += 2.6 * gauss(x, y, CX, 67.5, 3.6 * s, 2.8)                     # nose tip
        v -= 1.6 * gauss(x, y, CX, 72.2, 4.5, 1.2)                         # under the nose
        v += 3.0 * gauss(x, y, CX, my, 12 * s, 7.5)                        # muzzle
        v -= .9 * gauss(x, y, CX, my - 4.4, 1.3, 2)                        # philtrum groove
        v += .8 * gauss(x, y, CX, my - .8, 7, 1.1)                         # upper lip
        v += 1.6 * gauss(x, y, CX, my + 3.2, 6, 1.6)                       # lower lip
        v -= 2.2 * gauss(x, y, CX, my + 6.6, 6, 1.4)                       # under-lip groove
        v += (2.4 * gauss(x, y, CX, yb - 6, 5.5, 3.2)) if fem else (3.4 * gauss(x, y, CX, yb - 7, 8, 4))  # chin
        return v
    return h


def _chest(c, mask, sk, fem):
    """Bare upper chest: a broad curved plane with collarbones (ridges) and the sternal notch."""
    def h(x, y):
        v = 16 * math.sqrt(max(0.0, 1 - ((x - CX) / 70) ** 2))
        for sg in (-1, 1):
            a = abs(x - CX)
            if 4 <= a <= 34:
                t = (a - 4) / 30
                yc = 106.5 - 4.5 * t + 1.3 * math.sin(t * math.pi)
                v += 1.9 * math.exp(-((y - yc) / 1.5) ** 2) * (1 - t * .5)
        v -= 2.2 * gauss(x, y, CX, 107, 2.6, 2.2)
        return v
    relief(c, mask, sk, h, cuts=(-.1, .3, .66, .9) if fem else (0, .38, .74, .93))
    for sg in (-1, 1):                                       # collarbone strokes: lit top edge, shade beneath
        for a in range(6, 31):
            t = (a - 4) / 30
            x = CX + sg * a - .5
            yc = 106.5 - 4.5 * t + 1.3 * math.sin(t * math.pi)
            if (int(x), int(yc + 1)) in mask:
                c.set(x, yc + 1.2, sk[1] if (a < 26 or sg > 0) else mix(sk[1], sk[2], .5))
            if (int(x), int(yc)) in mask and sg < 0:
                c.set(x, yc + .2, sk[3])


def _neck(c, sk, fem, face, faceset, dim=False):
    nh = 10.6 if fem else 15.2
    hn = lambda y: nh + max(0, y - 92) * .22 + min(7 if fem else 10, max(0, y - 100) ** 2 * .12)
    neck = {(x, y) for y in range(80, 116 if fem else 120) for x in range(20, 108) if abs(x + .5 - CX) <= hn(y + .5)}

    def h(x, y):
        u = max(-1.0, min(1.0, (x - CX) / (hn(y) + 2)))
        v = 11 * math.sqrt(1 - u * u)
        if not fem:
            for sg in (-1, 1):            # sternocleidomastoid: behind the ear -> sternum
                x0, y0, x1, y1 = CX + sg * (nh - 1.5), 84, CX + sg * 3.5, 108
                t = max(0, min(1, (y - y0) / (y1 - y0)))
                v += 1.7 * math.exp(-((x - (x0 + (x1 - x0) * t)) / 1.7) ** 2)
            v += 1.6 * gauss(x, y, CX, 96, 2.6, 3.2)                       # adam's apple
        v -= 1.1 * gauss(x, y, CX, 106.5, 2.2, 1.8)                        # sternal notch
        return v
    cut = (.05, .44, .8, .96) if not dim else (.25, .6, .9, 2)
    relief(c, neck, sk, h, cuts=cut)
    # the jaw casts a shadow that follows its curve
    bottom = {}
    for (x, y) in face:
        bottom[x] = max(bottom.get(x, -1), y)
    for (x, y) in neck:
        if (x, y) in faceset or x not in bottom:
            continue
        k = y - bottom[x]
        fx = x + .5 - CX
        L = (5 if fem else 7) + (3 if fx > 0 else 0) + (2 if fx > nh * .5 else 0)
        if 0 < k <= L:
            c.set(x, y, sk[0] if k <= L * (.3 if fem else .62) else sk[1])
    return neck


def closeup(rig, expr='menace', glow=None, tilt=0, mouth=None):
    s = rig.s
    fem = rig.f
    sk = list(rig.skin)
    sk[0] = mix(sk[0], (122, 44, 48), .4)    # warm the shadow steps: red-brown, not olive
    sk[1] = mix(sk[1], (176, 92, 80), .28)
    hr = rig.hair
    D, d, B, Lt, LL = hr
    st, hat = s.get('hair_style'), s.get('hat')
    my = 79 if fem else 80
    c = Canvas(128, 128)
    # ---- back hair
    if st == 'long_wavy':
        m = set()
        for y in range(4, 128):
            half = 50 * math.sqrt(max(0, 1 - ((52 - y) / 50) ** 2)) if y < 52 else 50 + 2 * math.sin(y / 7)
            m |= {(x, y) for x in range(int(63.5 - half), int(64.5 + half))}
        form(c, m, [D, D, d, B, Lt], 14)
        for x0 in (18, 26, 100, 108):
            for y in range(60, 128):
                c.set(x0 + 2.4 * math.sin(y / 7), y, D if x0 > 63 else d)
    if st == 'topknot':
        sball(c, 63.5, 5, 16, 12, hr, spec=.7)
    # ---- shoulders + outfit
    t = rig.cloak if (st == 'hood' or s.get('top_style') == 'cloak') else rig.top
    stt = s.get('top_style')
    sh_m = mask_ellipse(63.5, 134, 68 if not fem else 63, 32)
    sball(c, 63.5, 134, 68 if not fem else 63, 32, t, hi=.45, lo=-.2, deep=-.75)
    # ---- face mask (coverage >= .5) + soft edge pixels where the jaw curve steps
    face, edge = set(), {}
    for y in range(12, 100):
        for x in range(18, 110):
            hw = _hw(y + .5, fem)
            if hw < 0:
                continue
            cov = hw - abs(x + .5 - CX) + .5
            if cov >= .5:
                face.add((x, y))
            elif cov > .12 and y > 62:
                edge[(x, y)] = cov
    faceset = set(face)
    # ---- neck: over the shoulders, under every collar / neckline drawn next
    horror = st == 'horror_long'
    neck = _neck(c, sk, fem, face, faceset, dim=horror)
    chest = set()
    if stt in ('suit', 'coat'):
        shr = ramp(s.get('shirt', '#e8e2d6')); ti = ramp(s.get('tie', '#8a1d22'))
        form(c, mask_poly([(44, 106), (84, 106), (72, 128), (56, 128)]), shr, 4)
        form(c, mask_poly([(57, 108), (70, 108), (68, 128), (59, 128)]), ti, 4)
        form(c, mask_poly([(57, 108), (70, 108), (68, 115), (59, 115)]), ti, 2, cuts=(-.3, .1, .5, .9))
        c.line(42, 106, 57, 128, t[3]); c.line(43, 106, 58, 127, t[4])
        c.line(85, 106, 70, 128, t[0])
        if stt == 'suit' and s.get('pinstripe'):
            for x in range(4, 124, 6):
                for y in range(104, 128):
                    if c.get(x, y) in t[1:4]:
                        c.set(x, y, t[3] if x < 63 else t[2])
    elif stt == 'armor':
        m = rig.metal
        for cx_, R_ in ((20, m), (107, dark_ramp(m))):
            form(c, mask_ellipse(cx_, 121, 21, 13), R_, 7, cuts=(-.15, .28, .66, .9))
            c.line(cx_ - 18, 122, cx_ + 18, 118, R_[0])
            for x in (cx_ - 10, cx_ + 10):
                c.set(x, 116, R_[4]); c.set(x + 1, 117, R_[0])
        a = rig.accent
        for x in range(40, 88):
            y = 112 + (abs(x - 63.5) / 24) ** 2 * 3
            c.set(x, y, a[3]); c.set(x, y + 1, a[2]); c.set(x, y + 2, a[1])
    elif stt == 'robe':
        a = rig.accent
        c.line(40, 106, 64, 128, a[2], 3); c.line(87, 106, 64, 128, a[1], 3); c.line(41, 106, 64, 126, a[4])
    elif stt == 'jacket':
        n = ramp(s.get('neon', '#00f0ff'))
        col = mask_poly([(34, 100), (93, 100), (90, 112), (37, 112)])
        if fem:      # open V neckline: collarbones show
            v = mask_poly([(49, 99), (78, 99), (63.5, 119)])
            col -= v
            chest = {q for q in v if q in sh_m or q[1] >= 99}
        form(c, col, t, 4)
        c.line(34, 100, 49, 100, n[3]); c.line(78, 100, 93, 100, n[2])
        if fem:
            c.line(49, 100, 62, 117, n[3]); c.line(78, 100, 65, 117, n[2])
        c.line(32, 116, 48, 124, n[3]); c.line(95, 116, 79, 124, n[2])
    elif stt == 'hoodie':
        ring = mask_ellipse(63.5, 112, 46, 13) - mask_ellipse(63.5, 108, 26, 8)
        form(c, ring, t, 6)
        c.line(52, 116, 50, 128, rig.accent[2]); c.line(75, 116, 77, 128, rig.accent[1])
    elif stt == 'dress':
        a = rig.accent
        for x in range(30, 98):
            y = 114 + 3 * math.sin(abs(x - 63.5) / 34 * math.pi)
            c.set(x, y, WHITE if x % 3 else EYEW); c.set(x, y + 1, a[3] if x % 3 == 1 else t[2])
            for yy in range(int(y) - 1, 99, -1):
                if c.get(x, yy) in t:
                    c.set(x, yy, None)
        chest = {q for q in sh_m if c.get(*q) is None and q[1] < 118}
    if chest:
        _chest(c, chest | {q for q in neck if q[1] >= 101 and q not in faceset and (stt == 'dress' or q in chest)}, sk, fem)
    # ---- ears
    for sg, R_ in ((-1, sk), (1, dark_ramp(sk))):
        ex = CX + sg * (_hw(58, fem) + .5)
        form(c, mask_ellipse(ex, 59, 6, 9.5), R_, 4)
        c.line(ex - sg, 54, ex - sg * 2, 64, R_[0]); c.line(ex, 56, ex, 62, R_[1])
        if fem:
            sball(c, ex, 70, 1.8, 1.8, rig.accent, spec=.5)
    # ---- face
    fcuts = (-.12, .3, .6, .84) if not fem else ((0, .5, .9, .99) if horror else (-.3, .26, .6, .84))
    idx = relief(c, face, sk, _face_h(fem, my), cuts=fcuts)
    for (x, y), cov in edge.items():
        side = sk[0] if x > CX else sk[1]
        c.set(x, y, mix(side, OUT, .55 - cov * .5))
    g = ramp(glow) if glow else rig.eye
    late = st in ('hood', 'horror_long') or hat in ('hood', 'fedora', 'beanie')
    if not late:
        _hair(c, rig, st, hat, expr, g, face)
        _hair_shadow(c, sk, face)
    for side, x0 in (('L', EYE_X[0]), ('R', EYE_X[1])):
        _eye(c, x0, EYE_Y, side, expr, g, glow is not None, rig, sk)
    # ---- nose details on top of the relief: tip light, nostrils, cast shadow to the lower right
    c.set(62, 66, sk[4]); c.set(62, 67, sk[4]); c.set(63, 67, sk[3])
    for x, y in ((59, 70), (60, 71), (61, 71)):
        c.set(x, y, mix(sk[0], LASH, .25))
    for x, y in ((66, 71), (67, 71), (68, 70)):
        c.set(x, y, mix(sk[0], LASH, .35))
    c.line(69, 69, 71, 72, sk[0]); c.line(64, 73, 70, 73, sk[1])
    _mouth(c, mouth or expr, sk, fem, my)
    if s.get('scar'):
        c.line(84, 28, 94, 66, (176, 70, 70)); c.line(85, 28, 95, 66, sk[0]); c.line(83, 30, 92, 64, mix(sk[2], (255, 210, 210), .4))
        for k in range(5):
            c.line(84 + k * 2, 34 + k * 7, 89 + k * 2, 32 + k * 7, mix(sk[1], (230, 160, 160), .4))
    if s.get('mask'):
        _bandana(c, s['mask'], face, fem)
    if s.get('cyber_arm') or s.get('neon'):
        n = ramp(s.get('neon', '#00f0ff'))
        c.line(98, 56, 98, 78, n[3]); c.line(97, 78, 92, 83, n[4]); c.rect(100, 54, 101, 55, n[2]); c.set(99, 66, n[4])
    if late:
        _hair(c, rig, st, hat, expr, g, face)
        if hat != 'fedora' and not horror:
            _hair_shadow(c, sk, face)
    if st not in ('hood', 'horror_long') and hat not in ('hood',):
        for side, x0 in (('L', EYE_X[0]), ('R', EYE_X[1])):
            _brow(c, x0, EYE_Y, side, expr, rig)
    despeck(c)
    out = c.outline(OUT)
    if glow:   # smooth eye-glow bleed (after the outline): three soft rings, no dither
        gl = g
        src = [(x, y) for y in range(34, 66) for x in range(24, 104) if out.get(x, y) in (gl[3], gl[4])]
        srcset = set(src)
        for y in range(28, 72):
            for x in range(18, 110):
                if (x, y) in srcset or out.get(x, y) is None:
                    continue
                dd = min((abs(x - a) + abs(y - b) for a, b in src if abs(x - a) < 5 and abs(y - b) < 5), default=9)
                if dd <= 4:
                    out.set(x, y, mix(out.get(x, y), gl[3], (.5, .34, .2, .1)[dd - 1]))
    return out


def _bandana(c, col, face, fem):
    """Cloth mask over nose + mouth: drapes from the nose bridge, two tension folds, soft hem; no specks."""
    mk = ramp(col)
    top = lambda x: 63 - 2.5 * math.exp(-((x + .5 - CX) / 7) ** 2)
    q = {(x, y) for (x, y) in face if y >= top(x)}
    q |= {(x, y) for y in range(84, 120) for x in range(30, 98) if abs(x + .5 - CX) <= 26.5 - (y - 84) * .1 - max(0, y - 112) ** 2 * .25}

    def h(x, y):
        hw = max(_hw(min(y, 96), fem), 14)
        u = max(-1.0, min(1.0, (x - CX) / (hw + 3)))
        v = 20 * math.sqrt(1 - u * u)
        v += 5.0 * math.exp(-((x - CX) / 7) ** 2) * max(0, 1 - (y - 64) / 26)      # tented over the nose
        for sg, sh in ((-1, 0), (1, 1)):                                           # tension folds from the bridge
            x0, y0, x1, y1 = CX + sg * 5, 66, CX + sg * (17 + sh), 98
            t = max(0, min(1, (y - y0) / (y1 - y0)))
            xc = x0 + (x1 - x0) * (t ** .8)
            v -= 1.8 * math.exp(-((x - xc) / 1.6) ** 2) * (y > y0)
        v -= 1.4 * math.exp(-((y - (90 + .02 * (x - CX) ** 2)) / 1.6) ** 2)         # sag fold under the chin
        return v
    relief(c, q, mk, h, cuts=(-.2, .3, .7, .92))
    for x in range(20, 108):                                                       # hem catches the light
        y = top(x)
        if (x, int(y + .5)) in q:
            c.set(x, y + .5, mk[3] if x < 80 else mk[2])


def _arc(c, pts, col):
    for a, b in zip(pts, pts[1:]):
        c.line(a[0], a[1], b[0], b[1], col)


def _hair_shadow(c, sk, face):
    """Hair casts a soft shadow onto the forehead/temples: skin directly under a hair pixel darkens (3-4 px)."""
    skin = set(sk)
    for x in range(20, 108):
        for y in range(4, 70):
            if c.get(x, y) not in skin and c.get(x, y) is not None and c.get(x, y + 1) in skin and (x, y + 1) in face:
                for k, col in ((1, sk[0] if x > 80 else mix(sk[0], sk[1], .5)), (2, sk[1]), (3, sk[1] if x > 70 else None)):
                    if col and c.get(x, y + k) in skin:
                        c.set(x, y + k, col)
                break


def _lid(x0, w, side, k):
    """Upper-lid y offset at column k (0 = outer corner) for an almond eye (19-px units; scaled by the caller)."""
    t = k / (w - 1)
    return 4.5 - 4.2 * math.sin(math.pi * (t * .9 + .05)) + t * 1.2


def _eye(c, x0, y0, side, expr, g, glowing, rig, sk):
    """23 x ~21 anime eye: x0 = leftmost column, y0 = top row. Outer corner on the outside."""
    W_ = EW
    e = W_ / 19
    fem = rig.f
    X = (lambda k: x0 + k) if side == 'L' else (lambda k: x0 + W_ - 1 - k)
    if st_closed(expr):
        for k in range(W_):
            tt = k / (W_ - 1)
            yy = y0 + e * (9 - 6 * math.sin(math.pi * tt)) if expr == 'happy' else y0 + e * (8 + 3.5 * math.sin(math.pi * tt))
            c.set(X(k), yy, LASH); c.set(X(k), yy + 1, LASH)
            if expr != 'happy':
                c.set(X(k), yy - 3, sk[1])
                if 3 < k < W_ - 3:
                    c.set(X(k), yy + 3, sk[1])
        if fem and expr != 'happy':
            for j in range(1, 4):
                c.set(X(-j), y0 + e * 9 + j * .8, LASH)
        return
    top = [y0 + e * _lid(x0, 19, side, k * 18 / (W_ - 1)) for k in range(W_)]
    bot = [y0 + e * (14.5 - 2.6 * math.sin(math.pi * (k / (W_ - 1))) - (k / (W_ - 1)) * .5) for k in range(W_)]
    if expr == 'shock' or expr == 'crazy':
        top = [v - 1.5 * e for v in top]; bot = [v + 1 * e for v in bot]
    if expr in ('smile', 'grin', 'happy'):
        bot = [v - 2 * e for v in bot]
    ic = round(11 * e) if expr not in ('shock', 'crazy') else round(10 * e)       # iris centre column (toward the nose)
    irx, iry = (5.6 * e, 6.6 * e) if expr not in ('shock', 'crazy') else ((3.6 * e, 4.2 * e) if expr == 'shock' else (2.4 * e, 2.8 * e))
    iy = y0 + 9 * e
    for k in range(W_):
        for yy in range(int(top[k]) + 1, int(bot[k]) + 1):
            x = X(k)
            dx, dy = (k - ic), (yy + .5 - iy)
            r = (dx / irx) ** 2 + (dy / iry) ** 2
            if r <= 1:
                band = (yy + .5 - (iy - iry)) / (2 * iry)
                col = g[0] if band < .22 else (g[1] if band < .42 else (g[2] if band < .66 else (g[3] if band < .86 else g[4])))
                if r > .8:
                    col = g[0] if band < .66 else g[1]                         # limbal ring
                pr = (dx / (irx * .42)) ** 2 + (dy / (iry * .5)) ** 2
                if pr <= 1:
                    col = g[4] if glowing else (PUPIL if expr != 'crazy' else (20, 8, 16))
                if glowing and pr <= .35:
                    col = (255, 255, 255)
            else:
                col = EYEW if yy <= top[k] + 2.5 else WHITE
                if expr == 'crazy' and k in (2, 3, 19, 20) and abs(yy - iy) < 3:
                    col = (226, 120, 130)                                      # bloodshot corners
            c.set(x, yy, col)
    if not glowing and expr != 'crazy':                       # catch-lights: a 3x3 key + a small fill
        hk = ic - 3
        for dx in range(3):
            for dy in range(3):
                if (dx, dy) != (2, 2):
                    c.set(X(hk + dx), iy - 5 + dy, WHITE)
        for dx in (2, 3, 4):
            c.set(X(ic + dx - 1), iy + 4, mix(g[4], WHITE, .5))
    # upper lash line: thick, tapering toward the inner corner, outer flick
    for k in range(W_):
        th = 3 if k < W_ * .7 else 2
        if not fem and k > 3:
            th -= 1
        for j in range(th):
            c.set(X(k), top[k] - j + .5, LASH)
    fl = 5 if fem else 2
    for j in range(fl):
        c.set(X(-1 - j), top[0] + j * .6 + .5, LASH); c.set(X(-1 - j), top[0] + j * .6 - .5, LASH)
    if fem:
        for k in (1, 4, 7):
            c.set(X(k - 1), top[k] - 3, LASH); c.set(X(k - 2), top[k] - 4, LASH)
    for k in range(3, W_ - 2):                                # lid crease
        c.set(X(k), top[k] - (6 if fem else 5), sk[1])
    for k in range(2, W_ - 1):                                # lower lash line
        if k % 6 != 5:
            c.set(X(k), bot[k] + 1, sk[0] if k < W_ - 4 else sk[1])
    if fem:
        c.set(X(1), bot[1] + 1, LASH); c.set(X(2), bot[2] + 1, LASH)
    c.set(X(W_ - 1), top[-1] + 2, (210, 140, 150)); c.set(X(W_ - 1), top[-1] + 3, (190, 120, 132))    # tear duct
    if expr in ('menace', 'angry'):                           # heavy lid slanting down to the inner corner
        for k in range(W_):
            cut = top[k] + 2.5 * e + (k / (W_ - 1)) * 7 * e
            for yy in range(int(top[k]) - 2, int(cut) + 1):
                c.set(X(k), yy, LASH)
        for k in range(3, W_ - 2):
            c.set(X(k), bot[k] + 2, sk[1])
    elif expr in ('sad', 'tearful'):
        for k in range(W_):
            cut = top[k] + 1 + ((W_ - 1 - k) / (W_ - 1)) * 3.5 * e
            for yy in range(int(top[k]), int(cut) + 1):
                c.set(X(k), yy, LASH)
        c.set(X(ic - 3), bot[ic] - 1, WHITE); c.set(X(ic - 2), bot[ic] - 1, WHITE)
        if expr == 'tearful':
            tc = (150, 210, 255)
            c.line(X(5), bot[5] + 2, X(4), bot[5] + 22, tc); c.line(X(6), bot[5] + 2, X(5), bot[5] + 19, (220, 240, 255))
            c.rect(X(4) - 1, bot[5] + 23, X(4) + 1, bot[5] + 24, (110, 180, 245))


def _brow(c, x0, y0, side, expr, rig):
    br = mix(rig.hair[0], LASH, .4)
    W_ = EW
    e = W_ / 19
    X = (lambda k: x0 + k) if side == 'L' else (lambda k: x0 + W_ - 1 - k)
    by = y0 - 6 * e
    pts = {'angry': ((-2, -4), (9, 0), (19, 5)), 'menace': ((-2, -4), (9, 0), (19, 5)),
           'sad': ((-1, 2), (9, 0), (19, -5)), 'tearful': ((-1, 2), (9, 0), (19, -5)),
           'shock': ((-2, 0), (7, -5), (19, -3)), 'crazy': ((-2, -1), (7, -6), (19, -4))}.get(expr, ((-2, 1), (6, -2), (19, 0)))
    wi, wo = (3.4, 1.2) if rig.f else (5.4, 2.6)              # thick at the inner end, tapered outward
    (ax, ay), (mx, my), (bx, byy) = pts
    lock(c, (X(bx * e), by + byy * e), (X(mx * e), by + my * e), (X(ax * e), by + ay * e), wi, wo,
         [br, br, br, mix(br, rig.hair[1], .5), br], tipdark=False)


def _mouth(c, m, sk, fem, cy=80):
    lip = ramp(mix(sk[2], (206, 86, 104), .5)) if fem else [sk[0], sk[0], sk[1], sk[2], sk[3]]
    line = mix(sk[0], (90, 30, 40), .3)
    ws = .78 if fem else 1.0                                  # mouth width scale
    X = lambda x: CX + (x - CX) * ws
    if m in ('neutral', 'sad', 'angry', 'whisper'):
        curve = {'neutral': .0, 'sad': -2.2, 'angry': -1.5, 'whisper': 0}[m]
        w = (9 if m != 'whisper' else 4) * (.9 if fem else 1)
        _arc(c, [(63.5 + k, cy + curve * (1 - (k / w) ** 2)) for k in [i * .5 for i in range(int(-w * 2), int(w * 2) + 1)]], line)
        c.set(63.5 - w - 1, cy + 1, sk[1]); c.set(63.5 + w + 1, cy + 1, sk[0])          # mouth corners
        if m == 'whisper':
            c.rect(61, cy, 66, cy + 1, DARK)
        form(c, mask_ellipse(63.5, cy + 3, 6.5 if fem else 5, 2.2 if fem else 1.4), lip, 2, cuts=(-.5, .2, .8, 2))
        if fem:
            c.line(58, cy - 1, 62, cy - 1, lip[1]); c.line(65, cy - 1, 69, cy - 1, lip[0])    # upper lip
    elif m in ('smile', 'closed', 'tearful', 'smirk'):
        w = 11 * (.85 if fem else 1)
        _arc(c, [(63.5 + k, cy - 2.2 + 3.2 * (1 - (k / w) ** 2) - (2.2 * k / w if m == 'smirk' else 0))
                 for k in [i * .5 for i in range(int(-w * 2), int(w * 2) + 1)] if not (m == 'smirk' and k < -6)], line)
        c.set(63.5 - w - 1, cy - 3, sk[1]); c.set(63.5 + w + 1, cy - 3 - (2 if m == 'smirk' else 0), sk[0])   # dimples
        form(c, mask_ellipse(63.5, cy + 4, 6, 1.8), lip, 2, cuts=(-.5, .2, .8, 2))
    elif m == 'happy':
        q = mask_poly([(X(51), cy - 2), (X(76), cy - 2), (X(70), cy + 8), (X(57), cy + 8)])
        flatpaint(c, q, DARK)
        flatpaint(c, mask_ellipse(63.5, cy + 6, 6 * ws, 3), (196, 90, 100))
        c.rect(X(53), cy - 2, X(74), cy, WHITE); c.line(X(55), cy + 1, X(72), cy + 1, (210, 206, 210))
        c.line(X(51), cy - 3, X(76), cy - 3, line); c.line(X(57), cy + 10, X(70), cy + 10, lip[2] if fem else sk[1])
    elif m in ('grin', 'menace', 'crazy'):
        q = mask_poly([(X(40), cy - 9), (X(87), cy - 9), (X(81), cy + 6), (X(46), cy + 6)])
        flatpaint(c, q, DARK)
        up = mask_poly([(X(41), cy - 9), (X(86), cy - 9), (X(84.5), cy - 4), (X(42.5), cy - 4)])
        lo = mask_poly([(X(47), cy), (X(80), cy), (X(79), cy + 4.5), (X(48), cy + 4.5)])
        flatpaint(c, up, WHITE); flatpaint(c, lo, (214, 208, 212))
        for (x, y) in up:
            if (x, y + 1) not in up:
                c.set(x, y, (210, 206, 214))
        for (x, y) in lo:
            if (x, y - 1) not in lo:
                c.set(x, y, (236, 232, 232))
            elif (x, y + 1) not in lo:
                c.set(x, y, (176, 168, 178))
        for k in range(-3, 4):                                # tooth gaps: short notches at the gum line only
            x = CX + k * 6.5 * ws
            c.set(x, cy - 9, (170, 162, 174)); c.set(x, cy - 8, (196, 190, 200)); c.set(x, cy + 4, (150, 140, 150))
        if m == 'menace':                                   # fangs
            for sg in (-1, 1):
                fx = CX + sg * 15.5 * ws
                c.poly([(fx - 3.5, cy - 4), (fx + 3.5, cy - 4), (fx, cy + 3)], WHITE)
                c.line(fx + 2.5, cy - 3, fx + .5, cy + 2, (190, 186, 196))
        if m == 'crazy':
            flatpaint(c, mask_ellipse(63.5, cy + 2, 9 * ws, 3), (190, 80, 96))
        c.line(X(36), cy - 13, X(41), cy - 9, line); c.line(X(91), cy - 13, X(86), cy - 9, line)
        c.line(X(48), cy + 8, X(79), cy + 8, sk[1])
    elif m == 'shock':
        flatpaint(c, mask_ellipse(63.5, cy + 2, 7.5 * ws, 7), DARK)
        flatpaint(c, mask_ellipse(63.5, cy + 6, 4.6 * ws, 2.6), (196, 90, 100))
        c.rect(X(59), cy - 4, X(68), cy - 3, WHITE)


def _horror_hair(c, rig, g, face):
    """Curtain of blue-black hair with an uneven gap: one staring eye, a slice of grin, a shadowed neck."""
    import random
    k0, k1, k2, k3, k4 = (7, 6, 11), (14, 13, 22), (23, 22, 36), (36, 37, 58), (66, 72, 104)
    sk = rig.skin
    _eye(c, 53, 43, 'R', 'neutral', g, False, rig, sk)
    for k in range(4, 19):                                  # sunken, bruised under-eye
        y = 43 + 19.5 - 1.6 * math.sin(math.pi * k / 22)
        c.set(53 + k, y + 1, mix(sk[1], (70, 76, 120), .35)); c.set(53 + k, y + 2, mix(sk[2], (90, 96, 140), .25))
    ox = 64.5

    def hwo(y):
        if y < 36:
            return -1
        if y < 42:
            return 10.5 * math.sqrt(max(0, 1 - ((42 - y) / 6.5) ** 2))
        return 10.5 if y < 86 else max(5.5, 10.5 - (y - 86) * .36)
    jl = lambda y: 1.5 * math.sin(y / 6.3 + .7) + 1.1 * math.sin(y / 2.9 + 2.0)
    jr = lambda y: 1.4 * math.sin(y / 7.1 + 2.4) + 1.0 * math.sin(y / 3.3 + .4)

    def gap(x, y):
        w = hwo(y + .5)
        return w > 0 and ox - w + jl(y) <= x + .5 <= ox + w + jr(y)
    half = lambda y: 41 + (y - 44) * .16 + 1.6 * math.sin(y / 9)
    tip = lambda x: 108 + 2 * math.sin(x / 6.1)
    mass = {q for q in mask_ellipse(63.5, 48, 41, 40)} |            {(x, y) for y in range(44, 128) for x in range(0, 128) if abs(x + .5 - 63.5) <= half(y) and y <= tip(x)}
    mass = {q for q in mass if not gap(*q)}
    flatpaint(c, mass, k1)
    inm = lambda x, y: (x, y) in mass
    rng = random.Random(1313)
    A, Bq = [k0, k0, k2, k3, k3], [k0, k0, k1, k2, k2]
    for sg in (-1, 1):
        for i in range(15):
            rx = ox + sg * (5 + i * 3.3 + rng.uniform(-1, 1))
            ry = 10 + i * .9 + rng.uniform(0, 3)
            tx = rx + sg * rng.uniform(-1, 6)
            ty = 110 + rng.uniform(4, 18)
            ct = ((rx + tx) / 2 + rng.uniform(-4, 4), (ry + ty) / 2)
            lock(c, (rx, ry), ct, (tx, ty), rng.uniform(5.5, 8), 1.2, A if i % 2 else Bq, tipdark=False,
                 cond=lambda x, y: (x, y) in mass or (y > 100 and not gap(x, y)))
        lock(c, (ox, 9), (ox + sg * 14, 13), (ox + sg * 13, 40), 11, 5, A, cond=inm)          # parting sweeps
    for p0, ct, p1 in (((55, 30), (61, 52), (57, 76)), ((75, 34), (70, 58), (76, 84)), ((58, 84), (62, 92), (59, 104))):
        lock(c, p0, ct, p1, 3, 1, A, tipdark=False)                                         # stray strands over the face
    for (x, y) in mass:                                     # rim light: outer left edge + the gap edge facing the light
        if y < 104 and (x - 1, y) not in mass and c.get(x - 1, y) is None and x < 64:
            c.set(x, y, k4); c.set(x + 1, y, k3)
        elif 30 < y < 100 and x > ox and gap(x - 1, y) and not gap(x, y):
            c.set(x, y, k3)
    for y in range(90, 128):                                # neck in the hair's shadow
        for x in range(50, 80):
            if gap(x, y) and c.get(x, y) is not None and (not gap(x - 3, y) or not gap(x + 3, y) or y < 98):
                c.set(x, y, mix(c.get(x, y), (20, 18, 32), .4))


def _crown_h(cx, rx, ycrease, dent_dx, dent_y, k):
    """Felt hat crown height: one rounded form, a centre pinch crease (upper part) and two side dents."""
    def h(x, y):
        u = max(-1.0, min(1.0, (x - cx) / rx))
        v = 14 * math.sqrt(1 - u * u)
        v -= 3.0 * math.exp(-((x - cx) / k) ** 2) * max(0.0, min(1.0, (ycrease - y) / 6))
        for sg in (-1, 1):
            v -= 1.3 * gauss(x, y, cx + sg * dent_dx, dent_y, k * 2.2, k * 3.4)
        return v
    return h


def _sideburns(c, rig, y0):
    """Hair tucked under a hat brim / cuff: tapered locks down the temples (no flat blocks)."""
    h, hr = rig.hair, dark_ramp(rig.hair)
    for sg, R_ in ((-1, h), (1, hr)):
        x0 = 63.5 + sg * 35
        lock(c, (x0, y0), (x0 + sg * 2, y0 + 14), (x0 - sg * 2, y0 + 30), 9, 2, R_)
        lock(c, (x0 + sg * 3, y0), (x0 + sg * 5, y0 + 12), (x0 + sg * 2, y0 + 24), 6, 1.5, R_)


_fringe = lambda x, y: y < 51 or x < 29 or x > 98     # fringe tips stop above the lower lids


def _hair(c, rig, st, hat, expr, g, face):
    D, d, B, Lt, LL = rig.hair
    hr = dark_ramp(rig.hair)
    h = rig.hair

    def cap(ymax=34, sides=70, R=None, cuts=(-.25, .3, .72, .95)):
        m = mask_ellipse(63.5, 50, 42, 40, cond=lambda x, y: y <= ymax)
        if sides:
            m |= {(x, y) for y in range(26, sides) for x in list(range(20, 30)) + list(range(98, 108))
                  if ((x + .5 - 63.5) / 42) ** 2 + ((y + .5 - 50) / 52) ** 2 <= 1}
        form(c, m, R or h, 16, cuts=cuts)
        return m

    def ring(a0=212, a1=258):
        for ang in range(a0, a1):
            if (ang // 4) % 4 == 3:
                continue
            a = math.radians(ang)
            x, y = 63.5 + 31 * math.cos(a), 50 + 29 * math.sin(a)
            c.set(x, y, LL if (ang // 4) % 4 == 1 else Lt); c.set(x + 1, y, Lt); c.set(x + 1, y + 1, B)

    if st == 'hood' or hat == 'hood':
        cl = rig.cloak
        void = lambda x, y: ((x + .5 - 63.5) / 38) ** 2 + ((y + .5 - 62) / 42) ** 2 <= 1
        hood = {q for q in mask_ellipse(63.5, 58, 62, 66) if not void(*q)}
        form(c, hood, cl, 16)
        for q in mask_ellipse(63.5, 62, 42, 46):
            if not void(*q) and q[1] < 92:
                c.set(q[0], q[1], cl[0] if q[0] > 58 else cl[1])
        c.line(12, 44, 32, 8, cl[3], 2); c.line(18, 50, 36, 12, cl[4])
        for (x, y) in mask_ellipse(63.5, 62, 38, 42):
            yy = y - 20
            c.set(x, y, (24, 18, 34) if yy < 4 else ((16, 12, 24) if yy < 14 else (10, 8, 16)))
        for x0, side in ((40, 'L'), (76, 'R')):
            q = mask_ellipse(x0 + 6, 56, 8.5, 4.6)
            for (x, y) in q:
                dd = ((x + .5 - x0 - 6) / 8.5) ** 2 + ((y + .5 - 56) / 4.6) ** 2
                c.set(x, y, g[4] if dd < .25 else (g[3] if dd < .6 else g[2]))
            if expr in ('menace', 'angry'):
                for k in range(16):
                    yy = 50 + (k / 15 * 6 if side == 'L' else (15 - k) / 15 * 6)
                    for j in range(3):
                        c.set(x0 - 2 + k, yy - j, (16, 12, 24))
        if expr in ('menace', 'grin', 'crazy'):
            for x in range(40, 88):
                yy = 80 - (abs(x + .5 - 63.5) / 24) ** 2 * 5
                c.set(x, yy, (220, 215, 205) if x % 3 else (160, 150, 150))
                c.set(x, yy + 1, (220, 215, 205) if x % 3 == 1 else (60, 20, 30))
                c.set(x, yy + 2, (60, 20, 30))
        return
    if st == 'horror_long':
        _horror_hair(c, rig, g, face)
        return
    if hat == 'fedora':
        hc = rig.hatc
        _sideburns(c, rig, 34)
        brim = mask_ellipse(63.5, 30, 66, 11)
        form(c, brim, hc, 8, cuts=(-.4, .2, .7, .93))
        crown = {(x, y) for x in range(26, 102) for y in range(0, 30)
                 if abs(x + .5 - 63.5) <= 37 - max(0, 10 - y) * .9 and y >= 2 + 3 * math.exp(-((x - 63.5) / 6) ** 2) + 9 * (abs(x + .5 - 63.5) / 37) ** 5}
        relief(c, crown, hc, _crown_h(63.5, 38, 22, 16, 10, 2.6), cuts=(-.25, .25, .66, .9))
        bm = {(x, y) for (x, y) in crown if 16 <= y <= 26}
        relief(c, bm, rig.accent, lambda x, y: 10 * math.sqrt(max(0, 1 - ((x - 63.5) / 38) ** 2)), cuts=(-.3, .3, .8, 2))
        c.line(27, 16, 100, 16, rig.accent[3] if False else mix(rig.accent[2], hc[0], .5))
        c.rect(32, 17, 39, 26, rig.accent[1]); c.line(32, 17, 39, 17, rig.accent[3])
        for y in range(36, 52):                                 # deep brim shadow over the eyes
            for x in range(20, 108):
                px = c.get(x, y)
                if px is not None and px not in hc and px not in rig.accent and (x, y) not in brim:
                    c.set(x, y, mix(px, (40, 24, 34), .5 if y < 44 else .28))
        return
    if hat == 'beanie':
        hc = rig.hatc
        _sideburns(c, rig, 38)
        dome = mask_ellipse(63.5, 40, 45, 40, cond=lambda x, y: y <= 30)
        form(c, dome, hc, 16)
        for x in range(22, 106, 5):
            for (xx, yy) in dome:
                if xx == x and yy > 6:
                    c.set(xx, yy, hc[1])
                    if (xx + 1, yy) in dome:
                        c.set(xx + 1, yy, hc[2] if c.get(xx + 1, yy) != hc[0] else hc[0])
        cuff = mask_poly([(16, 24), (111, 24), (112, 42), (15, 42)])
        form(c, cuff, dark_ramp(hc), 5, cuts=(-.4, .2, .7, .95))
        for x in range(16, 112, 3):
            c.line(x, 25, x, 41, hc[0] if x % 6 == 1 else hc[1])
        c.line(16, 24, 111, 24, hc[3]); c.line(15, 42, 112, 42, hc[0])
        c.line(36, 8, 54, 3, hc[4], 2)
        return
    if st == 'spiky':
        for tx, ty in ((14, 22), (30, 4), (50, -6), (70, -6), (92, 2), (112, 20)):
            rx_ = 63.5 + (tx - 63.5) * .4
            lock(c, (rx_, 34), ((rx_ + tx) / 2 - (4 if tx < 63 else -4), (34 + ty) / 2 + 4), (tx, ty), 26, 1, h if tx < 75 else hr)
        cap(ymax=32)
        ring()
        for bx, tip, lean in ((30, 62, -6), (44, 56, -4), (58, 54, -1), (72, 54, 2), (86, 56, 4), (99, 62, 6)):
            lock(c, (bx, 20), (bx + lean * .2, 38), (bx + lean, tip), 18, 1, h if bx < 70 else hr, cond=_fringe)
        lock(c, (22, 34), (16, 56), (20, 74), 12, 1, h); lock(c, (105, 34), (111, 56), (107, 74), 12, 1, hr)
    elif st == 'long_wavy':
        cap(ymax=36, sides=0)
        ring(215, 300)
        for p0, ct, p1, w0, R_ in (((80, 12), (50, 16), (24, 58), 22, h), ((78, 14), (54, 30), (44, 62), 18, h),
                                   ((84, 14), (70, 34), (62, 54), 14, h), ((86, 14), (100, 30), (102, 58), 16, hr),
                                   ((94, 18), (108, 34), (108, 66), 12, hr)):
            lock(c, p0, ct, p1, w0, 1, R_)
        for p0, ct, p1, w0, w1, R_ in (((22, 40), (14, 78), (22, 126), 16, 8, h), ((106, 40), (114, 78), (106, 126), 16, 8, hr)):
            lock(c, p0, ct, p1, w0, w1, R_, tipdark=False)
        if rig.s.get('flower'):
            f = ramp(rig.s['flower'])
            fx_, fy_ = 98, 18
            lock(c, (fx_ - 4, fy_ + 6), (fx_ - 12, fy_ + 14), (fx_ - 16, fy_ + 10), 6, 1, ramp('#5aa050'))
            for ang in range(-90, 270, 72):
                a = math.radians(ang)
                sball(c, fx_ + math.cos(a) * 6.5, fy_ + math.sin(a) * 6.5, 5.4, 5.4, f, spec=.75)
            for ang in range(-54, 306, 72):
                a = math.radians(ang)
                c.line(fx_ + math.cos(a) * 3, fy_ + math.sin(a) * 3, fx_ + math.cos(a) * 8, fy_ + math.sin(a) * 8, f[1])
            sball(c, fx_, fy_, 3.2, 3.2, ramp('#ffd860'), spec=.5)
    elif st == 'topknot':
        cap(ymax=30, cuts=(-.3, .25, .62, .88))
        c.rect(52, 0, 75, 3, D)
        a = rig.accent
        c.line(76, 0, 104, 6, a[3], 3); c.line(76, -1, 103, 5, a[4]); sball(c, 106, 7, 4, 4, a, spec=.6)
        lock(c, (63, 12), (40, 16), (24, 66), 24, 2, h)
        lock(c, (64, 12), (88, 16), (104, 66), 24, 2, hr)
        c.line(63, 10, 63, 22, D); c.line(64, 10, 64, 22, D)
        for k in range(3):
            c.line(56 - k * 7, 16, 36 - k * 4, 54, d); c.line(72 + k * 7, 16, 92 + k * 4, 54, D)
        c.line(46, 14, 30, 40, Lt)
        lock(c, (28, 56), (20, 80), (26, 104), 6, 1, h)
    elif st == 'messy':
        for p0, p1, w in (((30, 30), (6, 16), 22), ((98, 30), (122, 18), 22), ((58, 18), (52, -10), 22),
                          ((44, 22), (26, -2), 22), ((80, 20), (100, -4), 22)):
            ct = ((p0[0] + p1[0]) / 2 + 3, (p0[1] + p1[1]) / 2 + 4)
            lock(c, p0, ct, p1, w, 1, h if p1[0] < 66 else hr)
        cap(ymax=32)
        ring(218, 252)
        for bx, tip in ((24, 62), (34, 66), (44, 56), (56, 64), (68, 56), (80, 66), (92, 58), (102, 66)):
            lock(c, (bx, 20), (bx, 36), (bx + (-5 if bx < 63 else 5), tip), 15, 1, h if bx < 70 else hr, cond=_fringe)
        s_ = ramp(rig.s.get('streak', '#e8e8f0'))
        lock(c, (48, 14), (40, 34), (36, 62), 9, 1, s_)
    elif st == 'undercut':
        shaved = mix(D, rig.skin[1], .3)
        m = mask_ellipse(63.5, 50, 42, 40, cond=lambda x, y: y <= 34)
        m |= {q for q in mask_ellipse(63.5, 50, 39.5, 42) if 26 <= q[1] < 58 and q not in face}
        form(c, m, ramp(shaved), 6, cuts=(-.3, .3, .8, 2))
        top = mask_poly([(22, 34), (32, 10), (58, 0), (90, 4), (110, 22), (112, 44), (104, 70), (96, 46), (70, 34), (40, 36)])
        form(c, top, h, 12)
        for p0, ct, p1, w0 in (((30, 22), (74, 6), (108, 52), 12), ((40, 30), (80, 22), (102, 70), 10), ((26, 32), (54, 26), (80, 36), 8)):
            lock(c, p0, ct, p1, w0, 1, h)
        n = ramp(rig.s.get('neon', '#ff2fa0'))
        lock(c, (34, 14), (72, 2), (110, 32), 5, 1, n, tipdark=False)
        if rig.f:
            lock(c, (104, 40), (114, 70), (104, 96), 12, 1, hr)
    elif st == 'short':
        cap(ymax=32, sides=60)
        ring()
        for bx in (26, 40, 54, 68, 82, 96):
            lock(c, (bx, 22), (bx, 36), (bx + (4 if bx > 63 else -4), 46), 16, 1, h if bx < 70 else hr)
    elif st == 'slick':
        peak = lambda x: 30 + 7 * max(0, 1 - abs(x + .5 - 63.5) / 13)
        m = mask_ellipse(63.5, 50, 41, 40, cond=lambda x, y: y <= (peak(x) if 40 < x < 87 else 44 - abs(x + .5 - 63.5) * .0))
        m |= {(x, y) for y in range(30, 62) for x in list(range(22, 27)) + list(range(101, 106)) if y < 62 - (x in (22, 105)) * 6}
        form(c, m, h, 16, cuts=(-.3, .2, .62, .9))
        for x0, col in ((30, Lt), (40, LL), (50, B), (78, d), (92, D)):
            for k in range(40):
                from lib import bez
                x, y = bez((x0, peak(x0) - 1 if 40 < x0 < 87 else 44), (x0 + (x0 - 63.5) * .25, 22), (63.5 + (x0 - 63.5) * .5, 10), k / 39)
                if (int(x), int(y)) in m:
                    c.set(x, y, col); c.set(x + 1, y, col if x0 < 60 else B)
        sk = rig.skin
        sh = [mix(sk[1], D, .14), mix(sk[2], D, .12)]
        for (x, y) in face:                                     # flat five-o'clock shadow
            if y >= 76 and c.get(x, y) is not None and abs(x + .5 - 63.5) > 7 - (y - 88) * 2 and not (48 <= x <= 79 and 74 <= y <= 88):
                c.set(x, y, sh[0] if x > 74 else sh[1])
    else:   # npc styles: a plain shaded cap
        cap(ymax=32, sides=62)
        ring()
