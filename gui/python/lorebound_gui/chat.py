"""The story pane as a chat window: the player's moves as bubbles on the right, the GM's replies as bubbles on the left,
each bubble the GM's rich text (story.render runs: dialogue / headings / quotes / bold / italic / underline), the
streaming reply growing inside the current bubble. Owner-drawn on a wx.ScrolledWindow (wxRichTextCtrl text boxes drop
their padding and alignment), so both GUIs draw the same bubbles from the same numbers. Colours: skin.json "story"
(text keys, page bg) + "chat" (bubble fill / border). Twin: gui/rust/src/chat.rs.

A message = [who, runs] (who "you" | "gm"); its flat text (the script's story positions) is its runs' text, messages
joined by a blank line. Select: drag with the left button (a selection = (message, char) .. (message, char) over the
flat texts); ctrl+c / the right-click menu's Copy put it on the clipboard, ctrl+a / Select all takes everything."""
import re

import wx

PAD, GAP, SIDE, STEP, RADIUS = 10, 10, 14, 20, 5   # bubble padding, gap between bubbles, side margin, scroll px, corner
WIDE = {"you": 70, "gm": 82}                       # a bubble's widest, in % of the window
TOKEN = re.compile(r"\S+\s*|\s+")                  # a word + its spaces (spaces at a wrap point vanish)
WRITING = "…"                                       # an empty GM bubble: the GM is writing
SYM_FACE = "Segoe UI Symbol"                        # arrows, stars, ⚠ ✓ ✗, dingbats, emoji: Georgia has none of them
# Georgia lacks these too (the paid run's "Dark□water", "seventy□eight" were U+2011): plain twins, zero-width ones go
GLYPH = str.maketrans({**dict.fromkeys("‐‑‒", "-"), **dict.fromkeys(
    "          ", " "), **dict.fromkeys("​⁠﻿", ""),
    "ʼ": "’"})


def plain(runs) -> list:
    """The runs with GLYPH applied (every story-pane text comes through add / set / insert). Twin: rust chat::plain."""
    return [(t.translate(GLYPH), k, b, i, u) for t, k, b, i, u in runs]


def sym(c: str) -> bool:
    """Drawn in SYM_FACE: arrows, number forms, technical, shapes, misc symbols, dingbats, emoji. Twin: rust chat::sym."""
    o = ord(c)
    return 0x2150 <= o <= 0x21FF or 0x2300 <= o <= 0x23FF or 0x25A0 <= o <= 0x27BF or 0x2B00 <= o <= 0x2BFF or o >= 0x1F000


def segments(t: str) -> list[tuple[bool, str]]:
    """t cut where it changes face: [(in SYM_FACE, part)]."""
    out: list[list] = []
    for c in t:
        s = sym(c)
        if out and out[-1][0] == s:
            out[-1][1] += c
        else:
            out.append([s, c])
    return [(s, p) for s, p in out]


def wrap(runs, maxw: int, measure) -> tuple[list, int]:
    """runs -> (lines of (x, text, key, b, i, u), the widest line). measure(text, b, i, u) -> px. Trailing blank lines
    go; a word wider than the bubble is cut by characters. Twin: rust chat::wrap."""
    lines, line, x = [], [], 0

    def br():
        nonlocal line, x
        lines.append(line)
        line, x = [], 0
    for text, key, b, i, u in runs:
        for n, part in enumerate(text.split("\n")):
            if n:
                br()
            for tok in TOKEN.findall(part):
                if x and x + measure(tok.rstrip(), b, i, u) > maxw:
                    br()
                    if not tok.strip():
                        continue
                while measure(tok.rstrip(), b, i, u) > maxw - x and len(tok.rstrip()) > 1:
                    k = 1
                    while k < len(tok) and measure(tok[:k + 1], b, i, u) <= maxw - x:
                        k += 1
                    line.append((x, tok[:k], key, b, i, u))
                    br()
                    tok = tok[k:]
                line.append((x, tok, key, b, i, u))
                x += measure(tok, b, i, u)
    br()
    while lines and not "".join(p[1] for p in lines[-1]).strip():
        lines.pop()
    widest = max((p[0] + measure(p[1].rstrip(), p[3], p[4], p[5]) for ln in lines for p in ln[-1:]), default=0)
    return lines, widest


def offsets(flat: str, lines) -> list[list[int]]:
    """Each wrapped piece's start in the message's flat text (wrap keeps every char but the newlines and the spaces at
    a wrap point, so a forward find lands on it). Twin: rust chat::offsets."""
    out, cur = [], 0
    for line in lines:
        row = []
        for piece in line:
            at = flat.find(piece[1], cur)
            at = cur if at < 0 else at
            row.append(at)
            cur = at + len(piece[1])
        out.append(row)
    return out


