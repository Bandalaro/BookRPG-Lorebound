"""Weapon generator: words -> weapon spec -> pixels on any LPC animation frame. No weapon sheets needed.

    python spritegen/weapon.py "a curved red-glowing shashka" [more weapons ...]   -> spritegen/out/*.png previews
    python spritegen/weapon.py check                                                self-check

A weapon is a list of simple shapes in its own (u, v) space: u runs from the guard to the tip, v across the blade
(+v = the cutting edge). Each shape has a material (a 6-colour ramp, dark -> light). To draw a frame we take that
frame's hand anchor (anchors.json: position, angle, scale, behind-the-body flag) and sample the shapes straight at
that angle, pixel by pixel: nothing is ever rotated or scaled as a bitmap, so the art stays crisp.
Effects (glow, fire, frost, poison, lightning, shadow, holy, blood, runes, swing trail) are extra pixels computed
from the drawn blade; they animate with the frame number and are deterministic.
"""
from __future__ import annotations

import colorsys
import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "python"))
import anchors as A  # noqa: E402
from rpgtui.art import lpc  # noqa: E402

# ---------------------------------------------------------------- materials

NAMED = {"obsidian": "#3a3350", "jade": "#4fae7a", "crystal": "#9fe3f2", "bone": "#e2d9c0", "ruby": "#c22b3a",
         "sapphire": "#2f5fd0", "emerald": "#2fa85a", "amethyst": "#8a4fc8", "blackiron": "#3c3c46", "rose": "#e58aa5",
         "leather": "#7a4a2a", "red": "#c8322e", "blue": "#3a6fd8", "green": "#3f9a48", "black": "#33303a",
         "white": "#eeeeee", "purple": "#8048c0", "yellow": "#e6c832", "orange": "#e07a28", "pink": "#e878b0",
         "cyan": "#40c8d8", "brown": "#7a5230", "grey": "#8a8a92", "gray": "#8a8a92", "crimson": "#a81830",
         "golden": "gold", "wooden": "wood.oak"}


def ramp(key: str) -> list[tuple[int, int, int]]:
    """A 6-colour ramp, dark -> light: an LPC ramp ("steel", "gold", "wood.oak", "cloth.red") or any "#rrggbb"."""
    key = NAMED.get(key, key)
    if key.startswith("#"):
        r, g, b = (int(key[i:i + 2], 16) / 255 for i in (1, 3, 5))
        h, s, v = colorsys.rgb_to_hsv(r, g, b)
        out = []
        for k, sat in ((0.22, 1.15), (0.45, 1.1), (0.68, 1.0), (0.85, 0.95), (1.0, 0.8), (1.18, 0.35)):
            c = colorsys.hsv_to_rgb(h, min(1.0, s * sat), min(1.0, v * k))
            out.append(tuple(round(x * 255) for x in c))
        return out
    for mat in ((key.split(".")[0],) if "." in key else ()) + ("metal", "wood", "cloth"):
        got = lpc.ramp(mat, key.split(".", 1)[1] if "." in key and key.split(".")[0] == mat else key)
        if got:
            return got
    return ramp("#8a8a92")


# ---------------------------------------------------------------- shapes (weapon space)

def seg(u0, u1, w0, w1, mat, c0=0.0, c1=0.0, fx=False, ol=0, grip=False, saw=False, fuller=False):
    return {"k": "seg", "u0": u0, "u1": u1, "w0": w0, "w1": w1, "c0": c0, "c1": c1, "mat": mat, "fx": fx, "ol": ol,
            "grip": grip, "saw": saw, "fuller": fuller}


def disc(u, v, r, mat, fx=False, ol=0, r0=0.0):
    return {"k": "disc", "u": u, "v": v, "r": r, "r0": r0, "mat": mat, "fx": fx, "ol": ol}


def arc(u, v, r0, r1, a0, a1, mat, fx=False, ol=0):
    """A ring sector around (u, v): radii r0..r1, angles a0..a1 in degrees (0 = toward the tip, 90 = toward the edge)."""
    return {"k": "arc", "u": u, "v": v, "r0": r0, "r1": r1, "a0": a0, "a1": a1, "mat": mat, "fx": fx, "ol": ol}


def line(u0, v0, u1, v1, w, mat, fx=False, ol=0):
    """A straight stroke between any two points (strings, recurved tips), half-width w."""
    return {"k": "line", "u0": u0, "v0": v0, "u1": u1, "v1": v1, "w": w, "mat": mat, "fx": fx, "ol": ol}


def hit(sh: dict, u: float, v: float, thin: float):
    """Shade 0..1 (0 = back / inner, 1 = edge / outer) when (u, v) is inside the shape, else None.
    thin = the smallest half-width that still draws an unbroken line at this frame's scale."""
    k = sh["k"]
    if k == "seg":
        if not sh["u0"] <= u <= sh["u1"]:
            return None
        f = (u - sh["u0"]) / max(1e-6, sh["u1"] - sh["u0"])
        hw = max(sh["w0"] + (sh["w1"] - sh["w0"]) * f, thin)
        if sh["saw"] and int(u) % 2:
            hw *= 0.7
        d = v - (sh["c0"] + (sh["c1"] - sh["c0"]) * f)
        if abs(d) > hw:
            return None
        t = (d + hw) / (2 * hw)
        if thin < 0.3:                                        # drawn big (item view): the fine detail has room
            if sh["grip"]:
                return 0.15 if int(u * 1.7) % 2 else 0.7     # the wrap's bands
            if sh["fx"] and (sh["fuller"] or hw >= 0.9) and abs(d) < 0.16 * hw + 0.08 and f < 0.8:
                return 0.1                                    # the fuller / centre ridge
            if sh["fx"] and d > hw - 0.3:
                return 1.0                                    # the honed edge
        return t
    if k == "line":
        du, dv = sh["u1"] - sh["u0"], sh["v1"] - sh["v0"]
        f = max(0.0, min(1.0, ((u - sh["u0"]) * du + (v - sh["v0"]) * dv) / max(1e-6, du * du + dv * dv)))
        return 0.5 if math.hypot(u - sh["u0"] - f * du, v - sh["v0"] - f * dv) <= max(sh["w"], thin) else None
    du, dv = u - sh["u"], v - sh["v"]
    d = math.hypot(du, dv)
    if k == "disc":
        r = max(sh["r"], thin)
        return (dv + r) / (2 * r) if sh["r0"] <= d <= r else None
    if not sh["r0"] <= d <= max(sh["r1"], sh["r0"] + 2 * thin):
        return None
    ang = math.degrees(math.atan2(dv, du)) % 360
    a0, a1 = sh["a0"] % 360, sh["a1"] % 360
    inside = a0 <= ang <= a1 if a0 <= a1 else (ang >= a0 or ang <= a1)
    return (d - sh["r0"]) / max(1e-6, sh["r1"] - sh["r0"]) if inside else None


# ---------------------------------------------------------------- presets: weapon families as parameters

