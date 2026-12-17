//! The TUI's own screens inside the GUI: the Rust app's ratatui screens (charview INVENTORY / SKILL TREE + GRIMOIRE,
//! lookui LOOK / WARDROBE / MERCHANT, whyview WHY / JOURNAL / the wave-3 panels, the CREDITS) drawn on a TestBackend, read back as cells and painted by cells.rs. No logic is forked:
//! the screen, its data and its writes are the engine's. Twin of gui/python/lorebound_gui/tuihost.py (Textual).
use crate::cells::{Cell, Rgb};
use crossterm::event::{KeyCode, KeyEvent, KeyModifiers};
use lorebound_core::art::{lookui, lpc_look};
use lorebound_core::ui::charview::{self, Kind};
use lorebound_core::ui::theme::Theme;
use lorebound_core::ui::{screens, whyview};
use ratatui::backend::TestBackend;
use ratatui::style::{Color, Modifier};
use ratatui::Terminal;
use std::path::PathBuf;
use std::time::{Duration, Instant};
use wxdragon::keycode::*;

pub enum Scr { View(charview::View), Look(lookui::Screen), Why(whyview::View), Credits(screens::Credits) }

/// What the hosted screen asks of the window: Act = a tavern-table step, Cmd = the shop's /buy /haggle /sell.
pub enum Out { None, Line(String), Note(String), Close, Import(String, String), Saved, Act(String), Cmd(String) }

pub struct Host { pub stack: Vec<Scr>, term: Terminal<TestBackend>, th: Theme, t0: Instant, pub dir: PathBuf }

/// rich's default terminal theme (python Textual resolves named colours through it).
fn named(c: Color) -> Option<Rgb> {
    Some(match c {
        Color::Rgb(r, g, b) => (r, g, b),
        Color::Black => (0, 0, 0), Color::Red => (128, 0, 0), Color::Green => (0, 128, 0), Color::Yellow => (128, 128, 0),
        Color::Blue => (0, 0, 128), Color::Magenta => (128, 0, 128), Color::Cyan => (0, 128, 128), Color::Gray => (192, 192, 192),
        Color::DarkGray => (128, 128, 128), Color::LightRed => (255, 0, 0), Color::LightGreen => (0, 255, 0),
        Color::LightYellow => (255, 255, 0), Color::LightBlue => (0, 0, 255), Color::LightMagenta => (255, 0, 255),
        Color::LightCyan => (0, 255, 255), Color::White => (255, 255, 255),
        _ => return None,
    })
}

/// A wx key -> a crossterm key (python key_name: the Textual names), None = not ours.
pub fn key(code: i32, uni: i32, shift: bool, ctrl: bool) -> Option<KeyEvent> {
    let k = |c: KeyCode| Some(KeyEvent::new(c, KeyModifiers::NONE));
    match code {
        WXK_LEFT => k(KeyCode::Left), WXK_RIGHT => k(KeyCode::Right), WXK_UP => k(KeyCode::Up), WXK_DOWN => k(KeyCode::Down),
        WXK_RETURN | WXK_NUMPAD_ENTER => k(KeyCode::Enter), WXK_ESCAPE => k(KeyCode::Esc),
        WXK_TAB => if shift { Some(KeyEvent::new(KeyCode::BackTab, KeyModifiers::SHIFT)) } else { k(KeyCode::Tab) },
        WXK_BACK => k(KeyCode::Backspace), WXK_DELETE => k(KeyCode::Delete), WXK_HOME => k(KeyCode::Home), WXK_END => k(KeyCode::End),
        WXK_PAGEUP => k(KeyCode::PageUp), WXK_PAGEDOWN => k(KeyCode::PageDown), WXK_SPACE => k(KeyCode::Char(' ')),
        _ if ctrl && (65..=90).contains(&code) => Some(KeyEvent::new(KeyCode::Char((code as u8 as char).to_ascii_lowercase()), KeyModifiers::CONTROL)),
        _ if uni >= 32 => char::from_u32(uni as u32).map(|c| KeyEvent::new(KeyCode::Char(if shift { c } else { c.to_ascii_lowercase() }), KeyModifiers::NONE)),
        _ => None,
    }
}

impl Host {
    pub fn new(scr: Scr, dir: PathBuf, accent: Rgb, cols: u16, rows: u16) -> Host {
        Host { stack: vec![scr], term: Terminal::new(TestBackend::new(cols, rows)).expect("test backend"), th: Theme::new(accent), t0: Instant::now(), dir }
    }

    pub fn resize(&mut self, cols: u16, rows: u16) {
        let a = self.term.backend().buffer().area;
        if (a.width, a.height) != (cols, rows) { self.term.backend_mut().resize(cols, rows); let _ = self.term.resize(ratatui::layout::Rect::new(0, 0, cols, rows)); }
    }

