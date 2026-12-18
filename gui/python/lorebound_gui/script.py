"""--script FILE --out DIR [--turn-timeout S]: play a steps file in the window (the GUI end tests; the driver
tests/live/gui_run.py records the window; docs/features/gui-tests.md). One step per line, # starts a comment:

  newgame <spec>   the --ng spec on the New Game forge (opened when not showing; fields stay between newgame steps):
                   world=<id|edu|own|pack>;pack=<pack file stem>;own-genre=..;camp-name=..;pitch=..;hero-name=..;
                   hero-role=..;hero-age=..;hero-look=..;hero-personality=..;hero-goal=..;cloak=..;rating=..;
                   ironman=0|1;step=0-3;roll=<field,..>;begin=1 (Begin, then the opening turn)
  open <slug>      Load Game: that save of the games folder, then its resume turn
  turn <text>      the move bar + Enter (a slash command goes where Enter sends it) until the turn or command is done;
                   one turns.jsonl line. An open view or dialog is closed first. A move left in the bar (a failed
                   turn gives it back) ends the res: " · bar: <text>".
  send <text>      the move bar + Enter, on as soon as the GM writes ("ok · writing"): the next step lands mid-turn
  fx [secs]        until a feedback FX plays (default 10 s), 0.5 s into it: "ok · <HEAD> <line>"
  view <name>      inventory | skills | grimoire | look | wardrobe | journal | why | settings | import; a dialog shown
                   on a display while the window is off the desktop adds " ⚠ on a display"
  key <k>          one key to the open view: {ENTER} {ESC} {TAB} {UP} {DOWN} {LEFT} {RIGHT} {BACKSPACE} {PGUP} {PGDN}
                   {HOME} {END} {F1}.. | ^n = ctrl+n | a letter. No view open: {ESC} is the window's esc (cancels a
                   running turn: "ok · turn cancelled" | "ok · no turn to cancel", + the bar)
  close            back to play (the dialog or the view closes)
  wait <secs>
  shot <name>      the driver saves the window as NN-<name>.png; the script holds still 1 s
  quit             close the window as a player does (the .md folder is refreshed); the end of the steps quits too

DIR/events.jsonl: a line per step {"t","i","op","arg","res","secs"}, + "story" (the opening) on newgame begin / open;
an op "restore" line when the window was minimised and code brought it back (restore). Focus moves are dropped.
DIR/turns.jsonl: a line per turn {"step","player","res","secs","story"} (story = the GM text of that turn, whole;
a code command's reply as shown) - research/local-models/score_game.py reads it.
res: "ok" | "idle after Ns" + " (no new story text)" when no GM turn ran (a code command) + " ⚠ <error>" when the
story shows one | "TIMEOUT after Ns (busy)" | a reason. A failed or timed-out step is logged and the script goes on.
The window shows WITHOUT being activated (the owner keeps the keyboard), client SIZE, animations on, fully LEFT of the
virtual desktop (PrintWindow still draws it); LOREBOUND_VISIBLE=1 (gui_run.py --visible) keeps it centred on screen.
Twin: gui/rust/src/script.rs (same steps, files and res words)."""
import json
import os
import sys
import time
import traceback
from pathlib import Path

import wx

from rpgtui.core.engine import RPGEngine
from rpgtui.ui import fx

SIZE = (1600, 860)          # client px: with title, menu, toolbar and status bar the window (~1016 px) fits 1080p
START, QUIET = 0.5, 1.5     # a turn is never done in its first 0.5 s; then done after 1.5 s calm
VISIBLE = os.environ.get("LOREBOUND_VISIBLE") == "1"   # gui_run.py --visible: a round the owner watches live
KEYS = {"{ENTER}": "enter", "{TAB}": "tab", "{ESC}": "escape", "{RIGHT}": "right", "{LEFT}": "left", "{UP}": "up",
        "{DOWN}": "down", "{BACKSPACE}": "backspace", "{BS}": "backspace", "{PGUP}": "pageup", "{PGDN}": "pagedown",
        "{HOME}": "home", "{END}": "end", "{DEL}": "delete", " ": "space"}


