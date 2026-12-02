//! The LOOK setting (/look) and the WARDROBE try-on (/buy with no ware, `t` in the bag): docs/features/lpc-look.md.
//! Twin of python/rpgtui/art/lookui.py. Logic + data live in lpc_look.rs; these screens only show it.
//! LookScreen: per slot, cycle the LPC part (←→) and its colour (, .) among what fits; a live preview of the whole
//! look acting front / side / attack (v steps the pose, else it cycles); r resets the slot, R everything; s saves to
//! LOOK.md (or hands the rows back: the New Game forge, no campaign folder yet). Only changed slots are stored.
//! WardrobeScreen: the items (a merchant's wares, or the bag) in sections clothes / armour / accessories / weapons;
//! the selected one shows the hero NOW vs WITH IT. Read-only: buying and equipping are unchanged.
use crate::art::lpc_look::{self as l, Look, Row, Rows};
use crate::ui::theme::Theme;
use crossterm::event::{KeyCode, KeyEvent};
use ratatui::prelude::*;
use ratatui::widgets::{Block, Clear, Paragraph};
use serde_json::Value;
use std::path::{Path, PathBuf};
use std::time::Instant;

const POSE_MS: u128 = 1200; // per pose while the preview cycles
pub const LOOK_KEYS: [(&str, &str); 8] = [("↑↓", "slot"), ("←→", "part"), (", .", "colour"), ("v", "pose"), ("r", "reset slot"),
    ("R", "reset all"), ("s", "save"), ("esc", "back")];
pub const WARD_KEYS: [(&str, &str); 3] = [("↑↓", "item"), ("v", "pose"), ("esc", "back")];
const POSES: [&str; 3] = ["front", "side", "attack"];
const LIST_W: u16 = 52;

#[derive(Debug, PartialEq)]
pub enum Out { None, Close, Saved(Rows), Error(String), Cmd(String) }

/// LPC figures side by side, 1x half-blocks, one pose at a time (cycling, or pinned with v).
pub struct FigView {
    pub figs: Vec<(String, Value)>,
    pose: usize,
    pub(crate) pinned: bool,
    note: String,
    t0: Instant,
}

impl FigView {
    pub(crate) fn new() -> FigView { FigView { figs: vec![], pose: 0, pinned: false, note: String::new(), t0: Instant::now() } }

