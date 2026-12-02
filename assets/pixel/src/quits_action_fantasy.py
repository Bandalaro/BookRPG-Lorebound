"""Extra quit animations for Kael Ashbrand (action fantasy). See quits.py. 128x128 (HD art 2): every coordinate is
in the rig's 128-space; props are drawn at that size (shaded logs, layered flame tongues, a real back view)."""
import math
from lib import Canvas, ramp, mix, form, lock, mask_poly, mask_ellipse
from genres_a import F, P, finish
import fx

OUT = (14, 10, 22)
WOOD = ramp('#7a4a2a')
FIRE = ((150, 40, 30), (220, 80, 30), (255, 150, 50), (255, 210, 90), (255, 248, 200))

# 3x5 pixel font (only the glyphs we need)
FONT = {
    'T': ('###', '.#.', '.#.', '.#.', '.#.'), 'H': ('#.#', '#.#', '###', '#.#', '#.#'),
    'E': ('###', '#..', '##.', '#..', '###'), 'N': ('#.#', '###', '###', '###', '#.#'),
    'D': ('##.', '#.#', '#.#', '#.#', '##.'), '?': ('##.', '..#', '.#.', '...', '.#.'),
    ' ': ('...',) * 5,
}


def text(c, s, x, y, col, scale=1, shadow=None, grad=None):
    """3x5 font scaled up; grad = colour for the bottom rows (vertical ember gradient), shadow = drop shadow."""
    for i, ch in enumerate(s):
        for gy, row in enumerate(FONT[ch]):
            for gx, v in enumerate(row):
                if v != '#':
                    continue
                px, py = x + (i * 4 + gx) * scale, y + gy * scale
                if shadow:
                    c.rect(px + 2, py + 2, px + scale + 1, py + scale + 1, shadow)
                for yy in range(scale):
                    t = (gy * scale + yy) / (5 * scale)
                    cc = col if grad is None else mix(col, grad, t)
                    c.rect(px, py + yy, px + scale - 1, py + yy, cc)
                if gy == 0 or row[gx] == '#' and (gy == 0 or FONT[ch][gy - 1][gx] != '#'):
                    c.rect(px, py, px + scale - 1, py, mix(col, (255, 255, 240), .6))      # lit top edge


