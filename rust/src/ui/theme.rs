//! 16-bit look shared by every screen — Rust twin of python/rpgtui/ui/theme.py.
//! Warm dark base (the BookRPG site palette), heavy window frames like an SNES RPG menu,
//! and an accent taken from the current world's own sprite palette.
use ratatui::prelude::*;
use ratatui::widgets::{Block, BorderType, Borders, Padding};

#[derive(Clone, Copy)]
pub struct Theme {
    pub bg: Color,
    pub panel: Color,
    pub panel_hi: Color,
    pub frame: Color,
    /// bevel (lpc-ui.md): light edge = top row + left column, shadow edge = right column + bottom row
    pub frame_hi: Color,
    pub frame_lo: Color,
    pub text: Color,
    pub muted: Color,
    pub bad: Color,
    pub accent: Color,
    pub accent_dim: Color,
    /// focused bevel's shadow edge (accent x0.28, twin of python lb-accent-lo)
    pub accent_lo: Color,
    /// spoken lines: text pulled 45% toward the accent (twin of python lb-dialogue)
    pub dialogue: Color,
}

const fn rgb(h: u32) -> Color {
    Color::Rgb((h >> 16) as u8, (h >> 8) as u8, h as u8)
}
pub const DEFAULT_ACCENT: (u8, u8, u8) = (0xff, 0xb3, 0x47); // BookRPG amber

/// Most vivid bright colour of a sprite palette (fallback: BookRPG amber).
pub fn accent_from(palette: &[(u8, u8, u8)]) -> (u8, u8, u8) {
    let mut best = (DEFAULT_ACCENT, 0.0f32);
    for &(r, g, b) in palette {
        let (mx, mn) = (r.max(g).max(b) as f32 / 255.0, r.min(g).min(b) as f32 / 255.0);
        let s = if mx > 0.0 { (mx - mn) / mx } else { 0.0 };
        if mx >= 0.55 && s * mx > best.1 {
            best = ((r, g, b), s * mx);
        }
    }
    best.0
}

impl Theme {
    pub fn new(accent: (u8, u8, u8)) -> Self {
        let (r, g, b) = accent;
        let d = |c: u8| (c as f32 * 0.45) as u8;
        let lo = |c: u8| (c as f32 * 0.28) as u8;
        let mix = |t: u8, a: u8| (t as f32 + (a as f32 - t as f32) * 0.45) as u8;
        Theme {   // LPC warm wood/brass/parchment ramps — twin of python theme.BASE
            bg: rgb(0x120c08),
            panel: rgb(0x1e140d),
            panel_hi: rgb(0x2e1e12),
            frame: rgb(0x6b4628),
            frame_hi: rgb(0xc48a4c),
            frame_lo: rgb(0x3d2615),
            text: rgb(0xf3e6cf),
            muted: rgb(0xb39a7c),
            bad: rgb(0xe86a5a),
            accent: Color::Rgb(r, g, b),
            accent_dim: Color::Rgb(d(r), d(g), d(b)),
            accent_lo: Color::Rgb(lo(r), lo(g), lo(b)),
            dialogue: Color::Rgb(mix(0xf3, r), mix(0xe6, g), mix(0xcf, b)),
        }
    }

    /// Recolour a rendered window's border as a bevel, the way Textual draws per-side colours:
    /// top row (corners too) + left column light, right column + bottom row shadow.
    pub fn bevel(&self, buf: &mut Buffer, area: Rect, focused: bool) {
        let (hi, lo) = if focused { (self.accent, self.accent_lo) } else { (self.frame_hi, self.frame_lo) };
        let a = area.intersection(buf.area);
        if a.width < 2 || a.height < 2 {
            return;
        }
        let (x1, y1) = (a.right() - 1, a.bottom() - 1);
        let mut put = |x: u16, y: u16, c: Color| {
            if let Some(cell) = buf.cell_mut((x, y)) {
                cell.set_fg(c);
            }
        };
        for x in a.x..=x1 {
            put(x, a.y, hi);
            put(x, y1, lo);
        }
        for y in a.y + 1..y1 {
            put(a.x, y, hi);
            put(x1, y, lo);
        }
    }
    pub fn for_palette(palette: &[(u8, u8, u8)]) -> Self {
        Self::new(accent_from(palette))
    }

