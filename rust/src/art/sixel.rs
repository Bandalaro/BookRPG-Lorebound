//! HD pixels: Sixel output for terminals that support it (game-ui-v2 §5) — twin of python/rpgtui/art/sixel.py.
//!
//! probe() asks the terminal what it can do, once, before the UI starts. setup(pref) applies the
//! `pixels` setting; cell() is Some((cw, ch)) device px per cell while HD is on. encode() makes one
//! Sixel image from a pixel grid; Painter re-sends only the cell rows that changed; Layer is the
//! ratatui glue (frozen half-block cells under the image). Any doubt -> half-blocks. No dependencies.
use crate::art::pixel_scene::Px;
use ratatui::buffer::{Buffer, Cell};
use ratatui::layout::Rect;
use std::collections::HashMap;
use std::sync::atomic::{AtomicU32, AtomicUsize, Ordering};
use std::sync::OnceLock;
use std::time::{Duration, Instant};

pub const PREFS: [(&str, &str); 3] = [("auto", "Auto (HD when the terminal supports Sixel)"), ("halfblock", "Half-blocks"), ("sixel", "HD pixels (Sixel)")];
/// colour registers (XTSMGRAPHICS), cell px, window px, then DA1 — every terminal answers DA1, so it ends the wait
const QUERY: &str = "\x1b[?1;1;0S\x1b[16t\x1b[14t\x1b[c";
const TIMEOUT_MS: u64 = 400;
/// auto: fewer registers than this (a stock VT340 has 16) -> half-blocks look better
const MIN_COLORS: usize = 64;
/// an HD frame goes out on every 2nd 16-fps tick at most (8 fps)
pub const EVERY: u64 = 2;
/// paints (2 s) between full re-sends: heals anything that painted over the image
const HEARTBEAT: u32 = 16;

#[derive(Clone, Copy, PartialEq, Debug)]
pub struct Probe {
    pub answered: bool, // a DA1 reply arrived in time
    pub sixel: bool, // DA1 lists attribute 4
    pub cell: Option<(u16, u16)>,
    pub colors: Option<usize>,
}

static PROBE: OnceLock<Option<Probe>> = OnceLock::new();
static CELL: AtomicU32 = AtomicU32::new(0); // cw << 16 | ch, 0 = half-blocks
static COLORS: AtomicUsize = AtomicUsize::new(256);

/// Terminal replies -> what it said.
pub fn parse(buf: &str, cols: u16, rows: u16) -> Probe {
    let (mut da, mut c16, mut c14, mut colors) = (None, None, None, None);
    for seq in buf.split("\x1b[").skip(1) {
        let Some(end) = seq.find(|c: char| !(c.is_ascii_digit() || c == ';' || c == '?')) else { continue };
        let (body, fin) = (&seq[..end], seq.as_bytes()[end]);
        let n: Vec<Option<u32>> = body.trim_start_matches('?').split(';').map(|s| s.parse().ok()).collect();
        match (body.starts_with('?'), fin, n.as_slice()) {
            (true, b'c', _) if da.is_none() => da = Some(n.iter().skip(1).any(|v| *v == Some(4))),
            (false, b't', [Some(6), Some(h), Some(w)]) if c16.is_none() => c16 = Some((*w, *h)),
            (false, b't', [Some(4), Some(h), Some(w)]) if c14.is_none() && cols > 0 && rows > 0 => c14 = Some((*w / cols as u32, *h / rows as u32)),
            (true, b'S', [Some(1), Some(0), Some(c)]) if colors.is_none() => colors = Some(*c as usize),
            _ => {}
        }
    }
    let cell = c16.or(c14).filter(|&(w, h)| (4..=64).contains(&w) && (8..=128).contains(&h)).map(|(w, h)| (w as u16, h as u16));
    Probe { answered: da.is_some(), sixel: da.unwrap_or(false), cell, colors }
}

fn da1_done(buf: &str) -> bool {
    buf.rfind("\x1b[?").map_or(false, |i| buf[i..].contains('c'))
}

