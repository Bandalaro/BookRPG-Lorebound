"""Inventory view art: the bag, the item-kind icons, the equip-slot glyphs and the skill-tree medallions.
Spec: docs/features/inventory-and-skill-tree.md ("Views"). HD art 2 (2026-11-20): everything at 2x.

INTEGER MATH ONLY; rust/src/items/bagart.rs ports this line for line (pixel parity via Canvas.digest + the vectors
in data/bagart_vectors.json). Built on loaderart (Canvas, palette, isin, div); the extra colours below are
appended AFTER loaderart's palette (index = len(loaderart.PAL) + i), same order in Rust. Use bagart.PAL /
bagart.rgb to colour these canvases, not loaderart's. The palette is unchanged by the HD redraw (pixelate.py
uses it as its fixed art palette).

bag(style, tick)       96x64 px; idle loop, bag(s, t) == bag(s, t + BAG_LOOP). Half-block view: loaderart.shrink
                       k=2 -> 48 cols x 16 rows (the old slot size).
                       "sling": cross-body leather sling, strap arcing up off the top, zip + pocket, tan stitching;
                       the strap sways and the zip pull swings. "messenger": olive canvas flap bag with a leather
                       strap and brass buckle; the flap breathes 2px and the buckle glints.
bag_open(style, tick)  the opening one-shot, OPEN_TICKS long: the flap lifts (sling: the zip runs open), the
                       contents (scroll, sword hilt, a stoppered draught) peek out with a sparkle, then it settles:
                       bag_open(s, t) == bag(s, 0) for t >= OPEN_TICKS, so the idle loop takes over seamlessly.
style_for(text)        world id or genre text -> "sling" | "messenger".
icon(kind)             16x16 item icon: KINDS + WEAPON_KINDS (+ ALIASES); unknown -> "misc".
slot_glyph(slot)       16x16 dim silhouette for an empty equip slot (SLOTS, from the slot's icon); unknown ->
                       "accessory".
skill_icon(kind, locked)  32x32 skill-tree medallion (SKILL_KINDS; unknown -> "skill"): gold rim, a disc in the
                       kind's colour, a 16x16 emblem; locked = greyed.
"""
from __future__ import annotations

from ..art import loaderart
from ..art.loaderart import Canvas, T, div, isin

BW, BH = 96, 64          # bag canvas (pixels)
IW, IH = 16, 16          # icon / glyph canvas
SKW = 32                 # skill medallion canvas (square)
BAG_LOOP = 48            # idle loop, ticks at loaderart.FPS (4 s)
OPEN_TICKS = 10          # opening one-shot length

_X = [
    ("LEH", "#c8743e"),                                                                  # leather highlight
    ("CV0", "#c9c08a"), ("CV1", "#9a9460"), ("CV2", "#6c6a40"), ("CV3", "#434228"),     # olive canvas
    ("SL0", "#eef2f8"), ("SL1", "#b4bccc"), ("SL2", "#7a849a"), ("SL3", "#4a5266"),     # steel
    ("PO0", "#a8f4ff"), ("PO1", "#3cc0e0"), ("PO2", "#1f6e9c"),                          # draught flask / glass
    ("GM0", "#ffb8f0"), ("GM1", "#c84cc8"), ("GM2", "#6e1e80"),                          # gem
]
PAL = loaderart.PAL + [c for _, c in _X]
P = dict(loaderart.P)
for _i, (_n, _) in enumerate(_X):
    P[_n] = len(loaderart.PAL) + _i

KINDS = ["weapon", "armor", "shield", "tool", "consumable", "trinket", "key", "misc", "outfit"]
WEAPON_KINDS = ["sword", "blade", "spear", "bow", "gun", "staff", "tool"]
ALIASES = {"dress": "outfit", "clothes": "outfit", "clothing": "outfit", "garment": "outfit",
           "dagger": "blade", "knife": "blade", "pistol": "gun", "rifle": "gun", "polearm": "spear",
           "wand": "staff", "crossbow": "bow", "helm": "helmet"}
SLOTS = ["main-hand", "off-hand", "both-hands", "body", "head", "accessory", "armor", "outfit"]
SLOT_ICON = {"main-hand": "sword", "off-hand": "shield", "both-hands": "bow", "body": "outfit", "head": "helmet",
             "accessory": "trinket", "armor": "armor", "outfit": "outfit"}
SKILL_KINDS = ["skill", "ability", "specialization", "attribute"]
MESSENGER_WORDS = ["cyber", "crime", "detective", "mafia", "romance", "mystery", "noir", "modern", "spy",
                   "school", "urban", "thriller", "office"]


def rgb(i: int) -> tuple[int, int, int]:
    h = PAL[i]
    return int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)


def style_for(text: str) -> str:
    low = text.lower()
    for w in MESSENGER_WORDS:
        if w in low:
            return "messenger"
    return "sling"


# ---- drawing helpers -------------------------------------------------------------------------------------

def _ring(src: Canvas, dst: Canvas, col: int) -> None:
    """Paint col on every pixel transparent in src, 4-adjacent to an opaque src pixel (src == dst ok)."""
    hit = []
    for y in range(src.h):
        for x in range(src.w):
            if src.get(x, y) == T and (src.get(x - 1, y) != T or src.get(x + 1, y) != T
                                       or src.get(x, y - 1) != T or src.get(x, y + 1) != T):
                hit.append((x, y))
    for x, y in hit:
        dst.set(x, y, col)


