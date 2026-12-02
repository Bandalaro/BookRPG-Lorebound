//! Headless end-test round (docs/features/headless-tests.md), tests only: the real title loop + the real game, on a
//! TestBackend, played from a .steps file (format: the header of tests/live/autoplay.ps1). Real turns go through
//! the provider in the run's copied config. The run folder must be prepared first (tests/live/run-headless.cmd does
//! it: build_test_world.py prepare <run> pack) so the owner's ~/.rpgtui and saves are never touched.
//!
//!   LB_STEPS=<steps> LB_RUN=<run folder> [LB_SHOTS=<dir>] cargo test -j 4 headless_round -- --ignored --nocapture
//!
//! Each `shot` -> NN-name.txt (the cells' text) + NN-name.png (the cells' colours, half-blocks drawn as pixels).
//! headless.log = every step; summary.md = per-step results, the story after each turn, notices, errors.
use super::*;
use ratatui::backend::{ClearType, TestBackend, WindowSize};
use ratatui::buffer::{Buffer, Cell};
use ratatui::layout::{Position, Size};
use std::cell::RefCell;
use std::collections::VecDeque;
use std::io::{self, Write};
use std::path::PathBuf;
use std::rc::Rc;

const W: u16 = 160;
const H: u16 = 48;
const TURN_TIMEOUT: u64 = 300;

/// A TestBackend that keeps the last flushed frame: the title loop owns the terminal, the shots read this.
struct Shot {
    b: TestBackend,
    last: Rc<RefCell<Buffer>>,
}
impl Backend for Shot {
    fn draw<'a, I: Iterator<Item = (u16, u16, &'a Cell)>>(&mut self, c: I) -> io::Result<()> { self.b.draw(c) }
    fn append_lines(&mut self, n: u16) -> io::Result<()> { self.b.append_lines(n) }
    fn hide_cursor(&mut self) -> io::Result<()> { self.b.hide_cursor() }
    fn show_cursor(&mut self) -> io::Result<()> { self.b.show_cursor() }
    fn get_cursor_position(&mut self) -> io::Result<Position> { self.b.get_cursor_position() }
    fn set_cursor_position<P: Into<Position>>(&mut self, p: P) -> io::Result<()> { self.b.set_cursor_position(p) }
    fn clear(&mut self) -> io::Result<()> { self.b.clear() }
    fn clear_region(&mut self, t: ClearType) -> io::Result<()> { self.b.clear_region(t) }
    fn size(&self) -> io::Result<Size> { self.b.size() }
    fn window_size(&mut self) -> io::Result<WindowSize> { self.b.window_size() }
    fn flush(&mut self) -> io::Result<()> {
        *self.last.borrow_mut() = self.b.buffer().clone();
        Ok(())
    }
}

/// A SendKeys key (autoplay.ps1) -> a key event: {ENTER}, {TAB}, {ESC}, {RIGHT}, ^n, a.
fn key_of(s: &str) -> KeyEvent {
    let code = match s {
        "{ENTER}" => KeyCode::Enter,
        "{TAB}" => KeyCode::Tab,
        "{ESC}" => KeyCode::Esc,
        "{RIGHT}" => KeyCode::Right,
        "{LEFT}" => KeyCode::Left,
        "{UP}" => KeyCode::Up,
        "{DOWN}" => KeyCode::Down,
        "{BACKSPACE}" | "{BS}" => KeyCode::Backspace,
        "{PGUP}" => KeyCode::PageUp,
        "{PGDN}" => KeyCode::PageDown,
        "{HOME}" => KeyCode::Home,
        "{END}" => KeyCode::End,
        "{F1}" => KeyCode::F(1),
        "{F2}" => KeyCode::F(2),
        s if s.starts_with('^') && s.chars().count() == 2 => {
            return KeyEvent::new_with_kind(KeyCode::Char(s.chars().nth(1).unwrap().to_ascii_lowercase()), KeyModifiers::CONTROL, KeyEventKind::Press)
        }
        s => KeyCode::Char(s.chars().next().unwrap_or(' ')),
    };
    pointer::key(code)
}