    fn labels(&self) -> Vec<&'static str> {
        let sets: Vec<_> = self.figs.iter().map(|(_, sp)| l::poses(sp)).collect();
        POSES.into_iter().filter(|p| sets.iter().any(|s| s.iter().any(|x| x.0 == *p))).collect()
    }

    /// note: a line under the figures (the try-on's "looks the same as ..."); pose: start (and hold) on that pose.
    pub fn show(&mut self, figs: Vec<(String, Value)>, note: &str, pose: Option<&str>) {
        self.figs = figs;
        self.note = note.into();
        if let Some(p) = pose {
            if let Some(i) = self.labels().iter().position(|x| *x == p) {
                self.pose = i;
                self.pinned = p != "front";
                self.t0 = Instant::now();
            }
        }
    }

    pub fn step_pose(&mut self) {
        self.pose = self.current() + 1;
        self.pinned = true;
    }

    fn current(&self) -> usize {
        if self.pinned { self.pose } else { self.pose + (self.t0.elapsed().as_millis() / POSE_MS) as usize }
    }

    /// The pose label shown now.
    pub fn label(&self) -> &'static str {
        let ls = self.labels();
        if ls.is_empty() { "front" } else { ls[self.current() % ls.len()] }
    }

    pub fn draw(&self, buf: &mut Buffer, r: Rect, t: &Theme) {
        let (w, h) = (r.width as usize, r.height as usize);
        if self.figs.is_empty() || w < 8 || h < 6 {
            return;
        }
        let sets: Vec<_> = self.figs.iter().map(|(_, sp)| l::poses(sp)).collect();
        let labels = self.labels();
        let lab = labels[self.current() % labels.len()];
        let (gap, n) = (4usize, self.figs.len());
        let fw = 8.max(w.saturating_sub(gap * (n - 1)) / n);
        fn get<'a>(s: &'a [(&'static str, crate::art::lpc::Frame)], k: &str) -> Option<&'a crate::art::lpc::Frame> { s.iter().find(|x| x.0 == k).map(|x| &x.1) }
        let mut frames: Vec<&crate::art::lpc::Frame> = sets.iter().map(|s| get(s, lab).or_else(|| get(s, "side")).unwrap()).collect();
        frames.extend(sets.iter().flat_map(|s| s.iter().map(|x| &x.1)));
        let pxs: Vec<_> = l::crop(&frames, fw, 2 * (h - 2)).into_iter().take(n).collect();
        let width: usize = pxs.iter().map(|p| p[0].len()).sum::<usize>() + gap * (n - 1);
        let pad = w.saturating_sub(width) / 2;
        let mut x = r.x + pad as u16;
        for ((name, _), px) in self.figs.iter().zip(&pxs) {
            let cw = px[0].len();
            let nm: String = name.chars().take(cw).collect();
            let lpad = (cw - nm.chars().count()) / 2;
            buf.set_stringn(x + lpad as u16, r.y, &nm, cw, t.label());
            crate::art::assetui::paint(buf, Rect::new(x, r.y + 1, cw as u16, (px.len() / 2) as u16).intersection(r), px, t.panel);
            x += (cw + gap) as u16;
        }
        let y = r.y + 1 + (pxs[0].len() / 2) as u16;
        let mut cx = r.x + pad as u16;
        for p in &labels {
            let s = format!(" {p} ");
            let st = if *p == lab { Style::default().fg(t.text).bg(t.panel_hi).add_modifier(Modifier::BOLD) } else { t.muted() };
            if y < r.bottom() { buf.set_stringn(cx, y, &s, r.right().saturating_sub(cx) as usize, st); }
            cx += s.chars().count() as u16;
        }
        if !self.note.is_empty() && y + 1 < r.bottom() {
            buf.set_stringn(r.x + pad as u16, y + 1, &self.note, w - pad, Style::default().fg(t.accent).add_modifier(Modifier::ITALIC));
        }
    }
}

/// The two-window frame both screens share: banner, list window, figure window, key bar. -> (list, figures) inners.
fn chrome(f: &mut Frame, area: Rect, t: &Theme, banner: &str, list_t: &str, fig_t: &str, keys: &[(&str, &str)]) -> (Rect, Rect) {
    f.render_widget(Clear, area);
    f.render_widget(Block::default().style(t.base()), area);
    let rows = Layout::vertical([Constraint::Length(1), Constraint::Min(3), Constraint::Length(1)]).split(area);
    let head = Line::from(vec![Span::styled(" ◆ ", t.label()), Span::styled(banner.to_string(), Style::default().fg(t.text).add_modifier(Modifier::BOLD))]);
    f.render_widget(Paragraph::new(head).style(Style::default().bg(t.panel)), rows[0]);
    f.render_widget(Paragraph::new(t.keys(keys)).style(Style::default().bg(t.panel)), rows[2]);
    let cols = Layout::horizontal([Constraint::Length(LIST_W.min(area.width / 2)), Constraint::Min(8)]).split(rows[1]);
    let (lb, fb) = (t.window(list_t, true), t.window(fig_t, false));
    let (li, fi) = (lb.inner(cols[0]), fb.inner(cols[1]));
    f.render_widget(lb, cols[0]);
    f.render_widget(fb, cols[1]);
    t.bevel(f.buffer_mut(), cols[0], true);
    t.bevel(f.buffer_mut(), cols[1], false);
    (li, fi)
}

fn pad_to(s: &str, n: usize) -> String {
    let c: String = s.chars().take(n).collect();
    format!("{c:<n$}")
}

// ---------------------------------------------------------------- /look
pub struct LookScreen {
    pub dir: Option<PathBuf>,
    words: Value,
    gear: Vec<Value>,
    who: String,
    rating: String,
    pub rows: Rows,
    title: String,
    slots: Vec<(String, String)>,
    pub sel: usize,
    gear_slots: Vec<String>,
    pub fig: FigView,
    /// appearance-dress.md: "the court: +1" for these rows (the hero, in a campaign)
    pub fit: String,
}

impl LookScreen {
    /// words = the character's spec from the description (lpc_words::spec), gear = equipped items (the hero),
    /// rows = the LOOK rows to start from (LOOK.md's, or a picture's not yet saved; None = LOOK.md's).
    pub fn new(dir: Option<&Path>, words: Value, gear: Vec<Value>, rows: Option<Rows>, who: &str, rating: &str, title: &str) -> LookScreen {
        let rows = rows.unwrap_or_else(|| l::rows_of(&l::load(dir), who).cloned().unwrap_or_default());
        let bt = words["body_type"].as_str().unwrap_or("male").to_string();
        let gear_slots = gear.iter().filter_map(|g| l::item_look(g, &bt, Some(&rows), rating).map(|r| r.0)).collect();
        let slots = l::d()["slots"].as_array().into_iter().flatten()
            .map(|p| (p[0].as_str().unwrap_or("").to_string(), p[1].as_str().unwrap_or("").to_string())).collect();
        let mut s = LookScreen { dir: dir.map(Path::to_path_buf), words, gear, who: who.into(), rating: rating.into(), rows,
            title: title.into(), slots, sel: 0, gear_slots, fig: FigView::new(), fit: String::new() };
        s.refresh();
        s
    }

    pub fn spec(&self) -> Value { l::dress(&self.words, &self.gear, Some(&self.rows), &self.rating) }

    fn source(&self, slot: &str) -> &'static str {
        if l::get(&self.rows, slot).is_some() { return "you"; }
        if self.gear_slots.iter().any(|s| s == slot) { return "gear"; }
        match self.words["why"][slot].as_str() { Some("npc") => "words", Some("equip") => "gear", Some("faction") => "livery", Some("role") => "role", _ => "fill" }
    }

    fn refresh(&mut self) {
        let sp = self.spec();
        self.fig.show(vec![(String::new(), sp)], "", None);
        if let (Some(dir), "hero") = (self.dir.as_ref(), self.who.as_str()) { // appearance-dress.md: the dress fit here
            let parts: Vec<String> = self.rows.iter().map(|(_, r)| r.item.clone()).filter(|i| !["", "-", "none"].contains(&i.as_str())).collect();
            self.fit = crate::social::appearance::look_note(dir, &parts);
        }
    }

    fn row(&mut self, slot: &str) -> &mut Row {
        if l::get(&self.rows, slot).is_none() {
            self.rows.push((slot.into(), Row { item: "-".into(), color: "-".into() }));
        }
        &mut self.rows.iter_mut().find(|r| r.0 == slot).unwrap().1
    }

    fn part(&mut self, d: i64) {
        let (slot, sp) = (self.slots[self.sel].0.clone(), self.spec());
        let cands = l::candidates(&slot, sp["body_type"].as_str().unwrap_or("male"), &self.rating);
        if cands.len() < 2 { return; }
        let cur = l::selection(&sp, &slot).and_then(|s| s["item"].as_str()).map(String::from);
        let i = cur.and_then(|c| cands.iter().position(|x| *x == c)).or_else(|| cands.iter().position(|x| x == "none")).map_or(-1, |i| i as i64);
        let n = cands.len() as i64;
        self.row(&slot).item = cands[(i + d).rem_euclid(n) as usize].clone();
        self.refresh();
    }

    fn colour(&mut self, d: i64) {
        let slot = self.slots[self.sel].0.clone();
        let sp = self.spec();
        let Some(cur) = l::selection(&sp, &slot) else { return };
        let cs = l::colours(cur["item"].as_str().unwrap_or(""));
        if cs.is_empty() { return; }
        let k = cur["color"].as_str().or(cur["variant"].as_str()).unwrap_or("");
        let i = cs.iter().position(|x| x == k).map_or(-1, |i| i as i64);
        self.row(&slot).color = cs[(i + d).rem_euclid(cs.len() as i64) as usize].clone();
        self.refresh();
    }

    pub fn key(&mut self, k: KeyEvent) -> Out {
        let n = self.slots.len();
        match k.code {
            KeyCode::Esc => return Out::Close,
            KeyCode::Up => self.sel = (self.sel + n - 1) % n,
            KeyCode::Down => self.sel = (self.sel + 1) % n,
            KeyCode::Left => self.part(-1),
            KeyCode::Right => self.part(1),
            KeyCode::Char(',') => self.colour(-1),
            KeyCode::Char('.') => self.colour(1),
            KeyCode::Char('v') => self.fig.step_pose(),
            KeyCode::Char('r') => { let s = self.slots[self.sel].0.clone(); self.rows.retain(|r| r.0 != s); self.refresh(); }
            KeyCode::Char('R') => { self.rows.retain(|r| r.0.starts_with("item:")); self.refresh(); } // a picture's item looks stay
            KeyCode::Char('s') => {
                if let Some(d) = &self.dir {
                    if let Err(e) = l::save(d, &self.who, &self.rows) { return Out::Error(e.to_string()); }
                }
                return Out::Saved(self.rows.clone());
            }
            _ => {}
        }
        Out::None
    }

    pub fn draw(&self, f: &mut Frame, area: Rect, t: &Theme) {
        let mut banner = format!("{} — {}", self.title, if self.dir.is_some() { "saved per campaign" } else { "new hero" });
        if !self.fit.is_empty() { banner += &format!(" · {}", self.fit); }
        let (li, fi) = chrome(f, area, t, &banner, "SLOTS", "PREVIEW", &LOOK_KEYS);
        let sp = self.spec();
        let buf = f.buffer_mut();
        for (i, (slot, label)) in self.slots.iter().enumerate() {
            let y = li.y + i as u16;
            if y >= li.bottom() { break; }
            let s = l::selection(&sp, slot);
            let hi = i == self.sel;
            let st = if hi { t.label() } else { Style::default().fg(t.text) };
            let name = s.map_or("—".to_string(), |s| { let n = s["item"].as_str().unwrap_or("").replace('_', " "); n.split_once(' ').map_or(n.clone(), |x| x.1.to_string()) });
            let key = s.map_or(String::new(), |s| s["color"].as_str().or(s["variant"].as_str()).unwrap_or("").to_string());
            let mine = l::get(&self.rows, slot).is_some();
            let line = Line::from(vec![
                Span::styled(format!("{}{}", if hi { "▸ " } else { "  " }, pad_to(label, 10)), st),
                Span::styled(pad_to(&name, 18), if s.is_some() { st } else { Style::default().fg(t.frame) }),
                Span::styled(format!(" {}", pad_to(&key, 9)), t.muted()),
                Span::styled(format!(" {}", pad_to(self.source(slot), 5)), if mine { Style::default().fg(t.accent).add_modifier(Modifier::ITALIC) } else { Style::default().fg(t.frame) }),
            ]);
            buf.set_line(li.x, y, &line, li.width);
        }
        self.fig.draw(buf, fi, t);
    }
}