def _over(dst: Canvas, src: Canvas) -> None:
    for y in range(src.h):
        for x in range(src.w):
            if src.get(x, y) != T:
                dst.set(x, y, src.get(x, y))


def _part(dst: Canvas, m: Canvas, ramp: list[int]) -> None:
    """Shade mask m (any opaque pixel = inside) with ramp [light, mid, dark, darkest]: a light rim up/left,
    the darkest rim down/right with a 2px dark band inside it; 1px OUT outline; composite onto dst."""
    s = Canvas(m.w, m.h)
    for y in range(m.h):
        for x in range(m.w):
            if m.get(x, y) == T:
                continue
            col = ramp[1]
            if m.get(x, y + 1) == T or m.get(x + 1, y) == T:
                col = ramp[3]
            elif m.get(x, y + 3) == T or m.get(x + 3, y) == T:
                col = ramp[2]
            elif m.get(x, y - 1) == T or m.get(x - 1, y) == T:
                col = ramp[0]
            s.set(x, y, col)
    _ring(s, s, P["OUT"])
    _over(dst, s)


def _bez(m: Canvas, x0: int, y0: int, cx: int, cy: int, x1: int, y1: int, wd: int) -> None:
    """Quadratic Bezier band wd px wide (horizontal runs), 96 integer steps."""
    n = 96
    for i in range(n + 1):
        a, b = n - i, i
        x = div(a * a * x0 + 2 * a * b * cx + b * b * x1, n * n)
        y = div(a * a * y0 + 2 * a * b * cy + b * b * y1, n * n)
        m.rect(x, y, wd, 1, 0)


def _sway(tick: int) -> int:
    """-1, 0, 1 over one BAG_LOOP (a slow sine)."""
    ph = tick % BAG_LOOP
    return div(2 * isin(div(64 * ph, BAG_LOOP)) + 256, 512)


def _star(c: Canvas, x: int, y: int, big: bool) -> None:
    """A 4-point sparkle: white core, 2px arms (3px + gold tips when big)."""
    c.set(x, y, P["FE0"])
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        c.set(x + dx, y + dy, P["FE0"])
        c.set(x + 2 * dx, y + 2 * dy, P["GLOW0"] if big else P["FE1"])
        if big:
            c.set(x + 3 * dx, y + 3 * dy, P["FE2"])
    if big:
        for dx, dy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
            c.set(x + dx, y + dy, P["FE1"])


def _key(k: dict[str, str]) -> dict[str, int]:
    return {ch: P[nm] for ch, nm in k.items()}


_LKEY = {"o": "OUT", "X": "PA0", "x": "PA1", "y": "PA2", "z": "PA3", "s": "PIP", "t": "PIPLO",
         "g": "AU0", "h": "AU1", "i": "AU2", "m": "LE0", "n": "LE1", "a": "SL0", "b": "SL1", "c": "SL2",
         "d": "SL3", "e": "PO0", "p": "PO1", "q": "PO1", "Q": "PO2"}
_LOOT = [  # a rolled scroll with a red tie, a sword hilt, a stoppered draught -- what the bag holds
    ".oooooo.......oo....................",
    "oXXxxyyo.....ogho...................",
    "oXxxxyzo.....ohio........oooo.......",
    "oxxxxyzo......omo........oyyo.......",
    "oXxssyzo......omo........ozzo.......",
    "oXxtsyzo......ono.........oo........",
    "oxxxxyzo...ooooooooo.....oepo.......",
    "oXxxxyzo...oghhhhhio....oeqqqo......",
    "oxxxxyzo...ooooaoooo...oepqqqQo.....",
    "oXxxxyzo......oabo.....opqqqqQo.....",
    "oxxxxyzo......oabo....oeqqqqqqQo....",
    "oXxxxyzo......oabo....opqqqqqqQo....",
    "oxxxxyzo......oabo....oqqqqqqqQo....",
]


def _loot(c: Canvas, x: int, y: int, ymax: int) -> None:
    """Contents peeking out of the bag mouth (x, y = top left), clipped below row ymax (the bag's front)."""
    k = _key(_LKEY)
    for dy, row in enumerate(_LOOT):
        if y + dy <= ymax:
            c.stamp(x, y + dy, [row], k)


def _rr(d: int, r: list[int]) -> int:
    """Corner rounding: inset for column d from the end (r = insets for d = 0, 1, ...)."""
    return r[d] if d < len(r) else 0


def _belly(x: int) -> int:
    """The sling's bottom bellies 6px at its middle."""
    return div(6 * (x - 16) * (79 - x) + 496, 992)


_GKEY = {"o": "OUT", "g": "AU0", "h": "AU1", "i": "AU2", "a": "SL0", "b": "SL1", "c": "SL2", "m": "LE0",
         "n": "LE1", "N": "LE2"}
