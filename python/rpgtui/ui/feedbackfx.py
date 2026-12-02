"""Classic feedback FX: item-get pop-up, chest opening, rank-up fanfare, quest complete, title earned, standing
up / down, party join. Spec: docs/features/feedback-fx.md (row "Classic feedback FX" of rpg-flavors.md).

Code-drawn like the corner loaders (loaderart Canvas, INTEGER MATH ONLY; rust/src/ui/feedbackfx.rs ports this line
for line, pixel-identical by Canvas.digest vectors). Two native sizes, never a shrink of each other:
SB 32x16 (half-block: 32 cols x 8 rows) and HD 128x64 (Sixel, the same box 1:1). Shapes are convex polygons
in SB units scaled by u (1 SB, 4 HD) and drawn at that size; 1px details (outline, glints, ray width) stay 1-3px.

frame(kind, tick, rarity, seed, hd) -> Canvas; LEN ticks at 12 fps (~1.2 s), frame(t >= LEN) holds the last
frame. Skippable: the caller just stops asking. trigger(event) maps a code event to {kind, rarity, head, line,
color} (or None). Colours: FXPAL = loaderart.LPAL + a purple ramp for epic (indices 59..62).
"""
from __future__ import annotations

from ..art.loaderart import LP, LPAL, T, Canvas, Lcg, div, icos, isin, ring

SW, SH = 32, 16
HW, HH = 128, 64
LEN = 14
KINDS = ("item", "chest", "level", "quest", "title", "rep_up", "rep_down", "join")
RARITIES = ("common", "uncommon", "rare", "epic", "legendary")
_X = [("PU0", "#e6b4ff"), ("PU1", "#a45ad8"), ("PU2", "#5e2c8e"), ("PU3", "#341848")]
FXPAL = LPAL + [h for _, h in _X]
C = {**LP, **{n: len(LPAL) + i for i, (n, _) in enumerate(_X)}}
RAMPS = {"common": ("FE0", "FE1", "FE2", "FE3"), "uncommon": ("GR0", "GR1", "GR2", "LF3"),
         "rare": ("BL0", "BL1", "BL2", "INK1"), "epic": ("PU0", "PU1", "PU2", "PU3"),
         "legendary": ("AU0", "AU1", "AU2", "AU3"), "red": ("RD0", "RD1", "RD2", "RD3")}
TONE = {"level": "legendary", "quest": "legendary", "title": "legendary", "rep_up": "uncommon",
        "rep_down": "red", "join": "red"}
POP = (2, 5, 8, 10, 9)   # icon scale /8 on ticks 0..4, then 8
RISE = (12, 8, 4, 0, -2, -1, 0)   # rank-up arrow y offset (SB px) on ticks 0..6, then 0
SHAKE = (0, 1, -1, 1)

# icon parts: (convex polygon in SB units around the icon centre, ramp index or colour name)
GEM = [([(-3, -4), (3, -4), (5, -1), (-5, -1)], 1), ([(-1, -4), (1, -4), (2, -1), (-2, -1)], 0),
       ([(-5, -1), (5, -1), (0, 5)], 2), ([(-5, -1), (-1, -1), (0, 5)], 1)]
ARROW = [([(0, -6), (6, 0), (-6, 0)], 1), ([(0, -6), (0, 0), (-6, 0)], 0),
         ([(-2, 0), (2, 0), (2, 6), (-2, 6)], 2), ([(-2, 0), (0, 0), (0, 6), (-2, 6)], 1)]
PALE_ARROW = [(p, "PA0" if s < 2 else "PA2") for p, s in ARROW]
SCROLL = [([(-5, -4), (5, -4), (5, 4), (-5, 4)], "PA1"), ([(-5, -4), (-3, -4), (-3, 4), (-5, 4)], "PA0"),
          ([(-3, -2), (3, -2), (3, -1), (-3, -1)], "PA3"), ([(-3, 1), (1, 1), (1, 2), (-3, 2)], "PA3"),
          ([(-6, -6), (6, -6), (6, -3), (-6, -3)], "PA2"), ([(-6, 3), (6, 3), (6, 6), (-6, 6)], "PA2")]
