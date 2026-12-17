//! Terminal cells -> pixels: the TUI's screens (hosted by tuihost.rs) drawn in a wx panel. Twin of
//! gui/python/lorebound_gui/cells.py: box lines, block / quadrant / shade chars drawn by code; every other char by wx
//! (skin.cpp lb_glyph = the Python glyph's wx calls). A cell = (text, fg, bg, bold, dim, width); a wide char's next
//! cell is None.
use std::cell::RefCell;
use std::collections::HashMap;
use std::ffi::CString;

pub const CW: usize = 8;
pub const CH: usize = 16;
const FONT_PX: i32 = 15;
const CX: i64 = 3;
const CY: i64 = 7;

pub type Rgb = (u8, u8, u8);
#[derive(Clone, PartialEq, Eq, Hash, Debug)]
pub struct Cell { pub ch: String, pub fg: Rgb, pub bg: Rgb, pub bold: bool, pub dim: bool, pub n: usize }

extern "C" {
    fn lb_glyph(utf8: *const std::ffi::c_char, bold: i32, w: i32, h: i32, px: i32, fg: u32, bg: u32, out: *mut u8) -> i32;
}

const ARMS: [&str; 11] = ["0101", "1010", "0110", "0011", "1100", "1001", "1110", "1011", "0111", "1101", "1111"];

/// (n, e, s, w) weights of a box char: 1 light, 2 heavy, 3 double.
fn box_arms(c: char) -> Option<[i64; 4]> {
    let arms = |a: &str, wt: i64| { let b = a.as_bytes(); [0, 1, 2, 3].map(|i| wt * (b[i] - b'0') as i64) };
    for (chars, wt) in [("─│┌┐└┘├┤┬┴┼", 1), ("━┃┏┓┗┛┣┫┳┻╋", 2), ("═║╔╗╚╝╠╣╦╩╬", 3)] {
        if let Some(i) = chars.chars().position(|x| x == c) { return Some(arms(ARMS[i], wt)); }
    }
    let extra = ["0110", "0011", "1100", "1001", "0001", "1000", "0100", "0010"];
    "╭╮╰╯╴╵╶╷".chars().position(|x| x == c).map(|i| arms(extra[i], 1))
}

const QUAD: [(char, &str); 15] = [('▘', "1000"), ('▝', "0100"), ('▖', "0010"), ('▗', "0001"), ('▚', "1001"), ('▞', "0110"),
    ('▛', "1110"), ('▜', "1101"), ('▙', "1011"), ('▟', "0111"), ('▀', "1100"), ('▄', "0011"), ('▌', "1010"), ('▐', "0101"), ('█', "1111")];
const LOWER: &str = "▁▂▃▄▅▆▇";
const LEFT: &str = "▏▎▍▌▋▊▉";

/// Is pixel (x, y) of a code-drawn char lit? None = not code-drawn.
fn mask(c: char) -> Option<Box<dyn Fn(i64, i64) -> bool>> {
    let (cw, ch) = (CW as i64, CH as i64);
    if let Some(&(_, q)) = QUAD.iter().find(|(k, _)| *k == c) {
        let q = q.as_bytes();
        return Some(Box::new(move |x, y| q[(if y >= ch / 2 { 2 } else { 0 }) + (if x >= cw / 2 { 1 } else { 0 })] == b'1'));
    }
    if let Some(i) = LOWER.chars().position(|x| x == c) { let k = i as i64 + 1; return Some(Box::new(move |_, y| y >= ch - k * ch / 8)); }
    if let Some(i) = LEFT.chars().position(|x| x == c) { let k = i as i64 + 1; return Some(Box::new(move |x, _| x < k * cw / 8)); }
    match c {
        '▔' => return Some(Box::new(move |_, y| y < ch / 8)),
        '▕' => return Some(Box::new(move |x, _| x >= cw - cw / 8)),
        '░' => return Some(Box::new(|x, y| x % 2 == 0 && y % 2 == 0)),
        '▒' => return Some(Box::new(|x, y| (x + y) % 2 == 0)),
        '▓' => return Some(Box::new(|x, y| !(x % 2 == 1 && y % 2 == 1))),
        _ => {}
    }
    let [n, e, s, w] = box_arms(c)?;
    Some(Box::new(move |x, y| {
        for (wt, horiz, lo, hi) in [(w, true, 0, CX), (e, true, CX, cw - 1), (n, false, 0, CY), (s, false, CY, ch - 1)] {
            if wt == 0 { continue; }
            let (a, b) = if horiz { (x, y) } else { (y, x) };
            let cc = if horiz { CY } else { CX };
            let hit = if wt == 3 { (b == cc - 2 || b == cc + 2) && lo - 2 <= a && a <= hi + 2 } else { cc <= b && b < cc + wt && lo <= a && a <= hi + (wt - 1) };
            if hit { return true; }
        }
        false
    }))
}

