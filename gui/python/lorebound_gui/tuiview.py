"""The play screen's hero views as the TUI draws them: INVENTORY (the animated bag, item icons, slot glyphs), SKILL
TREE + GRIMOIRE (hero cast window, chain boxes, medallions, node + fusion), LOOK and WARDROBE, JOURNAL and WHY, and
any screen a move-bar command pushes (commands.screen: merchant, panels, credits...). One AUI centre pane (a wx panel)
shows the hosted rpgtui screen (tuihost) painted cell by cell (cells.py) at an integer zoom, nearest only; keys go to
the screen as the TUI's own keys (i k g f d t u enter esc arrows tab ctrl+o).
Equip / buy / fusion lines go to the window's app line queue (the GM hears them with the next move); ctrl+o opens
the window's Import dialog. Twin: gui/rust/src/tuiview.rs."""
import wx

from rpgtui.art import lookui
from rpgtui.ui import hud, views, whyview

from . import cells, tuihost

CAPTION = {"inventory": "Inventory", "skills": "Skill Tree", "grimoire": "Skill Tree", "look": "Look",
           "wardrobe": "Inventory", "journal": "Journal", "why": "Why"}
MIN_COLS, MIN_ROWS = 120, 36     # zoom 2 only when the pane still holds a 120 x 36 screen at 2x


def combine(lines: list[str]) -> str:
    """Queued app lines -> what goes before the next move: the equip lines merged into one (views.merge_lines), then
    the other lines (the skill tree's asks) as they are. Twin: rust ui/charview::combine."""
    eq = views.merge_lines([ln for ln in lines if ln.startswith(views.APP_PREFIX)])
    return "\n".join(([eq] if eq else []) + [ln for ln in lines if not ln.startswith(views.APP_PREFIX)])


