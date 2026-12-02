//! The MERCHANT screen (/shop, /buy with no ware): docs/features/ui-merchant-skilltree-design.md section 2.1.
//! KEEPER (the merchant's LPC figure 1x, persona / MBTI / standing chips, mood meter, last reaction, memory) | WARES
//! (every ware: its LPC layer as an icon, else the bag icon; price band floor / haggled / asking, haggle rounds, coins
//! before -> after, sold-out restock) | TRY ON (NOW vs WITH IT at 1x via FigView, CHANGES, DRESS).
//! Numbers come from social::shop::view_model; enter / h / s hand /buy /haggle /sell back to the app (Out::Cmd), which
//! runs them as typed and answers with `done(note)`: the screen never invents a price. 80 cols: one panel, tab cycles.
//! Twin: python rpgtui/art/shopui.py.
use crate::art::lookui::{FigView, Out};
use crate::art::{assetui, lpc, lpc_look as l};
use crate::social::{shop, trade};
use crate::ui::{hud, pointer, theme::Theme};
use crossterm::event::{KeyCode, KeyEvent, KeyModifiers, MouseEvent};
use ratatui::prelude::*;
use ratatui::widgets::{Block, Clear, Paragraph};
use serde_json::{json, Value};
use std::cell::{Cell, RefCell};
use std::path::{Path, PathBuf};
use std::time::Instant;

pub const PANELS: [&str; 3] = ["WARES", "TRY ON", "KEEPER"]; // 80-col tab order
/// (tab, classes); None = goods = every other class
const KINDS: [(&str, Option<&[&str]>); 5] = [("ALL", Some(&[])), ("armour", Some(&["armor"])), ("weapons", Some(&["weapon"])),
    ("clothes", Some(&["clothing"])), ("goods", None)];
pub const KEYS: [(&str, &str); 8] = [("←↑↓→", "ware"), ("tab", "panel"), ("enter", "buy"), ("h", "haggle"), ("t", "try on"),
    ("v", "pose"), ("s", "sell"), ("esc", "back")];
pub const KEYS_80: [(&str, &str); 5] = [("↑↓", "ware"), ("enter", "buy"), ("h", "haggle"), ("tab", "panel"), ("esc", "back")];
const TILE_W: usize = 19;
const TILE_H: usize = 12;
const GOOD: Color = Color::Rgb(0x8f, 0xd1, 0x8a); // python $lb-good
const WARN: Color = Color::Rgb(0xe8, 0xb8, 0x4a);
const DOUBLE_MS: u128 = 450;

/// situation -> (LPC row, frames, ms per frame), played once
fn react(sit: &str) -> Option<(&'static str, u128, u128)> {
    match sit {
        "big_buy" | "haggle_win" | "haggle_big_win" => Some(("emote", 3, 250)),
        "haggle_soured" => Some(("hurt", 1, 500)),
        _ => None,
    }
}

/// floor ├──◆──●──┤ base on n cells: ◆ = today's haggled price, ● = asking (the design's price band).
pub fn band_line(floor: i64, haggled: Option<i64>, asking: i64, base: i64, n: usize) -> String {
    let span = (base - floor).max(1);
    let mut cells = vec!['─'; n];
    let pos = |v: i64| ((v - floor) * (n as i64 - 1)).div_euclid(span).clamp(0, n as i64 - 1) as usize;
    cells[pos(asking)] = '●';
    if let Some(h) = haggled {
        cells[pos(h)] = '◆';
    }
    format!("├{}┤", cells.into_iter().collect::<String>())
}

/// The keeper 1x: the frame cut to its edges, max_w wide around the centre, head kept, feet cut below max_h px
/// (the Title surface's head-down rule; never scaled). Height made even.
pub fn keeper_px(spec: &Value, row: &str, col: usize, max_w: usize, max_h: usize) -> Vec<Vec<l::Cell>> {
    let sp: lpc::Spec = serde_json::from_value(json!({"body_type": spec["body_type"], "parts": spec["parts"]}))
        .unwrap_or(lpc::Spec { body_type: "male".into(), parts: vec![] });
    let f = lpc::frame(&sp, row, "down", col);
    let rows: Vec<Vec<l::Cell>> = f.chunks(64).map(|r| r.iter().map(|c| (c[3] >= 128).then_some((c[0], c[1], c[2]))).collect()).collect();
    let mut px = l::bbox(&rows);
    if px[0].len() > max_w {
        let k = (px[0].len() - max_w) / 2;
        px = px.into_iter().map(|r| r[k..k + max_w].to_vec()).collect();
    }
    px.truncate(max_h);
    let n = px.len() - px.len() % 2;
    px.truncate(n);
    px
}

fn cut(s: &str, n: usize) -> String { s.chars().take(n).collect() }
fn pad(s: &str, n: usize) -> String { format!("{:<n$}", cut(s, n)) }
fn st(fg: Color) -> Style { Style::default().fg(fg) }

