//! The play screen's hero views as the TUI draws them: INVENTORY (the animated bag, item icons, slot glyphs), SKILL
//! TREE + GRIMOIRE, LOOK and WARDROBE, JOURNAL and WHY, and any screen a move-bar command pushes (commands.rs screen:
//! merchant, panels, credits...). One AUI centre pane shows the hosted screen (tuihost.rs) painted cell by cell
//! (cells.rs) at an integer zoom, nearest only; keys go to the screen as the TUI's own keys. Twin of
//! gui/python/lorebound_gui/tuiview.py.
use crate::cells::{self, Cell, CH, CW};
use crate::tuihost::{self, Host, Out, Scr};
use crate::{commands, status, State, Ui};
use crossterm::event::{KeyCode, KeyEvent, KeyModifiers};
use lorebound_core::art::lookui;
use lorebound_core::ui::charview::{self, Kind};
use lorebound_core::ui::{hud, screens, theme, whyview};
use std::path::PathBuf;
use std::rc::Rc;
use wxdragon::prelude::*;

const MIN_COLS: usize = 120;
const MIN_ROWS: usize = 36;

pub fn caption(kind: &str) -> Option<&'static str> {
    Some(match kind {
        "inventory" | "wardrobe" => "Inventory", "skills" | "grimoire" => "Skill Tree", "look" => "Look", "journal" => "Journal",
        "why" => "Why", _ => return None,
    })
}

pub fn zoom(w: usize, h: usize) -> usize { (w / (CW * MIN_COLS)).min(h / (CH * MIN_ROWS)).clamp(1, 4) }

/// What runs once the hosted screen is dismissed (the pushing command's callback, python on_close: THE END -> title).
pub type OnClose = Box<dyn FnOnce(&Rc<Ui>, &Rc<State>)>;

#[derive(Default)]
pub struct Tv { pub host: Option<Host>, last: Vec<Vec<Option<Cell>>>, img: Option<Bitmap>, kind: Option<Kind>, on_close: Option<OnClose> }

fn grid(pane: &Panel) -> (usize, u16, u16) {
    let s = pane.get_client_size();
    let (w, h) = (s.width.max(0) as usize, s.height.max(0) as usize);
    let z = zoom(w, h);
    (z, (w / (CW * z)).max(40) as u16, (h / (CH * z)).max(12) as u16)
}

fn set_caption(ui: &Ui, cap: &str) {
    let (n, c) = (crate::cs("tui"), crate::cs(cap));
    unsafe { crate::lb_aui_caption(crate::raw(&ui.frame), n.as_ptr(), c.as_ptr()) };
}

/// kind: inventory | skills | grimoire | look | wardrobe (= inventory, then t) | journal | why.
pub fn open(ui: &Rc<Ui>, st: &Rc<State>, kind: &str) -> bool {
    let Some(g) = st.game_dir.borrow().clone() else { return false };
    let parts = if matches!(kind, "look" | "wardrobe") { lookui::hero_parts(&g) } else { None };
    if matches!(kind, "look" | "wardrobe") && parts.is_none() {
        status(ui, &[Some("No LPC look for this hero (assets/lpc missing, or no campaign yet).")]);
        return false;
    }
    let world = hud::world_for(&g);
    let hero = commands::hero(st);
    let scr = match kind {
        "look" => { let (words, gear, rows, rating) = parts.unwrap(); Scr::Look(lookui::Screen::Look(lookui::LookScreen::new(Some(&g), words, gear, Some(rows), "hero", rating, "LOOK"))) }
        "skills" | "grimoire" => Scr::View(charview::View::open(Kind::Skills, g.clone(), world)),
        "journal" => Scr::Why(whyview::View::journal(g.clone(), "quests", &charview::who(&g, &hero))), // the TUI's j (/quests)
        "why" => Scr::Why(whyview::View::open(g.clone(), None, &hero)),                                // the TUI's w
        _ => Scr::View(charview::View::open(Kind::Inventory, g.clone(), world)),
    };
    show(ui, st, scr, g.clone(), Some(world), caption(kind).unwrap_or("Inventory"), None);
    let first = match kind { "wardrobe" => Some('t'), "grimoire" => Some('g'), _ => None };
    if let (Some(c), Some(h)) = (first, st.tui.borrow_mut().host.as_mut()) { h.press(KeyEvent::new(KeyCode::Char(c), KeyModifiers::NONE)); }
    tick(ui, st);
    true
}

