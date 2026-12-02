//! Player assets, Phase 2 (docs/features/player-assets.md "Input UI" + "Lookup when drawing"): the import
//! dialog (an overlay like Settings, opened by the 📌 pin / ctrl+o on the play screen, INVENTORY, SKILL TREE and
//! the New Game forge) and the lookups the stage band / inventory / skill tree / forge draw imported art with.
//! The converter + library are pixelate.rs / assetlib.rs (Phase 1); this file only wires them in.
use crate::art::assetlib::{self, Entry};
use crate::art::lpc_look::{self, Rows};
use serde_json::Value;
use crate::ui::hud::strip_tags;
use crate::art::pixel_scene::Px;
use crate::art::pixelate::{self, Asset, Picture};
use crate::ui::screens::Field;
use crate::ui::theme::Theme;
use crossterm::event::{KeyCode, KeyEvent, KeyModifiers, MouseEvent};
use ratatui::prelude::*;
use ratatui::widgets::{Block, BorderType, Borders, Clear, Paragraph, Wrap};
use std::cell::{Cell, RefCell};
use std::path::{Path, PathBuf};
use std::sync::mpsc;

/// The tag choices, in cycle order (outfit slots are their own choices).
pub const TAGS: [&str; 11] = ["hero", "outfit:head", "outfit:torso", "outfit:legs", "outfit:cloak", "item", "weapon", "background", "scene", "npc", "skill"];
pub const PIN: &str = " 📌 art ";
pub const FORGE_PIN: &str = " 📌 import your hero's look ";

// ------------------------------------------------------------------------------------------ pixels
fn rgb_hex(h: &str) -> (u8, u8, u8) {
    let v = u32::from_str_radix(h.trim_start_matches('#'), 16).unwrap_or(0);
    ((v >> 16) as u8, (v >> 8) as u8, v as u8)
}

/// A stored asset -> rows of px (None = clear).
pub fn pixels(a: &Asset) -> Vec<Vec<Px>> {
    let pal: Vec<(u8, u8, u8)> = a.palette.iter().map(|h| rgb_hex(h)).collect();
    a.rows.iter().map(|r| (0..r.len() / 2).map(|i| r.get(2 * i..2 * i + 2).and_then(|s| usize::from_str_radix(s, 16).ok()).and_then(|k| pal.get(k).copied())).collect()).collect()
}

/// Nearest-neighbour fit of px into w x h, aspect kept, centred (up or down).
pub fn fit(px: &[Vec<Px>], w: usize, h: usize) -> Vec<Vec<Px>> {
    let (aw, ah) = (px.first().map_or(0, Vec::len), px.len());
    let mut out = vec![vec![None; w]; h];
    if aw == 0 || ah == 0 || w == 0 || h == 0 { return out; }
    let (ow, oh) = if aw * h <= ah * w { ((aw * h / ah).max(1), h) } else { (w, (ah * w / aw).max(1)) };
    let (x0, y0) = ((w - ow) / 2, (h - oh) / 2);
    for y in 0..oh { for x in 0..ow { out[y0 + y][x0 + x] = px[y * ah / oh][x * aw / ow]; } }
    out
}

/// px as ▀ half-blocks into r (2 px rows per cell); clear px show `bg`, fully clear cells are left alone.
pub fn paint(buf: &mut Buffer, r: Rect, px: &[Vec<Px>], bg: Color) {
    let col = |p: Px| p.map_or(bg, |(r, g, b)| Color::Rgb(r, g, b));
    let at = |x: usize, y: usize| px.get(y).and_then(|row| row.get(x)).copied().flatten();
    for cy in 0..r.height {
        for cx in 0..r.width {
            let (t, b) = (at(cx as usize, 2 * cy as usize), at(cx as usize, 2 * cy as usize + 1));
            let p = Position::new(r.x + cx, r.y + cy);
            if (t.is_none() && b.is_none()) || !buf.area.contains(p) { continue; }
            buf[p].set_char('▀').set_fg(col(t)).set_bg(col(b));
        }
    }
}

// ------------------------------------------------------------------------------------------ lookups
/// Banner form (python hud.short): tags stripped, cut at the first `;`, trailing `.` dropped.
fn short(s: &str) -> String { strip_tags(s).split(';').next().unwrap_or("").trim().trim_end_matches('.').trim().to_string() }

/// Imported-art targets for the current place, most specific first (python hud.place_keys): the HUD place
/// ("Castle Wolf, the gate") and its first comma part ("Castle Wolf" = the dialog's pre-fill).
pub fn place_keys(h: &crate::ui::hud::Hud) -> Vec<String> {
    let p = short(&h.position);
    let first = p.split(',').next().unwrap_or("").trim().to_string();
    let mut out: Vec<String> = vec![];
    for k in [p, first] { if !k.is_empty() && !out.contains(&k) { out.push(k); } }
    out
}
/// The scene title as a scene key.
pub fn scene_key(h: &crate::ui::hud::Hud) -> String { short(&h.scene) }

/// The imported background (else scene; the scene title is a scene key too) for the current place.
pub fn place_entry(dir: &Path, h: &crate::ui::hud::Hud) -> Option<Entry> {
    let keys = place_keys(h);
    let mut scene = keys.clone();
    scene.extend(Some(scene_key(h)).filter(|k| !k.is_empty()));
    [("background", keys), ("scene", scene)].into_iter().find_map(|(kind, ks)| ks.iter().find_map(|k| assetlib::find(dir, kind, k)))
}

