//! charview.rs — the INVENTORY and SKILL TREE full-screen views (docs/features/inventory-and-skill-tree.md,
//! "Views" + "App-side equipping"). Twin of the python views. Reads the sheet (charsheet::parse, re-read on
//! open and after every equip); the only write is charsheet::equip. Zero model calls: an equip returns its
//! change line, which the app queues in front of the next player message (combine()).
use crate::items::bagart::{self, OPEN_TICKS};
use crate::items::charsheet::{self, Node, Sheet, SLOTS};
use crate::ui::hud::trunc;
use crate::art::loaderart::{Canvas, FPS};
use crate::art::assetlib;
use crate::art::pixelate::Asset;
use crate::ui::theme::Theme;
use crossterm::event::{KeyCode, KeyEvent, MouseEvent};
use ratatui::prelude::*;
use ratatui::widgets::{Block, BorderType, Borders, Clear, Paragraph, Widget, Wrap};
use std::cell::{Cell, RefCell};
use std::path::PathBuf;
use std::time::Instant;
pub(crate) mod skilltree;

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Kind { Inventory, Skills }

/// What a key / click asks of the app.
#[derive(Debug, PartialEq)]
/// TryOn(selected item name): `t` in the bag opens the wardrobe (lpc-look.md).
pub enum Out { None, Close, Notice(String), Queue(String), Pin, TryOn(String) }

#[derive(Clone, Copy, Debug, PartialEq)]
enum VHit { Item(usize), Pick(usize), Pin }

/// the equipped strip, left to right (both-hands takes the main + off cells when it is filled)
const STRIP: [&str; 6] = ["main-hand", "off-hand", "body", "armor", "head", "accessory"];
/// strip cell widths (sum = LEFT_W): an 8-col icon each, the long labels get one more
const STRIP_W: [u16; 6] = [9, 8, 8, 8, 8, 9];
/// bagart canvases are drawn at 2x the cells they fill: bag 96x64 -> 48x16, icon / glyph 16x16 -> 8x4
const ART_K: i32 = 2;
const LEFT_W: u16 = 50; // bag (48) / strip (6 cells)
const CARD_H: u16 = 4;
const DETAIL_H: u16 = 7;
const PREFIX: &str = "[app: equipment changed outside the story — ";

pub struct View {
    pub kind: Kind,
    pub dir: PathBuf,
    pub sheet: Sheet,
    opened: Instant,
    style: &'static str,
    /// inventory: index into order()
    pub sel: usize,
    /// slot picker open: index into SLOTS
    pub pick: Option<usize>,
    /// inventory: pack-list offset
    scroll: Cell<(u16, u16)>,
    hits: RefCell<Vec<(Rect, VHit)>>,
    /// the GM is mid-turn (set by the app before every key / click): equipping is refused, never a write under a save
    pub busy: bool,
    /// the hero's name, for the banner
    hero: String,
    /// player-imported art (assetui): (tag, normalised target, asset), oldest first
    arts: Vec<(String, String, Asset)>,
    /// gear in the bag (ROADMAP Phase 3), per sheet item: loot::bag's group {group, label, items [entry]}
    uses: Vec<serde_json::Value>,
    /// the SKILL TREE / GRIMOIRE screen (skilltree.rs, ui-merchant-skilltree-design.md 2.2), built on open / switch
    pub sk: Option<skilltree::Screen>,
    /// appearance-dress.md: "Look: noble, fine · the court +1" (the inventory header; "" = neutral)
    look: String,
}

/// The banner's hero line: name + class (rank) + titles (loot-classes-titles.md; code-kept, read from the save).
/// Twin: python views.who.
pub fn who(dir: &std::path::Path, hero: &str) -> String {
    let c = crate::items::loot::class_of(dir, None);
    let cls = if c.is_null() { String::new() } else {
        format!("{} ({})", c["archetype"].as_str().unwrap_or(""), c["name"].as_str().unwrap_or(""))
    };
    let ts = crate::items::loot::titles_of(dir, None).iter().map(|t| t.get("title").cloned().unwrap_or_default()).collect::<Vec<_>>().join(", ");
    [hero.to_string(), cls, ts].into_iter().filter(|x| !x.is_empty()).collect::<Vec<_>>().join(" · ")
}

/// loot::bag of each item alone (python `self.use`).
fn uses_of(dir: &std::path::Path, sheet: &Sheet) -> Vec<serde_json::Value> {
    let rows = crate::items::loot::loot_rows(dir);
    let save = crate::core::store::is_save(dir);
    let deps = crate::items::loot::dependencies(dir); // double-edged-items.md: "the hero depends on it", as in the bag
    let left = crate::items::loot::boosts_left(dir); // a running boost shows its time left, as in the bag
    sheet.items.iter().map(|it| {
        let mut u = crate::items::loot::bag(std::slice::from_ref(it), &rows, "", Some(&deps), Some(&left))[0].clone();
        if save { // fishing-cooking.md: a code-made fish / dish says what it does
            if let Some(d) = u["items"][0]["does"].as_array_mut() {
                d.extend(crate::items::cookfish::does_labels(dir, &it.item).into_iter().map(serde_json::Value::from));
            }
        }
        u
    }).collect()
}

/// An equip change line -> the readable change ("off-hand: empty -> iron buckler").
pub fn change_text(line: &str) -> &str {
    line.strip_prefix(PREFIX).and_then(|s| s.strip_suffix(']')).unwrap_or(line)
}