#[cfg(windows)]
fn ask() -> Option<String> {
    use std::io::Write;
    #[repr(C)]
    struct Rec { kind: u16, _pad: u16, down: i32, _repeat: u16, _vk: u16, _scan: u16, ch: u16, _ctrl: u32 } // INPUT_RECORD (key)
    #[link(name = "kernel32")]
    extern "system" {
        fn GetStdHandle(n: u32) -> isize;
        fn GetConsoleMode(h: isize, mode: *mut u32) -> i32;
        fn SetConsoleMode(h: isize, mode: u32) -> i32;
        fn WaitForSingleObject(h: isize, ms: u32) -> u32;
        fn ReadConsoleInputW(h: isize, buf: *mut Rec, len: u32, read: *mut u32) -> i32;
    }
    // SAFETY: plain Win32 console calls on this process's own std handles; Rec matches INPUT_RECORD (20 bytes).
    unsafe {
        let (hin, hout) = (GetStdHandle(-10i32 as u32), GetStdHandle(-11i32 as u32));
        let (mut min, mut mout) = (0u32, 0u32);
        if GetConsoleMode(hin, &mut min) == 0 || GetConsoleMode(hout, &mut mout) == 0 { return None; }
        SetConsoleMode(hin, 0x200); // VT input only: replies arrive as raw key records, nothing echoes
        SetConsoleMode(hout, mout | 0x4); // VT processing, so the query is a query
        let mut out = std::io::stdout();
        let _ = out.write_all(QUERY.as_bytes()).and_then(|_| out.flush());
        let (mut buf, end) = (String::new(), Instant::now() + Duration::from_millis(TIMEOUT_MS));
        while !da1_done(&buf) {
            let left = end.saturating_duration_since(Instant::now()).as_millis() as u32;
            if left == 0 || WaitForSingleObject(hin, left) != 0 { break; }
            let (mut rec, mut n) = (std::mem::zeroed::<Rec>(), 0u32);
            if ReadConsoleInputW(hin, &mut rec, 1, &mut n) == 0 || n == 0 { break; }
            if rec.kind == 1 && rec.down != 0 && rec.ch != 0 {
                if let Some(c) = char::from_u32(rec.ch as u32) { buf.push(c); }
            }
        }
        SetConsoleMode(hin, min);
        SetConsoleMode(hout, mout);
        Some(buf)
    }
}

#[cfg(unix)]
fn ask() -> Option<String> {
    use std::io::{Read, Write};
    use std::os::unix::fs::OpenOptionsExt;
    #[cfg(target_os = "linux")]
    const O_NONBLOCK: i32 = 0o4000;
    #[cfg(not(target_os = "linux"))]
    const O_NONBLOCK: i32 = 0x0004; // macOS / BSD
    let mut tty = std::fs::OpenOptions::new().read(true).write(true).custom_flags(O_NONBLOCK).open("/dev/tty").ok()?;
    crossterm::terminal::enable_raw_mode().ok()?;
    let _ = tty.write_all(QUERY.as_bytes());
    let (mut buf, end, mut chunk) = (String::new(), Instant::now() + Duration::from_millis(TIMEOUT_MS), [0u8; 256]);
    while !da1_done(&buf) && Instant::now() < end {
        match tty.read(&mut chunk) {
            Ok(n) if n > 0 => buf.extend(chunk[..n].iter().map(|&b| b as char)),
            _ => std::thread::sleep(Duration::from_millis(5)),
        }
    }
    let _ = crossterm::terminal::disable_raw_mode();
    Some(buf)
}

#[cfg(not(any(windows, unix)))]
fn ask() -> Option<String> { None }

/// Ask the terminal (once; later calls return the first answer). None when there is no terminal.
pub fn probe() -> Option<Probe> {
    *PROBE.get_or_init(|| {
        use std::io::IsTerminal;
        if !(std::io::stdin().is_terminal() && std::io::stdout().is_terminal()) { return None; }
        let buf = ask()?;
        let (cols, rows) = crossterm::terminal::size().ok()?;
        Some(parse(&buf, cols, rows))
    })
}

/// (cell px or None = half-blocks, colour registers to use). The whole §5 decision table.
pub fn decide(pref: &str, p: Option<Probe>, windows: bool) -> (Option<(u16, u16)>, usize) {
    let Some(p) = p.filter(|_| pref == "auto" || pref == "sixel") else { return (None, 256) };
    let colors = p.colors.filter(|c| *c > 0).unwrap_or(256);
    if pref == "auto" && !(p.sixel && colors >= MIN_COLORS) { return (None, 256); }
    (p.cell.or((windows || pref == "sixel").then_some((10, 20))), colors.clamp(2, 256))
}