/// A typed / dropped path: surrounding quotes and a PowerShell `& '...'` wrapper stripped.
pub fn clean_path(s: &str) -> String {
    let s = s.trim();
    let s = s.strip_prefix("& ").unwrap_or(s).trim();
    s.trim_matches(|c| c == '"' || c == '\'').trim().to_string()
}

// ------------------------------------------------------------------------------------------ dialog
/// What the dialog pre-fills from where it was opened.
#[derive(Clone, Default, Debug)]
pub struct Ctx {
    pub tag: &'static str,
    pub place: String,
    pub item: String,
    pub node: String,
    pub npc: String,
}
impl Ctx {
    fn target(&self, tag: &str) -> String {
        match tag.split(':').next().unwrap_or("") {
            "item" | "weapon" => self.item.clone(),
            "background" | "scene" => self.place.clone(),
            "npc" => self.npc.clone(),
            "skill" => self.node.clone(),
            _ => String::new(),
        }
    }
}

/// lpc-look.md: pictures that become LOOK rows only (no pixels), and those that keep their pixels (the bag icon) +
/// an item:<slug> LOOK row when LPC can wear them.
pub const LOOK_KINDS: [&str; 3] = ["hero", "npc", "outfit"];
pub const WORN_KINDS: [&str; 2] = ["weapon", "item"];

/// A forge hero look (LOOK rows from a picture / ctrl+l) waiting for its campaign folder (written on the first save).
#[derive(Clone, Debug, PartialEq)]
pub struct Pending { pub look: Rows }

impl Pending {
    /// Into the campaign's LOOK.md -> the notice.
    pub fn write(&self, dir: &Path) -> Result<String, String> {
        save_look(dir, "hero", &self.look).map_err(|e| e.to_string())?;
        Ok("📌 your hero's look is saved with the campaign — /look adjusts it".into())
    }
}

/// Merge LOOK rows (a picture's) into the character's saved ones.
pub fn save_look(dir: &Path, who: &str, rows: &Rows) -> std::io::Result<()> {
    let mut all = lpc_look::rows_of(&lpc_look::load(Some(dir)), who).cloned().unwrap_or_default();
    for (k, r) in rows {
        match all.iter_mut().find(|x| x.0 == *k) { Some(x) => x.1 = r.clone(), None => all.push((k.clone(), r.clone())) }
    }
    lpc_look::save(dir, who, &all)
}

/// Whose look a picture with this tag + target sets: hero, or npc:<id>.
pub fn who_for(tag: &str, target: &str) -> String {
    if tag.split(':').next() != Some("npc") { return "hero".into(); }
    lpc_look::npc_key(target)
}

#[derive(Debug, PartialEq)]
pub enum DOut { None, Close, Saved(String), Pending(Option<Pending>) }

/// The inputs behind the buttons (tests swap in fakes: no real dialog, network or clipboard).
#[derive(Clone, Copy)]
pub struct Io {
    pub pick: fn() -> Option<String>,
    pub url: fn(&str) -> Result<Picture, String>,
    pub clip: fn() -> Result<Option<Picture>, String>,
}
impl Default for Io {
    fn default() -> Io { Io { pick: pixelate::pick_file, url: pixelate::from_url, clip: pixelate::from_clipboard } }
}

#[derive(Clone, Copy, Debug, PartialEq)]
enum Hit { Browse, Paste, Tag(i32), Focus(usize), Accept, Remove, Cancel }

type Job = mpsc::Receiver<Result<Option<(Picture, String, String)>, String>>;

pub struct ArtDlg {
    /// the campaign library (None = the forge: the hero is kept in memory, see Pending)
    pub dir: Option<PathBuf>,
    tags: Vec<&'static str>,
    tag: usize,
    ctx: Ctx,
    pub path: Field,
    pub target: Field,
    pub caption: Field,
    pub focus: usize,
    /// the loaded picture + its source (file | clipboard | url:<host>)
    pic: Option<(Picture, String)>,
    pub preview: Option<Asset>,
    kind: &'static str,
    pub existing: Option<Entry>,
    pending: Option<Pending>,
    /// the player typed a caption: kept; else it follows the selected tag + target's saved caption
    typed: bool,
    pub msg: String,
    bad: bool,
    job: Option<Job>,
    pub io: Io,
    hits: RefCell<Vec<(Rect, Hit)>>,
    /// the preview's cells at the last draw + its identity (HD key)
    pv: Cell<Rect>,
    pub rev: u64,
    /// lpc-look.md: the picture's LOOK rows, the LPC figure they give (the preview), the forge's hero spec, the
    /// save's specs by who (one index sync each)
    pub rows: Rows,
    pub fig: Option<Value>,
    spec0: Option<Value>,
    specs: RefCell<std::collections::HashMap<String, Option<Value>>>,
}

