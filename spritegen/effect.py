"""Effect generator: TAGS -> spell / skill / hit / aura animations as pixel art, made entirely in code.

    python spritegen/effect.py                      previews -> spritegen/out/effects.png, effects_on_char.png, effects.gif
    python spritegen/effect.py tags orb frost large  one effect's frames -> spritegen/out/effect.png
    python spritegen/effect.py check                 self-check

Tags are bare words or "key:value" (keys: kind, element, color, size, intensity, speed, status, seed). Unknown tags are
never guessed: they are listed in spec["report"]["ignored"].
  kinds    projectile: bolt orb arrow beam arc  burst: explosion nova shockwave     area: circle rain pillar
           aura: glow flames sparks shield smoke                hit: slash impact crit splat
           support: heal buff debuff chains     summon: portal teleport             status: sleep stun bubbles
  elements fire frost lightning poison shadow holy arcane water earth wind blood nature, a colour word or #rrggbb
  size     small medium large      intensity  low normal high      speed  slow normal fast

Every effect is drawn per pixel from a few shapes (discs, rings, crescents, rays, flame tongues, glyphs) whose sizes
follow a wind-up / peak / dissipate timing curve, plus particles with fixed seeded paths (so motion is continuous,
not noise). Pixels are ramp indices 0 (hot core) .. 4 (cool edge) of a 5-colour hue-shifted element ramp; where two
shapes overlap the hotter pixel wins. Fading is ordered (Bayer) dithering, never alpha blur: every pixel is opaque.
Loops are seamless (every periodic term runs a whole number of cycles per loop).
"""
from __future__ import annotations

import functools
import math
import sys
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "python"))
import weapon as W  # noqa: E402
from rpgtui.art import lpc  # noqa: E402

TAU = 2 * math.pi

# ---------------------------------------------------------------- vocabulary

# 5 colours, hot core -> cool edge, hue-shifted. Index 2 is weapon.FX_COLOR where the weapon has that element.
RAMPS = {
    "fire": ((255, 250, 214), (255, 222, 96), (255, 138, 30), (206, 62, 26), (112, 26, 30)),
    "frost": ((255, 255, 255), (212, 248, 255), (159, 232, 255), (84, 158, 228), (44, 74, 158)),
    "lightning": ((255, 255, 255), (255, 252, 196), (255, 242, 122), (150, 136, 255), (70, 56, 160)),
    "poison": ((236, 255, 176), (170, 240, 90), (111, 220, 60), (52, 140, 56), (30, 74, 50)),
    "shadow": ((214, 168, 255), (148, 88, 210), (90, 42, 138), (54, 22, 88), (26, 10, 42)),
    "holy": ((255, 255, 255), (255, 250, 206), (255, 232, 154), (232, 178, 80), (160, 104, 52)),
    "arcane": ((255, 232, 255), (240, 150, 255), (186, 92, 240), (116, 58, 200), (58, 32, 122)),
    "water": ((236, 255, 255), (148, 226, 255), (68, 160, 236), (38, 98, 200), (22, 48, 120)),
    "earth": ((240, 222, 172), (200, 160, 100), (150, 110, 62), (100, 70, 42), (58, 40, 30)),
    "wind": ((255, 255, 255), (222, 250, 240), (172, 230, 214), (110, 180, 170), (66, 118, 122)),
    "blood": ((255, 168, 168), (230, 58, 70), (176, 16, 32), (112, 8, 24), (60, 4, 18)),
    "nature": ((242, 255, 200), (172, 236, 110), (90, 190, 70), (40, 132, 62), (22, 80, 52)),
}
ELEMENTS = tuple(RAMPS)
EL_SYN = {w: el for el, ws in W.FX_WORDS.items() if el in RAMPS for w in ws}
EL_SYN.update({"runes": "arcane", "runic": "arcane", "magic": "arcane", "mana": "arcane", "aqua": "water",
               "tidal": "water", "stone": "earth", "rock": "earth", "air": "wind", "gale": "wind", "leaf": "nature",
               "verdant": "nature", "life": "nature", "acid": "poison", "light": "holy"})
# particle look + drift (px per particle lifetime) per element
STYLE = {"fire": ("flame", 0, -8), "frost": ("shard", 0, 2), "lightning": ("zap", 0, 0), "poison": ("bubble", 0, -5),
         "shadow": ("wisp", 2, -6), "holy": ("star", 0, -6), "arcane": ("dot", 0, -4), "water": ("drop", 0, 8),
         "earth": ("rock", 0, 10), "wind": ("streak", 8, 0), "blood": ("drop", 0, 10), "nature": ("leaf", 3, 5)}
MOTE = {"flame": ((0, 0, 0), (0, -1, 1)), "shard": ((0, 0, 0), (1, 1, 1), (-1, -1, 1), (1, -1, 1), (-1, 1, 1)),
        "zap": ((0, 0, 0), (1, -1, 0), (-1, 1, 1)), "bubble": ((0, -1, 0), (1, 0, 1), (-1, 0, 1), (0, 1, 2)),
        "wisp": ((0, 0, 0), (1, -1, 1), (2, -1, 2)), "star": ((0, 0, 0), (1, 0, 1), (-1, 0, 1), (0, 1, 1), (0, -1, 1)),
        "dot": ((0, 0, 0), (0, 1, 2)), "drop": ((0, 0, 0), (0, -1, 1)), "rock": ((0, 0, 1), (1, 0, 1), (0, 1, 2), (1, 1, 2)),
        "streak": ((0, 0, 0), (-1, 0, 1), (-2, 0, 2)), "leaf": ((0, 0, 0), (1, 1, 1))}

# kind -> (group, frames at normal speed, loops?, default element)
KINDS = {
    "bolt": ("projectile", 8, True, "fire"), "orb": ("projectile", 8, True, "arcane"),
    "arrow": ("projectile", 6, True, "wind"), "beam": ("projectile", 12, False, "holy"),
    "arc": ("projectile", 10, False, "lightning"), "explosion": ("burst", 10, False, "fire"), "nova": ("burst", 9, False, "frost"),
    "shockwave": ("burst", 8, False, "earth"),
    "circle": ("area", 12, True, "arcane"), "rain": ("area", 8, True, "water"), "pillar": ("area", 12, False, "holy"),
    "glow": ("aura", 8, True, "arcane"), "flames": ("aura", 8, True, "fire"), "sparks": ("aura", 8, True, "lightning"),
    "shield": ("aura", 8, True, "holy"), "smoke": ("aura", 12, True, "shadow"),
    "slash": ("hit", 6, False, "white"), "impact": ("hit", 6, False, "white"), "crit": ("hit", 7, False, "holy"),
    "splat": ("hit", 7, False, "blood"),
    "heal": ("support", 12, False, "nature"), "buff": ("support", 12, False, "holy"),
    "debuff": ("support", 12, False, "shadow"), "chains": ("support", 12, False, "grey"),
    "portal": ("summon", 14, False, "arcane"), "teleport": ("summon", 12, False, "arcane"),
    "sleep": ("status", 12, True, "frost"), "stun": ("status", 8, True, "holy"), "bubbles": ("status", 10, True, "poison"),
}
KIND_SYN = {"missile": "bolt", "projectile": "bolt", "ball": "orb", "sphere": "orb", "trail": "arrow", "ray": "beam",
            "laser": "beam", "blast": "explosion", "boom": "explosion", "burst": "explosion", "wave": "shockwave",
            "quake": "shockwave", "zone": "circle", "sigil": "circle", "area": "circle", "column": "pillar",
            "aura": "glow", "halo": "glow", "barrier": "shield", "bubble": "shield", "ward": "shield", "mist": "smoke",
            "fog": "smoke", "cut": "slash", "slice": "slash", "hit": "impact", "strike": "impact", "punch": "impact",
            "critical": "crit", "splatter": "splat", "ichor": "splat", "gore": "splat", "mend": "heal", "cure": "heal",
            "regen": "heal", "bless": "buff", "empower": "buff", "curse": "debuff", "hex": "debuff", "weaken": "debuff",
            "bind": "chains", "chain": "chains", "summon": "portal", "gate": "portal", "rift": "portal",
            "blink": "teleport", "warp": "teleport", "fade": "teleport", "zzz": "sleep", "asleep": "sleep",
            "stunned": "stun", "dizzy": "stun", "stars": "stun", "poisoned": "bubbles", "sick": "bubbles",
            "status": "stun"}
SIZE = {"small": 0.7, "medium": 1.0, "large": 1.4, "tiny": 0.55, "big": 1.4, "huge": 1.7}
INTENSITY = {"low": 0.6, "faint": 0.6, "weak": 0.6, "normal": 1.0, "high": 1.6, "strong": 1.6, "intense": 1.6}
SPEED = {"slow": 1.5, "fast": 0.7, "quick": 0.7}
KEYS = {"kind": "kind", "type": "kind", "status": "kind", "element": "element", "color": "element",
        "colour": "element", "size": "size", "intensity": "intensity", "speed": "speed"}
COLOURS = {w for w, v in W.NAMED.items() if v.startswith("#")}


def _classify(w: str):
    if w in KINDS or w in KIND_SYN:
        return "kind", KIND_SYN.get(w, w)
    if w in RAMPS or w in EL_SYN:
        return "element", EL_SYN.get(w, w)
    if w in COLOURS or (w.startswith("#") and len(w) == 7 and all(ch in "0123456789abcdef" for ch in w[1:])):
        return "element", w
    for cat, table in (("size", SIZE), ("intensity", INTENSITY), ("speed", SPEED)):
        if w in table:
            return cat, w
    return None


