"""Corner loader art: the die, LPC style, two native sizes. Spec: docs/features/corner-loader.md
("HD redraw contract" + "Dice outcome effects").

frame(tick, face, mood, seed, hd) -> Canvas(96, 48) when hd else Canvas(24, 12); LPAL indices, code-drawn,
INTEGER MATH ONLY (rust/src/ui/loader_dice.rs ports this line for line). Ticks 0..TUMBLE: anticipation crouch,
two seeded hops while the die tumbles (x-roll = top face rolls to the front, y-spin = side face swings to the
front), landing squash + settle bounce, then it rests showing `face`; the mood's outcome effect plays for EFX
ticks after the landing. frame(t) == frame(REST) for every t >= REST, EXCEPT mood "crit", whose gold halo
pulses with period CRIT_LOOP (frame(t) == frame(t + CRIT_LOOP) for t >= REST).

The die is an oblique box: front face (fw x fh), a top face (th rows, skewed right) and a right side face
(sw cols, skewed up), ivory/bone ramps lit from the upper left, rounded corners (HD), a warm 1px OUT outline.
Faces 1..6 are a real d6 (opposite faces sum to 7, the tumble ends with `face` in front; inset oval pips with
a shadowed upper-left wall); any other int is a numeral face 0..999 (clamped), engraved in a 6x10 font (HD)
or a 3x5 font (SB), the front widened to fit 3 digits. The small die is drawn at its own size, not shrunk.
"""
from __future__ import annotations

from ..art.loaderart import HH, HW, LP, SH, SW, T, Canvas, Lcg, div, icos, isin, ring

TUMBLE = 14           # tick the die lands on (squash)
EFX = 16              # outcome effect ticks after the landing (1.33 s): one per degree, see _effect()
REST = TUMBLE + EFX   # from here the frame is constant (crit: loops every CRIT_LOOP)
MOODS = ("", "crit", "success", "partial", "fail", "fumble")   # exceptional .. critical failure
CRIT_LOOP = 8

# per size: canvas w, h, front face FW (square), top face TH rows, side face SD cols, throw distance,
# hop 1 / hop 2 height factor, ground gap under the die, pip size, the 1's pip size
GEO_HD = (HW, HH, 26, 8, 8, 24, 16, 8, 1, 6, 8)
GEO_SB = (SW, SH, 7, 2, 2, 6, 4, 2, 0, 1, 3)

# pip grid cells (gx, gy) in 0..2 per d6 value
PIPS = {
    1: [(1, 1)],
    2: [(2, 0), (0, 2)],
    3: [(2, 0), (1, 1), (0, 2)],
    4: [(0, 0), (2, 0), (0, 2), (2, 2)],
    5: [(0, 0), (2, 0), (1, 1), (0, 2), (2, 2)],
    6: [(0, 0), (0, 1), (0, 2), (2, 0), (2, 1), (2, 2)],
}

# HD numerals: 6x10, 2px strokes, '#' = ink (advance 8)
FONT_HD = [
    [".####.", "##..##", "##..##", "##..##", "##..##", "##..##", "##..##", "##..##", "##..##", ".####."],
    ["..##..", ".###..", "####..", "..##..", "..##..", "..##..", "..##..", "..##..", "..##..", "######"],
    [".####.", "##..##", "....##", "....##", "...##.", "..##..", ".##...", "##....", "##....", "######"],
    [".####.", "##..##", "....##", "....##", "..###.", "....##", "....##", "....##", "##..##", ".####."],
    ["...##.", "..###.", ".####.", "##.##.", "##.##.", "######", "...##.", "...##.", "...##.", "...##."],
    ["######", "##....", "##....", "#####.", "....##", "....##", "....##", "....##", "##..##", ".####."],
    [".####.", "##..##", "##....", "##....", "#####.", "##..##", "##..##", "##..##", "##..##", ".####."],
    ["######", "....##", "....##", "...##.", "...##.", "..##..", "..##..", "..##..", "..##..", "..##.."],
    [".####.", "##..##", "##..##", "##..##", ".####.", "##..##", "##..##", "##..##", "##..##", ".####."],
    [".####.", "##..##", "##..##", "##..##", ".#####", "....##", "....##", "##..##", "##..##", ".####."],
]
# SB numerals: 3x5 (advance 4)
FONT_SB = [
    ["###", "#.#", "#.#", "#.#", "###"], [".#.", "##.", ".#.", ".#.", "###"], ["##.", "..#", ".#.", "#..", "###"],
    ["##.", "..#", ".#.", "..#", "##."], ["#.#", "#.#", "###", "..#", "..#"], ["###", "#..", "##.", "..#", "##."],
    [".##", "#..", "###", "#.#", "###"], ["###", "..#", ".#.", ".#.", ".#."], ["###", "#.#", "###", "#.#", "###"],
    ["###", "#.#", "###", "..#", "##."],
]

