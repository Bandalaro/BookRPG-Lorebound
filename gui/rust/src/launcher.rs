//! The launcher splash: a borderless popup centred on screen (gui/ui/launcher.png, shown 1:1) with a status strip under
//! it drawn in the shared 5x7 font: CHECKING FOR UPDATES -> (a newer GitHub release: VERSION X IS OUT. UPDATE NOW?
//! [UPDATE] [LATER] -> DOWNLOADING UPDATE + bar + "x MB / y MB (z MB/s)" -> run the setup .exe, quit) -> STARTING ->
//! the main window. No network, a timeout, a 404, a rate limit or any error: straight on to the game, never more than
//! ~5 s. Network work runs on a thread; results come back through a channel polled by a 40 ms timer.
//! Twin: gui/python/lorebound_gui/launcher.py (same pixels for the same state).
use crate::title;
use serde_json::Value;
use std::cell::{Cell, RefCell};
use std::io::{Read, Write};
use std::rc::Rc;
use std::sync::mpsc::{channel, Receiver, Sender};
use std::time::{Duration, Instant};
use wxdragon::event::WindowEventData;
use wxdragon::keycode::*;
use wxdragon::prelude::*;

/// This build's release (installer/RPGDungeon.iss AppVer, tag v2.0.0). Twin: python launcher.VERSION.
pub const VERSION: &str = "2.0.0";
const API: &str = "https://api.github.com/repos/Bandalaro/BookRPG-Lorebound/releases/latest";
const DL: &str = "https://github.com/Bandalaro/BookRPG-Lorebound/releases/download/"; // the only place a setup is fetched from
const UA: &str = "Lorebound-launcher";
const STRIP: usize = 56;
const DEADLINE: Duration = Duration::from_secs(5);
type Rgb = (u8, u8, u8);

#[derive(Clone)]
pub struct Rel { tag: String, name: String, url: String, size: u64 }

#[derive(Clone)]
enum St { Check, Ask(Rel), Download { got: u64, total: u64, rate: f64 }, Start }

enum Msg { Checked(Option<Rel>), Progress(u64, u64, f64), Failed, Launched }

/// "v1.2.3-rc1" -> (1, 2, 3); None if it is not a version.
pub fn semver(tag: &str) -> Option<(u64, u64, u64)> {
    let core = tag.trim().trim_start_matches(['v', 'V']).split(['-', '+']).next().unwrap_or("");
    let mut p: Vec<&str> = core.split('.').collect();
    p.extend(["0", "0"]);
    let n = p[..3].iter().map(|x| x.parse::<u64>()).collect::<Result<Vec<_>, _>>().ok()?;
    Some((n[0], n[1], n[2]))
}

pub fn newer(tag: &str, cur: &str) -> bool { semver(tag).is_some_and(|t| Some(t) > semver(cur)) }

/// The newer release's Windows setup, else None (any network or JSON error too).
fn check() -> Option<Rel> {
    let c = reqwest::blocking::Client::builder().timeout(Duration::from_secs(4)).user_agent(UA).build().ok()?;
    let rel: Value = c.get(API).header("Accept", "application/vnd.github+json").send().ok()?.error_for_status().ok()?.json().ok()?;
    let tag = rel["tag_name"].as_str().unwrap_or("").to_string();
    let mut exes: Vec<&Value> = rel["assets"].as_array()?.iter().filter(|a| {
        a["name"].as_str().is_some_and(|n| n.to_lowercase().ends_with(".exe")) && a["browser_download_url"].as_str().is_some_and(|u| u.starts_with(DL))
    }).collect();
    exes.sort_by_key(|a| !a["name"].as_str().unwrap_or("").to_lowercase().contains("setup"));
    if !newer(&tag, VERSION) { return None; }
    let a = exes.first()?;
    let name = std::path::Path::new(a["name"].as_str()?).file_name()?.to_string_lossy().into_owned();
    Some(Rel { tag, name, url: a["browser_download_url"].as_str()?.to_string(), size: a["size"].as_u64().unwrap_or(0) })
}