/// One drawn row of a panel: text spans, plus an icon's half-block row painted at a column.
#[derive(Default)]
struct Row { spans: Vec<Span<'static>>, icons: Vec<(usize, Vec<Vec<l::Cell>>)> }
impl Row {
    fn text(s: impl Into<String>, style: Style) -> Row { Row { spans: vec![Span::styled(s.into(), style)], icons: vec![] } }
    fn push(&mut self, s: impl Into<String>, style: Style) -> &mut Self { self.spans.push(Span::styled(s.into(), style)); self }
    fn width(&self) -> usize { self.spans.iter().map(|s| s.content.chars().count()).sum() }
}

pub struct ShopScreen {
    pub game: PathBuf,
    hero: Value,
    gear: Vec<Value>,
    rows: Option<l::Rows>,
    rating: String,
    now: Option<i64>,
    pub mid: Option<String>,
    pub sel: usize,
    pub kind: usize,
    pub panel: usize,
    pub qty: i64,
    pub selling: bool,
    pub show_now: bool,
    pub last: String,
    pub speech: String,
    pub vm: Value,
    pub items: Vec<Value>,
    anim: Option<(String, Instant)>,
    /// the command handed to the app (Out::Cmd) and the merchant's last situation before it
    pending: Option<String>,
    fig: RefCell<FigView>,
    fig_sig: RefCell<String>,
    /// wares panel content origin + click targets (x0, y0, x1, y1, ware index), set by draw
    ware_at: Cell<Rect>,
    hits: RefCell<Vec<(usize, usize, usize, usize, usize)>>,
    width: Cell<u16>,
    click: Option<(usize, Instant)>,
}

impl ShopScreen {
    /// hero = the hero's spec as on the band (lpc_look::dress); mid = the merchant (None: the first here); now = a
    /// fixed clock (tests / renders).
    pub fn new(game: &Path, hero: Value, gear: Vec<Value>, rows: Option<l::Rows>, rating: &str, mid: Option<&str>, now: Option<i64>) -> ShopScreen {
        let mids = shop::merchants_here(game);
        let mid = mid.filter(|m| mids.iter().any(|x| x == m)).map(str::to_string).or_else(|| mids.first().cloned());
        let speech = mid.as_ref().map(|m| crate::social::merchant::react(game, m, &json!({"kind": "greet"}), now))
            .and_then(|r| r["speech"].as_str().map(str::to_string)).unwrap_or_default();
        let mut s = ShopScreen { game: game.to_path_buf(), hero, gear, rows, rating: rating.into(), now, mid, sel: 0, kind: 0, panel: 0,
            qty: 1, selling: false, show_now: false, last: String::new(), speech, vm: Value::Null, items: vec![], anim: None, pending: None,
            fig: RefCell::new(FigView::new()), fig_sig: RefCell::new(String::new()), ware_at: Cell::new(Rect::default()),
            hits: RefCell::new(vec![]), width: Cell::new(160), click: None };
        s.load();
        s
    }

    // ------------------------------------------------------------ data
    pub fn load(&mut self) {
        self.vm = self.mid.as_ref().map_or(Value::Null, |m| shop::view_model(&self.game, m, self.now));
        self.items = self.filter();
        self.sel = self.sel.min(self.items.len().saturating_sub(1));
    }

    fn filter(&self) -> Vec<Value> {
        let (Some(mid), false) = (self.mid.as_ref(), self.vm.is_null()) else { return vec![] };
        if self.selling {
            let stock = self.vm["wares"].as_array().cloned().unwrap_or_default();
            return crate::items::charsheet::parse(&self.game).items.into_iter().filter_map(|it| {
                let (_, price) = trade::sell_offer(&self.game, mid, &it.item, &it.kind, self.now).ok()?;
                let grade = stock.iter().find(|w| w["name"].as_str().is_some_and(|n| n.eq_ignore_ascii_case(&it.item)))
                    .and_then(|w| w["grade"].as_str().map(str::to_string)).unwrap_or_else(|| trade::grades()[0].clone());
                Some(json!({"name": it.item, "class": it.kind, "grade": grade, "qty": it.qty.max(1), "offer": price}))
            }).collect();
        }
        let known: Vec<&str> = KINDS.iter().flat_map(|(_, c)| c.unwrap_or(&[]).iter().copied()).collect();
        let cls = KINDS[self.kind].1;
        self.vm["wares"].as_array().into_iter().flatten().filter(|w| {
            let c = w["class"].as_str().unwrap_or("");
            match cls { Some([]) => true, Some(cs) => cs.contains(&c), None => !known.contains(&c) }
        }).cloned().collect()
    }

    pub fn ware(&self) -> Option<&Value> { self.items.get(self.sel) }

    fn today(w: &Value) -> i64 { w["haggled"].as_i64().unwrap_or_else(|| w["price"].as_i64().unwrap_or(0)) }

    fn it(w: &Value) -> Value { json!({"name": w["name"], "kind": w["class"], "grade": w["grade"]}) }