def pick(line, offs: list[int], rx: int, end: int, measure) -> int:
    """The flat-text offset at rx px into a wrapped line (before the char rx falls in); past the end -> the line's
    last char's end; an empty line -> `end` (where the previous line stopped). Twin: rust chat::pick."""
    for (px, text, _k, b, i, u), o in zip(line, offs):
        if rx < px + measure(text, b, i, u):
            j = 0
            while j < len(text) and px + measure(text[:j + 1], b, i, u) <= rx:
                j += 1
            return o + j
    return offs[-1] + len(line[-1][1]) if line else end


def place(msgs, cw: int, wrapped) -> tuple[list, int]:
    """Bubble boxes for the window width cw: [(x, y, w, h)], the total height. wrapped(k, maxw) -> (lines, widest) of
    message k (an empty one shows WRITING). lh = the line height. Twin: rust chat::place."""
    out, y = [], GAP
    for k, (who, _runs) in enumerate(msgs):
        lines, w, lh = wrapped(k, max(40, cw * WIDE[who] // 100 - 2 * PAD))
        bw, bh = w + 2 * PAD, max(1, len(lines)) * lh + 2 * PAD
        out.append((cw - SIDE - bw if who == "you" else SIDE, y, bw, bh))
        y += bh + GAP
    return out, y


class Chat(wx.ScrolledWindow):
    def __init__(self, parent, skin: dict, colour):
        super().__init__(parent, style=wx.VSCROLL)
        self.skin, self.colour = skin, colour
        self.msgs: list[list] = []       # [who, runs]
        self.memo: dict[int, tuple] = {}   # message index -> (maxw, lines, widest): re-wrapped only when it changes
        self.boxes, self.height, self.fonts, self.sizes = [], 0, {}, {}
        self.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        self.SetBackgroundColour(colour(skin["story"]["bg"]))
        self.SetScrollRate(0, STEP)
        self.dc = None   # the DC text is measured on: the window's own (its DPI), set by relayout / paint
        self.sel, self.drag = None, False   # ((k, off), (k, off)): anchor, caret
        self.Bind(wx.EVT_PAINT, self.paint)
        self.Bind(wx.EVT_LEFT_DOWN, self.on_down)
        self.Bind(wx.EVT_MOTION, self.on_motion)
        self.Bind(wx.EVT_LEFT_UP, self.on_up)
        self.Bind(wx.EVT_MOUSE_CAPTURE_LOST, lambda e: setattr(self, "drag", False))
        self.Bind(wx.EVT_RIGHT_UP, self.on_menu)
        self.Bind(wx.EVT_KEY_DOWN, self.on_key)
        self.Bind(wx.EVT_MENU, lambda e: self.copy(), id=wx.ID_COPY)
        self.Bind(wx.EVT_MENU, lambda e: self.select_all(), id=wx.ID_SELECTALL)
        self.Bind(wx.EVT_SIZE, lambda e: (self.relayout(self.at_bottom()), e.Skip()))

    # -------------------------------------------------------------- the messages (the story pane's API)
    def clear(self) -> None:
        self.msgs, self.memo, self.sel = [], {}, None
        self.relayout(True)

    def add(self, who: str, runs) -> int:
        self.msgs.append([who, plain(runs)])
        self.relayout(True)
        return len(self.msgs) - 1

    def set(self, k: int, runs) -> None:
        stick = self.at_bottom()
        self.msgs[k][1] = plain(runs)
        self.memo.pop(k, None)
        self.relayout(stick)

    def insert(self, k: int, who: str, runs) -> None:
        self.msgs.insert(k, [who, plain(runs)])
        self.memo = {}
        self.relayout(True)

    def remove(self, k: int) -> None:
        del self.msgs[k]
        self.memo, self.sel = {}, None
        self.relayout(self.at_bottom())

    def empty(self, k: int) -> bool:
        return not "".join(r[0] for r in self.msgs[k][1]).strip()

    def text(self) -> str:
        return "\n\n".join("".join(r[0] for r in runs) for _who, runs in self.msgs)

    def GetLastPosition(self) -> int:   # the script's story positions (the old wxRichTextCtrl calls)
        return len(self.text())

    def GetRange(self, a: int, b: int) -> str:
        return self.text()[a:b]

    # -------------------------------------------------------------- select + copy
    def flat(self, k: int) -> str:
        return "".join(r[0] for r in self.msgs[k][1])

    def span(self):
        """The selection in order, or None when empty."""
        if self.sel is None or self.sel[0] == self.sel[1]:
            return None
        return tuple(sorted(self.sel))

    def selected(self) -> str:
        sp = self.span()
        if sp is None:
            return ""
        (k1, o1), (k2, o2) = sp
        return "\n\n".join(self.flat(k)[o1 if k == k1 else 0:o2 if k == k2 else None] for k in range(k1, k2 + 1))

    def hit(self, pos) -> tuple[int, int]:
        """(message, flat-text offset) under a client point."""
        if not self.boxes:
            return 0, 0
        x, y = pos[0], pos[1] + self.GetViewStart()[1] * STEP
        k = max([n for n, b in enumerate(self.boxes) if b[1] <= y] or [0])
        bx, by, _bw, _bh = self.boxes[k]
        self.dc = wx.ClientDC(self)
        try:
            lines, _w, lh = self.wrapped(k, self.memo[k][0])
            flat = self.flat(k)
            if not flat.strip():
                return k, 0
            offs = offsets(flat, lines)
            n = min(max(0, (y - by - PAD) // lh), len(lines) - 1)
            end = next((o[-1] + len(ln[-1][1]) for ln, o in zip(lines[n - 1::-1], offs[n - 1::-1]) if ln), 0) if n else 0
            return k, pick(lines[n], offs[n], x - bx - PAD, end, self.measure)
        finally:
            self.dc = None

    def on_down(self, e) -> None:
        self.SetFocus()
        at = self.hit(e.GetPosition())
        self.sel, self.drag = (at, at), True
        if not self.HasCapture():
            self.CaptureMouse()
        self.Refresh(False)

    def on_motion(self, e) -> None:
        if self.drag and e.LeftIsDown():
            self.sel = (self.sel[0], self.hit(e.GetPosition()))
            self.Refresh(False)

    def on_up(self, _e) -> None:
        self.drag = False
        if self.HasCapture():
            self.ReleaseMouse()

    def on_key(self, e) -> None:
        if e.ControlDown() and e.GetKeyCode() == ord("C"):
            self.copy()
        elif e.ControlDown() and e.GetKeyCode() == ord("A"):
            self.select_all()
        else:
            e.Skip()

    def on_menu(self, _e) -> None:
        m = wx.Menu()
        m.Append(wx.ID_COPY, "Copy\tCtrl+C").Enable(self.span() is not None)
        m.Append(wx.ID_SELECTALL, "Select all\tCtrl+A")
        self.PopupMenu(m)
        m.Destroy()

    def copy(self) -> None:
        t = self.selected()
        if t and wx.TheClipboard.Open():
            wx.TheClipboard.SetData(wx.TextDataObject(t))
            wx.TheClipboard.Close()

    def select_all(self) -> None:
        if self.msgs:
            self.sel = ((0, 0), (len(self.msgs) - 1, len(self.flat(len(self.msgs) - 1))))
            self.Refresh(False)

    # -------------------------------------------------------------- layout + paint
    def font(self, b: bool, i: bool, u: bool, s: bool = False) -> wx.Font:
        f = self.fonts.get((b, i, u, s))
        if f is None:
            st = self.skin["story"]
            f = self.fonts[(b, i, u, s)] = wx.Font(st["size"], wx.FONTFAMILY_ROMAN, wx.FONTSTYLE_ITALIC if i else wx.FONTSTYLE_NORMAL,
                                                   wx.FONTWEIGHT_BOLD if b else wx.FONTWEIGHT_NORMAL, u, SYM_FACE if s else st["face"])
        return f

    def measure(self, t: str, b: bool, i: bool, u: bool) -> int:
        k = (t, b, i)
        w = self.sizes.get(k)
        if w is None:
            if len(self.sizes) > 20000:
                self.sizes.clear()
            w = 0
            for s, part in segments(t):
                self.dc.SetFont(self.font(b, i, False, s))
                w += self.dc.GetTextExtent(part)[0]
            self.sizes[k] = w
        return w

    def line_h(self) -> int:
        self.dc.SetFont(self.font(False, False, False))
        return self.dc.GetTextExtent("Ag")[1] + 2

    def wrapped(self, k: int, maxw: int):
        m = self.memo.get(k)
        if m is None or m[0] != maxw:
            lines, w = wrap(self.msgs[k][1], maxw, self.measure)
            if not lines:
                lines, w = [[(0, WRITING, "quote", False, False, False)]], self.measure(WRITING, False, False, False)
            m = self.memo[k] = (maxw, lines, w)
        return m[1], m[2], self.line_h()

    def at_bottom(self) -> bool:
        return self.GetViewStart()[1] * STEP + self.GetClientSize()[1] >= self.height - STEP

    def relayout(self, stick: bool) -> None:
        cw, ch = self.GetClientSize()
        self.dc = wx.ClientDC(self)
        self.boxes, self.height = place(self.msgs, cw, self.wrapped)
        self.dc = None
        units = (self.height + STEP - 1) // STEP
        y = max(0, units - ch // STEP) if stick else self.GetViewStart()[1]
        self.SetScrollbars(0, STEP, 0, units, 0, y, True)
        self.Refresh(False)

    def paint(self, _e) -> None:
        dc = self.dc = wx.AutoBufferedPaintDC(self)
        st, c = self.skin["story"], self.skin["chat"]
        dc.SetBackground(wx.Brush(self.colour(st["bg"])))
        dc.Clear()
        oy, (_cw, ch) = self.GetViewStart()[1] * STEP, self.GetClientSize()
        sp = self.span()
        for k, (x, y, w, h) in enumerate(self.boxes):
            if y + h < oy or y > oy + ch:
                continue
            who = self.msgs[k][0]
            dc.SetPen(wx.Pen(self.colour(c[who + "_border"]), 1))
            dc.SetBrush(wx.Brush(self.colour(c[who + "_bg"])))
            dc.DrawRoundedRectangle(x, y - oy, w, h, RADIUS)
            lines, _w, lh = self.wrapped(k, self.memo[k][0])
            hl = sp is not None and sp[0][0] <= k <= sp[1][0]
            if hl:   # the selected chars of this bubble: highlight boxes under the text
                lo, hi = sp[0][1] if k == sp[0][0] else 0, sp[1][1] if k == sp[1][0] else 1 << 30
                dc.SetPen(wx.TRANSPARENT_PEN)
                dc.SetBrush(wx.Brush(wx.SystemSettings.GetColour(wx.SYS_COLOUR_HIGHLIGHT)))
                for n, (line, offs) in enumerate(zip(lines, offsets(self.flat(k), lines))):
                    for (px, text, _key, b, i, u), o in zip(line, offs):
                        a, z = min(max(lo - o, 0), len(text)), min(max(hi - o, 0), len(text))
                        if a < z:
                            x0 = px + self.measure(text[:a], b, i, u)
                            dc.DrawRectangle(x + PAD + x0, y - oy + PAD + n * lh,
                                             px + self.measure(text[:z], b, i, u) - x0, lh)
            for n, line in enumerate(lines):
                for px, text, key, b, i, u in line:
                    dc.SetTextForeground(self.colour(st[key]))
                    for s, part in segments(text):
                        dc.SetFont(self.font(b, i, u, s))
                        dc.DrawText(part, x + PAD + px, y - oy + PAD + n * lh)
                        px += self.measure(part, b, i, u)
        self.dc = None


def demo() -> None:
    """Self-check (no window): wrap + place with a fixed 7 px a char measure. Same numbers as rust chat::tests."""
    m = lambda t, b, i, u: 7 * len(t)  # noqa: E731
    lines, w = wrap([("Hello there ", "text", False, False, False), ('"Who goes?"', "dialogue", False, False, False),
                     (" a voice calls.\n\n", "text", False, False, False)], 100, m)
    flat = ["".join(p[1] for p in ln) for ln in lines]
    assert flat == ["Hello there ", '"Who goes?" a ', "voice calls."], flat
    assert lines[1][:2] == [(0, '"Who ', "dialogue", False, False, False), (35, 'goes?"', "dialogue", False, False, False)], lines[1]
    assert w == 91, w
    lines, w = wrap([("abcdefghijklmnopqrstuvwxyz", "text", False, False, False)], 70, m)
    assert ["".join(p[1] for p in ln) for ln in lines] == ["abcdefghij", "klmnopqrst", "uvwxyz"] and w == 70, lines
    boxes, h = place([["you", []], ["gm", []]], 400, lambda k, mw: ([[]] * (k + 1), mw // 2, 18))
    assert boxes == [(400 - SIDE - (260 // 2 + 20), GAP, 150, 38), (SIDE, GAP + 38 + GAP, 174, 56)] and h == 124, (boxes, h)
    assert plain([("Dark‑water, seventy‑eight km​", "text", 0, 0, 0)]) == [("Dark-water, seventy-eight km", "text", 0, 0, 0)]
    assert segments("ok ⚠ → x") == [(False, "ok "), (True, "⚠"), (False, " "), (True, "→"), (False, " x")]
    flat = 'Hello there "Who goes?" a voice calls.\n\n'
    lines, _w = wrap([("Hello there ", "text", False, False, False), ('"Who goes?"', "dialogue", False, False, False),
                      (" a voice calls.\n\n", "text", False, False, False)], 100, m)
    offs = offsets(flat, lines)
    assert offs == [[0, 6], [12, 17, 23, 24], [26, 32]], offs
    assert [pick(lines[1], offs[1], rx, 0, m) for rx in (0, 6, 7, 36, 999)] == [12, 12, 13, 17, 26]
    assert pick([], [], 5, 26, m) == 26
    print("chat ok")


if __name__ == "__main__":
    demo()
