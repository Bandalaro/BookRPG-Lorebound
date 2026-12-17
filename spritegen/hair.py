"""Hair generator: tags -> hair, beards and mustaches drawn in code on any LPC head frame. No hair sheets needed.

    python spritegen/hair.py                  -> spritegen/out/hair.png preview (every style, colours, a walk strip)
    python spritegen/hair.py check            self-check

Tags (unknown ones come back in parse()["ignored"]):
  hair:<style>[:<colour>]       STYLES below (+ ALIAS: LPC names such as plain, long_straight, spiked)
  beard:<style>[:<colour>]      BEARDS; colour defaults to the hair colour
  mustache:<style>[:<colour>]   MUSTACHES
<colour> = an LPC hair key (dark_brown, platinum ...), a colour word (red, jade, grey, white ...) or #rrggbb.

Head following. LPC copies the same four head drawings (up / left / down / right, walk frame 0) into every frame of
every animation, only moved (walk bob, hurt fall, slash lean, a turned head in backslash, the back of the head while
climbing). So per frame we find which of the four drawings it is and where: compare the frame's head layer with each
direction's walk-0 head at small offsets, pixel colour for pixel colour, best match wins. The skull is measured once on
those four drawings (top, chin, per-row width, brow row = 2 above the first eye pixel, eye bottom, ear, nape). Hair is
drawn there in a style's parameters (cap, volume, hang length, tails, knots, texture) and moved by the match offset,
so it rides every bob and turn exactly. Long hair and tails also swing with the walk / run phase.
Pixels are computed one by one from a colour ramp (outline, shade, strands, highlight band): no resampling, no blur,
same input -> same output.
"""
from __future__ import annotations

import functools
import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "python"))
import face as F  # noqa: E402
import weapon as W  # noqa: E402
from rpgtui.art import lpc  # noqa: E402

HAIR_Z, BEARD_Z, MUSTACHE_Z, BACK_Z = 120, 110, 111, 9      # BACK_Z: under the body (10), long hair behind the back
SWING = {"walk", "run"}                                   # rows whose hanging hair sways with the stride

# style -> params. fr: fringe rows above the brow (low = bangs); vol: puff outward; hang: rows below the brow;
# tex: strand | curl | spike | dread | wave | stubble; sides: shaved -> stubble on the sides; crown: strip | recede;
# tail: pony | high | twin | pig | braid; knot: bun | top; top: extra height on the crown; jag: ragged ends.
S = lambda **k: {"fr": 2, "vol": 1, "hang": 0, "tex": "strand", "sides": "", "crown": "", "tail": "", "knot": "",  # noqa
                 "top": 0, "jag": 0, "part": 0, **k}
STYLES = {
    "buzz": S(fr=3, vol=0, tex="stubble"), "short": S(fr=3), "messy": S(fr=2, vol=2, jag=2), "spiky": S(fr=2, top=4, tex="spike"),
    "mohawk": S(fr=4, vol=0, crown="strip", top=5, tex="spike"), "bob": S(fr=1, hang=7, vol=1),
    "long": S(fr=2, hang=17, part=1), "long_messy": S(fr=1, vol=2, hang=16, jag=2), "ponytail": S(fr=3, tail="pony"),
    "braid": S(fr=3, tail="braid"), "twin_tails": S(fr=1, tail="twin"), "bun": S(fr=3, knot="bun"),
    "topknot": S(fr=3, knot="top"), "afro": S(fr=3, vol=4, tex="curl"), "curly": S(fr=2, vol=2, hang=6, tex="curl"),
    "wavy": S(fr=2, vol=1, hang=13, tex="wave"), "dreadlocks": S(fr=3, vol=1, hang=13, tex="dread"),
    "shaved_sides": S(fr=3, sides="shaved", vol=0), "undercut": S(fr=1, sides="shaved", top=1, part=1, tex="spike"),
    "receding": S(fr=4, crown="recede", vol=0), "side_part": S(fr=2, part=1), "pixie": S(fr=1, vol=1, jag=1),
    "mullet": S(fr=3, hang=8, tex="strand"), "pigtails": S(fr=2, tail="pig"), "high_ponytail": S(fr=3, tail="high"),
    "xlong": S(fr=2, hang=24, part=1), "flattop": S(fr=3, vol=0, top=3, flat=1, sides="shaved"), "shoulder": S(fr=2, hang=11),
    "elf_long": S(fr=4, hang=21, part=1), "crown_braid": S(fr=4, knot="crown", vol=0),
}
ALIAS = {"plain": "short", "buzzcut": "buzz", "spiked": "spiky", "long_straight": "long", "long_messy2": "long_messy",
         "curly_long": "curly", "curly_short": "curly", "dreadlocks_long": "dreadlocks", "dreadlocks_short": "dreadlocks",
         "balding": "receding", "bunches": "pigtails", "xlong_wavy": "wavy", "messy1": "messy", "bedhead": "messy",
         "page": "bob", "longhawk": "mohawk", "shorthawk": "mohawk", "flat_top_straight": "flattop", "parted": "side_part",
         "princess": "long", "loose": "long", "straight": "long", "twintails": "twin_tails", "pony": "ponytail"}
BEARDS = ("stubble", "short", "full", "long", "braided", "goatee")
BEARD_ALIAS = {"beard": "full", "basic": "full", "medium": "full", "trimmed": "short", "big": "long", "winter": "long"}
MUSTACHES = ("thin", "full", "handlebar", "walrus")
MUSTACHE_ALIAS = {"mustache": "full", "basic": "full", "chevron": "full", "pencil": "thin"}