    fn bt(&self) -> String { self.hero["body_type"].as_str().unwrap_or("male").to_string() }

    // ------------------------------------------------------------ keys / mouse / app results
    pub fn key(&mut self, k: KeyEvent) -> Out {
        let back = k.modifiers.contains(KeyModifiers::SHIFT);
        match k.code {
            KeyCode::Esc => return Out::Close,
            KeyCode::Up => self.step(0, -1),
            KeyCode::Down => self.step(0, 1),
            KeyCode::Left => self.step(-1, 0),
            KeyCode::Right => self.step(1, 0),
            KeyCode::Tab => self.panel = (self.panel + if back { 2 } else { 1 }) % 3,
            KeyCode::BackTab => self.panel = (self.panel + 2) % 3,
            KeyCode::Enter => return self.buy(),
            KeyCode::Char('h') => if let Some(w) = self.ware().filter(|_| !self.selling) {
                return self.cmd(format!("/haggle {}", w["name"].as_str().unwrap_or("")));
            },
            KeyCode::Char('t') => self.fig.borrow_mut().pinned = true,
            KeyCode::Char('v') => self.fig.borrow_mut().step_pose(),
            KeyCode::Char('n') => self.show_now = !self.show_now,
            KeyCode::Char('+') | KeyCode::Char('=') => self.add_qty(1),
            KeyCode::Char('-') => self.add_qty(-1),
            KeyCode::Char('s') => {
                (self.selling, self.sel, self.qty) = (!self.selling, 0, 1);
                self.load();
            }
            KeyCode::Char(c @ '1'..='5') => {
                (self.kind, self.selling, self.sel) = (c as usize - '1' as usize, false, 0);
                self.load();
            }
            _ => {}
        }
        Out::None
    }

    /// Click a tile / row = select; a second click on the selected one = buy; the wheel moves.
    pub fn mouse(&mut self, m: &MouseEvent) -> Out {
        match pointer::act(m) {
            Some(pointer::Act::Wheel(_, _, d)) => self.step(0, d.signum() as i64),
            Some(pointer::Act::Click(x, y)) => {
                let r = self.ware_at.get();
                if !pointer::inside(r, x, y) { return Out::None; }
                let (cx, cy) = ((x - r.x) as usize, (y - r.y) as usize);
                let Some(hit) = self.hits.borrow().iter().find(|h| h.0 <= cx && cx < h.2 && h.1 <= cy && cy < h.3).map(|h| h.4) else { return Out::None };
                let double = self.click.is_some_and(|(i, t)| i == hit && t.elapsed().as_millis() < DOUBLE_MS);
                self.click = Some((hit, Instant::now()));
                if hit == self.sel && double {
                    self.click = None;
                    return self.buy();
                }
                (self.sel, self.qty) = (hit, 1);
            }
            None => {}
        }
        Out::None
    }

    fn step(&mut self, dx: i64, dy: i64) {
        if self.items.is_empty() { return; }
        let per = if self.width.get() >= 120 { 3 } else { 1 };
        let step = if per > 1 { dx + dy * per } else { dx + dy };
        self.sel = (self.sel as i64 + step).clamp(0, self.items.len() as i64 - 1) as usize;
        self.qty = 1;
    }

    fn add_qty(&mut self, d: i64) {
        if let Some(w) = self.ware() {
            let max = w["qty"].as_i64().filter(|q| *q > 0).unwrap_or(1);
            self.qty = (self.qty + d).clamp(1, max.max(1));
        }
    }

    fn buy(&mut self) -> Out {
        let Some(w) = self.ware() else { return Out::None };
        let name = w["name"].as_str().unwrap_or("").to_string();
        self.cmd(format!("/{} {name} {}", if self.selling { "sell" } else { "buy" }, self.qty))
    }

    fn cmd(&mut self, text: String) -> Out {
        let before = self.last_sit();
        self.pending = Some(before);
        Out::Cmd(text)
    }

    fn last_sit(&self) -> String {
        let (Some(save), Some(mid)) = (trade::db(&self.game), self.mid.as_ref()) else { return String::new() };
        let sit = crate::social::merchant::mood(&save.con(), mid).last_sit;
        sit
    }

    /// The app ran the Out::Cmd text (its own typed-command path): note = the result note or the error. The keeper
    /// reacts with the stored situation; a quoted line in the note becomes the speech.
    pub fn done(&mut self, note: &str) {
        self.last = note.to_string();
        let before = self.pending.take().unwrap_or_default();
        let sit = self.last_sit();
        if sit != before || react(&sit).is_some() {
            self.anim = react(&sit).map(|_| (sit, Instant::now()));
        }
        let text: Vec<&str> = note.split('\n').filter(|l| !l.starts_with("[trade]")).collect();
        if let Some(s) = quoted(&text.join("\n")).pop() {
            self.speech = s;
        }
        self.load();
    }