def sword(length=15.0, w0=1.1, w1=0.8, curve=0.0, tip="point", guard="cross", guard_w=3.0, grip=4.0, pommel="round",
          blade="steel", hilt="brass", wrap="leather", saw=False, fuller=False, edge="double") -> dict:
    """Any sword / sabre / dagger. curve = how far the tip bends back, as a share of the length."""
    tl = min(3.0, length * 0.25)
    shapes = [seg(-grip, 0, 0.75, 0.75, wrap, ol=0, grip=True)]
    if pommel == "round":
        shapes.append(disc(-grip - 0.8, 0, 1.3, hilt))
    elif pommel == "ring":
        shapes.append(disc(-grip - 1.5, 0, 1.9, hilt, r0=0.9))
    elif pommel == "spike":
        shapes.append(seg(-grip - 2.5, -grip, 0.3, 0.9, hilt))
    elif pommel == "hook":                                    # the shashka's beaked pommel: curls toward the edge side
        shapes.append(arc(-grip - 0.2, 1.3, 0.7, 1.9, 150, 300, hilt))
    if guard == "cross":
        shapes.append(seg(-0.6, 0.6, guard_w, guard_w, hilt))
    elif guard == "disc":
        shapes.append(seg(-0.5, 0.5, guard_w * 0.7, guard_w * 0.7, hilt))
    elif guard == "bow":                                      # knuckle-bow: cross + a bar back to the pommel on the edge side
        shapes += [seg(-0.6, 0.6, guard_w * 0.8, guard_w * 0.8, hilt), seg(-grip, 0, 0.4, 0.4, hilt, c0=2.2, c1=2.2)]
    elif guard == "crescent":
        shapes.append(arc(1.0, 0, guard_w - 0.9, guard_w, 100, 260, hilt))
    back = -w1 * 0.9 if edge == "single" else 0.0
    shapes.append(seg(0, length - tl, w0, w1, blade, fx=True, ol=1, saw=saw, fuller=fuller))
    if tip == "point":
        shapes.append(seg(length - tl, length, w1, 0.3, blade, fx=True, ol=1))
    elif tip == "clip":                                       # the back sweeps up to meet the edge
        shapes.append(seg(length - tl, length, w1, 0.3, blade, c0=0, c1=-back + w1 * 0.6, fx=True, ol=1))
    elif tip == "round":
        shapes += [seg(length - tl, length - w1, w1, w1, blade, fx=True, ol=1), disc(length - w1, 0, w1, blade, fx=True, ol=1)]
    else:
        shapes.append(seg(length - tl, length, w1, w1, blade, fx=True, ol=1))
    return {"shapes": shapes, "curve": curve, "length": length, "hold": 0.0, "back": grip + 2.5, "set": "hand"}


def hafted(shaft=20.0, head="axe", size=4.0, hold=6.0, wood="wood.oak", metal="steel", butt=False) -> dict:
    """Shaft weapons: axe, mace, hammer, spear, staff, scythe, halberd, club. hold = shaft length below the hand."""
    top = shaft - hold
    shapes = [seg(-hold, top, 0.7, 0.7, wood, grip=False)]
    if butt:
        shapes.append(disc(-hold, 0, 1.1, metal))
    if head == "axe":
        shapes.append(arc(top - size * 0.5, 0, 0, size, 48, 132, metal, fx=True, ol=1))    # a wedge out of the shaft's middle
    elif head == "double-axe":
        shapes += [arc(top - size * 0.6, 0, 0, size, 40, 140, metal, fx=True, ol=1),
                   arc(top - size * 0.6, 0, 0, size, 220, 320, metal, fx=True, ol=1)]
    elif head == "mace":
        shapes.append(disc(top, 0, size * 0.6, metal, fx=True))
    elif head == "morningstar":
        shapes.append(disc(top, 0, size * 0.55, metal, fx=True))
        shapes += [seg(top - 0.4, top + 0.4, size * 0.95, size * 0.95, metal, fx=True),
                   seg(top - size * 0.95, top + size * 0.95, 0.4, 0.4, metal, fx=True)]
    elif head == "hammer":
        shapes.append(seg(top - size * 0.45, top + size * 0.45, size * 0.9, size * 0.9, metal, fx=True))
    elif head == "spear":
        shapes += [seg(top - 1.5, top, 0.9, 0.9, metal),                              # socket
                   seg(top, top + size * 0.4, 0.5, size * 0.42, metal, fx=True, ol=1, fuller=True),   # leaf blade
                   seg(top + size * 0.4, top + size * 1.6, size * 0.42, 0.25, metal, fx=True, ol=1, fuller=True)]
    elif head == "trident":
        shapes += [seg(top - 1.5, top, 0.9, 0.9, metal), seg(top, top + 1.2, size, size, metal, fx=True, ol=1)]
        shapes += [seg(top + 1.2, top + size * (2.0 if c == 0 else 1.6), 0.45, 0.25, metal, c0=c, c1=c, fx=True, ol=1)
                   for c in (-size * 0.85, 0.0, size * 0.85)]
    elif head == "orb":
        shapes += [arc(top, 0, size * 0.45, size * 0.7, 150, 210, wood), disc(top + size * 0.35, 0, size * 0.5, metal, fx=True)]
    elif head == "crook":
        shapes.append(arc(top, size * 0.6, size * 0.35, size * 0.7, 200, 90, wood))
    elif head == "scythe":
        shapes += [seg(top - 1.5, top + 0.6, 0.95, 0.95, metal),
                   arc(top - size * 1.5, 0.6, size * 1.22, size * 1.62, 352, 84, metal, fx=True, ol=1)]
    elif head == "halberd":
        shapes += [arc(top - size * 0.7, 0, 0, size * 1.15, 50, 130, metal, fx=True, ol=1),
                   seg(top, top + size * 1.2, size * 0.22, 0.25, metal, fx=True, ol=1),
                   seg(top - size * 0.95, top - size * 0.45, 0.5, 0.5, metal, c0=-1.6, c1=-2.6, fx=True, ol=1)]
    elif head == "club":
        shapes += [seg(top - size * 1.5, top, 0.8, size * 0.42, wood, fx=True), disc(top, 0, size * 0.42, wood, fx=True)]
        shapes += [disc(top - k * 1.7, (0.9 if k % 2 else -0.9), 0.5, metal) for k in range(3)]      # studs
    elif head == "crystal":
        shapes += [seg(top - 0.8, top, 1.0, 1.0, "gold"),
                   seg(top, top + size * 0.5, 0.45, size * 0.5, metal, fx=True, ol=1),
                   seg(top + size * 0.5, top + size * 1.3, size * 0.5, 0.25, metal, fx=True, ol=1)]
    return {"shapes": shapes, "curve": 0.0, "length": top + size * 1.6, "hold": hold, "back": hold + 1.5,
            "set": "pole" if hold >= 10 else "hand"}