type Glyph = Vec<Vec<u8>>; // CH rows of RGB bytes
thread_local! {
    static GLYPHS: RefCell<HashMap<(String, Rgb, Rgb, bool, usize), std::rc::Rc<Glyph>>> = RefCell::default();
    static ROWS: RefCell<HashMap<Vec<Option<Cell>>, std::rc::Rc<Vec<u8>>>> = RefCell::default();
}

fn glyph(ch: &str, fg: Rgb, bg: Rgb, bold: bool, n: usize) -> std::rc::Rc<Glyph> {
    let k = (ch.to_string(), fg, bg, bold, n);
    if let Some(g) = GLYPHS.with(|m| m.borrow().get(&k).cloned()) { return g; }
    let w = n * CW;
    let one = { let mut it = ch.chars(); match (it.next(), it.next()) { (Some(c), None) => Some(c), _ => None } };
    let m = one.filter(|&c| c != ' ').and_then(mask);
    let g: Glyph = if ch == " " || m.is_some() {
        (0..CH as i64).map(|y| (0..w as i64).flat_map(|x| { let (r, g, b) = if m.as_ref().is_some_and(|m| m(x, y)) { fg } else { bg }; [r, g, b] }).collect()).collect()
    } else {
        let mut out = vec![0u8; w * CH * 3];
        let c = CString::new(ch.replace('\0', " ")).unwrap_or_default();
        let u = |c: Rgb| ((c.0 as u32) << 16) | ((c.1 as u32) << 8) | c.2 as u32;
        unsafe { lb_glyph(c.as_ptr(), bold as i32, w as i32, CH as i32, FONT_PX, u(fg), u(bg), out.as_mut_ptr()) };
        out.chunks(w * 3).map(|r| r.to_vec()).collect()
    };
    let g = std::rc::Rc::new(g);
    GLYPHS.with(|m| { let mut m = m.borrow_mut(); if m.len() > 20000 { m.clear(); } m.insert(k, g.clone()); });
    g
}

/// Rows of cells -> (RGB bytes, w px, h px).
pub fn render(cells: &[Vec<Option<Cell>>]) -> (Vec<u8>, usize, usize) {
    let cols = cells.first().map_or(0, |r| r.len());
    let mut out = Vec::with_capacity(cols * CW * cells.len() * CH * 3);
    for row in cells {
        let hit = ROWS.with(|m| m.borrow().get(row).cloned());
        let px = hit.unwrap_or_else(|| {
            let gs: Vec<_> = row.iter().flatten().map(|c| {
                let fg = if c.dim { (((c.fg.0 as u16 + c.bg.0 as u16) / 2) as u8, ((c.fg.1 as u16 + c.bg.1 as u16) / 2) as u8, ((c.fg.2 as u16 + c.bg.2 as u16) / 2) as u8) } else { c.fg };
                glyph(&c.ch, fg, c.bg, c.bold, c.n)
            }).collect();
            let mut px = Vec::with_capacity(cols * CW * CH * 3);
            for y in 0..CH { for g in &gs { px.extend_from_slice(&g[y]); } }
            let px = std::rc::Rc::new(px);
            ROWS.with(|m| { let mut m = m.borrow_mut(); if m.len() > 4000 { m.clear(); } m.insert(row.clone(), px.clone()); });
            px
        });
        out.extend_from_slice(&px);
    }
    (out, cols * CW, cells.len() * CH)
}
