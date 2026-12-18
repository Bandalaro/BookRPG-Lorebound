//! --script FILE --out DIR [--turn-timeout S]: play a steps file in the window (the GUI end tests; the driver
//! tests/live/gui_run.py records the window; docs/features/gui-tests.md). The steps, files, res words and done rule
//! are the Python twin's (gui/python/lorebound_gui/script.py, which documents the step language).
//! The steps run on their own thread and do every window read and action on the UI thread (wxdragon::call_after, run
//! from wx's idle, also inside a modal dialog's loop), so a step reads straight down as the python generator does and
//! the window never waits on it. The window shows WITHOUT being activated (the owner keeps the keyboard), client SIZE,
//! off-screen (left of the virtual desktop; LOREBOUND_VISIBLE=1 or --visible: on screen, to watch); minimised mid-run
//! it comes back the same way, behind the owner's windows (see `start`). No SetFocus in a run (`focus`, `cbt`).
use crate::{dialogs, newgame, tuiview, State, Ui};
use crossterm::event::{KeyCode, KeyEvent, KeyModifiers};
use lorebound_core::ui::fx;
use serde_json::{json, Map, Value};
use std::cell::RefCell;
use std::path::{Path, PathBuf};
use std::rc::Rc;
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering::SeqCst};
use std::time::{Duration, Instant};
use wxdragon::prelude::*;

const SIZE: (i32, i32) = (1600, 860); // client px: with title, menu, toolbar and status bar the window (~1016 px) fits 1080p
const START: f64 = 0.5; // a turn is never done in its first 0.5 s
const QUIET: f64 = 1.5; // then done after 1.5 s calm

thread_local! {
    static APP: RefCell<Option<(Rc<Ui>, Rc<State>)>> = const { RefCell::new(None) };
    static WATCH: RefCell<Option<Timer<Frame>>> = const { RefCell::new(None) }; // the minimise watcher (start)
}
static STEP: AtomicUsize = AtomicUsize::new(0); // the step playing now (the minimise watcher's events row)
static ON: AtomicBool = AtomicBool::new(false); // a script run plays (start): focus() does nothing
static OFF: AtomicBool = AtomicBool::new(false); // its window is off-screen: never activated either (`cbt`)

#[link(name = "user32")]
extern "system" {
    fn ShowWindow(hwnd: *mut std::ffi::c_void, cmd: i32) -> i32;
    fn SetWindowPos(hwnd: *mut std::ffi::c_void, after: *mut std::ffi::c_void, x: i32, y: i32, cx: i32, cy: i32, flags: u32) -> i32;
    fn GetSystemMetrics(index: i32) -> i32;
    fn SetWindowsHookExW(id: i32, f: unsafe extern "system" fn(i32, usize, isize) -> isize, module: *mut std::ffi::c_void, thread: u32) -> *mut std::ffi::c_void;
    fn MonitorFromWindow(hwnd: *mut std::ffi::c_void, flags: u32) -> *mut std::ffi::c_void;
    fn CallNextHookEx(hook: *mut std::ffi::c_void, code: i32, w: usize, l: isize) -> isize;
}
#[link(name = "kernel32")]
extern "system" {
    fn GetCurrentThreadId() -> u32;
}

/// WH_CBT on the UI thread of a script run: no SetFocus ever runs, so none activates the window (focus() skips ours,
/// but wx moves the focus itself: a page hidden under it, a disabled control passing it on), and off-screen the window
/// is never activated at all (a click on its taskbar button; minimised it comes back via the watcher in `start`).
unsafe extern "system" fn cbt(code: i32, w: usize, l: isize) -> isize {
    if code == 9 || (code == 5 && OFF.load(SeqCst)) { return 1; } // HCBT_SETFOCUS, HCBT_ACTIVATE: prevented
    CallNextHookEx(std::ptr::null_mut(), code, w, l)
}

/// SetFocus, except in a script run: a SetFocus on a control of the inactive window activates it (the owner loses the
/// keyboard). The steps drive the controls directly (set_value + submit, key presses), so they never need the focus.
/// Twin: python script.py (wx.Window / wx.Panel SetFocus are no-ops in script mode).
pub fn focus(w: &impl WxWidget) {
    if !ON.load(SeqCst) {
        w.set_focus();
    }
}