_DRING = [
    "..oooooo..",
    ".oghhhhio.",
    "ogho..ohio",
    "oho....oio",
    "oho....oio",
    "ogho..ohio",
    ".ohhhhiio.",
    "..oooooo..",
]
_PULL = [
    ".oooo.",
    "oghhio",
    "oho.io",
    "ohhhio",
    "ogghio",
    "ohhiio",
    ".oiio.",
    "..oo..",
]
_BUCKLE = [
    "oooooooooooooooooooo",
    "ogggghhhhhhhhhhhhhio",
    "ogoooooooooooooooiio",
    "ohommmmmmmmmmmmmoiio",
    "ohommmmmmmmmmmmnoiio",
    "ohoaaaaaaaaaabbcoiio",
    "ohocccccccccccccoiio",
    "ohommmmmmmmmmnnnoiio",
    "ohonnnnnnnnnnnnNoiio",
    "ohooooooooooooooiiio",
    "ohhhhhhhhhhhhhhiiiio",
    "oooooooooooooooooooo",
]


# ---- the sling bag ---------------------------------------------------------------------------------------

def _sling(tick: int, zip_to: int, peek: int) -> Canvas:
    """zip_to: x the zip pull sits at (62 = closed); peek > 0: the open mouth shows loot."""
    c = Canvas(BW, BH)
    sw = _sway(tick)
    le = [P["LEH"], P["LE0"], P["LE1"], P["LE2"]]
    # strap: one loop over the shoulder, both ends rising off the top edge
    m = Canvas(BW, BH)
    _bez(m, 18, 36, 4, 12, 30 + 2 * sw, -4, 6)
    _bez(m, 74, 34, 90, 10, 62 + 2 * sw, -4, 6)
    _part(c, m, le)
    for i in range(4, 92, 6):                       # stitched strap edges (tan thread)
        a, b = 96 - i, i
        x = div(a * a * 18 + 2 * a * b * 4 + b * b * (30 + 2 * sw), 96 * 96)
        y = div(a * a * 36 + 2 * a * b * 12 + b * b * -4, 96 * 96)
        if c.get(x + 1, y) == P["LE0"]:
            c.set(x + 1, y, P["PA3"])
        x = div(a * a * 74 + 2 * a * b * 90 + b * b * (62 + 2 * sw), 96 * 96)
        y = div(a * a * 34 + 2 * a * b * 10 + b * b * -4, 96 * 96)
        if c.get(x + 3, y) == P["LE0"]:
            c.set(x + 3, y, P["PA3"])
    # body: a soft kidney, flat zip top, the bottom bellied 6px
    m = Canvas(BW, BH)
    rnd = [8, 5, 3, 2, 1, 1]
    for x in range(16, 80):
        d = min(x - 16, 79 - x)
        top = 28 + _rr(d, rnd)
        bot = 52 + _belly(x) - _rr(d, rnd)
        m.rect(x, top, 1, bot - top + 1, 0)
    _part(c, m, le)
    # a highlight sheen across the upper body, the leather's grain as soft creases
    for x in range(22, 44):
        c.set(x, 30 + div(x - 22, 11), P["LEH"])
    for x0, y0, ln in ((24, 47, 5), (52, 49, 6), (70, 44, 4), (38, 52, 4)):
        c.line(x0, y0, x0 + ln, y0 + 1, P["LE1"])
    # stitching 3px inside the body's lower edge
    for x in range(20, 76, 3):
        y = 52 + _belly(x) - _rr(min(x - 16, 79 - x), rnd) - 3
        c.set(x, y, P["PA3"])
        c.set(x + 1, y, P["PA3"])
    # zip across the top: two rows of teeth
    for x in range(22, 74):
        c.set(x, 32, P["OUT"] if x % 2 == 0 else P["SL1"])
        c.set(x, 33, P["SL2"] if x % 2 == 0 else P["OUT"])
    if peek > 0:
        for x in range(zip_to, 66):
            c.set(x, 30, P["LE2"])
            c.rect(x, 31, 1, 3, P["OUT"])
            c.set(x, 34, P["LE2"])
        _loot(c, 26, 33 - min(peek, 12), 33)
        for x in range(24, 66):            # the bag's front lip stays in front of the loot
            if x > zip_to:
                c.set(x, 34, P["LE1"])
                c.set(x, 35, P["LE0"])
    # front pocket: a lighter panel with its own zip, stitching and rivets
    m = Canvas(BW, BH)
    for x in range(28, 68):
        d = min(x - 28, 67 - x)
        bot = 50 + _belly(x) - _rr(d, [4, 2, 1])
        top = 40 + _rr(d, [2, 1])
        m.rect(x, top, 1, bot - top + 1, 0)
    _part(c, m, le)
    for x in range(31, 65, 3):
        y = 50 + _belly(x) - 3
        c.set(x, y, P["PA3"])
        c.set(x + 1, y, P["PA3"])
    for x in range(32, 64):
        c.set(x, 44, P["OUT"] if x % 2 == 0 else P["LE2"])
    c.rect(33, 43, 2, 3, P["SL1"])
    c.set(33, 43, P["SL0"])
    for x in (30, 64):                     # rivets at the pocket corners
        c.set(x, 42, P["AU0"])
        c.set(x + 1, 42, P["AU1"])
        c.set(x, 43, P["AU1"])
        c.set(x + 1, 43, P["AU2"])
    # D-rings where the strap meets the body
    k = _key(_GKEY)
    c.stamp(13, 29, _DRING, k)
    c.stamp(72, 27, _DRING, k)
    # zip pull: a brass tab hanging off the slider, swinging with the strap
    px = zip_to
    c.rect(px - 1, 31, 3, 3, P["SL1"])
    c.set(px - 1, 31, P["SL0"])
    sx = px + (2 * sw if peek == 0 else 0)
    c.stamp(sx - 2, 34, _PULL, k)
    # a glint runs over the left D-ring once a loop
    ph = tick % BAG_LOOP
    if peek == 0 and 30 <= ph < 34:
        _star(c, 15 + 2 * (ph - 30), 30, ph == 31 or ph == 32)
    return c