// ---------------------------------------------------------------- wardrobe
pub struct WardrobeScreen {
    now: Value,
    title: String,
    gear: Vec<Value>,
    pub list: Vec<(String, Value, Look)>,
    skipped: usize,
    pub sel: usize,
    pub fig: FigView,
    pub note: String,
    game: Option<PathBuf>,
    /// merchant id -> (name, speech): the line under the merchant's name (merchant-reactions.md)
    pub say: Vec<(String, (String, String))>,
    /// appearance-dress.md: "the court: -1 (now +2)" with the selected ware on ("" = no dress code here)
    pub fit: String,
}

impl WardrobeScreen {
    /// now = the hero as on the band (lpc_look::dress); items = [{name, kind, grade?, rarity?, upgrade?, price?}];
    /// gear = the equipped items (lpc_look::gear_of), for the "looks the same as your ..." note.
    /// game = the campaign: the selected ware's merchant greets and reacts (merchant-reactions.md).
    #[allow(clippy::too_many_arguments)]
    pub fn new(now: Value, items: &[Value], title: &str, start: Option<&str>, rows: Option<&Rows>, rating: &str, gear: Vec<Value>, game: Option<&Path>) -> WardrobeScreen {
        let bt = now["body_type"].as_str().unwrap_or("male").to_string();
        let order: Vec<String> = l::d()["sections"].as_array().into_iter().flatten().filter_map(|s| s[0].as_str().map(String::from)).collect();
        let mut list: Vec<(String, Value, Look)> = items.iter().filter_map(|it| {
            let r = l::item_look(it, &bt, rows, rating)?;
            Some((l::section_of(&r.0, &r.1)?, it.clone(), r))
        }).collect();
        list.sort_by_key(|f| order.iter().position(|s| *s == f.0)); // stable: the shop's / bag's own order inside
        let skipped = items.len() - list.len();
        let sel = list.iter().position(|(_, it, _)| Some(it["name"].as_str().unwrap_or("")) == start).unwrap_or(0);
        let mut w = WardrobeScreen { now, title: title.into(), gear, list, skipped, sel, fig: FigView::new(), note: String::new(),
            game: game.map(Path::to_path_buf), say: vec![], fit: String::new() };
        w.react();
        w.refresh();
        w
    }

