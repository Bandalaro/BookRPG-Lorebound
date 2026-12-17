"""Clothing generator: TAGS -> clothes drawn in code onto any LPC body frame. No clothing sheets needed.

    python spritegen/cloth.py                  preview -> spritegen/out/clothes.png
    python spritegen/cloth.py check            self-check

Tags are "key:value[:value]"; anything not understood goes to the `ignored` list, never guessed:
  top:shirt|tunic|longsleeve|vest|robe|dress|coat|cloak[:<colour>]     (several tops layer: shirt + vest + coat)
  bottom:pants|shorts|skirt|kilt[:<colour>]
  armour:leather|chain|plate[:<colour or metal>]   (cuirass; leather + plate add pauldrons, chain is a mail shirt)
  feet:boots|shoes|sandals|bare[:<colour>]
  belt[:<colour>]  sash[:<colour>]  hood[:<colour>]  trims:<colour>      (trims = hems, cuffs, collars, cloak edge)
<colour> = a colour word (weapon.NAMED, face.EXTRA), an LPC cloth / metal / wood ramp key (steel, gold, oak ...) or #rrggbb.

How it follows the pose: nothing is pre-drawn. For each frame we take the bare LPC body (and a human head, for the
chin row) of that body type, row, direction and column, and label its own pixels: torso, arm, leg, foot.
  - waist = head bottom + WAIST[body type]; the torso's column span is the outline-bounded run above the hips;
  - arm = body pixels outside that span above the waist (or above the shoulders), with a geodesic distance from
    the shoulder (short sleeves = near pixels, hands = the far end of each arm);
  - legs = below the waist; each lower leg's own bottom gives its foot (so a raised foot keeps its shoe).
A garment is a set of those pixels re-shaded through the cloth ramp, keeping the body's dark->light index, so the
shading follows the anatomy. Skirts, robes, dresses, coats and cloaks flare beyond the silhouette from the leg
extents of that very frame, so the hem swings with the stride. Edges get an outline (next to nothing) or a hem
line (next to skin / another layer), plus folds, pleats, belts, rivets. Crisp pixels only: no blending, deterministic.
"""
from __future__ import annotations

import functools
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "python"))
import face as F  # noqa: E402  (eye boxes for the hood's face opening, extra colour words)
import weapon as W  # noqa: E402  (colour / metal ramps)
from rpgtui.art import lpc  # noqa: E402

BODIES = ("male", "female", "muscular", "teen", "pregnant", "child")
WAIST = {"male": 9, "muscular": 9, "female": 11, "teen": 11, "pregnant": 11, "child": 10}   # rows below the chin
# top style -> (z, sleeve, hem, flare, open front). sleeve: arm pixels within this distance of the shoulder
# (99 = to the wrist); hem: 0 = waist, else a fraction of waist -> feet; flare: rows per extra pixel of width.
TOPS = {"shirt": (35, 6, 0, 0, False), "longsleeve": (35, 99, 0, 0, False), "tunic": (36, 99, .42, 5, False),
        "vest": (45, 0, 0, 0, True), "robe": (37, 99, .92, 4, False), "dress": (33, 2, .9, 2, False),
        "coat": (55, 99, .62, 5, True), "cloak": (85, 0, 0, 0, False)}
BOTTOMS = {"pants": (20, 0, 0), "shorts": (20, .4, 0), "skirt": (20, .5, 3), "kilt": (20, .5, 6)}
ARMOUR = ("leather", "chain", "plate")
FEET = {"boots": 25, "shoes": 15, "sandals": 15, "bare": 0}
EXTRAS = {"belt": 48, "sash": 49, "hood": 125, "trims": 0}
Z = {"cloak_back": 5, "chain": 50, "cuirass": 60, "pauldrons": 62}
DEFAULT = {"top": "#d8cfb4", "bottom": "brown", "feet": "#5a3a22", "leather": "leather", "chain": "iron",
           "plate": "steel", "belt": "#4a3020", "sash": "crimson", "hood": "#5a4a3a", "cloak": "#4a3a5a"}
OPAQUE = 255


# ---------------------------------------------------------------- tags