/// A bag entry's "does" list joined ("" = none).
fn does_of(e: &serde_json::Value) -> String {
    e["does"].as_array().into_iter().flatten().filter_map(|x| x.as_str()).collect::<Vec<_>>().join("; ")
}

/// Default slot for an item kind (index into SLOTS).
pub fn default_slot(kind: &str) -> usize {
    let s = match kind { "shield" => "off-hand", "outfit" => "body", "armor" => "armor", "trinket" | "key" => "accessory", _ => "main-hand" };
    SLOTS.iter().position(|x| *x == s).unwrap_or(0)
}

/// Queued change lines -> ONE line: per slot, first `from` -> last `to`; a slot back where it started drops out.
pub fn combine(lines: &[String]) -> Option<String> {
    let mut ch: Vec<(String, String, String)> = Vec::new();
    let other: Vec<String> = lines.iter().filter(|l| !l.starts_with(PREFIX)).cloned().collect(); // skilltree.rs asks
    for l in lines.iter().filter(|l| l.starts_with(PREFIX)) {
        let body = l.strip_prefix(PREFIX).and_then(|s| s.strip_suffix(']')).unwrap_or(l);
        for part in body.split("; ") {
            let Some((slot, rest)) = part.split_once(": ") else { continue };
            let Some((from, to)) = rest.split_once(" -> ") else { continue };
            match ch.iter_mut().find(|c| c.0 == slot) {
                Some(c) => c.2 = to.into(),
                None => ch.push((slot.into(), from.into(), to.into())),
            }
        }
    }
    let parts: Vec<String> = ch.iter().filter(|c| c.1 != c.2).map(|c| format!("{}: {} -> {}", c.0, c.1, c.2)).collect();
    let all: Vec<String> = (!parts.is_empty()).then(|| format!("{PREFIX}{}]", parts.join("; "))).into_iter().chain(other).collect();
    (!all.is_empty()).then(|| all.join("\n"))
}

impl View {
    pub fn open(kind: Kind, dir: PathBuf, world: &str) -> View {
        let sheet = charsheet::parse(&dir);
        let hero = who(&dir, &crate::ui::hud::Hud::load(&dir).hero);
        let uses = uses_of(&dir, &sheet);
        let mut v = View { kind, dir, sheet, opened: Instant::now(), style: bagart::style_for(world), sel: 0, pick: None,
               scroll: Cell::new((0, 0)), hits: Default::default(), busy: false, hero, arts: vec![], uses,
               sk: None, look: String::new() };
        v.look = crate::social::appearance::short(&v.dir);
        if kind == Kind::Skills { v.sk = Some(skilltree::Screen::open(v.dir.clone(), false)); }
        v.load_art();
        v
    }

    /// (Re)read the item / weapon / skill art of the library.
    pub fn load_art(&mut self) {
        self.arts = assetlib::entries(&self.dir).into_iter()
            .filter(|e| matches!(e.tag.as_str(), "item" | "weapon" | "skill"))
            .filter_map(|e| Some((e.tag.clone(), assetlib::norm_target(&e.target), assetlib::load(&self.dir, &e.id)?)))
            .collect();
    }
    fn item_art(&self, name: &str) -> Option<&Asset> {
        let n = assetlib::norm_target(name);
        self.arts.iter().rev().find(|(t, g, _)| t != "skill" && *g == n).map(|a| &a.2)
    }
    fn node_art(&self, n: &Node) -> Option<&Asset> {
        let (a, b) = (assetlib::norm_target(&n.node), assetlib::norm_target(&n.name));
        self.arts.iter().rev().find(|(t, g, _)| t == "skill" && (*g == a || *g == b)).map(|a| &a.2)
    }

    /// What the 📌 dialog pre-fills here: (tag, target).
    pub fn pin_ctx(&self) -> (&'static str, String) {
        match self.kind {
            Kind::Inventory => match self.selected().map(|i| &self.sheet.items[i]) {
                Some(it) => (if it.kind == "weapon" { "weapon" } else { "item" }, it.item.clone()),
                None => ("item", String::new()),
            },
            Kind::Skills => ("skill", self.sk.as_ref().and_then(|s| s.focused_node()).map_or(String::new(), |n| n.node.clone())),
        }
    }

    fn reload(&mut self) {
        self.sheet = charsheet::parse(&self.dir);
        self.uses = uses_of(&self.dir, &self.sheet);
        self.look = crate::social::appearance::short(&self.dir);
    }

    /// (group label, the bag entry) of item i: entry name ("unidentified <kind>"), rarity, does.
    fn use_of(&self, i: usize) -> (&str, &serde_json::Value) {
        let u = &self.uses[i];
        (u["label"].as_str().unwrap_or(""), &u["items"][0])
    }

    fn switch(&mut self, kind: Kind) {
        self.reload();
        (self.kind, self.pick, self.opened, self.sel) = (kind, None, Instant::now(), 0);
        self.sk = (kind == Kind::Skills).then(|| skilltree::Screen::open(self.dir.clone(), false));
        self.scroll.set((0, 0));
    }