def zoom(w: int, h: int) -> int:
    return max(1, min(w // (cells.CW * MIN_COLS), h // (cells.CH * MIN_ROWS), 4))


def screen(kind: str, g, world: str, hero: str, busy):
    """The rpgtui screen for a view (on the host thread: app = the host app)."""
    if kind == "inventory":
        return lambda app: views.InventoryScreen(g, world, hero, app._equip_changed, busy)
    if kind == "skills":
        return lambda app: views.SkillTreeScreen(g, hero)
    if kind == "grimoire":
        return lambda app: views.SkillTreeScreen(g, hero, grim=True)
    if kind == "journal":   # rpgtui app j / action_journal (commands.journal: /quests ... on a tab)
        return lambda app: views.JournalScreen(g, "quests", hero)
    if kind == "why":       # rpgtui app w / action_why (commands.why: /why [turn])
        return lambda app: whyview.WhyScreen(g, None, hero)
    words, gear, rows, rating = lookui.hero_parts(g)
    return lambda app: lookui.LookScreen(g, words, gear, rows, rating=rating)


class TuiView:
    def __init__(self, win, pane: wx.Panel):
        self.win, self.pane = win, pane
        self.host, self.kind, self.img, self.last, self.on_close = None, "", None, None, None
        pane.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        pane.Bind(wx.EVT_PAINT, self.paint)
        pane.Bind(wx.EVT_SIZE, lambda e: (self.resize(), e.Skip()))
        pane.Bind(wx.EVT_KEY_DOWN, self.on_key)

    def grid(self) -> tuple[int, int, int]:
        w, h = self.pane.GetClientSize()
        z = zoom(w, h)
        return z, max(40, w // (cells.CW * z)), max(12, h // (cells.CH * z))

    def open(self, kind: str) -> bool:
        """kind: inventory | skills | grimoire | look | wardrobe (= inventory, then t) | journal | why."""
        win, g = self.win, self.win.game_dir
        if kind in ("look", "wardrobe") and lookui.hero_parts(g) is None:
            win.status("No LPC look for this hero (assets/lpc missing, or no campaign yet).")
            return False
        world, self.kind = hud.world_for(g), kind
        self.show(screen("inventory" if kind == "wardrobe" else kind, g, world, hud.read(g)["hero"], lambda: win.busy),
                  world)
        if kind == "wardrobe":
            self.host.press("t")
        self.last = None
        self.tick()
        return True

    def show(self, make, world, on_close=None) -> None:
        """Host the rpgtui screen make(app) (the TUI's push_screen); on_close(result) once it is dismissed."""
        self.close()
        _z, cols, rows = self.grid()
        self.host = tuihost.Host(world, make, cols, rows, self.win.queue_line, lambda t: self.win.status(t),
                                 self.closed, self.do_import)
        self.on_close, self.last = on_close, None

    def close(self) -> None:
        if self.host is not None:
            self.host.close()
            self.host = None

    def closed(self, result) -> None:
        """The hosted screen dismissed: back to play (the move bar takes the keys); i / k inside a view switch to the
        other one; then the pushing command's callback (a tavern game's turn, /retire's answer, THE END's title)."""
        self.close()
        self.win.reload_view()
        cb, self.on_close = self.on_close, None
        if result in ("inventory", "skills"):
            self.win.open_tui(result)
        else:
            self.win.show_play()
            self.win.input.SetFocus()
        if cb is not None:
            cb(result)

    def do_import(self, tag: str, target: str, done) -> None:
        ok = self.win.import_picture(tag, target)
        if self.host is not None and done is not None:
            self.host.later(done, "saved" if ok else None)

    def resize(self) -> None:
        if self.host is not None:
            _z, cols, rows = self.grid()
            self.host.resize(cols, rows)
            self.last = None
        self.pane.Refresh(False)

    def on_key(self, e: wx.KeyEvent) -> None:
        k = tuihost.key_name(e)
        if self.host is None or k is None:
            e.Skip()
            return
        self.host.press(k)
        self.tick()

    def tick(self) -> None:
        """The poll (40 ms): read the screen; repaint when a cell changed. The keys stay with the view: a "done" that
        focused the hidden move bar under it gives them back."""
        if self.host is None:
            return
        f = wx.Window.FindFocus()
        if f is not None and f.GetId() == self.win.input.GetId():
            self.pane.SetFocus()
        c = self.host.cells(self.win.args.tick if self.win.args.still else None)
        if c is None or c == self.last:
            return
        self.last = c
        data, w, h = cells.render(c)
        z = self.grid()[0]
        self.img = wx.Bitmap(wx.Image(w, h, data).Scale(w * z, h * z, wx.IMAGE_QUALITY_NEAREST))
        self.pane.Refresh(False)

    def paint(self, _e) -> None:
        dc = wx.AutoBufferedPaintDC(self.pane)
        bg = self.last[0][0][2] if self.last and self.last[0] and self.last[0][0] else (0, 0, 0)
        dc.SetBackground(wx.Brush(wx.Colour(*bg)))
        dc.Clear()
        if self.img is not None:
            dc.DrawBitmap(self.img, 0, 0)


# ------------------------------------------------------------------ the hero pane's VITALS (the TUI sidebar block)
DROP_S, RISE_S = 0.9, 0.6     # juice: a drop flashes red + leaves a ghost bar, a rise pulses green (rpgtui app)


def vitals(h: dict, cols: int, juice: dict, now: float, world: str) -> list[list]:
    """hud.vitals_text at `cols` cells -> rows of cells (unset colours = the theme's text on panel).
    juice: track -> (kind, old, t0); finished entries are dropped."""
    import io

    from rich.console import Console
    from rpgtui.ui import theme
    live = {}
    for name, (kind, old, t0) in list(juice.items()):
        p = (now - t0) / (DROP_S if kind == "drop" else RISE_S)
        if p >= 1:
            del juice[name]
        else:
            live[name] = (kind, old, p)
    v = theme.variables(world)
    hx = lambda k: tuple(int(v[k][i:i + 2], 16) for i in (1, 3, 5))  # noqa: E731
    con = Console(width=cols, color_system="truecolor", force_terminal=True, file=io.StringIO(), legacy_windows=False)
    lines = con.render_lines(hud.vitals_text(h, cols, live), con.options.update(width=cols, no_wrap=True, overflow="crop"),
                             pad=True, new_lines=False)
    return [tuihost.seg_row(ln, hx("lb-text"), hx("lb-panel")) for ln in lines]
