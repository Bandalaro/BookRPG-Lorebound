"""Don Salvatore - five extra quit animations (wine toast, the ring, folded cards, the family toast, the car).
128x128 (HD art 2)."""
import math
from lib import Canvas, ramp, mix, mask_ellipse, mask_poly, mask_capsule, form, lock, relief
from rig import arm_pts, OUT, sball
from genres_b import F, P, wisp, prop, fit_items, CIGAR_TIP, cap_h, chain, sculpt, tube
import fx

WINE = ((70, 6, 22), (120, 12, 34), (168, 26, 46), (214, 70, 84))
GLASS = ((120, 140, 160), (176, 196, 210), (226, 238, 246))
GOLD = ramp('#d8a83a')
PAINT = ((6, 6, 10), (16, 16, 22), (28, 28, 38), (56, 58, 74), (120, 124, 142))
CHROME = ((70, 74, 88), (130, 136, 150), (196, 202, 214), (246, 248, 252))


def hand(pose, side='R', dx=0, dy=0):
    x, y = arm_pts(pose, side)[2]
    return x + 4 * dx, y + 4 * dy


def stamp(c, draw):
    """Draw a prop on its own layer, outline it like the rig does, lay it over c."""
    return prop(c, draw)


def wine_glass(c, x, y, fill=1.0):
    """Stemmed glass held at the stem (x, y): tulip bowl above, foot below the fingers."""
    def d(L):
        bowl = mask_ellipse(x, y - 14, 6.4, 7.4) - {(i, j) for (i, j) in mask_ellipse(x, y - 14, 6.4, 7.4) if j < y - 19}
        for (i, j) in bowl:
            L.set(i, j, GLASS[0] if abs(i + .5 - x) > 4.8 else GLASS[1])
        L.line(x - 5, y - 19, x + 5, y - 19, GLASS[2])                       # rim
        if fill > 0:                                                         # wine line drops as he drinks
            top = y - 15 + (1 - fill) * 6
            for (i, j) in bowl:
                if j >= top and abs(i + .5 - x) < 5.6:
                    L.set(i, j, WINE[1] if i > x + 1 else (WINE[2] if j > top else WINE[3]))
            L.line(x - 4, top, x + 4, top, WINE[3])
        L.line(x - 4, y - 18, x - 4, y - 12, GLASS[2]); L.set(x - 3, y - 18, (255, 255, 255))   # glint
        L.line(x, y - 7, x, y + 2, GLASS[1]); L.set(x, y - 6, GLASS[2])
        L.rect(x - 4, y + 3, x + 4, y + 4, GLASS[0]); L.line(x - 3, y + 3, x + 2, y + 3, GLASS[2])
    return stamp(c, d)


def card(L, cx, cy, ang, red=True, back=False):
    """A 14x20 playing card at centre (cx, cy), turned by ang degrees."""
    a = math.radians(ang)
    ux, uy, vx, vy = math.cos(a), math.sin(a), -math.sin(a), math.cos(a)
    pt = lambda s, t: (cx + ux * s + vx * t, cy + uy * s + vy * t)
    ink = (190, 30, 40) if red else (24, 22, 30)
    for (x, y) in mask_poly([pt(-7, -10), pt(7, -10), pt(7, 10), pt(-7, 10)]):
        s = (x + .5 - cx) * ux + (y + .5 - cy) * uy
        t = (x + .5 - cx) * vx + (y + .5 - cy) * vy
        if back:
            col = (150, 30, 40) if s < 4 else (120, 22, 32)
            if abs(s) < 5 and abs(t) < 8 and (int(s + 9) + int(t + 9)) % 4 == 0:
                col = (210, 170, 80)                                          # gold lattice back
        else:
            col = (240, 234, 220) if s < 4 else (204, 196, 182)
            if (s / 2.6) ** 2 + (t / 3.2) ** 2 <= 1:
                col = ink                                                      # centre pip
            if -6 < s < -3.6 and -9 < t < -5:
                col = ink if (int(s * 2) + int(t)) % 2 == 0 else col          # corner index
        if s < -6.2:
            col = (90, 70, 70) if not back else (80, 10, 20)
        if t < -9.2:
            col = (252, 250, 244) if not back else (190, 60, 70)
        L.set(x, y, col)