# fumble: the die goes cold grey, the reds one step darker (applied once, not chained)
FUMBLE = {LP["IV0"]: LP["FE1"], LP["IV1"]: LP["G0"], LP["IV2"]: LP["G1"], LP["IV3"]: LP["G2"],
          LP["IV4"]: LP["G3"], LP["RD0"]: LP["RD1"], LP["RD1"]: LP["RD2"], LP["RD2"]: LP["RD3"]}


def _roll(o: list[int], axis: int) -> list[int]:
    """One quarter turn of (front, top, side). axis 0: top rolls to front; 1: side swings to front."""
    f, t, s = o
    return [t, 7 - f, s] if axis == 0 else [s, t, 7 - f]


def _unroll(o: list[int], axis: int) -> list[int]:
    f, t, s = o
    return [7 - t, f, s] if axis == 0 else [7 - s, t, f]


def _pt(g: list[int], fc: int, u: int, v: int) -> tuple[int, int]:
    """Face-local (u, v) -> screen. fc 0 front, 1 top (u < fw, v < th), 2 side (u < sw, v < fh)."""
    x0, y0, fw, fh, th, sw = g
    if fc == 0:
        return x0 + u, y0 + th + v
    if fc == 1:
        return x0 + div(sw * (th - v), th) + u, y0 + v
    return x0 + fw + u, y0 + th + v - div(th * (u + 1), sw)


def _inside(u: int, v: int, pw: int, ph: int) -> bool:
    """Is (u, v) inside the pw x ph pixel oval?"""
    if u < 0 or v < 0 or u >= pw or v >= ph:
        return False
    a, b = 2 * u + 1 - pw, 2 * v + 1 - ph
    return a * a * ph * ph + b * b * pw * pw <= pw * pw * ph * ph


def _pip(c: Canvas, g: list[int], fc: int, u0: int, v0: int, pw: int, ph: int, lit: bool) -> None:
    """An inset oval pip at face-local (u0, v0). lit: the upper-left wall in shadow, the floor RD1, the
    lower-right wall catching the light and a bright ivory lip just outside it."""
    for v in range(-1, ph + 1):
        for u in range(-1, pw + 1):
            col = -1
            if _inside(u, v, pw, ph):
                col = LP["RD1"]
                if lit:
                    rim = not (_inside(u - 1, v, pw, ph) and _inside(u + 1, v, pw, ph)
                               and _inside(u, v - 1, pw, ph) and _inside(u, v + 1, pw, ph))
                    d = (2 * u + 1 - pw) * ph + (2 * v + 1 - ph) * pw
                    if rim and d <= 0:
                        col = LP["RD3"]
                    elif not (_inside(u - 1, v - 1, pw, ph) and _inside(u - 1, v, pw, ph)
                              and _inside(u, v - 1, pw, ph)):
                        col = LP["RD2"]
                    elif rim and d >= pw * ph:
                        col = LP["RD0"]
            elif lit and (_inside(u - 1, v, pw, ph) or _inside(u, v - 1, pw, ph)) \
                    and (2 * u + 1 - pw) * ph + (2 * v + 1 - ph) * pw > pw * ph:
                col = LP["IV0"]
            if col >= 0:
                x, y = _pt(g, fc, u0 + u, v0 + v)
                c.set(x, y, col)


