"""Hand anchors: where and at what angle a held thing sits in every LPC animation frame.

LPC ships no such data (every weapon is a hand-drawn sheet), so we measure it once from template weapons' own
sheets and save anchors.json. With anchors, ANY weapon drawn by weapon.py can be placed on any frame.

    python spritegen/anchors.py            extract -> spritegen/anchors.json, print a summary
    python spritegen/anchors.py check      self-check of the maths

Four grips ("sets"):
  hand  one-handed: arming sword (walk, idle, combat_idle, hurt, slash, backslash, halfslash) + dagger (thrust)
  pole  long shafts: spear (walk, hurt, thrust) + simple staff (spellcast) + halberd (slash)
  bow   the bow hand: normal bow (walk, shoot, hurt)
  off   the other hand (shield arm): spartan shield (walk, slash, thrust, spellcast, shoot, hurt)
Per frame: {"x", "y": the origin point in 64-px body-frame coordinates, "a": angle toward the tip in degrees
(0 = right, 90 = down, screen coordinates), "s": drawn length / reference length (perspective), "b": True when
drawn behind the body}. The origin is the guard (hand), the shaft's butt end (pole, "o": "butt"), the bow's middle
(bow; "a" = where the arrow points) or the shield's middle (off; plus "w", "h": the shield's drawn size, which
carries the turn of the arm). "r": 1 = the pose was worked out from neighbour frames. null = nothing in that frame.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "python"))
from rpgtui.art import lpc  # noqa: E402

W = "weapon/sword/arming/"
D = "weapon/sword/dagger/"
P = "weapon/polearm/spear/"
H = "weapon/polearm/halberd/"
M = "weapon/magic/simple/"
B = "weapon/ranged/bow/normal/"
S = "shield/spartan/"
ARM_HILT = {(46, 37, 51), (15, 18, 24)}                     # the arming sword's hilt / outline colour
ARM_CORE = ARM_HILT | {(77, 74, 93), (114, 107, 126)}       # the sword itself; a swing's pale trail has none of these
DAG_GRIP = {(114, 62, 42), (65, 30, 5)}
SPEAR_TIP = {(134, 126, 127), (196, 181, 159), (177, 153, 152), (77, 74, 93), (229, 230, 199)}
HALB_TIP = {(138, 170, 171), (74, 80, 87), (169, 201, 202)}
STAFF_TIP = {(125, 221, 221), (62, 173, 177), (171, 239, 240)}
BODY = (32.0, 40.0)   # body centre in the 64 px frame


def src(set_, row, fg, bg, n=64, one=False, kind="line", marker="hilt", marks=(), core=None, ref=None, frac=0.0,
        ref_from=None, shaft=False) -> dict:
    """One template row. kind: line (a weapon with two ends) | bow | box (a shield). marker = which end the marker
    colours sit at. core = the colours that count (None = every pixel). ref = full length in px (None = this row's
    own 90th percentile, or ref_from = (fg, bg, n) of a calmer row of the same weapon). frac = origin's share of
    the length from the hilt end."""
    return {"set": set_, "row": row, "fg": fg, "bg": bg, "n": n, "one": one, "kind": kind, "marker": marker,
            "marks": set(marks), "core": core, "ref": ref, "frac": frac, "ref_from": ref_from, "shaft": shaft}


ARM = dict(marker="hilt", marks=ARM_HILT, core=ARM_CORE, ref=20.0, frac=0.27)
SOURCES = [
    src("hand", "walk", W + "universal/fg/walk/steel.png", W + "universal/bg/walk/steel.png", **ARM),
    src("hand", "idle", W + "universal/fg/idle/steel.png", W + "universal/bg/idle/steel.png", **ARM),
    src("hand", "combat_idle", W + "universal/fg/combat_idle/steel.png", W + "universal/bg/combat_idle/steel.png", **ARM),
    src("hand", "hurt", W + "universal/fg/hurt/steel.png", W + "universal/bg/hurt/steel.png", one=True, **ARM),
    src("hand", "slash", W + "attack_slash/fg/steel.png", W + "attack_slash/bg/steel.png", 128, **ARM),
    src("hand", "backslash", W + "attack_backslash/fg/steel.png", W + "attack_backslash/bg/steel.png", 128, **ARM),
    src("hand", "halfslash", W + "attack_halfslash/fg/steel.png", W + "attack_halfslash/bg/steel.png", 128, **ARM),
    src("hand", "thrust", D + "thrust/dagger.png", None, marks=DAG_GRIP, frac=0.38),
    src("pole", "walk", P + "walk/foreground.png", P + "walk/background.png", marker="tip", marks=SPEAR_TIP),
    src("pole", "hurt", P + "hurt/foreground.png", P + "hurt/background.png", one=True, marker="tip", marks=SPEAR_TIP),
    src("pole", "thrust", P + "thrust/foreground.png", P + "thrust/background.png", marker="tip", marks=SPEAR_TIP),
    src("pole", "spellcast", M + "foreground/spellcast/simple.png", M + "background/spellcast/simple.png", marker="tip", marks=STAFF_TIP),
    src("pole", "slash", H + "attack_slash/halberd.png", H + "attack_slash/behind/halberd.png", 192, marker="tip",
        marks=HALB_TIP, shaft=True, ref_from=(H + "walk/halberd.png", H + "behind/walk/halberd.png", 64)),
    src("bow", "walk", B + "walk/foreground.png", B + "walk/background.png", 128, kind="bow"),
    src("bow", "shoot", B + "universal/shoot/foreground.png", B + "universal/shoot/background.png", kind="bow"),
    src("bow", "hurt", B + "universal/hurt/foreground.png", B + "universal/hurt/background.png", one=True, kind="bow"),
] + [src("off", r, S + f"fg/{r}/spartan.png", S + f"bg/{r}/spartan.png", one=r == "hurt", kind="box")
     for r in ("walk", "slash", "thrust", "spellcast", "shoot", "hurt")]


def axis(pts: list[tuple[float, float]]) -> tuple[float, float, float, float]:
    """(cx, cy, ux, uy): centroid + unit principal axis of a point set (2x2 PCA, closed form)."""
    n = len(pts)
    cx, cy = sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n
    sxx = sum((p[0] - cx) ** 2 for p in pts)
    syy = sum((p[1] - cy) ** 2 for p in pts)
    sxy = sum((p[0] - cx) * (p[1] - cy) for p in pts)
    t = 0.5 * math.atan2(2 * sxy, sxx - syy)
    return cx, cy, math.cos(t), math.sin(t)


def lay(pix: list[tuple[int, int, bool, bool]], marker: str = "hilt", shaft: bool = False) -> dict | None:
    """The weapon's line in one frame: hilt end, unit direction hilt -> tip, length, behind flag.
    pix = (x, y, has a marker colour, is on the behind layer); marker = which end the marker colours sit at."""
    every = pix
    if shaft:                                                  # the head's colours are also the swing trail's: measure the
        pix = [p for p in pix if not p[2]]                     # line on the shaft alone, use the marks only to find the tip end
    if len(pix) < 5:
        return None
    cx, cy, ux, uy = axis([(x, y) for x, y, *_ in pix])
    proj = [((x - cx) * ux + (y - cy) * uy, m) for x, y, m, _ in pix]
    lo, hi = min(p for p, _ in proj), max(p for p, _ in proj)
    length = hi - lo + 1
    marked = [(x - cx) * ux + (y - cy) * uy for x, y, m, _ in every if m]
    if shaft and marked:
        if sum(marked) / len(marked) < (lo + hi) / 2:
            ux, uy, lo, hi = -ux, -uy, -hi, -lo
        return {"hx": cx + ux * lo, "hy": cy + uy * lo, "ux": ux, "uy": uy, "len": length,
                "b": sum(1 for *_, b in pix if b) * 2 > len(pix), "mx": None, "my": None}

    def score(end: float) -> float:
        marks = sum(1 for p, m in proj if m and abs(p - end) <= max(4.0, 0.3 * length))
        far = math.hypot(cx + ux * end - BODY[0], cy + uy * end - BODY[1])
        return marks - 0.25 * far if marker == "hilt" else marks + 0.1 * far
    hi_is_marked = score(hi) > score(lo)
    if hi_is_marked == (marker == "hilt"):                  # the hilt is at the +axis end: flip to run hilt -> tip
        ux, uy, lo, hi = -ux, -uy, -hi, -lo
    marked = [(x, y) for x, y, m, _ in pix if m]
    return {"hx": cx + ux * lo, "hy": cy + uy * lo, "ux": ux, "uy": uy, "len": length,
            "b": sum(1 for *_, b in pix if b) * 2 > len(pix),
            "mx": sum(x for x, _ in marked) / len(marked) if marked else None,
            "my": sum(y for _, y in marked) / len(marked) if marked else None}


def lay_bow(pix: list) -> dict | None:
    """A bow: its middle, the way the arrow points (across the bow, away from the body), its height."""
    if len(pix) < 5:
        return None
    cx, cy, ux, uy = axis([(x, y) for x, y, *_ in pix])
    proj = [(x - cx) * ux + (y - cy) * uy for x, y, *_ in pix]
    ax, ay = -uy, ux                                           # across the bow
    if ax * (cx - BODY[0]) + ay * (cy - BODY[1]) < 0:
        ax, ay = -ax, -ay
    return {"hx": cx, "hy": cy, "ux": ax, "uy": ay, "len": max(proj) - min(proj) + 1,
            "b": sum(1 for *_, b in pix if b) * 2 > len(pix), "mx": None, "my": None}


def lay_box(pix: list) -> dict | None:
    """A shield: its middle and drawn size."""
    if len(pix) < 5:
        return None
    xs, ys = [p[0] for p in pix], [p[1] for p in pix]
    return {"x": (min(xs) + max(xs) + 1) / 2, "y": (min(ys) + max(ys) + 1) / 2, "w": max(xs) - min(xs) + 1,
            "h": max(ys) - min(ys) + 1, "a": 0.0, "s": 1.0, "b": sum(1 for *_, b in pix if b) * 2 > len(pix)}


def anchor(ln: dict, ref: float, frac: float, butt: bool) -> dict:
    s = ln["len"] / ref
    hx, hy = ln["hx"], ln["hy"]
    if ln["b"] and s < 0.6 and frac:                          # mostly hidden by the body: trust the tip, assume full length
        hx, hy = hx + ln["ux"] * (ln["len"] - ref), hy + ln["uy"] * (ln["len"] - ref)
        s, length = 1.0, ref
    else:
        length = ln["len"]
    out = {"x": round(hx + ln["ux"] * frac * length, 1), "y": round(hy + ln["uy"] * frac * length, 1),
           "a": round(math.degrees(math.atan2(ln["uy"], ln["ux"])) % 360, 1), "s": round(min(max(s, 0.5), 2.0), 2),
           "b": ln["b"]}
    if butt:
        out["o"] = "butt"
    if ln.get("r"):
        out["r"] = 1
    return out


def pixels(sc: dict, d: int, c: int, fg=None, bg=None, n=None) -> list[tuple[int, int, bool, bool]]:
    """One frame's weapon pixels of a source, in body-frame coordinates."""
    n = n or sc["n"]
    off = (n - 64) // 2
    out = []
    for rel, behind in ((fg or sc["fg"], False), (bg if fg else sc["bg"], True)):
        sheet = lpc._sheet(rel) if rel else None
        if sheet is None:
            continue
        w, h, px = sheet
        if (c + 1) * n > w or (d + 1) * n > h:
            continue
        for y in range(n):
            r = px[d * n + y]
            for x in range(n):
                p = r[c * n + x]
                if p[3] and (sc["core"] is None or p[:3] in sc["core"]):
                    out.append((x - off, y - off, p[:3] in sc["marks"], behind))
    return out


