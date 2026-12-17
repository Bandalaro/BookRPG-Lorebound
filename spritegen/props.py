"""Prop + building generator: TAGS -> furniture, lights, outdoor props, traits and building exteriors as LPC pixel art.

    python spritegen/props.py                           previews -> spritegen/out/props.png, prop_traits.png,
                                                        prop_traits.gif, buildings.png, village.png
    python spritegen/props.py prop chest gold trait:cursed:2 revealed   one prop -> spritegen/out/prop.png
    python spritegen/props.py building tavern roof:slate snowy          one building -> spritegen/out/building.png
    python spritegen/props.py check                     self-check

Same pipeline as weapon.py / effect.py: an AI emits tags, code validates them (unknown tags are listed in
report["ignored"], never guessed) and draws every pixel. Shapes (box, ball, cylinder, polygon, line) are sampled per
pixel and shaded with 6-tone material ramps (weapon.ramp) under a top-left light. Each material family adds its own
surface (wood grain + knots, stone speckle, cloth twill); textures (planks, stone courses, bricks, thatch, tiles) shift
the ramp index. The finishing pass adds corner chips, contact darkening, metal/glass speculars, the dark outline on the
outer silhouette only, and a two-tone translucent cast shadow.

TRAITS (`trait:<name>[:<param>][:<level 1-3>][:obvious|subtle|hidden]`, or the bare name) change the art (overlays,
decals, particles), emit light (returned as data), carry gameplay data (DCs, damage, hints, interactions), resolve
conflicts (frozen + burning -> wet + steaming ...), age over turns (age()), and can be hidden until revealed=True.
Particle auras come from effect.on_character (any alpha mask), not re-implemented here.

Placement contract (for env.py scenes), both prop() and building():
  footprint   (w, h) tiles the object stands on (blocks movement); 32 px tiles.
  tile_origin (ox, oy) image pixel of the footprint's top-left tile corner -> blit at (tx*32 - ox, ty*32 - oy).
  anchor      (ax, ay) feet point (base contact, centred) -> y-sort key = ty*32 - oy + ay. Characters sort by their feet.
  layer       "ground" (rugs, bedrolls: draw under everything, no y-sort) or "object".
  frames      n; "images" holds all n frames (same size), "image" = frame 0. ~8 fps. loop False = a one-shot
              interaction (interact tag): play once, then hold the last frame.
  light       [{"pos": (x, y) image px, "colour": (r, g, b), "radius": tiles, "flicker": 0..1, "strength", "dark"}]
  layer "wall" (sconce, painting): hangs on the wall face of its tile; does not block, sort it with the wall.
  attach      {"front", "top", "lock", "eyes", "mouth", "seal", "base": (x, y) image px} where traits land.
  building() adds door (col, row) = door tile in footprint coords, entry (col, h) = the walkable tile in front of it,
              and takes the same trait:/revealed/scene as prop() (plus abandoned, fortified, festive, plague, wealthy).
  facing:<south|north|east|west> gives real views for chair, bed, bookshelf, throne, cart, wagon, cannon (boats: east /
              west); the footprint turns with it. Other props report the tag as ignored (report["why"]).

Speed: frames share one replay cache (static draw() calls run once, the finishing pass redoes only what changed),
results are memoised in memory and pickled under spritegen/.cache keyed by args + generator source (PROPS_NOCACHE=1
turns the disk cache off).
"""
from __future__ import annotations

import hashlib
import math
import os
import pickle
import re
import sys
import zlib
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "python"))
import weapon as W  # noqa: E402
import effect as E  # noqa: E402
from rpgtui.art import lpc  # noqa: E402

TILE, PAD, N_ANIM, N_INTERACT, TAU = 32, 4, 8, 5, 2 * math.pi
FIRE = E.RAMPS["fire"]                                   # 5 colours, hot -> cool (ramp index 0 = hottest)
SHADOW, SHADOW_CORE = (18, 12, 30, 80), (18, 12, 30, 140)
WEB = ((236, 236, 244),) * 6
VOID = ((6, 2, 14),) * 6

# hex = the LIGHT tone (index 4) of a 6-tone ramp; weapon.ramp builds the rest
MATS = {"stone": "#9a968c", "marble": "#e2ded4", "granite": "#7a7474", "sandstone": "#d8bc88", "brick": "#b05e42",
        "plaster": "#eadcbc", "mortar": "#c8bca4", "thatch": "#d4aa52", "tile": "#c0603a", "slate": "#66708a",
        "shingle": "#9a6a42", "straw": "#dcc070", "leaf": "#5c9c40", "pine": "#3a7a50", "moss": "#6a9a38",
        "snow": "#eef4ff", "ice": "#bfe6ff", "dirt": "#8a6440", "canvas": "#dcceaa", "burlap": "#c4aa7a",
        "clay": "#c06a40", "glass": "#8ab8d8", "bark": "#7a5a3c", "deadwood": "#8a7c6c", "ash": "#4a4448",
        "water": "#3a5a8a", "wax": "#f2ead2", "brew": "#7ad04a", "grass": "#6aa84a", "coal": "#3a3436",
        "rope": "#c8a868", "rot": "#7a6a34", "rust": "#b0582c", "dried": "#6a3024", "parchment": "#efe2bc",
        "pewter": "#a8aab4", "bread": "#d8a05a", "roast": "#a8582c", "apple": "#d83a2a", "cabbage": "#8ac850",
        "orange_fruit": "#f08c28", "grape": "#7a3a9a", "pumpkin": "#e07a20", "flesh": "#e88a9a",
        **{f"wood.{k}": f"wood.lpcr.{k}" for k in ("tan", "brown", "umber", "coffee")}}  # not in the default ulpc set
SNOW, MOSS, BLOOD, CHAR = "snow", "moss", "#a01828", "ash"
METALS = {"steel", "iron", "silver", "gold", "golden", "bronze", "copper", "brass", "blackiron", "pewter"}
STONES = {"stone", "marble", "granite", "sandstone", "brick", "slate", "mortar"}


def _hex_ok(v: str) -> bool:
    return bool(re.fullmatch(r"#[0-9a-f]{6}", v))


def mat_ok(v: str) -> bool:
    """A material / colour word: MATS, weapon.NAMED colours, an LPC metal/wood/cloth ramp, or #rrggbb."""
    if v in MATS or v in W.NAMED or _hex_ok(v):
        return True
    if "." in v:
        m, k = v.split(".", 1)
        return m in ("metal", "wood", "cloth") and bool(lpc.ramp(m, k))
    return any(lpc.ramp(m, v) for m in ("metal", "wood", "cloth"))


@lru_cache(maxsize=None)
def mat(key: str) -> tuple:
    return tuple(W.ramp(MATS.get(key, key)))


@lru_cache(maxsize=None)
def fam(key) -> str | None:
    """Material family -> automatic surface detail + finishing (chips, speculars)."""
    if not isinstance(key, str):
        return None
    if key.startswith("wood") or key in ("bark", "shingle", "deadwood", "oak", "walnut", "maple", "mahogany"):
        return "wood"
    if key in METALS or key.startswith("metal."):
        return "metal"
    if key.startswith("cloth.") or key in ("canvas", "burlap", "leather", "rope"):
        return "cloth"
    if key in STONES:
        return "stone"
    return "glass" if key == "glass" else None


def _hexof(key: str) -> str:
    return "#%02x%02x%02x" % mat(key)[4]


def _dark(c):
    return tuple(int(v * 0.62) for v in c)


@lru_cache(maxsize=None)
def _tinted(ramp: tuple, rgb: tuple, amt: float) -> tuple:
    return tuple(tuple(round(v + (t - v) * amt) for v, t in zip(c, rgb)) for c in ramp)


@lru_cache(maxsize=None)
def _faded(ramp: tuple, amt: float) -> tuple:
    out = []
    for c in ramp:
        g = sum(c) / 3
        out.append(tuple(round(v + (g * 0.95 + 8 - v) * amt) for v in c))
    return tuple(out)


# ---------------------------------------------------------------- shapes: (x0, y0, x1, y1, f(x, y) -> shade | None)

# Light side of the shapes: +1 = lit from the left (the world light). A west view is the east view drawn with the light
# flipped (_LX = -1) and then mirrored, so after the flip the light still comes from the world's left.
_LX = 1


def BOX(x0, y0, w, h, top=0):
    """A 3/4-view block: top face (lit, bright front rim), front face, darker right edge and foot."""
    lx = _LX

    def f(x, y):
        if not (x0 <= x < x0 + w and y0 <= y < y0 + h):
            return None
        if y < y0 + top:
            return 5 if y >= y0 + top - 1 else 4
        lit, dark = (x < x0 + 1.5, x >= x0 + w - 1.5) if lx > 0 else (x >= x0 + w - 1.5, x < x0 + 1.5)
        if y >= y0 + h - 1.5 or dark:
            return 2
        return 3.6 if lit else 3
    return x0, y0, x0 + w, y0 + h, f


def BALL(cx, cy, rx, ry, lo=1.0, hi=5.0, bump=None):
    """A lit blob; bump(angle) scales the radius (rocks, foliage)."""
    lx = _LX

    def f(x, y):
        nx, ny = (x - cx) / rx, (y - cy) / ry
        d = nx * nx + ny * ny
        if bump:
            d /= bump(math.atan2(ny, nx)) ** 2
        if d > 1:
            return None
        nz = math.sqrt(max(0.0, 1 - min(1.0, nx * nx + ny * ny)))
        light = -0.5 * nx * lx - 0.62 * ny + 0.6 * nz
        return lo + (hi - lo) * min(1.0, max(0.0, (light + 0.25) / 1.15))
    m = 1.4 if bump else 1.0
    return cx - rx * m, cy - ry * m, cx + rx * m, cy + ry * m, f


def CYL(cx, yb, rx, h, ry=None, cap=True):
    """Upright cylinder, base centre (cx, yb): lit left side, bright cap."""
    ry = rx * 0.42 if ry is None else ry
    yt = yb - h
    lx = _LX

    def f(x, y):
        nx = (x - cx) / rx
        if abs(nx) > 1:
            return None
        e = math.sqrt(1 - nx * nx) * ry
        if cap and yt - e <= y <= yt + e:
            return 5 if y > yt + e - 1 else 4
        if yt <= y <= yb + e:
            v = 3.4 - 1.7 * nx * lx
            return min(4.4, max(1.0, v - (1 if y > yb + e - 2 else 0)))
        return None
    return cx - rx, yt - ry, cx + rx, yb + ry, f


def HCYL(x0, x1, cy, ry):
    """Lying cylinder (logs, kegs, cannon barrels): lit top, dark underside."""
    def f(x, y):
        if not x0 <= x < x1 or abs(y - cy) > ry:
            return None
        return min(4.6, max(1.0, 3.3 - 1.9 * (y - cy) / ry))
    return x0, cy - ry, x1, cy + ry, f


def POLY(pts, shade=3):
    """Filled polygon; shade = number or f(x, y)."""
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]

    def f(x, y):
        inside = False
        for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
            if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
                inside = not inside
        return (shade(x, y) if callable(shade) else shade) if inside else None
    return min(xs), min(ys), max(xs), max(ys), f


def LINE(x0, y0, x1, y1, w=1.0, shade=3):
    dx, dy = x1 - x0, y1 - y0
    L2 = dx * dx + dy * dy or 1e-9

    def f(x, y):
        u = max(0.0, min(1.0, ((x - x0) * dx + (y - y0) * dy) / L2))
        return shade if math.hypot(x - x0 - u * dx, y - y0 - u * dy) <= w / 2 + 0.01 else None
    return min(x0, x1) - w, min(y0, y1) - w, max(x0, x1) + w, max(y0, y1) + w, f


def RING(cx, cy, rx, ry, w=1.2, shade=3):
    def f(x, y):
        d = math.hypot((x - cx) / rx, (y - cy) / ry)
        return shade if abs(d - 1) * min(rx, ry) <= w / 2 else None
    return cx - rx - w, cy - ry - w, cx + rx + w, cy + ry + w, f


def SHIFT(shape, dx):
    """Sway / wave: row y of the shape slides by dx(y) whole pixels (crisp, no resampling)."""
    x0, y0, x1, y1, f = shape[:5]
    return x0 - 3, y0, x1 + 3, y1, lambda x, y: f(x - dx(math.floor(y)), y), (shape, dx)


# ---------------------------------------------------------------- painter

def _h(seed, *k) -> float:
    """Seeded 0..1. Python's int/float/tuple hash is not salted (only str is), so this is stable run to run; the
    splitmix finaliser breaks up the correlation between neighbouring keys."""
    h = hash((seed, *k)) & 0xFFFFFFFFFFFFFFFF
    h = ((h ^ (h >> 31)) * 0xBF58476D1CE4E5B9) & 0xFFFFFFFFFFFFFFFF
    return ((h ^ (h >> 29)) & 0xFFFFFFFF) / 4294967296