def _pips(c: Canvas, g: list[int], fc: int, w: int, h: int, val: int, geo: tuple, big: bool) -> None:
    """The d6 pips of val on face fc (w x h), sized to the face's foreshortening, only where they fit."""
    fwd, pd, p1 = geo[2], geo[9], geo[10]
    mn = 3 if fwd > 8 else 5
    if w < mn or h < mn:
        return
    for gx, gy in PIPS[val]:
        sz = p1 if val == 1 else pd
        pw, ph = div(sz * w + div(fwd, 2), fwd), div(sz * h + div(fwd, 2), fwd)
        pw, ph = (pw if pw < sz else sz), (ph if ph < sz else sz)
        if 3 * pw > w and val != 1:
            pw = div(w, 3)
        if 3 * ph > h and val != 1:
            ph = div(h, 3)
        if pw < 1 or ph < 1:
            return
        mu, mv = div(w - 3 * pw, 4), div(h - 3 * ph, 4)
        mu, mv = (mu if mu > 0 else 0), (mv if mv > 0 else 0)
        u0 = div(gx * (w - pw - 2 * mu), 2) + mu
        v0 = div(gy * (h - ph - 2 * mv), 2) + mv
        if val == 1:
            u0, v0 = div(w - pw, 2), div(h - ph, 2)
        if pw == 3 and ph == 3:                     # the small die's 1: a plus reads round
            for du, dv in ((1, 0), (0, 1), (1, 1), (2, 1), (1, 2)):
                x, y = _pt(g, fc, u0 + du, v0 + dv)
                c.set(x, y, LP["RD1"])
        else:
            _pip(c, g, fc, u0, v0, pw, ph, big and pw >= 4 and ph >= 4)


def _text(c: Canvas, g: list[int], w: int, h: int, txt: str, hd: bool, ink: int) -> None:
    """The numeral on the front face, centred, only when it fits. HD: engraved (the upper-left wall of each
    stroke in shadow); SB: flat ink."""
    font, fw_, fh_, adv = (FONT_HD, 6, 10, 8) if hd else (FONT_SB, 3, 5, 4)
    tw = adv * len(txt) - (adv - fw_)
    if w < tw or h < fh_:
        return
    u0, v0 = div(w - tw, 2), div(h - fh_, 2)

    def ink_at(u: int, v: int) -> bool:
        if u < 0 or v < 0 or v >= fh_ or u >= tw:
            return False
        i, du = div(u, adv), u - adv * div(u, adv)
        return du < fw_ and font[ord(txt[i]) - 48][v][du] == "#"

    for v in range(fh_):
        for u in range(tw):
            col = -1
            if ink_at(u, v):
                col = ink
                if hd and not (ink_at(u - 1, v) and ink_at(u, v - 1)):
                    col = LP["RD2"]
            if col >= 0:
                x, y = _pt(g, 0, u0 + u, v0 + v)
                c.set(x, y, col)


def _face_col(fc: int, u: int, v: int, w: int, h: int, hd: bool) -> int:
    """Ivory/bone shading per face, light from the upper left: the top brightest, the front mid with a lit
    bevel along its top and left edges, the side in shade with a lit rounded front edge."""
    if fc == 0:
        nm = "IV1"
        if v == h - 1 or (u == w - 1 and v > 0):
            nm = "IV3" if hd else "IV2"
        elif hd and (v == h - 2 or u == w - 2) and u > 0 and v > 0:
            nm = "IV2"
        elif v == 0 or u == 0 or (hd and v == 1 and u < w - 3):
            nm = "IV0"
        if v == h - 1 and u == w - 1:
            nm = "IV4" if hd else "IV3"
        return LP[nm]
    if fc == 1:
        nm = "IV0"
        if (hd and v == 0) or (u == w - 1 and h > 1):
            nm = "IV1"
        return LP[nm]
    nm = "IV3"
    if u == 0 or v == 0:
        nm = "IV2"
    elif hd and (v == h - 1 or u == w - 1):
        nm = "IV4"
    return LP[nm]


def _round(b: Canvas) -> None:
    """Round the silhouette's corners: clear every opaque px with at most 4 opaque 8-neighbours (a 90, 45 or
    135 degree corner; a diagonal edge's steps keep 5)."""
    hit = []
    for y in range(b.h):
        for x in range(b.w):
            if b.get(x, y) != T:
                n = 0
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        if (dx or dy) and b.get(x + dx, y + dy) != T:
                            n += 1
                if n <= 4:
                    hit.append((x, y))
    for x, y in hit:
        b.set(x, y, T)


