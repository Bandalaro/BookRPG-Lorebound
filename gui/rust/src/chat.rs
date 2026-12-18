//! The story pane as a chat window: the player's moves as bubbles on the right, the GM's replies as bubbles on the left,
//! each bubble the GM's rich text (story::render runs: dialogue / headings / quotes / bold / italic / underline), the
//! streaming reply growing inside the current bubble. Owner-drawn on a wxScrolledWindow, so both GUIs draw the same
//! bubbles from the same numbers. Colours: skin.json "story" (text keys, page bg) + "chat" (bubble fill / border).
//! Twin: gui/python/lorebound_gui/chat.py.
//!
//! A message = (who, runs) (who "you" | "gm"); its flat text (the script's story positions) is its runs' text, messages
//! joined by a blank line. Select: drag with the left button (a selection = (message, byte) .. (message, byte) over the
//! flat texts); ctrl+c / the right-click menu's Copy put it on the clipboard, ctrl+a / Select all takes everything.
use crate::story::Run;
use crate::Skin;
use std::cell::{Cell, RefCell};
use std::collections::HashMap;
use wxdragon::prelude::*;
use wxdragon::widgets::scrolled_window::ScrollBarConfig;

const PAD: i32 = 10; // bubble padding
const GAP: i32 = 10; // between bubbles
const SIDE: i32 = 14; // side margin
const STEP: i32 = 20; // scroll px
const RADIUS: f64 = 5.0; // corner
const WRITING: &str = "\u{2026}"; // an empty GM bubble: the GM is writing
const SYM_FACE: &str = "Segoe UI Symbol"; // arrows, stars, warning / check marks, dingbats, emoji: Georgia has none
const ID_COPY: i32 = 5032; // wxID_COPY
const ID_SELECTALL: i32 = 5031; // wxID_SELECTALL
type Spot = (usize, usize); // (message, byte offset in its flat text)

/// Georgia lacks these too (the paid run's "Dark?water", "seventy?eight" were U+2011): plain twins, zero-width ones go.
/// Twin: python chat.GLYPH.
fn glyph(c: char) -> Option<char> {
    match c {
        '\u{2010}' | '\u{2011}' | '\u{2012}' => Some('-'),
        '\u{2002}'..='\u{200a}' | '\u{202f}' => Some(' '),
        '\u{200b}' | '\u{2060}' | '\u{feff}' => None,
        '\u{02bc}' => Some('\u{2019}'),
        c => Some(c),
    }
}

/// The runs with glyph() applied (every story-pane text comes through add / set / insert). Twin: python chat.plain.
pub fn plain(runs: Vec<Run>) -> Vec<Run> { runs.into_iter().map(|(t, k, b, i, u)| (t.chars().filter_map(glyph).collect(), k, b, i, u)).collect() }

/// Drawn in SYM_FACE: arrows, number forms, technical, shapes, misc symbols, dingbats, emoji. Twin: python chat.sym.
fn sym(c: char) -> bool {
    matches!(c as u32, 0x2150..=0x21FF | 0x2300..=0x23FF | 0x25A0..=0x27BF | 0x2B00..=0x2BFF | 0x1F000..)
}

/// t cut where it changes face: [(in SYM_FACE, part)].
fn segments(t: &str) -> Vec<(bool, String)> {
    let mut out: Vec<(bool, String)> = vec![];
    for c in t.chars() {
        match out.last_mut() {
            Some(l) if l.0 == sym(c) => l.1.push(c),
            _ => out.push((sym(c), c.to_string())),
        }
    }
    out
}

/// A bubble's widest, in % of the window.
fn wide(who: &str) -> i32 { if who == "you" { 70 } else { 82 } }