    fn anim_frame(&self) -> Option<(&'static str, usize)> {
        let (sit, t0) = self.anim.as_ref()?;
        let (row, n, dt) = react(sit)?;
        let k = t0.elapsed().as_millis() / dt;
        (k < n).then_some((row, k as usize))
    }


    // ------------------------------------------------------------ draw
    pub fn draw(&self, f: &mut Frame, area: Rect, t: &Theme) {
        f.render_widget(Clear, area);
        f.render_widget(Block::default().style(t.base()), area);
        let (w, h) = (area.width as usize, area.height as usize);
        self.width.set(area.width);
        let (narrow, mid) = (w < 100, (100..120).contains(&w));
        let vm = &self.vm;
        let name = vm["name"].as_str().unwrap_or("no merchant here").to_string();
        let persona = vm["persona"].as_str().unwrap_or("");
        let rows = Layout::vertical([Constraint::Length(1), Constraint::Min(3), Constraint::Length(1)]).split(area);
        let mut ban = format!("MERCHANT ▸ {name}");
        if !vm.is_null() && narrow { ban += &format!(" · {persona} · {}", vm["tier"].as_str().unwrap_or("")); }
        if !vm.is_null() {
            let coin = vm["coin"].as_str().unwrap_or("");
            let coin = coin.chars().next().map_or(String::new(), |c| c.to_uppercase().collect::<String>() + &coin[c.len_utf8()..].to_lowercase());
            ban += &format!("   {coin} {}", vm["coins"].as_i64().map_or("?".into(), |c| c.to_string()));
        }
        let head = Line::from(vec![Span::styled(" ◆ ", t.label()), Span::styled(ban, Style::default().fg(t.text).add_modifier(Modifier::BOLD))]);
        f.render_widget(Paragraph::new(head).style(Style::default().bg(t.panel)), rows[0]);
        let mut bar = t.keys(if narrow { &KEYS_80 } else { &KEYS });
        if narrow {
            let rest: Vec<&str> = PANELS.iter().copied().filter(|p| *p != PANELS[self.panel]).collect();
            bar.spans.push(Span::styled(format!("   tab: {}", rest.join(" · ")), t.muted()));
        }
        f.render_widget(Paragraph::new(bar).style(Style::default().bg(t.panel)), rows[2]);
        let hh = h.saturating_sub(4);
        let kt = format!("{}{}", name.to_uppercase(), if !vm.is_null() && mid { format!(" · {persona}") } else { String::new() });
        let wt = if self.selling { "SELL" } else { "WARES" };
        let tt = if mid && !self.show_now { "WITH IT · n now" } else if mid { "NOW · n with it" } else { "TRY ON · NOW → WITH IT" };
        let body = rows[1];
        // (keeper, wares, try on) rects; 80 cols: the one panel shown
        let rects: [Option<Rect>; 3] = if narrow {
            let mut r = [None; 3];
            r[[1, 2, 0][self.panel]] = Some(body);
            r
        } else {
            let (a, b) = if mid { (28, 38) } else { (36, 62) };
            let c = Layout::horizontal([Constraint::Length(a), Constraint::Length(b), Constraint::Min(8)]).split(body);
            [Some(c[0]), Some(c[1]), Some(c[2])]
        };
        let win = |f: &mut Frame, r: Rect, title: &str, focus: bool| -> Rect {
            let b = t.window(title, focus);
            let inner = b.inner(r);
            f.render_widget(b, r);
            t.bevel(f.buffer_mut(), r, focus);
            inner
        };
        if let Some(r) = rects[0] {
            let inner = win(f, r, &kt, false);
            let kw = if narrow { w - 2 } else { r.width as usize };
            self.paint_rows(f.buffer_mut(), inner, &self.keeper_rows(kw, hh, w, t), t);
        }
        if let Some(r) = rects[1] {
            let inner = win(f, r, wt, true);
            self.ware_at.set(inner);
            self.paint_rows(f.buffer_mut(), inner, &self.wares_rows(w, hh, t), t);
        }
        if let Some(r) = rects[2] {
            let inner = win(f, r, tt, false);
            self.try_on(f.buffer_mut(), inner, w, t);
        }
    }

    fn paint_rows(&self, buf: &mut Buffer, r: Rect, rows: &[Row], t: &Theme) {
        for (y, row) in rows.iter().enumerate().take(r.height as usize) {
            let y = r.y + y as u16;
            buf.set_line(r.x, y, &Line::from(row.spans.clone()), r.width);
            for (x, px) in &row.icons {
                let x = r.x + *x as u16;
                if x < r.right() {
                    assetui::paint(buf, Rect::new(x, y, (px[0].len() as u16).min(r.right() - x), 1), px, t.panel);
                }
            }
        }
    }