def _die(geo: tuple, ox: int, oy: int, fw: int, fh: int, th: int, sw: int, o: list[int], txts: list[str],
         numeral: bool, mood: str, big: bool) -> Canvas:
    """The outlined die body on its own canvas; ox, oy = top-left of the outline box."""
    hd = geo[0] == HW
    b = Canvas(geo[0], geo[1])
    g = [ox + 1, oy + 1, fw, fh, th, sw]
    for v in range(fh):
        for u in range(fw):
            x, y = _pt(g, 0, u, v)
            b.set(x, y, _face_col(0, u, v, fw, fh, hd))
    for v in range(th):
        for u in range(fw):
            x, y = _pt(g, 1, u, v)
            b.set(x, y, _face_col(1, u, v, fw, th, hd))
    for u in range(sw):
        for v in range(fh):
            x, y = _pt(g, 2, u, v)
            b.set(x, y, _face_col(2, u, v, sw, fh, hd))
    if hd:
        _round(b)
    fum = mood == "fumble"
    if numeral:
        _text(b, g, fw, fh, txts[o[0]], hd, LP["RD1"])
        # numerals only on the front (sheared digits read as noise); a big top/side face shows a blurred
        # dash, a number seen mid-spin
        dl = 18 if hd else 4
        if th >= (12 if hd else 4):
            for u in range(div(fw - dl, 2), div(fw - dl, 2) + dl):
                for dv in range(2):
                    x, y = _pt(g, 1, u, div(th, 2) - 1 + dv)
                    b.set(x, y, LP["RD2"] if dv else LP["RD1"])
        if sw >= (16 if hd else 4):
            for u in range(div(sw - dl, 2), div(sw - dl, 2) + dl):
                for dv in range(2):
                    x, y = _pt(g, 2, u, div(fh, 2) - 1 + dv)
                    b.set(x, y, LP["RD2"] if dv else LP["RD1"])
    else:
        _pips(b, g, 0, fw, fh, o[0], geo, big)
        _pips(b, g, 1, fw, th, o[1], geo, big)
        _pips(b, g, 2, sw, fh, o[2], geo, big)
    if fum:
        for y in range(b.h):
            for x in range(b.w):
                k = b.get(x, y)
                if k in FUMBLE:
                    b.set(x, y, FUMBLE[k])
    ring(b, b, LP["OUT"])
    return b


def _star(c: Canvas, x: int, y: int, big: bool, hd: bool) -> None:
    """A 4-point twinkle: white core, gold arms (longer when big)."""
    c.set(x, y, LP["FE0"])
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        c.set(x + dx, y + dy, LP["GL0"] if hd or big else LP["GL1"])
        if hd:
            c.set(x + 2 * dx, y + 2 * dy, LP["GL1"])
            if big:
                c.set(x + 3 * dx, y + 3 * dy, LP["GL1"])
                c.set(x + dx + dy, y + dy + dx, LP["GL1"])


def _mote(c: Canvas, x: int, y: int, col: int, core: int, hd: bool) -> None:
    """A particle: HD a 4x4 rounded blob with a bright core up-left, SB a 2x1 dash (never a lone pixel)."""
    if hd:
        c.rect(x + 1, y, 2, 4, col)
        c.rect(x, y + 1, 4, 2, col)
        c.set(x + 1, y + 1, core)
    else:
        c.set(x, y, core)
        c.set(x + 1, y, col)


def _thick(c: Canvas, x0: int, y0: int, x1: int, y1: int, col: int) -> None:
    """A 2px line (a 2x2 brush)."""
    c.line(x0, y0, x1, y1, col)
    c.line(x0 + 1, y0, x1 + 1, y1, col)
    c.line(x0, y0 + 1, x1, y1 + 1, col)
    c.line(x0 + 1, y0 + 1, x1 + 1, y1 + 1, col)


def _silhouette(c: Canvas) -> Canvas:
    m = Canvas(c.w, c.h)
    for y in range(c.h):
        for x in range(c.w):
            if c.get(x, y) != T:
                m.set(x, y, 0)
    return m


