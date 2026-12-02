"""Corner loader art: seed -> sprout -> tree -> wind -> withers -> seed (GM saving / long waits).
Spec: docs/features/corner-loader.md "HD redraw contract". LPC style, two native sizes drawn from their own
tables (HD 96x48 for Sixel, SB 24x12 for half-blocks; never a shrink of each other), LPAL indices only.
INTEGER MATH ONLY: rust/src/ui/loader_tree.rs ports this line for line (Python % == Rust rem_euclid; every
possibly-negative division goes via div()).

Cycle (12 fps, TREE_LOOP = 120 ticks = 10 s):
    0..13  seed falls (gravity)      14..17 squash + hop       18..25 sinks into the mound
   26..37  sprout pushes up, two seed leaves unfurl
   38..65  trunk thickens, branches reach out, foliage clumps swell (eased)
   58..77  calm sway
   78..    wind: streaks, the crown bends, clumps turn yellow -> brown, are torn off, leaves tumble away
  104..117 bare tree withers and sinks back into the soil      116..119 empty mound -> seam
`seed` picks the wind side, clump jitter, turn order and leaf/streak paths (never the timing).
"""
from __future__ import annotations

from ..art.loaderart import HH, HW, LP, SH, SW, Canvas, Lcg, T, div, icos, isin, ring

TREE_LOOP = 120

# phase starts (ticks)
LAND, SINK, SPROUT, GROW, CALM, WIND, WITHER, SUNK = 14, 18, 26, 38, 66, 78, 104, 118

OUT = LP["OUT"]
BK = [LP["BK0"], LP["BK1"], LP["BK2"], LP["SH"]]
LF = [LP["LF0"], LP["LF1"], LP["LF2"], LP["LF3"]]
YE = [LP["WI0"], LP["WI1"], LP["WI2"], LP["LE2"]]     # turned (yellow)
BR = [LP["WI1"], LP["WI2"], LP["LE2"], LP["LE3"]]     # late (brown)
SO = [LP["SO0"], LP["SO1"], LP["SO2"]]
GRASS = [LP["LF0"], LP["LF1"], LP["LF2"]]

SEED_KEY = {"O": OUT, "a": LP["BK0"], "b": LP["BK1"], "c": LP["BK2"], "h": LP["PA1"]}
LEAF_KEY = {"a": LP["LF0"], "b": LP["LF1"], "c": LP["LF2"]}


class Geo:
    """Per-size tables (HD / SB): all hand-set, one drawing path."""

    def __init__(self, **kw):
        self.__dict__.update(kw)


HD = Geo(
    w=HW, h=HH, gx=48, gy=40, mw=31, mh=7,         # trunk column, ground row, mound half-width / drop
    th=22, th0=12, bw=5, tw=3, bend_d=1700,         # full / sapling trunk height, base / top width, bend scale
    embed=2, seed=["..OOO..", ".OhabO.", "OhaabcO", "OaabbcO", "ObbbccO", "ObbcccO", ".OcccO.", "..OOO.."],
    squash=["..OOOOO..", ".OhaabbO.", "OaabbbbcO", "ObbbbcccO", ".OcccccO.", "..OOOOO.."],
    stem0=4, stem1=12, stw=2,                      # sprout stem height range, stem width
    half_l=(-3, -2, ["aa.", "aba", ".bb"]), half_r=(2, -2, [".bc", "bbc", "cc."]),
    open_l=(-6, -3, [".aa...", "aaabb.", ".abbbb", "...bbb"]),
    open_r=(2, -3, ["...bc.", "..bbcc", "bbbcc.", "bbc..."]),
    # foliage clumps back -> front: (cx, cy, r, grow start in p 0..256, branch root row on the trunk or -1)
    clumps=[(41, 10, 7, 60, 22), (56, 9, 7, 80, 21), (48, 14, 9, 15, -1), (36, 18, 7, 105, 27),
            (61, 17, 7, 125, 26), (41, 24, 5, 150, 31), (56, 23, 5, 165, 30)],
    lobes=[(-5, 4), (5, 5), (0, -6), (-6, -3), (6, -2)],   # lobe centre offsets in r/8 units, low ones first
    jit=2, bthick=2, twig=3, root=2,
    tufts=[(-24, 3), (-15, 2), (13, 2), (22, 3)],          # (dx from trunk, blade height)
    pebbles=[(-9, 5), (17, 4)],
    nleaf=5, nstreak=10, slen=(14, 16), sspeed=10, sy=(3, 30),
)