CROWN = [([(-6, -1), (6, -1), (6, 3), (-6, 3)], 1), ([(-6, -1), (-6, -5), (-3, -1)], 0),
         ([(-3, -1), (0, -6), (3, -1)], 0), ([(3, -1), (6, -5), (6, -1)], 1), ([(-6, 2), (6, 2), (6, 3), (-6, 3)], 2),
         ([(-1, 0), (1, 0), (1, 2), (-1, 2)], "RD1"), ([(-4, 0), (-3, 0), (-3, 2), (-4, 2)], "BL1"),
         ([(3, 0), (4, 0), (4, 2), (3, 2)], "BL1")]
SHIELD = [([(-5, -5), (5, -5), (5, 1), (0, 6), (-5, 1)], 2), ([(-5, -5), (0, -5), (0, 6), (-5, 1)], 1),
          ([(-5, -5), (5, -5), (5, -4), (-5, -4)], 0)]
HEART = [([(-6, 0), (-6, -2), (-4, -4), (-2, -4), (0, -2), (0, 5)], 1),
         ([(6, 0), (6, -2), (4, -4), (2, -4), (0, -2), (0, 5)], 2), ([(-5, -2), (-4, -3), (-3, -3), (-3, -2)], 0)]
CHEST = [([(-6, -1), (6, -1), (6, 4), (-6, 4)], "LE1"), ([(-6, 3), (6, 3), (6, 4), (-6, 4)], "LE2"),
         ([(-5, -1), (-3, -1), (-3, 4), (-5, 4)], "AU2"), ([(3, -1), (5, -1), (5, 4), (3, 4)], "AU2"),
         ([(-1, -1), (1, -1), (1, 1), (-1, 1)], "AU0")]
LID = [([(-6, -1), (-6, -3), (-5, -4), (5, -4), (6, -3), (6, -1)], "LE0"),
       ([(-5, -4), (-3, -4), (-3, -1), (-5, -1)], "AU1"), ([(3, -4), (5, -4), (5, -1), (3, -1)], "AU1")]
LID_OPEN = [([(-6, -1), (6, -1), (5, -5), (-5, -5)], "LE2"), ([(-5, -5), (5, -5), (5, -4), (-5, -4)], "LE0"),
            ([(-5, -1), (5, -1), (5, 0), (-5, 0)], "GL0")]
GAP = [([(-5, -2), (5, -2), (5, -1), (-5, -1)], "GL0")]
BEAM = [([(-4, -1), (4, -1), (7, -11), (-7, -11)], "GL1"), ([(-2, -1), (2, -1), (3, -11), (-3, -11)], "GL0")]
CHECK = [(-3, 0), (-1, 2), (3, -3)]


def _poly(c: Canvas, pts: list, col: int) -> None:
    """Fill a convex polygon (edge coordinates, any winding): every pixel whose centre is inside or on an edge."""
    n = len(pts)
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    for y in range(min(ys), max(ys)):
        for x in range(min(xs), max(xs)):
            pos = neg = False
            for i in range(n):
                (ax, ay), (bx, by) = pts[i], pts[(i + 1) % n]
                cr = (bx - ax) * (2 * y + 1 - 2 * ay) - (by - ay) * (2 * x + 1 - 2 * ax)
                pos, neg = pos or cr > 0, neg or cr < 0
            if not (pos and neg):
                c.set(x, y, col)


def _shape(c: Canvas, ox: int, oy: int, u: int, num: int, den: int, parts: list, ramp: list, flip: bool = False) -> None:
    """Icon parts scaled by u * num / den around (ox, oy); flip mirrors y (a down arrow)."""
    for pts, s in parts:
        col = ramp[s] if isinstance(s, int) else C[s]
        _poly(c, [(ox + div(x * u * num, den), oy + div((-y if flip else y) * u * num, den)) for x, y in pts], col)