    // ------------------------------------------------------------ KEEPER
    fn keeper_rows(&self, w: usize, h: usize, big_w: usize, t: &Theme) -> Vec<Row> {
        let vm = &self.vm;
        if vm.is_null() {
            return vec![Row::text("No merchant here.", t.muted().add_modifier(Modifier::ITALIC))];
        }
        let mut out = vec![];
        if let Some(sp) = self.mid.as_ref().and_then(|m| crate::ui::stage::save_look_spec(&self.game, m)) {
            let (row, col) = self.anim_frame().unwrap_or(("walk", 0));
            let rows_px = if big_w >= 120 { 2 * h.saturating_sub(10) } else { 30 };
            let px = keeper_px(&sp, row, col, w.saturating_sub(6).max(1), rows_px);
            let padn = w.saturating_sub(4).saturating_sub(px[0].len()) / 2;
            for pair in px.chunks(2) {
                let mut r = Row::text(" ".repeat(padn), Style::default());
                r.icons.push((padn, pair.to_vec()));
                out.push(r);
            }
        }
        out.extend(self.keeper_text(w, t));
        out
    }

    fn keeper_text(&self, w: usize, t: &Theme) -> Vec<Row> {
        let vm = &self.vm;
        let chip = |bg: Color| Style::default().fg(t.text).bg(bg).add_modifier(Modifier::BOLD);
        let mut out = vec![];
        let mut c = Row::default();
        c.push(format!(" {} ", vm["persona"].as_str().unwrap_or("")), chip(t.accent));
        let mbti = vm["mbti"].as_str().unwrap_or("");
        if !mbti.is_empty() { c.push(format!(" {mbti} "), chip(t.panel_hi)); }
        c.push(format!(" {} {:+}% ", vm["tier"].as_str().unwrap_or(""), vm["price_pct"].as_i64().unwrap_or(0)), chip(t.panel_hi));
        out.push(c);
        let step = (vm["step"].as_u64().unwrap_or(2) as usize).min(4);
        let mut m = Row::text("mood ", t.muted());
        m.push("◆".repeat(step + 1) + &"◇".repeat(4 - step), st(t.accent));
        m.push(format!(" {}", vm["band"].as_str().unwrap_or("")), t.muted());
        out.push(m);
        out.push(Row::default());
        for (i, ln) in hud::wrap(&self.speech, 16.max(w.saturating_sub(6)), 5).into_iter().enumerate() {
            out.push(Row::text(format!("{}{ln}", if i == 0 { "▸ " } else { "  " }), st(t.text)));
        }
        out.push(Row::default());
        let visits = vm["visits"].as_i64().unwrap_or(0);
        let last = vm["last"].as_str().unwrap_or("");
        let mem = if visits > 0 { format!("knows you: {visits} talks") } else { "first meeting".into() };
        out.push(Row::text(mem + &if last.is_empty() { String::new() } else { format!(" · last: {last}") }, t.muted()));
        out
    }

    // ------------------------------------------------------------ WARES
    fn grade_st(w: &Value, t: &Theme) -> Style {
        st(match w["grade"].as_str().unwrap_or("") { "fine" => GOOD, "masterwork" => WARN, _ => t.text })
    }

    fn price(&self, w: &Value, n: usize) -> String {
        let p = if self.selling { w["offer"].as_i64().unwrap_or(0) } else { Self::today(w) };
        format!("{p:>0$} ¤", n - 2)
    }

    fn stock(&self, w: &Value, short: bool) -> String {
        let q = w["qty"].as_i64().unwrap_or(0);
        if self.selling { return format!("carried {q}"); }
        let (rs, mx) = (w["restock"].as_i64().unwrap_or(0), w["max_qty"].as_i64().unwrap_or(0));
        if q < 1 {
            return if short { format!("sold out · {rs}d") } else { format!("sold out · restocks in {rs} day{}", if rs > 1 { "s" } else { "" }) };
        }
        if short { format!("{q}/{mx}") } else { format!("stock {q}/{mx}") }
    }

    fn icon(&self, w: &Value, n: usize) -> Vec<Vec<l::Cell>> {
        l::ware_icon(&Self::it(w), n, &self.bt(), self.rows.as_ref(), &self.rating).0
    }