/// wx centres a dialog of an off-desktop frame on a display: in an off-screen run it is centred on the frame instead
/// (python script.py's ShowModal wrap).
pub fn place(d: &impl WxWidget) {
    if !OFF.load(SeqCst) { return; }
    APP.with(|a| if let Some((u, _)) = a.borrow().as_ref() {
        let (p, fs, ds) = (u.frame.get_position(), u.frame.get_size(), d.get_size());
        d.move_window(p.x + (fs.width - ds.width) / 2, p.y + (fs.height - ds.height) / 2);
    });
}

/// Run `f` on the UI thread and wait for its result. The window gone = the run is over: this thread waits for the
/// process to end (the main thread ends it once wx is done).
fn ui<R: Send + 'static>(f: impl FnOnce(&Rc<Ui>, &Rc<State>) -> R + Send + 'static) -> R {
    let (tx, rx) = std::sync::mpsc::channel();
    wxdragon::call_after(Box::new(move || {
        let app = APP.with(|a| a.borrow().clone()); // a clone: f may close the window, and its close handler calls stop()
        if let Some((u, s)) = app { let _ = tx.send(f(&u, &s)); }
    }));
    wxdragon::wake_up_idle();
    rx.recv().unwrap_or_else(|_| loop { std::thread::park() })
}

/// The window is closing (main.rs on_close): drop the run's hold on it now, while wx is up (held to thread exit, the
/// Ui's bitmaps and the engine would drop after wx's cleanup). The watcher timer stops too: a tick queued for a
/// destroyed frame crashes the process (main.rs stops its poll timer for the same reason).
pub fn stop() {
    APP.with(|a| a.borrow_mut().take());
    WATCH.with(|w| w.borrow_mut().take());
}

/// The window at the bottom of the z-order, not activated; off-screen at `at` (NOSIZE|NOACTIVATE), or where it
/// stands when visible (+NOMOVE). Twin: python script.park.
unsafe fn park(h: *mut std::ffi::c_void, at: Option<(i32, i32)>) {
    let (x, y) = at.unwrap_or_default();
    SetWindowPos(h, 1 as _, x, y, 0, 0, if at.is_some() { 0x11 } else { 0x13 });
}

fn sleep(secs: f64) { std::thread::sleep(Duration::from_secs_f64(secs.max(0.0))); }

fn r2(d: Duration) -> f64 { (d.as_secs_f64() * 100.0).round() / 100.0 }

fn parse(text: &str) -> Vec<(String, String)> {
    text.lines().map(str::trim).filter(|l| !l.is_empty() && !l.starts_with('#'))
        .map(|l| { let (op, arg) = l.split_once(' ').unwrap_or((l, "")); (op.to_lowercase(), arg.trim().to_string()) }).collect()
}