def _micro(f, seed, x, y, v):
    """Per-family surface: wood grain + knots, stone speckle, cloth twill."""
    if f == "wood":
        if _h(seed, x // 4, y // 4, 41) < 0.03 and (x + y) % 2 == 0:
            return v - 1.3
        return v - 0.8 if _h(seed, x, y // 3, 42) < 0.06 else v
    if f == "stone":
        return v - 0.8 if _h(seed, x, y, 43) < 0.09 else v + 0.6 if _h(seed, x, y, 44) < 0.04 else v
    if f == "cloth":
        return v - 0.7 if (x + y) % 4 == 0 and (x // 2 + y) % 2 == 0 else v
    return v


class P:
    """Pixels (x, y) -> (ramp, index) in local space: (0, 0) = feet point, y up is negative."""

    def __init__(self, seed: int, t: int = 0, n: int = 1, rec: dict | None = None):
        self.seed, self.t, self.n = seed, t, n
        self.px, self.glow, self.fam, self.shadows, self.decal, self.lights = {}, set(), {}, [], {}, []
        self.ox = self.oy = 0
        # replay cache shared by the frames of one render: static draw() calls are evaluated once (frame 0) and replayed
        # after; anything that moves runs with p.live = True. check() renders fast == slow for every animated prop.
        self.rec, self.live, self.nc, self.ops = rec, False, 0, None
        self.attach, self.seam, self.geo = {}, None, None

    @property
    def ph(self):
        return TAU * self.t / N_ANIM

    def r(self, *k) -> float:
        return _h(self.seed, *k)

    def put(self, x, y, m, i, glow=False, f=None):
        if m.__class__ is str:
            f = f or fam(m)
            m = mat(m)
        k = (math.floor(x + self.ox), math.floor(y + self.oy))
        i, top = math.floor(i + 0.5), len(m) - 1
        v = (m, 0 if i < 0 else top if i > top else i)
        self.px[k] = v
        (self.glow.add if glow else self.glow.discard)(k)
        if f:
            self.fam[k] = f
        else:
            self.fam.pop(k, None)
        if self.ops is not None:
            self.ops.append((k, v, glow, f))

    def remove(self, k):
        self.px.pop(k, None)
        self.glow.discard(k)
        self.fam.pop(k, None)

    def draw(self, shape, m, tex=None, i=None, add=0, glow=False, clip=None, plain=False):
        if len(shape) == 6:                     # SHIFT: draw (or replay) the still shape, then slide its rows
            inner, dx = shape[5]
            keep, live = (self.px, self.glow, self.fam), self.live
            self.px, self.glow, self.fam, self.live = {}, set(), {}, False
            self.draw(inner, m, tex, i, add, glow, clip, plain)
            got, self.live = (self.px, self.glow, self.fam), live
            self.px, self.glow, self.fam = keep
            for (x, y), v in got[0].items():
                k = (x + dx(y - self.oy), y)
                self.px[k] = v
                (self.glow.add if (x, y) in got[1] else self.glow.discard)(k)
                f = got[2].get((x, y))
                if f:
                    self.fam[k] = f
                else:
                    self.fam.pop(k, None)
            return
        x0, y0, x1, y1, fn = shape
        if self.rec is not None and not self.live:
            key = (x0, y0, x1, y1, fn.__code__, m if m.__class__ is str else id(m), i, add, glow, plain, self.ox, self.oy)
            n, self.nc = self.nc, self.nc + 1
            hit = self.rec.get(n)
            if hit and hit[0] == key:
                _, pxd, on, off, fad, foff = hit
                self.px.update(pxd)
                self.glow |= on
                self.glow -= off
                self.fam.update(fad)
                for k in foff & self.fam.keys():
                    del self.fam[k]
                return
            if hit is None:
                self.ops = []
            self._draw(x0, y0, x1, y1, fn, m, tex, i, add, glow, clip, plain)
            if hit is None:
                last = {k: (v, g, f) for k, v, g, f in self.ops}
                self.rec[n] = (key, {k: q[0] for k, q in last.items()}, {k for k, q in last.items() if q[1]},
                               {k for k, q in last.items() if not q[1]}, {k: q[2] for k, q in last.items() if q[2]},
                               {k for k, q in last.items() if not q[2]})
            self.ops = None
            return
        self._draw(x0, y0, x1, y1, fn, m, tex, i, add, glow, clip, plain)

    def _draw(self, x0, y0, x1, y1, fn, m, tex, i, add, glow, clip, plain):
        fm = None if plain else fam(m)
        ramp = mat(m) if m.__class__ is str else m
        top, seed, ox, oy, px, gl, fa, ops = len(ramp) - 1, self.seed, self.ox, self.oy, self.px, self.glow, self.fam, self.ops
        flr = math.floor
        for y in range(flr(y0) - 1, math.ceil(y1) + 1):
            for x in range(flr(x0) - 1, math.ceil(x1) + 1):
                if clip and not clip(x, y):
                    continue
                v = fn(x + 0.5, y + 0.5)
                if v is None:
                    continue
                v = (i if i is not None else v) + add
                if tex:
                    v = tex(x, y, v)
                    if v.__class__ is tuple:
                        self.put(x, y, v[0], v[1], glow)
                        continue
                if fm:
                    v = _micro(fm, seed, x, y, v)
                k = (flr(x + ox), flr(y + oy))
                v = flr(v + 0.5)
                q = (ramp, 0 if v < 0 else top if v > top else v)
                px[k] = q
                (gl.add if glow else gl.discard)(k)
                if fm:
                    fa[k] = fm
                else:
                    fa.pop(k, None)
                if ops is not None:
                    ops.append((k, q, glow, fm))

    def shadow(self, cx, cy, rx, ry):
        self.shadows.append((cx + 2 + self.ox, cy + self.oy, rx, ry))   # light top-left -> shadow leans right

    def flame(self, cx, by, w, h, k=0, light=True):
        """Animated flame tongue (glows: no outline) + an ember. Loops over N_ANIM frames."""
        ph = self.ph
        if light:
            self.lights.append((cx + self.ox, by - h * 0.5 + self.oy, max(1.5, h / 5)))
        h *= 1 + 0.14 * math.sin(ph * 2 + k)
        for y in range(math.floor(by - h - 1), math.ceil(by) + 1):
            u = (by - y - 0.5) / h
            if not 0 <= u <= 1:
                continue
            sway = math.sin(ph + k * 1.7 + u * 2.6) * u * w * 0.3
            hw = w / 2 * (1 - u) ** 0.7 * min(1.0, 0.6 + u * 2.4) * (1 + 0.1 * math.sin(ph * 2 + k + u * 5))
            for x in range(math.floor(cx - w), math.ceil(cx + w) + 1):
                d = abs(x + 0.5 - cx - sway) / max(hw, 0.01)
                if d <= 1:
                    q = max(d, u)
                    self.put(x, y, FIRE, 0 if q < 0.35 else 1 if q < 0.62 else 2 if q < 0.85 else 3, glow=True)
        e = (self.t + k * 3) % N_ANIM
        self.put(cx + math.sin(k * 3 + e) * w * 0.4, by - h - 1 - e * 1.2, FIRE, 1 + e // 3, glow=True)

    def rivets(self, pts, m="iron"):
        for x, y in pts:
            self.put(x, y, m, 5)
            self.put(x, y + 1, m, 1)


# ---------------------------------------------------------------- textures (tex(x, y, i) -> i | (ramp, i))

def t_speckle(seed, amt=0.12):
    return lambda x, y, i: i - 1 if _h(seed, x, y) < amt else i + 1 if _h(seed, y, x) < amt * 0.5 else i


def t_planks(ax=None, ay=None, every=4, shift=0):
    """Plank seams every `every` px (vertical if ax is set, horizontal if ay is set) with a lit edge after each seam."""
    def f(x, y, i):
        k = ((x - ax) if ax is not None else (y - ay)) + shift
        return i - 1.4 if k % every == 0 else i + 0.6 if k % every == 1 else i
    return f


def t_stone(seed, x0=0, y0=0, rh=7, bl=11, mortar=None):
    """Courses of blocks: dark mortar, lit block tops, varied faces."""
    def f(x, y, i):
        lx, ly = x - x0, y - y0
        row = ly // rh
        off = int(_h(seed, row, 7) * bl)
        col = (lx + off) // bl
        if ly % rh == 0 or (lx + off) % bl == 0:
            return (mortar, i - 1) if mortar else i - 1.6
        v = _h(seed, row, col)
        return i + (1 if ly % rh == 1 else 0) + (-1 if v < 0.22 else 0.6 if v > 0.86 else 0)
    return f


def t_brick(seed, x0=0, y0=0):
    def f(x, y, i):
        lx, ly = x - x0, y - y0
        off = 4 if (ly // 4) % 2 else 0
        if ly % 4 == 0 or (lx + off) % 9 == 0:
            return "mortar", i - 0.6
        return i + (-1 if _h(seed, ly // 4, (lx + off) // 9) < 0.25 else 0)
    return f


def t_log(y0=0, rh=6):
    def f(x, y, i):
        k = (y - y0) % rh
        return i + (-2 if k == 0 else 1 if k == 1 else -1 if k == rh - 1 else 0)
    return f


def t_folds(x0, every=5):
    """Hanging cloth: soft vertical folds."""
    return lambda x, y, i: i + (0.7 if (x - x0) % every == 1 else -0.8 if (x - x0) % every == every - 1 else 0)


def t_roof(kind, seed, y0):
    if kind == "thatch":
        def f(x, y, i):
            k = (y - y0) % 9
            return i + (-1.5 if k == 8 else -0.8 if _h(seed, x, (y - y0) // 3) < 0.25 else 0.6 if k < 2 else 0)
    elif kind == "tile":
        def f(x, y, i):
            k, off = (y - y0) % 5, 3 if ((y - y0) // 5) % 2 else 0
            return i + (-1.6 if k == 4 else -1 if (x + off) % 6 == 0 else 0.8 if k == 0 else 0)
    elif kind == "slate":
        def f(x, y, i):
            k, row = (y - y0) % 4, (y - y0) // 4
            off = int(_h(seed, row) * 8)
            return i + (-1.5 if k == 3 else -1 if (x + off) % 8 == 0 else -0.6 if _h(seed, row, (x + off) // 8) < 0.2 else 0)
    else:                                                        # wood shingles
        def f(x, y, i):
            k, row = (y - y0) % 6, (y - y0) // 6
            off = int(_h(seed, row) * 7)
            return i + (-1.6 if k == 5 else -1.2 if (x + off) % 7 == 0 else 0.7 if k == 0 else 0)
    return f


# ---------------------------------------------------------------- pixel-set helpers (states + traits)

def _bounds(px):
    xs, ys = [k[0] for k in px], [k[1] for k in px]
    return min(xs), min(ys), max(xs), max(ys)


def _bb(p):
    return _bounds(p.px) if p.px else (0, 0, 0, 0)


def _solid(p):
    return sorted(k for k in p.px if k not in p.glow)


def _top_edges(p):
    return sorted(k for k in p.px if (k[0], k[1] - 1) not in p.px and k not in p.glow)


def _bottom_edges(p, above=-3):
    return sorted(k for k in p.px if (k[0], k[1] + 1) not in p.px and k not in p.glow and k[1] < above)


@lru_cache(maxsize=1 << 18)
def _vn(seed, x, y, sc=4):
    """Smooth value noise 0..1 (patches of moss, rust, rot)."""
    gx, gy = x / sc, y / sc
    ix, iy = math.floor(gx), math.floor(gy)
    fx, fy = gx - ix, gy - iy
    a, b, c, d = (_h(seed, ix + i, iy + j, 99) for i, j in ((0, 0), (1, 0), (0, 1), (1, 1)))
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def _patch(p, m, amt, sc=4, salt=0, only=None, add=0):
    for (x, y) in _solid(p):
        if (only is None or only((x, y))) and _vn(p.seed + salt, x, y, sc) < amt:
            p.put(x, y, m, p.px[(x, y)][1] + add)


def _darken(p, d=1):
    for k in _solid(p):
        m, i = p.px[k]
        p.px[k] = (m, max(0, i - d))


ATTACH = ("front", "top", "lock", "eyes", "mouth", "seal", "base")


def _at(p, key):
    """Attach point (cx, cy, half w, half h) in local px where traits land: front face, top, lock, eyes, mouth, seal,
    base. Props with a thin or odd body (statue, pillar, tree, door ...) set p.attach; the rest use the bounding box."""
    if key in p.attach:
        return p.attach[key]
    if key == "seal":
        return _at(p, "front")
    x0, y0, x1, y1 = _bb(p)
    hw, hh, cx = (x1 - x0) / 2, (y1 - y0) / 2, (x0 + x1) / 2
    return {"front": (cx, y0 + (y1 - y0) * 0.55, hw, hh), "top": (cx, y0, hw, 2), "lock": (cx, y0 + (y1 - y0) * 0.6, hw, hh),
            "eyes": (cx, y0 + (y1 - y0) * 0.3, hw, hh), "mouth": (cx, y0 + (y1 - y0) * 0.4, hw, hh), "base": (0, 0, hw, 2)}[key]


def _front(p):
    return _at(p, "front")


def _crack(p, n, m="coal", i=0, glow=False, salt=0, length=9):
    pts = _solid(p)
    if not pts:
        return
    x0, y0, x1, y1 = _bb(p)
    for k in range(n):
        x, y = pts[int(_h(p.seed, k, salt, 1) * len(pts))]
        y = min(y, y0 + (y1 - y0) // 2)
        for j in range(length):
            if (x, y) in p.px:
                p.put(x, y, m, i, glow)
                if not glow and (x + 1, y) in p.px and (x + 1, y) not in p.glow:
                    mm, ii = p.px[(x + 1, y)]
                    p.px[(x + 1, y)] = (mm, min(len(mm) - 1, ii + 1))
            r = _h(p.seed, k, j, salt, 2)
            x, y = x + (-1 if r < 0.3 else 1 if r > 0.7 else 0), y + 1


RUNES = (("010", "111", "010", "010", "010"), ("101", "101", "010", "101", "101"), ("110", "101", "110", "101", "110"),
         ("111", "100", "111", "001", "111"), ("010", "101", "111", "101", "101"), ("100", "110", "101", "110", "100"))


def _glyphs(p, ramp, n, salt=0):
    cx, cy, hw, hh = _front(p)
    for k in range(n):
        gx = round(cx - (n - 1) * 3 + k * 6 - 1)
        gy = round(cy - 3 + (k % 2) * 2)
        g = RUNES[int(_h(p.seed, k, salt, 3) * len(RUNES))]
        on = [(gx + i, gy + j) for j, row in enumerate(g) for i, c in enumerate(row) if c == "1"]
        if all(q in p.px for q in on):
            for q in on:
                p.put(*q, ramp, 4 + ((p.t + k) % 4 < 2), glow=True)


def _motes(p, ramp, n, rise=1.0, spread=1.0, idx=(1, 2, 3), salt=0, period=N_ANIM):
    x0, y0, x1, y1 = _bb(p)
    w = (x1 - x0) * spread
    for k in range(n):
        ph = (p.t + k * 3 + int(_h(p.seed, k, salt) * period)) % period
        x = (x0 + x1) / 2 - w / 2 + _h(p.seed, k, salt, 5) * w + math.sin(ph + k) * 0.8
        y = y0 + (y1 - y0) * (0.2 + 0.6 * _h(p.seed, k, salt, 6)) - ph * rise * 2
        p.put(x, y, ramp, idx[min(len(idx) - 1, ph * len(idx) // period)], glow=True)


def _webs(p, n):
    x0, y0, x1, y1 = _bb(p)
    for c, sx in list(((x0, 1), (x1, -1)))[:n]:
        col = [y for (x, y) in p.px if x == c + sx * 1 and (x, y) not in p.glow]
        if not col:
            continue
        cy, R = min(col), 6 + n
        for a in (0.0, 0.5, 1.0, 1.45):
            for j in range(R):
                q = (round(c + sx * (1 + j * math.cos(a))), round(cy + j * math.sin(a)))
                if q in p.px:
                    p.put(*q, WEB, 0, glow=True)
        for rr in (3, 6):
            for k in range(8):
                a = k / 7 * 1.45
                q = (round(c + sx * (1 + rr * math.cos(a))), round(cy + rr * math.sin(a)))
                if q in p.px and (q[0] + q[1]) % 2 == 0:
                    p.put(*q, WEB, 0, glow=True)


def _eyes(p, cx, cy, blink, look=0, gap=3, m=WEB, pupil=VOID):
    for ex in (cx - gap, cx + gap - 2):
        ex = round(ex)
        if blink:
            for dx in range(3):
                p.put(ex + dx, cy, VOID, 0, glow=True)
            continue
        for dx in range(3):
            p.put(ex + dx, cy - 1, VOID, 0, glow=True)
            for dy in (0, 1):
                p.put(ex + dx, cy + dy, m, 0, glow=True)
        p.put(ex + 1 + look, cy, pupil, 0, glow=True)
        p.put(ex + 1 + look, cy + 1, pupil, 0, glow=True)


def _drips(p, m, n, salt=0, fall=True):
    edges = _bottom_edges(p)
    for k in range(min(n, len(edges))):
        x, y = edges[int(_h(p.seed, k, salt, 7) * len(edges))]
        p.put(x, y + 1, m, 3, glow=True)
        if fall:
            d = (p.t + k * 3) % N_ANIM
            if y + 2 + d * 2 < 0:
                p.put(x, y + 2 + d * 2, m, 4, glow=True)


# ---------------------------------------------------------------- states (old tags, still supported)

def _broken(p, keep=0.55):
    if not p.px:
        return
    x0, y0, x1, y1 = _bounds(p.px)
    h, cx = y1 - y0 + 1, (x0 + x1) / 2
    base = y0 + h * (1 - keep)
    rub = [m for (x, y), (m, i) in p.px.items() if (x, y) not in p.glow] or [mat("stone")]
    m = max(set(rub), key=rub.count)
    for (x, y) in list(p.px):
        u = x / 7
        n = _h(p.seed, math.floor(u), 3) * (1 - u % 1) + _h(p.seed, math.floor(u) + 1, 3) * (u % 1)
        if y < base + (n - 0.5) * h * 0.3 + (_h(p.seed, x, 4) < 0.3) * 2 + (x - cx) * 0.35:
            p.remove((x, y))
    for k in range(3 + int(p.r(9) * 3)):
        side = -1 if k % 2 else 1
        bx = cx + side * ((x1 - x0) / 2 + 1 + p.r(k, 1) * 6)
        p.draw(BALL(bx, -2, 2 + p.r(k, 2) * 2, 1.5 + p.r(k, 3)), m)


def _snowy(p, amt=1.0):
    for (x, y) in _top_edges(p):
        if p.r(x, y, 0) > amt:
            continue
        p.put(x, y, SNOW, 5)
        if (x, y + 1) in p.px and (x, y + 1) not in p.glow and p.r(x, y, 1) < 0.6:
            p.put(x, y + 1, SNOW, 4)
        if p.r(x, y, 2) < 0.3:
            p.put(x, y - 1, SNOW, 5)


def _mossy(p, L=2):
    if not p.px:
        return
    y1 = _bounds(p.px)[3]
    for (x, y) in _top_edges(p):
        if p.r(x, y, 4) < 0.35 + 0.15 * L:
            p.put(x, y, MOSS, 3 + (p.r(x, y, 5) < 0.4))
            if (x, y + 1) in p.px and p.r(x, y, 6) < 0.2 + 0.12 * L:
                p.put(x, y + 1, MOSS, 2)
    for (x, y), _ in list(p.px.items()):
        if y > y1 - 3 - 2 * L and (x, y) not in p.glow and p.r(x, y, 7) < 0.1 * L:
            p.put(x, y, MOSS, 2 + (p.r(x, y, 8) < 0.5))


def _bloody(p, n=3, m=BLOOD, pool=True):
    pts = _solid(p)
    if not pts:
        return
    for k in range(n):
        cx, cy = pts[int(p.r(k, 11) * len(pts))]
        rr = 1.2 + p.r(k, 12) * 1.6
        for y in range(cy - 3, cy + 7):
            for x in range(cx - 3, cx + 4):
                hit = math.hypot(x - cx, y - cy) <= rr or (x == cx and cy < y <= cy + 2 + k)   # splat + drip
                if (x, y) in p.px and (x, y) not in p.glow and hit and p.r(x, y, 13) < 0.85:
                    p.put(x, y, m, 1 + (p.r(x, y, 14) < 0.4))
    if pool:
        for y in range(-2, 4):
            for x in range(-8, 12):
                if ((x - 2) / (6 + n)) ** 2 + ((y - 0.5) / 2.4) ** 2 <= 1:
                    p.decal[(x, y)] = mat(m)[1 + (x + y) % 2]


def _burning(p, L=2):
    if not p.px:
        return
    for (x, y) in _solid(p):
        m, i = p.px[(x, y)]
        p.put(x, y, CHAR, 1) if _h(p.seed, x // 3, y // 3, 21) < 0.04 * L else p.put(x, y, m, i - 1, f=p.fam.get((x, y)))
    tops = {}
    for (x, y) in _top_edges(p):
        tops[x] = min(tops.get(x, y), y)
    xs = sorted(tops)
    for k, x in enumerate(xs[int(p.r(22) * 4)::max(3, 10 - 2 * L)]):
        p.flame(x + 0.5, tops[x] + 3, 4 + p.r(k, 23) * 2 + L, (5 + p.r(k, 24) * 5) * (0.6 + 0.3 * L), k, light=k % 3 == 0)


STATES = {"broken": _broken, "mossy": _mossy, "snowy": _snowy}
STATE_ORDER = ("broken", "mossy", "snowy")


# ---------------------------------------------------------------- finishing + assembly

N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))


def _finish(p, wear=0.035, changed=None):
    """Corner chips, contact darkening, speculars, outer outline, two-tone shadow -> {(x, y): rgba}.
    Every output pixel depends only on its 2-px neighbourhood, so with a replay cache the later frames re-finish only
    the pixels around what changed since frame 0."""
    px, glow, fa, dec, seam = p.px, p.glow, p.fam, p.decal, p.seam
    sh = {}
    for cx, cy, rx, ry in p.shadows:
        for y in range(math.floor(cy - ry), math.ceil(cy + ry) + 1):
            for x in range(math.floor(cx - rx), math.ceil(cx + rx) + 1):
                d = ((x + 0.5 - cx) / rx) ** 2 + ((y + 0.5 - cy) / ry) ** 2
                if d <= 1 and sh.get((x, y)) is not SHADOW_CORE:
                    sh[(x, y)] = SHADOW_CORE if d < 0.4 else SHADOW
    seed = p.seed

    def chipped(k):
        x, y = k
        return wear and y < -2 and fa.get(k) in ("wood", "stone") and             ((x + 1, y) not in px) + ((x - 1, y) not in px) + ((x, y + 1) not in px) + ((x, y - 1) not in px) >= 2             and _h(seed, x, y, 77) < wear * 6

    def solid(k):
        return k in px and not chipped(k)

    def cell(q):
        x, y = q
        if solid(q):
            m, i = px[q]
            if q in glow:
                return (*m[i], 255)
            if y >= -2 and not solid((x, y + 1)):                # contact darkening (ambient occlusion)
                i = max(0, i - 1)
            if fa.get(q) in ("metal", "glass") and (i >= 3 and not solid((x - 1, y)) and not solid((x, y - 1))
                                                    or i == 5 and _h(seed, x, y, 78) < 0.35):
                return tuple(round(c + (255 - c) * 0.7) for c in m[min(5, len(m) - 1)]) + (255,)
            return (*m[i], 255)
        if seam and not seam[0] <= x <= seam[1]:                 # tiling props (fences): no outline at the joins
            return dec.get(q) and (*dec[q], 255) or sh.get(q)
        for dx, dy in N4:                                        # outline: first solid non-glow neighbour, fixed order
            n = (x - dx, y - dy)
            if n not in glow and solid(n):
                return (*_dark(px[n][0][0]), 255)
        if q in dec:
            return (*dec[q], 255)
        return sh.get(q)

    rec = p.rec
    base = rec.get("fin") if rec is not None else None
    if base and base[1] == sh and base[3] == wear:
        px0, gl0, fa0, out = base[0][0], base[0][1], base[0][2], dict(base[4])
        if changed is not None:                                  # the caller knows which pixels can differ
            ch = set(changed)
        else:
            ch = {k for k, v in px.items() if px0.get(k) != v} | {k for k in px0 if k not in px}
            ch |= glow ^ gl0
            ch |= {k for k, v in fa.items() if fa0.get(k) != v} | {k for k in fa0 if k not in fa}
        dec0 = base[2]
        ch |= {k for k, v in dec.items() if dec0.get(k) != v} | (dec0.keys() - dec.keys())
        region = set()
        for x, y in ch:
            for dy in (-2, -1, 0, 1, 2):
                for dx in range(-2 + abs(dy), 3 - abs(dy)):
                    region.add((x + dx, y + dy))
        for q in region:
            c = cell(q)
            if c:
                out[q] = c
            else:
                out.pop(q, None)
        out = _Lay(out)
        out.diff = region                                        # _assemble: only these can differ from frame 0
        return out
    cand = set(sh) | set(dec)
    for x, y in px:
        cand.update(((x, y), (x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)))
    out = {}
    for q in cand:
        c = cell(q)
        if c:
            out[q] = c
    if rec is not None and "fin" not in rec:
        rec["fin"] = ((dict(px), set(glow), dict(fa)), sh, dict(dec), wear, dict(out))   # a copy: auras are added to out
    return out


class _Lay(dict):
    """A finished frame that knows which pixels may differ from frame 0 (.diff)."""
    diff = None


def _assemble(layers: list, fw: int, fh: int) -> dict:
    from operator import itemgetter
    ys = itemgetter(1)
    lays = [lay for lay in layers if lay] or [{(0, 0): 0}]
    minx, maxx = min(min(lay)[0] for lay in lays), max(max(lay)[0] for lay in lays)
    miny, maxy = min(min(map(ys, lay)) for lay in lays), max(max(map(ys, lay)) for lay in lays)
    half = max(-minx, maxx + 1, fw * TILE // 2)
    top, bot = max(-miny, fh * TILE - PAD), max(maxy + 1, PAD)
    w, h = 2 * half, top + bot
    imgs, CLEAR = [], (0, 0, 0, 0)
    for n, lay in enumerate(layers):
        if n == 0:
            img = [[CLEAR] * w for _ in range(h)]
            for (x, y), c in lay.items():
                img[y + top][x + half] = c
        else:                                                    # later frames: frame 0 + what changed
            l0, img = layers[0], [r[:] for r in imgs[0]]
            if getattr(lay, "diff", None) is not None:
                for k in lay.diff:
                    if k in lay or k in l0:
                        img[k[1] + top][k[0] + half] = lay.get(k, CLEAR)
                imgs.append(img)
                continue
            for (x, y), c in lay.items():
                if l0.get((x, y)) != c:
                    img[y + top][x + half] = c
            for k in l0.keys() - lay.keys():
                img[k[1] + top][k[0] + half] = CLEAR
        imgs.append(img)
    return {"image": imgs[0], "images": imgs, "frames": len(imgs), "footprint": (fw, fh), "anchor": (half, top),
            "tile_origin": (half - fw * TILE // 2, top - fh * TILE + PAD)}


def _apply_fx(lay: dict, body: set, tags: list, t: int, n: int, seed: int) -> None:
    """Hug the prop's mask with an effect.py aura (glow, smoke, sparks, bubbles ...): called, not copied."""
    if not body:
        return
    xs, ys = [k[0] for k in lay], [k[1] for k in lay]
    m = 12
    x0, y0 = min(xs) - m, min(ys) - m
    S = max(max(xs) - min(xs), max(ys) - min(ys)) + 2 * m + 1
    img = [[(0, 0, 0, 0)] * S for _ in range(S)]
    for (x, y), c in lay.items():
        img[y - y0][x - x0] = c if c[3] == 255 else (0, 0, 0, 0)
    sp = E.build(tags + [f"seed:{seed % 997}"])
    out = E.on_character(sp, img, t * sp["frames"] // n, "down", body_mask={(x - x0, y - y0) for (x, y) in body})
    for y in range(S):
        for x in range(S):
            if out[y][x] != img[y][x] and out[y][x][3]:
                lay[(x + x0, y + y0)] = out[y][x]


# ---------------------------------------------------------------- props: furniture

class O:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def _barrel(p, o):
    s, m = o.s, o.mat or "wood.oak"
    r, h = 9 * s, 20 * s
    e = r * 0.42
    p.shadow(0, 0, r + 2, 3)
    cyl = CYL(0, -e, r, h)
    p.draw(cyl, m, tex=lambda x, y, i: i - 1.2 if x % 4 == 0 and y > -h else i + 0.5 if x % 4 == 1 and y > -h else i)
    hoops = (0.15, 0.5, 0.85) if o.variant == "banded" else (0.2, 0.8)
    for yy in hoops:
        p.draw(cyl, "iron", clip=lambda x, y, yy=yy: -h * yy - e - 1 <= y < -h * yy - e + 1, add=-0.3)
    p.rivets([(-r + 2, round(-h * hoops[0] - e)), (r - 3, round(-h * hoops[-1] - e))])
    if o.open > 0.5:
        p.draw(BALL(0, -h - e, r * 0.8, e * 0.8, 1, 3), "brew" if p.r(3) < 0.4 else "water")
        p.put(-2, -h - e - 1, WEB, 0, glow=True)
    else:
        p.draw(BALL(0, -h - e, r * 0.75, e * 0.75), m, i=3, tex=t_planks(ax=0, every=3))
    p.attach.update(front=(0, -h / 2 - e, r - 2, h / 2 - 2), lock=(0, -h * 0.5 - e, r - 2, 3), eyes=(0, -h * 0.72 - e, r - 2, 3),
                    mouth=(0, -h * 0.85 - e, r, 2), top=(0, -h - e, r, 2))


def _crate(p, o):
    s, m = o.s, o.mat or "wood.tan"
    w, h, top = 22 * s, 22 * s, 7 * s
    p.shadow(0, 0, w / 2 + 2, 3)
    p.draw(BOX(-w / 2, -h, w, h, top), m, tex=t_planks(ay=round(-h + top), every=5))
    v = o.variant or "x"
    if v in ("x", "brace"):
        p.draw(LINE(-w / 2 + 2, -2, w / 2 - 2, -h + top + 2, 2, 4), m)
    if v == "x":
        p.draw(LINE(-w / 2 + 2, -h + top + 2, w / 2 - 2, -2, 2, 3.4), m)
    for yy in (-h + top, -2):
        p.draw(BOX(-w / 2, yy, w, 2), m, i=4)
    p.draw(BOX(-w / 2, -h, w, top), m, tex=t_planks(ax=round(-w / 2), every=5))
    p.rivets([(-w / 2 + 1, -h + top + 1), (w / 2 - 2, -h + top + 1), (-w / 2 + 1, -3), (w / 2 - 2, -3)])
    if v == "stencil":
        for dx, dy in ((0, 0), (1, 0), (0, 1), (2, 1), (1, 2)):
            p.put(-2 + dx, -h / 2 + dy, "coal", 1)
    p.attach.update(front=(0, -(h - top) / 2 - 1, w / 2 - 3, (h - top) / 2 - 1), mouth=(0, -h + top, w / 2, 2),
                    eyes=(0, -h + top + 4, w / 2 - 3, 3), top=(0, -h, w / 2, 2))


def _chest(p, o):
    s, m, op = o.s, o.mat or "wood.oak", o.open
    band = "steel" if m in ("gold", "golden") else "gold"
    w, h = 24 * s, 12 * s
    p.shadow(0, 0, w / 2 + 2, 3)
    flat = p.r(5) < 0.35
    if op > 0.05:                                               # lid swings up and back
        lh = 13 * s * op
        p.draw(BOX(-w / 2 + 1, -h - lh - 2, w - 2, lh + 2), m, i=2, tex=t_planks(ay=0, every=4))
        p.draw(BOX(-w / 2 + 1, -h - lh - 3, w - 2, 2), band, i=4)
    p.draw(BOX(-w / 2, -h, w, h), m, tex=t_planks(ay=0, every=4))
    if op > 0.05:
        p.draw(BOX(-w / 2 + 2, -h - 1, w - 4, 4), "coal", i=1, plain=True)
        if op > 0.5:
            for k in range(9):
                p.draw(BALL(-w / 2 + 5 + p.r(k) * (w - 10), -h + 1 - p.r(k, 1) * 3 * op, 2.2, 1.6), "gold")
            p.put(-3, -h - 2, "ruby", 5)
    elif flat:
        p.draw(BOX(-w / 2, -h - 6 * s, w, 6 * s, 4 * s), m, tex=t_planks(ax=0, every=5))
    else:
        p.draw(BALL(0, -h, w / 2, 7 * s, 2, 5), m, clip=lambda x, y: y < -h, tex=t_planks(ax=0, every=5))
    for bx in (-w / 2 + 3, w / 2 - 5):
        p.draw(BOX(bx, -h - 8 * s, 2, h + 8 * s), band, clip=lambda x, y: (x, y) in p.px and y > -h - 8 * s)
        p.rivets([(bx, -h + 2), (bx, -3)], band)
    for cx in (-w / 2, w / 2 - 2):
        p.draw(BOX(cx, -4, 2, 4), band, i=3)
    if op <= 0.05:
        p.draw(BOX(-2, -h - 1, 4, 5), band, i=4)
        p.put(0, -h + 2, "coal", 0)
    p.attach.update(front=(0, -h / 2, w / 2 - 4, h / 2), lock=(0, -h + 3, 4, 3), mouth=(0, -h, w / 2, 3),
                    eyes=(0, -h - 4 * s, w / 2, 3), top=(0, -h - 7 * s, w / 2, 2))


def _table(p, o):
    s, m = o.s, o.mat or "wood.oak"
    if o.variant == "round":
        p.shadow(0, 0, 18 * s, 4)
        p.draw(BOX(-3, -14 * s, 6, 14 * s), m, i=2)
        p.draw(BOX(-8, -2, 16, 2), m, i=2)
        p.draw(CYL(0, -14 * s, 18 * s, 3, 8 * s), m, tex=t_planks(ax=0, every=6))
        return
    w, d = 52 * s, 16 * s
    p.shadow(0, 0, w / 2 + 2, 4)
    for lx in (-w / 2 + 3, w / 2 - 6):
        p.draw(BOX(lx, -14 * s, 3, 14 * s), m, i=2)
    p.draw(BOX(-w / 2, -14 * s - d - 4, w, d + 4, d), m, tex=t_planks(ay=0, every=5, shift=1))
    if o.variant == "cloth" or (o.variant is None and p.r(6) < 0.3):
        p.draw(BOX(-w / 2 + 6, -14 * s - d - 4, 14, d + 7, d), "cloth.white", tex=t_folds(0, 4))


def _chair(p, o):
    s, m = o.s, o.mat or "wood.oak"
    p.shadow(0, 0, 9, 3)
    f = o.facing
    cush = ["cloth.red", "cloth.green", "cloth.navy"][int(p.r(9) * 3)] if p.r(8) < 0.5 else None
    if f == "north":                                              # seen from behind: the back panel faces us
        for lx in (-7, 4):
            p.draw(BOX(lx * s, -12 * s, 3, 12 * s), m, i=2)
        p.draw(BOX(-8 * s, -15 * s, 16 * s, 4, 3), m)
        p.draw(BOX(-8 * s, -30 * s, 16 * s, 20 * s, 2), m, tex=t_planks(ax=round(-8 * s), every=4))
        p.draw(BOX(-8 * s, -31 * s, 16 * s, 2), m, i=4)
        return
    if f == "east":                                               # side on, facing right: backrest on the left
        for lx in (-6, 3):
            p.draw(BOX(lx * s, -10 * s, 2.5, 10 * s), m, i=2 + (lx > 0))
        p.draw(BOX(-7 * s, -13 * s, 13 * s, 4, 2), m)
        if cush:
            p.draw(BOX(-5 * s, -14 * s, 10 * s, 2, 1), cush)
        p.draw(BOX(-7 * s, -30 * s, 3, 18 * s), m, i=3.4)
        for k in range(2):
            p.draw(BOX(-7 * s, -27 * s + k * 6, 3, 2), m, i=4.4)
        return
    for lx in (-7, 4):
        p.draw(BOX(lx * s, -10 * s, 3, 10 * s), m, i=2)
    p.draw(BOX(-8 * s, -28 * s, 16 * s, 3), m)
    for lx in (-7, 4):
        p.draw(BOX(lx * s, -28 * s, 3, 15 * s), m, i=3)
    for k in range(1 + int(p.r(7) * 2)):
        p.draw(BOX(-5 * s, -24 * s + k * 4, 10 * s, 2), m, i=3)
    p.draw(BOX(-8 * s, -13 * s, 16 * s, 4, 2), m)
    if cush:
        p.draw(BOX(-7 * s, -14 * s, 14 * s, 3, 2), cush)


def _stool(p, o):
    s, m = o.s, o.mat or "wood.oak"
    p.shadow(0, 0, 8, 3)
    for lx in (-6, 0, 5):
        p.draw(LINE(lx * 0.4 * s, -10 * s, lx * s, 0, 2, 2 if lx > 0 else 3), m)
    p.draw(CYL(0, -10 * s, 8 * s, 3), m)


def _bed(p, o):
    s, m, cl = o.s, "wood.oak", o.mat or "cloth.red"
    w = 28 * s
    if o.facing == "east":                                        # lying across: head on the left (west)
        L = 60 * s
        p.shadow(0, 0, L / 2 + 2, 5)
        p.draw(BOX(-L / 2, -26 * s, L, 26 * s, 20 * s), m)
        p.draw(BOX(-L / 2 + 6, -25 * s, L - 8, 20 * s, 18 * s), "plaster", i=4)
        p.draw(BALL(-L / 2 + 13 * s, -16 * s, 6 * s, 7 * s, 3, 5), "plaster")
        p.draw(BOX(-L / 2 + 22 * s, -26 * s, L - 24 * s, 22 * s, 18 * s), cl, tex=lambda x, y, i: i - 1 if x % 6 == 0 else i)
        p.draw(BOX(-L / 2 + 21 * s, -26 * s, 3, 22 * s, 18 * s), cl, i=5)
        p.draw(BOX(-L / 2, -40 * s, 5, 40 * s, 3), m, tex=t_planks(ay=0, every=4))   # headboard
        p.draw(BOX(L / 2 - 4, -30 * s, 4, 30 * s, 3), m)                                # footboard
        return
    p.shadow(0, 0, w / 2 + 2, 4)
    if o.facing == "north":                                       # head towards us: the headboard hides the pillow
        p.draw(BOX(-w / 2, -58 * s, w, 16 * s, 3), m)
        p.draw(BOX(-w / 2, -48 * s, w, 48 * s, 42 * s), m)
        p.draw(BOX(-w / 2 + 1, -46 * s, w - 2, 30 * s, 30 * s), cl, tex=lambda x, y, i: i - 1 if y % 6 == 0 else i)
        p.draw(BOX(-w / 2 + 2, -18 * s, w - 4, 10 * s, 10 * s), "plaster", i=4)
        p.draw(BOX(-w / 2, -22 * s, w, 22 * s, 3), m, tex=t_planks(ax=0, every=4))
        return
    p.draw(BOX(-w / 2, -58 * s, w, 16 * s, 3), m, tex=t_planks(ax=0, every=4))
    p.draw(BOX(-w / 2, -48 * s, w, 48 * s, 42 * s), m)
    p.draw(BOX(-w / 2 + 2, -46 * s, w - 4, 40 * s, 40 * s), "plaster", i=4)
    p.draw(BALL(0, -40 * s, w / 2 - 4, 4 * s, 3, 5), "plaster")
    p.draw(BOX(-w / 2 + 1, -32 * s, w - 2, 30 * s, 26 * s), cl, tex=lambda x, y, i: i - 1 if y % 6 == 0 else i)
    p.draw(BOX(-w / 2 + 1, -33 * s, w - 2, 3), cl, i=5)


def _fourposter(p, o):
    s, m, cl = o.s, o.mat or "wood.walnut", "cloth.maroon"
    w = 56 * s
    p.shadow(0, 0, w / 2 + 3, 5)
    for px_ in (-w / 2, w / 2 - 4):
        p.draw(BOX(px_, -96 * s, 4, 44 * s), m)                     # back posts
    p.draw(BOX(-w / 2 + 2, -80 * s, w - 4, 34 * s, 3), m, tex=t_planks(ax=0, every=7))       # tall headboard
    p.draw(BALL(0, -70 * s, 9 * s, 6 * s, 2, 4), m, add=0.6)
    p.draw(RING(0, -70 * s, 6 * s, 4 * s, 1, 1.5), m)
    p.draw(BOX(-w / 2, -50 * s, w, 50 * s, 44 * s), m)
    p.draw(BOX(-w / 2 + 2, -48 * s, w - 4, 42 * s, 42 * s), "plaster", i=4)
    for cx in (-w / 4, w / 4):
        p.draw(BALL(cx, -42 * s, w / 4 - 3, 4 * s, 3, 5), "plaster")
    p.draw(BOX(-w / 2 + 1, -34 * s, w - 2, 32 * s, 28 * s), cl, tex=t_folds(0, 7))
    p.draw(BOX(-w / 2 + 1, -35 * s, w - 2, 3), "gold", i=4)
    for px_ in (-w / 2, w / 2 - 4):
        p.draw(BOX(px_, -96 * s, 4, 96 * s), m)                     # front posts
        p.draw(BALL(px_ + 2, -97 * s, 2.5, 2.5), "gold")
    p.draw(BOX(-w / 2 - 2, -100 * s, w + 4, 10 * s, 4), cl, tex=t_folds(0, 6))
    for k, cx in enumerate((-w / 2 + 2, w / 2 - 8)):
        p.draw(POLY([(cx, -90 * s), (cx + 6, -90 * s), (cx + 6 - 3 * (k * 2 - 1) * 0, -40 * s), (cx + (3 if k == 0 else 0), -36 * s)], 3),
               cl, tex=t_folds(round(cx), 3))


def _bookshelf(p, o):
    s, m = o.s, o.mat or "wood.oak"
    w, h = 30 * s, 44 * s
    p.shadow(0, 0, w / 2 + 2, 3)
    if o.facing == "north":                                       # the plain plank back
        p.draw(BOX(-w / 2, -h, w, h, 5), m, tex=t_planks(ax=round(-w / 2), every=5))
        return
    if o.facing == "east":                                        # side panel; the spines show along the right edge
        p.draw(BOX(-6 * s, -h, 10 * s, h, 5), m, tex=t_planks(ay=0, every=9))
        cols = ["cloth.red", "cloth.blue", "cloth.green", "leather", "cloth.navy"]
        for row in range(3):
            y1 = -h + 6 + (row + 1) * (h - 8) / 3 - 2
            for k in range(round((h - 8) / 3) - 3):
                if p.r(row, k, 7) < 0.85:
                    p.put(4 * s, y1 - 1 - k, cols[int(p.r(row, k // 3, 8) * len(cols))], 3 + (k % 3 == 0))
            p.draw(BOX(4 * s, y1, 2, 2), m, i=4)
        return
    p.draw(BOX(-w / 2, -h, w, h, 5), m)
    cols = ["cloth.red", "cloth.blue", "cloth.green", "cloth.maroon", "cloth.navy", "cloth.yellow", "leather", "cloth.purple"]
    for row in range(3):
        y1 = -h + 6 + (row + 1) * (h - 8) / 3 - 2
        p.draw(BOX(-w / 2 + 3, y1 - (h - 8) / 3 + 3, w - 6, (h - 8) / 3 - 3), "coal", i=0, plain=True)
        x = -w / 2 + 3
        while x < w / 2 - 4:
            bw = 2 + int(p.r(row, x, 1) * 2)
            bh = (h - 8) / 3 - 4 - int(p.r(row, x, 2) * 4)
            if p.r(row, x, 3) < 0.86:
                lean = p.r(row, x, 5) < 0.08
                c = cols[int(p.r(row, x, 4) * len(cols))]
                p.draw(BOX(x, y1 - bh + lean, min(bw, w / 2 - 3 - x), bh - lean), c,
                       tex=lambda xx, yy, i, x=x, bh=bh, y1=y1: i + 1 if xx == x else 5 if yy == round(y1 - bh * 0.7) else i)
            elif p.r(row, x, 6) < 0.5:
                p.draw(BALL(x + 1, y1 - 2, 2, 2), "parchment")
            x += bw
        p.draw(BOX(-w / 2 + 2, y1, w - 4, 2), m, i=4)
    p.attach.update(front=(0, -h / 2, w / 2 - 4, h / 2 - 4), eyes=(0, -h + 11 * s, w / 2 - 3, 3), mouth=(0, -h * 0.52, w / 2, 2),
                    lock=(0, -h * 0.5, w / 2 - 3, 3), top=(0, -h, w / 2, 2))


def _bookwall(p, o):
    for k in (-1, 0, 1):
        p.ox = k * 30 * o.s
        p.seed += 7
        _bookshelf(p, o)
    p.ox = 0


def _cupboard(p, o):
    s, m = o.s, o.mat or "wood.walnut"
    w, h = 26 * s, 40 * s
    p.shadow(0, 0, w / 2 + 2, 3)
    p.draw(BOX(-w / 2, -h, w, h, 5), m)
    glass = p.r(10) < 0.45
    for dx in (-w / 2 + 3, 1):
        p.draw(BOX(dx, -h + 8, w / 2 - 4, h - 12), m, i=2)
        if glass:
            p.draw(BOX(dx + 1, -h + 9, w / 2 - 6, h / 2 - 6), "glass", i=2)
            for k in range(2):
                p.draw(BALL(dx + 3 + k * 4, -h + 14, 1.8, 1.8), "pewter")
            p.draw(BOX(dx + 1, -h / 2 + 3, w / 2 - 6, h / 2 - 8), m, i=3)
        else:
            p.draw(BOX(dx + 1, -h + 9, w / 2 - 6, h - 14), m, i=3, tex=t_planks(ax=0, every=3))
    p.put(-2, -h / 2, "gold", 5)
    p.put(2, -h / 2, "gold", 5)
    p.attach.update(front=(0, -h / 2 + 2, w / 2 - 4, h / 2 - 6), lock=(0, -h / 2 + 2, 4, 3), eyes=(0, -h + 13 * s, w / 2 - 3, 3),
                    mouth=(0, -h * 0.5, w / 2 - 2, 2), top=(0, -h, w / 2, 2))


def _anvil(p, o):
    s, m = o.s, o.mat or "iron"
    p.shadow(0, 0, 13, 3)
    p.draw(CYL(0, -1, 10 * s, 15 * s), "wood.brown", tex=lambda x, y, i: i - 1 if x % 3 == 0 else i)
    p.draw(BOX(-6 * s, -24 * s, 12 * s, 5), m, i=2)
    p.draw(BOX(-4 * s, -29 * s, 8 * s, 6), m, i=2)
    p.draw(BOX(-10 * s, -35 * s, 20 * s, 7, 3), m)
    p.draw(POLY([(-10 * s, -35 * s), (-17 * s, -32 * s), (-10 * s, -29 * s)], 4), m)
    p.draw(LINE(-6, -36 * s, 5, -36 * s, 1, 5), m)
    p.draw(LINE(4 * s, -38 * s, 12 * s, -44 * s, 2, 3), "wood.brown")       # hammer resting on it
    p.draw(BOX(10 * s, -47 * s, 5, 4), m)


def _cauldron(p, o):
    s, m = o.s, o.mat or "iron"
    p.shadow(0, 0, 13, 3)
    for lx in (-8, 7):
        p.draw(BOX(lx * s, -5, 2, 5), m, i=1)
    p.draw(BALL(0, -11 * s, 13 * s, 10 * s, 1, 4), m, clip=lambda x, y: y >= -17 * s)
    p.draw(CYL(0, -17 * s, 13 * s, 2, 4 * s), m)
    p.draw(BALL(0, -19 * s, 10 * s, 2.6 * s, 2, 5), "brew", glow=True)
    for k in range(4):
        ph = (p.t + k * 2) % N_ANIM
        x = -6 + k * 4 + (p.r(k, 1) - .5) * 3
        if ph < 3:
            p.draw(RING(x, -19 * s - ph * 0.5, 1 + ph * 0.5, 0.8 + ph * 0.4, 1, 5), "brew", glow=True)
        else:
            p.put(x, -21 * s - (ph - 3) * 2, "brew", 4 + (ph % 2), glow=True)
    p.lights.append((0, -20 * s, 1.5))


def _throne(p, o):
    s, m = o.s, o.mat or "gold"
    w = 30 * s
    p.shadow(0, 0, w / 2 + 2, 4)
    if o.facing == "north":                                       # the tall back, armrests at its sides
        for ax in (-w / 2, w / 2 - 5):
            p.draw(BOX(ax, -30 * s, 5, 30 * s, 3), m)
            p.draw(BALL(ax + 2.5, -31 * s, 3, 3), m)
        p.draw(BOX(-w / 2 + 4, -56 * s, w - 8, 56 * s, 3), m, tex=lambda x, y, i: i - 1 if (x + y) % 7 == 0 else i)
        p.draw(BALL(0, -56 * s, w / 2 - 4, 7 * s, 2, 5), m)
        p.put(0, -60 * s, "ruby", 5)
        return
    if o.facing == "east":                                        # side on, facing right
        p.draw(BOX(-10 * s, -22 * s, 20 * s, 22 * s, 6 * s), m)
        p.draw(BOX(-8 * s, -22 * s, 17 * s, 5 * s), "cloth.red", i=4)
        p.draw(BOX(-12 * s, -60 * s, 6 * s, 60 * s, 3), m)
        p.draw(BALL(-9 * s, -60 * s, 3.5 * s, 4 * s, 2, 5), m)
        p.draw(BOX(-6 * s, -30 * s, 16 * s, 4, 2), m)
        p.draw(BALL(10 * s, -30 * s, 3, 3), m)
        p.put(-9 * s, -63 * s, "ruby", 5)
        return
    p.draw(BOX(-w / 2 + 4, -56 * s, w - 8, 40 * s), m)
    p.draw(BALL(0, -56 * s, w / 2 - 4, 7 * s, 2, 5), m)
    p.draw(BOX(-w / 2 + 7, -50 * s, w - 14, 32 * s), "cloth.red", tex=lambda x, y, i: i - 1 if (x + y) % 5 == 0 else i)
    p.draw(BOX(-w / 2, -22 * s, w, 22 * s, 8 * s), m)
    p.draw(BOX(-w / 2 + 3, -22 * s, w - 6, 6 * s), "cloth.red", i=4)
    for ax in (-w / 2, w / 2 - 5):
        p.draw(BOX(ax, -30 * s, 5, 22 * s, 3), m)
        p.draw(BALL(ax + 2.5, -31 * s, 3, 3), m)
    p.put(0, -60 * s, "ruby", 5)
    p.put(0, -59 * s, "ruby", 2)
    p.attach.update(front=(0, -38 * s, w / 2 - 8, 10 * s), eyes=(0, -46 * s, w / 2 - 8, 3), mouth=(0, -34 * s, w / 2 - 8, 2),
                    lock=(0, -9 * s, w / 2 - 4, 4), top=(0, -62 * s, w / 2 - 4, 2))


def _altar(p, o):
    s, m = o.s, o.mat or "marble"
    w = 40 * s
    p.shadow(0, 0, w / 2 + 2, 4)
    p.draw(BOX(-w / 2, -20 * s, w, 20 * s, 9 * s), m, tex=t_stone(p.seed, -w / 2, 0, 6, 10))
    p.draw(BOX(-6 * s, -20 * s, 12 * s, 20 * s - 2, 9 * s), "cloth.red", tex=lambda x, y, i: i + 1 if x % 4 == 0 else i)
    p.draw(BOX(-6 * s, -4, 12 * s, 2), "gold", i=4)
    for k, cx in enumerate((-w / 2 + 5, w / 2 - 5)):
        p.draw(CYL(cx, -14 * s, 1.6, 7), "wax")
        p.flame(cx, -21 * s, 3, 5, k)


def _statue(p, o):
    """A robed figure on a moulded plinth: separate shoulders, arms and a necked head so it reads as a person, lit from
    the left (left arm bright, right arm in shade against the mid-tone body)."""
    s, m = o.s, o.mat or "marble"
    p.shadow(0, 0, 14, 4)
    side = lambda a, b, c: lambda x, y: a if x < -2.5 * s else b if x < 2.5 * s else c   # noqa: E731
    p.draw(BOX(-13 * s, -6 * s, 26 * s, 6 * s, 3), m, tex=t_stone(p.seed, round(-13 * s), 0, 6, 13))      # base step
    p.draw(BOX(-10 * s, -15 * s, 20 * s, 10 * s, 3), m)                                               # die
    p.draw(BOX(-11 * s, -16 * s, 22 * s, 2, 1), m, add=0.6)                                           # cap moulding
    p.draw(BOX(-7 * s, -11 * s, 14 * s, 4 * s), m, i=2.2)                                              # inset panel
    p.draw(POLY([(-5.5 * s, -32 * s), (5.5 * s, -32 * s), (8 * s, -16 * s), (-8 * s, -16 * s)], side(4.2, 3.2, 2.2)), m,
           tex=t_folds(0, 3))                                                                         # robe skirt
    p.draw(BOX(-8.5 * s, -18 * s, 17 * s, 2), m, i=2.6)                                                # hem
    p.draw(POLY([(-6.5 * s, -43 * s), (6.5 * s, -43 * s), (5 * s, -31 * s), (-5 * s, -31 * s)], side(4.0, 3.2, 2.4)), m)  # torso
    p.draw(BOX(-5.5 * s, -33 * s, 11 * s, 2), m, i=1.8)                                                # belt
    p.draw(BOX(-1.5 * s, -46 * s, 3 * s, 4 * s), m, i=2.4)                                             # neck
    pose = o.variant or "sword"
    arms = {"sword": ((-7, -41, -8, -30, -7.5, -28), (7, -41, 10, -48, 10, -50)),
            "orb": ((-7, -41, -4, -34, -2.5, -34), (7, -41, 4, -34, 2.5, -34)),
            "praying": ((-7, -41, -3, -36, -1, -38), (7, -41, 3, -36, 1, -38))}.get(pose)
    for k, (sx, sy, ex, ey, hx, hy) in enumerate(arms):
        sh = 4.6 if k == 0 else 2.2
        p.draw(BALL(sx * s, sy * s, 2.6 * s, 2.4 * s, sh - 1.4, sh + 0.4), m)                          # shoulder
        p.draw(LINE(sx * s, sy * s, ex * s, ey * s, 3 * s, sh), m)                                     # upper arm
        if pose != "sword" or k == 0:                                                              # crease under the forearm
            p.draw(LINE(ex * s, ey * s + 1.5, hx * s, hy * s + 1.5, 2.4 * s, 1.2), m)
        p.draw(LINE(ex * s, ey * s, hx * s, hy * s, 2.6 * s, sh - 0.3), m)                             # forearm + hand
    if pose == "sword":
        p.draw(LINE(10 * s, -51 * s, 10 * s, -67 * s, 2, 4.6), m)                                       # blade raised
        p.draw(LINE(7 * s, -51 * s, 13 * s, -51 * s, 1.5, 3.6), m)                                      # crossguard
    elif pose == "orb":
        p.draw(BALL(0, -34 * s, 3.6 * s, 3.6 * s, 2.5, 5), m, add=0.3)
    p.draw(BALL(0, -49 * s, 4.2 * s, 4.6 * s, 2.2, 5), m)                                               # head
    if pose == "praying":                                                                          # a hood over it
        p.draw(BALL(0, -50 * s, 5.6 * s, 5.4 * s, 1.6, 4.6), m)
        p.draw(POLY([(-5.4 * s, -50 * s), (5.4 * s, -50 * s), (7 * s, -42 * s), (-7 * s, -42 * s)], side(4.2, 3.4, 2.2)), m)
        p.draw(BALL(0, -48 * s, 3 * s, 3.4 * s, 1.4, 2.6), m)                                         # face in the hood's shade
    else:
        p.draw(BALL(0, -51 * s, 4.4 * s, 3 * s, 2, 4.4), m, clip=lambda x, y: y + 0.5 < -50 * s)       # hair cap
    for ex in (-1.5 * s, 1.5 * s):
        p.put(ex, -48.5 * s, m, 1.6)                                                                 # carved eyes
    p.attach.update(front=(0, -24 * s, 6 * s, 8 * s), eyes=(0, -48 * s, 4 * s, 2), mouth=(0, -40 * s, 3 * s, 2),
                    lock=(0, -10 * s, 9 * s, 4 * s), seal=(0, -10 * s, 9 * s, 5 * s), top=(0, -54 * s, 5 * s, 2))


def _sarcophagus(p, o):
    s, m, op = o.s, o.mat or "sandstone", o.open
    w = 28 * s
    p.shadow(0, 0, w / 2 + 2, 4)
    p.draw(BOX(-w / 2, -52 * s, w, 52 * s, 38 * s), m, tex=t_stone(p.seed, 0, 0, 7, 14))
    p.draw(BOX(-w / 2 + 3, -50 * s, w - 6, 34 * s), "coal", i=0, plain=True)
    for k in range(4):
        p.draw(BALL(-6 + p.r(k) * 12, -44 * s + k * 7, 2.2, 1.6), "bone")
    p.draw(BALL(0, -46 * s, 3.5, 3), "bone")
    lx = op * 16 * s
    p.ox = lx
    p.draw(BOX(-w / 2 - 1, -54 * s, w + 2, 40 * s, 36 * s), m, add=0.3)
    p.draw(POLY([(-5 * s, -50 * s), (5 * s, -50 * s), (7 * s, -24 * s), (-7 * s, -24 * s)], 4.6), m)
    p.draw(BALL(0, -48 * s, 4 * s, 3.5 * s, 3, 5), m)
    p.draw(LINE(-4 * s, -38 * s, 4 * s, -38 * s, 1.5, 2.6), m)
    p.ox = 0
    p.attach.update(front=(lx, -30 * s, w / 2 - 4, 8 * s), eyes=(lx, -47 * s, 4 * s, 2), mouth=(lx, -42 * s, 4 * s, 2),
                    lock=(0, -8 * s, w / 2 - 3, 3), top=(lx, -56 * s, w / 2, 2))


def _rug(p, o):
    s, m = o.s, o.mat or "cloth.red"
    w, h = 56 * s, 30 * s
    v = o.variant or "diamond"

    def f(x, y, i):
        bx, by = min(x + w / 2, w / 2 - 1 - x), min(y + h, -1 - y)
        b = min(bx, by)
        if b in (2, 3):
            return 5
        if b < 2 or b == 4:
            return 1
        if v == "stripes":
            return 4 if (y // 3) % 3 == 0 else 3
        if v == "medallion":
            d = math.hypot(x, (y + h / 2) * 1.8)
            return 4 if 6 < d < 9 else 2 if d <= 4 else 3
        return 4 if (abs(x) + abs(y + h / 2) * 2) % 10 < 2 else 3
    p.draw(BOX(-w / 2, -h, w, h), m, tex=f)
    for x in range(int(-w / 2), int(w / 2), 2):
        p.put(x, -h - 1, "plaster", 4)
        p.put(x, 0, "plaster", 4)


def _bedroll(p, o):
    s, m = o.s, o.mat or "cloth.green"
    w, h = 20 * s, 44 * s
    p.draw(BOX(-w / 2, -h, w, h), m, tex=lambda x, y, i: i - 1 if (y + x // 6) % 7 == 0 else i)
    p.draw(BOX(-w / 2, -h * 0.55, w, 3), m, i=5)
    p.draw(HCYL(-w / 2 - 1, w / 2 + 1, -h + 3, 3.5), "burlap", tex=lambda x, y, i: i - 1 if x % 5 == 0 else i)
    for x in (-w / 2 + 3, w / 2 - 4):
        p.draw(BOX(x, -h + 1, 1, 5), "leather", i=2)


def _banner(p, o):
    s, m = o.s, o.mat or "cloth.red"
    p.shadow(0, 0, 6, 2)
    p.draw(BOX(-1, -58 * s, 3, 58 * s), "wood.brown")
    p.draw(BOX(-12 * s, -56 * s, 24 * s, 2), "wood.brown", i=4)
    p.put(0, -59 * s, "gold", 5)
    ph = p.ph
    wave = lambda y: round(math.sin(ph + y * 0.25) * 1.5 * min(1, (y + 54 * s) / (30 * s)))  # noqa: E731
    cloth = POLY([(-10 * s, -54 * s), (10 * s, -54 * s), (10 * s, -22 * s), (0, -27 * s), (-10 * s, -22 * s)],
                 lambda x, y: 4 if x < -6 * s else 2 if x > 6 * s else 3)
    p.draw(SHIFT(cloth, wave), m, tex=t_folds(0, 5))
    ex, ey = wave(round(-42 * s)), -42 * s
    v = o.variant or "circle"
    if v == "circle":
        p.draw(BALL(ex, ey, 4 * s, 4 * s, 3, 5), "gold")
    elif v == "cross":
        p.draw(LINE(ex, ey - 6, ex, ey + 6, 2, 4), "gold")
        p.draw(LINE(ex - 5, ey - 1, ex + 5, ey - 1, 2, 4), "gold")
    elif v == "chevron":
        p.draw(LINE(ex - 6, ey - 4, ex, ey + 2, 2, 4), "gold")
        p.draw(LINE(ex + 6, ey - 4, ex, ey + 2, 2, 4), "gold")
    else:
        for k in range(5):
            a = -math.pi / 2 + k * TAU * 2 / 5
            b = -math.pi / 2 + (k + 1) * TAU * 2 / 5
            p.draw(LINE(ex + math.cos(a) * 5, ey + math.sin(a) * 5, ex + math.cos(b) * 5, ey + math.sin(b) * 5, 1.2, 4), "gold")


def _door(p, o):
    s, m, op = o.s, o.mat or "wood.oak", o.open
    w, h = 26 * s, 46 * s
    p.shadow(0, 0, w / 2 + 6, 3)
    arch = lambda x, y, pad=0: abs(x) < w / 2 + pad and (y > -h + w / 2 or x * x + (y + h - w / 2) ** 2 < (w / 2 + pad) ** 2)  # noqa: E731
    p.draw((-w / 2 - 6, -h - 6, w / 2 + 6, 0, lambda x, y: 3 if arch(x, y, 5) else None), "stone", tex=t_stone(p.seed, 0, 0, 6, 7))
    p.draw((-w / 2, -h, w / 2, 0, lambda x, y: 0 if arch(x, y) else None), "coal", plain=True)
    pw = w * (1 - 0.78 * op)
    p.draw((-w / 2, -h, -w / 2 + pw, 0, lambda x, y: (3.2 - op * 1.2 if x < -w / 2 + pw - 1.5 else 2) if arch(x, y) else None), m,
           tex=t_planks(ax=round(-w / 2), every=max(2, round(5 * (1 - 0.6 * op)))))
    for hy in (-h * 0.25, -h * 0.65):
        p.draw(BOX(-w / 2, hy, max(2, pw * 0.6), 2), "iron", i=2)
    p.draw(RING(-w / 2 + pw - 4, -h * 0.45, 1.6, 1.6, 1, 4), "brass")
    p.draw(BOX(-w / 2 - 4, -1, w + 8, 3, 2), "stone")
    p.attach.update(front=(-w / 2 + pw / 2, -h * 0.5, pw / 2 - 2, h / 2 - 6), lock=(-w / 2 + pw - 5, -h * 0.45 + 3, 3, 3),
                    eyes=(-w / 2 + pw / 2, -h * 0.72, pw / 2 - 2, 3), mouth=(-w / 2 + pw / 2, -h * 0.55, pw / 2 - 2, 2),
                    top=(0, -h - 6, w / 2, 2))


def _lever(p, o):
    s, op = o.s, o.open
    p.shadow(0, 0, 8, 2)
    p.draw(BOX(-8 * s, -8 * s, 16 * s, 8 * s, 4), o.mat or "stone", tex=t_stone(p.seed, 0, 0, 4, 8))
    p.draw(BOX(-1.5, -7 * s, 3, 2), "coal", i=0, plain=True)
    a = math.radians(-55 + 110 * op)
    tip = (math.sin(a) * 14 * s, -6 * s - math.cos(a) * 14 * s)
    p.draw(LINE(0, -6 * s, *tip, 2, 3), "iron")
    p.draw(BALL(*tip, 2.6, 2.6), "red")
    p.rivets([(-6 * s, -5 * s), (5 * s, -5 * s)])


def _lectern(p, o):
    s, m, op = o.s, o.mat or "wood.walnut", o.open
    p.shadow(0, 0, 10, 3)
    p.draw(BOX(-8 * s, -3, 16 * s, 3, 2), m)
    p.draw(BOX(-2, -26 * s, 4, 24 * s), m)
    p.draw(POLY([(-11 * s, -26 * s), (11 * s, -26 * s), (9 * s, -34 * s), (-9 * s, -34 * s)], 3.6), m)
    if op < 0.5:
        p.draw(BOX(-7 * s, -35 * s, 14 * s, 6 * s, 3), "cloth.maroon")
        p.draw(BOX(-7 * s, -31 * s, 14 * s, 2), "parchment", i=4)
        p.put(-6 * s, -35 * s, "gold", 5)
        p.put(6 * s, -35 * s, "gold", 5)
    else:
        for side in (-1, 1):
            p.draw(POLY([(0, -34 * s), (side * 10 * s, -35 * s), (side * 10 * s, -28 * s), (0, -28 * s)],
                        lambda x, y: 5 if abs(x) < 8 * s else 4), "parchment",
                   tex=lambda x, y, i: 2.5 if y % 2 == 0 and 1.5 < abs(x) < 8 * s and (x * 7 + y) % 5 else i)
        p.draw(BOX(-0.5, -35 * s, 1, 7), "parchment", i=2)
        p.draw(LINE(2, -28 * s, 2, -24 * s, 1, 4), "cloth.red")


def _scroll_rack(p, o):
    s, m = o.s, o.mat or "wood.oak"
    w, h = 30 * s, 36 * s
    p.shadow(0, 0, w / 2 + 2, 3)
    p.draw(BOX(-w / 2, -h, w, h, 4), m)
    for r_ in range(4):
        for c in range(4):
            x, y = -w / 2 + 3 + c * (w - 6) / 4, -h + 6 + r_ * (h - 9) / 4
            p.draw(BOX(x, y, (w - 6) / 4 - 1, (h - 9) / 4 - 1), "coal", i=0, plain=True)
            for k in range(int(p.r(r_, c) * 3)):
                p.draw(BALL(x + 2 + k * 2, y + 4 - (k % 2), 1.7, 1.7, 3, 5), "parchment")


# ---------------------------------------------------------------- props: lights

def _torch(p, o):
    s = o.s
    p.shadow(0, 0, 4, 2)
    p.draw(BOX(-1, -26 * s, 3, 26 * s), o.mat or "wood.brown")
    p.draw(BOX(-2, -30 * s, 5, 5, 2), "cloth.brown")
    p.draw(BOX(-2, -27 * s, 5, 1), "iron", i=2)
    p.flame(0.5, -29 * s, 7 * s, 13 * s)


def _brazier(p, o):
    s, m = o.s, o.mat or "iron"
    p.shadow(0, 0, 10, 3)
    for lx in (-7, 0, 7):
        p.draw(LINE(lx * 0.5 * s, -12 * s, lx * s, 0, 2, 2 if lx > 0 else 3), m)
    p.draw(BALL(0, -16 * s, 11 * s, 6 * s, 1, 4), m, clip=lambda x, y: y >= -18 * s)
    p.draw(CYL(0, -18 * s, 11 * s, 1, 3.5 * s), m)
    p.draw(BALL(0, -19 * s, 8 * s, 2.4 * s, 1, 3), "coal")
    for k, dx in enumerate((-4, 3, 0)):
        p.flame(dx * s, -18 * s, 7 * s, (10 + 4 * (k == 2)) * s, k, light=k == 2)


def _candle(p, o):
    s = o.s
    n = 1 + int(p.r(31) * 3)
    p.shadow(0, 0, 6, 2)
    p.draw(CYL(0, -1, 6 * s, 1, 2), o.mat or "brass")
    for k in range(n):
        cx, h = (k - (n - 1) / 2) * 4, (9 - 3 * (k % 2)) * s
        p.draw(CYL(cx, -2, 1.5, h, 0.8), "wax")
        p.put(cx + 1, -2 - h * 0.5, "wax", 5)                     # wax drip
        p.flame(cx, -3 - h, 3, 5, k, light=k == 0)


def _lantern(p, o):
    s, m = o.s, o.mat or "iron"
    p.shadow(0, 0, 6, 2)
    p.draw(BOX(-6 * s, -4, 12 * s, 4, 1), m)
    flick = (p.t * 5 // 3) % 3 == 0
    p.draw(BOX(-5 * s, -18 * s, 10 * s, 14 * s), FIRE, i=2 - flick, glow=True,
           tex=lambda x, y, i: i - 1 if abs(x) < 2 and y > -14 * s else i)
    p.flame(0.5, -7 * s, 3, 6, light=False)
    for bx in (-6 * s, 5 * s, -0.5):
        p.draw(BOX(bx, -18 * s, 1 if bx == -0.5 else 1.5, 14 * s), m, i=2)
    p.draw(POLY([(-7 * s, -18 * s), (7 * s, -18 * s), (3 * s, -24 * s), (-3 * s, -24 * s)], 3), m)
    p.draw(RING(0, -27 * s, 2.5, 2.5, 1, 3), m)
    p.lights.append((0, -11 * s, 2.5))


def _campfire(p, o):
    s = o.s
    for k in range(9):
        a = TAU * k / 9
        p.draw(BALL(math.cos(a) * 12 * s, -5 + math.sin(a) * 5 * s, 3, 2.4, bump=lambda t, k=k: 1 + 0.15 * math.sin(3 * t + k)), o.mat or "stone")
    for a, b in ((-9, 7), (9, -7)):
        p.draw(LINE(a * s, -3, b * s, -9, 3, 3), "wood.brown")
    p.draw(BALL(0, -6, 6 * s, 2.5, 1, 3), "coal")
    for k, dx in enumerate((-4, 4, 0)):
        p.flame(dx * s, -5, 8 * s, (12 + 6 * (k == 2)) * s, k, light=k == 2)


def _hearth(p, o):
    s, m = o.s, o.mat or "stone"
    w = 58 * s
    p.shadow(0, 0, w / 2 + 3, 4)
    p.draw(BOX(-w / 2, -64 * s, w, 64 * s, 6), m, tex=t_stone(p.seed, 0, 0, 6, 10))
    p.draw(BOX(-w / 2 + 10, -92 * s, w - 20, 30 * s, 4), m, tex=t_stone(p.seed, 0, 0, 6, 10))
    arch = lambda x, y: abs(x) < 16 * s and (y > -22 * s or x * x + (y + 22 * s) ** 2 < (16 * s) ** 2)  # noqa: E731
    p.draw((-17 * s, -40 * s, 17 * s, 0, lambda x, y: 0 if arch(x, y) else None), "coal", plain=True,
           tex=lambda x, y, i: 1 if y > -6 else 0)
    p.draw(BOX(-w / 2 - 2, -46 * s, w + 4, 5, 2), "wood.walnut")
    for k, a in enumerate(((-9, 7), (9, -7))):
        p.draw(LINE(a[0] * s, -2, a[1] * s, -7, 3, 3), "wood.brown")
    for k, dx in enumerate((-6, 5, 0)):
        p.flame(dx * s, -4, 8 * s, (12 + 7 * (k == 2)) * s, k, light=k == 2)
    p.draw(LINE(10 * s, -38 * s, 10 * s, -22 * s, 1, 2), "iron")
    p.draw(BALL(10 * s, -19 * s, 5, 4, 1, 4), "iron", clip=lambda x, y: y > -21 * s)
    for k in range(3):
        p.draw(CYL(-w / 2 + 6 + k * 6, -46 * s, 2, 5, 1), ["clay", "pewter", "clay"][k])


def _cookpot(p, o):
    s, m = o.s, o.mat or "iron"
    for k in range(7):
        a = TAU * k / 7
        p.draw(BALL(math.cos(a) * 10 * s, -4 + math.sin(a) * 4 * s, 2.4, 2), "stone")
    for a, b in ((-8, 6), (8, -6)):
        p.draw(LINE(a * s, -2, b * s, -6, 2.4, 3), "wood.brown")
    for k, dx in enumerate((-3, 3)):
        p.flame(dx * s, -4, 6 * s, 8 * s, k, light=k == 0)
    for x0, x1 in ((-13, -1), (13, 1), (0, 0)):
        p.draw(LINE(x0 * s, 0 if x1 else -2, x1 * s, -38 * s, 2, 3 if x0 <= 0 else 2), "wood.brown")
    p.draw(LINE(0, -38 * s, 0, -24 * s, 1, 2), m)
    p.draw(BALL(0, -16 * s, 8 * s, 7 * s, 1, 4), m, clip=lambda x, y: y > -20 * s)
    p.draw(CYL(0, -20 * s, 8 * s, 1, 2.5 * s), m)
    p.draw(BALL(0, -21 * s, 6 * s, 1.6 * s, 2, 4), "roast")
    for k in range(3):
        ph = (p.t + k * 3) % N_ANIM
        p.put(-3 + k * 3, -25 * s - ph * 1.5, ((200, 200, 208),) * 6, 0, glow=True) if ph < 5 else None


# ---------------------------------------------------------------- props: outdoors

def _tree(p, o):
    s, v = o.s, o.variant or "oak"
    trunk = "bark" if v != "dead" else (o.mat or "deadwood")
    leaf = o.mat or ("pine" if v == "pine" else "leaf")
    lt = t_speckle(p.seed, 0.16)
    ph = p.ph
    p.attach.update(front=(0, -10 * s, 3 * s, 6 * s), lock=(0, -6 * s, 3 * s, 3), eyes=(0, -14 * s, 3 * s, 3),
                    mouth=(0, -9 * s, 3 * s, 2))
    if v == "pine":
        p.shadow(2, -1, 16 * s, 5 * s)
        p.draw(CYL(0, -1, 3.5 * s, 12 * s, cap=False), trunk, tex=lambda x, y, i: i - 1 if x % 3 == 0 else i)
        top = -9 * s - 3 * 13 * s - 22 * s
        sway = lambda y: round(math.sin(ph) * max(0.0, (-9 * s - y) / (-top)) * 1.4)  # noqa: E731
        for j in range(4):
            yb, w, h = -9 * s - j * 13 * s, (24 - 5 * j) * s, 22 * s
            pts = [(0, yb - h)]
            for k in range(7):
                pts.append((-w + 2 * w * k / 6, yb + (2.5 if k % 2 else -1) * s))
            p.draw(SHIFT(POLY(pts, lambda x, y, w=w, yb=yb: (4.6 if x < -w * 0.35 else 3.4 if x < w * 0.2 else 2.3) - (0.8 if y > yb - 2 else 0)), sway),
                   leaf, tex=lt)
    elif v == "palm":
        p.shadow(8, -1, 16 * s, 4 * s)
        lean = (p.r(41) - 0.3) * 16 * s
        top = (lean, -52 * s)
        for k in range(16):
            u = k / 15
            p.draw(BALL(lean * u * u, -u * 52 * s, 3.4 * s, 2.6 * s, 2, 4), trunk, add=-0.8 if k % 2 else 0)
        for k in range(7):
            a = math.pi * (k / 6) * 1.1 - 0.05 + p.r(k, 42) * 0.2
            L = (20 + p.r(k, 43) * 8) * s
            prev = top
            for j in range(1, 9):
                u = j / 8
                droop = L * 0.7 * u * u + math.sin(ph + k) * u * 1.6
                q = (top[0] - math.cos(a) * L * u, top[1] - math.sin(a) * L * 0.6 * u + droop)
                p.draw(LINE(*prev, *q, 5 * (1 - u * 0.6) * s, 4 if math.cos(a) > 0 else 3), leaf,
                       tex=lambda x, y, i: i - 1 if (x + y) % 3 == 0 else i)
                prev = q
        for k in range(3):
            p.draw(BALL(top[0] - 3 + k * 3, top[1] + 4, 2, 2), "wood.brown")
    elif v == "dead":
        p.shadow(2, -1, 10 * s, 3 * s)

        def branch(x, y, a, L, w, d):
            x2, y2 = x + math.cos(a) * L, y - math.sin(a) * L
            p.draw(LINE(x, y, x2, y2, w, 3 if math.cos(a) < 0.2 else 2), trunk)
            if d:
                for k, da in enumerate((-0.55, 0.5)):
                    branch(x2, y2, a + da + (p.r(d, k, x2) - 0.5) * 0.5, L * (0.62 + p.r(d, k) * 0.15), max(1, w - 1.2), d - 1)
        branch(0, 0, math.pi / 2 + (p.r(44) - 0.5) * 0.3, 24 * s, 5 * s, 3)
    else:                                                        # oak (and default)
        p.shadow(3, -1, 20 * s, 6 * s)
        p.draw(CYL(0, -1, 4 * s, 26 * s, cap=False), trunk, tex=lambda x, y, i: i - 1 if x % 3 == 0 else i)
        for dx in (-5, 4):
            p.draw(BALL(dx * s, -2, 3 * s, 2 * s, 1, 3), trunk)
        blobs = [(0, -42 * s, 17 * s)]
        for k in range(7):
            a = TAU * k / 7 + p.r(45) * TAU
            d = (11 + p.r(k, 46) * 5) * s
            blobs.append((math.cos(a) * d * 1.1, -40 * s + math.sin(a) * d * 0.8, (9 + p.r(k, 47) * 4) * s))
        sway = lambda y: round(math.sin(ph) * max(0.0, (-30 * s - y) / (30 * s)) * 1.2)  # noqa: E731
        for bx, by, br in sorted(blobs, key=lambda b: b[1]):
            p.draw(SHIFT(BALL(bx, by, br, br * 0.9, 1.3, 5, bump=lambda t, bx=bx: 1 + 0.08 * math.sin(5 * t + bx)), sway), leaf, tex=lt)
        if p.r(48) < 0.35:                                       # fruit / blossom
            for k in range(8):
                bx, by, br = blobs[k % len(blobs)]
                p.put(bx + (p.r(k, 49) - .5) * br + sway(round(by)), by + (p.r(k, 50) - .3) * br, "red" if p.r(51) < 0.6 else "pink", 4)


def _bush(p, o):
    s, leaf = o.s, o.mat or "leaf"
    p.shadow(1, 0, 14 * s, 3)
    for k in range(5):
        p.draw(BALL((k - 2) * 5 * s + (p.r(k, 51) - .5) * 4, -8 * s - (k % 2) * 3 * s, (6 + p.r(k, 52) * 3) * s, 6 * s, 1.3, 5),
               leaf, tex=t_speckle(p.seed, 0.18))
    if p.r(53) < 0.5:
        for k in range(6):
            p.put((p.r(k, 54) - .5) * 20 * s, -4 - p.r(k, 55) * 10 * s, "red" if p.r(56) < 0.5 else "blue", 4)


def _rock(p, o, big=1.0):
    s, m = o.s * big, o.mat or "stone"
    rx, ry = 10 * s, 7 * s
    p.shadow(1, 0, rx + 2, 3 * big)
    ph = [p.r(61) * TAU, p.r(62) * TAU]
    bump = lambda t: 1 + 0.16 * math.sin(3 * t + ph[0]) + 0.08 * math.sin(5 * t + ph[1])  # noqa: E731
    p.draw(BALL(0, -ry + 1, rx, ry, 1, 5, bump=bump), m, tex=lambda x, y, i: math.floor(i) + (0.6 if _h(p.seed, x // 3, y // 3) > 0.8 else 0))
    if big > 1:
        p.draw(BALL(rx * 0.95, -3, rx * 0.35, ry * 0.35, 1, 5, bump=bump), m)
        p.draw(LINE(-rx * 0.2, -ry * 1.4, rx * 0.1, -ry * 0.7, 1, 1), m)


def _log(p, o):
    s, m = o.s, o.mat or "bark"
    x0, x1, ry = -24 * s, 22 * s, 6 * s
    p.shadow(0, 0, 26 * s, 3)
    p.draw(HCYL(x0, x1, -ry, ry), m, tex=lambda x, y, i: i - 1 if _h(p.seed, x // 4, y) < 0.15 else i)
    p.draw(BALL(x0, -ry, ry * 0.55, ry), "wood.tan", tex=lambda x, y, i: 2 if round(math.hypot((x - x0) * 1.8, y + ry)) % 3 == 0 else 4)
    if p.r(63) < 0.5:
        p.draw(LINE(4, -2 * ry, 8, -2 * ry - 5, 1.4, 3), "leaf")


def _stump(p, o):
    s, m = o.s, o.mat or "bark"
    p.shadow(1, 0, 11 * s, 3)
    for dx in (-8, 7):
        p.draw(BALL(dx * s, -2, 3.5 * s, 2.2, 1, 3), m)
    p.draw(CYL(0, -1, 8 * s, 9 * s), m, tex=lambda x, y, i: i - 1 if x % 3 == 0 else i)
    p.draw(BALL(0, -1 - 9 * s, 7 * s, 3 * s), "wood.tan", tex=lambda x, y, i: 2 if round(math.hypot(x, (y + 1 + 9 * s) * 2.3)) % 3 == 0 else 4)
    if p.r(64) < 0.4:
        p.draw(LINE(3, -9 * s - 2, -2, -9 * s - 6, 1.5, 4), "iron")                 # an axe left in it
        p.draw(BOX(-5, -9 * s - 9, 5, 4), "steel")


def _flowers(p, o):
    s = o.s
    cols = ["red", "yellow", "purple", "white", "pink", "blue"]
    for k in range(6 + int(p.r(71) * 4)):
        x, y = (p.r(k, 72) - .5) * 24 * s, -1 - p.r(k, 73) * 8 * s
        h = 3 + int(p.r(k, 74) * 4)
        sw = round(math.sin(p.ph + k) * 0.6)
        p.draw(LINE(x, y, x + sw, y - h, 1, 2), "grass")
        p.put(x - 1, y - 2, "leaf", 4)
        c = o.mat or cols[int(p.r(k, 75) * len(cols))]
        for dx, dy in ((0, -1), (-1, 0), (1, 0), (0, 1)):
            p.put(x + sw + dx, y - h + dy, c, 4)
        p.put(x + sw, y - h, "yellow" if c != "yellow" else "orange", 5)


def _mushrooms(p, o):
    s = o.s
    m = o.mat or ["red", "brown", "purple", "orange"][int(p.r(80) * 4)]
    for k in range(2 + int(p.r(81) * 3)):
        x, h, r = (k - 1) * 7 * s + (p.r(k, 82) - .5) * 4, (4 + p.r(k, 83) * 4) * s, (3.5 + p.r(k, 84) * 2.5) * s
        p.shadow(x, 0, r, 1.5)
        p.draw(CYL(x, -1, 1.5 * s, h, 0.7), "wax")
        p.draw(BALL(x, -1 - h, r, r * 0.8, 2, 5), m, clip=lambda xx, yy, h=h: yy < -h + 1)
        for j in range(3):
            p.put(x + (p.r(k, j, 85) - .5) * r * 1.2, -1 - h - p.r(k, j, 86) * r * 0.6, "white", 5)


def _fence(p, o):
    s, m = o.s, o.mat or "wood.tan"
    p.seam = (-16, 15)                                            # rails run to the tile edge: no outline there
    for y in (-18 * s, -10 * s):
        p.draw((-16, y, 16, y + 3, lambda x, yy, y=y: 4.4 if yy < y + 1 else 2 if yy >= y + 2 else 3.2), m,
               tex=lambda x, yy, i: i - 1 if x % 7 == 0 and i < 4 else i)
    for x in (-12, 4):
        p.draw(POLY([(x, -2), (x + 4, -2), (x + 4, -24 * s), (x + 2, -27 * s), (x, -24 * s)],
                    lambda xx, yy, x=x: 4 if xx < x + 2 else 2), m)
        p.shadow(x + 2, 0, 3, 1.5)
        p.rivets([(x + 1, round(-17 * s)), (x + 1, round(-9 * s))])


def _signpost(p, o):
    s, m = o.s, o.mat or "wood.tan"
    p.shadow(0, 0, 4, 2)
    p.draw(BOX(-1.5, -34 * s, 4, 34 * s), "wood.brown")
    boards = ((-31 * s, 1), (-22 * s, -1), (-14 * s, 1))[:1 + int(p.r(65) * 3)]
    for y, d in boards:
        x0 = 0 if d > 0 else 2
        pts = [(x0 - d * 3, y), (x0 + d * 15, y), (x0 + d * 19, y + 3), (x0 + d * 15, y + 6), (x0 - d * 3, y + 6)]
        p.draw(POLY(pts, 3.5), m, tex=lambda x, yy, i, y=y: 2 if yy == math.floor(y + 3) and x % 2 else i)


def _well(p, o):
    s, m = o.s, o.mat or "stone"
    p.shadow(1, 0, 17 * s, 4)
    p.draw(CYL(0, -6, 15 * s, 12 * s, 6 * s), m, tex=t_stone(p.seed, 0, 0, 5, 8))
    p.draw(BALL(0, -6 - 12 * s, 11 * s, 3.6 * s, 1, 2.4), "water")
    gx = -6 + (p.t * 3) % 12
    p.put(gx, -6 - 12 * s, "water", 5, glow=True)                 # water glint drifting
    p.put(gx + 1, -6 - 12 * s, "water", 5, glow=True)
    for x in (-14 * s, 12 * s):
        p.draw(BOX(x, -44 * s, 3, 30 * s), "wood.brown")
    p.draw(BOX(-14 * s, -37 * s, 28 * s, 2), "wood.brown", i=4)
    p.draw(LINE(0, -35 * s, 0, -26 * s, 1, 1), "rope")
    p.draw(BOX(-3, -27 * s, 6, 5, 1), "wood.oak")
    p.draw(BOX(-3, -25 * s, 6, 1), "iron", i=2)
    p.draw(POLY([(-19 * s, -42 * s), (19 * s, -42 * s), (12 * s, -54 * s), (-12 * s, -54 * s)], 3), "shingle",
           tex=t_roof("wood", p.seed, -54))


def _cart(p, o):
    s, m = o.s, o.mat or "wood.oak"
    if o.facing in ("south", "north"):                            # nose on / tail on, 1 x 2 tiles
        p.shadow(2, -10, 18 * s, 12)
        for cx in (-15 * s, 15 * s):
            _edge_wheel(p, cx, -18 * s, 10 * s)
        _front_body(p, s, 26 * s, -12 * s, 26 * s, 16 * s, m, o.facing == "north")
        for k in range(2):
            p.draw(BALL(-6 * s + k * 10, -34 * s, 5, 4), "burlap")
        if o.facing == "south":                                   # the shafts run towards us
            for x in (-6 * s, 6 * s):
                p.draw(LINE(x, -14 * s, x * 1.15, -1, 2, 3.6 if x < 0 else 2.6), m)
        return
    p.shadow(4, 0, 28 * s, 4)
    p.draw(LINE(12 * s, -14 * s, 34 * s, -6 * s, 2, 3), m)
    p.draw(BOX(-24 * s, -26 * s, 40 * s, 12 * s, 4), m, tex=t_planks(ax=0, every=6))
    for k in range(2):
        p.draw(BALL(-14 * s + k * 9, -30 * s, 6, 5), "burlap")
    _wheel(p, -4 * s, -10 * s, 10 * s)


def _edge_wheel(p, cx, cy, r, m="wood.brown"):
    """A wheel seen edge-on (front / back views): a narrow rim with an iron tyre and the hub."""
    p.draw(BOX(cx - 2, cy - r, 4, 2 * r, 0), m, i=3 if cx < 0 else 2)
    p.draw(BOX(cx - 2, cy + r - 2, 4, 2), "iron", i=2)
    p.draw(BOX(cx - 2, cy - r, 4, 1), "iron", i=4)
    p.draw(BALL(cx + (2 if cx < 0 else -2), cy, 1.8, 2.2), "iron")


def _front_body(p, s, w, yb, h, top, m, back):
    """Box body seen from the front or back, seated on its two edge-on wheels."""
    p.draw(BOX(-w / 2, yb - h, w, h, top), m, tex=t_planks(ay=round(yb - h + top), every=5))
    if back:                                                      # tailgate: planks + hinges
        for k in range(2):
            p.draw(BOX(-w / 2 + 3 + k * (w - 9), yb - h + top + 2, 3, 2), "iron", i=2)


def _wheel(p, cx, cy, r, m="wood.brown"):
    p.draw(BALL(cx, cy, r, r, 2, 4), m, clip=lambda x, y: math.hypot(x + .5 - cx, y + .5 - cy) > r - 2.5)
    p.draw(RING(cx, cy, r - 0.5, r - 0.5, 1, 1.5), "iron")
    for k in range(4):
        a = TAU * k / 8
        p.draw(LINE(cx - math.cos(a) * r, cy - math.sin(a) * r, cx + math.cos(a) * r, cy + math.sin(a) * r, 1.2, 2), m)
    p.draw(BALL(cx, cy, 2.2, 2.2), "iron")


def _wagon(p, o):
    s, m, cl = o.s, "wood.oak", o.mat or "canvas"
    if o.facing in ("south", "north"):                            # nose on / tail on, 2 x 3 tiles
        w = 46 * s
        p.shadow(3, -18, w / 2 + 6, 20)
        for cx in (-w / 2 - 2, w / 2 + 2):
            _edge_wheel(p, cx, -28 * s, 14 * s)
        _front_body(p, s, w, -20 * s, 18 * s, 6 * s, m, o.facing == "north")
        p.draw(BALL(0, -38 * s, w / 2 + 2, 30 * s, 2.4, 5), cl, clip=lambda x, y: y < -38 * s,
               tex=lambda x, y, i: i - 1.2 if y % 9 == 0 else i)
        p.draw(BALL(0, -38 * s, w / 2 - 6, 22 * s, 0, 1), "coal", clip=lambda x, y: y < -38 * s, plain=True)  # the opening
        p.draw(RING(0, -38 * s, w / 2 - 4, 24 * s, 1.6, 2), "wood.brown", clip=lambda x, y: y < -38 * s)
        if o.facing == "south":
            p.draw(BOX(-10 * s, -22 * s, 20 * s, 4, 2), m)                    # driver's bench
            for x in (-7 * s, 7 * s):
                p.draw(LINE(x, -20 * s, x * 1.3, -1, 2.4, 3.6 if x < 0 else 2.6), m)
        return
    p.shadow(4, 0, 46 * s, 6)
    _wheel(p, 26 * s, -14 * s, 12 * s)                            # far-side wheels peek out
    p.draw(BOX(-40 * s, -34 * s, 76 * s, 16 * s, 5), m, tex=t_planks(ay=0, every=4))
    p.draw(LINE(36 * s, -22 * s, 60 * s, -10 * s, 2.5, 3), m)
    p.draw(BALL(-2 * s, -34 * s, 38 * s, 26 * s, 2.4, 5), cl, clip=lambda x, y: y < -34 * s,
           tex=lambda x, y, i: i - 1.3 if (x + 40) % 14 == 0 else i + 0.5 if (x + 40) % 14 == 1 else i)
    p.draw(BALL(-40 * s, -42 * s, 4, 9, 0, 1), "coal", clip=lambda x, y: x > -40 * s, plain=True)
    for cx in (-28 * s, 20 * s):
        _wheel(p, cx, -13 * s, 13 * s)


def _tent(p, o):
    s, m = o.s, o.mat or "canvas"
    p.shadow(6, 0, 30 * s, 5)
    ax, ay = 0, -40 * s
    p.draw(POLY([(ax, ay), (ax + 12 * s, ay - 8 * s), (36 * s, -8 * s), (26 * s, 0)], 2.4), m,
           tex=lambda x, y, i: i - 0.6 if (x - y) % 7 == 0 else i)
    stripes = p.r(66) < 0.4
    p.draw(POLY([(ax, ay), (26 * s, 0), (-26 * s, 0)], lambda x, y: 4.4 if x < -8 * s else 3.6 if x < 8 * s else 3), m,
           tex=(lambda x, y, i: ("cloth.red", i) if (x // 4) % 2 and stripes else i))
    p.draw(POLY([(0, -26 * s), (8 * s, 0), (-8 * s, 0)], lambda x, y: 0 if x > -2 else 1), m, plain=True)
    p.draw(LINE(0, -26 * s, -7 * s, -1, 1, 5), m)
    p.draw(LINE(0, ay, 0, ay - 5, 1.5, 3), "wood.brown")
    for x in (-26 * s, 26 * s):
        p.draw(LINE(x * 0.9, -2, x * 1.25, 0, 1, 2), "rope")


def _gravestone(p, o):
    s, m = o.s, o.mat or "granite"
    p.shadow(2, 0, 10 * s, 3)
    p.draw(BALL(0, 1, 10 * s, 3, 1, 3), "dirt")
    v = o.variant or "round"
    if v == "cross":
        p.draw(BOX(-2.5 * s, -28 * s, 5 * s, 28 * s), m)
        p.draw(BOX(-9 * s, -22 * s, 18 * s, 5 * s, 2), m)
    elif v == "obelisk":
        p.draw(POLY([(-6 * s, 0), (6 * s, 0), (3 * s, -30 * s), (0, -34 * s), (-3 * s, -30 * s)],
                    lambda x, y: 4 if x < 0 else 2.6), m)
    else:
        p.draw(BOX(-8 * s, -18 * s, 16 * s, 18 * s), m)
        if v == "round":
            p.draw(BALL(0, -18 * s, 8 * s, 6 * s, 2.5, 5), m, clip=lambda x, y: y < -18 * s)
        else:
            p.draw(BOX(-9 * s, -21 * s, 18 * s, 4, 2), m)
        p.draw(LINE(0, -21 * s, 0, -9 * s, 1, 1), m)
        p.draw(LINE(-3 * s, -17 * s, 3 * s, -17 * s, 1, 1), m)
    p.attach.update(front=(0, -10 * s, 5 * s, 7 * s), eyes=(0, -16 * s, 5 * s, 2), mouth=(0, -10 * s, 4 * s, 2),
                    lock=(0, -5 * s, 4 * s, 3), top=(0, -26 * s, 6 * s, 2))


def _pillar(p, o):
    s, m = o.s, o.mat or "marble"
    p.shadow(2, 0, 12 * s, 3)
    p.draw(BOX(-10 * s, -7 * s, 20 * s, 7 * s, 3), m)
    p.draw(CYL(0, -7 * s, 7 * s, 46 * s, cap=False), m, tex=lambda x, y, i: i - 1 if x % 3 == 0 else i)
    p.draw(BOX(-10 * s, -60 * s, 20 * s, 7 * s, 3), m)
    p.draw(BOX(-8 * s, -62 * s, 16 * s, 2), m, i=4)
    p.attach.update(front=(0, -30 * s, 6 * s, 16 * s), eyes=(0, -48 * s, 6 * s, 3), mouth=(0, -40 * s, 6 * s, 3),
                    lock=(0, -4 * s, 9 * s, 3), top=(0, -62 * s, 8 * s, 2))


def _crystals(p, o):
    s, m = o.s, o.mat or "amethyst"
    p.shadow(1, 0, 13 * s, 3)
    n = 3 + int(p.r(91) * 3)
    pulse = round(math.sin(p.ph) * 0.8)
    cs = sorted(((k - (n - 1) / 2) * 6 * s, (14 + p.r(k, 92) * 16) * s * (1.3 if k == n // 2 else 1),
                 (k - (n - 1) / 2) * 0.28 + (p.r(k, 93) - .5) * 0.2, (3 + p.r(k, 94) * 2) * s) for k in range(n))
    for bx, h, a, w in sorted(cs, key=lambda c: -c[1]):
        dx, dy = math.sin(a), -math.cos(a)
        tip = (bx + dx * h, dy * h)
        pts = [(bx - w, 0), (bx - w + dx * h * 0.8, dy * h * 0.8), tip, (bx + w + dx * h * 0.8, dy * h * 0.8), (bx + w, 0)]
        axis = lambda x, y, bx=bx, dx=dx: x + 0.5 - (bx + dx * -(y + 0.5))  # noqa: E731  (signed px from the ridge)
        p.live = True                                                # the pulse lives in the texture
        p.draw(POLY(pts, 3), m, tex=lambda x, y, i, axis=axis: (4.6 if axis(x, y) < -0.5 else 3.2 if axis(x, y) < 1 else 2.2) + pulse)
        p.live = False
        p.put(tip[0] - dx, tip[1] + 2, m, 5, glow=True)
    p.lights.append((0, -12 * s, 1.5))


def _bones(p, o):
    s, m = o.s, o.mat or "bone"
    p.shadow(0, 0, 12, 2)
    for k in range(2 + int(p.r(101) * 2)):
        x, y, a = (p.r(k, 102) - .5) * 18, -1 - p.r(k, 103) * 6, p.r(k, 104) * math.pi
        dx, dy = math.cos(a) * 5 * s, math.sin(a) * 2 * s
        p.draw(LINE(x - dx, y - dy, x + dx, y + dy, 1.6, 4), m)
        for e in (-1, 1):
            p.draw(BALL(x + e * dx * 1.1, y + e * dy * 1.1, 1.6, 1.4, 3, 5), m)
    p.draw(BALL(4, -5 * s, 4.5 * s, 4 * s, 2, 5), m)
    p.draw(BOX(1.5, -2 * s, 5 * s, 2), m, i=3)
    for ex in (2.5, 5.5):
        p.put(ex, -5 * s, "coal", 0)


def _pots(p, o):
    s, m = o.s, o.mat or "clay"
    n = 1 + int(p.r(111) * 3)
    for k in range(n):
        x, r = (k - (n - 1) / 2) * 11 * s, (5 + p.r(k, 112) * 2) * s
        tall = p.r(k, 113) < 0.4
        p.shadow(x, 0, r, 2)
        p.draw(BALL(x, -r * (1.3 if tall else 1), r, r * (1.3 if tall else 1), 1, 5), m,
               tex=lambda xx, yy, i, r=r: i - 1.5 if yy == math.floor(-r * 1.3) else i)
        p.draw(CYL(x, -r * (2.6 if tall else 2) + 1, r * 0.45, 3, 1.2), m)
        if tall:
            for e in (-1, 1):
                p.draw(RING(x + e * r * 0.75, -r * 2.2, 1.4, 2, 1, 3), m)


def _sacks(p, o):
    s, m = o.s, o.mat or "burlap"
    n = 1 + int(p.r(121) * 3)
    for k in range(n):
        x = (k - (n - 1) / 2) * 12 * s
        p.shadow(x, 0, 8 * s, 2)
        p.draw(BALL(x, -8 * s, 7.5 * s, 8.5 * s, 1.5, 5), m, clip=lambda xx, yy: yy < 0, tex=t_speckle(p.seed, 0.1))
        p.draw(BALL(x, -17 * s, 3 * s, 2.5 * s, 2, 4), m)
        p.draw(BOX(x - 3 * s, -16 * s, 6 * s, 1), "rope", i=2)
    if p.r(122) < 0.4:
        for k in range(10):
            p.put((p.r(k, 123) - .3) * 14, -1 + p.r(k, 124) * 2, "straw", 4)


# ---------------------------------------------------------------- props: tavern, alchemy, dungeon, market, ship, shrine

def _keg(p, o):
    s, m = o.s, o.mat or "wood.oak"
    p.shadow(0, 0, 14, 3)
    for x in (-9, 7):
        p.draw(POLY([(x * s, 0), (x * s + 3, 0), (x * s + 3, -8 * s), (x * s, -8 * s)], 2.6), "wood.brown")
    p.draw(HCYL(-12 * s, 12 * s, -14 * s, 8 * s), m, tex=lambda x, y, i: i - 1.2 if y % 4 == 0 else i)
    for x in (-8 * s, 7 * s):
        p.draw(BOX(x, -22 * s, 2, 16 * s), "iron", i=2.5)
    p.draw(BALL(-12 * s, -14 * s, 3.5 * s, 8 * s, 2, 5), m, tex=lambda x, y, i: 2.5 if round(math.hypot((x + 12 * s) * 2.3, y + 14 * s)) % 3 == 0 else i)
    p.draw(BOX(-16 * s, -12 * s, 4, 2), "brass", i=4)
    p.draw(BOX(-16 * s, -10 * s, 2, 3), "brass", i=3)


def _tankards(p, o):
    s, m = o.s, o.mat or "pewter"
    n = 2 + int(p.r(131) * 2)
    for k in range(n):
        x = (k - (n - 1) / 2) * 8 * s + (p.r(k, 132) - .5) * 2
        y = -(k % 2) * 3
        p.shadow(x, y, 4, 1.5)
        p.draw(RING(x + 3.5 * s, y - 5 * s, 1.6, 2.2, 1, 3), m)
        p.draw(CYL(x, y, 3 * s, 7 * s, 1.2), m, tex=lambda xx, yy, i: i - 1 if yy % 3 == 0 else i)
        p.draw(BALL(x, y - 7 * s - 0.5, 3 * s, 1.4, 4, 5), "wax")


def _platter(p, o):
    s, m = o.s, o.mat or "silver"
    p.shadow(0, 0, 15, 3)
    p.draw(BALL(0, -4, 15 * s, 6 * s, 2, 5), m)
    p.draw(BALL(0, -4, 12 * s, 4.5 * s, 3, 4), m)
    if p.r(141) < 0.6:
        p.draw(BALL(-2, -8, 6 * s, 4.5 * s, 1.5, 5), "roast")
        for e in (-1, 1):
            p.draw(LINE(-2 + e * 5, -7, -2 + e * 8, -11, 1.6, 4), "roast")
            p.put(-2 + e * 8, -12, "bone", 5)
    else:
        p.draw(BALL(-3, -7, 7 * s, 3.5 * s, 2, 5), "bread", tex=lambda x, y, i: i - 1 if x % 4 == 0 and y < -7 else i)
    for k in range(6):
        p.draw(BALL(7 + (k % 3) * 2, -6 - (k // 3) * 2, 1.4, 1.4, 2, 5), "grape")
    p.draw(BALL(-10, -5, 2.4, 2.2, 2, 5), "apple")


def _alembic(p, o):
    s, liq = o.s, o.mat or "brew"
    p.shadow(0, 0, 13, 3)
    p.draw(BOX(-14 * s, -3, 28 * s, 3, 1), "wood.walnut")
    p.draw(CYL(-6 * s, -3, 4 * s, 4, 1.5), "iron")
    p.flame(-6 * s, -6, 3, 5, light=False)
    p.draw(BALL(-6 * s, -15 * s, 7 * s, 7 * s, 3, 5), "glass", clip=lambda x, y: y < -15 * s + 1)
    p.draw(BALL(-6 * s, -15 * s, 7 * s, 7 * s, 1, 4), liq, clip=lambda x, y: y >= -15 * s + 1, glow=True)
    p.draw(BOX(-7.5 * s, -28 * s, 3, 8 * s), "glass", i=3)
    p.draw(LINE(-6 * s, -28 * s, 8 * s, -18 * s, 1.4, 4), "copper")
    p.draw(BALL(9 * s, -8 * s, 4 * s, 5 * s, 3, 5), "glass", clip=lambda x, y: y < -6 * s)
    p.draw(BALL(9 * s, -8 * s, 4 * s, 5 * s, 1, 4), liq, clip=lambda x, y: y >= -6 * s, glow=True)
    ph = p.t % N_ANIM
    p.put(-7 * s + ph % 3, -14 * s - ph // 2, liq, 5, glow=True)
    p.put(9 * s, -6 * s - (ph % 4), liq, 5, glow=True)
    p.lights.append((0, -12 * s, 1.2))


def _potion_shelf(p, o):
    s, m = o.s, o.mat or "wood.walnut"
    w, h = 30 * s, 40 * s
    p.shadow(0, 0, w / 2 + 2, 3)
    p.draw(BOX(-w / 2, -h, w, h, 4), m)
    cols = ["red", "blue", "green", "purple", "orange", "cyan", "pink", "yellow"]
    for r_ in range(3):
        y1 = -h + 4 + (r_ + 1) * (h - 6) / 3 - 2
        p.draw(BOX(-w / 2 + 3, y1 - (h - 6) / 3 + 3, w - 6, (h - 6) / 3 - 3), "coal", i=0, plain=True)
        x = -w / 2 + 5
        while x < w / 2 - 4:
            c, tall = cols[int(p.r(r_, x, 1) * len(cols))], p.r(r_, x, 2) < 0.5
            p.draw(BALL(x, y1 - 3, 2.2, 2.6, 2, 5), c)
            p.draw(BOX(x - 0.5, y1 - 6 - tall * 2, 1.5, 2 + tall * 2), "glass", i=4)
            p.put(x, y1 - 7 - tall * 2, "wood.tan", 3)
            if (p.t + int(x)) % N_ANIM == 0:
                p.put(x - 1, y1 - 4, WEB, 0, glow=True)                # a bottle glints
            x += 5
        p.draw(BOX(-w / 2 + 2, y1, w - 4, 2), m, i=4)


def _herbs(p, o):
    s = o.s
    p.shadow(0, 0, 18, 2)
    for x in (-16 * s, 15 * s):
        p.draw(BOX(x, -38 * s, 3, 38 * s), "wood.brown")
    p.draw(LINE(-15 * s, -35 * s, 16 * s, -35 * s, 1, 2), "rope")
    cols = ["leaf", "pine", "moss", "purple", "straw"]
    for k in range(5):
        x = -11 * s + k * 6 * s
        sw = round(math.sin(p.ph + k) * 1.0)
        c = o.mat or cols[int(p.r(k, 151) * len(cols))]
        p.draw(LINE(x, -35 * s, x, -31 * s, 1, 2), "rope")
        p.draw(SHIFT(POLY([(x - 3, -31 * s), (x + 3, -31 * s), (x + 1, -20 * s), (x - 1, -20 * s)],
                          lambda xx, yy: 4 if xx < x else 2.6), lambda y: sw if y > -26 * s else 0), c, tex=t_speckle(p.seed, 0.25))


def _cage(p, o):
    s, m, op = o.s, o.mat or "iron", o.open
    r, h = 13 * s, 34 * s
    p.shadow(0, 0, r + 2, 4)
    p.draw(CYL(0, -2, r, 4, 4 * s), m)
    if p.r(161) < 0.5:
        p.draw(BALL(-3, -8, 4, 3, 2, 5), "bone")
        p.draw(LINE(0, -5, 7, -4, 1.6, 4), "bone")
    for back in (1, 0):                                          # a birdcage: bars rise, then curve in to the top
        for k in range(5 if back else 7):
            a = math.pi * (k + 0.5) / (5 if back else 7)
            x = -math.cos(a) * r * (0.85 if back else 1)
            if not back and abs(x) < 7 and op > 0.5:
                continue
            sh = 1.5 if back else 4.6 - 2.2 * (x / r + 1) / 2
            p.draw(LINE(x, -4 + (0 if back else 1), x, -h, 1, sh), m)
            p.draw(LINE(x, -h, x * 0.25, -h - 9 * s, 1, sh), m)
    p.draw(RING(0, -h, r, 3.5 * s, 1, 3.6), m)
    p.draw(BALL(0, -h - 10 * s, 3, 2, 2, 5), m)
    p.draw(RING(0, -h - 14 * s, 2, 2, 1, 4), m)
    if op > 0.5:                                                  # the door hangs open, swung out towards us
        dx, dy = 18 * s, 7
        p.draw(LINE(6, -4, 6 + dx, -4 + dy, 1.2, 4), m)
        p.draw(LINE(6, -h + 2, 6 + dx, -h + 2 + dy, 1.2, 4), m)
        for k in range(4):
            u = (k + 1) / 4
            p.draw(LINE(6 + dx * u, -4 + dy * u, 6 + dx * u, -h + 2 + dy * u, 1, 4.6 - k * 0.5), m)


def _shackles(p, o):
    s, m = o.s, o.mat or "stone"
    p.shadow(0, 0, 12, 3)
    p.draw(BOX(-10 * s, -36 * s, 20 * s, 36 * s, 4), m, tex=t_stone(p.seed, 0, 0, 6, 8))
    for e in (-1, 1):
        x = e * 5 * s
        p.draw(RING(x, -30 * s, 2.2, 2.2, 1, 4), "steel")
        for j in range(10):
            p.draw(RING(x + e * j * 0.5, -26 * s + j * 2.4, 1, 1.4 if j % 2 else 0.8, 0.9, 4 - (j % 2)), "steel")
        p.draw(RING(x + e * 5, -2, 3, 1.6, 1.2, 4), "steel")


def _rack(p, o):
    s, m = o.s, o.mat or "wood.brown"
    w = 56 * s
    p.shadow(0, 0, w / 2 + 2, 4)
    for x in (-w / 2, w / 2 - 4):
        p.draw(BOX(x, -16 * s, 4, 16 * s), m, i=2)
    p.draw(BOX(-w / 2, -22 * s, w, 8 * s, 10 * s), m, tex=t_planks(ax=0, every=5))
    for x in (-w / 2 + 3, w / 2 - 3):
        p.draw(HCYL(x - 4, x + 4, -24 * s, 3), m)
        p.draw(LINE(x, -24 * s, x + (6 if x < 0 else -6), -31 * s, 1.6, 4), m)
    for y in (-19 * s, -16 * s):
        p.draw(LINE(-w / 2 + 6, y, w / 2 - 6, y, 1, 4), "rope")


def _iron_maiden(p, o):
    s, m, op = o.s, o.mat or "steel", o.open
    p.shadow(1, 0, 12, 3)
    body = lambda x, y: abs(x) < 10 * s - max(0, (-y - 30 * s)) * 0.3 + max(0, y + 8 * s) * -0.1  # noqa: E731
    p.draw((-11 * s, -46 * s, 11 * s, 0, lambda x, y: (4 if x < -4 else 3 if x < 4 else 2) if body(x, y) and y > -44 * s else None), m)
    p.draw(BALL(0, -42 * s, 7 * s, 6 * s), m)

    def face(cx):                                                 # the stern iron face on the door
        p.draw(LINE(cx - 4, -45 * s, cx - 1, -44 * s, 1, 1), m)
        p.draw(LINE(cx + 1, -44 * s, cx + 4, -45 * s, 1, 1), m)
        for ex in (cx - 3, cx + 2):
            p.put(ex, -43 * s, "coal", 0)
            p.put(ex + 1, -43 * s, "coal", 0)
        p.draw(LINE(cx, -43 * s, cx, -40 * s, 1, 4.6), m)
        p.draw(LINE(cx - 2, -38 * s, cx + 2, -38 * s, 1, 0), m)
    if op > 0.5:                                                  # open: a dark shell full of spikes, door swung right
        p.draw((-9 * s, -46 * s, 9 * s, -2, lambda x, y: 0 if (body(x, y) and abs(x) < 8 * s and y > -40 * s)
                or (x * x / 30 + (y + 42 * s) ** 2 / 20 < 1) else None), "coal", plain=True)
        for row in range(5):
            for c in range(4):
                x, y = -5 * s + c * 3.4 * s + (row % 2) * 1.6, -36 * s + row * 7 * s
                p.put(x, y, "steel", 5, glow=True)
                p.put(x, y + 1, "steel", 2, glow=True)
        p.draw(POLY([(9 * s, -46 * s), (19 * s, -41 * s), (19 * s, -3), (9 * s, -1)], 1.8), m)
        for row in range(5):
            for c in range(2):
                p.put(11 * s + c * 4, -36 * s + row * 7 * s + c, "steel", 5)
        p.attach.update(front=(0, -24 * s, 7 * s, 14 * s))
    else:
        face(0)
        p.draw(LINE(0, -36 * s, 0, -3, 1, 0.6), m)              # the seam where it opens
        for yb in (-30 * s, -14 * s):
            p.draw(BOX(-10 * s, yb, 20 * s, 2), m, i=1.6, clip=lambda x, y: body(x + 0.5, y + 0.5))
        p.rivets([(-7 * s, -27 * s), (6 * s, -27 * s), (-7 * s, -11 * s), (6 * s, -11 * s)])
        p.attach.update(front=(0, -22 * s, 8 * s, 12 * s), eyes=(0, -43 * s, 5 * s, 2), mouth=(0, -38 * s, 4 * s, 2),
                        lock=(0, -21 * s, 6 * s, 3), top=(0, -48 * s, 7 * s, 2))


def _spikes(p, o):
    s, m = o.s, o.mat or "steel"
    p.draw(BOX(-14 * s, -10 * s, 28 * s, 10 * s, 7 * s), "iron")
    for r_ in range(3):
        for c in range(5):
            x, y = -11 * s + c * 5.5 * s + (r_ % 2) * 2.5, -8 * s + r_ * 3 * s
            p.draw(POLY([(x - 1.5, y + 1), (x + 1.5, y + 1), (x, y - 8 * s)], lambda xx, yy, x=x: 5 if xx < x else 2.6), m)


AWN_COLS = ("cloth.red", "cloth.blue", "cloth.green", "cloth.yellow", "cloth.purple", "cloth.orange", "cloth.teal",
            "cloth.maroon", "cloth.navy", "cloth.forest", "cloth.pink", "cloth.sky")
AWN_TRIM = ("plaster", "cloth.white", "cloth.yellow", "cloth.navy", "cloth.maroon")


def _awn_look(p, m=None):
    """Seeded market cloth: colour, trim colour and pattern (stripes, wide stripes, plain with a band, checks)."""
    m = m or AWN_COLS[int(p.r(301) * len(AWN_COLS))]
    m2 = next(c for c in AWN_TRIM[int(p.r(302) * len(AWN_TRIM)):] + AWN_TRIM if c != m)
    pat = int(p.r(303) * 4)
    on = [lambda x, y: (x // 5) % 2, lambda x, y: (x // 9) % 2 == 0, lambda x, y: False,
          lambda x, y: (x // 5 + y // 4) % 2][pat]
    return m, m2, lambda x, y, i: (m2, i) if on(x, y) else i


def _awning(p, o, w=None):
    s = o.s
    m, m2, tex = _awn_look(p, o.mat)
    w = w or 56 * s
    p.shadow(0, 0, w / 2 + 2, 3)
    for x in (-w / 2 + 2, w / 2 - 4):
        p.draw(BOX(x, -44 * s, 2.5, 44 * s), "wood.brown")
    cloth = POLY([(-w / 2 - 3, -52 * s), (w / 2 + 3, -52 * s), (w / 2 + 6, -38 * s), (-w / 2 - 6, -38 * s)],
                 lambda x, y: 4.4 if y < -48 * s else 3.4)
    p.draw(cloth, m, tex=tex)
    scal = int(p.r(304) * 2)
    for x in range(round(-w / 2 - 6), round(w / 2 + 6), 5):            # hem: scallops or a straight fringe
        if scal:
            p.draw(BALL(x + 2.5, -38 * s, 2.5, 2, 2, 4), m if (x // 5) % 2 == 0 else m2, clip=lambda xx, yy: yy >= -38 * s)
        else:
            p.draw(BOX(x, -38 * s, 5, 3), m2, i=2 + (x // 5) % 2)
    return m, m2, tex


def _fruit(p, x, y, r, kind):
    p.draw(BALL(x, y, r, r * 0.92, 1.2, 4.6), kind)
    p.put(x - r * 0.45, y - r * 0.5, kind, 5)                        # the shine that makes it round
    if kind in ("apple", "pumpkin", "orange_fruit"):
        p.put(x, y - r, "wood.brown", 2)
        p.put(x + 1, y - r, "leaf", 4)


def _produce(p, o):
    s = o.s
    kind = o.variant or ["apple", "orange_fruit", "cabbage", "pumpkin"][int(p.r(171) * 4)]
    r = (4.2 if kind in ("cabbage", "pumpkin") else 2.8) * s
    for k in range(2):
        x = (k - 0.5) * 16 * s
        p.shadow(x, 0, 9, 2)
        p.draw(BALL(x, -5 * s, 8 * s, 6 * s, 1.5, 4), "burlap", clip=lambda xx, yy: yy > -8 * s,
               tex=lambda xx, yy, i: i - 1 if (xx + yy) % 3 == 0 else i + 0.4 if (xx - yy) % 3 == 0 else i)
        n = 2 if r > 3.5 else 3                                   # a little pyramid: a back row, then the top
        for j in range(n):
            _fruit(p, x - (n - 1) * r + j * 2 * r, -8 * s - r * 0.6, r, kind)
        for j in range(n - 1):
            _fruit(p, x - (n - 2) * r + j * 2 * r, -8 * s - r * 1.8, r, kind)


def _stall(p, o):
    s = o.s
    w = 58 * s
    cl, m2, tex = _awning(p, O(s=s, mat=o.mat), w)
    p.draw(BOX(-w / 2, -20 * s, w, 20 * s, 9 * s), "wood.oak", tex=t_planks(ay=0, every=5))
    p.draw(BOX(-w / 2 + 2, -11 * s, w - 4, 10 * s), cl, tex=tex)
    goods = ["apple", "cabbage", "orange_fruit", "bread", "grape"]
    for k in range(9):
        g = goods[int(p.r(k, 181) * len(goods))]
        p.draw(BALL(-w / 2 + 6 + k * (w - 12) / 8, -21 * s - (k % 2), 2.8, 2.4, 1.6, 5), g)


def _helm(p, o):
    s, m = o.s, o.mat or "wood.walnut"
    p.shadow(0, 0, 9, 3)
    p.draw(BOX(-4 * s, -20 * s, 8 * s, 20 * s, 3), m)
    cx, cy, r = 0, -30 * s, 12 * s
    for k in range(8):
        a = TAU * k / 8 + 0.2
        p.draw(LINE(cx, cy, cx + math.cos(a) * (r + 4), cy + math.sin(a) * (r + 4), 1.5, 3), m)
        p.draw(BALL(cx + math.cos(a) * (r + 4), cy + math.sin(a) * (r + 4), 1.6, 1.6, 2, 5), m)
    p.draw(RING(cx, cy, r, r, 2.4, 3.4), m)
    p.draw(RING(cx, cy, r, r, 0.8, 4.6), "brass")
    p.draw(BALL(cx, cy, 3, 3), "brass")


def _rope_coil(p, o):
    s, m = o.s, o.mat or "rope"
    R, h = 12 * s, 5 * s
    p.shadow(1, 0, R + 2, 3)
    p.draw(CYL(0, -1, R, h, R * 0.42, cap=False), m, tex=lambda x, y, i: i - 1.4 if (x + y) % 3 == 0 else i)   # twisted side
    yt = -1 - h
    for k in range(4):                                            # concentric turns, each ringed by a dark groove
        rx = R - k * 2.8 * s
        p.draw(BALL(0, yt, rx, rx * 0.42, 2.4, 4.8), m, tex=lambda x, y, i: i - 1 if (x - y) % 3 == 0 else i)
        if k:
            p.draw(RING(0, yt, rx + 0.4, rx * 0.42 + 0.4, 0.9, 1), m)
    p.draw(BALL(0, yt, 2.4 * s, 1.1, 0, 0.6), "coal", plain=True)
    p.draw(LINE(R - 1, -3, R + 5 * s, 0, 2, 3), m)


def _cannon(p, o):
    s, m = o.s, o.mat or "iron"
    if o.facing in ("south", "north"):                            # muzzle at us / breech at us
        p.shadow(2, -6, 16 * s, 8)
        p.draw(BOX(-10 * s, -16 * s, 20 * s, 14 * s, 6 * s), "wood.brown", tex=t_planks(ax=0, every=4))
        for cx in (-12 * s, 12 * s):
            _edge_wheel(p, cx, -8 * s, 7 * s)
        p.draw(BALL(0, -22 * s, 7 * s, 7 * s), m)
        if o.facing == "south":
            p.draw(RING(0, -22 * s, 6 * s, 6 * s, 1.5, 4.6), m)
            p.draw(BALL(0, -22 * s, 4 * s, 4 * s, 0, 0.5), "coal", plain=True)       # the bore
        else:
            p.draw(BALL(0, -22 * s, 2.5 * s, 2.5 * s, 2, 5), m)                       # cascabel knob
        return
    p.shadow(2, 0, 26 * s, 4)
    p.draw(BOX(-16 * s, -14 * s, 26 * s, 10 * s, 3), "wood.brown", tex=t_planks(ay=0, every=4))
    p.draw((-24 * s, -28 * s, 26 * s, -12 * s, lambda x, y: (min(4.6, max(1, 3.3 - 1.9 * (y + 20 * s) / (6.5 * s - x * 0.05)))
                                                               if abs(y + 20 * s) < 6.5 * s - (x + 24 * s) * 0.05 else None)), m)
    for x in (-18 * s, 0, 18 * s):
        p.draw(BOX(x, -27 * s, 2, 14 * s), m, add=0.8)
    p.draw(BALL(26 * s, -20 * s, 2, 5 * s, 0, 1), "coal", plain=True)
    _wheel(p, -6 * s, -6 * s, 6 * s)
    for k, (bx, by) in enumerate(((16, -3), (21, -3), (18.5, -7))):
        p.draw(BALL(bx * s, by * s, 2.6, 2.6, 1, 4), m)


def _icon(p, o):
    s, m = o.s, o.mat or "gold"
    p.shadow(0, 0, 12, 3)
    p.draw(BOX(-10 * s, -14 * s, 20 * s, 14 * s, 5), "marble", tex=t_stone(p.seed, 0, 0, 7, 10))
    p.draw(BOX(-9 * s, -40 * s, 18 * s, 26 * s), m)
    p.draw(BOX(-7 * s, -38 * s, 14 * s, 22 * s), "cloth.navy", i=2)
    p.draw(POLY([(-4 * s, -17 * s), (4 * s, -17 * s), (2 * s, -30 * s), (-2 * s, -30 * s)], 3.6), "cloth.red")
    p.draw(BALL(0, -32 * s, 2.4 * s, 2.6 * s, 3, 5), "#e8c8a0")
    p.draw(RING(0, -32 * s, 4.5 * s, 4.5 * s, 1, 5), "gold", glow=True)
    for k, cx in enumerate((-8 * s, 8 * s)):
        p.draw(CYL(cx, -14 * s, 1.4, 5, 0.7), "wax")
        p.flame(cx, -20 * s, 3, 4, k, light=k == 0)


def _offering_bowl(p, o):
    s, m = o.s, o.mat or "bronze"
    p.shadow(0, 0, 9, 3)
    p.draw(CYL(0, -1, 7 * s, 14 * s, 3), "marble", tex=lambda x, y, i: i - 1 if y % 5 == 0 else i)
    p.draw(BALL(0, -16 * s, 11 * s, 6 * s, 1.5, 5), m, clip=lambda x, y: y >= -17 * s)
    p.draw(CYL(0, -17 * s, 11 * s, 1, 3.2 * s), m)
    p.draw(BALL(0, -18 * s, 8 * s, 2 * s, 1, 2), "coal", plain=True)
    for k in range(5):
        p.draw(BALL(-6 + k * 3, -19 * s - (k % 2), 1.6, 1.3), "gold" if k % 2 else "apple")
    for k in range(4):
        ph = (p.t + k * 2) % N_ANIM
        x = round(math.sin(ph * 0.9 + k) * 1.5)
        p.put(x, -22 * s - ph * 2.2 - k, ((196, 192, 206),) * 6, 0, glow=True) if ph < 6 and (ph + k) % 2 == 0 else None


def _sconce(p, o):
    """Wall torch: iron plate + arm + cup at head height; stands on the wall face of its tile (layer "wall")."""
    s, m = o.s, o.mat or "iron"
    p.draw(BOX(-3, -46 * s, 6, 10 * s, 1), m)
    p.rivets([(-2, -44 * s), (1, -40 * s)], m)
    p.draw(LINE(0, -40 * s, 0, -46 * s, 2, 3), m)
    p.draw(BOX(-1, -56 * s, 3, 12 * s), "wood.brown")
    p.draw(BOX(-3, -58 * s, 7, 4, 2), m)
    p.flame(0.5, -58 * s, 6 * s, 11 * s)
    p.attach.update(front=(0, -44 * s, 3, 4), top=(0, -70 * s, 3, 2))


PAINT_SCENES = ("landscape", "portrait", "seascape", "still_life")


def _painting(p, o):
    """A framed painting on the wall: the scene comes from the variant or the seed (layer "wall")."""
    s, m = o.s, o.mat or "gold"
    v = o.variant or PAINT_SCENES[int(p.r(311) * len(PAINT_SCENES))]
    w, h, yb = 24 * s, 18 * s, -30 * s
    if v == "portrait":
        w, h = 16 * s, 22 * s
    x0, y0 = -w / 2, yb - h
    p.draw(BOX(x0 - 2, y0 - 2, w + 4, h + 4, 0), m, tex=lambda x, y, i: i + 1 if (x + y) % 4 == 0 else i)
    hz = y0 + h * 0.55

    def scene(x, y, i):
        if v == "portrait":
            d = ((x + 0.5) / (w * 0.22)) ** 2 + ((y - y0 - h * 0.38) / (h * 0.2)) ** 2
            if d < 1:
                return "#e8c09a", 4 - (x > 0)
            if y > y0 + h * 0.6 and abs(x + 0.5) < w * 0.38 - (y0 + h - y) * 0.1:
                return "cloth.maroon", 3
            return "#4a3a5a", 2 + (y < y0 + h / 2)
        if v == "still_life":
            if ((x - x0 - w * 0.4) / 4) ** 2 + ((y - y0 - h * 0.62) / 3.5) ** 2 < 1:
                return "apple", 4
            if ((x - x0 - w * 0.62) / 3) ** 2 + ((y - y0 - h * 0.6) / 3) ** 2 < 1:
                return "grape", 3
            return ("wood.brown", 2) if y > y0 + h * 0.72 else ("#5a4a3a", 2)
        if y < hz:                                                # sky with a low sun
            if ((x - x0 - w * 0.7) ** 2 + (y - y0 - h * 0.25) ** 2) < 7:
                return "yellow", 5
            return "sky" if mat_ok("sky") else "#8ab8e8", 3 + (y < y0 + h * 0.25)
        if v == "seascape":
            return "water", 2 + ((x + y) % 5 == 0) * 2
        return ("grass", 2 + (math.sin(x * 0.5) * 1.5 + hz + 2 > y)) if y < hz + 3 else ("grass", 3 - (x % 4 == 0))
    p.draw(BOX(x0, y0, w, h, 0), "#5a4a3a", tex=scene, plain=True)
    p.attach.update(front=(0, yb - h / 2, w / 2, h / 2), top=(0, y0 - 2, w / 2, 2), eyes=(0, y0 + h * 0.35, w / 3, 2),
                    lock=(0, yb + 1, 3, 2))


def _hull(p, s, L, D, m, yw):
    """A clinker-built hull side-on, bow to the right, at waterline yw, seen from above-front: the near side planks,
    the dark inside, the far gunwale curving behind."""
    hl = L / 2
    sheer = lambda x: yw - D - (abs(x) / hl) ** 3 * 4 * s          # noqa: E731  the near gunwale rises to bow and stern
    keel = lambda x: yw + 3 * s - (abs(x) / hl) ** (2.6 if x > 0 else 3.4) * (D + 6 * s)   # noqa: E731  pointed bow
    far = lambda x: sheer(x) - 9 * s * max(0.0, 1 - (x / hl) ** 2) ** 0.6   # noqa: E731
    p.draw((-hl, yw - D - 14 * s, hl, yw, lambda x, y: (1.2 + (y - far(x)) / (sheer(x) - far(x) + 0.1) * 1.4)
            if abs(x) < hl - 1 and far(x) <= y < sheer(x) else None), m, tex=lambda x, y, i: i - 0.8 if x % 6 == 0 else i)
    p.draw((-hl, yw - D - 15 * s, hl, yw, lambda x, y: 4.2 if abs(x) < hl - 1 and abs(y - far(x) + 0.5) < 1 else None), m)
    p.draw((-hl - 2, yw - D - 6 * s, hl + 3, yw + 4 * s,
            lambda x, y: (3.6 - (y - sheer(x)) / (keel(x) - sheer(x) + 0.1) * 1.8) if abs(x) < hl and sheer(x) <= y <= keel(x) else None),
           m, tex=lambda x, y, i: i - 1.3 if round(y - sheer(x)) % 3 == 0 else i)
    p.draw((-hl, yw - D - 7 * s, hl + 1, yw - D + 1, lambda x, y: 4.8 if abs(x) < hl and abs(y - sheer(x) + 0.5) < 1 else None), m)
    for k in range(3):                                            # still water around it
        for x in range(round(-hl - 4 + k * 5), round(hl + 4 - k * 3), 3 + k):
            p.decal[(x, round(yw + 3 * s + 1 + k))] = mat("water")[4 - k]
    return sheer, far


def _rowboat(p, o):
    s, m = o.s, o.mat or "wood.oak"
    L = 50 * s
    p.shadow(2, 2, L / 2, 4)
    sheer, far = _hull(p, s, L, 8 * s, m, -6 * s)
    for x in (-9 * s, 7 * s):                                     # thwarts (seats) across the inside
        p.draw(BOX(x - 2, far(x) + 1, 4, sheer(x) - far(x) - 1), m, i=4)
    p.draw(LINE(-18 * s, sheer(-18 * s) - 3 * s, 16 * s, sheer(16 * s) - 4 * s, 1.4, 4.4), "wood.tan")   # an oar inside
    p.draw(BOX(14 * s, sheer(16 * s) - 5.5 * s, 6 * s, 3, 1), "wood.tan")
    p.attach.update(front=(0, -8 * s, L / 3, 3 * s), top=(0, -20 * s, L / 3, 2))


def _sailboat(p, o):
    s, m, cl = o.s, "wood.oak", o.mat or "canvas"
    L = 76 * s
    p.shadow(3, 2, L / 2, 5)
    _hull(p, s, L, 10 * s, m, -6 * s)
    p.draw(BOX(-1, -74 * s, 3, 56 * s), "wood.brown")              # mast
    p.draw(LINE(-24 * s, -22 * s, 2, -22 * s, 2, 3), "wood.brown")  # boom
    p.draw(POLY([(-1, -72 * s), (-1, -24 * s), (-24 * s, -24 * s)],
                lambda x, y: 4.6 if x > -6 else 3.6 if x > -14 * s else 2.8), cl, tex=lambda x, y, i: i - 1 if y % 8 == 0 else i)
    p.draw(POLY([(3, -70 * s), (3, -26 * s), (26 * s, -26 * s)], lambda x, y: 4.2 if x < 10 else 3.2), cl)   # jib
    p.draw(LINE(2, -74 * s, 30 * s, -16 * s, 0.8, 1), "rope")
    p.draw(POLY([(2, -78 * s), (10 * s, -76 * s), (2, -74 * s)], 4), o.mat and "cloth.red" or "cloth.red")
    p.attach.update(front=(0, -10 * s, L / 3, 3 * s), top=(0, -78 * s, 3, 2))


# name -> (draw, footprint, animated, layer, variants)
PROPS = {
    "barrel": (_barrel, (1, 1), False, "object", ("closed", "open", "banded")),
    "crate": (_crate, (1, 1), False, "object", ("x", "brace", "plain", "stencil")),
    "chest": (_chest, (1, 1), False, "object", ("closed", "open")),
    "table": (_table, (2, 1), False, "object", ("rect", "round", "cloth")),
    "feast_table": (None, (3, 1), True, "object", ()),
    "chair": (_chair, (1, 1), False, "object", ()), "stool": (_stool, (1, 1), False, "object", ()),
    "bed": (_bed, (1, 2), False, "object", ()), "fourposter": (_fourposter, (2, 2), False, "object", ()),
    "bookshelf": (_bookshelf, (1, 1), False, "object", ()), "bookwall": (_bookwall, (3, 1), False, "object", ()),
    "cupboard": (_cupboard, (1, 1), False, "object", ()), "anvil": (_anvil, (1, 1), False, "object", ()),
    "cauldron": (_cauldron, (1, 1), True, "object", ()), "throne": (_throne, (1, 1), False, "object", ()),
    "altar": (_altar, (2, 1), True, "object", ()), "statue": (_statue, (1, 1), False, "object", ("sword", "orb", "praying")),
    "sarcophagus": (_sarcophagus, (1, 2), False, "object", ("closed", "open")),
    "rug": (_rug, (2, 1), False, "ground", ("diamond", "stripes", "medallion")),
    "bedroll": (_bedroll, (1, 2), False, "ground", ()),
    "banner": (_banner, (1, 1), True, "object", ("circle", "cross", "chevron", "star")),
    "door": (_door, (1, 1), False, "object", ("closed", "open")), "lever": (_lever, (1, 1), False, "object", ("up", "down")),
    "lectern": (_lectern, (1, 1), False, "object", ("closed", "open")), "scroll_rack": (_scroll_rack, (1, 1), False, "object", ()),
    "torch": (_torch, (1, 1), True, "object", ()), "brazier": (_brazier, (1, 1), True, "object", ()),
    "candle": (_candle, (1, 1), True, "object", ()), "lantern": (_lantern, (1, 1), True, "object", ()),
    "campfire": (_campfire, (1, 1), True, "object", ()), "hearth": (_hearth, (2, 1), True, "object", ()),
    "cookpot": (_cookpot, (1, 1), True, "object", ()),
    "tree": (_tree, (1, 1), True, "object", ("oak", "pine", "dead", "palm")), "bush": (_bush, (1, 1), False, "object", ()),
    "rock": (_rock, (1, 1), False, "object", ()), "boulder": (lambda p, o: _rock(p, o, 2.0), (2, 1), False, "object", ()),
    "log": (_log, (2, 1), False, "object", ()), "stump": (_stump, (1, 1), False, "object", ()),
    "flowers": (_flowers, (1, 1), True, "object", ()), "mushrooms": (_mushrooms, (1, 1), False, "object", ()),
    "fence": (_fence, (1, 1), False, "object", ()), "signpost": (_signpost, (1, 1), False, "object", ()),
    "well": (_well, (1, 1), True, "object", ()), "cart": (_cart, (2, 1), False, "object", ()),
    "wagon": (_wagon, (3, 2), False, "object", ()), "tent": (_tent, (2, 2), False, "object", ()),
    "gravestone": (_gravestone, (1, 1), False, "object", ("round", "square", "cross", "obelisk")),
    "pillar": (_pillar, (1, 1), False, "object", ("whole", "broken")), "crystals": (_crystals, (1, 1), True, "object", ()),
    "bones": (_bones, (1, 1), False, "object", ()), "pots": (_pots, (1, 1), False, "object", ()),
    "sacks": (_sacks, (1, 1), False, "object", ()),
    "keg": (_keg, (1, 1), False, "object", ()), "tankards": (_tankards, (1, 1), False, "object", ()),
    "platter": (_platter, (1, 1), False, "object", ()),
    "alembic": (_alembic, (1, 1), True, "object", ()), "potion_shelf": (_potion_shelf, (1, 1), True, "object", ()),
    "herbs": (_herbs, (1, 1), True, "object", ()),
    "cage": (_cage, (1, 1), False, "object", ("closed", "open")), "shackles": (_shackles, (1, 1), False, "object", ()),
    "rack": (_rack, (2, 1), False, "object", ()), "iron_maiden": (_iron_maiden, (1, 1), False, "object", ("closed", "open")),
    "spikes": (_spikes, (1, 1), False, "object", ()),
    "stall": (_stall, (2, 1), False, "object", ()), "awning": (_awning, (2, 1), False, "object", ()),
    "produce": (_produce, (1, 1), False, "object", ("apple", "orange_fruit", "cabbage", "pumpkin")),
    "helm": (_helm, (1, 1), False, "object", ()), "rope_coil": (_rope_coil, (1, 1), False, "object", ()),
    "cannon": (_cannon, (2, 1), False, "object", ()),
    "sconce": (_sconce, (1, 1), True, "wall", ()), "painting": (_painting, (1, 1), False, "wall", PAINT_SCENES),
    "rowboat": (_rowboat, (2, 1), False, "object", ()), "sailboat": (_sailboat, (3, 1), False, "object", ()),
    "icon": (_icon, (1, 1), True, "object", ()), "offering_bowl": (_offering_bowl, (1, 1), True, "object", ()),
}


def _feast_table(p, o):
    s, m = o.s, o.mat or "wood.walnut"
    w, d = 88 * s, 22 * s
    p.shadow(0, 0, w / 2 + 3, 5)
    for lx in (-w / 2 + 3, -2, w / 2 - 6):
        p.draw(BOX(lx, -14 * s, 4, 14 * s), m, i=2)
    p.draw(BOX(-w / 2, -14 * s - d - 4, w, d + 4, d), m, tex=t_planks(ay=0, every=6, shift=2))
    p.draw(BOX(-w / 2 + 4, -14 * s - d + 4, w - 8, 6), "cloth.red", tex=t_folds(0, 6))
    for k in range(6):
        x = -w / 2 + 10 + k * (w - 20) / 5
        p.draw(BALL(x, -14 * s - d + 2 + (k % 2) * 12, 4, 2, 3, 5), "pewter")
        if k % 2:
            p.draw(CYL(x + 5, -14 * s - d + 5, 2, 5, 1), "pewter")
    p.ox, p.oy = -6, -14 * s - d + 10
    _platter(p, O(s=0.8 * s, mat=None, variant=None, open=0))
    p.ox, p.oy = 0, 0
    for k, x in enumerate((-w / 4, w / 4)):
        p.draw(CYL(x, -14 * s - d + 8, 1.6, 8, 0.8), "wax")
        p.flame(x, -14 * s - d - 1, 3, 5, k)


PROPS["feast_table"] = (_feast_table, (3, 1), True, "object", ())
INTERACTIVE = {"chest": ("closed", "open"), "door": ("closed", "open"), "lever": ("up", "down"), "lectern": ("closed", "open"),
               "sarcophagus": ("closed", "open"), "iron_maiden": ("closed", "open"), "cage": ("closed", "open"),
               "barrel": ("closed", "open")}
SEED_VARIANTS = {"crate", "table", "statue", "rug", "banner", "gravestone", "produce", "painting"}
PROP_SYN = {"keg_stand": "keg", "box": "crate", "coffer": "chest", "treasure": "chest", "desk": "table", "seat": "chair",
            "bench": "stool", "cot": "bed", "bookcase": "bookshelf", "books": "bookshelf", "library": "bookwall",
            "wardrobe": "cupboard", "cabinet": "cupboard", "pot": "pots", "kettle": "cauldron", "shrine": "altar",
            "idol": "statue", "carpet": "rug", "flag": "banner", "standard": "banner", "lamp": "lantern", "fire": "campfire",
            "bonfire": "campfire", "firepit": "campfire", "shrub": "bush", "stone": "rock", "stones": "rock",
            "trunk": "log", "flower": "flowers", "mushroom": "mushrooms", "toadstools": "mushrooms", "sign": "signpost",
            "grave": "gravestone", "tombstone": "gravestone", "headstone": "gravestone", "column": "pillar",
            "crystal": "crystals", "skull": "bones", "bone": "bones", "vase": "pots", "urn": "pots", "jar": "pots",
            "sack": "sacks", "bag": "sacks", "oak": "tree", "pine": "tree", "palm": "tree", "banquet_table": "feast_table",
            "big_table": "feast_table", "long_table": "feast_table", "canopy_bed": "fourposter", "four_poster": "fourposter",
            "coffin": "sarcophagus", "tomb": "sarcophagus", "gate": "door", "switch": "lever", "book": "lectern",
            "scrolls": "scroll_rack", "fireplace": "hearth", "oven": "hearth", "mug": "tankards", "mugs": "tankards",
            "tankard": "tankards", "food": "platter", "plate": "platter", "flask": "alembic", "still": "alembic",
            "potions": "potion_shelf", "herb_rack": "herbs", "drying_rack": "herbs", "manacles": "shackles",
            "chains": "shackles", "maiden": "iron_maiden", "spike_trap": "spikes", "market_stall": "stall",
            "fruit": "produce", "vegetables": "produce", "basket": "produce", "wheel": "helm", "ships_wheel": "helm",
            "rope": "rope_coil", "shrine_icon": "icon", "offering": "offering_bowl",
            "sleeping_bag": "bedroll", "covered_wagon": "wagon", "caravan": "wagon", "wall_torch": "sconce",
            "wall_sconce": "sconce", "picture": "painting", "boat": "rowboat", "skiff": "rowboat",
            "dinghy": "rowboat", "sailing_boat": "sailboat", "sloop": "sailboat"}
VAR_SYN = {"opened": "open", "shut": "closed", "fir": "pine", "spruce": "pine", "conifer": "pine", "bare": "dead",
           "withered": "dead", "intact": "whole", "ruined": "broken", "cracked": "broken", "pulled": "down",
           "raised": "up", "apples": "apple", "oranges": "orange_fruit", "cabbages": "cabbage", "pumpkins": "pumpkin"}
SIZES = {"tiny": 0.6, "small": 0.78, "medium": 1.0, "large": 1.3, "big": 1.3, "huge": 1.6}
STATE_SYN = {"ruined": "broken", "smashed": "broken", "overgrown_moss": "mossy", "moss": "mossy", "snow": "snowy"}
PROP_ACT = {"container": ("open", "search"), "light": ("light", "extinguish"), "seat": ("sit",), "bed": ("rest",),
            "holy": ("pray",), "read": ("read",), "lever": ("pull",), "door": ("open", "close", "knock"),
            "boat": ("board", "row", "sail")}
ACT_OF = {**{k: "container" for k in ("chest", "barrel", "crate", "cupboard", "sarcophagus", "sacks", "pots", "keg", "cage",
                                       "iron_maiden", "potion_shelf", "wagon", "cart")},
          **{k: "light" for k in ("torch", "brazier", "candle", "lantern", "campfire", "hearth", "cookpot", "sconce")},
          **{k: "boat" for k in ("rowboat", "sailboat")}, "painting": "read",
          **{k: "seat" for k in ("chair", "stool", "throne")}, **{k: "bed" for k in ("bed", "fourposter", "bedroll", "tent")},
          **{k: "holy" for k in ("altar", "icon", "offering_bowl", "statue")},
          **{k: "read" for k in ("lectern", "bookshelf", "bookwall", "scroll_rack", "signpost", "gravestone")},
          "lever": "lever", "door": "door"}


# ---------------------------------------------------------------- traits

DICE = ("1d4", "1d6", "2d6")
FX_LVL = ("normal", "high", "high")                # auras read in a still even at level 1
CREATURES = ("rats", "spiders", "maggots")
VIS = ("obvious", "subtle", "hidden")


def _el_ramp(el):
    """6 tones dark -> light for an effect element (its ramp is hot -> cool) or any colour."""
    return tuple(reversed(E.RAMPS[el])) + (E.RAMPS[el][0],) if el in E.RAMPS else mat(el)


def _el_rgb(el):
    return tuple(E.RAMPS[el][2]) if el in E.RAMPS else mat(el)[4]


def _el_fx(el):
    return el if el in E.RAMPS else _hexof(el)


def tr_enchanted(p, L, el, full):
    _motes(p, _el_ramp(el), 2 + 2 * L, rise=0.6, idx=(5, 4, 3), salt=1)
    if L >= 2:
        _glyphs(p, _el_ramp(el), L - 1, salt=1)


def tr_cursed(p, L, prm, full):
    if not full:                                                  # tell: one faint vein
        _crack(p, 1, "#4a1a5a", 2, salt=2, length=5)
        return
    _crack(p, 1 + L, "#3a1046", 1, salt=2, length=7 + 2 * L)
    _motes(p, mat("#3a1046"), 2 * L, rise=0.5, idx=(1, 2), salt=2)


def tr_haunted(p, L, prm, full):
    if p.t % 4 == 0 or full:
        for (x, y) in _top_edges(p):
            if _h(p.seed, x, 3) < 0.2 + 0.1 * L:
                p.put(x, y, "#c8dcff", 4)
    if full:
        tx, ty, _, _ = _at(p, "top")
        bob = round(math.sin(p.ph) * 2)
        cx, cy = tx + 6, ty - 8 - bob
        for y in range(round(cy - 5), round(cy + 7)):
            for x in range(round(cx - 4), round(cx + 5)):
                d = ((x - cx) / 4.5) ** 2 + ((y - cy) / 6) ** 2
                if d < 1 and E._keep(x, y, 0.5 + 0.15 * L - max(0, y - cy) * 0.1):
                    p.put(x, y, "#d8e8ff", 5 if d < 0.5 else 4, glow=True)
        for ex in (-2, 1):
            p.put(cx + ex, cy - 1, VOID, 0, glow=True)
        p.put(cx, cy + 2, VOID, 0, glow=True)


def tr_sacred(p, L, prm, full):
    cx, y0, hw, _ = _at(p, "top")
    rx = min(9, hw * 2 / 3 + 2)
    for k in range(int(TAU * rx * 1.4)):
        a = TAU * k / int(TAU * rx * 1.4)
        p.put(cx + math.cos(a) * rx, y0 - 6 + math.sin(a) * 2.2, "gold", 5 if (k + p.t) % 6 < 3 else 4, glow=True)
    _motes(p, E.RAMPS["holy"], 1 + 2 * L, rise=0.7, idx=(0, 1, 2), salt=4)


def tr_burning(p, L, prm, full):
    _burning(p, L)


def tr_smouldering(p, L, prm, full):
    _darken(p, 1)
    for (x, y) in _top_edges(p) + _solid(p)[::7]:
        if _h(p.seed, x, y, 31) < 0.07 * L:
            p.put(x, y, FIRE, 1 + (p.t + x) % 3, glow=True)


def tr_charred(p, L, prm, full):
    for (x, y) in _solid(p):
        m, i = p.px[(x, y)]
        p.put(x, y, CHAR, max(0, i - 1)) if _vn(p.seed, x, y, 3) < 0.35 + 0.2 * L else p.put(x, y, m, max(0, i - 2))
    _crack(p, L, "coal", 0, salt=5)


def tr_frozen(p, L, prm, full):
    for k in _solid(p):                                           # everything goes cold and pale ...
        m, i = p.px[k]
        p.px[k] = (_tinted(m, (200, 228, 255), round(0.22 + 0.14 * L, 2)), i)
        if _h(p.seed, *k, 6) < 0.03 * L:                          # ... with frost glints
            p.put(*k, "ice", 5)
    for (x, y) in _top_edges(p):
        p.put(x, y, "ice", 5 if _h(p.seed, x, 7) < 0.5 else 4)
    for (x, y) in _bottom_edges(p):
        if _h(p.seed, x, y, 32) < 0.1 * L:
            for j in range(1 + int(_h(p.seed, x, 33) * (L + 1))):
                p.put(x, y + 1 + j, "ice", 5 - j)
    if L >= 2:
        _snowy(p, 0.35 * L)


def tr_wet(p, L, prm, full):
    _darken(p, 1)
    for (x, y) in _solid(p):                                      # glossy streaks where the water runs down
        if (x * 5 + p.seed) % (7 - L) == 0 and _vn(p.seed + 21, x, y, 3) < 0.6:
            m, i = p.px[(x, y)]
            p.px[(x, y)] = (m, min(len(m) - 1, i + 2))
    for (x, y) in _top_edges(p):
        if _h(p.seed, x, y, 34) < 0.35 + 0.15 * L:
            p.put(x, y, p.px[(x, y)][0], 5, f=p.fam.get((x, y)))
    _drips(p, "water", L + 2, salt=7)
    rx, w = 7 + 2 * L, mat("water")
    for y in range(-1, 3):                                        # a puddle: dark rim, sheen, glints
        for x in range(-rx - 1, rx + 3):
            d = ((x - 1) / rx) ** 2 + ((y - 1) / 2) ** 2
            if d <= 1:
                p.decal[(x, y)] = w[1] if d > 0.6 else w[3 if (x + y) % 4 else 4]
    for gx in (-rx // 2, 2, (p.t * 2) % (2 * rx) - rx + 1):
        p.decal[(gx, 0)] = w[5]


def tr_steaming(p, L, prm, full):
    tr_wet(p, 1, prm, full)


def tr_overgrown(p, L, prm, full):
    _mossy(p, L)
    pts = _bottom_edges(p, above=1) or _solid(p)
    for k in range(L + 1):
        if not pts:
            break
        x, y = pts[int(_h(p.seed, k, 35) * len(pts))]
        for j in range(5 + 5 * L):
            if (x, y) in p.px:
                p.put(x, y, "moss", 2 + (j % 2))
                if j % 2:
                    p.put(x + (1 if j % 4 == 1 else -1), y, "leaf", 4)
                if L >= 3 and j % 5 == 4:
                    p.put(x, y - 1, "pink" if k % 2 else "yellow", 5, glow=True)
            r = _h(p.seed, k, j, 36)
            x, y = x + (-1 if r < 0.3 else 1 if r > 0.7 else 0), y - 1


def tr_rotting(p, L, prm, full, paused=False):
    _patch(p, "rot", 0.18 + 0.14 * L, 3, salt=8)
    for (x, y) in _solid(p):
        if _vn(p.seed + 9, x, y, 2) < 0.05 * L:
            p.put(x, y, "coal", 0)
    if not paused:
        x0, y0, x1, y1 = _bb(p)
        for k in range(L + 1):
            a = TAU * (p.t / N_ANIM) * (1 if k % 2 else -1) + k * 2
            p.put((x0 + x1) / 2 + math.cos(a) * (5 + k * 2), y0 - 3 + math.sin(a) * 2.5, VOID, 0, glow=True)


def tr_infested(p, L, crit, full):
    x0, y0, x1, y1 = _bb(p)
    if crit == "spiders":
        _webs(p, 1 + (L > 1))
        for k in range(L):
            x = x0 + 3 + k * 6
            d = 3 + round((math.sin(p.ph + k * 2) + 1) * 3)
            col = [yy for (xx, yy) in p.px if xx == x] or [y0]
            yt = min(col)
            for j in range(d):
                p.put(x, yt + j, WEB, 0, glow=True)
            p.put(x, yt + d, VOID, 0, glow=True)
            p.put(x + 1, yt + d, VOID, 0, glow=True)
            for dx in (-1, 2):
                p.put(x + dx, yt + d - 1 + (p.t % 2), VOID, 0, glow=True)
    elif crit == "maggots":
        tops = _top_edges(p) or _solid(p)
        for k in range(3 * L):
            x, y = tops[int(_h(p.seed, k, 37) * len(tops))]
            o = (p.t + k) % 2
            p.put(x + o, y, WEB, 0, glow=True)
            p.put(x + o + 1, y + (o == 0), WEB, 0, glow=True)
    else:                                                          # rats scurry along the base
        span = (x1 - x0) + 12
        for k in range(L):
            u = ((p.t * 3 + k * 11) % (2 * span)) / span
            _rat(p, x0 - 6 + (u if u < 1 else 2 - u) * span, -1 - k * 2, 1 if u < 1 else -1, k)


def _rat(p, x, y, d, k=0):
    """A side-on rat facing d (+1 right): hunched body, pointed head, round ears, wavy pink tail, feet."""
    fur, x, y = "#6e6470", round(x), round(y)
    p.draw(BALL(x, y - 2.5, 3.4, 2.4, 1.6, 4.4), fur)
    p.draw(BALL(x + d * 3.5, y - 2.5, 2, 1.6, 2, 4.6), fur)
    p.put(x + d * 5.5, y - 2, fur, 3)
    p.put(x + d * 6, y - 2, "flesh", 3)                          # nose
    p.put(x + d * 2.5, y - 5, fur, 4)                            # ear
    p.put(x + d * 2.5, y - 4, "flesh", 2)
    p.put(x + d * 4, y - 3, VOID, 0, glow=True)                  # eye
    for j in range(7):                                           # tail curls behind
        p.put(x - d * (4 + j), y - 1 - round(math.sin(j * 0.9 + p.t + k) * 1.2) * (j > 1), "flesh", 3 - (j > 4))
    for fx in (-1, 2):
        p.put(x + d * fx, y, "coal", 1)


def tr_bloodstained(p, L, prm, full):
    _bloody(p, L + 1)


def tr_dried_blood(p, L, prm, full):
    _bloody(p, L + 1, "dried")


def tr_ancient(p, L, prm, full):
    for k in _solid(p):
        m, i = p.px[k]
        p.px[k] = (_faded(m, 0.2 * L), i)
    for k in list(p.px):
        x, y = k
        if k not in p.glow and y < -3 and sum(q not in p.px for q in ((x + 1, y), (x - 1, y), (x, y - 1))) >= 1 \
                and _h(p.seed, x, y, 38) < 0.05 * L:
            p.remove(k)
    _crack(p, L, "coal", 1, salt=10, length=6 + 2 * L)


def tr_gilded(p, L, prm, full):
    edges = [k for k in _solid(p) if (k[0], k[1] - 1) not in p.px or (k[0] - 1, k[1]) not in p.px]
    for (x, y) in edges:
        if _h(p.seed, x, y, 39) < 0.3 + 0.25 * L:
            p.put(x, y, "gold", 4 + ((x - y) % 3 == 0))
    if edges:
        x, y = edges[(p.t * 5) % len(edges)]
        for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
            p.put(x + dx, y + dy, WEB, 0, glow=True)


def tr_runed(p, L, col, full):
    r = mat(col)
    _glyphs(p, tuple(tuple(min(255, c + 60) for c in r[5]) for _ in range(6)) if p.t % 4 < 2 else r, 1 + L, salt=11)


def tr_trapped(p, L, prm, full):
    x0, y0, x1, y1 = _bb(p)
    if not full:                                                  # tell: a hairline wire on the floor
        for x in range(x1 + 1, x1 + 10):
            if x % 2 == 0 or L > 1:
                p.put(x, -1, "steel", 3, glow=True)
        return
    for x in range(x0 - 10, x1 + 12):
        p.put(x, -1, "#ff5050", 4 + (x % 2), glow=True)
    cx, cy, hw, hh = _at(p, "lock")
    p.draw(LINE(cx + hw - 2, cy, cx + hw + 4, cy - 2, 1, 5), "steel", glow=True)
    p.put(cx + hw + 5, cy - 3, "#ff3030", 5, glow=True) if p.t % 2 == 0 else None
    p.draw(BOX(x0 - 8, -2, 6, 2), "iron", i=3)


def tr_locked(p, L, prm, full):
    cx, cy, _, _ = _at(p, "lock")
    hw = _at(p, "front")[2]
    cx, cy = round(cx), round(cy)
    if L >= 2:
        for x in range(round(cx - hw), round(cx + hw) + 1):
            if (x, cy + 1) in p.px:
                p.put(x, cy + 1, "iron", 3 + (x % 2))
                p.put(x, cy + 2, "iron", 1 + (x % 2))
    if L >= 3:
        for j in range(-6, 7):
            for e in (-1, 1):
                q = (cx + j, cy + e * j // 2 - 2)
                if q in p.px:
                    p.put(*q, "iron", 2 + (j % 2) * 2)
    p.draw(RING(cx, cy - 2, 2.2, 2.4, 1, 4), "steel")
    p.draw(BOX(cx - 3, cy - 1, 6, 5, 1), "brass")
    p.put(cx, cy + 1, "coal", 0)
    p.put(cx, cy + 2, "coal", 0)


def tr_sealed(p, L, col, full):
    cx, cy, hw, hh = _at(p, "seal")
    rad = min(7, hw - 1, hh)
    r = mat(col)
    i = 5 if p.t % 4 < 2 else 4
    p.draw(RING(cx, cy, rad, rad, 1, i), r, glow=True, clip=lambda x, y: (x, y) in p.px)
    if L >= 2:
        p.draw(RING(cx, cy, rad + 2.5, rad + 2.5, 1, i - 1), r, glow=True, clip=lambda x, y: (x, y) in p.px)
    for k in range(3):
        a, b = -math.pi / 2 + k * TAU / 3, -math.pi / 2 + (k + 1) * TAU / 3
        p.draw(LINE(cx + math.cos(a) * rad, cy + math.sin(a) * rad, cx + math.cos(b) * rad, cy + math.sin(b) * rad, 1, i), r,
               glow=True, clip=lambda x, y: (x, y) in p.px)


def tr_hidden_compartment(p, L, prm, full):
    x0, y0, x1, y1 = _bb(p)
    cx, cy, hw, hh = _front(p)
    if not full:                                                  # tell: a draught curling from a seam
        for j in range(5):
            x = x1 + 1 + j + (p.t % 3)
            y = round(cy + 2 + math.sin(j * 1.3 + p.ph * 2))
            if (j + p.t) % 2 == 0:
                p.put(x, y, ((214, 224, 236),) * 6, 0, glow=True)
        return
    bx, by = round(cx - 4), round(cy + hh * 0.35)
    p.draw(BOX(bx, by, 8, 5), "coal", i=0, plain=True)
    p.draw(BOX(bx - 1, by - 1, 10, 1), "wood.tan", i=5)
    p.put(bx + 3, by + 3, "gold", 5, glow=True)
    p.put(bx + 5, by + 2, "gold", 4, glow=True)


def tr_mimic(p, L, prm, full):
    if not full:
        return                                                    # tell = the breathing bob (applied after drawing)
    x0, y0, x1, y1 = _bb(p)
    mx, ty, _, _ = _at(p, "mouth")
    ty = round(ty)
    for x in range(x0 + 1, x1):
        if (x, ty) in p.px:
            p.put(x, ty, "flesh", 0)
            p.put(x, ty + 1, VOID, 0, glow=True)
            if x % 3:
                p.put(x, ty - (x % 3 == 1), WEB, 0, glow=True)
            if (x + 1) % 3:
                p.put(x, ty + 2 + ((x + 1) % 3 == 1), WEB, 0, glow=True)
    cx = round(mx)
    for j in range(3 + L + (p.t % 2)):
        p.put(cx + (j > 2) * (1 if p.t % 4 < 2 else -1), ty + 2 + j, "flesh", 4 - (j > 3), glow=True)
    ex, ey, ehw, _ = _at(p, "eyes")
    _eyes(p, round(ex), round(ey), p.t % N_ANIM == 6, (p.t // 2) % 3 - 1, max(2, min(4, round(ehw) - 1)), pupil=mat("#d01010"))


def tr_sentient(p, L, prm, full):
    cx, cy, hw, hh = _at(p, "eyes")
    _eyes(p, round(cx), round(cy), p.t % N_ANIM == 5, (p.t // 3) % 3 - 1, max(2, min(2 + L, round(hw) - 1)))


def tr_whispering(p, L, prm, full):
    x0, y0, x1, y1 = _bb(p)
    for k in range(L + (1 if full else 0)):
        ph = (p.t + k * 3) % N_ANIM
        if (ph + k) % 3 == 2 and not full:
            continue
        x, y = x1 + 2 + ph, y0 + 4 + k * 6 - ph // 2
        for dx, dy in ((0, -1), (1, 0), (0, 1)):
            p.put(x + dx, y + dy, "#c8b4f0", 4 + full, glow=True)


def tr_unstable(p, L, prm, full):
    _crack(p, 1 + L, E.RAMPS["lightning"], (p.t + 1) % 3, glow=True, salt=12, length=6 + L * 2)


def tr_poisoned(p, L, prm, full):
    for (x, y) in _top_edges(p):
        if _h(p.seed, x, y, 40) < (0.12 if not full else 0.25 + 0.12 * L):
            p.put(x, y, E.RAMPS["poison"], 2 if full else 3)
    if full:
        _drips(p, E.RAMPS["poison"], L + 1, salt=13)


def tr_radiant(p, L, prm, full):
    cx, y0, _, _ = _at(p, "top")
    for k in range(3 + 2 * L):
        a = -math.pi / 2 + (k - (2 + L)) * 0.32
        for j in range(4, 9 + 3 * L):
            x, y = cx + math.cos(a) * j * 1.2, y0 + 4 + math.sin(a) * j * 1.2
            if (round(x) + round(y) + p.t) % 2 == 0 and (round(x), round(y)) not in p.px:
                p.put(x, y, E.RAMPS["holy"], 1 + (j > 6 + 2 * L), glow=True)


def tr_voidtouched(p, L, prm, full):
    _crack(p, 1 + L, VOID, 0, glow=True, salt=14, length=6 + 2 * L)
    for k in _solid(p):
        if _vn(p.seed + 15, *k, 3) < 0.06 * L:
            p.put(*k, "#3a1460", 2)
    _motes(p, VOID, 2 * L + 1, rise=0.6, idx=(0,), salt=15)


def tr_fey(p, L, prm, full):
    x0, y0, x1, y1 = _bb(p)
    rx = (x1 - x0) / 2 + 5
    for k in range(5 + 3 * L):
        a = TAU * k / (5 + 3 * L) + 0.3
        x, y = (x0 + x1) / 2 + math.cos(a) * rx, 1 + math.sin(a) * 3
        if math.sin(a) < -0.2:
            continue
        if k % 2:
            p.put(x, y - 1, "red", 4)
            p.put(x, y, "wax", 4)
        else:
            p.put(x, y - 1, ["pink", "cyan", "yellow"][k % 3], 5, glow=True)
    _motes(p, mat("pink"), 2 + 2 * L, rise=0.5, idx=(5, 4), salt=16, spread=1.4)


def tr_rusted(p, L, prm, full):
    """Rust only grows on iron and steel; a prop with none reports the trait as ignored (returns "n/a")."""
    iron = {mat(k) for k in ("iron", "steel", "blackiron")}
    metal = [k for k in _solid(p) if p.px[k][0] in iron]
    if not metal:
        return "n/a"
    ok = set(metal)
    _patch(p, "rust", 0.25 + 0.15 * L, 3, salt=17, only=ok.__contains__)
    for (x, y) in metal[::7][:3 * L]:                             # rust streaks run down from the iron
        for j in range(1, 2 + L):
            if (x, y + j) in p.px and (x, y + j) not in p.glow:
                p.put(x, y + j, "rust", 2, f=p.fam.get((x, y + j)))


def _rim(p, rgb, amt):
    """Tint the silhouette edge toward an aura colour: presence in a still frame, before the particles."""
    px = p.px
    for (x, y) in _solid(p):
        if (x + 1, y) not in px or (x - 1, y) not in px or (x, y - 1) not in px or (x, y + 1) not in px:
            m, i = px[(x, y)]
            px[(x, y)] = (_tinted(m, rgb, amt), i)


def tr_cobwebbed(p, L, prm, full):
    _webs(p, min(2, L))
    if L >= 3:
        _patch(p, "#b8b4ac", 0.15, 3, salt=18)


def tr_carved(p, L, prm, full):
    x0, y0, x1, y1 = _bb(p)
    band = (y0 + (y1 - y0) * (0.5 - 0.12 * L), y0 + (y1 - y0) * (0.62 + 0.1 * L))
    for (x, y) in _solid(p):
        if band[0] <= y <= band[1] and x0 + 2 < x < x1 - 2 and ((x + y) % 6 == 0 or (x - y) % 6 == 0):
            m, i = p.px[(x, y)]
            p.px[(x, y)] = (m, max(0, i - 2))
            if (x, y + 1) in p.px and (x, y + 1) not in p.glow:
                m2, i2 = p.px[(x, y + 1)]
                p.px[(x, y + 1)] = (m2, min(len(m2) - 1, i2 + 1))


def tr_cracked(p, L, prm, full):
    _crack(p, 2 * L, "coal", 0, salt=19, length=7 + 2 * L)


def tr_ashen(p, L, prm, full):
    _patch(p, "#8a8688", 0.2 + 0.15 * L, 3, salt=20)
    _motes(p, mat("#8a8688"), 2 * L, rise=-0.6, idx=(3, 4), salt=20)


def tr_ruined(p, L, prm, full):
    _broken(p, keep=(0.85, 0.6, 0.4)[L - 1])


def tr_snowy(p, L, prm, full):
    _snowy(p, 0.35 + 0.3 * L)


def T(draw, vis="obvious", param=None, default=None, anim=True, fx=None, light=None, dc=None, dmg=None, hint="", act=(),
      where="any"):
    """where: "any", "prop" (mimic) or "building" (abandoned, fortified, festive, plague, wealthy)."""
    return {"draw": draw, "vis": vis, "param": param, "default": default, "anim": anim, "fx": fx, "light": light,
            "dc": dc or {}, "dmg": dmg, "hint": hint, "act": tuple(act), "where": where}


TRAITS = {
    "enchanted": T(tr_enchanted, param="element", default="arcane", fx=lambda L, e: ["glow", _el_fx(e), FX_LVL[L - 1]],
                   light=lambda L, e: (_el_rgb(e), 1 + L, 0.2), dc={"arcana": 11}, hint="It hums with {p} magic.",
                   act=("dispel", "attune")),
    "cursed": T(tr_cursed, vis="subtle", fx=lambda L, e: ["smoke", "#4a2060", FX_LVL[L - 1]], dc={"arcana": 13, "will": 12},
                dmg="necrotic", hint="A cold dread clings to it.", act=("dispel", "destroy")),
    "haunted": T(tr_haunted, vis="subtle", fx=lambda L, e: ["smoke", "#c8dcff", "low"], light=lambda L, e: ((170, 200, 255), 1, 0.6),
                 dc={"will": 12}, dmg="psychic", hint="Something unseen lingers here.", act=("listen", "exorcise")),
    "sacred": T(tr_sacred, fx=lambda L, e: ["glow", "holy", "low" if L < 3 else "normal"], light=lambda L, e: ((255, 236, 170), 1 + L, 0.1),
                dc={"religion": 10}, hint="It is holy; the faithful find comfort here.", act=("pray", "consecrate")),
    "burning": T(tr_burning, light=lambda L, e: ((255, 150, 60), 2 + L, 0.5), dc={"dex": 12}, dmg="fire",
                 hint="It is on fire.", act=("douse",)),
    "smouldering": T(tr_smouldering, fx=lambda L, e: ["smoke", "#8a8a92", "low"], light=lambda L, e: ((230, 90, 40), 1, 0.5),
                     dmg="fire", hint="Embers still glow in it.", act=("douse", "stoke")),
    "charred": T(tr_charred, anim=False, dc={"strength": 8}, hint="Blackened and brittle from fire.", act=("break",)),
    "frozen": T(tr_frozen, anim=False, fx=lambda L, e: ["sparks", "frost", "low"] if L >= 3 else None, dc={"strength": 13},
                dmg="cold", hint="Rimed in ice.", act=("thaw", "break")),
    "wet": T(tr_wet, hint="Soaked through.", act=("dry",)),
    "steaming": T(tr_steaming, fx=lambda L, e: ["smoke", "white", "low"], dmg="fire", hint="Steam hisses off it."),
    "overgrown": T(tr_overgrown, anim=False, dc={"strength": 11}, hint="Plants have claimed it.", act=("clear", "harvest")),
    "rotting": T(tr_rotting, dc={"strength": 7}, hint="It is rotting and weak.", act=("break",)),
    "infested": T(tr_infested, param="creature", default="rats", dc={"dex": 10}, dmg="piercing",
                  hint="Something lives in it ({p}).", act=("clear", "flush")),
    "bloodstained": T(tr_bloodstained, anim=False, dc={"investigation": 10}, hint="Fresh blood: something happened here.",
                      act=("investigate", "clean")),
    "dried_blood": T(tr_dried_blood, anim=False, dc={"investigation": 12}, hint="Old dried blood.", act=("investigate",)),
    "ancient": T(tr_ancient, anim=False, dc={"history": 13}, hint="Older than the place around it.", act=("study",)),
    "gilded": T(tr_gilded, dc={"appraise": 10}, hint="Trimmed in gold leaf.", act=("appraise", "scrape")),
    "runed": T(tr_runed, param="colour", default="cyan", light=lambda L, c: (mat(c)[5], L, 0.3), dc={"arcana": 12},
               hint="Runes glow on it in {p}.", act=("read", "dispel")),
    "trapped": T(tr_trapped, vis="hidden", dc={"perception": 15, "disarm": 13}, dmg="piercing", hint="A trap is set on it.",
                 act=("disarm", "trigger")),
    "locked": T(tr_locked, anim=False, dc={"lockpick": 12, "strength": 15}, hint="It is locked.", act=("unlock", "pick", "force")),
    "sealed": T(tr_sealed, param="colour", default="purple", fx=lambda L, c: ["shield", _hexof(c), "low"] if L >= 3 else None,
                light=lambda L, c: (mat(c)[5], 1 + L, 0.2), dc={"arcana": 14}, hint="Sealed by a {p} ward.",
                act=("dispel", "break_seal")),
    "hidden_compartment": T(tr_hidden_compartment, vis="hidden", dc={"investigation": 14}, hint="It has a hidden compartment.",
                            act=("search", "open_compartment")),
    "mimic": T(tr_mimic, vis="hidden", dc={"perception": 16}, dmg="piercing", hint="It is a mimic.", act=("attack", "feed", "flee"),
               where="prop"),
    "sentient": T(tr_sentient, dc={"persuasion": 12}, hint="It watches you.", act=("talk",)),
    "whispering": T(tr_whispering, vis="subtle", dc={"will": 11}, dmg="psychic", hint="Faint whispers come from it.", act=("listen",)),
    "unstable": T(tr_unstable, fx=lambda L, e: ["sparks", "lightning", FX_LVL[L - 1]], light=lambda L, e: ((160, 200, 255), 1 + L, 0.9),
                  dc={"arcana": 13}, dmg="lightning", hint="It crackles, ready to burst.", act=("stabilise", "flee")),
    "poisoned": T(tr_poisoned, vis="subtle", fx=lambda L, e: ["bubbles", "poison", "low"] if L >= 3 else None, dc={"medicine": 12},
                  dmg="poison", hint="A toxic film coats it.", act=("clean", "harvest")),
    "radiant": T(tr_radiant, fx=lambda L, e: ["glow", "holy", FX_LVL[L - 1]], light=lambda L, e: ((255, 250, 210), 2 + L, 0.05),
                 dmg="radiant", hint="It shines with pure light.", act=("bask", "pray")),
    "voidtouched": T(tr_voidtouched, fx=lambda L, e: ["smoke", "shadow", FX_LVL[L - 1]], light=lambda L, e: ((60, 20, 90), 1 + L, 0.2),
                     dc={"will": 14}, dmg="necrotic", hint="The void has touched it; light dies near it.", act=("seal", "study")),
    "fey": T(tr_fey, fx=lambda L, e: ["sparks", "pink", "low"], light=lambda L, e: ((255, 170, 220), L, 0.4), dc={"arcana": 12},
             hint="Fey magic: the rules bend here.", act=("bargain", "dance")),
    "rusted": T(tr_rusted, anim=False, dc={"strength": 9}, hint="Rusted and weak.", act=("break", "scrape")),
    "cobwebbed": T(tr_cobwebbed, anim=False, hint="Thick with cobwebs: untouched for a long time.", act=("clear",)),
    "carved": T(tr_carved, anim=False, dc={"history": 11}, hint="Carved with old patterns.", act=("study",)),
    "cracked": T(tr_cracked, anim=False, dc={"strength": 8}, hint="Cracked; one blow could break it.", act=("break",)),
    "ashen": T(tr_ashen, hint="Covered in ash.", act=("brush",)),
    "ruined": T(tr_ruined, anim=False, dc={"athletics": 11}, hint="Fallen to ruin.", act=("search", "climb")),
    "snowy": T(tr_snowy, anim=False, dc={"dex": 10}, hint="Deep in snow.", act=("clear",)),
    "abandoned": T(lambda p, L, e, f: bt_abandoned(p, L), anim=False, dc={"investigation": 10},
                   hint="Nobody has lived here for a long time.", act=("break_in", "search"), where="building"),
    "fortified": T(lambda p, L, e, f: bt_fortified(p, L), anim=False, dc={"strength": 16, "athletics": 14},
                   hint="Built to keep people out.", act=("climb", "breach"), where="building"),
    "festive": T(lambda p, L, e, f: bt_festive(p, L), anim=False, light=lambda L, e: ((255, 190, 110), 1 + L, 0.4),
                 dc={"persuasion": 9}, hint="Decked out for a celebration.", act=("join", "dance"), where="building"),
    "plague": T(lambda p, L, e, f: (bt_plague(p, L), _plague_flies(p, L)), dc={"constitution": 12, "medicine": 13}, dmg="disease",
                hint="Marked by plague: stay away.", act=("burn", "quarantine"), where="building"),
    "wealthy": T(lambda p, L, e, f: bt_wealthy(p, L), anim=False, dc={"appraise": 10, "persuasion": 13},
                 hint="Money lives here.", act=("rob", "trade"), where="building"),
}
TRAIT_SYN = {"blessed": "sacred", "holy": "sacred", "consecrated": "sacred", "icy": "frozen", "ice": "frozen",
             "on_fire": "burning", "aflame": "burning", "bloody": "bloodstained", "blood": "bloodstained",
             "rusty": "rusted", "webbed": "cobwebbed", "cobwebs": "cobwebbed", "glowing_runes": "runed", "runes": "runed",
             "warded": "sealed", "booby_trapped": "trapped", "trap": "trapped", "secret": "hidden_compartment",
             "secret_compartment": "hidden_compartment", "alive": "sentient", "watching": "sentient", "void": "voidtouched",
             "fae": "fey", "faerie": "fey", "electric": "unstable", "volatile": "unstable", "venomous": "poisoned",
             "toxic": "poisoned", "shining": "radiant", "glowing": "radiant", "rotten": "rotting", "vines": "overgrown",
             "old": "ancient", "golden": "gilded", "gilt": "gilded", "burnt": "charred", "scorched": "charred",
             "smoking": "smouldering", "smoldering": "smouldering", "soaked": "wet", "damp": "wet", "ash": "ashen",
             "magic": "enchanted", "magical": "enchanted", "ghostly": "haunted", "dried": "dried_blood", "steamy": "steaming"}
ORDER = ("ruined", "ancient", "abandoned", "carved", "cracked", "fortified", "rusted", "rotting", "charred", "ashen",
         "overgrown", "frozen", "snowy", "wet", "gilded", "wealthy", "plague", "bloodstained", "dried_blood", "cobwebbed", "poisoned", "cursed", "voidtouched", "runed", "sealed", "locked",
         "hidden_compartment", "trapped", "mimic", "sentient", "infested", "whispering", "unstable", "haunted",
         "enchanted", "sacred", "radiant", "fey", "festive", "smouldering", "steaming", "burning")
assert set(ORDER) == set(TRAITS)


def _param_ok(kind, v):
    if kind == "element":
        return v in E.RAMPS or mat_ok(v)
    if kind == "colour":
        return mat_ok(v)
    if kind == "creature":
        return v in CREATURES
    return False


def parse_trait(tag: str):
    """`trait:<name>[:<param>][:<level>][:<visibility>]` or a bare name -> trait dict | None."""
    parts = [x.strip().lower().replace(" ", "_").replace("-", "_") for x in tag.split(":")]
    if parts[0] == "trait":
        parts = parts[1:]
    if not parts:
        return None
    name = TRAIT_SYN.get(parts[0], parts[0])
    if name not in TRAITS:
        return None
    d = TRAITS[name]
    tr = {"name": name, "level": 2, "param": d["default"], "vis": d["vis"]}
    for x in parts[1:]:
        if x.isdigit() and 1 <= int(x) <= 3:
            tr["level"] = int(x)
        elif x in VIS:
            tr["vis"] = x
        elif d["param"] and _param_ok(d["param"], x):
            tr["param"] = x
        else:
            return None
    return tr


# (a, b) -> rule. Applied in order until nothing changes; notes go to data["interactions"].
def _resolve(trs: list) -> tuple[list, list]:
    by = {t["name"]: t for t in trs}
    notes = []

    def lv(n):
        return by[n]["level"]
    changed = True
    while changed:
        changed = False
        if "frozen" in by and "burning" in by:
            L = max(lv("frozen"), lv("burning"))
            m = min(lv("frozen"), lv("burning"))
            del by["frozen"], by["burning"]
            by["wet"] = {"name": "wet", "level": L, "param": None, "vis": "obvious"}
            by["steaming"] = {"name": "steaming", "level": m, "param": None, "vis": "obvious"}
            notes.append("frozen + burning -> wet + steaming (the ice melts, the fire hisses out)")
            changed = True
        for cold in ("frozen", "snowy"):
            if cold in by and "burning" in by:
                L, m = max(lv(cold), lv("burning")), min(lv(cold), lv("burning"))
                del by[cold], by["burning"]
                by["wet"] = {"name": "wet", "level": L, "param": None, "vis": "obvious"}
                by["steaming"] = {"name": "steaming", "level": m, "param": None, "vis": "obvious"}
                notes.append(f"{cold} + burning -> wet + steaming (the ice melts, the fire hisses out)")
                changed = True
        if "wet" in by and "burning" in by:
            L = lv("burning")
            del by["burning"]
            by["smouldering"] = {"name": "smouldering", "level": max(1, L - 1), "param": None, "vis": "obvious"}
            notes.append("wet + burning -> smouldering (doused)")
            changed = True
        if "overgrown" in by and "burning" in by and not by["burning"].get("fed"):
            by["burning"] = {**by["burning"], "level": min(3, lv("burning") + 1), "fed": True}
            del by["overgrown"]
            by["ashen"] = {"name": "ashen", "level": 1, "param": None, "vis": "obvious"}
            notes.append("overgrown + burning -> the plants feed the fire (burning +1, ashen)")
            changed = True
    for bad in ("plague", "abandoned"):
        if bad in by and "festive" in by:
            del by["festive"]
            notes.append(f"{bad} + festive -> no one celebrates here (festive dropped)")
    if "overgrown" in by and "ancient" in by:
        for n in ("overgrown", "ancient"):
            by[n] = {**by[n], "level": min(3, by[n]["level"] + 1), "deepened": True}
        notes.append("overgrown + ancient -> each deepens the other (+1 level)")
    if "rotting" in by and "frozen" in by:
        by["rotting"] = {**by["rotting"], "paused": True}
        notes.append("rotting + frozen -> the cold pauses the rot")
    for a, b in (("sacred", "cursed"), ("radiant", "voidtouched")):
        if a in by and b in by:
            by[a] = {**by[a], "flicker": 0, "vis": "obvious"}
            by[b] = {**by[b], "flicker": 1, "vis": "obvious"}
            notes.append(f"{a} + {b} -> they fight: the two flicker in turn")
    return sorted(by.values(), key=lambda t: ORDER.index(t["name"])), notes


AGE = {"burning": lambda L: [("burning", L - 1)] if L > 1 else [("smouldering", 2)],
       "smouldering": lambda L: [("smouldering", L - 1)] if L > 1 else [("charred", 1)],
       "steaming": lambda L: [], "wet": lambda L: [("wet", L - 1)] if L > 1 else [],
       "frozen": lambda L: [("frozen", L - 1)] if L > 1 else [("wet", 1)],
       "bloodstained": lambda L: [("dried_blood", L)], "rotting": lambda L: [("rotting", min(3, L + 1))],
       "overgrown": lambda L: [("overgrown", min(3, L + 1))], "unstable": lambda L: [("unstable", min(3, L + 1))],
       "ashen": lambda L: [("ashen", L - 1)] if L > 1 else [],
       "festive": lambda L: [("festive", L - 1)] if L > 1 else [], "abandoned": lambda L: [("abandoned", min(3, L + 1))],
       "snowy": lambda L: [("snowy", L - 1)] if L > 1 else [("wet", 1)]}


def _trait_tag(t):
    d = TRAITS[t["name"]]
    bits = ["trait", t["name"]] + ([t["param"]] if d["param"] and t["param"] else []) + [str(t["level"])]
    return ":".join(bits + ([t["vis"]] if t["vis"] != d["vis"] else []))


def age(prop_or_tags, steps: int = 1) -> list:
    """Move traits along over `steps` turns: burning -> smouldering -> charred, wet -> dry, frozen -> wet, fresh blood ->
    dried, rot and growth spread (rot pauses while frozen). Takes tags or a prop() result; returns new tags."""
    tags = list(prop_or_tags["spec"]["tags"]) if isinstance(prop_or_tags, dict) else list(prop_or_tags)
    keep = [t for t in tags if not parse_trait(t)]
    trs, _ = _resolve([parse_trait(t) for t in tags if parse_trait(t)])
    for _ in range(steps):
        nxt = []
        for t in trs:
            if t["name"] == "rotting" and t.get("paused"):
                nxt.append(t)
                continue
            rule = AGE.get(t["name"])
            for n, L in (rule(t["level"]) if rule else [(t["name"], t["level"])]):
                if L >= 1:
                    nxt.append({**{k: v for k, v in t.items() if k in ("param", "vis")}, "name": n, "level": L,
                                "param": t["param"] if n == t["name"] else TRAITS[n]["default"]})
        trs, _ = _resolve(nxt)
    return keep + [_trait_tag(t) for t in trs]


# ---------------------------------------------------------------- tags -> prop

def _seed(base):
    return zlib.crc32(base.encode())


def _kv(tag):
    key, sep, val = tag.strip().lower().partition(":")
    return (key, val.strip().replace(" ", "_").replace("-", "_")) if sep else ("", key.strip().replace(" ", "_").replace("-", "_"))


FACES = ("south", "north", "east", "west")
FACE_SYN = {"s": "south", "n": "north", "e": "east", "w": "west", "front": "south", "down": "south", "back": "north",
            "up": "north", "right": "east", "left": "west"}
# props with real side / back views -> their default facing; west = the east view mirrored, light kept top-left (_LX)
FACE_OK = {"rowboat": ("east", "west"), "sailboat": ("east", "west")}          # side-on only
FACING = {"rowboat": "east", "sailboat": "east", "chair": "south", "bed": "south", "bookshelf": "south", "throne": "south", "cart": "east", "wagon": "east",
          "cannon": "east"}
FACE_FP = {("cart", "ns"): (1, 2), ("wagon", "ns"): (2, 3), ("cannon", "ns"): (1, 2), ("bed", "ew"): (2, 1)}


def _mirror(p):
    """West = the east view (drawn with the light flipped) mirrored (pixel x -> -x - 1): the light stays top-left in the
    world, shadows still lean right, lights and attach points follow."""
    p.px = {(-x - 1, y): v for (x, y), v in p.px.items()}
    p.glow = {(-x - 1, y) for (x, y) in p.glow}
    p.fam = {(-x - 1, y): v for (x, y), v in p.fam.items()}
    p.decal = {(-x - 1, y): v for (x, y), v in p.decal.items()}
    p.shadows = [(4 - cx, cy, rx, ry) for cx, cy, rx, ry in p.shadows]
    p.lights = [(-x, y, r) for x, y, r in p.lights]
    p.attach = {k: (-v[0], *v[1:]) for k, v in p.attach.items()}


def parse_prop(tags: list[str]) -> dict:
    """Tags -> prop spec {"name", "variant", "mat", "size", "states", "traits", "interact", "seed", "report"}."""
    name, mat_, size, states, traits, seed, used, ignored, pend, interact = None, None, 1.0, [], [], None, [], [], [], False
    facing, why = None, {}
    for tag in tags:
        key, val = _kv(tag)
        if key in ("facing", "face", "direction", "dir"):
            v = FACE_SYN.get(val, val)
            if v in FACES:
                facing = (v, tag)
            else:
                ignored.append(tag)
            continue
        if key == "prop" or (not key and (val.split(":")[0] in PROPS or val.split(":")[0] in PROP_SYN)):
            parts = (tag.split(":", 1)[1] if key == "prop" else tag).strip().lower().split(":")
            n = PROP_SYN.get(parts[0], parts[0])
            if n not in PROPS or (len(parts) > 1 and not mat_ok(parts[1])) or len(parts) > 2:
                ignored.append(tag)
                continue
            name = n
            if parts[0] in ("oak", "pine", "palm"):
                pend.append(("variant", parts[0], tag))
            if len(parts) > 1:
                mat_ = parts[1]
            used.append(tag)
        elif key == "seed" and val.isdigit():
            seed = int(val)
            used.append(tag)
        elif key == "trait" or (not key and (val in TRAITS or val in TRAIT_SYN)):
            tr = parse_trait(tag)
            if tr and TRAITS[tr["name"]]["where"] == "building":
                why[tag], tr = f"{tr['name']}: buildings only", None
            if tr:
                traits = [t for t in traits if t["name"] != tr["name"]] + [tr]
            (used if tr else ignored).append(tag)
        elif not key and val == "interact":
            interact = True
            used.append(tag)
        elif key in ("material", "colour", "color") or (not key and mat_ok(val) and val not in SIZES):
            ok = mat_ok(val)
            mat_ = val if ok else mat_
            (used if ok else ignored).append(tag)
        elif key == "size" or (not key and val in SIZES):
            size = SIZES.get(val, size)
            (used if val in SIZES else ignored).append(tag)
        elif key == "state" and (val in TRAITS or val in TRAIT_SYN):
            traits.append(parse_trait(val))
            used.append(tag)
        elif key == "state" or (not key and (val in STATES or val in STATE_SYN)):
            st = STATE_SYN.get(val, val)
            if st in STATES:
                states.append(st)
            (used if st in STATES else ignored).append(tag)
        elif key in ("variant", "kind", "type", ""):
            pend.append(("variant", val, tag))
        else:
            ignored.append(tag)
    name = name or "crate"
    variant = None
    for _, val, tag in pend:
        v = VAR_SYN.get(val, val)
        if name == "pillar" and v == "broken":
            states.append("broken")
        if v in PROPS[name][4]:
            variant = v
            if tag not in used:
                used.append(tag)
        elif tag not in used:
            ignored.append(tag)
    if mat_ in PROPS[name][4] and variant is None:
        variant, mat_ = mat_, None
    if facing:
        ok = FACE_OK.get(name, FACES) if name in FACING else (FACING.get(name, "south"),)
        if facing[0] in ok:
            used.append(facing[1])
        else:
            ignored.append(facing[1])
            why[facing[1]] = f"facing: a {name} has views {', '.join(ok)}"
    face = facing[0] if facing and facing[1] in used else FACING.get(name, "south")
    sd = _seed(name) if seed is None else seed
    if variant is None and name in SEED_VARIANTS:
        variant = PROPS[name][4][int(_h(sd, 1) * len(PROPS[name][4]))]
    return {"name": name, "variant": variant, "mat": mat_, "size": size, "states": list(dict.fromkeys(states)),
            "traits": traits, "interact": interact and name in INTERACTIVE, "seed": sd, "tags": list(tags), "facing": face,
            "report": {"used": used, "ignored": ignored, **({"why": why} if why else {})}}


def _bob(p):
    p.px = {(x, y - 1): v for (x, y), v in p.px.items()}
    p.glow = {(x, y - 1) for (x, y) in p.glow}
    p.fam = {(x, y - 1): v for (x, y), v in p.fam.items()}


def prop(tags: list[str], revealed: bool = False, scene: dict | None = None) -> dict:
    """Memoised _prop(): same tags + revealed + scene -> the same (shared, read-only) images. Returns a fresh top dict."""
    return dict(_prop_memo(tuple(tags), revealed, tuple(sorted((scene or {}).items()))))


@lru_cache(maxsize=512)
def _prop_memo(tags, revealed, scene):
    return _disk("prop", (tags, revealed, scene), lambda: _prop(list(tags), revealed, dict(scene)))


CACHE = HERE / ".cache"
_SRC = hashlib.sha1(b"".join((HERE / f).read_bytes() for f in ("props.py", "effect.py", "weapon.py"))).hexdigest()[:12]


def _disk(kind, key, make):
    """Cold-start cache: rendered sprites pickled under spritegen/.cache, keyed by the args + the generator source
    (any code change invalidates). PROPS_NOCACHE=1 turns it off."""
    if os.environ.get("PROPS_NOCACHE"):
        return make()
    path = CACHE / f"{kind}-{_SRC}-{hashlib.sha1(repr(key).encode()).hexdigest()[:20]}.pkl"
    try:
        return pickle.loads(path.read_bytes())
    except (OSError, pickle.PickleError, EOFError, AttributeError, ValueError):
        pass
    out = make()
    try:
        CACHE.mkdir(exist_ok=True)
        tmp = path.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_bytes(pickle.dumps(out, pickle.HIGHEST_PROTOCOL))
        os.replace(tmp, path)
    except OSError:
        pass
    return out


def _prop(tags: list[str], revealed: bool = False, scene: dict | None = None, fast: bool = True) -> dict:
    """Tags -> {"image", "images", "frames", "loop", "footprint", "anchor", "tile_origin", "layer", "traits", "light",
    "data", "spec", "report"}. revealed=True draws hidden traits; scene={"time": day|dusk|night, "weather":
    clear|rain|snow|fog} (from env.py) makes lights read stronger at night, wets props in rain, snows on them."""
    global _LX
    sp = parse_prop(tags)
    scene = scene or {}
    raw = list(sp["traits"])
    if scene.get("weather") == "rain" and not any(t["name"] == "wet" for t in raw):
        raw.append({"name": "wet", "level": 1, "param": None, "vis": "obvious", "scene": True})
    states = sp["states"] + (["snowy"] if scene.get("weather") == "snow" and "snowy" not in sp["states"] else [])
    trs, notes = _resolve(raw)
    night = scene.get("time") == "night"
    for t in trs:
        t["full"] = t["vis"] == "obvious" or revealed
        t["shown"] = t["full"] or t["vis"] == "subtle"
    draw, fp, anim, layer, variants = PROPS[sp["name"]]
    fp = FACE_FP.get((sp["name"], "ns" if sp["facing"] in ("south", "north") else "ew"), fp)
    anim = anim or any(t["shown"] and TRAITS[t["name"]]["anim"] for t in trs)
    if sp["name"] == "tree" and sp["size"] >= 1.6:
        fp = (2, 2)
    elif sp["name"] in ("tree", "rock") and sp["size"] >= 1.3:
        fp = (2, 1)
    mimic = next((t for t in trs if t["name"] == "mimic" and t["shown"]), None)
    n = N_INTERACT if sp["interact"] else N_ANIM if anim or mimic else 1
    pair = INTERACTIVE.get(sp["name"])
    lays, lights0, na, rec = [], [], set(), {} if fast and not sp["interact"] else None
    for t in range(n):
        p = P(sp["seed"], t, n, rec)
        op = t / (n - 1) if sp["interact"] else 1.0 if pair and sp["variant"] == pair[1] else 0.0
        _LX = -1 if sp["facing"] == "west" else 1                # west: light flipped here, mirrored back below
        try:
            draw(p, O(s=sp["size"], mat=sp["mat"], variant=sp["variant"], open=op,
                      facing="east" if sp["facing"] == "west" else sp["facing"]))
        finally:
            _LX = 1
        p.live = False
        if sp["facing"] == "west":
            _mirror(p)
        for st in STATE_ORDER:
            if st in states:
                STATES[st](p)
        fx, p.live = [], True
        for tr in trs:
            if not tr["shown"] or ("flicker" in tr and t % 2 != tr["flicker"]):
                continue
            d = TRAITS[tr["name"]]
            if tr["name"] == "rotting":
                r = d["draw"](p, tr["level"], tr["param"], tr["full"], tr.get("paused", False))
            else:
                r = d["draw"](p, tr["level"], tr["param"], tr["full"])
            if r == "n/a":
                na.add(tr["name"])
                continue
            if tr["full"] and d["fx"] and d["fx"](tr["level"], tr["param"]):
                fx.append(d["fx"](tr["level"], tr["param"]))
                if d["light"]:
                    _rim(p, d["light"](tr["level"], tr["param"])[0], 0.18 + 0.08 * tr["level"])
        if mimic and t % 4 in (1, 2):
            _bob(p)
        if night:
            _darken(p, 1)
        body = set(_solid(p))
        lay = _finish(p, wear=0.035 if not any(tr["name"] == "ancient" for tr in trs) else 0.08)
        for k, f in enumerate(fx):
            _apply_fx(lay, body, f, t, n, sp["seed"] + k)
        if fx and isinstance(lay, _Lay):
            lay.diff = None                                       # auras reach past the finished diff
        lays.append(lay)
        if t == 0:
            lights0, p0 = p.lights, p
    report = sp["report"]
    if na:                                                        # e.g. rusted on a prop with no iron: say so, not paint it
        trs = [t for t in trs if t["name"] not in na]
        bad = [t for t in sp["tags"] if (parse_trait(t) or {}).get("name") in na]
        report = {"used": [t for t in report["used"] if t not in bad], "ignored": report["ignored"] + bad,
                  "why": {**report.get("why", {}), **{t: f"{parse_trait(t)['name']}: nothing it can apply to on a {sp['name']} (material)" for t in bad}}}
    out = _assemble(lays, *fp)
    ax, ay = out["anchor"]
    out["attach"] = {k: (round(ax + _at(p0, k)[0]), round(ay + _at(p0, k)[1])) for k in ATTACH}
    img_h = len(out["image"])
    light = [{"pos": (round(ax + x), round(ay + y)), "colour": (255, 170, 80), "radius": round(r, 1), "flicker": 0.35}
             for x, y, r in lights0]
    for tr in trs:
        lf = TRAITS[tr["name"]]["light"]
        if tr["full"] and lf:
            rgb, rad, fl = lf(tr["level"], tr["param"])
            light.append({"pos": (ax, ay - img_h // 3), "colour": tuple(rgb), "radius": rad, "flicker": fl, "trait": tr["name"],
                          **({"dark": True} if tr["name"] == "voidtouched" else {})})
    for li in light:
        li["strength"] = 1.0 if night else 0.75 if scene.get("time") == "dusk" else 0.5
        if night:
            li["radius"] = round(li["radius"] * 1.5, 1)
    out.update(layer=layer, loop=not sp["interact"], spec=sp, report=report, light=light,
               traits=[{k: v for k, v in t.items() if k not in ("full",)} | {"drawn": t["full"], "tell": t["shown"] and not t["full"]}
                       for t in trs],
               data=_data(sp["name"], trs, notes, revealed))
    return out


def _data(name, trs, notes, revealed, act=None):
    """Gameplay block: code-owned numbers (DC = base + 2 per level above 1; damage dice by level) for the game to apply."""
    act = list(act or PROP_ACT.get(ACT_OF.get(name), ())) + ["inspect"]
    out = {"interact": act, "dc": {}, "damage": [], "lore_hint": [], "hidden": [], "interactions": notes, "traits": {}}
    for t in trs:
        d, L = TRAITS[t["name"]], t["level"]
        dc = {k: v + 2 * (L - 1) for k, v in d["dc"].items()}
        e = {"level": L, "param": t["param"], "visibility": t["vis"], "dc": dc,
             "damage": f"{d['dmg']} {DICE[L - 1]}" if d["dmg"] else None,
             "lore_hint": d["hint"].format(p=t["param"]), "interact": list(d["act"])}
        if t.get("paused"):
            e["paused"] = True
        if t["vis"] != "obvious" and not revealed:
            e["perception_dc"] = (16 if t["vis"] == "hidden" else 11) + 2 * (L - 1)
            out["hidden"].append(t["name"])
        else:
            out["lore_hint"].append(e["lore_hint"])
            out["interact"] += [a for a in e["interact"] if a not in out["interact"]]
            for k, v in dc.items():
                out["dc"][k] = max(out["dc"].get(k, 0), v)
            if e["damage"] and t["name"] not in ("trapped", "mimic"):
                out["damage"].append(e["damage"])
        out["traits"][t["name"]] = e
    return out


# ---------------------------------------------------------------- buildings

KINDS = {   # w tiles, depth tiles, floors, walls, roof, doorstyle, extras
    "cottage": dict(w=4, d=3, floors=1, walls="plaster", roof="thatch", door="wood", chimney=True, windows=2),
    "tavern": dict(w=6, d=4, floors=2, walls="timber", roof="tile", door="double", chimney=True, sign="red", windows=3),
    "shop": dict(w=4, d=3, floors=1, walls="plaster", roof="slate", door="wood", awning=True, sign="blue", windows=1),
    "smithy": dict(w=5, d=3, floors=1, walls="stone", roof="wood", door="wood", forge=True, chimney=True, windows=0),
    "tower": dict(w=3, d=3, floors=3, walls="stone", roof="slate", door="arch", round=True, windows=1),
    "temple": dict(w=6, d=5, floors=1, walls="marble", roof="tile", door="arch", temple=True, windows=0),
    "castle": dict(w=8, d=2, floors=1, walls="stone", roof="none", door="gate", castle=True, windows=0),
    "hut": dict(w=3, d=3, floors=1, walls="log", roof="thatch", door="wood", round=True, windows=0),
    "longhouse": dict(w=7, d=4, floors=1, walls="log", roof="wood", door="double", long=True, windows=2),
    "ruin": dict(w=5, d=3, floors=1, walls="stone", roof="none", door="arch", windows=2, ruin=True),
    "mausoleum": dict(w=4, d=4, floors=1, walls="marble", roof="slate", door="iron", maus=True, windows=0),
}
KIND_SYN = {"house": "cottage", "home": "cottage", "inn": "tavern", "pub": "tavern", "store": "shop",
            "market": "shop", "forge": "smithy", "blacksmith": "smithy", "keep": "tower", "watchtower": "tower",
            "church": "temple", "shrine": "temple", "chapel": "temple", "castle_wall": "castle", "gate": "castle",
            "wall": "castle", "gatehouse": "castle", "shack": "hut", "hovel": "hut", "hall": "longhouse",
            "mead_hall": "longhouse", "ruins": "ruin", "crypt": "mausoleum", "tomb": "mausoleum", "sepulchre": "mausoleum"}
WALLS = {"stone": "stone", "brick": "brick", "timber": "plaster", "plaster": "plaster", "log": "bark",
         "marble": "marble", "sandstone": "sandstone"}
ROOFS = {"thatch": "thatch", "tile": "tile", "slate": "slate", "wood": "shingle", "none": None}
DOORS = ("wood", "double", "arch", "iron", "gate", "none")
B_STATES = ("ruined", "burning", "snowy", "mossy")
B_STATE_SYN = {"broken": "ruined", "smashed": "ruined", "on_fire": "burning", "aflame": "burning", "snow": "snowy",
               "moss": "mossy"}
B_STATE_TRAIT = {"ruined": ("ruined", 2), "burning": ("burning", 2), "snowy": ("snowy", 2), "mossy": ("overgrown", 1)}
FLOOR0, FLOOR = 60, 46


def parse_building(tags: list[str]) -> dict:
    """Tags -> building spec. Old states (ruined, burning, snowy, mossy) still work and become traits; any
    `trait:` tag works as on props (mimic is props-only; abandoned, fortified, festive, plague, wealthy are buildings-only)."""
    sp, used, ignored, states, traits, seed, kind, why = {}, [], [], [], [], None, None, {}
    for tag in tags:
        key, val = _kv(tag)
        k, st = KIND_SYN.get(val, val), B_STATE_SYN.get(val, val)
        num = int(val) if val.isdigit() else -1
        checks = {"walls": (val in WALLS, "walls", val), "roof": (val in ROOFS, "roof", val),
                  "floors": (1 <= num <= 3, "floors", num), "width": (2 <= num <= 12, "w", num),
                  "door": (val in DOORS or mat_ok(val), "door" if val in DOORS else "door_mat", val),
                  "windows": (0 <= num <= 8 or val == "none", "windows", max(0, num)),
                  "sign": (mat_ok(val) or val == "none", "sign", None if val == "none" else val)}
        if key in ("building", "kind", "type") or (not key and k in KINDS):
            ok = k in KINDS
            kind = k if ok else kind
        elif key in checks:
            ok, field, v = checks[key]
            if ok:
                sp[field] = v
        elif key in ("state", "") and st in B_STATES:
            ok = True
            states.append(st)
            n, L = B_STATE_TRAIT[st]
            traits = [t for t in traits if t["name"] != n] + [{"name": n, "level": L, "param": None, "vis": "obvious"}]
        elif key in ("trait", "state") or (not key and (val in TRAITS or val in TRAIT_SYN)):
            tr = parse_trait(tag if key == "trait" else val)
            ok = bool(tr) and TRAITS[tr["name"]]["where"] != "prop"
            if tr and not ok:
                why[tag] = f"{tr['name']}: props only"
            if ok:
                traits = [t for t in traits if t["name"] != tr["name"]] + [tr]
        elif key == "seed" and num >= 0:
            ok, seed = True, num
        else:
            ok = False
        (used if ok else ignored).append(tag)
    kind = kind or "cottage"
    out = dict(KINDS[kind])
    out.update(sp)
    if out.get("ruin"):                                           # a ruin is ruined + overgrown unless told otherwise
        have = {t["name"] for t in traits}
        traits = [t for n, L in (("ruined", 1), ("overgrown", 1)) if n not in have
                  for t in [{"name": n, "level": L, "param": None, "vis": "obvious"}]] + traits
    out.update(kind=kind, states=list(dict.fromkeys(states)), traits=traits, tags=list(tags),
               seed=zlib.crc32(kind.encode()) if seed is None else seed,
               report={"used": used, "ignored": ignored, **({"why": why} if why else {})})
    return out


def _wall_tex(walls, seed, x0, y0):
    return {"stone": t_stone(seed, x0, y0), "marble": t_stone(seed, x0, y0, 8, 16), "sandstone": t_stone(seed, x0, y0, 8, 14),
            "brick": t_brick(seed, x0, y0), "log": t_log(y0), "timber": t_speckle(seed, 0.05),
            "plaster": t_speckle(seed, 0.05)}[walls]


def _window(p, cx, yb, lit, shutter=None, w=12, h=16):
    p.draw(BOX(cx - w / 2 - 2, yb - h - 2, w + 4, h + 3), "wood.brown", i=2)
    if lit:
        p.draw(BOX(cx - w / 2, yb - h, w, h), FIRE, i=2, glow=True)       # flicker: _building_live
    else:
        p.draw(BOX(cx - w / 2, yb - h, w, h), "glass", i=2, plain=True, tex=lambda x, y, i: 4 if (x - y) % 9 in (0, 1) else 1.6)
    p.draw(BOX(cx - 0.5, yb - h, 1, h), "wood.brown", i=3)
    p.draw(BOX(cx - w / 2, yb - h / 2 - 1, w, 1), "wood.brown", i=3)
    p.draw(BOX(cx - w / 2 - 3, yb + 1, w + 6, 3, 1), "wood.brown")
    if shutter:
        for sx in (cx - w / 2 - 7, cx + w / 2 + 2):
            p.draw(BOX(sx, yb - h - 1, 5, h + 2), shutter, tex=t_planks(ay=0, every=3))


def _bdoor(p, cx, style, m, h=46, w=26):
    if style == "none":
        return None
    if style == "gate":
        w, h = 44, 56
    p.geo["door"] = (cx, w, h)
    arch = style in ("arch", "gate")
    shape = (lambda x, y: (abs(x - cx) < w / 2 and (y > -h + w / 2 or (x - cx) ** 2 + (y + h - w / 2) ** 2 < (w / 2) ** 2))) if arch \
        else (lambda x, y: abs(x - cx) < w / 2 and y > -h)
    p.draw((cx - w / 2 - 3, -h - 3, cx + w / 2 + 3, 0,
            lambda x, y: 4 if (abs(x - cx) < w / 2 + 2.5 and y > -h - 2.5 and not arch) or
            (arch and abs(x - cx) < w / 2 + 3 and (y > -h + w / 2 or (x - cx) ** 2 + (y + h - w / 2) ** 2 < (w / 2 + 3) ** 2)) else None),
           "stone" if arch else "wood.brown", tex=t_stone(p.seed, 0, 0, 6, 5) if arch else None, add=-1)
    if style == "gate":
        p.draw((cx - w / 2, -h, cx + w / 2, 0, lambda x, y: 0 if shape(x, y) else None), "coal", plain=True)
        p.draw((cx - w / 2, -h, cx + w / 2, -14, lambda x, y: (3 if (x - cx) % 6 < 1.2 or y % 6 < 1.2 else None) if shape(x, y) else None), "iron")
        return w, h
    p.draw((cx - w / 2, -h, cx + w / 2, 0, lambda x, y: (3.4 if x - cx < w / 4 else 2.8) if shape(x, y) else None), m,
           tex=lambda x, y, i: i - 1.4 if (x - round(cx - w / 2)) % 5 == 0 or (style == "double" and x == round(cx)) else i)
    if style == "iron":
        p.draw((cx - w / 2, -h, cx + w / 2, 0, lambda x, y: 3 if shape(x, y) and (x % 6 == 0 or y % 6 == 0) else None), "iron")
    for hy in (-h * 0.25, -h * 0.7):
        p.draw(BOX(cx - w / 2, hy, w * (1 if style == "double" else 0.55), 2), "iron", i=2)
    p.put(cx + (2 if style == "double" else w / 2 - 5), -h * 0.45, "gold", 5)
    p.draw(BOX(cx - w / 2 - 4, -1, w + 8, 4, 2), "stone")
    return w, h


def _roof(p, x0, x1, ye, rise, kind, inset=0.0, ov=5):
    m = ROOFS[kind]
    tex = t_roof(kind, p.seed, round(ye - rise))
    yr = ye - rise
    p.draw(POLY([(x0 - ov + inset, yr - 5), (x1 + ov - inset, yr - 5), (x1 + ov - inset, yr), (x0 - ov + inset, yr)], 2), m, tex=tex, plain=True)
    p.draw(POLY([(x0 - ov, ye), (x1 + ov, ye), (x1 + ov - inset, yr), (x0 - ov + inset, yr)],
                lambda x, y: 4.5 if y < yr + 1.5 else 2 if y > ye - 2 else 3.3), m, tex=tex, plain=True)
    return yr


def _sign(p, x, y, col):
    p.draw(LINE(x - 2, y, x + 12, y, 1.5, 2), "iron")
    p.draw(BOX(x + 1, y + 2, 14, 11, 0), col, tex=lambda xx, yy, i: 1 if xx in (round(x + 1), round(x + 14)) or yy in (round(y + 2), round(y + 12)) else i)
    p.draw(BALL(x + 8, y + 7.5, 3, 3, 3, 5), "gold")
    for k in (3, 12):
        p.put(x + k, y + 1, "iron", 2)


def _building(p, b):
    W_, seed = b["w"] * TILE, p.seed
    x0, x1 = -W_ / 2 + 2, W_ / 2 - 2
    walls, wm = b["walls"], WALLS[b["walls"]]
    wall_h = FLOOR0 + FLOOR * (b["floors"] - 1)
    if b.get("long"):
        wall_h = 40
    if b.get("round"):
        wall_h = 52 if b["kind"] == "hut" else wall_h
    if b.get("maus"):
        wall_h = 40
    lit = b.get("lit")
    p.shadow(4, 0, W_ / 2 + 4, 5)
    door_col = 1 if b.get("forge") else (b["w"] - 1) // 2
    dcx = -W_ / 2 + door_col * TILE + TILE / 2
    tex = _wall_tex(walls, seed, round(x0), 0)
    p.geo = g = {"x0": x0, "x1": x1, "wall_h": wall_h, "door": None, "windows": [], "ye": -wall_h + 4, "yr": -wall_h, "dcx": dcx}

    if b.get("round"):
        r = W_ / 2 - 3
        p.draw(CYL(0, 0, r, wall_h, r * 0.3, cap=False), wm, tex=tex, plain=True)
    elif b.get("castle"):
        p.draw(BOX(x0, -wall_h - 12, x1 - x0, wall_h + 12, 6), wm, tex=tex, plain=True)
        for k in range(int((x1 - x0) // 12)):
            p.draw(BOX(x0 + k * 12 + 2, -wall_h - 19, 8, 7, 3), wm, tex=tex, plain=True)
        for tx in (x0 - 4, x1 - 36):
            p.draw(BOX(tx, -wall_h - 34, 40, wall_h + 34, 7), wm, tex=tex, plain=True)
            for k in range(3):
                p.draw(BOX(tx + 1 + k * 14, -wall_h - 41, 10, 7, 3), wm, tex=tex, plain=True)
            p.draw(BOX(tx + 18, -wall_h + 4, 3, 12), "coal", i=0, plain=True)
    elif b.get("maus"):
        _mausoleum(p, b, x0, x1, wall_h, wm, tex, dcx)
    else:
        if b.get("temple"):
            for k in range(3):
                p.draw(BOX(x0 - 8 + k * 4, -6 + k * 2 - 6, x1 - x0 + 16 - k * 8, 6, 2), wm, add=-0.3 * k, plain=True)
        p.draw(BOX(x0, -wall_h, x1 - x0, wall_h), wm, tex=tex, plain=True)
        if walls == "timber":
            beams = [round(x0) + 1] + [round(x0 + k * (x1 - x0) / (b["w"] * 1.0)) for k in range(1, b["w"])] + [round(x1) - 3]
            for bx in beams:
                p.draw(BOX(bx, -wall_h, 3, wall_h), "wood.umber")
            for f in range(b["floors"]):
                p.draw(BOX(x0, -FLOOR0 - FLOOR * f + (2 if f else 0), x1 - x0, 3), "wood.umber")
            for k in range(len(beams) - 1):
                if k % 2 and b["floors"] > 1:
                    p.draw(LINE(beams[k] + 2, -FLOOR0, beams[k + 1], -FLOOR0 - FLOOR + 4, 2.5, 3), "wood.umber")
        if walls == "log":
            for ex in (x0 - 2, x1 - 2):
                for k in range(int(wall_h // 6)):
                    p.draw(BALL(ex + 2, -3 - k * 6, 3, 3), "wood.tan", tex=lambda x, y, i: i - 1.5 if (x + y) % 3 == 0 else i, plain=True)
        p.draw(BOX(x0, -wall_h, x1 - x0, 5), wm, add=-1.2, tex=tex, plain=True)               # eave shadow
        p.draw(BOX(x0, -3, x1 - x0, 3), wm, add=-0.8, tex=tex, plain=True)

    nw = b.get("windows", 0)
    for f in range(b["floors"]):
        slots = [c for c in range(b["w"]) if not (f == 0 and (abs(c - door_col) < 1 or (b.get("forge") and c >= b["w"] - 2)))]
        if b.get("round") or b.get("castle"):
            slots = [door_col] if f else []
        pick = [slots[round(k * (len(slots) - 1) / max(1, nw - 1))] for k in range(min(nw, len(slots)))] if nw > 1 \
            else ([slots[len(slots) // 2]] if nw == 1 and slots else [])
        yb = -18 - (FLOOR0 + FLOOR * (f - 1) if f else 0) - (10 if f else 0)
        for c in dict.fromkeys(pick):
            cx = -W_ / 2 + c * TILE + TILE / 2
            if b.get("ruin"):
                p.draw(BOX(cx - 6, yb - 16, 12, 16), "coal", i=0, plain=True)
                g["windows"].append((cx, yb, 12, 16))
            elif b.get("round"):
                p.draw(BOX(cx - 3, yb - 18, 6, 14), "coal" if not lit else FIRE, i=0 if not lit else 2, plain=True, glow=bool(lit))
                g["windows"].append((cx, yb - 4, 6, 14))
            else:
                _window(p, cx, yb, lit, "cloth.green" if b["kind"] == "cottage" else None)
                g["windows"].append((cx, yb, 12, 16))

    if b.get("temple"):
        for k in range(4):
            cx = x0 + 10 + k * (x1 - x0 - 20) / 3
            if abs(cx - dcx) > 20:
                p.draw(BOX(cx - 8, -wall_h, 16, 5, 2), wm)
                p.draw(CYL(cx, -3, 6, wall_h - 8, cap=False), wm, tex=lambda x, y, i: i - 1 if x % 3 == 0 else i)
                p.draw(BOX(cx - 8, -wall_h - 2, 16, 6, 3), wm)
    if b.get("forge"):
        fx0 = -W_ / 2 + (b["w"] - 2) * TILE + 4
        p.draw(BOX(fx0, -44, 2 * TILE - 12, 44), "coal", i=0, plain=True)
        p.draw(BOX(fx0 - 2, -48, 2 * TILE - 8, 4), "wood.umber")
        p.draw(BALL(fx0 + 34, -8, 10, 5, 1, 3), "stone")
        p.draw(BALL(fx0 + 34, -11, 6, 3, 0, 2), FIRE, glow=True)
        g["forge"] = (fx0 + 34, -11)                              # the flame: _building_live
        p.draw(BOX(fx0 + 6, -14, 12, 4, 2), "iron")
        p.draw(BOX(fx0 + 9, -10, 6, 10), "wood.brown", i=2)
    if not b.get("maus"):
        _bdoor(p, dcx, b["door"], b.get("door_mat") or "wood.oak")

    kind = b["roof"]
    if b.get("maus"):
        pass
    elif ROOFS.get(kind):
        rise = b["d"] * 20 + (16 if b.get("long") else 0)
        if b.get("round"):
            r = W_ / 2 + 4
            ye, apex = -wall_h + 4, -wall_h - rise - 8
            m, rt = ROOFS[kind], t_roof(kind, seed, apex)
            p.draw((-r, apex, r, ye + r * 0.3, lambda x, y: (min(4.6, max(1.6, 3.4 - 1.8 * x / r - (1.5 if y > ye + r * 0.3 * math.sqrt(max(0, 1 - (x / r) ** 2)) - 2 else 0))))
                    if (y >= apex and abs(x) <= r * (y - apex) / (ye - apex) and y <= ye) or (y > ye and (x / r) ** 2 + ((y - ye) / (r * 0.3)) ** 2 <= 1) else None),
                   m, tex=rt, plain=True)
            g.update(ye=ye, yr=apex)
        elif b.get("temple"):
            g["yr"] = _roof(p, x0 + 6, x1 - 6, -wall_h - 8, b["d"] * 12, kind, ov=8)
            _pediment(p, x0, x1, -wall_h, 30, wm, "sun")
            g["ye"] = -wall_h - 8
        elif b.get("long"):
            g["yr"] = _longroof(p, x0, x1, -wall_h + 4, rise, kind)
        else:
            inset = rise * 0.45 if kind == "thatch" else 0
            yr = _roof(p, x0, x1, -wall_h + 4, rise, kind, inset)
            g["yr"] = yr
            if b.get("chimney"):
                cx = x1 - 24 if not b.get("forge") else x1 - 30
                ch_m = "brick" if walls == "brick" else "stone"
                p.draw(BOX(cx, yr - 14, 12, -yr + 14 - wall_h - 4 + (yr + wall_h) * 0.5 + 6, 4), ch_m,
                       tex=t_stone(seed, round(cx), 0, 5, 6), plain=True)
                p.draw(BOX(cx - 1, yr - 16, 14, 4, 2), ch_m)
                g["chimney"] = (cx, yr)                           # the smoke: _building_live
    if b.get("awning"):
        wx = -W_ / 2 + (door_col + 1.5) * TILE
        sc = b.get("sign") or "red"
        p.draw(POLY([(wx - 16, -FLOOR0 + 16), (wx + 16, -FLOOR0 + 16), (wx + 20, -FLOOR0 + 28), (wx - 20, -FLOOR0 + 28)],
                    lambda x, y: 4 if y < -FLOOR0 + 20 else 3), sc,
               tex=lambda x, y, i: ("plaster", i) if (x - round(wx)) % 8 < 4 else i)
    if b.get("sign") and not b.get("awning"):
        _sign(p, dcx + 15, -50, b["sign"])
    elif b.get("sign"):
        _sign(p, dcx - 30, -50, b["sign"])
    d = g["door"]
    wins = g["windows"]
    p.attach.update(front=(0, -wall_h / 2, (x1 - x0) / 2 - 4, wall_h / 2), top=(0, g["yr"], 8, 2),
                    eyes=((wins[0][0] + wins[-1][0]) / 2, wins[0][1] - 8, 6, 3) if wins else (0, -wall_h * 0.7, 8, 3),
                    mouth=(d[0], -d[2] * 0.5, d[1] / 2, 3) if d else (0, -wall_h * 0.4, 8, 3),
                    lock=(d[0] + d[1] / 2 - 5, -d[2] * 0.45 + 3, 3, 3) if d else (dcx, -20, 3, 3),
                    seal=(d[0], -d[2] * 0.55, d[1] / 2, d[2] / 2) if d else (dcx, -24, 10, 10))
    return door_col


def _pediment(p, x0, x1, yb, rise, m, relief=None):
    """Classical front: entablature with dentils, a lit cornice, the shadowed tympanum with a relief, acroteria."""
    p.draw(BOX(x0 - 4, yb - 10, x1 - x0 + 8, 10, 3), m, tex=lambda x, y, i: i - 1.6 if y == round(yb - 4) and x % 4 < 2 else i)
    ya = yb - 10
    p.draw(POLY([(x0 - 8, ya), (x1 + 8, ya), (0, ya - rise - 4)], lambda x, y: 4.6), m)                  # cornice
    p.draw(POLY([(x0 + 2, ya - 2), (x1 - 2, ya - 2), (0, ya - rise + 2)], lambda x, y: 2.2 + (x < 0) * 0.5), m)   # tympanum
    p.draw(BOX(x0 - 8, ya - 1, x1 - x0 + 16, 2), m, i=1.4)
    cy = ya - rise * 0.38
    if relief == "sun":
        p.draw(BALL(0, cy, 4.5, 4.5, 3, 5), "gold")
        for k in range(8):
            a = TAU * k / 8
            p.draw(LINE(math.cos(a) * 6, cy + math.sin(a) * 6, math.cos(a) * 8.5, cy + math.sin(a) * 8.5, 1, 4), "gold")
    elif relief == "skull":
        p.draw(BALL(0, cy, 4.5, 4, 3, 5), "bone")
        p.draw(BOX(-3, cy + 3, 6, 3), "bone", i=4)
        for ex in (-2, 1):
            p.draw(BOX(ex, cy - 1, 2, 2), "coal", i=0, plain=True)
        for d in (-1, 1):
            p.draw(LINE(d * 4, cy + 7, -d * 8, cy + 9, 1.4, 4), "bone")
    for ax, ay in ((x0 - 6, ya - 1), (x1 + 6, ya - 1), (0, ya - rise - 4)):                             # acroteria
        p.draw(POLY([(ax - 3, ay), (ax + 3, ay), (ax, ay - 7)], lambda x, y, ax=ax: 4.6 if x < ax else 3), m)
    return ya - rise - 4


def _longroof(p, x0, x1, ye, rise, kind):
    """Mead-hall roof: a ridge that sags towards the middle, hipped ends, ridge beam, crossed carved gable beams, a smoke hole."""
    m, ov = ROOFS[kind], 6
    tex = t_roof(kind, p.seed, round(ye - rise))
    hw, inset = (x1 - x0) / 2 + ov, rise * 0.4
    ridge = lambda x: ye - rise + 7 * (1 - (x / (hw - inset)) ** 2)       # noqa: E731
    xl = lambda y: -hw + inset * (ye - y) / (ye - ridge(0) + 7)          # noqa: E731

    def roof(x, y):
        if y > ye or y < ridge(max(-hw + inset, min(hw - inset, x))) or abs(x) > hw - inset * (ye - y) / rise:
            return None
        if x < -hw + inset * (ye - y) / rise + inset * 0.6:
            return 4.4                                            # lit hip end
        if x > hw - inset * (ye - y) / rise - inset * 0.6:
            return 2.0                                            # shadowed hip end
        return 4.4 if y < ridge(x) + 1.5 else 2 if y > ye - 2 else 3.3
    p.draw((-hw, ye - rise - 2, hw, ye, roof), m, tex=tex, plain=True)
    for k in range(-int(hw - inset), int(hw - inset), 3):        # ridge beam follows the sag
        p.draw(BOX(k, ridge(k) - 3, 3, 3, 1), "wood.umber")
    p.draw(BOX(-5, ridge(0) - 1, 10, 3), "coal", i=0, plain=True)   # smoke hole
    for ex in (-hw + inset, hw - inset):                          # crossed gable beams with curled heads
        d = -1 if ex < 0 else 1
        yr = ridge(ex)
        p.draw(LINE(ex - d * 5, yr + 6, ex + d * 5, yr - 10, 2.5, 3.6 if d < 0 else 2.6), "wood.umber")
        p.draw(LINE(ex + d * 5, yr + 6, ex - d * 5, yr - 10, 2.5, 3.6 if d < 0 else 2.6), "wood.umber")
        for hx in (ex + d * 5, ex - d * 5):
            p.draw(RING(hx + (1 if hx > ex else -1) * 2, yr - 12, 2.2, 2.2, 1.2, 4), "wood.umber")
    _ = xl
    return ridge(0) - 3


def _mausoleum(p, b, x0, x1, wall_h, wm, tex, dcx):
    """Stepped plinth, heavy walls, columns at the door, pediment with a skull relief, slab roof, bronze plate, urns."""
    for k in range(2):
        p.draw(BOX(x0 - 8 + k * 4, -8 + k * 4, x1 - x0 + 16 - k * 8, 4, 2), wm, add=-0.4 * k, plain=True)
    g = p.geo
    rise = b["d"] * 9
    g["yr"] = _roof(p, x0 + 6, x1 - 6, -wall_h - 14, rise, "slate", ov=4)
    p.draw(BOX(x0 + 2, -wall_h, x1 - x0 - 4, wall_h - 8), wm, tex=tex, plain=True)
    p.draw(BOX(x0 + 2, -wall_h, x1 - x0 - 4, 5), wm, add=-1.2, tex=tex, plain=True)
    for cx in (dcx - 22, dcx + 22, x0 + 8, x1 - 8):
        p.draw(CYL(cx, -9, 4.5, wall_h - 10, cap=False), wm, tex=lambda x, y, i: i - 1 if x % 3 == 0 else i)
        p.draw(BOX(cx - 6, -wall_h - 1, 12, 4, 2), wm)
        p.draw(BOX(cx - 6, -11, 12, 3, 1), wm)
    _pediment(p, x0 + 2, x1 - 2, -wall_h, 18, wm, "skull")
    g["ye"] = -wall_h - 10
    _bdoor(p, dcx, "iron", "blackiron", h=34, w=20)
    p.draw(BOX(dcx - 9, -wall_h + 4, 18, 4, 0), "bronze", i=3)
    for k in range(4):
        p.put(dcx - 6 + k * 4, -wall_h + 6, "bronze", 1)
    for ux in (x0 - 4, x1 + 2):                                   # urns on the plinth corners
        p.draw(BALL(ux, -12, 3.5, 4.5, 2, 5), "bronze")
        p.draw(BOX(ux - 2, -8, 4, 3), "bronze", i=2)
        p.draw(BOX(ux - 3, -17, 6, 2), "bronze", i=4)


def _roof_snow(p, amt=1.0):
    """Snow settles from the ridge down: full cover up top, ragged towards the eave as amt drops."""
    roofs = {mat(r) for r in ROOFS.values() if r}
    g = p.geo or {"ye": 0, "yr": -1}
    span = max(1, g["ye"] - g["yr"])
    for k, (m, i) in list(p.px.items()):
        if m in roofs and (amt >= 1 or _vn(p.seed + 81, k[0], k[1], 4) * 0.5 + (k[1] - g["yr"]) / span < amt + 0.25):
            p.put(*k, SNOW, 5 if i >= 3 else 4)


# ---------------------------------------------------------------- building traits (p.geo = walls, door, windows, roof)

def _boards(p, x0, y0, x1, y1, n, m="deadwood"):
    """n planks nailed across a rectangle, alternately tilted."""
    for k in range(n):
        y = y0 + (k + 0.5) * (y1 - y0) / n
        t = 1.5 if k % 2 else -1.5
        p.draw(LINE(x0 - 2, y + t, x1 + 2, y - t, 2.6, 3.6 if k % 2 else 3), m)
        for x in (x0, x1 - 1):
            p.put(x, y + (t if x == x0 else -t), "iron", 5)


def bt_abandoned(p, L):
    g = p.geo
    for k in _solid(p):                                           # weathered, drained of colour
        m, i = p.px[k]
        p.px[k] = (_faded(m, round(0.12 * L, 2)), i)
    for cx, yb, w, h in g["windows"]:
        p.draw(BOX(cx - w / 2, yb - h, w, h), "coal", i=0, plain=True)
        _boards(p, cx - w / 2, yb - h, cx + w / 2, yb, 2 + (h > 12))
    d = g["door"]
    if L >= 2 and d:
        cx, w, h = d
        _boards(p, cx - w / 2, -h * 0.85, cx + w / 2, -h * 0.15, 3, "wood.tan")
    if L >= 3:
        _webs(p, 2)
        for k in range(3):                                        # holes in the roof, rafters showing
            x = g["x0"] + (k + 1) * (g["x1"] - g["x0"]) / 4
            y = g["ye"] - (g["ye"] - g["yr"]) * (0.35 + 0.2 * (k % 2))
            p.draw(BALL(x, y, 5, 3.5, 0, 0.6), "coal", plain=True, clip=lambda xx, yy: (xx, yy) in p.px)
            p.draw(LINE(x - 5, y, x + 5, y - 1, 1.2, 3), "wood.umber", clip=lambda xx, yy: (xx, yy) in p.px)


def bt_fortified(p, L):
    g = p.geo
    d = g["door"] or (g["dcx"], 0, 0)
    for x in range(round(g["x0"]) - 6, round(g["x1"]) + 6, 6):   # a row of sharpened stakes, a gap at the door
        if abs(x + 2 - d[0]) < d[1] / 2 + 6:
            continue
        p.draw(POLY([(x, 2), (x + 4, 2), (x + 4, -12), (x + 2, -17), (x, -12)], lambda xx, yy, x=x: 4 if xx < x + 2 else 2.4),
               "wood.brown")
        p.draw(BOX(x, -6, 4, 1), "rope", i=3)
    if L >= 2:
        wh = g["wall_h"]
        busy = [(cx - w / 2 - 4, cx + w / 2 + 4) for cx, _, w, _ in g["windows"]] + [(d[0] - d[1] / 2 - 6, d[0] + d[1] / 2 + 6)]
        x = g["x0"] + 2
        while x + 20 < g["x1"]:
            if not any(a < x + 20 and x < b_ for a, b_ in busy):
                p.draw(LINE(x, -6, x + 20, -wh + 10, 2.4, 3), "wood.umber")
                p.draw(LINE(x + 20, -6, x, -wh + 10, 2.4, 2.4), "wood.umber")
            x += 24
        if g["door"]:
            cx, w, h = g["door"]
            for hy in (-h * 0.3, -h * 0.75):
                p.draw(BOX(cx - w / 2, hy, w, 3), "iron", i=2.4)
                p.rivets([(cx - w / 2 + 2, hy), (cx + w / 2 - 3, hy)])
    if L >= 3:
        for x in range(round(g["x0"]) - 2, round(g["x1"]) + 3, 7):   # iron spikes along the eave
            p.draw(LINE(x, g["ye"], x, g["ye"] - 7, 1.4, 3.6), "iron")
            p.put(x, g["ye"] - 8, "steel", 5)


FESTIVE = ("cloth.red", "cloth.yellow", "cloth.blue", "cloth.green", "cloth.white", "cloth.pink")


def _bunting(p, xa, xb, y, sag, k0=0):
    for x in range(round(xa), round(xb) + 1):
        u = (x - xa) / max(1, xb - xa) * 2 - 1
        yy = y + sag * (1 - u * u)
        p.put(x, yy, "rope", 2)
        if (x - round(xa)) % 6 == 1:
            c = FESTIVE[((x - round(xa)) // 6 + k0) % len(FESTIVE)]
            for j in range(4):
                for dx in range(-2 + j // 2, 3 - (j + 1) // 2):
                    p.put(x + dx, yy + 1 + j, c, 4 - (dx > 0))


def bt_festive(p, L):
    g = p.geo
    x0, x1, y = g["x0"] - 2, g["x1"] + 2, g["ye"] + 6
    _bunting(p, x0, x1, y, 7)
    if L >= 2:                                                    # paper lanterns glowing under the bunting
        for k in range(3):
            x = x0 + (k + 0.5) * (x1 - x0) / 3
            u = (x - x0) / (x1 - x0) * 2 - 1
            yy = y + 7 * (1 - u * u) + 6
            p.draw(LINE(x, yy - 6, x, yy - 3, 1, 2), "rope")
            p.draw(BALL(x, yy, 3, 3.5, 2, 5), "#ff9a4a", glow=True)
            p.draw(BOX(x - 2, yy - 4, 4, 1), "cloth.red", i=2)
            p.lights.append((x, yy, 1.5))
    if L >= 3:
        _bunting(p, x0 + 6, x1 - 6, y + 16, 5, 2)
        d = g["door"]
        if d:                                                     # a garland over the door
            cx, w, h = d
            for k in range(round(w) + 8):
                a = math.pi * k / (w + 8)
                x, yy = cx - w / 2 - 4 + k, -h - 2 - math.sin(a) * 6
                p.put(x, yy, "leaf", 3 + (k % 2))
                if k % 5 == 2:
                    p.put(x, yy - 1, ("red", "yellow", "pink")[k % 3], 5)


def bt_plague(p, L):
    g = p.geo
    d = g["door"] or (g["dcx"], 20, 30)
    cx, w, h = d
    for s_ in (-1, 1):                                            # a red cross daubed on the door
        p.draw(LINE(cx - w * 0.3, -h * 0.75, cx + w * 0.3, -h * 0.2, 2.2, 3) if s_ < 0 else
               LINE(cx + w * 0.3, -h * 0.75, cx - w * 0.3, -h * 0.2, 2.2, 3), "#b01818")
    tx = cx + w / 2 + 4                                           # chalk tally beside it
    for k in range(4):
        p.draw(LINE(tx + k * 2, -h * 0.6, tx + k * 2, -h * 0.6 + 6, 1, 5), "plaster", plain=True)
    p.draw(LINE(tx - 1, -h * 0.6 + 5, tx + 8, -h * 0.6 + 1, 1, 5), "plaster", plain=True)
    if L >= 2:
        for wx, yb, ww, wh in g["windows"]:                       # shutters nailed closed
            p.draw(BOX(wx - ww / 2 - 1, yb - wh - 1, ww + 2, wh + 2), "wood.brown", tex=t_planks(ax=round(wx), every=3))
            p.draw(BOX(wx - ww / 2 - 2, yb - wh / 2 - 1, ww + 4, 2), "wood.umber")
    if L >= 3:
        _bpatch(p, "rot", 0.5, _w_ground(p, 0.35), sc=6, salt=31)


def _plague_flies(p, L):
    g = p.geo
    cx, w, h = g["door"] or (g["dcx"], 20, 30)
    for k in range(3 + 2 * L):                                    # flies
        a = TAU * (p.t / N_ANIM) + k * 1.9
        p.put(cx + math.cos(a * (1 + k % 2)) * (6 + k), -h * 0.55 + math.sin(a * 2) * 5, VOID, 0, glow=True)


def bt_wealthy(p, L):
    g = p.geo
    for cx, yb, w, h in g["windows"]:                             # gilt window frames
        p.draw(RING(cx, yb - h / 2, w / 2 + 2.5, h / 2 + 2.5, 1, 4.6), "gold")
        if L >= 2:                                                # flower boxes
            p.draw(BOX(cx - w / 2 - 2, yb + 2, w + 4, 4, 1), "wood.walnut")
            for k in range(round(w) + 2):
                if k % 2 == 0:
                    p.put(cx - w / 2 - 1 + k, yb + 1, ("red", "yellow", "pink", "white")[(k // 2) % 4], 5)
                    p.put(cx - w / 2 - 1 + k, yb + 2, "leaf", 3)
    p.draw(BOX(g["x0"] - 2, g["ye"] - 1, g["x1"] - g["x0"] + 4, 2), "gold", i=4)
    d = g["door"]
    if d:
        cx, w, h = d
        p.draw(RING(cx, -h * 0.5, 2.5, 2.5, 1, 5), "gold")
        p.draw(BOX(cx - w / 2 - 3, -h - 4, w + 6, 2), "gold", i=4)
    if L >= 3:                                                    # a gilded finial on the ridge
        p.draw(LINE(0, g["yr"], 0, g["yr"] - 10, 1.5, 4), "gold")
        p.draw(BALL(0, g["yr"] - 11, 2.5, 2.5, 3, 5), "gold")


def bt_snowy(p, L, prm, full):
    _roof_snow(p, (0.4, 0.62, 1.0)[L - 1])
    _snowy(p, 0.35 + 0.3 * L)
    g = p.geo
    for x in range(round(g["x0"]) - 4, round(g["x1"]) + 5, 3):    # icicles under the eave
        n = int(_h(p.seed, x, 82) * (L + 2))
        for j in range(n):
            p.put(x, g["ye"] + 1 + j, "ice", 5 - j)


def bt_haunted(p, L, prm, full):
    tr_haunted(p, L, prm, False)                                  # the tell along the roofline
    wins = p.geo["windows"]
    if full and wins:                                             # a pale face in a window
        cx, yb, w, h = wins[len(wins) // 2]
        bob = round(math.sin(p.ph))
        for y in range(round(yb - h + 2), round(yb - 1)):
            for x in range(round(cx - w / 2 + 2), round(cx + w / 2 - 1)):
                d = ((x - cx) / (w * 0.32)) ** 2 + ((y - (yb - h * 0.55) - bob) / (h * 0.35)) ** 2
                if d < 1:
                    p.put(x, y, "#d8e8ff", 5 if d < 0.5 else 4, glow=True)
        for ex in (-2, 1):
            p.put(cx + ex, yb - h * 0.6 + bob, VOID, 0, glow=True)
        p.put(cx, yb - h * 0.4 + bob, VOID, 0, glow=True)


def bt_sentient(p, L, prm, full):
    wins = p.geo["windows"]
    if len(wins) < 2:
        return tr_sentient(p, L, prm, full)
    blink = p.t % N_ANIM == 5
    for cx, yb, w, h in (wins[0], wins[-1]):                      # the windows become eyes
        p.draw(BOX(cx - w / 2, yb - h, w, h), WEB if not blink else VOID, i=0, glow=True)
        if not blink:
            look = (p.t // 3) % 3 - 1
            p.draw(BALL(cx + look * 2, yb - h / 2, 2.5 + L * 0.5, 3 + L * 0.5, 0, 1), mat("#d01010"), glow=True)
            p.draw(BALL(cx + look * 2, yb - h / 2, 1.2, 1.6, 0, 0), VOID, glow=True)


def bt_overgrown(p, L, prm, full):
    _mossy(p, L)
    g = p.geo
    for k in range(2 + 2 * L):                                    # ivy climbing the walls
        x = round(g["x0"] + _h(p.seed, k, 83) * (g["x1"] - g["x0"]))
        y = -1
        for j in range(int(g["wall_h"] * (0.25 + 0.2 * L))):
            if (x, y) in p.px and (x, y) not in p.glow:
                p.put(x, y, "moss", 2 + (j % 2))
                if j % 2:
                    p.put(x + (1 if j % 4 == 1 else -1), y, "leaf", 4 - (j % 3 == 0))
            r = _h(p.seed, k, j, 84)
            x, y = x + (-1 if r < 0.25 else 1 if r > 0.75 else 0), y - 1


def _building_live(p, b):
    """What moves on a building, drawn on top of the (cached) walls + traits each frame: chimney smoke, the forge
    flame, lit windows flickering."""
    g = p.geo
    if b["lit"] and p.t % 2:
        for cx, yb, w, h in g["windows"]:
            for y in range(math.floor(yb - h), math.ceil(yb)):
                for x in range(math.floor(cx - w / 2), math.ceil(cx + w / 2)):
                    v = p.px.get((x, y))
                    if v and v[0] is FIRE and v[1] == 2:
                        p.put(x, y, FIRE, 1, glow=True)
    if "forge" in g:
        p.flame(*g["forge"], 8, 9)
    if "chimney" in g and (round(g["chimney"][0]) + 6, round(g["chimney"][1]) - 14) in p.px:   # no smoke once it fell
        cx, yr = g["chimney"]
        for k in range(3):
            ph = (p.t + k * 3) % N_ANIM
            p.draw(BALL(cx + 6 + k * 3 + ph * 0.5, yr - 21 - k * 7 - ph, 2.5 + k, 2 + k * 0.8, 3, 5), "#b8b4bc")


# ------------------------------------------------ whole-building traits: placed where the story puts them, in big
# two-tone clusters (LPC-style), never an all-over speckle. (static part, live part) -> the static part is cached.

def _bpatch(p, m, amt, weight, sc=6, salt=0, add=0, core=-1):
    """Cluster patch over the solid pixels: weight(x, y) 0..1 says where it may grow; a darker core inside each cluster."""
    for k in _solid(p):
        w = weight(*k)
        if w <= 0:
            continue
        v = _vn(p.seed + salt, k[0], k[1], sc)
        if v < amt * w:
            i = p.px[k][1]
            p.put(*k, m, i + add + (core if v < amt * w * 0.45 else 0))


def _clamp01(v):
    return 0.0 if v < 0 else 1.0 if v > 1 else v


def _w_ground(p, frac=0.5):
    wh = p.geo["wall_h"]
    return lambda x, y: _clamp01((y + wh * frac) / (wh * frac))


def _w_eave(p, band=10):
    ye = p.geo["ye"]
    return lambda x, y: _clamp01(1 - (ye - y) / band) if y <= ye else 0.0


def _w_roof_top(p, frac=0.6):
    g = p.geo
    span = max(4, (g["ye"] - g["yr"]) * frac)
    return lambda x, y: _clamp01(1 - (y - g["yr"]) / span) if y < g["ye"] else 0.0


def _openings(p):
    g = p.geo
    ops = [(cx, yb - h, w) for cx, yb, w, h in g["windows"]]
    if g["door"]:
        cx, w, h = g["door"]
        ops.append((cx, -h, w))
    return ops


def _w_soot(p):
    """Soot plumes fanning up from the windows and the door (fire came out of them)."""
    ops = _openings(p)

    def f(x, y):
        best = 0.0
        for cx, ty, w in ops:
            dy = ty - y
            if -3 <= dy <= 40:
                best = max(best, 1 - abs(x - cx) / (w / 2 + 2 + max(0, dy) * 0.35) - max(0, dy) / 44)
        return best
    return f


def bs_rotting(p, L, prm, full):
    gr, ev = _w_ground(p, 0.45), _w_eave(p, 9)
    _bpatch(p, "rot", 0.34 + 0.12 * L, lambda x, y: max(gr(x, y), ev(x, y)), sc=6, salt=8)


def bl_rotting(p, L, prm, full):
    g = p.geo
    for k in range(L + 1):                                         # flies at the door
        a = TAU * (p.t / N_ANIM) * (1 if k % 2 else -1) + k * 2
        cx = g["door"][0] if g["door"] else g["dcx"]
        p.put(cx + math.cos(a) * (5 + k * 2), -30 + math.sin(a) * 2.5, VOID, 0, glow=True)


def bs_ashen(p, L, prm, full):
    rt, gr = _w_roof_top(p, 0.55), _w_ground(p, 0.18)
    _bpatch(p, "#8a8688", 0.3 + 0.14 * L, lambda x, y: max(rt(x, y), gr(x, y)), sc=6, salt=20, core=1)


def bl_ashen(p, L, prm, full):
    _motes(p, mat("#8a8688"), 2 * L, rise=-0.6, idx=(3, 4), salt=20)


def bs_voidtouched(p, L, prm, full):
    g = p.geo
    cx, h = (g["door"][0], g["door"][2]) if g["door"] else (g["dcx"], 30)
    R = 18 + 12 * L
    _bpatch(p, "#3a1460", 0.95, lambda x, y: 1 - math.hypot(x - cx, (y + h * 0.5) * 1.3) / R, sc=5, salt=15, add=-1, core=-1)
    _crack(p, 1 + L, VOID, 0, glow=True, salt=14, length=6 + 2 * L)


def bl_voidtouched(p, L, prm, full):
    _motes(p, VOID, 2 * L + 1, rise=0.6, idx=(0,), salt=15)


def bs_charred(p, L, prm, full):
    _darken(p, 1 + (L >= 3))
    rt = _w_roof_top(p, 1.0)
    _bpatch(p, CHAR, 1.05, _w_soot(p), sc=4, salt=77)
    _bpatch(p, CHAR, 0.18 + 0.12 * L, lambda x, y: 1.0 if rt(x, y) > 0 else 0.0, sc=8, salt=78)
    _crack(p, L, "coal", 0, salt=5)


def bs_burning(p, L, prm, full):
    _darken(p, 1)
    _bpatch(p, CHAR, 0.55 + 0.15 * L, _w_soot(p), sc=4, salt=77)
    tops = {}
    for (x, y) in _top_edges(p):
        tops[x] = min(tops.get(x, y), y)
    xs = sorted(tops)
    p.geo["flames"] = [(x, tops[x]) for x in xs[int(p.r(22) * 4)::max(3, 10 - 2 * L)]]


def bl_burning(p, L, prm, full):
    for k, (x, ty) in enumerate(p.geo.get("flames", ())):
        p.flame(x + 0.5, ty + 3, 4 + p.r(k, 23) * 2 + L, (5 + p.r(k, 24) * 5) * (0.6 + 0.3 * L), k, light=k % 3 == 0)


def bs_carved(p, L, prm, full):
    """A carved frieze under the eave and a carved lintel over the door, not the whole wall."""
    g = p.geo
    fr = (g["ye"] + 1, g["ye"] + 2 + 2 * L)
    d = g["door"]
    for (x, y) in _solid(p):
        inband = fr[0] <= y <= fr[1] and g["x0"] + 2 < x < g["x1"] - 2
        if d and not inband:
            inband = -d[2] - 3 - 2 * L <= y <= -d[2] - 2 and abs(x - d[0]) < d[1] / 2 + 4
        if inband and ((x + y) % 4 == 0 or (x - y) % 4 == 0):
            m, i = p.px[(x, y)]
            p.px[(x, y)] = (m, max(0, i - 2))
            if (x, y + 1) in p.px and (x, y + 1) not in p.glow:
                m2, i2 = p.px[(x, y + 1)]
                p.px[(x, y + 1)] = (m2, min(len(m2) - 1, i2 + 1))


def bs_wet(p, L, prm, full):
    g = p.geo
    _darken(p, 1)
    for (x, y) in _top_edges(p):                                  # wet sheen on the roof ridge and edges
        if _h(p.seed, x, y, 34) < 0.35 + 0.15 * L:
            p.put(x, y, p.px[(x, y)][0], 5, f=p.fam.get((x, y)))
    for x in range(round(g["x0"]), round(g["x1"]) + 1):           # run-off streaks below the eave only
        if (x * 5 + p.seed) % 9 == 0:
            for y in range(round(g["ye"]) + 1, round(g["ye"]) + 3 + 3 * L):
                if (x, y) in p.px and (x, y) not in p.glow:
                    m, i = p.px[(x, y)]
                    p.px[(x, y)] = (m, min(len(m) - 1, i + 2))
    w = mat("water")
    for k in range(L + 1):                                        # puddles along the front
        x0 = round(g["x0"] + (k + 0.5) * (g["x1"] - g["x0"]) / (L + 1))
        for x in range(x0 - 6, x0 + 7):
            for y in (2, 3):
                if abs(x - x0) < 6 - (y == 3) * 2:
                    p.decal[(x, y)] = w[1 if abs(x - x0) > 4 else 3]


def bl_wet(p, L, prm, full):
    _drips(p, "water", L + 2, salt=7)


def bs_smouldering(p, L, prm, full):
    _darken(p, 1)
    p.geo["embers"] = [(x, y) for (x, y) in _top_edges(p) if _h(p.seed, x, y, 31) < 0.07 * L]


def bl_smouldering(p, L, prm, full):
    for x, y in p.geo.get("embers", ()):
        p.put(x, y, FIRE, 1 + (p.t + x) % 3, glow=True)


def bt_ruined(p, L, prm, full):
    """The roof caves in (a broad sag with a dark hole and broken rafters, ragged in 3-px chunks, never spikes), wall
    tops crumble in stone-course steps, rubble blocks at the foot."""
    g, seed = p.geo, p.seed
    pts = [k for k in p.px if k not in p.glow]
    if not pts:
        return
    rub = [p.px[k][0] for k in pts if k[1] > g["ye"]] or [mat("stone")]
    wm = max(set(rub), key=rub.count)
    x0, x1 = min(k[0] for k in pts), max(k[0] for k in pts)
    span = x1 - x0 + 1
    roofm = {mat(r) for r in ROOFS.values() if r}
    roofed = g["ye"] - g["yr"] > 8
    if roofed:
        c = x0 + span * (0.32 + 0.36 * _h(seed, 91))
        hw = span * (0.2 + 0.1 * L)
        depth = (g["ye"] - g["yr"]) * (0.35, 0.62, 0.9)[L - 1]
        cut = {}
        for x in range(x0, x1 + 1):
            bump = 1 - ((x - c) / hw) ** 2
            if bump > 0:
                jag = (_vn(seed + 92, x // 3, 0, 2) - 0.5) * 6        # chunky 3-px steps
                cut[x] = g["yr"] + (depth + jag) * bump ** 0.5
        for (x, y) in pts:
            if x in cut and y < min(cut[x], g["ye"] - 2):
                p.remove((x, y))
        for x, yc in cut.items():                                 # the dark inside, seen through the hole
            hd = (2 + 2.5 * L) * (1 - ((x - c) / hw) ** 2) ** 0.5
            for y in range(math.ceil(yc), math.ceil(yc + hd)):
                if (x, y) in p.px and p.px[(x, y)][0] in roofm and y < g["ye"] - 1:
                    p.put(x, y, "coal", 0 if y > yc + 1 else 1, f="wood")
        for k in range(1 + L):                                    # broken rafters across the hole
            rx = round(c + (k - L / 2) * hw * 0.45)
            if rx in cut:
                yb = cut[rx] + (2 + 2.5 * L) * 0.8
                p.draw(LINE(rx, yb, rx + (2 if k % 2 else -2), cut[rx] - 2, 2, 3.2), "wood.umber")
    if not roofed or L >= 3:                                      # one wall end crumbles in steps
        tops = {}
        for (x, y) in p.px:
            if (x, y) not in p.glow:
                tops[x] = min(tops.get(x, y), y)
        left = _h(seed, 94) < 0.5
        cw = span * (0.2 + 0.08 * L)
        dmax = g["wall_h"] * (0.18 + 0.1 * L)
        for (x, y) in list(p.px):
            d = (x - x0) if left else (x1 - x)
            if d < cw and (x, y) not in p.glow and x in tops:
                drop = round((1 - (d // 6) * 6 / cw) * dmax / 5) * 5
                if y < tops[x] + drop:
                    p.remove((x, y))
    for k in range(2 + L):                                        # rubble blocks at the foot
        side = -1 if k % 2 else 1
        bx = (x0 + x1) / 2 + side * (span / 2 - 4 - _h(seed, k, 95) * 10)
        w_, h_ = 3 + round(_h(seed, k, 96) * 3), 2 + round(_h(seed, k, 97) * 2)
        p.draw(BOX(bx, 2 - h_, w_, h_, 1), wm, plain=True)
    if L >= 2:                                                    # empty windows
        for cx, yb, w, h in g["windows"]:
            p.draw(BOX(cx - w / 2 + 1, yb - h + 1, w - 2, h - 2), "coal", i=0, plain=True,
                   clip=lambda xx, yy: (xx, yy) in p.px)


B_TRAIT = {"snowy": bt_snowy, "haunted": bt_haunted, "sentient": bt_sentient, "overgrown": bt_overgrown,
           "ruined": bt_ruined, "carved": bs_carved, "charred": bs_charred}
B_SPLIT = {"rotting": (bs_rotting, bl_rotting), "ashen": (bs_ashen, bl_ashen), "voidtouched": (bs_voidtouched, bl_voidtouched),
           "burning": (bs_burning, bl_burning), "wet": (bs_wet, bl_wet),
           "steaming": (lambda p, L, e, f: bs_wet(p, 1, e, f), lambda p, L, e, f: bl_wet(p, 1, e, f)),
           "smouldering": (bs_smouldering, bl_smouldering), "plague": (lambda p, L, e, f: bt_plague(p, L), lambda p, L, e, f: _plague_flies(p, L))}


def _bt(p, tr, part):
    """Apply one trait to a building: part "static" (cached once), "live" (every frame) or "all"."""
    n, L, prm, full = tr["name"], tr["level"], tr["param"], tr["full"]
    d = TRAITS[n]
    if n in B_SPLIT:
        st, lv = B_SPLIT[n]
        if part != "live":
            st(p, L, prm, full)
        if part != "static":
            lv(p, L, prm, full)
    elif part != "live":
        B_TRAIT.get(n, d["draw"])(p, L, prm, full)
    if part != "live" and full and d["fx"] and d["light"]:
        _rim(p, d["light"](L, prm)[0], 0.18 + 0.08 * L)


_SNAP = ("px", "glow", "fam", "decal", "shadows", "lights", "attach", "geo")


def _snap(p):
    return {k: getattr(p, k).copy() for k in _SNAP}


def _unsnap(p, s):
    for k in _SNAP:
        setattr(p, k, s[k].copy())


def building(tags: list[str], revealed: bool = False, scene: dict | None = None) -> dict:
    """Tags -> {"image", "images", "frames", "footprint", "anchor", "tile_origin", "door", "entry", "layer", "traits",
    "light", "data", "attach", "spec", "report"}. Traits, visibility, levels, conflicts, aging (age()) and scene work as on
    props. Memoised (+ disk cache) like prop()."""
    return dict(_building_memo(tuple(tags), revealed, tuple(sorted((scene or {}).items()))))


@lru_cache(maxsize=256)
def _building_memo(tags, revealed, scene):
    return _disk("building", (tags, revealed, scene), lambda: _building_r(list(tags), revealed, dict(scene)))


def _building_r(tags, revealed=False, scene=None, fast=True):
    b = parse_building(tags)
    scene = scene or {}
    raw = list(b["traits"])
    for w, n in (("rain", "wet"), ("snow", "snowy")):
        if scene.get("weather") == w and not any(t["name"] == n for t in raw):
            raw.append({"name": n, "level": 1, "param": None, "vis": "obvious", "scene": True})
    trs, notes = _resolve(raw)
    night = scene.get("time") == "night"
    for t in trs:
        t["full"] = t["vis"] == "obvious" or revealed
        t["shown"] = t["full"] or t["vis"] == "subtle"
    names = {t["name"] for t in trs if t["full"]}
    b = {**b, "lit": "burning" in names or (night and "abandoned" not in names and "plague" not in names)}
    anim = b.get("chimney") or b.get("forge") or b["lit"] or any(t["shown"] and TRAITS[t["name"]]["anim"] for t in trs)
    lays, door_col, rec, p0 = [], 0, {} if fast else None, None
    shown = [t for t in trs if t["shown"]]
    k = 0                                                         # leading traits whose still part can be cached
    while k < len(shown) and "flicker" not in shown[k] and (shown[k]["name"] in B_SPLIT or not TRAITS[shown[k]["name"]]["anim"]):
        k += 1
    base = None
    for t in range(N_ANIM if anim else 1):
        p = P(b["seed"], t, N_ANIM, rec)
        if base is None:                                          # walls, roof + the still traits: drawn once
            door_col = _building(p, b)
            p.live = True
            for tr in shown[:k]:
                _bt(p, tr, "static")
            if night:
                _darken(p, 1)
            base = _snap(p)
        else:
            _unsnap(p, base)
        p.live, p.ops = True, []                                  # track what the moving parts touch: only those
                                                                  # pixels can differ from frame 0 (all start from base)
        for tr in shown[:k]:
            _bt(p, tr, "live")
        for tr in shown[k:]:
            if "flicker" not in tr or t % 2 == tr["flicker"]:
                _bt(p, tr, "all")
        _building_live(p, b)
        if night:                                                 # the still part is already darkened
            for q in {o[0] for o in p.ops}:
                if q in p.px and q not in p.glow:
                    m, i = p.px[q]
                    p.px[q] = (m, max(0, i - 1))
        touched = {o[0] for o in p.ops}
        p.ops = None
        if t == 0:
            touched0 = touched
        lays.append(_finish(p, wear=0, changed=touched | touched0 if t else None))
        p0 = p0 or p
    out = _assemble(lays, b["w"], b["d"])
    ax, ay = out["anchor"]
    light = [{"pos": (round(ax + x), round(ay + y)), "colour": (255, 170, 80), "radius": round(r, 1), "flicker": 0.35}
             for x, y, r in p0.lights]
    if b["lit"]:
        light += [{"pos": (round(ax + cx), round(ay + yb - h / 2)), "colour": (255, 190, 110), "radius": 1.5, "flicker": 0.15,
                   "window": True} for cx, yb, w, h in p0.geo["windows"]]
    for tr in trs:
        lf = TRAITS[tr["name"]]["light"]
        if tr["full"] and lf and tr["name"] != "festive":
            rgb, rad, fl = lf(tr["level"], tr["param"])
            light.append({"pos": (ax, round(ay + p0.geo["yr"] / 2)), "colour": tuple(rgb), "radius": rad + 1, "flicker": fl,
                          "trait": tr["name"], **({"dark": True} if tr["name"] == "voidtouched" else {})})
    for li in light:
        li["strength"] = 1.0 if night else 0.75 if scene.get("time") == "dusk" else 0.5
        if night:
            li["radius"] = round(li["radius"] * 1.5, 1)
    out.update(door=(door_col, b["d"] - 1), entry=(door_col, b["d"]), layer="object", loop=True, spec=b, report=b["report"],
               light=light, attach={k: (round(ax + _at(p0, k)[0]), round(ay + _at(p0, k)[1])) for k in ATTACH},
               traits=[{k: v for k, v in t.items() if k not in ("full",)} | {"drawn": t["full"], "tell": t["shown"] and not t["full"]}
                       for t in trs],
               data=_data(b["kind"], trs, notes, revealed, act=("enter", "knock")))
    return out


def taxonomy() -> dict:
    """Everything an AI may emit, for props and buildings."""
    return {"prop": sorted(PROPS), "prop variants": {k: list(v[4]) for k, v in PROPS.items() if v[4]},
            "interact": "flag: a one-shot open/close (lever up/down) animation for " + ", ".join(sorted(INTERACTIVE)),
            "material|colour": sorted(MATS) + ["<colour word>", "<lpc metal/wood/cloth ramp>", "#rrggbb"],
            "size": sorted(SIZES), "state": list(STATE_ORDER), "seed": "<int>",
            "trait": {n: {"param": d["param"] and f"{d['param']} (default {d['default']})", "visibility": d["vis"],
                          "on": d["where"]} for n, d in TRAITS.items()},
            "facing": {n: list(FACE_OK.get(n, FACES)) for n in FACING}, "attach": list(ATTACH),
            "trait syntax": "trait:<name>[:<param>][:<level 1-3>][:obvious|subtle|hidden]",
            "creature": list(CREATURES), "element": list(E.RAMPS) + ["<colour>"],
            "building": sorted(KINDS), "walls": sorted(WALLS), "roof": sorted(ROOFS), "floors": "1-3",
            "width": "2-12 (tiles)", "door": list(DOORS) + ["<material>"], "windows": "0-8|none",
            "sign": "<colour>|none", "building state": list(B_STATES) + ["(or any trait: tag)"]}


# ---------------------------------------------------------------- previews + check

def _pil(img):
    from PIL import Image
    im = Image.new("RGBA", (len(img[0]), len(img)))
    im.putdata([q for row in img for q in row])
    return im


def _pv(e):
    """Preview entry: tags plus '@revealed', '@age:N', '@night', '@rain', '@frame:N' markers."""
    tags = [t for t in e if not t.startswith("@")]
    flags = {t.split(":")[0]: (t.split(":")[1] if ":" in t else True) for t in e if t.startswith("@")}
    if "@age" in flags:
        tags = age(tags, int(flags["@age"]))
    scene = {"time": "night"} if "@night" in flags else {"weather": "rain"} if "@rain" in flags else None
    g = prop(tags, revealed="@revealed" in flags, scene=scene)
    if "@frame" in flags:
        g = {**g, "image": g["images"][int(flags["@frame"]) % g["frames"]]}
    return g


def sheet(entries, path, zoom, per, build, bg=(98, 140, 72, 255), label=None):
    from PIL import Image, ImageDraw
    got = [(e, build(e)) for e in entries]
    cw = max(len(g["image"][0]) for _, g in got) + 8
    rows = [got[i:i + per] for i in range(0, len(got), per)]
    rh = [max(len(g["image"]) for _, g in r) + 14 for r in rows]
    im = Image.new("RGBA", (cw * per, sum(rh)), (40, 40, 52, 255))
    dr = ImageDraw.Draw(im)
    y = 0
    for r, h in zip(rows, rh):
        for i, (e, g) in enumerate(r):
            x = i * cw
            dr.rectangle([x + 2, y + 2, x + cw - 3, y + h - 13], fill=bg)
            img = _pil(g["image"])
            ox, oy = g["tile_origin"]
            fw, fh = g["footprint"]
            bx, by = x + (cw - img.width) // 2, y + h - 14 - img.height
            dr.rectangle([bx + ox, by + oy, bx + ox + fw * TILE - 1, by + oy + fh * TILE - 1], outline=(84, 124, 62, 255))
            im.alpha_composite(img, (bx, by))
        y += h
    big = im.resize((im.width * zoom, im.height * zoom), Image.NEAREST)
    dr = ImageDraw.Draw(big)
    y = 0
    for r, h in zip(rows, rh):
        for i, (e, g) in enumerate(r):
            dr.text((i * cw * zoom + 6, (y + h - 13) * zoom + 4), (label or " ".join)(e)[:40], fill=(235, 235, 235, 255))
        y += h
    big.save(path)


PREVIEW = [["barrel"], ["barrel", "open", "seed:3"], ["barrel", "banded", "bloody"], ["crate"], ["crate", "stencil", "seed:2"],
           ["crate", "broken"], ["chest"], ["chest", "gold", "open"], ["chest", "seed:9"], ["table"], ["table", "round"],
           ["feast_table"], ["chair"], ["chair", "seed:4"], ["stool"], ["bed"], ["bed", "colour:blue"], ["fourposter"],
           ["bookshelf"], ["bookwall"], ["cupboard"], ["cupboard", "seed:6"], ["anvil"], ["cauldron"], ["throne"], ["altar"],
           ["statue"], ["statue", "orb"], ["statue", "praying", "mossy"], ["sarcophagus"], ["sarcophagus", "open"], ["rug"],
           ["rug", "cloth.blue", "medallion"], ["bedroll"], ["banner"], ["banner", "cloth.navy", "cross"], ["door"],
           ["door", "open"], ["lever"], ["lever", "down"], ["lectern"], ["lectern", "open"], ["scroll_rack"], ["torch"],
           ["brazier"], ["candle"], ["lantern"], ["campfire"], ["hearth"], ["cookpot"], ["tree"], ["tree", "seed:3", "large"],
           ["tree", "pine"], ["tree", "pine", "snowy"], ["tree", "dead"], ["tree", "palm"], ["bush"], ["rock"],
           ["rock", "seed:5", "mossy"], ["boulder"], ["log"], ["stump"], ["stump", "seed:7"], ["flowers"], ["mushrooms"],
           ["fence"], ["signpost"], ["well"], ["cart"], ["wagon"], ["tent"], ["tent", "seed:5"], ["gravestone"],
           ["gravestone", "cross"], ["gravestone", "obelisk", "mossy"], ["pillar"], ["pillar", "broken"], ["crystals"],
           ["crystals", "cyan", "seed:4"], ["bones"], ["pots", "seed:2"], ["sacks", "seed:3"], ["keg"], ["tankards"],
           ["platter"], ["alembic"], ["potion_shelf"], ["herbs"], ["cage"], ["cage", "open"], ["shackles"], ["rack"],
           ["iron_maiden"], ["iron_maiden", "open"], ["spikes"], ["stall"], ["awning", "cloth.green"], ["produce"],
           ["produce", "pumpkin"], ["helm"], ["rope_coil"], ["cannon"], ["icon"], ["offering_bowl"], ["sconce"],
           ["painting", "landscape"], ["painting", "portrait"], ["rowboat"], ["sailboat"], ["stall", "seed:4"],
           ["stall", "seed:5"], ["fence"], ["chair", "facing:north"], ["chair", "facing:east"], ["cart", "facing:south"],
           ["wagon", "facing:north"], ["cannon", "facing:south"], ["bed", "facing:east"], ["throne", "facing:west"],
           ["bookshelf", "facing:east"]]
TRAIT_PROPS = ["chest", "barrel", "statue", "door", "crate"]


def trait_entries():
    rows = []
    for n in TRAITS:
        vis = "obvious" if TRAITS[n]["vis"] != "obvious" else None
        tag = lambda L: f"trait:{n}:{L}" + (f":{vis}" if vis else "")  # noqa: E731
        rows += [[pr, tag(2)] for pr in TRAIT_PROPS] + [["chest", tag(1)], ["chest", tag(3)]]
    for n in ("trapped", "mimic", "hidden_compartment", "cursed", "whispering"):
        rows += [["chest", f"trait:{n}"], ["chest", f"trait:{n}:subtle"], ["chest", f"trait:{n}", "@revealed"],
                 ["barrel", f"trait:{n}"], ["barrel", f"trait:{n}:subtle"], ["barrel", f"trait:{n}", "@revealed"], ["chest"]]
    rows += [["chest", "trait:frozen:2", "trait:burning:2"], ["statue", "trait:sacred", "trait:cursed:obvious", "@frame:0"],
             ["statue", "trait:sacred", "trait:cursed:obvious", "@frame:1"], ["statue", "trait:overgrown:1", "trait:ancient:1"],
             ["crate", "trait:rotting:2", "trait:frozen:1"], ["barrel", "trait:wet", "trait:burning:3"],
             ["crate", "trait:overgrown", "trait:burning:1"]]
    rows += [["chest", "trait:burning:3", f"@age:{k}"] for k in range(7)]
    rows += [["crate", "trait:frozen:3", "trait:bloodstained:2", f"@age:{k}"] for k in range(4)] + \
            [["torch", "@night"], ["chest", "trait:runed:cyan:3", "@night"], ["crate", "@rain"]]
    return rows


GIF_ENTRIES = [["chest", "trait:enchanted:fire:3"], ["statue", "trait:sacred:3"], ["barrel", "trait:burning:3"],
               ["chest", "trait:mimic", "@revealed"], ["crate", "trait:infested:rats:3"], ["door", "trait:sentient:2"],
               ["chest", "trait:unstable:3"], ["statue", "trait:voidtouched:3"], ["barrel", "trait:fey:3"],
               ["chest", "trait:sealed:cyan:3"], ["crate", "trait:rotting:3"], ["statue", "trait:haunted:3:obvious"],
               ["banner"], ["tree"], ["cauldron"], ["crystals"], ["well"], ["chest", "interact"], ["lever", "interact"],
               ["door", "interact"]]


def gif(path, entries=GIF_ENTRIES, zoom=3, per=10):
    from PIL import Image, ImageDraw
    got = [_pv(e) for e in entries]
    cw = max(len(g["image"][0]) for g in got) + 6
    ch = max(len(g["image"]) for g in got) + 6
    rows = (len(got) + per - 1) // per
    frames = []
    for t in range(N_ANIM):
        im = Image.new("RGBA", (cw * per, ch * rows), (98, 140, 72, 255))
        for k, g in enumerate(got):
            f = g["images"][min(t, g["frames"] - 1) if not g.get("loop", True) else t % g["frames"]]
            img = _pil(f)
            x, y = (k % per) * cw + (cw - img.width) // 2, (k // per) * ch + ch - 3 - img.height
            ImageDraw.Draw(im).rectangle([(k % per) * cw, (k // per) * ch, (k % per + 1) * cw - 1, (k // per + 1) * ch - 1], outline=(78, 118, 58, 255))
            im.alpha_composite(img, (x, y))
        frames.append(im.resize((im.width * zoom, im.height * zoom), Image.NEAREST).convert("RGB"))
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=125, loop=0)


B_PREVIEW = [["cottage"], ["tavern"], ["shop"], ["smithy"], ["tower"], ["temple"], ["castle"], ["hut"], ["longhouse"],
             ["ruin"], ["cottage", "walls:brick", "roof:tile", "snowy"], ["tavern", "roof:slate", "walls:stone", "burning"],
             ["cottage", "walls:log", "roof:wood", "ruined"], ["shop", "sign:green", "walls:timber", "floors:2"], ["mausoleum"],
             ["tavern", "@night"]]


def b_trait_entries():
    rows = [[k, f"trait:{n}:2" + (":obvious" if TRAITS[n]["vis"] != "obvious" else "")] for n in TRAITS
            if TRAITS[n]["where"] != "prop" for k in ("cottage",)]
    for n in ("abandoned", "fortified", "festive", "plague", "wealthy"):
        rows += [["tavern", f"trait:{n}:{L}"] for L in (1, 3)]
    rows += [["cottage", "trait:festive", "trait:plague"], ["cottage", "trait:snowy:3", "trait:burning"],
             ["cottage", "trait:snowy:2", "@age:2"], ["tavern", "trait:festive:3", "@night"], ["cottage", "@rain"],
             ["temple", "trait:sacred:3"], ["mausoleum", "trait:haunted:3:obvious"], ["longhouse", "trait:fortified:3"],
             ["cottage", "trait:trapped"], ["cottage", "trait:trapped", "@revealed"]]
    return rows


def _bpv(e):
    tags = [t for t in e if not t.startswith("@")]
    flags = {t.split(":")[0]: (t.split(":")[1] if ":" in t else True) for t in e if t.startswith("@")}
    if "@age" in flags:
        tags = age(tags, int(flags["@age"]))
    scene = {"time": "night"} if "@night" in flags else {"weather": "rain"} if "@rain" in flags else None
    return building(tags, revealed="@revealed" in flags, scene=scene)


def village(path, zoom=2):
    """Contract demo: tiles on grass, everything placed by tile_origin and y-sorted by anchor, LPC people for scale."""
    from PIL import Image
    import character as CH
    gw, gh = 24, 15
    im = Image.new("RGBA", (gw * TILE, gh * TILE))
    grass = mat("grass")
    im.putdata([(*grass[3 if _h(5, x // 2, y // 2) > 0.18 else 2], 255) for y in range(gh * TILE) for x in range(gw * TILE)])
    items = []

    def place(g, tx, ty):
        ox, oy = g["tile_origin"]
        items.append((ty * TILE - oy + g["anchor"][1] if g["layer"] == "object" else -1, _pil(g["image"]), tx * TILE - ox, ty * TILE - oy))
    place(building(["cottage"]), 1, 3)
    place(building(["tavern"]), 7, 3)
    place(building(["smithy"]), 15, 3)
    place(building(["tower"]), 20, 3)
    for tx, ty, tags in ((6, 10, ["well"]), (10, 10, ["stall"]), (13, 11, ["campfire"]), (2, 10, ["tree"]), (4, 12, ["tree", "seed:9"]),
                         (21, 10, ["tree", "pine"]), (18, 12, ["barrel"]), (19, 12, ["crate"]), (16, 10, ["signpost"]),
                         (1, 13, ["flowers"]), (8, 13, ["rock"]), (15, 13, ["bush"]), (11, 7, ["fence"]), (12, 7, ["fence"]),
                         (13, 7, ["fence"]), (14, 8, ["torch"]), (17, 7, ["anvil"]), (8, 7, ["keg"]), (9, 7, ["tankards"]),
                         (20, 12, ["chest", "trait:enchanted:frost:2"]), (12, 13, ["wagon"])):
        place(prop(tags), tx, ty)
    for tags, tx, ty, d in ((["body:male"], 4, 7, "down"), (["body:female", "species:elf"], 10, 8, "right"),
                            (["body:male", "species:dwarf"], 14, 10, "left"), (["body:female"], 9, 5, "up")):
        f = CH.frame(CH.build(tags), "walk", d, 0, 64)
        feet = max(y for y, row in enumerate(f) for px in row if px[3])
        items.append(((ty + 1) * TILE - PAD, _pil(f), tx * TILE + 16 - 32, (ty + 1) * TILE - PAD - feet))
    for _, img, x, y in sorted(items, key=lambda q: q[0]):
        im.paste(img, (x, y), img)
    im.resize((im.width * zoom, im.height * zoom), Image.NEAREST).save(path)


def _ok_img(g, name):
    imgs, (ax, ay), (ox, oy) = g["images"], g["anchor"], g["tile_origin"]
    h, w = len(imgs[0]), len(imgs[0][0])
    fw, fh = g["footprint"]
    assert 0 <= ax < w and 0 < ay <= h and 0 <= ox and ox + fw * TILE <= w and 0 <= oy and oy + fh * TILE <= h, name
    assert all(len(f) == h and len(f[0]) == w for f in imgs) and g["frames"] == len(imgs), name
    assert sum(1 for r in imgs[0] for q in r if q[3] == 255) > 15, name


def _delta(a, b) -> int:
    """Pixels that differ between two props' frame 0, aligned on their anchors."""
    (ax, ay), (bx, by) = a["anchor"], b["anchor"]
    pa = {(x - ax, y - ay): c for y, r in enumerate(a["image"]) for x, c in enumerate(r) if c[3]}
    pb = {(x - bx, y - by): c for y, r in enumerate(b["image"]) for x, c in enumerate(r) if c[3]}
    return sum(pa.get(k) != pb.get(k) for k in pa.keys() | pb.keys())


def check(quick: bool = False) -> None:
    import time
    t0 = time.perf_counter()
    extras = ([], ["gold"], ["large"], ["broken"], ["snowy"], ["trait:burning"]) if not quick else ([],)
    for name, (_, fp, anim, layer, variants) in PROPS.items():
        for extra in extras + tuple([v] for v in variants):
            g = prop([name] + extra)
            assert not g["report"]["ignored"], (name, extra, g["report"])
            _ok_img(g, (name, extra))
            crisp = {SHADOW, SHADOW_CORE}
            assert all(q[3] in (0, 255) or q in crisp for f in g["images"][:2] for r in f for q in r), (name, extra)
            if extra == ["trait:burning"] or (anim and not extra):
                assert g["frames"] == N_ANIM and g["images"][0] != g["images"][1], (name, extra)
        if not quick:
            assert _prop([name]) == _prop([name]), name                                       # deterministic
        if anim and (not quick or name in ("tree", "banner", "crystals", "hearth", "cauldron", "lantern", "herbs")):
            assert _prop([name])["images"] == _prop([name], fast=False)["images"], name
    assert prop(["tree", "seed:1"])["image"] != prop(["tree", "seed:2"])["image"]              # seeded variety
    for tg in (["chest", "trait:enchanted:fire:3"], ["statue", "trait:haunted:3:obvious"]):   # auras: no stale frame-0 particles
        assert _prop(tg)["images"] == _prop(tg, fast=False)["images"], tg
    # interaction frames
    for name in INTERACTIVE:
        g = prop([name, "interact"])
        assert g["frames"] == N_INTERACT and not g["loop"] and g["images"][0] != g["images"][-1], name
    # traits: every trait x level renders; level scales; params
    base = prop(["chest"])
    for n, d in TRAITS.items():
        if d["where"] == "building" or n == "rusted":
            continue
        for L in ((1, 2, 3) if not quick or n in ("enchanted", "burning", "mimic", "infested") else (2,)):
            g = prop(["chest", f"trait:{n}:{L}:obvious"])
            assert not g["report"]["ignored"] and g["traits"][0]["name"] in (n, "wet", "steaming"), (n, L, g["report"])
            _ok_img(g, (n, L))
            assert g["images"] != base["images"], (n, L)
            assert g["data"]["traits"][n]["level"] == L and g["data"]["lore_hint"], (n, L)
    sp = parse_prop(["prop:chest:gold", "open", "size:large", "zork", "material:plutonium", "state:melted", "seed:4",
                     "trait:sparkly", "trait:enchanted:fire:3", "trait:infested:dragons", "trait:runed:#33ccff:9"])
    assert (sp["name"], sp["mat"], sp["variant"], sp["size"], sp["seed"]) == ("chest", "gold", "open", 1.3, 4), sp
    assert sorted(sp["report"]["ignored"]) == sorted(["zork", "material:plutonium", "state:melted", "trait:sparkly",
                                                      "trait:infested:dragons", "trait:runed:#33ccff:9"]), sp["report"]
    assert sp["traits"] == [{"name": "enchanted", "level": 3, "param": "fire", "vis": "obvious"}]
    assert parse_prop(["pine"])["variant"] == "pine" and parse_prop(["chest", "whole"])["report"]["ignored"] == ["whole"]
    assert parse_prop(["lamp"])["name"] == "lantern" and parse_prop(["pillar", "broken"])["states"] == ["broken"]
    assert parse_prop(["blessed"])["traits"][0]["name"] == "sacred" and parse_prop(["bloody"])["traits"][0]["name"] == "bloodstained"
    # hidden draws nothing until revealed; subtle shows a tell (less than the full trait)
    for n in ("trapped", "mimic", "hidden_compartment"):
        hid = prop(["chest", f"trait:{n}"])
        assert hid["images"] == base["images"] and hid["data"]["hidden"] == [n] and hid["data"]["traits"][n]["perception_dc"] >= 16
        tell, full = prop(["chest", f"trait:{n}:subtle"]), prop(["chest", f"trait:{n}"], revealed=True)
        diff = lambda a: _delta(a, base)  # noqa: E731
        assert tell["images"] != base["images"] and full["images"] != tell["images"], n
        assert not full["data"]["hidden"] and n in [t["name"] for t in full["traits"]], n
        assert diff(tell) < diff(full) or n == "mimic", (n, diff(tell), diff(full))
    # conflicts
    assert [t["name"] for t in prop(["chest", "trait:frozen", "trait:burning"])["traits"]] == ["wet", "steaming"]
    g = prop(["chest", "trait:overgrown:1", "trait:ancient:1"])
    assert {t["name"]: t["level"] for t in g["traits"]} == {"ancient": 2, "overgrown": 2} and g["data"]["interactions"]
    assert prop(["chest", "trait:rotting", "trait:frozen"])["data"]["traits"]["rotting"]["paused"]
    g = prop(["statue", "trait:sacred", "trait:cursed"])
    assert {t["name"]: t.get("flicker") for t in g["traits"]} == {"cursed": 1, "sacred": 0} and g["images"][0] != g["images"][1]
    assert "smouldering" in [t["name"] for t in prop(["barrel", "trait:wet", "trait:burning:3"])["traits"]]
    # aging
    assert age(["chest", "trait:burning:3"], 2) == ["chest", "trait:burning:1"]
    assert age(["chest", "trait:burning:3"], 3) == ["chest", "trait:smouldering:2"]
    assert age(["chest", "trait:burning:1"], 9) == ["chest", "trait:charred:1"]
    assert age(["chest", "trait:wet:1"], 1) == ["chest"] and age(["crate", "trait:frozen:1"], 1) == ["crate", "trait:wet:1"]
    assert age(["chest", "trait:bloodstained:2"], 1) == ["chest", "trait:dried_blood:2"]
    assert age(["chest", "trait:rotting:1", "trait:frozen:3"], 1) == ["chest", "trait:rotting:1", "trait:frozen:2"]
    assert age(prop(["chest", "trait:rotting:1"]), 2) == ["chest", "trait:rotting:3"]
    assert age(["chest", "trait:runed:red:2:hidden"], 3) == ["chest", "trait:runed:red:2:hidden"]
    # light + scene + data
    t = prop(["torch"])
    assert t["light"] and t["light"][0]["radius"] >= 1.5 and t["light"][0]["colour"]
    tn = prop(["torch"], scene={"time": "night"})
    assert tn["light"][0]["radius"] > t["light"][0]["radius"] and tn["light"][0]["strength"] > t["light"][0]["strength"]
    en = prop(["chest", "trait:enchanted:frost:2"])
    assert [l_ for l_ in en["light"] if l_.get("trait") == "enchanted"][0]["colour"] == tuple(E.RAMPS["frost"][2])
    assert any(l_.get("dark") for l_ in prop(["chest", "trait:voidtouched"])["light"])
    rain = prop(["crate"], scene={"weather": "rain"})
    assert [t["name"] for t in rain["traits"]] == ["wet"] and rain["image"] != prop(["crate"])["image"]
    assert [t["name"] for t in prop(["torch", "trait:burning"], scene={"weather": "rain"})["traits"]] == ["wet", "smouldering"]
    lk = prop(["chest", "trait:locked:3"])["data"]
    assert lk["dc"]["lockpick"] == 16 and "pick" in lk["interact"] and "open" in lk["interact"]
    tr = prop(["chest", "trait:trapped:3"], revealed=True)["data"]["traits"]["trapped"]
    assert tr["damage"] == "piercing 2d6" and tr["dc"]["disarm"] == 17
    assert prop(["chest", "trait:trapped"])["data"]["damage"] == []                     # hidden: the game decides on a trigger
    assert set(taxonomy()["prop"]) == set(PROPS) and set(taxonomy()["trait"]) == set(TRAITS)
    # attach points land on the body of thin / tall props; traits use them
    for name in ("statue", "pillar", "bookshelf", "tree", "chest", "door", "iron_maiden"):
        g = prop([name])
        for k in ("front", "lock", "eyes"):
            x, y = g["attach"][k]
            assert g["image"][y][x][3] == 255, (name, k, (x, y))
    assert prop(["statue", "trait:locked"])["image"] != prop(["statue"])["image"]
    # rust needs iron: ignored (with a reason) where there is none
    r = prop(["chest", "trait:rusted"])
    assert r["report"]["ignored"] == ["trait:rusted"] and "rusted" in r["report"]["why"]["trait:rusted"] and not r["traits"]
    assert [t["name"] for t in prop(["barrel", "trait:rusted"])["traits"]] == ["rusted"]
    assert prop(["chest", "trait:abandoned"])["report"]["ignored"] == ["trait:abandoned"]
    # facing: real views, west = east mirrored, footprints follow; others report it
    for name, d in FACING.items():
        for f in FACE_OK.get(name, FACES):
            g = prop([name, f"facing:{f}"])
            assert not g["report"]["ignored"] and g["spec"]["facing"] == f, (name, f)
            _ok_img(g, (name, f))
        e, w = prop([name, "facing:east"]), prop([name, "facing:west"])
        assert e["image"] != w["image"], name
    for name in ("cart", "wagon"):                          # west keeps the world light top-left: not a plain mirror
        e, w = prop([name, "facing:east"]), prop([name, "facing:west"])
        assert [r[::-1] for r in e["image"]] != w["image"], name
    assert prop(["cart", "facing:south"])["footprint"] == (1, 2) and prop(["bed", "facing:east"])["footprint"] == (2, 1)
    assert prop(["chair", "facing:north"])["image"] != prop(["chair"])["image"]
    assert prop(["barrel", "facing:west"])["report"]["why"]
    assert prop(["sconce"])["layer"] == "wall" and prop(["sconce"])["light"] and prop(["painting"])["layer"] == "wall"
    assert prop(["stall", "seed:1"])["image"] != prop(["stall", "seed:2"])["image"]                # seeded awnings
    # buildings: traits on buildings (generic + building-only), visibility, conflicts, aging, light, data
    bk = "shop" if quick else "cottage"                     # quick: a one-frame building
    plain = building([bk])
    few = set(B_TRAIT) | {"burning", "sacred", "enchanted", "ruined", "trapped"}
    for n, d in TRAITS.items():
        if d["where"] == "prop" or (quick and d["where"] != "building" and n not in few):
            continue
        for L in ((1, 2, 3) if not quick else (2,)):
            g = building([bk, f"trait:{n}:{L}:obvious"])
            assert not g["report"]["ignored"] and g["images"] != plain["images"], (n, L)
            assert g["data"]["traits"].get(n, {"level": L})["level"] == L, (n, L)
    hid = building([bk, "trait:trapped"])
    assert hid["images"] == plain["images"] and hid["data"]["hidden"] == ["trapped"]
    assert building(["cottage", "trait:mimic"])["report"]["ignored"] == ["trait:mimic"]
    assert [t["name"] for t in building(["cottage", "trait:festive", "trait:plague"])["traits"]] == ["plague"]
    assert age(["cottage", "trait:snowy:1"], 1) == ["cottage", "trait:wet:1"] and age(["inn", "trait:festive:1"], 1) == ["inn"]
    assert any(l_.get("window") for l_ in building(["tavern"], scene={"time": "night"})["light"])
    assert not any(l_.get("window") for l_ in building(["tavern", "trait:abandoned"], scene={"time": "night"})["light"])
    assert len(building(["tavern", "trait:festive:2"])["light"]) > len(building(["tavern"])["light"])
    assert "enter" in plain["data"]["interact"] and set(plain["attach"]) == set(ATTACH)
    assert [t["name"] for t in building(["ruin"])["traits"]] == ["ruined", "overgrown"]
    assert [t["name"] for t in building(["cottage", "burning"])["traits"]] == ["burning"]
    g = _building_r(["tavern", "trait:festive:3", "trait:haunted:obvious"])
    assert g["images"] == _building_r(["tavern", "trait:festive:3", "trait:haunted:obvious"], fast=False)["images"]
    for kind in KINDS:
        for extra in ([], ["snowy"], ["burning"], ["ruined"], ["walls:brick", "roof:slate", "floors:2", "width:5", "windows:3", "sign:green"])[:1 if quick else 5]:
            g = building([kind] + extra)
            assert not g["report"]["ignored"], (kind, extra, g["report"])
            (ox, oy), (fw, fh), (dc, dr) = g["tile_origin"], g["footprint"], g["door"]
            h, w = len(g["image"]), len(g["image"][0])
            assert 0 <= ox and ox + fw * TILE <= w and 0 <= oy and oy + fh * TILE <= h and 0 <= dc < fw and dr == fh - 1
            assert g["entry"] == (dc, fh) and all(len(f) == h for f in g["images"]), (kind, extra)
        if not quick:
            assert _building_r([kind]) == _building_r([kind]), kind
    for tags in (["cottage", "ruined"], ["tavern", "trait:ruined:3"]):   # a caved-in roof, not a row of spikes
        img = building(tags)["image"]
        tops = [next((y for y in range(len(img)) if img[y][x][3] == 255), None) for x in range(len(img[0]))]
        tops = [t_ for t_ in tops if t_ is not None]
        peaks = sum(1 for i in range(3, len(tops) - 3) if tops[i] < min(tops[i - 3], tops[i + 3]) - 3)
        assert peaks <= (1 if tags[0] == "cottage" else 4), (tags, peaks)
    b = building(["building:tavern", "walls:glass", "roof:straw", "floors:9", "dance", "state:snowy", "width:5"])
    assert b["report"]["ignored"] == ["walls:glass", "roof:straw", "floors:9", "dance"], b["report"]
    assert b["footprint"] == (5, 4) and b["spec"]["floors"] == 2 and b["spec"]["states"] == ["snowy"]
    print("props check ok:", len(PROPS), "props,", len(TRAITS), "traits x 3 levels,", len(KINDS), "building kinds",
          f"({time.perf_counter() - t0:.0f} s)")


if __name__ == "__main__":
    args = sys.argv[1:]
    out = HERE / "out"
    out.mkdir(exist_ok=True)
    if args[:1] == ["check"]:
        check(args[1:2] == ["quick"])
    elif args[:1] in (["prop"], ["building"]):
        rv = "revealed" in args
        g = prop([a for a in args[1:] if a != "revealed"], revealed=rv) if args[0] == "prop" else building(args[1:])
        print(g["footprint"], g["anchor"], g["tile_origin"], g["frames"], "frames", g["report"], g.get("door", ""))
        if "data" in g:
            print("traits:", g["traits"], "\nlight:", g["light"], "\ndata:", g["data"])
        from PIL import Image
        strip = Image.new("RGBA", (len(g["image"][0]) * g["frames"], len(g["image"])), (98, 140, 72, 255))
        for t, f in enumerate(g["images"]):
            strip.alpha_composite(_pil(f), (len(f[0]) * t, 0))
        strip.resize((strip.width * 4, strip.height * 4), Image.NEAREST).save(out / f"{args[0]}.png")
        print("written:", out / f"{args[0]}.png")
    else:
        which = args or ["props", "traits", "gif", "buildings", "buildings_traits", "village"]
        if "props" in which:
            sheet(PREVIEW, out / "props.png", 3, 12, _pv)
        if "traits" in which:
            sheet(trait_entries(), out / "prop_traits.png", 2, 7, _pv,
                  label=lambda e: " ".join(x.replace("trait:", "") for x in e))
        if "gif" in which:
            gif(out / "prop_traits.gif")
        if "buildings" in which:
            sheet(B_PREVIEW, out / "buildings.png", 2, 5, _bpv)
        if "buildings_traits" in which:
            sheet(b_trait_entries(), out / "buildings_traits.png", 1, 8, _bpv, label=lambda e: " ".join(x.replace("trait:", "") for x in e))
        if "village" in which:
            village(out / "village.png")
        print("written:", ", ".join(which), "->", out)