enum Act {
    Key(KeyEvent),
    Sleep(Duration),
    Done,
}

enum Wait {
    Until(Instant),
    /// a turn / settle: give it `min` to start, then the game must stay idle 3 s
    Idle { min: Instant, quiet: Option<Instant>, deadline: Instant, before: String },
}

struct Drv {
    steps: Vec<(String, String)>,
    i: usize,
    keys: VecDeque<(KeyEvent, u64)>, // a key + ms to wait before it
    then: Option<(bool, u64)>,       // after the keys: (idle wait?, ms)
    wait: Option<Wait>,
    started: Instant,
    shots: PathBuf,
    n: usize,
    last: Rc<RefCell<Buffer>>,
    log: std::fs::File,
    rows: Vec<(String, String, f64, String)>,
    stories: Vec<(String, String)>,
    notes: Vec<String>,
    errors: Vec<String>,
    t0: Instant,
    screen: &'static str,
}

impl Drv {
    fn say(&mut self, m: &str) {
        let line = format!("{:>7.1}s {m}", self.t0.elapsed().as_secs_f64());
        let _ = writeln!(self.log, "{line}");
        println!("{line}");
    }

    fn finish(&mut self, res: String) {
        let (op, arg) = self.steps[self.i].clone();
        let secs = self.started.elapsed().as_secs_f64();
        if res != "ok" {
            self.say(&format!("  -> {res} ({secs:.1}s)"));
        }
        self.rows.push((op, arg, secs, res));
        self.i += 1;
        self.wait = None;
    }

    /// The next thing to do. `game` = Some((idle, last GM text)) in the game, None at the title (a turn / settle
    /// there waits for the title to hand over to the game).
    fn next(&mut self, game: Option<(bool, String)>) -> Act {
        loop {
            if let Some((k, ms)) = self.keys.pop_front() {
                std::thread::sleep(Duration::from_millis(ms));
                return Act::Key(k);
            }
            if let Some((idle, ms)) = self.then.take() {
                let now = Instant::now();
                self.wait = Some(if idle {
                    let before = game.as_ref().map(|g| g.1.clone()).unwrap_or_default();
                    Wait::Idle { min: now + Duration::from_millis(ms), quiet: None, deadline: now + Duration::from_secs(TURN_TIMEOUT + ms / 1000), before }
                } else {
                    Wait::Until(now + Duration::from_millis(ms))
                });
            }
            let now = Instant::now();
            match &mut self.wait {
                Some(Wait::Until(t)) => {
                    if now < *t {
                        return Act::Sleep((*t - now).min(Duration::from_millis(100)));
                    }
                    self.finish("ok".into());
                    continue;
                }
                Some(Wait::Idle { min, quiet, deadline, before }) => {
                    if now > *deadline {
                        let r = format!("TIMEOUT after {TURN_TIMEOUT}s");
                        self.finish(r);
                        continue;
                    }
                    let Some((idle, story)) = &game else { return Act::Sleep(Duration::from_millis(100)) };
                    if !*idle || now < *min {
                        *quiet = None;
                        return Act::Sleep(Duration::from_millis(200));
                    }
                    let q = *quiet.get_or_insert(now);
                    if now.duration_since(q) < Duration::from_secs(3) {
                        return Act::Sleep(Duration::from_millis(200));
                    }
                    let fresh = story != before;
                    let res = format!("idle after {:.0}s{}", self.started.elapsed().as_secs_f64(), if fresh { "" } else { " (no new story text)" });
                    let arg = self.steps[self.i].1.clone();
                    if story.contains('⚠') {
                        self.errors.push(format!("{arg}: {}", story.chars().rev().take(300).collect::<Vec<_>>().into_iter().rev().collect::<String>()));
                    }
                    self.stories.push((if arg.is_empty() { "(settle)".into() } else { arg }, story.clone()));
                    self.finish(res);
                    continue;
                }
                None => {}
            }
            if self.i >= self.steps.len() {
                return Act::Done;
            }
            let (op, arg) = self.steps[self.i].clone();
            self.started = Instant::now();
            self.say(&format!("{op} {arg}"));
            match op.as_str() {
                "key" => {
                    self.keys.push_back((key_of(&arg), 0));
                    self.then = Some((false, 600));
                }
                "keyn" => {
                    let (c, k) = arg.split_once(' ').unwrap_or(("1", &arg));
                    for _ in 0..c.parse().unwrap_or(1) {
                        self.keys.push_back((key_of(k), 150));
                    }
                    self.then = Some((false, 300));
                }
                "type" => {
                    self.keys.extend(arg.chars().map(|c| (pointer::key(KeyCode::Char(c)), 20)));
                    self.then = Some((false, 300));
                }
                "turn" => {
                    self.keys.extend(arg.chars().map(|c| (pointer::key(KeyCode::Char(c)), 20)));
                    self.keys.push_back((pointer::key(KeyCode::Enter), 100));
                    self.then = Some((true, 3000));
                }
                "settle" => self.then = Some((true, 10_000)),
                "wait" => self.then = Some((false, (arg.parse::<f64>().unwrap_or(1.0) * 1000.0) as u64)),
                "shot" => {
                    let r = self.shot(&arg);
                    self.finish(r);
                }
                _ => self.finish("unknown step".into()),
            }
        }
    }

