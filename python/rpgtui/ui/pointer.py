"""Mouse pointer hand + the shared click layout (docs/features/mouse-support.md). Mirror of rust/src/ui/pointer.rs.

The hand is a 7x8 px half-block sprite drawn in the cells under the mouse (the hot spot is its fingertip,
cell 0,0), tinted with the world accent; frame 1 = a button is held / was just clicked. The terminal's own
arrow stays on top - no terminal the apps target lets a program hide it.

FRAMES, the colours, the overlay rule and the key-bar layout are the same constants / maths in both apps
(SIG + VECTORS are checked by `python -m rpgtui.ui.pointer` and by the Rust test pointer::tests::parity).
"""
from __future__ import annotations

import sys
import time

from rich.style import Style
from rich.text import Text
from textual import events
from textual.app import App
from textual.geometry import Region
from textual.widget import Widget

from . import hud, theme
from .pixfont import hx

# . = clear, A = accent, D = shade (accent x 0.55), H = highlight (accent pulled 60% to cream), K = ink outline
FRAMES = (
    ("HK.....",
     "AKKKK..",
     "AHAHAK.",
     "AAAAADK",
     "AAAAADK",
     "AAAADK.",
     "KDDDDK.",
     "KHDDHK."),
    ("HK.....",
     "HKKKK..",
     "HHAHAK.",
     "AAAAADK",
     "AAAAADK",
     "AAAADK.",
     "KDDDDK.",
     "KHDDHK."),
)
W, H = 7, 8                    # px; the hand covers W cells x H/2 rows
SIG = 0x7B22AFEC               # fnv1a32 of every row joined with "/" (both frames)
INK = (11, 13, 28)             # K: the outline on the right / under the hand
CREAM = (255, 247, 224)
FLASH = 0.12                   # seconds the pressed frame stays after a click

# play-screen key bar: (key, label, action). The short form is used when the full one is wider than the
# terminal; below that `enter send` goes too (60 cols = the smallest screen the apps draw).
BAR_FULL = (("enter", "send", "send"), ("pgup", "", "pgup"), ("pgdn", "scroll", "pgdn"), ("f2", "stage", "stage"),
            ("m", "scene", "scene_view"), ("i", "bag", "inventory"), ("k", "skills", "skills"), ("j", "journal", "journal"),
            ("w", "why", "why"), ("ctrl+s", "settings", "settings"), ("ctrl+c", "back to title", "quit"))
BAR_MID = BAR_FULL[:5] + BAR_FULL[9:]   # phase6-ui-audit.md: the old full bar, for 100..142 columns
BAR_SHORT = (("enter", "send", "send"), ("pg↑", "", "pgup"), ("pg↓", "scroll", "pgdn"), ("f2", "stage", "stage"),
             ("^s", "settings", "settings"), ("^c", "title", "quit"))
TITLE_KEYS = (("◂ ▸", "world"), ("↑↓", "chapter"), ("⏎", "open"))
LOOK_AT, LOOK_SELF, LOOK_AROUND = "look at {}", "look at myself", "look around"


def sig() -> int:
    return hud.fnv1a32("/".join(r for f in FRAMES for r in f).encode())