SB = Geo(
    w=SW, h=SH, gx=12, gy=9, mw=10, mh=1,
    th=6, th0=4, bw=2, tw=1, bend_d=1280,
    seed=[".OO.", "OhbO", "ObcO", ".OO."], embed=1,
    squash=[".OOO.", "OhbcO", ".OOO."],
    stem0=1, stem1=4, stw=1,
    half_l=(-1, 0, ["a"]), half_r=(1, 0, ["c"]),
    open_l=(-2, -1, ["aa", ".b"]), open_r=(1, -1, ["bc", "b."]),
    clumps=[(10, 2, 2, 60, 5), (14, 2, 2, 80, 5), (12, 3, 3, 15, -1), (9, 5, 2, 120, 6), (15, 5, 2, 140, 6)],
    lobes=[],
    jit=0, bthick=1, twig=0, root=1,
    tufts=[(-7, 1), (7, 1)],
    pebbles=[],
    nleaf=2, nstreak=6, slen=(5, 4), sspeed=4, sy=(1, 7),
)


def ease(t: int, n: int) -> int:
    """Smoothstep 0..256 for t in 0..n (cosine in/out)."""
    if t <= 0:
        return 0
    if t >= n:
        return 256
    return div(256 - icos(div(t * 32, n)), 2)


def ease_out(t: int, n: int) -> int:
    if t <= 0:
        return 0
    if t >= n:
        return 256
    return isin(div(t * 16, n))


def clamp(v: int, lo: int, hi: int) -> int:
    return lo if v < lo else hi if v > hi else v


def _mound(c: Canvas, g: Geo, wd: int, gust: int) -> None:
    """Soil mound with a grass lip, LPC ramp lit upper left, pebbles and grass tufts that lean in the wind."""
    m = Canvas(g.w, g.h)
    for x in range(g.gx - g.mw, g.gx + g.mw + 1):
        dx = x - g.gx
        top = g.gy + div(dx * dx * g.mh, g.mw * g.mw)
        for y in range(top, g.h):
            d = y - top
            if d == 0:
                col = GRASS[0] if dx < -div(g.mw, 3) else GRASS[1]
            elif d == 1 and (x % 3 != 0) == (g.w == HW):           # grass lip (HD: 2 of 3 cols)
                col = GRASS[2]                                    # grass lip, broken every third column
            elif dx * 2 + d * 3 < -g.mw and d <= 3:
                col = SO[0]
            elif dx * 2 > g.mw or y >= g.h - 1 - div(g.mh, 4):
                col = SO[2]
            else:
                col = SO[1]
            m.set(x, y, col)
    for dx, dy in g.pebbles:                                      # 3x2 pebbles: lit top-left, dark bottom-right
        x, y = g.gx + dx, g.gy + div(dx * dx * g.mh, g.mw * g.mw) + dy
        m.stamp(x, y, ["ab.", "bcc"], {"a": LP["G0"], "b": LP["G1"], "c": LP["G2"]})
    lean = div(gust * wd + 128 * wd, 256) if gust > 64 else 0
    for dx, ht in g.tufts:
        x0 = g.gx + dx
        top = g.gy + div(dx * dx * g.mh, g.mw * g.mw)
        for b in range(3 if g.w == HW else 1):                    # blades: left lit, short outer blades
            bx = x0 + b * 2 - (2 if g.w == HW else 0)
            bh = ht - (1 if b != 1 and g.w == HW else 0)
            for k in range(1, bh + 1):
                sway = lean if k == bh and bh > 1 else 0
                m.set(bx + sway + (0 if k < bh or b == 1 else b - 1), top - k, GRASS[0] if b == 0 else GRASS[1])
            if g.w == HW:
                m.set(bx + 1, top - 1, GRASS[2])                  # 2-px blade base
    o = Canvas(g.w, g.h)
    ring(m, o, OUT)
    c.over(o)
    c.over(m)