    fn shot(&mut self, name: &str) -> String {
        self.n += 1;
        let base = self.shots.join(format!("{:02}-{name}", self.n));
        let buf = self.last.borrow().clone();
        let a = buf.area;
        let mut text = String::new();
        for y in 0..a.height {
            let line: String = (0..a.width).map(|x| buf[(x, y)].symbol()).collect();
            text += line.trim_end();
            text.push('\n');
        }
        let _ = std::fs::write(base.with_extension("txt"), &text);
        // the cells' colours as pixels (6x12 a cell): half-blocks exact, any other glyph a small block of its colour
        let (cw, ch) = (6u32, 12u32);
        let rgb = |c: Color, d: [u8; 3]| match c { Color::Rgb(r, g, b) => [r, g, b], _ => d };
        let mut img = image::RgbImage::new(a.width as u32 * cw, a.height as u32 * ch);
        for y in 0..a.height {
            for x in 0..a.width {
                let c = &buf[(x, y)];
                let (mut fg, mut bg) = (rgb(c.fg, [243, 233, 220]), rgb(c.bg, [18, 12, 8]));
                if c.modifier.contains(Modifier::REVERSED) {
                    std::mem::swap(&mut fg, &mut bg);
                }
                let s = c.symbol();
                for py in 0..ch {
                    for px in 0..cw {
                        let on = match s {
                            "▀" => py < ch / 2,
                            "▄" => py >= ch / 2,
                            "█" => true,
                            "▌" => px < cw / 2,
                            "▐" => px >= cw / 2,
                            " " | "" => false,
                            _ => (1..cw - 1).contains(&px) && (3..ch - 2).contains(&py),
                        };
                        img.put_pixel(x as u32 * cw + px, y as u32 * ch + py, image::Rgb(if on { fg } else { bg }));
                    }
                }
            }
        }
        if let Err(e) = img.save(base.with_extension("png")) {
            self.say(&format!("  (png skipped: {e})"));
        }
        let first = text.lines().map(str::trim).find(|l| !l.is_empty()).unwrap_or("").chars().take(70).collect::<String>();
        format!("{:02}-{name} · {} · {first}", self.n, self.screen)
    }

