"""The Archivist - five extra quit animations (quiet, uncanny, never violent):
bookmark, lanterns going home, fog, the ink drop, a lantern for the road. 128x128 (HD art 2)."""
import math
from lib import Canvas, ramp, mix, mask_ellipse, mask_poly, form, lock, relief
from rig import OUT, sball
from genres_b import F, P, dark_eyes, pages, prop, fit_items, PARCH
import fx

BRASS = ramp('#b89a4a')
FLAME = ramp('#ffcf5a')
MINT = (122, 255, 200)
INK = ((10, 8, 18), (24, 20, 40), (44, 38, 70), (90, 84, 130))
COVER = ramp('#3a2a5a')
RIBBON = ((90, 10, 24), (150, 22, 40), (200, 44, 60), (240, 110, 120))
FOG = ((150, 162, 186), (188, 198, 216), (222, 228, 238))


def lantern(L, cx, cy, s=1.0, light=1.0):
    """A brass lantern whose flame sits at (cx, cy), drawn at scale s (s=1 -> ~20x34). light 0..1 dims the
    glass to dead grey."""
    u = lambda v: v * s
    dead = (52, 52, 66)
    g = [mix(dead, FLAME[k], light) for k in range(5)]
    big = s >= 1.6

    def band(x0, x1, y0, y1, bevel=True):
        """A brass part shaded as a horizontal cylinder (light from the left) with a lit top lip."""
        m = {(x, y) for x in range(int(round(x0)), int(round(x1)) + 1) for y in range(int(round(y0)), int(round(y1)) + 1)}
        mx, rx = (x0 + x1 + 1) / 2, max(1, (x1 - x0 + 1) / 2)
        relief(L, m, BRASS, lambda x, y: (rx + .6) * .8 * math.sqrt(max(0, 1 - ((x - mx) / (rx + .6)) ** 2)), cuts=(-.3, .25, .7, .93))
        if bevel and y1 - y0 >= 2:
            L.line(x0 + 1, y0, x1 - 1, y0, BRASS[3]); L.line(x0, y1, x1, y1, BRASS[0])
    # glass: warm banded glow around the flame, soot under the cap, a reflection streak on the left pane
    gx0, gx1, gy0, gy1 = cx - u(6.4), cx + u(6.4), cy - u(9.5), cy + u(8.5)
    for y in range(int(gy0), int(gy1) + 1):
        for x in range(int(gx0), int(gx1) + 1):
            dd = math.hypot(x + .5 - cx, (y + .5 - cy) * .75) / max(1, u(7))
            col = g[4] if dd < .32 else g[3] if dd < .62 else g[2] if dd < .95 else g[1]
            if y < gy0 + max(1, u(2.2)):
                col = mix(col, (40, 30, 30), .55 if y < gy0 + max(1, u(1.1)) else .3)          # soot
            L.set(x, y, col)
    if big:
        for k in range(int(u(6))):
            L.set(gx0 + u(1.4) + k * .35, gy0 + u(3) + k, mix(g[4], (255, 255, 255), .6))
            L.set(gx0 + u(2.6) + k * .35, gy0 + u(3.4) + k, mix(g[3], (255, 255, 255), .35))
    # flame: a teardrop, white-yellow core -> yellow -> orange edge; dark wick under it
    if light > .05:
        rb, tip = max(1.2, u(2.3)) * (.6 + .4 * light), cy - u(5.5) * light
        by = cy + u(1)
        for y in range(int(tip) - 1, int(by + rb) + 2):
            for x in range(int(cx - rb) - 1, int(cx + rb) + 2):
                px, py = x + .5, y + .5
                if py >= by:
                    d = math.hypot(px - cx, py - by) / rb
                else:
                    hw = rb * max(0, (py - tip) / (by - tip)) ** 1.3
                    if hw <= .2:
                        continue
                    d = abs(px - cx) / hw
                if d <= 1:
                    v = (py - tip) / (by + rb - tip)
                    core = d < .45 and .35 < v < .9
                    L.set(x, y, (255, 252, 230) if core else (255, 222, 110) if d < .78 else (246, 136, 44))
        if big:
            L.line(cx, by + rb, cx, by + rb + u(1.2), (40, 26, 22))
    # frame: bevelled corner posts + a thin centre bar (front panes)
    pw = max(1, u(1.8))
    band(cx - u(7.6), cx - u(7.6) + pw, gy0, gy1, bevel=False)
    band(cx + u(7.6) - pw, cx + u(7.6), gy0, gy1, bevel=False)
    if big:
        L.line(cx - u(.2), gy0, cx - u(.2), gy1, BRASS[1]); L.line(cx + u(.3), gy0, cx + u(.3), gy1, BRASS[0])
    # cap: rim band, dome with vents, finial and hanging ring
    band(cx - u(9.4), cx + u(9.4), cy - u(11.6), cy - u(9.6))
    dome = mask_ellipse(cx, cy - u(11.4), u(7.6), u(5.4), cond=lambda x, y: y + .5 <= cy - u(11.4))
    relief(L, dome, BRASS, lambda x, y: u(5.4) * math.sqrt(max(0, 1 - ((x - cx) / u(8)) ** 2 - ((y - cy + u(11.4)) / u(5.8)) ** 2)), cuts=(-.3, .25, .7, .93))
    if big:
        for k in (-1, 0, 1):
            vx = cx + k * u(3.2)
            L.line(vx, cy - u(14.2) + abs(k) * u(.9), vx, cy - u(12.4), BRASS[0])
            L.set(vx - 1, cy - u(14.2) + abs(k) * u(.9), BRASS[3])
    sball(L, cx, cy - u(17), max(1, u(1.4)), max(1, u(1.1)), BRASS, spec=.6)
    ring = {(x, y) for (x, y) in mask_ellipse(cx, cy - u(20.2), u(2.8), u(2.6))
            if (x + .5 - cx) ** 2 + (y + .5 - cy + u(20.2)) ** 2 >= u(1.5) ** 2}
    for (x, y) in ring:
        L.set(x, y, BRASS[3] if x + .5 < cx and y + .5 < cy - u(20) else BRASS[1] if x + y > cx + cy - u(20) else BRASS[2])
    # fount / base: a narrow collar then the wider foot
    band(cx - u(7.6), cx + u(7.6), cy + u(8.6), cy + u(10.2))
    band(cx - u(9.6), cx + u(9.6), cy + u(10.4), cy + u(13.2))