def palette(accent: tuple[int, int, int]) -> dict:
    return {"A": accent, "D": tuple(c * 55 // 100 for c in accent),
            "H": tuple((c * 4 + t * 6) // 10 for c, t in zip(accent, CREAM)), "K": INK}


def cells(frame: int) -> list[tuple[int, int]]:
    """Cells (dx, dy from the hot spot) that hold at least one hand pixel."""
    f = FRAMES[frame]
    return [(x, y) for y in range(H // 2) for x in range(W) if f[2 * y][x] != "." or f[2 * y + 1][x] != "."]


def over(sym: str, fg, bg, top, bot):
    """One cell under the hand -> (symbol, fg, bg). top / bot = the hand's two pixels (None = clear): a clear
    half keeps what that half of the cell showed (a half-block's own colour, else the cell background)."""
    if top is None and bot is None:
        return sym, fg, bg
    ut, ub = {"▀": (fg, bg), "▄": (bg, fg), "█": (fg, fg)}.get(sym, (bg, bg))
    return "▀", top or ut, bot or ub


# --- key bars -------------------------------------------------------------------------------------
def bar_spans(items) -> list[tuple[int, int]]:
    """[x0, x1) of each ` key ` badge + ` label`; 2 blank cells after a label, 1 after a bare badge."""
    out, x = [], 0
    for k, label, *_ in items:
        n = len(k) + 2 + (len(label) + 1 if label else 0)
        out.append((x, x + n))
        x += n + (2 if label else 1)
    return out


def bar_width(items) -> int:
    return bar_spans(items)[-1][1]


def play_bar(w: int):
    for items in (BAR_FULL, BAR_MID, BAR_SHORT):
        if bar_width(items) <= w:
            return items
    return BAR_SHORT[1:]


def bar_hit(items, x: int) -> int | None:
    return next((i for i, (a, b) in enumerate(bar_spans(items)) if a <= x < b), None)


def bar_text(items) -> Text:
    t = Text(no_wrap=True, overflow="crop")
    for k, label, *_ in items:
        t.append(f" {k} ", style=theme.s("bold $lb-bg on $lb-accent"))
        t.append(f" {label}  " if label else " ", style=theme.s("$lb-muted"))
    return t


def title_keys_hit(x: int) -> str | None:
    """Title key row ` ◂ ▸ world · ↑↓ chapter · ⏎ open` -> the key a click on cell x stands for."""
    at = 1
    for (k, label), (first, rest) in zip(TITLE_KEYS, (("left", "right"), ("up", "down"), ("enter", "enter"))):
        end = at + len(k) + 1 + len(label)
        if at <= x < end:
            return first if x == at else rest
        at = end + 3
    return None


def punch(grid, xb: list[int], yb: list[int], cell: tuple[int, int], holes) -> None:
    """HD (Sixel) image under the hand: clear the art px of every (cx, cy) cell so the hand's cells show."""
    from bisect import bisect_left, bisect_right
    cw, ch = cell
    for cx, cy in holes:
        x0, x1 = bisect_right(xb, cx * cw) - 1, bisect_left(xb, (cx + 1) * cw)
        for row in grid[max(0, bisect_right(yb, cy * ch) - 1):bisect_left(yb, (cy + 1) * ch)]:
            row[max(0, x0):x1] = [None] * (min(len(row), x1) - max(0, x0))


# --- Textual side -----------------------------------------------------------------------------------
class Hand(Widget):
    """The sprite: one per screen, on Textual's top layer, moved to the mouse cell at 16 fps (so a burst of
    motion events costs one repaint). ponytail: Textual has no per-cell transparency, so the hand re-renders
    the cells of the widget under it (Widget.render_lines) and draws its pixels over those."""

    DEFAULT_CSS = "Hand { layer: _tooltips; position: absolute; width: 7; height: 4; display: none; }"

    # ponytail: Textual's hit-test skips widgets whose `.visible` is False while drawing reads the CSS rule,
    # so this keeps every click / hover / wheel going to the widget under the hand. Breaks -> clicks land on
    # the hand and nothing reacts; then override Screen.get_widget_at instead.
    visible = property(lambda self: False)

    def on_mount(self) -> None:
        self._last = None
        self.set_interval(1 / 16, self._tick)

    def _tick(self) -> None:
        app = self.app
        if not app.hand_shown() or app.screen is not self.screen:
            self._last = None
            self.display = False
            return
        x, y = app.mouse_position
        frame = app.hand_frame()
        acc = hx(theme.CURRENT.get("lb-accent", theme.DEFAULT_ACCENT))
        key = (x, y, frame, acc, self._under(x, y))
        if key != self._last:
            self._last = key
            self.styles.offset = (x, y)
            self.display = True
            self.refresh()

    def _under(self, x: int, y: int) -> tuple:
        """(symbol, fg, bg) of the W x H/2 cells under the hand, row by row."""
        sw, sh = self.screen.size
        base = hx(theme.BASE["lb-bg"])
        out = []
        for cy in range(y, y + H // 2):
            for cx in range(x, x + W):
                sym, fg, bg = " ", base, base
                if 0 <= cx < sw and 0 <= cy < sh:
                    try:   # a widget mid-layout may not render that cell: the hand is cosmetic, never a crash
                        w, region = next(iter(self.screen.get_widgets_at(cx, cy)))
                        strips = w.render_lines(Region(cx - region.x, cy - region.y, 1, 1))
                        seg = next(iter(strips[0]), None) if strips else None
                    except Exception:
                        seg = None
                    if seg is not None and seg.text:
                        st = seg.style
                        sym = seg.text[0]
                        fg = tuple(st.color.get_truecolor()) if st and st.color else hx(theme.BASE["lb-text"])
                        bg = tuple(st.bgcolor.get_truecolor()) if st and st.bgcolor else base
                out.append((sym, fg, bg))
        return tuple(out)

    def render(self) -> Text:
        if not self._last:
            return Text("")
        _, _, frame, acc, under = self._last
        f, pal = FRAMES[frame], palette(acc)
        t = Text(no_wrap=True, overflow="crop")
        for cy in range(H // 2):
            for cx in range(W):
                sym, fg, bg = over(*under[cy * W + cx], pal.get(f[2 * cy][cx]), pal.get(f[2 * cy + 1][cx]))
                t.append(sym, style=Style.from_color(_col(fg), _col(bg)))
            if cy < H // 2 - 1:
                t.append("\n")
        return t


def _col(rgb):
    from rich.color import Color
    return Color.from_rgb(*rgb)


class PointerApp(App):
    """Base of TitleApp / RPGApp: follows the raw input events to know where the hand is and whether it shows
    (hidden until the mouse moves, while typing, and when the terminal loses focus)."""

    ptr_shown = False
    ptr_down = False
    ptr_flash = 0.0

    def on_mount(self) -> None:
        # display-fixes.md (flicker): Textual asks for synchronized output (DEC 2026) only in its Linux driver, so on
        # Windows every frame was painted while it was still being written. Windows Terminal draws a 2026 frame at
        # once; a terminal without it ignores the private mode. ponytail: private App flag (no public switch).
        if sys.platform == "win32" and not self.is_headless:
            self._sync_available = True

    async def on_event(self, event: events.Event) -> None:
        if isinstance(event, events.MouseEvent) and not event.is_forwarded:
            self.ptr_shown = True
            if isinstance(event, events.MouseDown):
                self.ptr_down = True
            elif isinstance(event, events.MouseUp):
                self.ptr_down, self.ptr_flash = False, time.monotonic() + FLASH
            if self.sprite_on() and not self.screen.query(Hand):
                self.screen.mount(Hand())
        elif isinstance(event, (events.Key, events.AppBlur)) and not getattr(event, "is_forwarded", False):
            self.ptr_shown = self.ptr_down = False
        await super().on_event(event)

    def sprite_on(self) -> bool:
        return getattr(getattr(self, "cfg", None), "mouse_sprite", "on") != "off"

    def hand_shown(self) -> bool:
        return self.ptr_shown and self.sprite_on()

    def hand_frame(self) -> int:
        return 1 if self.ptr_down or time.monotonic() < self.ptr_flash else 0

    def hand_cells(self, region) -> list[tuple[int, int]]:
        """The hand's cells inside a screen region, relative to its top-left (the holes of an HD image)."""
        if not self.hand_shown():
            return []
        mx, my = self.mouse_position
        return [(mx + dx - region.x, my + dy - region.y) for dx, dy in cells(self.hand_frame())
                if region.contains(mx + dx, my + dy)]


def mouse_setting(cfg) -> str:
    """The one Settings choice behind the two config keys: hand | plain | off."""
    return "off" if cfg.mouse == "off" else "plain" if cfg.mouse_sprite == "off" else "hand"


MOUSE_CHOICES = (("hand", "On, with the pointer hand"), ("plain", "On, no pointer hand"), ("off", "Off (keyboard only)"))


def apply_mouse_setting(cfg, v: str) -> None:
    cfg.mouse, cfg.mouse_sprite = ("off" if v == "off" else "on"), ("on" if v == "hand" else "off")


# shared with rust/src/ui/pointer.rs tests::parity (keep the two lists identical)
VECTORS = (
    ("bar 120", [(0, 12), (14, 20), (21, 34), (36, 46), (48, 57), (59, 76), (78, 100)]),
    ("bar 80", [(0, 12), (14, 19), (20, 32), (34, 44), (46, 59), (61, 71)]),
    ("bar 60", [(0, 5), (6, 18), (20, 30), (32, 45), (47, 57)]),
)


def demo() -> None:
    assert all(len(f) == H and all(len(r) == W for r in f) for f in FRAMES)
    assert sig() == SIG, hex(sig())
    assert cells(0)[:3] == [(0, 0), (1, 0), (2, 0)] and len(cells(0)) == 25 and len(cells(1)) == 25
    assert palette((255, 179, 71)) == {"A": (255, 179, 71), "D": (140, 98, 39), "H": (255, 219, 162), "K": INK}
    a, b, c = (1, 1, 1), (2, 2, 2), (9, 9, 9)
    assert over("x", a, b, None, None) == ("x", a, b)
    assert over("x", a, b, c, None) == ("▀", c, b) and over("▀", a, b, None, c) == ("▀", a, c)
    assert over("▄", a, b, c, None) == ("▀", c, a) and over("█", a, b, None, c) == ("▀", a, c)
    for (name, want), w in zip(VECTORS, (120, 80, 60)):
        assert bar_spans(play_bar(w)) == want, (name, bar_spans(play_bar(w)))
    assert [play_bar(w)[bar_hit(play_bar(w), x)][2] for w, x in ((120, 0), (120, 36), (120, 86), (80, 47), (80, 68),
                                                                  (60, 1))] == \
        ["send", "stage", "quit", "settings", "quit", "pgup"]
    assert bar_hit(play_bar(120), 12) is None and bar_hit(play_bar(80), 79) is None
    assert play_bar(143) is BAR_FULL and play_bar(142) is BAR_MID and bar_width(BAR_FULL) == 143
    assert [play_bar(160)[bar_hit(play_bar(160), x)][2] for x in (59, 68, 80, 93)] == ["inventory", "skills", "journal", "why"]
    assert [title_keys_hit(x) for x in (0, 1, 3, 9, 10, 13, 14, 22, 26, 31, 32)] == \
        [None, "left", "right", "right", None, "up", "down", "down", "enter", "enter", None]
    g = [[(1, 1, 1)] * 8 for _ in range(4)]
    punch(g, [0, 10, 20, 30, 40, 50, 60, 70, 80], [0, 10, 20, 30, 40], (10, 20), [(1, 0), (7, 1)])
    assert [[p is None for p in r] for r in g] == [[False, True] + [False] * 6] * 2 + [[False] * 7 + [True]] * 2
    c = type("C", (), {"mouse": "on", "mouse_sprite": "on"})()
    for v, _ in MOUSE_CHOICES:
        apply_mouse_setting(c, v)
        assert mouse_setting(c) == v
    print("pointer ok — sprite sig, overlay rule, key bars at 120/80/60, title keys, HD holes, setting")


if __name__ == "__main__":
    demo()