def _rows(c: Canvas, lay: Canvas, g: Geo, below: int) -> None:
    """Composite the plant layer (rows < below) with a 1px OUT outline (4-neighbour)."""
    o = Canvas(g.w, g.h)
    ring(lay, o, OUT)
    for y in range(below):
        for x in range(g.w):
            v = lay.px[y][x]
            if v != T:
                c.set(x, y, v)
            elif o.px[y][x] != T and y < g.gy:
                c.set(x, y, OUT)


def tree(tick: int, seed: int = 0, hd: bool = True) -> Canvas:
    g = HD if hd else SB
    t = tick % TREE_LOOP
    ncl = len(g.clumps)
    rng = Lcg(seed * 7919 + 17)
    wd = 1 if rng.below(2) == 0 else -1
    jx = [rng.below(2 * g.jit + 1) - g.jit if g.jit else 0 for _ in range(ncl)]
    order = list(range(ncl))                                      # turn / strip order (Fisher-Yates)
    for i in range(ncl - 1, 0, -1):
        j = rng.below(i + 1)
        order[i], order[j] = order[j], order[i]
    rank = [0] * ncl
    for i in range(ncl):
        rank[order[i]] = i

    # wind: gust 0..256 and the bend (x256 at the top of the bend lever)
    gust = 0
    if WIND <= t < WITHER + 4:
        gust = ease(t - WIND, 8) if t < WITHER - 2 else 256 - ease(t - (WITHER - 2), 6)
    bend = div(isin(t * 3) * 64 * ease(t - (CALM - 8), 8), 65536)
    bend = bend + div(gust * (288 + div(isin(t * 9) * 80, 256)), 256) * wd

    c = Canvas(g.w, g.h)
    if WIND - 4 <= t < SUNK and hd:                              # HD: behind the tree
        _streaks(c, g, t, wd, seed)
    _mound(c, g, wd, gust)

    if t < SPROUT:                                                # the seed
        spr, sx = g.seed, g.gx - div(len(g.seed[0]) - 1, 2)
        land = g.gy - len(g.seed) + g.embed
        if t < LAND:
            sy = -len(spr) + div((land + len(spr)) * t * t, (LAND - 1) * (LAND - 1))
        elif t == LAND:
            spr, sx = g.squash, g.gx - div(len(g.squash[0]) - 1, 2)
            sy = g.gy - len(spr) + g.embed
        elif t < SINK:
            sy = land - (div(len(spr), 3) + 1, div(len(spr), 3), 1)[t - LAND - 1]
        else:
            sy = land + div((t - SINK) * (len(spr) - 1), SPROUT - SINK - 1)
        lay = Canvas(g.w, g.h)
        lay.stamp(sx, sy, spr, SEED_KEY)
        for y in range(g.gy, g.h):                                # the mound hides what has sunk
            for x in range(g.w):
                lay.px[y][x] = T
        for y in range(g.gy):
            for x in range(g.w):
                if lay.px[y][x] != T:
                    c.px[y][x] = lay.px[y][x]
        return c

    lay = Canvas(g.w, g.h)
    if t < GROW:                                                  # sprout
        s = g.stem0 + div(ease_out(t - SPROUT, 7) * (g.stem1 - g.stem0), 256)
        top = g.gy - s
        for y in range(top, g.gy + 1):
            for i in range(g.stw):
                lay.set(g.gx + i, y, LF[1 + i])
        if t >= SPROUT + 8:
            _leafpair(lay, g, top, True)
        elif t >= SPROUT + 5:
            _leafpair(lay, g, top, False)
        _shear(lay, g, bend)
        _rows(c, lay, g, g.gy + 1)
        return c

    # ---- the tree: growth p, wither, sink ----
    p = ease(t - GROW, CALM - GROW - 2)
    wth = ease(t - WITHER, SUNK - WITHER - 6)                     # 0..256 wither (branches, colour)
    sink = div(ease(t - WITHER - 2, SUNK - WITHER - 4) * (g.th + 3), 256)
    dk = 1 if wth > 96 else 0
    th = g.th0 + div(p * (g.th - g.th0), 256)
    ttop = g.gy - th
    sapling = p < 40
    for y in range(ttop, g.gy + 1):                               # trunk: tapers, lit left, bark grooves
        if sapling:
            for i in range(g.stw):
                lay.set(g.gx + i, y, LF[1 + i])
            continue
        w = g.tw + div((g.bw - g.tw) * (y - ttop), th)
        x0 = g.gx - div(w - 1, 2)
        for i in range(w):
            if w == 1:
                s = 1
            elif i == 0:
                s = 0
            elif i >= w - 1 - (1 if w >= 5 else 0):
                s = 2
            else:
                s = 1
            if 0 < i < w - 1 and w >= 4 and (y + i * 5) % 7 < 2:
                s = 2                                             # 2-px groove
            lay.set(x0 + i, y, BK[s + dk])
    if not sapling and p >= 150 and wth < 200:                    # root flare
        w = g.bw
        x0 = g.gx - div(w - 1, 2)
        for k in range(1, g.root + 1):
            lay.set(x0 - k, g.gy, BK[dk])
            lay.set(x0 + w - 1 + k, g.gy, BK[2 + dk])
        if g.root > 1:
            lay.set(x0 - 1, g.gy - 1, BK[dk])
            lay.set(x0 + w, g.gy - 1, BK[2 + dk])

    # branches to every clump (grow a little ahead of it, retract while withering), twigs at the tips
    tips = []
    for k in range(ncl):
        cx, cy, r, st, by = g.clumps[k]
        e = clamp(div((p - st + 50) * 256, 90), 0, 256)
        e = div(e * (256 - wth), 256)
        cy = g.gy - div((g.gy - cy) * th, g.th)                   # the crown scales with the trunk
        by = by if by < 0 else g.gy - div((g.gy - by) * th, g.th)
        tx = g.gx + div((cx + jx[k] - g.gx) * e, 256)
        ty = cy if by < 0 else by + div((cy - by) * e, 256)
        tips.append((tx, ty))
        if by < 0 or e <= 0 or sapling:
            continue
        for i in range(g.bthick):
            lay.line(g.gx, by + i, tx, ty + i, BK[(1 if i == 0 else 2) + dk] if g.bthick > 1 else BK[1 + dk])
        if g.twig and e >= 200:
            lay.line(tx, ty, tx - g.twig + 1, ty - g.twig, BK[1 + dk])
            lay.line(tx + 1, ty, tx + g.twig, ty - g.twig + 1, BK[1 + dk])
    if p <= 30:                                                   # seed leaves until the crown buds
        _leafpair(lay, g, ttop, True)

    _crown(lay, g, t, p, tips, rank)
    _shear(lay, g, bend)
    if sink:                                                      # sinking: shift down, clip at ground
        for y in range(g.h - 1, -1, -1):
            for x in range(g.w):
                lay.px[y][x] = lay.px[y - sink][x] if y - sink >= 0 else T
    _rows(c, lay, g, g.gy + 1)
    if WIND + 8 <= t < SUNK:
        _leaves(c, g, t, wd, seed, rank, jx)
    if WIND - 4 <= t < SUNK and not hd:                          # SB: in front, so the crown never chops them
        _streaks(c, g, t, wd, seed)
    return c


