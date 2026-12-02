"""Extra quit animations for NYX-07 (cool, playful). See quits.py. 128x128 (HD art 2)."""
import random
from lib import Canvas, ramp, mix, mask_ellipse, mask_capsule, mask_poly, form
from closeup import closeup
from rig import sball, OUT
from genres_b import F, P, hand, holo, prop, fit_items
import fx

PINK = ramp('#ff2fa0')
CYAN = ramp('#00f0ff')
GLYPH = {  # 3x5 pixel font, only the letters we need
    'S': ('111', '100', '111', '001', '111'), 'E': ('111', '100', '110', '100', '111'),
    'I': ('111', '010', '010', '010', '111'), 'O': ('111', '101', '101', '101', '111'),
    'N': ('110', '101', '101', '101', '101'), 'T': ('111', '010', '010', '010', '010'),
    'R': ('110', '101', '110', '101', '101'), 'M': ('101', '111', '111', '101', '101'),
    'A': ('010', '101', '111', '101', '101'), 'D': ('110', '101', '101', '101', '110'),
    'B': ('110', '101', '110', '101', '110'), 'Y': ('101', '101', '010', '010', '010'), ' ': ('000',) * 5,
}


def _lines(fr):
    return [f['say'] for f in fr if f.get('say')]


def text(c, s, x, y, col, k=1):
    for ch in s:
        for gy, row in enumerate(GLYPH[ch]):
            for gx, bit in enumerate(row):
                if bit == '1':
                    c.rect(x + gx * k, y + gy * k, x + gx * k + k - 1, y + gy * k + k - 1, col)
        x += 4 * k