def _glint(c: Canvas, ox: int, oy: int, u: int, k: int) -> None:
    if k >= 5:
        c.rect(ox + div(-3 * u * k, 8), oy + div(-3 * u * k, 8), 1 if u == 1 else 2, 1 if u == 1 else 2, C["FE0"])


def _ellipse_pt(cx: int, cy: int, r: int, a: int) -> tuple[int, int]:
    """Point at angle a (64ths) on the 2:1 ellipse of radius r (x stretched to fill the wide box)."""
    return cx + div(2 * r * icos(a), 256), cy + div(r * isin(a), 256)


def _burst(c: Canvas, cx: int, cy: int, a: int, u: int, ramp: list) -> None:
    """Expanding ring on ages 0..2."""
    if not 0 <= a <= 2:
        return
    for r in ((4 + 3 * a) * u,) + (((4 + 3 * a) * u - 1,) if u > 1 else ()):
        for j in range(32):
            (x0, y0), (x1, y1) = _ellipse_pt(cx, cy, r, 2 * j), _ellipse_pt(cx, cy, r, 2 * j + 2)
            c.line(x0, y0, x1, y1, ramp[a])


def _rays(c: Canvas, cx: int, cy: int, a: int, t: int, u: int, ramp: list, seed: int) -> None:
    """Rotating rays growing out from radius 5, fading on the last ticks."""
    if a < 0:
        return
    n, rem = (8 if u == 1 else 12), LEN - 1 - t
    r0, r1 = 5 * u, (6 + 2 * min(a, 4)) * u
    for i in range(n):
        if rem == 0 and i % 2:
            continue
        col = ramp[i % 2] if rem >= 3 else ramp[2] if rem >= 1 else ramp[3]
        ang = div(i * 64, n) + a + seed % 8
        (x0, y0), (x1, y1) = _ellipse_pt(cx, cy, r0, ang), _ellipse_pt(cx, cy, r1, ang)
        c.line(x0, y0, x1, y1, col)
        if u > 1:
            c.line(x0 + 1, y0, x1 + 1, y1, col)


def _spark(c: Canvas, x: int, y: int, a: int, u: int, ramp: list) -> None:
    """Twinkle of age 0..3: dot, cross, fading cross, dot."""
    if not 0 <= a <= 3:
        return
    arm = (0, 1, 1, 0)[a] * (1 if u == 1 else 3)
    col = ramp[(0, 0, 1, 2)[a]]
    for d in range(1, arm + 1):
        c.set(x - d, y, col)
        c.set(x + d, y, col)
        c.set(x, y - d, col)
        c.set(x, y + d, col)
    c.set(x, y, C["FE0"] if a < 3 else col)


def _check(c: Canvas, ox: int, oy: int, u: int, t: int) -> None:
    """Quest tick mark, drawn stroke by stroke on ticks 5..8."""
    if t < 5:
        return
    p = [(ox + x * u, oy + y * u) for x, y in CHECK]
    mid = lambda a, b: (div(a[0] + b[0], 2), div(a[1] + b[1], 2))   # noqa: E731
    segs = [(p[0], mid(p[0], p[1]))] if t == 5 else [(p[0], p[1])]
    segs += [(p[1], mid(p[1], p[2]))] if t == 7 else [(p[1], p[2])] if t >= 8 else []
    for (x0, y0), (x1, y1) in segs:
        if u > 1:
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    c.line(x0 + dx, y0 + dy, x1 + dx, y1 + dy, C["GR2"])
        c.line(x0, y0, x1, y1, C["GR1"] if u == 1 else C["GR0"])