impl ArtDlg {
    pub fn new(dir: PathBuf, ctx: Ctx) -> ArtDlg {
        let mut d = ArtDlg::base(Some(dir), TAGS.to_vec(), ctx, None, None);
        d.set_tag(TAGS.iter().position(|t| *t == d.ctx.tag).unwrap_or(0));
        d
    }
    /// New Game: the hero only, kept in memory until the campaign folder exists. spec = the forge's LPC hero (the
    /// picture dresses it: LOOK rows, no pixels).
    pub fn forge(pending: Option<&Pending>, spec: Option<Value>) -> ArtDlg {
        let mut d = ArtDlg::base(None, vec!["hero"], Ctx { tag: "hero", ..Default::default() }, pending.cloned(), spec);
        d.set_tag(0);
        d
    }
    fn base(dir: Option<PathBuf>, tags: Vec<&'static str>, ctx: Ctx, pending: Option<Pending>, spec0: Option<Value>) -> ArtDlg {
        ArtDlg {
            dir, tags, tag: 0, ctx,
            path: Field::new("Picture: file path or image link  (⏎ load · drag a file here)", r"C:\pictures\castle.png  or  https://…/castle.png", ""),
            target: Field::new("For", "what it belongs to", ""),
            caption: Field::new("Caption (optional — the GM sees it)", "e.g. wolf-head banner over grey walls", ""),
            focus: 0, pic: None, preview: None, kind: "", existing: None, pending, typed: false, msg: String::new(), bad: false, job: None,
            io: Io::default(), hits: Default::default(), pv: Cell::new(Rect::default()), rev: 0,
            rows: vec![], fig: None, spec0, specs: Default::default(),
        }
    }

    pub fn tag(&self) -> &'static str { self.tags[self.tag] }
    fn kind_of(&self) -> &'static str { self.tag().split(':').next().unwrap_or("") }

    fn set_tag(&mut self, i: usize) {
        self.tag = i;
        self.target.set(&self.ctx.target(self.tag()));
        self.refresh();
    }

    fn say(&mut self, m: impl Into<String>, bad: bool) { self.msg = m.into(); self.bad = bad; }

    /// The character the picture dresses: the given spec (the forge), else the save's (cached per who).
    fn base_spec(&self, who: &str) -> Option<Value> {
        if self.spec0.is_some() || self.dir.is_none() { return self.spec0.clone(); }
        let mut c = self.specs.borrow_mut();
        // ponytail: one index sync per character per dialog; a worker thread if big saves make it noticeable
        c.entry(who.to_string()).or_insert_with(|| crate::ui::stage::save_look_spec(self.dir.as_deref()?, if who == "hero" { "@protagonist" } else { who })).clone()
    }

    /// Existing art for (tag, target) + the preview: the loaded picture converted for this tag's size, else the
    /// art already in the library. lpc-look.md: a hero / npc / outfit picture -> LOOK rows on the LPC figure (no
    /// pixels); a weapon / item keeps its pixels + an item:<slug> row.
    fn refresh(&mut self) {
        let tag = self.tag();
        let look = LOOK_KINDS.contains(&self.kind_of());
        self.existing = if look { None } else { self.dir.as_deref().and_then(|d| match assetlib::parse_tag(tag, &self.target.v()) {
            Ok((t, g)) => assetlib::find(d, &t, if t.starts_with("outfit") { "" } else { &g }),
            Err(_) => None,
        }) };
        if !self.typed {
            let c = self.existing.as_ref().map(|e| e.caption.clone()).unwrap_or_default();
            self.caption.set(&c);
        }
        let kind = assetlib::target_of(tag);
        (self.rows, self.fig) = (vec![], None);
        if let Some((pic, _)) = &self.pic {
            if look {
                self.preview = None;
                self.kind = "";
            } else if self.kind != kind || self.preview.is_none() {
                match pixelate::convert(pic, kind) {
                    Ok(a) => { self.preview = Some(a); self.kind = kind; }
                    Err(e) => { self.preview = None; self.kind = ""; self.say(format!("⚠ {e}"), true); }
                }
            }
            if look || WORN_KINDS.contains(&self.kind_of()) {
                let (target, caption) = (self.target.v(), self.caption.v());
                if let Some(sp) = self.base_spec(&who_for(tag, &target)) {
                    let pic = &self.pic.as_ref().unwrap().0;
                    self.rows = lpc_look::from_picture(pic, tag, &target, &caption, Some(&sp));
                    if !self.rows.is_empty() {
                        let gear = if look { vec![] } else { vec![serde_json::json!({"name": target})] };
                        self.fig = Some(lpc_look::dress(&sp, &gear, Some(&self.rows), "teen"));
                    }
                }
            }
        } else {
            self.kind = "";
            self.preview = match (&self.dir, &self.existing) {
                (Some(d), Some(e)) => assetlib::load(d, &e.id),
                _ => None,
            };
            if let (None, Some(p), Some(sp)) = (&self.dir, &self.pending, &self.spec0) {
                self.fig = Some(lpc_look::apply(sp, Some(&p.look)));
            }
        }
        self.rev += 1;
    }

    /// The status line for a loaded picture (after "loaded W×H · source").
    fn look_note(&self) -> String {
        match (&self.preview, self.rows.is_empty()) {
            (None, false) => format!(" · LPC look: {} — Accept saves it (/look adjusts)", self.rows.iter().map(|r| r.0.as_str()).collect::<Vec<_>>().join(", ")),
            (None, true) => " · ⚠ no colours to match in that picture".into(),
            (Some(a), r) => format!(" · {}x{} {} ready{} — Accept saves it", a.w, a.h, a.kind, if r { "" } else { " + its LPC look" }),
        }
    }