/// Host `scr` (the TUI's push_screen): `dir` = its campaign (else the games folder), `world` = its accent; on_close
/// runs once it is dismissed. The caller shows the pane. Twin: python TuiView.show.
pub fn show(ui: &Ui, st: &State, scr: Scr, dir: PathBuf, world: Option<&str>, cap: &str, on_close: Option<OnClose>) {
    let (_, cols, rows) = grid(&ui.tui);
    let host = Host::new(scr, dir, world.map_or(theme::DEFAULT_ACCENT, screens::world_accent), cols, rows);
    let mut tv = st.tui.borrow_mut();
    (tv.kind, tv.host, tv.on_close) = (host.kind(), Some(host), on_close);
    tv.last.clear();
    drop(tv);
    set_caption(ui, cap);
}

/// The hosted screen dismissed: back to play, the move bar takes the keys, then the pushing command's callback.
/// Twin: python TuiView.closed.
pub fn closed(ui: &Rc<Ui>, st: &Rc<State>) {
    let cb = { let mut tv = st.tui.borrow_mut(); tv.host = None; tv.on_close.take() };
    crate::reload_view(st);
    crate::show_play(ui, st);
    crate::script::focus(&ui.input);
    if let Some(cb) = cb { cb(ui, st); }
}

pub fn on_key(ui: &Rc<Ui>, st: &Rc<State>, e: &WindowEventData) {
    let WindowEventData::Keyboard(k) = e else { return };
    match tuihost::key(k.get_key_code().unwrap_or(0), k.get_unicode_key().unwrap_or(0), k.shift_down(), k.control_down()) {
        Some(ev) if st.tui.borrow().host.is_some() => press(ui, st, ev),
        _ => e.skip(true),
    }
}

/// One key to the hosted screen (a wx key, or the script's `key` step) and what the screen asks of the window.
pub fn press(ui: &Rc<Ui>, st: &Rc<State>, ev: KeyEvent) {
    let Some(out) = st.tui.borrow_mut().host.as_mut().map(|h| h.press(ev)) else { return };
    match out {
        Out::None | Out::Close => {}
        Out::Line(line) => {
            let note = if charview::change_text(&line) != line { format!("{} · the GM hears it with your next move", charview::change_text(&line)) } else { line.clone() };
            crate::queue_line(st, line);
            status(ui, &[Some(&note)]);
        }
        Out::Note(n) => status(ui, &[Some(&n)]),
        Out::Saved => { status(ui, &[Some("Look saved — the band, portrait and scene view show it.")]); crate::reload_view(st); }
        Out::Import(tag, target) => {
            if crate::import_picture(ui, st, &tag, &target) {
                if let Some(h) = st.tui.borrow_mut().host.as_mut() { h.art_saved(); }
            }
        }
        Out::Act(a) => commands::table_act(ui, st, &a), // may end the game: the view closes, a turn narrates it
        Out::Cmd(t) => {
            let note = commands::shop_cmd(ui, st, &t);
            if let Some(Scr::Look(lookui::Screen::Shop(s))) = st.tui.borrow_mut().host.as_mut().and_then(|h| h.stack.last_mut()) { s.done(&note); }
        }
    }
    let Some((empty, kind)) = st.tui.borrow().host.as_ref().map(|h| (h.stack.is_empty(), h.kind())) else { return }; // closed above
    if empty { return closed(ui, st); }
    if kind != st.tui.borrow().kind {   // i / k inside a view switch to the other one
        st.tui.borrow_mut().kind = kind;
        set_caption(ui, if kind == Some(Kind::Skills) { "Skill Tree" } else { "Inventory" });
    }
    tick(ui, st);
}

