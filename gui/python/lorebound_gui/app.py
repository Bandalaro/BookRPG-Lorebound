"""The main window. Layout = gui/ui/main.xrc, colours = gui/ui/skin.json, docking = wxAUI. The engine runs on a worker
thread and talks to the UI through one queue polled by a 40 ms timer (the TUI's channel pattern).
Phase 3: the hero views (tuiview.py: the TUI's own inventory, skill tree + grimoire, look + wardrobe screens, hosted
and painted cell by cell), the VITALS gauges (hud.vitals_text), Settings and Import picture (dialogs.py),
the app line queue (equip / buy lines go before the next move, as the TUI's equip queue), the title extended to
cover the pane. gui/ui is read once through ui_bytes (package data) and the XRC + icons load from wx's memory FS.
Twin: gui/rust/src/main.rs. Keep the two in step: same panes, captions, sizes, props, story runs, status text."""
import copy
import json
import queue
import random
import threading
import time
from pathlib import Path

import wx
import wx.aui
import wx.propgrid as wxpg
import wx.xrc as xrc

from rpgtui.art import looks, lpc_words
from rpgtui.art.loaderart import shrink
from rpgtui.core import engine as core_engine
from rpgtui.core import engine_native, saves, store
from rpgtui.core.config import HOME, Config, switch_on
from rpgtui.core.engine import RPGEngine, code_command
from rpgtui.items import charsheet
from rpgtui.games import diceledger
from rpgtui.memory import memory
from rpgtui.pack import export
from rpgtui.power import power
from rpgtui.ui import feedbackfx, hud, stage, theme, views
from rpgtui.ui.screens import brief_text
from rpgtui.world import needs

from . import cells, chat, commands, dialogs, fake, newgame, set_icon, story, title, tuiview, ui_bytes

SKIN = json.loads(ui_bytes("skin.json"))
ICONS = ("bag", "book", "map", "quill", "scroll", "sword")   # gui/ui/icons (main.xrc toolbar)
CENTRE = ("title", "newgame", "tui")   # centre panes shown alone; "play" = the rest
PAL = SKIN["palette"]
OPENING = "Resume the campaign saved in games/{}/ — load it (resume P8) and continue from its last committed turn."
WRITING = "● the GM is writing…"
PREFS = HOME / "gui.json"   # the GUIs' own settings ({"fullscreen": bool}); config.json stays the TUI's