    /// merchant-reactions.md: the selected ware's merchant greets on the first look (entering), then reacts to a
    /// pricey ware being tried on (browse_expensive); a plain ware keeps the last line. Twin: python WardrobeScreen.react.
    fn react(&mut self) {
        let (Some(game), Some((_, it, _))) = (self.game.as_ref(), self.list.get(self.sel)) else { return };
        let Some(mid) = it["merchant"].as_str().map(String::from) else { return };
        let known = self.say.iter().position(|(k, _)| *k == mid);
        let ev = if known.is_some() { serde_json::json!({"kind": "browse", "ware": it["name"]}) } else { serde_json::json!({"kind": "greet"}) };
        let r = crate::social::merchant::react(game, &mid, &ev, None);
        let got = r["name"].as_str().map(|n| (n.to_string(), r["speech"].as_str().unwrap_or("").to_string()));
        match (known, got) {
            (Some(k), Some(g)) => self.say[k].1 = g,
            (None, g) => self.say.push((mid, g.unwrap_or_default())),
            _ => {}
        }
    }

    /// NOW vs WITH, or NOW alone + why WITH would look the same (lpc_look::try_on); weapons open on the attack frame.
    fn refresh(&mut self) {
        let Some((sec, it, r)) = self.list.get(self.sel) else { return };
        let name = it["name"].as_str().unwrap_or("");
        let (w, note) = l::try_on(&self.now, r, name, &self.gear);
        let mut figs = vec![("NOW".to_string(), self.now.clone())];
        if note.is_empty() { figs.push((format!("WITH {name}"), w)); }
        let pose = l::default_pose(Some(sec));
        self.fig.pinned = false;
        self.fig.pose = 0;
        self.fig.show(figs, &note, Some(pose));
        self.note = note;
        self.fit = self.game.as_ref().map_or(String::new(), |g| crate::social::appearance::try_note(g, &self.list[self.sel].1));
    }