    fn start(&mut self, what: &str, f: impl FnOnce() -> Result<Option<(Picture, String, String)>, String> + Send + 'static) {
        let (tx, rx) = mpsc::channel();
        std::thread::spawn(move || { let _ = tx.send(f()); });
        self.job = Some(rx);
        self.say(format!("{what}…"), false);
    }

    pub fn busy(&self) -> bool { self.job.is_some() }

    /// The path field: an http(s) link downloads (player-initiated only), anything else is a file.
    fn load_text(&mut self) {
        let v = clean_path(&self.path.v());
        if v.is_empty() { return self.say("type a file path or an image link first — or Browse… / ctrl+v", true); }
        let low = v.to_lowercase();
        if low.starts_with("http://") || low.starts_with("https://") {
            let url = self.io.url;
            self.start("downloading", move || { let src = pixelate::source_for_url(&v)?; url(&v).map(|p| Some((p, src, v))) });
        } else {
            self.start("reading", move || pixelate::from_path(&v).map(|p| Some((p, "file".into(), v))));
        }
    }

    fn browse(&mut self) {
        let pick = self.io.pick;
        self.start("choose a picture in the window that opened", move || match pick() {
            Some(p) => pixelate::from_path(&p).map(|pic| Some((pic, "file".into(), p))),
            None => Ok(None),
        });
    }

    fn paste(&mut self) {
        match (self.io.clip)() {
            Ok(Some(p)) => self.loaded(p, "clipboard".into(), "(clipboard image)".into()),
            Ok(None) => self.say("no picture on the clipboard — paste a file path or link as text instead", true),
            Err(e) => self.say(format!("⚠ clipboard: {e}"), true),
        }
    }

    /// Text pasted by the terminal (a dropped file's path): into the path field; an existing file loads at once,
    /// a link waits for ⏎.
    pub fn paste_text(&mut self, s: &str) {
        self.path.set(s.trim());
        self.focus = 0;
        if Path::new(&clean_path(s)).is_file() { self.load_text(); }
    }

    fn loaded(&mut self, p: Picture, src: String, shown: String) {
        let what = format!("loaded {}×{} · {}", p.w, p.h, if src == "file" { "file" } else { &src });
        self.path.set(&shown);
        self.pic = Some((p, src));
        self.preview = None;
        self.refresh();
        if self.preview.is_some() || self.fig.is_some() || LOOK_KINDS.contains(&self.kind_of()) {
            let note = self.look_note();
            self.say(what + &note, self.preview.is_none() && self.rows.is_empty());
        }
    }

    /// Background load finished? (each frame)
    pub fn tick(&mut self) {
        let Some(rx) = &self.job else { return };
        let r = match rx.try_recv() {
            Ok(r) => r,
            Err(mpsc::TryRecvError::Empty) => return,
            Err(mpsc::TryRecvError::Disconnected) => Err("the load was lost".into()),
        };
        self.job = None;
        match r {
            Ok(Some((p, src, shown))) => self.loaded(p, src, shown),
            Ok(None) => self.say("", false),
            Err(e) => self.say(format!("⚠ {e}"), true),
        }
    }

    fn accept(&mut self) -> DOut {
        let Some((pic, src)) = &self.pic else {
            self.say("load a picture first: Browse…, a path / link (⏎), or ctrl+v", true);
            return DOut::None;
        };
        let (tag, target, caption) = (self.tag(), self.target.v(), self.caption.v());
        if LOOK_KINDS.contains(&self.kind_of()) { // lpc-look.md: LOOK rows, no pixels
            if self.rows.is_empty() {
                self.say("⚠ no colours to match in that picture", true);
                return DOut::None;
            }
            let who = who_for(tag, &target);
            let Some(dir) = self.dir.clone() else {
                let mut look = self.pending.as_ref().map_or(vec![], |p| p.look.clone());
                for (k, r) in &self.rows { match look.iter_mut().find(|x| x.0 == *k) { Some(x) => x.1 = r.clone(), None => look.push((k.clone(), r.clone())) } }
                return DOut::Pending(Some(Pending { look }));
            };
            return match save_look(&dir, &who, &self.rows) {
                Ok(_) => DOut::Saved(format!("📌 saved as the LPC look of {who} — /look adjusts it")),
                Err(e) => { self.say(format!("⚠ {e}"), true); DOut::None }
            };
        }
        let (stored, tgt) = match assetlib::parse_tag(tag, &target) { Ok(x) => x, Err(e) => { self.say(format!("⚠ {e}"), true); return DOut::None; } };
        let Some(dir) = self.dir.clone() else { return DOut::None }; // the forge imports the hero only
        let what = if tgt.is_empty() { stored.clone() } else { format!("{stored} · {tgt}") };
        let r = match &self.existing {
            Some(e) => pixelate::convert(pic, assetlib::target_of(&stored)).and_then(|a| assetlib::replace(&dir, &e.id, &a, Some(&caption), Some(src), None)).map(|_| format!("📌 art replaced · {what}")),
            None => assetlib::import_picture(&dir, pic, tag, &target, &caption, src).map(|_| format!("📌 art saved · {what}")),
        };
        // a weapon / worn item: how it looks in the hero's hands
        let r = r.and_then(|m| if self.rows.is_empty() { Ok(m) } else { save_look(&dir, "hero", &self.rows).map(|_| m).map_err(|e| e.to_string()) });
        match r {
            Ok(m) => DOut::Saved(m),
            Err(e) => { self.say(format!("⚠ {e}"), true); DOut::None }
        }
    }

