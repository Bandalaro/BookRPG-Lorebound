"""Regression (Seo Jin-woo) extra quits: save crystal, frozen countdown, lap counter, hourglass flip, note on his hand.
128x128 (HD art 2): coordinates in the rig's 128-space; props (faceted crystal, brass hourglass, game-UI banner,
the inked palm close-up) are drawn at that size."""
import math

from lib import Canvas, ramp, mix, form, mask_poly, mask_ellipse, relief, gauss
from rig import OUT, sball, capsule
from genres_a import F, P, finish
import fx

GOLD = '#ffd040'
G = ramp('#e8c040')
BLUE = ramp('#8ab0ff')

# 3x5 pixel font (rows top->bottom, '#' = ink)
FONT = {
    'A': ('###', '#.#', '###', '#.#', '#.#'), 'B': ('##.', '#.#', '##.', '#.#', '##.'), 'D': ('##.', '#.#', '#.#', '#.#', '##.'),
    'E': ('###', '#..', '##.', '#..', '###'), 'F': ('###', '#..', '##.', '#..', '#..'), 'G': ('###', '#..', '#.#', '#.#', '###'),
    'H': ('#.#', '#.#', '###', '#.#', '#.#'), 'L': ('#..', '#..', '#..', '#..', '###'), 'M': ('#...#', '##.##', '#.#.#', '#...#', '#...#'),
    'O': ('###', '#.#', '#.#', '#.#', '###'), 'P': ('###', '#.#', '###', '#..', '#..'), 'R': ('##.', '#.#', '##.', '#.#', '#.#'),
    'S': ('###', '#..', '###', '..#', '###'), 'T': ('###', '.#.', '.#.', '.#.', '.#.'), 'V': ('#.#', '#.#', '#.#', '#.#', '.#.'),
    'Y': ('#.#', '#.#', '.#.', '.#.', '.#.'), 'N': ('##.', '#.#', '#.#', '#.#', '#.#'),
    '0': ('###', '#.#', '#.#', '#.#', '###'), '1': ('.#.', '##.', '.#.', '.#.', '###'), '2': ('##.', '..#', '.#.', '#..', '###'),
    '3': ('##.', '..#', '.#.', '..#', '##.'), '4': ('#.#', '#.#', '###', '..#', '..#'), '5': ('###', '#..', '##.', '..#', '##.'),
    '6': ('.##', '#..', '###', '#.#', '###'), '7': ('###', '..#', '.#.', '.#.', '.#.'), '8': ('###', '#.#', '###', '#.#', '###'),
    '9': ('###', '#.#', '###', '..#', '##.'),
    ':': ('.', '#', '.', '#', '.'), '.': ('.', '.', '.', '.', '#'), ' ': ('..', '..', '..', '..', '..'), '#': ('#.#', '###', '#.#', '###', '#.#'),
}


def text_w(s, k=1, gap=None):
    gap = k if gap is None else gap
    return sum(len(FONT[ch][0]) * k + gap for ch in s) - gap


def text(c, x, y, s, col, k=1, shadow=None, upto=None, gap=None, lo=None):
    """s at (x, y) in the 3x5 font scaled by k; shadow = drop shadow colour; upto = chars written so far;
    lo = colour of the lower half of each glyph (two-tone LCD/UI look)."""
    gap = k if gap is None else gap
    for i, ch in enumerate(s if upto is None else s[:upto]):
        g = FONT[ch]
        for gy, row in enumerate(g):
            for gx, v in enumerate(row):
                if v == '#':
                    if shadow:
                        c.rect(x + gx * k + 1, y + gy * k + 1, x + gx * k + k, y + gy * k + k, shadow)
                    c.rect(x + gx * k, y + gy * k, x + gx * k + k - 1, y + gy * k + k - 1, lo if lo and gy >= 3 else col)
        x += len(g[0]) * k + gap
    return x


def _ol(draw):
    c = Canvas()
    draw(c)
    return c.outline(OUT)