    fn wares_rows(&self, big_w: usize, h: usize, t: &Theme) -> Vec<Row> {
        let mut out = vec![];
        let on = Style::default().fg(t.text).bg(t.accent).add_modifier(Modifier::BOLD);
        let mut tabs = Row::default();
        for (i, (lab, _)) in KINDS.iter().enumerate() {
            let short = if big_w >= 120 { lab.to_string() } else { match *lab { "ALL" => "ALL".into(), "goods" => "gds".into(), _ => cut(lab, 3) } };
            tabs.push(format!(" {short} "), if i == self.kind && !self.selling { on } else { t.muted() });
        }
        tabs.push(" │ ", st(t.frame));
        tabs.push(" SELL ", if self.selling { on } else { t.muted() });
        out.push(tabs);
        let mut hits = self.hits.borrow_mut();
        hits.clear();
        if self.items.is_empty() {
            out.push(Row::text(if self.vm.is_null() { "No merchant at this place." } else { "Nothing to show here." },
                t.muted().add_modifier(Modifier::ITALIC)));
            return out;
        }
        let sel_st = Style::default().fg(t.accent).add_modifier(Modifier::BOLD);
        let n = self.items.len();
        if big_w >= 120 {
            // 3 x N tiles, 16 px icons
            let (per, vis) = (3, 1.max(h.saturating_sub(16) / TILE_H));
            let top = (self.sel / per + 1).saturating_sub(vis);
            for r in top..(top + vis).min(n.div_ceil(per)) {
                let mut lines: Vec<Row> = (0..TILE_H - 2).map(|_| Row::default()).collect();
                let (mut nl, mut gl) = (Row::default(), Row::default());
                for k in 0..per {
                    let i = r * per + k;
                    let Some(w) = self.items.get(i) else { break };
                    let hi = i == self.sel;
                    let s = if hi { sel_st } else { st(t.panel) };
                    lines[0].push(if hi { format!("┏{}┓ ", "━".repeat(16)) } else { " ".repeat(TILE_W) }, s);
                    let ic = self.icon(w, 16);
                    for j in 0..8 {
                        let x = lines[1 + j].width() + 1;
                        lines[1 + j].push(if hi { "┃" } else { " " }, s);
                        lines[1 + j].push(" ".repeat(16), st(t.panel));
                        lines[1 + j].push(if hi { "┃ " } else { "  " }, s);
                        lines[1 + j].icons.push((x, ic[2 * j..2 * j + 2].to_vec()));
                    }
                    lines[9].push(if hi { format!("┗{}┛ ", "━".repeat(16)) } else { " ".repeat(TILE_W) }, s);
                    hits.push((k * TILE_W, 1 + (r - top) * TILE_H, (k + 1) * TILE_W, 1 + (r - top + 1) * TILE_H, i));
                    nl.push(format!(" {}", pad(w["name"].as_str().unwrap_or(""), TILE_W - 1)), if hi { sel_st } else { st(t.text) });
                    gl.push(format!(" {}", pad(w["grade"].as_str().unwrap_or(""), 10)), Self::grade_st(w, t));
                    gl.push(self.price(w, TILE_W - 11), st(t.text));
                }
                out.extend(lines);
                out.push(nl);
                out.push(gl);
            }
            out.push(Row::text("─".repeat(58), st(t.frame)));
        } else if big_w >= 100 {
            // a list: 10 px icon + 3 text rows
            let vis = 1.max(h.saturating_sub(11) / 5);
            let top = (self.sel + 1).saturating_sub(vis);
            for i in top..(top + vis).min(n) {
                let w = &self.items[i];
                let ic = self.icon(w, 10);
                let mut g = Row::text(format!("{:<11}", cut(w["grade"].as_str().unwrap_or(""), 10)), Self::grade_st(w, t));
                g.push(self.price(w, 9), st(t.text));
                let txt = [Row::text(cut(w["name"].as_str().unwrap_or(""), 20), if i == self.sel { sel_st } else { st(t.text).add_modifier(Modifier::BOLD) }),
                    g, Row::text(self.stock(w, false), t.muted()), Row::default(), Row::default()];
                hits.push((0, 1 + (i - top) * 5, 36, 1 + (i - top + 1) * 5, i));
                for (j, tx) in txt.into_iter().enumerate() {
                    let mut row = Row::text(if i == self.sel && j == 1 { "▸ " } else { "  " }, sel_st);
                    row.push(" ".repeat(10), st(t.panel));
                    row.icons.push((2, ic[2 * j..2 * j + 2].to_vec()));
                    row.push("  ", Style::default());
                    row.spans.extend(tx.spans);
                    out.push(row);
                }
            }
            if top + vis < n {
                out.push(Row::text(format!("  … {} more ↓", n - top - vis), t.muted()));
            }
        } else {
            // 80 cols: a text table, a one-cell kind glyph
            let vis = 1.max(h.saturating_sub(10));
            let top = (self.sel + 1).saturating_sub(vis);
            for i in top..(top + vis).min(n) {
                let (w, hi) = (&self.items[i], i == self.sel);
                let looks = l::item_look(&Self::it(w), &self.bt(), None, "teen").is_some();
                let mut row = Row::text(if looks { " ◈ " } else { " ◇ " }, t.muted());
                row.push(format!("{}{}", if hi { "▸ " } else { "  " }, pad(w["name"].as_str().unwrap_or(""), 29)), if hi { sel_st } else { st(t.text) });
                row.push(pad(w["grade"].as_str().unwrap_or(""), 12), Self::grade_st(w, t));
                row.push(self.price(w, 8) + "  ", st(t.text));
                row.push(self.stock(w, true), t.muted());
                hits.push((0, 1 + i - top, big_w, 2 + i - top, i));
                out.push(row);
            }
            out.push(Row::text("─".repeat(big_w.saturating_sub(4)), st(t.frame)));
        }
        drop(hits);
        out.extend(self.detail(big_w, t));
        out
    }

