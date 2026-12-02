//! Mouse pointer hand + the shared click layout (docs/features/mouse-support.md) — twin of
//! python/rpgtui/ui/pointer.py.
//!
//! The hand is a 7x8 px half-block sprite drawn in the cells under the mouse (hot spot = its
//! fingertip, cell 0,0), tinted with the world accent; frame 1 = a button is held / was just
//! clicked. The terminal's own arrow stays on top: no terminal the apps target lets a program hide it.
//!
//! FRAMES, the colours, the overlay rule and the key-bar layout are the same constants / maths in
//! both apps (SIG + the vectors in tests::parity are also checked by `python -m rpgtui.ui.pointer`).
use crate::art::pixel_scene::Px;
use crate::ui::theme::Theme;
use crossterm::event::{self, DisableMouseCapture, EnableMouseCapture, Event, KeyCode, KeyEvent, KeyEventKind, KeyModifiers, MouseButton, MouseEvent, MouseEventKind};
use ratatui::prelude::*;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant};

type Rgb = (u8, u8, u8);

/// . = clear, A = accent, D = shade (accent x 0.55), H = highlight (accent pulled 60% to cream), K = ink outline
pub const FRAMES: [[&str; 8]; 2] = [
    ["HK.....", "AKKKK..", "AHAHAK.", "AAAAADK", "AAAAADK", "AAAADK.", "KDDDDK.", "KHDDHK."],
    ["HK.....", "HKKKK..", "HHAHAK.", "AAAAADK", "AAAAADK", "AAAADK.", "KDDDDK.", "KHDDHK."],
];
pub const W: u16 = 7; // px; the hand covers W cells x H/2 rows
pub const H: u16 = 8;
#[cfg(test)]
pub const SIG: u32 = 0x7B22_AFEC; // fnv1a32 of every row joined with "/" (both frames)
const CREAM: Rgb = (255, 247, 224);
const INK: Rgb = (11, 13, 28);
const FLASH_MS: u64 = 120; // the pressed frame stays this long after a click