/// Apply the `pixels` setting to the probe result (startup + whenever Settings is saved).
pub fn setup(pref: &str) {
    let (cell, colors) = decide(pref, probe(), cfg!(windows));
    CELL.store(cell.map_or(0, |(w, h)| (w as u32) << 16 | h as u32), Ordering::Relaxed);
    COLORS.store(colors, Ordering::Relaxed);
}

/// Device px per cell while HD is on.
pub fn cell() -> Option<(u16, u16)> {
    let v = CELL.load(Ordering::Relaxed);
    (v != 0).then_some(((v >> 16) as u16, v as u16))
}
pub fn colors() -> usize { COLORS.load(Ordering::Relaxed) }

/// One line for the Settings screen / `--pixels`.
pub fn describe() -> String {
    let Some(p) = PROBE.get().copied().flatten().filter(|p| p.answered) else { return "no terminal answer — half-blocks".into() };
    format!("{}{}{}", if p.sixel { "terminal reports Sixel" } else { "terminal does not report Sixel" },
        p.cell.map_or(String::new(), |(w, h)| format!(", {w}×{h} px cells")), if cell().is_some() { " — HD on" } else { " — half-blocks" })
}

// --- encoder ------------------------------------------------------------------------------------
type Rgb = (u8, u8, u8);

/// Device-px boundaries of n logical px, each num/den device px (clamped to `limit`).
pub fn edges(n: usize, num: usize, den: usize, limit: Option<usize>) -> Vec<usize> {
    (0..=n).map(|i| limit.map_or(i * num / den, |l| l.min(i * num / den))).collect()
}

/// colour -> register, and the colours to define. More than `cap` colours: the `cap` most used (ties:
/// first seen) stay exact; each other one takes the first kept colour in its 4-bit-per-channel
/// bucket, else the nearest kept colour.
/// ponytail: popularity + bucket, no dithering; median-cut if banding ever shows.
fn palette(grid: &[Vec<Px>], cap: usize) -> (HashMap<Rgb, usize>, Vec<Rgb>) {
    let mut cnt: HashMap<Rgb, (usize, usize)> = HashMap::new(); // colour -> (uses, first seen)
    for c in grid.iter().flatten().flatten() {
        let n = cnt.len();
        cnt.entry(*c).or_insert((0, n)).0 += 1;
    }
    let mut order: Vec<(Rgb, (usize, usize))> = cnt.into_iter().collect();
    order.sort_by_key(|(_, (uses, first))| (std::cmp::Reverse(*uses), *first));
    let keep: Vec<Rgb> = order.iter().take(cap).map(|(c, _)| *c).collect();
    let mut pal: HashMap<Rgb, usize> = keep.iter().enumerate().map(|(i, c)| (*c, i)).collect();
    if order.len() > cap {
        let key = |c: &Rgb| (c.0 >> 4, c.1 >> 4, c.2 >> 4);
        let mut bucket: HashMap<(u8, u8, u8), usize> = HashMap::new();
        for (i, c) in keep.iter().enumerate() { bucket.entry(key(c)).or_insert(i); }
        let d = |a: u8, b: u8| (a as i32 - b as i32).pow(2);
        for (c, _) in &order[cap..] {
            let i = bucket.get(&key(c)).copied().unwrap_or_else(|| {
                (0..keep.len()).min_by_key(|&i| d(keep[i].0, c.0) + d(keep[i].1, c.1) + d(keep[i].2, c.2)).unwrap_or(0)
            });
            pal.insert(*c, i);
        }
    }
    (pal, keep)
}

fn rep(out: &mut String, ch: char, n: usize) {
    if n < 4 { for _ in 0..n { out.push(ch); } } else { out.push_str(&format!("!{n}{ch}")); }
}