/// build(): before the first view, so no SetFocus makes the window the foreground one; the steps start.
pub fn start(ui: &Rc<Ui>, st: &Rc<State>, args: &[String]) {
    ON.store(true, SeqCst);
    let path = crate::arg(args, "--script").unwrap_or_default();
    let steps = std::fs::read_to_string(&path).map(|t| parse(&t)).unwrap_or_else(|e| { eprintln!("--script {path}: {e}"); std::process::exit(2) });
    let out = PathBuf::from(crate::arg(args, "--out").unwrap_or_else(|| ".".into()));
    let _ = std::fs::create_dir_all(&out);
    let limit = crate::arg(args, "--turn-timeout").and_then(|t| t.parse().ok()).unwrap_or(600.0);
    ui.frame.set_client_size(Size::new(SIZE.0, SIZE.1));
    // Off-screen: fully left of the virtual desktop (SM_XVIRTUALSCREEN 76 - the window - 100, SM_YVIRTUALSCREEN 77), so a
    // test never shows on the owner's screens; PrintWindow PW_RENDERFULLCONTENT still captures it. Never -32000 (Windows
    // reads that as minimised). LOREBOUND_VISIBLE=1 or --visible (the owner watches): centred on screen, as before.
    let visible = std::env::var("LOREBOUND_VISIBLE").is_ok_and(|v| v == "1") || args.iter().any(|a| a == "--visible");
    let at = (!visible).then(|| unsafe { (GetSystemMetrics(76) - ui.frame.get_size().width - 100, GetSystemMetrics(77)) });
    if at.is_none() { ui.frame.centre(); }
    OFF.store(at.is_some(), SeqCst);
    unsafe {
        SetWindowsHookExW(5, cbt, std::ptr::null_mut(), GetCurrentThreadId()); // WH_CBT, this (the UI) thread only
        park(ui.frame.get_handle(), at);
        crate::lb_show_na(crate::raw(&ui.frame));
    }
    APP.with(|a| *a.borrow_mut() = Some((ui.clone(), st.clone())));
    let t0 = Instant::now();
    // Minimised mid-run (the owner did, during a paid run), PrintWindow grabs only a 183x34 title bar: back at once,
    // not activated and at the bottom of the z-order (the owner keeps working in front), logged in events.jsonl.
    // Twin: python script.py.
    let watch = Timer::new(&ui.frame);
    let (f, o) = (ui.frame.clone(), out.clone());
    watch.on_tick(move |_| if f.is_iconized() {
        let h = f.get_handle();
        unsafe {
            ShowWindow(h, 4); // SW_SHOWNOACTIVATE
            park(h, at);
        }
        write(&o, "events.jsonl", &json!({"t": r2(t0.elapsed()), "i": STEP.load(SeqCst), "op": "restore", "arg": "minimized",
                                          "res": "ok \u{b7} restored without activation, at the bottom of the z-order", "secs": 0.0}));
    });
    watch.start(250, false);
    WATCH.with(|w| *w.borrow_mut() = Some(watch));
    std::thread::spawn(move || Runner { limit, out, t0, i: 0, story_len: -1, extra: Map::new() }.run(steps));
}

struct Runner { limit: f64, out: PathBuf, t0: Instant, i: usize, story_len: i64, extra: Map<String, Value> }

impl Runner {
    fn run(mut self, steps: Vec<(String, String)>) {
        for (op, arg) in steps.into_iter().chain([("quit".to_string(), "(end of steps)".to_string())]) {
            self.i += 1;
            STEP.store(self.i, SeqCst);
            self.extra.clear();
            let t = Instant::now();
            let res = match op.as_str() {
                "newgame" => self.newgame(&arg),
                "open" => self.open(&arg),
                "turn" => self.turn(&arg),
                "view" => view(&arg),
                "key" => key(&arg),
                "send" => self.send(&arg),
                "fx" => fx_step(&arg),
                "close" => { close_view(); sleep(0.5); "ok".into() }
                "wait" => arg.parse::<f64>().map_or_else(|e| format!("error: {e}"), |s| { sleep(s); "ok".into() }),
                "shot" | "quit" => {
                    if op == "quit" && view_open() { close_view(); sleep(0.5); }
                    "ok".into()
                }
                _ => "unknown step".into(),
            };
            let mut row = json!({"t": r2(self.t0.elapsed()), "i": self.i, "op": op, "arg": arg, "res": res, "secs": r2(t.elapsed())});
            row.as_object_mut().unwrap().append(&mut self.extra);
            write(&self.out, "events.jsonl", &row);
            match op.as_str() {
                "shot" => sleep(1.0), // logged now: the driver captures while the window holds still
                "quit" => { sleep(0.3); ui(|u, _| { u.frame.close(false); }); return; }
                _ => {}
            }
        }
    }

    // -------------------------------------------------------------- waits
    /// No turn, no queued message, no New Game die rolling, the story pane unchanged since the last look.
    fn calm(&mut self) -> bool {
        let (n, idle) = ui(|u, st| (u.story.last_position(), !st.busy.get() && st.tx.queued() == 0 && st.ng.borrow().busy.is_empty()));
        let still = n == self.story_len;
        self.story_len = n;
        still && idle
    }

    /// Until calm for QUIET s -> "" | "TIMEOUT after Ns (...)".
    fn settle(&mut self, limit: f64, start: f64) -> String {
        let (t0, mut since) = (Instant::now(), None);
        loop {
            let now = Instant::now();
            let e = (now - t0).as_secs_f64();
            if e >= start && self.calm() {
                if (now - *since.get_or_insert(now)).as_secs_f64() >= QUIET { return String::new(); }
            } else {
                since = None;
            }
            if e >= limit {
                let why = ui(|_, st| [("busy", st.busy.get()), ("queue", st.tx.queued() > 0), ("dice", !st.ng.borrow().busy.is_empty())]
                    .iter().filter(|w| w.1).map(|w| w.0).collect::<Vec<_>>().join(", "));
                return format!("TIMEOUT after {limit:.0}s ({})", if why.is_empty() { "story still changing" } else { &why });
            }
            sleep(0.1);
        }
    }