def _p90(lines: list) -> float:
    ls = sorted(ln["len"] for line in lines for ln in line if ln)
    return ls[int(0.9 * (len(ls) - 1))] if ls else 20.0


def _turn(a: float, b: float) -> float:
    return (b - a + 180) % 360 - 180


def unsmear(line: list, ref: float) -> None:
    """A frame whose "weapon" is over 2.4x its length is a swing smear, not a pose. Work its pose out: the hand from
    the smear's own hilt-coloured pixels when it has some, the angle by carrying on the turn of the two nearest real
    frames, the length from the nearest real frame."""
    for i, ln in enumerate(line):
        if not ln or ln["len"] <= 2.4 * ref:
            continue
        ok = sorted((j for j, o in enumerate(line) if o and o["len"] <= 2.4 * ref and not o.get("r")),
                    key=lambda j: (abs(j - i), -j))
        if not ok:
            line[i] = None
            continue
        near = line[ok[0]]
        ang = math.atan2(near["uy"], near["ux"])
        if len(ok) > 1 and (ok[0] - i) * (ok[1] - i) > 0:      # both on one side: extrapolate the turn
            nxt = line[ok[1]]
            step = _turn(math.degrees(math.atan2(nxt["uy"], nxt["ux"])), math.degrees(ang)) / (ok[0] - ok[1])
            ang = math.radians(math.degrees(ang) + step * (i - ok[0]))
        ux, uy = math.cos(ang), math.sin(ang)
        hx, hy = near["hx"], near["hy"]
        if ln["mx"] is not None:                               # the smear still shows the hilt: the hand is there
            hx, hy = ln["mx"] - ux * 0.14 * near["len"], ln["my"] - uy * 0.14 * near["len"]
        line[i] = {**near, "hx": hx, "hy": hy, "ux": ux, "uy": uy, "r": 1}