    /// An LPC window: quadrant slab border (▛▀▜▌▐▙▄▟; accent when focused), accent title, muted
    /// subtitle. Call `bevel` on the same area after rendering for the light/shadow edges.
    pub fn window<'a>(&self, title: &'a str, focused: bool) -> Block<'a> {
        Block::default()
            .borders(Borders::ALL)
            .border_type(BorderType::QuadrantOutside)
            .border_style(Style::default().fg(if focused { self.accent } else { self.frame }))
            .title(Span::styled(format!(" {title} "), Style::default().fg(self.accent).add_modifier(Modifier::BOLD)))
            .style(Style::default().bg(self.panel).fg(self.text))
            .padding(Padding::horizontal(1))
    }
    pub fn hint<'a>(&self, block: Block<'a>, hint: &'a str) -> Block<'a> {
        block.title_bottom(Line::from(Span::styled(format!(" {hint} "), Style::default().fg(self.muted))).right_aligned())
    }
    pub fn base(&self) -> Style {
        Style::default().bg(self.bg).fg(self.text)
    }
    pub fn muted(&self) -> Style {
        Style::default().fg(self.muted)
    }
    pub fn label(&self) -> Style {
        Style::default().fg(self.accent).add_modifier(Modifier::BOLD)
    }
    pub fn selected(&self) -> Style {
        Style::default().bg(self.accent).fg(self.bg).add_modifier(Modifier::BOLD)
    }
    /// `◆ BOOKRPG ▸ TITLE   sub` top bar
    pub fn banner(&self, title: &str, sub: &str) -> Line<'static> {
        let mut v = vec![
            Span::styled(" ◆ ", Style::default().fg(self.accent).add_modifier(Modifier::BOLD)),
            Span::styled("BOOKRPG",Style::default().fg(self.text).add_modifier(Modifier::BOLD)),
        ];
        if !title.is_empty() {
            v.push(Span::styled("  ▸  ", self.muted()));
            v.push(Span::styled(title.to_uppercase(), Style::default().fg(self.text).add_modifier(Modifier::BOLD)));
        }
        if !sub.is_empty() {
            v.push(Span::styled(format!("   {sub}"), self.muted()));
        }
        Line::from(v)
    }
    /// bottom key-hint bar: [key] label pairs (cells = pointer::bar_spans)
    pub fn keys(&self, pairs: &[(&str, &str)]) -> Line<'static> {
        let mut v = Vec::new();
        for (k, label) in pairs {
            v.push(Span::styled(format!(" {k} "), Style::default().bg(self.accent).fg(self.bg).add_modifier(Modifier::BOLD)));
            v.push(Span::styled(if label.is_empty() { " ".to_string() } else { format!(" {label}  ") }, self.muted()));
        }
        Line::from(v)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn accent_picks_vivid_or_default() {
        assert_eq!(accent_from(&[(20, 20, 20), (0, 240, 255), (200, 200, 200)]), (0, 240, 255));
        assert_eq!(accent_from(&[(20, 20, 20), (200, 200, 200)]), DEFAULT_ACCENT);
    }
    #[test]
    fn bevel_lights_top_left_shades_bottom_right() {
        let t = Theme::new(DEFAULT_ACCENT);
        let mut buf = Buffer::empty(Rect::new(0, 0, 5, 4));
        t.bevel(&mut buf, Rect::new(0, 0, 5, 4), false);
        let fg = |x, y| buf.cell((x, y)).unwrap().fg;
        assert_eq!((fg(0, 0), fg(4, 0), fg(0, 2)), (t.frame_hi, t.frame_hi, t.frame_hi));
        assert_eq!((fg(4, 2), fg(0, 3), fg(4, 3)), (t.frame_lo, t.frame_lo, t.frame_lo));
        assert_eq!(fg(2, 2), Color::Reset);
    }
}