def _toast(c, s, x0=None, y=2, col=G[4]):
    """Game-UI banner: navy gradient plate, double gold rim, corner studs, two-tone text."""
    w = text_w(s, 2, 1)
    x0 = (128 - w - 12) // 2 if x0 is None else x0
    x1, y1 = x0 + w + 11, y + 17
    for yy in range(y, y1 + 1):
        c.rect(x0, yy, x1, yy, mix((34, 38, 70), (12, 14, 30), (yy - y) / 17))
    c.rect(x0, y, x1, y, G[3]); c.rect(x0, y1, x1, y1, G[1]); c.rect(x0, y, x0, y1, G[2]); c.rect(x1, y, x1, y1, G[1])
    c.rect(x0 + 2, y + 2, x1 - 2, y + 2, (60, 66, 110))                               # inner bevel
    for sx, sy in ((x0, y), (x1, y), (x0, y1), (x1, y1)):
        c.rect(sx - 1, sy - 1, sx + 1, sy + 1, G[3]); c.set(sx - 1, sy - 1, G[4])
    text(c, x0 + 6, y + 4, s, col, 2, shadow=(40, 32, 20), gap=1, lo=mix(col, G[1], .5))


# ------------------------------------------------------------------ props
def _crystal(c, x, y, glow=0):
    """Floating save crystal: faceted blue octahedron with a gold core, hovering over an elliptical rune ring."""
    b = BLUE
    T, Bm, L, Rr, M = (x, y - 18), (x, y + 18), (x - 12, y), (x + 12, y), (x - 2, y + 1)
    c.poly([T, L, M], b[3]); c.poly([T, M, Rr], b[2])                           # upper facets: lit left
    c.poly([L, Bm, M], b[2]); c.poly([M, Bm, Rr], b[0] if not glow else b[1])  # lower facets
    c.line(*T, *M, b[4] if glow else b[3]); c.line(*L, *M, b[1]); c.line(*M, *Rr, b[1]); c.line(*M, *Bm, b[1])
    c.line(x - 10, y - 2, x - 3, y - 13, b[4])                                  # rim light
    sball(c, x - 1, y, 3.2, 3.2, G, spec=.5 if glow else None)
    c.set(x - 5, y - 9, (255, 255, 255)); c.set(x - 6, y - 8, (255, 255, 255))
    for i in range(48):                                                        # rune ring (ellipse) under it
        a = 2 * math.pi * i / 48
        px, py = x + math.cos(a) * 14, y + 27 + math.sin(a) * 3.5
        c.set(px, py, (G[3] if i % 4 else G[4]) if math.sin(a) > 0 else G[1])


def _hourglass(c, x, y, sand=0.5, rot=0):
    """Brass-and-glass hourglass centred (x, y). sand = fraction in the TOP bulb. rot = 1 sideways (mid-flip)."""
    def P_(dx, dy):
        return (x + dx, y + dy) if not rot else (x - dy, y + dx)
    br = ramp('#c89838'); sd = ramp('#e8c070')
    for dy in range(-12, 13):                                                  # glass bulbs: round ends, pinched waist
        a = abs(dy)
        hw = 1.2 + 6.6 * math.sin(min(1, a / 11.5) * math.pi / 2) ** 1.6 if a < 12 else 0
        for dx in range(-int(hw), int(hw) + 1):
            col = (186, 206, 226) if dx > -hw + 1 else (236, 246, 255)
            if dx >= hw - 1.5:
                col = (140, 160, 190)
            top_sand = dy < 0 and -dy <= 11 * sand
            bot_sand = dy > 0 and dy >= 12 - 11 * (1 - sand)
            if top_sand or bot_sand:
                col = sd[3] if dx < -hw * .3 else (sd[2] if dx < hw * .5 else sd[1])
            c.set(*P_(dx, dy), col)
    if 0 < sand < 1:                                                           # falling thread + little heap
        for dy in range(0, 11):
            c.set(*P_(0, dy), sd[3])
    for dx in range(-10, 11):                                                  # brass caps
        for dy, col in ((-14, br[3]), (-13, br[2]), (-15, br[4] if dx < 0 else br[2]), (13, br[2]), (14, br[1]), (15, br[0])):
            c.set(*P_(dx, dy), col)
    for px_ in (-9, 9):                                                        # turned posts
        for dy in range(-13, 14):
            c.set(*P_(px_, dy), br[3] if px_ < 0 else br[1])
            c.set(*P_(px_ + (1 if px_ < 0 else -1), dy), br[2] if dy % 6 else br[4])