# ---- the messenger bag -----------------------------------------------------------------------------------

def _messenger(tick: int, lift: int, peek: int) -> Canvas:
    """lift: how far the flap's front edge has risen (0 = closed, > 28 = folded back over the top)."""
    c = Canvas(BW, BH)
    ph = tick % BAG_LOOP
    breath = 1 if 12 <= ph < 36 else 0
    cv = [P["CV0"], P["CV1"], P["CV2"], P["CV3"]]
    le = [P["LEH"], P["LE0"], P["LE1"], P["LE2"]]
    # strap: leather, both ends rising off the top, a stitched centre line
    m = Canvas(BW, BH)
    _bez(m, 12, 26, 8, 8, 24, -4, 8)
    _bez(m, 76, 26, 88, 8, 66, -4, 8)
    _part(c, m, le)
    for y in range(0, 24, 3):
        c.set(15 - div(y * 5, 24), y + 1, P["PA3"])
        c.set(79 + div(y * 5, 24), y + 1, P["PA3"])
    # the flap, folded back over the top (only while opening)
    if lift > 28:
        m = Canvas(BW, BH)
        m.rect(12, 22 - (lift - 28), 72, lift - 28, 0)
        _part(c, m, [P["CV2"], P["CV2"], P["CV3"], P["CV3"]])
    # body
    m = Canvas(BW, BH)
    for x in range(12, 84):
        d = min(x - 12, 83 - x)
        m.rect(x, 22 + _rr(d, [2, 1]), 1, 38 - _rr(d, [4, 2, 1]) - _rr(d, [2, 1]), 0)
    _part(c, m, cv)
    # bottom seam + side gusset folds
    c.line(18, 54, 76, 54, P["CV2"])
    c.line(18, 55, 76, 55, P["CV1"])
    c.line(16, 28, 16, 52, P["CV2"])
    c.line(17, 28, 17, 52, P["CV0"])
    c.line(78, 28, 78, 52, P["CV3"])
    if peek > 0:
        c.rect(14, 22, 68, 4, P["OUT"])
        c.line(14, 26, 81, 26, P["CV3"])
        _loot(c, 28, 25 - min(peek, 12), 25)
        c.line(14, 26, 81, 26, P["CV2"])   # front lip over the loot
        c.line(14, 27, 81, 27, P["CV1"])
    # flap front
    fb = 48 + 2 * breath - lift            # flap bottom row
    if fb > 22:
        m = Canvas(BW, BH)
        for x in range(10, 86):
            d = min(x - 10, 85 - x)
            m.rect(x, 20, 1, fb - 20 + 1 - _rr(d, [6, 3, 2, 1, 1]), 0)
        _part(c, m, cv)
        # twill: faint diagonal ribs across the flap
        for y in range(23, fb - 3):
            for x in range(13, 83):
                if (x + y) % 8 == 0 and c.get(x, y) == P["CV1"]:
                    c.set(x, y, P["CV2"] if (x + 2 * y) % 3 else P["CV1"])
        # stitching 4px inside the flap edge
        for x in range(16, 80, 3):
            c.set(x, fb - 4, P["CV3"])
            c.set(x + 1, fb - 4, P["CV3"])
        for y in range(24, fb - 4, 3):
            c.set(14, y, P["CV3"])
            c.set(81, y, P["CV3"])
        c.line(13, 21, 82, 21, P["CV0"])   # the flap's lit top fold
    # the buckle strap: a tab sewn to the body + the flap's strap (one piece while closed)
    m = Canvas(BW, BH)
    m.rect(42, 42, 12, 12, 0)
    if fb > 22:
        m.rect(42, fb - 12, 12, 14, 0)
    _part(c, m, le)
    c.line(44, 50, 51, 50, P["LE2"])          # the strap tip's keeper
    c.line(44, 51, 51, 51, P["LE0"])
    if fb > 22:
        # brass buckle on the flap edge
        by = fb - 6
        c.stamp(38, by, _BUCKLE, _key(_GKEY))
        if 40 <= ph < 45:                   # glint sweeps the buckle once a loop
            _star(c, 40 + 4 * (ph - 40), by + 2, ph == 42)
    return c


# ---- public API ------------------------------------------------------------------------------------------

_OPEN_LIFT = [0, 6, 16, 28, 38, 42, 42, 34, 20, 8]
_OPEN_ZIP = [62, 54, 40, 28, 26, 26, 26, 36, 48, 58]
_OPEN_PEEK = [0, 0, 2, 6, 10, 12, 12, 8, 4, 0]