def bow(height=24.0, belly=5.0, wood="wood.oak", string="bone", recurve=False) -> dict:
    """Any bow. Its own space: u = the way the arrow flies, v = along the bow, origin = the bow's middle.
    The string and the nocked arrow are added per frame in raster() (they move when the bow is drawn)."""
    hh = height / 2
    r = (hh * hh + belly * belly) / (2 * belly)
    th = math.degrees(math.asin(min(1.0, hh / r)))
    front, back = belly / 2, -belly / 2
    shapes = [arc(front - r, 0, r - 0.7, r + 0.7, -th, th, wood, fx=True),
              seg(front - 1.2, front + 1.0, 1.6, 1.6, "leather")]
    if recurve:                                               # the tips flick forward again
        shapes += [line(back, sg * hh, back + 2.4, sg * (hh + 1.6), 0.7, wood, fx=True) for sg in (-1, 1)]
    return {"shapes": shapes, "curve": 0.0, "length": hh + 3, "hold": 0.0, "back": hh + 3, "set": "bow",
            "bow": {"hh": hh, "u": back, "string": string, "wood": wood, "arrow": True}}


def crossbow(wood="wood.oak", metal="steel", string="bone") -> dict:
    shapes = [seg(-7, 6, 0.9, 0.9, wood), seg(-7, -4, 1.5, 1.0, wood),               # stock + butt
              arc(-3, 0, 8.3, 9.7, -42, 42, metal, fx=True, ol=1),                    # the prod
              seg(-1, 7.5, 0.35, 0.35, metal)]                                        # the bolt
    return {"shapes": shapes, "curve": 0.0, "length": 10.0, "hold": 0.0, "back": 10.0, "set": "bow",
            "bow": {"hh": 6.0, "u": 3.7, "string": string, "wood": wood, "arrow": False}}


SHIELDS = {"round": (1.0, 1.0), "buckler": (0.62, 0.62), "kite": (1.0, 1.35), "heater": (1.0, 1.12), "tower": (1.1, 1.5)}


def shield(shape="round", face="wood.oak", rim="steel", emblem="boss") -> dict:
    """Any shield: an outline (SHIELDS = its width and height against LPC's round shield), a face colour, a rim /
    boss material and an emblem (boss | cross | stripe | plain). Drawn into the off-hand's box, see shield_px()."""
    return {"shapes": [], "curve": 0.0, "length": 13.0, "hold": 0.0, "back": 13.0, "set": "off", "shield": shape,
            "face": face, "rim": rim, "emblem": emblem}


def _in_shield(shape: str, nx: float, ny: float) -> bool:
    """Is (nx, ny), each -1..1 across the shield's box, inside the outline?"""
    if shape in ("round", "buckler"):
        return nx * nx + ny * ny <= 1
    if shape == "tower":
        return max(abs(nx), abs(ny)) <= 1 and abs(nx) + abs(ny) <= 1.85
    if shape == "heater":                                     # flat top, sides curving in to a point
        return -1 <= ny <= 1 and abs(nx) <= (1 if ny <= 0 else 1 - ny * ny)
    if ny <= -0.3:                                            # kite: a round top ...
        return nx * nx + ((ny + 0.3) / 0.7) ** 2 <= 1
    return ny <= 1 and abs(nx) <= 1 - (ny + 0.3) / 1.3        # ... running down to a long point


def shield_px(spec: dict, an: dict, size: int) -> tuple[dict, set, set]:
    """raster() for a shield: the outline stretched over the off-hand box of this frame."""
    off = (size - 64) // 2
    sx, sy = SHIELDS[spec["shield"]]
    k = spec.get("scale", 1.0) * an.get("s", 1.0)
    bw, bh = an.get("w", 20) / 2 * k, an.get("h", 24) / 2 * k
    hw, hh = bw * sx, bh * sy
    cx, cy = an["x"] + off, an["y"] + off + (hh - bh) * 0.35  # a taller shield hangs lower on the arm
    face, rim = ramp(spec["face"]), ramp(spec["rim"])
    inside = {(x, y) for y in range(max(0, int(cy - hh) - 1), min(size, int(cy + hh) + 2))
              for x in range(max(0, int(cx - hw) - 1), min(size, int(cx + hw) + 2))
              if _in_shield(spec["shield"], (x + 0.5 - cx) / hw, (y + 0.5 - cy) / hh)}
    out, body, em = {}, set(), spec["emblem"]
    for (x, y) in inside:
        mx, my = x + 0.5 - cx, y + 0.5 - cy
        near = ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1))
        if any(n not in inside for n in near):
            c = rim[3]
        elif em == "boss" and mx * mx + my * my <= (0.24 * min(hw, hh)) ** 2 + 1:
            c = rim[4 if mx + my < 0 else 2]
        elif em == "cross" and (abs(mx) < 1 or abs(my + hh * 0.15) < 1):
            c = rim[4]
        elif em == "stripe" and abs(mx) < max(1.0, hw * 0.22):
            c = rim[4]
        else:
            c = face[max(1, min(5, int(3.4 - 1.6 * mx / hw - 1.2 * my / hh)))]
            body.add((x, y))
        out[(x, y)] = (*c, 255)
        for n in near:
            if n not in inside and 0 <= n[0] < size and 0 <= n[1] < size:
                out.setdefault(n, (*rim[0], 255))
    return out, body, set()


HAFTED = {"axe", "battleaxe", "halberd", "mace", "morningstar", "hammer", "warhammer", "club", "spear", "trident",
          "staff", "crook", "wand", "scythe"}