    fn summary(&mut self, run: &std::path::Path, steps: &std::path::Path) {
        let mut out = format!("# Headless round (rust) — {}\n\nsteps: {} · {} steps, {} played · {:.1} min · run folder: {}\n\n| # | step | result | secs |\n|---|---|---|---|\n",
            run.file_name().unwrap().to_string_lossy(), steps.file_name().unwrap().to_string_lossy(), self.steps.len(), self.i,
            self.t0.elapsed().as_secs_f64() / 60.0, run.display());
        for (n, (op, arg, secs, res)) in self.rows.iter().enumerate() {
            out += &format!("| {} | {op} {} | {} | {secs:.1} |\n", n + 1, arg.chars().take(60).collect::<String>(), res.replace('|', "/").chars().take(110).collect::<String>());
        }
        out += "\n## Story after each turn\n\n";
        for (arg, s) in &self.stories {
            let tail: String = s.chars().rev().take(900).collect::<Vec<_>>().into_iter().rev().collect();
            out += &format!("### {arg}\n\n```\n{}\n```\n\n", if tail.is_empty() { "(no story text)" } else { &tail });
        }
        out += "## Notices\n\n";
        for n in &self.notes {
            out += &format!("- {n}\n");
        }
        out += "\n## Errors\n\n";
        if self.errors.is_empty() {
            out += "none\n";
        }
        for e in &self.errors {
            out += &format!("```\n{e}\n```\n");
        }
        let _ = std::fs::write(self.shots.join("summary.md"), out);
        self.say(&format!("done: {}", self.shots.join("summary.md").display()));
    }
}

/// The game, as main's run() plays it, with the steps for keys.
fn play(term: &mut Terminal<Shot>, app: &mut App, d: &Rc<RefCell<Drv>>) {
    let (mut seen, mut first) = (String::new(), true);
    loop {
        app.poll_engine();
        if app.quit_after && !app.thinking {
            return;
        }
        app.tick_fx();
        app.tick_stage();
        if let Some(st) = app.settings.as_mut() {
            st.tick();
        }
        if let Some(a) = app.art.as_mut() {
            a.tick();
        }
        term.draw(|f| draw(f, app)).unwrap();
        if std::mem::take(&mut first) {
            d.borrow_mut().say("  first game frame drawn");
        }
        for l in [&app.hd, &app.hd_loader, &app.hd_ffx] {
            l.borrow_mut().flush();
        }
        if !app.notice.is_empty() && app.notice != seen {
            seen = app.notice.clone();
            let mut d = d.borrow_mut();
            let s = format!("[step {}] {seen}", d.i + 1);
            d.say(&format!("  notice: {seen}"));
            d.notes.push(s);
        }
        let story = app.transcript.iter().rev().find(|(you, _)| !you).map(|(_, t)| t.clone()).unwrap_or_default();
        let act = d.borrow_mut().next(Some((!app.thinking, story)));
        match act {
            Act::Key(k) => {
                if app.key(k) {
                    return;
                }
            }
            Act::Sleep(t) => std::thread::sleep(t),
            Act::Done => return,
        }
    }
}