# ---------------------------------------------------------------- tags

def _norm(v: str) -> str:
    return v.strip().lower().replace(" ", "_").replace("-", "_")


def ramp(key: str) -> list | None:
    """A 6-colour ramp (dark -> light) for an LPC hair key, a colour word or #hex; None when unknown."""
    if key.startswith("#"):
        return W.ramp(key) if re.fullmatch(r"#[0-9a-fA-F]{6}", key) else None
    return lpc.ramp("hair", key) or (W.ramp(F.EXTRA.get(key, key)) if key in W.NAMED or key in F.EXTRA else None)


def parse(tags: list[str]) -> dict:
    """Tags -> {"hair": (style, colour) | None, "beard": ..., "mustache": ..., "ignored": [tags]}. Later tags win;
    tags of other keys are ignored silently (character.py owns them); a bad hair/beard/mustache tag is reported."""
    out: dict = {"hair": None, "beard": None, "mustache": None, "ignored": []}
    for tag in tags:
        key, _, val = tag.partition(":")
        key = _norm(key)
        if key not in ("hair", "beard", "mustache"):
            continue
        style, _, col = val.partition(":")
        style, col = _norm(style), (col.strip() if col.strip().startswith("#") else _norm(col))
        names, alias = {"hair": (STYLES, ALIAS), "beard": (BEARDS, BEARD_ALIAS), "mustache": (MUSTACHES, MUSTACHE_ALIAS)}[key]
        style = alias.get(style, style)
        if key == "hair" and not col and ramp(style):          # hair:red = keep the style, set the colour
            out["hair"] = ((out["hair"] or ("short", None))[0], style)
        elif style in ("bald", "none"):
            out[key] = None
        elif style in names and (not col or ramp(col)):
            out[key] = (style, col or None)
        else:
            out["ignored"].append(tag)
    return out


# ---------------------------------------------------------------- the skull, per head drawing

def _head(spec: dict) -> str | None:
    return next((s["item"] for s in spec.get("parts", []) if lpc.part(s["item"])["type"] == "head"), None)


@functools.lru_cache(maxsize=4096)
def _pix(base: str, row: str, di: int, col: int) -> tuple:
    f = lpc._crop(f"{base}{row}.png", col * 64, di * 64)
    return tuple(((x, y), f[y][x][:3]) for y in range(64) for x in range(64) if f[y][x][3]) if f else ()