    // ------------------------------------------------------------ inventory model
    /// the item shown in an equip slot
    fn in_slot(&self, slot: &str) -> Option<usize> {
        let name = self.sheet.equipped.get(slot).filter(|n| !n.is_empty())?;
        self.sheet.items.iter().position(|it| it.slot == slot && &it.item == name)
    }
    fn equipped(&self) -> Vec<usize> {
        ["main-hand", "both-hands", "off-hand", "body", "armor", "head", "accessory"].iter().filter_map(|s| self.in_slot(s)).collect()
    }
    fn pack(&self) -> Vec<usize> {
        let eq = self.equipped();
        let groups: Vec<&str> = crate::items::loot::groups();
        let rank = |i: &usize| groups.iter().position(|g| Some(*g) == self.uses[*i]["group"].as_str()).unwrap_or(groups.len());
        let mut p: Vec<usize> = (0..self.sheet.items.len()).filter(|i| !eq.contains(i)).collect();
        p.sort_by_key(rank); // stable: sheet order within a group
        p
    }
    /// selection order: the equipped strip, then the pack list
    pub fn order(&self) -> Vec<usize> {
        let mut o = self.equipped();
        o.extend(self.pack());
        o
    }
    fn selected(&self) -> Option<usize> { self.order().get(self.sel).copied() }

    fn equip(&mut self, item: usize, slot: &str) -> Out {
        self.pick = None;
        if self.busy {
            return Out::Notice("⚠ The GM is writing — change equipment when the turn ends.".into());
        }
        let name = self.sheet.items[item].item.clone();
        match charsheet::equip(&self.dir, &name, slot) {
            Ok(line) => {
                self.reload();
                self.sel = self.order().iter().position(|&i| self.sheet.items[i].item == name).unwrap_or(0);
                Out::Queue(line)
            }
            Err(e) => Out::Notice(format!("⚠ {e}")),
        }
    }

    // ------------------------------------------------------------ input
    pub fn key(&mut self, k: KeyEvent) -> Out {
        match (self.kind, k.code) {
            (Kind::Inventory, _) if self.pick.is_some() => {
                let p = self.pick.unwrap();
                match k.code {
                    KeyCode::Up => self.pick = Some(p.saturating_sub(1)),
                    KeyCode::Down => self.pick = Some((p + 1).min(SLOTS.len() - 1)),
                    KeyCode::Enter => if let Some(i) = self.selected() { return self.equip(i, SLOTS[p]) },
                    KeyCode::Esc => self.pick = None,
                    _ => {}
                }
            }
            (Kind::Skills, KeyCode::Char('i')) => self.switch(Kind::Inventory),
            (Kind::Skills, _) => if let Some(sk) = self.sk.as_mut() { return sk.key(k) },
            (_, KeyCode::Esc) | (Kind::Inventory, KeyCode::Char('i')) => return Out::Close,
            (Kind::Inventory, KeyCode::Char('k')) => self.switch(Kind::Skills),
            (Kind::Inventory, KeyCode::Up) => self.sel = self.sel.saturating_sub(1),
            (Kind::Inventory, KeyCode::Down) => self.sel = (self.sel + 1).min(self.order().len().saturating_sub(1)),
            (Kind::Inventory, KeyCode::Enter) => if let Some(i) = self.selected() { self.pick = Some(default_slot(&self.sheet.items[i].kind)) },
            (Kind::Inventory, KeyCode::Char('u')) => if let Some(i) = self.selected() { return self.equip(i, "pack") },
            (Kind::Inventory, KeyCode::Char('t')) => return Out::TryOn(self.selected().map(|i| self.sheet.items[i].item.clone()).unwrap_or_default()),
            _ => {}
        }
        Out::None
    }

    pub fn mouse(&mut self, m: &MouseEvent) -> Out {
        if self.kind == Kind::Skills {
            if let Some(sk) = self.sk.as_mut() { return sk.mouse(m); }
        }
        match crate::ui::pointer::act(m) {
            Some(crate::ui::pointer::Act::Wheel(_, _, d)) => {
                if self.pick.is_none() {
                    let n = self.order().len() as i32;
                    self.sel = (self.sel as i32 + d).clamp(0, (n - 1).max(0)) as usize;
                }
            }
            Some(crate::ui::pointer::Act::Click(x, y)) => {
                let hit = self.hits.borrow().iter().rev().find(|(r, _)| crate::ui::pointer::inside(*r, x, y)).map(|h| h.1);
                match hit {
                    Some(VHit::Pick(p)) => if let Some(i) = self.selected() { return self.equip(i, SLOTS[p]) },
                    _ if self.pick.is_some() => self.pick = None, // a click off the picker closes it
                    Some(VHit::Item(i)) => {
                        self.sel = self.order().iter().position(|&j| j == i).unwrap_or(0);
                        if self.pack().contains(&i) { self.pick = Some(default_slot(&self.sheet.items[i].kind)); }
                    }
                    Some(VHit::Pin) => return Out::Pin,
                    None => {}
                }
            }
            None => {}
        }
        Out::None
    }