FINGERS = ((40, 66, 33, 26), (55, 64, 52, 13), (72, 64, 73, 15), (87, 68, 92, 28))   # base x, base y, tip x, tip y
CREASES = (((97, 67), (72, 72), (46, 63)),          # heart line
           ((28, 74), (58, 72), (88, 85)),          # head line
           ((42, 66), (32, 86), (44, 103)))         # life line, round the thumb mound
_HAND = {}


def _seg(px, py, x0, y0, x1, y1):
    """(t along the segment unclamped, perpendicular distance, length)."""
    vx, vy = x1 - x0, y1 - y0
    L = math.hypot(vx, vy)
    t = ((px - x0) * vx + (py - y0) * vy) / (L * L)
    return t, abs((px - x0) * vy - (py - y0) * vx) / L, L


def _curve_pts(ps, n=40):
    (ax, ay), (bx, by), (cx, cy) = ps
    return [((1 - t) ** 2 * ax + 2 * (1 - t) * t * bx + t * t * cx, (1 - t) ** 2 * ay + 2 * (1 - t) * t * by + t * t * cy)
            for t in (i / n for i in range(n + 1))]


_CRV = [_curve_pts(cv) for cv in CREASES]


def _digit(px, py, x0, y0, x1, y1, r0, r1, joints, base_h):
    """Height of a tapered finger with a round tip, pads between the joints and creases at the joints."""
    t, d, L = _seg(px, py, x0, y0, x1, y1)
    if t < 0:
        return None
    if t > 1:
        d = math.hypot(px - x1, py - y1); t = 1
    r = r0 + (r1 - r0) * t
    if d >= r:
        return None
    h = base_h + r * math.sqrt(1 - (d / r) ** 2)
    for tj in joints:
        h -= 1.5 * math.exp(-((t - tj) * L / 1.1) ** 2)                      # joint crease
    seg = [0] + list(joints) + [1]
    for a, b in zip(seg, seg[1:]):                                            # fleshy pad between joints
        h += 1.3 * math.exp(-((t - (a + b) / 2) * L / ((b - a) * L * .45)) ** 2)
    return h


def _groove(px, py):
    best = min(min((px - x) ** 2 + (py - y) ** 2 for x, y in pts) for pts in _CRV)
    return math.exp(-best / 1.4)


def _palm_h(px, py):
    nx, ny = (px - 64) / 40, (py - 82) / 29
    r2 = nx * nx + ny * ny
    if r2 > 1:
        return None
    h = 13 * math.sqrt(1 - r2) + 3.2 * gauss(px, py, 40, 92, 11, 13) + 2 * gauss(px, py, 92, 88, 8, 15)
    for fx_, fy, _, _ in FINGERS:                                             # mounts under each finger
        h += 1.4 * gauss(px, py, fx_, fy + 4, 6, 4)
    return h - 2.2 * _groove(px, py)


def _hand_h(px, py):
    hs = [_palm_h(px, py),
          _digit(px, py, 36, 92, 15, 56, 10, 7.4, (.5,), 8)]                  # thumb
    for (x0, y0, x1, y1), r0 in zip(FINGERS, (8.2, 8.8, 8.6, 7.6)):
        hs.append(_digit(px, py, x0, y0, x1, y1, r0, r0 - 2.2, (.36, .68), 9))
    hs = [h for h in hs if h is not None]
    return max(hs) if hs else None


