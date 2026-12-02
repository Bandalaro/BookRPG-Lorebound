"""Extra quit animations for The Girl in Room 13 (eerie, not gory). See quits.py.
128x128 (HD art 2): coordinates in the rig's 128-space; Door 13 (grained, rotting wood, brass plate), the music
box (lacquer, mirror lid, tiny dancer, turning key) and her reflection in the glass are drawn at that size."""
import random

from lib import Canvas, ramp, mix, form, mask_poly, mask_ellipse
from rig import sball
from closeup import closeup
from genres_a import F, P, finish
import fx

EYE_RED = lambda p: p[0] > 170 and p[1] < 90 and p[2] < 90     # her one red eye survives any darkness
FOOT = 123                                                      # rig: bottom row of the feet


def _lines(fr):
    return [f['say'] for f in fr if f.get('say')]


def dark(c, t, keep_eye=True):
    """Darken the sprite toward the corridor black, but leave the red eye burning."""
    out = c.copy()
    out.recolor_if(lambda x, y, p: None if keep_eye and EYE_RED(p) else mix(p, (6, 8, 10), t))
    return out


def shrink(c, s, foot_y):
    """Box-filtered downscale of the whole sprite (feet on foot_y) so she stands further down the corridor;
    the red eye pixel wins its cell so it never blurs away."""
    out = Canvas()
    n = int(128 * s)
    ox, oy = 64 - n // 2, foot_y - int(FOOT * s)
    for ty in range(n):
        for tx in range(n):
            x0, x1 = int(tx / s), max(int(tx / s) + 1, int((tx + 1) / s))
            y0, y1 = int(ty / s), max(int(ty / s) + 1, int((ty + 1) / s))
            px = [c.px[y][x] for y in range(y0, min(128, y1)) for x in range(x0, min(128, x1)) if c.px[y][x] is not None]
            if len(px) * 2 < (x1 - x0) * (y1 - y0):
                continue
            red = [p for p in px if EYE_RED(p)]
            p = red[0] if red else tuple(sum(q[i] for q in px) // len(px) for i in range(3))
            out.set(ox + tx, oy + ty, p)
    return out


# ------------------------------------------------------------------ Door 13
WOOD = ramp('#5a4030')
FRAME = ramp('#3e2c24')
BRASS = ramp('#b08a3a')
DIGIT = {'1': ('.#.', '##.', '.#.', '.#.', '###'), '3': ('##.', '..#', '.#.', '..#', '##.')}


def door_back(c):
    """Doorway into pitch black: rotten moulded frame + an interior that darkens with depth, cold light at the sill."""
    form(c, mask_poly([(22, 0), (105, 0), (105, 120), (22, 120)]), FRAME, 4, cuts=(-.2, .3, .72, .95))
    c.rect(26, 2, 27, 120, FRAME[3]); c.rect(100, 2, 101, 120, FRAME[0])            # moulding lines
    for y in range(8, 118, 11):                                                       # grain + cracks in the frame
        c.line(24, y, 24, y + 4, FRAME[1]); c.line(103, y + 5, 103, y + 8, FRAME[1])
    c.rect(32, 6, 95, 120, (10, 8, 12))
    for y in range(100, 121):                                                         # light spilling at the sill
        c.rect(32, y, 95, y, mix((10, 8, 12), (40, 46, 42), (y - 100) / 26))
    form(c, mask_poly([(18, 118), (109, 118), (109, 123), (18, 123)]), FRAME, 2)      # threshold


def door_panel(c, shut):
    """Door swinging shut from the left hinge; shut 0..1 = how much of the doorway it covers."""
    if shut <= 0:
        return
    x0, x1 = 32, 32 + int(63 * shut)
    w = x1 - x0
    form(c, mask_poly([(x0, 6), (x1, 6), (x1, 120), (x0, 120)]), WOOD, 3, cuts=(-.3, .3, .8, 2))
    rnd = random.Random(13)
    for k in range(14):                                                               # vertical grain, foreshortened
        gx = x0 + int((k * 4.7) % max(1, w))
        y = rnd.randint(8, 80)
        c.line(gx, y, gx, y + rnd.randint(10, 30), WOOD[1])
    if w >= 16:                                                                       # recessed panels
        for y0, y1 in ((16, 52), (62, 110)):
            a, b = x0 + max(3, w // 6), x1 - max(3, w // 6)
            form(c, mask_poly([(a, y0), (b, y0), (b, y1), (a, y1)]), WOOD, 2, cuts=(-.6, -.1, .6, 2))
            c.line(a, y0, b, y0, WOOD[0]); c.line(a, y0, a, y1, WOOD[0])
            c.line(a, y1, b, y1, WOOD[3]); c.line(b, y0, b, y1, WOOD[3])
    for y in range(100, 120):                                                         # damp rot creeping up from the floor
        for x in range(x0 + 1, x1):
            if y > 104 + 6 * abs(((x - x0) * 7 % 23) / 23 - .5) * 2 and c.get(x, y) is not None:
                c.set(x, y, mix(c.get(x, y), (26, 34, 20), .35))
    c.rect(x1, 6, x1, 120, WOOD[4] if shut < 1 else WOOD[0])                         # lit leading edge
    if shut < 1:
        c.rect(x1 + 1, 6, x1 + 2, 120, WOOD[3])
    if shut > .75:                                                                    # number plate + knob
        px = x0 + w // 2 - 9
        form(c, mask_poly([(px, 26), (px + 18, 26), (px + 18, 38), (px, 38)]), BRASS, 2)
        for i, ch in enumerate('13'):
            for gy, row in enumerate(DIGIT[ch]):
                for gx, v in enumerate(row):
                    if v == '#':
                        c.rect(px + 3 + i * 7 + gx * 2, 28 + gy * 2, px + 4 + i * 7 + gx * 2, 29 + gy * 2, BRASS[4])
                        c.set(px + 4 + i * 7 + gx * 2, 29 + gy * 2, BRASS[0])
        sball(c, x1 - 8, 68, 3, 3, BRASS, spec=.6)


def door_scene(girl, shut):
    c = Canvas()
    door_back(c)
    if girl is not None:
        c.paste(girl)
    door_panel(c, shut)
    return c


# ------------------------------------------------------------------ Music box
BOX = ramp('#6a3a3a')
BONE = (228, 220, 200)


def music_box(c, crank, notes, t):
    """Small lacquered music box held at the chest: open mirror lid, tiny turning dancer, crank key, notes."""
    x0, y0 = 50, 76
    form(c, mask_poly([(x0, y0), (x0 + 28, y0), (x0 + 24, y0 - 14), (x0 + 4, y0 - 14)]), BOX, 2)          # open lid
    form(c, mask_poly([(x0 + 4, y0 - 2), (x0 + 24, y0 - 2), (x0 + 22, y0 - 12), (x0 + 6, y0 - 12)]),
         [(90, 80, 86), (120, 110, 112), (150, 138, 136), (180, 170, 166), (210, 204, 200)], 2)            # tarnished mirror
    c.line(x0 + 9, y0 - 10, x0 + 12, y0 - 6, (226, 222, 216))
    dx = x0 + 14                                                                                          # dancer
    c.rect(dx, y0 - 9, dx + 1, y0 - 2, BONE); sball(c, dx + .5, y0 - 11, 1.6, 1.6, ramp('#f0d8c8'))
    arm = (-1, 1) if crank % 2 else (1, -1)
    c.line(dx, y0 - 8, dx - 3 * arm[0], y0 - 10, BONE); c.line(dx + 1, y0 - 8, dx + 1 + 3 * arm[0], y0 - 6, BONE)
    c.rect(dx - 2, y0 - 3, dx + 3, y0 - 2, (230, 170, 180)); c.set(dx - 3, y0 - 2, (200, 140, 150))
    form(c, mask_poly([(x0, y0), (x0 + 28, y0), (x0 + 28, y0 + 16), (x0, y0 + 16)]), BOX, 3, cuts=(-.2, .3, .7, .9))  # body
    c.line(x0, y0, x0 + 28, y0, BOX[4])
    for x in range(x0 + 3, x0 + 26):                                                                       # gilt band
        c.set(x, y0 + 6, BRASS[2] if x % 3 else BRASS[3])
    sball(c, x0 + 14, y0 + 10, 3, 2.6, BRASS, spec=.6)                                                    # keyhole escutcheon
    c.set(x0 + 14, y0 + 10, BRASS[0]); c.set(x0 + 14, y0 + 11, BRASS[0])
    kx, ky = x0 + 32, y0 + 8                                                                               # crank key, 4 phases
    c.line(x0 + 29, ky, kx, ky, BRASS[1])
    k = crank % 4
    ends = {0: ((0, -6), (0, 6)), 1: ((-4, -4), (4, 4)), 2: ((-6, 0), (6, 0)), 3: ((-4, 4), (4, -4))}[k]
    (ax, ay), (bx, by) = ends
    c.line(kx + ax, ky + ay, kx + bx, ky + by, BRASS[3], 2)
    sball(c, kx + ax, ky + ay, 2.2, 2.2, BRASS, spec=.5); sball(c, kx + bx, ky + by, 2.2, 2.2, BRASS, spec=.5)
    for i in range(notes):                                                                                 # quavers rising
        nx = 44 + (i * 26 + t * 10) % 48
        ny = 60 - ((i * 14 + t * 12) % 44)
        col = mix(BONE, (90, 100, 104), (60 - ny) / 60)
        form(c, mask_ellipse(nx + 1, ny + 7, 2.2, 1.7), [col] * 5, 1)
        c.rect(nx + 3, ny, nx + 3, ny + 6, col); c.line(nx + 3, ny, nx + 6, ny + 2, col)


# ------------------------------------------------------------------ reflection / static
def reflection(R, t):
    """Her face as a faint reflection in the screen glass: cold, washed-out, fading smoothly at the edges."""
    cu = closeup(R, 'sad', '#ff2030')
    out = Canvas()
    glass = (14, 20, 28)
    for y in range(128):
        for x in range(128):
            p = cu.px[y][x]
            if p is None:
                continue
            if EYE_RED(p):
                out.px[y][x] = p
                continue
            edge = min(1, min(x, 127 - x, y, 127 - y) / 26)                     # the reflection melts into the glass
            a = t * edge
            if a < .12:
                continue
            v = (p[0] * 3 + p[1] * 6 + p[2]) // 10
            ghost = (v * 2 // 3, v * 2 // 3 + 10, v * 2 // 3 + 24)
            a = round(a * 6) / 6                                                 # 6 opacity steps: smooth, few colours
            out.px[y][x] = mix(glass, ghost, a)
    for k in range(2):                                                           # a faint streak of light across the glass
        for i in range(0, 80, 2 + k):
            out.set(20 + k * 8 + i * .8, 116 - i * 1.3, (120, 138, 150))
            out.set(21 + k * 8 + i * .8, 116 - i * 1.3, (80, 96, 108))
    return out


def snow_girl(c, strength, seed):
    """Her silhouette rebuilt from TV snow: the brighter she was, the brighter the static (grainy on purpose)."""
    rnd = random.Random(seed)
    out = Canvas()
    for y in range(128):
        for x in range(128):
            p = c.px[y][x]
            if p is None or rnd.random() > strength:
                continue
            v = (p[0] * 3 + p[1] * 6 + p[2]) // 10
            n = rnd.choice((-60, -20, 20, 50))
            g = max(10, min(240, v + n)) // 16 * 16
            out.px[y][x] = (230, 30, 40) if EYE_RED(p) else (g, g, g + 6)
    return out


def build(R):
    base = R.draw(P(arms=('down', 'down')))
    tilt = R.draw(P(arms=('down', 'down'), head_dy=1))
    doll = R.draw(P(arms=('down', 'forward'), items=[dict(kind='doll', hand='R', at=(74, 82))], head_dy=1))
    out = []

    # 1. Lights Out - the hall goes dark light by light; each time it comes back she is closer.
    fr = [F(dark(shrink(base, .5, 60), .3), 650, say='The lights here are very old.'),
          F(Canvas(), 110, ['flicker', 'fade_black:40']),
          F(dark(shrink(tilt, .75, 90), .35), 650, ['fade_black:30'], say='They go out one by one...'),
          F(Canvas(), 110, ['flicker', 'fade_black:70']),
          F(dark(doll, .5), 650, ['fade_black:60'], say='...and the last one is always yours.'),
          F(Canvas(), 90, ['blackout']),
          F(closeup(R, 'neutral', '#ff2030'), 950, ['flicker'], say='Goodnight.'),
          F(Canvas(), 850, ['blackout', 'fade_black:100'])]
    out.append(dict(frames=fr, lines=_lines(fr),
                    action='The corridor lights die one by one; between each flicker she stands closer, until a last '
                           'flicker shows her face right at the glass - then darkness.'))

    # 2. Door 13 - she backs into her room and the door closes by itself; a knock from the other side.
    fr = [F(door_scene(doll, .1), 650, say='I have to go back in now.'),
          F(door_scene(dark(R.draw(P(arms=('down', 'down'), dy=-1, head_dy=1)), .35), .2), 600,
            say='Room 13 gets lonely without me.'),
          F(door_scene(dark(R.draw(P(arms=('down', 'down'), dy=-2, head_dy=1)), .65), .45), 600,
            say='Leave your light on tonight?'),
          F(door_scene(dark(R.draw(P(arms=('down', 'down'), dy=-2)), .9), .75), 500),
          F(door_scene(None, .92), 120),
          F(door_scene(None, 1), 700, ['dim']),
          F(door_scene(None, 1), 160, ['shake', 'dim'], say='*knock... knock*'),
          F(door_scene(None, 1), 1000, ['dim']),
          F(Canvas(), 900, ['blackout', 'fade_black:100'], say='...your turn.')]
    out.append(dict(frames=fr, lines=_lines(fr),
                    action='She steps backwards into the dark of Room 13 and the door swings shut on its own; a soft '
                           'knock from inside, a long silence, then black.'))

    # 3. Gone - the hallway is empty; only her reflection is left in the screen glass.
    fr = [F(tilt, 500, say='Close your eyes for a second.'),
          F(Canvas(), 140, ['blackout']),
          F(Canvas(), 800, ['dim'], say="I'm not in the hallway anymore."),
          F(reflection(R, .3), 700, ['dim'], say="I'm in the glass. Right where your face is."),
          F(reflection(R, .7), 900, ['dim', 'fade_black:35'], say="When the screen goes dark, you'll see us both."),
          F(reflection(R, .3), 500, ['fade_black:70']),
          F(Canvas(), 850, ['fade_black:100'])]
    out.append(dict(frames=fr, lines=_lines(fr),
                    action='A blink and the corridor is empty - only her faint reflection is left in the screen glass, '
                           'watching, as everything fades to black.'))

    # 4. Static Visit - the screen turns to snow and she is made of it; then the old TV switches off.
    tvfx = ['static', 'fade_bw:90']
    fr = [F(Canvas(), 450, tvfx + ['dim']),
          F(snow_girl(base, .25, 1), 450, tvfx + ['glitch'], say='Can you see me? The signal is weak here.'),
          F(snow_girl(tilt, .55, 2), 550, tvfx, say='I live between the channels.'),
          F(fx.glitch(snow_girl(tilt, .7, 3), 4, 12, 6), 110, tvfx + ['glitch']),
          F(snow_girl(doll, .85, 4), 750, tvfx, say="Don't change the channel. I'll still be on."),
          F(snow_girl(doll, .85, 5), 140, tvfx + ['tv_off:30']),
          F(snow_girl(doll, .85, 6), 140, tvfx + ['tv_off:55']),
          F(snow_girl(doll, .85, 7), 220, tvfx + ['tv_off:80']),
          F(Canvas(), 800, ['tv_off:100'])]
    out.append(dict(frames=fr, lines=_lines(fr),
                    action='The picture dissolves into TV snow and her silhouette forms out of the static, offering '
                           'the doll - then the old set clicks off to a shrinking white dot.'))

    # 5. Music Box - she holds a music box that winds down slower and slower; she hums; the iris closes.
    hold = lambda e='neutral', hd=1: R.draw(P(arms=('front', 'front'), expr=e, head_dy=hd))
    fr = []
    for i, (ms, notes, say) in enumerate(((300, 4, "Mama's music box. Listen."), (300, 4, None), (380, 4, None),
                                          (500, 3, 'Hm hm hmm... hm hm...'), (680, 2, None),
                                          (900, 1, 'It always stops before the song ends.'))):
        c = hold('closed' if i in (3, 4) else 'neutral'); music_box(c, i, notes, i)
        fr.append(F(c, ms, say=say))
    c = hold('sad'); music_box(c, 5, 0, 6)
    fr += [F(c, 900, ['iris:40'], say='...Wind it again tomorrow. Promise?'),
           F(c, 450, ['iris:72']),
           F(c, 800, ['iris:100'])]
    out.append(dict(frames=fr, lines=_lines(fr),
                    action='She holds out a little music box; its key turns slower and slower while she hums along, '
                           'it stops mid-song, and an iris closes on it.'))
    return finish('horror', out)