    // -------------------------------------------------------------- steps
    fn newgame(&mut self, text: &str) -> String {
        let spec: Vec<(String, String)> = text.split(';').filter_map(|kv| kv.split_once('=')).map(|(k, v)| (k.to_string(), v.to_string())).collect();
        let get = |k: &str| spec.iter().find(|(a, _)| a == k).map(|(_, v)| v.clone());
        let (begin, pack) = (get("begin").as_deref() == Some("1"), get("pack"));
        let sp = spec.clone();
        let has_pack = pack.is_some();
        let rolled = ui(move |u, st| {
            if !u.aui.is_pane_shown("newgame") { crate::show_new(u, st); }
            let rolls = newgame::apply(u, st, &sp);
            if has_pack && newgame::pack(u, st).0.is_none() { return None; }
            st.ng_begin.set(begin && !rolls.is_empty()); // ng_rolled begins once the dice are back (as --ng)
            for &k in &rolls { newgame::roll(u, st, k); }
            if begin && rolls.is_empty() { newgame::begin(u, st); }
            Some(!rolls.is_empty())
        });
        let Some(rolled) = rolled else {
            return format!("no world pack {} (world=pack shows the packs of games/packs)", pack.unwrap_or_default());
        };
        if !(begin || rolled) {
            sleep(0.5);
            return "ok".into();
        }
        let t = Instant::now();
        let err = self.settle(self.limit, START);
        if !begin { return if err.is_empty() { "ok".into() } else { err }; }
        let (on_ng, msg, has_game) = ui(|u, st| (u.aui.is_pane_shown("newgame"), u.ng.msg_t.get_label(), st.game_dir.borrow().is_some()));
        if on_ng { return if err.is_empty() { format!("still on New Game: {msg}") } else { err }; }
        let story = gm_story();
        self.extra.insert("story".into(), json!(story.as_str()));
        flag(idle(err, t) + if has_game { "" } else { " (no campaign written)" }, &story)
    }

    fn open(&mut self, slug: &str) -> String {
        let s = slug.to_string();
        ui(move |u, st| { crate::show_play(u, st); crate::open_slug(u, st, &s); });
        let t = Instant::now();
        let err = self.settle(self.limit, START);
        let story = gm_story();
        self.extra.insert("story".into(), json!(story.as_str()));
        let opened = ui(|_, st| st.game_dir.borrow().is_some());
        flag(idle(err, t) + if opened { "" } else { " (not opened)" }, &story)
    }

    /// The move bar + Enter, on as soon as the GM writes ("ok · writing"): the next step lands mid-turn.
    fn send(&mut self, text: &str) -> String {
        if view_open() {
            close_view();
            sleep(0.5);
        }
        let err = if ui(|_, st| st.busy.get()) { self.settle(self.limit, 0.0) } else { String::new() };
        if ui(|_, st| st.engine.try_lock().is_ok_and(|g| g.is_none())) && err.is_empty() { return "no game open".into(); }
        if !err.is_empty() { return err; }
        let s = text.to_string();
        ui(move |u, st| { u.input.set_value(&s); crate::submit(u, st); });
        let t = Instant::now();
        while ui(|_, st| st.busy.get() && !(st.gm_start.get() >= 0 && !st.gm_buf.borrow().is_empty())) && t.elapsed().as_secs_f64() < self.limit {
            sleep(0.05);
        }
        if ui(|_, st| st.busy.get()) { "ok \u{b7} writing".into() } else { flag("ok \u{b7} turn over".into(), &gm_story()) + &bar() }
    }