/// Play-screen key bar: (key, label, action). The short form is used when the full one is wider than
/// the terminal; below that `enter send` goes too (60 cols = the smallest screen the apps draw).
pub type BarItem = (&'static str, &'static str, &'static str);
pub const BAR_FULL: &[BarItem] = &[("enter", "send", "send"), ("pgup", "", "pgup"), ("pgdn", "scroll", "pgdn"), ("f2", "stage", "stage"),
    ("m", "scene", "scene_view"), ("i", "bag", "inventory"), ("k", "skills", "skills"), ("j", "journal", "journal"),
    ("w", "why", "why"), ("ctrl+s", "settings", "settings"), ("ctrl+c", "back to title", "quit")];
/// phase6-ui-audit.md: the old full bar (no i / k / j / w), for 100..142 columns
pub const BAR_MID: &[BarItem] = &[("enter", "send", "send"), ("pgup", "", "pgup"), ("pgdn", "scroll", "pgdn"), ("f2", "stage", "stage"),
    ("m", "scene", "scene_view"), ("ctrl+s", "settings", "settings"), ("ctrl+c", "back to title", "quit")];
pub const BAR_SHORT: &[BarItem] = &[("enter", "send", "send"), ("pg↑", "", "pgup"), ("pg↓", "scroll", "pgdn"), ("f2", "stage", "stage"),
    ("^s", "settings", "settings"), ("^c", "title", "quit")];
pub const TITLE_KEYS: [(&str, &str); 4] = [("◂ ▸", "world"), ("↑↓", "chapter"), ("⏎", "open"), ("c", "credits")];
pub const LOOK_SELF: &str = "look at myself";
pub const LOOK_AROUND: &str = "look around";
/// The one Settings choice behind the two config keys (mouse, mouse_sprite).
pub const MOUSE_CHOICES: [(&str, &str); 3] = [("hand", "On, with the pointer hand"), ("plain", "On, no pointer hand"), ("off", "Off (keyboard only)")];

static MOUSE: AtomicBool = AtomicBool::new(true);
static SPRITE: AtomicBool = AtomicBool::new(true);
static CAPTURED: AtomicBool = AtomicBool::new(false);

/// Take the two config values (`on` | `off`). Call `capture()` after it once the UI owns the terminal.
pub fn setup(mouse: &str, sprite: &str) {
    MOUSE.store(mouse != "off", Ordering::Relaxed);
    SPRITE.store(sprite != "off", Ordering::Relaxed);
}
pub fn mouse_setting(mouse: &str, sprite: &str) -> usize { if mouse == "off" { 2 } else if sprite == "off" { 1 } else { 0 } }
/// Settings choice i -> (mouse, mouse_sprite)
pub fn mouse_values(i: usize) -> (&'static str, &'static str) { (if i == 2 { "off" } else { "on" }, if i == 0 { "on" } else { "off" }) }

/// Ask the terminal for mouse + focus reports (or stop asking). Safe to call again.
/// Windows: the console always reports focus (and crossterm would write the xterm request as text into
/// Windows Terminal), so the focus request is for the other systems only.
pub fn capture(on: bool) -> std::io::Result<()> {
    let mut out = std::io::stdout();
    let on = on && MOUSE.load(Ordering::Relaxed);
    // only undo what was done: on Windows, crossterm's "disable" fails when capture was never enabled
    if CAPTURED.swap(on, Ordering::Relaxed) == on { return Ok(()); }
    #[cfg(not(windows))]
    if on { crossterm::execute!(out, crossterm::event::EnableFocusChange)? } else { crossterm::execute!(out, crossterm::event::DisableFocusChange)? }
    if on { crossterm::execute!(out, EnableMouseCapture) } else { crossterm::execute!(out, DisableMouseCapture) }
}

#[cfg(test)]
thread_local! {
    // tests only (src/headless.rs): a step script that stands in for the keyboard, so the real title loop runs headless
    pub static FEED: std::cell::RefCell<Option<Box<dyn FnMut(Duration) -> Vec<Event>>>> = std::cell::RefCell::new(None);
}

/// Wait up to `timeout` for input, then take everything that is already waiting. A run of mouse
/// moves collapses into its last one, and nothing but moves waits MOVE_MS for more of them: a fast
/// mouse costs one frame per MOVE_MS (60 a second), not one frame per report.
pub fn read_events(timeout: Duration) -> std::io::Result<Vec<Event>> {
    const MOVE_MS: u64 = 16;
    #[cfg(test)]
    if let Some(v) = FEED.with(|f| f.borrow_mut().as_mut().map(|g| g(timeout))) { return Ok(v); }
    let mut out: Vec<Event> = Vec::new();
    if !event::poll(timeout)? { return Ok(out); }
    let t0 = Instant::now();
    let mv = |e: &Event| matches!(e, Event::Mouse(m) if matches!(m.kind, MouseEventKind::Moved | MouseEventKind::Drag(_)));
    loop {
        let ev = event::read()?;
        if mv(&ev) && out.last().is_some_and(mv) { out.pop(); }
        out.push(ev);
        let more = if out.iter().all(mv) { Duration::from_millis(MOVE_MS).saturating_sub(t0.elapsed()) } else { Duration::ZERO };
        if out.len() >= 64 || !event::poll(more)? { return Ok(out); }
    }
}

pub fn key(code: KeyCode) -> KeyEvent { KeyEvent::new_with_kind(code, KeyModifiers::NONE, KeyEventKind::Press) }
pub fn ctrl(c: char) -> KeyEvent { KeyEvent::new_with_kind(KeyCode::Char(c), KeyModifiers::CONTROL, KeyEventKind::Press) }

/// What a mouse report means to a screen: a finished left click, or one wheel notch (-1 up, +1 down).
pub enum Act { Click(u16, u16), Wheel(u16, u16, i32) }
pub fn act(m: &MouseEvent) -> Option<Act> {
    match m.kind {
        MouseEventKind::Up(MouseButton::Left) => Some(Act::Click(m.column, m.row)),
        MouseEventKind::ScrollUp => Some(Act::Wheel(m.column, m.row, -1)),
        MouseEventKind::ScrollDown => Some(Act::Wheel(m.column, m.row, 1)),
        _ => None,
    }
}
pub fn inside(r: Rect, x: u16, y: u16) -> bool { r.contains(Position::new(x, y)) }

/// Where the hand is and whether it shows: hidden until the mouse moves, while typing, and when the
/// terminal loses focus.
#[derive(Clone, Copy, Default)]
pub struct Pointer {
    pub x: u16,
    pub y: u16,
    shown: bool,
    down: bool,
    pub(crate) flash: Option<Instant>,
}
impl Pointer {
    pub fn event(&mut self, ev: &Event) {
        match ev {
            Event::Mouse(m) => {
                (self.x, self.y, self.shown) = (m.column, m.row, true);
                match m.kind {
                    MouseEventKind::Down(_) => self.down = true,
                    MouseEventKind::Up(_) => { self.down = false; self.flash = Some(Instant::now()); }
                    _ => {}
                }
            }
            Event::Key(k) if k.kind == KeyEventKind::Press => (self.shown, self.down) = (false, false),
            Event::FocusLost => (self.shown, self.down) = (false, false),
            _ => {}
        }
    }
    pub fn visible(&self) -> bool { self.shown && SPRITE.load(Ordering::Relaxed) }
    /// The cell under the mouse while it is shown (with or without the hand sprite): hover tooltips.
    pub fn hover(&self) -> Option<(u16, u16)> { self.shown.then_some((self.x, self.y)) }
    pub fn frame(&self) -> usize { (self.down || self.flash.is_some_and(|t| t.elapsed() < Duration::from_millis(FLASH_MS))) as usize }
    /// The hand's cells inside `area`, relative to its top-left (the holes of an HD image).
    pub fn cells(&self, area: Rect) -> Vec<(u16, u16)> {
        if !self.visible() { return vec![]; }
        cells(self.frame()).into_iter().map(|(dx, dy)| (self.x + dx, self.y + dy)).filter(|&(x, y)| inside(area, x, y)).map(|(x, y)| (x - area.x, y - area.y)).collect()
    }
    /// Draw the hand over whatever the frame holds (call last).
    pub fn draw(&self, buf: &mut Buffer, t: &Theme) {
        if !self.visible() { return; }
        let rgb = |c: Color, d: Color| match (c, d) { (Color::Rgb(r, g, b), _) | (_, Color::Rgb(r, g, b)) => (r, g, b), _ => (0, 0, 0) };
        let (f, pal) = (FRAMES[self.frame()], palette(rgb(t.accent, t.accent)));
        let px = |row: u16, col: u16| pal.iter().find(|(k, _)| *k == f[row as usize].as_bytes()[col as usize]).map(|(_, c)| *c);
        for cy in 0..H / 2 {
            for cx in 0..W {
                let (x, y) = (self.x + cx, self.y + cy);
                if !inside(buf.area, x, y) { continue; }
                let (top, bot) = (px(2 * cy, cx), px(2 * cy + 1, cx));
                if top.is_none() && bot.is_none() { continue; }
                let c = &mut buf[(x, y)];
                let (fg, bg) = { let (_, fg, bg) = over(c.symbol(), rgb(c.fg, t.text), rgb(c.bg, t.bg), top, bot); (fg, bg) };
                c.reset();
                c.set_symbol("▀").set_fg(Color::Rgb(fg.0, fg.1, fg.2)).set_bg(Color::Rgb(bg.0, bg.1, bg.2));
            }
        }
    }
}

pub fn palette(accent: Rgb) -> [(u8, Rgb); 4] {
    let d = |c: u8| (c as u32 * 55 / 100) as u8;
    let h = |c: u8, t: u8| ((c as u32 * 4 + t as u32 * 6) / 10) as u8;
    [(b'A', accent), (b'D', (d(accent.0), d(accent.1), d(accent.2))), (b'H', (h(accent.0, CREAM.0), h(accent.1, CREAM.1), h(accent.2, CREAM.2))), (b'K', INK)]
}

/// Cells (dx, dy from the hot spot) that hold at least one hand pixel.
pub fn cells(frame: usize) -> Vec<(u16, u16)> {
    let f = FRAMES[frame];
    let clear = |row: u16, x: u16| f[row as usize].as_bytes()[x as usize] == b'.';
    (0..H / 2).flat_map(|y| (0..W).map(move |x| (x, y))).filter(|&(x, y)| !clear(2 * y, x) || !clear(2 * y + 1, x)).collect()
}

/// One cell under the hand -> (symbol, fg, bg). top / bot = the hand's two pixels (None = clear): a
/// clear half keeps what that half of the cell showed (a half-block's own colour, else the cell bg).
pub fn over<'a>(sym: &'a str, fg: Rgb, bg: Rgb, top: Option<Rgb>, bot: Option<Rgb>) -> (&'a str, Rgb, Rgb) {
    if top.is_none() && bot.is_none() { return (sym, fg, bg); }
    let (ut, ub) = match sym { "▀" => (fg, bg), "▄" => (bg, fg), "█" => (fg, fg), _ => (bg, bg) };
    ("▀", top.unwrap_or(ut), bot.unwrap_or(ub))
}