def _leafpair(lay: Canvas, g: Geo, top: int, big: bool) -> None:
    """Two seed leaves at the stem top, lit upper-left; big = unfurled."""
    for dx, dy, rows in ((g.open_l, g.open_r) if big else (g.half_l, g.half_r)):
        lay.stamp(g.gx + dx, top + dy, rows, LEAF_KEY)
    if big and g.w == HW:
        lay.set(g.gx, top - 1, LF[0])
        lay.set(g.gx + 1, top - 1, LF[1])


def _shear(lay: Canvas, g: Geo, bend: int) -> None:
    """Bend the plant: row y shifts by bend * (gy - y) / bend_d px (the base stays put)."""
    for y in range(g.gy):
        o = div(bend * (g.gy - y) + div(g.bend_d, 2), g.bend_d)
        if o == 0:
            continue
        row = lay.px[y]
        lay.px[y] = [row[x - o] if 0 <= x - o < g.w else T for x in range(g.w)]


def _crown(lay: Canvas, g: Geo, t: int, p: int, tips: list[tuple], rank: list[int]) -> None:
    """LPC foliage: each clump = a disc + lobes; every lobe lit from its own upper left, a dark line under the
    lobes in front, lit rims where a clump overlaps one behind, 2-px leaf dabs inside."""
    ncl = len(g.clumps)
    nl = len(g.lobes) + 1
    own = [[-1] * g.w for _ in range(g.h)]
    geo = []                                                      # per (k, lobe): (cx, cy, r)
    for k in range(ncl):
        cx, cy, r, st, by = g.clumps[k]
        q = clamp(div((p - st) * 256, 90), 0, 256)
        ts = WIND + 10 + rank[k] * 2                              # torn off over 4 ticks from here
        if t >= ts:
            q = div(q * clamp(256 - (t - ts) * 64, 0, 256), 256)
        rr = div(q * r + 128, 256)
        if q > 0 and rr < 1:
            rr = 1
        x0, y0 = tips[k]                                          # the clump sits on its branch tip
        for j in range(nl):
            if j == 0:
                lx, ly, lr = x0, y0, rr
            else:
                ox, oy = g.lobes[j - 1]
                lx, ly, lr = x0 + div(ox * rr, 8), y0 + div(oy * rr, 8), div(rr * 5 + 4, 9)
            geo.append((lx, ly, lr))
            if rr < 1 or lr < 1:
                continue
            lim = lr * lr + lr
            for y in range(ly - lr, ly + lr + 1):
                for x in range(lx - lr, lx + lr + 1):
                    if (x - lx) * (x - lx) + (y - ly) * (y - ly) <= lim and 0 <= y < g.h and 0 <= x < g.w:
                        own[y][x] = k * nl + j
    for y in range(g.h):
        for x in range(g.w):
            o = own[y][x]
            if o < 0:
                continue
            k = div(o, nl)
            lx, ly, lr = geo[o]
            v = div((x - lx + y - ly) * 16, lr)
            if v <= -14 and y < ly:
                s = 0
            elif v <= 3:
                s = 1
            elif v <= 15:
                s = 2
            else:
                s = 3
            if g.w == HW and 1 <= s <= 2 and lr >= 4 and y % 3 == 0 and (x + y * 2 + k) % 7 < 2:
                s = s - 1                                         # 2-px leaf dab
            above = own[y - 1][x] if y > 0 else -1
            below = own[y + 1][x] if y + 1 < g.h else -1
            if above > o and div(above, nl) >= k:
                s = 3 if s >= 1 else 2                            # shadow under a lobe / clump in front
            elif 0 <= above and div(above, nl) < k:
                s = 0 if s <= 2 else 1                            # lit rim over a clump behind
            elif below < 0 and s < 2:
                s = 2
            tt = t - (WIND + 4 + rank[k] * 2)
            lay.set(x, y, LF[s] if tt < 0 else YE[s] if tt < 6 else BR[s])