def colour(v: str) -> wx.Colour:
    h = PAL.get(v, v).lstrip("#")
    return wx.Colour(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def turn_label(last_turn: str) -> str:
    digits = "".join(c for c in str(last_turn or "") if c.isdigit())
    return f"T{int(digits):04d}" if digits else ""


def prefs() -> dict:
    try:
        d = json.loads(PREFS.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


# ------------------------------------------------------------------ worker-side reads (no wx here)
def hero_frames(game_dir, h: dict) -> list:
    """The hero's LPC figure as it acts (its scene row): list of rows of (r,g,b)|None. Character art is LPC only
    (owner rule): a kit figure (no LPC spec) is swapped for the world's LPC stand-in hero, walking."""
    world = hud.world_for(game_dir)
    _room, figs = stage.resolve(game_dir, h, world)
    if figs and getattr(figs[0], "spec", None):
        return list(lpc_words.action(figs[0]))
    fig = lpc_words.world_hero(world)
    return list(lpc_words.action(fig)) if fig is not None else []


def role(game_dir) -> str:
    """The hero's role for the Hero grid: CHARACTER.md role / class / archetype / profession (hud.read's info falls
    back to life_state, a status, which the HUD line may show but a "Role" row must not)."""
    ch = engine_native.state_map(game_dir, "CHARACTER.md")
    return next((hud.clean(ch[k]) for k in ("role", "class", "archetype", "profession") if hud.clean(ch.get(k))), "")


def recap(game_dir) -> str:
    """The last scene for the story pane (export.SKIP drops the bookkeeping sections)."""
    return export.last_scene(game_dir).strip()


def lpc_only(figs: list, world) -> list:
    """Character art is LPC only (owner rule): a kit figure (a plain pixel grid, no LPC spec) becomes the world's
    LPC stand-in hero."""
    stand = lpc_words.world_hero(world)
    return [f if getattr(f, "spec", None) or stand is None else stand for f in figs]


def scene_view(game_dir, h: dict) -> dict | None:
    """The theatre band's inputs (rpgtui app._resolve_scene / _pick_stage): the Stage of the hero's real place (else
    the backdrop the HUD names, else the world's), the cast [hero, *present] and its figures, time of day, weather."""
    world = hud.world_for(game_dir)
    room, figs = stage.resolve(game_dir, h, world)
    tod = stage.time_of_day(h.get("world_date", ""))
    stage.warm(room, tod)
    bid = None if room else stage.backdrop_for(h)
    try:
        st = stage.Stage(world, bid, room) if (room or bid or world in hud.WORLDS) else None
    except (OSError, KeyError, ValueError):
        st = None
    return None if st is None else {"stage": st, "figs": lpc_only(figs, world), "cast": [h["hero"], *h["present"]],
                                    "tod": tod, "wx": stage.weather(h)}


def read_view(game_dir) -> dict:
    h = hud.read(game_dir)
    h["in_hand"] = views.in_hand(game_dir)     # the VITALS' "in hand" line (rpgtui app._refresh_hud)
    return {"hud": h, "sheet": charsheet.parse(game_dir), "frames": hero_frames(game_dir, h), "role": role(game_dir),
            "scene": scene_view(game_dir, h)}


def props(h: dict, sheet: dict, role: str) -> list[tuple[str, list[tuple[str, str]]]]:
    """The hero pane's property grid: (category, [(label, value)]). Same rows as the Rust twin."""
    tracks = [(t.name, f"{hud.fmt(t.value)}/{hud.fmt(t.max)}" if t.value is not None and t.max is not None
               else hud.fmt(t.value) if t.value is not None else t.raw) for t in h["tracks"]]
    return [
        ("Hero", [("Name", h["hero"]), ("Role", role), ("Turn", turn_label(h.get("turn", ""))),
                  ("Place", h["position"]), ("Date", h["world_date"]), ("Scene", h["scene"])]),
        ("Tracks", tracks),
        ("Resources", [(r["name"], r["amount"]) for r in sheet["resources"]]),
        ("Equipped", [(k, v) for k, v in sheet["equipped"].items() if v]),
        ("Inventory", [(it["item"], f"x{it['qty']}") for it in sheet["items"]]),
    ]


def commit_dice(game_dir) -> None:
    """fair-dice-ledger.md, New Game (rpgtui app._commit_dice): the dice commitment once CAMPAIGN.md is LOCKED, and
    power.stamp. No-op once the ledger exists; an unlocked campaign waits (the first logged roll starts it)."""
    try:
        f = {k.lower(): v for k, v in looks.fields_of((game_dir / "CAMPAIGN.md").read_text(
            encoding="utf-8", errors="replace")).items()} if (game_dir / "CAMPAIGN.md").is_file() else {}
        if f.get("locked", "").strip("*` ").lower().startswith("true"):
            diceledger.start(game_dir, diceledger.seed_of(game_dir))
            power.stamp(game_dir)
    except OSError:
        pass


def crop_frames(frames: list) -> tuple[list, int, int]:
    """Every frame cut to the union box of opaque pixels (+1 px), so the sprite fills the well."""
    xs, ys = [], []
    for f in frames:
        for y, row in enumerate(f):
            for x, p in enumerate(row):
                if p is not None:
                    xs.append(x)
                    ys.append(y)
    if not xs:
        return [], 0, 0
    x0, x1, y0, y1 = max(min(xs) - 1, 0), max(xs) + 2, max(min(ys) - 1, 0), max(ys) + 2
    pad = lambda rows: rows + [[None] * (x1 - x0)] * (y1 - y0 - len(rows))  # noqa: E731 - the +1 margin past the edge
    out = [pad([row[x0:x1] + [None] * (x1 - x0 - len(row[x0:x1])) for row in f[y0:y1]]) for f in frames]
    return out, x1 - x0, y1 - y0


def sleep_turn(game, note: str) -> str:
    """needs-rest.md (rpgtui app._turn_done): the hero passed out -> the forced sleep turn's text: the engine's note,
    then code's /sleep note (pass_out_minutes spent first). Twin: rust sleep_turn."""
    res = code_command(game, "/sleep", f"{needs.D['pass_out_minutes']} minutes") if game is not None else {}
    return note + ("\n" + res["note"] if "note" in res else "")


def ffx_rows(e: dict, pal: dict) -> list[list]:
    """The TUI's #ffx box as cells (34 x 12: a round accent border on the panel colour, 8 art rows, the head bold in
    its own colour, the line + "+N more" in the text colour, both centred on SW); the window paints the HD art over
    the art rows (the TUI's Sixel). pal = theme.variables(world). Twin: rust ffx_rows."""
    hx = lambda h: tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))  # noqa: E731
    bg, ac, tx, sw = hx(pal["lb-panel"]), hx(pal["lb-accent"]), hx(pal["lb-text"]), feedbackfx.SW

    def row(left: str, mid: list, right: str) -> list:
        return [(left, ac, bg, False, False, 1), *mid, (right, ac, bg, False, False, 1)]

    def text(s: str, fg: tuple, bold: bool) -> list:
        return row("│", [(ch, fg, bg, bold, False, 1) for ch in s.center(sw)[:sw]], "│")
    more = f"  +{e['more']} more" if e.get("more") else ""
    return [row("╭", [("─", ac, bg, False, False, 1)] * sw, "╮"), *[text("", tx, False)] * (feedbackfx.SH // 2),
            text(e["head"], hx(e["color"]), True), text(e["line"] + more, tx, False),
            row("╰", [("─", ac, bg, False, False, 1)] * sw, "╯")]


# ------------------------------------------------------------------ the window
class MainWindow:
    def __init__(self, args):
        self.args, self.q, self.busy = args, queue.Queue(), False
        self.cfg = Config.load()
        if args.games:
            self.cfg.games_dir = args.games
        self.fake = None
        if args.fake:
            self.fake = fake.FakeGM()
            fake.configure(self.cfg, self.fake.url)
        self.engine, self.game_dir, self.slug = None, None, ""
        self.gm_buf, self.gm_mark, self.gm_start = "", 0, -1
        # this move's earlier GM messages (ds-gui-1218: a needs collapse chained /sleep + a forced-sleep turn on the
        # forge move; script mode logs the step's whole story). None = the move has not begun a turn yet
        self.gm_prev: list[str] | None = None
        # a turn's token (esc drops a cancelled turn's events) + the move a failed / cancelled turn puts back in the bar
        self.tok, self.typed, self.turn_text = 0, None, None
        self.ffx, self.ffx_cur, self.ffx_t0, self.ffx_seed, self.ffx_k, self.ffx_bmp = [], None, 0.0, 0, -1, None
        self.frames, self.fw, self.fh, self.tick, self.bmp_cache = [], 0, 0, 0, {}
        self.pending_move = args.move
        self.new_game, self.ng_rolls, self.ng_begin = False, [], False
        self.title_world = args.world if args.world in title.worlds() else random.choice(title.worlds())
        self.title_img, self.title_t, self.title_sel, self.title_z, self.geo = [], 0, 0, 1, {}

        wx.FileSystem.AddHandler(wx.MemoryFSHandler())
        for name in ["main.xrc"] + [f"icons/{i}.png" for i in ICONS]:   # package data -> memory: (no gui/ui on disk)
            wx.MemoryFSHandler.AddFile(name, bytearray(ui_bytes(name)))   # bytes would read as text
        self.res = res = xrc.XmlResource()
        assert res.Load("memory:main.xrc"), "main.xrc"
        self.frame = res.LoadFrame(None, "main_frame")
        f = self.frame
        set_icon(f)   # the title bar + taskbar icon (dialogs are parented to this frame: no taskbar button of their own)
        f.SetBackgroundColour(colour(SKIN["controls"]["frame_bg"]))
        self.shelf = res.LoadPanel(f, "shelf_pane")
        self.story_pane = res.LoadPanel(f, "story_pane")
        self.hero = res.LoadPanel(f, "hero_pane")
        self.move = res.LoadPanel(f, "move_bar")
        self.scene_pane = res.LoadPanel(f, "scene_pane")
        self.scene_art = xrc.XRCCTRL(self.scene_pane, "scene_art")
        self.scene = None
        self.title_pane = res.LoadPanel(f, "title_pane")
        self.ng_pane = res.LoadPanel(f, "newgame_pane")
        self.title_art = xrc.XRCCTRL(self.title_pane, "title_art")
        self.ng = newgame.NewGame(self, self.ng_pane)
        self.tui = tuiview.TuiView(self, wx.Panel(f, style=wx.WANTS_CHARS))
        self.app_lines: list[str] = []     # equip / buy lines for the GM, sent before the next move
        self.pending_view = args.view
        self.saves_list = xrc.XRCCTRL(self.shelf, "save_list")
        # the story pane: a chat window (chat.py: the player's bubbles right, the GM's left)
        self.story = self.fill(xrc.XRCCTRL(self.story_pane, "story_host"), lambda p: chat.Chat(p, SKIN, colour))
        # feedback-fx.md: the TUI's #ffx box over the story's top centre, a child of the story (wx windows never
        # overlap a sibling); a click skips it
        self.ffx_pane = wx.Panel(self.story, size=((feedbackfx.SW + 2) * cells.CW, (feedbackfx.SH // 2 + 4) * cells.CH))
        self.ffx_pane.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        self.ffx_pane.Bind(wx.EVT_PAINT, self.paint_ffx)
        self.ffx_pane.Bind(wx.EVT_LEFT_DOWN, lambda e: self.skip_ffx())
        self.ffx_pane.Hide()
        self.art = xrc.XRCCTRL(self.hero, "hero_art")
        self.name = xrc.XRCCTRL(self.hero, "hero_name")
        self.info = xrc.XRCCTRL(self.hero, "hero_info")
        self.vitals = xrc.XRCCTRL(self.hero, "hero_vitals")
        self.vit_h, self.vit_img, self.juice = None, None, {}
        self.vitals.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        self.vitals.Bind(wx.EVT_PAINT, self.paint_vitals)
        self.vitals.Bind(wx.EVT_SIZE, lambda e: (self.draw_vitals(), e.Skip()))
        self.input = xrc.XRCCTRL(self.move, "move_input")
        self.grid = self.fill(xrc.XRCCTRL(self.hero, "hero_props"),
                              lambda p: wxpg.PropertyGrid(p, style=wxpg.PG_DEFAULT_STYLE | wxpg.PG_HIDE_MARGIN))

        self.aui = wx.aui.AuiManager(f)
        pane = lambda name, cap: wx.aui.AuiPaneInfo().Name(name).Caption(cap).CloseButton(False)  # noqa: E731
        self.aui.AddPane(self.story_pane, pane("story", "Story").CenterPane().CaptionVisible(True).PaneBorder(True))
        # layers: the scene strip (0) sits over the story only; shelf / hero (1) beside both; the move bar (2) spans all
        self.aui.AddPane(self.scene_pane, pane("scene", "Scene").Top().Layer(0).BestSize(800, 300).MinSize(200, 90))
        self.aui.AddPane(self.shelf, pane("shelf", "Saves").Left().Layer(1).BestSize(300, 400).MinSize(220, 100))
        self.aui.AddPane(self.hero, pane("hero", "Hero").Right().Layer(1).BestSize(330, 400).MinSize(260, 100))
        self.aui.AddPane(self.move, pane("move", "Your Move").Bottom().Layer(2).BestSize(600, 52).MinSize(200, 52))
        self.aui.AddPane(self.title_pane, pane("title", "Title").CenterPane().CaptionVisible(False).Hide())
        self.aui.AddPane(self.ng_pane, pane("newgame", "New Game - the character forge").CenterPane()
                         .CaptionVisible(True).PaneBorder(True).Hide())
        self.aui.AddPane(self.tui.pane, pane("tui", "Inventory").CenterPane().CaptionVisible(True).PaneBorder(True).Hide())
        self.skin()
        self.aui.Update()

        for name in ("menu_open", "open_button"):
            f.Bind(wx.EVT_MENU if name.startswith("menu") else wx.EVT_BUTTON, lambda e: self.open_selected(), id=xrc.XRCID(name))
        f.Bind(wx.EVT_MENU, lambda e: self.refresh_shelf(), id=xrc.XRCID("menu_refresh"))
        f.Bind(wx.EVT_MENU, lambda e: f.Close(), id=xrc.XRCID("menu_quit"))
        f.Bind(wx.EVT_MENU, lambda e: self.toggle("shelf", "view_shelf"), id=xrc.XRCID("view_shelf"))
        f.Bind(wx.EVT_MENU, lambda e: self.toggle("hero", "view_hero"), id=xrc.XRCID("view_hero"))
        f.Bind(wx.EVT_MENU, lambda e: self.submit(), id=xrc.XRCID("act"))
        f.Bind(wx.EVT_MENU, lambda e: self.about(), id=xrc.XRCID("menu_about"))
        f.Bind(wx.EVT_MENU, lambda e: self.fullscreen(not f.IsFullScreen()), id=xrc.XRCID("view_fullscreen"))
        f.Bind(wx.EVT_MENU, lambda e: self.settings(), id=xrc.XRCID("menu_settings"))
        for item, kind in (("view_inventory", "inventory"), ("view_skills", "skills"), ("view_look", "look"),
                           ("view_journal", "journal"), ("view_why", "why")):
            f.Bind(wx.EVT_MENU, lambda e, k=kind: self.open_tui(k), id=xrc.XRCID(item))
        f.Bind(wx.EVT_MENU, lambda e: self.import_here(), id=xrc.XRCID("menu_import"))
        self.move.Bind(wx.EVT_BUTTON, lambda e: self.submit(), id=xrc.XRCID("act_button"))
        self.input.Bind(wx.EVT_TEXT_ENTER, lambda e: self.submit())
        self.saves_list.Bind(wx.EVT_LIST_ITEM_ACTIVATED, lambda e: self.open_selected())
        self.art.Bind(wx.EVT_PAINT, self.paint_hero)
        self.art.Bind(wx.EVT_SIZE, lambda e: (self.art.Refresh(False), e.Skip()))
        self.art.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        f.Bind(wx.EVT_MENU, lambda e: self.show_new(), id=xrc.XRCID("title_new"))
        f.Bind(wx.EVT_MENU, lambda e: self.show_title(), id=xrc.XRCID("menu_title"))
        ta = self.title_art
        ta.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        ta.Bind(wx.EVT_PAINT, lambda e: self.paint_rows(
            ta, [self.title_img] if self.title_img else [], len(self.title_img[0]) if self.title_img else 0,
            len(self.title_img), ("title", self.title_world, self.title_t, self.title_sel, self.title_z), 0,
            title.letterbox(self.title_img), self.title_z))
        ta.Bind(wx.EVT_SIZE, lambda e: (self.draw_title(), e.Skip()))   # a new size = a new zoom + cover
        ta.Bind(wx.EVT_KEY_DOWN, self.title_key)
        ta.Bind(wx.EVT_MOTION, lambda e: self.title_mouse(e.GetX(), e.GetY(), False))
        ta.Bind(wx.EVT_LEFT_DOWN, lambda e: self.title_mouse(e.GetX(), e.GetY(), True))
        self.scene_art.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        self.scene_art.Bind(wx.EVT_PAINT, lambda e: self.paint_scene())
        self.scene_art.Bind(wx.EVT_SIZE, lambda e: (self.scene_art.Refresh(False), e.Skip()))
        f.Bind(wx.EVT_CLOSE, self.on_close)
        f.Bind(wx.EVT_CHAR_HOOK, self.char_hook)
        self.poll = wx.Timer(f)
        f.Bind(wx.EVT_TIMER, self.on_poll, self.poll)
        self.poll.Start(40)

        self.status("Ready", None, f"model: {self.cfg.model or '?'}" + (" (offline fake)" if self.fake else ""))
        self.refresh_shelf()
        if args.script:   # the end tests (script.py): shown first, without the focus (a SetFocus before the window
            from . import script        # is shown makes it the foreground window), then the steps play
            self.runner = script.Runner(self)
        if args.open:
            self.show_play()
        elif args.ng is not None:
            self.show_new()
        else:
            self.show_title()
        if not args.script:   # script mode placed it already (script.Runner: off the desktop unless LOREBOUND_VISIBLE)
            f.Show()
            # owner 12-18: at 150% scaling the XRC 1280x820 frame was taller than the screen, so Centre put the title
            # bar off the top (no move/close/min/max): fit the work area first. Twin: rust skin.cpp lb_fit_screen.
            i = wx.Display.GetFromWindow(f)
            a = wx.Display(0 if i == wx.NOT_FOUND else i).GetClientArea()
            w, h = f.GetSize()
            f.SetSize(min(w, a.width), min(h, a.height))
            f.CentreOnScreen()
            x, y = f.GetPosition()
            f.Move(max(x, a.x), max(y, a.y))
        if prefs().get("fullscreen"):
            self.fullscreen(True, save=False)
        if args.open:
            self.open_slug(args.open)
        elif args.ng:
            spec = dict(kv.split("=", 1) for kv in args.ng.split(";") if "=" in kv)
            self.ng_begin = spec.get("begin") == "1"
            self.ng_rolls = self.ng.apply(spec)
            for k in self.ng_rolls:
                self.ng.roll(k)
            if self.ng_begin and not self.ng_rolls:
                self.ng.begin()

    # -------------------------------------------------------------- views: title | new game | play
    def set_view(self, name: str) -> None:
        for p in CENTRE + ("scene", "story", "shelf", "hero", "move"):
            self.aui.GetPane(p).Show(p == name if name != "play" else p not in CENTRE)
        self.aui.Update()
        for item in ("view_shelf", "view_hero"):
            self.frame.GetMenuBar().Check(xrc.XRCID(item), name == "play")

    def show_title(self) -> None:
        self.title_t = 0
        self.draw_title()
        self.set_view("title")
        self.frame.SetTitle("Lorebound")
        self.title_art.SetFocus()

    def show_new(self) -> None:
        if self.busy:
            return
        self.ng.open(self.title_world)
        self.set_view("newgame")

    def fullscreen(self, on: bool, save: bool = True) -> None:
        """F11 / Alt+Enter (view_fullscreen): every pixel view re-zooms on its size event (integer, nearest)."""
        self.frame.ShowFullScreen(on)
        self.frame.GetMenuBar().Check(xrc.XRCID("view_fullscreen"), on)
        if save:
            try:
                PREFS.parent.mkdir(parents=True, exist_ok=True)
                PREFS.write_text(json.dumps({**prefs(), "fullscreen": on}), encoding="utf-8")
            except OSError:
                pass

    def show_play(self) -> None:
        self.set_view("play")

    def settings(self) -> None:
        dialogs.settings(self)

    def settings_saved(self, cfg) -> None:
        """Settings saved: the next engine (open / new game) runs on it; a running one keeps its own (the TUI restarts
        it between turns only)."""
        if self.args.games:
            cfg.games_dir = self.args.games
        self.cfg = cfg
        self.status("Settings saved", None, f"model: {cfg.model or '?'}")
        self.refresh_shelf()

    # -------------------------------------------------------------- hero views (tuiview.py)
    def view_ok(self) -> bool:
        """rpgtui app._view_ok: a view needs the campaign's character sheet; never mid-turn."""
        if self.game_dir is None or not (self.game_dir / "CHARACTER.md").is_file():
            self.status("No character sheet yet — the views open once the GM has saved the campaign.")
            return False
        return True

    def open_tui(self, kind: str) -> None:
        """kind: inventory | skills | grimoire | look | wardrobe: the TUI screen in the centre pane."""
        if self.view_ok() and self.tui.open(kind):
            self.aui.GetPane("tui").Caption(tuiview.CAPTION[kind])
            self.set_view("tui")
            self.tui.pane.SetFocus()

    def import_picture(self, tag: str, target: str) -> bool:
        """The import dialog for (tag, target); True = something was saved / removed (the views reload)."""
        if self.game_dir is None or not (self.game_dir / "STATE.md").is_file():
            self.status("No campaign folder yet — import art once the GM has saved the campaign.")
            return False
        ok = dialogs.Import(self, tag, target).run()
        if ok:
            self.reload_view()
        return ok

    def import_here(self) -> None:
        """Hero > Import Picture (rpgtui app.action_import_art): the place's background, else the scene."""
        h = hud.read(self.game_dir) if self.game_dir is not None and (self.game_dir / "STATE.md").is_file() else {}
        keys, scene = hud.place_keys(h) if h else [], hud.short(h.get("scene")) if h else ""
        self.import_picture(*(("background", keys[-1]) if keys else ("scene", scene) if scene else ("background", "")))

    def queue_line(self, line: str) -> None:
        self.app_lines.append(line)
        self.reload_view()

    def reload_view(self) -> None:
        """The hero pane, the band and the sheet again (an equip / a look / new art changes what they show)."""
        g = self.game_dir
        if g is not None:
            threading.Thread(target=lambda: self.q.put(("view", read_view(g))), daemon=True).start()

    def rgb(self, name: str) -> tuple:
        c = colour(name)
        return c.Red(), c.Green(), c.Blue()

    def switch_world(self, k: int) -> None:
        ws = title.worlds()
        self.title_world = ws[(ws.index(self.title_world) + k) % len(ws)]
        self.draw_title()

    def draw_title(self) -> None:
        w, h = self.title_art.GetClientSize()
        self.title_img, self.title_z = title.scene(self.title_world, self.title_t, self.title_sel, w, h)
        self.title_art.Refresh(False)

    def title_act(self, act: str) -> None:
        {"new": self.show_new, "load": self.show_play, "settings": self.settings, "quit": self.frame.Close,
         "prev": lambda: self.switch_world(-1), "next": lambda: self.switch_world(1)}[act]()

    def title_key(self, e) -> None:
        """The TUI title's keys: up / down pick a chapter, enter opens it, left / right switch world."""
        k = e.GetKeyCode()
        if k in (wx.WXK_UP, wx.WXK_DOWN):
            self.title_sel = (self.title_sel + (1 if k == wx.WXK_DOWN else -1)) % len(title.MENU)
            self.draw_title()
        elif k in (wx.WXK_LEFT, wx.WXK_RIGHT):
            self.switch_world(1 if k == wx.WXK_RIGHT else -1)
        elif k in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER, wx.WXK_SPACE):
            self.title_act(title.MENU[self.title_sel][0])
        else:
            e.Skip()

    def title_mouse(self, x: int, y: int, click: bool) -> None:
        """Hover lights a menu item; a click opens it (or switches world on the < > arrows)."""
        z, ox, oy = self.geo.get(self.title_art.GetId(), (0, 0, 0))
        if not z or not self.title_img:
            return
        ax, ay = (x - ox) // z, (y - oy) // z
        hit = next((a for a, x0, y0, x1, y1 in title.layout(len(self.title_img[0]), len(self.title_img), self.title_world)
                    if x0 <= ax < x1 and y0 <= ay < y1), None)
        keys = [k for k, _ in title.MENU]
        if hit in keys and keys.index(hit) != self.title_sel:
            self.title_sel = keys.index(hit)
            self.draw_title()
        self.title_art.SetCursor(wx.Cursor(wx.CURSOR_HAND if hit else wx.CURSOR_ARROW))
        if click and hit:
            self.title_act(hit)

    def ng_rolled(self) -> None:
        """--ng: Begin once the scripted rolls are back."""
        if self.ng_begin and not self.ng.busy:
            self.ng_begin = False
            self.ng.begin()

    @staticmethod
    def fill(holder: wx.Window, make):
        """A control XRC cannot create, filling its named placeholder panel."""
        w = make(holder)
        s = wx.BoxSizer(wx.VERTICAL)
        s.Add(w, 1, wx.EXPAND)
        holder.SetSizer(s)
        return w

    # -------------------------------------------------------------- skin (skin.json; Rust: skin.rs + skin.cpp)
    def skin(self) -> None:
        art = self.aui.GetArtProvider()
        for k, v in SKIN["aui_colours"].items():
            art.SetColour(getattr(wx.aui, f"AUI_DOCKART_{k}_COLOUR"), colour(v))
        for k, v in SKIN["aui_metrics"].items():
            art.SetMetric(getattr(wx.aui, f"AUI_DOCKART_{k}"), v)
        for k, v in SKIN["propgrid"].items():
            getattr(self.grid, f"Set{k}Colour")(colour(v))
        c = SKIN["controls"]
        for w in (self.shelf, self.hero, self.move, self.story_pane, self.scene_pane):
            w.SetBackgroundColour(colour(c["pane_bg"]))
        for w in [self.title_pane, self.ng_pane]:
            self.skin_xrc(w)
        self.saves_list.SetBackgroundColour(colour(c["list_bg"]))
        self.saves_list.SetForegroundColour(colour(c["list_fg"]))
        self.input.SetBackgroundColour(colour(c["input_bg"]))
        self.input.SetForegroundColour(colour(c["input_fg"]))
        xrc.XRCCTRL(self.move, "move_label").SetForegroundColour(colour(c["label_fg"]))
        self.name.SetForegroundColour(colour(c["label_fg"]))
        self.info.SetForegroundColour(colour(c["info_fg"]))

    def skin_xrc(self, root) -> None:
        """skin.json "xrc": the named widgets under `root` (a view pane or a dialog) by role; a name not there is skipped."""
        c, x = SKIN["controls"], SKIN["xrc"]
        roles = [("panel", "pane_bg", None)] + [(g, "list_bg", "list_fg") for g in ("listbox", "listctrl")] + \
            [("input", "input_bg", "input_fg"), ("label", None, "label_fg"), ("info", None, "info_fg")]
        for group, bg, fg in roles:
            for n in x[group]:
                w = root if root.GetName() == n else xrc.XRCCTRL(root, n)
                if w:
                    if bg:
                        w.SetBackgroundColour(colour(c[bg]))
                    if fg:
                        w.SetForegroundColour(colour(c[fg]))

    def status(self, *fields: str) -> None:
        for i, t in enumerate(fields):
            if t is not None:
                self.frame.SetStatusText(t, i)

    def toggle(self, pane: str, item: str) -> None:
        p = self.aui.GetPane(pane)
        p.Show(not p.IsShown())
        self.aui.Update()
        self.frame.GetMenuBar().Check(xrc.XRCID(item), p.IsShown())

    def about(self) -> None:
        wx.MessageBox("Lorebound desktop GUI (wxPython)\nTwin of the Rust GUI: same XRC layout, same engine.",
                      "About Lorebound", wx.OK | wx.ICON_INFORMATION, self.frame)

    # -------------------------------------------------------------- shelf
    def refresh_shelf(self) -> None:
        self.saves = saves.scan(self.cfg.games_dir)
        lc = self.saves_list
        lc.DeleteAllItems()
        for i, s in enumerate(self.saves):
            h = hud.read(store.campaign_root(s.path))   # game.db once the app has it (a plain Path reads the disk)
            lc.InsertItem(i, h["title"])     # rust SaveInfo.title / .hero are this same Hud read
            lc.SetItem(i, 1, h["hero"])
            lc.SetItem(i, 2, turn_label(s.turn))
        if self.saves:
            lc.Select(0)

    def open_selected(self) -> None:
        i = self.saves_list.GetFirstSelected()
        if i >= 0:
            self.open_slug(self.saves[i].slug)

    def open_slug(self, slug: str) -> None:
        if self.busy:
            return
        self.busy, self.slug, self.turn_text = True, slug, None
        self.input.Disable()
        self.status("Opening " + slug + "…")
        self.tok += 1
        threading.Thread(target=self._open_worker, args=(slug, self.tok), daemon=True).start()

    def _open_worker(self, slug: str, tok: int) -> None:
        try:
            game_dir, _how = store.open_campaign(Path(self.cfg.games_dir) / slug)
            view = read_view(game_dir)
            self.q.put(("opened", (game_dir, recap(game_dir), view)))
            eng = RPGEngine(self.cfg)
            eng.loaded = game_dir
            eng.sandbox.adopt(game_dir)
            self.engine = eng
        except Exception as e:   # noqa: BLE001 - shown in the story, never a dead worker
            self.q.put(("error", f"{type(e).__name__}: {e}"))
            self.q.put(("done", None))
            return
        self._turn_worker(OPENING.format(slug), False, tok)

    # -------------------------------------------------------------- turns
    def submit(self) -> None:
        text = self.input.GetValue().strip()
        if not text or self.busy or self.engine is None:
            return
        self.input.SetValue("")
        self.input.Disable()
        self.busy, self.typed = True, text   # phase6-robustness.md: a failed turn puts this move back in the bar
        self.story.add("you", [(text, "you", False, False, False)])
        self.gm_prev = None
        commands.route(self, text)   # the TUI's move bar: commands / views / code, else a turn; ends in one "done"

    def gm_msg(self) -> str:
        """The GM turn's current message (the text since its last mark, else the whole turn)."""
        return self.gm_buf[self.gm_mark:].strip() or self.gm_buf.strip()

    def run_turn(self, text: str) -> None:
        """rpgtui app._run_turn: a GM turn for `text` on a worker (busy, the bar off until its "done"); its events
        carry tok (esc drops a cancelled turn's)."""
        self.busy, self.turn_text = True, text
        self.input.Disable()
        self.tok += 1
        threading.Thread(target=self._turn_worker, args=(text, False, self.tok), daemon=True).start()

    def _turn_worker(self, text: str, new: bool = False, tok: int = 0) -> None:
        if self.fake:
            self.fake.arm_new(text) if new else self.fake.arm(text)
        self.q.put(("begin", None, tok))
        for kind, payload in self.engine.send(text):
            self.q.put((kind, payload, tok))
        # a new game plays in the campaign this session wrote (rpgtui app._refresh_hud: never "the newest save")
        game = self.game_dir or self.engine.sandbox.campaign or self.engine.loaded
        if game is not None and (game / "STATE.md").is_file():
            if self.game_dir is None:
                commit_dice(game)
                self.q.put(("campaign", game))
            self.q.put(("view", read_view(game)))
        self.q.put(("done", None, tok))

    def start_new(self, r: dict) -> None:
        """New Game -> Begin (title._new_done -> RPGApp): a fresh engine, the brief as the opening message; the play
        view follows the campaign the GM creates."""
        self.set_view("play")
        self.story.clear()
        self.game_dir, self.slug, self.busy, self.turn_text = None, "", True, None
        self.frames, self.fw, self.fh = [], 0, 0
        self.grid.Clear()
        self.name.SetLabel(r["hero_name"] or "New hero")
        self.info.SetLabel(r["genre"])
        self.hero.Layout()
        self.input.Disable()
        self.status("New campaign · " + r["genre"], " ")
        cfg = copy.copy(self.cfg)
        if self.fake:   # the fake opening reply creates the campaign with an app-mode @@SAVE block (fake_gm.json)
            cfg.turn_mode = "app"
        self.engine = None   # the old game's engine must not answer while the new one loads
        self.tok += 1
        threading.Thread(target=self._new_worker, args=(cfg, r, self.tok), daemon=True).start()

    def _new_worker(self, cfg, r: dict, tok: int) -> None:
        """RPGEngine() decrypts the sealed packs (~13 s in dev Python): built here like _open_worker, never on the UI
        thread (it froze the window "Not Responding" at Begin)."""
        try:
            eng = RPGEngine(cfg)
            eng.ironman = bool(r.get("ironman"))
            self.engine = eng
        except Exception as e:   # noqa: BLE001 - shown in the story, never a dead worker
            self.q.put(("error", f"{type(e).__name__}: {e}"))
            self.q.put(("done", None))
            return
        self._turn_worker(brief_text(r), True, tok)

    def on_poll(self, _e) -> None:
        dirty = False
        while True:
            try:
                item = self.q.get_nowait()
            except queue.Empty:
                break
            kind, payload = item[:2]
            if len(item) > 2 and item[2] != self.tok:   # a cancelled turn's own events (esc): dropped
                continue
            if kind == "opened":
                self.game_dir, recap, view = payload
                self.story.clear()
                if recap:
                    self.story.add("gm", story.render(recap))
                self.show_view(view)
            elif kind == "begin":
                self.gm_prev = [] if self.gm_prev is None else self.gm_prev + [self.gm_msg()]
                self.gm_buf, self.gm_mark, self.gm_start = "", 0, self.story.add("gm", [])   # the bubble it streams into
                self.status(WRITING)
            elif kind == "delta":
                self.gm_buf += payload
                dirty = True
            elif kind == "mark":
                self.gm_mark = len(self.gm_buf)
            elif kind == "discard":
                self.gm_buf, dirty = self.gm_buf[:self.gm_mark], True
            elif kind == "status":
                self.status(payload)
            elif kind == "error":
                self.gm_buf += f"\n\n**⚠ {payload}**"
                dirty = True
                self.restore_move()
            elif kind == "view":
                self.show_view(payload)
            elif kind == "campaign":
                self.game_dir = payload
                self.refresh_shelf()
            elif kind == "cmd":     # a move-bar command's worker / hosted screen result (commands.on_msg)
                commands.on_msg(self, *payload)
            elif kind == "done":
                if dirty:
                    self.render_gm()
                    dirty = False
                self.turn_done()
        if dirty:
            self.render_gm()
        if self.juice:
            self.draw_vitals()
        if self.aui.GetPane("tui").IsShown():   # the hosted TUI screen (its own timers; --still holds --tick)
            self.tui.tick()
        self.tick_ffx(time.monotonic())   # never held by --still: an effect ends and uncovers the story
        if self.args.still:      # --still: every animation holds its first frame (side-by-side shots)
            return
        self.tick += 1
        if self.frames and self.tick % 3 == 0:       # ~8 fps walk (DRAW_MS 125)
            self.art.Refresh(False)
        if self.scene and self.tick % 3 == 0 and self.aui.GetPane("scene").IsShown():   # the band's loop + poses
            self.scene["stage"].tick()
            self.scene_art.Refresh(False)
        # the title breathes + shimmers: 2 title ticks every 4 polls (12.5 t/s; the TUI runs 16)
        # ponytail: python composes the 384x192 scene in ~90 ms, so 6 redraws/s; cache per tick if it must be smoother
        if self.tick % 4 == 0 and self.aui.GetPane("title").IsShown():
            self.title_t += 2
            self.draw_title()
        if self.tick % 3 == 0 and self.aui.GetPane("newgame").IsShown():
            self.ng.art.Refresh(False)

    def turn_done(self) -> None:
        """rpgtui app._turn_done, on a move's "done" (and on esc): the feedback FX, then an Ironman death ends the
        game (THE END), a pass-out runs the forced sleep turn, else the bar comes back (then --view / --move).
        Twin: rust turn_done."""
        if self.gm_start >= 0 and self.story.empty(self.gm_start):   # a turn that wrote nothing: no empty bubble
            self.story.remove(self.gm_start)
        self.gm_start, self.busy = -1, False
        self.status("Ready")
        self.take_ffx()   # feedback-fx.md: what code did this turn (item get, rank up, quest done, ...)
        eng = self.engine
        ended = eng.ended if eng is not None else {}
        if ended:
            eng.ended = {}
            game = commands.current(self)
            if ended.get("ended") == "dead" and game is not None:   # legacy-ironman.md: an Ironman death is final
                commands.death(self, game)
                return
            if ended.get("cause"):
                self.status(f"⚠ {ended['cause']} — /retire yes lays them to rest in the Hall of Fame, or play on.")
        if eng is not None and eng.pass_out:   # needs-rest.md: exhausted (warned): a forced sleep
            note, eng.pass_out = eng.pass_out, ""
            self.run_turn(sleep_turn(commands.current(self), note))
            return
        self.input.Enable()
        self.input.SetFocus()
        if self.pending_view:
            self.open_view(self.pending_view)
            self.pending_view = None
        if self.pending_move:
            self.input.SetValue(self.pending_move)
            self.pending_move = None
            self.submit()

    def restore_move(self) -> None:
        """phase6-robustness.md (rpgtui app._restore_move): a failed or cancelled turn of the player's own move puts it
        back in the empty bar (not sent again: enter retries it, or edit it)."""
        if self.turn_text is not None and self.turn_text == self.typed and not self.input.GetValue():
            self.input.SetValue(self.turn_text)

    def cancel_turn(self) -> bool:
        """esc while a turn runs (rpgtui app.action_close_scene): the engine stops (its streams closed), nothing is
        saved, the turn's later events are dropped (tok), the move goes back in the bar. Not before the turn began,
        nor under a hosted view (its own esc). True = cancelled. Twin: rust cancel_turn."""
        eng = self.engine
        if self.gm_start < 0 or eng is None or eng.cancel.is_set() or self.aui.GetPane("tui").IsShown():
            return False
        eng.abort()
        self.tok += 1
        self.gm_buf += "\n\n" + memory.APP["cancelled"]
        self.render_gm()
        self.restore_move()
        self.turn_done()
        return True

    def char_hook(self, e) -> None:
        """Any key skips the playing feedback FX and goes on (rpgtui Prompt.on_key); esc cancels a running turn."""
        self.skip_ffx()
        if e.GetKeyCode() == wx.WXK_ESCAPE and self.cancel_turn():
            return
        e.Skip()

    # -------------------------------------------------------------- feedback FX (feedback-fx.md; rpgtui app #ffx)
    FFX_MAX, FFX_FPS, FFX_HOLD = 3, 12, 8   # per turn; ticks a second; ticks the last frame holds

    def take_ffx(self) -> None:
        """rpgtui app.take_ffx: the engine's feedback events, at most FFX_MAX a turn, the rest one "+N more" on the
        last caption; drained even while FX are off in Settings (nothing piles up)."""
        evs, core_engine.FX_EVENTS[:] = list(core_engine.FX_EVENTS), []
        if not switch_on(self.cfg.feedback_fx):
            return
        got = [t for t in map(feedbackfx.trigger, evs) if t]
        keep = got[:self.FFX_MAX]
        if len(got) > self.FFX_MAX:
            keep[-1] = dict(keep[-1], more=len(got) - self.FFX_MAX)
        self.ffx += keep

    def skip_ffx(self) -> None:
        self.ffx_cur = None

    def tick_ffx(self, now: float) -> None:
        """rpgtui app._tick_ffx: one effect at a time over the story's top centre, LEN ticks at 12 fps, the last frame
        held FFX_HOLD ticks, then the next; the 128x64 HD art at 2x over the box's art rows. Twin: rust tick_ffx."""
        p = self.ffx_pane
        if self.ffx_cur is None:
            if not self.ffx:
                if p.IsShown():
                    p.Hide()
                return
            self.ffx_cur, self.ffx_t0, self.ffx_seed, self.ffx_k = self.ffx.pop(0), now, random.randrange(1 << 30), -1
        e, t = self.ffx_cur, int((now - self.ffx_t0) * self.FFX_FPS)
        if t >= feedbackfx.LEN + self.FFX_HOLD:
            self.ffx_cur = None
            p.Hide()
            return
        tick = min(t, feedbackfx.LEN - 1)
        if tick != self.ffx_k:
            self.ffx_k = tick
            pal = theme.variables(hud.world_for(self.game_dir) if self.game_dir is not None else None)
            data, w, h = cells.render(ffx_rows(e, pal))
            img, bg = wx.Image(w, h, data), tuple(int(pal["lb-panel"][i:i + 2], 16) for i in (1, 3, 5))
            art = shrink(feedbackfx.frame(e["kind"], tick, e["rarity"], self.ffx_seed, True), 1, feedbackfx.FXPAL, bg)
            hd = wx.Image(feedbackfx.HW, feedbackfx.HH, b"".join(bytes(c or bg) for row in art for c in row))
            img.Paste(hd.Scale(feedbackfx.HW * 2, feedbackfx.HH * 2, wx.IMAGE_QUALITY_NEAREST), cells.CW, cells.CH)
            self.ffx_bmp = wx.Bitmap(img)
            p.Refresh(False)
        at = (max(0, (self.story.GetClientSize()[0] - p.GetSize()[0]) // 2), 0)
        if tuple(p.GetPosition()) != at:   # the story's scroll drags its children: back, and repaint what it smeared
            p.Move(*at)
            self.story.Refresh(False)
        if not p.IsShown():   # no Raise: the story's only child, and MSW BringWindowToTop on a child activates the
            p.Show()          # frame (bug 19: the window took the foreground on every feedback FX). Twin: main.rs

    def paint_ffx(self, _e) -> None:
        dc = wx.AutoBufferedPaintDC(self.ffx_pane)
        if self.ffx_bmp is not None:
            dc.DrawBitmap(self.ffx_bmp, 0, 0)

    def open_view(self, v: str) -> None:
        """--view: a view or dialog once the save is open (screenshots)."""
        if v in tuiview.CAPTION:
            self.open_tui(v)
        else:
            {"settings": lambda: wx.CallAfter(self.settings),
             "import": lambda: wx.CallAfter(self.import_here)}.get(v, lambda: None)()

    def render_gm(self) -> None:
        if self.gm_start >= 0:
            self.story.set(self.gm_start, story.render(self.gm_buf))

    # -------------------------------------------------------------- hero pane
    def show_view(self, view: dict) -> None:
        h, sheet = view["hud"], view["sheet"]
        now = time.monotonic()
        for ev in hud.diff(self.vit_h, h):     # juice: drop = red flash + ghost bar, rise = green pulse
            if ev[0] in ("drop", "rise"):
                self.juice[ev[1]] = (ev[0], ev[2], now)
        self.vit_h = h
        self.draw_vitals()
        self.scene = view["scene"]
        self.scene_art.Refresh(False)
        self.name.SetLabel(h["hero"])
        self.info.SetLabel(view["role"] or h["info"] or "")  # the card shows the role, not the status
        self.hero.Layout()
        self.frames, self.fw, self.fh = crop_frames(view["frames"])
        self.bmp_cache.clear()
        g = self.grid
        g.Clear()
        n = 0
        for cat, rows in props(h, sheet, view["role"]):
            g.Append(wxpg.PropertyCategory(cat, f"cat{n}"))
            for label, value in rows:
                n += 1
                p = g.Append(wxpg.StringProperty(label, f"p{n}", str(value)))
                g.SetPropertyReadOnly(p)
            n += 1
        self.status(None, f"{h['title']}  {turn_label(h.get('turn', ''))}")
        # the Saves row of the game being played follows its turns (the shelf is scanned at start / a new campaign only)
        k = next((i for i, s in enumerate(getattr(self, "saves", [])) if self.game_dir is not None and s.slug == self.game_dir.name), -1)
        if k >= 0:
            self.saves_list.SetItem(k, 2, turn_label(h.get("turn", "")))
        self.frame.SetTitle(f"Lorebound - {h['title']}")
        self.art.Refresh(False)

    def draw_vitals(self) -> None:
        """The TUI sidebar's VITALS block (hud.vitals_text: gauges, DP, resources, in hand) as cells, zoom 1."""
        if self.vit_h is None or self.game_dir is None:
            return
        cols = self.vitals.GetClientSize()[0] // cells.CW
        if cols < 12:
            return
        c = tuiview.vitals(self.vit_h, cols, self.juice, time.monotonic(), hud.world_for(self.game_dir))
        data, w, h = cells.render(c)
        self.vit_img = wx.Bitmap(wx.Image(w, h, data))
        if self.vitals.GetMinSize()[1] != h:
            self.vitals.SetMinSize((-1, h))
            self.hero.Layout()
        self.vitals.Refresh(False)

    def paint_vitals(self, _e) -> None:
        dc = wx.AutoBufferedPaintDC(self.vitals)
        dc.SetBackground(wx.Brush(colour(SKIN["controls"]["pane_bg"])))
        dc.Clear()
        if self.vit_img is not None:
            dc.DrawBitmap(self.vit_img, 0, 0)

    def paint_hero(self, _e) -> None:
        self.paint_rows(self.art, self.frames, self.fw, self.fh, "hero", (self.tick // 3) % max(1, len(self.frames)))

    def paint_scene(self) -> None:
        """The theatre band at an integer zoom: z = strip height // 90 screen px per band px (~100 px tall band)."""
        w, h = self.scene_art.GetClientSize()
        z = max(1, h // 90)
        bw, rows, v = w // z, h // z // 2, self.scene
        if not v or bw < 16 or rows < 4:
            self.paint_rows(self.scene_art, [], 0, 0, "scene", 0, "ink")
            return
        grid = v["stage"].grid(bw, rows, v["cast"], v["tod"], v["wx"], 1, v["figs"])[0]
        self.paint_rows(self.scene_art, [grid], bw, rows * 2, ("scene", id(v), v["stage"].f, w, h), 0, "ink")

    @staticmethod
    def crop(frames):
        return crop_frames(frames)

    def paint_rows(self, panel, frames, fw: int, fh: int, key, k: int, bg: str = "well", zoom: int = 0) -> None:
        """Frame k of `frames` (rows of (r,g,b)|None) centred in `panel` at the largest INTEGER zoom that fits (1..6), or
        at `zoom` (the title: art made to cover the pane, its overflow cut), nearest only; None and the margin are `bg`.
        Hero pane, forge hero, title, views and dialogs all draw through here."""
        dc = wx.AutoBufferedPaintDC(panel)
        c = colour(bg) if isinstance(bg, str) else wx.Colour(*bg)
        dc.SetBackground(wx.Brush(c))
        dc.Clear()
        if not frames or not fw or not fh:
            return
        w, h = panel.GetClientSize()
        z = zoom or max(1, min(w // fw, h // fh, 6))
        self.geo[panel.GetId()] = (z, (w - fw * z) // 2, (h - fh * z) // 2)
        bmp = self.bmp_cache.get((key, k, z))
        if bmp is None:
            if len(self.bmp_cache) > 64:
                self.bmp_cache.clear()
            b0 = bytes((c.Red(), c.Green(), c.Blue()))
            data = b"".join(bytes(p) if p is not None else b0 for row in frames[k] for p in row)
            img = wx.Image(fw, fh, data).Scale(fw * z, fh * z, wx.IMAGE_QUALITY_NEAREST)
            bmp = self.bmp_cache[(key, k, z)] = wx.Bitmap(img)
        dc.DrawBitmap(bmp, (w - fw * z) // 2, (h - fh * z) // 2)

    # -------------------------------------------------------------- close
    def on_close(self, e) -> None:
        self.poll.Stop()
        self.aui.UnInit()
        for err in store.export_all():     # game.db is the save; the .md folder is refreshed (rpgtui __main__)
            print(f"Lorebound: could not refresh the .md folder of {err}")
        store.close_all()
        e.Skip()


def demo() -> None:
    """Self-check (no window, no AI; python -m lorebound_gui.app): a turn's end as rpgtui app._turn_done - the feedback
    FX capped at FFX_MAX (+N more) and drained while off, an Ironman death -> THE END, a non-Ironman death -> the
    /retire offer, a pass-out -> the forced sleep turn (code's /sleep note, on a real campaign); the FX box cells."""
    from types import SimpleNamespace as NS
    log: list = []
    eng = NS(ended={}, pass_out="")
    w = NS(gm_start=4, busy=True, ffx=[], cfg=NS(feedback_fx=""), engine=eng, pending_view=None, pending_move=None,
           FFX_MAX=MainWindow.FFX_MAX, story=NS(empty=lambda k: False), status=lambda *a: log.append(a[0]),
           run_turn=lambda t: log.append(("turn", t)), input=NS(Enable=lambda: log.append("bar"), SetFocus=lambda: None))
    w.take_ffx = lambda: MainWindow.take_ffx(w)
    cur, die = commands.current, commands.death
    with store.tempdir() as td:
        src = Path(td) / "src"
        src.mkdir()
        for name, text in (   # the Rust engine's phase-2 campaign (engine.rs engine_phase2_commands_and_genesis)
                ("CAMPAIGN.md", "| field | value |\n|---|---|\n| epoch | Year 312 |\n| rng_seed | 7 |\n| difficulty | fair |\n"),
                ("STATE.md", "| field | value |\n|---|---|\n| character_id | mira |\n| last_turn | T0002 |\n"
                             "| absolute_day | 3 |\n| world_date | Year 312 · 1/4 · 08:00 |\n"
                             "| position | location=the deep wilds |\n| tracks | health=8/8 |\n| resources | coins=5 |\n"
                             "| dp | 0 |\n"),
                ("CHARACTER.md", "# Mira\n\n## Skills\n| skill | rating |\n|---|---|\n| Swords | 1 |\n")):
            (src / name).write_text(text, encoding="utf-8")
        root = store.import_folder(src, Path(td) / "db").root
        commands.current, commands.death = (lambda win: root), (lambda win, g: log.append(("death", g)))
        try:
            core_engine.FX_EVENTS[:] = [{"event": "item_get", "name": f"Gem {i}", "rarity": "rare"} for i in range(5)]
            MainWindow.turn_done(w)
            assert [f["line"] for f in w.ffx] == ["Gem 0", "Gem 1", "Gem 2"] and w.ffx[-1]["more"] == 2, w.ffx
            assert log[-1] == "bar" and not w.busy and w.gm_start == -1 and not core_engine.FX_EVENTS, log
            w.cfg.feedback_fx, core_engine.FX_EVENTS[:] = "off", [{"event": "title_earned", "title": "X"}]
            MainWindow.turn_done(w)
            assert len(w.ffx) == 3 and not core_engine.FX_EVENTS, "FX off: drained, none queued"
            log.clear()
            eng.ended = {"ended": "dead", "cause": "Slain on the ember road"}
            MainWindow.turn_done(w)
            assert log == ["Ready", ("death", root)] and eng.ended == {}, log
            log.clear()
            eng.ended = {"cause": "Slain on the ember road"}
            MainWindow.turn_done(w)
            assert "/retire yes" in log[1] and log[-1] == "bar", log
            log.clear()
            eng.pass_out = "You collapse in the road."
            MainWindow.turn_done(w)
            turn = log[-1][1]
            assert log[-1][0] == "turn" and turn.startswith("You collapse in the road.\n[") and eng.pass_out == "", log
            assert "bar" not in log and sleep_turn(None, "x") == "x", log
        finally:
            commands.current, commands.death = cur, die
    rows = ffx_rows({"head": "TITLE EARNED", "line": "Ember-Walker", "color": "#f0c040", "more": 2}, theme.variables(None))
    txt = ["".join(c[0] for c in r) for r in rows]
    assert len(rows) == 12 and {len(r) for r in rows} == {34} and txt[0] == "╭" + "─" * 32 + "╮", txt
    assert txt[9] == "│" + "TITLE EARNED".center(32) + "│" and txt[10] == "│" + "Ember-Walker  +2 more".center(32) + "│"
    assert rows[9][11][1] == (0xf0, 0xc0, 0x40) and rows[9][11][3] and not rows[10][11][3], rows[9][11]
    print("app ok ·", turn.split("\n")[1][:60])


if __name__ == "__main__":
    demo()