    pub fn key(&mut self, k: KeyEvent) -> Out {
        let n = self.list.len();
        match k.code {
            KeyCode::Esc => return Out::Close,
            KeyCode::Up if n > 0 => { self.sel = (self.sel + n - 1) % n; self.react(); self.refresh(); }
            KeyCode::Down if n > 0 => { self.sel = (self.sel + 1) % n; self.react(); self.refresh(); }
            KeyCode::Char('v') => self.fig.step_pose(),
            _ => {}
        }
        Out::None
    }

    pub fn draw(&self, f: &mut Frame, area: Rect, t: &Theme) {
        let banner = format!("{} — try on (buying and equipping stay as they are)", self.title);
        let (li, fi) = chrome(f, area, t, &banner, "TRY ON", "NOW · WITH IT", &WARD_KEYS);
        let labels = l::d()["sections"].as_array().cloned().unwrap_or_default();
        let buf = f.buffer_mut();
        let mut lines: Vec<Line> = vec![];
        let mid = self.list.get(self.sel).and_then(|(_, it, _)| it["merchant"].as_str());
        if let Some((name, speech)) = self.say.iter().find(|(k, _)| Some(k.as_str()) == mid).map(|(_, v)| v).filter(|v| !v.0.is_empty()) {
            lines.push(Line::styled(name.clone(), t.label())); // merchant-reactions.md: the name, the line under it
            for ln in crate::ui::hud::wrap(speech, (li.width as usize).saturating_sub(2).max(16), 4) {
                lines.push(Line::styled(ln, Style::default().fg(t.text).add_modifier(Modifier::ITALIC)));
            }
            lines.push(Line::raw(""));
        }
        let mut last = "";
        for (i, (sec, it, _)) in self.list.iter().enumerate() {
            if sec != last {
                let lab = labels.iter().find(|s| s[0] == sec.as_str()).and_then(|s| s[1].as_str()).unwrap_or(sec);
                lines.push(Line::styled(lab.to_uppercase(), t.muted().add_modifier(Modifier::BOLD)));
                last = sec;
            }
            let hi = i == self.sel;
            let fin = it["rarity"].as_str().filter(|s| !s.is_empty()).or(it["grade"].as_str()).unwrap_or("");
            let price = if it["price"].is_null() { String::new() } else { it["price"].to_string() };
            lines.push(Line::from(vec![
                Span::styled(format!("{}{}", if hi { "▸ " } else { "  " }, pad_to(it["name"].as_str().unwrap_or(""), 24) + " "), if hi { t.label() } else { Style::default().fg(t.text) }),
                Span::styled(pad_to(fin, 10), t.muted()),
                Span::styled(price, Style::default().fg(t.text)),
            ]));
        }
        if !self.list.is_empty() && !self.fit.is_empty() { // appearance-dress.md: the dress fit here with the ware on
            lines.push(Line::raw(""));
            lines.push(Line::styled(format!("Dress here · {}", self.fit), Style::default().fg(t.accent).add_modifier(Modifier::ITALIC)));
        }
        if self.list.is_empty() {
            lines.push(Line::styled("Nothing here changes how the hero looks.", t.muted().add_modifier(Modifier::ITALIC)));
        } else if self.skipped > 0 {
            lines.push(Line::raw(""));
            lines.push(Line::styled(format!("({} more: no look to try on)", self.skipped), Style::default().fg(t.frame).add_modifier(Modifier::ITALIC)));
        }
        // keep the selection on screen
        let sel_line = lines.iter().position(|l| l.spans.first().is_some_and(|s| s.content.starts_with('▸'))).unwrap_or(0);
        let skip = sel_line.saturating_sub(li.height.saturating_sub(1) as usize);
        for (k, ln) in lines.iter().skip(skip).enumerate() {
            if k as u16 >= li.height { break; }
            buf.set_line(li.x, li.y + k as u16, ln, li.width);
        }
        if !self.list.is_empty() { self.fig.draw(buf, fi, t); }
    }
}

