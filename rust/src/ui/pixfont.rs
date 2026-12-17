//! 5x7 pixel font, the BOOKRPG: LOREBOUND logo, the drop cap and the parchment "book page" (Game UI v2 §2.1 / §2.3) — twin of
//! python rpgtui/ui/pixfont.py. Used by the title (logo, chapter page) and reused by stage 3 pages.
//! lpc-everywhere.md: the 3x5 font could not draw N / B / D cleanly; the logo sits on a dark plaque.
use crate::art::pixel_scene::{render_grid, Px};
use ratatui::{buffer::Buffer, layout::Rect, style::{Color, Modifier, Style}};

pub type Rgb = (u8, u8, u8);

/// 5x7 glyph rows top->bottom, '1' = pixel (the letters of LOREBOUND + BOOKRPG).
pub fn glyph(c: char) -> [&'static str; 7] {
    match c {
        'L' => ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
        'O' => ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
        'R' => ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
        'E' => ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
        'B' => ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
        'U' => ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
        'N' => ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
        'D' => ["11100", "10010", "10001", "10001", "10001", "10010", "11100"],
        'K' => ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
        'P' => ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
        'G' => ["01110", "10001", "10000", "10111", "10001", "10001", "01111"],
        ':' => ["00000", "01100", "01100", "00000", "01100", "01100", "00000"],
        _ => ["00000"; 7],
    }
}