def key_name(k: str) -> str:
    """A steps key -> Textual's name: {ENTER} -> enter, {F2} -> f2, ^n -> ctrl+n, a -> a."""
    if k in KEYS:
        return KEYS[k]
    if k.startswith("^") and len(k) == 2:
        return f"ctrl+{k[1].lower()}"
    if k[:2] == "{F" and k[2:-1].isdigit():
        return k[1:-1].lower()
    return k


def park(f) -> None:
    """The window at the bottom of the z-order, not activated; unless VISIBLE also fully LEFT of the virtual desktop
    (owner decision 2026-12-16: a test window is never in the owner's way; never -32000, the minimised spot).
    PrintWindow (PW_RENDERFULLCONTENT) draws it there all the same. Twin: gui/rust/src/script.rs."""
    import ctypes
    from ctypes import wintypes
    u, h, r = ctypes.windll.user32, wintypes.HWND(f.GetHandle()), wintypes.RECT()
    u.GetWindowRect(h, ctypes.byref(r))
    x, y = u.GetSystemMetrics(76) - (r.right - r.left) - 100, u.GetSystemMetrics(77)   # SM_X/YVIRTUALSCREEN
    u.SetWindowPos(h, wintypes.HWND(1), x, y, 0, 0, 0x13 if VISIBLE else 0x11)   # HWND_BOTTOM; NOSIZE|NOACTIVATE
                                                                                  # (+NOMOVE when VISIBLE)


def cbt_hook():
    """Paid round 12-16 bug 19 (22 foreground frames): wx's own C++ focus moves (a disabled control passing the focus
    on, a page hidden under it) bypass the wx.Window.SetFocus patch. WH_CBT on this (the UI) thread: no SetFocus ever
    runs, and off the desktop the window is never activated. Returns the callback (kept alive by the caller).
    Twin: gui/rust/src/script.rs `cbt`."""
    import ctypes
    from ctypes import wintypes as W
    u = ctypes.windll.user32
    proc_t = ctypes.WINFUNCTYPE(W.LPARAM, ctypes.c_int, W.WPARAM, W.LPARAM)
    u.CallNextHookEx.restype, u.CallNextHookEx.argtypes = W.LPARAM, (W.HANDLE, ctypes.c_int, W.WPARAM, W.LPARAM)
    u.SetWindowsHookExW.restype, u.SetWindowsHookExW.argtypes = W.HANDLE, (ctypes.c_int, proc_t, W.HINSTANCE, W.DWORD)

    def cbt(code, w, l):
        if code == 9 or (code == 5 and not VISIBLE):   # HCBT_SETFOCUS, HCBT_ACTIVATE: prevented
            return 1
        return u.CallNextHookEx(None, code, w, l)
    fn = proc_t(cbt)
    u.SetWindowsHookExW(5, fn, None, ctypes.windll.kernel32.GetCurrentThreadId())   # WH_CBT
    return fn


def parse(path) -> list[tuple[str, str]]:
    out = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            op, _, arg = line.partition(" ")
            out.append((op.lower(), arg.strip()))
    return out