def bag(style: str, tick: int, seed: int = 0) -> Canvas:
    """Idle bag (seed reserved for per-save variation; unused)."""
    t = tick % BAG_LOOP
    if style == "messenger":
        return _messenger(t, 0, 0)
    return _sling(t, 62, 0)


def bag_open(style: str, tick: int) -> Canvas:
    if tick >= OPEN_TICKS or tick < 0:
        return bag(style, 0)
    if style == "messenger":
        c = _messenger(0, _OPEN_LIFT[tick], _OPEN_PEEK[tick])
    else:
        c = _sling(0, _OPEN_ZIP[tick], _OPEN_PEEK[tick] + (2 if 2 <= tick <= 8 else 0))
    if tick == 5 or tick == 6:
        _star(c, 60, 8, tick == 5)
    if tick == 6 or tick == 7:
        _star(c, 30, 12, tick == 7)
    return c


# 16x16 icons: o outline, then per-icon keys (light -> dark); light from the upper left
_IKEY = {"o": "OUT", "a": "SL0", "b": "SL1", "c": "SL2", "d": "SL3", "g": "AU0", "h": "AU1", "i": "AU2", "l": "LEH", "m": "LE0", "n": "LE1", "N": "LE2", "r": "PIPHI", "s": "PIP", "t": "PIPLO", "p": "PO0", "q": "PO1", "Q": "PO2", "u": "GM0", "v": "GM1", "w": "GM2", "X": "PA0", "x": "PA1", "y": "PA2", "z": "PA3", "j": "BK0", "k": "BK1", "f": "BK2", "e": "FE0", "E": "FE1", "F": "FE2", "1": "CV0", "2": "CV1", "3": "CV2", "4": "CV3", "5": "LF0", "6": "LF1", "7": "LF2", "8": "IV1", "9": "INK"}