    // ------------------------------------------------------------ draw
    pub fn draw(&self, f: &mut Frame, area: Rect, t: &Theme, hover: Option<(u16, u16)>, notice: &str, now: Instant) {
        self.hits.borrow_mut().clear();
        let (title, hint) = match (self.kind, &self.sk) {
            (Kind::Skills, Some(sk)) => (sk.title(), sk.hint()),
            _ => ("INVENTORY", "↑↓ select · enter equip · u unequip · t try on · k skills · esc back".to_string()),
        };
        // banner in the top border: ◆ INVENTORY ▸ <hero> on the left, ◆ DP n on the right of the SKILL TREE;
        // the key hints end in the 📌 art pin (bottom border, right end)
        let mut head = vec![Span::styled(" ◆ ", t.label()), Span::styled(title, Style::default().fg(t.text).add_modifier(Modifier::BOLD))];
        if !self.hero.is_empty() { head.push(Span::styled(format!(" ▸ {} ", self.hero), t.muted())); } else { head.push(Span::raw(" ")); }
        let pin = crate::art::assetui::PIN;
        let pw = Span::raw(pin).width() as u16;
        let mut block = Block::default().borders(Borders::ALL).border_type(BorderType::QuadrantOutside).border_style(Style::default().fg(t.accent))
            .style(Style::default().bg(t.panel).fg(t.text)).padding(ratatui::widgets::Padding::horizontal(1)).title(Line::from(head))
            .title_bottom(Line::from(vec![Span::styled(format!(" {hint} "), t.muted()), Span::raw(" ".repeat(pw as usize + 1))]).right_aligned());
        if self.kind == Kind::Skills {
            block = block.title(Line::from(Span::styled(format!(" ◆ DP {} ", self.sheet.dp), t.label())).right_aligned());
        } else if !self.look.is_empty() { // appearance-dress.md: the look vs the dress code here (tiny)
            block = block.title(Line::from(Span::styled(format!(" {} ", self.look), t.muted().add_modifier(Modifier::ITALIC))).right_aligned());
        }
        if !notice.is_empty() {
            let col = if notice.starts_with('⚠') { t.bad } else { t.accent };
            block = block.title_bottom(Line::from(Span::styled(format!(" {notice} "), Style::default().fg(col))).left_aligned());
        }
        let inner = block.inner(area);
        f.render_widget(Clear, area);
        f.render_widget(block, area);
        t.bevel(f.buffer_mut(), area, true);
        let buf = f.buffer_mut();
        let pr = Rect::new(area.right().saturating_sub(1 + pw), area.bottom().saturating_sub(1), pw, 1).intersection(area);
        if pr.width == pw && area.width > 40 {
            buf.set_stringn(pr.x, pr.y, pin, pw as usize, Style::default().fg(t.accent).bg(t.panel_hi));
            self.hits.borrow_mut().push((pr, VHit::Pin));
        }
        match (self.kind, &self.sk) {
            (Kind::Skills, Some(sk)) => sk.draw(buf, inner, area.width, t, hover, now, sk.focused_node().and_then(|n| self.node_art(n))),
            _ => self.draw_inv(buf, inner, t, hover, now),
        }
    }

    /// An item's 8x4-cell icon: its imported art (the asset's `alt` icon, any size, box-mean fit), else the kind icon.
    fn icon(&self, buf: &mut Buffer, clip: Rect, x: u16, y: u16, i: usize, bg: Color) {
        match self.item_art(&self.sheet.items[i].item) {
            Some(a) => {
                let px = crate::art::assetui::pixels(a.alt.as_deref().unwrap_or(a));
                crate::art::assetui::paint(buf, Rect::new(x, y, 8, 4).intersection(clip), &crate::art::pixel_scene::fit(px, 8, 4), bg);
            }
            None => blit(buf, clip, x, y, &bagart::icon(&bagart::kind_for(&self.sheet.items[i].kind, &self.sheet.items[i].item)), bg, false),
        }
    }

    fn hovered(&self, hover: Option<(u16, u16)>) -> Option<VHit> {
        let (x, y) = hover?;
        self.hits.borrow().iter().rev().find(|(r, _)| crate::ui::pointer::inside(*r, x, y)).map(|h| h.1)
    }