/// One Sixel image (a DCS string) of xb.last x yb.last device px. grid[j][i] = Some(rgb), or None = hole
/// (left transparent, P2=1, so the text cell under it shows). Logical column i covers device x
/// xb[i]..xb[i+1], row j covers yb[j]..yb[j+1] — scale and crop are whatever the caller puts there.
/// Byte-identical to python sixel.encode().
pub fn encode(grid: &[Vec<Px>], xb: &[usize], yb: &[usize], cap: usize) -> String {
    let (pal, keep) = palette(grid, cap);
    let rowof: Vec<usize> = (0..yb.len() - 1).flat_map(|j| std::iter::repeat(j).take(yb[j + 1] - yb[j])).collect();
    let ncol = xb.len() - 1;
    let mut s = format!("\x1bP0;1;0q\"1;1;{};{}", xb[ncol], yb[yb.len() - 1]);
    for (i, c) in keep.iter().enumerate() {
        let pc = |v: u8| (v as u32 * 100 + 127) / 255;
        s.push_str(&format!("#{i};2;{};{};{}", pc(c.0), pc(c.1), pc(c.2)));
    }
    for (b, rows) in rowof.chunks(6).enumerate() {
        if b > 0 { s.push('-'); }
        let mut js: Vec<usize> = rows.to_vec();
        js.dedup();
        let bits: Vec<u8> = js.iter().map(|jj| rows.iter().enumerate().filter(|(_, j)| *j == jj).map(|(n, _)| 1u8 << n).sum()).collect();
        let mut parts: Vec<(usize, String, usize)> = Vec::new(); // (register, sixels so far, device x reached)
        let mut slot: HashMap<usize, usize> = HashMap::new();
        let col = |i: usize| js.iter().map(move |&j| grid[j][i]);
        let mut i = 0;
        while i < ncol {
            let mut e = i + 1;
            while e < ncol && col(e).eq(col(i)) { e += 1; } // a run of identical logical columns
            let (x0, wd) = (xb[i], xb[e] - xb[i]);
            if wd > 0 {
                let mut masks: Vec<(usize, u8)> = Vec::new();
                for (c, bit) in col(i).zip(&bits) {
                    if let Some(c) = c {
                        let reg = pal[&c];
                        match masks.iter_mut().find(|(r, _)| *r == reg) { Some(m) => m.1 |= bit, None => masks.push((reg, *bit)) }
                    }
                }
                for (reg, mk) in masks {
                    let k = *slot.entry(reg).or_insert_with(|| { parts.push((reg, String::new(), 0)); parts.len() - 1 });
                    let (_, out, pos) = &mut parts[k];
                    if x0 > *pos { rep(out, '?', x0 - *pos); }
                    rep(out, (63 + mk) as char, wd);
                    *pos = x0 + wd;
                }
            }
            i = e;
        }
        for (k, (reg, out, _)) in parts.iter().enumerate() {
            if k > 0 { s.push('$'); }
            s.push_str(&format!("#{reg}{out}"));
        }
    }
    s.push_str("\x1b\\");
    s
}

/// Remembers what one screen rect last showed; paint() returns the escape string that brings it up
/// to date (only the cell rows whose pixels changed), or "" when nothing changed.
#[derive(Default)]
pub struct Painter {
    key: Option<(u16, u16, Vec<usize>, Vec<usize>)>,
    grid: Option<Vec<Vec<Px>>>,
    n: u32,
}
impl Painter {
    pub fn reset(&mut self) { *self = Painter::default(); }
    pub fn fresh(&self) -> bool { self.grid.is_none() }
    /// (x, y) = top-left cell (0-based); `ch` = device px per cell row; `cap` = colour registers.
    pub fn paint(&mut self, x: u16, y: u16, grid: Vec<Vec<Px>>, xb: Vec<usize>, yb: Vec<usize>, ch: usize, cap: usize) -> String {
        let key = Some((x, y, xb, yb));
        self.n += 1;
        let old = if key == self.key && self.n % HEARTBEAT != 0 { self.grid.take() } else { None };
        let (xb, yb) = key.as_ref().map(|k| (&k.2, &k.3)).unwrap();
        let h = yb[yb.len() - 1];
        let span = |r: usize| (yb.partition_point(|&e| e <= r * ch) - 1, yb.partition_point(|&e| e < (r + 1) * ch));
        let dirty: Vec<bool> = (0..h.div_ceil(ch)).map(|r| { let (a, b) = span(r); old.as_ref().map_or(true, |o| grid[a..b] != o[a..b]) }).collect();
        let mut out = String::new();
        let mut r = 0;
        while r < dirty.len() {
            if !dirty[r] { r += 1; continue; }
            let mut r1 = r;
            while r1 < dirty.len() && dirty[r1] { r1 += 1; }
            let (y0, y1) = (r * ch, (r1 * ch).min(h));
            let (l0, l1) = (span(r).0, span(r1 - 1).1);
            let ys: Vec<usize> = yb[l0..=l1].iter().map(|&v| v.saturating_sub(y0).min(y1 - y0)).collect();
            out.push_str(&format!("\x1b[{};{}H", y as usize + r + 1, x + 1));
            out.push_str(&encode(&grid[l0..l1], xb, &ys, cap));
            r = r1;
        }
        self.key = key;
        self.grid = Some(grid);
        if out.is_empty() { out } else { format!("\x1b7{out}\x1b8") }
    }
}

