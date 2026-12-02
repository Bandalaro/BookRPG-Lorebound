//! Corner loader (docs/features/corner-loader.md, "Loader widget"): a 24x6-cell slot left of YOUR MOVE that
//! shows what the GM is doing — quill (writing), book (preparing), tree (saving / a long wait), dice (a roll
//! appeared in the streamed text: tumble, then land on the real total). Twin of python/rpgtui/ui/loader.py.
//! Time is passed in (`now`), so the state machine is testable with fake time.
use crate::ui::loader_book::{book, quill, BOOK_LOOP, QUILL_LOOP};
use crate::ui::loader_dice::{frame, TUMBLE};
use crate::ui::loader_tree::{tree, TREE_LOOP};
use crate::art::loaderart::{lrgb, shrink, Canvas, FPS, HH, HW, SH, SW};
use ratatui::{buffer::Buffer, layout::Rect, style::Color};

use std::collections::VecDeque;
use std::time::{Duration, Instant};

/// one status mode lasting longer than this turns into the tree
pub const LONG_WAIT: Duration = Duration::from_secs(20);
/// how long a landed die stays up before the status mode comes back
pub const DICE_REST: Duration = Duration::from_millis(2500);
/// lpc-ui.md §4: two native art sizes, never a shrink of each other. Half-blocks show the 24x12 art px for px
/// (a ▀ cell holds 1x2 px = 24 cols x 6 rows); a Sixel terminal gets the 96x48 art painted over the slot.
pub const COLS: u16 = SW as u16; // 24
pub const ROWS: u16 = (SH / 2) as u16; // 6

fn canvas(k: Key, hd: bool) -> Canvas {
    let (mode, tick, face, mood, seed) = k;
    match mode {
        Mode::Quill => quill(tick, seed, hd),
        Mode::Book => book(tick, seed, hd),
        Mode::Tree => tree(tick, seed, hd),
        Mode::Dice | Mode::Idle => frame(tick, face, mood, seed, hd),
    }
}

