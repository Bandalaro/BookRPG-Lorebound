"""Combined title screen (game-ui-v2 stage 2): Diorama + Carousel + Lore Book. Mirror of rust/src/ui/title.rs.

Launch -> random world. The world's place + its LPC hero (lpc-everywhere.md: data/lpc_heroes.json) fill the scene
area at 1x (half-block: 1 art px = half a cell, a camera crop, never shrunk); the hero acts each chapter out with LPC
rows (idle / walk / spellcast / hurt). The BOOKRPG: LOREBOUND pixel logo floats over it with the hero's line under it.
Bottom-left, a carousel of the 10 worlds (◂ ▸ / h l / click) switches world through a pixel dissolve.
The parchment page (right; a bottom band when W < 100) is the chapter menu (↑↓ / click, ⏎ opens):
  I.   New      -> new_game anim -> NewGameScreen (displayed world preselected) -> ("new", brief)
  II.  Load     -> load_game anim -> LoadGameScreen                              -> ("load", slug)
  III. Settings -> SettingsScreen
  IV.  Quit     -> quit anim (fourth-wall threat, crack latch)                   -> "quit"
Backing out of New/Load returns here. The UI accent follows the current world.

Self-check: `python -m rpgtui.ui.title` (demo asserts). Run: `main()`.
"""
from __future__ import annotations

import functools
import math
import random
import time
from pathlib import Path
from types import SimpleNamespace

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Container
from textual.widget import Widget
from textual.widgets import Static

from . import hud, pixfont, pointer, theme
from ..art import engine, lpc, lpc_words, sixel
from ..pack import worldpack
from ..core.config import Config
from ..art.pixel_scene import Player, Scene, compose, fit, fit_crisp, grid_rich
from .pixfont import Canvas, hx
from .scene_view import (DRAW_EVERY, DT_MS, list_scenes, load_background, load_scene,  # noqa: F401 (re-export)
                         random_scene, world_name)
from .screens import CreditsScreen, LoadGameScreen, NewGameScreen, SettingsScreen

MENU = [k for k, _ in pixfont.CHAPTERS]
# which animation each chapter plays (settings keeps looping as the resting state)
ANIM = {"new": "new_game", "load": "load_game", "settings": "settings", "quit": "quit"}
WORLDS = list_scenes()
MOTE = (0xff, 0xf4, 0xd6)
INK_PILL = (0x14, 0x0e, 0x1c)    # the hero line's backing
IDLE_EVERY = 160          # frames an idle line stays before the next one
DISSOLVE_S = 0.6


# --- the LPC hero + place (lpc-everywhere.md) -----------------------------------------
TITLE_ROW = {"settings": "idle", "new_game": "walk", "load_game": "spellcast"}   # quit* -> hurt
HERO_STEP = 2            # title ticks per LPC frame: 16 fps -> 8 frames/s
FEET_ROW = 61            # LPC frame row of the feet (lpc_words.PAD)
VIEW_FOOT = 16           # half-block view: the feet stand this many px above the view's bottom (clear of the carousel)


def world_bg(world: str):
    """The world's shipped LPC place (lpc_heroes.json "place") when installed, else its own background; both 1x."""
    bg = load_background(world)
    name = lpc_words.heroes().get(world, {}).get("place")
    return lpc.Place(name, bg.crack) if name and name in lpc.places() else bg


def stand(bg, sc) -> tuple[int, int]:
    """(centre column, feet row) in art px: the place's stand point, else where the old sprite stood."""
    if hasattr(bg, "floor"):
        return bg.cx, bg.floor
    ax, ay = bg.anchor
    px = sc.anim("settings").frames[0].px
    return ax + len(px[0]) // 2, ay + max(y for y, r in enumerate(px) if any(r))


def hero_row(world: str, anim: str) -> str:
    row = "hurt" if anim.startswith("quit") else TITLE_ROW.get(anim, "walk")
    return row if lpc_words.drawable(lpc_words.heroes()[world]["spec"], row) else "walk"


@functools.lru_cache(maxsize=512)
def _hero_px(world: str, row: str, col: int):
    return engine.frame(lpc_words.heroes()[world]["spec"], row, "down", col)


