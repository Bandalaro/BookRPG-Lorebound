"""HD pixels: Sixel output for terminals that support it (game-ui-v2 §5). Twin of rust/src/art/sixel.rs.

probe() asks the terminal what it can do — once, before Textual starts (Textual owns stdin after that).
setup(pref) turns HD on (CELL = device px per cell) or leaves the half-block path (CELL = None).
encode() makes one Sixel image from a pixel grid; Painter re-sends only the cell rows that changed.
Any doubt -> half-blocks. No dependencies.

Self-check: `python -m rpgtui.art.sixel` (encode -> reference decode round trip).
"""
from __future__ import annotations

import os
import re
import sys
import time
from bisect import bisect_left, bisect_right
from collections import Counter
from itertools import chain, groupby

PREFS = ("auto", "halfblock", "sixel")
# colour registers (XTSMGRAPHICS), cell px, window px, then DA1 — every terminal answers DA1, so it ends the wait
QUERY = "\x1b[?1;1;0S\x1b[16t\x1b[14t\x1b[c"
TIMEOUT = 0.4                 # seconds to wait for the DA1 reply
MIN_COLORS = 64               # auto: fewer registers than this (a stock VT340 has 16) -> half-blocks look better
EVERY = 2                     # an HD frame goes out on every 2nd 16-fps tick at most (8 fps)
HEARTBEAT = 16                # paints (2 s) between full re-sends: heals anything that painted over the image
_DA1 = re.compile(r"\x1b\[\?([\d;]*)c")

PROBE: dict | None = None     # parse() result, None = no terminal / not asked
CELL: tuple[int, int] | None = None   # (cw, ch) device px per cell while HD is on
COLORS = 256


def parse(buf: str, cols: int, rows: int) -> dict:
    """Terminal replies -> {"answered": a DA1 reply came, "sixel": it lists attribute 4,
    "cell": (cw, ch) | None, "colors": n | None}."""
    da = _DA1.search(buf)
    cell = None
    if (m := re.search(r"\x1b\[6;(\d+);(\d+)t", buf)):
        cell = (int(m.group(2)), int(m.group(1)))
    elif (m := re.search(r"\x1b\[4;(\d+);(\d+)t", buf)) and cols > 0 and rows > 0:
        cell = (int(m.group(2)) // cols, int(m.group(1)) // rows)
    if cell and not (4 <= cell[0] <= 64 and 8 <= cell[1] <= 128):
        cell = None
    m = re.search(r"\x1b\[\?1;0;(\d+)S", buf)
    return {"answered": bool(da), "sixel": bool(da and "4" in da.group(1).split(";")[1:]), "cell": cell,
            "colors": int(m.group(1)) if m else None}


def _ask_nt() -> str:
    import ctypes
    import msvcrt
    from ctypes import wintypes
    k = ctypes.windll.kernel32
    k.GetStdHandle.restype = wintypes.HANDLE
    saved = []
    try:
        for std, flag in ((-10, 0x200), (-11, 0x4)):   # VT input on stdin, VT processing on stdout
            h, mode = wintypes.HANDLE(k.GetStdHandle(std)), wintypes.DWORD()
            if not k.GetConsoleMode(h, ctypes.byref(mode)):
                return ""
            saved.append((h, mode.value))
            k.SetConsoleMode(h, mode.value | flag)
        sys.stdout.write(QUERY)
        sys.stdout.flush()
        buf, end = "", time.monotonic() + TIMEOUT
        while time.monotonic() < end and not _DA1.search(buf):
            if msvcrt.kbhit():
                buf += msvcrt.getwch()
            else:
                time.sleep(.005)
        return buf
    finally:
        for h, mode in saved:
            k.SetConsoleMode(h, mode)


def _ask_posix() -> str:
    import select
    import termios
    import tty
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setcbreak(fd)
        os.write(sys.stdout.fileno(), QUERY.encode())
        buf, end = "", time.monotonic() + TIMEOUT
        while not _DA1.search(buf):
            left = end - time.monotonic()
            if left <= 0 or not select.select([fd], [], [], left)[0]:
                break
            buf += os.read(fd, 256).decode("latin-1")
        return buf
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)


def probe() -> dict | None:
    """Ask the terminal. None when there is no terminal or anything at all goes wrong."""
    try:
        if not (sys.stdin.isatty() and sys.stdout.isatty()):
            return None
        buf = _ask_nt() if os.name == "nt" else _ask_posix()
        cols, rows = os.get_terminal_size()
        return parse(buf, cols, rows)
    except Exception:
        return None