/// ratatui glue for one HD rect. ratatui only rewrites cells that changed, so while HD is on the cells
/// under the image are frozen (a half-block snapshot + the text over it) and the animation goes out
/// as Sixel after each draw. In draw(): `if layer.begin(..) { render cells; layer.freeze(..) } else
/// { layer.thaw(..) }`, then `queue()` the HD grid when `due()`. After terminal.draw(): `flush()`.
#[derive(Default)]
pub struct Layer {
    pub cell: Option<(u16, u16)>, // device px per cell; None = half-blocks (the caller then never calls begin)
    pub colors: usize,
    key: Option<String>,
    snap: Vec<Cell>,
    pub holes: Vec<(u16, u16)>, // cells (relative to the rect) the image leaves open
    painter: Painter,
    pending: Option<(Rect, Vec<Vec<Px>>, Vec<usize>, Vec<usize>)>,
    seen: bool,
    on: bool,
}
impl Layer {
    pub fn new() -> Layer { Layer::with(cell(), colors()) }
    pub fn with(cell: Option<(u16, u16)>, colors: usize) -> Layer { Layer { cell, colors, ..Default::default() } }
    /// true -> the text layer changed (or first HD frame): render the cells, then freeze().
    pub fn begin(&mut self, key: String) -> bool {
        self.seen = true;
        let stale = self.key.as_deref() != Some(&key);
        if stale { self.key = Some(key); self.painter.reset(); }
        stale
    }
    pub fn freeze(&mut self, buf: &Buffer, area: Rect, holes: Vec<(u16, u16)>) {
        self.snap = area.positions().map(|p| buf[p].clone()).collect();
        self.holes = holes;
    }
    pub fn thaw(&self, buf: &mut Buffer, area: Rect) {
        for (p, c) in area.positions().zip(&self.snap) { buf[p] = c.clone(); }
    }
    pub fn due(&self, tick: u64) -> bool { self.painter.fresh() || tick % EVERY == 0 }
    pub fn queue(&mut self, area: Rect, grid: Vec<Vec<Px>>, xb: Vec<usize>, yb: Vec<usize>) {
        self.pending = Some((area, grid, xb, yb));
    }
    /// After terminal.draw(): (bytes for the terminal, HD just went off -> clear + redraw so no image stays).
    pub fn flush(&mut self) -> (String, bool) {
        let seen = std::mem::take(&mut self.seen);
        if !seen {
            let was = std::mem::take(&mut self.on);
            self.key = None;
            self.pending = None;
            self.painter.reset();
            return (String::new(), was);
        }
        self.on = true;
        let Some((a, grid, xb, yb)) = self.pending.take() else { return (String::new(), false) };
        let ch = self.cell.map_or(20, |c| c.1 as usize);
        (self.painter.paint(a.x, a.y, grid, xb, yb, ch, self.colors.max(2)), false)
    }
}

/// Write a Layer's flush() result behind ratatui's back (it only tracks cells, so this is invisible to it).
pub fn send(bytes: &str) -> std::io::Result<()> {
    use std::io::Write;
    if bytes.is_empty() { return Ok(()); }
    let mut out = std::io::stdout();
    out.write_all(bytes.as_bytes())?;
    out.flush()
}