    fn remove(&mut self) -> DOut {
        if self.dir.is_none() {
            return if self.pending.is_some() { DOut::Pending(None) } else { self.say("nothing to remove", true); DOut::None };
        }
        let (Some(d), Some(e)) = (self.dir.clone(), self.existing.clone()) else { self.say("no art saved for this tag + target yet", true); return DOut::None };
        match assetlib::remove(&d, &e.id) {
            Ok(_) => DOut::Saved(format!("📌 art removed · {} {}", e.tag, e.target).trim_end().to_string()),
            Err(e) => { self.say(format!("⚠ {e}"), true); DOut::None }
        }
    }

    fn step_tag(&mut self, d: i32) {
        let n = self.tags.len() as i32;
        self.set_tag((self.tag as i32 + d).rem_euclid(n) as usize);
    }

    pub fn key(&mut self, k: KeyEvent) -> DOut {
        let ctrl = k.modifiers.contains(KeyModifiers::CONTROL);
        match k.code {
            KeyCode::Esc => return DOut::Close,
            KeyCode::Char('o') | KeyCode::Char('b') if ctrl => self.browse(),
            KeyCode::Char('v') if ctrl => self.paste(),
            KeyCode::Char('d') if ctrl => return self.remove(),
            KeyCode::Tab | KeyCode::Down => self.focus = (self.focus + 1) % 4,
            KeyCode::BackTab | KeyCode::Up => self.focus = (self.focus + 3) % 4,
            KeyCode::Enter if self.focus == 0 && !self.path.v().is_empty() && self.pic.as_ref().map_or(true, |_| !self.path_is_loaded()) => self.load_text(),
            KeyCode::Enter => return self.accept(),
            KeyCode::Left | KeyCode::Right | KeyCode::Char(' ') if self.focus == 1 => self.step_tag(if k.code == KeyCode::Left { -1 } else { 1 }),
            _ if ctrl => {}
            _ => {
                match self.focus {
                    0 => { if self.path.key(&k) && Path::new(&clean_path(&self.path.v())).is_file() { self.load_text(); } }
                    2 => { if self.target.key(&k) { self.refresh(); } }
                    3 => { if self.caption.key(&k) { self.typed = true; } }
                    _ => {}
                }
            }
        }
        DOut::None
    }

    /// ⏎ in the path field loads it unless that text is what is already loaded (then ⏎ accepts).
    fn path_is_loaded(&self) -> bool { self.pic.is_some() && self.msg.starts_with("loaded") }

    pub fn mouse(&mut self, m: &MouseEvent) -> DOut {
        let Some(crate::ui::pointer::Act::Click(x, y)) = crate::ui::pointer::act(m) else { return DOut::None };
        let hit = self.hits.borrow().iter().rev().find(|(r, _)| crate::ui::pointer::inside(*r, x, y)).map(|h| h.1);
        match hit {
            Some(Hit::Browse) => self.browse(),
            Some(Hit::Paste) => self.paste(),
            Some(Hit::Tag(d)) => { self.focus = 1; self.step_tag(d); }
            Some(Hit::Focus(i)) => self.focus = i,
            Some(Hit::Accept) => return self.accept(),
            Some(Hit::Remove) => return self.remove(),
            Some(Hit::Cancel) => return DOut::Close,
            None => {}
        }
        DOut::None
    }

    fn hit(&self, r: Rect, h: Hit) { self.hits.borrow_mut().push((r, h)); }

    fn button(&self, buf: &mut Buffer, x: u16, y: u16, clip: Rect, label: &str, st: Style, h: Hit) -> u16 {
        let s = format!(" {label} ");
        let w = Span::raw(s.as_str()).width() as u16;
        let r = Rect::new(x, y, w, 1).intersection(clip);
        if r.width > 0 && r.height > 0 { buf.set_stringn(r.x, r.y, &s, r.width as usize, st); self.hit(r, h); }
        x + w + 2
    }