    /// The selected ware: name line, price band, haggle rounds, coins before -> after, the last result, chips.
    fn detail(&self, big_w: usize, t: &Theme) -> Vec<Row> {
        let (Some(w), false) = (self.ware(), self.vm.is_null()) else { return vec![] };
        let mut head = Row::text(w["name"].as_str().unwrap_or(""), Style::default().fg(t.accent).add_modifier(Modifier::BOLD));
        head.push(format!(" · {} · {} · {}", w["class"].as_str().unwrap_or(""), w["grade"].as_str().unwrap_or(""), self.stock(w, false)), t.muted());
        let mut out = vec![head];
        let coins = self.vm["coins"].as_i64();
        let (q, plain) = (self.qty, st(t.text));
        if self.selling {
            let offer = w["offer"].as_i64().unwrap_or(0);
            out.push(Row::text(format!("OFFER {offer} ¤ each · {} buys it back", self.vm["name"].as_str().unwrap_or("")), plain));
            if let Some(c) = coins {
                out.push(Row::text(format!("YOU {c} ¤ → {} ¤ after selling {q}", c + offer * q), plain));
            }
        } else {
            let g = |k: &str| w[k].as_i64().unwrap_or(0);
            let n = if big_w >= 120 { 20 } else { 12 };
            let mut p = Row::text("PRICE ", t.muted());
            p.push(format!("floor {} ", g("floor")), plain);
            p.push(band_line(g("floor"), w["haggled"].as_i64(), g("price"), g("base"), n), st(t.accent));
            p.push(format!(" {} base", g("base")), plain);
            out.push(p);
            let hg = w["haggled"].as_i64().map_or("not haggled".into(), |x| format!("haggled {x}"));
            out.push(Row::text(format!("      asking {} · {hg}", g("price")), plain));
            let closed = w["closed"].as_bool().unwrap_or(false);
            let (rounds, maxr) = (g("rounds").max(0) as usize, g("max_rounds").max(0) as usize);
            let left = if closed { 0 } else { maxr.saturating_sub(rounds) };
            let mut hr = Row::text("HAGGLE ", t.muted());
            hr.push("●".repeat(rounds) + &"○".repeat(maxr.saturating_sub(rounds)), st(t.accent));
            hr.push(format!(" {left} round{} left today{}", if left != 1 { "s" } else { "" }, if closed { " · closed" } else { "" }), plain);
            out.push(hr);
            if let Some(c) = coins {
                let after = c - Self::today(w) * q;
                let mut y = Row::text("YOU ", t.muted());
                y.push(format!("{c} ¤ → "), plain);
                y.push(format!("{after} ¤"), st(if after < 0 { t.bad } else { t.text }));
                y.push(format!(" after buying {q}"), plain);
                out.push(y);
            }
        }
        if !self.last.is_empty() {
            let ww = if big_w >= 120 { 62 } else if big_w >= 100 { 36 } else { big_w };
            for ln in hud::wrap(&self.last, 20.max(ww.saturating_sub(4)), 3) {
                out.push(Row::text(ln, st(t.text).add_modifier(Modifier::ITALIC)));
            }
        }
        let mut chips = Row::default();
        let first = if self.selling { format!("sell {}", w["offer"].as_i64().unwrap_or(0) * q) } else { format!("buy {}", Self::today(w) * q) };
        for (k, lab) in [("enter", first), ("h", "haggle".into()), ("t", "try".into()), ("+-", format!("qty {q}")),
                         ("s", if self.selling { "wares" } else { "sell" }.into())] {
            if self.selling && k == "h" { continue; }
            chips.push(format!(" {k} "), Style::default().fg(t.text).bg(t.accent).add_modifier(Modifier::BOLD));
            chips.push(format!(" {lab}  "), plain);
        }
        out.push(chips);
        out
    }

