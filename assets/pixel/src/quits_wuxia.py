"""Wuxia (Lin Feng) extra quits: bow on the wind, ink wash + seal, two cups of tea, moon-cut split, meditation.
128x128 (HD art 2): coordinates in the rig's 128-space; props (bamboo brush, wet ink strokes, carved seal, clay
teapot, celadon cups, steam) drawn at that size."""
import math
import random

from lib import Canvas, ramp, mix, form, lock, mask_poly, mask_ellipse
from rig import OUT, sball, arm_pts
from genres_a import F, P, finish
import fx

JADE = '#7af0e0'
INK = ((12, 10, 18), (24, 22, 32), (40, 38, 52), (70, 68, 84))
SEAL = ramp('#c8202c')
PAPER = (232, 222, 196)
SHEATH = dict(kind='jian', hand='L', at=(42, 90), angle=110, behind=True, color='#2e4a42')


def _ol(draw):
    """Draw a prop on its own layer and give it the rig's selective outline."""
    c = Canvas()
    draw(c)
    return c.outline(OUT)


def _leaves(c, seed, n, t):
    fx.particles(c, 'leaf', seed, n, t)


# ------------------------------------------------------------------ props
def _brush(c, hx, hy):
    """Big calligraphy brush held upright in the fist: segmented bamboo shaft, red cord, ferrule, wet black tuft."""
    bam = ramp('#b8a060')
    form(c, mask_poly([(hx - 2, hy - 26), (hx + 2, hy - 26), (hx + 2, hy + 4), (hx - 2, hy + 4)]), bam, 2)
    for y in (hy - 18, hy - 8):                                               # bamboo nodes
        c.line(hx - 2, y, hx + 2, y, bam[0]); c.line(hx - 2, y + 1, hx + 2, y + 1, bam[3])
    c.line(hx - 1, hy - 26, hx - 1, hy + 4, bam[4])
    lock(c, (hx, hy - 27), (hx - 5, hy - 31), (hx - 3, hy - 35), 2, 1.2, ramp('#c8303c'), tipdark=False)  # cord loop
    form(c, mask_poly([(hx - 3, hy + 5), (hx + 3, hy + 5), (hx + 3, hy + 9), (hx - 3, hy + 9)]), ramp('#8a6a3a'), 1)  # ferrule
    lock(c, (hx, hy + 9), (hx - 1, hy + 16), (hx + 1, hy + 24), 7, 1, [INK[0], INK[1], INK[2], INK[3], (110, 116, 140)], tipdark=False)


BRUSH_INK = ((11, 10, 16), (28, 26, 38), (42, 40, 54))   # core #0b0a10, body #1c1a26, wet sheen #2a2836


