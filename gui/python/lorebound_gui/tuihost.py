"""The TUI's own screens inside the GUI: a headless Textual app on a worker thread runs the real rpgtui screen
(INVENTORY's bag, SKILL TREE + GRIMOIRE, LOOK, WARDROBE, MERCHANT) with its keys, timers and art; the window reads
its cells (Textual's compositor) and paints them with cells.render at an integer zoom. No logic is forked: the
screen, its data and its writes are rpgtui's. Twin: gui/rust/src/tuihost.rs (the ratatui twins on a TestBackend).

Callbacks run on the wx thread (wx.CallAfter): on_line(text) an app line for the GM (equip / buy / fusion),
on_note(text) a notice, on_close(result) the hosted screen dismissed (result "inventory" / "skills" = switch)."""
import asyncio
import threading

import wx
from textual.app import App

from rpgtui.ui import theme

KEYS = {wx.WXK_LEFT: "left", wx.WXK_RIGHT: "right", wx.WXK_UP: "up", wx.WXK_DOWN: "down", wx.WXK_RETURN: "enter",
        wx.WXK_NUMPAD_ENTER: "enter", wx.WXK_ESCAPE: "escape", wx.WXK_TAB: "tab", wx.WXK_BACK: "backspace",
        wx.WXK_DELETE: "delete", wx.WXK_HOME: "home", wx.WXK_END: "end", wx.WXK_PAGEUP: "pageup",
        wx.WXK_PAGEDOWN: "pagedown", wx.WXK_SPACE: "space"}


def key_name(e: wx.KeyEvent) -> str | None:
    """A wx key -> Textual's key name (ctrl+o, shift+tab, f, F, left ...), None = not ours."""
    k = e.GetKeyCode()
    if k in KEYS:
        n = KEYS[k]
        return ("shift+" + n) if e.ShiftDown() and n == "tab" else n
    if e.ControlDown() and 65 <= k <= 90:
        return f"ctrl+{chr(k).lower()}"
    u = e.GetUnicodeKey()
    if u and u >= 32:
        return chr(u) if e.ShiftDown() else chr(u).lower()
    return None


def rgb(c, default: tuple) -> tuple:
    if c is None:
        return default
    t = c.get_truecolor()
    return t.red, t.green, t.blue


class _Host(App):
    CSS = theme.CSS

    def __init__(self, world, make, cb):
        self.world, self.make, self.cb, self.busy = world, make, cb, False
        super().__init__()

    def get_css_variables(self):
        return {**super().get_css_variables(), **theme.variables(self.world)}

    def on_mount(self):
        self.push_screen(self.make(self), lambda r: self.cb("close", r))

    def push_screen(self, screen, callback=None, *a, **kw):
        """ctrl+o's ImportDialog -> the window's Import dialog (the same one the Rust twin opens)."""
        from rpgtui.art.assetui import ImportDialog
        if isinstance(screen, ImportDialog):
            self.cb("import", (screen.tag0, screen.target0, callback))
            return None
        return super().push_screen(screen, callback, *a, **kw)

    def _equip_changed(self, line: str) -> None:   # the TUI app's queue (InventoryScreen / SkillScreen.queue)
        self.cb("line", line)

    def notify(self, message, *a, **kw):
        self.cb("note", str(message))


class Host:
    """One hosted screen. make(app) builds it (on the host thread); cols x rows cells. on_import(tag, target, done)."""

    def __init__(self, world, make, cols: int, rows: int, on_line, on_note, on_close, on_import):
        self.size = (cols, rows)
        self.ready = threading.Event()
        self.handlers = {"line": on_line, "note": on_note, "close": on_close, "import": lambda v: on_import(*v)}
        self.app = _Host(world, make, lambda kind, v: wx.CallAfter(self.handlers[kind], v))
        self.loop = self.pilot = None
        self.stop = None
        threading.Thread(target=lambda: asyncio.run(self._run()), daemon=True).start()
        self.ready.wait(20)

    async def _run(self):
        self.loop, self.stop = asyncio.get_running_loop(), asyncio.Event()
        async with self.app.run_test(size=self.size) as pilot:
            self.pilot = pilot
            await pilot.pause()
            self.ready.set()
            await self.stop.wait()

    def _call(self, coro, timeout: float = 5):
        if self.loop is None or self.loop.is_closed():
            return None
        try:
            return asyncio.run_coroutine_threadsafe(coro, self.loop).result(timeout)
        except Exception:   # noqa: BLE001 - a dead / slow host shows its last frame
            return None

    def later(self, fn, *args) -> None:
        """fn(*args) on the host thread (a screen callback, e.g. the import dialog's result)."""
        if self.loop is not None and not self.loop.is_closed():
            self.loop.call_soon_threadsafe(fn, *args)

    def press(self, key: str) -> None:
        self._call(self.pilot.press(key))

    def resize(self, cols: int, rows: int) -> None:
        if (cols, rows) != self.size:
            self.size = (cols, rows)
            self._call(self.pilot.resize_terminal(cols, rows))

    def cells(self, hold: int | None = None) -> list[list] | None:
        """The screen as rows of cells (cells.py). hold: --still, every animation clock at this tick."""
        async def snap():
            app = self.app
            if hold is not None and _hold(app.screen, hold):
                await self.pilot.pause()
            up = app.screen._compositor.render_update(full=True, screen_stack=app._background_screens)
            return [seg_row((sg for strip in line for sg in strip)) for line in up.strips]
        return self._call(snap())

    def close(self) -> None:
        if self.loop is not None and not self.loop.is_closed():
            self.loop.call_soon_threadsafe(self.stop.set)


def seg_row(segs, fg0: tuple = (255, 255, 255), bg0: tuple = (0, 0, 0)) -> list:
    """rich Segments -> one row of cells (cells.py); a colour left unset is fg0 / bg0."""
    row = []
    for seg in segs:
        st = seg.style
        fg, bg = rgb(st.color if st else None, fg0), rgb(st.bgcolor if st else None, bg0)
        if st and st.reverse:
            fg, bg = bg, fg
        bold, dim = bool(st and st.bold), bool(st and st.dim)
        for ch in seg.text:
            n = 2 if _wide(ch) else 1
            row.append((ch, fg, bg, bold, dim, n))
            if n == 2:
                row.append(None)
    return row


def _wide(ch: str) -> bool:
    from rich.cells import cell_len
    return cell_len(ch) == 2


def _hold(screen, tick: int) -> bool:
    """--still: the bag (views.BagView) and the cast window (skilltree.CastView) drawn at `tick`; True = redrawn."""
    from rpgtui.ui.skilltree import CastView
    from rpgtui.ui.views import BagView
    moved = False
    for w in [*screen.query(BagView), *screen.query(CastView)]:
        for t in list(w._timers):   # the held clock: their own 12 / 8 fps timers stop
            t.pause()
    for w in screen.query(BagView):
        if w.tick != tick:
            w.tick, moved = tick, True
            w._draw()
    for w in screen.query(CastView):
        if w.tick != tick:
            w.tick, moved = tick, True
            w.redraw()
    return moved