def _hand_layer(R):
    key = (tuple(R.skin), tuple(R.top))
    if key in _HAND:
        return _HAND[key]
    sk = list(R.skin); sk[0] = mix(sk[0], (122, 44, 48), .4); sk[1] = mix(sk[1], (176, 92, 80), .25)
    crease = mix(sk[1], (150, 44, 54), .3)                                    # subsurface red in the creases
    c = Canvas()
    coat, shirt = R.top, ramp('#cfd2dc')
    form(c, mask_poly([(26, 110), (102, 110), (110, 128), (18, 128)]), coat, 5)                  # coat sleeve
    c.line(26, 110, 18, 127, coat[3]); c.line(102, 110, 110, 127, coat[1])
    form(c, mask_poly([(28, 102), (100, 102), (100, 114), (28, 114)]), shirt, 3)                 # shirt cuff
    c.line(28, 102, 100, 102, shirt[4])
    for bx in (88, 92):
        sball(c, bx, 108, 1.6, 1.6, ramp('#e8e8f0'), spec=.5)
    hand = Canvas()
    H = {}
    for y in range(0, 104):
        for x in range(0, 128):
            h = _hand_h(x + .5, y + .5)
            if h is not None:
                H[(x, y)] = h
    hh = lambda px, py: H.get((int(px), int(py)), 0.0)
    smooth = lambda px, py: (hh(px, py) * 2 + hh(px + 1, py) + hh(px - 1, py) + hh(px, py + 1) + hh(px, py - 1)) / 6
    idx = relief(hand, set(H), sk[:1] + sk[1:], smooth, cuts=(-.25, .3, .62, .9))
    for (x, y) in H:                                                          # creases: 1px reddish line, lit lip below
        if _groove(x + .5, y + .5) > .6:
            hand.set(x, y, crease)
    for (x0, y0, x1, y1) in FINGERS + ((36, 92, 15, 56),):                    # finger joint creases
        for t in ((.5,) if x0 == 36 else (.36, .68)):
            jx, jy = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
            vx, vy = x1 - x0, y1 - y0; L = math.hypot(vx, vy); nx, ny = -vy / L, vx / L
            for k in range(-4, 5):
                q = (round(jx + nx * k), round(jy + ny * k))
                if q in H and all((q[0] + a, q[1] + b) in H for a, b in ((2, 0), (-2, 0))):
                    hand.set(*q, crease if abs(k) < 3 else sk[1])
    c.paste(hand)
    c = c.outline(OUT)
    _HAND[key] = c
    return c