    fn draw_inv(&self, buf: &mut Buffer, a: Rect, t: &Theme, hover: Option<(u16, u16)>, now: Instant) {
        let sh = &self.sheet;
        let sel = self.selected();
        let left = Rect { width: LEFT_W.min(a.width), ..a };
        // the bag: the opening one-shot, then the idle loop, at 12 fps
        let tick = (now.saturating_duration_since(self.opened).as_millis() * FPS as u128 / 1000) as i32;
        let cv = if tick < OPEN_TICKS { bagart::bag_open(self.style, tick) } else { bagart::bag(self.style, tick - OPEN_TICKS, 0) };
        blit(buf, left, left.x + 1, left.y, &cv, t.panel, false);
        // equipped strip
        let mut y = left.y + (bagart::BH / (2 * ART_K)) as u16;
        put(buf, left, left.x, y, "EQUIPPED", t.label());
        y += 1;
        let both = self.in_slot("both-hands");
        let hands = STRIP_W[0] + STRIP_W[1];
        let mut cells: Vec<(&str, u16, u16)> = if both.is_some() { vec![("both-hands", 0, hands)] } else { vec![("main-hand", 0, STRIP_W[0]), ("off-hand", STRIP_W[0], STRIP_W[1])] };
        let mut x0 = hands;
        for (s, w) in STRIP[2..].iter().zip(&STRIP_W[2..]) { cells.push((*s, x0, *w)); x0 += w; }
        for (slot, dx, w) in cells {
            let (x, item) = (left.x + dx, self.in_slot(slot));
            let r = Rect::new(x, y, w, 6).intersection(left);
            if item.is_some() && item == sel {
                buf.set_style(r, Style::default().bg(t.panel_hi));
            }
            let bg = if item.is_some() && item == sel { t.panel_hi } else { t.panel };
            match item {
                Some(i) => self.icon(buf, left, x + (w - 8) / 2, y, i, bg),
                None => blit(buf, left, x + (w - 8) / 2, y, &bagart::slot_glyph(slot), bg, false),
            }
            let lab = slot.replace('-', " ");
            put(buf, left, x + (w.saturating_sub(lab.chars().count() as u16)) / 2, y + 4, &lab, if item == sel && item.is_some() { t.label() } else { t.muted() });
            let name = item.map_or("—".to_string(), |i| trunc(&sh.items[i].item, w as usize - 1));
            put(buf, left, x + (w.saturating_sub(name.chars().count() as u16)) / 2, y + 5, &name, Style::default().fg(if item.is_some() { t.text } else { t.frame }));
            if let Some(i) = item { self.hits.borrow_mut().push((r, VHit::Item(i))); }
        }
        // DP + resources
        y += 7;
        put(buf, left, left.x, y, "◆ ", Style::default().fg(t.accent));
        put(buf, left, left.x + 2, y, &format!("DP {}", sh.dp), Style::default().fg(t.text).add_modifier(Modifier::BOLD));
        let res = sh.resources.iter().map(|r| if r.amount.is_empty() { r.name.replace('_', " ") } else { format!("{} {}", r.name.replace('_', " "), r.amount) }).collect::<Vec<_>>().join(" · ");
        if !res.is_empty() && y + 1 < left.bottom() {
            Paragraph::new(Line::from(vec![Span::styled("resources  ", t.muted()), Span::styled(res, Style::default().fg(t.text))]))
                .wrap(Wrap { trim: true }).render(Rect::new(left.x, y + 1, left.width, left.bottom() - y - 1), buf);
        }

        // pack list (cards: icon + name ×qty / kind / note), then the item detail
        if a.width < LEFT_W + 14 { return; }
        let right = Rect::new(a.x + LEFT_W + 2, a.y, a.width - LEFT_W - 2, a.height);
        let pack = self.pack();
        put(buf, right, right.x, right.y, &format!("PACK ({})", pack.len()), t.label());
        // the ITEM panel grows to 10 rows when the library has item art (its 16x16 picture is 8 rows)
        let detail_h = if self.arts.iter().any(|a| a.0 != "skill") { DETAIL_H + 3 } else { DETAIL_H };
        let list = Rect::new(right.x, right.y + 1, right.width, right.height.saturating_sub(1 + detail_h));
        let fit = (list.height / CARD_H).max(1) as usize;
        let pos = sel.and_then(|s| pack.iter().position(|&i| i == s));
        let mut off = self.scroll.get().1 as usize;
        if let Some(p) = pos { off = off.min(p).max((p + 1).saturating_sub(fit)); }
        self.scroll.set((0, off as u16));
        if pack.is_empty() { put(buf, list, list.x, list.y, "nothing carried", t.muted()); }
        for (k, &i) in pack.iter().enumerate().skip(off).take(fit) {
            let it = &sh.items[i];
            let r = Rect::new(list.x, list.y + (k - off) as u16 * CARD_H, list.width, CARD_H).intersection(list);
            let on = Some(i) == sel;
            if on { buf.set_style(r, Style::default().bg(t.panel_hi)); }
            self.icon(buf, r, r.x, r.y, i, if on { t.panel_hi } else { t.panel });
            let tw = r.width.saturating_sub(9) as usize;
            let q = format!(" ×{}", it.qty);
            let (label, e) = self.use_of(i);
            let name = trunc(e["name"].as_str().unwrap_or(&it.item), tw.saturating_sub(q.chars().count()));
            put(buf, r, r.x + 9, r.y, &name, Style::default().fg(if on { t.accent } else { t.text }).add_modifier(Modifier::BOLD));
            put(buf, r, r.x + 9 + name.chars().count() as u16, r.y, &q, t.muted());
            let kind = [label, it.kind.as_str(), e["rarity"].as_str().unwrap_or("")].into_iter().filter(|x| !x.is_empty()).collect::<Vec<_>>().join(" · ");
            put(buf, r, r.x + 9, r.y + 1, &trunc(&kind, tw), t.muted());
            let does = does_of(e);
            put(buf, r, r.x + 9, r.y + 2, &trunc(if does.is_empty() { &it.note } else { &does }, tw), Style::default().fg(t.frame));
            self.hits.borrow_mut().push((r, VHit::Item(i)));
        }
        if pack.len() > off + fit { put(buf, list, list.right().saturating_sub(8), list.bottom().saturating_sub(1), &format!("▼ {} more", pack.len() - off - fit), t.muted()); }
        let shown = match self.hovered(hover) { Some(VHit::Item(i)) => Some(i), _ => sel };
        let mut d = Rect::new(right.x, right.bottom().saturating_sub(detail_h), right.width, detail_h.min(right.height));
        let blk = Block::default().borders(Borders::TOP).border_style(Style::default().fg(t.frame)).title(Span::styled(" ITEM ", t.label()));
        if let Some(a) = shown.and_then(|i| self.item_art(&sh.items[i].item)).filter(|_| d.width > 40) {
            blk.clone().render(d, buf);
            crate::art::assetui::paint(buf, Rect::new(d.x, d.y + 1, 16, 8).intersection(d), &crate::art::pixel_scene::fit(crate::art::assetui::pixels(a), 16, 8), t.panel);
            d = Rect { x: d.x + 18, width: d.width - 18, ..d };
        }
        let mut lines = vec![];
        if let Some(i) = shown {
            let it = &sh.items[i];
            let slot = if it.slot == "pack" { "in the pack".to_string() } else { format!("equipped · {}", it.slot) };
            let (label, e) = self.use_of(i);
            lines.push(Line::styled(e["name"].as_str().unwrap_or(&it.item).to_string(), Style::default().fg(t.accent).add_modifier(Modifier::BOLD)));
            lines.push(Line::styled(format!("{label} · {} · {slot} · ×{}", it.kind, it.qty), t.muted()));
            let does = does_of(e);
            if !does.is_empty() {
                lines.push(Line::styled(does, Style::default().fg(t.text)));
            }
            lines.push(Line::styled(if it.note.is_empty() { "(no description)".to_string() } else { it.note.clone() }, Style::default().fg(t.text)));
        } else {
            lines.push(Line::styled("no items yet", t.muted()));
        }
        Paragraph::new(lines).block(blk).wrap(Wrap { trim: true }).render(d, buf);

        // slot picker
        if let (Some(p), Some(i)) = (self.pick, sel) {
            let (w, h) = (40u16.min(a.width), (SLOTS.len() as u16 + 2).min(a.height));
            let r = Rect::new(a.x + (a.width - w) / 2, a.y + (a.height - h) / 2, w, h);
            Clear.render(r, buf);
            let blk = Block::default().borders(Borders::ALL).border_type(BorderType::QuadrantOutside).border_style(Style::default().fg(t.accent))
                .title(Span::styled(format!(" EQUIP {} ", trunc(&sh.items[i].item, w as usize - 10)), t.label()))
                .title_bottom(Line::from(Span::styled(" enter ok · esc ", t.muted())).right_aligned())
                .style(Style::default().bg(t.panel).fg(t.text));
            let ir = blk.inner(r);
            blk.render(r, buf);
            t.bevel(buf, r, true);
            for (k, s) in SLOTS.iter().enumerate() {
                let row = Rect::new(ir.x, ir.y + k as u16, ir.width, 1).intersection(ir);
                let who = sh.equipped.get(*s).filter(|v| !v.is_empty()).cloned().unwrap_or_else(|| "—".into());
                let txt = format!("{} {:<11}{}", if k == p { "▸" } else { " " }, s.replace('-', " "), trunc(&who, ir.width.saturating_sub(13) as usize));
                put(buf, row, row.x, row.y, &format!("{txt:<w$}", w = row.width as usize), if k == p { t.selected() } else { Style::default().fg(t.text) });
                self.hits.borrow_mut().push((row, VHit::Pick(k)));
            }
        }
    }
}