pub fn resize(ui: &Ui, st: &State) {
    let (_, cols, rows) = grid(&ui.tui);
    let mut tv = st.tui.borrow_mut();
    if let Some(h) = tv.host.as_mut() { h.resize(cols, rows); tv.last.clear(); }
    drop(tv);
    ui.tui.refresh(false, None);
}

/// The poll (40 ms): read the screen; repaint when a cell changed. The keys stay with the view: a Done that focused the
/// hidden move bar under it gives them back (python TuiView.tick).
pub fn tick(ui: &Ui, st: &State) {
    if st.tui.borrow().host.is_none() { return; }
    if ui.input.has_focus() { crate::script::focus(&ui.tui); }
    let mut tv = st.tui.borrow_mut();
    let hold = st.still.then_some(st.tick_arg);
    let Some(c) = tv.host.as_mut().map(|h| h.cells(hold)) else { return };
    if c == tv.last { return; }
    let (data, w, h) = cells::render(&c);
    let z = grid(&ui.tui).0;
    let mut px = Vec::with_capacity(w * z * h * z * 4);
    for row in data.chunks(w * 3) {
        let line: Vec<u8> = row.chunks(3).flat_map(|p| std::iter::repeat([p[0], p[1], p[2], 255]).take(z).flatten()).collect();
        for _ in 0..z { px.extend_from_slice(&line); }
    }
    tv.img = Bitmap::from_rgba(&px, (w * z) as u32, (h * z) as u32);
    tv.last = c;
    drop(tv);
    ui.tui.refresh(false, None);
}

pub fn paint(ui: &Ui, st: &State) {
    let dc = AutoBufferedPaintDC::new(&ui.tui);
    let tv = st.tui.borrow();
    let bg = tv.last.first().and_then(|r| r.first()).and_then(|c| c.as_ref()).map_or((0, 0, 0), |c| c.bg);
    dc.set_background(Colour::new(bg.0, bg.1, bg.2, 255));
    dc.clear();
    if let Some(b) = &tv.img { dc.draw_bitmap(b, 0, 0, false); }
}

// ------------------------------------------------------------------ the hero pane's VITALS (the TUI sidebar block)
const DROP_MS: f64 = 900.0; // juice: a drop flashes red + leaves a ghost bar, a rise pulses green (python DROP_S / RISE_S)
const RISE_MS: f64 = 600.0;

/// One running gauge effect: (track, drop?, old value, start).
pub type Fx = (String, bool, f64, std::time::Instant);

/// python hud.diff's track events between two reads (the first read is the baseline).
pub fn juice_fire(old: Option<&hud::Hud>, new: &hud::Hud, fx: &mut Vec<Fx>, now: std::time::Instant) {
    let Some(old) = old else { return };
    for t in &new.tracks {
        let (Some(v), Some(o)) = (t.value, old.tracks.iter().find(|x| x.name == t.name).and_then(|x| x.value)) else { continue };
        if v != o { fx.retain(|f| f.0 != t.name); fx.push((t.name.clone(), v < o, o, now)); }
    }
}

/// hud::vitals_text at `cols` cells -> rows of cells (the theme's text on panel under every span); finished effects go.
pub fn vitals(h: &hud::Hud, cols: usize, fx: &mut Vec<Fx>, now: std::time::Instant, world: &str) -> Vec<Vec<Option<Cell>>> {
    use ratatui::widgets::{Paragraph, Widget};
    let p = |f: &Fx| now.saturating_duration_since(f.3).as_secs_f64() * 1000.0 / if f.1 { DROP_MS } else { RISE_MS };
    fx.retain(|f| p(f) < 1.0);
    let live: Vec<(String, bool, f64, f64)> = fx.iter().map(|f| (f.0.clone(), f.1, f.2, p(f))).collect();
    let th = lorebound_core::ui::theme::Theme::new(screens::world_accent(world));
    let lines = hud::vitals_text(h, cols, &live, &th);
    let area = ratatui::layout::Rect::new(0, 0, cols as u16, lines.len().max(1) as u16);
    let mut buf = ratatui::buffer::Buffer::empty(area);
    Paragraph::new(lines).style(ratatui::style::Style::default().fg(th.text).bg(th.panel)).render(area, &mut buf);
    tuihost::buffer_cells(&buf)
}