    /// The move bar + Enter (a slash command goes where Enter sends it) until the turn or command is done.
    fn turn(&mut self, text: &str) -> String {
        if view_open() {
            close_view();
            sleep(0.5);
        }
        let mut err = if ui(|_, st| st.busy.get()) { self.settle(self.limit, 0.0) } else { String::new() };
        let t = Instant::now();
        let (pos, sends, none) = ui(|u, st| (u.story.last_position(), crate::SENDS.load(SeqCst), st.engine.try_lock().is_ok_and(|g| g.is_none())));
        let (res, story) = if none {
            ("no game open (no new story text)".to_string(), String::new())
        } else {
            if err.is_empty() {
                let s = text.to_string();
                ui(move |u, st| { u.input.set_value(&s); crate::submit(u, st); }); // what Enter in the move bar does
                err = self.settle(self.limit, START);
            }
            if crate::SENDS.load(SeqCst) > sends {
                let story = move_story(true);
                (flag(idle(err, t), &story) + &bar(), story)
            } else { // a code command: its reply as the story pane shows it
                let shown = ui(move |u, _| u.story.get_range(pos, u.story.last_position()));
                let shown = shown.trim();
                let story = shown.strip_prefix(text).map_or(shown, str::trim).to_string(); // the player's bubble
                (flag(idle(err, t) + " (no new story text)", &story) + &bar(), story)
            }
        };
        write(&self.out, "turns.jsonl", &json!({"step": self.i, "player": text, "res": res, "secs": r2(t.elapsed()), "story": story.as_str()}));
        res
    }
}

/// One json line appended (one write: the runner and the minimise watcher both log to events.jsonl).
fn write(out: &Path, name: &str, row: &Value) {
    use std::io::Write;
    let f = std::fs::OpenOptions::new().create(true).append(true).open(out.join(name));
    if let Ok(mut f) = f { let _ = f.write_all(format!("{row}\n").as_bytes()); }
}

/// "ok" or the settle's TIMEOUT: "idle after Ns".
fn idle(err: String, t: Instant) -> String { if err.is_empty() { format!("idle after {:.0}s", t.elapsed().as_secs_f64()) } else { err } }

/// The GM text of the last turn as the TUI kept it (its current message, {{fx}} markers dropped).
fn gm_story() -> String { move_story(false) }

/// move = every GM turn of the move (ds-gui-1218 T5: the forge turn + the chained forced sleep, each its own bubble).
/// Twin: python Runner.gm_story.
fn move_story(all: bool) -> String {
    ui(move |_, st| {
        let mut msgs = if all { st.gm_prev.borrow().clone().unwrap_or_default() } else { vec![] };
        msgs.push(crate::gm_msg(st));
        msgs.iter().filter(|m| !m.is_empty()).map(|m| fx::parse_markers(m).0).collect::<Vec<_>>().join("\n\n")
    })
}


/// res + " ⚠ <what>" when the last 2000 chars of the story show a warning.
fn flag(res: String, story: &str) -> String {
    let c: Vec<char> = story.chars().collect();
    let from = c.len().saturating_sub(2000);
    let Some(k) = c[from..].iter().rposition(|&x| x == '\u{26a0}') else { return res };
    let after: String = c[from + k + 1..].iter().collect();
    let what: String = after.split_whitespace().collect::<Vec<_>>().join(" ").trim_matches([' ', '*']).chars().take(150).collect();
    format!("{res} \u{26a0} {what}")
}

/// A move left in the bar (a failed or cancelled turn gives it back).
fn bar() -> String {
    let v = ui(|u, _| u.input.get_value());
    if v.is_empty() { String::new() } else { format!(" \u{b7} bar: {v}") }
}

/// `fx [secs]`: until a feedback FX plays (default 10 s), 0.5 s into it.
fn fx_step(secs: &str) -> String {
    let limit: f64 = secs.parse().unwrap_or(10.0);
    let t = Instant::now();
    let cur = || ui(|_, st| st.ffx_cur.borrow().as_ref().map(|c| format!("ok \u{b7} {} {}", c.0.head, c.0.line).trim_end().to_string()));
    loop {
        if let Some(r) = cur() { sleep(0.5); return r; } // into the effect: a shot next shows it whole
        if t.elapsed().as_secs_f64() >= limit { return format!("no effect after {limit:.0}s"); }
        sleep(0.05);
    }
}

fn view_open() -> bool { ui(|u, _| dialogs::MODAL.with(|m| m.get()).is_some() || u.aui.is_pane_shown("tui")) }