/// text clipped to `clip`
fn put(buf: &mut Buffer, clip: Rect, x: u16, y: u16, s: &str, st: Style) {
    if y < clip.y || y >= clip.bottom() || x < clip.x || x >= clip.right() { return; }
    buf.set_stringn(x, y, s, (clip.right() - x) as usize, st);
}

/// A bagart canvas as ▀ half-blocks at (x, y), the first opaque px of each ART_K x ART_K block (loaderart::shrink picks, never averages; transparent px
/// count as `bg`), clipped to `clip`; fully clear cells are left alone. python views.art_lines.
fn blit(buf: &mut Buffer, clip: Rect, x: u16, y: u16, cv: &Canvas, bg: Color, _dim: bool) {
    let bgc = if let Color::Rgb(r, g, b) = bg { (r, g, b) } else { (0, 0, 0) };
    let px = crate::art::loaderart::shrink(cv, ART_K, bagart::rgb, bgc);
    let col = |p: Option<(u8, u8, u8)>| p.map_or(bg, |(r, g, b)| Color::Rgb(r, g, b));
    for cy in 0..(px.len() / 2) as u16 {
        for cx in 0..px.first().map_or(0, Vec::len) as u16 {
            let (top, bot) = (px[2 * cy as usize][cx as usize], px[2 * cy as usize + 1][cx as usize]);
            if (top.is_none() && bot.is_none()) || !crate::ui::pointer::inside(clip, x + cx, y + cy) { continue; }
            buf[(x + cx, y + cy)].set_char('▀').set_fg(col(top)).set_bg(col(bot));
        }
    }
}

#[cfg(test)]
pub mod tests {
    use super::*;
    use crate::ui::pointer::tests::click;
    use ratatui::backend::TestBackend;
    use std::fs;

    pub const CHAR_NEW: &str = "# CHARACTER\n| field | value |\n|---|---|\n| name | Rian Voss |\n\n## Skills (0-5)\n| skill | rating | desc |\n|---|---|---|\n| lore | 3 | old books |\n| observation | 4 | sharp eyes |\n\n## Abilities\n| ability | rank | desc |\n|---|---|---|\n| resonance sense | 1 | hears the gears |\n\n## Equipment / resources\n| item | kind | slot | qty | note |\n|---|---|---|---|---|\n| ink-dipped calipers | tool | main-hand | 1 | used to measure time's gaps |\n| broken pocket watch | trinket | pack | 1 | shattered face, reversed hands |\n| iron buckler | shield | pack | 1 | dented rim |\n| greatsword | weapon | pack | 1 | heavy two-hander |\n| rope | misc | pack | 3 | hemp, 30 ft |\n\n## Skill tree\n| node | name | branch | kind | tier | requires | cost_dp | status | desc | since |\n|---|---|---|---|---|---|---|---|---|---|\n| sk:lore | Lore | Craft | skill | 3 | - | 8 | owned | knows the old texts | T0000 |\n| ab:resonance-sense | Resonance Sense | Clockwork | ability | 1 | sk:lore>=3 | 4 | owned | hears the gears turn | T0000 |\n| ab:resonance-sense@2 | Resonance Sense II | Clockwork | ability | 2 | ab:resonance-sense | 8 | available | hears through walls | T0004 |\n| sp:gap-reading | Gap Reading | Clockwork | specialization | 1 | sk:observation>=5 | 6 | locked | reads the gaps in time | T0007 |\n| sk:lore@4 | Lore 4 | Craft | skill | 4 | sk:lore | 10 | available | | T0002 |\n";
    pub const STATE: &str = "| field | value |\n|---|---|\n| last_turn | T0010 |\n| dp | 9 |\n| resources | coin=12, chalk=2 |\n| equipped | main-hand=ink-dipped calipers; off-hand=; body=; head=; accessory= |\n";