def extract() -> dict:
    sets: dict = {}
    refs: dict = {}                                            # the template's full length in px, per set and row
    for sc in SOURCES:
        sheet = lpc._sheet(sc["fg"]) or (lpc._sheet(sc["bg"]) if sc["bg"] else None)
        if sheet is None:
            continue
        w, h = sheet[:2]
        n = sc["n"]
        dirs, cols = (1 if sc["one"] else h // n), w // n
        if sc["kind"] == "box":
            sets.setdefault(sc["set"], {})[sc["row"]] = [
                [(lambda b: b and {k: (round(v, 1) if isinstance(v, float) else v) for k, v in b.items()})(
                    lay_box(pixels(sc, d, c))) for c in range(cols)] for d in range(dirs)]
            continue
        one = lay_bow if sc["kind"] == "bow" else (lambda px: lay(px, sc["marker"], sc["shaft"]))
        lines = [[one(pixels(sc, d, c)) for c in range(cols)] for d in range(dirs)]
        ref = sc["ref"]
        if ref is None and sc["ref_from"]:
            fg, bg, rn = sc["ref_from"]
            rw, rh = lpc._sheet(fg)[:2]
            ref = _p90([[one(pixels(sc, d, c, fg, bg, rn)) for c in range(rw // rn)] for d in range(rh // rn)])
        ref = ref or _p90(lines)
        refs.setdefault(sc["set"], {})[sc["row"]] = round(ref, 1)
        for line in lines:
            unsmear(line, ref)
        sets.setdefault(sc["set"], {})[sc["row"]] = [[anchor(ln, ref, sc["frac"], sc["set"] == "pole") if ln else None
                                                      for ln in line] for line in lines]
    # one-handed thrust facing up: the template dagger is hidden behind the body there. Facing up is facing down seen
    # from behind: the hand swaps sides and the weapon points the other way, behind the body.
    th = sets.get("hand", {}).get("thrust")
    if th and not any(th[0]):
        th[0] = [f and {**f, "x": round(64 - f["x"], 1), "a": round((f["a"] + 180) % 360, 1), "b": True, "r": 1}
                 for f in th[2]]
    return {"sets": sets, "ref": refs}


def load() -> dict:
    return json.loads((HERE / "anchors.json").read_text(encoding="utf-8"))


def check() -> None:
    # a sword lying hilt (marked) at the left near the body, tip at the right: angle 0, guard a quarter along
    pix = [(x, 40, x < 34, False) for x in range(30, 50)] + [(x, 41, False, False) for x in range(34, 50)]
    m = anchor(lay(pix), 20.0, 0.27, False)
    assert (m["a"] < 3 or m["a"] > 357) and 34 <= m["x"] <= 37 and abs(m["s"] - 1) < 0.05 and not m["b"], m
    pix = [(40, y, y > 52, False) for y in range(34, 56)]       # hilt at the bottom, tip up: 270 degrees
    assert abs(anchor(lay(pix), 20.0, 0.27, False)["a"] - 270) < 3
    pix = [(x, 30, x > 54, True) for x in range(20, 60)]        # a spear: marked TIP at the right, origin = the butt
    m = anchor(lay(pix, "tip"), 40.0, 0.0, True)
    assert m["o"] == "butt" and abs(m["x"] - 20) < 1 and (m["a"] < 3 or m["a"] > 357) and m["b"], m
    assert lay([(1, 1, True, False)]) is None
    bow = lay_bow([(50, y, False, False) for y in range(28, 52)])     # a bow right of the body: the arrow points right
    assert bow["ux"] > 0.99 and abs(bow["len"] - 24) < 1 and abs(bow["hy"] - 39.5) < 1, bow
    box = lay_box([(x, y, False, False) for x in range(10, 20) for y in range(30, 50)])
    assert (box["x"], box["y"], box["w"], box["h"]) == (15.0, 40.0, 10, 20), box
    # a smear between two real frames turning 30 degrees a frame: its angle carries the turn on, its hand = the hilt
    real = lambda deg: {"hx": 30.0, "hy": 40.0, "ux": math.cos(math.radians(deg)), "uy": math.sin(math.radians(deg)),   # noqa: E731
                        "len": 20.0, "b": False, "mx": None, "my": None}
    line = [{**real(0), "len": 60.0, "mx": 33.0, "my": 41.0}, real(30), real(60)]
    unsmear(line, 20.0)
    assert line[0]["r"] == 1 and abs(math.degrees(math.atan2(line[0]["uy"], line[0]["ux"]))) < 1 and 29 < line[0]["hx"] < 31
    print("anchors check ok")


if __name__ == "__main__":
    if sys.argv[1:2] == ["check"]:
        check()
    else:
        data = extract()
        (HERE / "anchors.json").write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
        for name, rows in data["sets"].items():
            for row, dirs in rows.items():
                print(name, row, [sum(1 for f in line if f) for line in dirs], "of", len(dirs[0]), "frames per direction")