/// A px of the art over the panel `bg`: transparent = the panel; idle = halfway to the panel (as in Python).
fn shade(px: Option<(u8, u8, u8)>, bg: (u8, u8, u8), idle: bool) -> (u8, u8, u8) {
    let c = px.unwrap_or(bg);
    if !idle { return c; }
    let m = |a: u8, z: u8| ((a as u16 + z as u16) / 2) as u8;
    (m(c.0, bg.0), m(c.1, bg.1), m(c.2, bg.2))
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Mode { Idle, Quill, Book, Tree, Dice }

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct Roll { pub face: i32, pub mood: &'static str }

/// (mode, tick, face, mood, seed): one frame's identity
type Key = (Mode, i32, i32, &'static str, i64);

pub struct Loader {
    busy: bool,
    status: Mode,
    since: Instant,
    queue: VecDeque<Roll>,
    die: Option<(Roll, Instant)>,
    last: Roll,
    seed: i64,
    /// bytes of the GM entry already fed as complete lines
    fed: usize,
    cache: Option<(Key, Canvas)>,
    hd_cache: Option<(Key, Canvas)>,
}

/// status line -> animation (engine.rs constants); anything else counts as writing
fn status_mode(st: &str) -> Mode {
    match st {
        crate::core::engine::PREPARING => Mode::Book,
        crate::core::engine::SAVING => Mode::Tree,
        _ => Mode::Quill,
    }
}

/// degree words (lower case, matched at a word start) -> mood, checked in this order after fumble and crit
/// (python DEGREES); the mood picks the die's outcome effect (loader_dice::MOODS).
const DEGREES: [(&str, &[&str]); 3] = [
    ("partial", &["partial", "mixed", "weak hit", "complication", "at a cost"]),
    ("fail", &["fail", "miss"]),
    ("success", &["success", "strong hit", "hit"]),
];

/// `w` occurs in `low` at a word start (python _word).
fn word(low: &str, w: &str) -> bool {
    low.match_indices(w).any(|(i, _)| low[..i].chars().next_back().map_or(true, |c| !c.is_alphanumeric()))
}

/// A completed GM line -> the die it rolled (richtext::dice, the twin of gmtext.dice). Fumble = critical
/// failure / catastrophe / fumble or a total of 1 (checked first: crit_roll also matches "CRITICAL FAILURE");
/// crit = hud::crit_roll or "exceptional"; then partial / fail / success by DEGREES; "" = no degree named.
pub fn roll_of(line: &str) -> Option<Roll> {
    let (total, _) = crate::ui::richtext::dice(line)?;
    let face = total.parse::<i64>().ok()?.clamp(0, 999) as i32;
    let low = line.to_lowercase();
    let mood = if low.contains("critical failure") || word(&low, "catastroph") || word(&low, "fumble") || face == 1 {
        "fumble"
    } else if crate::ui::hud::crit_roll(line) || word(&low, "exceptional") {
        "crit"
    } else {
        DEGREES.iter().find(|(_, ws)| ws.iter().any(|w| word(&low, w))).map_or("", |(m, _)| m)
    };
    Some(Roll { face, mood })
}

fn tumble_time() -> Duration { Duration::from_millis(TUMBLE as u64 * 1000 / FPS as u64) }
fn ticks(d: Duration) -> i32 { (d.as_millis() * FPS as u128 / 1000) as i32 }

impl Loader {
    pub fn new(now: Instant) -> Self {
        Loader { busy: false, status: Mode::Quill, since: now, queue: VecDeque::new(), die: None,
                 last: Roll { face: 1, mood: "" }, seed: 0, fed: 0, cache: None, hd_cache: None }
    }

    /// A GM turn begins: writing, a fresh seed, a fresh GM entry to read lines from.
    pub fn start(&mut self, now: Instant) {
        self.busy = true;
        self.status = Mode::Quill;
        self.since = now;
        self.queue.clear();
        self.fed = 0;
        self.seed = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(7, |d| d.as_nanos() as i64) & 0x7FFF_FFFF;
    }

    pub fn status(&mut self, st: &str, now: Instant) {
        let m = status_mode(st);
        if m != self.status {
            self.status = m;
            self.since = now;
        }
    }

    /// The streamed GM entry so far (after every Delta / Discard). Each newly completed line that is a roll
    /// queues a die; `done` = the turn ended, so the last line counts as complete too.
    pub fn feed(&mut self, text: &str, done: bool, now: Instant) {
        self.fed = self.fed.min(text.len()); // a Discard dropped text back to the Mark
        while !text.is_char_boundary(self.fed) { self.fed -= 1; }
        let rest = &text[self.fed..];
        let upto = if done { rest.len() } else { rest.rfind('\n').map_or(0, |i| i + 1) };
        for line in rest[..upto].lines() {
            if let Some(r) = roll_of(line) { self.queue.push_back(r); }
        }
        self.fed += upto;
        self.advance(now);
    }

    /// Turn end: a tumbling die finishes (or the turn's last unplayed roll tumbles), then idle.
    pub fn stop(&mut self, now: Instant) {
        self.advance(now);
        let last_queued = self.queue.pop_back();
        self.queue.clear();
        self.busy = false;
        match self.die {
            Some((_, t0)) if now.duration_since(t0) < tumble_time() => {}
            _ => {
                // a resting die has landed: it is the idle die unless a queued one tumbles in (python parity)
                if let Some((r, _)) = self.die { self.last = r; }
                self.die = last_queued.map(|r| (r, now));
            }
        }
        self.advance(now);
    }

    /// Land finished dice, start queued ones (back to back, by their own clocks).
    fn advance(&mut self, now: Instant) {
        loop {
            if let Some((r, t0)) = self.die {
                let end = t0 + tumble_time() + if self.busy { DICE_REST } else { Duration::ZERO };
                if now < end { return; }
                self.last = r;
                self.die = None;
                if self.busy { if let Some(n) = self.queue.pop_front() { self.die = Some((n, end)); } }
            } else if self.busy && !self.queue.is_empty() {
                self.die = Some((self.queue.pop_front().unwrap(), now));
            } else {
                return;
            }
        }
    }

    /// Something moves (the event loop polls faster while this holds).
    pub fn animating(&self) -> bool { self.busy || self.die.is_some() }

    /// What shows at `now`: (mode, tick, face, mood, seed). Idle = the last landed die at rest.
    pub fn key(&mut self, now: Instant) -> Key {
        self.advance(now);
        if let Some((r, t0)) = self.die {
            return (Mode::Dice, ticks(now.duration_since(t0)).min(TUMBLE + 2 * FPS as i32), r.face, r.mood, self.seed);
        }
        if !self.busy {
            return (Mode::Idle, TUMBLE + 2 * FPS as i32, self.last.face, self.last.mood, 0);
        }
        let el = now.duration_since(self.since);
        let (mode, el) = if self.status != Mode::Tree && el > LONG_WAIT { (Mode::Tree, el - LONG_WAIT) } else { (self.status, el) };
        let lp = match mode { Mode::Book => BOOK_LOOP, Mode::Tree => TREE_LOOP, _ => QUILL_LOOP };
        (mode, ticks(el) % lp.max(1), 0, "", self.seed)
    }

    /// Draw the slot as `▀` half-blocks (top px = fg, bottom px = bg, transparent = `bg`); idle is dimmed.
    pub fn render(&mut self, area: Rect, buf: &mut Buffer, bg: Color, now: Instant) {
        let k = self.key(now);
        let cache = &mut self.cache;
        if cache.as_ref().map_or(true, |c| c.0 != k) {
            *cache = Some((k, canvas(k, false)));
        }
        let cv = &cache.as_ref().unwrap().1;
        let bgc = match bg { Color::Rgb(r, g, b) => (r, g, b), _ => (0, 0, 0) };
        let g = shrink(cv, 1, lrgb, bgc);   // k = 1: a plain palette lookup, px for px
        let col = |px: Option<(u8, u8, u8)>| -> Color {
            if px.is_none() { return bg; } // fully transparent: the panel itself
            let (r, g, b) = shade(px, bgc, k.0 == Mode::Idle);
            Color::Rgb(r, g, b)
        };
        for cy in 0..ROWS.min(area.height) {
            for cx in 0..COLS.min(area.width) {
                let (top, bot) = (g[2 * cy as usize][cx as usize], g[2 * cy as usize + 1][cx as usize]);
                buf[(area.x + cx, area.y + cy)].set_char('▀').set_fg(col(top)).set_bg(col(bot));
            }
        }
    }

    /// The 96x48 HD art for the Sixel slot (twin of python loader.hd_grid): transparent = the panel colour so
    /// the image covers the whole slot, idle dimmed. Call after render() (same `now`).
    pub fn hd_grid(&mut self, bg: Color, now: Instant) -> Vec<Vec<Option<(u8, u8, u8)>>> {
        let k = self.key(now);
        if self.hd_cache.as_ref().map_or(true, |c| c.0 != k) {
            self.hd_cache = Some((k, canvas(k, true)));
        }
        let bgc = match bg { Color::Rgb(r, g, b) => (r, g, b), _ => (0, 0, 0) };
        shrink(&self.hd_cache.as_ref().unwrap().1, 1, lrgb, bgc).into_iter()
            .map(|row| row.into_iter().map(|px| Some(shade(px, bgc, k.0 == Mode::Idle))).collect()).collect()
    }
}

/// Device-px edges of the HD art over a COLS x ROWS slot whose cells are `cell` device px (nearest, no averaging).
pub fn hd_edges(cell: (u16, u16)) -> (Vec<usize>, Vec<usize>) {
    (crate::art::sixel::edges(HW as usize, COLS as usize * cell.0 as usize, HW as usize, None),
     crate::art::sixel::edges(HH as usize, ROWS as usize * cell.1 as usize, HH as usize, None))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn at(t0: Instant, ms: u64) -> Instant { t0 + Duration::from_millis(ms) }

    #[test]
    fn degree_picks_the_outcome_effect() {
        for (ln, want) in [("[roll 15 — exceptional success]", "crit"), ("🎲 d20 = 15 — critical success", "crit"),
                           ("[roll 9 — success]", "success"), ("Roll: 2d6+1 = 11 → strong hit", "success"),
                           ("[roll 8 — partial success]", "partial"), ("[roll 7 — complication]", "partial"),
                           ("🎲 2d6 = 8 — weak hit", "partial"), ("[roll 4 — failure]", "fail"), ("🎲 d20 = 6 — miss", "fail"),
                           ("Roll: 2d6 = 7 → critical failure", "fumble"), ("[roll 1 — success]", "fumble"),
                           ("🎲 2d6+1 = 13", ""), ("🎲 d20+2 = 14 — dismissed", "")] {
            assert_eq!(roll_of(ln).map(|r| r.mood), Some(want), "{ln}");
        }
        for m in crate::ui::loader_dice::MOODS { // every mood draws a distinct effect frame
            let f = |md: &str| crate::ui::loader_dice::frame(crate::ui::loader_dice::TUMBLE + 4, 5, md, 3, true).digest();
            assert!(m.is_empty() || f(m) != f(""), "{m}");
        }
    }

    #[test]
    fn loader_state_machine() {
        let t0 = Instant::now();
        let mut l = Loader::new(t0);
        assert_eq!(l.key(t0).0, Mode::Idle);
        assert_eq!((l.key(t0).2, l.key(t0).3), (1, ""), "a d6 showing 1 before any roll");
        assert!(!l.animating());

        // status mapping + long wait
        l.start(t0);
        assert_eq!(l.key(t0).0, Mode::Quill);
        l.status(crate::core::engine::PREPARING, at(t0, 100));
        assert_eq!(l.key(at(t0, 200)).0, Mode::Book);
        assert_eq!(l.key(at(t0, 20_000)).0, Mode::Book);
        assert_eq!(l.key(at(t0, 20_200)).0, Mode::Tree, "> 20 s in one mode -> tree");
        l.status(crate::core::engine::WRITING, at(t0, 21_000));
        assert_eq!(l.key(at(t0, 21_000)).0, Mode::Quill);
        l.status(crate::core::engine::SAVING, at(t0, 22_000));
        assert_eq!(l.key(at(t0, 22_000)).0, Mode::Tree);
        l.status(crate::core::engine::WRITING, at(t0, 23_000));

        // a completed line rolls; an incomplete one waits for its newline
        let t1 = at(t0, 30_000);
        l.feed("The lock gives.\n🎲 d20+3 = 17", false, t1);
        assert_eq!(l.key(t1).0, Mode::Quill, "line not complete yet");
        l.feed("The lock gives.\n🎲 d20+3 = 17\n", false, t1);
        let k = l.key(t1);
        assert_eq!((k.0, k.1, k.2, k.3), (Mode::Dice, 0, 17, ""));
        // crit + fumble queue behind it, each plays TUMBLE + rest
        let s = "The lock gives.\n🎲 d20+3 = 17\n[roll 1d20 = 20 — success]\n[roll d20 = 1 — failure]\nRoll: 2d6 = 7 → critical failure\n";
        l.feed(s, false, t1);
        let step = tumble_time() + DICE_REST;
        assert_eq!(l.key(t1 + step / 2).2, 17);
        let k = l.key(t1 + step);
        assert_eq!((k.0, k.2, k.3), (Mode::Dice, 20, "crit"));
        let k = l.key(t1 + step * 2);
        assert_eq!((k.2, k.3), (1, "fumble"));
        let k = l.key(t1 + step * 3);
        assert_eq!((k.2, k.3), (7, "fumble"));
        assert_eq!(l.key(t1 + step * 4).0, Mode::Tree, "back to the status mode (writing > 20 s -> tree)");

        // turn end: a die mid-tumble finishes, then idle shows its face
        let t2 = t1 + step * 5;
        l.feed(&format!("{s}🎲 2d6+1 = 9 — partial success"), false, t2);
        assert_ne!(l.key(t2).0, Mode::Dice, "line not complete yet");
        l.feed(&format!("{s}🎲 2d6+1 = 9 — partial success"), true, t2); // Done: the last line counts
        assert_eq!(l.key(t2).2, 9);
        let mid = t2 + tumble_time() / 2;
        l.stop(mid);
        assert_eq!(l.key(mid).0, Mode::Dice, "still tumbling");
        let k = l.key(t2 + tumble_time());
        assert_eq!((k.0, k.2), (Mode::Idle, 9));
        assert!(!l.animating());

        // Discard drops text back to the Mark; no double feed of the kept lines
        let t3 = t2 + step * 10;
        l.start(t3);
        l.feed("note\n", false, t3);
        l.feed("", false, t3);
        l.feed("[roll 4 — success]\n", false, t3);
        assert_eq!(l.key(t3).2, 4);
        l.stop(t3 + step);
        assert_eq!(l.key(t3 + step).2, 4);

        // rendering: 24x6 half-blocks, transparent = the panel colour, cached per frame key
        let mut buf = Buffer::empty(Rect::new(0, 0, 30, 8));
        l.render(Rect::new(2, 1, COLS, ROWS), &mut buf, Color::Rgb(1, 2, 3), t3);
        assert_eq!((COLS, ROWS), (24, 6));
        assert_eq!(buf[(2, 1)].symbol(), "▀");
        assert_eq!(buf[(25, 6)].symbol(), "▀");
        assert_eq!(buf[(26, 1)].symbol(), " ");
        l.render(Rect::new(0, 0, 5, 3), &mut buf, Color::Rgb(1, 2, 3), t3); // clipped, no panic
    }
}