def _hand_closeup(R, written=0, pen=None):
    """Close-up: his open palm toward the glass, shirt cuff and coat sleeve below; tapered fingers with round pads,
    joint creases and curved palm lines; 'written' chars of the note inked on the skin."""
    c = _hand_layer(R).copy()
    note = ('THEY LEFT', 'AT 22:14.', 'REMEMBER.')
    ink = (36, 40, 96)
    left = written
    for row, s in enumerate(note):
        if left <= 0:
            break
        text(c, 64 - text_w(s, 2, 1) // 2, 56 + row * 14, s, ink, 2, upto=left, gap=1)
        left -= len(s)
    if pen:                                                                   # black pen coming in from the right
        px, py = pen
        c.line(px + 2, py - 3, px + 34, py - 27, (30, 30, 40), 6); c.line(px + 3, py - 6, px + 34, py - 29, (90, 90, 110), 2)
        form(c, mask_poly([(px, py), (px + 6, py - 6), (px + 9, py - 2), (px + 3, py + 1)]), ramp('#c8c8d4'), 1)
        c.set(px, py + 1, ink); c.set(px - 1, py + 1, ink)
        c.rect(px + 18, py - 17, px + 21, py - 14, G[3])                     # gold clip
    return c


# ------------------------------------------------------------------ build
def build(R):
    out = []
    watch = lambda: dict(kind='watch', hand='R', at=(82, 90))

    # 1. SAVE POINT
    fr = []
    def crys(c, y, glow=0):
        c.paste(_ol(lambda k: _crystal(k, 108, y, glow)))
        if glow:
            fx.sparkle(c, 114, y - 16, GOLD, True)
        return c
    fr.append(F(crys(R.draw(P(arms=('hip', 'down'), expr='neutral')), 44), 650, say='Hold on. Don\'t close it yet.'))
    fr.append(F(crys(R.draw(P(arms=('hip', 'out'), expr='closed')), 42, 1), 600, say='Checkpoint first. Always checkpoint first.'))
    c = crys(R.draw(P(arms=('hip', 'out'), expr='neutral', glow=GOLD)), 42, 1); fx.aura(c, '#8ab0ff', 4)
    fr.append(F(c, 120, ['flash']))
    c = crys(R.draw(P(arms=('hip', 'out'), expr='smirk', glow=GOLD)), 42, 1); _toast(c, 'PROGRESS SAVED', x0=-60)
    fr.append(F(fx.glitch(c, 3, 16, 6), 140, ['glitch']))
    c = crys(R.draw(P(arms=('hip', 'out'), expr='smirk', glow=GOLD)), 42, 1); _toast(c, 'PROGRESS SAVED', x0=-14)
    fr.append(F(c, 90))
    c = crys(R.draw(P(arms=('hip', 'down'), expr='smirk')), 44); _toast(c, 'PROGRESS SAVED')
    fr.append(F(c, 900, say='If you die out there, you won\'t respawn here.'))
    for i, n in enumerate((35, 70, 100)):
        c = crys(R.draw(P(arms=('hip', 'down'), expr='neutral')), 44 + (i % 2) * 2); _toast(c, 'PROGRESS SAVED')
        fr.append(F(fx.glitch(c, 20 + i, 12, 4), 200, ['glitch', f'wipe_pixels:{n}']))
    c = Canvas(); _toast(c, 'PROGRESS SAVED', y=55)
    fr.append(F(c, 1000, ['blackout'], say='Real life has no save points. Be careful.'))
    out.append(dict(frames=fr, lines=[f['say'] for f in fr if 'say' in f],
                    action='Touches a floating save crystal; a "PROGRESS SAVED" banner glitches in and the scene dissolves pixel by pixel, leaving only the banner on black.'))

    # 2. COUNTDOWN
    fr = []
    def cd(s, expr='neutral', glow=None, ring=None, rain=False):
        c = Canvas()
        if ring is not None:
            fx.clock_ring(c, hand_a=ring, hand_b=ring * 12, col='#e8c040')
        if rain:
            fx.particles(c, 'rain', 61, 14, 0)
        c.paste(R.draw(P(arms=('hip', 'chest'), items=[watch()], expr=expr, glow=glow, dy=3)))
        w = text_w(s, 4, 3)
        text(c, 64 - w // 2, 2, s, G[4] if glow else G[3], 4, shadow=(40, 30, 20), gap=3, lo=G[2] if glow else G[1])
        return c
    fr.append(F(cd('00:10'), 700, say='Ten seconds. You always leave at the same second.'))
    fr.append(F(cd('00:07', 'smirk'), 600, say='Don\'t worry. I\'ll hold the world still for you.'))
    fr.append(F(cd('00:03', 'closed'), 450, say='Three. Two. One.'))
    fr.append(F(cd('00:02', 'closed'), 450))
    fr.append(F(cd('00:01', 'closed'), 450))
    fr.append(F(cd('00:00', 'neutral', GOLD, ring=0, rain=True), 120, ['flash']))
    fr.append(F(cd('00:00', 'neutral', GOLD, ring=0, rain=True), 300, ['fade_bw:45']))
    fr.append(F(cd('00:00', 'neutral', None, ring=0, rain=True), 1000, ['fade_bw:100'], say='...Frozen. Exactly where you left it.'))
    fr.append(F(cd('00:00', 'neutral', None, ring=0, rain=True), 400, ['fade_bw:100', 'fade_black:55']))
    fr.append(F(Canvas(), 700, ['blackout']))
    out.append(dict(frames=fr, lines=[f['say'] for f in fr if 'say' in f],
                    action='A gold digital clock above his head counts backward to 00:00; time snaps, the rain hangs in the air and the whole world freezes grey.'))

    # 3. LAP COUNTER
    fr = []
    def lap(n, expr, head_dy=0, flash=False):
        c = R.draw(P(arms=('hip', 'down'), expr=expr, head_dy=head_dy))
        _toast(c, f'LAP {n}', col=(255, 255, 255) if flash else G[4])
        return c
    fr.append(F(lap(1043, 'neutral'), 650, say='Leaving? It\'s fine. Really.'))
    fr.append(F(lap(1043, 'closed', 1), 450))
    fr.append(F(lap(1044, 'smile', 1, True), 140, ['flash']))
    fr.append(F(lap(1044, 'smile', .5), 140))
    fr.append(F(lap(1044, 'smile'), 800, say='Lap one thousand and forty-four. Logged.'))
    fr.append(F(lap(1044, 'smirk'), 700, say='See you next loop.'))
    for i in range(2):                                                    # rewind look: stuttering afterimages
        c = Canvas(); fx.clock_ring(c, hand_a=-i * 140, hand_b=-i * 500, col='#8ab0ff')
        c = fx.ghost(c, R.draw(P(arms=('hip', 'down'), expr='smile', dx=2 - i * 4)), .5)
        c.paste(lap(1044, 'smile'))
        fr.append(F(fx.glitch(c, 30 + i, 16, 7), 130, ['glitch', 'static']))
    for n in (30, 60, 85, 100):
        fr.append(F(lap(1044, 'smile') if n < 60 else Canvas(), 150 if n < 100 else 800, [f'tv_off:{n}']))
    out.append(dict(frames=fr, lines=[f['say'] for f in fr if 'say' in f],
                    action='Calm nod as his loop counter ticks to LAP 1044, a quiet "see you next loop", a stuttering rewind - and the screen snaps off like an old TV.'))

    # 4. HOURGLASS
    fr = []
    def hg(sand, rot=0, expr='neutral', arms=('hip', 'chest'), glow=None):
        c = R.draw(P(arms=arms, expr=expr, glow=glow))
        c.paste(_ol(lambda k: _hourglass(k, 76, 74, sand, rot)))
        return c
    fr.append(F(hg(.35), 700, say='Sand doesn\'t lie.'))
    fr.append(F(hg(.08, expr='closed'), 600))
    fr.append(F(hg(0, expr='sad'), 700, say='Out of time. ...For today.'))
    c = hg(.5, 1, 'smirk', glow=GOLD); fx.aura(c, GOLD, 4)
    fr.append(F(c, 200, ['flash'], say='So I flip it.'))
    c = Canvas(); fx.clock_ring(c, hand_a=300, hand_b=200, col='#e8c040'); c.paste(hg(1, 0, 'smirk', glow=GOLD))
    fr.append(F(fx.glitch(c, 41, 16, 6), 130, ['invert', 'glitch']))
    c = Canvas(); fx.clock_ring(c, hand_a=120, hand_b=-400, col='#e8c040')
    c = fx.ghost(c, hg(1, 0, 'smirk', glow=GOLD).shift(-6, 0), .5); c.paste(hg(1, 0, 'smirk', glow=GOLD))
    fr.append(F(fx.glitch(c, 42, 12, 5), 130, ['glitch']))
    c = Canvas(); fx.clock_ring(c, hand_a=0, hand_b=0, col='#e8c040'); c.paste(hg(1, 0, 'smile', glow=GOLD))
    fr.append(F(c, 800, ['fade_white:35'], say='Everything goes back to the beginning. Even goodbyes.'))
    fr.append(F(c, 250, ['fade_white:75']))
    fr.append(F(Canvas(), 800, ['fade_white:100']))
    out.append(dict(frames=fr, lines=[f['say'] for f in fr if 'say' in f],
                    action='Holds up a brass hourglass as the last grain falls, flips it - time inverts and rewinds in glitches - and everything washes out to white.'))

    # 5. NOTE TO SELF
    fr = []
    fr.append(F(R.draw(P(arms=('chest', 'face'), expr='neutral')), 700, say='Wait. Hold still. I need to write this down.'))
    fr.append(F(_hand_closeup(R, 4, pen=(66, 66)), 450))
    fr.append(F(_hand_closeup(R, 13, pen=(62, 80)), 450, say='Ink fades between loops. Skin remembers longer.'))
    fr.append(F(_hand_closeup(R, 18, pen=(90, 80)), 450))
    fr.append(F(_hand_closeup(R, 23, pen=(78, 94)), 300))
    fr.append(F(_hand_closeup(R, 27), 1000, say='"They left at 22:14. Remember."'))
    fr.append(F(_hand_closeup(R, 27), 700, ['letterbox:35'], say='...Next time, I\'ll stop you at 22:13.'))
    fr.append(F(_hand_closeup(R, 27), 250, ['letterbox:70']))
    fr.append(F(Canvas(), 800, ['letterbox:100']))
    out.append(dict(frames=fr, lines=[f['say'] for f in fr if 'say' in f],
                    action='Close-up of his open palm as he inks a note to his next loop - "THEY LEFT AT 22:14. REMEMBER." - then cinema bars close over it.'))
    return finish('regression', out)
