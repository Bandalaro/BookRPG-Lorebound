"""Quit animations for Elise Moreau (romance): warm and sweet only - they replace the old yandere quit.
128x128 (HD art 2): coordinates in the rig's 128-space; props (lace parasol, letter, diary, pinky promise) are
drawn at that size with shaded gores, paper folds, a wax seal and handwriting."""
import math
from lib import Canvas, ramp, mix, form, lock, mask_poly, mask_ellipse
from rig import sball, capsule
from genres_a import F, P, finish
from closeup import closeup
import fx

REPLACE_QUIT = True

OUT = (40, 20, 36)
PINK = ramp('#f08cb0')
LACE = (255, 244, 248)
PAPER = [(170, 140, 146), (204, 180, 176), (234, 220, 206), (247, 238, 228), (255, 251, 245)]   # warm cream (no olive shadows)
INK = (90, 50, 90)
SEAL = '#d83a5a'
GOLD = ramp('#e2b84a')

FONT = {
    'T': ('###', '.#.', '.#.', '.#.', '.#.'), 'O': ('.#.', '#.#', '#.#', '#.#', '.#.'),
    'D': ('##.', '#.#', '#.#', '#.#', '##.'), 'A': ('.#.', '#.#', '###', '#.#', '#.#'),
    'Y': ('#.#', '#.#', '.#.', '.#.', '.#.'), 'U': ('#.#', '#.#', '#.#', '#.#', '###'),
    'V': ('#.#', '#.#', '#.#', '#.#', '.#.'), 'I': ('###', '.#.', '.#.', '.#.', '###'),
    'S': ('.##', '#..', '.#.', '..#', '##.'), 'E': ('###', '#..', '##.', '#..', '###'),
}


def text(c, s, x, y, col, k=2):
    """3x5 font at k px per dot, with a slanted handwriting feel (each row shifts right as it goes up)."""
    for i, ch in enumerate(s):
        for gy, row in enumerate(FONT[ch]):
            for gx, v in enumerate(row):
                if v == '#':
                    px, py = x + i * (3 * k + 1) + gx * k + (4 - gy) * .4, y + gy * k
                    c.rect(px, py, px + k - 1, py + k - 1, col)


def small_heart(c, x, y, col=(232, 70, 110)):
    """~10x9 shaded heart, (x, y) = top-left."""
    r = ramp(col if isinstance(col, str) else '#%02x%02x%02x' % col)
    m = mask_ellipse(x + 2.6, y + 2.6, 2.7, 2.6) | mask_ellipse(x + 7.4, y + 2.6, 2.7, 2.6) | \
        mask_poly([(x - .2, y + 3), (x + 10.2, y + 3), (x + 5, y + 9)])
    form(c, m, r, 2.5, cuts=(-.2, .3, .72, .93))
    c.set(x + 2, y + 1, (255, 255, 255))


def parasol_front(c, cx, cy, r):
    """Open lace parasol seen from the front: 8 shaded gores, scalloped lace rim with eyelets, ribs, gold finial."""
    lay = Canvas(c.w, c.h)
    for y in range(int(cy - r - 2), int(cy + r + 3)):
        for x in range(int(cx - r - 2), int(cx + r + 3)):
            d = math.hypot(x + .5 - cx, y + .5 - cy)
            a = math.atan2(y + .5 - cy, x + .5 - cx)
            edge = r - 2.2 * abs(math.sin(a * 4))                              # 8 scallops
            if d > edge:
                continue
            g = ((a + math.pi) / (2 * math.pi) * 8) % 1                        # position across one gore 0..1
            billow = math.sin(g * math.pi)                                     # each gore bulges between ribs
            lit = -(math.cos(a) * -.62 + math.sin(a) * -.78)                   # >0 toward the upper left
            v = .55 * billow + .35 * (-lit) * (d / r) + .2 * (1 - d / r)
            col = PINK[3] if v > .62 else (PINK[2] if v > .32 else (PINK[1] if v > .05 else PINK[0]))
            if d > edge - 4:                                                   # lace band
                col = LACE if v > .3 else PINK[4]
                if (d > edge - 2.6) and int(a * 40) % 3 == 0:
                    col = PINK[3]                                              # eyelet holes
            lay.set(x, y, col)
    for k in range(8):
        a = k * math.pi / 4
        for t in range(3, int(r - 3)):
            lay.set(cx + math.cos(a) * t, cy + math.sin(a) * t, PINK[0] if t > r * .3 else PINK[1])
    sball(lay, cx, cy, 2.6, 2.6, GOLD, spec=.6)
    c.paste(lay.outline(OUT))


