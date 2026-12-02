"""Extra quit animations for DETECTIVE (Inspector Hale): case closed, last light, noir fade, smoke, red string.
128x128 (HD art 2)."""
import math
import random
from lib import Canvas, ramp, mix, mask_ellipse, mask_poly, mask_capsule, form, lock
from rig import capsule, sball, OUT
from genres_b import F, P, prop, wisp, flame, zippo, fit_items
import fx

INK = (200, 34, 44)
FONT = {'C': ('.##', '#..', '#..', '#..', '.##'), 'L': ('#..', '#..', '#..', '#..', '###'),
        'O': ('###', '#.#', '#.#', '#.#', '###'), 'S': ('.##', '#..', '.#.', '..#', '##.'),
        'E': ('###', '#..', '##.', '#..', '###'), 'D': ('##.', '#.#', '#.#', '#.#', '##.'),
        'A': ('.#.', '#.#', '###', '#.#', '#.#'), '4': ('#.#', '#.#', '###', '..#', '..#'),
        '7': ('###', '..#', '.#.', '.#.', '.#.'), '?': ('##.', '..#', '.#.', '...', '.#.')}


def text(c, x, y, s, col, k=1, rough=0):
    rnd = random.Random(rough)
    for ch in s:
        for j, row in enumerate(FONT.get(ch, ('...',) * 5)):
            for i, b in enumerate(row):
                if b == '#':
                    for dy in range(k):
                        for dx in range(k):
                            if not rough or rnd.random() > .14:                    # worn rubber-stamp ink
                                c.set(x + i * k + dx, y + j * k + dy, col)
        x += 3 * k + max(1, k // 2)


def _ol(c):
    return c.outline(OUT)


MANILA = ramp('#d8b878')
PAPER = [(160, 150, 130), (200, 190, 170), (226, 220, 202), (236, 230, 212), (248, 244, 232)]


def folder(c, hx, hy, stamped=False):
    """Manila case folder held at (hx, hy): tab, paper peeking out, typed lines, optional red CLOSED stamp."""
    m = MANILA

    def d(L):
        L.rect(hx - 18, hy - 19, hx - 6, hy - 16, m[2]); L.line(hx - 18, hy - 19, hx - 6, hy - 19, m[4])   # tab
        L.rect(hx - 16, hy - 17, hx + 12, hy - 15, PAPER[4])                                            # paper
        form(L, {(x, y) for x in range(int(hx - 18), int(hx + 18)) for y in range(int(hy - 15), int(hy + 9))}, m, 3,
             cuts=(-.3, .3, .8, .97))
        L.line(hx - 18, hy - 15, hx + 17, hy - 15, m[4])
        for y in (hy - 10, hy - 7, hy - 4):
            L.line(hx - 14, y, hx + 4 - (y % 3) * 3, y, m[1])
        if stamped:
            L.rect(hx - 15, hy - 1, hx + 13, hy + 7, INK); L.rect(hx - 13, hy + 1, hx + 11, hy + 5, m[2])
            text(L, hx - 11, hy + 1, 'CLOSED', INK, 1, rough=1)
    prop(c, d)


def rubber_stamp(c, hx, hy, down=False):
    w = ramp('#7a4a2a')
    y = hy - (0 if down else 5)

    def d(L):
        sball(L, hx, y - 11, 5, 4.6, w, spec=.7)                                   # knob
        form(L, mask_capsule(hx, y - 7, hx, y, 2.2), w, 2)                          # neck
        form(L, {(x, yy) for x in range(int(hx - 9), int(hx + 10)) for yy in range(int(y + 1), int(y + 6))}, ramp('#5a3a2a'), 2)
        L.rect(hx - 9, y + 6, hx + 9, y + 7, INK); L.line(hx - 9, y + 6, hx + 9, y + 6, (240, 90, 90))
    prop(c, d)


def closed_paper(slam=0):
    """Case file filling the frame with the red CLOSED stamp; slam > 0 = ink still wet / flash."""
    m = MANILA
    c = Canvas()
    c.rect(8, 0, 119, 127, m[2]); c.rect(8, 0, 9, 127, m[3]); c.rect(118, 0, 119, 127, m[1])
    c.rect(16, 4, 111, 127, PAPER[3]); c.rect(110, 6, 111, 127, PAPER[1]); c.line(16, 4, 111, 4, PAPER[4])
    text(c, 22, 10, 'CASE', (60, 56, 64), 2); text(c, 56, 10, '47', (60, 56, 64), 2)
    c.line(22, 22, 104, 22, (150, 146, 150))
    for y in range(28, 124, 5):                                                   # typed lines
        x1 = 100 - (y * 7) % 23
        for x in range(22, x1):
            if (x * 5 + y) % 11 > 1 and (x // 6) % 7 != 3:
                c.set(x, y, (150, 146, 150))
    for (cx, cy, r) in ((92, 104, 11),):                                          # a coffee ring on the file
        for k in range(90):
            a = 2 * math.pi * k / 90
            if k % 23 < 19:
                c.set(cx + math.cos(a) * r, cy + math.sin(a) * r * .9, (196, 168, 128))
    cy = 60
    c.rect(14, cy - 16, 113, cy + 26, PAPER[3])
    for (x0, y0, x1, y1) in ((16, cy - 14, 111, cy - 11), (16, cy + 22, 111, cy + 25), (16, cy - 14, 19, cy + 25), (108, cy - 14, 111, cy + 25)):
        c.rect(x0, y0, x1, y1, INK)
    text(c, 24, cy - 6, 'CLOSED', INK, 4, rough=3)
    for (x, y) in ((10, cy - 18), (116, cy + 28), (24, cy + 30), (100, cy - 20), (60, cy + 29)):   # ink spatter
        c.rect(x, y, x + 1, y + 1, INK)
    if slam:
        fx.tint(c, (255, 255, 255), .25)
    return c


def stamp_face():
    """The stamp itself, slammed against the glass: red ink pad texture, the letters reversed out in paper."""
    c = Canvas()
    rnd = random.Random(4)
    for y in range(128):
        for x in range(128):
            c.set(x, y, INK)
    for _ in range(140):                                                          # ink pad grain: short darker streaks
        x, y = rnd.randrange(128), rnd.randrange(128)
        c.line(x, y, x + rnd.randint(2, 5), y, (164, 24, 34))
    for (x0, y0, x1, y1) in ((4, 4, 123, 7), (4, 120, 123, 123), (4, 4, 7, 123), (120, 4, 123, 123)):
        c.rect(x0, y0, x1, y1, PAPER[3])
    text(c, 24, 46, 'CLOSED', PAPER[3], 4, rough=5)
    return c


def floor_lamp(c, lit=True):
    """Green banker's desk lamp on a tall brass stand at the right; lit = warm pool + rays."""
    g = ramp('#3a7a4a'); b = ramp('#c8a048')
    if lit:
        for (x, y) in mask_ellipse(84, 123, 40, 4):
            if c.get(x, y) is None:
                c.set(x, y, (96, 78, 48) if ((x + .5 - 84) / 40) ** 2 + ((y + .5 - 123) / 4) ** 2 > .4 else (130, 104, 60))

    def d(L):
        form(L, {(x, y) for x in range(109, 113) for y in range(44, 122)}, b, 2)              # stem
        form(L, mask_ellipse(111, 123, 11, 3.4), b, 3)                                          # foot
        form(L, mask_poly([(97, 44), (125, 44), (119, 30), (103, 30)]), g, 5, cuts=(-.2, .3, .75, .95))   # glass shade
        L.line(103, 30, 97, 44, g[4]); L.rect(106, 27, 116, 29, b[3])
        L.rect(97, 45, 125, 46, (255, 236, 160) if lit else b[1])
        L.line(121, 46, 121, 60, b[3]); sball(L, 121, 62, 1.6, 2, b, spec=.6)                 # pull chain
    prop(c, d)
    if lit:
        for x1 in (70, 92, 116):
            for t in range(90):
                x = 111 + (x1 - 111) * t / 90; y = 48 + 72 * t / 90
                if c.get(x, y) is None and (t // 5) % 3 != 2:
                    c.set(x, y, (126, 100, 58))


def window(c, t, neon=True):
    """The office window behind Hale (top 42 rows): night sky, pink neon spill, rain streaks, blinds, frame."""
    for y in range(0, 42):
        for x in range(128):
            c.set(x, y, mix((18, 20, 40), (40, 26, 52), y / 41))
    if neon:
        for y in range(0, 14):
            for x in range(76, 126):
                c.set(x, y, mix(c.get(x, y), (255, 60, 140), .28 * (1 - y / 14) * (1 - abs(x - 101) / 26)))
    rnd = random.Random(9)
    for i in range(70):
        x = rnd.randint(0, 127); y = (rnd.randint(0, 41) + t * 10) % 42
        for k, col in enumerate(((210, 226, 250), (150, 170, 214), (96, 110, 156), (70, 80, 120))):
            if y + k < 42:
                c.set(x, y + k, col)
    for y in range(4, 42, 8):                                                      # blinds, unlit
        c.line(0, y, 127, y, (78, 68, 56)); c.line(0, y + 1, 127, y + 1, (52, 44, 38)); c.line(0, y + 2, 127, y + 2, (34, 28, 26))
    c.rect(63, 0, 66, 41, (30, 22, 18)); c.line(63, 0, 63, 41, (60, 44, 32))
    c.rect(0, 42, 127, 45, (76, 52, 34)); c.line(0, 42, 127, 42, (110, 78, 50)); c.rect(0, 46, 127, 47, (24, 16, 12))


def silhouette(c, col=(14, 12, 20), rim=(90, 110, 160)):
    """Black cut-out with a cold rim along every top edge (the window light behind him)."""
    src = c.copy()
    for y in range(128):
        for x in range(128):
            if src.px[y][x] is not None:
                top = src.get(x, y - 1) is None
                c.px[y][x] = rim if top else (mix(col, rim, .35) if src.get(x, y - 2) is None else col)
    return c


SM = [(120, 116, 124), (150, 146, 154), (180, 178, 186), (210, 208, 214), (232, 230, 236)]


def puff(c, x, y, r, seed=0):
    """Soft smoke billow: three overlapping lobes, lit top-left, banded tones (no dither)."""
    rnd = random.Random(seed)
    lobes = [(x + rnd.uniform(-.6, .6) * r, y + rnd.uniform(-.35, .35) * r, r * rnd.uniform(.35, .6)) for _ in range(6)] + [(x, y, r * .6)]
    soft = [SM[1], SM[1], SM[2], SM[3], SM[4]]
    for (lx, ly, lr) in sorted(lobes, key=lambda l: -l[1]):          # lower lobes first, upper ones billow over them
        form(c, mask_ellipse(lx, ly, lr, lr * .8), soft, lr * .6, cuts=(-.6, -.05, .55, .9))


def cigarette(c, lit=False):
    """Cigarette at the right corner of his mouth (mouth row 52)."""
    c.line(68, 53, 79, 51, (240, 236, 228)); c.line(68, 54, 79, 52, (200, 196, 190))
    c.rect(68, 53, 70, 54, (200, 150, 100))
    c.rect(80, 51, 81, 52, (255, 120, 40) if lit else (120, 110, 110))
    if lit:
        c.set(81, 50, (255, 220, 140)); c.set(82, 51, (180, 180, 186))


def board(strings=0):
    """Close-up of the cork board: old clues, YOUR photo pinned centre, `strings` red strings run to it."""
    c = Canvas()
    cork = ramp('#a8743e')
    rnd = random.Random(5)
    for y in range(128):
        for x in range(128):
            c.set(x, y, cork[2])
    for _ in range(420):                                                          # cork grain: 1x2 flecks, two tones
        x, y = rnd.randrange(128), rnd.randrange(128)
        col = cork[1] if rnd.random() < .6 else cork[3]
        c.set(x, y, col); c.set(x + 1, y, col)
    for (x0, x1) in ((0, 3), (124, 127)):
        c.rect(x0, 0, x1, 127, (96, 60, 34))
    c.rect(0, 0, 127, 3, (110, 70, 40)); c.rect(0, 124, 127, 127, (110, 70, 40)); c.line(0, 3, 127, 3, (140, 96, 56))
    clues = [(8, 10, 26, 24, 'photo'), (92, 8, 26, 20, 'note'), (8, 80, 24, 28, 'note'), (94, 84, 26, 26, 'photo'), (48, 92, 24, 18, 'note')]
    pins = []
    for (x0, y0, w, h, kind) in clues:
        c.rect(x0 + 2, y0 + 2, x0 + w + 2, y0 + h + 2, (100, 64, 36))                    # drop shadow
        c.rect(x0, y0, x0 + w, y0 + h, PAPER[3] if kind == 'photo' else (232, 222, 150))
        if kind == 'photo':
            c.rect(x0 + 2, y0 + 2, x0 + w - 2, y0 + h - 6, (70, 64, 70))
            for (xx, yy) in mask_ellipse(x0 + w / 2, y0 + 9, 4, 4.4):
                c.set(xx, yy, (130, 120, 110))
            c.poly([(x0 + w / 2 - 7, y0 + h - 6), (x0 + w / 2 - 5, y0 + 15), (x0 + w / 2 + 5, y0 + 15), (x0 + w / 2 + 7, y0 + h - 6)], (110, 100, 96))
            c.line(x0 + 2, y0 + 2, x0 + w - 2, y0 + h - 6, INK); c.line(x0 + 3, y0 + 2, x0 + w - 1, y0 + h - 6, INK)   # crossed out
        else:
            for ly in range(y0 + 4, y0 + h - 2, 4):
                c.line(x0 + 3, ly, x0 + w - 4 - (ly % 3) * 2, ly, (120, 110, 100))
            c.line(x0, y0 + h, x0 + w, y0 + h, (200, 190, 120))
        pins.append((x0 + w // 2, y0 + 2))
    px0, py0 = 48, 20
    me = (px0 + 15, py0 + 2)
    order = [0, 1, 3, 2, 4]
    for k in range(strings):
        a = pins[order[k]]
        c.line(*a, *me, INK); c.line(a[0] + 1, a[1] + 1, me[0] + 1, me[1] + 1, (140, 20, 30))
    c.rect(px0 + 2, py0 + 2, px0 + 33, py0 + 39, (100, 66, 36))                   # YOUR photo: lit by a monitor
    c.rect(px0, py0, px0 + 31, py0 + 37, (244, 240, 230))
    for y in range(py0 + 3, py0 + 29):
        for x in range(px0 + 3, px0 + 29):
            c.set(x, y, mix((40, 70, 120), (150, 200, 240), (y - py0) / 28))
    for (xx, yy) in mask_ellipse(px0 + 16, py0 + 13, 6.4, 7):
        c.set(xx, yy, (18, 20, 34))
    c.poly([(px0 + 4, py0 + 29), (px0 + 8, py0 + 21), (px0 + 24, py0 + 21), (px0 + 28, py0 + 29)], (18, 20, 34))
    c.rect(px0 + 12, py0 + 12, px0 + 13, py0 + 12, (230, 250, 255)); c.rect(px0 + 18, py0 + 12, px0 + 19, py0 + 12, (230, 250, 255))
    text(c, px0 + 13, py0 + 30, '?', INK, 1)
    for (x, y) in pins + [me]:                                                     # push pins: shaded heads
        sball(c, x + .5, y + .5, 2.2, 2.2, ramp('#d0283a'), spec=.6)
    return c


def build(R):
    out = []
    held = (52, 88)

    # 1 ---- CASE CLOSED: stamps the file, the stamp slams the screen shut
    fr = []
    c = R.draw(P(arms=('front', 'hip'), expr='neutral')); folder(c, *held)
    fr.append(F(c, 650, say='Last page. Last signature.'))
    c = R.draw(P(arms=('front', 'up'), expr='smirk')); folder(c, *held); rubber_stamp(c, 88, 32)
    fr.append(F(c, 450, say='Thanks for the legwork, partner.'))
    c = R.draw(P(arms=('front', 'front'), expr='closed')); folder(c, *held, True); rubber_stamp(c, 64, 78, True)
    fr.append(F(c, 300, ['shake']))
    fr.append(F(closed_paper(slam=1), 160, ['flash']))
    fr.append(F(closed_paper(), 800, say='Case closed.'))
    fr.append(F(stamp_face(), 140, ['shake', 'red_tint']))
    fr.append(F(stamp_face(), 450, ['red_tint', 'fade_black:50'], say='Go home. Get some sleep.'))
    fr.append(F(stamp_face(), 900, ['blackout']))
    out.append(dict(frames=fr, lines=['Last page. Last signature.', 'Thanks for the legwork, partner.', 'Case closed.', 'Go home. Get some sleep.'],
                    action='Raises a rubber stamp and thumps CLOSED onto the case file; a close-up of the red stamp, then the stamp itself slams over the screen.'))

    # 2 ---- LAST LIGHT: switches off the lamp; only the rain on the window in the dark
    fr = []
    c = R.draw(P(arms=('hip', 'down'), expr='neutral', dx=-3)); fx.tint(c, (255, 210, 140), .1); floor_lamp(c)
    fr.append(F(c, 650, say='Rain\'s still coming down. Always is.'))
    c = R.draw(P(arms=('hip', 'out'), expr='closed', dx=-3)); fx.tint(c, (255, 210, 140), .1); floor_lamp(c)
    fr.append(F(c, 450, say='Get home safe, kid.'))
    c = R.draw(P(arms=('hip', 'out'), expr='neutral', dx=-3)); floor_lamp(c, False); fx.darken(c, .45)
    fr.append(F(c, 500, ['dim'], say='*click*'))
    for i in range(3):
        c = Canvas(); window(c, i)
        c.paste(silhouette(R.draw(P(arms=('hip', 'down'), expr='neutral', dx=-3))))
        fr.append(F(c, 550, ['blackout'] + (['fade_black:%d' % (40 * i)] if i else []),
                    say='I\'ll sit with the rain a while.' if i == 0 else None))
    fr.append(F(Canvas(), 900, ['blackout']))
    out.append(dict(frames=fr, lines=['Rain\'s still coming down. Always is.', 'Get home safe, kid.', '*click*', 'I\'ll sit with the rain a while.'],
                    action='Pulls the chain on the green desk lamp; the office goes dark, leaving his silhouette against the rain-streaked window until it fades out.'))

    # 3 ---- NOIR FADE: the colour drains to black and white, he tips his hat, the letterbox closes
    fr = []
    c = R.draw(P(arms=('hip', 'down'), expr='neutral')); fx.particles(c, 'rain', 21, 5, 0)
    fr.append(F(c, 600, ['fade_bw:30'], say='Funny. This town looks better in black and white.'))
    c = R.draw(P(arms=('hip', 'down'), expr='smirk')); fx.particles(c, 'rain', 21, 5, 1)
    fr.append(F(c, 450, ['fade_bw:70']))
    c = R.draw(P(arms=('hip', 'up'), expr='closed')); fx.particles(c, 'rain', 21, 5, 2)
    fr.append(F(c, 700, ['fade_bw:100'], say='*tips hat*'))
    c = R.draw(P(arms=('hip', 'up'), expr='smirk', head_dy=1)); fx.particles(c, 'rain', 21, 5, 3)
    fr.append(F(c, 700, ['fade_bw:100', 'letterbox:35'], say='Same rain. Same office. Tomorrow night.'))
    c = R.draw(P(arms=('hip', 'down'), expr='neutral')); fx.particles(c, 'rain', 21, 5, 4)
    fr.append(F(c, 450, ['fade_bw:100', 'letterbox:70', 'static']))
    fr.append(F(c, 900, ['fade_bw:100', 'letterbox:100']))
    out.append(dict(frames=fr, lines=['Funny. This town looks better in black and white.', '*tips hat*', 'Same rain. Same office. Tomorrow night.'],
                    action='The colour drains out of the scene into old black-and-white film; he tips his fedora and the cinema letterbox closes on him.'))

    # 4 ---- SMOKE: one last cigarette; the smoke curls up and fills the screen
    fr = []
    c = R.draw(P(arms=('hip', 'mouth'), expr='closed')); cigarette(c)
    prop(c, lambda L: zippo(L, 78, 56)); flame(c, 84, 53, .8, 0)
    fr.append(F(c, 600, say='One more. For the road.'))
    c = R.draw(P(arms=('hip', 'down'), expr='neutral')); cigarette(c, True); wisp(c, 81, 48, 0, 26)
    fr.append(F(c, 500, say='Every case leaves a little smoke behind.'))
    c = R.draw(P(arms=('hip', 'down'), expr='closed')); cigarette(c, True); wisp(c, 81, 48, 1, 40)
    puff(c, 58, 40, 12, 1); puff(c, 80, 24, 10, 2)
    fr.append(F(c, 450))
    c = R.draw(P(arms=('hip', 'down'), expr='smirk')); cigarette(c, True)
    for i, (x, y, r) in enumerate(((40, 44, 18), (84, 32, 18), (60, 12, 16), (24, 80, 16), (100, 76, 18))):
        puff(c, x, y, r, i)
    fr.append(F(c, 600, ['fade_white:25'], say='Thanks for the company.'))
    c = Canvas()
    for i in range(14):
        rnd = random.Random(i)
        puff(c, rnd.randint(8, 120), rnd.randint(8, 120), rnd.randint(22, 32), i)
    fr.append(F(c, 550, ['fade_white:60'], say='Now you see me...'))
    fr.append(F(c, 900, ['fade_white:100']))
    out.append(dict(frames=fr, lines=['One more. For the road.', 'Every case leaves a little smoke behind.', 'Thanks for the company.', 'Now you see me...'],
                    action='Lights one last cigarette with a lighter, exhales; the smoke curls up, billows over him and fills the screen to white.'))

    # 5 ---- RED STRING: pins YOUR photo on the cork board and strings it to every clue
    fr = []
    c = R.draw(P(arms=('hip', 'chest'), expr='smirk'))

    def photo(L):
        L.rect(66, 58, 84, 78, (244, 240, 230))
        for y in range(60, 72):
            for x in range(68, 83):
                L.set(x, y, mix((40, 70, 120), (150, 200, 240), (y - 60) / 12))
        for (xx, yy) in mask_ellipse(75.5, 65, 3, 3.4):
            L.set(xx, yy, (18, 20, 34))
        L.poly([(69, 72), (71, 68), (80, 68), (82, 72)], (18, 20, 34))
    prop(c, photo)
    fr.append(F(c, 650, say='One more face for the board.'))
    fr.append(F(board(0), 600, ['shake'], say='*pins it*'))
    fr.append(F(board(2), 300))
    fr.append(F(board(5), 900, say='Everyone\'s a suspect. Even the ones who leave.'))
    fr.append(F(board(5), 500, ['iris:45'], say='Especially the ones who leave.'))
    fr.append(F(board(5), 400, ['iris:80']))
    fr.append(F(Canvas(), 900, ['blackout', 'iris:100']))
    out.append(dict(frames=fr, lines=['One more face for the board.', '*pins it*', 'Everyone\'s a suspect. Even the ones who leave.', 'Especially the ones who leave.'],
                    action='Holds up a photo of YOU lit by your monitor, pins it to the centre of the cork board and runs red string from every clue to it; the iris closes on your face.'))
    return fit_items(out)