BOWS = {"bow", "longbow", "shortbow", "crossbow"}
PRESETS = {
    "bow": lambda m: bow(38, 7, **m),
    "longbow": lambda m: bow(46, 8, **m),
    "shortbow": lambda m: bow(28, 5.5, **m),
    "crossbow": lambda m: crossbow(**m),
    "shield": lambda m: shield(**m),
    "buckler": lambda m: shield(**{"shape": "buckler", **m}),
    "shashka": lambda m: sword(16, 1.0, 0.8, curve=0.07, tip="clip", guard="none", grip=4, pommel="hook", edge="single", **m),
    "sabre": lambda m: sword(16, 1.1, 0.9, curve=0.13, tip="clip", guard="bow", grip=4, pommel="round", edge="single", **m),
    "scimitar": lambda m: sword(15, 1.0, 1.7, curve=0.22, tip="clip", guard="cross", guard_w=2.2, grip=4, edge="single", **m),
    "katana": lambda m: sword(17, 0.9, 0.8, curve=0.06, tip="clip", guard="disc", guard_w=2.0, grip=5, pommel="none", edge="single", **m),
    "longsword": lambda m: sword(19, 1.2, 0.9, guard_w=3.6, grip=5, fuller=True, **m),
    "greatsword": lambda m: sword(24, 1.7, 1.3, guard_w=4.5, grip=6, fuller=True, **m),
    "sword": lambda m: sword(15, 1.1, 0.8, **m),
    "rapier": lambda m: sword(19, 0.5, 0.4, guard="crescent", guard_w=2.6, grip=4, **m),
    "dagger": lambda m: sword(7, 1.0, 0.6, guard_w=2.0, grip=3, **m),
    "knife": lambda m: sword(6, 0.9, 0.7, tip="clip", guard="none", grip=3, pommel="none", edge="single", **m),
    "cleaver": lambda m: sword(8, 2.2, 2.4, tip="flat", guard="none", grip=3, pommel="none", edge="single", **m),
    "machete": lambda m: sword(13, 1.2, 1.9, tip="clip", guard="none", grip=4, pommel="none", edge="single", **m),
    "falchion": lambda m: sword(14, 1.2, 2.0, curve=0.08, tip="clip", guard="cross", guard_w=2.6, edge="single", **m),
    "flamberge": lambda m: sword(20, 1.4, 1.1, guard_w=4.0, grip=5, saw=True, **m),
    "axe": lambda m: hafted(15, "axe", 5.5, 4, **m),
    "battleaxe": lambda m: hafted(20, "double-axe", 5.5, 6, **m),
    "halberd": lambda m: hafted(42, "halberd", 5, 16, **m),
    "mace": lambda m: hafted(14, "mace", 4, 4, **m),
    "morningstar": lambda m: hafted(15, "morningstar", 4, 4, **m),
    "hammer": lambda m: hafted(15, "hammer", 3.5, 4, **m),
    "warhammer": lambda m: hafted(22, "hammer", 5, 6, **m),
    "club": lambda m: hafted(15, "club", 5.5, 4, **m),
    "spear": lambda m: hafted(42, "spear", 4, 16, **m),
    "trident": lambda m: hafted(42, "trident", 3.4, 16, **m),
    "staff": lambda m: hafted(38, "orb", 4, 15, **m),
    "crook": lambda m: hafted(38, "crook", 5, 15, **m),
    "wand": lambda m: hafted(10, "crystal", 3.2, 2, **{"metal": "crystal", **m}),
    "scythe": lambda m: hafted(42, "scythe", 6, 16, **m),
}
SYN = {"saber": "sabre", "cutlass": "sabre", "tulwar": "scimitar", "talwar": "scimitar", "shamshir": "scimitar",
       "kilij": "scimitar", "claymore": "greatsword", "zweihander": "greatsword", "broadsword": "longsword",
       "blade": "sword", "estoc": "rapier", "foil": "rapier", "dirk": "dagger", "stiletto": "dagger", "kukri": "machete",
       "hatchet": "axe", "tomahawk": "axe", "greataxe": "battleaxe", "maul": "warhammer", "cudgel": "club",
       "lance": "spear", "pike": "spear", "javelin": "spear", "glaive": "halberd", "naginata": "halberd",
       "rod": "staff", "sceptre": "wand", "scepter": "wand", "sickle": "scythe", "wakizashi": "katana",
       "tachi": "katana", "nodachi": "katana", "flail": "morningstar", "targe": "shield", "arbalest": "crossbow",
       "warbow": "longbow"}
METALS = ("steel", "iron", "silver", "gold", "golden", "bronze", "copper", "brass", "ceramic", "obsidian", "jade",
          "crystal", "bone", "blackiron", "ruby", "sapphire", "emerald", "amethyst")
FX_WORDS = {"fire": ("fire", "flaming", "burning", "flame", "blazing", "infernal"), "frost": ("frost", "ice", "frozen", "icy", "freezing"),
            "poison": ("poison", "poisoned", "venom", "venomous", "toxic"), "lightning": ("lightning", "thunder", "storm", "shock", "electric"),
            "shadow": ("shadow", "dark", "cursed", "void", "unholy"), "holy": ("holy", "sacred", "blessed", "radiant", "divine"),
            "blood": ("bloody", "blood", "bloodied", "gory"), "runes": ("runed", "runic", "rune", "enchanted", "inscribed")}
FX_COLOR = {"fire": "#ff8a1e", "frost": "#9fe8ff", "poison": "#6fdc3c", "lightning": "#fff27a", "shadow": "#5a2a8a",
            "holy": "#ffe89a", "blood": "#b01020", "runes": "#58d8ff"}


def parse(text: str) -> dict:
    """Words -> a weapon spec + a report of what each word did and which words did nothing."""
    words = re.findall(r"[a-z]+", text.lower())
    used, kind = set(), None
    for w in words:
        k = _kind(w)
        if k:
            kind, _ = k, used.add(w)
    kind = kind or "sword"
    colors = [w for w in words if w in NAMED or w in METALS]
    mats, glow_color = {}, None
    for i, w in enumerate(words):
        if w in ("glowing", "glow", "shining", "luminous") and (i and words[i - 1] in NAMED):
            glow_color, _ = NAMED[words[i - 1]], used.update((w, words[i - 1]))
        elif w in ("glowing", "glow", "shining", "luminous"):
            glow_color = glow_color or "#ffffff"
            used.add(w)
    for w in colors:
        if w in used:
            continue
        used.add(w)
        nxt = words[words.index(w) + 1] if words.index(w) + 1 < len(words) else ""
        slot = {"hilt": "hilt", "guard": "hilt", "pommel": "hilt", "grip": "wrap", "handle": "wood", "shaft": "wood",
                "haft": "wood", "rim": "rim", "trim": "rim", "boss": "rim", "string": "string"}.get(nxt)
        if slot:
            used.add(nxt)
        mats[slot or "main"] = w
    m = {}
    if kind in ("shield", "buckler"):
        m = {k: mats[s] for k, s in (("face", "main"), ("rim", "rim")) if s in mats}
        for w in words:
            if w in SHIELDS and kind == "shield":
                m["shape"], _ = w, used.add(w)
            if w in ("cross", "stripe", "striped", "plain", "boss", "bossed"):
                m["emblem"], _ = w.replace("striped", "stripe").replace("bossed", "boss"), used.add(w)
    elif kind in BOWS:
        m = {k: mats[s] for k, s in (("wood", "main"), ("string", "string")) if s in mats}
        if kind != "crossbow" and {"recurve", "recurved"} & set(words):
            m["recurve"], _ = True, used.update({"recurve", "recurved"} & set(words))
    elif kind in HAFTED:
        m = {k: mats[s] for k, s in (("metal", "main"), ("wood", "wood")) if s in mats}
    else:
        m = {k: mats[s] for k, s in (("blade", "main"), ("hilt", "hilt"), ("wrap", "wrap")) if s in mats}
    spec = PRESETS[kind](m)
    spec["kind"] = kind
    # shape words: applied on top of the preset
    scale = 1.0
    for w, f in (("long", 1.25), ("great", 1.35), ("huge", 1.5), ("giant", 1.6), ("massive", 1.5), ("short", 0.75),
                 ("small", 0.75), ("tiny", 0.6)):
        if w in words:
            scale *= f
            used.add(w)
    spec["scale"] = scale
    blade = [s for s in spec["shapes"] if s["fx"] and s["k"] == "seg"]
    if words and {"broad", "wide", "thick", "heavy"} & set(words):
        for s in blade:
            s["w0"], s["w1"] = s["w0"] * 1.5, s["w1"] * 1.5
        used.update({"broad", "wide", "thick", "heavy"} & set(words))
    if {"thin", "slender", "narrow"} & set(words):
        for s in blade:
            s["w0"], s["w1"] = s["w0"] * 0.6, s["w1"] * 0.6
        used.update({"thin", "slender", "narrow"} & set(words))
    if "curved" in words:
        spec["curve"] = max(spec["curve"] * 1.8, 0.14)
        used.add("curved")
    if "straight" in words:
        spec["curve"] = 0.0
        used.add("straight")
    if {"jagged", "serrated", "toothed"} & set(words):
        for s in blade:
            s["saw"] = True
        used.update({"jagged", "serrated", "toothed"} & set(words))
    fx = []
    for name, ws in FX_WORDS.items():
        if set(ws) & set(words):
            fx.append({"type": name, "color": FX_COLOR[name]})
            used.update(set(ws) & set(words))
    if glow_color:
        fx.append({"type": "glow", "color": glow_color})
    spec["fx"] = fx
    stop = {"a", "an", "the", "with", "of", "and", "weapon", "wielding", "holding", "her", "his", "its", "that", "is"}
    spec["report"] = {"kind": kind, "understood": sorted(used), "ignored": [w for w in words if w not in used and w not in stop]}
    return spec