def parasol_side(c, hx, hy, tip_x, tip_y, r=26):
    """Parasol over the shoulder: carved shaft from the hand to a shaded dome centred at the tip, lace fringe."""
    sh = ramp('#d8b078')
    c.line(hx, hy, tip_x, tip_y, sh[2], 2); c.line(hx + 1, hy, tip_x + 1, tip_y, sh[1])
    sball(c, hx, hy + 4, 2.4, 3, ramp('#b07848'), spec=.6)                   # handle knob
    lay = Canvas(c.w, c.h)
    ry = r * .55
    for (x, y) in mask_ellipse(tip_x, tip_y + 2, r, ry):
        if y > tip_y + 2:
            continue
        g = ((x - tip_x) / r * 2.5) % 1
        v = math.sin(g * math.pi) * .6 + (tip_x - x) / r * .3 + (tip_y + 2 - y) / ry * .25
        lay.set(x, y, PINK[3] if v > .6 else (PINK[2] if v > .25 else PINK[1]))
    for k in (-2, -1, 0, 1, 2):                                                # ribs
        lay.line(tip_x, tip_y - ry + 1, tip_x + k * r * .4, tip_y + 2, PINK[0] if k > 0 else PINK[1])
    for x in range(int(tip_x - r), int(tip_x + r) + 1):                        # lace fringe: scallops + eyelets
        dy = 1 + (x % 4 in (1, 2))
        lay.set(x, tip_y + 3, LACE); lay.set(x, tip_y + 3 + dy, LACE if x % 4 else PINK[4])
    sball(lay, tip_x, tip_y - ry, 2.2, 2.2, GOLD, spec=.6)
    c.paste(lay.outline(OUT))


LETTER = [(196, 184, 178), (226, 218, 208), (242, 236, 226), (252, 248, 240), (255, 254, 250)]
HAND = [(84, 44, 86), (128, 86, 128), (170, 136, 164)]                 # ink, ink edge, ink on a ghost stroke
_DARK = {}
for _r in (PAPER, LETTER):
    for _i in range(1, 5):
        _DARK.setdefault(_r[_i], _r[_i - 1])


def _paper_v(x, y, base):
    """Soft paper light: brighter toward the upper-left, a slow low-frequency waviness (no noise, no dither)."""
    return base + .62 * (1 - math.hypot(x - 2, (y - 10) * 1.15) / 170)


