"""Scene view (docs/features/lpc-ui.md §5): `m` swaps STORY for the place at 1x and every present character at
1x (LPC, else the kit figure), acting out the scene. Twin of rust/src/ui/sceneview.rs (same pixels: data vectors).

compose() is pure: backdrop art + figure frames -> a vw x vh px grid (one px = one half-block). The camera keeps
the art's centre and its floor line `floor` (art rows) on view row vh - MARGIN, where every figure's feet stand.
Art px per view px = A / ART (A = art px per band px: 4 for the 384x192 art = 1:1, less for older art = nearest
copies, never averaged). Outside the art: INK.

Self-check: `python -m rpgtui.ui.sceneview` (`--write` regenerates data/sceneview_vectors.json).
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

INK = (11, 13, 28)
ART = 4                 # art px per band px of the 384x192 art (stage.ART)
PITCH = 40              # px between figure centres: an LPC body is ~32 px wide
MARGIN = 3              # view rows below the feet
STEP = 2                # ticks per action frame (12 fps -> 6 frames/s)
BOB = (48, 10, 13)      # idle breathing, as on the band: figure i uses its low pose while (f + 13 i) % 48 < 10
VECTORS = Path(__file__).resolve().parent.parent / "data" / "sceneview_vectors.json"


def fits(vw: int) -> int:
    """How many figures a view vw px wide holds side by side (at least 1)."""
    return max(1, (vw - PITCH) // PITCH + 1)


def slots(n: int, vw: int) -> list[int]:
    """View-x centres of n figures, centred, PITCH apart (cast order: hero first, on the left)."""
    x0 = vw // 2 - (n - 1) * PITCH // 2
    return [x0 + i * PITCH for i in range(n)]


def feet(rows) -> int:
    """Last row holding an opaque px (the figure's feet); -1 = empty."""
    return max((y for y, r in enumerate(rows) if any(r)), default=-1)


def pose(frames, i: int, tick: int):
    """frames = (stand, low) for idle breathing, or an action row's frames (3+ / any length != 2)."""
    if len(frames) == 2:
        return frames[1] if (tick + BOB[2] * i) % BOB[0] < BOB[1] else frames[0]
    return frames[(tick // STEP + 3 * i) % len(frames)]


def compose(src, floor: int, figs, vw: int, vh: int, tick: int = 0, fy: int | None = None, look=None, step: int = 1):
    """src = art rows of (r, g, b); figs = per cast member (hero first) a tuple of 64-wide frames (see pose()).
    fy = the view row of the floor line and every figure's feet (default vh - MARGIN; the band puts it below its
    bottom edge so the 1x figures show head to waist, lpc-everywhere.md); look(ax, ay, p) -> p recolours an art px
    (the band's time of day / night lights / storm flash). step = keep only every step-th row / column (what
    compose_fit picks), computed directly. -> (grid of the kept px of the vh x vw view, [view-x centres])."""
    ah, aw = len(src), len(src[0])
    a = max(1, aw // 96)
    fy = vh - MARGIN if fy is None else fy
    grid = []
    for y in range(0, vh, step):
        ay = min(ah - 1, max(0, floor + (y - fy) * a // ART))
        row = []
        for x in range(0, vw, step):
            ax = aw // 2 + (x - vw // 2) * a // ART
            row.append((look(ax, ay, src[ay][ax]) if look else src[ay][ax]) if 0 <= ax < aw else INK)
        grid.append(row)
    n = min(len(figs), fits(vw))
    xs = slots(n, vw)
    for i in list(range(1, n)) + [0][:n]:            # NPCs, then the hero on top
        px = pose(figs[i], i, tick)
        x0, y0 = xs[i] - len(px[0]) // 2, fy - feet(px)
        for y in range((-y0) % step, len(px), step):
            if 0 <= y0 + y < vh:
                out = grid[(y0 + y) // step]
                for x in range((-x0) % step, len(px[y]), step):
                    p = px[y][x]
                    if p and 0 <= x0 + x < vw:
                        out[(x0 + x) // step] = p
    return grid, xs


FIG_H = 55              # view px a whole figure needs above its margin: 1 headroom row + the tallest LPC body (54, the
                        # wuxia topknot; was 54, raised 1 px with the owner's OK 2026-12-01)
TALL = FIG_H - 1        # the tallest body drawn 1:1; taller (npckit / imported art, ~2x an LPC body) is picked down


def fit_fig(rows):
    """A figure taller than TALL px (npckit fallback / imported art) at the standard figure height: every k-th px
    (k whole, the feet row kept; picked, never averaged). Others pass through."""
    ys = [y for y, r in enumerate(rows) if any(r)]
    if not ys or ys[-1] - ys[0] < TALL:
        return rows
    k = -(-(ys[-1] - ys[0] + 1) // TALL)
    return [list(r[::k]) for r in rows[ys[-1] % k::k]]


def zoom(vh: int, margin: int = MARGIN) -> int:
    """Art px per view px so a whole figure (head to feet) fits a view vh px high: 1, else the next whole number
    (test-issues round 1: full figures; pixels are picked, never averaged)."""
    return max(1, -(-(FIG_H + margin) // max(1, vh)))


def compose_fit(src, floor: int, figs, vw: int, vh: int, tick: int = 0, margin: int = MARGIN, look=None):
    """compose() framed so every figure shows head to feet: a vw*z x vh*z view (feet `margin` rows above its
    bottom), then every z-th px (top-left of each z x z block, never averaged). -> (grid, view-x centres, z)."""
    z = zoom(vh, margin)
    # display-fixes.md (slow): only the picked px are composed (was the whole z*z-times bigger view, then picked)
    g, xs = compose(src, floor, figs, vw * z, vh * z, tick, vh * z - margin, look, z)
    if z > 1:
        g = [row[:vw] for row in g[:vh]]
    return g, [x // z for x in xs], z


def frames_of(fig):
    """A cast figure's frames: an LPC figure acts its scene row out (walk = idle breathing); a kit / imported
    figure breathes (its own low pose, else the same frame), picked to the standard height (fit_fig)."""
    from ..art import lpc_words
    if not hasattr(fig, "spec"):
        return (fit_fig(fig), fit_fig(getattr(fig, "down", None) or fig))
    if getattr(fig, "row", "walk") not in ("walk", "idle"):
        acts = lpc_words.action(fig)
        if len(acts) > 2:
            return acts
    return (fig, getattr(fig, "down", None) or fig)


# lpc-look.md: an imported background is a framed painting, never the band behind LPC figures.
FRAME = ((70, 48, 20), (201, 162, 39), (240, 206, 96), (201, 162, 39), (70, 48, 20))   # outer..inner rails (px)
WALL = (24, 20, 34)


def painting(art, vw: int, vh: int):
    """art = rows of (r, g, b) | None (the picture at 1x: never scaled; cut to its centre when the view is smaller)
    -> a vh x vw grid: a gold frame of len(FRAME) px rails around the picture, centred on a WALL background."""
    f = len(FRAME)
    aw, ah = min(len(art[0]), max(0, vw - 2 * f)), min(len(art), max(0, vh - 2 * f))
    ax, ay = (len(art[0]) - aw) // 2, (len(art) - ah) // 2
    x0, y0 = (vw - aw) // 2 - f, (vh - ah) // 2 - f
    grid = [[WALL] * vw for _ in range(vh)]
    for y in range(ah + 2 * f):
        for x in range(aw + 2 * f):
            d = min(x, y, aw + 2 * f - 1 - x, ah + 2 * f - 1 - y)      # rail index from the outside in
            p = FRAME[d] if d < f else (art[ay + y - f][ax + x - f] or WALL)
            if 0 <= x0 + x < vw and 0 <= y0 + y < vh:
                grid[y0 + y][x0 + x] = p
    return grid


def digest(grid) -> str:
    s = "/".join(",".join("%02x%02x%02x" % p for p in row) for row in grid)
    return hashlib.sha256(s.encode()).hexdigest()[:16]


def _fixture():
    """Synthetic art + figures (the Rust test builds the same): a 384x192 gradient room, floor row 150, and
    three figures: two breathing 64x96 blocks of different heights and a 3-frame actor."""
    src = [[((x * 7) % 256, (y * 5) % 256, (x + y) % 256) for x in range(384)] for y in range(192)]

    def block(w, h, c, shift=0):
        return tuple([[c if 32 - w // 2 + shift <= x < 32 + w // 2 + shift and y >= 95 - h else None
                       for x in range(64)] for y in range(96)])
    hero = (block(20, 40, (250, 10, 10)), block(20, 39, (250, 10, 10)))
    npc = (block(28, 50, (10, 250, 10)), block(28, 49, (10, 250, 10)))
    actor = tuple(block(16, 44, (10, 10, 250), s) for s in (-4, 0, 4))
    return src, (hero, npc, actor)


CASES = [(84, 60, 0), (84, 60, 20), (120, 44, 11), (40, 30, 3), (200, 80, 47)]
BAND_CASES = [(96, 26, 5, 52), (60, 18, 30, 52)]      # (vw, vh, tick, fy): a window with the feet below it


def demo(write: bool = False) -> None:
    src, figs = _fixture()
    got = []
    for vw, vh, t in CASES:
        g, xs = compose(src, 150, figs, vw, vh, t)
        assert len(g) == vh and len(g[0]) == vw and len(xs) == min(3, fits(vw))
        got.append({"vw": vw, "vh": vh, "tick": t, "xs": xs, "digest": digest(g)})
    for vw, vh, t, fy in BAND_CASES:                    # fy below the view + a look (every art px darkened by half)
        g, xs = compose(src, 150, figs, vw, vh, t, fy, lambda ax, ay, p: tuple(c // 2 for c in p))
        got.append({"vw": vw, "vh": vh, "tick": t, "fy": fy, "xs": xs, "digest": digest(g)})
    assert fits(40) == 1 and fits(80) == 2 and fits(120) == 3 and slots(3, 120) == [20, 60, 100]
    g, _ = compose(src, 150, figs, 84, 60, 0)
    assert g[0][0] == src[150 - 57][192 - 42]              # camera: centre column + floor on row vh - MARGIN
    # lpc-look.md: the framed painting (1x art, cut to the centre when the view is smaller, never scaled)
    art = [[None if (x + y) % 7 == 0 else ((x * 9) % 256, (y * 11) % 256, 90) for x in range(96)] for y in range(48)]
    pg = [digest(painting(art, vw, vh)) for vw, vh in ((120, 60), (100, 50), (60, 30))]
    big = painting(art, 120, 60)
    assert big[1][7] == FRAME[0] and big[6][13] == art[0][1] and big[0][0] == WALL and big[6][12] == WALL
    assert painting(art, 60, 30)[5][5] == art[(48 - 20) // 2][(96 - 50) // 2]      # cut to the centre, 1x
    if write:
        VECTORS.write_text(json.dumps({"cases": got, "painting": pg}, indent=1), encoding="utf-8")
    else:
        want = json.loads(VECTORS.read_text(encoding="utf-8"))
        assert want["cases"] == got, "sceneview vectors changed: run with --write if intended (and re-run the Rust test)"
        assert want.get("painting") == pg, "painting vectors changed: run with --write if intended"
    print("sceneview ok —", len(got), "cases + painting")


if __name__ == "__main__":
    demo("--write" in sys.argv)