def _path(pts, step=.35):
    """Smooth Catmull-Rom path through pts: list of (x, y, tx, ty) samples with unit tangents."""
    P = [pts[0]] + list(pts) + [pts[-1]]
    out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        n = max(2, int(math.dist(p1, p2) / step))
        for j in range(n):
            t = j / n; t2 = t * t; t3 = t2 * t
            q = [.5 * (2 * p1[k] + (-p0[k] + p2[k]) * t + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t2
                       + (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * t3) for k in (0, 1)]
            out.append(q)
    out.append(list(pts[-1]))
    res = []
    for i, (x, y) in enumerate(out):
        a, b = out[max(0, i - 1)], out[min(len(out) - 1, i + 1)]
        L = math.dist(a, b) or 1
        res.append((x, y, (b[0] - a[0]) / L, (b[1] - a[1]) / L))
    return res


def _stroke(c, pts, w, seed, dry=.18):
    """Tapered brush stroke: pressed round head, belly that thins to the tail, tail splits into 2-3 dry bristle
    lines. Near-black ink ramp, a wet sheen on the upper-left edge only, a few irregular spatter drops."""
    rnd = random.Random(seed)
    path = _path(pts)
    N = len(path)
    ink = {}                                                                  # (x, y) -> u along the stroke
    side = {}                                                                 # (x, y) -> offset across the stroke, -1..1
    def put(x, y, u, o=0.):
        k = (round(x), round(y))
        if k not in ink:
            ink[k] = u; side[k] = o
    split = .74
    for i, (x, y, tx, ty) in enumerate(path):
        u = i / (N - 1)
        if u > split:
            break
        # pressed head (fast swell), long taper; slight pressure wobble so the edge is not ruler-straight
        r = w * (min(1, .55 + u * 9) if u < .05 else 1 - .62 * ((u - .05) / (split - .05)) ** 1.3)
        r *= 1 + .06 * math.sin(u * 23 + seed)
        R = int(r) + 1
        for dy in range(-R, R + 1):
            for dx in range(-R, R + 1):
                if dx * dx + dy * dy <= r * r:
                    put(x + dx, y + dy, u, (-dx * ty + dy * tx) / r)
    # dry-brush tail: 2-3 bristle lines that fan slightly and stop at different lengths
    x, y, tx, ty = path[int(split * (N - 1))]
    nx, ny = -ty, tx
    rt = w * .38
    nb = 3 if w >= 10 else 2
    for b in range(nb):
        off = (b - (nb - 1) / 2) * rt * .9
        end = split + (1 - split) * rnd.uniform(.55, 1)
        thick = 2 if b == nb // 2 else 1
        for i in range(int(split * (N - 1)), int(end * (N - 1))):
            px, py, ptx, pty = path[i]
            u = i / (N - 1)
            f = (u - split) / (1 - split)
            o = off * (1 + .5 * f)
            if rnd.random() < .06 + .25 * f:                                  # bristle skips
                continue
            for t in range(thick):
                put(px - pty * (o + t), py + ptx * (o + t), u)
    for _ in range(rnd.randint(3, 5)):                                        # spatter, flung off near the head
        i = rnd.randint(0, int(N * .5)); px, py, ptx, pty = path[i]
        s = rnd.choice((-1, 1)) * rnd.uniform(w + 3, w + 10)
        sx, sy = px - pty * s + rnd.uniform(-4, 4), py + ptx * s + rnd.uniform(-4, 4)
        put(sx, sy, .9)
        if rnd.random() < .5:
            put(sx + rnd.choice((-1, 1)), sy, .9)
    bands = [rnd.uniform(-.7, .7) for _ in range(2)]
    for (x, y), u in ink.items():
        edge = any((x + a, y + b) not in ink for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1)))
        lit = (x - 1, y) not in ink or (x, y - 1) not in ink or (x - 1, y - 1) not in ink
        sheen = lit and (x + 1, y + 1) in ink and (x + 2, y + 2) in ink and u < .6
        o = side[(x, y)]
        streak = u > .4 and any(abs(o - b) < .05 + .1 * (u - .4) for b in bands)   # bristle streaks thinning the ink
        if sheen:
            col = BRUSH_INK[2]
        elif streak:
            col = BRUSH_INK[1]
        elif edge or u > split:
            col = BRUSH_INK[1]
        else:
            col = BRUSH_INK[0]
        c.set(x, y, col)


def _seal(c, cx, cy, s=18):
    """Red square chop with the character 林 (Lin) carved in white: two 木 trees side by side; worn stone edges."""
    r = SEAL
    form(c, mask_poly([(cx - s, cy - s), (cx + s, cy - s), (cx + s, cy + s), (cx - s, cy + s)]), r, 3, cuts=(-.3, .3, .8, 2))
    b = 4
    for k in (0, 1):                                                          # carved double border
        c.rect(cx - s + b + k, cy - s + b, cx - s + b + k, cy + s - b, PAPER)
        c.rect(cx + s - b - k, cy - s + b, cx + s - b - k, cy + s - b, PAPER)
        c.rect(cx - s + b, cy - s + b + k, cx + s - b, cy - s + b + k, PAPER)
        c.rect(cx - s + b, cy + s - b - k, cx + s - b, cy + s - b - k, PAPER)
    q = s / 18
    for ox in (-8, 8):                                                        # 木 x2, 2-px strokes
        x = cx + ox * q
        c.line(x - 6 * q, cy - 4 * q, x + 6 * q, cy - 4 * q, PAPER, 2)
        c.line(x, cy - 10 * q, x, cy + 10 * q, PAPER, 2)
        c.line(x, cy - 2 * q, x - 6 * q, cy + 8 * q, PAPER, 2)
        c.line(x, cy - 2 * q, x + 6 * q, cy + 8 * q, PAPER, 2)
    rnd = random.Random(7)                                                    # worn stone: ink loss + chipped edge
    for _ in range(int(s * 4)):
        x, y = cx + rnd.randint(-s, s), cy + rnd.randint(-s, s)
        if c.get(x, y) == PAPER:
            c.set(x, y, r[3])
        elif c.get(x, y) in r and rnd.random() < .35:
            c.set(x, y, r[1])
    for _ in range(int(s / 2)):
        x = cx + rnd.choice((-s, s)); y = cy + rnd.randint(-s, s)
        c.set(x, y, None)