def decide(pref: str, p: dict | None, windows: bool) -> tuple[tuple[int, int] | None, int]:
    """(cell px or None = half-blocks, colour registers to use). The whole §5 decision table."""
    if p is None or pref not in ("auto", "sixel"):
        return None, 256
    colors = p["colors"] or 256
    if pref == "auto" and not (p["sixel"] and colors >= MIN_COLORS):
        return None, 256
    cell = p["cell"] or ((10, 20) if windows or pref == "sixel" else None)
    return cell, max(2, min(256, colors))


def setup(pref: str = "auto") -> None:
    """Apply the `pixels` setting to the probe result (startup + whenever Settings is saved)."""
    global CELL, COLORS
    CELL, COLORS = decide(pref, PROBE, os.name == "nt")


def describe() -> str:
    """One line for the Settings screen."""
    if PROBE is None or not PROBE["answered"]:
        return "no terminal answer — half-blocks"
    cell = PROBE["cell"]
    return ("terminal reports Sixel" if PROBE["sixel"] else "terminal does not report Sixel") + \
        (f", {cell[0]}×{cell[1]} px cells" if cell else "") + (" — HD on" if CELL else " — half-blocks")


# --- encoder ------------------------------------------------------------------------------------
def edges(n: int, num: int, den: int = 1, limit: int | None = None) -> list[int]:
    """Device-px boundaries of n logical px, each num/den device px (clamped to `limit`)."""
    return [i * num // den if limit is None else min(limit, i * num // den) for i in range(n + 1)]


def _palette(grid, cap: int) -> tuple[dict, list]:
    """colour -> register, and the colours to define. More than `cap` colours: the `cap` most used (ties:
    first seen) stay exact; each other one takes the first kept colour in its 4-bit-per-channel bucket,
    else the nearest kept colour.
    ponytail: popularity + bucket, no dithering; median-cut if banding ever shows (fog / storm blends
    are the only overflow, and their neighbours are always kept)."""
    cnt = Counter(chain.from_iterable(grid))
    cnt.pop(None, None)
    keep = [c for c, _ in cnt.most_common(cap)]
    pal = {c: i for i, c in enumerate(keep)}
    if len(cnt) > cap:
        bucket: dict = {}
        for i, c in enumerate(keep):
            bucket.setdefault((c[0] >> 4, c[1] >> 4, c[2] >> 4), i)
        for c in cnt:
            if c not in pal:
                i = bucket.get((c[0] >> 4, c[1] >> 4, c[2] >> 4))
                pal[c] = i if i is not None else min(
                    range(len(keep)), key=lambda i: sum((a - b) ** 2 for a, b in zip(keep[i], c)))
    return pal, keep


def _rep(ch: str, n: int) -> str:
    return ch * n if n < 4 else f"!{n}{ch}"


def encode(grid, xb: list[int], yb: list[int], cap: int = 256) -> str:
    """One Sixel image (a DCS string) of xb[-1] x yb[-1] device px. grid[j][i] = (r, g, b), or None = hole
    (left transparent, P2=1, so the text cell under it shows). Logical column i covers device x
    xb[i]..xb[i+1], row j covers yb[j]..yb[j+1] — scale and crop are whatever the caller puts there."""
    pal, keep = _palette(grid, cap)
    rowof = [j for j in range(len(yb) - 1) for _ in range(yb[j + 1] - yb[j])]   # device y -> logical row
    bands = []
    for y0 in range(0, len(rowof), 6):
        rows = rowof[y0:y0 + 6]
        js = sorted(set(rows))
        bits = [sum(1 << n for n, j in enumerate(rows) if j == jj) for jj in js]
        parts: dict[int, list[str]] = {}
        pos: dict[int, int] = {}
        i = 0
        for col, grp in groupby(zip(*(grid[j] for j in js))):    # runs of identical logical columns
            x0 = xb[i]
            i += sum(1 for _ in grp)
            wd = xb[i] - x0
            if not wd:
                continue
            masks: dict[int, int] = {}
            for c, b in zip(col, bits):
                if c is not None:
                    masks[pal[c]] = masks.get(pal[c], 0) | b
            for reg, mk in masks.items():
                out = parts.setdefault(reg, [])
                if (gap := x0 - pos.get(reg, 0)):
                    out.append(_rep("?", gap))
                out.append(_rep(chr(63 + mk), wd))
                pos[reg] = x0 + wd
        bands.append("$".join(f"#{reg}" + "".join(out) for reg, out in parts.items()))
    head = f'\x1bP0;1;0q"1;1;{xb[-1]};{yb[-1]}' + "".join(
        "#%d;2;%d;%d;%d" % (i, *(round(v * 100 / 255) for v in c)) for i, c in enumerate(keep))
    return head + "-".join(bands) + "\x1b\\"


class Painter:
    """Remembers what one screen rect last showed; paint() returns the escape string that brings it up to
    date (only the cell rows whose pixels changed), or "" when nothing changed."""

    def __init__(self):
        self.reset()

    def reset(self) -> None:
        self.key = self.grid = None
        self.n = 0

    def paint(self, x: int, y: int, grid, xb: list[int], yb: list[int]) -> str:
        """(x, y) = top-left cell. Rows are compared with the last grid sent to the same place."""
        ch = CELL[1]
        key = (x, y, xb, yb)
        self.n += 1
        old = self.grid if key == self.key and self.n % HEARTBEAT else None
        self.key, self.grid = key, grid
        span = lambda r: (bisect_right(yb, r * ch) - 1, bisect_left(yb, (r + 1) * ch))   # noqa: E731
        dirty = [old is None or grid[slice(*span(r))] != old[slice(*span(r))] for r in range(-(-yb[-1] // ch))]
        out, r = [], 0
        while r < len(dirty):
            if not dirty[r]:
                r += 1
                continue
            r1 = r
            while r1 < len(dirty) and dirty[r1]:
                r1 += 1
            y0, y1 = r * ch, min(r1 * ch, yb[-1])
            l0, l1 = span(r)[0], span(r1 - 1)[1]
            out.append(f"\x1b[{y + r + 1};{x + 1}H" + encode(
                grid[l0:l1], xb, [min(max(v - y0, 0), y1 - y0) for v in yb[l0:l1 + 1]], COLORS))
            r = r1
        return "\x1b7" + "".join(out) + "\x1b8" if out else ""


def write(app, data: str) -> None:
    """Send raw bytes to the terminal behind Textual's back, in order with its own output.
    ponytail: uses the private App._driver (Textual has no public raw-write); a headless run has none."""
    drv = getattr(app, "_driver", None)
    if data and drv is not None:
        drv.write("\x1b[?2026h" + data + "\x1b[?2026l")   # one synchronized frame: no half-drawn image (flicker)
        drv.flush()


# --- reference decoder (self-check + the PNG proof) ---------------------------------------------
def decode(data: str) -> list[list]:
    """A Sixel DCS string -> rows of (r, g, b) | None. Independent of encode(): it walks the byte stream."""
    assert data.startswith("\x1bP") and data.endswith("\x1b\\"), "not a DCS string"
    body = data[data.index("q") + 1:-2]
    m = re.match(r'"(\d+);(\d+);(\d+);(\d+)', body)
    w, h = int(m.group(3)), int(m.group(4))
    img = [[None] * w for _ in range(h)]
    pal: dict[int, tuple] = {}
    x = y = 0
    cur = None
    for m in re.finditer(r'"[\d;]*|#(\d+)(?:;2;(\d+);(\d+);(\d+))?|(?:!(\d+))?([?-~])|([$-])', body[0:]):
        if m.group(1) is not None:
            if m.group(2) is not None:
                pal[int(m.group(1))] = tuple(round(int(v) * 255 / 100) for v in m.group(2, 3, 4))
            else:
                cur = pal[int(m.group(1))]
        elif m.group(6):
            n, bits = int(m.group(5) or 1), ord(m.group(6)) - 63
            for b in range(6):
                if bits >> b & 1 and y + b < h:
                    for xx in range(x, min(w, x + n)):
                        img[y + b][xx] = cur
            x += n
        elif m.group(7) == "$":
            x = 0
        elif m.group(7) == "-":
            x, y = 0, y + 6
    return img


PY_SIG = [(4311, 356641783), (3811, 3679973620), (9291, 2106579516), (2097, 629158475)]


def demo() -> None:
    from ..ui.hud import fnv1a32
    esc = "\x1b["
    p = parse(f"{esc}?1;0;256S{esc}6;20;10t{esc}4;600;1200t{esc}?61;4;6;7;14;21;22;23;24;28;32;42c", 120, 30)
    assert p == {"answered": True, "sixel": True, "cell": (10, 20), "colors": 256}, p
    assert parse(f"{esc}4;540;1080t{esc}?62;4c", 120, 30)["cell"] == (9, 18)      # 14t fallback
    assert parse(f"{esc}?64;1;2;6c", 80, 24) == {"answered": True, "sixel": False, "cell": None, "colors": None}
    assert not parse(f"{esc}6;20;10t", 80, 24)["answered"], "no DA1 = no answer"
    assert not parse(f"{esc}?4;6c", 80, 24)["sixel"] and not parse("", 80, 24)["sixel"]   # class 4 is not attr 4
    yes = {"answered": True, "sixel": True, "cell": None, "colors": None}
    assert decide("auto", yes, True) == ((10, 20), 256) and decide("auto", yes, False) == (None, 256)
    assert decide("auto", {**yes, "cell": (9, 18)}, False) == ((9, 18), 256)
    assert decide("auto", {**yes, "colors": 16}, True) == (None, 256), "16 registers -> half-blocks"
    assert decide("halfblock", {**yes, "cell": (9, 18)}, True)[0] is None and decide("sixel", None, True)[0] is None
    assert decide("auto", {**yes, "sixel": False}, True)[0] is None
    assert decide("sixel", {"answered": False, "sixel": False, "cell": None, "colors": 16}, False) == ((10, 20), 16)

    def check(grid, xb, yb, cap=256, exact=True):
        img = decode(encode(grid, xb, yb, cap))
        assert (len(img[0]), len(img)) == (xb[-1], yb[-1])
        for j, row in enumerate(grid):
            for i, c in enumerate(row):
                want = None if c is None else tuple(round(round(v * 100 / 255) * 255 / 100) for v in c)
                for yy in range(yb[j], yb[j + 1]):
                    for xx in range(xb[i], xb[i + 1]):
                        got = img[yy][xx]
                        assert (got == want) if exact else ((got is None) == (want is None)), (i, j, got, want)
        return img

    st = [7]

    def lcg():   # the fixtures are the same grids as rust/src/art/sixel.rs tests
        st[0] = (st[0] * 1103515245 + 12345) & 0x7fffffff
        return st[0] >> 8
    cols = [(lcg() % 256, lcg() % 256, lcg() % 256) for _ in range(40)] + [None]
    g = [[cols[lcg() % 41] for _ in range(23)] for _ in range(11)]
    check(g, edges(23, 5), edges(11, 5))                      # 5x5 device px per logical px (10x20 cells)
    check(g, edges(23, 9, 2), edges(11, 18, 4))               # 9x18 cells: uneven 4/5-px columns and rows
    check(g, edges(23, 7, 1, 150), edges(11, 7, 1, 70))       # cropped right + bottom
    check(g, edges(23, 1), edges(11, 1))
    many = [[(x * 5 % 256, y * 9 % 256, (x + y) % 256) for x in range(40)] for y in range(30)]   # 1200 colours
    enc = encode(many, edges(40, 2), edges(30, 2), 256)
    assert len(set(re.findall(r"#(\d+);2;", enc))) == 256, "palette capped"
    check(many, edges(40, 2), edges(30, 2), 256, exact=False)
    assert len(set(re.findall(r"#(\d+);2;", encode(many, edges(40, 2), edges(30, 2), 16)))) == 16
    # Rust emits the same bytes: these (length, FNV-1a) pairs are asserted in rust/src/art/sixel.rs too
    sig = [(len(e), fnv1a32(e.encode())) for e in (
        encode(g, edges(23, 5), edges(11, 5)), encode(g, edges(23, 9, 2), edges(11, 18, 4)),
        enc, encode(many, edges(40, 2), edges(30, 2), 16))]
    assert sig == PY_SIG, sig

    global CELL
    keep, CELL = CELL, (10, 20)
    try:
        pt = Painter()
        xb, yb = edges(8, 5), edges(16, 5)                    # 4 cols x 4 rows of cells
        a = [[(10, 20, 30)] * 8 for _ in range(16)]
        first = pt.paint(2, 3, a, xb, yb)
        assert first.count("\x1bP") == 1 and "\x1b[4;3H" in first, "first paint = one full image at the cell"
        assert pt.paint(2, 3, [r[:] for r in a], xb, yb) == "", "same pixels -> nothing sent"
        b = [r[:] for r in a]
        b[9][0] = (200, 0, 0)                                 # logical row 9 = device y 45..49 = cell row 2
        part = pt.paint(2, 3, b, xb, yb)
        assert part.count("\x1bP") == 1 and "\x1b[6;3H" in part and '"1;1;40;20' in part, "one cell row re-sent"
        assert pt.paint(9, 3, b, xb, yb).count('"1;1;40;80') == 1, "moved -> full image"
    finally:
        CELL = keep
    print("sixel ok — reply parsing, decision table, encode/decode round trip (4 scales, holes, palette cap), painter")


if __name__ == "__main__":
    demo()