def _streaks(c: Canvas, g: Geo, t: int, wd: int, seed: int) -> None:
    """Wind: streaks with a bright head WN0, body WN1, tail WN2 and a 1-px step; the head curls up."""
    rng = Lcg(seed * 31 + 5)
    for i in range(g.nstreak):
        t0 = WIND - 4 + i * 3 + rng.below(3)
        y = g.sy[0] + rng.below(g.sy[1])
        ln = g.slen[0] + rng.below(g.slen[1])
        dt = t - t0
        if dt < 0:
            continue
        hx = (-1 if wd > 0 else g.w) + wd * g.sspeed * dt
        if sum(1 for j in range(ln) if 0 <= hx - wd * j < g.w) < 3:
            continue                                              # never a lone tail pixel at the edge
        for j in range(ln):
            yy = y - (1 if j < div(ln, 2) and g.w == HW else 0)
            col = LP["WN0"] if j < div(ln, 4) else LP["WN1"] if j < div(ln * 3, 4) else LP["WN2"]
            c.set(hx - wd * j, yy, col)
            if j == div(ln, 2) and g.w == HW:
                c.set(hx - wd * j, y - 1, col)                    # the step stays 4-connected
        if g.w == HW and i % 2 == 0:                              # curl at the head
            c.set(hx + wd, y - 1, LP["WN0"])
            c.set(hx + wd, y - 2, LP["WN0"])
            c.set(hx + wd, y - 3, LP["WN1"])
            c.set(hx, y - 3, LP["WN1"])


