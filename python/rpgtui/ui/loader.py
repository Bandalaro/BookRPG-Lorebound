"""Corner loader: the 24x6 slot left of YOUR MOVE (docs/features/corner-loader.md, "Loader widget").
Twin of rust/src/ui/loader.rs (same rules, same keys).

States: idle (the last landed die at rest, dimmed 50% toward the panel; a d6 showing 1 before any roll),
quill (WRITING / any other status), book (PREPARING), tree (SAVING, or one status mode lasting > LONG_WAIT_S),
dice (a completed GM line with a roll: TUMBLE ticks + DICE_REST_S each, back to back; then the status mode).
Turn end: a die mid-tumble finishes (the queue is dropped), else only the newest queued roll tumbles; then idle.

`python -m rpgtui.ui.loader` runs the headless state-machine check (fake time).
"""
from __future__ import annotations

import random
import re
import time
from functools import lru_cache

from rich.color import Color
from rich.style import Style
from rich.text import Text
from textual.widgets import Static

from .pixfont import CellStatic
from ..core import engine
from . import gmtext, loader_book, loader_dice, loader_tree, pointer, theme
from ..art import sixel
from ..art.loaderart import FPS, HH, HW, LPAL, SH, SW, shrink

# lpc-ui.md §4: two native art sizes, never a shrink of each other. Half-blocks show the 24x12 art px for px;
# a Sixel terminal gets the 96x48 art painted over the slot's device px (nearest edges, no averaging).
COLS, ROWS = SW, SH // 2  # 24 x 6 cells: a ▀ cell is 1 px wide, 2 px tall
LONG_WAIT_S = 20.0        # one status mode longer than this -> tree
DICE_REST_S = 2.5         # a landed die rests this long before the next roll / the status mode
REST_TICK_S = 2           # dice ticks cap at TUMBLE + this * FPS; idle shows that tick
FRAME_CACHE = 256         # rendered frames kept (LRU)

STATUS_MODE = {engine.PREPARING: "book", engine.SAVING: "tree"}   # any other non-empty status -> quill


def _crit(line: str) -> bool:
    """A dice line whose outcome is a crit, or a natural max (total == N*S of the first NdS, no +/- mod)."""
    d = gmtext.dice(line)
    if not d:
        return False
    m = re.search(r"\b(\d*)d(\d+)\b(\s*[+-])?", line, re.I)
    nat = bool(m and not m.group(3) and d[0].isdigit() and int(d[0]) == int(m.group(1) or 1) * int(m.group(2)))
    return "CRIT" in d[1] or nat


# degree words (lower case, matched at a word start) -> mood; checked in this order after fumble and crit
DEGREES = (("partial", ("partial", "mixed", "weak hit", "complication", "at a cost")),
           ("fail", ("fail", "miss")),
           ("success", ("success", "strong hit", "hit")))


def _word(low: str, w: str) -> bool:
    i = low.find(w)
    while i >= 0:
        if i == 0 or not low[i - 1].isalnum():
            return True
        i = low.find(w, i + 1)
    return False


def roll(line: str) -> tuple[int, str] | None:
    """(face 0..999, mood) for a GM line that is a roll, else None. The mood picks the die's outcome effect
    (loader_dice.MOODS): fumble (checked first: _crit also matches CRITICAL FAILURE) = a critical failure /
    catastrophe / fumble or a total of 1; crit = _crit or "exceptional"; then partial, fail, success by DEGREES;
    "" = no degree named."""
    d = gmtext.dice(line)
    if not d or not d[0].isdigit():
        return None
    face, low = min(int(d[0]), 999), line.lower()
    if "critical failure" in low or _word(low, "catastroph") or _word(low, "fumble") or face == 1:
        return face, "fumble"
    if _crit(line) or _word(low, "exceptional"):
        return face, "crit"
    return face, next((m for m, ws in DEGREES if any(_word(low, w) for w in ws)), "")


def mood(line: str) -> str:
    r = roll(line)
    return r[1] if r else ""