@functools.lru_cache(maxsize=1024)
def ramp_of(key: str) -> list | None:
    """A 6-colour ramp (dark -> light) for a colour word / #hex / LPC ramp key, or None when unknown."""
    key = key.strip().lower()
    if re.fullmatch(r"#[0-9a-f]{6}", key) or key in W.NAMED or key in F.EXTRA:
        r = W.ramp(F.EXTRA.get(key, key))
    else:
        r = None
        for mat in ("cloth", "metal", "wood"):
            try:
                r = lpc.ramp(mat, key)
            except (KeyError, ValueError):
                r = None
            if r:
                break
    if not r:
        return None
    return [r[min(len(r) - 1, i * len(r) // 6)] for i in range(6)] if len(r) != 6 else r


@functools.lru_cache(maxsize=256)
def parse(tags: tuple) -> tuple[dict, list]:
    """Tags -> ({"tops": {style: colour}, "bottom", "armour", "feet": (style, colour), "belt", "sash", "hood",
    "trims": colour}, ignored tags). Later tags win."""
    out: dict = {"tops": {}}
    ignored = []
    for tag in tags:
        key, _, rest = tag.partition(":")
        key = key.strip().lower()
        vals = [v.strip().lower().replace(" ", "_") for v in rest.split(":")] if rest else []
        table = {"top": TOPS, "bottom": BOTTOMS, "armour": dict.fromkeys(ARMOUR), "armor": dict.fromkeys(ARMOUR),
                 "feet": FEET}.get(key)
        if table is not None and vals and vals[0] in table and len(vals) <= 2 and \
                (len(vals) == 1 or ramp_of(vals[1])):
            col = vals[1] if len(vals) == 2 else None
            if key == "top":
                out["tops"][vals[0]] = col or DEFAULT.get(vals[0], DEFAULT["top"])
            else:
                k = "armour" if key == "armor" else key
                out[k] = (vals[0], col or DEFAULT.get(vals[0], DEFAULT.get(k)))
        elif key in EXTRAS and len(vals) <= 1 and (not vals or ramp_of(vals[0])) and (vals or key != "trims"):
            out[key] = vals[0] if vals else DEFAULT[key]
        else:
            ignored.append(tag)
    return out, ignored


# ---------------------------------------------------------------- regions of the bare body, per frame

def _lum(c) -> int:
    return c[0] * 3 + c[1] * 6 + c[2]


@functools.lru_cache(maxsize=1)
def _src() -> list:
    return [_lum(c) for c in lpc.source_ramp(lpc.part("body")["recolor"][0])]


@functools.lru_cache(maxsize=4096)
def _index(c) -> int:
    """Body pixel -> its shade index 0 (outline) .. 5 (highlight), by the body's own source ramp."""
    lu = _lum(c)
    return min(range(6), key=lambda i: abs(_src()[i] - lu))


def _n4(p: tuple) -> tuple:
    return (p[0] + 1, p[1]), (p[0] - 1, p[1]), (p[0], p[1] + 1), (p[0], p[1] - 1)


def _parts(pts: set) -> list:
    """4-connected pieces of a pixel set, in a fixed order."""
    out, seen = [], set()
    for p0 in sorted(pts):
        if p0 in seen:
            continue
        comp, stack = [], [p0]
        seen.add(p0)
        while stack:
            p = stack.pop()
            comp.append(p)
            for q in _n4(p):
                if q in pts and q not in seen:
                    seen.add(q)
                    stack.append(q)
        out.append(comp)
    return out


@functools.lru_cache(maxsize=8192)
def _px(spec_key: tuple, row: str, d: str, col: int) -> dict:
    """Shade indices of one part's frame: spec_key = (body type, item)."""
    f = lpc.frame({"body_type": spec_key[0], "parts": [{"item": spec_key[1]}]}, row, d, col)
    return {(x, y): _index(f[y][x]) for y in range(64) for x in range(64) if f[y][x][3]}


def _ref_head(bt: str) -> str:
    return "heads_human_child" if bt == "child" else "heads_human_male"


def _run(idx: dict, ty: int, hx: int) -> tuple[int, int]:
    """The outline-bounded run of row ty nearest column hx, outline included."""
    inside = lambda x: idx.get((x, ty), 0) > 0          # noqa: E731
    if not inside(hx):
        hx = min((x for (x, y) in idx if y == ty and idx[(x, y)] > 0), key=lambda x: abs(x - hx), default=hx)
    x0 = x1 = hx
    while inside(x0 - 1):
        x0 -= 1
    while inside(x1 + 1):
        x1 += 1
    return x0 - 1, x1 + 1


@functools.lru_cache(maxsize=8192)
def _base(bt: str, body_item: str, row: str, d: str, col: int):
    """(idx, chin row, head centre column, waist, torso run) of a frame, before any cross-frame correction."""
    idx = _px((bt, body_item), row, d, col)
    if not idx:
        return None
    head = _px((bt, _ref_head(bt)), row, d, col)
    ys = [y for _, y in idx]
    hb = max(y for _, y in head) if head else min(ys) + 3
    hcx = (min(x for x, _ in head) + max(x for x, _ in head)) // 2 if head else 32
    legs = _legs(bt, row, d, col, idx)
    waist = min(y for _, y in legs) if legs else min(hb + WAIST.get(bt, 9), max(ys) - 6)
    below = [x for (x, y) in idx if waist + 2 <= y <= waist + 4 and (not legs or (x, y) in legs)]
    hx = round(sum(below) / len(below)) if below else round(sum(x for x, _ in idx) / len(idx))
    return idx, hb, hcx, waist, _run(idx, waist - 2, hx), legs


@functools.lru_cache(maxsize=1024)
def _torso_ref(bt: str, body_item: str, row: str, d: str) -> tuple[int, int] | None:
    """The row's usual torso run (median width, left edge - head centre): the torso as most frames show it,
    without an arm lying over it or a shading line cutting it short."""
    spans = []
    for c in range(_cols(bt, row)):
        b = _base(bt, body_item, row, d, c)
        if b:
            spans.append((b[4][1] - b[4][0], b[4][0] - b[2]))
    if not spans:
        return None
    med = sorted(w for w, _ in spans)[len(spans) // 2]
    if d in ("left", "right") and abs(spans[0][0] - med) <= 2:   # side on, the arm swings across the torso in most
        return spans[0]                                  # frames: the standing frame's torso, which it does not cross
    return med, sorted(o for w, o in spans if w == med)[0]


# sit / hurt fold the legs where no row rule works: their leg masks are measured once from LPC's pants
# (python spritegen/cloth.py extract -> cloth_legs.json), like face.py measures eyes. Child: no pants there.
LEGS = HERE / "cloth_legs.json"
MEASURED = ("sit", "hurt")


@functools.lru_cache(maxsize=1)
def _leg_table() -> dict:
    import json
    return json.loads(LEGS.read_text(encoding="utf-8")) if LEGS.is_file() else {}


def extract() -> dict:
    import json
    res = {}
    for bt in BODIES:
        for row in MEASURED:
            dirs = ("up",) if row in lpc.ONE_ROW else lpc.DIRS
            for key, item in (("legs", "legs_pants"), ("feet", "feet_shoes_basic")):
                got = [[_runs(_px((bt, item), row, d, c)) for c in range(_cols(bt, row))] for d in dirs]
                if any(f for line in got for f in line):
                    res[f"{bt}/{row}/{key}"] = got
    LEGS.write_text(json.dumps(res, separators=(",", ":")), encoding="utf-8")
    _leg_table.cache_clear()
    return res


def _runs(pts) -> list:
    out = []
    for x, y in sorted(pts, key=lambda p: (p[1], p[0])):
        if out and out[-1][0] == y and out[-1][2] == x - 1:
            out[-1][2] = x
        else:
            out.append([y, x, x])
    return out


def _legs(bt: str, row: str, d: str, col: int, idx: dict, key: str = "legs") -> set:
    if row not in MEASURED:
        return set()
    line = _leg_table().get(f"{bt}/{row}/{key}")
    if not line:
        return set()
    line = line[0] if row in lpc.ONE_ROW else line[lpc.DIRS.index(d)]
    runs = line[col] if col < len(line) else []
    return {(x, y) for y, x0, x1 in runs for x in range(x0, x1 + 1) if (x, y) in idx}


def _bfs(seeds, allowed, limit: int = 99) -> dict:
    dd, front = {p: 0 for p in seeds}, list(seeds)
    while front:
        nxt = []
        for p in front:
            if dd[p] >= limit:
                continue
            for q in _n4(p):
                if q in allowed and q not in dd:
                    dd[q] = dd[p] + 1
                    nxt.append(q)
        front = nxt
    return dd


@functools.lru_cache(maxsize=16)
def _stand(bt: str, body_item: str) -> int:
    """Waist -> soles, standing."""
    R = regions(bt, body_item, "walk", "down", 0)
    return R["bot"] - R["waist"] if R else 99


@functools.lru_cache(maxsize=4096)
def regions(bt: str, body_item: str, row: str, d: str, col: int) -> dict | None:
    """{"idx": {(x, y): shade}, "lab": {(x, y): "T"|"A"|"L"}, "dist": {(x, y): (d, max d)} for arms,
    "fd": {(x, y): leg pixel's distance up from its sole}, "waist", "hb" (chin row), "bot", "tx0", "tx1", "cx"}."""
    base = _base(bt, body_item, row, d, col)
    if base is None:
        return None
    idx, hb, hcx, waist, (tx0, tx1), legs = base
    bot = max(y for _, y in idx)
    ref = _torso_ref(bt, body_item, "walk" if legs else row, "down" if row in lpc.ONE_ROW else d)
    if ref and (legs or abs(tx1 - tx0 - ref[0]) > 2):    # an arm over the torso, or a cut-short run: the usual width,
        tx0 = hcx + ref[1]                               # where it sits under the head in the clean frames
        tx1 = tx0 + ref[0]
    shoulder = hb - 3
    lab = {}
    for (x, y) in idx:
        if legs:
            lab[(x, y)] = "L" if (x, y) in legs else "A" if not tx0 <= x <= tx1 or y < shoulder - 2 else "T"
        elif y <= waist + 9 and not tx0 <= x <= tx1 and (y <= waist or not tx0 - 2 <= x <= tx1 + 2):
            lab[(x, y)] = "A"
        elif y < shoulder and not tx0 <= x <= tx1:
            lab[(x, y)] = "A"
        elif y < shoulder - 2:
            lab[(x, y)] = "A"                            # hands raised over the head
        else:
            lab[(x, y)] = "T" if y <= waist else "L"
    fd = {}
    if legs:                                             # measured feet; distances run from the pants' hem
        feet = _legs(bt, row, d, col, idx, "feet") - legs
        out = _bfs(legs, feet | legs)
        up = _bfs(feet, legs) if feet else {}
        for p in feet:
            lab[p], fd[p] = "L", max(0, 5 - out.get(p, 5))
        for p in legs:
            fd[p] = 4 + up[p] if p in up else 20
    else:
        # a hand hanging at the hip is still an arm: grow arms into legs, stopped by outlines, a few px deep
        grow = _bfs([p for p, v in lab.items() if v == "A"],
                    {p for p, v in lab.items() if v == "L" and idx[p] and p[1] <= waist + 9}, 5)
        for p in grow:
            lab[p] = "A"
        fb = {}                                          # feet: each lower leg's own bottom row
        for comp in _parts({p for p, v in lab.items() if v == "L" and p[1] >= waist + 4 and idx[p]}):
            b = max(y for _, y in comp)
            for p in comp:
                fb[p] = b
        for p, v in sorted(lab.items()):
            if v == "L" and p not in fb:
                fb[p] = next((fb[q] for q in _n4(p) if q in fb), bot)
        fd = {p: b - p[1] for p, b in fb.items()}
    # arms: geodesic distance from the shoulder, per connected piece
    dist = {}
    for comp in _parts({p for p, v in lab.items() if v == "A"}):
        seeds = [p for p in comp if p[1] <= hb + 3 and any(lab.get(q) == "T" for q in _n4(p))]
        seeds = [p for p in seeds if p[1] <= min(y for _, y in seeds) + 1] if seeds else seeds   # the shoulder top
        if not seeds:                                    # no shoulder contact: start at the point nearest the shoulder
            sx = tx0 if sum(x for x, _ in comp) / len(comp) < (tx0 + tx1) / 2 else tx1
            seeds = [min(comp, key=lambda p: (p[0] - sx) ** 2 + (p[1] - hb - 2) ** 2)]
        dd = _bfs(seeds, set(comp))
        m = max(dd.values())
        for p in comp:
            dist[p] = (dd.get(p, m), m)
    return {"idx": idx, "lab": lab, "dist": dist, "fd": fd, "waist": waist, "hb": hb, "bot": bot,
            "tx0": tx0, "tx1": tx1, "cx": (tx0 + tx1) // 2,
            "folded": bool(legs) and abs(bot - waist - _stand(bt, body_item)) > 3}   # sitting, kneeling, lying


# ---------------------------------------------------------------- garment masks ({(x, y): shade index})

def _sleeve(R: dict, reach: int) -> dict:
    out = {}
    for p, (dd, m) in R["dist"].items():
        if dd <= reach and (reach < 99 or dd < m - 2):
            out[p] = R["idx"][p]
    return out


def _flare(R: dict, y0: int, y1: int, step: int, labs: str = "TL", trail: int = 0) -> dict:
    """A solid skirt from row y0 to the hem y1 around this frame's own extents, widening 1 px every `step` rows
    (never narrowing), shaded by position, with folds that move with it. trail: extra width on the back side."""
    if R["folded"]:                                      # sitting / fallen: the cloth lies on the legs, no flare
        fds = [v for v in R["fd"].values() if v < 20] or [20]
        cut = (1 - (y1 - R["waist"]) / max(1, R["bot"] - R["waist"])) * max(fds)
        if "A" in labs:                                  # a cloak: a 1 px rim around the torso, behind it
            core = {p for p, v in R["lab"].items() if v == "T"}
            return {q: 2 for p in core for q in _n4(p) if q not in R["idx"]} | {p: 3 for p in core}
        return {p: R["idx"][p] for p, v in R["lab"].items() if v == "L" and R["fd"].get(p, 20) >= cut}
    out = {}
    L = Rr = None
    rows = {}
    for (x, y), v in R["lab"].items():
        if v in labs and y0 <= y <= y1:
            a, b = rows.get(y, (x, x))
            rows[y] = (min(a, x), max(b, x))
    for y in range(y0, min(63, y1) + 1):
        f = (y - y0) // step if step else 0
        a, b = rows.get(y, (L, Rr) if L is not None else (None, None))
        if a is None:
            continue
        a, b = a - f, b + f
        L = a if L is None else min(a, L)
        Rr = b if Rr is None else max(b, Rr)
        lo, hi = L - (trail * (y - y0) // 6 if trail < 0 else 0), Rr + (trail * (y - y0) // 6 if trail > 0 else 0)
        w = max(1, hi - lo)
        folds = {lo + round(k * w / max(2, w // 5)) for k in range(1, max(2, w // 5))}
        for x in range(max(0, lo), min(63, hi) + 1):
            t = (x - lo) / w
            i = 4 if t < .3 else 3 if t < .72 else 2
            if x in folds and y > y0 + (y1 - y0) // 3:
                i = 1
            out[(x, y)] = 1 if y == y1 else i
    return out


def _hem(R: dict, frac: float) -> int:
    return R["waist"] + round(frac * (R["bot"] - R["waist"]))


def _top(R: dict, style: str, d: str) -> dict:
    z, sleeve, hem, flare, opened = TOPS[style]
    hb, waist = R["hb"], R["waist"]
    m = {p: i for p, i in R["idx"].items() if R["lab"][p] == "T" and p[1] >= hb - 4 and (style != "vest" or
                                                                                          p[1] >= hb - 2)}
    if style == "dress":                                         # a scoop neckline
        m = {p: i for p, i in m.items() if not (d == "down" and p[1] < hb + 1 and abs(p[0] - R["cx"]) < 3)}
    m.update(_sleeve(R, sleeve))
    if hem:
        sk = _flare(R, waist, _hem(R, hem), flare)
        for p in sk:
            if R["lab"].get(p) != "A":                           # arms stay in front of the skirt
                m[p] = sk[p]
    if opened and d == "down":                                   # open front: the layer beneath shows
        m = {p: i for p, i in m.items() if not (R["cx"] - 1 <= p[0] <= R["cx"] and p[1] > hb - 2)}
    elif opened and d in ("left", "right"):                      # side on: the open front edge, 2 px
        sgn = 1 if d == "right" else -1
        edge = {}
        for (x, y) in m:
            if R["lab"].get((x, y)) != "A" and y > hb:
                edge[y] = max(edge.get(y, -99 * sgn) * sgn, x * sgn) * sgn
        m = {p: i for p, i in m.items() if not (p[1] in edge and (edge[p[1]] - p[0]) * sgn < 2 and
                                                R["lab"].get(p) != "A")}
    return m


def _bottom(R: dict, style: str, d: str) -> dict:
    _, length, flare = BOTTOMS[style]
    waist = R["waist"]
    if flare:
        m = _flare(R, waist - 1, _hem(R, length), flare)
        if style == "kilt":                                      # pleats + a straight hem
            m = {p: (1 if (p[0] - R["cx"]) % 3 == 0 and p[1] > waist + 1 else max(2, i)) for p, i in m.items()}
        return {p: i for p, i in m.items() if R["lab"].get(p) != "A"}
    stop = _hem(R, length) if length else 99
    return {p: i for p, i in R["idx"].items() if R["lab"][p] != "A" and waist - 1 <= p[1] <= stop and
            (R["lab"][p] == "T" or R["fd"].get(p, 20) >= 5)}


def _feet(R: dict, style: str) -> dict:
    up = {"boots": 9, "shoes": 4, "sandals": 4}[style]
    m = {p: i for p, i in R["idx"].items() if R["lab"][p] == "L" and R["fd"].get(p, 20) <= up}
    if style == "sandals":                                       # sole + one strap, toes and heel show skin
        m = {p: (0 if R["fd"][p] == 0 else 2) for p in m if R["fd"][p] in (0, 1, 3)}
    if style == "boots":                                         # a turned-down cuff
        m = {p: (4 if R["fd"][p] == up and i else i) for p, i in m.items()}
    return m


def _armour(R: dict, style: str, d: str) -> list:
    hb, waist, cx = R["hb"], R["waist"], R["cx"]
    torso = {p: i for p, i in R["idx"].items() if R["lab"][p] == "T" and hb - 2 <= p[1] <= waist}
    if style == "chain":
        m = dict(torso)
        m.update(_sleeve(R, 4))
        m.update({p: i for p, i in R["idx"].items() if R["lab"][p] == "L" and p[1] <= waist + 5})
        return [(Z["chain"], {p: (i if not i or (p[0] + p[1]) % 2 else max(1, i - 2)) for p, i in m.items()})]
    if style == "plate":
        m = {p: (0, 1, 2, 3, 3, 4)[i] if p[1] != hb + 6 or not i else 1 for p, i in torso.items()}   # metal, a rib
        if d in ("down", "up"):
            m.update({p: 5 for p in m if p[0] == cx and m[p]})
            m.update({p: 2 for p in m if p[0] == cx + 1 and m[p]})
        m.update({p: (1 if p[1] in (waist + 2, waist + 4) else min(i, 3)) for p, i in R["idx"].items()
                  if R["lab"][p] == "L" and waist < p[1] <= waist + 4 and i})                 # faulds
        reach, grow = 3, 1
    else:
        m = dict(torso)
        m.update({p: 4 for p in m if p[1] % 2 == 0 and p[0] in (R["tx0"] + 2, R["tx1"] - 2) and m[p]})  # stitches
        reach, grow = 2, 0
    pa = {p: max(2, i) if i else 0 for p, i in _sleeve(R, reach).items()}
    for _ in range(grow):                                       # plate pauldrons stand off the arm
        for (x, y) in list(pa):
            for q in ((x - 1, y), (x + 1, y), (x, y - 1)):
                if q not in R["idx"] and q not in pa:
                    pa[q] = 3
    pa = {p: (5 if p[1] == min(y for _, y in pa) else 1 if (p[1] - hb) % 3 == 2 else i) for p, i in pa.items()} \
        if pa else pa
    return [(Z["cuirass"], m), (Z["pauldrons"], pa)]


def _cloak(R: dict, d: str) -> tuple[dict, dict]:
    """(behind the body, in front): the whole cloak hangs behind; seen from the back it covers the back."""
    hb = R["hb"]
    trail = {"right": -1, "left": 1}.get(d, 0)
    back = _flare(R, hb - 1, R["bot"] - 2, 4, "TLA", trail)
    if d == "up":
        return back, dict(back)
    front = {p: max(2, i) if i else 0 for p, i in R["idx"].items() if hb - 2 <= p[1] <= hb + 1 and
             (R["lab"][p] in "TA")}
    return back, front


def _eyes(spec: dict, bt: str, hitem: str, row: str, d: str, col: int, head: dict) -> dict:
    """Eye boxes of this frame; when the frame shows none (turned, eyes not painted), the nearest frame's boxes,
    moved with the head's corner."""
    group = F.group_of(spec)
    if not group.startswith(hitem + "/"):                       # no eye boxes measured for this head (child)
        return {}
    cands = [(row, c) for c in sorted(range(_cols(bt, row)), key=lambda c: abs(c - col))] + [("walk", 0)]
    for r, c in cands:
        got = F.eyes(group, r, d, c)
        if got:
            if (r, c) == (row, col):
                return got
            other = _px((bt, hitem), r, d, c)
            if not other:
                continue
            dx = min(x for x, _ in head) - min(x for x, _ in other)
            dy = min(y for _, y in head) - min(y for _, y in other)
            return {k: [b[0] + dx, b[1] + dy, b[2] + dx, b[3] + dy] for k, b in got.items()}
    return {}


def _hood(spec: dict, R: dict, row: str, d: str, col: int) -> dict:
    bt = spec.get("body_type", "male")
    hitem = spec["parts"][1]["item"] if len(spec.get("parts", [])) > 1 else "heads_human_male"
    if hitem not in F.HEADS:      # other species: the hood is cut to a human skull, so horns and snouts stick out
        spec, hitem = {"body_type": bt, "parts": [{"item": "body"}, {"item": _ref_head(bt)}]}, _ref_head(bt)
    head = _px((bt, hitem), row, d, col)
    if not head:
        return {}
    hy0, hy1 = min(y for _, y in head), max(y for _, y in head)
    m = {p: max(1, i - 1) if i else 0 for p, i in head.items() if p[1] <= hy1 - 1}
    for (x, y) in list(m):                                       # 1 px of cloth all round, not under the chin
        for q in ((x - 1, y), (x + 1, y), (x, y - 1), (x - 1, y - 1), (x + 1, y - 1)):
            if q not in m and 0 <= q[0] < 64 and 0 <= q[1] < 64 and q[1] < hy1 - 3:
                m[q] = 2
    eyes = _eyes(spec, bt, hitem, row, d, col, head) if d != "up" else {}
    hx = [x for x, _ in head]
    if d == "down":
        bx = [b for b in eyes.values()] or [[min(hx) + 4, hy0 + (hy1 - hy0) * 12 // 20, max(hx) - 4, hy0 + (hy1 - hy0) * 12 // 20 + 1]]
        x0, x1, y0 = min(b[0] for b in bx) - 2, max(b[2] for b in bx) + 2, min(b[1] for b in bx) - 3
        rc = lambda p: max(0, 2 - (p[1] - y0))                  # noqa: E731  rounded top corners of the opening
        m = {p: i for p, i in m.items() if not (x0 + rc(p) <= p[0] <= x1 - rc(p) and p[1] >= y0 and p in head)}
    elif d in ("left", "right"):
        b = next(iter(eyes.values()), None)
        mid = (min(hx) + max(hx)) // 2
        ex = (b[0], b[1]) if b else ((mid + 1, hy0 + (hy1 - hy0) * 12 // 20) if d == "right" else (mid - 4, hy0 + (hy1 - hy0) * 12 // 20))
        rc = lambda p: max(0, 2 - (p[1] - ex[1] + 3))         # noqa: E731  the back edge rounds off at the top
        m = {p: i for p, i in m.items() if not (p[1] >= ex[1] - 3 and         # at most 7 px deep; the profile stays out
                                                (max(ex[0] - 2, max(hx) - 7) + rc(p) <= p[0] if d == "right"
                                                 else p[0] <= min(ex[0] + 3, min(hx) + 7) - rc(p)))}
    for p, i in R["idx"].items():                               # the cowl on the shoulders
        if R["hb"] - 2 <= p[1] <= R["hb"] + 1 and R["lab"][p] == "T":
            m[p] = max(1, i - 1) if i else 0
    return m


def _belt(R: dict, under: list, sash: bool, d: str) -> dict:
    w, cx = R["waist"], R["cx"]
    cover = set(p for p, v in R["lab"].items() if v != "A")
    for _, m in under:
        cover |= set(m)
    cover -= {p for p, v in R["lab"].items() if v == "A"}
    if not sash:
        m = {p: 2 if p[1] == w else 3 for p in cover if p[1] in (w - 1, w)}
        return m
    if d in ("down", "up"):                                     # shoulder to the opposite hip
        x0, x1, y0 = R["tx0"] + 1, R["tx1"] - 1, R["hb"]
        k = (x1 - x0) / max(1, w - y0)
        return {p: (4 if abs(p[0] - (x0 + (p[1] - y0) * k)) < 1 else 2) for p in cover
                if y0 <= p[1] <= w and abs(p[0] - (x0 + (p[1] - y0) * k)) < 2}
    m = {p: 3 for p in cover if p[1] in (w - 2, w - 1)}
    tip = max(x for x, _ in m) if d == "right" and m else min(x for x, _ in m) if m else cx
    m.update({(tip - (1 if d == "right" else -1) * j, w + k): 2 for j in range(2) for k in range(4)})
    return m


# ---------------------------------------------------------------- render

def _paint(m: dict, rp: list, R: dict, trim: list | None = None, solid: tuple = ()) -> list:
    """Mask -> 64x64 RGBA. Edge pixels: next to nothing -> outline; next to body / other cloth -> a hem line."""
    img = [[(0, 0, 0, 0)] * 64 for _ in range(64)]
    for (x, y), i in m.items():
        if not (0 <= x < 64 and 0 <= y < 64):
            continue
        arm = R["lab"].get((x, y)) == "A"           # a hand in front of a skirt is not a hem (sleeve cuffs are)
        edge = [q for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1))
                if q not in m and (arm or R["lab"].get(q) != "A")]
        if edge and any(q not in R["idx"] for q in edge) and (x, y) not in R["idx"]:
            i = 0
        elif edge and i:
            if trim:
                img[y][x] = (*trim[3], OPAQUE)
                continue
            i = min(i, 1)
        c = solid[i] if solid and i in solid else rp[i]
        img[y][x] = (*c, OPAQUE)
    return img


def layers(tags, spec: dict, row: str = "walk", direction: str = "down", col: int = 0) -> list:
    """Clothes for one 64 px frame: [(z, 64x64 RGBA rows), ...] in z order, to stack with the LPC layers
    (body 10, head 100, face 104, hair 120). spec = the character's lpc spec (parts[0] = body, parts[1] = head)."""
    o, _ = parse(tuple(tags))
    if row not in lpc.ROW_Y:
        row = "walk"
    d = "down" if row in lpc.ONE_ROW else direction
    bt = spec.get("body_type", "male")
    R = regions(bt, "body", row, d, col)        # clothes hang on the full body's silhouette (skeleton, zombie too)
    if R is None:
        return []
    trim = ramp_of(o["trims"]) if "trims" in o else None
    out = []
    for style, colr in o["tops"].items():
        rp = ramp_of(colr)
        if style == "cloak":
            back, front = _cloak(R, d)
            out += [(Z["cloak_back"], _paint(back, rp, {**R, "idx": {}}, trim)), (TOPS["cloak"][0], _paint(front, rp, R))]
        else:
            out.append((TOPS[style][0], _paint(_top(R, style, d), rp, R, trim)))
    if "bottom" in o:
        out.append((BOTTOMS[o["bottom"][0]][0], _paint(_bottom(R, o["bottom"][0], d), ramp_of(o["bottom"][1]), R)))
    if "feet" in o and o["feet"][0] != "bare":
        out.append((FEET[o["feet"][0]], _paint(_feet(R, o["feet"][0]), ramp_of(o["feet"][1]), R)))
    if "armour" in o:
        rp = ramp_of(o["armour"][1])
        out += [(z, _paint(m, rp, R)) for z, m in _armour(R, o["armour"][0], d) if m]
    masks = [(z, {(x, y) for y, r in enumerate(im) if any(p[3] for p in r) for x, p in enumerate(r) if p[3]})
             for z, im in out if z != Z["cloak_back"]] if "belt" in o or "sash" in o else []
    for key in ("belt", "sash"):
        if key in o:
            gold = ramp_of("gold")
            m = _belt(R, masks, key == "sash", d)
            if key == "belt" and d != "up":                     # buckle
                bx = R["cx"] if d == "down" else (max(x for x, y in m) - 1 if d == "right" and m else
                                                  min(x for x, y in m) + 1 if m else R["cx"])
                m.update({(bx + j, R["waist"] - k): 9 for j in (0, 1) for k in (0, 1) if (bx + j, R["waist"] - k) in m})
            out.append((EXTRAS[key], _paint(m, ramp_of(o[key]), R, solid={9: gold[4]})))
    if "hood" in o:
        out.append((EXTRAS["hood"], _paint(_hood(spec, R, row, d, col), ramp_of(o["hood"]), R, trim)))
    return sorted(out, key=lambda q: q[0])


# ---------------------------------------------------------------- preview + check

OUTFITS = [
    ["top:longsleeve:white", "bottom:pants:brown", "feet:shoes:brown"],
    ["top:shirt:#c84a3a", "top:vest:#3a3a48", "bottom:shorts:#4a6a8a", "feet:sandals:leather", "belt"],
    ["top:tunic:green", "bottom:pants:#5a4a30", "feet:boots", "belt:brown", "trims:gold"],
    ["top:robe:purple", "sash:gold", "hood:purple", "trims:gold", "feet:shoes:black"],
    ["top:dress:#c83a6a", "feet:shoes:#5a2a3a", "trims:white"],
    ["top:longsleeve:#e0d8c0", "top:coat:navy", "bottom:pants:black", "feet:boots:black", "belt:black"],
    ["top:longsleeve:#8a2a2a", "armour:plate:steel", "bottom:pants:#3a3a44", "feet:boots:#3a3a44"],
    ["top:shirt:#a89878", "armour:leather", "bottom:kilt:#3a5a3a", "feet:boots", "belt"],
    ["top:longsleeve:#6a5a4a", "armour:chain:iron", "bottom:pants:brown", "feet:boots", "top:cloak:#6a2a2a"],
    ["top:shirt:white", "bottom:skirt:blue", "feet:sandals", "top:cloak:#2a4a3a", "hood:#2a4a3a"],
]


def _body(bt: str) -> dict:
    return {"body_type": bt, "parts": [{"item": "body", "color": "light"},
                                       {"item": "heads_human_child" if bt == "child" else
                                        "heads_human_female" if bt in ("female", "pregnant") else "heads_human_male"}]}


def compose(tags, spec: dict, row: str, direction: str, col: int) -> list:
    """Body + head (LPC) and the generated clothes, stacked by z: what character.frame does once wired."""
    q = [(z, rel, prs, n, None) for z, rel, prs, n in lpc.layers(spec, row)]
    q += [(z, None, None, 64, im) for z, im in layers(tags, spec, row, direction, col)]
    di = 0 if row in lpc.ONE_ROW else lpc.DIRS.index(direction)
    img = [[(0, 0, 0, 0)] * 64 for _ in range(64)]
    for z, rel, prs, n, im in sorted(q, key=lambda t: t[0]):
        px = im if im is not None else lpc._crop(rel, col * n, di * n, n)
        if px is not None:
            lpc.over(img, lpc.recolour(px, prs) if prs else px)
    return img


def preview(path: Path, zoom: int = 3) -> None:
    from PIL import Image, ImageDraw
    cells = [("male", "down"), ("female", "right"), ("muscular", "up"), ("teen", "left"), ("pregnant", "down"),
             ("child", "right"), ("female", "down")]
    strips = [("walk", "right", 9), ("slash", "down", 6), ("spellcast", "left", 7), ("thrust", "right", 8)]
    cw = 64 * zoom
    rows = len(OUTFITS) + 2 * len(strips)
    im = Image.new("RGBA", (max(len(cells), 9) * cw, rows * (cw + 14)), (60, 62, 74, 255))
    dr = ImageDraw.Draw(im)

    def put(px, i, j):
        f = Image.new("RGBA", (64, 64))
        f.putdata([p for line in px for p in line])
        im.alpha_composite(f.resize((cw, cw), Image.NEAREST), (j * cw, i * (cw + 14)))
    for i, tags in enumerate(OUTFITS):
        for j, (bt, d) in enumerate(cells):
            put(compose(tags, _body(bt), "walk", d, 0 if j % 2 else 2), i, j)
        dr.text((4, i * (cw + 14) + cw), " ".join(tags), fill=(235, 235, 235, 255))
    for k, (row, d, n) in enumerate(strips):
        for s, tags in enumerate((OUTFITS[3], OUTFITS[6])):
            i = len(OUTFITS) + 2 * k + s
            for c in range(n):
                put(compose(tags, _body("female" if s == 0 else "male"), row, d, c), i, c)
            dr.text((4, i * (cw + 14) + cw), f"{row} {d}: " + " ".join(tags), fill=(235, 235, 235, 255))
    im.save(path)


def _cols(bt: str, row: str) -> int:
    for _, rel, _, n in lpc.layers({"body_type": bt, "parts": [{"item": "body"}]}, row):
        s = lpc._sheet(rel)
        if s:
            return s[0] // n
    return 0


def check(full: bool = True) -> None:
    o, ign = parse(("top:robe:purple", "top:vest", "bottom:kilt:#123456", "armour:plate:gold", "feet:bare", "belt",
                    "hood:red", "trims:gold", "top:toga", "bottom:pants:plaidish", "armour:mithril", "feet:boots:x:y",
                    "trims", "cape:red", "frobnicate"))
    assert set(o["tops"]) == {"robe", "vest"} and o["bottom"] == ("kilt", "#123456") and o["armour"] == ("plate", "gold")
    assert ign == ["top:toga", "bottom:pants:plaidish", "armour:mithril", "feet:boots:x:y", "trims", "cape:red",
                   "frobnicate"], ign
    assert ramp_of("steel") and ramp_of("navy") and ramp_of("#abcdef") and ramp_of("oak") and not ramp_of("plaidish")
    everything = ["top:longsleeve", "top:vest", "top:coat", "top:cloak", "armour:plate", "bottom:skirt", "feet:boots",
                  "belt", "sash", "hood", "trims:gold"]
    flowing = ["top:robe", "top:dress", "top:tunic", "armour:chain", "armour:leather", "bottom:kilt", "bottom:shorts",
               "bottom:pants", "feet:sandals", "feet:shoes", "top:shirt"]
    for bt in BODIES:
        spec = _body(bt)
        for tags in OUTFITS:                                     # every outfit renders on every body
            got = layers(tags, spec, "walk", "down", 0)
            assert got and all(len(im) == 64 and all(len(r) == 64 for r in im) for _, im in got), (bt, tags)
            assert sum(1 for _, im in got for r in im for p in r if p[3]) > 150, (bt, tags)
        rows = lpc.ROW_Y if full else ("walk", "slash")
        for row in rows:                                        # every animation + direction stays in bounds
            for d in ((lpc.DIRS[0],) if row in lpc.ONE_ROW else lpc.DIRS):
                for c in range(_cols(bt, row)):
                    R = regions(bt, "body", row, d, c)
                    if R is None:
                        continue
                    xs, ys = [x for x, _ in R["idx"]], [y for _, y in R["idx"]]
                    x0, x1, y0, y1 = min(xs) - 12, max(xs) + 12, min(ys) - 3, max(ys) + 1
                    for tags in (everything, flowing):
                        for z, im in layers(tags, spec, row, d, c):
                            if z == EXTRAS["hood"]:
                                continue
                            for y, r in enumerate(im):
                                if any(p[3] for p in r):
                                    on = [x for x, p in enumerate(r) if p[3]]
                                    assert y0 <= y <= y1 and x0 <= on[0] and on[-1] <= x1, (bt, row, d, c, z, y, on)
    # the fixes: an arm over the torso is cut back to the torso's width; sitting legs are legs, not shirt
    ref = _torso_ref("male", "body", "walk", "right")
    R = regions("male", "body", "walk", "right", 1)
    assert R["tx1"] - R["tx0"] <= ref[0] + 2 and sum(v == "A" for v in R["lab"].values()) > 20
    for row, d, c in (("sit", "right", 0), ("hurt", "down", 3)):
        R = regions("male", "body", row, d, c)
        assert R["folded"] and sum(v == "L" for v in R["lab"].values()) > 60, (row, d, c)
    # skeletons wear solid cloth; a hood leaves a minotaur's horns out
    skel = {"body_type": "male", "parts": [{"item": "body_skeleton"}, {"item": "heads_skeleton"}]}
    n = lambda s: sum(p[3] > 0 for _, im in layers(["top:longsleeve"], s, "walk", "down", 0) for r in im for p in r)  # noqa: E731
    assert n(skel) == n(_body("male"))
    mino = {"body_type": "male", "parts": [{"item": "body"}, {"item": "heads_minotaur"}]}
    assert layers(["hood"], mino, "walk", "down", 0)[0][1] == layers(["hood"], _body("male"), "walk", "down", 0)[0][1]
    print("cloth check ok")


if __name__ == "__main__":
    if sys.argv[1:2] == ["extract"]:
        print(len(extract()), "leg tables ->", LEGS)
    elif sys.argv[1:2] == ["check"]:
        check("quick" not in sys.argv)
    else:
        out = HERE / "out"
        out.mkdir(exist_ok=True)
        preview(out / "clothes.png")
        print("written:", out / "clothes.png")