/// display-fixes.md (flicker): a frame = ratatui's cells + the Sixel image between DEC 2026 begin / end, so Windows
/// Terminal shows it whole instead of mid-write (a terminal without 2026 ignores it). Off in test builds.
pub fn sync(on: bool) {
    if !cfg!(test) {
        let _ = send(if on { "\x1b[?2026h" } else { "\x1b[?2026l" });
    }
}

#[cfg(test)]
pub mod tests {
    use super::*;

    /// Reference decoder: a Sixel DCS string -> rows of Some(rgb) | None. Independent of encode().
    pub fn decode(data: &str) -> Vec<Vec<Px>> {
        assert!(data.starts_with("\x1bP") && data.ends_with("\x1b\\"), "not a DCS string");
        let body = &data.as_bytes()[data.find('q').unwrap() + 1..data.len() - 2];
        let num = |i: &mut usize| { let mut v = 0usize; while *i < body.len() && body[*i].is_ascii_digit() { v = v * 10 + (body[*i] - b'0') as usize; *i += 1; } v };
        let mut i = 0;
        assert_eq!(body[i], b'"');
        i += 1;
        let mut ra = vec![];
        loop { ra.push(num(&mut i)); if body.get(i) == Some(&b';') { i += 1 } else { break } }
        let (w, h) = (ra[2], ra[3]);
        let mut img: Vec<Vec<Px>> = vec![vec![None; w]; h];
        let mut pal: HashMap<usize, Rgb> = HashMap::new();
        let (mut x, mut y, mut cur, mut rpt) = (0usize, 0usize, None, 1usize);
        while i < body.len() {
            let c = body[i];
            i += 1;
            match c {
                b'#' => {
                    let reg = num(&mut i);
                    if body.get(i) == Some(&b';') {
                        let mut v = vec![];
                        while body.get(i) == Some(&b';') { i += 1; v.push(num(&mut i)); }
                        assert_eq!(v[0], 2, "RGB colour space");
                        let p = |n: usize| ((n * 255 + 50) / 100) as u8;
                        pal.insert(reg, (p(v[1]), p(v[2]), p(v[3])));
                    } else { cur = Some(pal[&reg]); }
                }
                b'!' => rpt = num(&mut i),
                b'$' => x = 0,
                b'-' => { x = 0; y += 6; }
                b'?'..=b'~' => {
                    let bits = c - 63;
                    for b in 0..6 {
                        if bits >> b & 1 == 1 && y + b < h {
                            for xx in x..(x + rpt).min(w) { img[y + b][xx] = cur; }
                        }
                    }
                    x += rpt;
                    rpt = 1;
                }
                _ => panic!("unexpected byte {c}"),
            }
        }
        img
    }

    /// What a Sixel colour (0..100 %) can carry of an 8-bit one.
    fn q(c: Px) -> Px { c.map(|(r, g, b)| { let f = |v: u8| (((v as usize * 100 + 127) / 255 * 255 + 50) / 100) as u8; (f(r), f(g), f(b)) }) }

    /// Every device px of the decoded stream == the grid px covering it (exact), or same hole mask (capped palette).
    pub fn check(grid: &[Vec<Px>], xb: &[usize], yb: &[usize], cap: usize, exact: bool) -> Vec<Vec<Px>> {
        let img = decode(&encode(grid, xb, yb, cap));
        assert_eq!((img[0].len(), img.len()), (xb[xb.len() - 1], yb[yb.len() - 1]));
        for (j, row) in grid.iter().enumerate() {
            for (i, c) in row.iter().enumerate() {
                for y in yb[j]..yb[j + 1] {
                    for x in xb[i]..xb[i + 1] {
                        if exact { assert_eq!(img[y][x], q(*c), "px {i},{j}"); } else { assert_eq!(img[y][x].is_none(), c.is_none()); }
                    }
                }
            }
        }
        img
    }