def back_view(R, pose):
    """Kael seen from behind: the face becomes the back of his head (shaded hair with strands), the crimson cape
    falls over the torso from a gold collar."""
    c = R.draw(P(expr='closed', **pose))
    hr = R.hair
    hd = round(pose.get('head_dy', 0) * 4)
    keep = set(hr) | set(ramp('#c8d2de')) | set(ramp('#5a3a2a')) | set(R.accent) | set(R.top) | set(R.metal)
    m = {(x, y) for (x, y) in mask_ellipse(63.5, 37 + hd, 23, 25) if y <= 60 + hd and c.get(x, y) is not None
         and (c.get(x, y) not in keep or c.get(x, y) in hr) and all(c.get(x + dx, y + dy) is not None for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))}
    form(c, m, hr, 9, cuts=(-.2, .3, .72, .95))                               # face/ears -> back of the head
    inside = lambda x, y: (x, y) in m
    for k, x0 in enumerate(range(46, 84, 6)):                                  # hanging hair clumps from the crown
        x1 = 63.5 + (x0 - 63.5) * 1.15 + (2 if k % 2 else -2)
        lock(c, (x0 + (63.5 - x0) * .4, 16 + hd), (x0, 38 + hd), (x1, 60 + hd), 5, 1.2, hr, cond=inside)
    for x in range(40, 88):                                                    # darker nape under pointed hair tips
        tip = 51 + hd + round(3.5 * abs(math.sin((x - 40) * .42)))
        for y in range(tip - 2, 61 + hd):
            if (x, y) in m:
                c.set(x, y, hr[0] if y > tip else hr[1])
    for k, x0 in enumerate((50, 58, 67, 76)):                                  # strand-clump separations
        p0 = (63.5 + (x0 - 63.5) * .3, 18 + hd); p1 = (x0 + (2 if k < 2 else -2), 36 + hd); p2 = (63.5 + (x0 - 63.5) * 1.25, 54 + hd)
        for i in range(60):
            t = i / 59
            x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
            y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
            if (round(x), round(y)) in m:
                c.set(x, y, hr[0])
                if (round(x) + 1, round(y)) in m and t > .15:
                    c.set(x + 1, y, hr[1])                                     # the clump to the right turns away
    for (x, y) in m:                                                           # rim light on the upper-left clumps
        if x < 66 and y < 46 + hd and (c.get(x - 1, y) is None or c.get(x, y - 1) is None or
                                       ((x - 1, y) not in m and c.get(x - 1, y) not in hr)):
            c.set(x, y, hr[4])
            if (x + 1, y + 1) in m and c.get(x + 1, y + 1) != hr[0]:
                c.set(x + 1, y + 1, hr[3])
    cr, sw = R.cape, round(pose.get('cape_sway', 0) * 4)
    cape = Canvas()
    hem = lambda x: 118 + (3 if (x // 6) % 3 == 1 else 0) - (2 if (x // 9) % 4 == 0 else 0)
    cm = mask_poly([(42, 60), (85, 60), (100 + sw, 114), (27 + sw, 114)]) | \
        {(x, y) for x in range(28 + sw, 100 + sw) for y in range(110, hem(x - sw))}
    form(cape, cm, cr, 12, cuts=(-.1, .3, .72, .95))
    for x0, x1, ridge in ((52, 40, True), (60, 56, False), (68, 72, False), (76, 90, False), (57, 48, True), (72, 82, True)):
        for k in range(56):
            t = k / 55
            x = x0 + (x1 + sw - x0) * t + math.sin(t * 3) * 1.2
            y = 63 + 54 * t
            if (int(x), int(y)) in cm:
                cape.set(x, y, cr[1] if ridge else cr[0])
                if ridge:
                    cape.set(x - 1, y, cr[3])
    for x in range(28 + sw, 100 + sw):                                         # gold lining peeks at the hem
        y = hem(x - sw) - 1
        if cape.get(x, y) is not None:
            cape.set(x, y, R.accent[1] if (x // 6) % 3 != 1 else cr[0])
    a = R.accent
    form(cape, mask_poly([(42, 58), (85, 58), (83, 63), (44, 63)]), a, 2, cuts=(-.2, .3, .7, .95))   # gold collar
    for x in (50, 77):                                                         # clasps
        form(cape, mask_ellipse(x, 60.5, 3, 3), a, 2)
        cape.set(x - 1, 59, a[4])
    c.paste(cape.outline(OUT))
    return c


def campfire(c, x, y, size=3, t=0):
    """Crossed bark logs + layered flame tongues. size 0 = cold glowing embers only."""
    bark = ramp('#5a3a26')
    for (x0, y0, x1, y1) in ((x - 15, y + 2, x + 13, y - 4), (x - 13, y - 4, x + 15, y + 2)):
        lock(c, (x0, y0), ((x0 + x1) / 2, (y0 + y1) / 2 - 1), (x1, y1), 4.2, 3.6, bark, tipdark=False)
    for ex in (x - 15, x + 15):                                                # cut ends: pale rings
        c.rect(ex - 1, y - 2, ex + 1, y + 1, WOOD[3]); c.set(ex, y - 1, WOOD[1])
    for k in range(-10, 11, 3):                                                # bark grain
        c.set(x + k, y - 1 + (k % 2), bark[0])
    hot = FIRE[2] if size else (200, 70, 30)
    for k in range(-8, 9, 2):                                                  # coal bed
        c.set(x + k, y - 2 + (k * 7) % 3 // 2, hot if (k + t) % 4 else FIRE[3] if size else (140, 40, 30))
    if not size:
        for k, (dx, dy) in enumerate(((-3, -4), (2, -3), (5, -5))):
            c.set(x + dx, y + dy, (220, 80, 40) if (k + t) % 2 else (160, 50, 30))
        return
    h = 6 + size * 8
    for i, (col, ww, hh) in enumerate(((FIRE[1], 1, 1), (FIRE[2], .72, .78), (FIRE[3], .48, .56), (FIRE[4], .26, .32))):
        for j, ox in enumerate((-1, 0, 1)):                                    # three tongues per layer
            if i == 3 and j != 1:
                continue
            sway = math.sin(t * 1.7 + j * 2.1 + i) * size * .9
            top = h * hh * (1 if j == 1 else .72)
            base_w = size * 2.4 * ww + 1.5
            lock(c, (x + ox * size * 2.2 * ww, y - 3), (x + ox * size * 2 * ww + sway * .5, y - 3 - top * .5),
                 (x + ox * size * 1.2 * ww + sway, y - 3 - top), base_w, .6, [col] * 5, tipdark=False, flat=True)
    for k in range(size + 2):                                                  # sparks
        ex = x + ((k * 7 + t * 5) % 17) - 8
        ey = y - h - 2 - ((k * 6 + t * 5) % (h + 4))
        c.set(ex, ey, FIRE[4] if k % 2 else FIRE[3]); c.set(ex, ey + 1, FIRE[2])


def rot_cw(c):
    """Rotate 90 degrees clockwise (head goes right) and drop onto the ground line."""
    r = Canvas(c.w, c.h)
    for y in range(c.h):
        for x in range(c.w):
            r.px[y][x] = c.px[c.h - 1 - x][y]
    ys = [y for y in range(c.h) if any(r.px[y])]
    return r.shift(0, 123 - ys[-1])


def eyes(c, t):
    """Red eyes glowing in the dark around him - the horde at the gate; some blink."""
    for i, (x, y) in enumerate(((5, 60), (112, 52), (16, 88), (102, 80), (3, 106), (116, 102))):
        if (i + t) % 5:
            for ex in (x, x + 9):
                c.rect(ex, y, ex + 3, y + 1, (255, 70, 40)); c.set(ex + 1, y, (255, 200, 140))
                c.rect(ex, y + 2, ex + 3, y + 2, (150, 24, 30))
                c.set(ex - 1, y + 1, (110, 20, 30)); c.set(ex + 4, y + 1, (110, 20, 30))


def bolt(c, pts):
    """Forked lightning: white core, ice-blue body, a dim side fork."""
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        c.line(x0 - 2, y0, x1 - 2, y1, (120, 180, 255), 2)
        c.line(x0 + 2, y0, x1 + 2, y1, (160, 220, 255), 2)
        c.line(x0, y0, x1, y1, (255, 255, 255), 3)
    fx_, fy = pts[1]
    c.line(fx_, fy, fx_ + 12, fy + 6, (160, 220, 255)); c.line(fx_ + 12, fy + 6, fx_ + 16, fy + 4, (120, 180, 255))


def cut(c, hd=0, n=1):
    """A bleeding cut on his left cheek (screen left), n = 1..3 how far the blood has run."""
    x, y = 52, 44 + hd
    c.line(x, y, x + 4, y + 5, (110, 20, 30)); c.line(x + 1, y, x + 5, y + 5, (200, 44, 54))
    c.set(x + 1, y + 1, (255, 140, 140))
    if n > 1:
        c.line(x + 4, y + 6, x + 4, y + 5 + 3 * n, (180, 36, 46)); c.set(x + 4, y + 6 + 3 * n, (130, 20, 30))


def build(R):
    out = []
    planted = dict(kind='greatsword', hand='R', at=(94, 82), angle=90)
    back = dict(kind='greatsword', hand='L', at=(96, 52), angle=118, behind=True)
    held = lambda ang, glow=None: dict(kind='greatsword', hand='R', angle=ang, glow=glow)

    # 1. LAST STAND: turns his back, holds the gate alone, fade to white
    fr = []
    c = R.draw(P(items=[planted], arms=('hip', 'down'), expr='smile')); eyes(c, 1)
    fr.append(F(c, 800, say='Hear that? They\'re at the gate.'))
    c = R.draw(P(items=[planted], arms=('down', 'down'), expr='smirk', cape_sway=1)); eyes(c, 2)
    fr.append(F(c, 900, say='Go. I\'ll hold them.'))
    c = back_view(R, dict(items=[held(80)], arms=('down', 'front'), legs='wide', cape_sway=1)); eyes(c, 3)
    fr.append(F(c, 600))
    c = back_view(R, dict(items=[held(-40, '#ffb040')], arms=('out_up', 'out_up'), legs='wide', cape_sway=1.5)); eyes(c, 3)
    fr.append(F(c, 140))
    c = back_view(R, dict(items=[held(-90, '#ffb040')], arms=('high', 'high'), legs='wide', cape_sway=2))
    fx.aura(c, '#ff8a2a', 2); fx.particles(c, 'ember', 4, 12, 1); eyes(c, 4)
    fr.append(F(c, 900, ['shake'], say='Tell them Kael Ashbrand stood here.'))
    for i, n in enumerate((35, 70)):
        c = back_view(R, dict(items=[held(-90, '#ffb040')], arms=('high', 'high'), legs='wide', cape_sway=2 - i))
        fx.aura(c, '#ffd070', 2); fx.particles(c, 'ember', 4, 14, 2 + i)
        fr.append(F(c, 300, ['flash', f'fade_white:{n}'], say='Not one of them gets past!' if i == 0 else None))
    fr.append(F(c, 900, ['fade_white:100']))
    out.append(dict(frames=fr, lines=['Hear that? They\'re at the gate.', 'Go. I\'ll hold them.',
                                      'Tell them Kael Ashbrand stood here.', 'Not one of them gets past!'],
                    action='Turns his back to you and raises the burning greatsword alone at the gate as red eyes close in; the world fades to white.'))

    # 2. SHEATHE: tired smile, sheathes the sword, sits by a campfire that dies to embers
    fr = []
    fr.append(F(R.draw(P(items=[held(-60)], arms=('down', 'up'), expr='smile', head_dy=1)), 800,
                say='Enough swinging for one night.'))
    fr.append(F(R.draw(P(items=[dict(kind='greatsword', hand='R', angle=-125)], arms=('down', 'high'), expr='closed')), 400))
    for i in range(2):
        c = R.draw(P(items=[back], arms=('down', 'down'), expr='smile')); campfire(c, 18, 120, 3, i)
        fr.append(F(c, 350, say='Pull up a rock. The fire\'s warm.' if i == 0 else None))
    for i, (sz, ex, n) in enumerate(((3, 'smile', 0), (2, 'closed', 30), (1, 'closed', 60), (0, 'closed', 85))):
        c = R.draw(P(items=[back], arms=('front', 'front'), legs='crouch', expr=ex, dy=2, head_dy=1 if i > 1 else 0))
        campfire(c, 18, 120, sz, i + 2)
        fx.particles(c, 'ember', 30, 4 - i, i)
        say = {0: 'Same time tomorrow? I\'ll keep the embers going.', 2: 'Night, friend.'}.get(i)
        fr.append(F(c, 900 if i < 3 else 500, [f'fade_black:{n}'] if n else [], say=say))
    fr.append(F(c, 800, ['fade_black:100']))
    out.append(dict(frames=fr, lines=['Enough swinging for one night.', 'Pull up a rock. The fire\'s warm.',
                                      'Same time tomorrow? I\'ll keep the embers going.', 'Night, friend.'],
                    action='Smiles tiredly, sheathes the greatsword on his back and sits by a campfire; the flames die to embers as the screen fades to black.'))

    # 3. COMEDY: trips over his own cape mid-shout, iris closes on his embarrassed face
    fr = []
    c = R.draw(P(items=[held(-90)], arms=('high', 'high'), expr='grin', legs='wide', cape_sway=1))
    fx.particles(c, 'ember', 5, 6, 0)
    fr.append(F(c, 800, say='FOR VHARN! FOR GLORY! FOR-'))
    c = R.draw(P(items=[held(-60)], arms=('out_up', 'high'), expr='shock', legs='stepR', dx=2, cape_sway=-3))
    fr.append(F(c, 250, say='-my CAPE?!'))
    tilt = R.draw(P(items=[held(-60)], arms=('out_up', 'out_up'), expr='shock', cape_sway=-2))
    half = Canvas()                                                           # mid-fall: 45 degrees, nearest sample
    for y in range(128):
        for x in range(128):
            u, v = x - 64, y - 123
            sx, sy = round(u * .7071 + v * .7071 + 64), round(-u * .7071 + v * .7071 + 123)
            if 0 <= sx < 128 and 0 <= sy < 128:
                half.px[y][x] = tilt.px[sy][sx]
    fr.append(F(half, 70))
    c = rot_cw(tilt)
    for k in range(5):                                                        # dust puff where he lands
        fx.particles(c, 'dust', 50 + k, 3, k)
    fr.append(F(c, 120, ['shake']))
    c = rot_cw(R.draw(P(arms=('out_up', 'out_up'), expr='closed')))
    for sx, sy in ((88, 56), (104, 62), (116, 76)):
        fx.sparkle(c, sx, sy, '#ffe070')
    fr.append(F(c, 700, say='...'))
    c = R.draw(P(arms=('face', 'down'), legs='crouch', expr='closed', blush=True, dy=2, cape_sway=-1))
    fr.append(F(c, 900, say='You saw nothing. Nothing!'))
    for n in (45, 72, 88):
        c = R.draw(P(arms=('face', 'down'), legs='crouch', expr='smirk', blush=True, dy=2, cape_sway=-1))
        fr.append(F(c, 350, [f'iris:{n}'], say='Off you go. Quickly now.' if n == 45 else None))
    fr.append(F(c, 800, ['iris:100']))
    out.append(dict(frames=fr, lines=['FOR VHARN! FOR GLORY! FOR-', '-my CAPE?!', '...', 'You saw nothing. Nothing!',
                                      'Off you go. Quickly now.'],
                    action='Raises the sword mid-battle-cry, trips over his own cape and faceplants; sits up red-faced as an iris closes on him.'))

    # 4. VICTORY POSE: sword to the sky, lightning, cut to a scrolling "THE END?"
    fr = []
    c = R.draw(P(items=[held(-90)], arms=('high', 'high'), expr='grin', legs='wide', cape_sway=2))
    fx.particles(c, 'ember', 6, 8, 0)
    fr.append(F(c, 800, say='Another dawn. Another victory!'))
    c = R.draw(P(items=[held(-90, '#9fe8ff')], arms=('high', 'high'), expr='grin', legs='wide', cape_sway=2))
    fx.aura(c, '#9fe8ff', 4)
    bolt(c, [(90, 0), (80, 6), (92, 11), (84, 17)])
    fx.sparkle(c, 86, 16, '#ffffff', True)
    fr.append(F(c, 150, ['flash', 'shake'], say='HA! Did you SEE that?!'))
    fr.append(F(c, 120, ['invert']))
    for k, y in enumerate((116, 84, 52, 30)):
        c = Canvas()
        g0, g1, sh = (255, 230, 150), (230, 120, 50), (90, 30, 24)
        text(c, 'THE', 28, y, g0, 6, sh, g1)
        text(c, 'END', 16, y + 38, g0, 6, sh, g1)
        if k == 3:
            text(c, '?', 92, y + 38, (255, 150, 80), 6, (90, 20, 20), (220, 60, 40))
            fx.sparkle(c, 112, y + 30, '#ffd070', True)
        fx.particles(c, 'ember', 70, k * 3, k)
        fr.append(F(c, 450 if k < 3 else 1000, ['blackout'], say='...Or is it?' if k == 3 else None))
    out.append(dict(frames=fr, lines=['Another dawn. Another victory!', 'HA! Did you SEE that?!', '...Or is it?'],
                    action='Thrusts the greatsword at the sky, lightning strikes the blade, and the screen cuts to black as "THE END?" scrolls up in ember gold.'))

    # 5. WOUNDED: drops to one knee, fades to dusk
    fr = []
    c = R.draw(P(items=[planted], arms=('hip', 'down'), expr='sad', legs='stepR', head_dy=1)); cut(c, 4, 1)
    fr.append(F(c, 900, say='Heh... that last one... got through.'))
    kneel = lambda ex, hd: R.draw(P(items=[dict(kind='greatsword', hand='R', at=(88, 94), angle=90)],
                                    arms=('front', 'front'), legs='crouch', expr=ex, dy=3, head_dy=hd))
    c = kneel('sad', 1); cut(c, 16, 2)
    fr.append(F(c, 150, ['shake']))
    fr.append(F(c, 900, say='Don\'t look at me like that. I\'m fine.'))
    c = kneel('closed', 2); cut(c, 20, 3); fx.particles(c, 'ember', 8, 4, 1)
    fr.append(F(c, 900, ['fade_sepia:50'], say='Rest... I\'ll rest too.'))
    fr.append(F(c, 700, ['fade_sepia:100'], say='Wake me when the bells ring.'))
    fr.append(F(c, 500, ['fade_sepia:100', 'fade_black:50']))
    fr.append(F(c, 900, ['fade_sepia:100', 'fade_black:100']))
    out.append(dict(frames=fr, lines=['Heh... that last one... got through.', 'Don\'t look at me like that. I\'m fine.',
                                      'Rest... I\'ll rest too.', 'Wake me when the bells ring.'],
                    action='Wounded, he staggers and drops to one knee on the planted sword, closes his eyes, and the scene fades to dusk sepia, then black.'))
    return finish('action_fantasy', out)