// ---- key bars
/// [x0, x1) of each ` key ` badge + ` label`; 2 blank cells after a label, 1 after a bare badge.
pub fn bar_spans(items: &[(&str, &str)]) -> Vec<(u16, u16)> {
    let mut x = 0u16;
    items.iter().map(|(k, label)| {
        let n = k.chars().count() as u16 + 2 + if label.is_empty() { 0 } else { label.chars().count() as u16 + 1 };
        let s = (x, x + n);
        x += n + if label.is_empty() { 1 } else { 2 };
        s
    }).collect()
}
#[cfg(test)]
pub fn bar_hit(items: &[(&str, &str)], x: u16) -> Option<usize> { bar_spans(items).iter().position(|&(a, b)| a <= x && x < b) }
pub fn pairs(items: &[BarItem]) -> Vec<(&'static str, &'static str)> { items.iter().map(|i| (i.0, i.1)).collect() }
pub fn play_bar(w: u16) -> &'static [BarItem] {
    for items in [BAR_FULL, BAR_MID, BAR_SHORT] {
        if bar_spans(&pairs(items)).last().unwrap().1 <= w { return items; }
    }
    &BAR_SHORT[1..]
}
/// The key a play-bar action stands for.
pub fn action_key(action: &str) -> KeyEvent {
    match action { "pgup" => key(KeyCode::PageUp), "pgdn" => key(KeyCode::PageDown), "stage" => key(KeyCode::F(2)), "scene_view" => key(KeyCode::Char('m')), "inventory" => key(KeyCode::Char('i')), "skills" => key(KeyCode::Char('k')), "journal" => key(KeyCode::Char('j')), "why" => key(KeyCode::Char('w')), "settings" => ctrl('s'), "quit" => ctrl('c'), _ => key(KeyCode::Enter) }
}