#[test]
#[ignore]
fn headless_round() {
    let steps = PathBuf::from(std::env::var("LB_STEPS").expect("LB_STEPS = a .steps file"));
    let run = PathBuf::from(std::env::var("LB_RUN").expect("LB_RUN = a run folder made by build_test_world.py prepare"));
    assert!(run.join("home").join(".rpgtui").join("config.json").is_file(), "{} is not a prepared run folder", run.display());
    // the run's own home + games (set here, not for cargo: cargo / rustup read USERPROFILE too)
    std::env::set_var("USERPROFILE", run.join("home"));
    std::env::set_var("RPGTUI_GAMES_DIR", run.join("games"));
    let shots = std::env::var("LB_SHOTS").map(PathBuf::from)
        .unwrap_or_else(|_| run.parent().unwrap().parent().unwrap().join("shots").join(run.file_name().unwrap()));
    std::fs::create_dir_all(&shots).unwrap();
    let cfg = Config::load();
    assert!(PathBuf::from(&cfg.games_dir).starts_with(&run), "games dir {} is not the run's", cfg.games_dir);
    engine::register_facts();
    sixel::setup(&cfg.pixels); // no terminal probe: half-block cells, as a terminal without Sixel
    pixelup::setup(&cfg.pixel_detail);
    pointer::setup(&cfg.mouse, &cfg.mouse_sprite);

    let list: Vec<(String, String)> = std::fs::read_to_string(&steps).unwrap().lines().map(str::trim)
        .filter(|l| !l.is_empty() && !l.starts_with('#'))
        .map(|l| { let (o, a) = l.split_once(' ').unwrap_or((l, "")); (o.to_string(), a.to_string()) }).collect();
    let last = Rc::new(RefCell::new(Buffer::empty(Rect::new(0, 0, W, H))));
    let mut term = Terminal::new(Shot { b: TestBackend::new(W, H), last: last.clone() }).unwrap();
    let d = Rc::new(RefCell::new(Drv {
        steps: list, i: 0, keys: VecDeque::new(), then: None, wait: None, started: Instant::now(), shots: shots.clone(), n: 0,
        last, log: std::fs::OpenOptions::new().create(true).append(true).open(shots.join("headless.log")).unwrap(),
        rows: vec![], stories: vec![], notes: vec![], errors: vec![], t0: Instant::now(), screen: "title",
    }));
    d.borrow_mut().say(&format!("run {} steps={} size={W}x{H}", run.display(), steps.display()));
    let feed = d.clone();
    pointer::FEED.with(|f| {
        *f.borrow_mut() = Some(Box::new(move |_t| match feed.borrow_mut().next(None) {
            Act::Key(k) => vec![Event::Key(k)],
            Act::Sleep(t) => { std::thread::sleep(t); vec![] }
            Act::Done => vec![Event::Key(pointer::ctrl('c'))], // the steps ran out at the title: quit
        }))
    });
    let mut ptr = pointer::Pointer::default();
    let mut errs = vec![];
    // the title -> game loop of main()
    while d.borrow().i < d.borrow().steps.len() {
        d.borrow_mut().screen = "title";
        let choice = match title::run_title(&mut term, &mut ptr) {
            Ok(c) => c,
            Err(e) => { d.borrow_mut().errors.push(format!("title: {e}")); break; }
        };
        d.borrow_mut().screen = "game";
        let mut app = match choice {
            title::Choice::New { brief, world, art, ironman } => {
                d.borrow_mut().say("  title -> new game");
                let banner = format!("▸  new campaign · {}", brief.lines().nth(1).unwrap_or("").trim_start_matches("Genre: "));
                *engine::NEW_IRONMAN.lock().unwrap_or_else(|p| p.into_inner()) = Some(ironman);
                let mut app = App::new(Config::load(), brief, world.as_deref(), banner, None);
                app.pending_art = art;
                app
            }
            title::Choice::Load(slug) => {
                d.borrow_mut().say(&format!("  title -> load {slug}"));
                let opening = format!("Resume the campaign saved in games/{slug}/ — load it (resume P8) and continue from its last committed turn.");
                let cfg = Config::load();
                let dir = PathBuf::from(&cfg.games_dir).join(&slug);
                let opened = store::open_campaign(&dir).map(|(_, how)| how).unwrap_or_else(|e| { errs.push(format!("{slug}: {e}")); "" });
                let world = hud::world_for(&dir);
                let mut app = App::new(cfg, opening, Some(world), format!("▸  campaign · {slug}"), Some(dir));
                if let Some(n) = open_notice(opened) { app.notice = n.into(); }
                app
            }
            title::Choice::Quit => { d.borrow_mut().say("  title -> quit"); break; }
        };
        app.ptr = ptr;
        d.borrow_mut().say("  game app built");
        play(&mut term, &mut app, &d);
        end_game(&mut errs);
        ptr = app.ptr;
    }
    pointer::FEED.with(|f| *f.borrow_mut() = None);
    let mut d = d.borrow_mut();
    d.errors.extend(errs.into_iter().map(|e| format!("could not refresh the .md folder of {e}")));
    d.summary(&run, &steps);
}