def _effect(c: Canvas, geo: tuple, e: int, mood: str, seed: int, x0: int, x1: int, oy: int, front: bool) -> None:
    """Outcome effect, e = ticks since landing (0..EFX-1), die box x0..x1 (incl.), top oy. front=False draws
    what sits behind the die (rays, the back of the ripple), front=True what flies over it.
      crit     golden rays burst from the die + seeded twinkles     (exceptional success)
      success  a green ripple rings the die on the ground + rising motes
      partial  amber sparks chip off the top corner and arc away
      fail     grey smoke puffs roll up off the die and thin
      fumble   a red flash, bone shards fly off, the die stays cracked (the crack is drawn in frame())"""
    hd = geo[0] == HW
    cw, ch = geo[0], geo[1]
    cx, cy = div(x0 + x1, 2), div(oy + ch, 2)
    r = Lcg(seed * 31 + 5)
    if mood == "crit" and not front:
        if hd and e < 10:
            for i in range(8):
                a = i * 8 + 4 * (i % 2)
                r0, ry, ln = 24 + 2 * e, 20 + e, 6 if i % 2 else 10
                col = LP["FE0"] if e < 3 else (LP["GL0"] if e < 7 else LP["GL1"])
                _thick(c, cx + div(icos(a) * r0, 256), cy + div(isin(a) * ry, 256),
                       cx + div(icos(a) * (r0 + ln), 256), cy + div(isin(a) * (ry + div(ln, 2)), 256), col)
    elif mood == "crit":
        if not hd and e < 6:                         # the small die's rays: dashes flying out level
            col = LP["FE0"] if e < 2 else (LP["GL0"] if e < 4 else LP["GL1"])
            c.line(x0 - 3 - e, cy, x0 - 2 - e, cy, col)
            c.line(x1 + 2 + e, cy, x1 + 3 + e, cy, col)
        for k in range(5 if hd else 3):
            if hd:
                sx, sy, s0 = 4 + r.below(88), 3 + r.below(18), 1 + r.below(8)
            else:
                sx, sy, s0 = 1 + r.below(22), 1 + r.below(4), 1 + r.below(8)
            if s0 <= e < s0 + 6:
                _star(c, sx, sy, e - s0 == 2 or e - s0 == 3, hd)
    elif mood == "success" and e < 11:
        # a ground ring around the die's base: its back half behind the die, its front half over it
        if hd:
            rx, ry = 10 + 3 * e, 2 + div(e, 3)
        else:
            rx, ry = div(x1 - x0, 2) + 1 + div(e, 2), 1
        gy = ch - 1 - ry
        col = LP["GR0"] if e < 4 else (LP["GR1"] if e < 8 else LP["GR2"])
        for a in range(64):
            sn = isin(a)
            if (sn > 0) == front:
                px, py = cx + div(icos(a) * rx, 256), gy + div(sn * ry, 256)
                qx, qy = cx + div(icos(a + 1) * rx, 256), gy + div(isin(a + 1) * ry, 256)
                c.line(px, py, qx, qy, col)
                if hd:
                    c.line(px + 1, py, qx + 1, qy, col)
        if front:
            for k in range(5 if hd else 2):
                sx, d0 = x0 - 8 + r.below(x1 - x0 + 14), r.below(4)
                if d0 <= e < d0 + 8:
                    d = e - d0
                    sy = (oy - 1 - d) if hd else (oy + 2 - div(d, 2))
                    _mote(c, sx, sy, LP["GR1"] if d < 5 else LP["GR2"], LP["GR0"] if d < 5 else LP["GR1"], hd)
    elif mood == "partial" and front:
        if e < 12:
            for k in range(5 if hd else 2):
                if hd:
                    vx, vy = 1 + k + r.below(2), 2 + r.below(4)
                    px, py = x1 - 6 + vx * e, oy + 3 - vy * e + div(e * e, 2)
                else:
                    vx, vy = 1 + r.below(2), 1 + r.below(2)
                    px, py = x1 - 2 + div(vx * e, 2), oy + 1 - div(vy * e, 2) + div(e * e, 8)
                col = LP["AM0"] if e < 4 else (LP["AM1"] if e < 8 else LP["WI2"])
                _mote(c, px, py, col, LP["FE0"] if e < 3 else (LP["GL0"] if e < 7 else col), hd)
    elif mood == "fail" and (front or hd):
        if e < 13:
            p = Canvas(cw, ch)
            for k in range(3 if hd else 2):
                if hd:
                    if (k == 1) == front:                # the centre puff sits behind the die
                        continue
                    rad = (3, 4, 5, 6, 6, 6, 6, 5, 5, 4, 4, 3, 3)[e] - (k % 2)
                    ramp = [LP["G0"], LP["G1"], LP["G2"]] if e < 8 else [LP["G1"], LP["G2"], LP["G2"]]
                    py = (oy + 2 - div(e, 2)) if k == 1 else (oy + 8 - div(2 * e, 3))
                    p.ball(cx + (k - 1) * (16 + e), py, rad, ramp)
                    if rad >= 4:                         # a second lobe makes it a cloud
                        p.ball(cx + (k - 1) * (16 + e + rad - 1), py - rad + 1, rad - 2, ramp)
                else:
                    sx = (x0 - 2 - div(e, 3)) if k == 0 else (x1 + 1 + div(e, 3))
                    sy = oy + 2 - div(e, 3)
                    p.rect(sx, sy, 2, 2 if e < 9 else 1, LP["G1"] if e < 9 else LP["G2"])
                    if e < 9:
                        p.set(sx, sy, LP["G0"])
            if hd:
                ring(p, p, LP["G3"] if e < 8 else LP["G2"])
            c.over(p)
    elif mood == "fumble" and front:
        if e < 3:
            m = _silhouette(c)
            ring(m, c, LP["RD0"] if e < 2 else LP["RD1"])
            if hd:
                m = _silhouette(c)
                ring(m, c, LP["RD1"] if e < 2 else LP["RD2"])
        if e < (12 if hd else 7):
            for k in range(4 if hd else 2):
                sd = 1 if k % 2 else -1
                vx = 1 + r.below(2)
                if hd:
                    px = (x1 - 2 if k % 2 else x0 - 2) + sd * (vx + k // 2) * e
                    py = oy + 6 + 6 * (k // 2) - 3 * e + div(e * e, 2)
                    s = Canvas(cw, ch)
                    s.rect(px, py, 5, 2, LP["G0"])
                    s.rect(px + (2 if k % 2 else 0), py + 2, 3, 1, LP["G1"])
                    s.rect(px, py, 2, 1, LP["FE1"])
                    ring(s, s, LP["OUT"])
                    c.over(s)
                else:
                    px, py = (x1 + 1 if k % 2 else x0 - 2) + sd * div(vx * e, 2), oy + 2 - e + div(e * e, 6)
                    c.rect(px, py, 2, 1, LP["G0"])


def _crack(c: Canvas, hd: bool, x: int, oy: int, fw: int, th: int) -> None:
    """The fumble's crack down the front face, between the pip columns: a dark zigzag that runs over the
    edge into the top face."""
    if not hd:
        mx, y0 = x + 1 + div(2 * fw, 3), oy + th + 1
        c.line(mx, y0, mx, y0 + 1, LP["OUT"])
        c.set(mx - 1, y0 + 2, LP["OUT"])
        return
    mx, y0 = x + 1 + div(2 * fw, 3), oy + th + 1
    c.line(mx, y0, mx + 1, y0 - 2, LP["OUT"])        # over the edge into the top face
    px, py = mx, y0
    for dx, dy in ((-1, 3), (0, 6), (-1, 9), (0, 12), (-1, 15)):
        c.line(px, py, mx + dx, y0 + dy, LP["OUT"])
        px, py = mx + dx, y0 + dy


def frame(tick: int, face: int, mood: str = "", seed: int = 0, hd: bool = True) -> Canvas:
    geo = GEO_HD if hd else GEO_SB
    cw, ch, fwd, thd, sdd, trav, hx1, hx2, gap = geo[0], geo[1], geo[2], geo[3], geo[4], geo[5], geo[6], \
        geo[7], geo[8]
    t = tick if tick > 0 else 0
    numeral = face < 1 or face > 6
    val = face if face > 0 else 0
    val = val if val < 999 else 999
    txt = str(val)
    if hd:
        fwr = 8 * len(txt) - 2 + 8
    else:
        fwr = 4 * len(txt) - 1 + 4
    if not numeral or fwr < fwd:
        fwr = fwd
    wd = fwr + sdd + 2
    r = Lcg(seed)
    dirn = r.below(2)
    l1 = 6 + r.below(2)                          # hop 1 length (hop 2 = the rest up to TUMBLE)
    axes = [r.below(2), r.below(2), r.below(2)]  # axis of each quarter turn
    fr = face if not numeral else 1
    adj = [k for k in range(1, 7) if k != fr and k != 7 - fr]
    top = adj[r.below(4)]
    adj2 = [k for k in adj if k != top and k != 7 - top]
    side = adj2[r.below(2)]
    # numeral die: face id -> label (the landing face carries the real value)
    txts = [""] + [str(r.below(10)) for _ in range(6)]
    if numeral:
        txts[fr] = txt
    o = [fr, top, side]
    for i in range(2, -1, -1):
        o = _unroll(o, axes[i])

    xe = div(cw - wd, 2)
    xs = xe - trav if dirn == 0 else xe + trav
    xs = 0 if xs < 0 else (cw - wd if xs > cw - wd else xs)

    # pose
    sq = 2 if hd else 1                              # squash depth
    tmin = 3 if hd else 1                            # top face rows while it spins on its side axis
    fw, fh, th, sw, lift, x, q, big = fwr, fwd, thd, sdd, 0, xe, 3, True
    if t >= TUMBLE:
        if t == TUMBLE:
            th, fh, fw = thd - sq * 2 if hd else 1, fwd - sq, fwr + 2 * sq   # landing squash
        elif t == TUMBLE + 1:
            lift = 3 if hd else 1                      # settle bounce
        elif t == TUMBLE + 2:
            lift = 1 if hd else 0
            if not hd:
                fw = fwr + 1
    elif t == 0:
        x, q = xs, 0                                   # at rest, about to be thrown
    else:
        x = xs + div((xe - xs) * (t - 1), TUMBLE - 1)
        if t < 1 + l1:
            k, ln, hx, turns, qb = t - 1, l1, hx1, 2, 0
        else:
            k, ln, hx, turns, qb = t - 1 - l1, TUMBLE - 1 - l1, hx2, 1, 2
        lift = div(2 * hx * k * (ln - k), ln * ln)
        ph = div(256 * turns * k, ln)
        q = qb + div(ph, 256)
        frac = ph - 256 * div(ph, 256)
        th, sw, big = tmin, sdd, False
        tot = fwd + thd - 1
        if t == 1:
            th, fh, fw, big = thd - sq * 2 if hd else 1, fwd - sq, fwr + 2 * sq, True   # anticipation crouch
        elif q < 3 and axes[q] == 0:
            th = tmin + div((tot - 2 * tmin) * frac, 256)
            fh = tot - th
        elif q < 3:
            sw = sdd + div((fwr - sdd) * frac, 256)
            fw = fwr + sdd - sw
    for i in range(q):
        o = _roll(o, axes[i])

    hdt = th + fh + 2
    oy = ch - gap - hdt - lift
    e = t - TUMBLE
    c = Canvas(cw, ch)
    xr = x + fw + sw + 1                             # right edge of the outline box
    # ground shadow (light from the upper left: it falls a little to the right), shrinking as the die rises
    if hd:
        l0, r0 = x + 3 + lift, xr + 3 - lift
        c.rect(l0 + 2, ch - 2, r0 - l0 - 3, 1, LP["SH"])
        c.rect(l0, ch - 1, r0 - l0 + 1, 1, LP["SH"])
    elif lift > 0:
        c.line(x + 1 + lift, ch - 1, xr - lift, ch - 1, LP["SH"])
    if 2 <= t <= 4:                                  # launch streaks trailing the throw
        sx = -1 if xs < xe else 1
        tx = x - 3 if xs < xe else xr + 3
        if hd:
            c.rect(tx + (sx * 10 if sx < 0 else 0), oy + 10, 10, 2, LP["IV3"])
            c.rect(tx + (sx * 6 if sx < 0 else 0), oy + 22, 6, 2, LP["IV3"])
            c.rect(tx - sx * 2 + (sx * 4 if sx < 0 else 0), oy + 16, 4, 1, LP["FE2"])
        else:
            tx = x - 1 if xs < xe else xr + 1
            c.line(tx, oy + 2, tx + sx, oy + 2, LP["IV3"])
            c.line(tx, oy + 5, tx + 2 * sx, oy + 5, LP["IV3"])
    if TUMBLE <= t <= TUMBLE + 2:                    # landing dust: puffs kick out and rise
        d = t - TUMBLE
        col = LP["FE1"] if d == 0 else (LP["FE2"] if d == 1 else LP["G1"])
        dk = LP["FE2"] if d == 0 else (LP["G1"] if d == 1 else LP["G2"])
        for sx, bx in ((-1, x - 2), (1, xr + 2)):
            if hd:
                px = bx + sx * 4 * d - (3 if sx < 0 else 0)
                p = Canvas(cw, ch)
                p.ball(px + 2, ch - 3 - 2 * d, 3 - (1 if d == 2 else 0), [col, dk, dk])
                c.over(p)
            else:
                px = bx + sx * d - (1 if sx < 0 else 0)
                c.rect(px, ch - 1 - d, 2, 1, col)
    if 0 <= e < EFX:
        _effect(c, geo, e, mood, seed, x, xr, oy, False)
    b = _die(geo, x, oy, fw, fh, th, sw, o, txts, numeral, mood, big)
    c.over(b)
    if mood == "fumble" and e >= 1:
        _crack(c, hd, x, oy, fw, th)
    if 0 <= e < EFX:
        _effect(c, geo, e, mood, seed, x, xr, oy, True)
    if mood == "crit" and t >= TUMBLE:
        ph = (t - TUMBLE) % CRIT_LOOP
        hot = 2 <= ph <= 5
        hc = Canvas(cw, ch)                          # the halo hugs the die, over its shadow too
        ring(b, hc, LP["GL0"] if hot else LP["GL1"])
        if hot and hd and (ph == 3 or ph == 4):
            m = _silhouette(b)
            m.over(hc)
            ring(m, hc, LP["GL1"])
        c.over(hc)
        if hot and hd:
            # twinkles in the empty space beside the die
            sx = x - 10 if ph % 2 == 0 else xr + 12
            sy = 10 if ph % 2 == 0 else 24
            _star(c, sx, sy, ph == 3 or ph == 4, hd)
        elif hot:
            _star(c, x - 2 if ph % 2 == 0 else xr + 3, 2 if ph % 2 == 0 else 5, False, hd)
    return c


def _cases() -> list[dict]:
    out = []
    for hd in (True, False):
        for f in range(1, 7):
            out.append({"face": f, "tick": REST, "mood": "", "seed": 0, "hd": hd})
        for f, tk, md, sd in [(20, REST, "", 0), (100, REST, "", 7), (999, REST, "", 0), (0, REST, "", 0),
                              (6, 0, "", 0), (6, 1, "", 7), (3, 4, "", 0), (3, 4, "", 7), (5, 9, "", 7),
                              (2, 12, "", 0), (4, TUMBLE, "", 0), (4, TUMBLE + 1, "", 7), (6, REST, "crit", 0),
                              (6, REST + 3, "crit", 7), (20, REST + 4, "crit", 0), (1, REST, "fumble", 0),
                              (1, 6, "fumble", 7), (20, 7, "", 7), (100, 3, "", 0), (999, 10, "", 7),
                              (2, TUMBLE + 2, "", 0), (100, TUMBLE, "fumble", 7)] + [
                              (5, TUMBLE + e, md, sd) for md in MOODS[1:] for e, sd in ((1, 0), (4, 7), (9, 0))]:
            out.append({"face": f, "tick": tk, "mood": md, "seed": sd, "hd": hd})
    return [{"fn": "frame", "tick": k["tick"], "seed": k["seed"], "face": k["face"], "mood": k["mood"],
             "hd": k["hd"]} for k in out]


if __name__ == "__main__":
    import json
    import sys
    from pathlib import Path

    vec = Path(__file__).parent.parent / "data" / "loader_dice_vectors.json"
    cases = _cases()
    for cs in cases:
        a = frame(cs["tick"], cs["face"], cs["mood"], cs["seed"], cs["hd"])
        w_, h_ = (HW, HH) if cs["hd"] else (SW, SH)
        assert (a.w, a.h) == (w_, h_) and len(a.px) == h_ and all(len(rw) == w_ for rw in a.px)
        cs["digest"] = a.digest()
        assert frame(cs["tick"], cs["face"], cs["mood"], cs["seed"], cs["hd"]).digest() == cs["digest"]
    for hd in (True, False):
        for f in (1, 2, 3, 4, 5, 6, 20, 100, 999, 0, -5, 5000):
            for sd in (0, 7):
                for md in ("", "fumble", "success", "partial", "fail"):
                    rest = frame(REST, f, md, sd, hd).digest()
                    assert all(frame(REST + k, f, md, sd, hd).digest() == rest for k in (1, 5, 17)), (f, sd, md)
                for k in range(CRIT_LOOP):
                    assert frame(REST + k, f, "crit", sd, hd).digest() == frame(
                        REST + k + 3 * CRIT_LOOP, f, "crit", sd, hd).digest(), (f, sd, "crit")
    if "--write" in sys.argv:
        vec.write_text(json.dumps({"cases": cases}, indent=1) + "\n", encoding="utf-8")
        print(f"wrote {len(cases)} cases -> {vec}")
    else:
        want = json.loads(vec.read_text(encoding="utf-8"))["cases"]
        assert len(want) == len(cases), "case list changed: run --write"
        for w_, g_ in zip(want, cases):
            assert w_ == g_, (w_, g_["digest"])
        print(f"{len(cases)} vectors match")
    print("loader_dice ok")
