"""Character Forge (game-ui-v2 §3.2): the YOUR HERO pedestal, cloak palette swap, the WORLD tile grid
and the parchment BEGIN card with its wax seal.  Pure renderers on pixfont.Canvas (mirror:
rust/src/ui/forge.rs); the Textual widgets live in screens.py.  Self-check: `python -m rpgtui.ui.forge`.
"""
from __future__ import annotations

import colorsys
import math
from collections import Counter

from . import hud, theme
from ..art.pixel_scene import fit
from .pixfont import INK, MUTED_INK, ORN, PARCH, RED_DK, SPINE, Canvas, hx, lerp
from .scene_view import load_background, world_name

PED, PED_LIP = hx("#4a3626"), hx("#6b4a2b")
EMBER_FRONT, EMBER_BACK = hx("#f2a541"), hx("#6b4a2b")
NOISE_A, NOISE_B = hx("#c9bfda"), hx("#2a2140")
CRATE, CRATE_BAND, CRATE_BG = hx("#8a5a2a"), hx("#c9a227"), hx("#2a1a10")
SEAL, SEAL_GLYPH = hx("#a3232f"), hx("#6e1520")
TEXT, MUTED, PANEL = (hx(theme.BASE[k]) for k in ("lb-text", "lb-muted", "lb-panel"))
HERO_W, HERO_BAND = 34, 12
EMBERS, RX, RY = 10, 9, 2
OWN, PACK = "__own__", "__pack__"
# educational-genre.md: the Educational tile (genre_lens: educational) + its three modes; art = the gentlest world
EDU, EDU_WORLD = "__edu__", "mystery"
EDU_MODES = (("puzzle-story", "Puzzle story — lateral thinking, many answers (teens + adults)"),
             ("kids", "Kids (8-12) — simple words, encouraging, mild peril"),
             ("classroom", "Classroom / training — scenarios + a LEARNING.md skills report"))
SWATCHES = [("own colours", None), ("crimson", "#c0392b"), ("azure", "#3a7bd5"), ("verdant", "#3b9a5a")]
SLOT_W, SLOT_H, TILE_W, TILE_H = 12, 5, 10, 3
SEAL_FRAMES, SEAL_HOLD = 6, 4


# --- cloak palette swap ----------------------------------------------------------
def _hsv(p):
    return colorsys.rgb_to_hsv(p[0] / 255, p[1] / 255, p[2] / 255)


def _vivid(p) -> bool:
    _, s, v = _hsv(p)
    return s >= .35 and v >= .2


def _hue_d(a: float, b: float) -> float:
    d = abs(a - b) % 1
    return min(d, 1 - d)


def cloak_hue(world: str, px: list[list], accent: str | None = None) -> float:
    """Hue to recolour: the accent_for colour's (or `accent`'s: a genre lens, genre-hero-reps.md) hue; if fewer than
    12 vivid pixels of the frame are within 0.06 of it, the centre of the most-populated of 12 hue buckets (ties ->
    lowest bucket)."""
    ah = _hsv(hx(accent or theme.accent_for(world)))[0]
    vivid = [p for row in px for p in row if p is not None and _vivid(p)]
    if sum(_hue_d(_hsv(p)[0], ah) <= .06 for p in vivid) >= 12 or not vivid:
        return ah
    c = Counter(int(_hsv(p)[0] * 12) % 12 for p in vivid)
    best = max(c.values())
    return (min(k for k, n in c.items() if n == best) + .5) / 12


def swap(px: list[list], hue: float, swatch: str | None) -> list[list]:
    """Vivid pixels within 0.06 of `hue` take the swatch's hue + saturation; value = pixel v * swatch v."""
    if swatch is None:
        return px
    sh, ss, sv = _hsv(hx(swatch))
    out = []
    for row in px:
        r = []
        for p in row:
            if p is not None and _vivid(p) and _hue_d(_hsv(p)[0], hue) <= .06:
                rgb = colorsys.hsv_to_rgb(sh, ss, _hsv(p)[2] * sv)
                p = tuple(math.floor(c * 255 + .5) for c in rgb)
            r.append(p)
        out.append(r)
    return out