def _kind(w: str) -> str | None:
    """The weapon family a word names (plurals and other names included), else None."""
    for cand in (w, w[:-1] if w.endswith("s") else w, w[:-2] if w.endswith("es") else w):
        k = SYN.get(cand, cand)
        if k in PRESETS:
            return k
    return None


def loadout(text: str) -> tuple[dict | None, dict | None, list[str]]:
    """Words for everything a character holds -> (main hand, off hand, notes). "a sabre and a kite shield",
    "two flaming daggers", "longbow", "sword, dagger". A shield always goes on the off arm; a two-handed weapon
    (a long shaft, a bow) leaves nothing in the off hand."""
    low = text.lower()
    twin = re.search(r"\b(two|dual|twin|paired|pair of|a pair of)\b", low)
    parts: list[str] = []
    for p in re.split(r"\band\b|,|\+|&", re.sub(r"\b(two|dual|twin|paired|a pair of|pair of)\b", " ", low)):
        if any(_kind(w) for w in re.findall(r"[a-z]+", p)) or not parts:
            parts.append(p)
        else:
            parts[-1] += " " + p                                # "... and a golden hilt" belongs to the weapon before it
    specs = [parse(p) for p in parts]
    if twin and len(specs) == 1:
        specs.append(parse(parts[0]))
    shields = [s for s in specs if "shield" in s]
    held = [s for s in specs if "shield" not in s]
    main = held[0] if held else None
    off = shields[0] if shields else (held[1] if len(held) > 1 else None)
    notes = []
    if main and off and main["set"] in ("pole", "bow"):
        notes.append(f"{main['kind']} needs both hands: {off['kind']} left out")
        off = None
    if len(specs) > 2 or len(shields) > 1:
        notes.append("only two hands: the rest left out")
    return main, off, notes


# ---------------------------------------------------------------- drawing one frame

def _hash(*xs: int) -> int:
    h = 2166136261
    for x in xs:
        h = ((h ^ (x & 0xFFFFFFFF)) * 16777619) & 0xFFFFFFFF
    return h


def _rgb(hexs: str) -> tuple[int, int, int]:
    return tuple(int(hexs[i:i + 2], 16) for i in (1, 3, 5))


def raster(spec: dict, an: dict, size: int = 64, front_hand: bool = True) -> tuple[dict, set, set]:
    """(pixels, blade, grip): {(x, y): (r, g, b, a)} of the weapon at this anchor on a size x size canvas (the 64 px
    body centred); the positions that belong to the blade / head (where effects attach); the grip's positions
    (frame() hides those under the fist)."""
    if "shield" in spec:
        return shield_px(spec, an, size)
    shapes = spec["shapes"]
    if "bow" in spec:                                         # the string, drawn back by this frame's pull, + the arrow
        b = spec["bow"]
        nock = b["u"] - an.get("pull", 0.0) * b["hh"] / 12
        shapes = shapes + [line(b["u"], sg * b["hh"], nock, 0, 0.3, b["string"]) for sg in (-1, 1)]
        if b["arrow"] and an.get("arrow"):
            tip = nock + b["hh"] * 1.5
            shapes += [seg(nock, tip, 0.4, 0.4, b["wood"]), seg(tip, tip + 2.5, 1.1, 0.2, "steel", ol=1)]
    off = (size - 64) // 2
    s = an["s"] * spec.get("scale", 1.0)
    a = math.radians(an["a"])
    ca, sa = math.cos(a), math.sin(a)
    flip = -1.0 if ca < -1e-6 else 1.0                      # keep the edge on the lower side whichever way it points
    hold = spec.get("hold", 0.0)
    reach = (spec["length"] + spec.get("back", hold) + 4) * s + 4
    gx, gy = an["x"] + off, an["y"] + off
    if an.get("o") == "butt":                               # a shaft anchored at its butt end: the origin is `hold` up it
        gx, gy = gx + ca * hold * s, gy + sa * hold * s
    thin = 0.72 / s
    ramps = {}
    fill, blade, grip = {}, set(), set()
    for py in range(max(0, int(gy - reach)), min(size, int(gy + reach) + 1)):
        for px in range(max(0, int(gx - reach)), min(size, int(gx + reach) + 1)):
            dx, dy = px + 0.5 - gx, py + 0.5 - gy
            u = (dx * ca + dy * sa) / s
            v = flip * (-dx * sa + dy * ca) / s
            if u > 0 and spec["curve"]:
                v += spec["curve"] * u * u / spec["length"] * 2
            got = None
            for sh in shapes:
                t = hit(sh, u, v, thin)
                if t is not None:
                    got = (sh, t)
            if got is None:
                continue
            sh, t = got
            if sh.get("grip"):
                grip.add((px, py))
            r = ramps.setdefault(sh["mat"], ramp(sh["mat"]))
            fill[(px, py)] = (r[min(5, 2 + int(t * 3.999))], r[sh["ol"]])
            if sh["fx"]:
                blade.add((px, py))
    out = {}
    for (x, y), (c, ol) in fill.items():
        out[(x, y)] = (*c, 255)
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if (nx, ny) not in fill and 0 <= nx < size and 0 <= ny < size:
                out.setdefault((nx, ny), (*ol, 255))
    return out, blade, grip