ICONS = {
    "sword": [
        "............ooo.",
        "...........oeao.",
        "..........oeabo.",
        ".........oeabo..",
        "........oeabo...",
        ".......oeabo....",
        "......oeabo.....",
        "..oo.oeabo......",
        "..ogooabo.......",
        "...ohhbo........",
        "....ohho........",
        "...omnhho.......",
        "..omno.ohio.....",
        ".omno...oo......",
        "ogio............",
        ".oo.............",
    ],
    "blade": [
        "................",
        "..........oo....",
        ".........oeao...",
        "........oeabo...",
        ".......oeabco...",
        "......oeabco....",
        ".....oeabco.....",
        "....oeabco......",
        "...oeabco.......",
        "..ooabcoo.......",
        ".oghhhhhgo......",
        "..oommoo........",
        "...omno.........",
        "...omno.........",
        "...ohio.........",
        "....oo..........",
    ],
    "spear": [
        ".............oo.",
        "............oeao",
        "...........oeabo",
        "..........oeabco",
        "...........obco.",
        "..........ohhoo.",
        ".........ohjo...",
        "........ojko....",
        ".......ojko.....",
        "......ojko......",
        ".....ojko.......",
        "....ojko........",
        "...ojko.........",
        "..ojko..........",
        ".ojko...........",
        ".oo.............",
    ],
    "bow": [
        "......oooo......",
        ".....ojjkko.....",
        "....ojko.oFo....",
        "....oko...oFo...",
        "...ojko....oFo..",
        "...oko......oFo.",
        "...ohho......oF.",
        "...omno.....oF..",
        "...onno....oF...",
        "...ohho...oF....",
        "...oko...oFo....",
        "...ojko.oFo.....",
        "....okooFo......",
        "....ojkkfo......",
        ".....ojjo.......",
        "......oo........",
    ],
    "gun": [
        "................",
        "................",
        "................",
        "...oooooooooooo.",
        "..oeaaaaaaaabbo.",
        "..oabbbbbbbccdo.",
        "..ocddddddddddo.",
        "..oojjjkkooooo..",
        "...ojjkkfo......",
        "...ojkoofo......",
        "..ojko.oo.......",
        "..ojko..........",
        ".ojkko..........",
        ".okkfo..........",
        ".oooo...........",
        "................",
    ],
    "staff": [
        "...........ooo..",
        "..........ouuvo.",
        ".........ouevvwo",
        ".........ouvvwo.",
        "........oohwwo..",
        ".......ojhio....",
        "......ojko......",
        ".....ojko.......",
        ".....ojko.......",
        "....ojko........",
        "....ohio........",
        "...ojko.........",
        "..ojko..........",
        "..ojko..........",
        ".okfo...........",
        ".oo.............",
    ],
    "tool": [
        "................",
        ".oooooooo.......",
        "oeaaabbbco......",
        "oabbbbbbcdo.....",
        "obbbbbbccdo.....",
        "ocdddddddo......",
        ".oooojkoo.......",
        ".....ojko.......",
        "......ojko......",
        ".......ojko.....",
        "........ojko....",
        ".........ojko...",
        "..........ohho..",
        "...........ojko.",
        "............okfo",
        ".............oo.",
    ],
    "armor": [
        "...oo......oo...",
        "..oaao....obco..",
        ".oabbcoooobccdo.",
        ".oabbbcbbbbccdo.",
        ".oabeabbbbbbcdo.",
        "..obeabbbbbbco..",
        "..obeabbbcbbco..",
        "..obabbbbcbbco..",
        "..obabbbbcbcco..",
        "..oohhhhhhhhoo..",
        "..obabbbbcbcco..",
        "..obabbbbcbcco..",
        "...obabbbccco...",
        "...oobbbbccoo...",
        ".....oooooo.....",
        "................",
    ],
    "shield": [
        "..oooooooooooo..",
        ".ohggggggggghio.",
        ".ohmmmmhhnnnnio.",
        ".ohmllmhhnnnNio.",
        ".ohmlmmhhnnnNio.",
        ".ohhhhhhhhhhhio.",
        ".ohmmmmhhnnnNio.",
        ".ohmmmmhhnnnNio.",
        "..ohmmmhhnnNio..",
        "..ohmmmhhnnNio..",
        "...ohmmhhnNio...",
        "....ohmhhNio....",
        ".....ohhiio.....",
        "......oiio......",
        ".......oo.......",
        "................",
    ],
    "consumable": [
        "......oooo......",
        ".....oyxxyo.....",
        ".....ozyyzo.....",
        "......oooo......",
        "......oepo......",
        "......opqo......",
        ".....oepqqo.....",
        "....oeqqqqQo....",
        "...oeprsssstoo..",
        "...oprssssstto..",
        "...orssssssstto.",
        "...osssssssttto.",
        "...osssssstttto.",
        "....otttttttto..",
        ".....oooooooo...",
        "................",
    ],
    "trinket": [
        "..ohho....ohho..",
        "...ohho..ohho...",
        "....ohhooiho....",
        ".....oohhoo.....",
        "......ohio......",
        ".....oggggo.....",
        "....oghhhhio....",
        "...oghuuvwhio...",
        "...ohuevvvwio...",
        "...ohuvvvwwio...",
        "...ohvvvwwwio...",
        "...ohwvwwwwio...",
        "....ohwwwwio....",
        ".....oiiiio.....",
        "......oooo......",
        "................",
    ],
    "key": [
        "...oooo.........",
        "..oghhio........",
        ".oghooiio.......",
        ".ohio.oio.......",
        ".ohio.oio.......",
        ".ohhiiiio.......",
        "..ohhiio........",
        "...ohhoo........",
        "....ohhio.......",
        ".....ohhioooo...",
        "......ohhhhhio..",
        ".......oohhoiio.",
        ".........ohio...",
        ".........ohhio..",
        "..........oio...",
        "...........o....",
    ],
    "misc": [
        "....oo....oo....",
        ".....o....o.....",
        "......oooo......",
        ".....onnnno.....",
        "....ommmmmno....",
        "...omlmmmmnNo...",
        "..omllmmmmnnNo..",
        "..omlmmmmmnnNo..",
        ".omllmmmmmmnnNo.",
        ".omlmmmmmmmnnNo.",
        ".ommmmmmmmmnNNo.",
        ".onmmmmmmmnnNNo.",
        "..onnnnnnnnNNo..",
        "...oooooooooo...",
        "................",
        "................",
    ],
    "outfit": [
        "....oo....oo....",
        "...osso..osso...",
        "...orsoooostto..",
        "..orsssggsssto..",
        "..orssshhsssto..",
        "..orrsssssstto..",
        "...orssgssstto..",
        "...orssssssto...",
        "...orsshhssto...",
        "..orrsssssstto..",
        "..orssssssssto..",
        ".orrssssssssto..",
        ".orsssssssssstto",
        "orssssssssssstto",
        "ooggoggoggoggoo.",
        "................",
    ],
    "helmet": [
        "......oooo......",
        "....ooeaabo.....",
        "...oeaabbbcoo...",
        "..oeabbbbbbcdo..",
        "..oabbbbbbbcdo..",
        ".oabbbbbbbbbcdo.",
        ".oabbhhhhhhbcdo.",
        ".obhhgggghhhido.",
        ".obooooooooiido.",
        ".obo..oo..oicdo.",
        ".obo..oo..ocdo..",
        ".obbo.oo.ocddo..",
        "..obbo..ocddo...",
        "...oooo.oooo....",
        "................",
        "................",
    ],
    "gem": [
        "................",
        "................",
        "................",
        ".....oooooo.....",
        "....ouupvvwo....",
        "...ouupvvvwwo...",
        "..ouuuvvvvvwwo..",
        "..ovvvvvvvvwwo..",
        "...ovvvvvvwwo...",
        "....ovvvvwwo....",
        ".....ovvwwo.....",
        "......ovwo......",
        ".......oo.......",
        "................",
        "................",
        "................",
    ],
    "food": [
        "................",
        "................",
        "................",
        "................",
        ".....oooooo.....",
        "...oolllllmmo...",
        "..ollllmmmmmno..",
        ".ollmnmmnmmnnno.",
        ".olmmmmmmmmmnno.",
        ".ommmmmmmmmnnNo.",
        "..onnnnnnnnnNo..",
        "...oooooooooo...",
        "................",
        "................",
        "................",
        "................",
    ],
}
ICONS["weapon"] = ICONS["sword"]