/// /look or the wardrobe, over the whole screen.
pub enum Screen { Look(LookScreen), Ward(WardrobeScreen), Shop(crate::art::shopui::ShopScreen) }
impl Screen {
    pub fn key(&mut self, k: KeyEvent) -> Out {
        match self { Screen::Look(s) => s.key(k), Screen::Ward(s) => s.key(k), Screen::Shop(s) => s.key(k) }
    }
    pub fn draw(&self, f: &mut Frame, area: Rect, t: &Theme) {
        match self { Screen::Look(s) => s.draw(f, area, t), Screen::Ward(s) => s.draw(f, area, t), Screen::Shop(s) => s.draw(f, area, t) }
    }
}

// ---------------------------------------------------------------- item lists
/// The wares of every merchant at the hero's settlement (trade::stock: restocked, priced).
pub fn shop_items(camp: &Path) -> Vec<Value> {
    let st = crate::world::needs::st(camp);
    let pos = st.iter().find(|(k, _)| k == "position").map(|(_, v)| v.clone()).unwrap_or_default();
    let pid = crate::core::store::save_of(camp).map(|s| crate::world::world::find(&s, &crate::world::world::here(&pos))).unwrap_or_default();
    if pid.is_empty() { return vec![]; }
    crate::social::trade::merchants_at(camp, &pid).iter().flat_map(|m| crate::social::trade::stock(camp, m, None).into_iter()
        .map(move |w| serde_json::json!({"name": w["name"], "kind": w["class"], "grade": w["grade"], "price": w["price"], "merchant": m}))).collect()
}

/// The bag's items with their finish facts.
pub fn bag_items(dir: &Path) -> Vec<Value> {
    let lr = crate::items::loot::loot_rows(dir);
    crate::items::charsheet::parse(dir).items.into_iter().map(|it| {
        let r = lr.get(&it.item.to_lowercase());
        serde_json::json!({"name": it.item, "kind": it.kind, "rarity": r.map(|r| r.rarity.clone()).filter(|s| !s.is_empty()),
                           "upgrade": r.map_or(0, |r| r.upgrade)})
    }).collect()
}