    // ------------------------------------------------------------ TRY ON
    fn try_on(&self, buf: &mut Buffer, r: Rect, big_w: usize, t: &Theme) {
        let Some(w) = self.ware() else { return };
        let mid = (100..120).contains(&big_w);
        let it = Self::it(w);
        let name = w["name"].as_str().unwrap_or("");
        let look = l::item_look(&it, &self.bt(), self.rows.as_ref(), &self.rating);
        let mut chg: Vec<Row> = vec![];
        let (figs, note, pose) = match &look {
            None => (vec![("NOW".to_string(), self.hero.clone())], "no look: this ware does not change the figure".to_string(), None),
            Some(lk) => {
                let (wth, note) = l::try_on(&self.hero, lk, name, &self.gear);
                let mut figs = vec![("NOW".to_string(), self.hero.clone()), ("WITH IT".to_string(), wth)];
                if mid { figs = vec![figs.swap_remove(if self.show_now { 0 } else { 1 })]; }
                chg.push(Row::text("CHANGES", t.muted().add_modifier(Modifier::BOLD)));
                let mut c = Row::text(format!("+ {}: {name}", lk.0), st(GOOD));
                if let Some(old) = l::selection(&self.hero, &lk.0) {
                    c.push(format!("   − {}", old["item"].as_str().unwrap_or("").rsplit('_').next().unwrap_or("")), st(t.bad));
                }
                chg.push(c);
                (figs, note, Some(l::default_pose(l::section_of(&lk.0, &lk.1).as_deref())))
            }
        };
        let sig = format!("{name}|{}|{:?}|{}", self.selling, figs.iter().map(|f| &f.0).collect::<Vec<_>>(), self.mid.as_deref().unwrap_or(""));
        if *self.fig_sig.borrow() != sig {
            self.fig.borrow_mut().show(figs, &note, pose);
            *self.fig_sig.borrow_mut() = sig;
        }
        let (cls, grade) = (w["class"].as_str().unwrap_or(""), w["grade"].as_str().unwrap_or(""));
        chg.push(Row::text(format!("+ {cls} · {grade}"), st(GOOD)));
        let fitn = crate::social::appearance::try_note(&self.game, &it);
        chg.push(Row::text("DRESS", t.muted().add_modifier(Modifier::BOLD)));
        chg.push(Row::text(format!("here: {}", if fitn.is_empty() { "no code" } else { &fitn }), st(t.text)));
        if mid {
            // 100 cols: the haggle summary + the effect line under the 1x figure
            let hg = w["haggled"].as_i64().map_or(String::new(), |x| format!(" → haggled {x}"));
            let (rounds, maxr) = (w["rounds"].as_i64().unwrap_or(0).max(0) as usize, w["max_rounds"].as_i64().unwrap_or(0).max(0) as usize);
            let mut a = Row::text(format!("{} ¤{hg}  ", w.get("offer").unwrap_or(&w["price"]).as_i64().unwrap_or(0)), st(t.text));
            a.push("●".repeat(rounds) + &"○".repeat(maxr.saturating_sub(rounds)), st(t.accent));
            chg = vec![a, Row::text(format!("+ {cls} · {grade}"), st(GOOD))];
        }
        let ch = (chg.len() as u16).min(r.height);
        let fig_r = Rect::new(r.x, r.y, r.width, r.height - ch);
        self.fig.borrow().draw(buf, fig_r, t);
        self.paint_rows(buf, Rect::new(r.x, r.y + fig_r.height, r.width, ch), &chg, t);
    }
}

/// Every "..." / “...” quoted run in the text, in order (python re.findall(r'[“"](.+?)[”"]')).
fn quoted(s: &str) -> Vec<String> {
    let cs: Vec<char> = s.chars().collect();
    let (mut out, mut i) = (vec![], 0);
    while i < cs.len() {
        if cs[i] == '"' || cs[i] == '“' {
            if let Some(j) = (i + 2..cs.len()).find(|&j| cs[j] == '"' || cs[j] == '”') {
                out.push(cs[i + 1..j].iter().collect());
                i = j + 1;
                continue;
            }
        }
        i += 1;
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn shopui_helpers() {
        assert_eq!(band_line(30, Some(36), 40, 46, 16), "├─────◆───●──────┤");
        assert_eq!(band_line(10, None, 10, 10, 4), "├●───┤");
        assert_eq!(quoted("[trade] \"x\"\nDun: “Fine steel.” and \"done\""), vec!["x", "Fine steel.", "done"]);
    }

    #[test]
    fn shop_screen_three_widths() {
        let dir = crate::social::shop::tests::fixture("ui");
        let hero = serde_json::json!({"body_type": "male", "parts": [{"item": "body"}, {"item": "heads_human_male"}]});
        let mut s = ShopScreen::new(&dir, hero, vec![], None, "teen", None, Some(1000));
        assert_eq!(s.mid.as_deref(), Some("npc:dun"));
        assert_eq!(s.items.len(), 6);
        let th = Theme::new(crate::ui::theme::DEFAULT_ACCENT);
        for (w, h) in [(160u16, 48u16), (100, 30), (80, 24)] {
            let mut term = Terminal::new(backend::TestBackend::new(w, h)).unwrap();
            term.draw(|f| s.draw(f, f.area(), &th)).unwrap();
            let text: String = term.backend().buffer().content().iter().map(|c| c.symbol()).collect();
            assert!(text.contains("MERCHANT ▸ Grizzled Dun") && text.contains("lamellar cuirass") && text.contains("HAGGLE"), "{w}x{h}");
        }
        assert!(matches!(s.key(KeyEvent::from(KeyCode::Char('h'))), Out::Cmd(c) if c == "/haggle lamellar cuirass"));
        s.done("Haggle round 1/3. Dun: \"Fine.\"");
        assert_eq!(s.speech, "Fine.");
        s.key(KeyEvent::from(KeyCode::Char('4')));
        assert_eq!(s.items.len(), 1); // clothes: the apron
        assert!(matches!(s.key(KeyEvent::from(KeyCode::Esc)), Out::Close));
    }
}
