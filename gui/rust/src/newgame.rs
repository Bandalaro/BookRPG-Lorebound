//! New Game: the TUI's Character Forge (rust/src/ui/screens.rs NewGame) on the shared XRC page set `newgame_pane`.
//! World (worlds + Educational + your own world + from a world pack) -> Campaign -> Hero -> Begin. The result is the
//! TUI's NewGameResult; Begin unwraps a pack / New Game+ like title.rs and hands the brief to the window.
//! The cloak swatches (hallart::SWATCHES, the TUI's c key) recolour the forge hero (hallart::swap) and go in the result.
//! Not here yet: hero picture import, ctrl+l Look in the forge, the pack year picker.
//! Twin: gui/python/lorebound_gui/newgame.py (same widgets, same rows, same result).
use crate::{title, Msg, State, Ui};
use lorebound_core::ai::suggest;
use lorebound_core::art::{lpc, lpc_words};
use lorebound_core::core::validate::{clamp_rating, RATINGS};
use lorebound_core::pack::{legacy, worldpack};
use lorebound_core::ui::hallart::{self, SWATCHES};
use lorebound_core::ui::screens::{self, genre_entries, GenreEntry, NewGameResult, EDU_MODES};
use lorebound_core::world::{catalog, difficulty};
use serde_json::Value;
use std::path::{Path, PathBuf};
use std::rc::Rc;
use wxdragon::prelude::*;
use wxdragon::xrc::WindowXrcMethods;

const STEPS: [&str; 4] = ["World", "Campaign", "Hero", "Begin"];
const PAGES: [&str; 4] = ["p_world", "p_campaign", "p_hero", "p_ready"];
const EDU_WORLD: &str = "mystery"; // screens.rs EDU_WORLD (private)
const HERO_FIELDS: [&str; 6] = ["hero-name", "hero-role", "hero-age", "hero-look", "hero-personality", "hero-goal"];
const DIE: &str = "\u{2684}";

fn page_fields(step: usize) -> &'static [&'static str] {
    match step { 0 => &["own-genre"], 1 => &["camp-name", "pitch"], 2 => &HERO_FIELDS, _ => &[] }
}