/// Title key row ` ◂ ▸ world · ↑↓ chapter · ⏎ open` -> the key a click on cell x stands for.
pub fn title_keys_hit(x: u16) -> Option<KeyCode> {
    let mut at = 1u16;
    for ((k, label), (first, rest)) in TITLE_KEYS.iter().zip([(KeyCode::Left, KeyCode::Right), (KeyCode::Up, KeyCode::Down), (KeyCode::Enter, KeyCode::Enter), (KeyCode::Char('c'), KeyCode::Char('c'))]) {
        let end = at + k.chars().count() as u16 + 1 + label.chars().count() as u16;
        if at <= x && x < end { return Some(if x == at { first } else { rest }); }
        at = end + 3;
    }
    None
}

/// HD (Sixel) image under the hand: clear the art px of every (cx, cy) cell so the hand's cells show.
pub fn punch(grid: &mut [Vec<Px>], xb: &[usize], yb: &[usize], cell: (u16, u16), holes: &[(u16, u16)]) {
    let (cw, ch) = (cell.0 as usize, cell.1 as usize);
    let lo = |b: &[usize], v: usize| b.partition_point(|&e| e <= v).saturating_sub(1); // bisect_right - 1
    let hi = |b: &[usize], v: usize| b.partition_point(|&e| e < v);                    // bisect_left
    for &(cx, cy) in holes {
        let (cx, cy) = (cx as usize, cy as usize);
        let (x0, x1) = (lo(xb, cx * cw), hi(xb, (cx + 1) * cw));
        let (y0, y1) = (lo(yb, cy * ch), hi(yb, (cy + 1) * ch).min(grid.len()));
        for row in &mut grid[y0.min(y1)..y1] {
            let x1 = x1.min(row.len());
            for p in &mut row[x0.min(x1)..x1] { *p = None; }
        }
    }
}