# --- YOUR HERO -------------------------------------------------------------------
def hero(w: int, h: int, px: list[list], accent, frame: int, name: str, role_age: str, swatch: int,
         band: bool) -> Canvas:
    """Pedestal + embers + standing sprite (`px`, already palette-swapped) + name/role/cloak swatches.
    Wide: text block = bottom 5 rows. Band: scene = left 32 cols, text to the right."""
    cv = Canvas(w, h, PANEL)
    sw, sh = (min(w, 32), h) if band else (w, h - 5)
    if sh < 4 or sw < 18:
        return cv
    ph = 2 * sh
    g = [[PANEL] * sw for _ in range(ph)]
    n = len(px)                                    # sprite height (128 HD art 2; 64 / 32 before)
    s = 2 if sw >= 66 and ph >= 2 * n + 4 * 2 + 3 else 1
    ped_top = ph - 4 * s - 1
    cx = sw // 2
    spr = px if s == 1 else [[p for p in row for _ in (0, 1)] for row in px for _ in (0, 1)]
    if ped_top - len(spr) < 0:                     # no room even at 1x: every z-th px (picked, never averaged)
        z = -(-len(px) // ped_top)
        spr = [row[::z] for row in px[(len(px) - 1) % z::z]]
    hn = max(1, len(spr))                          # the halo follows the sprite as drawn (shrunk or doubled)
    hy = ped_top - hn // 2                         # soft accent halo behind the hero (alpha .16 at centre)
    for y in range(ph):
        for x in range(sw):
            d = math.hypot((x - cx) / max(1, 14 * hn // 32), (y - hy) / max(1, 18 * hn // 32))
            if d < 1:
                g[y][x] = lerp(PANEL, accent, .16 * (1 - d))
    a = .3 + .15 * math.sin(frame * 2 * math.pi / 32)
    embers = []
    for i in range(EMBERS):
        t = frame * .08 + i * 2 * math.pi / EMBERS
        embers.append((cx + round(RX * s * math.cos(t)), ped_top + s + round(RY * s * math.sin(t)), math.sin(t) > 0))

    def dot(x, y, c):
        if 0 <= x < sw and 0 <= y < ph:
            g[y][x] = c
    for x, y, front in embers:
        if not front:
            dot(x, y, EMBER_BACK)
    for y in range(3 * s):
        col = PED_LIP if y < s else (lerp(PED, accent, a) if y < 2 * s else PED)
        for x in range(cx - 8 * s, cx + 8 * s):
            dot(x, ped_top + y, col)
    sx, sy = cx - len(spr[0]) // 2, ped_top - len(spr)
    for y, row in enumerate(spr):
        for x, p in enumerate(row):
            if p is not None:
                dot(sx + x, sy + y, p)
    for x, y, front in embers:
        if front:
            dot(x, y, EMBER_FRONT)
    cv.pixels((w - sw) // 2 if not band else 0, 0, g)
    tx, ty, tw = (34, max(0, (h - 4) // 2), w - 35) if band else (1, h - 5, w - 2)
    if tw < 8:
        return cv
    cv.text(tx, ty, hud.wrap(name or "Your hero", tw, 1)[0], TEXT if name else MUTED,
            style="bold" if name else "italic")
    cv.text(tx, ty + 1, hud.wrap(role_age or "role · age", tw, 1)[0], MUTED, style="" if role_age else "italic")
    cv.text(tx, ty + 3, "cloak", MUTED)
    for i, (_, col) in enumerate(SWATCHES):
        x = tx + 6 + 4 * i
        rgb = accent if col is None else hx(col)
        if i == swatch:
            cv.text(x, ty + 3, "[", accent, style="bold")
            cv.text(x + 3, ty + 3, "]", accent, style="bold")
        cv.text(x + 1, ty + 3, "██", rgb)
    return cv


def swatch_at(w: int, h: int, band: bool, x: int, y: int) -> int | None:
    tx, ty = (34, max(0, (h - 4) // 2)) if band else (1, h - 5)
    k = (x - tx - 6) // 4
    return k if y == ty + 3 and x >= tx + 6 and 0 <= k < len(SWATCHES) else None


# --- WORLD tile grid --------------------------------------------------------------
_TILES: dict[str, list] = {}


def world_tile(world: str) -> list[list]:
    """The world's background (frame 0), centre-cropped to 10:6, shrunk to 10 cols x 3 rows by picking the centre
    px of each block (test-issues round 1: crisp, never averaged). Twin: rust hallart::world_tile."""
    if world not in _TILES:
        bg = load_background(world).frames[0][1]
        m = len(bg[0]) // 12
        w, h = len(bg[0]) - 2 * m, len(bg)
        _TILES[world] = [[bg[(2 * y + 1) * h // (4 * TILE_H)][m + (2 * x + 1) * w // (2 * TILE_W)]
                          for x in range(TILE_W)] for y in range(2 * TILE_H)]
    return _TILES[world]


def noise_tile(frame: int) -> list[list]:
    return [[NOISE_A if hud.fnv1a32(f"{frame},{x},{y}".encode()) & 1 else NOISE_B for x in range(TILE_W)]
            for y in range(2 * TILE_H)]


def crate_tile() -> list[list]:
    return [[(CRATE_BAND if y == 3 else CRATE) if 2 <= x <= 7 and 1 <= y <= 5 else CRATE_BG
             for x in range(TILE_W)] for y in range(2 * TILE_H)]


def tile_name(tid: str) -> str:
    return {OWN: "All genres", PACK: "From a world pack", EDU: "Educational"}.get(tid) or world_name(tid)


def grid_cols(w: int) -> int:
    return max(1, min(6, w // SLOT_W))


def grid_rows(h: int) -> int:
    return max(1, (h - 1) // SLOT_H)


def grid_scroll(sel: int, top: int, w: int, h: int) -> int:
    """First visible tile row, moved just enough to keep the selection in view."""
    r, n = sel // grid_cols(w), grid_rows(h)
    return r if r < top else (r - n + 1 if r >= top + n else top)


def grid(w: int, h: int, ids: list[str], sel: int, top: int, frame: int, accent) -> Canvas:
    cv = Canvas(w, h, PANEL)
    cols, rows = grid_cols(w), grid_rows(h)
    for i, tid in enumerate(ids):
        r = i // cols - top
        if not 0 <= r < rows:
            continue
        x, y = (i % cols) * SLOT_W, r * SLOT_H
        tile = noise_tile(frame) if tid == OWN else crate_tile() if tid == PACK else world_tile(EDU_WORLD if tid == EDU else tid)
        cv.pixels(x + 1, y + 1, tile)
        if i == sel:
            cv.text(x, y, "┏" + "━" * TILE_W + "┓", accent)
            for yy in range(1, TILE_H + 1):
                cv.text(x, y + yy, "┃", accent)
                cv.text(x + TILE_W + 1, y + yy, "┃", accent)
            cv.text(x, y + TILE_H + 1, "┗" + "━" * TILE_W + "┛", accent)
    ny = min(rows, (len(ids) + cols - 1) // cols - top) * SLOT_H
    name = tile_name(ids[sel]).upper()
    cv.text(max(0, (cols * SLOT_W - len(name)) // 2), ny, name, accent, style="bold")
    return cv


def tile_at(w: int, h: int, n: int, top: int, x: int, y: int) -> int | None:
    cols = grid_cols(w)
    c, r = x // SLOT_W, y // SLOT_H
    i = (r + top) * cols + c
    return i if c < cols and r < grid_rows(h) and i < n else None


# --- BEGIN card + wax seal ---------------------------------------------------------
def seal() -> list[list]:
    rows = ["..XXX..", ".XXXXX.", "XXXXXXX", "XXXXXXX", "XXXXXXX", ".XXXXX.", "..XXX.."]
    g = [[SEAL if c == "X" else None for c in r] for r in rows]
    # a 3x5 L (rust pixfont::seal_l): the 5x7 font glyph no longer fits the 7x7 seal
    for r, row in enumerate(("100", "100", "100", "100", "111")):
        for c, bit in enumerate(row):
            if bit == "1":
                g[1 + r][2 + c] = SEAL_GLYPH
    return g


def card_h(rows: list[tuple[str, str]]) -> int:
    return len(rows) + 6


def card(w: int, rows: list[tuple[str, str]], seal_k: int | None) -> Canvas:
    """Parchment summary: heading, key/value rows, hint, ornament. seal_k = frames since Begin (1..6
    falling 2 px/frame, >= 6 landed) or None. The seal lands at the top-right (cols w-9..w-3, px rows 2..8)."""
    h = card_h(rows)
    cv = Canvas(w, h, PARCH)
    for y in range(h):
        cv.cells[y][0] = [" ", None, SPINE, ""]
    cv.text(2, 1, "Ready to begin", RED_DK, style="bold")
    for i, (k, v) in enumerate(rows):
        cv.text(2, 3 + i, f"{k:<12}", MUTED_INK)
        cv.text(14, 3 + i, hud.wrap(v or "— asked during setup", max(1, w - 16), 1)[0], INK if v else MUTED_INK,
                style="bold" if v else "italic")
    cv.text(2, h - 2, hud.wrap("The Game Master will still ask a few questions to finish your hero.",
                                w - 4, 1)[0], MUTED_INK, style="italic")
    cv.text(max(2, (w - 5) // 2), h - 1, "~ ❦ ~", ORN)
    if seal_k:
        y = 2 - (SEAL_FRAMES - min(seal_k, SEAL_FRAMES)) * 2
        g = seal()
        g = ([[None] * 7] if y % 2 else []) + g
        g += [[None] * 7] * (len(g) % 2)
        y0 = y - (y % 2)
        cut = max(0, -y0)
        cv.pixels(w - 9, (y0 + cut) // 2, g[cut:])
    return cv


def demo() -> None:
    from .scene_view import load_scene
    for wid in ("wuxia", "action_fantasy", "horror"):
        px = load_scene(wid).anim("settings").frames[0].px
        hue = cloak_hue(wid, px)
        out = swap(px, hue, "#3a7bd5")
        changed = sum(a != b for r1, r2 in zip(px, out) for a, b in zip(r1, r2))
        assert swap(px, hue, None) is px and (changed >= 12 or wid == "horror"), (wid, changed)
        for band, (w, h) in ((False, (32, 34)), (True, (76, 10))):
            cv = hero(w, h, out, (200, 40, 50), 5, "Mara", "smuggler · 27", 2, band)
            t = cv.rich().plain.split("\n")
            assert len(t) == h and all(len(ln) == w for ln in t) and "Mara" in cv.rich().plain
            assert swatch_at(w, h, band, (34 if band else 1) + 6 + 4 * 2 + 1, ((h - 4) // 2 if band else h - 5) + 3) == 2
    ids = ["action_fantasy", "crime", "cyber_world", "detective", "horror", "mafia", "mystery", "regression",
           "romance", "wuxia", OWN, PACK]
    assert all(len(world_tile(i)) == 6 and len(world_tile(i)[0]) == 10 for i in ids[:10])
    assert grid_cols(82) == 6 and grid_cols(30) == 2 and grid_rows(11) == 2 and grid_rows(7) == 1
    assert grid_scroll(7, 0, 76, 7) == 1 and grid_scroll(0, 1, 76, 7) == 0
    g = grid(76, 11, ids, 10, 0, 3, (200, 40, 50))
    assert "ALL GENRES" in g.rich().plain and tile_at(76, 11, 12, 0, 13, 6) == 7
    assert "EDUCATIONAL" in grid(76, 11, ids[:10] + [EDU, OWN, PACK], 10, 0, 3, (200, 40, 50)).rich().plain
    assert tile_at(76, 7, 12, 1, 0, 0) == 6 and tile_at(76, 11, 12, 0, 75, 0) is None
    rows = [("World", "Wuxia"), ("Hero", "")]
    c = card(40, rows, None)
    assert c.h == card_h(rows) and "asked during setup" in c.rich().plain
    landed = card(40, rows, 6)
    assert landed.cells[2][40 - 9 + 3][1] == SEAL and landed.cells[1][40 - 9 + 3][2] == SEAL
    card(40, rows, 1)                                    # mostly above the card: clipped, no crash
    t = world_tile("wuxia")                              # crisp: every tile px is a px of the art, never a mean
    art = {p for r in load_background("wuxia").frames[0][1] for p in r}
    assert (len(t[0]), len(t)) == (TILE_W, 2 * TILE_H) and all(p in art for r in t for p in r)
    import json                                          # the New Game genre list: every lens + pantheon resolves
    from pathlib import Path
    from ..art import lpc_words
    gs = json.loads((Path(__file__).resolve().parent.parent / "data" / "genre_groups.json").read_text(encoding="utf-8"))
    es = [e for g in gs["groups"] for e in g["lenses"]]
    assert all(lpc_words.lens_of(e["text"]) == e["lens"] and e["world"] in hud.WORLDS for e in es), es
    assert {e["lens"] for e in es} | {"educational"} == set(lpc_words.lens_heroes()) and len(es) == 77 + 12
    print("forge ok — swap, hero wide/band, tiles, grid scroll/hit, card + seal, genre list")


if __name__ == "__main__":
    demo()