def build(tags: list[str]) -> dict:
    """Tags -> effect spec {"kind", "group", "element", "ramp", "style", "size", "intensity", "speed", "frames", "loop",
    "seed", "report": {"used", "ignored"}}. Later tags win; missing kind = bolt, missing element = the kind's default."""
    got, used, ignored, seed = {}, [], [], None
    for tag in tags:
        key, sep, val = tag.strip().lower().partition(":")
        if not sep:
            key, val = "", key
        val = val.strip().replace(" ", "_")
        if key == "seed" and val.isdigit():
            seed = int(val)
            used.append(tag)
            continue
        if key == "status" and val in ("poison", "poisoned"):
            val = "bubbles"
        hit = _classify(val) if key in KEYS or not key else None
        if hit and key and KEYS[key] != hit[0]:
            hit = None
        if key in ("speed", "intensity") and val == "normal":
            hit = (key, "normal")
        if hit:
            got[hit[0]] = hit[1]
            used.append(tag)
        else:
            ignored.append(tag)
    kind = got.get("kind", "bolt")
    group, base, loop, el_default = KINDS[kind]
    el = got.get("element", el_default)
    if el in RAMPS:
        ramp = RAMPS[el]
    else:
        r6 = W.ramp(el)                                   # weapon.py's 6-colour ramp, dark -> light
        ramp = (r6[5], r6[4], r6[3], r6[2], r6[1])
    frames = max(4, round(base * SPEED.get(got.get("speed", ""), 1.0)))
    return {"kind": kind, "group": group, "element": el, "ramp": ramp, "style": STYLE.get(el, ("star", 0, -5)),
            "size": SIZE[got.get("size", "medium")], "intensity": INTENSITY[got.get("intensity", "normal")],
            "speed": got.get("speed", "normal"), "frames": frames, "loop": loop,
            "seed": zlib.crc32(f"{kind}:{el}".encode()) if seed is None else seed,
            "report": {"used": used, "ignored": ignored}}


def taxonomy() -> dict:
    """The tag list an AI is given."""
    return {"kind": sorted(KINDS), "element": list(ELEMENTS) + ["<colour word>", "#rrggbb"], "size": sorted(SIZE),
            "intensity": sorted(INTENSITY), "speed": sorted(SPEED) + ["normal"]}


# ---------------------------------------------------------------- drawing primitives

BAYER = (0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5)


def _keep(x: int, y: int, f: float) -> bool:
    """Ordered dither: is pixel (x, y) still drawn at coverage f (0..1)?"""
    return BAYER[(y & 3) * 4 + (x & 3)] < f * 16


def _clamp(x: float) -> float:
    return min(1.0, max(0.0, x))


def _ease(x: float) -> float:
    return 1 - (1 - _clamp(x)) ** 2


def _adiff(a: float, b: float) -> float:
    return abs((a - b + math.pi) % TAU - math.pi)


class _Canvas:
    """Two layers of ramp indices: u (behind the character) and o (in front). Hotter (lower) index wins."""

    def __init__(self, n: int, seed: int):
        self.n, self.seed, self.u, self.o = n, seed, {}, {}

    def put(self, x, y, i, under=False, f=1.0):
        x, y = math.floor(x), math.floor(y)
        if not (0 <= x < self.n and 0 <= y < self.n) or (f < 1 and not _keep(x, y, f)):
            return
        d = self.u if under else self.o
        i = min(4, max(0, int(i)))
        if d.get((x, y), 9) > i:
            d[(x, y)] = i

    def r(self, *k) -> float:
        """Seeded 0..1. weapon._hash of neighbouring keys is correlated, so mix it (murmur3 finaliser)."""
        h = W._hash(self.seed, *k)
        h = ((h ^ (h >> 16)) * 0x85EBCA6B) & 0xFFFFFFFF
        h = ((h ^ (h >> 13)) * 0xC2B2AE35) & 0xFFFFFFFF
        return (h ^ (h >> 16)) / 4294967296

    def mote(self, style, x, y, i, big=True, **kw):
        for dx, dy, di in MOTE[style] if big else MOTE[style][:1]:
            self.put(x + dx, y + dy, i + di, **kw)

    def box(self, x0, y0, rx, ry=None):
        """Pixels around (x0, y0) with their centre offsets."""
        ry = rx if ry is None else ry
        for y in range(math.floor(y0 - ry) - 1, math.ceil(y0 + ry) + 2):
            for x in range(math.floor(x0 - rx) - 1, math.ceil(x0 + rx) + 2):
                yield x, y, x + 0.5 - x0, y + 0.5 - y0

    def line(self, x0, y0, x1, y1, i0, i1=None, **kw):
        n = max(1, round(max(abs(x1 - x0), abs(y1 - y0))))
        for k in range(n + 1):
            self.put(x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n, i0 if i1 is None else i0 + (i1 - i0) * k / n, **kw)

    def ring(self, x0, y0, rx, ry, i, back=None, **kw):
        """An ellipse outline; back = the index for its far (upper) half, drawn behind the character."""
        steps = max(12, int(TAU * max(rx, ry) * 1.5))
        for k in range(steps):
            a = TAU * k / steps
            far = math.sin(a) < 0
            self.put(x0 + math.cos(a) * rx, y0 + math.sin(a) * ry, back if far and back is not None else i,
                     under=far and back is not None, **kw)


GLYPHS = {"z4": ("1111", "..1.", ".1..", "1111"), "z5": ("11111", "...1.", "..1..", ".1...", "11111"),
          "eye": (".111.", "1.1.1", ".111."), "skull": (".111.", "1.1.1", ".111.", ".1.1."),
          "hex": ("1...1", ".1.1.", "..1..", ".1.1.", "1...1")}


def _glyph(c, name, x, y, i, **kw):
    for j, row in enumerate(GLYPHS[name]):
        for k, ch in enumerate(row):
            if ch == "1":
                c.put(x + k + 1, y + j + 1, 4, **kw)      # a 1 px drop shadow keeps it readable on any ground
                c.put(x + k, y + j, i, **kw)


@functools.lru_cache(maxsize=64)
def _dist(mask: frozenset, maxd: int) -> dict:
    """{(x, y): steps} for pixels within maxd (8-neighbour steps) outside the mask."""
    out, edge = {}, set(mask)
    for d in range(1, maxd + 1):
        nxt = set()
        for (x, y) in edge:
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    q = (x + dx, y + dy)
                    if q not in mask and q not in out:
                        out[q] = d
                        nxt.add(q)
        edge = nxt
    return out


# ---------------------------------------------------------------- effects: (canvas, spec, progress 0..1, geometry)

def _shed(c, s, p, hx, hy, dx, dy, length, spread, count):
    """Particles left behind a moving head, drifting the element's way."""
    st, vx, vy = s["style"]
    for k in range(count):
        ph = (p + c.r(k, 5)) % 1
        side = (c.r(k, 6) - 0.5) * 2 * spread
        x = hx - dx * ph * length - dy * side + vx * ph * 0.5
        y = hy - dy * ph * length + dx * side + vy * ph * 0.5
        c.mote(st, x, y, 1 + ph * 3, big=ph < 0.5, f=1 - ph * 0.6)


def _bolt(c, s, p, g):
    Z, hx, hy, dx, dy = s["size"], g["hx"], g["hy"], g["dx"], g["dy"]
    R, T = (3.0 + 0.5 * math.sin(TAU * 2 * p)) * Z, 12 * Z
    for x, y, px, py in c.box(hx, hy, T + R + 2):
        u, v = px * dx + py * dy, -px * dy + py * dx
        if u >= 0:
            e = math.hypot(u / (R * 1.3), v / R)
            if e <= 1:
                c.put(x, y, 0 if e < 0.5 else 1 if e < 0.8 else 2)
        elif u > -T:
            k = -u / T
            w = R * (1 - k) ** 0.8 * (1 + 0.3 * math.sin(TAU * 2 * p + u * 0.8))
            if abs(v) <= w:
                e = abs(v) / w
                c.put(x, y, 0 if k < 0.15 and e < 0.45 else 1 + int(k * 3) + (e > 0.6))
    _shed(c, s, p, hx, hy, dx, dy, T * 1.5, R, int(5 * s["intensity"]) + 2)


def _orb(c, s, p, g):
    Z, hx, hy = s["size"], g["hx"], g["hy"]
    R = (4.5 + 0.5 * math.sin(TAU * p)) * Z
    for x, y, px, py in c.box(hx, hy, R):
        d = math.hypot(px, py) / R
        if d <= 1:
            h = math.hypot(px + R * 0.35, py + R * 0.35) / R           # highlight up-left
            c.put(x, y, 3 if d > 0.84 else 0 if h < 0.4 else 1 if h < 0.85 else 2)
    k_n = int(3 * s["intensity"]) + 1
    for k in range(k_n):
        a = TAU * (p + k / k_n)
        front = math.sin(a) > 0
        c.mote(s["style"][0], hx + math.cos(a) * (R + 3), hy + math.sin(a) * (R + 3) * 0.4, 1 if front else 3,
               big=front, under=not front)
    _shed(c, s, p, hx, hy, g["dx"], g["dy"], 8 * Z, R * 0.7, int(3 * s["intensity"]) + 1)


def _arrow(c, s, p, g):
    Z, hx, hy, dx, dy = s["size"], g["hx"], g["hy"], g["dx"], g["dy"]
    T = 16 * Z

    def at(u, v):
        return hx + dx * u - dy * v, hy + dy * u + dx * v
    for u in range(4):                                                # a small glowing arrowhead
        half = (3 - u) * 0.6
        for v in range(-math.ceil(half), math.ceil(half) + 1):
            if abs(v) <= half:
                c.put(*at(u, v), 0 if u == 3 or v == 0 else 1)
    for j2 in range(2, int(T * 2)):                                   # half steps: no gaps at any angle
        j = j2 / 2
        k = j / T
        c.put(*at(-j, 0), k * 4, f=1 - k * 0.7)
        if T * 0.2 < j < T * 0.75 and (int(j) - int(p * 8)) % 4 < 2:  # dashed side streaks scroll back
            c.put(*at(-j, 1.6), 3)
            c.put(*at(-j, -1.6), 3)
    _shed(c, s, p, hx, hy, dx, dy, T, 2, int(3 * s["intensity"]) + 1)