/// (words spec, gear, LOOK rows, art rating) of the save's hero, the inputs of stage::look_spec; None without LPC.
pub fn hero_parts(dir: &Path) -> Option<(Value, Vec<Value>, Rows, &'static str)> {
    if !crate::art::lpc::available() { return None; }
    let (sp, c) = crate::ui::stage::hero_words(dir)?;
    Some((sp, l::gear_of(dir), l::rows_of(&c.looks, "hero").cloned().unwrap_or_default(), c.rating))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ui::pointer::key;

    #[test]
    fn lookui_look_and_wardrobe() {
        if !crate::art::lpc::available() { return; }
        let words = (*crate::art::lpc_words::spec("poc-world", "@protagonist", &["she/her".into(), "A tall woman with long red hair, wearing black plate armour and a crimson cloak. She carries a katana.".into()], None, &[], &[], None, None, "teen").unwrap()).clone();
        // /look: ←→ part on the hair slot, , . colour, r / R reset, s hands the rows back (no folder: the forge)
        let mut s = LookScreen::new(None, words.clone(), vec![], Some(vec![]), "hero", "teen", "LOOK");
        s.sel = 1; // hair
        s.key(key(KeyCode::Right));
        assert!(l::get(&s.rows, "hair").is_some_and(|r| r.item != "-"));
        s.key(key(KeyCode::Char('.')));
        assert!(l::get(&s.rows, "hair").is_some_and(|r| r.color != "-"));
        assert_eq!(s.source("hair"), "you");
        s.key(key(KeyCode::Char('r')));
        assert!(s.rows.is_empty() && s.spec() == l::dress(&words, &[], Some(&vec![]), "teen"));
        s.key(key(KeyCode::Right));
        assert!(matches!(s.key(key(KeyCode::Char('s'))), Out::Saved(r) if r.len() == 1));
        // a campaign folder: s writes LOOK.md
        let g = crate::art::assetui::tests::camp("lookui");
        let mut s = LookScreen::new(Some(&g), words.clone(), vec![], None, "hero", "teen", "LOOK");
        s.sel = 1;
        s.key(key(KeyCode::Right));
        assert!(matches!(s.key(key(KeyCode::Char('s'))), Out::Saved(_)));
        assert!(l::rows_of(&l::load(Some(&g)), "hero").is_some_and(|r| r[0].0 == "hair"));
        // the wardrobe: sections in order, weapons open on the attack frame, the worn item has its note
        let gear = vec![serde_json::json!({"name": "Arming Sword", "kind": "weapon"})];
        let now = l::dress(&words, &gear, None, "teen");
        let items = vec![serde_json::json!({"name": "Leather Armour", "kind": "armor"}), serde_json::json!({"name": "Arming Sword", "kind": "weapon"}),
                         serde_json::json!({"name": "Healing Draught", "kind": "consumable"}), serde_json::json!({"name": "Katana", "kind": "weapon"})];
        let mut w = WardrobeScreen::new(now, &items, "BAG", Some("Arming Sword"), None, "teen", gear, None);
        assert_eq!(w.list.iter().map(|x| x.0.as_str()).collect::<Vec<_>>(), ["armour", "weapons", "weapons"]);
        assert_eq!((w.skipped, w.sel, w.fig.label()), (1, 1, "attack"));
        assert_eq!(w.note, "looks the same as your Arming Sword (worn now)");
        assert_eq!(w.fig.figs.len(), 1);
        w.key(key(KeyCode::Down));
        assert!(w.note.is_empty() && w.fig.figs.len() == 2 && w.fig.label() == "attack");
        w.key(key(KeyCode::Down));
        assert_eq!(w.fig.label(), "front");
        let mut term = Terminal::new(ratatui::backend::TestBackend::new(120, 40)).unwrap();
        let th = Theme::new((255, 179, 71));
        term.draw(|f| Screen::Ward(WardrobeScreen::new(l::dress(&words, &[], None, "teen"), &items, "MERCHANT", None, None, "teen", vec![], None)).draw(f, f.area(), &th)).unwrap();
        let b = term.backend().buffer();
        let text: String = (0..40).map(|y| (0..120).map(|x| b[(x, y)].symbol()).collect::<String>() + "\n").collect();
        assert!(text.contains("MERCHANT — try on") && text.contains("ARMOUR") && text.contains("WEAPONS") && text.contains("(1 more: no look to try on)") && text.contains('▀'), "{text}");
        let _ = std::fs::remove_dir_all(g);
    }
}