    fn lcg(st: &mut u32) -> u32 { *st = st.wrapping_mul(1103515245).wrapping_add(12345) & 0x7fff_ffff; *st >> 8 }
    /// The shared fixtures (same in python sixel.demo): a 23x11 grid of 40 colours + holes, a 40x30 grid of 1200 colours.
    fn fixtures() -> (Vec<Vec<Px>>, Vec<Vec<Px>>) {
        let mut st = 7u32;
        let cols: Vec<Rgb> = (0..40).map(|_| ((lcg(&mut st) % 256) as u8, (lcg(&mut st) % 256) as u8, (lcg(&mut st) % 256) as u8)).collect();
        let g = (0..11).map(|_| (0..23).map(|_| { let k = lcg(&mut st) % 41; cols.get(k as usize).copied() }).collect()).collect();
        let many = (0..30u32).map(|y| (0..40u32).map(|x| Some(((x * 5 % 256) as u8, (y * 9 % 256) as u8, ((x + y) % 256) as u8))).collect()).collect();
        (g, many)
    }

    #[test]
    fn replies_and_decision_table() {
        let p = parse("\x1b[?1;0;256S\x1b[6;20;10t\x1b[4;600;1200t\x1b[?61;4;6;7;14;21;22;23;24;28;32;42c", 120, 30);
        assert_eq!(p, Probe { answered: true, sixel: true, cell: Some((10, 20)), colors: Some(256) });
        assert_eq!(parse("\x1b[4;540;1080t\x1b[?62;4c", 120, 30).cell, Some((9, 18)), "14t fallback");
        assert_eq!(parse("\x1b[?64;1;2;6c", 80, 24), Probe { answered: true, sixel: false, cell: None, colors: None });
        assert!(!parse("\x1b[6;20;10t", 80, 24).answered, "no DA1 = no answer");
        assert!(!parse("\x1b[?4;6c", 80, 24).sixel && !parse("", 80, 24).sixel, "class 4 is not attribute 4");
        // the reply a real conhost gave on the build machine (no Sixel)
        assert!(!parse("\x1b[?61;1;6;7;21;22;23;24;28;32;42;52c", 120, 30).sixel);
        assert!(da1_done("\x1b[?1;0;256S\x1b[?61;4c") && !da1_done("\x1b[?1;0;256S\x1b[?61;4") && !da1_done("\x1b[?1;0;256S"));
        let yes = Probe { answered: true, sixel: true, cell: None, colors: None };
        assert_eq!(decide("auto", Some(yes), true), (Some((10, 20)), 256));
        assert_eq!(decide("auto", Some(yes), false), (None, 256), "no cell size off Windows -> half-blocks");
        assert_eq!(decide("auto", Some(Probe { cell: Some((9, 18)), ..yes }), false), (Some((9, 18)), 256));
        assert_eq!(decide("auto", Some(Probe { colors: Some(16), ..yes }), true), (None, 256), "16 registers -> half-blocks");
        assert_eq!(decide("halfblock", Some(Probe { cell: Some((9, 18)), ..yes }), true).0, None);
        assert_eq!(decide("sixel", None, true).0, None, "no terminal -> never");
        assert_eq!(decide("auto", Some(Probe { sixel: false, ..yes }), true).0, None);
        assert_eq!(decide("sixel", Some(Probe { answered: false, sixel: false, cell: None, colors: Some(16) }), false), (Some((10, 20)), 16));
        assert_eq!(decide("nonsense", Some(Probe { cell: Some((9, 18)), ..yes }), true).0, None);
    }

    #[test]
    fn encode_decodes_back() {
        let (g, many) = fixtures();
        check(&g, &edges(23, 5, 1, None), &edges(11, 5, 1, None), 256, true); // 5x5 device px per logical px (10x20 cells)
        check(&g, &edges(23, 9, 2, None), &edges(11, 18, 4, None), 256, true); // 9x18 cells: uneven 4/5-px columns and rows
        check(&g, &edges(23, 7, 1, Some(150)), &edges(11, 7, 1, Some(70)), 256, true); // cropped right + bottom
        check(&g, &edges(23, 1, 1, None), &edges(11, 1, 1, None), 256, true);
        let (xb, yb) = (edges(40, 2, 1, None), edges(30, 2, 1, None));
        let defs = |s: &str| s.matches(";2;").count();
        assert_eq!(defs(&encode(&many, &xb, &yb, 256)), 256, "palette capped");
        assert_eq!(defs(&encode(&many, &xb, &yb, 16)), 16);
        check(&many, &xb, &yb, 256, false);
    }