class Machine:
    """The loader's state, driven by explicit `now` (seconds) so it runs headless."""

    def __init__(self):
        self.busy = False
        self.mode, self.since = "quill", 0.0   # the status mode and when it began
        self.die: tuple | None = None          # ((face, mood), t0) playing now
        self.queue: list[tuple[int, str]] = []
        self.last = (1, "")                    # idle die: face, mood
        self.seed = 0

    def start(self, now: float, seed: int | None = None) -> None:
        self.busy, self.mode, self.since = True, "quill", now
        self.seed = random.randrange(1 << 31) if seed is None else seed
        self.queue.clear()

    def status(self, text: str, now: float) -> None:
        mode = STATUS_MODE.get(text, "quill")
        if text and mode != self.mode:
            self.mode, self.since = mode, now

    def line(self, text: str, now: float) -> None:
        r = roll(text)
        if r and self.busy:
            self.queue.append(r)
        self._advance(now)

    def stop(self, now: float) -> None:
        """Turn end: a die mid-tumble finishes (queue dropped), else the newest queued roll tumbles; then idle."""
        self._advance(now)
        newest = self.queue[-1] if self.queue else None
        self.queue.clear()
        self.busy = False
        if not (self.die and now - self.die[1] < loader_dice.TUMBLE / FPS):
            if self.die:
                self.last = self.die[0]        # a resting die has landed
            self.die = (newest, now) if newest else None
        self._advance(now)

    def _advance(self, now: float) -> None:
        """Land finished dice, start queued ones back to back (each from the previous one's end)."""
        while True:
            if self.die:
                end = self.die[1] + loader_dice.TUMBLE / FPS + (DICE_REST_S if self.busy else 0)
                if now < end:
                    return
                self.last, self.die = self.die[0], None
                if self.busy and self.queue:
                    self.die = (self.queue.pop(0), end)
            elif self.busy and self.queue:
                self.die = (self.queue.pop(0), now)
            else:
                return

    def key(self, now: float) -> tuple:
        """(mode, tick, face, mood, seed): everything a frame depends on."""
        self._advance(now)
        rest = loader_dice.TUMBLE + REST_TICK_S * FPS
        if self.die:
            (face, md), t0 = self.die
            return ("dice", min(int((now - t0) * FPS), rest), face, md, self.seed)
        if not self.busy:
            return ("idle", rest, *self.last, 0)
        mode, el = self.mode, now - self.since
        if mode != "tree" and el > LONG_WAIT_S:
            mode, el = "tree", el - LONG_WAIT_S
        loop = {"quill": loader_book.QUILL_LOOP, "book": loader_book.BOOK_LOOP, "tree": loader_tree.TREE_LOOP}[mode]
        return (mode, int(el * FPS) % max(loop, 1), 0, "", self.seed)


def _canvas(mode: str, tick: int, face: int, md: str, seed: int, hd: bool = False):
    if mode in ("dice", "idle"):
        return loader_dice.frame(tick, face, md, seed, hd=hd)
    if mode == "quill":
        return loader_book.quill(tick, seed, hd=hd)
    return (loader_book.book if mode == "book" else loader_tree.tree)(tick, seed, hd=hd)