def sleeve_arm(L, x0, y0, x1, y1, suit):
    """A family member's arm reaching in from the box edge: suit sleeve, white cuff, hand at (x1, y1)."""
    s = ramp(suit)
    form(L, mask_capsule(x0, y0, x1, y1 + 3, 6.5, 4.6), s, 6)
    L.line(x0 + (x1 - x0) * .5, y0 + (y1 - y0) * .5 + 1, x0 + (x1 - x0) * .62, y0 + (y1 - y0) * .62 + 4, s[1])   # elbow crease
    ux = 1 if x1 > x0 else -1
    form(L, mask_ellipse(x1 - ux * 4, y1 + 2, 4.4, 6.4), ramp('#ece6da'), 3)
    form(L, mask_ellipse(x1, y1, 5.4, 6), ramp('#d6a47c'), 4)


LEATHER = [(10, 8, 12), (30, 20, 24), (48, 40, 50), (94, 100, 126), (172, 184, 214)]   # warm dark core, cool sheen
STONE = [(70, 4, 16), (128, 10, 30), (186, 24, 44), (236, 84, 96), (255, 196, 200)]


def ring_hand_art(suit):
    """Close-up: the Don's black-gloved right hand held out, back of the hand to camera, fingers drooping to
    the left; gold signet with a faceted ruby on the ring finger (at the screen centre, where the iris closes);
    white shirt cuff + gold cufflink, pinstriped sleeve with folds."""
    L = Canvas()
    G = LEATHER
    fingers = (  # knuckle -> PIP -> DIP -> tip, radii; index on top, little finger furthest back
        ((70, 37), (51, 37), (38, 41), (29, 47), (6.0, 5.4, 4.8, 4.1)),
        ((72, 47), (51, 49), (37, 55), (28, 62), (6.0, 5.4, 4.8, 4.1)),
        ((73, 57), (54, 61), (42, 67), (34, 73), (5.8, 5.2, 4.6, 4.0)),
        ((73, 66), (60, 71), (51, 76), (45, 81), (5.2, 4.6, 4.1, 3.5)))
    wrist = (93, 63)
    back = [cap_h(wrist[0] - 2 + k * 2, wrist[1] - 9 + k * 6, f[0][0] + 2, f[0][1], 8.5, 7.5, -1.5) for k, f in enumerate(fingers)]
    back_m = set()
    for k, f in enumerate(fingers):
        back_m |= mask_capsule(wrist[0] - 2 + k * 2, wrist[1] - 9 + k * 6, f[0][0] + 2, f[0][1], 8.5, 7.5)
    back_m |= mask_capsule(88, 62, 104, 80, 13)
    groups = [[(back_m, back[0]), (set(), back[1]), (set(), back[2]), (set(), back[3]),
               (set(), cap_h(88, 62, 104, 80, 13, 13, -1))]]
    groups += [chain(f[:4], f[4]) for f in reversed(fingers)]      # little finger first: index ends on top
    thumb = chain([(90, 50), (80, 38), (68, 30), (59, 29)], (7.5, 6.4, 5.4, 4.6))
    groups.append(thumb)
    bumps = []
    for f in fingers:
        bumps += [(f[0][0] - 1, f[0][1] - 1, 3.6, 3.6, 2.6), (f[1][0], f[1][1] - .5, 2.6, 2.8, 1.4),
                  (f[2][0], f[2][1] - .5, 2.2, 2.4, .9)]
    for k in range(3):                                             # the three raised seams ("points") of a dress glove
        a, b = (wrist[0] - 4, wrist[1] - 7 + k * 6), fingers[k][0]
        for t in (.3, .45, .6):
            bumps.append((a[0] + (b[0] - a[0]) * t + 2, a[1] + (b[1] - a[1]) * t + 3, 2.2, 1.0, .9))
    own = sculpt(L, groups, G, bumps, seam=G[0])
    # joint creases: two short arcs across each finger joint, light lip under
    for gi, f in zip((4, 3, 2, 1), fingers):
        for j in (1, 2):
            (x, y), r = f[j], f[4][j] * .7
            ux, uy = f[j + 1][0] - f[j - 1][0], f[j + 1][1] - f[j - 1][1]
            n = math.hypot(ux, uy); ux, uy = ux / n, uy / n
            for o in (-1.6, 1.4):
                for q in range(-int(r), int(r) + 1):
                    p = (round(x + ux * o - uy * q - .5), round(y + uy * o + ux * q - .5))
                    if own.get(p) == gi and abs(q) < r - (1 if o > 0 else 0):
                        L.set(*p, G[1] if o < 0 else G[2])
    # knuckle speculars: a short cool streak on the upper-left of each knuckle
    for f in fingers:
        x, y = f[0]
        L.line(x - 4, y - 3, x - 1, y - 4, G[4]); L.set(x - 4, y - 2, G[3]); L.set(x, y - 4, G[3])
        x, y = f[1]
        L.line(x - 2, y - 3, x, y - 3, G[3])
    L.line(71, 30, 78, 33, G[4]); L.line(61, 27, 65, 27, G[3])                  # thumb sheen
    # the signet ring on the ring finger: bevelled band + oval bezel + faceted stone
    (ax, ay), (bx, by) = fingers[2][0], fingers[2][1]
    ux, uy = bx - ax, by - ay; n = math.hypot(ux, uy); ux, uy = ux / n, uy / n
    cx, cy = ax + ux * 9, ay + uy * 9                                          # ~ (64, 59)
    for (x, y), o in own.items():
        if o != 2:
            continue
        s = (x + .5 - cx) * ux + (y + .5 - cy) * uy
        t = (x + .5 - cx) * -uy + (y + .5 - cy) * ux
        if abs(s) <= 2.6:
            a = t / 5.8
            L.set(x, y, GOLD[0] if abs(s) > 2.0 else GOLD[4] if -.75 < a < -.35 else GOLD[3] if a < .1 else GOLD[2] if a < .6 else GOLD[1])
    bez = mask_ellipse(cx - 1, cy - 1, 7.2, 6.6)
    relief(L, bez, GOLD, lambda x, y: 4 * math.sqrt(max(0, 1 - ((x - cx + 1) / 7.6) ** 2 - ((y - cy + 1) / 7) ** 2)))
    for (x, y) in mask_ellipse(cx - 1, cy - 1, 5.0, 4.5):                       # stone: table + 8 facets
        dx, dy = x + .5 - cx + 1, y + .5 - cy + 1
        rr = math.hypot(dx / 5.0, dy / 4.5)
        if rr < .42:
            col = STONE[3] if dx + dy < 0 else STONE[2]
        else:
            sec = int(((math.atan2(dy, dx) + math.pi) / (2 * math.pi)) * 8) % 8
            col = STONE[(2, 3, 3, 2, 1, 0, 0, 1)[sec]]
        L.set(x, y, col)
    L.set(cx - 3, cy - 3, STONE[4]); L.set(cx - 2, cy - 3, STONE[4]); L.set(cx - 3, cy - 2, STONE[3])
    L.set(cx - 7, cy - 4, GOLD[4]); L.set(cx - 6, cy - 6, GOLD[4])
    # shirt cuff (white, double French cuff) with a gold cufflink, the glove goes into it
    W = ramp('#e8e2d6')
    cuff = tube(98, 70, 124, 104, 14, 15)
    cuff = {p: g for p, g in cuff.items() if g[0] < 13}
    hc = {p: 7 * math.sqrt(max(0, 1 - a * a)) for p, (s, a, r) in cuff.items()}
    relief(L, set(cuff), W, lambda x, y: hc.get((int(x), int(y)), -2))
    for p, (s, a, r) in cuff.items():
        if s < 1.4:
            L.set(*p, W[1] if a > -.6 else W[3])                                # rolled lip of the cuff
        elif abs(s - 7) < .7:
            L.set(*p, W[2] if a < .3 else W[1])                                 # fold of the double cuff
    for p in back_m:                                                           # shadow where the glove enters
        if p not in cuff and any((p[0] + dx, p[1] + dy) in cuff for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
            L.set(*p, G[0])
    sball(L, 98, 80, 3.6, 3.0, GOLD, spec=.7); L.line(96, 84, 99, 84, GOLD[0])
    # pinstriped sleeve: stripes follow the cylinder (packed toward the edges) and bend over the folds
    sl = tube(108, 80, 158, 150, 19, 25)
    fold = lambda s, a: math.sin(s * .32 + a * 1.4) * (1.0 if s > 6 else s / 6)
    hh = {p: 9 * math.sqrt(max(0, 1 - a * a)) + .8 * fold(s, a) for p, (s, a, r) in sl.items()}
    relief(L, set(sl), suit, lambda x, y: hh.get((int(x), int(y)), -2), cuts=(-.25, .3, .72, .97))
    stripe = lambda s, a: math.asin(a) * 2.3 + .07 * fold(s, a) + s * .004
    for (x, y), (s, a, r) in sl.items():
        q = sl.get((x + 1, y))
        if L.get(x, y) is None:
            continue
        if q and math.floor(stripe(s, a)) != math.floor(stripe(*q[:2])) and s > 2:
            L.set(x, y, mix(L.get(x, y), (176, 176, 196), .32))
        if s < 2.2:
            L.set(x, y, suit[3] if a < -.3 else suit[1])                        # turned edge of the sleeve
    return L.outline(OUT)


def car(door='closed', who=None, ox=0):
    """1930s black sedan, rear half in the box (faces right). door: closed / open. who: a Rig canvas seen inside."""
    c = Canvas()
    P_ = PAINT
    ox *= 2
    roof = mask_ellipse(72 + ox, 60, 48, 24, cond=lambda x, y: y <= 60)
    form(c, roof, list(P_), 10, cuts=(-.3, .3, .75, .95))
    body = {(x, y) for x in range(20 + ox, 142 + ox) for y in range(60, 101)} | mask_ellipse(28 + ox, 80, 14, 20)
    form(c, body, list(P_), 8, cuts=(-.4, .25, .8, .97))
    c.rect(16 + ox, 82, 141 + ox, 82, CHROME[2]); c.rect(16 + ox, 83, 141 + ox, 84, CHROME[0])   # chrome stripe
    fender = mask_ellipse(42 + ox, 92, 22, 18, cond=lambda x, y: y <= 100)
    form(c, fender, list(P_), 8, cuts=(-.3, .3, .78, .96))
    for wx in (42, 140):                                                         # wheels: tyre, white wall, hubcap
        for (x, y) in mask_ellipse(wx + ox, 104, 14, 14):
            c.set(x, y, (14, 14, 18))
        for (x, y) in mask_ellipse(wx + ox, 104, 10, 10):
            c.set(x, y, (210, 206, 196))
        sball(c, wx + ox, 104, 8, 8, list(CHROME) + [(255, 255, 255)], spec=.7)
        c.set(wx + ox + 2, 106, CHROME[0])
    c.rect(60 + ox, 104, 141 + ox, 108, P_[1]); c.line(60 + ox, 104, 141 + ox, 104, CHROME[1])   # running board
    sball(c, 11 + ox, 94, 3.4, 3.4, ramp('#e02030'), spec=.6)                  # tail light
    c.poly([(38 + ox, 60), (48 + ox, 42), (62 + ox, 40), (62 + ox, 60)], (40, 46, 62))   # rear quarter window
    c.rect(68 + ox, 42, 100 + ox, 60, (40, 46, 62))
    if who is not None:                       # the Don through the glass: darkened, head and shoulders only
        for y in range(42, 61):
            for x in range(68 + ox, 101 + ox):
                p = who.get(x, y)
                if p is not None and 0 <= x < 128:
                    c.set(x, y, mix(p, (30, 34, 48), .45))
    for x0, x1 in ((50, 60), (70, 100)):                                         # window reflections: two diagonal streaks
        for k in range(10):
            c.set(x0 + 4 + k * .7 + ox, 43 + k * 1.6, (96, 108, 132)) if x0 + 4 + k * .7 < x1 else None
            c.set(x0 + 8 + k * .7 + ox, 43 + k * 1.6, (70, 80, 102)) if x0 + 8 + k * .7 < x1 and k < 7 else None
    c.line(20 + ox, 62, 141 + ox, 62, CHROME[2]); c.line(20 + ox, 63, 141 + ox, 63, CHROME[0])   # chrome belt line
    c.line(26 + ox, 67, 60 + ox, 67, P_[3]); c.line(30 + ox, 68, 46 + ox, 68, P_[4])           # body highlight
    for k in range(40):                                                          # sheen along the fender curve
        a = math.radians(196 + k * 2.4)
        for rr, col in ((.93, P_[4] if 8 < k < 26 else P_[3]), (.86, P_[3] if 8 < k < 26 else None)):
            if col:
                c.set(42 + ox + math.cos(a) * 22 * rr, 92 + math.sin(a) * 18 * rr, col)
    c.line(64 + ox, 40, 64 + ox, 100, P_[0]); c.line(65 + ox, 40, 65 + ox, 100, P_[3])     # door seams
    c.line(102 + ox, 40, 102 + ox, 100, P_[0])
    if door == 'open':
        c.rect(68 + ox, 40, 101 + ox, 102, (14, 10, 14))                              # dark interior
        form(c, {(x, y) for x in range(72 + ox, 99 + ox) for y in range(68, 93)}, ramp('#8a1a26'), 4)   # red leather seat
        for j, y in enumerate(range(72, 92, 6)):                                  # tufted (button-pleated) leather
            for x in range(75 + (j % 2) * 5, 98, 10):
                for d in (-1, 1):
                    c.line(x + ox, y, x + ox + 4 * d, y + 3, (98, 16, 28))
                    c.line(x + ox, y, x + ox + 4 * d, y - 3, (98, 16, 28))
                c.set(x + ox, y, (40, 6, 12)); c.set(x + ox - 1, y - 1, (210, 80, 90))
        c.line(72 + ox, 68, 98 + ox, 68, (196, 70, 80))                            # seat-back top roll
        if who is not None:
            for y in range(40, 104):
                for x in range(68 + ox, 102 + ox):
                    p = who.get(x, y)
                    if p is not None:
                        c.set(x, y, p)
        door_m = mask_poly([(102 + ox, 38), (120 + ox, 30), (120 + ox, 108), (102 + ox, 102)])   # door swung toward us
        form(c, door_m, list(P_), 5, cuts=(-.3, .3, .78, .96))
        c.poly([(102 + ox, 38), (120 + ox, 30), (120 + ox, 54), (102 + ox, 60)], (40, 46, 62))
        c.line(102 + ox, 82, 120 + ox, 82, CHROME[2]); c.line(120 + ox, 30, 120 + ox, 108, P_[4])
        c.rect(114 + ox, 66, 118 + ox, 67, CHROME[3])
    else:
        c.rect(72 + ox, 66, 77 + ox, 67, CHROME[3]); c.set(72 + ox, 68, CHROME[1])  # door handle
    return c.outline(OUT)


def build(R):
    out = []
    tx, ty = CIGAR_TIP

    # 1 RESPECT: a glass of wine under the swinging lamp, slow fade
    fr = []
    c = R.draw(P(arms=('hip', 'chest'), expr='neutral')); wine_glass(c, *hand('chest'))
    fr.append(F(c, 700, say='Leaving already? Then we drink first.'))
    c = R.draw(P(arms=('hip', 'out_up'), expr='smile')); wine_glass(c, *hand('out_up'))
    fx.sparkle(c, hand('out_up')[0] - 4, hand('out_up')[1] - 20, '#fff0d0')
    fr.append(F(c, 700, ['fade_black:10'], say='To your health. To your mother\'s health.'))
    c = R.draw(P(arms=('hip', 'out_up'), expr='closed')); wine_glass(c, *hand('out_up'))
    fr.append(F(c, 800, ['fade_black:25'], say='Salute.'))
    c = R.draw(P(arms=('hip', 'mouth'), expr='closed')); wine_glass(c, 70, 64, fill=.4)
    fr.append(F(c, 600, ['fade_black:45']))
    c = R.draw(P(arms=('hip', 'chest'), expr='smirk')); wine_glass(c, *hand('chest'), fill=.15)
    fr.append(F(c, 800, ['fade_black:65'], say='Go home safe. The streets are mine tonight.'))
    fr.append(F(c, 500, ['fade_black:85']))
    fr.append(F(c, 800, ['fade_black:100']))
    out.append(dict(frames=fr, action='He raises a glass of red wine under the swinging lamp - "Salute." - drinks, and the room fades slowly to black.',
                    lines=[f['say'] for f in fr if f.get('say')]))

    # 2 THE RING: a gloved hand held out in close-up, the signet ring, the iris closes on it
    RH = ring_hand_art(R.top)

    def ring_hand(glint=0):
        L = RH.copy()
        if glint:
            fx.sparkle(L, 57, 52, '#fff6c0', glint > 1)
        return L

    fr = []
    c = R.draw(P(arms=('hip', 'down'), expr='neutral', cigar=True)); wisp(c, tx + 2, ty - 3, 0, 30)
    fr.append(F(c, 600, say='Before you go.'))
    c = R.draw(P(arms=('hip', 'forward'), expr='smirk', cigar=True)); wisp(c, tx + 2, ty - 3, 1, 34)
    hx, hy = hand('forward')
    sball(c, hx - 1, hy - 4, 2.4, 2.2, GOLD, spec=.6); fx.sparkle(c, hx, hy - 6, '#fff6c0')
    fr.append(F(c, 700, say='In this family, we say goodbye properly.'))
    fr.append(F(ring_hand(2), 900, say='Kiss the ring.'))
    fr.append(F(ring_hand(1), 700, ['iris:35']))
    fr.append(F(ring_hand(0), 800, ['iris:60'], say='...Good. Now you may leave.'))
    fr.append(F(ring_hand(2), 600, ['iris:85'], say='And remember who let you.'))
    fr.append(F(ring_hand(0), 800, ['iris:100']))
    out.append(dict(frames=fr, action='He holds out his gloved hand in close-up - a gold signet ring with a red stone - "Kiss the ring." - and an iris closes on it.',
                    lines=[f['say'] for f in fr if f.get('say')]))

    # 3 CARDS: folds his poker hand, the cards scatter across the screen
    def fan(c, x, y, spread=1.0):
        def d(L):
            for k in range(5):                     # a hand fanned around its bottom corner
                a = math.radians((k - 2) * 18 * spread)
                card(L, x + math.sin(a) * 14, y + 4 - math.cos(a) * 14, (k - 2) * 18 * spread, red=k % 2 == 0)
        return stamp(c, d)

    def flying(c, t):
        def d(L):
            for k in range(7):
                ang = math.radians(-160 + k * 23)
                r = 12 + t * (28 + (k * 14) % 22)
                card(L, 64 + math.cos(ang) * r * 1.3, 76 + math.sin(ang) * r - t * 8 + t * t * 6,
                     k * 40 + t * (90 + k * 30), red=k % 2 == 0, back=(k + int(t * 2)) % 3 == 0)
        return stamp(c, d)

    fr = []
    c = R.draw(P(arms=('chest', 'chest'), expr='neutral', cigar=True)); fan(c, 64, 76); wisp(c, tx + 2, ty - 3, 0, 30)
    fr.append(F(c, 800, say='Hm. Two pair. Not tonight.'))
    c = R.draw(P(arms=('chest', 'chest'), expr='closed', cigar=True)); fan(c, 64, 76, .4); wisp(c, tx + 2, ty - 3, 1, 34)
    fr.append(F(c, 600, say='A smart man knows when to fold.'))
    c = R.draw(P(arms=('out', 'out'), expr='smirk', cigar=True)); flying(c, .5)
    fr.append(F(c, 300, say='Another night.'))
    c = R.draw(P(arms=('hip', 'hip'), expr='smirk', cigar=True)); flying(c, 1.2)
    fr.append(F(c, 300, ['fade_black:15']))
    c = R.draw(P(arms=('hip', 'hip'), expr='smirk', cigar=True)); flying(c, 2.0); wisp(c, tx + 2, ty - 3, 2, 40)
    fr.append(F(c, 700, ['fade_black:40'], say='The table will be here. So will I.'))
    c = R.draw(P(arms=('hip', 'down'), expr='closed', cigar=True)); flying(c, 2.8); wisp(c, tx + 2, ty - 3, 3, 44)
    fr.append(F(c, 500, ['fade_black:70']))
    fr.append(F(c, 800, ['fade_black:100']))
    out.append(dict(frames=fr, action='He studies his poker hand, folds it - "Another night." - and flicks the cards; they scatter across the screen as it fades to black.',
                    lines=[f['say'] for f in fr if f.get('say')]))

    # 4 TOAST: the family's glasses come in from the edges, the picture turns into an old sepia photo, then black
    ARMS = ((0, 80, 44, 36, '#3a2e2a'), (127, 88, 88, 38, '#2c3038'), (0, 120, 34, 48, '#4a3a2e'), (127, 124, 98, 50, '#30262a'))

    def family(c, t):
        L = Canvas()
        for x0, y0, x1, y1, suit in ARMS:
            sleeve_arm(L, x0, y0, x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, suit)
        L = L.outline(OUT)
        for x0, y0, x1, y1, _ in ARMS:
            wine_glass(L, x0 + (x1 - x0) * t, y0 + (y1 - y0) * t)
        L.paste(c)                                 # the family stands behind him
        return L

    fr = []
    c = R.draw(P(arms=('hip', 'high'), expr='smile')); wine_glass(c, *hand('high'))
    fr.append(F(c, 700, say='Everybody! A glass.'))
    c = R.draw(P(arms=('hip', 'high'), expr='smile')); wine_glass(c, *hand('high')); c = family(c, .45)
    fr.append(F(c, 500, say='For the one who\'s leaving us.'))
    c = R.draw(P(arms=('hip', 'high'), expr='happy')); wine_glass(c, *hand('high')); c = family(c, 1.0)
    fx.sparkle(c, 76, 8, '#fff6c0', True); fx.sparkle(c, 46, 14, '#fff6c0'); fx.sparkle(c, 90, 14, '#fff6c0')
    fr.append(F(c, 700, ['flash'], say='Per la famiglia!'))
    c = R.draw(P(arms=('hip', 'high'), expr='closed')); wine_glass(c, *hand('high')); c = family(c, 1.0)
    fr.append(F(c, 600, ['fade_sepia:45']))
    fr.append(F(c, 900, ['fade_sepia:100'], say='Like an old photograph. That\'s how we\'ll remember you.'))
    fr.append(F(c, 500, ['fade_sepia:100', 'fade_black:50']))
    fr.append(F(c, 800, ['fade_sepia:100', 'fade_black:100']))
    out.append(dict(frames=fr, action='The Don lifts his glass and the family\'s glasses reach in from every side to clink - the moment yellows into an old sepia photograph, then black.',
                    lines=[f['say'] for f in fr if f.get('say')]))

    # 5 THE CAR: a black sedan pulls up, the door opens, he gets in without looking back, the curtain drops
    don = lambda **k: R.draw(P(arms=('hip', 'down'), expr='neutral', cigar=True, **k))
    fr = []
    for ox, ms, say in ((-44, 300, 'That\'s my car.'), (-18, 300, None)):
        c = car(ox=ox); c.paste(don(dx=-7))
        fr.append(F(c, ms, say=say))
    c = car(); c.paste(R.draw(P(arms=('hip', 'down'), expr='smirk', cigar=True, dx=-7))); wisp(c, tx + 2 - 28, ty - 3, 0, 30)
    fr.append(F(c, 700, say='No goodbyes. Goodbyes are for funerals.'))
    c = car('open'); c.paste(don(dx=-5)); wisp(c, tx + 2 - 20, ty - 3, 1, 30)
    fr.append(F(c, 600))
    inside = R.draw(P(arms=('down', 'down'), expr='closed', cigar=True, dx=5, dy=8))
    c = car('open', who=inside)
    fr.append(F(c, 500, say='Drive.'))
    c = car(who=inside); wisp(c, 2, 96, 2, 24, 0, -1)                             # exhaust
    fr.append(F(c, 500, ['curtain:30']))
    c = car(who=inside, ox=10); wisp(c, 10, 96, 3, 30, 0, -1)
    fr.append(F(c, 400, ['curtain:65', 'shake']))
    c = car(who=inside, ox=30)
    fr.append(F(c, 400, ['curtain:90']))
    fr.append(F(Canvas(), 800, ['curtain:100']))
    out.append(dict(frames=fr, action='A black sedan pulls up behind him, the rear door swings open, he gets in without looking back - "Drive." - and the velvet curtain drops as it pulls away.',
                    lines=[f['say'] for f in fr if f.get('say')]))
    return fit_items(out)