/// The forge's widgets (looked up once from the XRC pane).
pub struct Ng {
    pub pane: Panel,
    pub art: Panel,
    f: Vec<(&'static str, TextCtrl)>,
    d: Vec<(&'static str, Button)>,
    worlds_list: ListBox,
    genres: ListBox,
    edu: Choice,
    packs_list: ListBox,
    rating: Choice,
    diff: Choice,
    iron: CheckBox,
    cls: Choice,
    cloak: Choice,
    card: ListCtrl,
    pages: Vec<Panel>,
    own_row: Panel,
    hint: StaticText,
    pub msg_t: StaticText,
    steps: StaticText,
    next_b: Button,
    back_b: Button,
    hero_box: Panel,
    hero_name: StaticText,
    hero_role: StaticText,
}

/// The forge's state (python NewGame attributes).
#[derive(Default)]
pub struct NgState {
    pub step: usize,
    pub world: String,
    worlds: Vec<String>,
    ids: Vec<String>, // worlds + edu, own, pack
    packs: Vec<PathBuf>,
    legends: Vec<Value>,
    genre_rows: Vec<Option<usize>>, // genres list row -> genre_entries index (None: a group heading)
    cards: Vec<Value>,
    pub busy: Vec<String>,
    pub frames: (Vec<crate::Rows>, usize, usize),
    pub key: u64,
}

fn x<T: wxdragon::xrc::XrcSupport + WxWidget>(pane: &Panel, n: &str) -> T {
    pane.find_child_by_xrc_name(n).unwrap_or_else(|| panic!("{n}"))
}

impl Ng {
    pub fn new(pane: &Panel) -> Ng {
        let fields = suggest::FIELDS;
        let ng = Ng {
            pane: pane.clone(),
            art: x(pane, "ng_hero_art"),
            f: fields.iter().map(|k| (*k, x(pane, &format!("f_{k}")))).collect(),
            d: fields.iter().chain(["world", "rating"].iter()).map(|k| (*k, x(pane, &format!("d_{k}")))).collect(),
            worlds_list: x(pane, "ng_worlds"),
            genres: x(pane, "ng_genres"),
            edu: x(pane, "ng_edu"),
            packs_list: x(pane, "ng_packs"),
            rating: x(pane, "ng_rating"),
            diff: x(pane, "ng_difficulty"),
            iron: x(pane, "ng_ironman"),
            cls: x(pane, "ng_class"),
            cloak: x(pane, "ng_cloak"),
            card: x(pane, "ng_card"),
            pages: PAGES.iter().map(|p| x(pane, p)).collect(),
            own_row: x(pane, "ng_own_row"),
            hint: x(pane, "ng_hint"),
            msg_t: x(pane, "ng_msg"),
            steps: x(pane, "ng_steps"),
            next_b: x(pane, "ng_next"),
            back_b: x(pane, "ng_back"),
            hero_box: x(pane, "ng_hero"),
            hero_name: x(pane, "ng_hero_name"),
            hero_role: x(pane, "ng_hero_role"),
        };
        for (_, label, _) in RATINGS { ng.rating.append(label); }
        for v in difficulty::LEVELS { ng.diff.append(&format!("{} \u{2014} {}", difficulty::label(v), difficulty::blurb(v))); }
        for (_, label) in EDU_MODES { ng.edu.append(label); }
        for (name, _) in SWATCHES { ng.cloak.append(name); }
        ng.card.insert_column(0, "", ListColumnFormat::Left, 120);
        ng.card.insert_column(1, "", ListColumnFormat::Left, 560);
        ng
    }
    fn tf(&self, k: &str) -> &TextCtrl { &self.f.iter().find(|(n, _)| *n == k).unwrap().1 }
    fn db(&self, k: &str) -> &Button { &self.d.iter().find(|(n, _)| *n == k).unwrap().1 }
    fn v(&self, k: &str) -> String { self.tf(k).get_value().trim().to_string() }
    fn msg(&self, t: &str) { self.msg_t.set_label(t); }
    pub fn text_ctrls(&self) -> impl Iterator<Item = &(&'static str, TextCtrl)> { self.f.iter() }
}

// ------------------------------------------------------------------ wiring
pub fn bind(ui: &Rc<Ui>, st: &Rc<State>) {
    let ng = &ui.ng;
    { let (ui, st) = (ui.clone(), st.clone()); ng.worlds_list.on_selection_changed(move |_| world_highlighted(&ui, &st)); }
    { let (ui, st) = (ui.clone(), st.clone()); ng.worlds_list.on_item_double_clicked(move |_| world_picked(&ui, &st)); }
    { let (ui, st) = (ui.clone(), st.clone()); ng.genres.on_selection_changed(move |_| genre_picked(&ui, &st)); }
    { let (ui, st) = (ui.clone(), st.clone()); ng.edu.on_selection_changed(move |_| lock_rating(&ui, &st)); }
    { let (ui, st) = (ui.clone(), st.clone()); ng.rating.on_selection_changed(move |_| lock_rating(&ui, &st)); }
    { let (ui, st) = (ui.clone(), st.clone()); ng.cloak.on_selection_changed(move |_| hero_changed(&ui, &st)); }
    { let (ui, st) = (ui.clone(), st.clone()); ng.next_b.on_click(move |_| next(&ui, &st)); }
    { let (ui, st) = (ui.clone(), st.clone()); ng.back_b.on_click(move |_| back(&ui, &st)); }
    for (k, b) in &ng.d {
        let (ui, st, k) = (ui.clone(), st.clone(), *k);
        b.on_click(move |_| roll(&ui, &st, k));
    }
    for (k, t) in &ng.f {
        let k = *k;
        { let (ui, st) = (ui.clone(), st.clone()); t.on_text_changed(move |_| if ["own-genre", "hero-name", "hero-role", "hero-age", "hero-look"].contains(&k) { hero_changed(&ui, &st) }); }
        { let (ui, st) = (ui.clone(), st.clone()); t.on_text_enter(move |_| entered(&ui, &st, k)); }
    }
    ng.art.set_background_style(BackgroundStyle::Paint);
    {
        let (ui, st) = (ui.clone(), st.clone());
        ng.art.on_paint(move |_| {
            let s = st.ng.borrow();
            let k = if st.tick.get() % 48 < 10 { 1 } else { 0 }; // the breathing pose (ForgeHero)
            crate::paint_rows(&ui, &ui.ng.art, &s.frames.0, s.frames.1, s.frames.2, &format!("ng{}", s.key), k, "well", 0);
        });
    }
    { let a = ng.art.clone(); ng.art.on_size(move |e| { a.refresh(false, None); e.skip(true); }); }
}

// ------------------------------------------------------------------ open / state
/// A fresh forge (the TUI makes a new NewGame each time), the title's world picked.
pub fn open(ui: &Rc<Ui>, st: &Rc<State>, world: &str) {
    let ng = &ui.ng;
    let gd = PathBuf::from(&st.cfg.borrow().games_dir);
    {
        let mut s = st.ng.borrow_mut();
        s.worlds = title::worlds();
        s.packs = worldpack::list_packs(&gd);
        s.legends = legacy::hall(&gd).into_iter().filter(|h| h["pack"].as_str().is_some_and(|p| !p.is_empty())).collect();
        s.ids = s.worlds.iter().cloned().chain(["edu", "own", "pack"].map(String::from)).collect();
        ng.worlds_list.clear();
        for w in &s.worlds { ng.worlds_list.append(&lorebound_core::world_name(w)); }
        for t in ["Educational", "Your own world", "From a world pack"] { ng.worlds_list.append(t); }
        ng.worlds_list.set_selection(s.worlds.iter().position(|w| w == world).unwrap_or(0) as u32, true);
        ng.packs_list.clear();
        for p in &s.packs { ng.packs_list.append(&p.file_stem().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default()); }
        for h in &s.legends {
            let w = h["world"].as_str().filter(|w| !w.is_empty()).unwrap_or("?");
            ng.packs_list.append(&format!("\u{2726} New Game+: {}'s world ({w})", h["hero"].as_str().unwrap_or("")));
        }
        let (groups, entries) = genre_entries();
        ng.genres.clear();
        s.genre_rows.clear();
        for (gi, g) in groups.iter().enumerate() {
            ng.genres.append(&g.to_uppercase());
            s.genre_rows.push(None);
            for (i, e) in entries.iter().enumerate().filter(|(_, e)| e.group == gi) {
                ng.genres.append(&format!("  {}", e.name));
                s.genre_rows.push(Some(i));
            }
        }
        s.cards.clear();
        s.step = 0;
        s.world = s.worlds.get(ng.worlds_list.get_selection().unwrap_or(0) as usize).cloned().unwrap_or_default();
    }
    for (_, t) in &ng.f { t.change_value(""); }
    ng.edu.set_selection(0);
    ng.rating.set_selection(RATINGS.iter().position(|r| r.0 == "standard").unwrap() as u32);
    ng.diff.set_selection(difficulty::LEVELS.iter().position(|l| *l == difficulty::level_of("")).unwrap_or(1) as u32);
    ng.iron.set_value(false);
    ng.cloak.set_selection(0);
    ng.cls.clear();
    ng.msg("");
    world_highlighted(ui, st);
    show_step(ui, st, None);
}

fn choice(ui: &Ui, st: &State) -> String {
    let s = st.ng.borrow();
    ui.ng.worlds_list.get_selection().and_then(|i| s.ids.get(i as usize)).or(s.ids.first()).cloned().unwrap_or_default()
}

fn edu_mode(ui: &Ui, st: &State) -> &'static str {
    if choice(ui, st) == "edu" { EDU_MODES[ui.ng.edu.get_selection().unwrap_or(0) as usize].0 } else { "" }
}

/// (pack path, legend id) when "From a world pack" has a pick, else (None, "").
pub fn pack(ui: &Ui, st: &State) -> (Option<PathBuf>, String) {
    let i = ui.ng.packs_list.get_selection();
    let s = st.ng.borrow();
    match i {
        Some(i) if choice(ui, st) == "pack" => {
            let i = i as usize;
            if i < s.packs.len() { return (Some(s.packs[i].clone()), String::new()); }
            let h = &s.legends[i - s.packs.len()];
            (Some(Path::new(&st.cfg.borrow().games_dir).join(lorebound_core::legacy_dir()).join(h["pack"].as_str().unwrap_or(""))),
             h["id"].as_str().unwrap_or("").to_string())
        }
        _ => (None, String::new()),
    }
}

fn genre(ui: &Ui, st: &State) -> String {
    let (p, mode) = (pack(ui, st).0, edu_mode(ui, st));
    if let Some(p) = p { return format!("world pack: {}", p.file_stem().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default()); }
    if choice(ui, st) == "own" { return ui.ng.v("own-genre"); }
    if !mode.is_empty() { return format!("Educational ({mode})"); }
    lorebound_core::world_name(&st.ng.borrow().world)
}

// ------------------------------------------------------------------ world step
fn world_highlighted(ui: &Rc<Ui>, st: &Rc<State>) {
    let ng = &ui.ng;
    let tid = choice(ui, st);
    let has_packs = { let s = st.ng.borrow(); !s.packs.is_empty() || !s.legends.is_empty() };
    ng.own_row.show(tid == "own");
    ng.genres.show(tid == "own");
    ng.edu.show(tid == "edu");
    ng.packs_list.show(tid == "pack" && has_packs);
    ng.hint.set_label(&match tid.as_str() {
        "own" => "Pick a genre below or type your own.".to_string(),
        "pack" if has_packs => "Someone else's world, your own story: pick a pack below.".into(),
        "pack" => "No packs yet: put .lbworld files in your games/packs folder.".into(),
        "edu" => "Out-of-the-box thinking: pick a mode below (rating: Standard or All ages).".into(),
        w => title::hint(w),
    });
    if tid != "own" && tid != "pack" {
        st.ng.borrow_mut().world = if tid == "edu" { EDU_WORLD.into() } else { tid.clone() };
    }
    lock_rating(ui, st);
    ng.pages[0].layout();
    hero_changed(ui, st);
}

fn world_picked(ui: &Rc<Ui>, st: &Rc<State>) {
    match choice(ui, st).as_str() {
        "own" => crate::script::focus(ui.ng.tf("own-genre")),
        "edu" => crate::script::focus(&ui.ng.edu),
        "pack" => crate::script::focus(&ui.ng.packs_list),
        _ => next(ui, st),
    }
}

fn genre_picked(ui: &Rc<Ui>, st: &Rc<State>) {
    let row = ui.ng.genres.get_selection().and_then(|i| st.ng.borrow().genre_rows.get(i as usize).copied().flatten());
    if let Some(i) = row {
        let e: &GenreEntry = &genre_entries().1[i];
        let t = ui.ng.tf("own-genre");
        t.set_value(&e.text); // fires the text event -> the lens hero
        t.set_insertion_point_end();
    }
}

/// educational-genre.md: Educational never runs Mature 18+ (kids mode suggests All ages).
fn lock_rating(ui: &Ui, st: &State) {
    let mode = edu_mode(ui, st);
    let idx = |v: &str| RATINGS.iter().position(|r| r.0 == v).unwrap() as u32;
    if mode == "kids" {
        ui.ng.rating.set_selection(idx("all-ages"));
    } else if !mode.is_empty() && ui.ng.rating.get_selection() == Some(idx("mature-18")) {
        ui.ng.rating.set_selection(idx("standard"));
    }
}

// ------------------------------------------------------------------ YOUR HERO
/// The forge hero (NewGame::lpc_spec): the hero words' spec, else the genre lens's hero, else the world's.
fn hero_changed(ui: &Rc<Ui>, st: &Rc<State>) {
    let ng = &ui.ng;
    let (name, role, age, look) = (ng.v("hero-name"), ng.v("hero-role"), ng.v("hero-age"), ng.v("hero-look"));
    ng.hero_name.set_label(if name.is_empty() { "YOUR HERO" } else { &name });
    let ra: Vec<&str> = [role.as_str(), age.as_str()].into_iter().filter(|x| !x.is_empty()).collect();
    let ra = ra.join(" \u{b7} ");
    ng.hero_role.set_label(if ra.is_empty() { " " } else { &ra });
    ng.hero_box.layout();
    let world = st.ng.borrow().world.clone();
    let mut sp: Option<Value> = None;
    let mut acc = None;
    if lpc::available() {
        let words: Vec<String> = [look.clone(), role.clone(), if age.is_empty() { String::new() } else { format!("age: {age}") }]
            .into_iter().filter(|x| !x.is_empty()).collect();
        let tid = choice(ui, st);
        let lens = if tid == "own" { lpc_words::lens_of(&ng.v("own-genre")) } else if tid == "edu" { Some("educational".into()) } else { None };
        acc = lens.as_deref().and_then(lpc_words::lens_hero).map(|(_, a)| a);
        sp = (!words.is_empty()).then(|| lpc_words::spec("forge", "@protagonist", &words, None, &[], &[lorebound_core::world_name(&world)], None, None, "teen"))
            .flatten().map(|a| (*a).clone())
            .or_else(|| lens.and_then(|l| lpc_words::lens_hero(&l)).map(|(s, _)| s))
            .or_else(|| lpc_words::heroes().get(&world).map(|h| h["spec"].clone()));
    }
    let sw = SWATCHES[ng.cloak.get_selection().unwrap_or(0) as usize].1;
    let acc = acc.unwrap_or_else(|| screens::world_accent(&world));
    let frames = sp.map(|sp| {
        let f = lpc_words::figure(&sp, "walk", "down");
        let fr: Vec<crate::Rows> = [f.stand.clone(), f.down.clone()].into_iter()   // the cloak swatch (ForgeHero), per frame
            .map(|p| if sw.is_some() { hallart::swap(&p, hallart::cloak_hue(acc, &p), sw) } else { p }).collect();
        crate::crop_frames(&fr)
    })
        .unwrap_or((vec![], 0, 0));
    let mut s = st.ng.borrow_mut();
    s.frames = frames;
    s.key += 1;
    drop(s);
    ng.art.refresh(false, None);
}

// ------------------------------------------------------------------ dice (new-game-dice.md)
fn rand_below(n: usize) -> usize { suggest::rand_below(n.max(1)) }

pub fn roll(ui: &Rc<Ui>, st: &Rc<State>, k: &'static str) {
    let ng = &ui.ng;
    if k == "world" {
        let (pool, idx) = {
            let s = st.ng.borrow();
            let cur = choice(ui, st);
            let pool: Vec<String> = s.worlds.iter().filter(|w| **w != cur).cloned().collect();
            let pool = if pool.is_empty() { s.worlds.clone() } else { pool };
            let w = pool[rand_below(pool.len())].clone();
            (pool, s.worlds.iter().position(|x| *x == w).unwrap_or(0))
        };
        let _ = pool;
        ng.worlds_list.set_selection(idx as u32, true);
        world_highlighted(ui, st);
        return;
    }
    if k == "rating" {
        let locked = !edu_mode(ui, st).is_empty();
        let ok: Vec<usize> = (0..RATINGS.len()).filter(|&i| !(locked && RATINGS[i].0 == "mature-18")).collect();
        ng.rating.set_selection(ok[rand_below(ok.len())] as u32);
        return;
    }
    if st.ng.borrow().busy.iter().any(|b| b == k) { return; }
    let cfg = st.cfg.borrow().clone();
    if !suggest::configured(&cfg) {
        ng.msg(suggest::NOT_CONFIGURED);
        return;
    }
    let r = result(ui, st);
    let filled: Vec<(&'static str, String)> = suggest::FIELDS.iter().map(|f| (*f, ng.v(f))).collect();
    let prev = ng.v(k);
    st.ng.borrow_mut().busy.push(k.to_string());
    ng.tf(k).enable(false);
    ng.db(k).set_label("\u{2026}");
    if let Some(f) = &st.fake { f.arm_dice(k); }
    let tx = st.tx.clone();
    std::thread::spawn(move || {
        let got = suggest::suggest(&cfg, k, &r.genre, &r.rating, &filled, &prev);
        let _ = tx.send(Msg::Rolled(k, got));
    });
}

/// A dice reply is back (Msg::Rolled, on the UI thread).
pub fn rolled(ui: &Rc<Ui>, st: &Rc<State>, k: &str, got: Result<String, String>) {
    let ng = &ui.ng;
    st.ng.borrow_mut().busy.retain(|b| b != k);
    ng.tf(k).enable(true);
    ng.db(k).set_label(DIE);
    match got {
        Err(e) => ng.msg(&if e == suggest::NOT_CONFIGURED { e } else { format!("Dice: {e}") }),
        Ok(t) => { ng.tf(k).set_value(&t); ng.tf(k).set_insertion_point_end(); }
    }
    crate::ng_rolled(ui, st);
}

// ------------------------------------------------------------------ steps
/// Enter = the next text field of this step, then the next step (NewGame key Enter).
fn entered(ui: &Rc<Ui>, st: &Rc<State>, k: &str) {
    let fs = page_fields(st.ng.borrow().step);
    let i = fs.iter().position(|f| *f == k).unwrap_or(fs.len());
    if i + 1 < fs.len() { crate::script::focus(ui.ng.tf(fs[i + 1])) } else { next(ui, st) }
}

fn next(ui: &Rc<Ui>, st: &Rc<State>) {
    let step = st.ng.borrow().step;
    if step == 0 && choice(ui, st) == "own" && ui.ng.v("own-genre").is_empty() {
        ui.ng.msg("Describe your world first.");
        crate::script::focus(ui.ng.tf("own-genre"));
        return;
    }
    if step == 0 && choice(ui, st) == "pack" && pack(ui, st).0.is_none() {
        let none = st.ng.borrow().packs.is_empty();
        ui.ng.msg(if none { "No world packs found in games/packs." } else { "Pick a world pack first." });
        return;
    }
    if step == STEPS.len() - 1 {
        begin(ui, st);
        return;
    }
    let to = step + if step == 0 && pack(ui, st).0.is_some() { 2 } else { 1 }; // a pack brings its own campaign
    show_step(ui, st, Some(to));
}

fn back(ui: &Rc<Ui>, st: &Rc<State>) {
    let step = st.ng.borrow().step;
    if step == 0 {
        crate::show_title(ui, st);
        return;
    }
    let to = step - if step == 2 && pack(ui, st).0.is_some() { 2 } else { 1 };
    show_step(ui, st, Some(to));
}

pub fn show_step(ui: &Rc<Ui>, st: &Rc<State>, step: Option<usize>) {
    let ng = &ui.ng;
    if let Some(s) = step { st.ng.borrow_mut().step = s; }
    let step = st.ng.borrow().step;
    ng.msg("");
    for (i, p) in ng.pages.iter().enumerate() { p.show(i == step); }
    let marks: Vec<String> = STEPS.iter().enumerate()
        .map(|(i, n)| format!("{} {}", if i <= step { "\u{25c6}" } else { "\u{25c7}" }, n.to_uppercase())).collect();
    ng.steps.set_label(&format!("{}      STEP {}/{}", marks.join("  \u{2501}\u{2501}  "), step + 1, STEPS.len()));
    ng.next_b.set_label(if step == STEPS.len() - 1 { "Begin" } else { "Next" });
    if step == 2 { fill_classes(ui, st); }
    if step == 3 {
        ng.card.delete_all_items();
        for (i, (k, v)) in summary_rows(ui, st).iter().enumerate() {
            ng.card.insert_item(i as i64, k, None);
            ng.card.set_item_text_by_column(i as i64, 1, v);
        }
    }
    ng.pane.layout();
    match step {
        0 => crate::script::focus(&ng.worlds_list),
        1 => crate::script::focus(ng.tf("camp-name")),
        2 => crate::script::focus(ng.tf("hero-name")),
        _ => crate::script::focus(&ng.next_b),
    }
}

/// class-bestiary-catalogues.md: the Class pick reskinned for the genre (the pick survives a genre change).
fn fill_classes(ui: &Ui, st: &State) {
    let old = class_id(ui, st);
    let cards = catalog::classes_for(&genre(ui, st));
    let ng = &ui.ng;
    ng.cls.clear();
    ng.cls.append(&format!("{} \u{2014} or type a role above", catalog::own_label()));
    for c in &cards {
        let (n, b) = (c["name"].as_str().unwrap_or(""), c["base"].as_str().unwrap_or(""));
        ng.cls.append(&if n == b { n.to_string() } else { format!("{n} ({})", b.to_lowercase()) });
    }
    let i = cards.iter().position(|c| c["id"].as_str() == Some(old.as_str()) && !old.is_empty()).map_or(0, |i| i + 1);
    ng.cls.set_selection(i as u32);
    st.ng.borrow_mut().cards = cards;
}

fn class_id(ui: &Ui, st: &State) -> String {
    let s = st.ng.borrow();
    match ui.ng.cls.get_selection() {
        Some(i) if i > 0 => s.cards.get(i as usize - 1).and_then(|c| c["id"].as_str()).unwrap_or("").to_string(),
        _ => String::new(),
    }
}

fn class_text(ui: &Ui, st: &State) -> String {
    let id = class_id(ui, st);
    if id.is_empty() { return String::new(); }
    catalog::class_for(&genre(ui, st), &id).map(|c| catalog::class_text(&c)).unwrap_or_default()
}

// ------------------------------------------------------------------ result (NewGame::result)
pub fn result(ui: &Ui, st: &State) -> NewGameResult {
    let ng = &ui.ng;
    let own = choice(ui, st) == "own";
    let (pack, legend) = pack(ui, st);
    let mode = edu_mode(ui, st);
    let rating = clamp_rating(&[("genre_lens".into(), if mode.is_empty() { String::new() } else { "educational".into() }),
        ("educational_mode".into(), mode.into()), ("content_rating".into(), RATINGS[ng.rating.get_selection().unwrap_or(1) as usize].0.into())]);
    let hero = HERO_FIELDS.iter().map(|k| (k.trim_start_matches("hero-"), ng.v(k)))
        .map(|(k, v)| (if k == "personality" { "personality" } else { k }, v));
    let keys = ["name", "role", "age", "look", "personality", "goal"];
    NewGameResult {
        world: if own || pack.is_some() { None } else { Some(st.ng.borrow().world.clone()) },
        genre: genre(ui, st),
        campaign: ng.v("camp-name"),
        rating,
        difficulty: difficulty::LEVELS[ng.diff.get_selection().unwrap_or(1) as usize].into(),
        pitch: ng.v("pitch"),
        hero: keys.iter().zip(hero).map(|(k, (_, v))| (*k, v)).chain([("class", class_text(ui, st))]).collect(),
        cloak: match ng.cloak.get_selection() { Some(i) if i > 0 => SWATCHES[i as usize].0.to_string(), _ => String::new() },
        pack: if legend.is_empty() { pack } else { pack.clone() },
        pack_game: None,
        ironman: ng.iron.get_value(),
        ng_plus: legend,
    }
}

fn summary_rows(ui: &Ui, st: &State) -> Vec<(&'static str, String)> {
    let r = result(ui, st);
    let h = |i: usize| r.hero[i].1.clone();
    vec![("World", r.genre.clone()), ("Campaign", r.campaign.clone()), ("Rating", suggest::rating_text(&r.rating).into()),
         ("Difficulty", format!("{}{}", difficulty::label(difficulty::level_of(&r.difficulty)), if r.ironman { "  \u{b7}  IRONMAN" } else { "" })),
         ("Pitch", r.pitch.clone()), ("Hero", h(0)), ("Role", h(1)), ("Age", h(2)), ("Look", h(3)), ("Personality", h(4)),
         ("Wants", h(5)), ("Class", h(6))].into_iter().chain((!r.cloak.is_empty()).then(|| ("Cloak", r.cloak.clone()))).collect()
}

/// title.rs on a sealed forge: New Game+ / a pack unwraps only now (a cancelled New Game leaves nothing behind).
pub fn begin(ui: &Rc<Ui>, st: &Rc<State>) {
    let mut r = result(ui, st);
    let gd = PathBuf::from(&st.cfg.borrow().games_dir);
    if !r.ng_plus.is_empty() {
        let x = legacy::ng_plus(&gd, &r.ng_plus);
        match x["game"].as_str() {
            Some(g) => r.pack_game = Path::new(g).file_name().map(|n| n.to_string_lossy().into_owned()),
            None => { ui.ng.msg(&format!("Could not start New Game+: {}", x["error"].as_str().unwrap_or(""))); return; }
        }
    } else if let Some(p) = r.pack.clone() {
        match worldpack::unpack(&p, &gd) {
            Ok(d) => r.pack_game = d.file_name().map(|n| n.to_string_lossy().into_owned()),
            Err(e) => { ui.ng.msg(&format!("Could not load that world pack: {e}")); return; }
        }
    }
    crate::start_new(ui, st, r);
}

// ------------------------------------------------------------------ --ng (scripted runs: shots, tests)
/// --ng "world=wuxia;camp-name=...;step=2;roll=pitch": pick, fill, go to a step; -> the fields to roll.
/// world=pack;pack=<file stem>: From a world pack, that pack (tests: lorebound-test-world). Twin: python NewGame.apply.
pub fn apply(ui: &Rc<Ui>, st: &Rc<State>, spec: &[(String, String)]) -> Vec<&'static str> {
    let get = |k: &str| spec.iter().find(|(a, _)| a == k).map(|(_, v)| v.clone());
    if let Some(w) = get("world") {
        let i = st.ng.borrow().ids.iter().position(|x| *x == w);
        if let Some(i) = i { ui.ng.worlds_list.set_selection(i as u32, true); world_highlighted(ui, st); }
    }
    if let Some(p) = get("pack") { ui.ng.packs_list.set_string_selection(&p, true); }
    for k in suggest::FIELDS { if let Some(v) = get(k) { ui.ng.tf(k).set_value(&v); } }
    if let Some(i) = get("cloak").and_then(|c| SWATCHES.iter().position(|s| s.0 == c)) { ui.ng.cloak.set_selection(i as u32); hero_changed(ui, st); }
    if let Some(r) = get("rating") { if let Some(i) = RATINGS.iter().position(|x| x.0 == r) { ui.ng.rating.set_selection(i as u32); } }
    if let Some(v) = get("ironman") { ui.ng.iron.set_value(v == "1"); } // python newgame.apply_spec twin (was missing)
    if let Some(s) = get("step").and_then(|s| s.parse().ok()) { show_step(ui, st, Some(s)); }
    let rolls = get("roll").unwrap_or_default();
    suggest::FIELDS.iter().copied().filter(|f| rolls.split(',').any(|r| r == *f)).collect()
}