/// The setup to %TEMP% with progress every 100 ms, then run it.
fn download(rel: &Rel, tx: &Sender<Msg>) -> Result<(), Box<dyn std::error::Error>> {
    let path = std::env::temp_dir().join(&rel.name);
    let c = reqwest::blocking::Client::builder().timeout(Duration::from_secs(15)).user_agent(UA).build()?;
    let mut r = c.get(&rel.url).send()?.error_for_status()?;
    let total = r.content_length().unwrap_or(rel.size);
    let mut f = std::fs::File::create(&path)?;
    let (mut got, t0, mut last) = (0u64, Instant::now(), None::<Instant>);
    let mut buf = vec![0u8; 1 << 16];
    loop {
        let n = r.read(&mut buf)?;
        if n == 0 { break; }
        f.write_all(&buf[..n])?;
        got += n as u64;
        if last.is_none_or(|l| l.elapsed() >= Duration::from_millis(100)) {
            last = Some(Instant::now());
            let _ = tx.send(Msg::Progress(got, total, got as f64 / t0.elapsed().as_secs_f64().max(1e-3)));
        }
    }
    if total > 0 && got != total { return Err("short download".into()); }
    drop(f);
    std::process::Command::new(&path).spawn()?;
    Ok(())
}

fn mb(n: f64) -> String { format!("{:.1}", n / 1048576.0) }

const fn hex(c: u32) -> Rgb { ((c >> 16) as u8, (c >> 8) as u8, c as u8) }
// skin.json palette: ink, panel2, brass_d, brass_l, parch
const INK: Rgb = hex(0x0c0a10);
const WELL: Rgb = hex(0x2c2335);
const BRASS_D: Rgb = hex(0x6a4a26);
const BRASS_L: Rgb = hex(0xe8b85a);
const PARCH: Rgb = hex(0xe6d8b8);

/// The ask state's [UPDATE] [LATER] boxes in strip px: (action, x0, y0, x1, y1), right-aligned.
fn buttons(w: i64) -> Vec<(&'static str, i64, i64, i64, i64)> {
    let mut out = vec![];
    let mut x1 = w - 16;
    for (act, label) in [("later", "LATER"), ("update", "UPDATE")] {
        let x0 = x1 - (label.len() as i64 * 12 - 2 + 20);
        out.insert(0, (act, x0, 6, x1, 34));
        x1 = x0 - 12;
    }
    out
}

/// The status strip, STRIP x w px: a brass rule, the status line (scale 2), and the bar or the two buttons.
fn strip(w: usize, st: &St, sel: usize) -> Vec<Vec<Option<Rgb>>> {
    let mut img: Vec<Vec<Option<Rgb>>> = (0..STRIP).map(|y| vec![Some(if y == 0 { BRASS_D } else { INK }); w]).collect();
    let rect = |img: &mut Vec<Vec<Option<Rgb>>>, (x0, y0, x1, y1): (i64, i64, i64, i64), px: &dyn Fn(bool, i64) -> Rgb| {
        for y in y0..y1 { for x in x0..x1 { img[y as usize][x as usize] = Some(px(y == y0 || y == y1 - 1 || x == x0 || x == x1 - 1, x)); } }
    };
    let (label, frac) = match st {
        St::Ask(rel) => {
            title::text(&mut img, 16, 13, &format!("VERSION {} IS OUT. UPDATE NOW?", rel.tag.trim_start_matches(['v', 'V'])), BRASS_L, 2);
            for (i, &(_, x0, y0, x1, y1)) in buttons(w as i64).iter().enumerate() {
                let on = i == sel;
                rect(&mut img, (x0, y0, x1, y1), &|edge, _| if edge && on { BRASS_L } else if edge || on { BRASS_D } else { WELL });
                title::text(&mut img, x0 + 10, y0 + 7, ["UPDATE", "LATER"][i], if on { PARCH } else { BRASS_L }, 2);
            }
            return img;
        }
        St::Check => ("CHECKING FOR UPDATES", 0.0),
        St::Start => ("STARTING", 1.0),
        St::Download { got, total, rate } => {
            let info = format!("{} MB / {} MB ({} MB/s)", mb(*got as f64), mb(*total as f64), mb(*rate));
            title::text(&mut img, w as i64 - 16 - info.len() as i64 * 12 + 2, 12, &info, PARCH, 2);
            ("DOWNLOADING UPDATE", if *total > 0 { (*got as f64 / *total as f64).min(1.0) } else { 0.0 })
        }
    };
    title::text(&mut img, 16, 12, label, BRASS_L, 2);
    let (x0, x1) = (16i64, w as i64 - 16);
    let fill = x0 + 1 + ((x1 - x0 - 2) as f64 * frac) as i64;
    rect(&mut img, (x0, 38, x1, 46), &|edge, x| if edge { BRASS_D } else if x < fill { BRASS_L } else { WELL });
    img
}