def hero_frame(world: str, anim: str, t: int):
    """The hero's 64x64 RGBA frame, t title ticks into `anim`: idle breathes (the band's BOB rule), walk steps in
    place, hurt falls once and stays down, the rest loop; settings without an idle row stands still."""
    row = hero_row(world, anim)
    n = lpc_words.ROW_FRAMES[row]
    if row == "idle":
        col = 1 if t % 48 < 10 else 0
    elif anim == "settings":
        col = 0
    elif row == "hurt":
        col = min(n - 1, t // HERO_STEP)
    elif row == "walk":
        col = 1 + (t // HERO_STEP) % (n - 1)
    else:
        col = (t // HERO_STEP) % n
    return _hero_px(world, row, col)


def scene_px(bg, frame, hero, cx: int, floor: int, seed: int = 0, cracked: bool = False) -> list[list]:
    """The place + the LPC hero (feet on `floor`, centred on cx), 1x, with the chapter frame's screen FX."""
    fxs = list(frame.screen_fx)
    g = compose(bg, SimpleNamespace(px=[], focus=getattr(frame, "focus", False),
                                    screen_fx=[f for f in fxs if f == "blackout"]), seed=seed)
    if "blackout" not in fxs and hero:
        x0, y0 = cx - 32, floor - FEET_ROW
        for y, row in enumerate(hero):
            if 0 <= y0 + y < len(g):
                gr = g[y0 + y]
                for x, (r, gg, b, a) in enumerate(row):
                    if a >= 128 and 0 <= x0 + x < len(gr):
                        gr[x0 + x] = (r, gg, b)
    if cracked and bg.crack:
        for y, row in enumerate(bg.crack[:len(g)]):
            for x, p in enumerate(row[:len(g[0])]):
                if p is not None:
                    g[y][x] = p
    rest = [f for f in fxs if f != "blackout"]
    return Scene.apply_fx(g, rest, seed) if rest else g


def camera(img: list[list], w: int, h: int, cx: int, foot: int, view_foot: int) -> list[list]:
    """A w x h px window of img at 1x: art column cx on the centre column, art row `foot` on view row view_foot,
    clamped to the art (a view larger than the art is centred, edges repeated). Never scaled."""
    ih, iw = len(img), len(img[0])
    ox = max(0, min(iw - w, cx - w // 2)) if w <= iw else (iw - w) // 2
    oy = max(0, min(ih - h, foot - view_foot)) if h <= ih else (ih - h) // 2
    xs = [min(iw - 1, max(0, x + ox)) for x in range(w)]
    return [[r[x] for x in xs] for r in (img[min(ih - 1, max(0, y + oy))] for y in range(h))]


def head_chip(world: str) -> list[list]:
    """Carousel chip: 8 x 6 px of the world's scene at 1x around the hero's hair and eyes (3 cell rows)."""
    sc, bg = load_scene(world), world_bg(world)
    cx, floor = stand(bg, sc)
    hero = hero_frame(world, "settings", 20)
    g = scene_px(bg, sc.anim("settings").frames[0], hero, cx, floor)
    top = floor - FEET_ROW + next(y for y, r in enumerate(hero) if any(c[3] >= 128 for c in r))
    return [row[cx - 4:cx + 4] for row in g[top + 3:top + 9]]


HERO_H = 51              # px of an LPC body (feet to hair) the logo plaque must not hide (was 50; the wuxia topknot, owner OK 2026-12-01)


def view_foot(h: int) -> int:
    """View row of the hero's feet: VIEW_FOOT px above the bottom; a view shorter than the hero frames him head
    down (feet below the edge) instead of cutting his head off."""
    return max(h - VIEW_FOOT, min(h + 8, HERO_H + 2))


def logo_scale(w: int, h: int = 10 ** 6) -> int:
    """2 or 1 = the largest logo whose plaque fits the width and leaves the hero's head clear (<= 4 px of hair under
    it) in an h-px view; 0 = no logo (short views: the page's drop cap still reads LOREBOUND)."""
    for s in (2, 1):
        lw, lh = pixfont.logo_size(s)
        if w >= lw + 6 and h >= lh + HERO_H + VIEW_FOOT:
            return s
    return 0


_LAST_QUIT: dict[str, str] = {}


def pick_quit(sc, rnd=random) -> str:
    """A random quit animation of this world, never the one it played last time (twin: rust title::pick_quit)."""
    qs = sc.quits()
    pool = [q for q in qs if q != _LAST_QUIT.get(sc.id)] or qs
    _LAST_QUIT[sc.id] = q = rnd.choice(pool)
    return q


def strip_layout(h: int) -> tuple[int, int]:
    """(x0, top row) of the carousel: frame top at h-7, its name row at h-2."""
    return 1, h - 7


def strip_hit(x: int, y: int, h: int) -> int | None:
    """Mouse cell -> world offset (-2..2, arrows -1/+1), or None."""
    x0, r0 = strip_layout(h)
    if not r0 <= y <= r0 + 5:
        return None
    dx = x - x0
    if dx == 0:
        return -1
    if dx == 49:
        return 1
    for k, cx in ((-2, 2), (-1, 11), (0, 20), (1, 31), (2, 40)):
        if cx <= dx < cx + (10 if k == 0 else 8):
            return k
    return None


class TitleScene(pixfont.CellStatic):
    """The whole scene area as one cell canvas, re-rendered at 16 fps."""

    DEFAULT_CSS = "TitleScene { width: 1fr; height: 1fr; }"

    def __init__(self, world: str, **kw):
        super().__init__("", **kw)
        self.frame = 0
        self.cracked = False
        self.chips = {w: head_chip(w) for w in WORLDS}
        self.last: Canvas | None = None
        self.diss: tuple[float, list] | None = None     # (start time, frozen old cells)
        self._rank: tuple[tuple[int, int], list] = ((0, 0), [])
        self.hd = sixel.Painter()                       # §5 HD scene
        self.hd_key = None                              # what the cells last showed while HD is on
        self.holes: list[tuple[int, int]] = []          # text / chip cells the image leaves open
        self.load(world)

    def load(self, world: str) -> None:
        self.world, self.scene, self.bg = world, load_scene(world), world_bg(world)
        self.cx, self.floor = stand(self.bg, self.scene)
        self.accent = hx(theme.accent_for(world))
        self.play("settings")

    def play(self, anim: str) -> None:
        self.player = Player(self.scene, anim)
        self.line, self.line_t, self.idle_i, self.anim_t = "", self.frame, -1, self.frame

    def _scene(self) -> list[list]:
        hero = hero_frame(self.world, self.player.name, self.frame - self.anim_t)
        return scene_px(self.bg, self.player.frame, hero, self.cx, self.floor, self.frame, self.cracked)

    def switch(self, world: str) -> None:
        if self.last is not None:
            self.diss = (time.monotonic(), [[c[:] for c in row] for row in self.last.cells])
        self.cracked = False
        self.load(world)

    def on_mount(self) -> None:
        self.set_interval(1 / 16, self._tick)

    def on_click(self, event) -> None:
        k = strip_hit(event.x, event.y, self.size.height)
        if k:
            self.app.switch_world(k)

    def _tick(self) -> None:
        said = self.player.tick(DT_MS)
        if said:
            self.line, self.line_t = said, self.frame
        if self.player.name == "settings" and (not self.line or self.frame - self.line_t >= IDLE_EVERY):
            idle = self.scene.dialogue.get("settings", {}).get("idle") or [""]
            self.idle_i += 1
            self.line, self.line_t = idle[self.idle_i % len(idle)], self.frame
        if "crack" in self.player.frame.screen_fx:
            self.cracked = True
        self.bg.tick(DT_MS)
        self.frame += 1
        w, h = self.size.width, self.size.height
        if w < 10 or h < 8 or (self.frame % DRAW_EVERY and self.last is not None):
            return
        # §5 HD: this screen on top, no dissolve running, never on the terminal's last line
        r = self.region
        hd = bool(sixel.CELL) and not self.diss and self.app.screen is self.screen \
            and (r.width, r.height) == (w, h) and r.bottom < self.app.size.height
        key = (r, self.world, self.line) if hd else None
        if not hd or key != self.hd_key:   # HD: the cells (half-block snapshot + text) change only with the text layer
            self.last = self.render_canvas(w, h, hd)
            self.update(self._dissolve(self.last).rich())
            self.hd.reset()
        self.hd_key = key
        if hd and (self.hd.grid is None or self.frame % sixel.EVERY == 0):
            self.call_after_refresh(self._hd_send, r, *self.hd_grid(w, h))

    def _hd_send(self, r, grid, xb, yb) -> None:
        if self.app.screen is self.screen and sixel.CELL and self.hd_key and self.hd_key[0] == r and not self.diss:
            sixel.write(self.app, self.hd.paint(r.x, r.y, grid, xb, yb))

    def hd_geom(self, w: int, h: int) -> tuple[int, int, int, int, int]:
        """(s, lw, lh, wpx, hpx): the background (HD 384x192) at the largest whole scale s
        (device px per art px) that fits w x h cells; lw x lh = art px needed to cover the area."""
        cw, ch = sixel.CELL
        wpx, hpx = w * cw, h * ch
        s = max(1, min(wpx // self.bg.w, hpx // self.bg.h))
        return s, -(-wpx // s), -(-hpx // s), wpx, hpx

    def hd_grid(self, w: int, h: int):
        """The scene at native art resolution with holes over the text / chip cells -> (grid, x edges, y edges)."""
        (cw, ch), (s, lw, lh, wpx, hpx) = sixel.CELL, self.hd_geom(w, h)
        px = self._pixels(lw, lh, self._scene())
        for x, y in self.holes + self.app.hand_cells(self.region):   # the pointer hand's cells stay on top
            x0, x1 = x * cw // s, min(lw, -(-(x + 1) * cw // s))
            for yy in range(y * ch // s, min(lh, -(-(y + 1) * ch // s))):
                px[yy][x0:x1] = [None] * (x1 - x0)
        return px, sixel.edges(lw, s, 1, wpx), sixel.edges(lh, s, 1, hpx)

    # --- drawing ------------------------------------------------------------------
    def _pixels(self, w: int, h: int, img: list[list]) -> list[list]:
        """The pixel layer, w x h px: the scene at 1x through the camera (hero centred, feet VIEW_FOOT px above
        the bottom), dust motes, the logo."""
        px = camera(img, w, h, self.cx, self.floor, view_foot(h))
        for i in range(12):   # dust motes: drift up 0.1 px/frame with a sine sway, 50% over the scene
            s = hud.fnv1a32(f"mote{i}".encode())
            y = int(((s >> 16) % h - self.frame * 0.1) % h)
            x = (s % w + round(1.5 * math.sin(self.frame * 0.05 + i))) % w
            px[y][x] = pixfont.lerp(px[y][x], MOTE, .5)
        scale = logo_scale(w, h)
        if scale:
            lw, _ = pixfont.logo_size(scale)
            pixfont.draw_logo(px, (w - lw) // 2, 2, scale, self.accent, self.frame)
        return px

    def render_canvas(self, w: int, h: int, hd: bool = False) -> Canvas:
        """The cell layer. hd (§5): the hero line shows whole (typing would repaint the cells under the
        image), sits clear of the HD logo, and self.holes = the cells drawn over the pixel layer."""
        cv = Canvas(w, h)
        cv.pixels(0, 0, self._pixels(w, h * 2, self._scene()))
        base = [row[:] for row in cv.cells]
        x0, r0 = strip_layout(h)
        ls = logo_scale(w, 2 * h)
        row = (2 + pixfont.logo_size(ls)[1] - 1) // 2 + 2 if ls else 0
        if hd:
            s, lw = self.hd_geom(w, h)[:2]
            row = max(row, ((2 + pixfont.logo_size(logo_scale(lw))[1]) * s - 1) // sixel.CELL[1] + 2)
        self._hero_line(cv, w, row, r0)
        self._carousel(cv, x0, r0)
        self.holes = [(x, y) for y in range(h) for x in range(w) if cv.cells[y][x] is not base[y][x]] if hd else []
        return cv

    def _hero_line(self, cv: Canvas, w: int, row: int, limit: int) -> None:
        """The hero's line, whole (the old typewriter left stray first letters under the logo), on an ink pill."""
        if not self.line or row >= limit:
            return
        full = " “" + self.line.replace("*", "").replace("_", "").strip() + "” "
        if len(full) > w - 2:
            full = full[:w - 4] + "… "
        cv.text((w - len(full)) // 2, row, full, hx(theme.BASE["lb-text"]), bg=INK_PILL, style="italic")

    def _carousel(self, cv: Canvas, x0: int, r0: int) -> None:
        i = WORLDS.index(self.world)
        acc = self.accent
        for k, cx in ((-2, 2), (-1, 11), (1, 31), (2, 40)):
            chip = self.chips[WORLDS[(i + k) % len(WORLDS)]]
            cv.pixels(x0 + cx, r0 + 1, [[tuple(v // 2 for v in p) for p in row] for row in chip])
        fx = x0 + 20
        cv.pixels(fx + 1, r0 + 1, self.chips[self.world])
        cv.text(fx, r0, "┏" + "━" * 8 + "┓", acc, shade=True)
        for r in (1, 2, 3):
            cv.text(fx, r0 + r, "┃", acc, shade=True)
            cv.text(fx + 9, r0 + r, "┃", acc, shade=True)
        cv.text(fx, r0 + 4, "┗" + "━" * 8 + "┛", acc, shade=True)
        cv.text(x0, r0 + 2, "◂", acc, style="bold", shade=True)
        cv.text(x0 + 49, r0 + 2, "▸", acc, style="bold", shade=True)
        name = world_name(self.world).upper()
        cv.text(fx + 5 - len(name) // 2, r0 + 5, name, acc, style="bold", shade=True)

    def _dissolve(self, cv: Canvas) -> Canvas:
        """Stage 1 pixel-dissolve: old frame fills with the panel colour in hash order, then the new reveals."""
        if not self.diss:
            return cv
        t0, old = self.diss
        p = (time.monotonic() - t0) / DISSOLVE_S
        if p >= 1 or len(old) != cv.h or len(old[0]) != cv.w:
            self.diss = None
            return cv
        if self._rank[0] != (cv.w, cv.h):
            self._rank = ((cv.w, cv.h), [[hud.dissolve_rank(x, y) for x in range(cv.w)]
                                         for y in range(cv.h)])
        rank = self._rank[1]
        cut = int(min(1.0, p * 2 if p < .5 else (p - .5) * 2) * 0x10000)
        out = Canvas(cv.w, cv.h)
        out.cells = [[c[:] for c in row] for row in (old if p < .5 else cv.cells)]
        panel = hx(theme.BASE["lb-panel"])
        for y in range(cv.h):
            for x in range(cv.w):
                if (rank[y][x] < cut) if p < .5 else (rank[y][x] >= cut):
                    out.cells[y][x] = [" ", None, panel, ""]
        return out


class Page(Widget):
    """The parchment chapter menu; click a chapter to select it."""

    DEFAULT_CSS = "Page { width: 26; height: 1fr; }"

    def __init__(self, **kw):
        super().__init__(**kw)
        self.sel, self.band = 0, False

    def render(self) -> Text:
        return pixfont.page(self.size.width, self.size.height, self.sel, self.band)

    def on_click(self, event) -> None:
        """A click picks a chapter; a click on the picked one opens it."""
        i = pixfont.chapter_at(self.size.width, self.size.height, self.band, event.y)
        if i is None:
            return
        if i == self.sel:
            self.app.action_commit()
        else:
            self.app.select(i)

    def on_mouse_scroll_up(self, _) -> None:
        self.app.action_up()

    def on_mouse_scroll_down(self, _) -> None:
        self.app.action_down()


class KeyRow(Static):
    """The title's key row: a click on a key does what the key does."""

    def on_click(self, event) -> None:
        k = pointer.title_keys_hit(event.x)
        if k in ("left", "right"):
            self.app.action_world(-1 if k == "left" else 1)
        elif k:
            getattr(self.app, {"up": "action_up", "down": "action_down", "enter": "action_commit"}[k])()


class TitleApp(pointer.PointerApp):
    CSS = theme.CSS + """
    #main { height: 1fr; layout: horizontal; }
    #main.band { layout: vertical; }
    #scene { height: 100%; }
    #main.band #scene { height: 1fr; }
    #page { width: 26; height: 1fr; margin: 1 0 2 0; }
    #main.band #page { width: 1fr; height: 7; margin: 0; }
    #keys { height: 1; background: $lb-panel; }
    #toosmall { width: 1fr; height: 1fr; content-align: center middle; display: none; }
    """
    BINDINGS = [Binding("up", "up", "Up", show=False), Binding("down", "down", "Down", show=False),
                Binding("left,h", "world(-1)", "World", show=False),
                Binding("right,l", "world(1)", "World", show=False),
                Binding("enter", "commit", "Select", show=False), Binding("ctrl+c", "quit", "Quit", show=False),
                Binding("c", "credits", "Credits", show=False), Binding("f", "fame", "Hall of Fame", show=False)]

    def __init__(self, scene=None):
        self.world = (scene or random_scene()).id
        self.lb_vars = theme.variables(self.world)   # before App.__init__ reads CSS variables
        super().__init__()
        self.cfg = Config.load()
        self.sel = 0
        self.pending: str | None = None          # chapter whose action is playing out

    def get_css_variables(self) -> dict[str, str]:
        theme.CURRENT.update(self.lb_vars)
        return {**super().get_css_variables(), **self.lb_vars}

    def set_world(self, world: str | None) -> None:
        """Re-tint the whole UI to a world's accent (also used by the New Game preview)."""
        self.lb_vars = theme.variables(world)
        self.refresh_css()

    def compose(self) -> ComposeResult:
        with Container(id="main"):
            yield TitleScene(self.world, id="scene")
            yield Page(id="page")
        yield KeyRow(id="keys")
        yield Static(id="toosmall")

    def on_mount(self) -> None:
        self.title = "BookRPG"
        self._render_keys()
        self.on_resize()
        self.set_interval(1 / 16, self._watch_action)
        from ..core import hw   # low-end-phase-CDE.md §C: first-run calibration of a local Ollama model, off the UI thread
        hw.first_run(self.cfg, self._calibrated)

    def _calibrated(self, msg: str) -> None:
        try:
            self.call_from_thread(self.notify, msg, timeout=15)
        except Exception:  # noqa: BLE001 - the title already closed; hw.json is written either way
            pass

    def on_resize(self, event=None) -> None:
        """Too-small guard (§1.1) + page placement: right column at W >= 100, else a bottom band."""
        w, h = (event.size if event else self.size)
        small = hud.too_small(w, h)
        self.query_one("#main").display = self.query_one("#keys").display = not small
        ts = self.query_one("#toosmall", Static)
        ts.display = small
        ts.update(hud.too_small_text(w, h))
        band = w < hud.SIDEBAR_MIN_W
        self.query_one("#main").set_class(band, "band")
        page = self.query_one("#page", Page)
        page.band = band
        page.refresh()

    def _render_keys(self) -> None:
        t = Text(" ")
        for i, (k, label) in enumerate(pointer.TITLE_KEYS):
            if i:
                t.append(" · ", style=theme.s("$lb-muted"))
            t.append(k, style=theme.s("bold $lb-accent"))
            t.append(" " + label, style=theme.s("$lb-muted"))
        t.append(" · ", style=theme.s("$lb-muted"))
        t.append("c", style=theme.s("bold $lb-accent"))
        t.append(" credits", style=theme.s("$lb-muted"))
        self.query_one("#keys", Static).update(t)

    def action_fame(self) -> None:   # legacy-ironman.md: the Hall of Fame from the title (also f in the Hall of Saves)
        if not self.pending:
            from . import views
            self.push_screen(views.hall_screen(Path(self.cfg.games_dir)))

    def action_credits(self) -> None:
        if not self.pending:
            self.push_screen(CreditsScreen([w["spec"] for w in lpc_words.heroes().values()] if lpc.available() else []))

    # --- an action animation finished -> resolve ------------------------------
    def _watch_action(self) -> None:
        view = self.query_one("#scene", TitleScene)
        if not (self.pending and view.player.done):
            return
        key, self.pending = self.pending, None
        if key == "quit":
            self.exit(result="quit")         # crack latch / blackout baked into the last frame
            return
        if key == "new":
            self.push_screen(NewGameScreen(self.world, self.cfg.games_dir), self._new_done)
        else:
            self.push_screen(LoadGameScreen(self.cfg.games_dir), self._load_done)

    def _back_to_menu(self) -> None:
        self.set_world(self.world)
        self._render_keys()
        self.query_one("#scene", TitleScene).play("settings")

    def _new_done(self, brief: dict | None) -> None:
        if brief and brief.get("ng_plus"):   # legacy-ironman.md New Game+: the legend's world + LEGENDS.md
            from ..pack import legacy
            r = legacy.ng_plus(Path(self.cfg.games_dir), brief["ng_plus"])
            if "error" in r:
                self.notify(f"Could not start New Game+: {r['error']}", severity="error")
                brief = None
            else:
                brief["pack_game"] = Path(r["game"]).name
        elif brief and brief.get("pack"):
            try:   # unwrap only on Begin, so a cancelled New Game leaves nothing behind
                brief["pack_game"] = worldpack.unpack(Path(brief["pack"]), Path(self.cfg.games_dir)).name
            except (OSError, ValueError) as e:
                self.notify(f"Could not load that world pack: {e}", severity="error")
                brief = None
        if brief is None:
            self._back_to_menu()
        elif brief.get("pack") and not brief.get("ng_plus") and self._year_pick(brief):
            return   # lineage-integration.md: the year picker exits when the player picks a date
        else:
            self.exit(result=("new", brief))

    def _year_pick(self, brief: dict) -> bool:
        """A pack that carries a lineage: open the game's save, show the timeline + start dates, then
        lineage.start_at BEFORE the first turn (the .genesis snapshot then holds the settled world). Mid-story heroes
        without stored beats get the extraction pass in the first idle wave (engine._fill_ghost). False = no
        lineage (start as before)."""
        from ..world import lineage
        from ..core import store
        try:
            root = store.open_campaign(Path(self.cfg.games_dir) / brief["pack_game"])[0]
            tl = lineage.timeline(root)
        except Exception:   # noqa: BLE001 - an unreadable ledger: the pack starts as a plain world
            return False
        choices = lineage.start_choices(tl, self.cfg.player_alias)
        if not choices:
            return False

        def picked(date) -> None:
            r = lineage.start_at(root, int(date))
            if "error" in r:
                self.notify(f"Start date not applied: {r['error']}", severity="warning")
            self.exit(result=("new", brief))
        from .screens import YearScreen
        self.push_screen(YearScreen(tl, choices), picked)
        return True

    def _load_done(self, slug: str | None) -> None:
        if slug is None:
            self._back_to_menu()
        else:
            self.exit(result=("load", slug))

    # --- input --------------------------------------------------------------------
    def select(self, i: int) -> None:
        if not self.pending:
            self.sel = i % len(MENU)
            page = self.query_one("#page", Page)
            page.sel = self.sel
            page.refresh()

    def action_up(self) -> None:
        self.select(self.sel - 1)

    def action_down(self) -> None:
        self.select(self.sel + 1)

    def switch_world(self, k: int) -> None:
        if self.pending or not k:
            return
        self.world = WORLDS[(WORLDS.index(self.world) + k) % len(WORLDS)]
        self.query_one("#scene", TitleScene).switch(self.world)
        self.set_world(self.world)
        self._render_keys()

    def action_world(self, k: int) -> None:
        self.switch_world(k)

    def action_commit(self) -> None:
        if self.pending:
            return
        key = MENU[self.sel]
        if key == "settings":
            def saved(cfg):
                if cfg is not None:
                    self.cfg = cfg
            self.push_screen(SettingsScreen(self.cfg), saved)
            return
        # new / load / quit — play that action's animation; _watch_action resolves on done
        self.pending = key
        view = self.query_one("#scene", TitleScene)
        view.cracked = False
        view.play(pick_quit(view.scene) if key == "quit" else ANIM[key])


def main(scene_id: str | None = None):
    return TitleApp(load_scene(scene_id) if scene_id else None).run()


# --- self-check -------------------------------------------------------------
def demo() -> None:
    ids = list_scenes()
    assert len(ids) == 10, f"expected 10 genre scenes, found {len(ids)}: {ids}"
    # nearest-neighbour downscale (rust fit_tests has the same vector): the centre px of each block, never a mean
    b = [[(0, 0, 0), (10, 10, 10), None, None], [(20, 20, 20), (31, 31, 31), None, (1, 1, 1)]]
    assert fit(b, 2, 1) == [[(10, 10, 10), None], [(31, 31, 31), (1, 1, 1)]], fit(b, 2, 1)
    g = fit([[(9, 9, 9)] * 384 for _ in range(192)], 96, 24)
    assert (len(g[0]), len(g)) == (96, 48), "HD 384x192 art -> 96x24 cells"
    big = [[(x % 7 * 30, y % 5 * 40, 9) for x in range(384)] for y in range(192)]
    for cols, rows, want in ((96, 24, (96, 48)), (60, 20, (60, 30)), (200, 60, (192, 96)), (120, 40, (120, 60)),
                             (180, 40, (160, 80)), (400, 100, (384, 192))):   # 2x2 blocks when close enough
        g = fit_crisp(big, cols, rows)
        assert (len(g[0]), len(g)) == want, (cols, rows, len(g[0]), len(g))
    g = fit_crisp(big, 200, 60)
    assert g[5][7] == big[11][15]                  # 2x2 block at (14, 10): its centre px, unchanged
    assert {p for r in g for p in r} <= {p for r in big for p in r}   # no invented (averaged) colours
    for sid in ids:
        sc = load_scene(sid)
        bg = load_background(sid)
        assert sc.title and sc.character, f"{sid} manifest incomplete"
        assert (bg.w, bg.h) == (384, 192), f"{sid} background not 384x192"
        assert bg.anchor == (128, 56), f"{sid} sprite anchor {bg.anchor}"
        px = sc.anim("settings").frames[0].px
        assert (len(px[0]), len(px)) == (128, 128), f"{sid} sprite not 128x128"
        chip = head_chip(sid)
        assert (len(chip[0]), len(chip)) == (8, 6), f"{sid} chip {len(chip[0])}x{len(chip)}"
        # lpc-everywhere: the logo shrinks, then hides, rather than cover the hero's head
        assert (logo_scale(160, 100), logo_scale(120, 84), logo_scale(90, 44), logo_scale(112)) == (2, 1, 0, 2)
        assert (view_foot(92), view_foot(76), view_foot(44)) == (76, 60, 52)
        # lpc-everywhere: an LPC hero for every world, each chapter row drawable (or the walk fallback), 1x
        wb = world_bg(sid)
        cx, fl = stand(wb, sc)
        assert 32 <= cx <= wb.w - 32 and FEET_ROW <= fl < wb.h, (sid, cx, fl)
        for anim in ("settings", "new_game", "load_game", "quit"):
            f = hero_frame(sid, anim, 7)
            assert len(f) == 64 and 500 < sum(c[3] >= 128 for r in f for c in r) < 2600, (sid, anim)
        g = scene_px(wb, sc.anim("settings").frames[0], hero_frame(sid, "settings", 0), cx, fl)
        assert g[fl][cx] != wb.px[fl][cx] or g[fl - 20][cx] != wb.px[fl - 20][cx], f"{sid}: hero not drawn"
        v = camera(g, 120, 80, cx, fl, 64)
        assert v[64][60] == g[fl][cx] or (len(v), len(v[0])) == (80, 120)
        assert sc.dialogue["settings"]["idle"], f"{sid} has no idle lines"
        assert sc.quits()[0] == "quit", f"{sid} has no quit"
        for name in [ANIM[k] for k in MENU if k != "quit"] + sc.quits():   # every quit variant plays + finishes
            p = Player(sc, name)
            grid = compose(bg, p.frame, cracked=True)
            # HD 384x192 art: native at 384x96 cells, nearest-neighbour downscaled to fit (crisp 2x2 blocks at 200x60)
            for cols, rows, want in ((96, 24, (96, 24)), (60, 20, (60, 15)), (200, 60, (192, 48))):
                g = fit_crisp(grid, cols, rows)
                assert (len(g[0]), len(g) // 2) == want, f"{sid}/{name} fit {cols}x{rows} -> {len(g[0])}x{len(g)//2}"
            assert len(grid_rich(fit(grid, 96, 24)).plain.splitlines()) == 24
            if not p.a.loop:
                for _ in range(2000):
                    p.tick(DT_MS)
                    if p.done:
                        break
                assert p.done, f"{sid}/{name} never finished"
    assert lpc_words.heroes().keys() == set(ids)
    # carousel hit-test: arrows, side chips, centre frame
    h = 30
    _, r0 = strip_layout(h)
    assert strip_hit(1, r0 + 2, h) == -1 and strip_hit(50, r0 + 2, h) == 1
    assert strip_hit(3, r0 + 1, h) == -2 and strip_hit(25, r0, h) == 0 and strip_hit(45, r0 + 3, h) == 2
    assert strip_hit(25, r0 - 1, h) is None
    # full scene canvas renders at the three verification sizes' scene areas
    ts = TitleScene(ids[0])
    for w, hh in ((94, 39), (80, 16), (60, 12)):
        cv = ts.render_canvas(w, hh)
        lines = cv.rich().plain.split("\n")
        assert len(lines) == hh and all(len(ln) == w for ln in lines), (w, hh)
        assert world_name(ids[0]).upper() in lines[hh - 2]
    print(f"title demo ok — {len(ids)} worlds, chips, carousel hits, scene canvas at 3 sizes")


if __name__ == "__main__":
    demo()