class Runner:
    def __init__(self, win):
        a = win.args
        self.win, self.steps, self.limit = win, parse(a.script), a.turn_timeout
        self.out = Path(a.out)
        self.out.mkdir(parents=True, exist_ok=True)
        self.t0, self.i, self.step, self.hold, self.inside, self.story_len = time.monotonic(), 0, None, 0.0, False, -1
        self.sends, real = 0, RPGEngine.send

        def send(eng, *x, **kw):    # a GM turn = the engine ran one; a code command never calls it
            self.sends += 1
            return real(eng, *x, **kw)
        RPGEngine.send = send
        # paid GUI round 1: a run never takes the owner's keyboard. A SetFocus on a control of the inactive window
        # activates it (Win32 SetFocus activates the top-level window: New Game's packs list / fields, the title art,
        # the move bar, the TUI pane), and the steps never need the focus (SetValue + submit, host.press), so script
        # mode drops every focus move (wx.Panel wraps its own SetFocus). Twin: gui/rust/src/script.rs.
        for k in (wx.Window, wx.Panel):
            k.SetFocus = lambda _w: None
        if sys.platform == "win32":
            self.cbt = cbt_hook()
        f = win.frame
        f.SetClientSize(SIZE)
        f.Centre()
        if sys.platform == "win32" and not VISIBLE:
            park(f)                  # off the desktop before it ever shows
            show = wx.Dialog.ShowModal

            def modal(d):   # wx centres a dialog of an off-desktop frame on a display: centred on the frame instead
                (x, y), (fw, fh), (dw, dh) = f.GetPosition(), f.GetSize(), d.GetSize()
                d.SetPosition((x + (fw - dw) // 2, y + (fh - dh) // 2))
                return show(d)
            wx.Dialog.ShowModal = modal
        f.ShowWithoutActivating()
        self.timer = wx.Timer(f)
        f.Bind(wx.EVT_TIMER, self.tick, self.timer)
        self.timer.Start(100)

    def restore(self) -> None:
        """Paid GUI round 1 (engine-fixes-2026-12-15.md): a click on the taskbar minimised the recorded window and its
        shots came out empty. Each tick (also inside a modal dialog's loop) a minimised window is restored WITHOUT
        activation, parked at the bottom of the z-order and back off the desktop (park; the owner keeps the keyboard
        and the top; PrintWindow still draws it), with the same events.jsonl row as the Rust GUI.
        Twin: gui/rust/src/script.rs."""
        f = self.win.frame
        if sys.platform == "win32":
            import ctypes
            ctypes.windll.user32.ShowWindow(ctypes.c_void_p(f.GetHandle()), 4)   # SW_SHOWNOACTIVATE
            park(f)
        else:
            f.Iconize(False)
        self.write("events.jsonl", {"t": round(time.monotonic() - self.t0, 2), "i": self.i, "op": "restore",
                                    "arg": "minimized", "res": "ok · restored without activation, at the bottom of "
                                    "the z-order", "secs": 0.0})

    # -------------------------------------------------------------- the step loop (a wx timer; steps are generators)
    def tick(self, _e) -> None:
        if self.win.frame.IsIconized():
            self.restore()
        if self.inside:     # a nested event loop (a modal dialog) re-entered: the outer tick goes on
            return
        self.inside = True
        try:
            self.advance()
        finally:
            self.inside = False

    def advance(self) -> None:
        now = time.monotonic()
        if self.step is None:
            if now < self.hold:
                return
            op, arg = self.steps[self.i] if self.i < len(self.steps) else ("quit", "(end of steps)")
            self.i += 1
            self.extra, fn = {}, getattr(self, "op_" + op, None)
            self.step = (op, arg, now, fn(arg) if fn else "unknown step")
        op, arg, t, gen = self.step
        try:
            if not isinstance(gen, str):
                next(gen)
                return
            res = gen
        except StopIteration as s:
            res = s.value
        except Exception as e:   # noqa: BLE001 - logged in res, the script goes on
            traceback.print_exc()
            res = f"error: {type(e).__name__}: {e}"
        self.step = None
        self.write("events.jsonl", {"t": round(time.monotonic() - self.t0, 2), "i": self.i, "op": op, "arg": arg,
                                    "res": res, "secs": round(time.monotonic() - t, 2), **self.extra})
        if op == "quit":
            self.timer.Stop()
            wx.CallLater(300, self.win.frame.Close)

    def write(self, name: str, row: dict) -> None:
        with (self.out / name).open("a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    # -------------------------------------------------------------- waits
    def sleep(self, secs: float):
        end = time.monotonic() + secs
        while time.monotonic() < end:
            yield

    def calm(self) -> bool:
        """No turn, no queued event, no New Game die rolling, the story pane unchanged since the last look."""
        w = self.win
        n = w.story.GetLastPosition()
        still, self.story_len = n == self.story_len, n
        return still and not w.busy and w.q.empty() and not w.ng.busy

    def settle(self, limit: float, start: float = START):
        """Until calm for QUIET s -> "" | "TIMEOUT after Ns (...)"."""
        t0, since = time.monotonic(), None
        while True:
            now = time.monotonic()
            if now - t0 >= start and self.calm():
                since = since or now
                if now - since >= QUIET:
                    return ""
            else:
                since = None
            if now - t0 >= limit:
                w = self.win
                why = ", ".join(k for k, v in (("busy", w.busy), ("queue", not w.q.empty()), ("dice", w.ng.busy)) if v)
                return f"TIMEOUT after {limit:.0f}s ({why or 'story still changing'})"
            yield

    def gm_story(self, move: bool = False) -> str:
        """The GM text of the last turn as the TUI kept it (its current message, {{fx}} markers dropped); move = every
        GM turn of the move (ds-gui-1218 T5: the forge turn + the chained forced sleep, each its own bubble)."""
        w = self.win
        msgs = ((w.gm_prev or []) if move else []) + [w.gm_msg()]
        return "\n\n".join(fx.parse_markers(m)[0] for m in msgs if m)

    @staticmethod
    def flag(res: str, story: str) -> str:
        k = story.rfind("⚠", max(0, len(story) - 2000))
        return res + (" ⚠ " + " ".join(story[k + 1:].split()).strip(" *")[:150] if k >= 0 else "")

    def bar(self) -> str:
        """A move left in the bar (a failed or cancelled turn gives it back)."""
        v = self.win.input.GetValue()
        return f" · bar: {v}" if v else ""

    def dialog(self):
        return next((d for d in wx.GetTopLevelWindows() if isinstance(d, wx.Dialog) and d.IsModal()), None)

    def view_open(self) -> bool:
        return self.dialog() is not None or self.win.aui.GetPane("tui").IsShown()

    def close_view(self) -> None:
        d, w = self.dialog(), self.win
        if d is not None:
            d.EndModal(wx.ID_CANCEL)
        elif w.aui.GetPane("tui").IsShown():
            w.tui.closed(None)    # what the screen's own esc ends in: host closed, hero pane reloaded, play view
        else:
            w.show_play()

    # -------------------------------------------------------------- steps
    def op_newgame(self, text: str):
        w = self.win
        spec = dict(kv.split("=", 1) for kv in text.split(";") if "=" in kv)
        if not w.aui.GetPane("newgame").IsShown():
            w.show_new()
        rolls = w.ng.apply(spec)
        if "pack" in spec and w.ng.pack()[0] is None:
            return f"no world pack {spec['pack']} (world=pack shows the packs of games/packs)"
        begin = spec.get("begin") == "1"
        w.ng_begin = begin and bool(rolls)    # app.ng_rolled begins once the dice are back (as --ng)
        for k in rolls:
            w.ng.roll(k)
        if begin and not rolls:
            w.ng.begin()
        if not (begin or rolls):
            yield from self.sleep(0.5)
            return "ok"
        t = time.monotonic()
        err = yield from self.settle(self.limit)
        if not begin:
            return err or "ok"
        if w.aui.GetPane("newgame").IsShown():
            return err or f"still on New Game: {w.ng.X('ng_msg').GetLabel()}"
        story = self.gm_story()
        self.extra["story"] = story
        res = (err or f"idle after {time.monotonic() - t:.0f}s") + ("" if w.game_dir else " (no campaign written)")
        return self.flag(res, story)

    def op_open(self, slug: str):
        w = self.win
        w.show_play()
        w.open_slug(slug)
        t = time.monotonic()
        err = yield from self.settle(self.limit)
        story = self.gm_story()
        self.extra["story"] = story
        res = (err or f"idle after {time.monotonic() - t:.0f}s") + ("" if w.game_dir else " (not opened)")
        return self.flag(res, story)

    def op_turn(self, text: str):
        w = self.win
        if self.view_open():
            self.close_view()
            yield from self.sleep(0.5)
        err = (yield from self.settle(self.limit, 0)) if w.busy else ""
        t, pos, sends = time.monotonic(), w.story.GetLastPosition(), self.sends
        if w.engine is None:
            res, story = "no game open (no new story text)", ""
        else:
            if not err:
                w.input.SetValue(text)
                w.submit()            # what Enter in the move bar does
                err = yield from self.settle(self.limit)
            if self.sends > sends:
                story, res = self.gm_story(True), err or f"idle after {time.monotonic() - t:.0f}s"
            else:                     # a code command: its reply as the story pane shows it
                story = w.story.GetRange(pos, w.story.GetLastPosition()).strip()
                story = story[len(text):].strip() if story.startswith(text) else story   # the player's bubble
                res = (err or f"idle after {time.monotonic() - t:.0f}s") + " (no new story text)"
            res = self.flag(res, story) + self.bar()
        self.write("turns.jsonl", {"step": self.i, "player": text, "res": res,
                                   "secs": round(time.monotonic() - t, 2), "story": story})
        return res

    def op_send(self, text: str):
        w = self.win
        if self.view_open():
            self.close_view()
            yield from self.sleep(0.5)
        err = (yield from self.settle(self.limit, 0)) if w.busy else ""
        if err or w.engine is None:
            return err or "no game open"
        w.input.SetValue(text)
        w.submit()
        t = time.monotonic()
        while w.busy and not (w.gm_start >= 0 and w.gm_buf) and time.monotonic() - t < self.limit:
            yield
        return "ok · writing" if w.busy else self.flag("ok · turn over", self.gm_story()) + self.bar()

    def op_fx(self, secs: str):
        w, limit = self.win, float(secs or 10)
        t = time.monotonic()
        while w.ffx_cur is None and time.monotonic() - t < limit:
            yield
        e = w.ffx_cur
        if e is None:
            return f"no effect after {limit:.0f}s"
        yield from self.sleep(0.5)   # into the effect: a shot next shows it whole
        return f"ok · {e['head']} {e['line']}".rstrip()

    def op_view(self, name: str):
        w = self.win
        w.open_view(name)
        yield from self.sleep(1.0)
        d = self.dialog()
        if d is not None:   # off the desktop like the window (wx.Display: NOT_FOUND = on no display)
            on = sys.platform == "win32" and not VISIBLE and wx.Display.GetFromWindow(d) != wx.NOT_FOUND
            return f"ok · {d.GetTitle()}" + (" ⚠ on a display" if on else "")
        if w.aui.GetPane("tui").IsShown():
            return "ok"
        return "not opened · " + w.frame.GetStatusBar().GetStatusText(0)

    def op_key(self, k: str):
        w = self.win
        if (not w.aui.GetPane("tui").IsShown() or w.tui.host is None) and k == "{ESC}":
            w.skip_ffx()   # the window's esc (app.char_hook): cancels a running turn
            res = "ok · turn cancelled" if w.cancel_turn() else "ok · no turn to cancel"
            yield from self.sleep(0.6)
            return res + self.bar()
        if not w.aui.GetPane("tui").IsShown() or w.tui.host is None:
            return "no view open"
        w.tui.host.press(key_name(k))
        w.tui.tick()
        yield from self.sleep(0.6)
        return "ok"

    def op_close(self, _arg: str):
        self.close_view()
        yield from self.sleep(0.5)
        return "ok"

    def op_wait(self, secs: str):
        yield from self.sleep(float(secs))
        return "ok"

    def op_shot(self, _name: str) -> str:
        self.hold = time.monotonic() + 1.0    # logged now: the driver captures while the window holds still
        return "ok"

    def op_quit(self, _arg: str):
        if self.view_open():
            self.close_view()
            yield from self.sleep(0.5)
        return "ok"