LEAF_HD = [["ab", ".c"], ["abc"], ["a.", "bc"], ["ab", "bc"]]     # tumble frames
LEAF_SB = [["ab"], ["a", "c"]]


def _leaves(c: Canvas, g: Geo, t: int, wd: int, seed: int, rank: list[int], jx: list[int]) -> None:
    """Torn leaves: nleaf per clump at its strip time, tumbling downwind with a flutter, hidden by the mound."""
    rng = Lcg(seed * 131 + 9)
    lay = Canvas(g.w, g.h)
    frames = LEAF_HD if g.w == HW else LEAF_SB
    for k in range(len(g.clumps)):
        cx, cy, r, st, by = g.clumps[k]
        for n in range(g.nleaf):
            t0 = WIND + 10 + rank[k] * 2 + div(n, 2)
            x0 = cx + jx[k] + rng.below(2 * r + 1) - r
            y0 = cy + rng.below(r + 1) - div(r, 2)
            ph = rng.below(4)
            sp = 3 + rng.below(3) if g.w == HW else 1 + rng.below(2)
            dt = t - t0
            if dt < 0:
                continue
            x = x0 + wd * (sp * dt + div(dt * dt, 4) + 1)               # the gust carries them faster
            y = y0 + div(dt * (2 + ph % 2), 2) + div(isin(dt * 8 + ph * 16) * (3 if g.w == HW else 1), 256)
            fr = frames[(dt + ph) % len(frames)]
            if not 0 <= x <= g.w - len(fr[0]):
                continue                                          # never half a leaf at the edge
            ramp = YE if (n + k) % 3 else BR
            lay.stamp(x, y, fr, {"a": ramp[0], "b": ramp[1], "c": ramp[2]})
    for y in range(g.gy, g.h):                                    # leaves pass behind the mound edge only above
        for x in range(g.w):
            if c.px[y][x] != T:
                lay.px[y][x] = T
    c.over(lay)                                                   # particles: no outline (LPC), so no dark holes


# ---- parity vectors ----
VEC_TICKS = [0, 6, 13, 14, 16, 22, 30, 36, 44, 56, 70, 82, 90, 98, 108, 115, 119]


def _cases() -> list[dict]:
    out = []
    for hd in (True, False):
        for seed in (0, 7):
            for tk in VEC_TICKS:
                out.append({"fn": "tree", "tick": tk, "seed": seed, "face": None, "mood": "", "hd": hd,
                            "digest": tree(tk, seed, hd).digest()})
    return out


if __name__ == "__main__":
    import json
    import pathlib
    import sys

    path = pathlib.Path(__file__).parent.with_name("data") / "loader_tree_vectors.json"
    for hd in (True, False):
        for sd in (0, 7):
            f = tree(0, sd, hd)
            assert (f.w, f.h) == ((HW, HH) if hd else (SW, SH))
            assert tree(TREE_LOOP, sd, hd).digest() == f.digest(), "loop seam"
            assert tree(TREE_LOOP - 1, sd, hd).digest() == tree(-1, sd, hd).digest()
            assert all(v == T or 0 <= v < len(LP) for row in tree(50, sd, hd).px for v in row), "LPAL only"
    cases = _cases()
    if "--write" in sys.argv:
        path.write_text(json.dumps({"cases": cases}, indent=1) + "\n", encoding="utf-8")
        print(f"wrote {len(cases)} cases -> {path}")
    else:
        want = json.loads(path.read_text(encoding="utf-8"))["cases"]
        assert [(w["tick"], w["seed"], w["hd"], w["digest"]) for w in want] == \
               [(g["tick"], g["seed"], g["hd"], g["digest"]) for g in cases], "vector digest mismatch"
    print(f"loader_tree ok ({len(cases)} cases, loop {TREE_LOOP})")