#[cfg(test)]
pub mod tests {
    use super::*;
    use crate::ui::hud::fnv1a32;

    pub fn click(x: u16, y: u16) -> MouseEvent { MouseEvent { kind: MouseEventKind::Up(MouseButton::Left), column: x, row: y, modifiers: KeyModifiers::NONE } }
    pub fn wheel(x: u16, y: u16, down: bool) -> MouseEvent { MouseEvent { kind: if down { MouseEventKind::ScrollDown } else { MouseEventKind::ScrollUp }, column: x, row: y, modifiers: KeyModifiers::NONE } }
    pub trait IntoMouse { fn into_mouse(self) -> MouseEvent; }
    impl IntoMouse for Event {
        fn into_mouse(self) -> MouseEvent { match self { Event::Mouse(m) => m, _ => panic!("not a mouse event") } }
    }
    pub fn moved(x: u16, y: u16) -> Event { Event::Mouse(MouseEvent { kind: MouseEventKind::Moved, column: x, row: y, modifiers: KeyModifiers::NONE }) }

    /// The same checks as python/rpgtui/ui/pointer.py demo(): keep the two lists identical.
    #[test]
    fn parity() {
        assert!(FRAMES.iter().all(|f| f.iter().all(|r| r.len() == W as usize)));
        assert_eq!(fnv1a32(&FRAMES.iter().flatten().copied().collect::<Vec<_>>().join("/")), SIG);
        assert_eq!((cells(0)[..3].to_vec(), cells(0).len(), cells(1).len()), (vec![(0, 0), (1, 0), (2, 0)], 25, 25));
        assert_eq!(palette((255, 179, 71)), [(b'A', (255, 179, 71)), (b'D', (140, 98, 39)), (b'H', (255, 219, 162)), (b'K', INK)]);
        let (a, b, c) = ((1, 1, 1), (2, 2, 2), (9, 9, 9));
        assert_eq!(over("x", a, b, None, None), ("x", a, b));
        assert_eq!((over("x", a, b, Some(c), None), over("▀", a, b, None, Some(c))), (("▀", c, b), ("▀", a, c)));
        assert_eq!((over("▄", a, b, Some(c), None), over("█", a, b, None, Some(c))), (("▀", c, a), ("▀", a, c)));
        let spans = |w: u16| bar_spans(&pairs(play_bar(w)));
        assert_eq!(spans(120), vec![(0, 12), (14, 20), (21, 34), (36, 46), (48, 57), (59, 76), (78, 100)]);
        assert_eq!(spans(80), vec![(0, 12), (14, 19), (20, 32), (34, 44), (46, 59), (61, 71)]);
        assert_eq!(spans(60), vec![(0, 5), (6, 18), (20, 30), (32, 45), (47, 57)]);
        let hit = |w: u16, x: u16| bar_hit(&pairs(play_bar(w)), x).map(|i| play_bar(w)[i].2);
        assert_eq!([hit(120, 0), hit(120, 36), hit(120, 86), hit(80, 47), hit(80, 68), hit(60, 1)].map(Option::unwrap), ["send", "stage", "quit", "settings", "quit", "pgup"]);
        assert_eq!((hit(120, 12), hit(80, 79)), (None, None));
        assert_eq!((play_bar(143).len(), play_bar(142).len(), spans(143).last().unwrap().1), (11, 7, 143));
        assert_eq!([59, 68, 80, 93].map(|x| hit(160, x).unwrap()), ["inventory", "skills", "journal", "why"]);
        use KeyCode::{Down, Enter, Left, Right, Up};
        assert_eq!([0, 1, 3, 9, 10, 13, 14, 22, 26, 31, 32].map(title_keys_hit),
            [None, Some(Left), Some(Right), Some(Right), None, Some(Up), Some(Down), Some(Down), Some(Enter), Some(Enter), None]);
        let mut g = vec![vec![Some((1u8, 1u8, 1u8)); 8]; 4];
        punch(&mut g, &[0, 10, 20, 30, 40, 50, 60, 70, 80], &[0, 10, 20, 30, 40], (10, 20), &[(1, 0), (7, 1)]);
        let holes: Vec<Vec<bool>> = g.iter().map(|r| r.iter().map(|p| p.is_none()).collect()).collect();
        let row = |i: usize| (0..8).map(|x| x == i).collect::<Vec<bool>>();
        assert_eq!(holes, vec![row(1), row(1), row(7), row(7)]);
        for i in 0..3 { let (m, s) = mouse_values(i); assert_eq!(mouse_setting(m, s), i); }
    }