/// (x, text, colour key, bold, italic, underline)
pub type Piece = (i32, String, &'static str, bool, bool, bool);
type Lines = Vec<Vec<Piece>>;

/// python TOKEN `\S+\s*|\s+`: a word + its spaces, or a run of spaces.
fn tokens(s: &str) -> Vec<&str> {
    let (mut out, b) = (vec![], s.char_indices().collect::<Vec<_>>());
    let mut k = 0;
    while k < b.len() {
        let start = b[k].0;
        if !b[k].1.is_whitespace() { while k < b.len() && !b[k].1.is_whitespace() { k += 1; } }
        while k < b.len() && b[k].1.is_whitespace() { k += 1; }
        out.push(&s[start..b.get(k).map_or(s.len(), |c| c.0)]);
    }
    out
}

/// runs -> (lines of pieces, the widest line). measure(text, b, i, u) -> px. Trailing blank lines go; a word wider than
/// the bubble is cut by characters. Twin: python chat.wrap.
pub fn wrap(runs: &[Run], maxw: i32, measure: &mut dyn FnMut(&str, bool, bool, bool) -> i32) -> (Lines, i32) {
    let (mut lines, mut line, mut x): (Lines, Vec<Piece>, i32) = (vec![], vec![], 0);
    for (text, key, b, i, u) in runs {
        let (b, i, u) = (*b, *i, *u);
        for (n, part) in text.split('\n').enumerate() {
            if n > 0 { lines.push(std::mem::take(&mut line)); x = 0; }
            for tok in tokens(part) {
                let mut tok = tok.to_string();
                if x > 0 && x + measure(tok.trim_end(), b, i, u) > maxw {
                    lines.push(std::mem::take(&mut line));
                    x = 0;
                    if tok.trim().is_empty() { continue; }
                }
                while measure(tok.trim_end(), b, i, u) > maxw - x && tok.trim_end().chars().count() > 1 {
                    let cs: Vec<char> = tok.chars().collect();
                    let mut k = 1;
                    while k < cs.len() && measure(&cs[..k + 1].iter().collect::<String>(), b, i, u) <= maxw - x { k += 1; }
                    line.push((x, cs[..k].iter().collect(), key, b, i, u));
                    lines.push(std::mem::take(&mut line));
                    x = 0;
                    tok = cs[k..].iter().collect();
                }
                let w = measure(&tok, b, i, u);
                line.push((x, tok, key, b, i, u));
                x += w;
            }
        }
    }
    lines.push(line);
    while lines.last().is_some_and(|l| l.iter().all(|p| p.1.trim().is_empty())) { lines.pop(); }
    let widest = lines.iter().filter_map(|l| l.last()).map(|p| p.0 + measure(p.1.trim_end(), p.3, p.4, p.5)).max().unwrap_or(0);
    (lines, widest)
}

/// Each wrapped piece's start (byte) in the message's flat text (wrap keeps every char but the newlines and the spaces
/// at a wrap point, so a forward find lands on it). Twin: python chat.offsets (chars).
pub fn offsets(flat: &str, lines: &Lines) -> Vec<Vec<usize>> {
    let mut cur = 0;
    lines.iter().map(|l| l.iter().map(|p| {
        let at = flat.get(cur..).and_then(|s| s.find(p.1.as_str())).map_or(cur, |i| cur + i);
        cur = (at + p.1.len()).min(flat.len());
        at
    }).collect()).collect()
}

/// The flat-text offset at rx px into a wrapped line (before the char rx falls in); past the end -> the line's last
/// char's end; an empty line -> `end` (where the previous line stopped). Twin: python chat.pick.
pub fn pick(line: &[Piece], offs: &[usize], rx: i32, end: usize, measure: &mut dyn FnMut(&str, bool, bool, bool) -> i32) -> usize {
    for (p, &o) in line.iter().zip(offs) {
        if rx < p.0 + measure(&p.1, p.3, p.4, p.5) {
            let mut j = 0;
            for (bi, c) in p.1.char_indices() {
                let nb = bi + c.len_utf8();
                if p.0 + measure(&p.1[..nb], p.3, p.4, p.5) > rx { break; }
                j = nb;
            }
            return o + j;
        }
    }
    line.last().zip(offs.last()).map_or(end, |(p, &o)| o + p.1.len())
}

/// Bubble boxes for the window width cw: [(x, y, w, h)], the total height. wrapped(k, maxw) -> (line count, widest,
/// line height) of message k. Twin: python chat.place.
pub fn place(whos: &[&str], cw: i32, wrapped: &mut dyn FnMut(usize, i32) -> (usize, i32, i32)) -> (Vec<(i32, i32, i32, i32)>, i32) {
    let (mut out, mut y) = (vec![], GAP);
    for (k, who) in whos.iter().enumerate() {
        let (n, w, lh) = wrapped(k, (cw * wide(who) / 100 - 2 * PAD).max(40));
        let (bw, bh) = (w + 2 * PAD, n.max(1) as i32 * lh + 2 * PAD);
        out.push((if *who == "you" { cw - SIDE - bw } else { SIDE }, y, bw, bh));
        y += bh + GAP;
    }
    (out, y)
}

pub struct Chat {
    pub win: ScrolledWindow,
    msgs: RefCell<Vec<(&'static str, Vec<Run>)>>,
    /// message index -> (maxw, lines, widest): re-wrapped only when it changes
    memo: RefCell<HashMap<usize, (i32, Lines, i32)>>,
    boxes: RefCell<Vec<(i32, i32, i32, i32)>>,
    height: Cell<i32>,
    fonts: RefCell<HashMap<(bool, bool, bool, bool), Font>>,
    sizes: RefCell<HashMap<(String, bool, bool), i32>>,
    face: String,
    size: i32,
    colours: HashMap<String, Colour>,
    sel: Cell<Option<(Spot, Spot)>>, // anchor, caret
    drag: Cell<bool>,
}

impl Chat {
    pub fn new(parent: &impl WxWidget, skin: &Skin) -> std::rc::Rc<Chat> {
        let win = ScrolledWindow::builder(parent).with_style(ScrolledWindowStyle::VScroll).build();
        win.set_background_style(BackgroundStyle::Paint);
        win.set_scroll_rate(0, STEP);
        let mut colours = HashMap::new();
        for group in ["story", "chat"] {
            for (k, v) in skin.0[group].as_object().into_iter().flatten() {
                if let Some(v) = v.as_str() { colours.insert(k.clone(), skin.colour(v)); }
            }
        }
        let c = std::rc::Rc::new(Chat { win: win.clone(), msgs: RefCell::default(), memo: RefCell::default(), boxes: RefCell::default(),
            height: Cell::new(0), fonts: RefCell::default(), sizes: RefCell::default(), face: skin.get("story", "face"),
            size: skin.0["story"]["size"].as_i64().unwrap_or(11) as i32, colours, sel: Cell::new(None), drag: Cell::new(false) });
        { let c = c.clone(); win.on_paint(move |_| c.paint()); }
        { let c = c.clone(); win.on_mouse_left_down(move |e| if let WindowEventData::MouseButton(m) = &e { if let Some(p) = m.get_position() { c.on_down(p) } }); }
        { let c = c.clone(); win.on_mouse_motion(move |e| if let WindowEventData::MouseMotion(m) = &e { if let Some(p) = m.get_position() { c.on_motion(p) } }); }
        { let c = c.clone(); win.on_mouse_left_up(move |_| { c.drag.set(false); if c.win.has_capture() { c.win.release_mouse(); } }); }
        { let c = c.clone(); win.on_mouse_right_up(move |_| c.on_menu()); }
        { let c = c.clone(); win.on_key_down(move |e| if let WindowEventData::Keyboard(k) = &e {
            match (k.control_down(), k.get_key_code().unwrap_or(0)) {
                (true, 67) => c.copy(),       // ctrl+c
                (true, 65) => c.select_all(), // ctrl+a
                _ => e.skip(true),
            }
        }); }
        { let c = c.clone(); win.on_menu_selected(move |e| match e.get_id() { ID_COPY => c.copy(), ID_SELECTALL => c.select_all(), _ => {} }); }
        { let c = c.clone(); win.on_size(move |e| { c.relayout(c.at_bottom()); e.skip(true); }); }
        c
    }

    // -------------------------------------------------------------- the messages (the story pane's API)
    pub fn clear(&self) { self.msgs.borrow_mut().clear(); self.memo.borrow_mut().clear(); self.sel.set(None); self.relayout(true); }

    pub fn add(&self, who: &'static str, runs: Vec<Run>) -> usize {
        self.msgs.borrow_mut().push((who, plain(runs)));
        self.relayout(true);
        self.msgs.borrow().len() - 1
    }

    pub fn set(&self, k: usize, runs: Vec<Run>) {
        let stick = self.at_bottom();
        self.msgs.borrow_mut()[k].1 = plain(runs);
        self.memo.borrow_mut().remove(&k);
        self.relayout(stick);
    }

    pub fn insert(&self, k: usize, who: &'static str, runs: Vec<Run>) {
        self.msgs.borrow_mut().insert(k, (who, plain(runs)));
        self.memo.borrow_mut().clear();
        self.relayout(true);
    }

    pub fn remove(&self, k: usize) {
        self.msgs.borrow_mut().remove(k);
        self.memo.borrow_mut().clear();
        self.sel.set(None);
        self.relayout(self.at_bottom());
    }

    pub fn empty(&self, k: usize) -> bool { self.msgs.borrow()[k].1.iter().all(|r| r.0.trim().is_empty()) }

    fn text(&self) -> String {
        self.msgs.borrow().iter().map(|(_, runs)| runs.iter().map(|r| r.0.as_str()).collect::<String>()).collect::<Vec<_>>().join("\n\n")
    }

    /// The script's story positions (chars, as python's str indices).
    pub fn last_position(&self) -> i64 { self.text().chars().count() as i64 }

    pub fn get_range(&self, a: i64, b: i64) -> String { self.text().chars().skip(a.max(0) as usize).take((b - a).max(0) as usize).collect() }

    // -------------------------------------------------------------- select + copy
    fn flat(&self, k: usize) -> String { self.msgs.borrow()[k].1.iter().map(|r| r.0.as_str()).collect() }

    /// The selection in order, or None when empty.
    fn span(&self) -> Option<(Spot, Spot)> {
        self.sel.get().filter(|(a, b)| a != b).map(|(a, b)| if a <= b { (a, b) } else { (b, a) })
    }

    fn selected(&self) -> String {
        let Some(((k1, o1), (k2, o2))) = self.span() else { return String::new() };
        (k1..=k2).map(|k| {
            let f = self.flat(k);
            let (lo, hi) = (if k == k1 { o1.min(f.len()) } else { 0 }, if k == k2 { o2.min(f.len()) } else { f.len() });
            f.get(lo..hi.max(lo)).unwrap_or("").to_string()
        }).collect::<Vec<_>>().join("\n\n")
    }

    /// (message, flat-text offset) under a client point.
    fn hit(&self, p: Point) -> Spot {
        let boxes = self.boxes.borrow();
        if boxes.is_empty() { return (0, 0); }
        let (x, y) = (p.x, p.y + self.win.get_view_start().1 * STEP);
        let k = boxes.iter().rposition(|b| b.1 <= y).unwrap_or(0);
        let (bx, by, _, _) = boxes[k];
        drop(boxes);
        let dc = ClientDC::new(&self.win);
        let lh = self.line_h(&dc);
        let flat = self.flat(k);
        if flat.trim().is_empty() { return (k, 0); }
        let memo = self.memo.borrow();
        let Some((_, lines, _)) = memo.get(&k) else { return (k, 0) };
        let offs = offsets(&flat, lines);
        let n = (((y - by - PAD) / lh).max(0) as usize).min(lines.len().saturating_sub(1));
        let end = (0..n).rev().find_map(|j| lines[j].last().zip(offs[j].last()).map(|(p, &o)| o + p.1.len())).unwrap_or(0);
        (k, pick(&lines[n], &offs[n], x - bx - PAD, end, &mut |t, b, i, _u| self.measure(&dc, t, b, i)))
    }

    fn on_down(&self, p: Point) {
        crate::script::focus(&self.win);
        let at = self.hit(p);
        self.sel.set(Some((at, at)));
        self.drag.set(true);
        if !self.win.has_capture() { self.win.capture_mouse(); }
        self.win.refresh(false, None);
    }

    fn on_motion(&self, p: Point) {
        if let (true, Some((a, _))) = (self.drag.get(), self.sel.get()) {
            self.sel.set(Some((a, self.hit(p))));
            self.win.refresh(false, None);
        }
    }

    fn on_menu(&self) {
        let mut m = Menu::builder().append_item(ID_COPY, "Copy\tCtrl+C", "").append_item(ID_SELECTALL, "Select all\tCtrl+A", "").build();
        m.enable_item(ID_COPY, self.span().is_some());
        self.win.popup_menu(&mut m, None);
    }

    fn copy(&self) {
        let t = self.selected();
        let c = Clipboard::get();
        if !t.is_empty() && c.open() {
            c.set_text(&t);
            c.close();
        }
    }

    fn select_all(&self) {
        let n = self.msgs.borrow().len();
        if n > 0 {
            self.sel.set(Some(((0, 0), (n - 1, self.flat(n - 1).len()))));
            self.win.refresh(false, None);
        }
    }

    // -------------------------------------------------------------- layout + paint
    fn font(&self, b: bool, i: bool, u: bool, s: bool) -> Font {
        self.fonts.borrow_mut().entry((b, i, u, s)).or_insert_with(|| {
            Font::builder().with_point_size(self.size).with_family(FontFamily::Roman).with_face_name(if s { SYM_FACE } else { &self.face })
                .with_style(if i { FontStyle::Italic } else { FontStyle::Normal })
                .with_weight(if b { FontWeight::Bold } else { FontWeight::Normal }).with_underline(u).build().unwrap_or_else(Font::new)
        }).clone()
    }

    fn measure(&self, dc: &impl DeviceContext, t: &str, b: bool, i: bool) -> i32 {
        let k = (t.to_string(), b, i);
        if let Some(&w) = self.sizes.borrow().get(&k) { return w; }
        if t.is_empty() { return 0; }
        let w = segments(t).iter().map(|(s, part)| { dc.set_font(&self.font(b, i, false, *s)); dc.get_text_extent(part).0 }).sum();
        let mut s = self.sizes.borrow_mut();
        if s.len() > 20000 { s.clear(); }
        s.insert(k, w);
        w
    }

    fn line_h(&self, dc: &impl DeviceContext) -> i32 {
        dc.set_font(&self.font(false, false, false, false));
        dc.get_text_extent("Ag").1 + 2
    }

    /// (line count, widest, line height) of message k at maxw; an empty one shows WRITING.
    fn wrapped(&self, dc: &impl DeviceContext, k: usize, maxw: i32) -> (usize, i32, i32) {
        let hit = self.memo.borrow().get(&k).filter(|m| m.0 == maxw).map(|m| (m.1.len(), m.2));
        let (n, w) = hit.unwrap_or_else(|| {
            let runs = self.msgs.borrow()[k].1.clone();
            let (mut lines, mut w) = wrap(&runs, maxw, &mut |t, b, i, _u| self.measure(dc, t, b, i));
            if lines.is_empty() {
                lines = vec![vec![(0, WRITING.to_string(), "quote", false, false, false)]];
                w = self.measure(dc, WRITING, false, false);
            }
            let n = lines.len();
            self.memo.borrow_mut().insert(k, (maxw, lines, w));
            (n, w)
        });
        (n, w, self.line_h(dc))
    }

    fn at_bottom(&self) -> bool {
        self.win.get_view_start().1 * STEP + self.win.get_client_size().height >= self.height.get() - STEP
    }

    fn relayout(&self, stick: bool) {
        let c = self.win.get_client_size();
        let dc = ClientDC::new(&self.win);
        let whos: Vec<&str> = self.msgs.borrow().iter().map(|m| m.0).collect();
        let (boxes, h) = place(&whos, c.width, &mut |k, mw| self.wrapped(&dc, k, mw));
        *self.boxes.borrow_mut() = boxes;
        self.height.set(h);
        let units = (h + STEP - 1) / STEP;
        let y = if stick { (units - c.height / STEP).max(0) } else { self.win.get_view_start().1 };
        self.win.set_scrollbars(ScrollBarConfig { pixels_per_unit_x: 0, pixels_per_unit_y: STEP, no_units_x: 0, no_units_y: units,
                                                  x_pos: 0, y_pos: y, no_refresh: true });
        self.win.refresh(false, None);
    }

    fn colour(&self, k: &str) -> Colour { self.colours.get(k).copied().unwrap_or(Colour::new(255, 0, 255, 255)) }

    fn paint(&self) {
        let dc = AutoBufferedPaintDC::new(&self.win);
        dc.set_background(self.colour("bg"));
        dc.clear();
        let (oy, ch) = (self.win.get_view_start().1 * STEP, self.win.get_client_size().height);
        let (boxes, memo, msgs) = (self.boxes.borrow(), self.memo.borrow(), self.msgs.borrow());
        let (sp, hl) = (self.span(), SystemSettings::get_colour(SystemColour::Highlight));
        for (k, &(x, y, w, h)) in boxes.iter().enumerate() {
            if y + h < oy || y > oy + ch { continue; }
            let (Some(who), Some((_, lines, _))) = (msgs.get(k).map(|m| m.0), memo.get(&k)) else { continue };
            dc.set_pen(self.colour(&format!("{who}_border")), 1, PenStyle::Solid);
            dc.set_brush(self.colour(&format!("{who}_bg")), BrushStyle::Solid);
            dc.draw_rounded_rectangle(x, y - oy, w, h, RADIUS);
            let lh = self.line_h(&dc);
            if let Some(((k1, o1), (k2, o2))) = sp.filter(|s| s.0 .0 <= k && k <= s.1 .0) { // highlight under the text
                let flat: String = msgs[k].1.iter().map(|r| r.0.as_str()).collect();
                let (lo, hi) = (if k == k1 { o1 } else { 0 }, if k == k2 { o2 } else { usize::MAX });
                dc.set_pen(hl, 1, PenStyle::Transparent);
                dc.set_brush(hl, BrushStyle::Solid);
                for (n, (line, offs)) in lines.iter().zip(offsets(&flat, lines)).enumerate() {
                    for ((px, text, _, b, i, _), o) in line.iter().zip(offs) {
                        let cut = |v: usize| { let mut c = v.saturating_sub(o).min(text.len()); while !text.is_char_boundary(c) { c -= 1; } c };
                        let (a, z) = (cut(lo), cut(hi));
                        if a < z {
                            let x0 = px + self.measure(&dc, &text[..a], *b, *i);
                            dc.draw_rectangle(x + PAD + x0, y - oy + PAD + n as i32 * lh, px + self.measure(&dc, &text[..z], *b, *i) - x0, lh);
                        }
                    }
                }
            }
            for (n, line) in lines.iter().enumerate() {
                for (px, text, key, b, i, u) in line {
                    dc.set_text_foreground(self.colour(key));
                    let mut px = *px;
                    for (s, part) in segments(text) {
                        dc.set_font(&self.font(*b, *i, *u, s));
                        dc.draw_text(&part, x + PAD + px, y - oy + PAD + n as i32 * lh);
                        px += self.measure(&dc, &part, *b, *i);
                    }
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn r(t: &str, k: &'static str) -> Run { (t.into(), k, false, false, false) }
    #[test]
    fn same_layout_as_python_demo() { // python chat.demo: a fixed 7 px a char measure
        let mut m = |t: &str, _b: bool, _i: bool, _u: bool| 7 * t.chars().count() as i32;
        let (lines, w) = wrap(&[r("Hello there ", "text"), r("\"Who goes?\"", "dialogue"), r(" a voice calls.\n\n", "text")], 100, &mut m);
        let flat: Vec<String> = lines.iter().map(|l| l.iter().map(|p| p.1.as_str()).collect()).collect();
        assert_eq!(flat, ["Hello there ", "\"Who goes?\" a ", "voice calls."]);
        assert_eq!(lines[1][..2], [(0, "\"Who ".into(), "dialogue", false, false, false), (35, "goes?\"".into(), "dialogue", false, false, false)]);
        assert_eq!(w, 91);
        let (lines, w) = wrap(&[r("abcdefghijklmnopqrstuvwxyz", "text")], 70, &mut m);
        let flat: Vec<String> = lines.iter().map(|l| l.iter().map(|p| p.1.as_str()).collect()).collect();
        assert_eq!((flat, w), (vec!["abcdefghij".to_string(), "klmnopqrst".into(), "uvwxyz".into()], 70));
        let (boxes, h) = place(&["you", "gm"], 400, &mut |k, mw| (k + 1, mw / 2, 18));
        assert_eq!((boxes, h), (vec![(400 - SIDE - (260 / 2 + 20), GAP, 150, 38), (SIDE, GAP + 38 + GAP, 174, 56)], 124));
        assert_eq!(plain(vec![r("Dark\u{2011}water, seventy\u{2011}eight\u{202f}km\u{200b}", "text")]), vec![r("Dark-water, seventy-eight km", "text")]);
        let seg: Vec<(bool, String)> = [(false, "ok "), (true, "\u{26a0}"), (false, " "), (true, "\u{2192}"), (false, " x")].iter().map(|(s, p)| (*s, p.to_string())).collect();
        assert_eq!(segments("ok \u{26a0} \u{2192} x"), seg);
        // select: python chat.demo's offsets / pick numbers
        let (lines, _) = wrap(&[r("Hello there ", "text"), r("\"Who goes?\"", "dialogue"), r(" a voice calls.\n\n", "text")], 100, &mut m);
        let offs = offsets("Hello there \"Who goes?\" a voice calls.\n\n", &lines);
        assert_eq!(offs, vec![vec![0, 6], vec![12, 17, 23, 24], vec![26, 32]]);
        let picks: Vec<usize> = [0, 6, 7, 36, 999].iter().map(|&rx| pick(&lines[1], &offs[1], rx, 0, &mut m)).collect();
        assert_eq!(picks, [12, 12, 13, 17, 26]);
        assert_eq!(pick(&[], &[], 5, 26, &mut m), 26);
    }
}