# 16x16 emblems for the skill medallions
EMBLEMS = {
    "skill": [
        "................",
        "................",
        "..ooooo..ooooo..",
        ".oXXXXXooxxxxxo.",
        ".oXzzzXxoxzzzyo.",
        ".oXXXXXxoxxxxyo.",
        ".oXzzzXxoxzzyyo.",
        ".oXXXXXxoxxxxyo.",
        ".oXzzXXxoxzzzyo.",
        ".oXXXXXxoxxxxyo.",
        ".oxxxxxyoyyyyyo.",
        ".onnnnnnNnnnnnno",
        "..oooooooooooo..",
        "................",
        "................",
        "................",
    ],
    "ability": [
        ".......oo.......",
        "......ogo.......",
        "......ogho......",
        ".....oggho..o...",
        "....oggghio.o...",
        "...ogghhhhiogo..",
        "...oghhhhhhoho..",
        "..oghhggghhhio..",
        "..oghgeeeghhio..",
        "..ohhgeeeghhio..",
        "..ohhggeghhiio..",
        "..ohhhgghhhiio..",
        "...ohhhhhhiio...",
        "....oiiiiiio....",
        ".....oooooo.....",
        "................",
    ],
    "specialization": [
        ".......oo.......",
        "......oeao......",
        "......oabo......",
        ".....oeabbo.....",
        "oooooeabbbcooooo",
        "oeeaaabbbbbbccdo",
        ".oeaabbbbbbbcdo.",
        "..oeabbbbbbcdo..",
        "...oabbbbbbco...",
        "...oabbbbbbco...",
        "..oabbbooobbco..",
        "..oabbo...obco..",
        ".oabo.......oco.",
        ".ooo.........oo.",
        "................",
        "................",
    ],
    "attribute": [
        "................",
        "...ooo....ooo...",
        "..orrsoo.oorsso.",
        ".orerssoorrssto.",
        ".oerrsssrssssto.",
        ".orrssssssssto..",
        ".orssssssssstto.",
        "..orsssssssto...",
        "...orssssssto...",
        "....orssssto....",
        ".....orssto.....",
        "......orto......",
        ".......oo.......",
        "................",
        "................",
        "................",
    ],
}

# skill medallion disc ramps [light, mid, dark] per kind
_DISC = {"skill": ["CV1", "CV2", "CV3"], "ability": ["GM1", "GM2", "INK"], "specialization": ["PO1", "PO2", "INK"],
         "attribute": ["LE0", "LE1", "LE2"]}


GEM_WORDS = ["stone", "gem", "crystal", "ore", "jade", "ruby", "sapphire", "emerald", "diamond", "pearl", "shard",
             "amethyst", "opal", "topaz", "nugget"]
FOOD_WORDS = ["ration", "food", "bread", "cake", "rice", "meat", "jerky", "fruit", "apple", "meal", "soup", "bun",
              "dumpling", "cheese", "biscuit", "stew", "berry", "berries", "loaf", "fish", "egg", "noodle", "pie"]


def kind_for(kind: str, item: str = "") -> str:
    """The icon for an item: its kind, but a consumable / misc / unknown kind whose name says stone or gem (spirit
    stone, ore, jade) -> "gem", food (rations, rice cake) -> "food". Twin: rust bagart::kind_for."""
    k = ALIASES.get(kind, kind)
    if k in ICONS and k not in ("consumable", "misc"):
        return k
    words = [w[:-1] if w.endswith("s") and w[:-1] in GEM_WORDS + FOOD_WORDS else w
             for w in (x.strip("-") for x in "".join(c if c.isascii() and c.isalpha() or c == "-" else " "
                                                         for c in item.lower()).split())]   # "rice-paper" is no rice
    if any(w in GEM_WORDS for w in words):
        return "gem"
    if any(w in FOOD_WORDS for w in words):
        return "food"
    return kind


def icon(kind: str) -> Canvas:
    kind = ALIASES.get(kind, kind)
    rows = ICONS[kind] if kind in ICONS else ICONS["misc"]
    c = Canvas(IW, IH)
    c.stamp(0, 0, rows, _key(_IKEY))
    return c


def slot_glyph(slot: str) -> Canvas:
    """The slot's icon as a flat dim silhouette: G2 body, G1 on edges lit from the upper left."""
    src = icon(SLOT_ICON[slot] if slot in SLOT_ICON else SLOT_ICON["accessory"])
    c = Canvas(IW, IH)
    for y in range(IH):
        for x in range(IW):
            if src.get(x, y) != T:
                lit = src.get(x - 1, y) == T or src.get(x, y - 1) == T
                c.set(x, y, P["G1"] if lit else P["G2"])
    return c


def _grey(i: int) -> int:
    """Palette index -> its grey by luminance (locked medallions)."""
    if i == T or i == P["OUT"]:
        return i
    r, g, b = rgb(i)
    lum = div(r * 3 + g * 6 + b, 10)
    return P["G0"] if lum > 170 else P["G1"] if lum > 100 else P["G2"] if lum > 45 else P["OUT"]