struct L {
    frame: Frame,
    panel: Panel,
    w: usize,
    h: usize,
    pic: Vec<u8>,
    st: RefCell<St>,
    sel: Cell<usize>,
    done: Cell<bool>,
    finished: Cell<bool>,
    t0: Instant,
    tx: Sender<Msg>,
    on_done: RefCell<Option<Box<dyn FnOnce()>>>,
    timer: Timer<Frame>,
}

impl L {
    fn set(&self, st: St) { *self.st.borrow_mut() = st; self.panel.refresh(false, None); }

    fn paint(&self) {
        let dc = AutoBufferedPaintDC::new(&self.panel);
        let mut px = self.pic.clone();
        for row in strip(self.w, &self.st.borrow(), self.sel.get()) {
            for p in row { let (r, g, b) = p.unwrap_or(INK); px.extend_from_slice(&[r, g, b, 255]); }
        }
        if let Some(bmp) = Bitmap::from_rgba(&px, self.w as u32, (self.h + STRIP) as u32) { dc.draw_bitmap(&bmp, 0, 0, false); }
    }

    fn act(&self, act: &str) {
        let rel = match &*self.st.borrow() { St::Ask(r) => r.clone(), _ => return };
        if act == "later" { return self.start(); }
        self.set(St::Download { got: 0, total: rel.size, rate: 0.0 });
        let tx = self.tx.clone();
        std::thread::spawn(move || { let _ = tx.send(if download(&rel, &tx).is_ok() { Msg::Launched } else { Msg::Failed }); });
    }

    /// STARTING, then (next tick) the main window, then the popup goes (the main window exists first: wx keeps running).
    fn start(&self) {
        if self.done.replace(true) { return; }
        self.set(St::Start);
        self.panel.update();
    }

    fn poll(&self, rx: &Receiver<Msg>) {
        if self.finished.get() { return; }
        if self.done.get() {
            self.finished.set(true);
            self.timer.stop();
            if let Some(f) = self.on_done.borrow_mut().take() { f(); }
            self.frame.destroy();
            return;
        }
        while let Ok(m) = rx.try_recv() {
            match m {
                Msg::Checked(rel) => if matches!(*self.st.borrow(), St::Check) {
                    match rel { Some(r) => self.set(St::Ask(r)), None => self.start() }
                },
                Msg::Progress(got, total, rate) => self.set(St::Download { got, total, rate }),
                Msg::Failed => self.start(),
                Msg::Launched => { // the setup runs; the game quits (no main window was made)
                    self.finished.set(true);
                    self.timer.stop();
                    self.frame.destroy();
                    return;
                }
            }
        }
        if matches!(*self.st.borrow(), St::Check) && self.t0.elapsed() >= DEADLINE { self.start(); }
    }
}