    pub fn draw(&self, f: &mut Frame, area: Rect, t: &Theme) {
        self.hits.borrow_mut().clear();
        let (w, h) = (76u16.min(area.width), 22u16.min(area.height));
        let r = Rect::new(area.x + (area.width - w) / 2, area.y + (area.height - h) / 2, w, h);
        let keys = " tab field · ⏎ load / save · ctrl+o browse · ctrl+v paste · ctrl+d remove · esc ";
        let blk = Block::default().borders(Borders::ALL).border_type(BorderType::QuadrantOutside).border_style(Style::default().fg(t.accent))
            .title(Span::styled(" 📌 IMPORT ART ", t.label()))
            .title_bottom(Line::from(Span::styled(keys, t.muted())).right_aligned())
            .style(Style::default().bg(t.panel).fg(t.text));
        let inner = blk.inner(r);
        f.render_widget(Clear, r);
        f.render_widget(blk, r);
        t.bevel(f.buffer_mut(), r, true);
        if inner.width < 20 || inner.height < 4 { return; }
        let pw = if inner.width >= 60 { 32 } else { 0 };
        let left = Rect { x: inner.x + 1, width: inner.width.saturating_sub(pw + 3), ..inner };
        let row = |y: u16| Rect { y: inner.y + y, height: 1, ..left }.intersection(inner);
        let btn = Style::default().fg(t.accent).bg(t.panel_hi).add_modifier(Modifier::BOLD);
        // inputs
        let x = self.button(f.buffer_mut(), left.x, inner.y, inner, "Browse…", btn, Hit::Browse);
        let x = self.button(f.buffer_mut(), x, inner.y, inner, "Paste image", btn, Hit::Paste);
        if self.busy() { f.buffer_mut().set_stringn(x, inner.y, "⏳", 2, t.label()); }
        let field = |y: u16| Rect { y: inner.y + y, height: 2, ..left }.intersection(inner);
        self.path.draw(f, field(2), t, self.focus == 0);
        self.hit(field(2), Hit::Focus(0));
        // tag
        let tr = row(5);
        let on = self.focus == 1;
        f.render_widget(Paragraph::new(Span::styled("Tag", if on { t.label() } else { t.muted() })), tr);
        let tag = format!(" {} ", self.tag());
        let line = Line::from(vec![Span::styled(if on { "▸ " } else { "  " }, Style::default().fg(t.accent)), Span::styled("◂", t.label()),
            Span::styled(tag.clone(), if on { t.selected() } else { Style::default().fg(t.text).bg(t.panel_hi) }), Span::styled("▸", t.label()),
            Span::styled(if self.tags.len() > 1 { "  ←→ change" } else { "" }, t.muted())]);
        let tr1 = row(6);
        f.render_widget(Paragraph::new(line), tr1);
        let tw = Span::raw(tag.as_str()).width() as u16;
        self.hit(tr1, Hit::Focus(1));
        self.hit(Rect::new(tr1.x + 2, tr1.y, 1, 1).intersection(inner), Hit::Tag(-1));
        self.hit(Rect::new(tr1.x + 3 + tw, tr1.y, 1, 1).intersection(inner), Hit::Tag(1));
        if !self.tag().starts_with("hero") {
            self.target.draw(f, field(8), t, self.focus == 2);
            self.hit(field(8), Hit::Focus(2));
        }
        self.caption.draw(f, field(11), t, self.focus == 3);
        self.hit(field(11), Hit::Focus(3));
        // status: the message, else what is there already
        let status = if !self.msg.is_empty() { self.msg.clone() }
            else if let Some(e) = &self.existing { format!("art already saved for this ({}) — ⏎ replaces it, Remove deletes it", e.size) }
            else if self.dir.is_none() && self.pending.is_some() { "your hero's LPC look — ⏎ with a new picture replaces it".into() }
            else { "Browse…, a path / link, or ctrl+v: the picture becomes pixel art in the house palette".into() };
        let sr = Rect { y: inner.y + 14, height: 2, ..left }.intersection(inner);
        f.render_widget(Paragraph::new(Span::styled(status, if self.bad { Style::default().fg(t.bad) } else { t.muted() })).wrap(Wrap { trim: true }), sr);
        let by = inner.y + 17;
        if by < inner.bottom() {
            let x = self.button(f.buffer_mut(), left.x, by, inner, "Accept", t.selected(), Hit::Accept);
            let x = if self.existing.is_some() || (self.dir.is_none() && self.pending.is_some()) { self.button(f.buffer_mut(), x, by, inner, "Remove", Style::default().fg(t.bad).bg(t.panel_hi), Hit::Remove) } else { x };
            self.button(f.buffer_mut(), x, by, inner, "Cancel", btn, Hit::Cancel);
        }
        // live preview
        if pw > 0 {
            let pr = Rect::new(inner.right() - pw - 1, inner.y, pw, inner.height);
            let kind = self.preview.as_ref().map_or(String::new(), |a| format!(" {}×{}", a.w, a.h));
            f.buffer_mut().set_stringn(pr.x, pr.y, format!("PREVIEW{kind}"), pw as usize, t.label());
            let area = Rect { y: pr.y + 1, height: pr.height.saturating_sub(1), ..pr };
            self.pv.set(area);
            let buf = f.buffer_mut();
            for p in area.positions() { buf[p].set_char(' ').set_bg(t.panel_hi); }
            // lpc-look.md: a look picture shows the LPC figure its rows give, 1x from the head down (never scaled)
            let lpc = self.fig.as_ref().filter(|_| self.preview.is_none())
                .and_then(|sp| crate::ui::hud::portrait_crop(&crate::art::lpc_words::figure(sp, "walk", "down").stand, 2 * area.height as usize, area.width as usize));
            match (&self.preview, lpc) {
                (Some(a), _) => paint(buf, area, &fit(&pixels(a), area.width as usize, 2 * area.height as usize), t.panel_hi),
                (None, Some(px)) => paint(buf, area, &px, t.panel_hi),
                (None, None) => { buf.set_stringn(area.x + 1, area.y + area.height / 2, "no picture yet", pw as usize - 2, t.muted()); }
            }
        } else {
            self.pv.set(Rect::default());
        }
    }