    #[test]
    fn hand_follows_hides_and_draws_over_cells() {
        let t = Theme::new((255, 179, 71));
        let mut p = Pointer::default();
        let mut buf = Buffer::empty(Rect::new(0, 0, 20, 8));
        for c in buf.content.iter_mut() { c.set_symbol("x").set_fg(Color::Rgb(1, 1, 1)).set_bg(Color::Rgb(2, 2, 2)); }
        buf[(10, 3)].set_symbol("▀").set_fg(Color::Rgb(7, 7, 7)); // a half-block under the hand's right edge
        let clean = buf.clone();
        p.draw(&mut buf, &t);
        assert_eq!(buf, clean, "hidden until the mouse moves");
        p.event(&moved(4, 2));
        assert!(p.visible() && p.frame() == 0 && p.cells(Rect::new(4, 2, 2, 1)) == vec![(0, 0), (1, 0)]);
        p.draw(&mut buf, &t);
        let acc = Color::Rgb(255, 179, 71);
        // fingertip cell: highlight over accent; its neighbour: the ink outline, both halves
        assert_eq!((buf[(4, 2)].symbol(), buf[(4, 2)].fg, buf[(4, 2)].bg), ("▀", Color::Rgb(255, 219, 162), acc));
        assert_eq!((buf[(5, 2)].fg, buf[(5, 2)].bg), (Color::Rgb(11, 13, 28), Color::Rgb(11, 13, 28)));
        assert_eq!(buf[(10, 2)], clean[(10, 2)], "clear cells keep the text under them");
        // row 3, x+6: the top px is clear over a half-block -> keeps its top colour; bottom px = K
        assert_eq!((buf[(10, 3)].symbol(), buf[(10, 3)].fg, buf[(10, 3)].bg), ("▀", Color::Rgb(7, 7, 7), Color::Rgb(11, 13, 28)));
        assert_eq!(buf.content.iter().zip(&clean.content).filter(|(a, b)| a != b).count(), 25);
        // press -> frame 1; release -> stays pressed for the flash; a key hides; focus lost hides
        p.event(&Event::Mouse(MouseEvent { kind: MouseEventKind::Down(MouseButton::Left), column: 4, row: 2, modifiers: KeyModifiers::NONE }));
        assert_eq!(p.frame(), 1);
        p.event(&Event::Mouse(click(4, 2)));
        assert_eq!(p.frame(), 1);
        p.flash = Some(Instant::now() - Duration::from_millis(500));
        assert_eq!(p.frame(), 0);
        p.event(&Event::Key(key(KeyCode::Char('a'))));
        assert!(!p.visible() && p.cells(buf.area).is_empty());
        p.event(&moved(19, 7)); // bottom-right corner: clipped, no panic
        p.draw(&mut buf, &t);
        p.event(&Event::FocusLost);
        assert!(!p.visible());
    }
}