/// Show the launcher; `on_done` builds the main window. `shot` ("ask" | "download"): a frozen state for screenshots
/// (no network, no auto-continue).
pub fn show(shot: Option<String>, on_done: impl FnOnce() + 'static) {
    let pic = image::load_from_memory(crate::LAUNCHER_PNG).expect("launcher.png").to_rgb8(); // embedded (main.rs)
    let (w, h) = (pic.width() as usize, pic.height() as usize);
    let st = match shot.as_deref() {
        Some("ask") => St::Ask(Rel { tag: "v9.9.9".into(), name: String::new(), url: String::new(), size: 0 }),
        Some("download") => St::Download { got: 126353408, total: 237460106, rate: 8808038.0 },
        _ => St::Check,
    };
    let frame = Frame::builder().with_title("Lorebound").with_style(FrameStyle::from_bits_retain(PanelStyle::BorderNone.bits())).build();
    unsafe { crate::lb_frame_icons(crate::raw(&frame)) }; // its taskbar button: the app icon, as the main window
    let panel = Panel::builder(&frame).with_size(Size::new(w as i32, (h + STRIP) as i32)).build();
    frame.set_client_size(Size::new(w as i32, (h + STRIP) as i32));
    panel.set_background_style(BackgroundStyle::Paint);
    let (tx, rx) = channel::<Msg>();
    let l = Rc::new(L {
        timer: Timer::new(&frame), frame: frame.clone(), panel: panel.clone(), w, h,
        pic: pic.pixels().flat_map(|p| [p[0], p[1], p[2], 255]).collect(), st: RefCell::new(st), sel: Cell::new(0),
        done: Cell::new(false), finished: Cell::new(false), t0: Instant::now(), tx: tx.clone(), on_done: RefCell::new(Some(Box::new(on_done))),
    });
    { let l = l.clone(); panel.on_paint(move |_| l.paint()); }
    {
        let l = l.clone();
        panel.on_key_down(move |e| if let WindowEventData::Keyboard(k) = &e {
            if !matches!(*l.st.borrow(), St::Ask(_)) { return; }
            match k.get_key_code().unwrap_or(0) {
                WXK_LEFT | WXK_RIGHT | WXK_TAB => { l.sel.set(1 - l.sel.get()); l.panel.refresh(false, None); }
                WXK_RETURN | WXK_NUMPAD_ENTER | WXK_SPACE => l.act(["update", "later"][l.sel.get()]),
                WXK_ESCAPE => l.act("later"),
                _ => {}
            }
        });
    }
    {
        let l = l.clone();
        panel.on_mouse_left_down(move |e| if let WindowEventData::MouseButton(m) = &e {
            let Some(p) = m.get_position() else { return };
            let (x, y) = (p.x as i64, p.y as i64 - l.h as i64);
            if let Some(&(act, ..)) = buttons(l.w as i64).iter().find(|&&(_, x0, y0, x1, y1)| x0 <= x && x < x1 && y0 <= y && y < y1) {
                l.act(act);
            }
        });
    }
    frame.center_on_screen();
    frame.show(true);
    panel.set_focus();
    if shot.is_some() { return; }
    std::thread::spawn(move || { let _ = tx.send(Msg::Checked(check())); });
    { let l2 = l.clone(); l.timer.on_tick(move |_| l2.poll(&rx)); }
    l.timer.start(40, false);
}

#[cfg(test)]
mod tests {
    use super::*;
    /// python launcher self-check twin.
    #[test]
    fn versions_and_strip() {
        assert_eq!((semver("v1.10.0"), semver("1.2"), semver("v2.0.0-rc1")), (Some((1, 10, 0)), Some((1, 2, 0)), Some((2, 0, 0))));
        assert!(newer("v2.0.1", VERSION) && newer("v2.1", VERSION) && !newer("v2.0.0", VERSION) && !newer("v1.0.2", VERSION) && !newer("v0.9.9", VERSION) && !newer("nightly", VERSION));
        assert!(buttons(836).iter().map(|b| b.0).eq(["update", "later"]) && buttons(836)[1].3 == 820);
        let s = strip(836, &St::Download { got: 5, total: 10, rate: 1.0 }, 0);
        assert!(s.len() == STRIP && s.iter().all(|r| r.len() == 836) && s[40][17] == Some(BRASS_L) && s[40][818] == Some(WELL));
    }
}