    /// A synthetic campaign in the temp dir (TMP = D:\_tgt4a\tmp in the test runs), never a real save.
    pub fn camp(name: &str, ch: &str) -> PathBuf {
        let d = std::env::temp_dir().join(format!("lb-charview-{}-{name}", std::process::id()));
        let _ = fs::remove_dir_all(&d);
        fs::create_dir_all(&d).unwrap();
        fs::write(d.join("CHARACTER.md"), ch).unwrap();
        fs::write(d.join("STATE.md"), STATE).unwrap();
        fs::write(d.join("CAMPAIGN.md"), "| field | value |\n|---|---|\n| genre | clockwork fantasy |\n").unwrap();
        d
    }

    fn shot(v: &View, w: u16, h: u16, hover: Option<(u16, u16)>) -> (String, Buffer) {
        let mut term = Terminal::new(TestBackend::new(w, h)).unwrap();
        let t = Theme::new((255, 179, 71));
        term.draw(|f| v.draw(f, f.area(), &t, hover, "", v.opened + std::time::Duration::from_secs(2))).unwrap();
        let buf = term.backend().buffer().clone();
        let text = (0..h).map(|y| (0..w).map(|x| buf[(x, y)].symbol()).collect::<String>()).collect::<Vec<_>>().join("\n");
        (text, buf)
    }
    fn find(text: &str, s: &str) -> (u16, u16) {
        for (y, row) in text.lines().enumerate() {
            if let Some(b) = row.find(s) { return (row[..b].chars().count() as u16, y as u16); }
        }
        panic!("{s:?} not on screen:\n{text}");
    }
    fn key(c: KeyCode) -> KeyEvent { crate::ui::pointer::key(c) }

    #[test]
    fn inventory_view_renders_and_equips() {
        let d = camp("inv", CHAR_NEW);
        let mut v = View::open(Kind::Inventory, d.clone(), "action_fantasy");
        assert_eq!(v.style, "sling");
        for (w, h) in [(120u16, 40u16), (80, 30)] {
            let (text, buf) = shot(&v, w, h, None);
            assert!(text.contains("INVENTORY") && text.contains("EQUIPPED") && text.contains("PACK (4)") && text.contains("DP 9"), "{w}x{h}\n{text}");
            assert!(text.contains("main hand") && text.contains("accessory") && text.contains("coin 12 · chalk 2"), "{w}x{h}\n{text}");
            assert!(text.contains("broken pock") && text.contains("rope ×3"), "{w}x{h}\n{text}");
            // the bag is half-blocks in the top-left, the strip below it
            assert_eq!(find(&text, "EQUIPPED"), (2, 17));
            assert!((0..16).any(|y| buf[(25, 1 + y)].symbol() == "▀"), "bag drawn");
            let (px, _) = find(&text, "PACK (");
            assert_eq!(px, 54, "pack column right of the 50-col bag column");
        }
        // selection starts on the equipped calipers: the detail shows its note + kind + slot
        let (text, _) = shot(&v, 120, 40, None);
        assert!(text.contains("tool · equipped · main-hand · ×1") && text.contains("used to measure time's gaps"), "{text}");
        // hover a pack card -> its detail
        let (x, y) = find(&text, "iron buckler");
        let (text, _) = shot(&v, 120, 40, Some((x, y + 1)));
        assert!(text.contains("shield · in the pack · ×1") && text.contains("dented rim"), "{text}");

        // keys: down to the buckler, enter -> picker defaults to off-hand, enter equips
        v.sel = v.order().iter().position(|&i| v.sheet.items[i].item == "iron buckler").unwrap();
        assert_eq!(v.sheet.items[v.selected().unwrap()].item, "iron buckler");
        assert_eq!(v.key(key(KeyCode::Enter)), Out::None);
        assert_eq!(v.pick, Some(1));
        let (text, _) = shot(&v, 80, 30, None);
        assert!(text.contains("EQUIP iron buckler") && text.contains("▸ off hand"), "{text}");
        let out = v.key(key(KeyCode::Enter));
        assert_eq!(out, Out::Queue("[app: equipment changed outside the story — off-hand: empty -> iron buckler]".into()));
        let ch = fs::read_to_string(d.join("CHARACTER.md")).unwrap();
        assert!(ch.contains("| iron buckler | shield | off-hand | 1 | dented rim |"), "{ch}");
        assert!(fs::read_to_string(d.join("STATE.md")).unwrap().contains("off-hand=iron buckler;"));
        assert_eq!(v.sheet.items[v.selected().unwrap()].item, "iron buckler", "selection follows the item");
        let (text, _) = shot(&v, 120, 40, None);
        assert!(text.contains("PACK (3)") && text.contains("off hand"), "{text}");

        // click the greatsword card -> picker; pick both-hands -> main + off cleared, the strip merges
        let (x, y) = find(&text, "greatsword");
        v.mouse(&click(x, y));
        assert_eq!(v.pick, Some(0));
        let (text, _) = shot(&v, 120, 40, None);
        let (x, y) = find(&text, "both hands");
        let out = v.mouse(&click(x, y));
        assert_eq!(out, Out::Queue("[app: equipment changed outside the story — main-hand: ink-dipped calipers -> empty; off-hand: iron buckler -> empty; both-hands: empty -> greatsword]".into()));
        let (text, _) = shot(&v, 120, 40, None);
        assert!(text.contains("both hands") && !text.contains("main hand") && text.contains("PACK (4)"), "{text}");

        // u unequips the selected (equipped) item; u again on a pack item -> an error notice, no write
        assert_eq!(v.sheet.items[v.selected().unwrap()].item, "greatsword");
        assert_eq!(v.key(key(KeyCode::Char('u'))), Out::Queue("[app: equipment changed outside the story — both-hands: greatsword -> empty]".into()));
        let before = fs::read_to_string(d.join("CHARACTER.md")).unwrap();
        v.sel = v.order().iter().position(|&i| v.sheet.items[i].item == "rope").unwrap();
        assert_eq!(v.key(key(KeyCode::Char('u'))), Out::Notice("⚠ already in pack: rope".into()));
        assert_eq!(fs::read_to_string(d.join("CHARACTER.md")).unwrap(), before);
        // esc closes the picker first, then the view; k switches to the tree
        v.key(key(KeyCode::Enter));
        assert_eq!(v.key(key(KeyCode::Esc)), Out::None);
        assert!(v.pick.is_none());
        v.key(key(KeyCode::Char('k')));
        assert_eq!(v.kind, Kind::Skills);
        assert_eq!(v.key(key(KeyCode::Esc)), Out::Close);
        let _ = fs::remove_dir_all(d);
    }