    /// The wardrobe on the bag, starting at `item` (main.rs look_screen "t" of the Rust app).
    fn try_on(&mut self, item: &str) -> Out {
        let Some((words, gear, rows, rating)) = lookui::hero_parts(&self.dir) else {
            return Out::Note("⚠ No LPC look for this hero (assets/lpc missing, or no campaign yet).".into());
        };
        let now = lpc_look::dress(&words, &gear, Some(&rows), rating);
        let items = lookui::bag_items(&self.dir);
        self.stack.push(Scr::Look(lookui::Screen::Ward(lookui::WardrobeScreen::new(now, &items, "BAG", Some(item).filter(|s| !s.is_empty()), Some(&rows), rating, gear, None))));
        Out::None
    }

    /// The top screen closed: the one under it shows, or the view is done.
    fn pop(&mut self) -> Out {
        self.stack.pop();
        if self.stack.is_empty() { Out::Close } else { Out::None }
    }

    pub fn press(&mut self, k: KeyEvent) -> Out {
        let Some(top) = self.stack.last_mut() else { return Out::Close };
        match top {
            Scr::View(v) => match v.key(k) {
                charview::Out::None => Out::None,
                charview::Out::Close => self.pop(),
                charview::Out::Notice(n) => Out::Note(n),
                charview::Out::Queue(line) => Out::Line(line),
                charview::Out::Pin => { let (tag, target) = v.pin_ctx(); Out::Import(tag.to_string(), target) }
                charview::Out::TryOn(name) => self.try_on(&name),
            },
            Scr::Look(s) => match s.key(k) {
                lookui::Out::None => Out::None,
                lookui::Out::Cmd(t) => Out::Cmd(t),
                lookui::Out::Error(e) => Out::Note(format!("⚠ {e}")),
                lookui::Out::Close => self.pop(),
                lookui::Out::Saved(_) => { self.stack.pop(); if self.stack.is_empty() { Out::Close } else { Out::Saved } }
            },
            Scr::Why(v) => match v.key(k) {
                whyview::Out::None => Out::None,
                whyview::Out::Act(a) => Out::Act(a),
                whyview::Out::Close => self.pop(),
            },
            Scr::Credits(c) => if c.key(k) { self.pop() } else { Out::None },
        }
    }

    /// After the import dialog saved something: the view shows the new art.
    pub fn art_saved(&mut self) {
        for s in self.stack.iter_mut() { if let Scr::View(v) = s { v.load_art(); } }
    }

    pub fn kind(&self) -> Option<Kind> { self.stack.iter().rev().find_map(|s| if let Scr::View(v) = s { Some(v.kind) } else { None }) }

    /// The screen as rows of cells. hold (--still): every animation clock at this tick (python _hold).
    pub fn cells(&mut self, hold: Option<i64>) -> Vec<Vec<Option<Cell>>> {
        let th = &self.th;
        let ms = |m: i64| self.t0 + Duration::from_millis(m.max(0) as u64);
        let skills = self.kind() == Some(Kind::Skills);
        let nows: Vec<Instant> = match hold {
            None => vec![Instant::now()],
            // the bag: 12 ticks/s from open; the cast window: 8/s from the cast's first draw (t0 + 20 ms)
            Some(k) if skills => vec![ms(20), ms(20 + k * 125 + 20)],
            Some(k) => vec![ms(k * 1000 / 12 + 40)],
        };
        for now in nows {
            let top = self.stack.last_mut();
            let _ = self.term.draw(|f| {   // the top screen only: a pushed screen covers the one under it
                let a = f.area();
                match top {
                    Some(Scr::View(v)) => v.draw(f, a, th, None, "", now),
                    Some(Scr::Look(l)) => l.draw(f, a, th),
                    Some(Scr::Why(v)) => v.draw(f, a, th),   // its draw keeps the scroll inside the text
                    Some(Scr::Credits(c)) => c.draw(f, a, th),
                    None => {}
                }
            });
        }
        buffer_cells(self.term.backend().buffer())
    }
}

/// A ratatui buffer -> rows of cells (python seg_row); an unset colour is white on black.
pub fn buffer_cells(buf: &ratatui::buffer::Buffer) -> Vec<Vec<Option<Cell>>> {
    let (w, h) = (buf.area.width, buf.area.height);
    (0..h).map(|y| {
        let mut row = Vec::with_capacity(w as usize);
        let mut skip = 0;
        for x in 0..w {
            if skip > 0 { skip -= 1; row.push(None); continue; }
            let c = &buf[(x, y)];
            let (mut fg, mut bg) = (named(c.fg).unwrap_or((255, 255, 255)), named(c.bg).unwrap_or((0, 0, 0)));
            if c.modifier.contains(Modifier::REVERSED) { std::mem::swap(&mut fg, &mut bg); }
            let sym = c.symbol();
            let n = if unicode_width(sym) == 2 && x + 1 < w { 2 } else { 1 };
            skip = n - 1;
            row.push(Some(Cell { ch: if sym.is_empty() { " ".into() } else { sym.to_string() }, fg, bg,
                                 bold: c.modifier.contains(Modifier::BOLD), dim: c.modifier.contains(Modifier::DIM), n }));
        }
        row
    }).collect()
}

fn unicode_width(s: &str) -> usize { ratatui::text::Span::raw(s).width() }