def effects(spec: dict, px: dict, blade: set, size: int, t: int, an: dict, prev: dict | None) -> tuple[dict, dict]:
    """(under, over): effect pixels drawn below and above the weapon. t = frame number (animation)."""
    under, over = {}, {}
    if not blade:
        return under, over
    bl = sorted(blade)

    def put(d, x, y, c, a=255):
        if 0 <= x < size and 0 <= y < size:
            d[(x, y)] = (*c, a)

    for fx in spec.get("fx", []):
        col = _rgb(fx["color"])
        kind = fx["type"]
        if kind in ("glow", "holy", "shadow", "frost", "fire", "lightning", "poison", "runes"):
            rad = 2 if kind in ("glow", "holy", "shadow") else 1
            pulse = t % 2
            for (x, y) in bl:
                for dy in range(-rad, rad + 1):
                    for dx in range(-rad, rad + 1):
                        d = abs(dx) + abs(dy)
                        if 0 < d <= rad + pulse and (x + dx, y + dy) not in px:
                            alpha = (150, 90, 45)[min(2, d - 1)]
                            if under.get((x + dx, y + dy), (0, 0, 0, 0))[3] < alpha:
                                put(under, x + dx, y + dy, col, alpha)
        if kind == "fire":
            hot = ((255, 240, 150), (255, 170, 40), (226, 88, 20), (150, 40, 20))
            for k in range(max(10, len(bl) // 2)):
                x, y = bl[_hash(k, t, 11) % len(bl)]
                rise = _hash(k, t, 12) % 7
                fx_x = x + (_hash(k, t, 13) % 3) - 1
                put(over, fx_x, y - rise, hot[min(3, rise // 2)], 255 if rise < 4 else 170)
                if rise < 3:                                  # a flame's hot core is two pixels tall
                    put(over, fx_x, y - rise - 1, hot[min(3, rise // 2 + 1)])
        elif kind == "frost":
            for k in range(max(5, len(bl) // 4)):
                x, y = bl[_hash(k, t // 2, 21) % len(bl)]
                put(over, x, y, (255, 255, 255))
                if _hash(k, 22) % 2:
                    put(over, x, y + 1 + _hash(k, 23) % 2, (190, 235, 255), 220)       # icicle
        elif kind == "poison":
            for k in range(max(3, len(bl) // 7)):
                x, y = bl[_hash(k, 31) % len(bl)]
                fall = (t + _hash(k, 32)) % 5
                put(over, x, y + 1 + fall, (111, 220, 60), 255 - fall * 40)
        elif kind == "lightning":
            x, y = bl[_hash(t, 41) % len(bl)]
            for k in range(6):
                put(over, x, y, (255, 255, 255) if k % 2 == 0 else (255, 242, 122))
                x += (_hash(k, t, 42) % 3) - 1
                y += (_hash(k, t, 43) % 3) - 1
        elif kind == "shadow":
            for k in range(max(4, len(bl) // 5)):
                x, y = bl[_hash(k, t, 51) % len(bl)]
                rise = 1 + _hash(k, t, 52) % 4
                put(over, x + (_hash(k, t, 53) % 3) - 1, y - rise, (40, 16, 64), 230 - rise * 35)
        elif kind == "holy":
            x, y = max(bl, key=lambda p: (p[0] - an["x"]) ** 2 + (p[1] - an["y"]) ** 2)   # sparkle at the far end
            arm = 1 + t % 2
            for k in range(-arm, arm + 1):
                put(over, x + k, y, (255, 255, 235))
                put(over, x, y + k, (255, 255, 235))
        elif kind == "blood":
            for k in range(max(4, len(bl) // 4)):
                x, y = bl[_hash(k, 61) % len(bl)]
                put(over, x, y, (176, 16, 32) if _hash(k, 62) % 3 else (112, 8, 24))
            x, y = bl[_hash(7, 63) % len(bl)]
            put(over, x, y + 1 + t % 3, (176, 16, 32))
        elif kind == "runes":
            for i, (x, y) in enumerate(bl):
                if _hash(x // 2, y // 2, 71) % 5 == 0 and (i + t) % 3:
                    put(over, x, y, col)
    # swing trail: the blade's outer half, swept from the previous frame to this one
    if prev is not None:
        da = (an["a"] - prev["a"] + 180) % 360 - 180
        if abs(da) > 18:
            # a crescent around the hand: wide next to the blade, tapering to a point where the swing began
            tc = _rgb(spec["fx"][0]["color"]) if spec.get("fx") else (236, 232, 220)
            off = (size - 64) // 2
            gx, gy = an["x"] + off, an["y"] + off
            ln = spec["length"] * an["s"] * spec.get("scale", 1.0)
            sweep = min(abs(da), 100.0)
            sign = 1.0 if da > 0 else -1.0
            for y in range(max(0, int(gy - ln) - 1), min(size, int(gy + ln) + 2)):
                for x in range(max(0, int(gx - ln) - 1), min(size, int(gx + ln) + 2)):
                    dx, dy = x + 0.5 - gx, y + 0.5 - gy
                    r = math.hypot(dx, dy)
                    back = ((an["a"] - math.degrees(math.atan2(dy, dx))) * sign) % 360   # degrees behind the blade
                    if not 1.0 < back < sweep or (x, y) in px:
                        continue
                    f = 1 - back / sweep                                               # 1 at the blade, 0 at the tail
                    if ln * (1 - 0.42 * f) <= r <= ln:
                        put(under, x, y, tc, (70, 120, 170, 215)[min(3, int(f * 4))])
    return under, over


def anchor(row: str, direction: str, col: int, grip: str = "hand") -> tuple[dict | None, dict | None]:
    """(this frame's anchor, the previous frame's) from anchors.json for a grip ("hand" | "pole"; a shaft falls back
    to the one-handed data on rows it has none for); None when no grip has the row."""
    sets = _anchors()["sets"]
    rows = sets.get(grip, {}).get(row)
    if not rows and grip in ("hand", "pole"):
        rows = sets["hand"].get(row) or sets["pole"].get(row)
    if not rows and grip == "off" and row in ("backslash", "halfslash"):   # the shield arm does what it does in a slash
        rows, col = sets["off"]["slash"], min(col, 5)
    if not rows and grip in ("off", "bow"):                 # no template for this row: the arm's rest pose
        rows, col = sets[grip]["walk"], 0
    if not rows:
        return None, None
    ln = rows[0] if len(rows) == 1 else rows[lpc.DIRS.index(direction)]
    cur = ln[col] if col < len(ln) else None
    if cur and grip == "bow" and row == "shoot":            # ponytail: one fixed draw curve; measure the string per frame if it must match
        cur = {**cur, "pull": (0, 0, 0, 1, 3, 5, 6, 6, 6, 0, 0, 0, 0)[min(col, 12)], "arrow": 2 <= col <= 8}
    return cur, (ln[col - 1] if col > 0 and row in ("slash", "backslash", "halfslash") else None)


UPRIGHT = {"staff", "crook"}                                  # carried upright like a walking stick, not levelled
CARRY = {"walk", "idle", "combat_idle"}
GROUND = 60.0                                                 # the feet's row in the 64 px body frame


def held(spec: dict, row: str, direction: str, col: int) -> tuple[dict | None, dict | None]:
    """anchor() for the main hand's weapon. A staff or crook is carried upright while walking / standing (the templates
    are a levelled spear and a sword): in the swinging (sword) hand, shaft straight up, the butt on the ground."""
    an, prev = anchor(row, direction, col, spec.get("set", "hand"))
    if an and spec.get("kind") in UPRIGHT and row in CARRY:
        ref = anchor("walk", direction, col if row == "walk" else 0, "hand")[0] or an   # the sword hand: no shaft
        x = ref["x"]
        an = {**an, "x": x, "y": GROUND, "a": 270.0, "o": "butt", "b": ref["b"]}
    return an, prev


def off_anchor(spec: dict, row: str, direction: str, col: int) -> dict | None:
    """Where the off hand holds `spec`: a shield fills the measured shield box; a weapon sits at that box's middle
    at the main hand's rest angle (mirrored when the character faces us or away), since LPC drew no off-hand weapons."""
    box, _ = anchor(row, direction, col, "off")
    if box is None or "shield" in spec:
        return box
    rest, _ = anchor("walk", direction, 0, "hand")
    a = rest["a"] if direction in ("left", "right") else (180 - rest["a"]) % 360
    return {"x": box["x"], "y": box["y"] + 3, "a": a, "s": rest["s"], "b": box["b"], "r": 1}


_CACHE: dict = {}


def _anchors() -> dict:
    if "a" not in _CACHE:
        _CACHE["a"] = A.load()
    return _CACHE["a"]


def frame(body: dict, spec: dict | None, row: str = "walk", direction: str = "down", col: int = 0, size: int = 128,
          off: dict | None = None) -> list:
    """A composed character frame holding the generated weapon (and `off` in the other hand: a shield or a second
    weapon). body = an LPC spec WITHOUT a weapon part."""
    base = lpc.frame(body, row, direction, col, size)
    behind, front = [], []
    held_ = [(spec, *held(spec, row, direction, col))] if spec else []
    if off:
        held_.insert(0, (off, off_anchor(off, row, direction, col), None))
    for sp, an, prev in held_:
        if an is None:
            continue
        px, blade, grip = raster(sp, an, size)
        if not an["b"]:                                     # held in front: the fist (body layer) covers the grip
            for (x, y) in grip:
                if base[y][x][3]:
                    px.pop((x, y), None)
        under, over = effects(sp, px, blade, size, col, an, prev)
        (behind if an["b"] else front).extend([under, px] if an["b"] else [px])
        behind[:0] = [] if an["b"] else [under]
        front.append(over)
    out = [[(0, 0, 0, 0)] * size for _ in range(size)]
    for d in behind + [None] + front:
        g = base
        if d is not None:
            g = [[(0, 0, 0, 0)] * size for _ in range(size)]
            for (x, y), c in d.items():
                g[y][x] = c
        lpc.over(out, g)
    return out


# ---------------------------------------------------------------- previews

def sheet(body: dict, spec: dict, path: Path, rows=(("walk", 9), ("slash", 6)), size: int = 128, zoom: int = 3) -> None:
    from PIL import Image
    cols = max(n for _, n in rows)
    im = Image.new("RGBA", (cols * size * zoom, len(rows) * 4 * size * zoom), (52, 52, 62, 255))
    for ri, (row, n) in enumerate(rows):
        for di, d in enumerate(lpc.DIRS):
            for c in range(n):
                f = Image.new("RGBA", (size, size))
                f.putdata([p for line in frame(body, spec, row, d, c, size) for p in line])
                im.alpha_composite(f.resize((size * zoom, size * zoom), Image.NEAREST), (c * size * zoom, (ri * 4 + di) * size * zoom))
    im.save(path)


def lineup(texts: list[str], path: Path, body: dict, zoom: int = 4, size: int = 128) -> None:
    """One row per loadout: front, side, back, then its attack (slash + thrust, or the bow being drawn)."""
    from PIL import Image
    melee = (("walk", "down", 0), ("walk", "right", 0), ("walk", "up", 0), ("slash", "right", 3), ("slash", "right", 5),
             ("thrust", "right", 5), ("thrust", "up", 5))
    archer = (("walk", "down", 0), ("walk", "right", 0), ("walk", "up", 0), ("shoot", "right", 4), ("shoot", "right", 7),
              ("shoot", "right", 9), ("shoot", "down", 7))
    im = Image.new("RGBA", (len(melee) * size * zoom, len(texts) * size * zoom), (52, 52, 62, 255))
    for ti, text in enumerate(texts):
        spec, off, _ = loadout(text)
        for si, (row, d, c) in enumerate(archer if spec and spec["set"] == "bow" else melee):
            f = Image.new("RGBA", (size, size))
            f.putdata([p for line in frame(body, spec, row, d, c, size, off) for p in line])
            im.alpha_composite(f.resize((size * zoom, size * zoom), Image.NEAREST), (si * size * zoom, ti * size * zoom))
    im.save(path)


def icon(spec: dict, scale: float = 1.0, t: int = 0):
    """The weapon alone, pointing up and to the right, drawn natively at `scale` (1 = the size it has in a hand;
    4 = an item view where the pommel, guard, wrap, fuller and edge are all readable). A PIL image, tightly sized."""
    from PIL import Image
    back, fwd = spec.get("back", 6.0) * spec.get("scale", 1.0), spec["length"] * spec.get("scale", 1.0)
    cell = int((back + fwd) * scale * 0.72) + int(10 * scale) + 8
    mid = (fwd - back) / 2 * scale * 0.7071
    off = (cell - 64) // 2
    an = {"x": cell / 2 - mid - off, "y": cell / 2 + mid - off, "a": 315.0, "s": scale, "b": True, "w": 20, "h": 24}
    px, blade, _ = raster(spec, an, cell)
    under, over = effects(spec, px, blade, cell, t, an, None)
    im = Image.new("RGBA", (cell, cell))
    for d in (under, px, over):
        g = Image.new("RGBA", (cell, cell))
        for (x, y), c in d.items():
            g.putpixel((x, y), c)
        im.alpha_composite(g)
    return im


def catalogue(texts: list[str], path: Path, scale: float = 1.0, zoom: int = 6, per_row: int = 7) -> None:
    """Each weapon alone with its words underneath. scale 1 + zoom 6 = in-hand pixels enlarged; scale 4 + zoom 2 =
    the detailed item view."""
    from PIL import Image, ImageDraw
    icons = [icon(parse(t), scale) for t in texts]
    cell = max(i.width for i in icons) * zoom
    rows = (len(texts) + per_row - 1) // per_row
    im = Image.new("RGBA", (per_row * cell, rows * (cell + 14)), (52, 52, 62, 255))
    dr = ImageDraw.Draw(im)
    for i, (text, ic) in enumerate(zip(texts, icons)):
        big = ic.resize((ic.width * zoom, ic.height * zoom), Image.NEAREST)
        ox, oy = (i % per_row) * cell, (i // per_row) * (cell + 14)
        im.alpha_composite(big, (ox + (cell - big.width) // 2, oy + (cell - big.height) // 2))
        dr.text((ox + 4, oy + cell), text, fill=(230, 230, 230, 255))
    im.save(path)


def verify() -> None:
    """How well do the anchors put a weapon where LPC's artists drew theirs? For every template frame, draw a plain
    stand-in of the template weapon at its anchor and measure the mean distance (px) between the two pixel sets."""
    stand = {"hand": {None: "sword", "thrust": "dagger"}, "pole": {None: "spear", "spellcast": "staff"},
             "bow": {None: "bow"}, "off": {None: "shield"}}
    print("set   row          frames  mean px  worst px  frames over 3 px")
    for src in A.SOURCES:
        name, row, one = src["set"], src["row"], src["one"]
        spec = parse(stand[name].get(row, stand[name][None]))
        ref = _anchors()["ref"].get(name, {}).get(row, 0)
        if row != "spellcast" and name == "pole":             # compare like with like: a shaft as long as the template's
            spec = hafted(ref, "none", 0, 0) if src["shaft"] else hafted(ref - 4, "spear", 2.5, 0)   # shaft sources: the bare shaft
        if name == "bow":
            spec = bow(ref, ref * 0.2)
        errs = []
        dirs = (0,) if one else range(4)
        cols = len(_anchors()["sets"][name][row][0])
        for d in dirs:
            for c in range(cols):
                want = {(x, y) for x, y, m, _ in A.pixels(src, d, c) if not (src["shaft"] and m)}
                an = anchor(row, lpc.DIRS[d], c, name)[0]
                if not want or an is None or an.get("r"):
                    continue
                got = {(x - 64, y - 64) for (x, y) in raster(spec, an, 192)[0]}
                if not got:
                    errs.append(9.0)
                    continue
                near = lambda a, b: sum(min(math.hypot(p[0] - q[0], p[1] - q[1]) for q in b) for p in a) / len(a)   # noqa: E731
                errs.append((near(want, got) + near(got, want)) / 2)
        if errs:
            print(f"{name:5} {row:12} {len(errs):6}  {sum(errs) / len(errs):7.2f}  {max(errs):8.2f}  {sum(e > 3 for e in errs):6}")


HAG = {"body_type": "female", "parts": [
    {"item": "body", "color": "light"}, {"item": "heads_human_female_elderly"}, {"item": "head_ears_elven"},
    {"item": "head_wrinkles"}, {"item": "head_nose_elderly"}, {"item": "facial_eyepatch_left", "variant": "black"},
    {"item": "hair_long_messy", "color": "red"}, {"item": "torso_clothes_robe", "variant": "dark gray"},
    {"item": "cape_tattered", "color": "brown"}]}
BODY = {"body_type": "male", "parts": [{"item": "body", "color": "light"}, {"item": "heads_human_male"},
                                        {"item": "legs_pants", "color": "brown"},
                                        {"item": "torso_clothes_longsleeve", "color": "blue"}]}


def check() -> None:
    assert len(ramp("steel")) == 6 and len(ramp("#c8322e")) == 6 and ramp("red")[0][0] < ramp("red")[4][0]
    s = parse("a long curved red-glowing jagged shashka with a golden hilt")
    assert s["kind"] == "shashka" and s["scale"] > 1 and s["fx"][-1]["type"] == "glow" and not s["report"]["ignored"], s["report"]
    assert parse("flaming battleaxe")["fx"][0]["type"] == "fire" and parse("tulwar")["kind"] == "scimitar"
    assert parse("a weird zzz sword")["report"]["ignored"] == ["weird", "zzz"]
    an = {"x": 40.0, "y": 44.0, "a": 0.0, "s": 1.0, "b": False}
    px, blade, grip = raster(parse("shashka"), an, 128)
    assert grip and not grip & blade
    xs = [x for x, _ in px]
    assert blade and max(xs) - min(xs) >= 14, (min(xs), max(xs))          # a 16 px blade pointing right
    px2, *_ = raster(parse("shashka"), {**an, "a": 90.0}, 128)
    ys = [y for _, y in px2]
    assert max(ys) - min(ys) >= 14 and abs(len(px2) - len(px)) < len(px) * 0.35    # same weapon at any angle
    assert all(len(c) == 4 for c in px.values())
    assert parse("spear")["set"] == "pole" and parse("axe")["set"] == "hand" and anchor("thrust", "right", 2)[0]
    big = icon(parse("shashka"), 4)
    assert big.width > 60 and len({p for p in big.get_flattened_data() if p[3]}) > len({c for c in px.values()})   # more shades when big
    main, off, notes = loadout("a curved sabre with a golden hilt and a red kite shield with a cross")
    assert main["kind"] == "sabre" and off["shield"] == "kite" and off["emblem"] == "cross" and not notes, (main["report"], off)
    main, off, _ = loadout("two flaming daggers")
    assert main["kind"] == off["kind"] == "dagger" and off["fx"][0]["type"] == "fire"
    main, off, notes = loadout("a longbow and a shield")
    assert main["set"] == "bow" and off is None and notes
    box = {"x": 20.0, "y": 42.0, "w": 20, "h": 24, "a": 0.0, "s": 1.0, "b": False}
    sizes = {k: len(raster(shield(k), box, 128)[0]) for k in SHIELDS}
    assert sizes["buckler"] < sizes["round"] < sizes["tower"] and all(sizes.values()), sizes
    rest = raster(parse("bow"), {**an, "pull": 0}, 128)[0]
    drawn = raster(parse("bow"), {**an, "pull": 6, "arrow": True}, 128)[0]
    assert min(x for x, _ in drawn) < min(x for x, _ in rest) and max(x for x, _ in drawn) > max(x for x, _ in rest)
    assert off_anchor(parse("dagger"), "slash", "down", 2) and anchor("idle", "down", 0, "off")[0]
    f = frame(BODY, parse("sword"), "walk", "down", 0, 128, parse("shield"))
    assert sum(1 for r in f for p in r if p[3]) > sum(1 for r in frame(BODY, parse("sword")) for p in r if p[3])
    print("weapon check ok")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["check"]:
        check()
    elif args[:1] == ["verify"]:
        verify()
    else:
        out = HERE / "out"
        out.mkdir(exist_ok=True)
        hag = args[:1] == ["hag"]
        texts = args[1:] if hag else args
        texts = texts or ["shashka"]
        body = HAG if hag else BODY
        for t in texts:
            main, off, notes = loadout(t)
            print(t, "->", *(s["report"] for s in (main, off) if s), *notes)
        lineup(texts, out / "lineup.png", body)
        sheet(body, loadout(texts[0])[0] or parse(texts[0]), out / "sheet.png")
        kinds = sorted(PRESETS) + ["kite shield", "heater shield with a cross", "tower shield", "recurve bow"]
        catalogue(kinds, out / "catalogue.png")
        catalogue(kinds, out / "items.png", scale=4, zoom=2)
        catalogue(texts, out / "items_asked.png", scale=5, zoom=2, per_row=4)
        print("written:", *(out / f for f in ("lineup.png", "sheet.png", "catalogue.png", "items.png", "items_asked.png")))