def frame(kind: str, tick: int, rarity: str = "", seed: int = 0, hd: bool = False) -> Canvas:
    w, h, u = (HW, HH, 4) if hd else (SW, SH, 1)
    c, ic = Canvas(w, h), Canvas(w, h)
    if kind not in KINDS:
        return c
    t = min(max(tick, 0), LEN - 1)
    tone = (rarity if rarity in RARITIES else "common") if kind in ("item", "chest") else TONE[kind]
    ramp = [C[n] for n in RAMPS[tone]]
    cx, cy = w // 2, h // 2
    k = POP[t] if t < len(POP) else 8
    sh = SHAKE[t] * (1 if u == 1 else 2) if t < 4 else 0
    rng = Lcg(seed * 31 + KINDS.index(kind) + 1)
    b0 = {"chest": 7, "level": 3, "rep_down": -1}.get(kind, 0)
    sparks = [(1 + rng.below(30), 1 + rng.below(14), max(b0, 0) + 1 + rng.below(LEN - 4 - max(b0, 0)))
              for _ in range(6)]
    motes = [(rng.below(32), rng.below(8)) for _ in range(5)]
    chevs = [(2 + rng.below(28), rng.below(16)) for _ in range(4)]
    fy = 3 * u if kind == "chest" else cy

    # background
    if kind == "level" and t < 13:
        pw = min(t + 1, 4) if t < 10 else 1
        c.rect(cx - pw * u, 0, 2 * pw * u, h, C["GL1"])
        if t < 10:
            c.rect(cx - div(pw * u, 2), 0, pw * u, h, C["GL0"])
    if kind == "chest" and t >= 5:
        _shape(c, cx, 11 * u, u, 8, 8, BEAM if t < 11 else BEAM[1:], ramp)
    if kind == "rep_down":
        for x, y in motes:
            c.rect(x * u, (y + t) * u, max(1, u // 2), max(1, u // 2), C["G2"])
    if b0 >= 0 and t >= b0:
        _burst(c, cx, fy, t - b0, u, ramp)
        _rays(c, cx, fy, t - b0 - 2, t, u, ramp, seed)
        for x, y, b in sparks:
            _spark(c, x * u + u // 2, y * u + u // 2, t - b, u, ramp)
    if kind == "level" and t >= 1:
        for x, off in chevs:
            y, a = (15 - (2 * t + off) % 16) * u, 1 if u == 1 else 3
            c.line(x * u - a, y + a, x * u, y, C["AU0"])
            c.line(x * u, y, x * u + a, y + a, C["AU0"])

    # icon
    if kind == "item":
        _shape(ic, cx, cy, u, k, 8, GEM, ramp)
        _glint(ic, cx, cy, u, k)
    elif kind == "chest":
        ox, oy = cx + sh, 11 * u
        _shape(ic, ox, oy, u, 8, 8, CHEST, ramp)
        if t < 4:
            _shape(ic, ox, oy, u, 8, 8, LID, ramp)
        elif t == 4:
            _shape(ic, ox, oy - u, u, 8, 8, LID, ramp)
            _shape(ic, ox, oy, u, 8, 8, GAP, ramp)
        else:
            _shape(ic, ox, oy, u, 8, 8, LID_OPEN, ramp)
        if t >= 6:
            gy = oy + (-3, -5, -7, -8)[min(t - 6, 3)] * u
            _shape(ic, cx, gy, u, 5, 8, GEM, ramp)
            _glint(ic, cx, gy, u, 5)
    elif kind == "level":
        _shape(ic, cx, cy + (RISE[t] if t < len(RISE) else 0) * u, u, 8, 8, ARROW, ramp)
    elif kind == "quest":
        _shape(ic, cx, cy, u, k, 8, SCROLL, ramp)
        _check(ic, cx, cy, u, t)
    elif kind == "title":
        _shape(ic, cx, cy, u, k, 8, CROWN, ramp)
        if 6 <= t <= 9:
            s = (10 + (t - 6) * 6) * u
            for y in range(h):
                for x in range(w):
                    if ic.px[y][x] != T and 0 <= x + y - s < 2 * u:
                        ic.px[y][x] = C["FE0"]
    elif kind in ("rep_up", "rep_down"):
        ox = cx + sh if kind == "rep_down" else cx
        _shape(ic, ox, cy, u, k, 8, SHIELD, ramp)
        _shape(ic, ox, cy, u, k * 5, 64, PALE_ARROW, ramp, flip=kind == "rep_down")
        _glint(ic, ox, cy, u, k)
    else:   # join
        _shape(ic, cx, cy, u, k, 8, HEART, ramp)
        _glint(ic, cx, cy, u, k)

    ol = Canvas(w, h)
    ring(ic, ol, C["OUT"])
    c.over(ic)
    c.over(ol)
    return c


def rgb(i: int) -> tuple[int, int, int]:
    hx = FXPAL[i]
    return int(hx[1:3], 16), int(hx[3:5], 16), int(hx[5:7], 16)


# ---- code event -> effect ----
def _txt(v, n: int = 40) -> str:
    return " ".join(v.split())[:n] if isinstance(v, str) else ""


def trigger(ev) -> dict | None:
    """{"event": item_get|chest_open|level_up|quest_done|title_earned|rep_tier|party_join, ...payload}
    -> {kind, rarity, head, line, color} or None (unknown event / no tier change)."""
    if not isinstance(ev, dict):
        return None
    e, rar = ev.get("event"), _txt(ev.get("rarity")).lower()
    rar = rar if rar in RARITIES else "common"
    if e == "item_get":
        kind, head, line = "item", "ITEM GET", _txt(ev.get("name"))
    elif e == "chest_open":
        kind, head, line = "chest", "CHEST OPENED", _txt(ev.get("name"))
    elif e == "level_up":
        kind, head, line = "level", "RANK UP", _txt(" ".join([_txt(ev.get("archetype")), _txt(ev.get("rank"))]))
    elif e == "quest_done":
        kind, head, line = "quest", "QUEST COMPLETE", _txt(ev.get("title"))
    elif e == "title_earned":
        kind, head, line = "title", "TITLE EARNED", _txt(ev.get("title"))
    elif e == "rep_tier":
        a, b = ev.get("from"), ev.get("to")
        if type(a) is not int or type(b) is not int or a == b:
            return None
        kind, head = ("rep_up", "STANDING RISES") if b > a else ("rep_down", "STANDING FALLS")
        line = _txt(": ".join(x for x in (_txt(ev.get("faction")), _txt(ev.get("tier"))) if x))
    elif e == "party_join":
        kind, head, line = "join", "JOINED THE PARTY", _txt(ev.get("name"))
    else:
        return None
    if kind not in ("item", "chest"):
        rar = ""
    tone = rar or TONE[kind]
    return {"kind": kind, "rarity": rar, "head": head, "line": line, "color": FXPAL[C[RAMPS[tone][1]]]}


TRIGGER_CASES = [
    {"event": "item_get", "name": "  Moon   Blade ", "rarity": "Epic"},
    {"event": "item_get", "name": "Rope", "rarity": "shiny"},
    {"event": "chest_open", "name": "Sun Amulet", "rarity": "legendary"},
    {"event": "chest_open"},
    {"event": "level_up", "archetype": "Spellblade", "rank": "Journeyman"},
    {"event": "quest_done", "title": "The Lost Brother of the Northern Marsh Who Never Came Home Again"},
    {"event": "title_earned", "title": "Wolfsbane"},
    {"event": "rep_tier", "faction": "Iron Guild", "from": 18, "to": 26, "tier": "friendly"},
    {"event": "rep_tier", "faction": "Iron Guild", "from": -9, "to": -31, "tier": "hostile"},
    {"event": "rep_tier", "faction": "Iron Guild", "from": 5, "to": 5, "tier": "neutral"},
    {"event": "rep_tier", "from": True, "to": 3},
    {"event": "party_join", "name": "Ann Vey"},
    {"event": "party_join", "name": 7},
    {"event": "dance"},
    {"name": "x"},
]


def _cases() -> list[dict]:
    out = []
    for hd in (False, True):
        for kind in KINDS:
            rars = ("", "rare", "legendary") if kind in ("item", "chest") else ("",)
            for rar in rars:
                for tick in (0, 2, 4, 6, 9, 13):
                    out.append({"kind": kind, "tick": tick, "rarity": rar, "seed": 0, "hd": hd})
            out.append({"kind": kind, "tick": 8, "rarity": "epic", "seed": 7, "hd": hd})
    return out


if __name__ == "__main__":
    import json
    import sys
    from pathlib import Path

    vec = Path(__file__).parent.parent / "data" / "feedbackfx_vectors.json"
    cases = _cases()
    for cs in cases:
        a = frame(cs["kind"], cs["tick"], cs["rarity"], cs["seed"], cs["hd"])
        assert (a.w, a.h) == ((HW, HH) if cs["hd"] else (SW, SH))
        cs["digest"] = a.digest()
    for kind in KINDS:
        for hd in (False, True):
            last = frame(kind, LEN - 1, "", 3, hd).digest()
            assert frame(kind, LEN + 5, "", 3, hd).digest() == last, (kind, "hold")
            assert frame(kind, 9, "", 0, hd).digest() != frame(kind, 0, "", 0, hd).digest(), (kind, "animates")
            mid = frame(kind, 8, "", 0, hd)
            assert any(v != T for row in mid.px for v in row) and any(v == C["OUT"] for row in mid.px for v in row)
    assert frame("nope", 3).digest() == Canvas(SW, SH).digest()
    assert frame("item", 8, "epic").digest() != frame("item", 8, "rare").digest()
    assert len(FXPAL) == 63 and C["PU0"] == 59 and rgb(C["PU1"]) == (0xa4, 0x5a, 0xd8)
    trig = [{"event": ev, "want": trigger(ev)} for ev in TRIGGER_CASES]
    assert trig[0]["want"] == {"kind": "item", "rarity": "epic", "head": "ITEM GET", "line": "Moon Blade",
                               "color": "#a45ad8"}, trig[0]
    assert trig[9]["want"] is None and trig[10]["want"] is None and trig[13]["want"] is None
    assert trig[8]["want"]["kind"] == "rep_down" and len(trig[5]["want"]["line"]) == 40
    data = {"cases": cases, "triggers": trig}
    if "--write" in sys.argv:
        vec.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
        print(f"wrote {len(cases)} cases + {len(trig)} triggers -> {vec}")
    else:
        want = json.loads(vec.read_text(encoding="utf-8"))
        assert want == data, "vectors changed: run --write"
        print(f"{len(cases)} vectors + {len(trig)} triggers match")
    if "--png" in sys.argv:   # contact sheet for eyeballing: rows = kinds, cols = ticks, SB at 8x and HD at 2x
        from PIL import Image
        for hd, z in ((False, 8), (True, 2)):
            cw, chh = (HW, HH) if hd else (SW, SH)
            sheet = Image.new("RGB", (cw * z * LEN, chh * z * len(KINDS)), (0x1e, 0x14, 0x0d))
            for r, kind in enumerate(KINDS):
                for tk in range(LEN):
                    fr = frame(kind, tk, "epic" if kind == "item" else "legendary", 0, hd)
                    for y in range(chh):
                        for x in range(cw):
                            if fr.px[y][x] != T:
                                sheet.paste(rgb(fr.px[y][x]), (tk * cw * z + x * z, r * chh * z + y * z,
                                                               tk * cw * z + x * z + z, r * chh * z + y * z + z))
            out = Path(sys.argv[sys.argv.index("--png") + 1]) / f"feedbackfx_{'hd' if hd else 'sb'}.png"
            sheet.save(out)
            print("png", out)
    print("feedbackfx ok")
