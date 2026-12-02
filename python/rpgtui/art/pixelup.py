"""Pixel-art upscalers for the "Pixel detail" setting (docs/features/lpc-art.md, "HD pixel pass").
Twin: rust/src/art/pixelup.rs (to port). Pure functions on grids (rows of hashable pixels: RGBA tuples, RGB tuples or
None); a pixel is only ever compared for equality, so both apps agree byte for byte.

    nearest(grid, d)    -> d x whole-pixel copies (the default: pixel art is never smoothed, test-issues round 1)
    scale2x(grid) -> 2x  (EPX / AdvMAME2x: smooths diagonals; only with the opt-in "smooth2" / "smooth4")
    scale4x(grid) -> 4x  (scale2x twice)
    upscale(grid, d)    d = 1 | 2 | 4, nearest unless SMOOTH
    factor(setting)     "native" | "hd2" | "hd4" | "smooth2" | "smooth4" -> 1 | 2 | 4 (anything else = 1)

DETAIL is the live setting (config `pixel_detail`, env RPGTUI_PIXEL_DETAIL); setup() sets it. Only the Sixel / HD band
uses it (stage.Stage.hd): half-blocks have no extra pixels to show, so they stay native.

Self-check (data/pixelup_vectors.json): python -m rpgtui.art.pixelup
"""
from __future__ import annotations

CHOICES = (("Native (1x)", "native"), ("HD 2x (crisp)", "hd2"), ("HD 4x (crisp)", "hd4"),
           ("Smooth 2x (Scale2x)", "smooth2"), ("Smooth 4x (Scale4x)", "smooth4"))
DETAIL = 1
SMOOTH = False


def factor(setting: str | None) -> int:
    return {"hd2": 2, "hd4": 4, "smooth2": 2, "smooth4": 4}.get((setting or "").strip().lower(), 1)


def smooth(setting: str | None) -> bool:
    return (setting or "").strip().lower().startswith("smooth")


def choice(setting: str | None) -> str:
    """The CHOICES value a config setting shows as (blank / unknown = native)."""
    s = (setting or "").strip().lower()
    return s if s in dict((v, k) for k, v in CHOICES) else "native"


def setup(setting: str | None) -> None:
    global DETAIL, SMOOTH
    DETAIL, SMOOTH = factor(setting), smooth(setting)


def nearest(g: list, d: int) -> list:
    """Each pixel -> a d x d block of itself (whole-number nearest neighbour: nothing invented, nothing blurred)."""
    return [[p for p in row for _ in range(d)] for row in g for _ in range(d)] if d > 1 else g


def scale2x(g: list) -> list:
    """EPX: each pixel P -> 2x2. With A up, B right, C left, D down (an edge repeats P):
    top-left = A if C==A, C!=D, A!=B; top-right = B if A==B, A!=C, B!=D;
    bottom-left = C if D==C, D!=B, C!=A; bottom-right = D if B==D, B!=A, D!=C; else P."""
    h, w = len(g), len(g[0]) if g else 0
    out = []
    for y in range(h):
        row, up, dn = g[y], g[y - 1] if y else g[y], g[y + 1] if y + 1 < h else g[y]
        r0, r1 = [], []
        for x in range(w):
            p, a, d = row[x], up[x], dn[x]
            c = row[x - 1] if x else p
            b = row[x + 1] if x + 1 < w else p
            r0 += [a if c == a and c != d and a != b else p, b if a == b and a != c and b != d else p]
            r1 += [c if d == c and d != b and c != a else p, d if b == d and b != a and d != c else p]
        out += [r0, r1]
    return out


def scale4x(g: list) -> list:
    return scale2x(scale2x(g))


def epx(g: list, d: int) -> list:
    return scale4x(g) if d == 4 else scale2x(g) if d == 2 else g


def upscale(g: list, d: int) -> list:
    return epx(g, d) if SMOOTH else nearest(g, d)


def demo() -> None:
    import hashlib
    import json
    from pathlib import Path
    v = json.loads((Path(__file__).parent.parent / "data" / "pixelup_vectors.json").read_text(encoding="utf-8"))
    for c in v["cases"]:
        g = [[None if ch == "." else ch for ch in r] for r in c["in"]]
        for d, key in ((2, "x2"), (4, "x4")):
            got = ["".join("." if p is None else p for p in r) for r in epx(g, d)]
            assert got == c[key], (c["note"], d, got)
    assert (factor("hd2"), factor("HD4"), factor(""), factor("native"), factor("x"), factor("smooth4")) == (2, 4, 1, 1, 1, 4)
    assert nearest([["a", None]], 2) == [["a", "a", None, None]] * 2 and upscale([["a"]], 4) == [["a"] * 4] * 4
    assert (smooth("hd2"), smooth("Smooth2"), choice(""), choice("hd4"), choice("x")) == (False, True, "native", "hd4", "native")
    from . import lpc
    if lpc.available():   # a composed LPC frame: the bytes the Rust twin must give
        px = lpc.frame(lpc.RECIPE["A"])
        for d in (2, 4):
            up = epx(px, d)
            assert len(up) == 64 * d and len(up[0]) == 64 * d
            got = hashlib.sha256(bytes(v for r in up for p in r for v in p)).hexdigest()
            assert got == v[f"recipe_A_x{d}_sha256"], (d, got)
    print(f"pixelup ok — {len(v['cases'])} grid vectors x2 / x4" + (", LPC recipe A hashes" if lpc.available() else ""))


if __name__ == "__main__":
    demo()