def lone_lantern(c, cx, cy, s, light, seed=0):
    L = Canvas(); lantern(L, cx, cy, s, light); L = L.outline(OUT)
    if light > .1:                                       # warm light: 4 concentric soft bands fading into the dark
        rr = 14 * s + 6
        for (x, y) in mask_ellipse(cx, cy, rr, rr):
            if c.get(x, y) is None and L.get(x, y) is None:
                d = math.hypot(x + .5 - cx, y + .5 - cy) / rr
                k = .5 if d < .45 else .34 if d < .66 else .2 if d < .84 else .09
                c.set(x, y, mix((30, 26, 36), FLAME[2], k * light))
    c.paste(L)
    return c


def star(c, x, y, big=False):
    c.set(x, y, (255, 250, 220))
    for k, col in enumerate(((220, 210, 160), (150, 140, 100), (90, 84, 70))[:3 if big else 2]):
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            c.set(x + dx * (k + 1), y + dy * (k + 1), col)


def eyes_only(k=1.0, y=42, sep=22, s=.8):
    c = Canvas()
    dark_eyes(c, 63.5, y, sep, s, k)
    return c


def fog(c, t, amount):
    """Fog banks drifting across the box (t = frame, amount 0..1 = how far up it has climbed); banded, no dither."""
    for k in range(6):
        y = 124 - k * 18 * amount
        x = (k * 46 + t * (10 + 2 * k)) % 180 - 36
        lobes = ((x - 22, y + 2, 18, 5.2), (x, y - 3, 20, 8), (x + 24, y + 1, 16, 5.6), (x + 8, y + 4, 32, 4))
        for yy in range(int(y - 12), int(y + 10)):
            for xx in range(int(x - 44), int(x + 46)):
                d = min(((xx + .5 - lx) / rx) ** 2 + ((yy + .5 - ly) / ry) ** 2 for lx, ly, rx, ry in lobes)
                if d <= 1:
                    c.set(xx, yy, FOG[2] if d < .3 and yy < y else (FOG[1] if d < .7 else FOG[0]))
    return c