    /// parity fixes A1 / A5 + player-assets lookups: item art replaces the kind icon (8x8 alt in a card, 16x16 in the
    /// ITEM panel), the pins' context.
    #[test]
    fn views_busy_banner_and_imported_art() {
        let d = camp("art", CHAR_NEW);
        let mut v = View::open(Kind::Inventory, d.clone(), "action_fantasy");
        let (text, _) = shot(&v, 120, 40, None);
        let top = text.lines().next().unwrap();
        assert!(top.contains("◆ INVENTORY ▸ Rian Voss") && !top.contains("DP"), "A5: {top}");
        assert!(text.lines().last().unwrap().trim_end().ends_with("esc back   📌  art ▟"), "the pin ends the key bar\n{text}");
        // A1: the GM is mid-turn -> no write, a notice
        let before = fs::read_to_string(d.join("CHARACTER.md")).unwrap();
        v.busy = true;
        v.sel = v.order().iter().position(|&i| v.sheet.items[i].item == "iron buckler").unwrap();
        v.key(key(KeyCode::Enter));
        assert_eq!(v.key(key(KeyCode::Enter)), Out::Notice("⚠ The GM is writing — change equipment when the turn ends.".into()));
        assert_eq!(v.key(key(KeyCode::Char('u'))), Out::Notice("⚠ The GM is writing — change equipment when the turn ends.".into()));
        assert_eq!(fs::read_to_string(d.join("CHARACTER.md")).unwrap(), before);
        v.busy = false;
        // the pin's context: the selected item (a weapon is tagged weapon)
        assert_eq!(v.pin_ctx(), ("item", "iron buckler".to_string()));
        v.sel = v.order().iter().position(|&i| v.sheet.items[i].item == "greatsword").unwrap();
        assert_eq!(v.pin_ctx(), ("weapon", "greatsword".to_string()));
        // item art: the rope card and the ITEM panel draw the imported picture
        let pic = crate::art::assetui::tests::fixture_pic();
        assetlib::import_picture(&d, &pic, "item", "Rope", "coiled hemp", "file").unwrap();
        v.sel = v.order().iter().position(|&i| v.sheet.items[i].item == "rope").unwrap();
        let (text, plain) = shot(&v, 120, 40, None);
        v.load_art();
        let (text2, buf) = shot(&v, 120, 40, None);
        let a = assetlib::load(&d, "item-rope").unwrap();
        let cols: Vec<Color> = crate::art::assetui::pixels(a.alt.as_deref().unwrap()).into_iter().flatten().flatten().map(|(r, g, b)| Color::Rgb(r, g, b)).collect();
        let (x, y) = find(&text2, "rope ×3");
        assert_eq!(find(&text, "rope ×3"), (x, y), "same card");
        let card = |b: &Buffer| (0..4u16).flat_map(|dy| (0..8u16).map(move |dx| (x - 9 + dx, y + dy))).map(|p| (b[p].fg, b[p].bg)).collect::<Vec<_>>();
        assert_ne!(card(&buf), card(&plain), "the kind icon is replaced");
        assert!(card(&buf).iter().any(|(f, b)| cols.contains(f) || cols.contains(b)), "art colours in the card");
        let (_, iy) = find(&text2, " ITEM ");
        let panel = (1..9u16).flat_map(|dy| (0..16u16).map(move |dx| (54 + dx, iy + dy))).filter(|&p| buf[p].symbol() == "▀").count();
        assert!(panel > 20, "16x16 art in the ITEM panel ({panel} cells)\n{text2}");
        let _ = fs::remove_dir_all(d);
    }

    #[test]
    fn combine_queued_lines() {
        let l = |s: &str| format!("{PREFIX}{s}]");
        assert_eq!(combine(&[]), None);
        assert_eq!(combine(&[l("main-hand: a -> b")]), Some(l("main-hand: a -> b")));
        assert_eq!(combine(&[l("main-hand: a -> b"), l("main-hand: b -> c; off-hand: empty -> d")]), Some(l("main-hand: a -> c; off-hand: empty -> d")));
        assert_eq!(combine(&[l("head: empty -> hat"), l("head: hat -> empty")]), None, "back where it started");
    }
}