def skill_icon(kind: str, locked: bool = False) -> Canvas:
    """32x32 medallion: OUT ring, a gold rim lit upper-left, a shaded disc, the kind's emblem in the middle."""
    kind = kind if kind in EMBLEMS else "skill"
    disc = [P[n] for n in _DISC[kind]]
    c = Canvas(SKW, SKW)
    for y in range(SKW):
        for x in range(SKW):
            dx, dy = 2 * x - (SKW - 1), 2 * y - (SKW - 1)       # doubled coords from the centre
            d2 = dx * dx + dy * dy
            v = dx + dy                                         # < 0: toward the light
            if d2 > 29 * 29:
                continue
            if d2 > 23 * 23:                                    # the rim
                col = P["AU0"] if v < -18 else P["AU2"] if v > 18 else P["AU1"]
                if d2 > 27 * 27 and v > 0:
                    col = P["AU2"]
            elif d2 > 21 * 21:                                  # the rim's inner bevel (in shadow up-left)
                col = P["AU2"] if v < 0 else P["AU0"]
            else:
                lx, ly = dx + 12, dy + 12                           # a soft spherical light, upper-left
                ld = lx * lx + ly * ly
                col = disc[0] if ld < 14 * 14 else disc[1] if ld < 30 * 30 else disc[2]
            c.set(x, y, col)
    _ring(c, c, P["OUT"])
    c.stamp(8, 8, EMBLEMS[kind], _key(_IKEY))
    if locked:
        for y in range(SKW):
            for x in range(SKW):
                c.set(x, y, _grey(c.get(x, y)))
    return c


# ---- checks ----------------------------------------------------------------------------------------------

def _cases() -> list[dict]:
    out = []
    for st in ("sling", "messenger"):
        for t in (0, 7, 12, 24, 31, 36, 42, 47):
            out.append({"fn": "bag", "style": st, "tick": t})
        for t in range(OPEN_TICKS):
            out.append({"fn": "bag_open", "style": st, "tick": t})
    for k in KINDS + WEAPON_KINDS + ["dress", "nope", "gem", "food"]:
        out.append({"fn": "icon", "kind": k})
    for k, it in (("consumable", "low-grade spirit stone"), ("consumable", "travel rations"), ("misc", "iron ore"),
                  ("trinket", "jade pendant"), ("consumable", "healing draught"), ("supplies", "rice cakes")):
        out.append({"fn": "icon", "kind": k, "item": it})   # kind_for: the item's words pick stone / food
    for s in SLOTS:
        out.append({"fn": "slot_glyph", "kind": s})
    for k in SKILL_KINDS:
        out.append({"fn": "skill_icon", "kind": k, "tick": 0})
        out.append({"fn": "skill_icon", "kind": k, "tick": 1})
    return out


def _render(cs: dict) -> Canvas:
    if cs["fn"] == "bag":
        return bag(cs["style"], cs["tick"])
    if cs["fn"] == "bag_open":
        return bag_open(cs["style"], cs["tick"])
    if cs["fn"] == "icon":
        return icon(kind_for(cs["kind"], cs.get("item", "")))
    if cs["fn"] == "skill_icon":
        return skill_icon(cs["kind"], cs["tick"] == 1)      # tick doubles as the locked flag
    return slot_glyph(cs["kind"])


if __name__ == "__main__":
    import json
    import sys
    from pathlib import Path

    vec = Path(__file__).parent.parent / "data" / "bagart_vectors.json"
    cases = _cases()
    size = {"bag": (BW, BH), "bag_open": (BW, BH), "skill_icon": (SKW, SKW)}
    for cs in cases:
        a = _render(cs)
        assert (a.w, a.h) == size.get(cs["fn"], (IW, IH)) and len(a.px) == a.h and all(len(r) == a.w for r in a.px)
        cs["digest"] = a.digest()
        assert _render(cs).digest() == cs["digest"], "deterministic"
    for st in ("sling", "messenger"):
        for t in range(BAG_LOOP):
            assert bag(st, t).digest() == bag(st, t + BAG_LOOP).digest(), (st, t)
        assert bag_open(st, OPEN_TICKS).digest() == bag(st, 0).digest()
    assert style_for("Neo-Tokyo cyberpunk") == "messenger" and style_for("high fantasy") == "sling"
    assert style_for("") == "sling" and style_for("MAFIA") == "messenger"
    assert icon("nope").digest() == icon("misc").digest() and len(PAL) == len(loaderart.PAL) + len(_X) == 56
    assert icon("dress").digest() == icon("outfit").digest()
    assert kind_for("consumable", "low-grade spirit stone") == "gem" and kind_for("consumable", "travel rations") == "food"
    assert kind_for("trinket", "jade pendant") == "trinket" and kind_for("consumable", "healing draught") == "consumable"
    for rows in list(ICONS.values()) + list(EMBLEMS.values()):
        assert len(rows) == IH and all(len(r) == IW for r in rows)
    if "--write" in sys.argv:
        vec.write_text(json.dumps({"cases": cases}, indent=1) + "\n", encoding="utf-8")
        print(f"wrote {len(cases)} cases -> {vec}")
    else:
        want = json.loads(vec.read_text(encoding="utf-8"))["cases"]
        assert len(want) == len(cases), "case list changed: run --write"
        for w_, g_ in zip(want, cases):
            assert w_ == g_, (w_, g_["digest"])
        print(f"{len(cases)} vectors match")
    print("bagart ok")