@functools.lru_cache(maxsize=256)
def geom(base: str, d: str) -> dict | None:
    """The skull of one head drawing (walk, frame 0) facing d."""
    px = dict(_pix(base, "walk", lpc.DIRS.index(d), 0))
    if not px:
        return None
    src = _skin_src(base)
    ys = sorted({y for _, y in px})
    B = ys[-1]
    xs = sorted(x for x, _ in px)
    mx = xs[len(xs) // 2]
    T = min(y for x, y in px if abs(x - mx) <= 2)          # the cranium, not ear tips or horns
    face_px = [(x, y) for (x, y), c in px.items() if y > T + (B - T) * 0.3 and abs(x - mx) <= (xs[-1] - xs[0]) / 3
               and not any(max(abs(a - b) for a, b in zip(c, s)) <= 1 for s in src)]
    eye = sorted(y for _, y in face_px) if len(face_px) < len(px) // 4 else []   # eyes: odd colours mid-face
    rows = {y: (min(x for x, yy in px if yy == y), max(x for x, yy in px if yy == y)) for y in ys}
    wide = max((rows[y] for y in ys if y >= T), key=lambda s: s[1] - s[0])
    if d == "up" or not eye:                               # no face: the brow sits where it does facing down
        dn = geom(base, "down") if d == "up" else None
        E = T + (dn["E"] - dn["T"]) if dn else T + round((B - T) * 0.55)
        eb = E + 4
        chin = T + (dn["B"] - dn["T"]) if dn else B
    else:
        E, eb, chin = eye[0] - 2, eye[-1], B
    f = {"right": 1, "left": -1}.get(d, 0)
    cx = (wide[0] + wide[1]) // 2
    w = wide[1] - wide[0] + 1
    return {"px": set(px), "T": T, "B": B, "E": E, "eb": eb, "rows": rows, "cx": cx, "w": w, "f": f, "d": d,
            "ear": cx - f * round(w * 0.22), "chin": chin}


@functools.lru_cache(maxsize=64)
def _skin_src(base: str) -> tuple:
    """The skin ramp painted in this head sheet (its part's main recolour channel)."""
    p = next((p for p in lpc._load()[0].values() if p["type"] == "head" and p["recolor"] and p["layers"]
              and base in p["layers"][0]["paths"].values()), lpc.part("heads_human_male"))
    return tuple(lpc.source_ramp(p["recolor"][0]) or ())


@functools.lru_cache(maxsize=65536)
def match(base: str, row: str, direction: str, col: int) -> tuple | None:
    """(head drawing direction, dx, dy) that reproduces this frame's head layer best; None when it has no head."""
    di = 0 if row in lpc.ONE_ROW else lpc.DIRS.index(direction)
    px = dict(_pix(base, row, di, col))
    if not px:
        return None
    xs, ys = [x for x, _ in px], [y for _, y in px]
    best = None
    for d in (direction,) + tuple(x for x in lpc.DIRS if x != direction):
        can = dict(_pix(base, "walk", lpc.DIRS.index(d), 0))
        if not can:
            continue
        cxs, cys = [x for x, _ in can], [y for _, y in can]
        dx0, dy0 = (min(xs) + max(xs) - min(cxs) - max(cxs)) // 2, max(ys) - max(cys) if min(ys) == 0 else min(ys) - min(cys)
        for dy in range(dy0 - 2, dy0 + 3):
            for dx in range(dx0 - 2, dx0 + 3):
                err = sum(1 for (x, y), c in can.items() if px.get((x + dx, y + dy)) != c)
                err += sum(1 for (x, y) in px if (x - dx, y - dy) not in can)
                if best is None or err < best[0] - (4 if d != direction else 0):
                    best = (err, d, dx, dy)
    return best[1:]


# ---------------------------------------------------------------- drawing (in the head drawing's own coordinates)

def _h(x: int, y: int, k: int = 0) -> int:
    return ((x * 73856093) ^ (y * 19349663) ^ (k * 83492791)) & 0xFFFF


def _disc(cx: float, cy: float, rx: float, ry: float) -> set:
    return {(x, y) for y in range(math.floor(cy - ry), math.ceil(cy + ry) + 1)
            for x in range(math.floor(cx - rx), math.ceil(cx + rx) + 1) if ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1.0}


def _grow(s: set, n: int, ok) -> set:
    for _ in range(n):
        s = s | {(x + dx, y + dy) for x, y in s for dx, dy in ((1, 0), (-1, 0), (0, -1), (1, -1), (-1, -1)) if ok(x + dx, y + dy)}
    return s


def _tail(x0: float, y0: float, length: int, w0: float, w1: float, lean: float, swing: float) -> set:
    """A hanging lock from (x0, y0): width w0 -> w1, drifting `lean` px sideways per row + the stride swing."""
    out = set()
    for i in range(length):
        t = i / max(1, length - 1)
        x = x0 + lean * i + swing * t * t
        hw = (w0 + (w1 - w0) * t) / 2
        out |= {(xx, y0 + i) for xx in range(math.floor(x - hw + 0.5), math.floor(x + hw + 0.5) + 1)}
    return out


def hair_shape(st: dict, g: dict, phase: float) -> tuple[dict, set, set]:
    """-> (front {(x, y): kind}, back pixels, hanging pixels) for a style on a skull facing g["d"]."""
    T, B, E, cx, w, f, d, rows, skull = g["T"], g["B"], g["E"], g["cx"], g["w"], g["f"], g["d"], g["rows"], g["px"]
    half = w / 2
    ear = g["ear"]
    sway = round(phase * (1.5 if f == 0 else 1.0))                # stride swing, px at the tips
    lag = -f * (1 if phase else 0)                                 # side view: hair trails behind while walking
    face = set()                                                   # skin that must stay visible
    hl = E - st["fr"]
    cap = set()
    for (x, y) in skull:
        if y < T:                                                  # ear tips, horns: stay visible
            continue
        l, r = rows[y]
        if d == "down":
            line = hl + (1 if st["part"] and x < cx - 2 else 0) - (1 if st["part"] and x > cx + 3 else 0)
            if st["crown"] == "recede":
                line = hl - (2 if abs(x - cx) > 2 else 0)
            temple = (x <= l + 1 or x >= r - 1) and st["crown"] != "recede"
            if y < line or (temple and y < E + 2):
                cap.add((x, y))
            else:
                face.add((x, y))
        elif d == "up":
            edge = (x <= l + 1 or x >= r - 1) and E - 1 <= y <= E + 3
            if y < B - 2 and not edge:
                cap.add((x, y))
            elif st["hang"] and not edge and y < B:
                cap.add((x, y))
        else:
            front = (x - cx) * f > 0
            on_ear = abs(x - ear) <= 1 and E - 1 <= y <= E + 4
            if on_ear:
                face.add((x, y))
            elif (front and (y < hl - (1 if st["crown"] == "recede" else 0) or (abs(x - ear) == 2 and y < E + 2))) or \
                    (not front and (x - ear) * f < 0 and y < B - 2) or (not front and y < E - 1):
                cap.add((x, y))
            else:
                face.add((x, y))
    kind = {p: "h" for p in cap}
    # shaved sides / mohawk strip / recede: part of the cap is stubble
    if st["sides"] or st["crown"] == "strip":
        keep = 3 if st["crown"] == "strip" else max(3, round(half * 0.55))
        for (x, y) in cap:
            far = abs(x - cx) > keep or (d == "up" and st["sides"] and y > (T + 5 if st.get("flat") else E - 3)) if d in ("down", "up") else (y > T + (2 if st["crown"] == "strip" else 4))
            if far:
                kind[(x, y)] = "s"
    hair = {p for p, k in kind.items() if k == "h"}
    # volume
    below = E - 1 if not st["hang"] else E + 1
    ok = lambda x, y: (x, y) not in skull and y < below and 0 <= x < 64 and 0 <= y < 64   # noqa: E731
    if st["tex"] == "curl" and st["vol"] >= 4:                     # the afro: one round cloud
        cloud = _disc(cx + 0.5 * f, (T + E) / 2 - 1, half + st["vol"] - 0.5, (E - T) / 2 + st["vol"] - 0.5)
        hair |= {p for p in cloud if p not in face and (p not in skull or p in cap)}
    else:
        hair = _grow(hair, st["vol"], ok)
    if st["jag"]:                                                  # ragged tips: a few pixels poke out, a few go
        edge = {(x, y + 1) for x, y in hair if (x, y + 1) not in hair and (x, y + 1) not in face and _h(x, y) % 3 == 0}
        hair |= {p for p in edge if 0 <= p[1] < 64} if st["jag"] > 1 else set()
        hair -= {(x, y) for x, y in hair if (x, y - 1) not in hair and _h(x, y, 5) % 4 == 0}
    # crown height: spikes, mohawk crest, flat top
    if st["crown"] == "strip":                                     # mohawk: a 5 px crest with spiky tips
        tops = {}
        for x, y in hair:
            tops[x] = min(y, tops.get(x, 99))
        for x, y0 in tops.items():
            if d in ("down", "up"):
                if abs(x - cx) > 3:
                    continue
                n = st["top"] - (abs(x - cx) == 3) - (x - cx) % 2
            else:
                n = st["top"] - (0, 1, 2)[(x - cx) % 3] - (1 if (x - cx) * f > 2 else 0)
            for i in range(1, max(1, n) + 1):
                hair.add((x - (f if i > 3 else 0), y0 - i))
        hair = _grow(hair, 1, lambda x, y: (x, y) not in skull and (d in ("left", "right") or abs(x - cx) <= 4))
    elif st.get("flat"):                                           # flat top: straight sides, a level deck
        tops = {}
        for x, y in hair:
            tops[x] = min(y, tops.get(x, 99))
        keep = max(3, round(half * 0.6))
        for x, y0 in tops.items():
            if abs(x - cx) <= keep or d in ("left", "right"):
                for y in range(T - st["top"], y0):
                    hair.add((x, y))
    elif st["top"]:
        tops = {}
        for x, y in hair:
            tops[x] = min(y, tops.get(x, 99))
        for x, y0 in tops.items():
            if st["crown"] == "strip" and d in ("down", "up") and abs(x - cx) > 2:
                continue
            if st["tex"] == "spike":
                k = (x - cx - (f * 2)) % 4 if d != "up" else (x - cx) % 4
                n = (st["top"] - (0 if k == 0 else 2 if k in (1, 3) else 4)) if st["crown"] != "strip" or d not in \
                    ("down", "up") else st["top"] - abs(x - cx) // 2
                n -= 0 if d in ("down", "up") else (1 if (x - cx) * f > 0 else 0)
            else:
                n = st["top"] if abs(x - cx) < half - 1 else st["top"] - 1
            for i in range(1, max(0, n) + 1):
                hair.add((x - (f if st["tex"] == "spike" and i > 2 else 0), y0 - i))
    back, hang = set(), set()
    # hanging hair
    if st["hang"]:
        bot = E + st["hang"]
        width = half + st["vol"] + 0.5
        lock = min(bot, B + 3 + max(0, (st["hang"] - 11) // 2))      # front locks: past the shoulder for long hair
        bxm = (min if f > 0 else max)(r[0 if f > 0 else 1] for r in rows.values()) if f else cx   # back-most skull column
        for y in range(E - 2, bot + 1):
            t = (y - E) / max(1, st["hang"])
            dx = round(sway * max(0, t))
            taper = 1.5 if y >= bot - 1 else 0
            fall = max(0, y - B) / max(1, bot - B)                  # 0 at the jaw -> 1 at the tips: the mass narrows
            if d == "down":                                         # curtain behind + locks framing the face
                for x in range(math.floor(cx - width + taper), math.ceil(cx + width - taper) + 1):
                    if (x, y) not in skull:
                        back.add((x + dx, y))
                if E <= y <= lock:                                   # locks beside the face, over the shoulders
                    for side in (-1, 1):
                        edge_x = rows.get(min(y, B - 3), (cx - int(half), cx + int(half)))[0 if side < 0 else 1]
                        n = 2 + st["vol"] - (1 if y >= B + 2 else 0) - (1 if lock > B + 3 and y >= lock - 1 else 0)
                        for k in range(0, n):
                            hang.add((edge_x + side * k + dx, y))
            elif d == "up":                                         # the fall narrows below the jaw, tips taper
                nw = width - 2.5 * fall - taper - (1 if y == bot else 0)
                for x in range(math.floor(cx - nw), math.ceil(cx + nw) + 1):
                    hang.add((x + dx, y))
            elif y <= B:                                            # the back of the head, then straight down from it
                bx = rows.get(min(max(y, T), B), (cx - int(half), cx + int(half)))[0 if f > 0 else 1] if y < E else bxm
                for x in range(min(bx, ear) - 1, max(bx, ear) + 2):
                    xx = x - f * round(max(0, t) * 2) + round(lag * max(0, t) * 2) + dx
                    if (x - ear) * f <= 0:
                        hang.add((xx, y))
            else:                                                   # below the jaw: behind the back, narrowing
                wv = max(2, round((abs(ear - bxm) + 3) * (1 - 0.45 * fall)) - (1 if y >= bot - 1 else 0))
                out = bxm - f * (2 + round(max(0, t) * 2)) + round(lag * max(0, t) * 2) + dx
                for k in range(wv):
                    back.add((out + f * k, y))
        hang -= face
    # tails
    tl = st["tail"]
    if tl in ("pony", "braid", "high"):
        y0, n = (T + 3, 16) if tl == "high" else (E + 2, 14 if tl == "pony" else 17)
        wd = (4.5, 2.5) if tl != "braid" else (4.0, 3.0)
        if d == "up":
            tail = _tail(cx, y0, n, *wd, 0, sway)
            hang |= tail
            hair |= _disc(cx, y0, 1.6, 1.2)
        elif d == "down":
            back |= _tail(cx, y0, n, *wd, 0, sway)
            if tl == "high":
                hair |= _disc(cx, T - 1, 1.5, 1.1)
        else:
            bx = rows[min(max(y0, T), B)][0 if f > 0 else 1]
            out = 2 if tl != "high" else 3
            knot = _disc(bx - f * 1, y0, 1.6, 1.6)
            tail = _tail(bx - f * out, y0 + 1, n - 2, *wd, -f * (0.15 if tl == "high" else 0.05), lag * 2 + sway)
            hair |= knot
            hang |= tail
    elif tl in ("twin", "pig"):
        n, y0 = (15, E - 2) if tl == "twin" else (8, E)
        for side in (-1, 1):
            x0 = cx + side * (half + 1)
            if d in ("left", "right") and side != -f:
                continue
            if d in ("left", "right"):
                x0 = g["ear"] - f * 2
            tail = _tail(x0, y0 + 1, n, 4.5, 3.0, side * 0.08 if d in ("down", "up") else -f * 0.1, sway)
            hair |= _disc(x0, y0, 1.5, 1.5)
            hang |= tail
    if st["knot"] == "bun":
        if d == "up":
            hair |= _disc(cx, E - 3, 3.2, 2.8)
        elif d == "down":
            back |= _disc(cx, T - 1, 3.5, 3)
        else:
            hair |= _disc(rows[E - 3][0 if f > 0 else 1] - f, E - 4, 3, 2.8)
    elif st["knot"] == "top":
        hair |= _disc(cx + (0 if d in ("down", "up") else -f), T - 2, 2.6, 2.2) | _disc(cx - f, T, 1.2, 1)
    elif st["knot"] == "crown":                                    # a rope braid wound round the head
        for (x, y) in skull | hair:
            mid = (hl - 3) if d == "down" else (E - 2) if d == "up" else hl - 3 + round((x - cx) * -f * 0.35)
            if abs(y - mid) <= 1:
                for xx in (x - 1, x, x + 1):
                    if (xx, y) not in face or d == "down":
                        hair.add((xx, y))
                        kind[(xx, y)] = "c"
    if tl == "mane":                                               # muzzle heads: a shaggy mane down the nape
        if d == "up":
            hang |= _tail(cx, T + 1, B - T + 6, 8, 5, 0, sway)
        elif d in ("left", "right"):                               # along the back of the skull, then the neck
            e2 = min(E + 2, B)
            for y in range(T + 1, B + 2):
                bx = rows[y][0 if f > 0 else 1] if y <= e2 else rows[e2][0 if f > 0 else 1] + f * min(2, (y - e2) // 3)
                n = 3 + (_h(0, y, 3) % 2)
                hang |= {(bx + f * k, y) for k in range(-1, n - 1)}
        hang -= face
        kind = {p: k for p, k in kind.items() if k != "s"}
        hair = {p for p in hair if kind.get(p, "h") != "s"}
    front = {p: kind.get(p, "h") for p in hair | hang}
    front = {p: ("b" if tl == "braid" and p in hang else "t" if p in hang and p not in hair else k)
             for p, k in front.items()}
    if st["tex"] == "stubble":
        front = {p: "s" for p in front}
    back = {p for p in back if p not in front}
    return front, back, hang


def beard_shape(style: str, g: dict, kind_: str) -> dict:
    """{(x, y): kind} for a beard ('beard') or mustache on a skull; nothing from behind."""
    T, B, E, eb, cx, w, f, d, rows, skull = (g[k] for k in ("T", "B", "E", "eb", "cx", "w", "f", "d", "rows", "px"))
    out: dict = {}
    if d == "up":                                                  # from behind: a big beard shows past the jaw
        if kind_ == "mustache" or style not in ("full", "long", "braided"):
            return {}
        flare = {"full": 0.5, "long": 1.5, "braided": 1}[style]       # it bulges past the jaw on both sides
        for i in range(-5, -1):                                    # tufts beside the jaw, nothing below it
            hw = w / 2 + flare - (1 if i == -2 else 0)
            for x in range(math.floor(cx - hw), math.ceil(cx + hw) + 1):
                if (x, g["chin"] + i) not in skull:
                    out[(x, g["chin"] + i)] = "h"
        return out
    if kind_ == "mustache":
        span = {"thin": (3, 1), "full": (3, 2), "handlebar": (4, 1), "walrus": (4, 3)}[style]
        y0 = eb + 2
        xs = range(cx - span[0] + 1, cx + span[0] + 1) if d == "down" else \
            range(rows[y0][1] - 3, rows[y0][1] + 1) if f > 0 else range(rows[y0][0], rows[y0][0] + 4)
        for x in xs:
            for y in range(y0, y0 + span[1]):
                out[(x, y)] = "h"
        if style in ("handlebar", "walrus"):
            ends = (min(xs), max(xs)) if d == "down" else ((max(xs),) if f > 0 else (min(xs),))
            for x in ends:
                out[(x + (1 if x > cx else -1) * (style == "handlebar"), y0 + span[1])] = "h"
                if style == "handlebar":
                    out[(x + (1 if x > cx else -1), y0 - 1)] = "h"
        return out
    fx = (lambda x: True) if d == "down" else (lambda x: (x - g["ear"]) * f > 1)
    top = eb + 1 if style != "goatee" else eb + 3
    for (x, y) in skull:
        if y >= top and fx(x) and (style != "goatee" or abs(x - cx) <= 2):
            out[(x, y)] = "s" if style == "stubble" else "h"
    if d == "down":                                                # sideburns up to the hair
        for (x, y) in skull:
            l, r = rows[y]
            if style not in ("goatee", "stubble") and E + 1 <= y < top and (x <= l + 1 or x >= r - 1):
                out[(x, y)] = "h"
    length = {"stubble": 0, "short": 1, "full": 3, "long": 9, "braided": 10, "goatee": 3}[style]
    hw0 = (w / 2 - 2) if d == "down" else 3
    if style == "goatee":
        hw0 = 1.6
    fc = cx if d == "down" else rows[B - 1][1 if f > 0 else 0] - f * 3
    for i in range(1, length + 1):
        t = i / max(1, length)
        hw = hw0 * (1 - 0.75 * t) if style != "braided" else (hw0 * (1 - t) if i <= 2 else 1.5)
        for x in range(math.floor(fc - hw), math.ceil(fc + hw) + 1):
            out[(x, B - 1 + i)] = "b" if style == "braided" and i > 2 else "h"
    return out


# ---------------------------------------------------------------- colour

def paint(px: dict, r: list, g: dict, back: bool = False, tex: str = "strand") -> dict:
    """{(x, y): kind} -> {(x, y): rgba}: outline, shade by depth, strands, a highlight band along the crown."""
    out = {}
    tops: dict = {}
    for x, y in px:
        tops[x] = min(y, tops.get(x, 99))
    cx, f, T = g["cx"], g["f"], g["T"]
    lit = lambda x: (x - cx) * (f or -1) > -2 if f else x <= cx + 1     # noqa: E731  light from the front / top-left
    for (x, y), k in px.items():
        if k == "s":                                               # stubble: a sparse dark tint on the skin
            out[(x, y)] = (*r[1], 150) if (x + y) % 2 else (*r[2], 110)
            continue
        if any((x + dx, y + dy) not in px for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
            i = 0
        else:
            dt = y - tops[x]
            i = 3
            if tex == "curl":
                u, v = (x + (y // 3) % 2 * 2) % 3, y % 3          # rows of small ringlets, staggered
                i = ((3, 4, 3), (4, 3, 2), (2, 2, 3))[v][u] - (0 if lit(x) or v else 1)
            elif tex == "dread":
                i = 1 if x % 3 == 2 else (4 if (y + x) % 3 == 0 else 3)
            elif k == "c":                                          # crown rope
                i = (1, 3, 4, 5)[(x + y) % 4]
            elif k == "b":                                          # braid: chevrons
                i = 1 if (y + abs(x - cx)) % 3 == 0 else 4 if (y + abs(x - cx)) % 3 == 1 else 3
            else:
                sl = 0.0 if k == "t" else (0.45 if x > cx else -0.45) * (2 if tex == "spike" else 1)
                wav = round(math.sin(y * 0.9)) if tex == "wave" else 0
                if int(x * 1 + (y - T) * sl + wav) % 3 == 0:
                    i = 2
                if k != "t" and dt in (1, 2) and lit(x):
                    i = 4 if (x + y) % 4 else 5
                elif k == "t" and (x + wav) % 4 == 1 and y % 7 < 4:
                    i = 4
            if all((x, y + j) in px for j in (1, 2)) is False and i > 2:
                i = 2
        if back:
            i = max(0, i - 1)
        out[(x, y)] = (*r[i], 255)
    return out


# ---------------------------------------------------------------- muzzle heads

MANE = S(fr=6, vol=1, crown="strip", top=2, tex="spike", jag=2, tail="mane")
MUZZLE = ("wolf", "minotaur", "wartotaur", "boarman", "rat", "mouse", "rabbit", "pig", "sheep")


@functools.lru_cache(maxsize=128)
def muzzle(head: str, base: str) -> bool:
    """A snouted head: a named beast head, or a profile reaching past 0.52 x the front-view width."""
    if any(t in head.split("_") for t in MUZZLE):
        return True
    side, front = geom(base, "right"), geom(base, "down")
    return bool(side and front) and (max(x for x, _ in side["px"]) - side["cx"]) / front["w"] > 0.52


# ---------------------------------------------------------------- the entry point

@functools.lru_cache(maxsize=8192)
def _canon(what: str, style: str, colour: str, base: str, d: str, phase: float) -> tuple:
    g = geom(base, d)
    if g is None:
        return (), ()
    r = ramp(colour) or ramp("dark_brown")
    if what == "hair":
        st = STYLES.get(style) or MANE
        front, back, _ = hair_shape(st, g, phase)
        return tuple(paint(front, r, g, tex=st["tex"]).items()), tuple(paint({p: "t" for p in back}, r, g, True, st["tex"]).items())
    return tuple(paint(beard_shape(style, g, what), r, g, back=d == "up").items()), ()


def _phase(row: str, col: int) -> float:
    return round(math.sin(2 * math.pi * (col - 1) / 8), 2) if row in SWING and col else 0.0


def pixels(tags: list[str] | dict, spec: dict, row: str, direction: str, col: int) -> list:
    """[(z, {(x, y): rgba})] for this frame, in 64 px frame coordinates (may reach past the edges: clip)."""
    p = tags if isinstance(tags, dict) else parse(tags)
    head = _head(spec)
    if not head or row not in lpc.ROW_Y:
        return []
    paths = lpc.part(head)["layers"][0]["paths"]
    base = paths.get(spec.get("body_type", "male"))
    m = base and match(base, row, direction, col)
    if not m:
        return []
    d, dx, dy = m
    ph = _phase(row, col)
    hcol = (p["hair"] or (None, None))[1] or "dark_brown"
    if muzzle(head, base):                                         # snouted heads: hair becomes a mane, no beards
        p = {**p, "hair": ("mane", p["hair"][1]) if p["hair"] else None, "beard": None, "mustache": None}
    out = []
    for what, z in (("beard", BEARD_Z), ("mustache", MUSTACHE_Z), ("hair", HAIR_Z)):
        if not p[what]:
            continue
        front, back = _canon(what, p[what][0], p[what][1] or hcol, base, d, ph)
        for zz, px in ((z, front), (BACK_Z, back)):
            if px:
                out.append((zz, {(x + dx, y + dy): c for (x, y), c in px}))
    return sorted(out, key=lambda q: q[0])


def layers(tags: list[str] | dict, spec: dict, row: str = "walk", direction: str = "down", col: int = 0) -> list:
    """[(z, 64x64 RGBA rows)] to stack with the LPC layers by z: hair 120, mustache 111, beard 110, back hair 9."""
    out = []
    for z, px in pixels(tags, spec, row, direction, col):
        img = [[(0, 0, 0, 0)] * 64 for _ in range(64)]
        for (x, y), c in px.items():
            if 0 <= x < 64 and 0 <= y < 64:
                img[y][x] = c
        out.append((z, img))
    return out


# ---------------------------------------------------------------- preview + check

BODY = {"male": "heads_human_male", "female": "heads_human_female", "teen": "heads_human_male",
        "child": "heads_human_child", "muscular": "heads_human_male"}


def _spec(bt: str, head: str | None = None) -> dict:
    return {"body_type": bt, "parts": [{"item": "body", "color": "light"}, {"item": head or BODY[bt], "color": "light"}]}


def compose(tags: list[str], bt: str = "male", row: str = "walk", d: str = "down", col: int = 0, head=None) -> list:
    spec = _spec(bt, head)
    di = 0 if row in lpc.ONE_ROW else lpc.DIRS.index(d)
    q = [(z, lpc.recolour(c, prs)) for z, rel, prs, n in lpc.layers(spec, row)
         if n == 64 and (c := lpc._crop(rel, col * n, di * n, n))]
    q += layers(tags, spec, row, d, col)
    img = [[(0, 0, 0, 0)] * 64 for _ in range(64)]
    for _, lay in sorted(q, key=lambda t: t[0]):
        lpc.over(img, lay)
    return img


def preview(path: Path, zoom: int = 3) -> None:
    from PIL import Image, ImageDraw

    def tile(f, crop=(8, 4, 56, 52)):
        im = Image.new("RGBA", (64, 64))
        im.putdata([p for line in f for p in line])
        c = im.crop(crop)
        return c.resize((c.width * zoom, c.height * zoom), Image.NEAREST)
    cw = 48 * zoom
    names = list(STYLES)
    cols = (("down", "male"), ("right", "male"), ("up", "male"), ("down", "female"), ("left", "female"))
    per = 3                                                       # styles per grid row
    rows_n = math.ceil(len(names) / per)
    extra = [["hair:short:black", "beard:full"], ["hair:receding:grey", "beard:long:white", "mustache:walrus:white"],
             ["hair:buzz:ginger", "beard:braided:ginger"], ["hair:topknot:raven", "beard:goatee", "mustache:handlebar"],
             ["hair:long:platinum"], ["hair:twin_tails:pink"], ["hair:afro:#3a2418"], ["hair:mohawk:green", "beard:stubble"]]
    W_ = per * len(cols) * cw + (per - 1) * 12
    H_ = rows_n * (cw + 14) + 2 * (cw + 14) + cw + 14
    im = Image.new("RGBA", (W_, H_), (52, 52, 62, 255))
    dr = ImageDraw.Draw(im)
    colours = ("dark_brown", "blonde", "redhead", "raven", "silver", "#6a3fa0")
    for i, s in enumerate(names):
        gx, gy = (i % per) * (len(cols) * cw + 12), (i // per) * (cw + 14)
        c = colours[i % len(colours)]
        for j, (d, bt) in enumerate(cols):
            im.alpha_composite(tile(compose([f"hair:{s}:{c}"], bt, "walk", d, 0)), (gx + j * cw, gy))
        dr.text((gx + 2, gy + cw), f"{s} ({c})", fill=(230, 230, 230, 255))
    y0 = rows_n * (cw + 14)
    for k, tags in enumerate(extra):
        bt = "child" if k == 5 else "male"
        for j, d in enumerate(("down", "right", "up")):
            gx = (k % 4) * (3 * cw + 12) + j * cw
            gy = y0 + (k // 4) * (cw + 14)
            im.alpha_composite(tile(compose(tags, bt, "walk", d, 0)), (gx, gy))
        dr.text(((k % 4) * (3 * cw + 12) + 2, y0 + (k // 4) * (cw + 14) + cw), " ".join(tags) + f" [{bt}]",
                fill=(230, 230, 230, 255))
    y1 = y0 + 2 * (cw + 14)
    strip = [("walk", "right", c) for c in range(9)] + [("walk", "down", c) for c in (2, 6)] + \
            [("hurt", "down", c) for c in (0, 2, 4)] + [("slash", "left", 3), ("climb", "down", 1), ("backslash", "right", 3)]
    for j, (r_, d, c) in enumerate(strip):
        if (j + 1) * cw <= W_:
            im.alpha_composite(tile(compose(["hair:long:ginger"], "female", r_, d, c)), (j * cw, y1))
    dr.text((2, y1 + cw), "hair:long:ginger walk right 0-8, walk down 2/6, hurt 0/2/4, slash, climb, backslash",
            fill=(230, 230, 230, 255))
    im.save(path)


def check() -> None:
    p = parse(["hair:long_messy:red", "beard:full", "mustache:walrus:#ffffff", "hair:zigzag", "beard:huge",
               "mustache:full:plaid", "body:male"])
    assert p["hair"] == ("long_messy", "red") and p["beard"] == ("full", None) and p["mustache"] == ("walrus", "#ffffff")
    assert p["ignored"] == ["hair:zigzag", "beard:huge", "mustache:full:plaid"], p["ignored"]
    assert parse(["hair:red"])["hair"] == ("short", "red") and parse(["hair:bald"])["hair"] is None
    assert parse(["hair:plain:dark_brown"])["hair"] == ("short", "dark_brown")
    # every style x body x row x direction x frame: drawn, inside the frame (layers() clips hair tips past the feet)
    for bt in ("male", "female", "teen", "child", "muscular"):
        spec = _spec(bt)
        base = lpc.part(spec["parts"][1]["item"])["layers"][0]["paths"][bt]
        for row in lpc.ROW_Y:
            for d in ((lpc.DIRS[2],) if row in lpc.ONE_ROW else lpc.DIRS):
                for col in range(13):
                    if not _pix(base, row, 0 if row in lpc.ONE_ROW else lpc.DIRS.index(d), col):
                        continue
                    for s in STYLES:
                        got = pixels([f"hair:{s}", "beard:long", "mustache:full"], spec, row, d, col)
                        assert got and all(px for _, px in got), (bt, row, d, col, s)
                        for z, px in got:
                            xs, ys = [x for x, _ in px], [y for _, y in px]       # hanging tips may reach the floor
                            assert row == "hurt" or (min(ys) >= 0 and 0 <= min(xs) and max(xs) < 64), (bt, row, d, col, s, z)
    # the hair rides the head: a walk bob moves it with the head
    a = pixels(["hair:short"], _spec("male"), "walk", "down", 0)[0][1]
    m0, m2 = match(BODY_BASE(), "walk", "down", 0), match(BODY_BASE(), "walk", "down", 2)
    b = pixels(["hair:short"], _spec("male"), "walk", "down", 2)[0][1]
    assert {(x + m2[1] - m0[1], y + m2[2] - m0[2]) for x, y in a} == set(b)
    assert match(BODY_BASE(), "climb", "down", 0)[0] == "up"            # climbing shows the back of the head
    assert match(BODY_BASE(), "walk", "left", 3)[0] == "left"
    # long hair: a back layer under the body facing down, swing while walking, none from bald
    zs = [z for z, _ in pixels(["hair:long"], _spec("female"), "walk", "down", 0)]
    assert BACK_Z in zs and HAIR_Z in zs
    w1 = pixels(["hair:long"], _spec("female"), "walk", "right", 3)
    w5 = pixels(["hair:long"], _spec("female"), "walk", "right", 7)
    assert w1 != w5
    assert pixels(["hair:bald"], _spec("male"), "walk", "down", 0) == []
    wolf = {"body_type": "male", "parts": [{"item": "body"}, {"item": "heads_wolf_male"}]}
    got = pixels(["hair:long:white", "beard:full", "mustache:full"], wolf, "walk", "right", 0)
    assert [z for z, _ in got] == [HAIR_Z] and not parse(["hair:long:white", "beard:full"])["ignored"]   # a mane only
    assert muzzle("heads_wolf_male", "") and not muzzle("heads_human_male", BODY_BASE())
    # distinct styles, deterministic, 64 x 64 layers
    shapes = {s: tuple(frozenset(px.items()) for d in ("down", "up", "right") for _, px in pixels([f"hair:{s}"], _spec("male"), "walk", d, 0))
              for s in STYLES}
    assert len(set(shapes.values())) == len(STYLES), "two styles draw the same"
    assert layers(["hair:afro:#102030"], _spec("male")) == layers(["hair:afro:#102030"], _spec("male"))
    assert all(len(img) == 64 and len(img[0]) == 64 for _, img in layers(["hair:long", "beard:full"], _spec("male")))
    print("hair check ok")


def BODY_BASE() -> str:  # noqa: N802
    return lpc.part("heads_human_male")["layers"][0]["paths"]["male"]


if __name__ == "__main__":
    if sys.argv[1:2] == ["check"]:
        check()
    else:
        out = HERE / "out"
        out.mkdir(exist_ok=True)
        preview(out / "hair.png")
        print("written:", out / "hair.png")