def _teapot(c, x, y, pour=False):
    """Purple-clay (yixing) teapot with a bamboo bail handle, body centred (x, y); pour tips the spout down-left."""
    cl = ramp('#8a4a3a'); bam = ramp('#b8a060')
    for k in range(-10, 11):                                                  # bail handle arc
        yy = y - 18 + k * k / 9
        c.set(x + k, yy, bam[3] if k < 0 else bam[1]); c.set(x + k, yy + 1, bam[1] if k < 0 else bam[0])
    if pour:
        lock(c, (x - 10, y), (x - 16, y + 2), (x - 20, y + 8), 4.4, 2.2, cl, tipdark=False)
    else:
        lock(c, (x - 10, y), (x - 16, y - 2), (x - 19, y - 8), 4.4, 2.2, cl, tipdark=False)
    sball(c, x, y, 12, 9, cl, spec=.75)
    form(c, mask_ellipse(x, y - 9, 6.5, 2.4), cl, 2)                          # lid
    sball(c, x, y - 12, 2.4, 2, cl, spec=.6)                                  # knob
    c.line(x - 8, y + 8, x + 8, y + 8, cl[0]); c.line(x - 10, y - 2, x - 7, y - 6, cl[4])


def _cup(c, x, y, full=True):
    """Celadon cup, rim at y: lit left wall, crackle glaze dots, tea surface."""
    pc = ramp('#cfe6dc')
    form(c, mask_poly([(x - 5, y), (x + 5, y), (x + 4, y + 7), (x - 4, y + 7)]), pc, 2)
    c.rect(x - 2, y + 8, x + 2, y + 9, pc[0])                                 # foot ring
    c.line(x - 5, y, x + 5, y, pc[4])
    c.set(x - 1, y + 3, pc[1]); c.set(x + 2, y + 5, pc[1])
    if full:
        c.line(x - 4, y + 1, x + 4, y + 1, (176, 140, 60)); c.line(x - 3, y + 1, x - 1, y + 1, (214, 184, 100))
    else:
        c.line(x - 4, y + 1, x + 4, y + 1, pc[1])


def _steam(c, x, y, t):
    """Curling wisp, fading as it rises."""
    for k in range(9):
        c.set(x + round(1.6 * math.sin(t * 1.3 + k * .8)), y - k * 2, mix((240, 240, 236), (120, 130, 140), k / 9))
        if k < 5:
            c.set(x + 1 + round(1.6 * math.sin(t * 1.3 + k * .8)), y - k * 2, mix((220, 222, 220), (120, 130, 140), k / 6))


def _tray(c, x0, x1, y):
    """Low wooden tea tray with slats and grain."""
    w = ramp('#6a4630')
    form(c, mask_poly([(x0, y), (x1, y), (x1, y + 4), (x0, y + 4)]), w, 2)
    c.line(x0, y, x1, y, w[3])
    for x in range(x0 + 6, x1, 8):
        c.line(x, y + 1, x, y + 3, w[0])
    c.line(x0 + 3, y + 5, x0 + 3, y + 7, w[0]); c.line(x1 - 3, y + 5, x1 - 3, y + 7, w[0])