    /// §5 HD preview (Sixel): (cells, grid at 2 px per column / 4 per row, x edges, y edges), None = nothing to show.
    pub fn hd(&self, cell: (u16, u16), bg: Color) -> Option<(Rect, Vec<Vec<Px>>, Vec<usize>, Vec<usize>)> {
        let (r, a) = (self.pv.get(), self.preview.as_ref()?);
        if r.width == 0 || r.height == 0 { return None; }
        let fill = match bg { Color::Rgb(r, g, b) => Some((r, g, b)), _ => Some((0, 0, 0)) };
        let g: Vec<Vec<Px>> = fit(&pixels(a), 2 * r.width as usize, 4 * r.height as usize).into_iter().map(|row| row.into_iter().map(|p| p.or(fill)).collect()).collect();
        Some((r, g, crate::art::sixel::edges(2 * r.width as usize, cell.0 as usize, 2, None), crate::art::sixel::edges(4 * r.height as usize, cell.1 as usize, 4, None)))
    }
}

#[cfg(test)]
pub mod tests {
    use super::*;
    use crate::ui::pointer::key;
    use ratatui::backend::TestBackend;

    pub fn fixture(f: &str) -> String { format!("{}/../python/rpgtui/data/pixelate_fixtures/{f}", env!("CARGO_MANIFEST_DIR")) }
    pub fn fixture_pic() -> Picture { pixelate::from_path(&fixture("figure_white.png")).unwrap() }
    fn wait(d: &mut ArtDlg) {
        for _ in 0..500 { d.tick(); if !d.busy() { return; } std::thread::sleep(std::time::Duration::from_millis(10)); }
        panic!("load never finished");
    }
    pub fn camp(name: &str) -> PathBuf {
        let d = std::env::temp_dir().join(format!("lb-assetui-{}-{name}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(&d).unwrap();
        d
    }
    fn typed(d: &mut ArtDlg, s: &str) { for c in s.chars() { d.key(key(KeyCode::Char(c))); } }
    fn shot(d: &ArtDlg) -> String {
        let mut term = Terminal::new(TestBackend::new(100, 30)).unwrap();
        term.draw(|f| d.draw(f, f.area(), &Theme::new((255, 179, 71)))).unwrap();
        let b = term.backend().buffer();
        (0..30).map(|y| (0..100).map(|x| b[(x, y)].symbol()).collect::<String>()).collect::<Vec<_>>().join("\n")
    }

    #[test]
    fn assetui_pixels_fit_and_figure() {
        let a = Asset { w: 2, h: 2, kind: "item".into(), palette: vec!["#ff0000".into(), "#0000ff".into()], rows: vec!["00..".into(), "..01".into()], alt: None };
        assert_eq!(pixels(&a), vec![vec![Some((255, 0, 0)), None], vec![None, Some((0, 0, 255))]]);
        let g = fit(&pixels(&a), 4, 2);
        assert_eq!((g[0][1], g[0][0], g[1][2]), (Some((255, 0, 0)), None, Some((0, 0, 255))), "centred, aspect kept");
        assert_eq!((clean_path(r"& 'C:\p\x.png'"), clean_path(r#" "D:\a b.png" "#)), (r"C:\p\x.png".to_string(), r"D:\a b.png".to_string()));
        let h = crate::ui::hud::Hud { position: "Castle Wolf, the gate".into(), scene: "The feast.".into(), ..Default::default() };
        assert_eq!((place_keys(&h), scene_key(&h)), (vec!["Castle Wolf, the gate".to_string(), "Castle Wolf".to_string()], "The feast".to_string()));
    }

    #[test]
    fn assetui_dialog_path_import_replace_remove() {
        let g = camp("dlg");
        let ctx = Ctx { tag: "background", place: "Castle Wolf".into(), item: "rope".into(), ..Default::default() };
        let mut d = ArtDlg::new(g.clone(), ctx);
        assert_eq!((d.tag(), d.target.v().as_str()), ("background", "Castle Wolf"), "pre-filled from the place");
        assert_eq!(d.accept(), DOut::None);
        assert!(d.msg.contains("load a picture first"));
        // a dropped path arrives quoted: stripped, loaded on a thread, previewed at the tag's size
        typed(&mut d, &format!("\"{}\"", fixture("scene.png")));
        d.key(key(KeyCode::Enter));
        wait(&mut d);
        assert!(d.msg.starts_with("loaded") && d.preview.as_ref().map(|a| (a.w, a.h)) == Some((384, 192)), "{}", d.msg);
        let text = shot(&d);
        assert!(text.contains("IMPORT ART") && text.contains("PREVIEW 384×192") && text.contains("◂ background ▸") && text.contains("Castle Wolf"), "{text}");
        assert!(text.contains('▀'), "half-block preview");
        // the tag changes the preview size + the pre-filled target
        d.focus = 1;
        d.key(key(KeyCode::Left));
        assert_eq!((d.tag(), d.preview.as_ref().unwrap().w), ("weapon", 32));
        assert_eq!(d.target.v(), "rope");
        d.key(key(KeyCode::Right));
        d.focus = 3;
        typed(&mut d, "wolf banner");
        assert!(matches!(d.key(key(KeyCode::Enter)), DOut::Saved(m) if m == "📌 art saved · background · Castle Wolf"));
        let e = assetlib::find(&g, "background", "castle wolf").unwrap();
        assert_eq!((e.caption.as_str(), e.source.as_str(), e.size.as_str()), ("wolf banner", "file", "384x192"));
        // reopened: the art is found; accept replaces (same id), Remove deletes
        let mut d = ArtDlg::new(g.clone(), Ctx { tag: "background", place: "Castle Wolf".into(), ..Default::default() });
        assert_eq!(d.existing.as_ref().map(|e| e.id.as_str()), Some("background-castle-wolf"));
        assert_eq!(d.preview.as_ref().map(|a| a.w), Some(384), "the saved art previews");
        assert!(shot(&d).contains("Remove"));
        d.paste_text(&fixture("figure_white.png"));
        wait(&mut d);
        assert!(matches!(d.key(key(KeyCode::Enter)), DOut::Saved(m) if m.starts_with("📌 art replaced")));
        assert_eq!(assetlib::entries(&g).len(), 1);
        let mut d = ArtDlg::new(g.clone(), Ctx { tag: "background", place: "Castle Wolf".into(), ..Default::default() });
        assert!(matches!(d.key(crate::ui::pointer::ctrl('d')), DOut::Saved(m) if m.starts_with("📌 art removed")));
        assert!(assetlib::entries(&g).is_empty() && !g.join("ASSETS").join("background-castle-wolf.json").exists());
        // a bad file is an error message, nothing saved
        let mut d = ArtDlg::new(g.clone(), Ctx { tag: "item", item: "rope".into(), ..Default::default() });
        d.paste_text(&g.join("nope.png").to_string_lossy());
        assert!(!d.busy(), "a pasted path that is no file waits for ⏎");
        d.key(key(KeyCode::Enter));
        wait(&mut d);
        assert!(d.msg.starts_with('⚠') && d.preview.is_none(), "{}", d.msg);
        let _ = std::fs::remove_dir_all(g);
    }

    #[test]
    fn assetui_dialog_url_browse_clipboard_mocked() {
        let g = camp("io");
        let mut d = ArtDlg::new(g.clone(), Ctx { tag: "npc", npc: "Nella Saye".into(), ..Default::default() });
        d.io = Io { pick: || Some(fixture("figure_white.png")), url: |u| if u.ends_with("ok.png") { Ok(fixture_pic()) } else { Err("download failed (404 Not Found)".into()) }, clip: || Ok(None) };
        typed(&mut d, "https://Example.com/x/missing.png");
        d.key(key(KeyCode::Enter));
        wait(&mut d);
        assert_eq!(d.msg, "⚠ download failed (404 Not Found)");
        d.path.set("ftp://example.com/ok.png");
        d.key(key(KeyCode::Enter));
        wait(&mut d);
        assert!(d.msg.starts_with('⚠') && d.preview.is_none(), "only http(s) downloads: {}", d.msg);
        d.path.set("https://Example.com/x/ok.png");
        d.key(key(KeyCode::Enter));
        wait(&mut d);
        assert!(d.msg.contains("url:example.com") && d.preview.is_none() && (!crate::art::lpc::available() || !d.rows.is_empty()), "{}", d.msg);
        if crate::art::lpc::available() { // lpc-look.md: an npc picture = LOOK rows, no ASSETS row
            assert!(matches!(d.key(key(KeyCode::Enter)), DOut::Saved(m) if m == "📌 saved as the LPC look of npc:nella-saye — /look adjusts it"));
            assert!(assetlib::find(&g, "npc", "nella saye").is_none() && lpc_look::rows_of(&lpc_look::load(Some(&g)), "npc:nella-saye").is_some());
        }
        // a weapon keeps its pixels (the bag icon) + an item:<slug> LOOK row
        let mut d = ArtDlg::new(g.clone(), Ctx { tag: "weapon", item: "Moon Blade".into(), ..Default::default() });
        d.io = Io { pick: || Some(fixture("figure_white.png")), url: |_| Ok(pixelate::from_path(&fixture("sword_alpha.png")).unwrap()), clip: || Ok(None) };
        d.path.set("https://Example.com/x/ok.png");
        d.key(key(KeyCode::Enter));
        wait(&mut d);
        assert!(matches!(d.key(key(KeyCode::Enter)), DOut::Saved(_)));
        let e = assetlib::find(&g, "weapon", "moon blade").unwrap();
        assert_eq!(e.source, "url:example.com", "host only, never the full link");
        if crate::art::lpc::available() { assert!(lpc_look::get(lpc_look::rows_of(&lpc_look::load(Some(&g)), "hero").unwrap(), "item:moon-blade").is_some()); }
        // clipboard: no image -> a message; Browse (ctrl+o) -> the picked file
        d.key(crate::ui::pointer::ctrl('v'));
        assert!(d.msg.contains("no picture on the clipboard"));
        d.key(crate::ui::pointer::ctrl('o'));
        wait(&mut d);
        assert!(d.msg.starts_with("loaded") && d.path.v().ends_with("figure_white.png"));
        // forge: hero only, kept in memory as LOOK rows on the forge's LPC hero
        if !crate::art::lpc::available() { let _ = std::fs::remove_dir_all(g); return; }
        let mut f = ArtDlg::forge(None, crate::art::lpc_words::heroes().get("wuxia").map(|w| w["spec"].clone()));
        f.io = d.io;
        f.key(crate::ui::pointer::ctrl('o'));
        wait(&mut f);
        assert!(f.preview.is_none() && f.fig.is_some() && f.msg.contains("LPC look:"), "{}", f.msg);
        match f.key(key(KeyCode::Enter)) {
            DOut::Pending(Some(p)) => assert!(!p.look.is_empty() && p.look.iter().all(|(k, _)| !k.starts_with("item:"))),
            o => panic!("{o:?}"),
        }
        let _ = std::fs::remove_dir_all(g);
    }
}