fn close_view() {
    ui(|u, st| match dialogs::MODAL.with(|m| m.get()) {
        Some(d) => d.end_modal(ID_CANCEL),
        None if u.aui.is_pane_shown("tui") => tuiview::closed(u, st), // what the screen's own esc ends in
        None => crate::show_play(u, st),
    })
}

/// inventory | skills | grimoire | look | wardrobe | journal | why | settings | import
fn view(name: &str) -> String {
    let n = name.to_string();
    ui(move |u, st| crate::open_view(u, st, &n));
    sleep(1.0);
    ui(|u, _| match dialogs::MODAL.with(|m| m.get()) {
        Some(d) => { // off the desktop like the window (MonitorFromWindow, MONITOR_DEFAULTTONULL: on no display)
            let on = OFF.load(SeqCst) && !unsafe { MonitorFromWindow(d.get_handle(), 0) }.is_null();
            format!("ok \u{b7} {}{}", d.get_label().unwrap_or_default(), if on { " \u{26a0} on a display" } else { "" })
        }
        None if u.aui.is_pane_shown("tui") => "ok".into(),
        None => format!("not opened \u{b7} {}", u.status0.borrow()),
    })
}

fn key(k: &str) -> String {
    let no_view = ui(|u, st| !(u.aui.is_pane_shown("tui") && st.tui.borrow().host.is_some()));
    if no_view && k == "{ESC}" { // the window's esc (char hook): cancels a running turn
        let done = ui(|u, st| { crate::skip_ffx(st); crate::cancel_turn(u, st) });
        sleep(0.6);
        return format!("ok \u{b7} {}{}", if done { "turn cancelled" } else { "no turn to cancel" }, bar());
    }
    let ev = key_event(k);
    let sent = ui(move |u, st| {
        let open = u.aui.is_pane_shown("tui") && st.tui.borrow().host.is_some();
        if open { tuiview::press(u, st, ev); }
        open
    });
    if !sent { return "no view open".into(); }
    sleep(0.6);
    "ok".into()
}

/// {ENTER} {ESC} {TAB} {UP} {DOWN} {LEFT} {RIGHT} {BACKSPACE} {PGUP} {PGDN} {HOME} {END} {DEL} {F1}.. | ^n | a letter
fn key_event(k: &str) -> KeyEvent {
    let c = |code| KeyEvent::new(code, KeyModifiers::NONE);
    match k {
        "{ENTER}" => c(KeyCode::Enter), "{TAB}" => c(KeyCode::Tab), "{ESC}" => c(KeyCode::Esc), "{RIGHT}" => c(KeyCode::Right),
        "{LEFT}" => c(KeyCode::Left), "{UP}" => c(KeyCode::Up), "{DOWN}" => c(KeyCode::Down), "{BACKSPACE}" | "{BS}" => c(KeyCode::Backspace),
        "{PGUP}" => c(KeyCode::PageUp), "{PGDN}" => c(KeyCode::PageDown), "{HOME}" => c(KeyCode::Home), "{END}" => c(KeyCode::End),
        "{DEL}" => c(KeyCode::Delete), " " => c(KeyCode::Char(' ')),
        _ => match k.chars().collect::<Vec<_>>()[..] {
            ['^', x] => KeyEvent::new(KeyCode::Char(x.to_ascii_lowercase()), KeyModifiers::CONTROL),
            [x] => c(KeyCode::Char(x)),
            _ => k.strip_prefix("{F").and_then(|n| n.strip_suffix('}')).and_then(|n| n.parse().ok()).map_or(c(KeyCode::Null), |n| c(KeyCode::F(n))),
        },
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn steps_and_flags() {
        assert_eq!(parse("# c\n\nTurn  I go \nshot t00\n"), vec![("turn".into(), "I go".into()), ("shot".into(), "t00".into())]);
        assert_eq!(flag("ok".into(), "x\n\n**\u{26a0} boom   now**"), "ok \u{26a0} boom now");
        assert_eq!(key_event("^n"), KeyEvent::new(KeyCode::Char('n'), KeyModifiers::CONTROL));
        assert_eq!(key_event("{F2}"), KeyEvent::new(KeyCode::F(2), KeyModifiers::NONE));
    }
}