# ------------------------------------------------------------------ build
def build(R):
    out = []
    sheath = SHEATH

    # 1. BOW ON THE WIND
    fr = []
    c = R.draw(P(items=[sheath], arms=('back', 'back'), expr='neutral', hair_sway=1)); _leaves(c, 40, 6, 0)
    fr.append(F(c, 600, say='The wind has turned. This one must take his leave.'))
    c = R.draw(P(items=[sheath], arms=('chest', 'chest'), expr='closed', hair_sway=1)); _leaves(c, 40, 8, 1)
    fr.append(F(c, 450))
    c = R.draw(P(items=[sheath], arms=('chest', 'chest'), expr='closed', head_dy=1, dy=.5, hair_sway=1.5)); _leaves(c, 40, 9, 2)
    fr.append(F(c, 160))
    c = R.draw(P(items=[sheath], arms=('chest', 'chest'), expr='closed', head_dy=2, dy=1, hair_sway=2)); _leaves(c, 40, 10, 3)
    fr.append(F(c, 800, say='We crossed blades. We shared the road.'))
    c = R.draw(P(items=[sheath], arms=('front', 'front'), expr='smile', hair_sway=2)); _leaves(c, 40, 14, 4); _leaves(c, 41, 8, 3)
    fr.append(F(c, 700, ['wipe_leaves:15'], say='Mountains stay; rivers wander. We will meet again.'))
    for i, n in enumerate((40, 65, 88)):
        c = R.draw(P(items=[sheath], arms=('back', 'back'), expr='smile', hair_sway=3)); _leaves(c, 40, 18, 5 + i); _leaves(c, 42, 14, 4 + i)
        fr.append(F(c, 220, [f'wipe_leaves:{n}']))
    fr.append(F(Canvas(), 800, ['wipe_leaves:100']))
    out.append(dict(frames=fr, lines=[f['say'] for f in fr if 'say' in f],
                    action='Fist-and-palm salute, a slow deep bow, a smile - and a gust of leaves blows in from the right and carries the scene away.'))

    # 2. INK WASH
    fr = []
    def with_brush(pose, arm, strokes=()):
        c = R.draw(P(items=[sheath], arms=('back', arm), **pose))
        hx, hy = arm_pts(arm, 'R')[2]
        hy += round(pose.get('dy', 0) * 4)
        c.paste(_ol(lambda k: _brush(k, hx, hy)))
        for s in strokes:
            _stroke(c, *s)
        return c
    S1 = ([(8, 20), (40, 12), (80, 18), (120, 8)], 10, 1)
    S2 = ([(4, 80), (36, 92), (68, 84), (124, 100)], 13, 2)
    S3 = ([(20, 124), (28, 60), (16, 4)], 9, 3)
    S4 = ([(116, 120), (100, 68), (120, 28)], 9, 4)
    fr.append(F(with_brush(dict(expr='neutral'), 'low_out'), 600, say='Every story ends in ink.'))
    fr.append(F(with_brush(dict(expr='closed', hair_sway=1), 'out_up', [S1]), 450, say='Let me paint the last page.'))
    fr.append(F(with_brush(dict(expr='smirk', hair_sway=2, legs='wide'), 'out', [S1, S2]), 450))
    fr.append(F(with_brush(dict(expr='closed', hair_sway=1.5, legs='wide'), 'low_out', [S1, S2, S3]), 220))
    fr.append(F(with_brush(dict(expr='closed', hair_sway=1, legs='wide'), 'low_out', [S1, S2, S3, S4]), 500,
                ['wipe_ink:30'], say='A painting is never finished. Only... set down.'))
    for n in (55, 80, 100):
        fr.append(F(with_brush(dict(expr='closed', legs='wide'), 'low_out', [S1, S2, S3, S4]), 260, [f'wipe_ink:{n}']))
    c = Canvas(); _seal(c, 63, 62, 30)
    fr.append(F(c, 110, ['blackout', 'shake']))
    c = Canvas(); _seal(c, 63, 62, 24)
    fr.append(F(c, 1100, ['blackout'], say='Sealed. Until the next scroll.'))
    out.append(dict(frames=fr, lines=[f['say'] for f in fr if 'say' in f],
                    action='Draws a giant calligraphy brush and paints bold ink strokes across the glass; the ink floods the scene and a red 林 seal is stamped on the black.'))

    # 3. TWO CUPS OF TEA
    fr = []
    kneel = dict(legs='crouch', dy=2)
    C1, C2, POT = 84, 98, (112, 100)
    def tea(arms, expr, full=(False, False), pour=False, sip=False, steam=0, **kw):
        c = R.draw(P(items=[sheath], arms=arms, expr=expr, **kneel, **kw))
        def props(k):
            _tray(k, 74, 126, 114)
            if not sip:
                _cup(k, C1, 104, full[0])
            _cup(k, C2, 104, full[1])
            if pour:
                _teapot(k, 106, 86, True)
            else:
                _teapot(k, *POT)
        c.paste(_ol(props))
        if pour:                                                          # stream from the spout into cup one
            for y in range(95, 105):
                c.set(C1 + 2 + (y - 95) * .1, y, (230, 200, 120) if y % 3 else (196, 160, 80))
                c.set(C1 + 3 + (y - 95) * .1, y, (196, 160, 80))
        if sip:
            c.paste(_ol(lambda k: _cup(k, 72, 62, True)))
        for i, (x, f) in enumerate(((C1, full[0] and not sip), (C2, full[1]))):
            if f:
                _steam(c, x, 100, steam + i * 2)
        return c
    fr.append(F(tea(('front', 'front'), 'smile'), 800, say='Stay a moment. The water has only just boiled.'))
    fr.append(F(tea(('front', 'out'), 'closed', full=(False, True), pour=True, steam=1), 700, say='One cup for this humble one...'))
    fr.append(F(tea(('front', 'front'), 'closed', full=(True, True), steam=2), 500))
    fr.append(F(tea(('front', 'mouth'), 'closed', full=(True, True), sip=True, steam=3), 800))
    fr.append(F(tea(('front', 'front'), 'smile', full=(False, True), steam=4, head_dy=1), 1000, ['fade_black:15'],
                say='The second is for when you return.'))
    fr.append(F(tea(('front', 'front'), 'closed', full=(False, True), steam=5, head_dy=1), 700, ['fade_black:45'],
                say='Do not let it go cold.'))
    fr.append(F(tea(('front', 'front'), 'closed', full=(False, True), steam=6, head_dy=1), 450, ['fade_black:75']))
    fr.append(F(Canvas(), 800, ['fade_black:100']))
    out.append(dict(frames=fr, lines=[f['say'] for f in fr if 'say' in f],
                    action='Kneels at a tea tray, pours two cups, drinks one alone and leaves the second steaming for your return as the scene gently fades.'))

    # 4. MOON DUEL CUT
    fr = []
    fr.append(F(R.draw(P(items=[sheath], arms=('back', 'back'), expr='closed')), 700, say='The moon is full. One cut is enough.'))
    c = R.draw(P(items=[sheath], arms=('front', 'front'), expr='angry', legs='wide', glow=JADE)); fx.aura(c, JADE, 4)
    fr.append(F(c, 500, say='Stand still. This will not hurt.'))
    c = R.draw(P(items=[dict(kind='jian', hand='R', angle=-90, glow=JADE)], arms=('down', 'high'), expr='angry', legs='wide', hair_sway=2))
    fx.sparkle(c, 86, 3, '#e8fff8', True)
    fr.append(F(c, 160, ['flash']))
    c = R.draw(P(items=[dict(kind='jian', hand='R', angle=95, glow=JADE)], arms=('down', 'front'), expr='angry', legs='wide', dy=1, hair_sway=-2))
    for y in range(128):                                                  # the cut: one vertical line, screen-centre
        for x, col in ((60, (122, 240, 224)), (61, mix((122, 240, 224), (255, 255, 255), .4)), (62, (255, 255, 255)),
                       (63, (255, 255, 255)), (64, (255, 255, 255)), (65, mix((122, 240, 224), (255, 255, 255), .4)), (66, (122, 240, 224))):
            c.set(x, y, col)
    fr.append(F(c, 120, ['flash', 'shake']))
    c = R.draw(P(items=[sheath], arms=('back', 'back'), expr='closed', hair_sway=-1))
    c.line(63, 0, 63, 127, (200, 255, 248)); c.line(62, 0, 62, 127, (122, 240, 224))
    fr.append(F(c, 800, say='...It is already done.'))
    for n in (12, 35, 65):
        c = R.draw(P(items=[sheath], arms=('back', 'back'), expr='smirk'))
        fr.append(F(c, 240 if n > 12 else 600, [f'split:{n}'], say='Go in peace. Both halves of you.' if n == 12 else None))
    fr.append(F(Canvas(), 800, ['split:100']))
    out.append(dict(frames=fr, lines=[f['say'] for f in fr if 'say' in f],
                    action='Draws and cuts once, top to bottom, sheathes before you see it - then the whole screen slides apart in two clean halves.'))

    # 5. MEDITATION
    fr = []
    lotus = dict(items=[sheath], arms=('front', 'front'), legs='crouch', dy=2)
    lines = {0: 'Breathe in... the world.', 2: 'Breathe out... the noise.',
             4: 'When the breath is still, the path is still there.', 6: 'Rest well, wanderer.'}
    for i in range(8):
        strength = 1 - i / 8
        c = R.draw(P(expr='closed', head_dy=.25 * (i % 2), **lotus))
        col = mix((122, 240, 224), (30, 50, 60), 1 - strength)
        d = (8, 4, 6, 2, 4, 2, 2, 0)[i]
        if d:
            fx.aura(c, '#%02x%02x%02x' % col, d, i)
        fx.particles(c, 'qi', 5, max(0, int(12 * strength)), i)
        n = (0, 12, 25, 38, 52, 66, 84, 100)[i]
        fr.append(F(c if i < 7 else Canvas(), 900 if i == 7 else 520, [f'fade_black:{n}'] if n else None, say=lines.get(i)))
    out.append(dict(frames=fr, lines=[f['say'] for f in fr if 'say' in f],
                    action='Sits in lotus, eyes closed; his jade qi glow pulses with each breath, dimmer every time, until the world fades to black.'))
    return finish('wuxia', out)