def term_panel(c, typed, cursor):
    """HUD terminal over her legs: 'SESSION / TERMINATED' typed out letter by letter (2x font, glowing)."""
    full = 'SESSION TERMINATED'
    s = full[:typed]
    x0, y0, x1, y1 = 20, 92, 107, 125
    c.rect(x0, y0, x1, y1, (8, 10, 24))
    for y in range(y0 + 2, y1, 3):                                       # scanlines
        c.line(x0 + 1, y, x1 - 1, y, (14, 20, 40))
    c.rect(x0 + 1, y0 + 1, x1 - 1, y0 + 3, (0, 70, 96))
    for x in range(x0, x1 + 1):
        c.set(x, y0, CYAN[3] if x % 6 else CYAN[4]); c.set(x, y1, CYAN[1])
    c.rect(x0, y0, x0, y1, CYAN[2]); c.rect(x1, y0, x1, y1, CYAN[1])
    c.rect(x1 - 6, y0 + 1, x1 - 3, y0 + 2, PINK[3])
    l1, l2 = s[:7], s[8:]
    L = Canvas()
    text(L, l1, 36, 97, PINK[3], 2)
    text(L, l2, 24, 112, PINK[3], 2)
    for y in range(L.h):                                                  # soft pink bloom one px around the letters
        for x in range(L.w):
            if L.px[y][x] is None and any(L.get(x + dx, y + dy) == PINK[3] for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                if c.get(x, y) is not None:
                    c.set(x, y, (70, 14, 52))
    c.paste(L)
    for y in range(c.h):
        for x in range(c.w):
            if L.px[y][x] is not None and (y % 2 == 0) and L.get(x, y - 1) is None:
                c.set(x, y, PINK[4])                                      # hot top edge of each stroke
    if cursor:
        cx, cy = (36 + 8 * len(l1), 97) if typed <= 7 else (24 + 8 * len(l2), 112)
        c.rect(cx, cy, cx + 5, cy + 9, CYAN[4]); c.rect(cx + 5, cy, cx + 5, cy + 9, CYAN[2])


def dissolve(c, t, seed=7):
    """Break the sprite into pixels: 2x2 cells drop out in hashed order (the head first) and drift up-right
    as loose glowing bits."""
    rnd = random.Random(seed)
    out = Canvas()
    for y in range(0, 128, 2):
        for x in range(0, 128, 2):
            cell = [(x + dx, y + dy) for dy in (0, 1) for dx in (0, 1) if c.px[y + dy][x + dx] is not None]
            if not cell:
                continue
            h = rnd.random() * .7 + (127 - y) / 128 * .3
            if h > t:
                for px, py in cell:
                    out.px[py][px] = c.px[py][px]
            elif h > t - .3:
                d = (t - h) / .3
                col = c.px[cell[0][1]][cell[0][0]]
                bx, by = x + int(d * 20 + rnd.random() * 8), y - int(d * 32)
                out.rect(bx, by, bx + 1, by + 1, mix(col, CYAN[4], .4 + .4 * d))
    return out


def holo_fade(c, t, seed=0):
    """Hologram losing signal: cyan cast, scanline bands eaten away as t rises (0 = solid, 1 = gone)."""
    out = Canvas()
    rnd = random.Random(seed)
    for y in range(128):
        band = (y // 4) % 4
        if band < int(t * 4) or rnd.random() < t * .5:
            continue
        bright = y % 4 == 0
        for x in range(128):
            p = c.px[y][x]
            if p is not None:
                out.px[y][x] = mix(p, CYAN[4] if bright else CYAN[3], .25 + .5 * t)
    return out


def neon_word(word, on=True):
    """A neon tube sign: dark glass tube when off; lit = hot white-pink core, pink tube, magenta bloom."""
    c = Canvas()
    k = 6
    x0 = 64 - (len(word) * 4 * k - k) // 2
    y0 = 42
    tube = Canvas(); text(tube, word, x0, y0, PINK[2], k)
    for y in range(128):
        for x in range(128):
            if tube.px[y][x] is not None:
                inner = all(tube.get(x + dx, y + dy) is not None for dx, dy in ((2, 0), (-2, 0), (0, 2), (0, -2)))
                if not on:
                    c.set(x, y, (86, 26, 64) if inner else (52, 18, 44))
                else:
                    edge = not all(tube.get(x + dx, y + dy) is not None for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))
                    c.set(x, y, (255, 226, 244) if inner else (PINK[2] if edge else PINK[3]))
    c.rect(x0 - 6, y0 + 5 * k + 4, x0 + len(word) * 4 * k, y0 + 5 * k + 5, (40, 40, 52))
    for bx in (x0 + 4, x0 + len(word) * 4 * k - 10):
        c.rect(bx, y0 + 5 * k, bx + 1, y0 + 5 * k + 4, (70, 70, 84))
    if on:
        fx.aura(c, '#ff2fa0', 5)
    return c


def shield(c, t=0):
    """Translucent firewall: a hexagon-ish lattice of cyan light in front of her, bright nodes."""
    out = c.copy()
    for y in range(4, 124):
        for x in range(10, 118):
            on = (x + y + t * 2) % 16 == 0 or (x - y + t * 2) % 16 == 0
            if on:
                p = out.px[y][x]
                node = (x + y + t * 2) % 16 == 0 and (x - y + t * 2) % 16 == 0
                out.px[y][x] = (255, 255, 255) if node else (mix(p, CYAN[4], .45) if p else CYAN[1 + ((x // 8 + y // 8) % 2)])
    for y in (4, 123):
        for x in range(10, 118):
            out.px[y][x] = CYAN[3]
    return out


def drone(c, x, y, t):
    """Courier drone ~36x20: gunmetal pod with a lit sensor eye, two rotor arms with spinning blur, tail light,
    grab bar hanging under it."""
    m = ramp('#4a5266')

    def d(L):
        for sx in (x - 18, x + 18):
            form(L, mask_capsule(x, y + 1, sx, y - 1, 1.6), m, 2)            # rotor arms
            sball(L, sx, y - 2, 3, 2.4, m, spec=.6)                          # motor hubs
        form(L, mask_ellipse(x, y + 3, 9, 5.4), m, 5)                        # pod
        L.line(x - 7, y + 2, x + 5, y + 2, m[0])
        for (xx, yy) in mask_ellipse(x + 4, y + 4, 2.6, 2.2):
            L.set(xx, yy, CYAN[4] if (xx - x - 4) + (yy - y - 4) < 0 else CYAN[2])
        L.set(x - 8, y + 4, PINK[4]); L.set(x - 9, y + 4, PINK[2])
        L.rect(x - 4, y + 9, x - 4, y + 13, m[1]); L.rect(x + 4, y + 9, x + 4, y + 13, m[1])   # grab bar
        L.rect(x - 4, y + 13, x + 4, y + 14, m[3])
    prop(c, d)
    span = (8, 12, 6)[t % 3]
    for sx in (x - 18, x + 18):                                          # rotor blur
        c.line(sx - span, y - 5, sx + span, y - 5, (210, 226, 240))
        c.line(sx - span + 2, y - 6, sx + span - 2, y - 6, (150, 168, 190))
        c.set(sx - span - 1, y - 5, (120, 140, 160)); c.set(sx + span + 1, y - 5, (120, 140, 160))


def neon_off(c, pink=False, cyan=False, eyes_on=True, t=.0):
    """Power down her suit's neon by colour; optionally keep the cyber-eyes lit."""
    out = c.copy()

    def f(x, y, p):
        is_pink = p[0] > 180 and p[2] > 90 and p[1] < 120
        is_cyan = p[2] > 170 and p[1] > 150 and p[0] < 140
        if is_pink and pink or is_cyan and cyan and not (eyes_on and 34 <= y < 50):
            return mix(p, (24, 20, 36), .8)
        if t and not (is_cyan and eyes_on and 34 <= y < 50):
            return mix(p, (6, 6, 12), t)
        return None
    out.recolor_if(f)
    return out


def build(R):
    out = []
    tip = (hand('out_up')[0], hand('out_up')[1] - 5)
    panel = lambda c, k=0: holo(c, 88, 12, 34, 24, k, beam=tip)

    # 1. Logout - she types herself out; her sprite breaks into pixels, then the whole screen does.
    c0 = R.draw(P(arms=('hip', 'out_up'), expr='smirk')); panel(c0)
    fr = [F(c0, 550, say='Logging you out, choom.')]
    for i, (typed, t, say) in enumerate(((3, .1, None), (7, .3, 'Saving your ghost to cold storage...'),
                                         (12, .55, None), (18, .85, "Don't let meatspace bore you to death."))):
        c = R.draw(P(arms=('hip', 'out_up'), expr='grin')); panel(c, i + 1)
        c = dissolve(c, t, 7)
        term_panel(c, typed, i % 2 == 0)
        fr.append(F(c, 380 if say else 260, ['glitch'] if i == 2 else None, say=say))
    c = Canvas(); term_panel(c, 18, False)
    fr += [F(c, 380, ['wipe_pixels:35']), F(c, 300, ['wipe_pixels:70']), F(Canvas(), 800, ['wipe_pixels:100'])]
    out.append(dict(frames=fr, lines=_lines(fr),
                    action='She taps a holo-panel and breaks apart into drifting pixels while SESSION TERMINATED types '
                           'out on a HUD terminal, then the whole screen pixel-dissolves to black.'))

    # 2. Ghosting - two-finger salute, her hologram stripes away, a neon BYE blinks, fade to black.
    def salute(e='smirk'):
        c = R.draw(P(arms=('up', 'hip'), expr=e))
        sk = R.skin
        L = Canvas()
        for (bx, by, tx, ty) in ((34, 32, 33, 16), (40, 31, 41, 14)):     # index + middle finger up off the temple
            form(L, mask_capsule(bx, by, tx, ty, 2.2, 1.9), sk, 2.5)
            L.set(tx, ty + 1, sk[4])
        c.paste(L.outline(OUT))
        return c
    s = salute()
    fr = [F(s, 600, say='Ghosting you. Professionally.'),
          F(holo_fade(s, .2, 1), 400, ['glitch'], say="Don't cry. It's just a hologram."),
          F(fx.glitch(holo_fade(s, .5, 2), 3, 12, 6), 130, ['glitch']),
          F(holo_fade(s, .8, 3), 160),
          F(neon_word('BYE'), 450, say='Spelled it in neon. Because I have taste.'),
          F(neon_word('BYE', False), 180, ['dim']),
          F(neon_word('BYE'), 380),
          F(neon_word('BYE', False), 160, ['dim']),
          F(neon_word('BYE'), 500, ['fade_black:50']),
          F(Canvas(), 800, ['fade_black:100'])]
    out.append(dict(frames=fr, lines=_lines(fr),
                    action='A cocky two-finger salute, then her hologram flickers out in scanline stripes; a pink neon '
                           'BYE buzzes and blinks in her place before everything fades to black.'))

    # 3. Firewall - a wall of code slams down over the screen while she waves from behind the lattice.
    wave = lambda k: shield(R.draw(P(arms=('hip', 'high' if k % 2 else 'out_up'), expr='grin')), k)
    c = R.draw(P(arms=('hip', 'out_up'), expr='smirk')); panel(c, 2)
    fr = [F(c, 550, say="Firewall's going up. Nothing personal."),
          F(R.draw(P(arms=('hip', 'high'), expr='grin')), 300, ['wipe_code:15'], say='Stay safe out there, choom.'),
          F(wave(0), 300, ['wipe_code:35']),
          F(wave(1), 300, ['wipe_code:55'], say='*waves from behind the ICE*'),
          F(wave(2), 300, ['wipe_code:75']),
          F(wave(3), 900, ['wipe_code:100'], say="...Can't hear you. Very secure.")]
    out.append(dict(frames=fr, lines=_lines(fr),
                    action='She raises a firewall: a cyan lattice snaps up in front of her and a wall of green code '
                           'rain slams down over the screen while she waves goodbye from behind it.'))

    # 4. Shutdown - the neon dies colour by colour (pink, cyan, the city), only her eyes last; old-CRT off.
    base = R.draw(P(arms=('hip', 'hip'), expr='smirk'))
    fr = [F(base, 600, say='Grid maintenance window. Lights out, choom.'),
          F(neon_off(base, pink=True), 120, ['flicker']),
          F(neon_off(base, pink=True), 550, ['dim'], say='Pink: off.'),
          F(neon_off(base, pink=True, cyan=True), 120, ['flicker', 'fade_black:40']),
          F(neon_off(base, pink=True, cyan=True), 550, ['fade_black:50'], say='Cyan: off.'),
          F(neon_off(R.draw(P(arms=('hip', 'hip'), expr='closed')), True, True, False, .7), 120, ['fade_black:75']),
          F(neon_off(base, True, True, True, .75), 750, ['fade_black:75'], say='...and me. Night, choom.'),
          F(neon_off(base, True, True, True, .75), 160, ['fade_black:75', 'tv_off:40']),
          F(Canvas(), 200, ['tv_off:75']),
          F(Canvas(), 800, ['tv_off:100'])]
    out.append(dict(frames=fr, lines=_lines(fr),
                    action="Lights-out: the neon dies colour by colour - her suit's pink piping, then the cyan, then the "
                           'city - until only her cyber-eyes glow in the dark; she blinks, and the screen clicks off.'))

    # 5. Drone - a courier drone swoops in, she grabs it one-handed and is hauled up out of frame, waving.
    fr = []
    c = R.draw(P(arms=('hip', 'hip'), expr='smirk')); drone(c, 112, 12, 0)
    fr.append(F(c, 500, say="That's my ride."))
    c = R.draw(P(arms=('hip', 'out_up'), expr='grin')); drone(c, 96, 16, 1)
    fr.append(F(c, 350))
    hx, hy = hand('high')
    grab = lambda e, l: R.draw(P(arms=(l, 'high'), expr=e, legs='stepL'))
    c = grab('grin', 'hip'); drone(c, hx, hy - 14, 2)
    fr.append(F(c, 450, ['letterbox:25'], say="Rent's due on my deck. Gotta fly."))
    for i, (lift, lb, say) in enumerate(((12, 58, None), (36, 64, "Don't wait up!"), (68, 76, None), (104, 88, None))):
        c = grab('happy' if i else 'grin', 'out_up' if i % 2 else 'out'); drone(c, hx, hy - 14, i)
        fr.append(F(c.shift(0, -lift), 300 if say is None else 550, [f'letterbox:{lb}'], say=say))
    fr.append(F(Canvas(), 800, ['letterbox:100']))
    out.append(dict(frames=fr, lines=_lines(fr),
                    action='A little courier drone buzzes in; she grabs it with the chrome arm and gets hauled up out of '
                           'frame, waving, as cinema bars close the shot.'))
    return fit_items(out)