def build(R):
    out = []
    lan = lambda lit=True: dict(kind='lantern', hand='R', lit=lit)
    book_at = (62.5, 90.5)

    # 1 BOOKMARK: the book closes in close-up, a ribbon slides in, fade to black
    def text_lines(c, x0, x1, ys, seed=0):
        for y in ys:
            xb = x1 - (y * 7 + seed) % 11
            for x in range(x0, xb):
                if (x * 5 + y) % 13 > 2 and (x // 7 + y) % 6 != 0:
                    c.set(x, y, INK[3] if (x + y) % 9 else INK[2])

    def open_book(turn=0):
        c = Canvas()
        form(c, {(x, y) for x in range(6, 122) for y in range(28, 102)}, COVER, 3)           # cover behind the pages
        for side, x0, x1 in ((-1, 12, 62), (1, 65, 115)):
            for y in range(32, 98):
                for x in range(x0, x1 + 1):
                    g = (x1 - x) if side < 0 else (x - x0)                                   # pages curve into the gutter
                    c.set(x, y, PARCH[1] if g < 2 else (PARCH[2] if g < 7 else PARCH[3]))
            c.rect(x0, 96, x1, 97, PARCH[1])
            text_lines(c, x0 + 7 if side < 0 else x0 + 9, x1 - 9 if side < 0 else x1 - 7, range(40, 92, 5), x0)
        for y in range(98, 101):                                                              # page block edges
            c.line(12, y, 115, y, PARCH[1] if y % 2 else PARCH[2])
        if turn:                                                                              # a page lifting to turn
            ex = 65 + 48 * (1 - turn)
            lift = 8 * math.sin(math.pi * turn)
            c.poly([(65, 32), (ex, 32 - lift), (ex, 96 - lift), (65, 96)], PARCH[4])
            c.line(ex, 32 - lift, ex, 96 - lift, PARCH[2])
            c.line(66, 33, 66, 95, PARCH[3])
        return c.outline(OUT)

    def closing(k):
        """The right cover swings over: k = 0..1."""
        c = Canvas()
        form(c, {(x, y) for x in range(6, 65) for y in range(28, 102)}, COVER, 3)
        c.rect(12, 32, 62, 97, PARCH[3]); c.rect(12, 96, 62, 97, PARCH[1]); c.rect(60, 32, 62, 97, PARCH[2])
        text_lines(c, 19, 53, range(40, 92, 5))
        w = 56 * (1 - 2 * k) if k < .5 else -56 * (2 * k - 1)
        top = 28 - 8 * math.sin(k * math.pi)
        x2 = 64 + w
        pts = [(64, 28), (x2, top), (x2, 102 + (28 - top)), (64, 102)]
        m = mask_poly(pts if x2 >= 64 else [(x2, top), (64, 28), (64, 102), (x2, 102 + (28 - top))])
        form(c, m, COVER if k >= .5 else [COVER[0], COVER[0], COVER[1], COVER[2], COVER[3]], 3)
        c.line(x2, top, x2, 102 + (28 - top), COVER[4] if k >= .5 else COVER[1])
        return c.outline(OUT)

    def closed_book(ribbon=0.0, tail=False):
        c = Canvas()
        form(c, {(x, y) for x in range(28, 102) for y in range(24, 106)}, COVER, 6, cuts=(-.3, .3, .78, .96))
        c.rect(28, 24, 33, 105, COVER[1]); c.line(33, 24, 33, 105, COVER[3])                  # spine hinge
        c.rect(96, 28, 101, 105, PARCH[2])
        for x in range(96, 102, 2):
            c.line(x, 28, x, 105, PARCH[1])                                                  # page block on the fore-edge
        c.rect(28, 104, 101, 105, COVER[0])
        for x0, y0, x1, y1 in ((40, 33, 90, 33), (40, 96, 90, 96), (40, 33, 40, 96), (90, 33, 90, 96)):
            c.line(x0, y0, x1, y1, BRASS[2]); c.line(x0 + 1, y0 + 1, x1 + (0 if x0 != x1 else 1), y1 + (0 if y0 != y1 else 1), BRASS[0])   # gilt border
        sball(c, 65, 64, 13, 15, BRASS, spec=.8)                                             # gold eye emblem
        for (x, y) in mask_ellipse(65, 64, 9.6, 11.4):
            c.set(x, y, COVER[1])
        for (x, y) in mask_ellipse(65, 64, 7, 3.6):
            c.set(x, y, BRASS[3] if y < 64 else BRASS[2])
        for (x, y) in mask_ellipse(65, 64, 2.6, 2.6):
            c.set(x, y, (40, 70, 60))
        c.rect(64, 62, 65, 63, MINT)
        for (x, y) in ((40, 33), (90, 33), (40, 96), (90, 96)):
            sball(c, x, y, 3, 3, BRASS, spec=.6)
        if ribbon:                                                                            # slides down into the pages
            y1 = 24 * ribbon
            c.rect(72, 0, 77, y1, RIBBON[2]); c.line(72, 0, 72, y1, RIBBON[3]); c.line(77, 0, 77, y1, RIBBON[1])
        if tail:                                                                              # ...and out the bottom, forked
            c.rect(72, 104, 77, 120, RIBBON[2]); c.line(72, 104, 72, 118, RIBBON[3]); c.line(77, 104, 77, 120, RIBBON[1])
            for y in range(116, 122):                                                     # forked tail notch
                c.set(74, y, None); c.set(75, y, None)
            c.set(74, 115, RIBBON[0]); c.set(75, 115, RIBBON[0])
        return c.outline(OUT)

    fr = []
    c = R.draw(P(arms=('front', 'down'), items=[lan(), dict(kind='book', hand='L', at=book_at)], expr='neutral'))
    pages(c, 4, 3, 0)
    fr.append(F(c, 700, say='Your eyes are tired, reader. I can tell.'))
    fr.append(F(open_book(.3), 500, say='Enough pages for one night.'))
    fr.append(F(open_book(.9), 300))
    fr.append(F(closing(.3), 200))
    fr.append(F(closing(.7), 200))
    fr.append(F(closed_book(), 600, say='I\'ll mark your place.'))
    fr.append(F(closed_book(.5), 300))
    fr.append(F(closed_book(0, True), 900, ['fade_black:30'], say='Same page. Same line. Same word. It will wait.'))
    fr.append(F(closed_book(0, True), 500, ['fade_black:65']))
    fr.append(F(closed_book(0, True), 800, ['fade_black:100']))
    out.append(dict(frames=fr, action='Close-up of his book: the page turns, the covers close over your story, a red ribbon bookmark slides in, and it fades to black.',
                    lines=[f['say'] for f in fr if f.get('say')]))

    # 2 LANTERNS: the floating lanterns rise one by one and go out like stars, then his own
    spots = ((20, 68), (108, 60), (16, 24), (112, 20))

    def sky(c, rise, gone):
        """rise[k] 0..1 = how far lantern k has climbed; gone = how many are now stars."""
        for k, (x, y) in enumerate(spots):
            if k < gone:
                star(c, x + (k % 2) * 4 - 2, 4 + (k % 3) * 2, k == gone - 1)
            else:
                r = rise[k] if k < len(rise) else 0
                lone_lantern(c, x, y - r * (y - 10), .62 - r * .25, 1 - r * .5, k)
        return c

    fr = []
    c = R.draw(P(arms=('down', 'down'), items=[lan()], expr='neutral')); sky(c, (), 0)
    fr.append(F(c, 700, say='It\'s late. Let the lights go home.'))
    c = R.draw(P(arms=('down', 'out_up'), items=[lan()], expr='closed')); sky(c, (.6,), 0)
    fr.append(F(c, 500))
    c = R.draw(P(arms=('down', 'down'), items=[lan()], expr='neutral')); sky(c, (1, .5), 1)
    fr.append(F(c, 600, say='One for every chapter you read.'))
    c = R.draw(P(arms=('down', 'down'), items=[lan()], expr='neutral')); sky(c, (1, 1, .5, .3), 2); fx.darken(c, .15)
    fr.append(F(c, 500, ['dim']))
    c = R.draw(P(arms=('down', 'down'), items=[lan()], expr='closed')); sky(c, (1, 1, 1, 1), 4); fx.darken(c, .3)
    fr.append(F(c, 600, ['dim']))
    c = R.draw(P(arms=('down', 'down'), expr='neutral')); sky(c, (), 4); fx.darken(c, .45)
    lone_lantern(c, 92, 40, .8, .8)
    fr.append(F(c, 700, ['dim'], say='And the last one... for you.'))
    c = eyes_only(); sky(c, (), 4); star(c, 92, 6, True)
    fr.append(F(c, 900, ['blackout'], say='Goodnight, reader.'))
    c = eyes_only(k=.3)
    fr.append(F(c, 300, ['blackout']))
    fr.append(F(Canvas(), 800, ['blackout']))
    out.append(dict(frames=fr, action='The floating lanterns rise one by one and wink out into stars; he lets his own drift up last, and only his eyes remain before the dark.',
                    lines=[f['say'] for f in fr if f.get('say')]))

    # 3 FADE TO FOG: the fog rolls in and takes the edges first, the eyes linger, a whisper
    fr = []
    steps = ((0, 15, 700, 'Ah. The fog is coming in.'), (1, 30, 600, None), (2, 45, 800, 'Don\'t be afraid. It only takes the edges first.'),
             (3, 60, 700, 'Your story is safe in here with me.'))
    for t, n, ms, say in steps:
        c = R.draw(P(arms=('down', 'down'), items=[lan()], expr='neutral' if t != 1 else 'closed', dy=0))
        fog(c, t, .4 + t * .2)
        fr.append(F(c, ms, [f'fade_white:{n}'], say=say))
    c = eyes_only(); fog(c, 4, 1.2)
    fr.append(F(c, 900, ['fade_white:72'], say='The last chapter waits.'))
    c = eyes_only(k=.4); fog(c, 5, 1.3)
    fr.append(F(c, 500, ['fade_white:88']))
    fr.append(F(fog(Canvas(), 6, 1.3), 900, ['fade_white:100']))
    out.append(dict(frames=fr, action='Fog banks roll through the library and swallow him from the edges in; only his eyes linger to whisper "The last chapter waits." before all goes white.',
                    lines=[f['say'] for f in fr if f.get('say')]))

    # 4 INK DROP: one drop falls from his quill onto the page and spreads until everything is ink
    def quill(L, x, y):
        """Feather quill whose nib is at (x, y), leaning off to the upper right: split nib, shaft, barbed vane."""
        L.line(x, y, x + 12, y - 6, INK[1]); L.line(x + 1, y, x + 12, y - 5, (60, 54, 70)); L.set(x + 3, y - 1, (200, 200, 220))
        vane = mask_poly([(x + 10, y - 4), (x + 28, y - 18), (x + 60, y - 28), (x + 44, y - 10), (x + 16, y)])
        for (xx, yy) in vane:
            s = (xx - x) * .89 - (yy - y) * .45
            t = (xx - x) * .45 + (yy - y) * .89
            col = (232, 228, 220) if t < -2 else (204, 198, 194)
            if int(s) % 5 == 0 and s > 14:
                col = (176, 170, 168)                                                     # barbs
            L.set(xx, yy, col)
        L.line(x + 12, y - 4, x + 56, y - 24, (160, 154, 150))
        L.set(x, y, (20, 16, 26)); L.set(x, y + 1, INK[2]); L.set(x, y + 2, INK[2])

    def page(drop_y=None, splat=0, nib=(68, 14)):
        c = Canvas()
        c.rect(0, 0, 127, 127, PARCH[2])
        for y in range(128):
            for x in range(128):
                if x < 6 or x > 121:
                    c.set(x, y, PARCH[1] if x in (0, 1, 126, 127) else PARCH[3])
        for (x, y) in ((22, 100), (96, 18), (40, 64), (104, 110)):                         # foxing spots
            for (xx, yy) in mask_ellipse(x, y, 3, 2.4):
                c.set(xx, yy, PARCH[1])
        for y in range(12, 120, 8):                                                          # the story so far
            if 26 <= y <= 52:
                continue
            for x in range(12, 116 - (y * 11 % 17)):
                if (x * 5 + y * 3) % 17 > 3 and (x // 9 + y) % 5 != 0:
                    c.set(x, y, INK[3] if (x + y) % 6 else INK[2]); c.set(x, y + 1, INK[3] if (x + y) % 4 else PARCH[1])
        if splat:
            r = splat
            for y in range(128):
                for x in range(128):
                    a = math.atan2(y - 40, x - 64)
                    rr = r * (1 + .18 * math.sin(a * 5 + r * .5) + .1 * math.sin(a * 9))
                    d = math.hypot(x - 64, (y - 40) * 1.15)
                    if d <= rr:
                        c.set(x, y, INK[0] if d < rr - 3 else (INK[1] if d < rr - 1 else INK[2]))
            for k in range(8):                                                                # spatter
                a = k * .8 + r * .1
                for (xx, yy) in mask_ellipse(64 + math.cos(a) * (r + 6), 40 + math.sin(a) * (r + 6), 1.6, 1.4):
                    c.set(xx, yy, INK[1])
            c.rect(58, 35, 60, 36, INK[3])                                                    # wet sheen
        L = Canvas()
        quill(L, *nib)
        if drop_y is not None:
            for (xx, yy) in mask_ellipse(64, drop_y, 2.4, 3.4):
                L.set(xx, yy, INK[0])
            L.set(64, drop_y - 4, INK[1]); L.set(63, drop_y - 2, INK[3])
        c.paste(L.outline(OUT))
        return c

    fr = []
    c = R.draw(P(arms=('down', 'up'), items=[lan()], expr='neutral'))
    q = Canvas(); quill(q, 84, 40); c.paste(q.outline(OUT))
    fr.append(F(c, 700, say='Every ending is only a drop of ink.'))
    fr.append(F(page(None, 0, (64, 14)), 600, say='Watch.'))
    fr.append(F(page(22, 0, (64, 14)), 300))
    fr.append(F(page(34, 0, (66, 12)), 150))
    fr.append(F(page(None, 10, (68, 10)), 500, say='It spreads... until the page forgets what was written.'))
    fr.append(F(page(None, 20), 400, ['wipe_ink:12']))
    fr.append(F(page(None, 32), 400, ['wipe_ink:32']))
    fr.append(F(page(None, 48), 600, ['wipe_ink:58'], say='Shh. Sleep now.'))
    fr.append(F(page(None, 68), 400, ['wipe_ink:82']))
    fr.append(F(page(None, 80), 800, ['wipe_ink:100']))
    out.append(dict(frames=fr, action='Close-up of a written page: one drop falls from his quill, lands, and the ink blooms outward until the whole screen is ink.',
                    lines=[f['say'] for f in fr if f.get('say')]))

    # 5 LANTERN GIFT: he hands YOU the lantern; it grows toward the camera; its light closes like an iris
    fr = []
    c = R.draw(P(arms=('down', 'down'), items=[lan()], expr='neutral'))
    fr.append(F(c, 700, say='You\'ll need this on the way out.'))
    c = R.draw(P(arms=('forward', 'forward'), expr='neutral')); lone_lantern(c, 64, 68, 1.2, 1)
    fr.append(F(c, 600, say='The corridors rearrange themselves after dark.'))
    c = R.draw(P(arms=('forward', 'forward'), expr='grin')); lone_lantern(c, 64, 62, 1.8, 1, 1)
    fr.append(F(c, 600, say='Keep it lit. Keep walking.'))
    c = R.draw(P(arms=('forward', 'forward'), expr='grin')); fx.darken(c, .3); lone_lantern(c, 64, 62, 2.6, 1, 2)
    fr.append(F(c, 600, ['iris:30']))
    c = Canvas(); lone_lantern(c, 64, 66, 2.9, .8, 3)
    fr.append(F(c, 800, ['iris:60'], say='If it flickers, that\'s only me saying hello.'))
    c = Canvas(); lone_lantern(c, 64, 66, 2.9, .45, 4)
    fr.append(F(c, 500, ['iris:85']))
    c = Canvas(); lone_lantern(c, 64, 66, 2.9, .15, 5)
    fr.append(F(c, 400, ['iris:95']))
    fr.append(F(Canvas(), 800, ['iris:100']))
    out.append(dict(frames=fr, action='He holds his lantern out to you; it swells toward the camera until it fills the view, and its light shrinks into a closing iris.',
                    lines=[f['say'] for f in fr if f.get('say')]))
    return fit_items(out)