def _half(c: tuple, to: tuple) -> tuple:
    """Idle dim: each RGB channel halfway to the panel ((c + panel) // 2), as in Rust."""
    return tuple((x + y) // 2 for x, y in zip(c, to))


@lru_cache(maxsize=FRAME_CACHE)
def frame_text(key: tuple, panel: str) -> Text:
    """A frame key -> COLS x ROWS half-blocks of the 24x12 art, px for px: `▀` fg = top px, bg = bottom px;
    transparent = the panel colour."""
    mode, tick, face, md, seed = key
    bg = Color.parse(panel).triplet
    bgt = (bg.red, bg.green, bg.blue)
    g = shrink(_canvas(mode, tick, face, md, seed), 1, LPAL, bgt)
    dim = mode == "idle"

    def hexc(c) -> str:
        c = c or bgt
        if dim:
            c = _half(c, bgt)
        return "#%02x%02x%02x" % c

    txt = Text(no_wrap=True)
    for y in range(0, len(g) - 1, 2):
        for top, bot in zip(g[y], g[y + 1]):
            txt.append("▀", Style(color=hexc(top), bgcolor=hexc(bot)))
        if y < len(g) - 2:
            txt.append("\n")
    return txt


@lru_cache(maxsize=FRAME_CACHE)
def hd_grid(key: tuple, panel: str) -> tuple:
    """A frame key -> the 96x48 art as rows of (r, g, b) for the Sixel slot; transparent = the panel colour
    (the image covers the whole slot), idle dimmed like the half-block view."""
    mode, tick, face, md, seed = key
    bg = Color.parse(panel).triplet
    bgt = (bg.red, bg.green, bg.blue)
    dim = mode == "idle"
    return tuple(tuple(_half(c or bgt, bgt) if dim else (c or bgt) for c in row)
                 for row in shrink(_canvas(mode, tick, face, md, seed, True), 1, LPAL, bgt))


class Loader(CellStatic):
    DEFAULT_CSS = f"Loader {{ width: {COLS}; height: {ROWS}; background: $lb-panel; }}"

    def __init__(self, **kw):
        super().__init__("", **kw)
        self.m = Machine()
        self._shown = None
        self.hd = sixel.Painter()       # lpc-ui.md §4: the slot's own Sixel image (the band has another)
        self._hd_on = False

    def on_mount(self) -> None:
        self._tick()
        self.set_interval(1 / FPS, self._tick)

    def start(self) -> None:
        self.m.start(time.monotonic())

    def status(self, text: str) -> None:
        self.m.status(text, time.monotonic())

    def line(self, text: str) -> None:
        self.m.line(text, time.monotonic())

    def stop(self) -> None:
        self.m.stop(time.monotonic())

    def _tick(self) -> None:
        k = (self.m.key(time.monotonic()), theme.CURRENT.get("lb-panel", "#1e140d"))
        r = self.region
        # HD: a Sixel terminal, the play screen on top (a modal would be painted over), the slot laid out
        hd = bool(sixel.CELL) and r.width == COLS and r.height == ROWS and len(self.app.screen_stack) == 1
        if hd:
            if not self._hd_on:
                self._hd_on, self._shown = True, None
                self.update(frame_text(*k))     # the cells under the image stay fixed while HD is on
            cw, ch = sixel.CELL
            g, xb, yb = [list(row) for row in hd_grid(*k)], sixel.edges(HW, COLS * cw, HW), sixel.edges(HH, ROWS * ch, HH)
            if hasattr(self.app, "hand_cells"):     # the pointer hand's cells stay on top (as on the band)
                pointer.punch(g, xb, yb, sixel.CELL, self.app.hand_cells(r))
            # the Painter diffs against the last grid, so a held frame sends nothing (but heartbeats heal)
            sixel.write(self.app, self.hd.paint(r.x, r.y, g, xb, yb))
            return
        if self._hd_on:                         # HD went off (modal / resize / setting): back to cells
            self._hd_on = False
            self.hd.reset()
        if k != self._shown:      # idle / a held tick: nothing to redraw
            self._shown = k
            self.update(frame_text(*k))


def demo() -> None:
    W_, P, S = engine.WRITING, engine.PREPARING, engine.SAVING
    tum = loader_dice.TUMBLE / FPS
    step = tum + DICE_REST_S
    rest = loader_dice.TUMBLE + REST_TICK_S * FPS
    m = Machine()
    assert m.key(0) == ("idle", rest, 1, "", 0)            # a d6 showing 1 before any roll
    for ln, want in [("[roll 15 — exceptional success]", "crit"), ("🎲 d20 = 15 — critical success", "crit"),
                     ("[roll 9 — success]", "success"), ("Roll: 2d6+1 = 11 → strong hit", "success"),
                     ("[roll 8 — partial success]", "partial"), ("[roll 7 — complication]", "partial"),
                     ("🎲 2d6 = 8 — weak hit", "partial"), ("[roll 4 — failure]", "fail"), ("🎲 d20 = 6 — miss", "fail"),
                     ("Roll: 2d6 = 7 → critical failure", "fumble"), ("[roll 1 — success]", "fumble"),
                     ("🎲 2d6+1 = 13", ""), ("🎲 d20+2 = 14 — dismissed", "")]:
        assert mood(ln) == want, (ln, mood(ln), want)       # degree -> outcome effect (loader_dice._effect)
    m.line("🎲 d20 = 20", 0)
    assert not m.queue, "no rolls outside a turn"
    m.start(0, seed=5)
    m.status(W_, 0)
    assert m.key(1)[0] == "quill" and m.key(1)[4] == 5
    m.status(P, 2)
    assert m.key(2.5)[:2] == ("book", 6 % loader_book.BOOK_LOOP)
    m.status(P, 10)                                        # the same mode again keeps its clock
    assert m.key(22.0)[0] == "book" and m.key(22.6)[0] == "tree"   # > LONG_WAIT_S in one mode
    assert m.key(22.6)[1] == int(0.6 * FPS) % loader_tree.TREE_LOOP
    m.status("● compacting…", 23)
    assert m.key(23)[0] == "quill", "any other status = writing"
    m.status("", 23.5)
    assert m.key(23.5)[0] == "quill", "an empty status changes nothing"
    m.status(S, 24)
    assert m.key(24)[0] == "tree" and m.key(50)[:2] == ("tree", int(26 * FPS) % loader_tree.TREE_LOOP)
    m.status(W_, 60)
    # rolls: face = total, queue back to back, then the status mode
    for ln in ["🎲 d20+3 = 17", "[roll 1d20 = 20 — success]", "[roll d20 = 1 — failure]",
               "Roll: 2d6 = 7 → critical failure", "plain prose, no roll"]:
        m.line(ln, 60)
    assert m.key(60 + step / 2)[:4] == ("dice", int(step / 2 * FPS), 17, "") and len(m.queue) == 3
    assert m.key(60 + step * 1.5)[2:4] == (20, "crit")
    assert m.key(60 + step * 2.5)[2:4] == (1, "fumble")
    assert m.key(60 + step * 3.5)[2:4] == (7, "fumble")
    assert m.key(60 + step * 3.5)[1] in (int(step / 2 * FPS) - 1, int(step / 2 * FPS))   # float seam
    assert m.key(60 + step * 4 + .01)[0] == "quill" and m.last == (7, "fumble")
    assert roll("🎲 d100 = 4242") == (999, "") and roll("🎲 2d6 = 12 — success") == (12, "crit")
    assert mood("🎲 2d6+1 = 13") == "" and mood("🎲 d20 = 15 — critical success") == "crit"
    # turn end: a die mid-tumble finishes, the queue is dropped, idle shows its face
    m.line("🎲 d20+3 = 17", 80)
    m.line("🎲 d8 = 6", 80)
    m.stop(80.2)
    assert m.key(80.3)[:3] == ("dice", int(.3 * FPS), 17) and not m.queue
    assert m.key(80 + tum + .01) == ("idle", rest, 17, "", 0)
    m.status(W_, 81)
    assert m.key(82)[0] == "idle", "statuses between turns don't animate"
    # turn end with the die resting: it counts as landed; only the newest queued roll tumbles
    m.start(90, seed=1)
    m.line("🎲 d6 = 4", 90)
    m.line("🎲 d8 = 5", 90)
    m.line("🎲 d8 = 6", 90)
    m.stop(90 + tum + .5)
    assert m.last == (4, "") and m.key(90 + tum + .6)[:3] == ("dice", 1, 6)
    assert m.key(90 + 2 * tum + .6) == ("idle", rest, 6, "", 0)
    m.start(100, seed=1)
    m.stop(100.5)
    assert m.key(100.6) == ("idle", rest, 6, "", 0), "no rolls: idle keeps the last die"
    # cheap: one Canvas per distinct key; a second loop is all cache hits
    frame_text.cache_clear()
    m.start(200, seed=3)
    n = 3 * FPS * 6                                        # 3 polls per tick, 6 s
    keys = {m.key(200 + i / (3 * FPS)) for i in range(n)}
    for _ in range(2):
        for i in range(n):
            frame_text(m.key(200 + i / (3 * FPS)), "#1a120c")
    info = frame_text.cache_info()
    assert info.misses == len(keys) <= loader_book.QUILL_LOOP and info.hits == 2 * n - len(keys), info
    t = frame_text(("idle", rest, 1, "", 0), "#1a120c")
    assert t.plain.split("\n") == ["▀" * COLS] * ROWS
    assert _half((255, 255, 255), (0, 0, 0)) == (127, 127, 127) and (COLS, ROWS) == (24, 6)
    print(f"LONG_WAIT_S={LONG_WAIT_S} DICE_REST_S={DICE_REST_S} TUMBLE={loader_dice.TUMBLE} FPS={FPS} "
          f"cache={info.misses} frames/{info.hits} hits")
    print("loader ok")


if __name__ == "__main__":
    demo()
