"""Textual TUI — the player-facing frontend. Dark, bordered, opencode/Claude-Code
style. A settings modal (BYOK / Bedrock) and a streaming story transcript.

Caller: __main__.py. Drives RPGEngine in a background thread.
"""
from __future__ import annotations

import random
import re
import threading
import time
from pathlib import Path

from textual import work
from textual.actions import SkipAction
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll

from textual.widgets import Input, Static

from rich.color import Color
from rich.style import Style
from rich.text import Text

from ..core.config import Config, switch_on
from ..core import engine as eng
from ..core.engine import CODE_CMDS, GAME_ASKS, HOME_ASKS, PREPARING, READ_ONLY, SAVING, WRITING, RPGEngine, code_command
from .loader import COLS as LOADER_COLS, Loader, mood
from ..core import store
from ..memory import guard as cguard   # content guard v1 (content-guard.md)
from ..art import assetlib, assetui, lookui, lpc_look, lpc_words, sixel
from . import fx, gmtext, hud, pointer, sceneview, stage, theme, views
from ..core import engine_native
from ..pack import export, worldpack
from ..memory import ftsindex, memory
from ..games import diceledger
from . import feedbackfx, whyview
from ..memory import knows
from ..art import looks
from ..world import needs
from ..ai import suggest
from ..core import tokens
from ..art.loaderart import shrink
from ..art.pixel_scene import grid_rich
from .pixfont import CellStatic
from .scene_view import DRAW_EVERY, FPS
from .screens import CreditsScreen, SettingsScreen, brief_text  # noqa: F401 (SettingsScreen re-exported)


class Chip(Static):
    """Quick-command chip under YOUR MOVE: a click puts a /command in the prompt; a bare name opens that view."""

    def __init__(self, cmd: str):
        super().__init__(f" {cmd} ", classes="chip")
        self.cmd = cmd

    async def on_click(self) -> None:
        if self.cmd.startswith("/"):
            self.app.fill_prompt(f"{self.cmd} ")
        else:
            await self.app.run_action(self.cmd)     # inventory | skills


class Prompt(Input):
    """YOUR MOVE. While it is empty, i / j / k / m / w (and p in the scene view) are not typed: they reach the app keys."""

    def check_consume_key(self, key: str, character: str | None) -> bool:
        view = key in ("i", "j", "k", "m", "w") or (key == "p" and self.app.scene_on)   # lpc-look.md: p = the painting
        return False if view and not self.value else super().check_consume_key(key, character)

    def on_key(self, event) -> None:
        """feedback-fx.md: any key skips the playing feedback FX; the key is not stopped (it still types)."""
        self.app.skip_ffx()
        self.app.input_t = time.monotonic()   # render-performance.md: the band holds still while you type


class Ffx(CellStatic):
    """The classic feedback FX overlay (feedback-fx.md): a click skips it."""

    def on_click(self) -> None:
        self.app.skip_ffx()


class Band(CellStatic):
    """The theatre band: a click on a figure / the place writes a look at it into YOUR MOVE (not sent)."""

    def on_click(self, event) -> None:
        self.app.band_click(event.x, event.y)


class SceneView(CellStatic):
    """lpc-ui.md §5 scene view (m): a click on a figure / the place writes a look at it into YOUR MOVE."""

    def on_click(self, event) -> None:
        self.app.scene_click(event.x)


class KeyBar(Static):
    """Bottom key bar (pointer.play_bar: the same items and cells as the Rust app); a click runs the key."""

    async def on_click(self, event) -> None:
        items = pointer.play_bar(self.size.width)
        i = pointer.bar_hit(items, event.x)
        if i is not None:
            await self.app.bar_action(items[i][2])