def _beam(c, s, p, g):
    Z, ox, oy, dx, dy, n = s["size"], g["ox"], g["oy"], g["dx"], g["dy"], c.n
    f = 1.0
    if p < 0.2:
        w = 0.5
    elif p < 0.7:
        w = (2.6 + 0.4 * math.sin(p * 40)) * Z
    else:
        k = (p - 0.7) / 0.3
        w, f = max(0.5, 2.8 * Z * (1 - k)), 1 - k
    length = g.get("tlen")
    if length is None:                                                # no target: to the canvas edge
        length = 0
        while 0 <= ox + dx * length < n and 0 <= oy + dy * length < n:
            length += 1
    ex, ey, pad = ox + dx * length, oy + dy * length, w * 1.25 + 1
    for y in range(max(0, math.floor(min(oy, ey) - pad)), min(n, math.ceil(max(oy, ey) + pad) + 1)):
        for x in range(max(0, math.floor(min(ox, ex) - pad)), min(n, math.ceil(max(ox, ex) + pad) + 1)):
            px, py = x + 0.5 - ox, y + 0.5 - oy
            u, v = px * dx + py * dy, abs(-px * dy + py * dx)
            if not 0 <= u <= length or (p < 0.2 and c.r(int(u) // 3, int(p * 100)) < 0.3):
                continue                                              # wind-up: a flickering thread
            ww = w * (1 + 0.25 * math.sin(u * 0.6 - p * 30))
            if v <= max(ww, 0.5):
                e = v / (ww + 0.5)
                c.put(x, y, 0 if e < 0.4 else 1 if e < 0.75 else 2, f=f)
    if "tx" in g and 0.2 <= p < 0.75:                                 # the target keeps getting hit
        _impact(c, {**s, "size": Z * 0.7}, ((p - 0.2) / 0.55 * 2) % 1, {"cx": g["tx"], "cy": g["ty"]})
    fr = (w + 2) * 1.2
    for x, y, px, py in c.box(ox, oy, fr):
        d = math.hypot(px, py) / fr
        if d <= 1:
            c.put(x, y, 0 if d < 0.5 else 1, f=f)
    for k in range(int(6 * s["intensity"]) + 2):
        along = ((c.r(k) + p * 2) % 1) * length
        side = (w + 1.5) * (1 if k % 2 else -1)
        c.put(ox + dx * along - dy * side, oy + dy * along + dx * side, 2, f=f)


def _zigzag(c, pts, i, halo, f):
    """1 px strokes through pts (index i); halo = a cool 1 px glow (index 3) around them."""
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        m = max(1, round(max(abs(x1 - x0), abs(y1 - y0))))
        for k in range(m + 1):
            x, y = x0 + (x1 - x0) * k / m, y0 + (y1 - y0) * k / m
            c.put(x, y, i, f=f)
            if halo:
                for ex, ey in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    c.put(x + ex, y + ey, 3, f=f)


def _arc(c, s, p, g):
    """Chain lightning: a jagged bolt from the caster to the target (or the frame edge) with forks, struck anew every
    frame; bright strikes (white core, cool glow) alternate with dim ones."""
    Z, ox, oy, dx, dy, n = s["size"], g["ox"], g["oy"], g["dx"], g["dy"], c.n
    fi = int(p * s["frames"])
    length = g.get("tlen")
    if length is None:                                                # no target: to the canvas edge
        length = 0
        while 0 <= ox + dx * length < n and 0 <= oy + dy * length < n:
            length += 1
    reach = length * _ease(p / 0.2)                                   # the leader races out, then holds
    f = 1 - _clamp((p - 0.7) / 0.3)
    hot = fi % 2 == 0

    def at(u, v):
        return ox + dx * u - dy * v, oy + dy * u + dx * v
    seg = max(2, int(reach / (5 * Z)))
    uv, v = [(0.0, 0.0)], 0.0
    for j in range(1, seg + 1):
        v = v * 0.45 + (c.r(j, fi) - 0.5) * 6 * Z                    # a wandering zigzag pulled back to the line
        uv.append((reach * j / seg, 0.0 if j == seg and "tx" in g else v))
    _zigzag(c, [at(u, w) for u, w in uv], 0 if hot else 1, hot, f)
    if p >= 0.2:
        for b in range(2 + int(2 * s["intensity"])):                  # forks off the main bolt, leaning forward
            u0, v0 = uv[1 + int(c.r(b, fi, 7) * (len(uv) - 2))]
            a = (0.45 + 0.6 * c.r(b, fi, 8)) * (1 if c.r(b, fi, 9) < 0.5 else -1)
            ln = (5 + 7 * c.r(b, fi, 10)) * Z
            fork = [at(u0, v0)]
            for q in (1, 2, 3):
                jit = (c.r(b, fi, q + 10) - 0.5) * 2.5 * Z
                fork.append(at(u0 + math.cos(a) * ln * q / 3, v0 + math.sin(a) * ln * q / 3 + jit))
            _zigzag(c, fork, 1 if hot else 2, False, f)
    if "tx" in g and 0.2 <= p < 0.75:                                 # the target keeps getting hit
        _impact(c, {**s, "size": Z * 0.7}, ((p - 0.2) / 0.55 * 2) % 1, {"cx": g["tx"], "cy": g["ty"]})
    fr = (3.0 if hot else 2.0) * Z
    for x, y, px, py in c.box(ox, oy, fr):                           # the flare where it leaves the caster
        d = math.hypot(px, py) / fr
        if d <= 1:
            c.put(x, y, 0 if d < 0.5 else 1, f=f)
    for k in range(int(3 * s["intensity"]) + 1):                      # stray sparks along it
        c.mote("zap", *at(c.r(k, fi, 20) * reach, (c.r(k, fi, 21) - 0.5) * 8 * Z), 1, f=f)


def _explosion(c, s, p, g):
    Z, x0, y0 = s["size"], g["cx"], g["cy"]
    ph = [c.r(9, i) * TAU for i in range(3)]
    rm = 11 * Z
    r = max(2.0, rm * _ease(p / 0.45))
    hole = max(0.0, (p - 0.45) / 0.55) * 1.1
    fade = 1 - _clamp((p - 0.55) / 0.45)
    for x, y, px, py in c.box(x0, y0, rm * 1.3):
        d, a = math.hypot(px, py), math.atan2(py, px)
        e = 1 + 0.16 * math.sin(3 * a + ph[0]) + 0.1 * math.sin(5 * a + ph[1]) + 0.07 * math.sin(7 * a + ph[2])
        dn = d / (r * e)
        if hole <= dn <= 1:
            heat = (1 - dn * 0.8) * (1.25 - 1.3 * p)
            c.put(x, y, 0 if heat > 0.75 else 1 if heat > 0.5 else 2 if heat > 0.28 else 3 if heat > 0.1 else 4, f=fade)
    if p < 0.12:
        for x, y, px, py in c.box(x0, y0, 3 * Z):
            if math.hypot(px, py) <= 3 * Z:
                c.put(x, y, 0)
    if p > 0.3:                                                       # smoke puffs ride out and up
        for k in range(6):
            a = TAU * k / 6 + c.r(k)
            sx, sy = x0 + math.cos(a) * r * 0.75, y0 + math.sin(a) * r * 0.6 - p * 5 * Z
            pr = (1.5 + 2.5 * p) * Z
            for x, y, px, py in c.box(sx, sy, pr):
                if math.hypot(px, py) <= pr:
                    c.put(x, y, 4 if px + py > 0 else 3, f=fade * 0.9)
    st = s["style"][0]
    for k in range(int(8 * s["intensity"])):
        a, sp = TAU * c.r(k, 2), (8 + 10 * c.r(k, 3)) * Z
        if p < 0.9:
            c.mote(st, x0 + math.cos(a) * sp * p, y0 + math.sin(a) * sp * p + 14 * Z * p * p, 1 + 3 * p, big=p < 0.5,
                   f=1 - p)


def _nova(c, s, p, g):
    Z, x0, y0 = s["size"], g["cx"], g["cy"]
    r = 20 * Z * _ease(p * 1.1)
    th = max(1.0, 3.2 * Z * (1 - p))
    fade = 1 - _clamp((p - 0.5) / 0.5)
    for x, y, px, py in c.box(x0, y0, r + 1):
        d = math.hypot(px, py)
        if r - th <= d <= r:
            e = (r - d) / th
            c.put(x, y, 0 if e < 0.3 else 1 if e < 0.65 else 2, f=fade)
        elif abs(d - r * 0.62) < 0.6:
            c.put(x, y, 3, f=fade * 0.5)
    if p < 0.25:
        fr = 4 * Z * (1 - p / 0.25) + 1
        for x, y, px, py in c.box(x0, y0, fr):
            if math.hypot(px, py) <= fr:
                c.put(x, y, 0 if math.hypot(px, py) < fr * 0.6 else 1)
    k_n = int(8 * s["intensity"]) + 2
    for k in range(k_n):
        a = TAU * (k / k_n + c.r(k) * 0.05)
        c.mote(s["style"][0], x0 + math.cos(a) * (r + 1.5), y0 + math.sin(a) * (r + 1.5), 1, f=fade)


def _shockwave(c, s, p, g):
    Z, x0, y0 = s["size"], g["cx"], g["bot"]
    rm = 22 * Z
    rx = max(1.0, rm * _ease(p * 1.15))
    ry = rx * 0.38
    fade = 1 - _clamp((p - 0.4) / 0.6)
    for x, y, px, py in c.box(x0, y0, rx, ry):
        d = math.hypot(px / rx, py / ry) * rx
        if rx - 2.5 * Z <= d <= rx:
            c.put(x, y, (1 if py > 0 else 2) + (d < rx - 1.2), under=py < 0, f=fade)
    for k in range(int(10 * s["intensity"]) + 3):
        a, t0 = TAU * c.r(k), 0.1 + 0.5 * c.r(k, 1)
        if p < t0:
            continue
        q = (p - t0) / (1 - t0)
        rr = rm * _ease(t0 * 1.15)
        lift = 12 * Z * q - 14 * Z * q * q
        c.mote(s["style"][0], x0 + math.cos(a) * rr * (1 + 0.3 * q), y0 + math.sin(a) * rr * 0.38 - lift, 2 + q * 2,
               under=math.sin(a) < 0, f=1 - q)


def _circle(c, s, p, g):
    Z, x0, y0 = s["size"], g["cx"], g["bot"]
    R, ky = 14 * Z, 0.42
    for x, y, px, py in c.box(x0, y0, R, R * ky):
        d = math.hypot(px / R, py / (R * ky)) * R
        if R - 1.1 <= d <= R:
            c.put(x, y, 0 if _adiff(math.atan2(py / ky, px), TAU * p) < 0.35 else 1, under=py < 0)
        elif R - 4.2 <= d <= R - 3.2:
            c.put(x, y, 2, under=py < 0)
    for k in range(12):                                               # rune ticks turn one step per loop
        a = TAU * (k + p) / 12
        for rr in ((R - 2.2,) if k % 2 else (R - 2.2, R - 1.6)):
            c.put(x0 + math.cos(a) * rr, y0 + math.sin(a) * rr * ky, 1, under=math.sin(a) < 0)
    pts = [(x0 + math.cos(a) * (R - 4.5), y0 + math.sin(a) * (R - 4.5) * ky)
           for a in (TAU * j / 5 - TAU * p / 5 - math.pi / 2 for j in range(5))]
    for j in range(5):                                                # a pentagram turning the other way
        (ax, ay), (bx, by) = pts[j], pts[(j + 2) % 5]
        n = max(1, round(max(abs(bx - ax), abs(by - ay))))
        for t in range(n + 1):
            y = ay + (by - ay) * t / n
            c.put(ax + (bx - ax) * t / n, y, 2, under=y < y0)
    k_n = int(6 * s["intensity"]) + 2
    for k in range(k_n):
        a, ph = TAU * c.r(k), (p + k / k_n) % 1
        c.mote(s["style"][0], x0 + math.cos(a) * R, y0 + math.sin(a) * R * ky - ph * 12 * Z, 1 + ph * 3,
               big=ph < 0.5, under=math.sin(a) < 0, f=1 - ph)


def _rain(c, s, p, g):
    Z, x0, y0 = s["size"], g["cx"], g["bot"]
    R, H = 14 * Z, 34 * Z
    slant = 0.5 if s["style"][0] == "streak" else 0.2
    c.ring(x0, y0, R, R * 0.38, 4, back=4, f=0.5)
    for k in range(int(14 * s["intensity"]) + 4):
        tx, ty = x0 + (c.r(k) - 0.5) * 1.8 * R, y0 + (c.r(k, 1) - 0.5) * 0.7 * R
        ph = (p + c.r(k, 2)) % 1
        if ph < 0.8:
            q = ph / 0.8
            x, y = tx - (1 - q) * H * slant, ty - (1 - q) * H
            c.put(x, y, 0)
            for j in (1, 2, 3):
                c.put(x - j * slant, y - j, j)
        else:
            q = (ph - 0.8) / 0.2
            for sx in (-1, 1):
                c.put(tx + sx * (1 + q * 2), ty - 1 + q, 2)
            if q < 0.5:
                c.put(tx, ty, 1)


def _pillar(c, s, p, g):
    Z, x0, y0 = s["size"], g["cx"], g["bot"]
    w0 = 6 * Z
    if p < 0.2:                                                       # wind-up: the ground lights, motes gather
        q = p / 0.2
        rx = w0 * q + 1
        for x, y, px, py in c.box(x0, y0, rx, rx * 0.4):
            e = math.hypot(px / rx, py / (rx * 0.4))
            if e <= 1:
                c.put(x, y, 1 if e > 0.75 else 2, under=py < 0)
        for k in range(int(6 * s["intensity"]) + 2):
            a, rr = TAU * c.r(k), 14 * Z * (1 - q)
            c.put(x0 + math.cos(a) * rr, y0 + math.sin(a) * rr * 0.4 - 2, 1)
        return
    h = (y0 - 1) * _ease((p - 0.2) / 0.15)
    fade = 1 - _clamp((p - 0.72) / 0.28)
    w = w0 * (0.35 + 0.65 * fade)
    for y in range(math.floor(y0 - h), math.ceil(y0) + 1):
        ww = w * (1 + 0.12 * math.sin(y * 0.45 + p * 25)) * min(1.0, (y - (y0 - h)) / 5 + 0.35)
        band = (y + int(p * 60)) // 2 % 4 == 0                       # bright bands climb the column
        for x in range(math.floor(x0 - ww), math.ceil(x0 + ww) + 1):
            e = abs(x + 0.5 - x0) / max(ww, 0.5)
            if e <= 1:
                c.put(x, y, (0 if e < 0.3 else 1 if e < 0.6 else 2 if e < 0.85 else 3) + band, f=fade)
    c.ring(x0, y0, w + 2, (w + 2) * 0.4, 1, back=2, f=fade)
    k_n = int(6 * s["intensity"]) + 2
    for k in range(k_n):
        ph = (p * 2 + k / k_n) % 1
        side = (w + 1.5 + c.r(k) * 3) * (1 if k % 2 else -1)
        c.mote(s["style"][0], x0 + side, y0 - ph * h, 1 + ph * 2, big=ph < 0.5, f=fade * (1 - ph))


def _glow(c, s, p, g):
    th = 2.6 + 0.9 * math.sin(TAU * p)
    for (x, y), d in g["dist"].items():
        if d <= th:
            c.put(x, y, d, under=True, f=1.0 if d <= 2 else 0.5 if d == 3 else 0.25)
    ring2 = g["ring2"]
    k_n = int(4 * s["intensity"]) + 1
    for k in range(k_n):
        ph = (p + k / k_n) % 1
        if ph < 0.3 and ring2:
            x, y = ring2[int(c.r(k) * len(ring2))]
            c.mote("star", x, y, 0, big=0.08 < ph < 0.22)


def _flames(c, s, p, g):
    Z, N, mask = s["size"], s["intensity"], g["mask"]
    hm = (3 + 4 * Z) * (0.7 + 0.3 * N)
    for (x, y) in g["ring1"]:
        side = 1 if (x - 1, y) in mask else -1 if (x + 1, y) in mask else 0    # on a side edge: lick outward
        a = y if side else x
        k = a // 3 + (1000 * side if side else 0)
        lean = 1 - abs(a + 0.5 - (a // 3 * 3 + 1.5)) / 2.2           # each 3 px of edge make one tongue
        h = hm * (0.45 + 0.55 * c.r(k)) * (0.75 + 0.25 * math.sin(TAU * (2 * p + c.r(k, 1)))) * lean
        h *= 0.8 if side else 1.0
        for j in range(int(h) + 1):
            q = j / max(h, 1)
            sway = math.sin(TAU * (p + c.r(k, 2)) + j * 0.5) * q * 1.6
            sx = x + round(side * q * q * h * 0.7 + sway)
            if (sx, y - j) not in mask:
                c.put(sx, y - j, 1 if q < 0.3 else 2 if q < 0.65 else 3, under=True)
    k_n = int(5 * N) + 2
    for k in range(k_n):                                              # embers
        ph = (p + k / k_n) % 1
        x = g["l"] + c.r(k) * (g["r"] - g["l"]) + math.sin(TAU * (ph + c.r(k, 3))) * 1.5
        c.mote(s["style"][0], x, g["top"] + (g["bot"] - g["top"]) * 0.3 - ph * 14 * Z, 1 + ph * 2, big=ph < 0.4,
               f=1 - ph)


def _sparks(c, s, p, g):
    fi = int(p * s["frames"])                                         # lightning re-strikes every frame
    pts = g["ring1"]
    if fi % 2 == 0:
        for (x, y) in pts:
            c.put(x, y, 3, under=True, f=0.5)
    for k in range(2 + int(2 * s["intensity"])):
        ax, ay = pts[int(c.r(k, fi) * len(pts))]
        a, ln = c.r(k, fi, 1) * TAU, (5 + 4 * c.r(k, fi, 2)) * s["size"]
        bx, by = ax + math.cos(a) * ln, ay + math.sin(a) * ln
        prev = (ax, ay)
        for j in range(1, 5):
            t = j / 4
            jx = 0 if j == 4 else (c.r(k, fi, j + 3) - 0.5) * 4
            pt = (ax + (bx - ax) * t - math.sin(a) * jx, ay + (by - ay) * t + math.cos(a) * jx)
            c.line(*prev, *pt, 0)
            prev = pt
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            c.put(ax + dx, ay + dy, 2)


def _shield(c, s, p, g):
    Z = s["size"]
    x0, y0 = g["cx"], (g["top"] + g["bot"]) / 2
    pulse = 0.5 * math.sin(TAU * p)
    rx, ry = (g["r"] - g["l"]) / 2 + 5 * Z + pulse, (g["bot"] - g["top"]) / 2 + 4 * Z + pulse
    rim = 1 - 1.3 / min(rx, ry)
    for x, y, px, py in c.box(x0, y0, rx, ry):
        e = math.hypot(px / rx, py / ry)
        if e > 1:
            continue
        a = math.atan2(py / ry, px / rx)
        if e >= rim:
            c.put(x, y, 0 if _adiff(a, -2.3) < 0.6 else 1 if _adiff(a, TAU * p - math.pi) < 0.45 else 2)
        elif e > 0.78 and _adiff(a, -2.3) < 0.5:
            c.put(x, y, 1, f=0.5)                                     # inner sheen
        else:
            c.put(x, y, 3, f=0.07)                                    # a sparse dither film


def _smoke(c, s, p, g):
    Z = s["size"]
    k_n = int(8 * s["intensity"]) + 3
    for k in range(k_n):
        ph = (p + k / k_n) % 1
        sx = g["l"] + c.r(k) * (g["r"] - g["l"])
        sy = g["bot"] - c.r(k, 1) * (g["bot"] - g["top"]) * 0.5
        x, y = sx + math.sin(TAU * (ph + c.r(k, 2))) * 2, sy - ph * 20 * Z
        pr = (1.2 + 2.3 * ph) * Z
        for qx, qy, px, py in c.box(x, y, pr):
            if math.hypot(px, py) <= pr:
                c.put(qx, qy, 2 if px + py < -pr * 0.5 else 3 if px + py < pr * 0.4 else 4, under=k % 2 == 0,
                      f=1 - ph ** 1.5)


def _slash(c, s, p, g):
    Z = s["size"]
    x0, y0, R = g["cx"] - 2, g["cy"] + 4, 13 * Z
    a0, a1 = -2.6, 0.5
    head = a0 + (a1 - a0) * _ease(p / 0.35)
    tail = a0 + (a1 - a0) * _clamp((p - 0.25) / 0.6) ** 1.2
    fade = 1 - _clamp((p - 0.6) / 0.4)
    if head - tail > 0.05:
        for x, y, px, py in c.box(x0, y0, R):
            d, a = math.hypot(px, py), math.atan2(py, px)
            if tail <= a <= head:
                q = (a - tail) / (head - tail)
                th = 3.2 * Z * math.sin(math.pi * q) ** 0.8
                if R - th <= d <= R:
                    e = (R - d) / max(th, 0.5)
                    c.put(x, y, 0 if e < 0.35 or q > 0.92 else 1 if e < 0.7 else 2, f=fade)
    tx, ty = x0 + math.cos(head) * R, y0 + math.sin(head) * R
    for k in range(int(3 * s["intensity"]) + 1):
        a = c.r(k) * TAU
        c.mote(s["style"][0], tx + math.cos(a) * p * 8, ty + math.sin(a) * p * 8, 1 + p * 3, big=p < 0.4, f=1 - p)


def _rays(c, x0, y0, rays, grow, start, wid=0.0):
    """Star rays [(angle, length)] drawn from start*length to grow*length; wid > 0 tapers a thick ray."""
    for a, ln in rays:
        for j in range(int(ln * start), int(ln * grow) + 1):
            q = j / ln
            x, y = x0 + math.cos(a) * j, y0 + math.sin(a) * j
            c.put(x, y, q * 3.5)
            half = wid * (1 - q)
            for v in range(1, math.ceil(half) + 1):
                if v <= half:
                    c.put(x - math.sin(a) * v, y + math.cos(a) * v, 1 + q * 3)
                    c.put(x + math.sin(a) * v, y - math.cos(a) * v, 1 + q * 3)


def _impact(c, s, p, g):
    Z, x0, y0 = s["size"], g["cx"], g["cy"]
    rays = [(TAU * k / 8 + c.r(k) * 0.3, (5 + 5 * c.r(k, 1)) * Z * (1.3 if k % 2 == 0 else 0.8)) for k in range(8)]
    _rays(c, x0, y0, rays, _ease(p / 0.3), _clamp((p - 0.3) / 0.6))
    if p < 0.2:
        fr = (3.5 - 8 * p) * Z
        for x, y, px, py in c.box(x0, y0, fr):
            if math.hypot(px, py) <= fr:
                c.put(x, y, 0)
    if 0.15 < p < 0.6:
        c.ring(x0, y0, 12 * Z * p, 12 * Z * p, 2, f=0.5)
    for k in range(int(6 * s["intensity"])):
        a = TAU * c.r(k, 4)
        c.put(x0 + math.cos(a) * p * 14 * Z, y0 + math.sin(a) * p * 14 * Z + 6 * p * p, 2, f=1 - p)


def _crit(c, s, p, g):
    Z, x0, y0 = s["size"], g["cx"], g["cy"]
    if g["real"] and p < 0.3:                                         # the whole body flashes
        for (x, y) in g["full"]:
            c.put(x, y, 0 if p < 0.15 else 1, f=1.0 if p < 0.15 else 0.5)
    rays = [(TAU * k / 8 - math.pi / 2, (16 if k % 2 == 0 else 8) * Z) for k in range(8)]
    _rays(c, x0, y0, rays, _ease(p / 0.2), _clamp((p - 0.4) / 0.6), wid=1.6 * Z)
    if p < 0.15:
        fr = 6 * Z
        for x, y, px, py in c.box(x0, y0, fr):
            if math.hypot(px, py) <= fr:
                c.put(x, y, 0 if math.hypot(px, py) < fr * 0.6 else 1)
    if 0.1 < p < 0.75:
        q = (p - 0.1) / 0.65
        rr = 18 * Z * _ease(q)
        c.ring(x0, y0, rr, rr, 1 + q * 2, f=1 - q)
        c.ring(x0, y0, rr - 1, rr - 1, 2 + q * 2, f=1 - q)
    for k in range(int(5 * s["intensity"]) + 1):
        ph = _clamp((p - 0.2) / 0.8)
        a = TAU * c.r(k)
        if 0 < ph < 1:
            c.mote("star", x0 + math.cos(a) * (6 + 10 * ph) * Z, y0 + math.sin(a) * (6 + 10 * ph) * Z, 0 + ph * 2,
                   big=ph < 0.5, f=1 - ph)


def _splat(c, s, p, g):
    Z, x0, y0, gy = s["size"], g["cx"], g["cy"], g["bot"]
    if p < 0.45:
        rr = 3 * Z * _ease(p / 0.15) * (1 - _clamp((p - 0.15) / 0.3)) + 0.5
        for x, y, px, py in c.box(x0, y0, rr * 1.3):
            a = math.atan2(py, px)
            if math.hypot(px, py) <= rr * (1 + 0.25 * math.sin(5 * a + c.r(1) * TAU)):
                c.put(x, y, 1 if math.hypot(px, py) < rr * 0.6 else 2)
    stain = 1 - _clamp((p - 0.6) / 0.4)
    for k in range(int(9 * s["intensity"]) + 3):
        a, sp = -math.pi / 2 + (c.r(k) - 0.5) * 2.6, (6 + 9 * c.r(k, 1)) * Z
        vx, vy = math.cos(a) * sp * 1.4, math.sin(a) * sp * 1.4
        x, y = x0 + vx * p, y0 + vy * p + 26 * Z * p * p
        if y >= gy and vy + 52 * Z * p > 0:                         # landed: a stain on the ground
            c.put(x, gy, 3, f=stain)
            c.put(x + (1 if vx > 0 else -1), gy, 4, f=stain)
        else:
            c.put(x, y, 1)
            c.put(x - (1 if vx > 0 else -1), y - (1 if vy + 52 * Z * p > 0 else -1), 2)


def _heal(c, s, p, g):
    l, r, top, bot = g["l"], g["r"], g["top"], g["bot"]
    for k in range(int(8 * s["intensity"]) + 3):
        t0 = c.r(k, 1) * 0.45
        q = (p - t0) / 0.55
        if not 0 <= q < 1:
            continue
        x, y = l - 3 + c.r(k) * (r - l + 6), bot - 2 - q * (bot - top + 6)
        f, back = 1 - _clamp((q - 0.6) / 0.4), k % 2 == 0
        if k % 3 == 0:                                                # a healing cross
            arm = 2 if q < 0.6 else 1
            c.put(x, y, 0, under=back, f=f)
            for j in range(1, arm + 1):
                for dx, dy in ((j, 0), (-j, 0), (0, j), (0, -j)):
                    c.put(x + dx, y + dy, 1, under=back, f=f)
        else:
            c.mote("star", x, y, 0, big=math.sin(TAU * (q * 2 + c.r(k, 2))) > 0, under=back, f=f)
    if p < 0.7:
        rx = (r - l) / 2 + 3 + 2 * p
        c.ring(g["cx"], bot, rx, rx * 0.35, 2, back=3, f=1 - _clamp((p - 0.4) / 0.3))
    if g["real"]:
        for (x, y) in g["ring1"]:
            c.put(x, y, 1, under=True, f=0.6 * _clamp(min(p / 0.2, (0.8 - p) / 0.2)))


def _buff(c, s, p, g):
    l, r, top, bot, x0 = g["l"], g["r"], g["top"], g["bot"], g["cx"]
    hw = (r - l) / 2 + 3
    if p < 0.75:
        q = _clamp(p / 0.6)
        yr = bot - (bot - top + 2) * (q * q * (3 - 2 * q))
        f = 1 - _clamp((p - 0.6) / 0.15)
        for j in range(3):                                            # the ring and its fading wake
            steps = int(TAU * hw * 1.5)
            for k in range(steps):
                a = TAU * k / steps
                if j and math.sin(a) < 0:
                    continue
                idx = (0 if math.sin(a) > 0.5 else 1 if math.sin(a) > 0 else 2) + j
                c.put(x0 + math.cos(a) * hw, yr + math.sin(a) * 2 + j * 2, idx, under=math.sin(a) < 0,
                      f=f * (1, 0.5, 0.25)[j])
    for k in range(int(4 * s["intensity"]) + 2):
        t0 = 0.15 + c.r(k, 1) * 0.4
        q = (p - t0) / 0.45
        if 0 <= q < 1:
            x, y = x0 + (c.r(k) - 0.5) * (hw * 2 + 4), bot - 4 - q * (bot - top)
            f = 1 - _clamp((q - 0.7) / 0.3)
            for j in range(3):
                c.put(x - j, y + j, j, f=f)
                c.put(x + j, y + j, j, f=f)


def _debuff(c, s, p, g):
    l, r, top, bot, x0 = g["l"], g["r"], g["top"], g["bot"], g["cx"]
    names = ("eye", "skull", "hex")
    for k in range(int(3 * s["intensity"]) + 2):
        t0 = c.r(k, 1) * 0.35
        q = (p - t0) / 0.6
        if 0 <= q < 1:
            x, y = x0 - 2 + (c.r(k) - 0.5) * (r - l + 10), top - 8 + q * (bot - top) * 0.6
            _glyph(c, names[k % 3], x, y, 1, f=min(1.0, q * 4, 1 - _clamp((q - 0.6) / 0.4)))
    for k in range(int(4 * s["intensity"]) + 2):                    # chevrons pressing down
        t0 = 0.1 + c.r(k, 3) * 0.4
        q = (p - t0) / 0.45
        if 0 <= q < 1:
            x = x0 + ((l - x0 - 3) if k % 2 else (r - x0 + 3)) + (c.r(k, 4) - 0.5) * 2
            y = top + q * (bot - top)
            for j in range(3):
                c.put(x - j, y - j, 2 + j * 0.5, f=1 - q)
                c.put(x + j, y - j, 2 + j * 0.5, f=1 - q)
    if g["real"]:
        for (x, y) in g["ring1"]:
            c.put(x, y, 3, under=True, f=0.5 * _clamp(min((p - 0.2) / 0.1, (0.8 - p) / 0.1)))


def _chains(c, s, p, g):
    l, r, top, bot, x0 = g["l"], g["r"], g["top"], g["bot"], g["cx"]
    hw = (r - l) / 2 + 3
    m = max(8, int(TAU * hw / 4.2)) // 2 * 2
    wrap = _ease(p / 0.35)
    fall = _clamp((p - 0.72) / 0.28)
    glint = int(_clamp((p - 0.35) / 0.37) * m) if 0.35 < p < 0.72 else -1
    for j in (0, 1):
        yc, tilt = top + (bot - top) * (0.42 + 0.22 * j), 0.18 if j == 0 else -0.18
        for i in range(m):
            if i / m >= wrap:
                break
            a = TAU * i / m + j
            x = x0 + math.cos(a) * hw
            y = yc + math.sin(a) * 2.5 + tilt * (x - x0) + 30 * fall * fall * (0.5 + c.r(i, j))
            back, f = math.sin(a) < 0, 1 - fall
            hot = i == glint
            if i % 2 == 0:                                            # a link face-on: a 4 x 3 ring, dark hole
                px = ((-1, -1, 1), (0, -1, 1), (-2, 0, 2), (1, 0, 2), (-1, 1, 3), (0, 1, 3), (-1, 0, 4), (0, 0, 4))
            else:                                                     # a link edge-on: a bar
                px = ((-1, 0, 1), (0, 0, 1), (1, 0, 1))
            for ddx, ddy, idx in px:
                c.put(x + ddx, y + ddy, 0 if hot and idx < 3 else idx, under=back, f=f)
            if not back:                                              # dark outline: links read on any cloth
                for ddx, ddy, _ in px:
                    for ox, oy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        c.put(x + ddx + ox, y + ddy + oy, 4, f=f)


def _portal_shape(p: float, R: float) -> tuple:
    """(rx, ry, openness) of the portal at progress p: opens, holds, closes."""
    op = _ease(p / 0.25) if p < 0.75 else 1 - _ease((p - 0.75) / 0.25)
    return R * 0.55 * (0.6 + 0.4 * op), R * op, op


def _portal(c, s, p, g):
    Z, x0, y0 = s["size"], g["px"], g["py"]
    R = g["pr"]
    rx, ry, op = _portal_shape(p, R)
    if ry >= 1:
        for x, y, px, py in c.box(x0, y0, rx, ry):
            e = math.hypot(px / rx, py / ry)
            if e > 1:
                continue
            a = math.atan2(py / ry, px / rx)
            if e > 0.82:
                c.put(x, y, 0 if _adiff(a, -2.2) < 0.5 else 1)
            else:
                arm = math.sin(3 * a + e * 7 - TAU * p * 3)            # spiral arms wind inward
                c.put(x, y, 1 if e < 0.15 else 2 if arm > 0.2 else 3 if e > 0.45 else 4)
    k_n = int(8 * s["intensity"]) + 3
    for k in range(k_n):
        ph = (p * 2 + k / k_n) % 1
        rad, a = (1 - ph) * R * 1.6, TAU * c.r(k) + ph * 3
        c.put(x0 + math.cos(a) * rad * 0.6, y0 + math.sin(a) * rad, 1, f=op)
    if 0.82 < p < 0.95:
        _rays(c, x0, y0, [(TAU * k / 4, 6 * Z) for k in range(4)], 1.0, 0.0)


def _teleport(c, s, p, g):
    l, r, top, bot, x0 = g["l"], g["r"], g["top"], g["bot"], g["cx"]
    vis = math.sin(math.pi * _clamp((p - 0.1) / 0.8))
    wc = 6 * s["size"] * vis
    if wc >= 0.5:
        for y in range(math.floor(top - 8), math.ceil(bot) + 2):
            for x in range(math.floor(x0 - wc), math.ceil(x0 + wc) + 1):
                e = abs(x + 0.5 - x0) / wc
                if e <= 1:
                    streak = (y + int(p * 48) + int(c.r(x) * 8)) % 6 < 2
                    c.put(x, y, (0 if e < 0.3 else 1 if e < 0.65 else 2) + streak, f=1.0 if e < 0.3 else 0.5)
    c.ring(x0, bot, (r - l) / 2 + 4, ((r - l) / 2 + 4) * 0.35, 1, back=2, f=vis)
    k_n = int(6 * s["intensity"]) + 2
    for k in range(k_n):
        ph = (p * 2 + k / k_n) % 1
        c.mote(s["style"][0], l - 2 + c.r(k) * (r - l + 4), bot - ph * (bot - top + 10), 1 + ph * 2, big=ph < 0.4,
               f=vis * (1 - ph))


def _sleep(c, s, p, g):
    for k in range(3):
        ph = (p + k / 3) % 1
        _glyph(c, "z4" if ph < 0.45 else "z5", g["cx"] + 2 + ph * 7, g["top"] - 6 - ph * 13, 1,
               f=1 - _clamp((ph - 0.7) / 0.3))


def _stun(c, s, p, g):
    Z, x0, y0 = s["size"], g["cx"], g["top"] - 3
    for k in range(3):
        a = TAU * (p + k / 3)
        front = math.sin(a) > 0
        x, y = x0 + math.cos(a) * 7 * Z, y0 + math.sin(a) * 2.5
        c.mote("star", x, y, 0 if front else 2, big=True)
        if front:                                                     # front stars get long points
            for dx, dy in ((2, 0), (-2, 0), (0, 2), (0, -2)):
                c.put(x + dx, y + dy, 2)


def _bubbles(c, s, p, g):
    k_n = int(4 * s["intensity"]) + 1
    for k in range(k_n):
        ph = (p + k / k_n) % 1
        x = g["cx"] + (c.r(k) - 0.5) * 10 + math.sin(TAU * (ph + c.r(k, 1))) * 1.5
        y = g["top"] + 2 - ph * 12
        if ph > 0.85:                                                 # pop
            for dx, dy in ((-2, -2), (2, -2), (-2, 2), (2, 2)):
                c.put(x + dx, y + dy, 2)
        elif ph < 0.45:
            c.mote("bubble", x, y, 1)
        else:
            c.ring(x, y, 2, 2, 1)
            c.put(x - 1, y - 1, 0)


DRAW = {"bolt": _bolt, "orb": _orb, "arrow": _arrow, "beam": _beam, "arc": _arc, "explosion": _explosion, "nova": _nova,
        "shockwave": _shockwave, "circle": _circle, "rain": _rain, "pillar": _pillar, "glow": _glow, "flames": _flames,
        "sparks": _sparks, "shield": _shield, "smoke": _smoke, "slash": _slash, "impact": _impact, "crit": _crit,
        "splat": _splat, "heal": _heal, "buff": _buff, "debuff": _debuff, "chains": _chains, "portal": _portal,
        "teleport": _teleport, "sleep": _sleep, "stun": _stun, "bubbles": _bubbles}
DIRV = {"right": (1, 0), "left": (-1, 0), "down": (0, 1), "up": (0, -1)}


# ---------------------------------------------------------------- frames

def progress(spec: dict, t: int) -> float:
    """Frame number -> 0..1 through the effect (loops wrap; play-once effects hold their last frame)."""
    n = spec["frames"]
    return (t % n) / n if spec["loop"] else min(t, n - 1) / n


@functools.lru_cache(maxsize=8)
def _capsule(n: int) -> frozenset:
    """A stand-in body (64 px LPC proportions) for effects drawn without a character."""
    cx, cy = n / 2, n / 2
    head = {(x, y) for y in range(n) for x in range(n) if math.hypot(x + 0.5 - cx, y + 0.5 - (cy - 14)) <= 5}
    return frozenset(head | {(x, y) for y in range(int(cy - 9), int(cy + 22)) for x in range(int(cx - 7), int(cx + 7))})


def _mask(img: list) -> frozenset:
    return frozenset((x, y) for y, row in enumerate(img) for x, px in enumerate(row) if px[3])


@functools.lru_cache(maxsize=64)
def body_of(mask: frozenset) -> frozenset:
    """The body without thin protrusions (a held staff, spear, bow): a 5 x 5 opening of the mask (separable, so cheap),
    then its largest 8-connected piece. Falls back to the whole mask if that would lose most of it."""
    core = set(mask)
    for dx, dy in ((1, 0), (0, 1)):
        core = {(x, y) for (x, y) in core if all((x + dx * k, y + dy * k) in core for k in (-2, -1, 1, 2))}
    for dx, dy in ((1, 0), (0, 1)):
        core = {(x + dx * k, y + dy * k) for (x, y) in core for k in range(-2, 3)}
    core &= mask
    best, seen = set(), set()
    for q in core:
        if q in seen:
            continue
        piece, stack = {q}, [q]
        seen.add(q)
        while stack:
            x, y = stack.pop()
            for i in (-1, 0, 1):
                for j in (-1, 0, 1):
                    nb = (x + i, y + j)
                    if nb in core and nb not in seen:
                        seen.add(nb)
                        piece.add(nb)
                        stack.append(nb)
        if len(piece) > len(best):
            best = piece
    return frozenset(best) if len(best) > len(mask) * 0.4 else mask


def _alone(n: int, dx: float, dy: float) -> tuple:
    """(ox, oy, hx, hy) of an effect drawn alone: cast from the frame's edge, a missile's head 14% of it past the centre."""
    ox, oy = (3, n / 2) if dx > 0 else (n - 4, n / 2) if dx < 0 else (n / 2, 3 if dy > 0 else n - 4)
    return ox, oy, n / 2 + dx * n * 0.14, n / 2 + dy * n * 0.14


def launch(spec: dict, size: int = 64, direction: str = "right") -> tuple | None:
    """Where a projectile meets its caster in frame(spec, t, size, direction): a beam / arc starts there, a bolt / orb /
    arrow flies with its head there. None for other kinds. A caller with a hand to cast from puts this point on it."""
    if spec["group"] != "projectile":
        return None
    ox, oy, hx, hy = _alone(size, *DIRV.get(direction, (1, 0)))
    return (ox, oy) if spec["kind"] in ("beam", "arc") else (hx, hy)


def _render(spec: dict, t: int, n: int, mask: frozenset, real: bool, direction: str, target=None, full=None,
            summon_h: int = 0) -> tuple:
    p = progress(spec, t)
    xs, ys = [x for x, _ in mask], [y for _, y in mask]
    l, r, top, bot = min(xs), max(xs), min(ys), max(ys)
    if target is not None and not (target[0] or target[1]):
        target = None
    if target is not None and real:                                   # face the target
        tx, ty = target
        direction = ("right" if tx > 0 else "left") if abs(tx) >= abs(ty) else ("down" if ty > 0 else "up")
    dx, dy = DIRV.get(direction, (1, 0))
    g = {"mask": mask, "full": full or mask, "real": real, "l": l, "r": r, "top": top, "bot": bot,
         "cx": (l + r + 1) / 2, "cy": top + (bot - top) * 0.45, "dx": dx, "dy": dy}
    R = max(11 * spec["size"], summon_h * 0.55 + 2)
    g["pr"] = R
    if real:                                                          # cast from the chest, toward the facing side
        g["ox"] = (r + 2) if dx > 0 else (l - 2) if dx < 0 else g["cx"] + 3
        g["oy"] = g["cy"] - 2 if dx else (top + 4 if dy < 0 else g["cy"] + 2)
        travel = 6 + 44 * p
        g["hx"], g["hy"] = g["ox"] + dx * travel, g["oy"] + dy * travel
        g["px"] = g["cx"] + (1 if dx >= 0 else -1) * ((r - l) / 2 + R * 0.55 + 4)
        g["py"] = bot - R
    else:
        g["ox"], g["oy"], g["hx"], g["hy"] = _alone(n, dx, dy)
        g["px"], g["py"] = n / 2, n / 2
        if spec["group"] == "status":                                 # room above the head inside the frame
            g["top"] = max(top, n * 0.42)
    if target is not None:
        if real:
            ex, ey = g["cx"] + target[0], g["cy"] + target[1]
        else:                                                         # standalone: target = an aim direction
            d = math.hypot(*target)
            ux, uy = target[0] / d, target[1] / d
            g["ox"], g["oy"] = n / 2 - ux * n * 0.38, n / 2 - uy * n * 0.38
            ex, ey = n / 2 + ux * n * 0.38, n / 2 + uy * n * 0.38
        ln = max(1.0, math.hypot(ex - g["ox"], ey - g["oy"]))
        g.update(tx=ex, ty=ey, tlen=ln, dx=(ex - g["ox"]) / ln, dy=(ey - g["oy"]) / ln)
    if spec["group"] in ("aura", "support"):
        dist = _dist(mask, 4)
        g["dist"] = dist
        g["ring1"] = sorted(q for q, d in dist.items() if d == 1)
        g["ring2"] = sorted(q for q, d in dist.items() if d == 2)
    c = _Canvas(n, spec["seed"])
    kind = spec["kind"]
    if "tx" in g and kind in ("bolt", "orb", "arrow"):                 # fly to the target, then hit it
        if p < 0.75:
            q = p / 0.75
            g["hx"], g["hy"] = g["ox"] + (g["tx"] - g["ox"]) * q, g["oy"] + (g["ty"] - g["oy"]) * q
            DRAW[kind](c, spec, p, g)
        else:
            _impact(c, {**spec, "size": spec["size"] * 0.8}, (p - 0.75) / 0.25, {"cx": g["tx"], "cy": g["ty"]})
    else:
        DRAW[kind](c, spec, p, g)
    return c, g


def _put(out: list, x: int, y: int, px: tuple) -> None:
    if px[3] == 255 or not out[y][x][3]:
        out[y][x] = px
    else:
        tmp = [[out[y][x]]]
        lpc.over(tmp, [[px]])
        out[y][x] = tmp[0][0]


def _summoned(spec: dict, p: float, img: list, g: dict, n: int) -> tuple:
    """(drawn under the effect's front layer, drawn over it): the summoned figure. While the portal is open it shows
    only inside the portal, a dark silhouette with a bright rim that dithers into its real colours; then it stands in
    front of the closing portal."""
    sm = _mask(img)
    if not sm or p < 0.3:
        return {}, {}
    xs, ys = [x for x, _ in sm], [y for _, y in sm]
    R = g["pr"]
    ox, oy = round(g["px"] - (min(xs) + max(xs) + 1) / 2), round(g["py"] + R - 1 - max(ys))
    rx, ry, _ = _portal_shape(p, R)
    q = _clamp((p - 0.3) / 0.45)
    ramp, layer = spec["ramp"], {}
    for (x, y) in sm:
        X, Y = x + ox, y + oy
        if not (0 <= X < n and 0 <= Y < n):
            continue
        px = img[y][x]
        if p < 0.75:
            if ry < 1 or math.hypot((X + 0.5 - g["px"]) / rx, (Y + 0.5 - g["py"]) / ry) > 0.82:
                continue
            if BAYER[(Y & 3) * 4 + (X & 3)] >= q * 16:
                rim = any((x + i, y + j) not in sm for i, j in ((1, 0), (-1, 0), (0, 1), (0, -1)))
                px = (*ramp[1 if rim else 4], 255)
        layer[(X, Y)] = px
    return {}, layer


def _compose(spec: dict, c: _Canvas, body, n: int, mid=None, top=None) -> list:
    """Paint only the touched pixels: behind-layer under the body, then the body's own pixels stay, then front."""
    ramp = spec["ramp"]
    out = [list(row) for row in body] if body is not None else [[(0, 0, 0, 0)] * n for _ in range(n)]
    for (x, y), i in c.u.items():
        a = out[y][x][3]
        if a < 255:
            col = (*ramp[i], 255)
            if a:
                tmp = [[col]]
                lpc.over(tmp, [[out[y][x]]])
                col = tmp[0][0]
            out[y][x] = col
    for (x, y), px in (mid or {}).items():
        _put(out, x, y, px)
    for (x, y), i in c.o.items():
        out[y][x] = (*ramp[i], 255)
    for (x, y), px in (top or {}).items():
        _put(out, x, y, px)
    return out


def frame(spec: dict, t: int, size: int = 64, direction: str = "right", target=None, summon=None) -> list:
    """Frame t of the effect alone: size x size RGBA rows (auras hug a stand-in 64 px body centred in the canvas).
    target = (dx, dy) aims projectiles / beams at any angle (flight + hit across the frame); summon = an RGBA image
    (e.g. character.frame(...)) stepping out of a portal."""
    sh = _height(summon) if summon is not None and spec["kind"] == "portal" else 0
    c, g = _render(spec, t, size, _capsule(size), False, direction, target, summon_h=sh)
    mid, top = _summoned(spec, progress(spec, t), summon, g, size) if sh else ({}, {})
    return _compose(spec, c, None, size, mid, top)


def frames(spec: dict, size: int = 64, direction: str = "right", target=None, summon=None) -> list:
    return [frame(spec, t, size, direction, target, summon) for t in range(spec["frames"])]


def _height(img: list) -> int:
    ys = [y for y, row in enumerate(img) if any(px[3] for px in row)]
    return ys[-1] - ys[0] + 1 if ys else 0


def on_character(spec: dict, char_img: list, t: int, direction: str = "right", body_mask=None, target=None,
                 summon=None) -> list:
    """Frame t of the effect on a composed character frame (RGBA rows, any square size): behind-layer, the character
    (dissolved for teleport), front-layer.
    body_mask: the body without held weapons, as an RGBA image (e.g. the character framed without its weapon) or a
      set of (x, y); default = body_of(the sprite's alpha mask), which strips thin protrusions. Auras, hits, status
      icons hug it; crit flashes and teleport dissolve the whole sprite.
    target: (dx, dy) in pixels from the character's chest to the target, at any angle: projectiles fly there and hit,
      beams reach it and hit it. Without it they go along `direction`.
    summon: an RGBA image of a figure (e.g. character.frame(other, "walk", "left", 0, 128)) that steps out of a portal."""
    n = len(char_img)
    full = _mask(char_img)
    if not full:
        return frame(spec, t, n, direction, target, summon)
    if body_mask is None:
        bm = body_of(full)
    elif isinstance(body_mask, (set, frozenset)):
        bm = frozenset(body_mask) or full
    else:
        bm = _mask(body_mask) or full
    sh = _height(summon) if summon is not None and spec["kind"] == "portal" else 0
    c, g = _render(spec, t, n, bm, True, direction, target, full, sh)
    p = progress(spec, t)
    body = char_img
    if spec["kind"] == "teleport":                                    # beam out, then beam back in
        vis = 1 - _clamp((p - 0.05) / 0.35) if p < 0.5 else _clamp((p - 0.6) / 0.35)
        body = [list(row) for row in char_img]
        for (x, y) in full:
            b = BAYER[(y & 3) * 4 + (x & 3)]
            if b >= vis * 16:
                body[y][x] = (*spec["ramp"][1], 255) if b < vis * 16 + 2 and vis > 0 else (0, 0, 0, 0)
    mid, top = _summoned(spec, p, summon, g, n) if sh else ({}, {})
    return _compose(spec, c, body, n, mid, top)


# ---------------------------------------------------------------- previews + check

def _pil(img: list):
    from PIL import Image
    im = Image.new("RGBA", (len(img[0]), len(img)))
    im.putdata([p for row in img for p in row])
    return im


def grid(path: Path, kinds=None, per=4, zoom=3, size=64) -> None:
    """Rows = kinds; 3 elements each (the kind's own + two others), `per` frames of each."""
    from PIL import Image, ImageDraw
    kinds = kinds or list(KINDS)
    cw, lab = size * zoom, 86
    im = Image.new("RGBA", (lab + 3 * per * cw + 2 * 12, len(kinds) * (cw + 14)), (34, 34, 44, 255))
    dr = ImageDraw.Draw(im)
    for i, k in enumerate(kinds):
        els = [KINDS[k][3]] + [e for e in (ELEMENTS[(i * 2 + j) % len(ELEMENTS)] for j in (0, 1, 2, 3))
                               if e != KINDS[k][3]][:2]
        y = i * (cw + 14)
        dr.text((4, y + cw // 2), k, fill=(235, 235, 235, 255))
        for j, el in enumerate(els):
            sp = build([k, el])
            ts = [round(q * (sp["frames"] - 1) / max(1, per - 1)) for q in range(per)]
            x0 = lab + j * (per * cw + 12)
            dr.text((x0 + 2, y + cw + 1), f"{el}  {sp['frames']}f {'loop' if sp['loop'] else 'once'}",
                    fill=(170, 170, 190, 255))
            for q, t in enumerate(ts):
                dr.rectangle((x0 + q * cw, y, x0 + q * cw + cw - 1, y + cw - 1), fill=(48, 50, 62, 255))
                im.alpha_composite(_pil(frame(sp, t, size)).resize((cw, cw), Image.NEAREST), (x0 + q * cw, y))
    im.save(path)


CHAR_TAGS = ["body:female", "species:elf", "weapon:staff"]
SUMMON_TAGS = ["species:orc", "body:muscular"]
CHAR_ROWS = ((["flames"], "walk", "down", {}), (["glow", "arcane"], "idle", "down", {}),
             (["shield"], "combat_idle", "down", {}), (["slash"], "hurt", "down", {}), (["crit"], "hurt", "down", {}),
             (["bolt", "fire"], "spellcast", "right", {}), (["bolt", "lightning"], "spellcast", "right", {"target": (38, -26)}),
             (["beam", "frost"], "spellcast", "right", {"target": (42, 22)}), (["heal"], "idle", "down", {}),
             (["chains"], "idle", "down", {}), (["portal", "shadow"], "spellcast", "right", {"summon": True}),
             (["teleport"], "idle", "down", {}), (["stun"], "idle", "down", {}), (["sleep"], "sit", "down", {}))
ROW_LEN = {"walk": 9, "idle": 2, "combat_idle": 2, "hurt": 6, "spellcast": 7, "sit": 3}


def char_sheet(path: Path, zoom=3, per=8, size=128) -> None:
    from PIL import Image, ImageDraw
    import character as CH
    ch = CH.build(CHAR_TAGS)
    bare = {**ch, "weapon": None, "off": None}                       # auras hug the body, not the held staff
    cw = size * zoom
    im = Image.new("RGBA", (per * cw, len(CHAR_ROWS) * (cw + 14)), (40, 44, 40, 255))
    dr = ImageDraw.Draw(im)
    figure = CH.frame(CH.build(SUMMON_TAGS), "walk", "left", 0, size)
    for i, (tags, row, d, kw) in enumerate(CHAR_ROWS):
        sp = build(tags)
        n = sp["frames"]
        kw = {**kw, "summon": figure} if kw.get("summon") else kw
        for j in range(per):
            t = round(j * (n - 1) / (per - 1))
            col = min(t, ROW_LEN[row] - 1) if row in ("spellcast", "hurt") else t % ROW_LEN[row]
            img = on_character(sp, CH.frame(ch, row, d, col, size), t, d, body_mask=CH.frame(bare, row, d, col, size), **kw)
            im.alpha_composite(_pil(img).resize((cw, cw), Image.NEAREST), (j * cw, i * (cw + 14)))
        note = f" target={kw['target']}" if "target" in kw else " + summoned orc" if "summon" in kw else ""
        dr.text((4, i * (cw + 14) + cw), f"{' '.join(tags)} on {row}/{d}: {n}f{note}", fill=(230, 230, 230, 255))
    im.save(path)


def gif(path: Path, zoom=3, size=128) -> None:
    from PIL import Image
    import character as CH
    ch = CH.build(CHAR_TAGS)
    bare = {**ch, "weapon": None, "off": None}                       # auras hug the body, not the held staff
    figure = CH.frame(CH.build(SUMMON_TAGS), "walk", "left", 0, size)
    picks = ((["flames"], "walk", "down", {}), (["bolt", "fire"], "spellcast", "right", {"target": (40, -24)}),
             (["crit"], "hurt", "down", {}), (["teleport"], "idle", "down", {}),
             (["portal", "shadow"], "spellcast", "right", {"summon": figure}))
    shots = []
    for t in range(24):
        im = Image.new("RGBA", (len(picks) * size, size), (40, 44, 40, 255))
        for k, (tags, row, d, kw) in enumerate(picks):
            sp = build(tags)
            tt = t % (sp["frames"] + 3)                               # play-once effects rest 3 frames between plays
            col = min(tt, ROW_LEN[row] - 1) if row in ("spellcast", "hurt") else tt % ROW_LEN[row]
            im.alpha_composite(_pil(on_character(sp, CH.frame(ch, row, d, col, size), min(tt, sp["frames"] - 1)
                                                 if not sp["loop"] else tt, d, body_mask=CH.frame(bare, row, d, col, size),
                                                 **kw)), (k * size, 0))
        shots.append(im.resize((im.width * zoom, im.height * zoom), Image.NEAREST).convert("RGB"))
    shots[0].save(path, save_all=True, append_images=shots[1:], duration=110, loop=0)


def check() -> None:
    import character as CH
    colours = list(ELEMENTS) + ["#ff00aa", "crimson"]
    for kind in KINDS:
        for el in colours:
            sp = build([kind, el])
            assert sp["kind"] == kind and sp["element"] == el and not sp["report"]["ignored"], sp["report"]
            assert len(sp["ramp"]) == 5 and sp["frames"] >= 4
            fs = frames(sp)
            assert len(fs) == sp["frames"] and all(len(f) == 64 and all(len(r) == 64 for r in f) for f in fs)
            lit = [sum(1 for r in f for px in r if px[3]) for f in fs]
            assert max(lit) > 10, (kind, el, lit)
            if sp["loop"]:
                assert min(lit) > 0, (kind, el, lit)
            assert all(px[3] in (0, 255) for f in fs for r in f for px in r)          # crisp: opaque or empty
        sp = build([kind])
        assert frames(sp) == frames(sp), kind                                         # deterministic
    s = build(["orb", "frost", "large", "intensity:high", "speed:fast", "zork", "size:fire", "#12"])
    assert (s["kind"], s["element"], s["size"], s["intensity"]) == ("orb", "frost", 1.4, 1.6), s
    assert s["frames"] < build(["orb"])["frames"] and s["report"]["ignored"] == ["zork", "size:fire", "#12"]
    assert build(["status:poison"])["kind"] == "bubbles" and build(["fireball"])["report"]["ignored"] == ["fireball"]
    assert build(["dark", "smoke"])["element"] == "shadow" and build(["slow", "nova"])["frames"] > KINDS["nova"][1]
    assert build(["seed:7", "bolt"])["seed"] == 7 and frame(build(["seed:7"]), 0) != frame(build(["seed:8"]), 0)
    ch = CH.build(CHAR_TAGS)
    img = CH.frame(ch, "walk", "down", 0, 128)
    body = {(x, y) for y, r in enumerate(img) for x, px in enumerate(r) if px[3]}
    for kind in ("flames", "glow", "slash", "teleport", "bolt", "stun"):
        sp = build([kind])
        out = on_character(sp, img, 2)
        lit = {(x, y) for y, r in enumerate(out) for x, px in enumerate(r) if px[3]}
        changed = sum(1 for y in range(128) for x in range(128) if out[y][x] != tuple(img[y][x]))
        assert len(out) == 128 and changed > 8 and (lit - body or kind == "slash"), kind
        if kind == "glow":
            assert all(out[y][x] == img[y][x] for (x, y) in body if img[y][x][3] == 255), kind  # aura stays behind
    tp = build(["teleport"])
    gone = on_character(tp, img, tp["frames"] // 2)
    assert sum(1 for (x, y) in body if gone[y][x] == img[y][x]) < len(body) * 0.2       # dissolved mid-teleport
    # a held spear is not part of the body the auras hug (an upright staff touches the body: callers pass body_mask)
    sc = CH.build(["body:female", "species:elf", "weapon:spear"])
    simg = _mask(CH.frame(sc, "walk", "down", 0, 128))
    sbare = _mask(CH.frame({**sc, "weapon": None}, "walk", "down", 0, 128))
    assert len(body_of(simg) ^ sbare) < len(sbare) * 0.05 and len(simg - body_of(simg)) > 30
    bare = _mask(CH.frame({**ch, "weapon": None}, "walk", "down", 0, 128))
    bm = body_of(_mask(img))
    assert len(on_character(build(["glow"]), img, 1, body_mask=bare)) == 128
    # aimed at any angle: a diagonal beam is unbroken; a bolt flies there and hits
    bm_ = build(["beam"])
    out = on_character(bm_, img, 6, target=(40, 30))
    g = _render(bm_, 6, 128, bm, True, "right", (40, 30), _mask(img))[1]
    for k in range(4, int(g["tlen"]) - 2):
        x, y = g["ox"] + g["dx"] * k, g["oy"] + g["dy"] * k
        assert any(out[int(y) + j][int(x) + i][3] for i in (-1, 0, 1) for j in (-1, 0, 1)), k
    bo = build(["bolt"])
    hit = on_character(bo, img, bo["frames"] - 1, target=(-36, -20))
    assert any(hit[int(g2y)][int(g2x)][3] for g2x, g2y in [(g["cx"] - 36 + i, g["cy"] - 20 + j)
                                                           for i in (-1, 0, 1) for j in (-1, 0, 1)])
    assert frame(bo, 2, target=(1, 1)) != frame(bo, 2)
    # an arc strikes its target, is struck anew every frame, and leaves the caster where launch() says
    ar = build(["arc"])
    hit = on_character(ar, img, 4, target=(40, -20))
    ga = _render(ar, 4, 128, bm, True, "right", (40, -20), _mask(img))[1]
    assert any(hit[int(ga["ty"]) + j][int(ga["tx"]) + i][3] for i in (-1, 0, 1) for j in (-1, 0, 1))
    assert frame(ar, 3) != frame(ar, 4) and frame(ar, 4)[32][3][3] and launch(ar) == (3, 32.0)
    assert launch(build(["bolt"]))[0] > 32 and launch(build(["nova"])) is None
    # a summoned figure steps out of the portal and stays
    fig = CH.frame(CH.build(SUMMON_TAGS), "walk", "left", 0, 128)
    po = build(["portal"])

    def shown(t):                                                     # figure pixels drawn at frame t
        g_ = _render(po, t, 128, bm, True, "right", None, _mask(img), _height(fig))[1]
        return sum(map(len, _summoned(po, progress(po, t), fig, g_, 128)))
    assert shown(1) == 0 and 0 < shown(po["frames"] // 2) < shown(po["frames"] - 1), [shown(t) for t in range(14)]
    assert on_character(po, img, po["frames"] - 1, summon=fig) != on_character(po, img, po["frames"] - 1)
    # status icons stay inside a standalone 64 px frame
    for kind in ("sleep", "stun", "bubbles"):
        assert all(not any(px[3] for px in f[0]) for f in frames(build([kind]))), kind
    print("effect check ok:", len(KINDS), "kinds x", len(colours), "elements, every frame")


if __name__ == "__main__":
    args = sys.argv[1:]
    out = HERE / "out"
    out.mkdir(exist_ok=True)
    if args[:1] == ["check"]:
        check()
    elif args[:1] == ["tags"]:
        sp = build(args[1:])
        print(sp["kind"], sp["element"], sp["frames"], "frames", "loop" if sp["loop"] else "once", sp["report"])
        from PIL import Image
        strip = Image.new("RGBA", (64 * sp["frames"], 64), (40, 40, 52, 255))
        for t, f in enumerate(frames(sp)):
            strip.alpha_composite(_pil(f), (64 * t, 0))
        strip.resize((strip.width * 4, 256), Image.NEAREST).save(out / "effect.png")
        print("written:", out / "effect.png")
    else:
        grid(out / "effects.png")
        char_sheet(out / "effects_on_char.png")
        gif(out / "effects.gif")
        print("written:", *(out / f for f in ("effects.png", "effects_on_char.png", "effects.gif")))