def _flap(lay, mask, base, lit, rnd, R=PAPER):
    """One paper panel: cast shadow on what is under it, 4-tone gradient, crease + raised highlight on its free
    edges, a few fibre marks."""
    for (x, y) in mask:                                                        # soft cast shadow, down-right
        for d in (1, 2):
            q = (x + d, y + d)
            if q not in mask and lay.get(*q) in _DARK and (d == 1 or rnd.random() < .6):
                lay.set(*q, _DARK[lay.get(*q)])
    for (x, y) in mask:
        v = _paper_v(x, y, base)
        lay.set(x, y, R[1] if v < .36 else R[2] if v < .56 else R[3] if v < .78 else R[4])
    outer = lambda x, y: x <= 6 or x >= 121 or y <= 16 or y >= 124
    edge = {(x, y) for (x, y) in mask if not outer(x, y) and
            any((x + dx, y + dy) not in mask for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))}
    for (x, y) in mask:
        if (x, y) in edge:
            lay.set(x, y, R[0])
        elif any((x + dx, y + dy) in edge for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
            lay.set(x, y, R[4] if lit else R[3])                               # the fold catches the light
    pts = sorted(mask)
    for _ in range(len(pts) // 160):                                           # fibre marks: short, faint, sparse
        x, y = rnd.choice(pts)
        k = rnd.choice((2, 3))
        for i in range(k):
            q = (x + i, y + (i == 2 and rnd.random() < .5))
            if q in mask and q not in edge and lay.get(*q) in _DARK:
                lay.set(*q, _DARK[lay.get(*q)])


def _deckle(lay, rnd):
    """Rough paper edges: a few bitten pixels and darker fibres along the outer border."""
    for x in range(6, 122):
        for y in (16, 124):
            r = rnd.random()
            if r < .07:
                lay.set(x, y, None)
            elif r < .22 and lay.get(x, y) in _DARK:
                lay.set(x, y, _DARK[lay.get(x, y)])
    for y in range(16, 125):
        for x in (6, 121):
            r = rnd.random()
            if r < .07:
                lay.set(x, y, None)
            elif r < .22 and lay.get(x, y) in _DARK:
                lay.set(x, y, _DARK[lay.get(x, y)])


def _script(lay, x0, x1, y, rnd):
    """One line of uneven handwriting: words of varied length, a wavy x-height, some ascenders and descenders."""
    x = x0
    while x < x1 - 4:
        n = rnd.randint(5, 14)
        ph = rnd.uniform(0, 6)
        prev = None
        for i in range(min(n, x1 - x)):
            yy = y + round(1.1 * math.sin(ph))
            ph += rnd.uniform(1.0, 1.3)
            lay.set(x, yy, HAND[0])
            if prev is not None and abs(prev - yy) > 1:
                lay.set(x, (prev + yy) // 2 + (prev + yy) % 2, HAND[1])            # join steep bits softly
            prev = yy
            r = rnd.random()
            if r < .06 and 0 < i < n - 1:                                      # ascender (l, h, d, k)
                for k in range(1, 5):
                    lay.set(x, yy - k, HAND[0] if k < 4 else HAND[1])
            elif r < .09 and 0 < i < n - 1:                                    # descender (g, y, p)
                for k in range(1, 4):
                    lay.set(x - (k == 3), yy + k, HAND[0] if k < 3 else HAND[1])
            x += 1
        x += rnd.randint(3, 6)


def _signature(lay, x, y):
    """'Elise' as a looping flourish with an underline swash."""
    for i in range(30):
        t = i / 29
        px = x + i
        py = y + round(2.4 * math.sin(t * 9.5) - 1.5 * (1 - t) * math.sin(t * 3))
        lay.set(px, py, HAND[0])
        if i % 4 == 1:
            lay.set(px, py - 1, HAND[1])
    for k in range(1, 7):                                                      # tall capital loop
        lay.set(x + 1 + (k > 3), y - k, HAND[0])
    lay.set(x + 3, y - 6, HAND[1]); lay.set(x + 4, y - 5, HAND[1])
    for i in range(34):                                                        # swash
        lay.set(x - 3 + i, y + 5 + round(1.5 * math.sin(i / 33 * math.pi) * -1 + i * .03), HAND[1] if i in (0, 33) else HAND[0])


def envelope(c, flap, seal=False, paper=True):
    """Big cream envelope filling the frame. flap = 0 (open, letter showing) .. 2 (sealed)."""
    import random
    rnd = random.Random(1402)
    lay = Canvas(c.w, c.h)
    _flap(lay, mask_poly([(6, 16), (121, 16), (121, 124), (6, 124)]), -.2, False, rnd)   # the inside back wall
    if flap == 0:
        _flap(lay, mask_poly([(6, 16), (121, 16), (64, -28)]), -.18, False, rnd)          # open flap, inside
    if paper and flap < 2:
        top = 0 if flap == 0 else 12
        _flap(lay, mask_poly([(18, top), (110, top), (110, 70), (18, 70)]), .2, True, rnd, LETTER)
        mid = top + (70 - top) // 2 + 3
        lay.line(19, mid, 109, mid, LETTER[1]); lay.line(19, mid + 1, 109, mid + 1, LETTER[4])  # letter fold
        r2 = random.Random(77)
        rows = list(range(top + 14, 62, 8))
        for i, y in enumerate(rows):
            if y in (mid, mid + 1, mid - 1):
                y -= 2
            last = i == len(rows) - 1
            _script(lay, 26 + (6 if i == 0 else 0), 64 if last else 100 - r2.randint(0, 14), y, r2)
        _signature(lay, 70, rows[-1] + 1)
        small_heart(lay, 92, top + 4)
    _flap(lay, mask_poly([(6, 124), (64, 76), (121, 124)]), .2, False, rnd)            # bottom flap
    _flap(lay, mask_poly([(6, 16), (6, 124), (60, 76)]), .24, True, rnd)                 # left flap, faces the light
    _flap(lay, mask_poly([(121, 16), (121, 124), (68, 76)]), .1, False, rnd)           # right flap, turned away
    if flap == 1:
        _flap(lay, mask_poly([(6, 16), (121, 16), (64, 7)]), .1, True, rnd)               # mid-fold, edge-on
    elif flap == 2:
        _flap(lay, mask_poly([(6, 16), (121, 16), (64, 64)]), .2, True, rnd)              # closed top flap
    _deckle(lay, rnd)
    if seal:                                                                   # wax: blobby rim, heart pressed in
        w = ramp(SEAL)
        for k in range(10):
            a = k * .63
            sball(lay, 64 + math.cos(a) * 11, 62 + math.sin(a) * 10, 5, 4.6, w)
        sball(lay, 64, 62, 13, 12, w, spec=.8)
        hm = mask_ellipse(60.4, 59, 3.8, 3.6) | mask_ellipse(67.6, 59, 3.8, 3.6) | mask_poly([(56.6, 60), (71.4, 60), (64, 69)])
        for (x, y) in hm:
            edge = any((x + dx, y + dy) not in hm for dx, dy in ((1, 0), (0, 1), (-1, 0), (0, -1)))
            lay.set(x, y, w[0] if edge and (x < 64 or y < 60) else (w[3] if edge else w[1]))
        lay.rect(57, 54, 58, 55, w[4])
    c.paste(lay.outline(OUT))


def pinkies(c, t):
    """Two hands rising from the bottom of a close-up; t = 0 apart, 1 little fingers hooked."""
    sk = ramp('#f6d2b8')
    you = ramp('#e8b48e')
    gx = 16 * (1 - t)
    lay = Canvas(c.w, c.h)
    for side, R_, x0 in ((-1, sk, 30 - gx), (1, you, 98 + gx)):
        sball(lay, x0, 130, 19, 11, R_, spec=.8)                                # back of the hand
        for k, dx in enumerate((-10, -3, 4)):                                   # curled fingers, knuckles up
            fx_ = x0 + side * dx
            sball(lay, fx_, 120, 4.4, 4, R_, spec=.7)
            lay.line(fx_ - 2, 124, fx_ + 2, 124, R_[1])
        tip = (64 + side * 3, 110) if t >= 1 else (x0 + side * (-14), 104)
        capsule(lay, x0 + side * (-12), 122, tip[0], tip[1], 6.4, R_)            # little finger reaching out
        lay.set(tip[0] - side * 1, tip[1] - 2, mix(R_[3], (255, 236, 236), .4))
    if t >= 1:
        sball(lay, 64, 110, 5.4, 4.2, sk, spec=.7)                              # the hook
        lay.line(60, 111, 68, 109, sk[1])
    c.paste(lay.outline(OUT))
    if t >= 1:
        fx.sparkle(c, 64, 100, '#ffd0e0', True)


def diary(c, n, closed=False):
    """Diary close-up: pink leather cover, cream page with n characters of 'TODAY YOU VISITED' written in."""
    lay = Canvas(c.w, c.h)
    cov = ramp('#d86a92')
    if closed:
        form(lay, mask_poly([(20, 16), (108, 16), (108, 124), (20, 124)]), cov, 6, cuts=(-.2, .3, .72, .95))
        lay.rect(20, 16, 25, 124, cov[1]); lay.line(26, 16, 26, 124, cov[3])                     # spine
        for y in (20, 120):                                                                      # stitched border
            for x in range(30, 104, 3):
                lay.set(x, y, cov[3])
        for x in (30, 104):
            for y in range(20, 121, 3):
                lay.set(x, y, cov[3])
        for (x, y) in ((100, 16), (100, 120)):                                                   # gold corners
            form(lay, mask_poly([(x, y), (x + 8, y), (x + 8, y + 8 if y < 50 else y - 4)]), GOLD, 2)
        form(lay, mask_poly([(104, 30), (114, 30), (114, 46), (104, 46)]), GOLD, 2)               # clasp
        sball(lay, 109, 38, 2.4, 2.4, GOLD, spec=.5)
        fx.heart(lay, 56, 50, '#fff0f4')                                                         # embossed heart
        fx.heart(lay, 57, 51, '#f8c8d8')
        for x in range(40, 92):
            lay.set(x, 96, cov[4] if x % 2 else cov[3])                                          # title plate line
        c.paste(lay.outline(OUT))
        return
    form(lay, mask_poly([(4, 16), (123, 16), (123, 124), (4, 124)]), cov, 4)
    pg = [PAPER[1], PAPER[2], PAPER[3], PAPER[3], PAPER[4]]
    form(lay, mask_poly([(8, 18), (62, 20), (62, 122), (8, 122)]), pg, 3)
    form(lay, mask_poly([(65, 20), (119, 18), (119, 122), (65, 122)]), [PAPER[0], PAPER[1], PAPER[2], PAPER[2], PAPER[3]], 3)
    for x in range(62, 66):                                                   # gutter shadow
        lay.line(x, 20, x, 122, PAPER[0] if x in (63, 64) else PAPER[1])
    for y in range(32, 120, 12):                                               # ruled lines
        lay.line(12, y, 58, y, (214, 196, 196)); lay.line(69, y, 115, y, (204, 186, 186))
    for y, w in ((27, 30), (39, 38), (51, 22)):                                # earlier entries (scribbles)
        for x in range(16, 16 + w):
            if (x * 5) % 9 < 7:
                lay.set(x, y + round(math.sin(x * .9) * .7), (160, 130, 160))
    small_heart(lay, 40, 62, (240, 150, 170))
    words = (('TODAY', 72, 22), ('YOU', 72, 46), ('VISITED', 69, 70))
    left = n
    for w, x, y in words:
        text(lay, w[:max(0, left)], x, y, INK); left -= len(w)
    if n >= 15:
        fx.heart(lay, 88, 92, '#e84a78')
    c.paste(lay.outline(OUT))
    return lay


def blush(c):
    """Rosy cheeks under the close-up eyes: soft ovals + three diagonal hatch strokes each."""
    for bx in (38, 90):
        for (x, y) in mask_ellipse(bx, 66, 10, 3.6):
            if c.get(x, y) is not None:
                c.set(x, y, mix(c.get(x, y), (240, 120, 150), .45))
        for k in range(3):
            c.line(bx - 5 + k * 5, 68, bx - 2 + k * 5, 64, (226, 104, 140))


def pen(c, px, py):
    """Pink feather pen; nib at (px, py)."""
    c.line(px, py, px + 12, py - 16, (80, 54, 100), 2); c.set(px, py, (30, 20, 40))
    lock(c, (px + 10, py - 13), (px + 18, py - 24), (px + 26, py - 34), 6, 1, ramp('#f6b8cc'), tipdark=False)
    c.line(px + 10, py - 13, px + 25, py - 33, (220, 140, 170))


def build(R):
    out = []

    # 1. SAKURA FAREWELL: waves from the gazebo, petals swirl and cover the screen
    fr = []
    c = R.draw(P(arms=('back', 'back'), expr='smile', blush=True)); fx.particles(c, 'petal', 40, 6, 0)
    fr.append(F(c, 800, say='Leaving already? Then let me see you off properly.'))
    for i in range(6):
        arm = ('out_up', 'up', 'out_up', 'up', 'out_up', 'up')[i]
        c = R.draw(P(arms=('back', arm), expr='happy' if i % 2 else 'smile', blush=True, hair_sway=(0, .5, 1, .5, 0, .5)[i]))
        fx.particles(c, 'petal', 40, 8 + i * 2, i + 1)
        fr.append(F(c, 260, say={0: 'Come back before the cherry blossoms fall?', 3: 'I\'ll save you the best spot under the tree!'}.get(i)))
    for n in (35, 65, 90):
        c = R.draw(P(arms=('back', 'out_up'), expr='happy', blush=True)); fx.particles(c, 'petal', 41, 16, n)
        fx.particles(c, 'petal', 42, 10, n + 1)
        fr.append(F(c, 350, [f'wipe_petals:{n}']))
    fr.append(F(c, 800, ['wipe_petals:100']))
    out.append(dict(frames=fr, lines=['Leaving already? Then let me see you off properly.', 'Come back before the cherry blossoms fall?',
                                      'I\'ll save you the best spot under the tree!'],
                    action='Waves goodbye from the gazebo with both cheeks pink as cherry petals swirl thicker and thicker until they cover the screen.'))

    # 2. LOVE LETTER: hands you a sealed letter; it fills the screen and folds shut with a heart seal
    fr = []
    c = R.draw(P(arms=('chest', 'chest'), items=[dict(kind='letter', hand='R', at=(62, 78))], expr='closed', blush=True))
    fr.append(F(c, 800, say='Wait! I wrote you something...'))
    c = R.draw(P(arms=('forward', 'forward'), items=[dict(kind='letter', hand='R', at=(62, 82))], expr='smile', blush=True))
    fx.particles(c, 'heart', 9, 2, 1)
    fr.append(F(c, 700, say='Don\'t read it here! Read it at home.'))
    c = Canvas(); envelope(c, 0); fx.particles(c, 'petal', 12, 4, 0)
    fr.append(F(c, 900, say='It says... well. Things I can\'t say out loud.'))
    c = Canvas(); envelope(c, 0, paper=False)
    fr.append(F(c, 160))
    c = Canvas(); envelope(c, 1)
    fr.append(F(c, 200))
    c = Canvas(); envelope(c, 2)
    fr.append(F(c, 250))
    c = Canvas(); envelope(c, 2, seal=True); fx.sparkle(c, 80, 48, '#ffffff', True); fx.sparkle(c, 40, 40, '#ffd0e0')
    fr.append(F(c, 800, ['flash'], say='Sealed with a heart. That means it\'s a promise.'))
    for n in (50, 80):
        c = Canvas(); envelope(c, 2, seal=True)
        fr.append(F(c, 300, [f'iris:{n}']))
    fr.append(F(c, 800, ['iris:100']))
    out.append(dict(frames=fr, lines=['Wait! I wrote you something...', 'Don\'t read it here! Read it at home.',
                                      'It says... well. Things I can\'t say out loud.', 'Sealed with a heart. That means it\'s a promise.'],
                    action='Shyly hands you a letter; it fills the screen, the flap folds shut, a heart wax seal stamps it, and an iris closes on the seal.'))

    # 3. SHY GOODBYE: hides behind her parasol, peeks, blows a kiss; a little heart floats up and pops
    fr = []
    c = R.draw(P(arms=('chest', 'chest'), expr='closed', blush=True)); parasol_front(c, 63, 44, 34)
    fr.append(F(c, 800, say='D-don\'t look! I\'m bad at goodbyes...'))
    c = R.draw(P(arms=('chest', 'chest'), expr='smile', blush=True)); parasol_front(c, 72, 48, 34)
    fr.append(F(c, 200))
    c = R.draw(P(arms=('chest', 'chest'), expr='smile', blush=True)); parasol_front(c, 80, 52, 34)
    fr.append(F(c, 700, say='...peek.'))
    side = lambda ex, arms, hd=0: R.draw(P(arms=arms, expr=ex, blush=True, head_dy=hd))
    c = side('closed', ('mouth', 'up')); parasol_side(c, 88, 38, 100, 10)
    fr.append(F(c, 600, say='Okay. Just one. Mwah!'))
    for i, (hx, hy) in enumerate(((60, 56), (66, 40), (72, 26), (76, 14))):
        c = side('happy', ('out', 'up')); parasol_side(c, 88, 38, 100, 10)
        fx.heart(c, hx, hy, '#ff5a8a')
        fr.append(F(c, 220, say='Catch it, okay?' if i == 0 else None))
    c = side('happy', ('out', 'up'), .25); parasol_side(c, 88, 38, 100, 10)
    for dx, dy in ((0, -6), (8, 0), (-8, 2), (6, 8), (-4, 10)):
        fx.sparkle(c, 82 + dx, 18 + dy, '#ffb0c8')
    fr.append(F(c, 500, ['letterbox:40'], say='Hehe. Bye-bye!'))
    fr.append(F(c, 300, ['letterbox:75']))
    fr.append(F(c, 800, ['letterbox:100']))
    out.append(dict(frames=fr, lines=['D-don\'t look! I\'m bad at goodbyes...', '...peek.', 'Okay. Just one. Mwah!',
                                      'Catch it, okay?', 'Hehe. Bye-bye!'],
                    action='Hides behind her lace parasol, peeks out, then blows a kiss; a little heart floats up and pops into sparkles as letterbox bars close.'))

    # 4. PROMISE: pinky promise in close-up, soft fade to pink
    fr = []
    c = R.draw(P(arms=('back', 'forward'), expr='smile', blush=True))
    fr.append(F(c, 800, say='Before you go... promise me something?'))
    def cu(expr, t, hearts=0):
        c = closeup(R, expr)
        blush(c)
        pinkies(c, t)
        for k in range(hearts):
            fx.heart(c, (12, 104, 20)[k], (20, 28, 8)[k], '#ff7aa0')
        return c
    fr.append(F(cu('smile', 0), 900, say='Pinky promise you\'ll come back.'))
    fr.append(F(cu('smile', .5), 200))
    fr.append(F(cu('closed', 1), 900, say='There. Now it\'s official. No take-backs.'))
    fr.append(F(cu('happy', 1, 2), 700, ['fade_pink:30'], say='I\'ll be right here.'))
    fr.append(F(cu('happy', 1, 3), 500, ['fade_pink:65']))
    fr.append(F(cu('happy', 1, 3), 900, ['fade_pink:100']))
    out.append(dict(frames=fr, lines=['Before you go... promise me something?', 'Pinky promise you\'ll come back.',
                                      'There. Now it\'s official. No take-backs.', 'I\'ll be right here.'],
                    action='Holds out her little finger; in close-up your pinkies hook together, she beams, hearts rise and everything softens to pink.'))

    # 5. UMBRELLA RAIN: holds her umbrella over the camera, the rain softens, fade to pink
    fr = []
    c = R.draw(P(arms=('back', 'up'), expr='shock')); parasol_side(c, 88, 38, 92, 8)
    fx.particles(c, 'rain', 50, 18, 0)
    fr.append(F(c, 700, ['dim'], say='Oh no, it\'s pouring!'))
    c = R.draw(P(arms=('back', 'out_up'), expr='smile', blush=True)); fx.particles(c, 'rain', 50, 18, 1)
    fr.append(F(c, 700, ['dim'], say='Here - take my umbrella. You need it more.'))
    for i, (d, nr) in enumerate(((8, 10), (14, 6), (18, 3))):
        c = R.draw(P(arms=('up', 'up'), expr='happy' if i else 'smile', blush=True))
        fx.particles(c, 'rain', 50, nr, 2 + i)
        r = 44 + d
        parasol_side(c, 64, 40, 64, d, r=r)
        for k in range(nr):                                     # drops sliding off the rim
            x = 64 - r + 2 + (k * 26) % 12 if k % 2 else 64 + r - 2 - (k * 26) % 12
            y = d + 8 + (k * 10 + i * 6) % 16
            c.line(x, y, x, y + 3, (190, 214, 246)); c.set(x, y + 4, (130, 160, 210))
        say = {0: 'See? Dry all the way home.', 2: 'I\'ll run. It\'s only rain!'}.get(i)
        fr.append(F(c, 700 if i != 1 else 500, [f'fade_pink:{(0, 25, 55)[i]}'] if i else [], say=say))
    fr.append(F(c, 400, ['fade_pink:80']))
    fr.append(F(c, 900, ['fade_pink:100']))
    out.append(dict(frames=fr, lines=['Oh no, it\'s pouring!', 'Here - take my umbrella. You need it more.',
                                      'See? Dry all the way home.', 'I\'ll run. It\'s only rain!'],
                    action='Caught in a sudden shower, she holds her pink umbrella out over the camera; the rain softens and the scene melts into pink.'))

    # 6. DIARY: writes "Today you visited" with a heart and closes her diary
    fr = []
    c = R.draw(P(arms=('chest', 'chest'), items=[dict(kind='book', hand='R', at=(62, 82), color='#d86a92')], expr='smile', blush=True))
    fr.append(F(c, 800, say='Wait, wait! I have to write this down.'))
    for n in (2, 5, 7, 8, 12, 15, 16):
        c = Canvas(); diary(c, n)
        px, py = {2: (87, 30), 5: (108, 30), 7: (87, 54), 8: (94, 54), 12: (98, 78), 15: (118, 78), 16: (102, 100)}[n]
        pen(c, px, py)
        fr.append(F(c, 260 if n not in (5, 16) else 800, say={5: 'Dear diary... today...', 16: 'Today you visited. ♥'}.get(n)))
    c = Canvas(); diary(c, 0, closed=True); fx.sparkle(c, 110, 26, '#fff0c0', True)
    fr.append(F(c, 900, say='Best day this week. Don\'t peek!'))
    for n in (50, 85):
        fr.append(F(c, 300, [f'curtain:{n}']))
    fr.append(F(c, 800, ['curtain:100']))
    out.append(dict(frames=fr, lines=['Wait, wait! I have to write this down.', 'Dear diary... today...', 'Today you visited. ♥',
                                      'Best day this week. Don\'t peek!'],
                    action='Opens her pink diary; in close-up she writes "TODAY YOU VISITED" and a heart, snaps it shut with a gold clasp, and a curtain falls.'))
    return finish('romance', out, drop_quit=True)