    /// The Rust and Python encoders emit the same bytes (length + FNV-1a of the stream, from python sixel.demo).
    #[test]
    fn same_bytes_as_python() {
        let (g, many) = fixtures();
        let sig = |s: String| (s.len(), crate::ui::hud::fnv1a32(&s));
        assert_eq!(sig(encode(&g, &edges(23, 5, 1, None), &edges(11, 5, 1, None), 256)), PY_SIG[0]);
        assert_eq!(sig(encode(&g, &edges(23, 9, 2, None), &edges(11, 18, 4, None), 256)), PY_SIG[1]);
        assert_eq!(sig(encode(&many, &edges(40, 2, 1, None), &edges(30, 2, 1, None), 256)), PY_SIG[2]);
        assert_eq!(sig(encode(&many, &edges(40, 2, 1, None), &edges(30, 2, 1, None), 16)), PY_SIG[3]);
    }
    const PY_SIG: [(usize, u32); 4] = [(4311, 356641783), (3811, 3679973620), (9291, 2106579516), (2097, 629158475)];

    #[test]
    fn painter_sends_only_changed_rows() {
        let mut pt = Painter::default();
        let (xb, yb) = (edges(8, 5, 1, None), edges(16, 5, 1, None)); // 4 cols x 4 rows of 10x20 cells
        let a: Vec<Vec<Px>> = vec![vec![Some((10, 20, 30)); 8]; 16];
        let first = pt.paint(2, 3, a.clone(), xb.clone(), yb.clone(), 20, 256);
        assert!(first.matches("\x1bP").count() == 1 && first.contains("\x1b[4;3H"), "first paint = one full image at the cell");
        assert_eq!(pt.paint(2, 3, a.clone(), xb.clone(), yb.clone(), 20, 256), "", "same pixels -> nothing sent");
        let mut b = a.clone();
        b[9][0] = Some((200, 0, 0)); // logical row 9 = device y 45..49 = cell row 2
        let part = pt.paint(2, 3, b.clone(), xb.clone(), yb.clone(), 20, 256);
        assert!(part.matches("\x1bP").count() == 1 && part.contains("\x1b[6;3H") && part.contains("\"1;1;40;20"), "one cell row re-sent");
        assert!(pt.paint(9, 3, b.clone(), xb.clone(), yb.clone(), 20, 256).contains("\"1;1;40;80"), "moved -> full image");
        let sent = (0..40).filter(|_| !pt.paint(9, 3, b.clone(), xb.clone(), yb.clone(), 20, 256).is_empty()).count();
        assert_eq!(sent, 40 / HEARTBEAT as usize, "heartbeat: a full re-send every {HEARTBEAT} paints");
    }

    #[test]
    fn layer_freezes_cells_and_reports_leaving_hd() {
        let area = Rect::new(1, 1, 4, 2);
        let mut buf = Buffer::empty(Rect::new(0, 0, 6, 4));
        let mut l = Layer { cell: Some((10, 20)), colors: 256, ..Default::default() };
        assert!(l.begin("k".into()));
        buf[(1, 1)].set_char('A');
        l.freeze(&buf, area, vec![(0, 0)]);
        let grid = || vec![vec![Some((1, 2, 3)); 8]; 8];
        assert!(l.due(1));
        l.queue(area, grid(), edges(8, 5, 1, None), edges(8, 5, 1, None));
        let (bytes, clear) = l.flush();
        assert!(bytes.contains("\x1b[2;2H") && !clear);
        buf[(1, 1)].set_char('B'); // the next frame's live cells...
        assert!(!l.begin("k".into()), "same text layer -> cells stay frozen");
        l.thaw(&mut buf, area);
        assert_eq!(buf[(1, 1)].symbol(), "A");
        assert!(!l.due(1) && l.due(2), "8 fps");
        assert_eq!(l.flush(), (String::new(), false));
        assert_eq!(l.flush(), (String::new(), true), "a frame without begin() = HD went off -> clear");
        assert_eq!(l.flush(), (String::new(), false));
        assert!(l.begin("k".into()), "back on -> cells re-rendered, full image");
    }
}