class RPGApp(pointer.PointerApp):
    """In-game screen. start = ("new", brief_dict) | ("load", slug) | None (GM decides)."""

    CSS = theme.CSS + """
    Screen { layers: default dice; }
    #bar { height: 1; background: $lb-panel; }
    #main { height: 1fr; }
    #storycol { width: 1fr; height: 1fr; }
    #stage { height: 9; display: none; }
    #locstrip { height: 1; display: none; }
    #transcript { height: 1fr; width: 1fr; padding: 0 2; }
    #sceneview { height: 1fr; width: 1fr; display: none; background: #0b0d1c; }
    #sidebar { width: 36; display: none; }   /* hud.SIDEBAR_W */
    #hero { height: 9; }
    #vitals { height: auto; }
    #scenebox { height: 1fr; }
    #hud { height: 1; padding: 0 2; display: none; }
    .gm { padding: 1 0 0 0; }
    #dock { height: 6; }
    #dockcol { width: 1fr; height: 6; align-vertical: bottom; }
    #status { height: 1; padding: 0 1; }
    #prompt-box { height: 4; }
    Input#prompt { border: none; background: $lb-panel; height: 1; padding: 0; }
    #chips { height: 1; }
    .chip { width: auto; margin-right: 1; background: $lb-panel-hi; color: $lb-muted; }
    .chip:hover { color: $lb-accent; }
    .you { color: $lb-accent; text-style: bold; padding: 1 0 0 0; }
    #fxo, #wipe { layer: dice; display: none; width: auto; height: auto; background: $lb-panel; }
    #ffx { layer: dice; display: none; width: 34; height: auto; background: $lb-panel; border: round $lb-accent; }
    #toosmall { width: 1fr; height: 1fr; content-align: center middle; display: none; }
    #keys { height: 1; background: $lb-panel; }
    """
    BINDINGS = [
        ("ctrl+s", "settings", "Settings"),
        ("ctrl+c", "quit", "Quit"),
        ("f2", "stage", "Stage"),
        ("pageup", "page(-1)", "Scroll up"),
        ("pagedown", "page(1)", "Scroll down"),
        # inventory-and-skill-tree.md: i / k open the views only while YOUR MOVE is empty (else they are typed)
        Binding("i", "key_view('inventory')", "Inventory", show=False, priority=True),
        Binding("k", "key_view('skills')", "Skill tree", show=False, priority=True),
        Binding("m", "key_view('scene_view')", "Scene", show=False, priority=True),   # lpc-ui.md §5
        Binding("w", "key_view('why')", "Why", show=False, priority=True),            # recall-why-view.md
        Binding("j", "key_view('journal')", "Journal", show=False, priority=True),    # phase6-ui-audit.md: quests etc.
        Binding("p", "painting", "Painting", show=False, priority=True),             # lpc-look.md: in the scene view
        Binding("escape", "close_scene", show=False),
        Binding("ctrl+o", "import_art", "Import art", show=False),     # player-assets.md: the 📌 pin
        Binding("f1", "credits", "Credits", show=False),                 # lpc-art.md: the Credits screen
    ]

    def __init__(self, start=None, world: str | None = None):
        self.start = start
        self.cfg = Config.load()
        self.game_dir = None              # the campaign: its game.db root (store.VPath) once known
        self.opened = ""                  # what opening it did: imported / reimported / conflict / ok
        self.refused = ""                 # legacy.load_check: why this Ironman save must not be played
        if start and start[0] == "load":
            self.game_dir, self.opened = store.open_campaign(Path(self.cfg.games_dir) / start[1])
            from ..pack import legacy
            self.refused = legacy.load_check(self.game_dir, Path(self.cfg.games_dir))
        # a New Game keeps the picked world; a loaded one resolves it from CAMPAIGN.md (§1.6)
        self.world = world or (start[1].get("world") if start and start[0] == "new" else None) \
            or (hud.world_for(self.game_dir) if self.game_dir else None)
        self.lb_vars = theme.variables(self.world)   # before App.__init__ reads CSS variables
        super().__init__()
        self.h: dict | None = None        # last HUD read (None = no baseline yet)
        self.stage = self._stage(None)      # theatre band (stage 4); rebuilt when the backdrop changes
        self.stage_force: bool | None = None   # F2 override of the auto 13 / 9 / hidden rows
        self.stage_rows = 0
        self.stage_look: tuple = (None, None)  # (time of day, weather)
        self.room = None                       # §4.z roomkit backdrop of the player's real place
        self.figs: list = []                   # §4.z kit figures of the cast (hero first)
        self.scene_on = False                  # lpc-ui.md §5: m shows the scene view instead of band + STORY
        self.sv_key = None                     # what the scene view last drew
        self.sv_xs: list[int] = []             # its figures' x centres (cells), for clicks
        self.sv_frames: dict = {}              # id(fig) -> (fig, frames): the poses each figure acts out
        self.sv_paint = False                  # lpc-look.md: p shows the place's imported picture, framed
        self.scene_sig = None                  # (position, present) the room + figs were resolved for
        self.scene_seq = 0                     # only the newest off-thread resolve is applied
        self.hd = sixel.Painter()              # §5 HD band
        self.hd_key = None                     # what the band's cells last showed while HD is on
        self.status_text = ""
        self.juice: dict[str, tuple[str, float, float]] = {}   # track -> (kind, old value, t0)
        self.fx_t = {"shake": -9.0, "dp": -9.0, "wipe": -9.0}  # start times of the one-shot effects
        self.fx_queue: list[str] = []
        self.fx_clip = None
        self.fx_t0 = 0.0
        self.ffx: list[dict] = []       # feedback-fx.md: queued effects (feedbackfx.trigger dicts), max FFX_MAX a turn
        self.ffx_cur: dict | None = None
        self.ffx_t0, self.ffx_seed = 0.0, 0
        self.ffx_hd = sixel.Painter()    # the overlay's own Sixel image while HD is on
        self.wipe_lines: list[Text] = []
        self.wipe_rank: list[list[int]] = []
        self.engine: RPGEngine | None = None
        self._gm_md: Static | None = None
        self._gm_buf = ""
        self._gm_mark = 0        # start of the current assistant message in _gm_buf
        self._gm_line = 0        # end of the last completed line fed to the corner loader
        self._dirty = False
        self._quit_after = False   # quit asked while the turn was being saved: exit when it ends
        self.input_t = 0.0         # last keystroke in YOUR MOVE / streamed GM text (render-performance.md)
        self.ticks = 0
        self.busy = False          # a GM turn is running (the inventory won't write under it)
        self._tok, self._turn_text = 0, None   # phase6-robustness.md: the running turn's token (esc cancels it)
        self.equip_queue: list[str] = []   # app equipment lines, prefixed to the next message sent to the GM
        self.equip_dirty = False            # an inventory equip since the view opened: the hero figure re-dresses
        # player-assets.md: art imported in the New Game forge waits here until the campaign folder exists
        self.pending_art: list[dict] = list(start[1].get("art") or []) if start and start[0] == "new" else []

    def get_css_variables(self) -> dict[str, str]:
        theme.CURRENT.update(self.lb_vars)
        return {**super().get_css_variables(), **self.lb_vars}

    def compose(self) -> ComposeResult:
        yield Static(id="bar")
        with Horizontal(id="main"):
            with Vertical(id="storycol"):
                yield Band(id="stage")
                yield Static(id="locstrip")
                story = VerticalScroll(id="transcript", classes="window")
                story.border_title = "STORY"
                yield story
                yield SceneView(id="sceneview")
            with Vertical(id="sidebar"):
                yield CellStatic(id="hero", classes="window")
                v = Static(id="vitals", classes="window")
                v.border_title = "VITALS"
                yield v
                sc = Static(id="scenebox", classes="window")
                sc.border_title = "SCENE"
                yield sc
        yield Static(id="fxo")
        yield Ffx(id="ffx")
        yield Static(id="wipe")
        with Horizontal(id="dock"):           # corner loader | hud + status + YOUR MOVE, bottom-aligned
            yield Loader(id="loader")
            with Vertical(id="dockcol"):
                yield Static(id="hud")
                yield Static("", id="status")
                with Vertical(id="prompt-box", classes="window") as box:
                    box.border_title = "YOUR MOVE"
                    yield Prompt(placeholder="What do you do?", id="prompt")
                    with Horizontal(id="chips"):
                        for c in hud.CHIPS:
                            yield Chip(c)
                        yield assetui.PinButton(id="pin")
        yield Static(id="toosmall")
        yield KeyBar(id="keys")

    def on_mount(self) -> None:
        self.title = "BookRPG"
        note = {"imported": "Opened a skill save: it now plays from game.db (your .md folder is unchanged; it is "
                            "refreshed when you quit).",
                "reimported": "This save was changed outside the app since you last played: loaded the newer files "
                              "(the previous game.db is in .backup/).",
                "conflict": "This save was changed outside the app AND has unexported play here: kept the app's "
                            "version; the outside copies are in .backup/outside-*/."}.get(self.opened)
        if note:
            self.notify(note, timeout=12, severity="warning" if self.opened == "conflict" else "information")
        if self.game_dir is not None:
            from ..core import migrate
            mig = migrate.load_notice(self.game_dir)   # once, after the 0.10 -> 0.11 hop (meta `migrated`)
            if mig:
                self.notify(mig, timeout=12)
        self._refresh_hud()      # first read = baseline, no juice
        self.on_resize()
        self.set_interval(1 / 20, self._flush_gm)
        self.set_interval(1 / FPS, self._tick)
        if self.start and self.start[0] == "load" and self.game_dir is not None:
            try:   # lpc-everywhere.md bug 6: the last scene at once; the resume turn streams under it later
                recap = export.last_scene(self.game_dir)
            except (OSError, ValueError):
                recap = ""
            if recap:
                self._add_gm(recap)
        if self.refused:   # the save stays untouched; nothing is sent to the model
            self._add_gm(f"**This Ironman save cannot be played.**\n\n```\n{self.refused}\n```")
            self.query_one("#prompt", Input).disabled = True
        elif not self.cfg.is_ready():
            self.action_settings()
        else:
            self._start_engine()

    # --- HUD + juice (game-ui-v2 stage 1) ---
    def on_resize(self, event=None) -> None:
        w, h = (event.size if event else self.size)
        small = hud.too_small(w, h)
        for wid in ("#bar", "#main", "#dock", "#keys"):
            self.query_one(wid).display = not small
        self.query_one("#sidebar").display = w >= hud.SIDEBAR_MIN_W
        self.hd_key = None                     # layout moved: repaint the cells, then the image
        self.stage_rows = 0 if small or self.stage is None else stage.rows_for(h, self.stage_force)
        band = self.query_one("#stage")
        band.styles.height = self.stage_rows or 9
        band.display = self.query_one("#locstrip").display = self.stage_rows > 0 and not self.scene_on
        self.query_one("#transcript").display = not self.scene_on
        self.query_one("#sceneview").display = self.scene_on and not small
        self.query_one("#hud").display = not small and w < hud.SIDEBAR_MIN_W
        ts = self.query_one("#toosmall", Static)
        ts.display = small
        ts.update(hud.too_small_text(w, h))
        self._render_bars()

    def _render_bars(self) -> None:
        w = self.size.width
        t = Text()
        t.append(" ◆ ", style=theme.s("bold $lb-accent"))
        t.append("BOOKRPG", style="bold")
        right = ""
        if self.h:
            where = self.h["title"]
            right = " · ".join(x for x in (hud.short(self.h["world_date"]), hud.short(self.h["position"])) if x)
        elif self.start and self.start[0] == "new":
            where = f"new campaign · {self.start[1].get('genre', '')}"
        else:
            where = ""
        if where:
            t.append(f" ▸ {where}", style=theme.s("$lb-muted"))
        self.query_one("#bar", Static).update(hud.bar_text(t, right + " ", w))
        self.query_one("#keys", Static).update(pointer.bar_text(pointer.play_bar(w)))
        st = Text(self.status_text, style=theme.s("$lb-accent"))
        self.query_one("#status", Static).update(
            hud.bar_text(st, self.h["turn"] if self.h else "", max(1, w - LOADER_COLS - 2), theme.s("$lb-muted")))

    def _commit_dice(self) -> None:
        """New Game: write the dice commitment once CAMPAIGN.md is LOCKED (its rng_seed is final then; an earlier
        commitment could pin a seed the GM still changes). No-op once the ledger exists."""
        try:
            f = {k.lower(): v for k, v in looks.fields_of((self.game_dir / "CAMPAIGN.md").read_text(
                encoding="utf-8", errors="replace")).items()} if (self.game_dir / "CAMPAIGN.md").is_file() else {}
            if f.get("locked", "").strip("*` ").lower().startswith("true"):
                diceledger.start(self.game_dir, diceledger.seed_of(self.game_dir))
                from ..power import power   # power-system.md §1: the campaign's profile + role map stored at genesis
                power.stamp(self.game_dir)
        except OSError:
            pass   # the first logged roll starts the ledger instead

    def _refresh_hud(self) -> None:
        """Re-read STATE/CAMPAIGN/CHARACTER after a committed turn; fire juice on changes."""
        # a new (or GM-decided) game follows the campaign THIS session writes to; never "the newest save on disk"
        # (at mount that is another campaign, and the HUD would show its hero until restart)
        camp = self.engine.sandbox.campaign if self.engine is not None else None
        if camp is not None and (self.start is None or self.start[0] == "new"):
            self.game_dir = camp
        if self.game_dir is None or not (self.game_dir / "STATE.md").is_file():
            return
        if self.pending_art:     # the forge's imports: written on the first save (the folder exists now)
            try:
                assetui.flush_pending(self.game_dir, self.pending_art)
            except (OSError, ValueError) as e:
                self.notify(f"Could not save the imported hero art: {e}", severity="warning")
                self.pending_art.clear()
        if self.start and self.start[0] == "new":   # fair-dice-ledger.md: commit the seed once the campaign is locked
            self._commit_dice()
        if self.world is None:   # New Game without a picked world: resolve + re-tint once
            self.world = hud.world_for(self.game_dir)
            self.lb_vars = theme.variables(self.world)
            self.refresh_css()
        new = hud.read(self.game_dir)
        new["in_hand"] = views.in_hand(self.game_dir)
        now = time.monotonic()
        # §4.z: the real place + cast come from index.db. Syncing it takes 1-4 s on a big save (first
        # build ~10 s), so it runs off the UI thread; until it lands the band shows the §4.y fallback.
        sig = (new["position_raw"], tuple(new["present_raw"]))
        if sig != self.scene_sig:
            self.room, self.figs, self.scene_sig = None, [], sig
        self.scene_seq += 1
        threading.Thread(target=self._resolve_scene, args=(self.scene_seq, self.game_dir, new, self.world),
                         daemon=True).start()
        self._pick_stage(new)
        self.stage_look = (stage.time_of_day(new["world_date"]), stage.weather(new))
        for ev in hud.diff(self.h, new):
            if ev[0] in ("drop", "rise"):
                self.juice[ev[1]] = (ev[0], ev[2], now)
                if ev[0] == "drop":
                    self.fx_t["shake"] = now
            elif ev[0] == "dp":
                self.fx_t["dp"] = now
            else:
                self.call_after_refresh(self._start_wipe)
        self.h = new
        self.query_one("#hero", Static).border_title = new["hero"].upper()[:hud.PORTRAIT_W]
        self.query_one("#scenebox", Static).update(hud.scene_text(new, hud.PORTRAIT_W))
        self.query_one("#hud", Static).update(hud.compact_text(new))
        self._render_vitals(now)
        self._render_bars()
        self.on_resize()     # a first stage may have appeared
        self._render_stage()

    # --- theatre band (stage 4) ---
    def _pick_stage(self, h: dict) -> None:
        room = self.room      # lpc-look.md: an imported background is a framed painting (scene view, p), never the band
        bid = None if room else stage.backdrop_for(h)
        if self.stage is None or (self.stage.world, self.stage.key) != (self.world, room or bid):
            self.stage = self._stage(bid, room)

    def _resolve_scene(self, seq: int, game_dir, h: dict, world) -> None:
        room, figs = stage.resolve(game_dir, h, world)
        stage.warm(room, stage.time_of_day(h.get("world_date", "")))   # display-fixes.md: no first-loop freeze
        try:
            self.call_from_thread(self._apply_scene, seq, room, figs)
        except Exception:   # the app closed while the index was syncing
            pass

    def _apply_scene(self, seq: int, room, figs) -> None:
        if seq != self.scene_seq or self.h is None:
            return
        self.room, self.figs = room, figs
        self._pick_stage(self.h)
        self.hd_key = None
        self.on_resize()     # a first stage may have appeared
        self._render_stage()

    def _stage(self, bid: str | None, room=None):
        try:
            return stage.Stage(self.world, bid, room) if (room or bid or self.world in hud.WORLDS) else None
        except (OSError, KeyError, ValueError):
            return None

    # --- mouse (mouse-support.md) ---
    def fill_prompt(self, text: str) -> None:
        box = self.query_one("#prompt", Input)
        if not box.disabled:
            box.value = text
            box.cursor_position = len(text)
            box.focus()

    def band_click(self, x: int, y: int) -> None:
        """Figures first (they stand in front of the place), then the place inside the curtains."""
        band = self.query_one("#stage")
        w, rows = band.size.width, self.stage_rows
        cast = [self.h["hero"], *self.h["present"]] if self.h else []
        kit = len(self.stage.cast_figs(self.figs)) if self.stage else 0   # nobody resolved: the world's LPC hero
        for i, (name, x0, x1, y0, y1) in enumerate(stage.figure_slots(w, rows, cast, kit)):
            if x0 <= x < x1 and y0 <= y < y1:
                from ..social import shop   # ui-merchant-skilltree-design.md: a merchant's figure / tag opens the shop
                mid = shop.merchant_of(self.game_dir, cast[i]) if i and self.game_dir is not None else None
                if mid:
                    self._look_screen("/shop", mid)
                    return
                self.fill_prompt(pointer.LOOK_AT.format(name) if i else pointer.LOOK_SELF)
                return
        x0, x1, y0, y1 = stage.place_slot(w, rows)
        if x0 <= x < x1 and y0 <= y < y1:
            self.fill_prompt(pointer.LOOK_AROUND)

    # --- scene view (lpc-ui.md §5) ---
    def action_scene_view(self) -> None:
        """m: the place + the cast at 1x instead of band + STORY; m / esc again goes back."""
        self.scene_on = not self.scene_on
        self.sv_key = None
        self.on_resize()

    def action_painting(self) -> None:
        """p in the scene view (YOUR MOVE empty): the place's imported picture as a framed painting, and back."""
        if not self.scene_on or len(self.screen_stack) != 1 or self.query_one("#prompt", Input).value:
            raise SkipAction()
        self.sv_paint = not self.sv_paint
        self.sv_key = None

    def _picture(self):
        try:
            return stage.place_picture(self.game_dir, self.h) if self.game_dir is not None and self.h else None
        except (OSError, KeyError, ValueError):
            return None

    def action_close_scene(self) -> None:
        """esc: closes the scene view; else, while a turn runs, cancels it (phase6-robustness.md: nothing is saved,
        the move goes back to the prompt). Twin: rust main.rs KeyCode::Esc."""
        if self.scene_on:
            self.action_scene_view()
            return
        if not self.busy or self.engine is None or self.engine.cancel.is_set():
            raise SkipAction()
        self.engine.abort()   # + its open provider streams closed: a silent server returns now
        self._tok += 1   # the running worker's later events are dropped; it stops at its next streamed piece
        self._append_gm("\n\n" + memory.APP["cancelled"])
        if self._turn_text == getattr(self, "_typed", None):
            self._restore_move(self._turn_text)
        self._turn_done()

    def _render_sceneview(self, now: float) -> None:
        sv = self.query_one("#sceneview", Static)
        w, h = sv.size.width, sv.size.height
        pic = self._picture()
        if pic and self.sv_paint and w and h:          # lpc-look.md: the framed painting of this place (1x, never scaled)
            key = ("paint", w, h, id(pic[1]))
            if key != self.sv_key:
                self.sv_key, self.sv_xs = key, []
                a = pic[1].get("alt") or pic[1]
                lines = grid_rich(sceneview.painting(stage.asset_px(a), w, 2 * (h - 1))).split("\n")
                cap = pic[0]["caption"] or pic[0]["target"]
                sv.update(Text("\n").join([*lines, Text(f" ◆ {cap}  ·  p: back to the scene ".center(w)[:w],
                                                        style=theme.s("bold $lb-accent"))]))
            return
        figs = self.stage.cast_figs(self.figs) if self.stage else []
        if not (w and h) or self.stage is None or not figs or self.h is None:
            if self.sv_key != "empty":
                self.sv_key, self.sv_xs = "empty", []
                sv.update(Text("\n" + "The scene appears once the GM has set it.  m / esc: back".center(w),
                               style=theme.s("$lb-muted")))
            return
        names = [self.h["hero"], *self.h["present"]][:len(figs)]
        frames = []
        for f in figs:
            hit = self.sv_frames.get(id(f))
            if hit is None:
                hit = self.sv_frames[id(f)] = (f, sceneview.frames_of(f))   # keeps f alive: its id stays its own
            frames.append(hit[1])
        tick, src = int(now * FPS), self.stage.bg.px
        key = (w, h, id(src), tuple(id(sceneview.pose(fr, i, tick)) for i, fr in enumerate(frames)), tuple(names), bool(pic))
        if key == self.sv_key:
            return
        self.sv_key = key
        grid, self.sv_xs, self.sv_z = sceneview.compose_fit(src, self.stage.floor, frames, w, 2 * h, tick)   # whole figures
        lines = grid_rich(grid).split("\n")
        for (a, tag), name in zip(stage.tag_row(names[:len(self.sv_xs)], self.sv_xs, w), names):
            ln = lines[0]
            lines[0] = Text.assemble(ln[:a], (tag, f"bold {hud.name_colour(name)} on #0b0d1c"), ln[a + len(tag):])
        if pic:                                         # lpc-look.md: this place has a painting
            hint = " p: painting "
            lines[-1] = Text.assemble(lines[-1][:max(0, w - len(hint))], (hint, theme.s("bold $lb-accent on #0b0d1c")))
        sv.update(Text("\n").join(lines))

    def scene_click(self, x: int) -> None:
        names = [self.h["hero"], *self.h["present"]] if self.h else []
        for i, c in enumerate(self.sv_xs):
            if abs(x - c) < max(1, (sceneview.PITCH // 2 - 4) // getattr(self, "sv_z", 1)) and i < len(names):
                self.fill_prompt(pointer.LOOK_AT.format(names[i]) if i else pointer.LOOK_SELF)
                return
        self.fill_prompt(pointer.LOOK_AROUND)

    async def bar_action(self, name: str) -> None:
        if name == "send":
            await self.query_one("#prompt", Input).action_submit()
        elif name in ("pgup", "pgdn"):
            self.action_page(-1 if name == "pgup" else 1)
        else:
            await self.run_action(name)       # stage | settings | quit

    def on_mouse_scroll_up(self, _) -> None:
        """The wheel anywhere on the play screen (band, sidebar, YOUR MOVE) scrolls the story."""
        if len(self.screen_stack) == 1:
            self.query_one("#transcript", VerticalScroll).scroll_up(animate=False)

    def on_mouse_scroll_down(self, _) -> None:
        if len(self.screen_stack) == 1:
            self.query_one("#transcript", VerticalScroll).scroll_down(animate=False)

    def action_page(self, d: int) -> None:
        t = self.query_one("#transcript", VerticalScroll)
        (t.scroll_page_up if d < 0 else t.scroll_page_down)(animate=False)

    def action_stage(self) -> None:
        """F2: show / hide the band at any size >= 60x20."""
        self.stage_force = not self.query_one("#stage").display
        self.on_resize()
        self._render_stage()
        self.call_after_refresh(self._scroll)

    def _render_stage(self) -> None:
        band = self.query_one("#stage", Static)
        if self.stage is None or not band.display:
            return
        w, h = band.size.width or self.query_one("#storycol").size.width, self.h
        if w < 8:
            return
        cast = [h["hero"], *h["present"]] if h else []
        # §5 HD: band laid out, no wipe over it, never on the terminal's last line (a Sixel there scrolls)
        r = band.region
        hd = bool(sixel.CELL) and (r.width, r.height) == (w, self.stage_rows) and r.bottom < self.size.height \
            and not self.query_one("#wipe").display
        key = (r, tuple(cast), id(self.stage), self.stage_look, tuple(map(id, self.figs))) if hd else None
        if not hd or key != self.hd_key:   # HD: the cells (half-block snapshot + tags) change only with the text layer
            band.update(self.stage.render(w, self.stage_rows, cast, *self.stage_look, theme.s("$lb-accent"),
                                          self.figs))
            self.hd.reset()
        self.hd_key = key
        if hd and (self.hd.grid is None or self.stage.f % sixel.EVERY == 0):
            grid, xb, yb = self.stage.hd(w, self.stage_rows, cast, *self.stage_look, sixel.CELL, self.figs)
            pointer.punch(grid, xb, yb, sixel.CELL, self.hand_cells(r))   # the pointer hand's cells stay on top
            self.call_after_refresh(self._hd_send, r, grid, xb, yb)
        self.query_one("#locstrip", Static).update(
            stage.strip_text(self.world, h, self.stage_look[1], w, theme.s("$lb-accent")))

    def _hd_send(self, r, grid, xb, yb) -> None:
        live = len(self.screen_stack) == 1 and sixel.CELL and self.hd_key and self.hd_key[0] == r
        if live and not self.query_one("#wipe").display:   # a dissolve may have started since this was queued
            sixel.write(self, self.hd.paint(r.x, r.y, grid, xb, yb))

    def _render_vitals(self, now: float) -> None:
        if not self.h:
            return
        live = {}
        for name, (kind, old, t0) in list(self.juice.items()):
            p = (now - t0) / (0.9 if kind == "drop" else 0.6)
            if p >= 1:
                del self.juice[name]
            else:
                live[name] = (kind, old, p)
        self.query_one("#vitals", Static).update(hud.vitals_text(self.h, hud.PORTRAIT_W, live))

    def _start_wipe(self) -> None:
        r = self.query_one("#storycol").region   # band + strip + STORY dissolve together
        # ponytail: Textual has no per-cell transparency, so the wipe snapshots the screen via the
        # private compositor and dissolves that; the live pane shows again when it ends.
        strips = self.screen._compositor.render_strips()[r.y:r.y + r.height]
        self.wipe_lines = [Text.assemble(*((seg.text, seg.style) for seg in st.crop(r.x, r.x + r.width)))
                           for st in strips]
        self.wipe_rank = [[hud.dissolve_rank(x, y) for x in range(r.width)]
                          for y in range(r.height)]
        self.fx_t["wipe"] = time.monotonic()
        wipe = self.query_one("#wipe", Static)
        wipe.styles.offset = (r.x, r.y)
        wipe.display = True

    HOLD_S = 0.5

    def _tick(self) -> None:
        """16 fps: portrait + sparks, gauge juice, shake, wipe, fx overlay. Never blocks input."""
        if hud.too_small(self.size.width, self.size.height) or len(self.screen_stack) != 1 \
                or not self.screen.query("#wipe"):    # Settings modal open / tearing down: pause
            self.hd_key = None
            return
        now = time.monotonic()
        self.ticks += 1
        # render-performance.md: band + portrait drawn at 8 fps, and held still (no ticks, no redraw) for
        # HOLD_S after a keystroke in YOUR MOVE or streamed story text, so typing and streaming never wait on art
        draw = self.ticks % DRAW_EVERY == 0 and now - self.input_t >= self.HOLD_S
        if self.query_one("#sidebar").display:
            if draw:
                self._tick_portrait(now)
            if self.juice:
                self._render_vitals(now)
        if self.stage is not None and self.query_one("#stage").display and draw:
            for _ in range(DRAW_EVERY):   # the band's clock still runs at 16 fps
                self.stage.tick()
            self._render_stage()
        if self.scene_on:
            if self.stage is not None:
                self.stage.tick()
            self._render_sceneview(now)
        k = int((now - self.fx_t["shake"]) * FPS)
        self.query_one("#transcript").styles.offset = ((1, -1, 1, -1)[k], 0) if 0 <= k < 4 else (0, 0)
        self._tick_wipe(now)
        self._tick_fx(now)
        self._tick_ffx(now)

    def _tick_portrait(self, now: float) -> None:
        """lpc-ui.md §3: the speaker's figure (the NPC named last in the GM's latest text, else the hero) at 1x,
        head to waist; it breathes with the band's idle pose. No figure yet -> the world sprite as before."""
        W, hero = hud.PORTRAIT_W, self.query_one("#hero", Static)
        info = Text(hud.wrap((self.h or {}).get("info") or "", W, 1)[0], style=theme.s("$lb-muted"))
        names = (self.h or {}).get("present", [])[:len(self.figs) - 1]
        i = hud.speaker(self._gm_buf[self._gm_mark:], names) + 1 if self.figs else -1
        fig = self.figs[i] if 0 <= i < len(self.figs) and self.figs[i] else (self.figs[0] if self.figs else None)
        if fig is None and self.world in hud.WORLDS:   # lpc-everywhere.md: the world's LPC hero, not the chibi sprite
            fig = lpc_words.world_hero(self.world)
        # a kit figure (no LPC spec: npckit / imported art) is drawn ~2x an LPC body: more rows, still 1x
        rows = hud.portrait_rows(self.size.height - 8, bool(fig) and not hasattr(fig, "spec"))
        if hero.styles.height is None or hero.styles.height.value != rows + 3:
            hero.styles.height = rows + 3                 # art + info row + border
        if fig:
            who = (["", *names][i] if 0 < i else (self.h or {}).get("hero", "")).upper()[:W]
            hero.border_title = who
            pose = fig.down if int(now * FPS) % 48 < 10 and getattr(fig, "down", None) else fig
            px = hud.portrait_crop(pose, 2 * rows)
        else:
            px = None
        if px is None:
            hero.update(Text.assemble(("\n" * (rows // 2) + "◇".center(W) + "\n" * (rows - rows // 2), theme.s("$lb-muted")), info))
            return
        H = len(px)
        p = (now - self.fx_t["dp"]) / 1.5
        if 0 <= p < 1:   # DP rose: 12 sparks drift up over the portrait
            for k in range(12):
                x, y = (k * 7 + 3) % len(px[0]), round(H + (k * 5) % 8 - p * (H + 8))
                if 0 <= y < H:
                    px[y][x] = (255, 241, 176) if k % 2 else (242, 165, 65)
        hero.update(Text.assemble(grid_rich(px), "\n", info))

    def _tick_wipe(self, now: float) -> None:
        wipe = self.query_one("#wipe", Static)
        if not wipe.display:
            return
        p = (now - self.fx_t["wipe"]) / 0.6
        if p >= 1 or not self.wipe_lines:
            wipe.display = False
            return
        cut = int(min(1.0, p * 2 if p < .5 else (p - .5) * 2) * 0x10000)
        panel = theme.s("$lb-panel on $lb-panel")
        out = Text(no_wrap=True)
        for y, line in enumerate(self.wipe_lines):
            ln = line.copy()
            for x, r in enumerate(self.wipe_rank[y][:len(ln)]):
                if (r < cut) if p < .5 else (r >= cut):   # fill in hash order, then reveal in hash order
                    ln.stylize(panel, x, x + 1)
            out.append_text(ln)
            if y < len(self.wipe_lines) - 1:
                out.append("\n")
        wipe.update(out)

    def _tick_fx(self, now: float) -> None:
        """Queued {{fx:…}} clips play one after another at the top-centre of STORY."""
        fxo = self.query_one("#fxo", Static)
        while self.fx_clip is None and self.fx_queue:
            self.fx_clip = fx.load_clip(self.fx_queue.pop(0))
            self.fx_t0 = now = time.monotonic()   # a new effect is drawn by the sprite engine (~10-70 ms)
        clip = self.fx_clip
        if clip is None:
            fxo.display = False
            return
        i = int((now - self.fx_t0) * max(clip.fps, 10))
        if i >= (max(clip.fps * 2, 16) if clip.loop else len(clip.frames)):   # a loop ~2 s, else the clip once
            self.fx_clip = None
            return
        r = self.query_one("#transcript").content_region
        # the engine's 64 px frame fits whole; never shrunk (fx._fit grows small effects, cuts on a small pane)
        art = Text.from_ansi(clip.halfblock(i, max_w=min(64, r.width), max_rows=min(32, r.height)))
        w = max((ln.cell_len for ln in art.split()), default=0)
        fxo.update(art)
        fxo.styles.offset = (r.x + max(0, (r.width - w) // 2), r.y)
        fxo.display = True

    # --- classic feedback FX (feedback-fx.md): item get, chest, rank up, quest, title, standing, party join
    FFX_MAX, FFX_FPS, FFX_HOLD = 3, 12, 8   # per turn; ticks a second; ticks the last frame holds

    def take_ffx(self) -> None:
        """Queue the engine's feedback events (code-side, engine.FX_EVENTS): at most FFX_MAX a turn, the rest as one
        "+N more" on the last caption. Drained even while FX are off in Settings (nothing piles up)."""
        evs, eng.FX_EVENTS[:] = list(eng.FX_EVENTS), []
        if not switch_on(self.cfg.feedback_fx):
            return
        got = [t for t in map(feedbackfx.trigger, evs) if t]
        keep = got[:self.FFX_MAX]
        if len(got) > self.FFX_MAX:
            keep[-1] = dict(keep[-1], more=len(got) - self.FFX_MAX)
        self.ffx += keep

    def skip_ffx(self) -> None:
        if self.ffx_cur is not None:
            self.ffx_cur = None

    def _ffx_off(self, w: Static) -> None:
        if w.display:
            w.display = False
            self.ffx_hd.reset()

    def _tick_ffx(self, now: float) -> None:
        """One effect at a time at the top-centre of STORY (after any {{fx}} clip): LEN ticks at 12 fps, the last
        frame held, then the next. Half-blocks of the 32x16 art; the 128x64 HD art over them while Sixel is on."""
        w = self.query_one("#ffx", Static)
        if self.ffx_cur is None:
            if not self.ffx or self.fx_clip is not None or self.fx_queue:
                return self._ffx_off(w)
            self.ffx_cur, self.ffx_t0, self.ffx_seed = self.ffx.pop(0), now, random.randrange(1 << 30)
        e, t = self.ffx_cur, int((now - self.ffx_t0) * self.FFX_FPS)
        if t >= feedbackfx.LEN + self.FFX_HOLD:
            self.ffx_cur = None
            return self._ffx_off(w)
        bg = Color.parse(theme.CURRENT.get("lb-panel", "#1e140d")).triplet
        bgt = (bg.red, bg.green, bg.blue)
        tick = min(t, feedbackfx.LEN - 1)
        g = shrink(feedbackfx.frame(e["kind"], tick, e["rarity"], self.ffx_seed), 1, feedbackfx.FXPAL, bgt)
        art = grid_rich([[c or bgt for c in row] for row in g[:len(g) // 2 * 2]])   # cached styles, merged runs
        art.no_wrap = True
        art.append("\n")
        more = f"  +{e['more']} more" if e.get("more") else ""
        art.append(e["head"].center(feedbackfx.SW)[:feedbackfx.SW] + "\n", style=Style(color=e["color"], bold=True))
        art.append((e["line"] + more).center(feedbackfx.SW)[:feedbackfx.SW], style=theme.s("$lb-text"))
        w.update(art)
        r = self.query_one("#transcript").content_region
        x, y = r.x + max(0, (r.width - 34) // 2), r.y
        w.styles.offset = (x, y)
        w.display = True
        if sixel.CELL and len(self.screen_stack) == 1:   # HD: the same box 1:1 at 4x, over the half-block cells
            cw, ch = sixel.CELL
            hd = [[c or bgt for c in row] for row in
                  shrink(feedbackfx.frame(e["kind"], tick, e["rarity"], self.ffx_seed, True), 1, feedbackfx.FXPAL, bgt)]
            xb = sixel.edges(feedbackfx.HW, feedbackfx.SW * cw, feedbackfx.HW)
            yb = sixel.edges(feedbackfx.HH, feedbackfx.SH // 2 * ch, feedbackfx.HH)
            sixel.write(self, self.ffx_hd.paint(x + 1, y + 1, hd, xb, yb))

    def action_settings(self) -> None:
        def done(cfg: Config | None):
            if cfg is not None:
                self.cfg = cfg
                # never restart the engine under a running turn / its save (as rust main.rs `thinking`)
                if not self.query_one("#prompt", Input).disabled:
                    self._start_engine()
        self.push_screen(SettingsScreen(self.cfg), done)

    # --- inventory + skill tree (inventory-and-skill-tree.md "Views") ---
    def _view_ok(self) -> bool:
        if len(self.screen_stack) != 1:
            return False
        if self.game_dir is None or not (self.game_dir / "CHARACTER.md").is_file():
            self.notify("No character sheet yet — the views open once the GM has saved the campaign.",
                        severity="warning")
            return False
        return True

    async def action_key_view(self, name: str) -> None:
        """i / k: a view only on the play screen with YOUR MOVE empty; otherwise the key goes on (typed / the view's own)."""
        if len(self.screen_stack) != 1 or self.query_one("#prompt", Input).value:
            raise SkipAction()
        await self.run_action(name)

    def _equip_changed(self, line: str) -> None:
        self.equip_queue.append(line)
        self.equip_dirty = True

    def _view_closed(self, result) -> None:
        self._refresh_in_hand()
        if self.equip_dirty and self.h is not None:   # what the hero wears is on the band: re-resolve the cast
            self.equip_dirty = False
            self._refresh_hud()
        if result in ("inventory", "skills"):      # i inside SKILL TREE / k inside INVENTORY: switch views
            self.call_after_refresh(self.run_action, result)

    def action_inventory(self) -> None:
        if self._view_ok():
            self.push_screen(views.InventoryScreen(self.game_dir, self.world, (self.h or {}).get("hero", ""),
                                                   self._equip_changed, lambda: self.busy), self._view_closed)

    def action_journal(self, tab: str = "quests") -> None:
        """j / the journal commands: the JOURNAL view on `tab`."""
        game = self._current_campaign()
        if game is None or not (game / "STATE.md").is_file():
            self._add_gm("*(No active campaign under `games/`.)*")
        else:
            self.push_screen(views.JournalScreen(game, tab, (self.h or {}).get("hero", "")))

    def action_skills(self) -> None:
        if self._view_ok():
            self.push_screen(views.SkillTreeScreen(self.game_dir, (self.h or {}).get("hero", "")), self._view_closed)

    def _ghost_why(self) -> None:
        game = self._current_campaign()
        if game is None or not (game / "STATE.md").is_file():
            return
        from ..social import ghost
        ch = ghost.changes(game)
        if ch:
            names = {g["id"]: g["name"] for g in ghost.ghosts(game)}
            self._add_gm("**/why — ghosts**\n\n" + "\n".join(
                f"- your act at {c['cause']} turned {names.get(c['ghost'], c['ghost'])} off their old path"
                + (f": {c['what']}" if c["what"] else " (a hidden path)") for c in ch))

    def _p5_why(self, turn: int | None) -> None:
        """/why [turn]: the ripples the hero knows of that started at that turn (none = the last 5) + the skill
        precedents stored that turn (none = the last 5) + the travel time code added that turn (none = the last turn)."""
        game = self._current_campaign()
        if game is None or not (game / "STATE.md").is_file():
            return
        from ..world import ripple
        from ..power import skillfx
        key = f"T{turn:04d}" if turn is not None else None
        rs = [j["text"] for j in ripple.journal(game) if key in (None, j["cause"])][-5:]
        ps = [f"{c.get('skill', '')}: {c.get('situation', '')} -> {c.get('shape', '')}"
              for c in skillfx._tables(game)["prec"] if key in (None, c.get("turn"))][-5:]
        from ..world import explore   # the travel-time floor's clock rows of that turn (none = the last turn)
        ts = explore.floor_lines(game, turn)
        out = (["**/why — ripples**", ""] + [f"- {x}" for x in rs] if rs else []) + \
            (([""] if rs else []) + ["**/why — skill precedents**", ""] + [f"- {x}" for x in ps] if ps else []) + \
            (([""] if rs or ps else []) + ["**/why — travel time**", ""] + [f"- {x}" for x in ts] if ts else [])
        if out:
            self._add_gm("\n".join(out))

    def action_why(self, turn: int | None = None) -> None:
        """WHY view (recall-why-view.md): what the GM was given + what each NPC knew, per crew turn."""
        game = self._current_campaign()
        if game is None:
            self.notify("No campaign yet — the WHY view opens once the GM has saved the campaign.", severity="warning")
            return
        self.push_screen(whyview.WhyScreen(game, turn, (self.h or {}).get("hero", "")))

    # --- player assets (player-assets.md "Input UI"): the 📌 pin / ctrl+o
    def action_credits(self) -> None:
        """The Credits screen: BookRPG + the LPC artists of the characters on the band (lpc-art.md)."""
        figs = self.stage.cast_figs(self.figs) if self.stage else self.figs   # the world's stand-in hero too
        self.push_screen(CreditsScreen([f.spec for f in figs if hasattr(f, "spec")]))

    def action_import_art(self) -> None:
        if len(self.screen_stack) != 1:
            return
        if self.game_dir is None or not (self.game_dir / "STATE.md").is_file():
            self.notify("No campaign folder yet — import art once the GM has saved the campaign.", severity="warning")
            return
        keys = hud.place_keys(self.h)
        scene = hud.short((self.h or {}).get("scene"))
        tag, target = ("background", keys[-1]) if keys else ("scene", scene) if scene else ("background", "")
        self.push_screen(assetui.ImportDialog(self.game_dir, tag, target), self._art_closed)

    def _look_screen(self, cmd: str, mid: str | None = None) -> None:
        game = self._current_campaign()
        if game is None or not (game / "STATE.md").is_file():
            self._add_gm("*(No active campaign under `games/`.)*")
            return
        parts = lookui.hero_parts(game)
        if parts is None:
            self._add_gm("*(The LPC art is not installed: assets/lpc.)*")
            return
        words, gear, rows, rating = parts
        if cmd == "/look":
            self.push_screen(lookui.LookScreen(game, words, gear, rows, rating=rating), self._art_closed)
            return
        from ..art import shopui
        from ..social import shop
        if not shop.merchants_here(game):
            self._add_gm("*(No merchant here. `/buy <ware> [qty]` buys from one; the shop opens where wares are sold.)*")
            return
        self.push_screen(shopui.ShopScreen(game, lpc_look.dress(words, gear, rows, rating), gear, rows, rating,
                                           mid=shop.merchant_of(game, mid) if mid else None, on_cmd=self._shop_cmd))

    def _shop_cmd(self, text: str) -> str:
        """The shop's /buy /haggle /sell: _code_cmd's path (code first, then a turn narrates the note), but the note or
        the error goes back to the screen instead of the story."""
        game = self._current_campaign()
        if game is None or not (game / "STATE.md").is_file():
            return "No active campaign."
        cmd, _, arg = text.partition(" ")
        try:
            res = code_command(game, cmd, arg.strip(), text)
        except (OSError, ValueError) as e:
            res = {"error": f"{type(e).__name__}: {e}"}
        if "error" in res:
            return res["error"]
        self.take_ffx()
        self._run_turn(res["note"])
        return res["note"]

    def _art_closed(self, result) -> None:
        if result and self.h is not None:
            self.scene_sig = None            # re-resolve the cast (hero / npc art) and re-pick the backdrop
            self._refresh_hud()

    def _refresh_in_hand(self) -> None:
        if self.h is not None and self.game_dir is not None:
            self.h["in_hand"] = views.in_hand(self.game_dir)
            self._render_vitals(time.monotonic())

    def _opening(self) -> str:
        if self.start and self.start[0] == "new":
            return brief_text(self.start[1])
        if self.start and self.start[0] == "load":
            return (f"Resume the campaign saved in games/{self.start[1]}/ — load it (resume P8) and "
                    "continue from its last committed turn.")
        return "Begin."

    def _start_engine(self) -> None:
        try:
            old = self.engine
            self.engine = RPGEngine(self.cfg)
            if old is None and self.start and self.start[0] == "new":   # legacy.start at the first commit
                self.engine.ironman = bool(self.start[1].get("ironman"))
            # app-driven turns: the engine pre-loads the opened campaign's save files (Load Game, or the campaign
            # this session already played when Settings restarts the engine)
            if self.start and self.start[0] == "load" and self.game_dir is not None:
                self.engine.loaded = self.game_dir
                self.engine.sandbox.adopt(self.game_dir)
            if old is not None:
                self.engine.loaded = old.sandbox.campaign or old.loaded or self.engine.loaded
        except Exception as e:
            self._add_gm(f"**Could not start engine:** {e}\n\nPress Ctrl+S to fix settings.")
            return
        self.query_one("#prompt", Input).focus()
        # the brief / resume goes with the first engine start only; a Settings restart greets ("Begin.", as rust)
        self._run_turn(self._opening() if old is None else "Begin.")

    # --- transcript helpers ---
    def _scroll(self) -> None:
        self.query_one("#transcript", VerticalScroll).scroll_end(animate=False)

    def _add_you(self, text: str) -> None:
        self.query_one("#transcript").mount(Static(f"› {text}", classes="you"))
        self._scroll()

    def _add_gm(self, md: str) -> None:
        self.query_one("#transcript").mount(Static(gmtext.render(md), classes="gm"))
        self._scroll()

    def _begin_gm(self) -> None:
        self._gm_buf, self._gm_mark, self._gm_line = "", 0, 0
        self._gm_md = Static("", classes="gm")
        self.query_one("#transcript").mount(self._gm_md)

    def _append_gm(self, text: str) -> None:
        self._gm_buf += text
        self.input_t = time.monotonic()   # ... and while the story streams
        self._dirty = True
        self._feed_lines()

    def _feed_lines(self, tail: bool = False) -> None:
        """Completed GM lines (+ the last partial one at turn end) -> the corner loader's dice."""
        buf, loader = self._gm_buf, self.query_one(Loader)
        end = len(buf) if tail else buf.rfind("\n") + 1
        for line in buf[self._gm_line:end].splitlines():
            loader.line(line)
        self._gm_line = max(self._gm_line, end)

    def _mark_gm(self) -> None:
        self._gm_mark = len(self._gm_buf)

    def _discard_gm(self) -> None:
        """Drop the text since the last mark (a short pre-tool note, not the scene)."""
        self._gm_buf = self._gm_buf[:self._gm_mark]
        self._gm_line = min(self._gm_line, self._gm_mark)
        self._dirty = True

    _FX_MARK = re.compile(r"\{\{fx:[^}]*\}\}|\{\{[^}\n]*$")   # whole markers + a half-streamed one

    def _flush_gm(self) -> None:
        """Re-render the streaming reply at most ~20x/s (rendering is O(reply))."""
        if self._dirty and self._gm_md is not None:
            self._dirty = False
            self._gm_md.update(gmtext.render(self._FX_MARK.sub("", self._gm_buf)))
            self._scroll()

    def _set_status(self, text: str) -> None:
        self.status_text = text
        self.query_one(Loader).status(text)
        self._render_bars()

    # --- input ---
    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id != "prompt":
            return
        text = event.value.strip()
        if not text or self.engine is None:
            return
        event.input.value = ""
        self._typed = text   # phase6-robustness.md: a failed turn puts the player's move back in the prompt
        self._add_you(text)
        cmd = text.split()[0].lower()
        if cmd == "/credits":
            self.action_credits()
            return
        arg = text[len(text.split()[0]):].strip()
        if cmd == "/why":
            if arg and not (arg.isascii() and arg.lstrip("Tt").isdigit()):
                self._add_gm("**/why**\n\n```\nUsage: /why [turn]  (e.g. /why 42)\n```")
            else:
                self._ghost_why()   # ghost-hero.md: the hero's acts that turned a ghost off its old path
                self._p5_why(int(arg.lstrip("Tt")) if arg else None)   # Phase 5: ripple chains + skill precedents
                self.action_why(int(arg.lstrip("Tt")) if arg else None)
            return
        if cmd == "/audit":   # referee.md must-fix 4: the referee's catches + the 30 s gate + the hooks backlog
            game = self._current_campaign()
            if game is None or not (game / "STATE.md").is_file():
                self._add_gm("*(No active campaign under `games/`.)*")
                return
            from ..memory import referee
            from ..power import skillfx
            miss = skillfx.missing_hooks(game)
            lines = (referee.audit_lines(game) or ["No referee catches yet."]) + [""] + \
                referee.speed_lines(slug=game.name) + ([""] + ["Missing hooks (dev backlog): " + ", ".join(miss)]
                                                       if miss else [])
            self._add_gm("**/audit**\n\n```\n" + "\n".join(lines) + "\n```")
            return
        if cmd == "/calibrate":   # low-end-phase-CDE.md §C: benchmark the local model (no model turn)
            self._add_gm("*(calibrating the local model through Ollama, about 20 s...)*")
            self.busy = True   # no turn on the same Ollama model while it is measured
            self.query_one("#prompt", Input).disabled = True
            self._calibrate()
            return
        if cmd in ("/look", "/shop") or (cmd == "/buy" and not arg):   # lpc-look.md: the look setting / the MERCHANT screen
            self._look_screen(cmd, arg if cmd == "/shop" else None)
            return
        if cmd in ("/validate", "/doctor", "/search", "/recall", "/graph", "/export", "/pack", "/verify", "/knows"):
            # read-only dev surface — never routed to the model (CODE-01)
            self._run_ooc(cmd, arg)
            return
        if cmd in ("/quests", "/board", "/party", "/calendar", "/codex", "/roads", "/ripples", "/standing", "/learning") or (cmd == "/home" and not arg):
            self.action_journal(cmd[1:])   # phase3-wave1/2-integration.md: the journal views (no model call)
            return
        if self._wave3(cmd, arg, text):   # phase3-wave3-integration.md: games, Hall of Fame, /retire, sealed runs
            return
        if cmd in CODE_CMDS:   # Phase 2: code first (time, needs, practice, coins), then a turn narrates the note
            self._code_cmd(cmd, arg, text)
            return
        if cmd in HOME_ASKS or cmd in GAME_ASKS:   # phase3-wave2/3-integration.md: the AI invents the home / staff / animal, code prices it
            game = self._current_campaign()
            if game is None or not (game / "STATE.md").is_file():
                self._add_gm("*(No active campaign under `games/`.)*")
                return
            self.busy = True
            self.query_one("#prompt", Input).disabled = True
            self._set_status(PREPARING)
            self._home_ask(game, cmd, arg, text)
            return
        if cmd == "/help":   # phase6-ui-audit.md: the app's own commands first, then the GM's own /help answer
            self._add_gm("```\n" + "\n".join(hud.HELP) + "\n```")
        if cmd == "/status":   # consequence-dial.md: the app's token meter first, then the GM's own /status answer
            game = self._current_campaign()
            if game is not None:
                self._add_gm("```\n" + "\n".join(tokens.status_lines(game.name)) + "\n```")
        if self.equip_queue:      # equipment changed in the inventory: the GM hears it first (not shown in STORY)
            line = views.merge_lines(self.equip_queue)
            self.equip_queue.clear()
            if line:
                text = line + "\n" + text
        self._run_turn(text)

    # ------------------------------------------------------------ wave 3 (phase3-wave3-integration.md)
    def _wave3(self, cmd: str, arg: str, text: str) -> bool:
        """Views (/table /boardgame /arena /race with no argument, /fame), /retire, and the read-only memorial of a
        sealed run. True = handled."""
        from ..pack import legacy
        if cmd == "/fame":
            self.push_screen(views.hall_screen(Path(self.cfg.games_dir)))
            return True
        game = self._current_campaign()
        if game is None or not (game / "STATE.md").is_file():
            return False
        sealed = legacy.writable(game)
        if sealed and cmd not in READ_ONLY:
            self._add_gm(f"*({sealed} Views, /export, /recall, /search and /fame still work.)*")
            return True
        if cmd in ("/table", "/boardgame") and not arg:
            self._game_view("/play" if cmd == "/table" else "/move", "")
            return True
        if cmd == "/ghost" and not arg:   # ghost-hero.md: what the hero knows of each ghost
            from ..social import ghost
            self.push_screen(views.PanelScreen("GHOSTS", lambda _s: Text(ghost.view(game))))
            return True
        if cmd == "/lineage" and not arg:   # lineage-integration.md: the runs of this world + the what-if letters
            from ..world import lineage

            def text(_s):
                ws = lineage.whatifs(lineage.tables(game))
                return Text(lineage.view(game) + ("\n\nLetters (what became of a hero here):\n" + "\n".join(
                    f"  /lineage letter {i}  —  {w['hero']} in {w['in_hero']}'s run" for i, w in enumerate(ws, 1))
                    if ws else ""))
            self.push_screen(views.PanelScreen("LINEAGE", text))
            return True
        if cmd in ("/arena", "/race") and not arg:
            self.push_screen(views.PanelScreen(cmd[1:].upper(), lambda _s: views.arena_text(game)))
            return True
        if cmd == "/retire":
            if arg.strip().lower() != "yes":
                self._add_gm("**/retire** ends this run for good: the hero leaves the story and enters the Hall of "
                             "Fame; the save becomes a read-only memorial. Type `/retire yes` to go on.")
                return True

            def done(yes: bool) -> None:
                if not yes:
                    return
                r = legacy.retire(game, Path(self.cfg.games_dir))
                if "error" in r:
                    self._add_gm(f"**/retire**\n\n```\n{r['error']}\n```")
                else:
                    self._death(game)
            from .screens import BurnScreen
            self.push_screen(BurnScreen("this run (retire the hero)"), done)
            return True
        return False

    def _game_view(self, cmd: str, note: str) -> None:
        """The tavern table (cmd /play: number keys = legal actions, r read, c cheat; each step is code + a COMMAND
        turn; a finished game closes the view and the GM narrates the notes) or the board (cmd /move; moves are typed
        as /move <move>)."""
        game = self._current_campaign()
        if game is None:
            return
        if cmd == "/move":
            from ..games import boardgames
            from ..power import ladder
            g = eng.board_get(game)
            hint = ""
            if g and ladder.info_tier(game, boardgames.D["skills"]["info"]) >= 2 and \
                    boardgames.status(g)["turn"] == g["hero"]:   # skill-ladder.md: an Expert sees the best move
                hint = "your read of the board: " + boardgames.bot_move(g, 7, min(2, ladder.info_tier(game, "strategy")))
            say = note.removeprefix("[games] ")
            self.push_screen(views.PanelScreen("BOARD", lambda _s: views.board_view(g, hint, say),
                                               (("/move <move>", "play"), ("/resign", "give up"), ("esc", "back"))))
            return
        notes = [note.removeprefix("[games] ")] if note else []

        def key(sc, k):
            tv = eng.table_view(game)
            acts = tv.get("legal") or []
            a = acts[int(k) - 1] if k.isdigit() and 0 < int(k) <= len(acts) else {"r": "read", "c": "cheat"}.get(k)
            if not a or not tv:
                return False
            try:
                res = code_command(game, "/table", a)
            except (OSError, ValueError) as e:
                res = {"error": f"{type(e).__name__}: {e}"}
            notes.append(res.get("error") or res["note"].removeprefix("[games] "))
            if res.get("done"):
                sc.dismiss("[games] " + "\n".join(notes))
            return True

        def closed(result) -> None:
            self.take_ffx()
            if result:
                self._run_turn(result)
        self.push_screen(views.PanelScreen("TAVERN TABLE", lambda _s: views.table_text(eng.table_view(game), notes),
                                           (("1-9", "act"), ("r", "read"), ("c", "cheat"), ("esc", "leave")), key),
                         closed)

    def _death(self, game) -> None:
        """legacy-ironman.md death / retire screen: code's facts at once, the epitaph ask off the UI thread (one
        retry, {} on failure: nothing is lost), then enshrine and show the legend. esc -> the title."""
        from ..pack import legacy
        rec, box = legacy.facts(game), {"leg": None}
        self.push_screen(views.PanelScreen("THE END", lambda _s: views.death_text(rec, box["leg"]),
                                           (("esc", "to the title"),)), lambda _r: self.exit())
        self._epitaph(game, rec, box)

    @work(thread=True)
    def _epitaph(self, game, rec: dict, box: dict) -> None:
        from ..pack import legacy
        from ..social import crew
        ai = {}
        try:
            for _ in range(2):
                text = eng._drain(self.engine._once([{"role": "system", "content": legacy.epitaph_prompt(rec)},
                                                     {"role": "user", "content": "Reply with the JSON object only."}]))
                ai = next((v for v in crew._objects(text) if isinstance(v, dict)), None) or {}
                if ai:
                    break
        except Exception:   # noqa: BLE001 - no provider: the code's plain legend
            ai = {}
        r = legacy.enshrine(game, Path(self.cfg.games_dir), ai, self.cfg.player_alias)
        box["leg"] = r.get("legend") or {}

        def show():
            s = self.screen
            if isinstance(s, views.PanelScreen):
                s.show()
        self.call_from_thread(show)

    def _current_campaign(self):
        """This session's campaign if it wrote one, else the newest campaign dir (one containing STATE.md)."""
        from pathlib import Path
        if self.engine is not None and self.engine.sandbox.campaign is not None:
            return self.engine.sandbox.campaign
        if self.game_dir is not None:
            return self.game_dir
        from ..core import saves
        found = saves.scan(self.cfg.games_dir)      # newest first, read through each game.db
        return store.open_campaign(found[0].path)[0] if found else None

    def _code_cmd(self, cmd: str, arg: str, text: str) -> None:
        game = self._current_campaign()
        if game is None or not (game / "STATE.md").is_file():
            self._add_gm("*(No active campaign under `games/`.)*")
            return
        try:
            res = code_command(game, cmd, arg, text)
        except (OSError, ValueError) as e:
            res = {"error": f"{type(e).__name__}: {e}"}
        if "error" in res:
            self._add_gm(f"**{cmd}**\n\n```\n{res['error']}\n```")
            return
        self.take_ffx()   # /train may have ranked the class up
        self._run_turn(res["note"])

    @work(thread=True, group="calibrate", exclusive=True)
    def _calibrate(self) -> None:
        from ..core import hw
        msg = hw.run(self.cfg)   # sets self.cfg.local_profile (auto); the engine re-reads it below
        self.call_from_thread(self._calibrated, msg)

    def _calibrated(self, msg: str) -> None:
        if self.engine is not None:
            self.engine.set_profile()
        self._add_gm(f"**/calibrate**\n\n```\n{msg}\n```")
        self.busy = False
        prompt = self.query_one("#prompt", Input)
        prompt.disabled = False
        prompt.focus()

    @work(thread=True)
    def _home_ask(self, game, cmd: str, arg: str, text: str) -> None:
        try:
            res = (self.engine.game_ask if cmd in GAME_ASKS else self.engine.home_ask)(game, cmd, arg, text)
        except Exception as e:   # noqa: BLE001 - shown, no turn
            res = {"error": f"{type(e).__name__}: {e}"}
        self.call_from_thread(self._home_done, cmd, res)

    def _home_done(self, cmd: str, res: dict) -> None:
        self.busy = False
        self._set_status("")
        prompt = self.query_one("#prompt", Input)
        if "error" in res:
            self._add_gm(f"**{cmd}**\n\n```\n{res['error']}\n```")
            prompt.disabled = False
            prompt.focus()
            return
        if res.get("card"):   # fishing / cooking / contest / race result card
            self._add_gm(f"**{cmd}**\n\n```\n{res['card']}\n```")
        self.take_ffx()
        if cmd in ("/ghost", "/lineage"):   # a friend's hero imported / a branch met / a letter: a card, no turn
            prompt.disabled = False
            prompt.focus()
            return
        if cmd in ("/play", "/move") and not res.get("done"):   # the game goes on: its view, no narrated turn yet
            prompt.disabled = False
            self._game_view(cmd, res.get("note", ""))
            return
        self._run_turn(res["note"])

    def _run_ooc(self, cmd: str, arg: str = "") -> None:
        game = self._current_campaign()
        if game is None:
            self._add_gm("*(No active campaign under `games/`.)*")
            return
        if cmd == "/validate":   # player view: GM-secret rows (and their text) are not printed; Twin: rust main.rs run_ooc
            report = "\n".join(ln for ln in engine_native.format_validate(engine_native.validate(game)).split("\n")
                               if "gm-secret" not in ln.lower())
        elif cmd == "/doctor":
            report = "\n".join(ln for ln in engine_native.format_preflight(engine_native.preflight(game)).split("\n")
                               if "gm-secret" not in ln.lower())
        elif cmd == "/verify":
            ok, _, msg = diceledger.verify(game, diceledger.seed_of(game))
            report = ("✓ " if ok else "✗ ") + msg
        elif cmd == "/knows":
            report = knows.command(game, arg)
        elif cmd == "/export":   # the NPC diaries are model calls: write the book off the UI thread
            self._chapter(game)   # world-lineage.md: the run's chapter (LINEAGE.md) is current in every export
            self._add_gm(f"**/export — {game.name}**\n\n*(writing the story book and the NPC diaries…)*")
            self._export(game)
            return
        elif cmd == "/pack":
            # test 1c: code only, never a GM turn. An old campaign (no snapshot) is rebuilt from its T0000 facts and
            # the facts play rewrote are left out (worldpack.settle).
            if not (game / worldpack.GENESIS).exists():
                worldpack.rebuild(game)
            n = worldpack.settle(game)
            try:
                ch = self._chapter(game)
                report = (f"World pack written to {worldpack.pack(game)}\n{ch}"
                          + (f"This campaign predates world packs: its starting world was rebuilt from the facts "
                             f"stamped T0000; {n} facts play changed were left out.\n" if n else "") +
                          "Share that file; others load it with New Game -> From a world pack, or bring your hero "
                          "into their own world as a ghost: /ghost import <this file>. A pack from another branch "
                          "of this world meets this one with /lineage import <pack>.")
                if assetlib.entries(game):
                    report += "\n" + worldpack.ASSET_RIGHTS
            except (OSError, ValueError) as e:
                report = f"pack failed: {e}"
        elif cmd == "/graph":
            if not arg:
                report = "Usage: /graph <entity-id>  (e.g. /graph npc:nella-saye)"
            else:
                ftsindex.ensure_index(game)
                report = ftsindex.format_neighbors(ftsindex.neighbors(game, arg.strip()))
        elif cmd == "/recall":
            if not arg:
                report = "Usage: /recall <query>"
            else:
                ftsindex.ensure_index(game)
                rc = ftsindex.recall(game, arg)
                from ..memory import summaries   # lineage-integration.md: "World so far" above the turn snippets
                world = summaries.world_lines(game, arg, rc["seeds"])
                report = "\n".join(world + ([""] if world else [])) + ftsindex.format_recall(rc)
        else:  # /search
            if not arg:
                report = "Usage: /search <query>"
            else:
                ftsindex.ensure_index(game)
                report = ftsindex.format_search(game, arg, ftsindex.search(game, arg))
        self._add_gm(f"**{cmd} — {game.name}**\n\n```\n{report}\n```")

    def _chapter(self, game) -> str:
        """world-lineage.md: this run's chapter into LINEAGE.md (alias = the player alias setting) -> a report line."""
        from ..world import lineage
        try:
            r = lineage.append_chapter(game, alias=self.cfg.player_alias)
        except Exception as e:   # noqa: BLE001 - the pack / book still go out without a chapter
            return f"(lineage chapter skipped: {e})\n"
        return "" if "error" in r else f"Lineage: chapter {r['run']} written ({r['changes']} world changes).\n"

    @work(thread=True)
    def _export(self, game) -> None:
        """/export: the story book + the NPC diaries (knows-and-diaries.md). The AI polishes each diary when the
        provider is ready; otherwise (or on any failure) the code-written diary goes in."""
        cfg = self.cfg
        line = cguard.rating_line(cguard.rating(game))   # content-guard.md: the rating line on the diary calls too
        ask = (lambda m: suggest._call(cfg, cguard.rated(m[0]["content"], line), m[1]["content"],
                                       knows.K["diary_max_tokens"])) \
            if cfg.is_ready() else None
        try:
            rating = engine_native.campaign_rating(game) or "standard"
            extra = knows.book_html(knows.diaries(game, ask, rules_text=f"Content rating: {rating}"))
            report = f"Story book written to {export.export_story(game, extra)}"
        except (OSError, ValueError) as e:
            report = f"export failed: {e}"
        self.call_from_thread(self._add_gm, f"**/export — {game.name}**\n\n```\n{report}\n```")

    def _run_turn(self, text: str) -> None:
        self._turn_text = text
        self.busy = True
        self.query_one("#prompt", Input).disabled = True
        self._begin_gm()
        self.query_one(Loader).start()
        self._set_status(WRITING)
        self._tok += 1
        self._worker(text, self._tok)

    @work(thread=True)
    def _worker(self, text: str, tok: int = 0) -> None:
        for kind, payload in self.engine.send(text):
            if tok != self._tok:   # cancelled (esc): the engine unwinds, the screen has moved on
                continue
            if kind == "delta":
                self.app.call_from_thread(self._append_gm, payload)
            elif kind == "mark":
                self.app.call_from_thread(self._mark_gm)
            elif kind == "discard":
                self.app.call_from_thread(self._discard_gm)
            elif kind == "status" and payload.startswith("⚠"):   # a notice (Ollama context), never story text
                self.app.call_from_thread(self.notify, payload, severity="warning", timeout=15)
            elif kind == "status":
                self.app.call_from_thread(self._set_status, payload)
            elif kind == "error" and not self.engine.cancel.is_set():
                self.app.call_from_thread(self._append_gm, f"\n\n**⚠ {payload}**")
                if text == getattr(self, "_typed", None):
                    self.app.call_from_thread(self._restore_move, text)
        if tok == self._tok:
            self.app.call_from_thread(self._turn_done)

    def _restore_move(self, text: str) -> None:
        """phase6-robustness.md: the provider failed (down, 401, 429, a cut stream): the move goes back into the empty
        prompt (not sent again: the player presses enter to retry, or edits it)."""
        inp = self.query_one("#prompt", Input)
        if not inp.value:
            inp.value = text

    async def action_quit(self) -> None:
        """The save of the shown turn (pipeline BOOKKEEP, a commit round) is never cut off: quit when it ends."""
        if self.query_one("#prompt", Input).disabled and self.status_text == SAVING:
            self._quit_after = True
            self.notify(memory.APP["quit_wait"], timeout=10)
            return
        self.exit()

    def _turn_done(self) -> None:
        self.busy = False
        if self._quit_after:
            self.exit()
            return
        self._set_status("")
        self._feed_lines(tail=True)
        self.query_one(Loader).stop()
        # strip {{fx:...}} markers from the shown prose; queue them (+ a burst on a crit) for the overlay
        clean, ids = fx.parse_markers(self._gm_buf)
        self._gm_buf = clean.strip()
        self._dirty = True
        self._flush_gm()
        if any(mood(line) == "crit" for line in clean.splitlines()):
            ids.append(hud.CRIT_FX)
        self.fx_queue += ids
        self.take_ffx()   # feedback-fx.md: what code did this turn (item get, rank up, quest done, ...)
        self._refresh_hud()
        ended = self.engine.ended if self.engine is not None else {}
        if ended:
            self.engine.ended = {}
            game = self._current_campaign()
            if ended.get("ended") == "dead" and game is not None:   # Ironman: final
                self._death(game)
                return
            if ended.get("cause"):
                self.notify(f"{ended['cause']} — /retire yes lays them to rest in the Hall of Fame, or play on.",
                            timeout=15, severity="warning")
        if self.engine is not None and self.engine.pass_out:   # needs-rest.md: exhausted (warned): a forced sleep
            note, self.engine.pass_out = self.engine.pass_out, ""
            game = self._current_campaign()
            res = code_command(game, "/sleep", f"{needs.D['pass_out_minutes']} minutes") if game is not None else {}
            self._run_turn(note + ("\n" + res["note"] if "note" in res else ""))
            return
        prompt = self.query_one("#prompt", Input)
        prompt.disabled = False
        prompt.focus()


def main() -> None:
    RPGApp().run()


if __name__ == "__main__":
    main()