/// The 3x5 "L" of the forge's wax seal (a 7x7 seal has no room for the 5x7 letter).
pub fn seal_l() -> [&'static str; 5] { ["100", "100", "100", "100", "111"] }

pub const GW: usize = 5;
pub const GH: usize = 7;
const SHADOW: Rgb = (0x12, 0x0b, 0x10);
/// The logo, two lines (one would be 107 px at 1x: wider than the HD title's ~100 px art).
pub const LOGO: [&str; 2] = ["BOOKRPG:", "LOREBOUND"];
const CREAM: Rgb = (0xf3, 0xe9, 0xd2);
const SHIMMER: Rgb = (0xff, 0xf7, 0xe0);
/// the logo's backing (lpc-everywhere.md: busy LPC places garbled the bare letters)
const PLAQUE: Rgb = (0x14, 0x0e, 0x1c);
const RED: Rgb = (0xc0, 0x39, 0x2b);

/// python pixfont.lerp: round(x + (y - x) t), round half to even.
pub fn lerp(a: Rgb, b: Rgb, t: f64) -> Rgb {
    let m = |x: u8, y: u8| (x as f64 + (y as f64 - x as f64) * t).round_ties_even() as u8;
    (m(a.0, b.0), m(a.1, b.1), m(a.2, b.2))
}

/// Logo size in px at `scale`: the widest line, lines 2 px x scale apart, + the 1-px drop shadow below.
pub fn logo_size(scale: usize) -> (usize, usize) {
    let n = LOGO.iter().map(|l| l.len()).max().unwrap_or(0);
    (n * GW * scale + n.saturating_sub(1) * scale, LOGO.len() * (GH + 2) * scale - 2 * scale + 1)
}

/// The logo (LOGO) at (x0, y0) in the 5x7 font on a dark plaque (85% ink over the scene, 2 px margin, 1-px border in
/// accent at 40%) so it reads on any place: per-letter gradient accent->cream, a 1-px drop shadow (+1, +1; scale > 1)
/// and a 3-px shimmer band (half-way to SHIMMER) sweeping left->right 1 px/frame (restarts every 80 frames).
pub fn draw_logo(px: &mut [Vec<Px>], x0: i64, y0: i64, scale: usize, accent: Rgb, frame: u64) {
    let (h, w) = (px.len() as i64, px.first().map_or(0, |r| r.len()) as i64);
    let (lw, lh) = (logo_size(scale).0 as i64, logo_size(scale).1 as i64);
    let edge = lerp(PLAQUE, accent, 0.4);
    for y in (y0 - 2).max(0)..(y0 + lh + 2).min(h) {
        for x in (x0 - 3).max(0)..(x0 + lw + 3).min(w) {
            let b = y == y0 - 2 || y == y0 + lh + 1 || x == x0 - 3 || x == x0 + lw + 2;
            let p = &mut px[y as usize][x as usize];
            *p = Some(if b { edge } else { p.map_or(PLAQUE, |c| lerp(c, PLAQUE, 0.85)) });
        }
    }
    let shim = (frame % 80) as usize;
    let mut lit: Vec<((i64, i64), Rgb)> = vec![]; // insertion order, later wins (python dict)
    // (glyph, x, y, colour): each line centred, its own accent->cream gradient
    let lw = lw as usize;
    let glyphs: Vec<(char, usize, usize, Rgb)> = LOGO.into_iter().enumerate().flat_map(|(li, line)| {
        let n = line.len();
        let lx0 = (lw - (n * (GW + 1) * scale - scale)) / 2;
        line.chars().enumerate().map(move |(i, ch)| (ch, lx0 + i * (GW + 1) * scale, li * (GH + 2) * scale, lerp(accent, CREAM, i as f64 / (n - 1) as f64)))
    }).collect();
    for (ch, lx, ly, col) in glyphs {
        for (r, row) in glyph(ch).iter().enumerate() {
            for (c, bit) in row.bytes().enumerate() {
                if bit != b'1' { continue; }
                for dy in 0..scale {
                    for dx in 0..scale {
                        let ox = lx + c * scale + dx;
                        let p = if shim <= ox && ox < shim + 3 { lerp(col, SHIMMER, 0.5) } else { col };
                        lit.push(((x0 + ox as i64, y0 + (ly + r * scale + dy) as i64), p));
                    }
                }
            }
        }
    }
    if scale > 1 { // 1-px strokes: the plaque is the contrast, a shadow only smears
        let on: std::collections::HashSet<(i64, i64)> = lit.iter().map(|l| l.0).collect();
        for &((x, y), _) in &lit {
            if !on.contains(&(x + 1, y + 1)) && (0..w).contains(&(x + 1)) && (0..h).contains(&(y + 1)) {
                px[(y + 1) as usize][(x + 1) as usize] = Some(SHADOW);
            }
        }
    }
    for ((x, y), c) in lit {
        if (0..w).contains(&x) && (0..h).contains(&y) { px[y as usize][x as usize] = Some(c); }
    }
}

/// The drop cap: the 5x7 "L" at `scale` in red straight on the parchment (None = page), height padded to even.
/// Its foot is the last cell row, where "OREBOUND" continues the word (the old boxed L read as "[L] OREBOUND").
pub fn drop_cap(scale: usize) -> Vec<Vec<Px>> {
    let mut g: Vec<Vec<Px>> = glyph('L').iter()
        .flat_map(|row| std::iter::repeat_n(row.bytes().flat_map(|b| std::iter::repeat_n((b == b'1').then_some(RED), scale)).collect::<Vec<Px>>(), scale))
        .collect();
    if g.len() % 2 == 1 { g.insert(0, vec![None; g[0].len()]); }
    g
}

// ------------------------------------------------------------------- parchment page
pub const PARCHMENT: Color = Color::Rgb(0xef, 0xe3, 0xc2);
pub const SPINE: Color = Color::Rgb(0xd8, 0xc9, 0xa2);
pub const INK: Color = Color::Rgb(0x3a, 0x26, 0x16);
pub const INK_RED: Color = Color::Rgb(0x8e, 0x2b, 0x20);
pub const RIBBON: Color = Color::Rgb(0xc0, 0x39, 0x2b);
pub const ORNAMENT: Color = Color::Rgb(0x8a, 0x6a, 0x3a);
pub const CHAPTERS: [(&str, &str); 4] = [("new", "I.   Begin a New Tale"), ("load", "II.  Continue the Story"),
    ("settings", "III. The Workshop"), ("quit", "IV.  Close the Book")];

/// Fill `r` with parchment and a 1-col spine on its left edge.
pub fn parchment(buf: &mut Buffer, r: Rect) {
    for y in r.top()..r.bottom() {
        for x in r.left()..r.right() {
            buf[(x, y)].reset();
            buf[(x, y)].set_char(' ').set_bg(if x == r.x { SPINE } else { PARCHMENT }).set_fg(INK);
        }
    }
}

/// Where things go on the page (twin of python pixfont.page_layout). Full page: content block vertically centred,
/// drop cap scale 2 (1 when the page is < 22 rows). Band (7 rows): cap scale 1 at left, chapters to the right.
pub struct PageLayout {
    pub cap: Vec<Vec<Px>>,
    pub cx: u16,
    pub cy: u16,
    pub word: (u16, u16),
    pub sub: (u16, u16),
    /// band: the ornament's cell; full page: None (orn_y)
    pub orn: Option<(u16, u16)>,
    pub chx: u16,
    pub chy: [u16; 4],
    pub orn_y: u16,
}

pub fn page_layout(w: u16, h: u16, band: bool) -> PageLayout {
    if band {
        let cap = drop_cap(1);
        let (cx, cy) = (2u16, 0u16);
        let tx = cx + cap[0].len() as u16;
        let chx = 26 + w.saturating_sub(2 + 26 + 23) / 2;
        let rows = cap.len() as u16 / 2;
        return PageLayout { cx, cy, word: (tx, cy + rows - 1), sub: (tx, cy + rows), orn: Some((tx, cy + 1)), chx, chy: [0, 2, 4, 6], orn_y: 0, cap };
    }
    let cap = drop_cap(if h >= 22 { 2 } else { 1 });
    let rows = cap.len() as u16 / 2;
    let n = rows + 11; // cap, subtitle, gap, chapters, gap, ornament
    let cy = h.saturating_sub(n) / 2;
    let chy0 = cy + rows + 2;
    let cw = 1 + cap[0].len() as u16;
    PageLayout { cx: 1, cy, word: (cw, cy + rows - 1), sub: (cw, cy + rows), orn: None, chx: 1, chy: [chy0, chy0 + 2, chy0 + 4, chy0 + 6],
        orn_y: (chy0 + 7).max((chy0 + 8).min(h.saturating_sub(1))), cap }
}

/// The parchment chapter menu into `r` (twin of python pixfont.page): spine, drop cap + OREBOUND on its foot, the
/// subtitle, the 4 chapters (the picked one dark red + bold), the ribbon at the picked one, the ornament.
pub fn page(buf: &mut Buffer, r: Rect, sel: usize, band: bool) {
    parchment(buf, r);
    let (w, h) = (r.width, r.height);
    let l = page_layout(w, h, band);
    let rows = (l.cap.len() / 2) as u16;
    render_grid(l.cap.clone(), &[], 0, Rect::new(r.x + l.cx, r.y + l.cy, (l.cap[0].len() as u16).min(w.saturating_sub(l.cx)), rows.min(h.saturating_sub(l.cy))).intersection(r), buf);
    let put = |buf: &mut Buffer, (x, y): (u16, u16), s: &str, st: Style| {
        if y < h && x < w { buf.set_stringn(r.x + x, r.y + y, s, (w - x) as usize, st); }
    };
    put(buf, l.word, "OREBOUND", Style::default().fg(INK_RED).add_modifier(Modifier::BOLD));
    put(buf, l.sub, "a text RPG", Style::default().fg(ORNAMENT).add_modifier(Modifier::ITALIC));
    for (i, ((_, label), y)) in CHAPTERS.iter().zip(l.chy).enumerate() {
        let st = if i == sel { Style::default().fg(INK_RED).add_modifier(Modifier::BOLD) } else { Style::default().fg(INK) };
        put(buf, (l.chx, y), label, st);
    }
    let y = l.chy[sel.min(3)];
    for yy in [y, y + 1] {
        for xx in w.saturating_sub(2)..w {
            if yy < h { buf[(r.x + xx, r.y + yy)].set_char(' ').set_bg(RIBBON); }
        }
    }
    let orn = l.orn.unwrap_or((l.chx + (23 - 5) / 2, l.orn_y));
    put(buf, orn, "~ ❦ ~", Style::default().fg(ORNAMENT));
}

/// Mouse row -> chapter index (its row or the blank row under it).
pub fn chapter_at(w: u16, h: u16, band: bool, y: u16) -> Option<usize> {
    page_layout(w, h, band).chy.iter().position(|&cy| cy <= y && y <= cy + 1)
}

#[cfg(test)]
mod tests {
    use super::*;
    /// python pixfont.demo twin.
    #[test]
    fn logo_cap_page() {
        assert_eq!((logo_size(2), logo_size(1)), ((106, 33), (53, 17)));
        let mut px: Vec<Vec<Px>> = vec![vec![None; 112]; 40];
        draw_logo(&mut px, 2, 1, 2, (255, 0, 0), 200);
        let edge = lerp(PLAQUE, (255, 0, 0), 0.4);
        let lit = px.iter().flatten().filter(|p| !matches!(p, None) && **p != Some(SHADOW) && **p != Some(PLAQUE) && **p != Some(edge)).count();
        let ones: usize = LOGO.concat().chars().map(|c| glyph(c).iter().map(|r| r.matches('1').count()).sum::<usize>()).sum();
        assert!(lit == 4 * ones && px.iter().flatten().any(|p| *p == Some(SHADOW)));
        let cap = drop_cap(2);
        assert!((cap[0].len(), cap.len()) == (10, 14) && cap[0][0] == Some(RED) && cap[0][2].is_none() && cap[13][9] == Some(RED));
        assert!((drop_cap(1)[0].len(), drop_cap(1).len()) == (5, 8) && drop_cap(1)[7][4] == Some(RED)); // foot on the last row
        let mut e: Vec<Vec<Px>> = vec![vec![Some((9, 9, 9)); 120]; 20];
        draw_logo(&mut e, 6, 3, 2, (255, 0, 0), 200);
        assert!(e[1][3] == Some(edge) && e[2][4] == Some(lerp((9, 9, 9), PLAQUE, 0.85)));
        for (w, h, band) in [(26u16, 36u16, false), (26, 16, false), (80, 7, true), (60, 7, true)] {
            let r = Rect::new(0, 0, w, h);
            let mut buf = Buffer::empty(r);
            page(&mut buf, r, 1, band);
            let text: String = (0..h).map(|y| (0..w).map(|x| buf[(x, y)].symbol().to_string()).collect::<String>() + "\n").collect();
            assert!(text.contains("II.  Continue the Story") && text.contains("OREBOUND") && text.contains("~ ❦ ~"), "{w}x{h}\n{text}");
            let l = page_layout(w, h, band);
            assert_eq!(chapter_at(w, h, band, l.chy[2]), Some(2));
            assert_eq!(l.word, (l.cx + l.cap[0].len() as u16, l.cy + l.cap.len() as u16 / 2 - 1), "OREBOUND on the L's foot");
        }
    }
}
