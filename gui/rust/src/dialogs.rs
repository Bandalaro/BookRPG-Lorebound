//! The two XRC dialogs (gui/ui/main.xrc): SETTINGS (settings_dlg) and IMPORT PICTURE (import_dlg).
//!
//! Settings = the TUI's ctrl+s (rust ui/screens.rs Settings): the same fields, the same defaults, the same Config::save
//! (~/.rpgtui/config.json; API keys sealed with DPAPI there, as the TUI keeps them, nowhere else). The terminal-only
//! rows (pixels, pixel detail, mouse) keep their values. Offline fake (--fake): nothing is written.
//! Import = the TUI's pin / ctrl+o (art/assetui.rs): a file, a link or the clipboard -> pixelate (a hero / npc / outfit
//! picture -> LOOK rows on the LPC figure, no pixels) -> preview -> Accept writes the campaign's art library.
//! Twin: gui/python/lorebound_gui/dialogs.py (same rows, same messages, same writes).
use crate::{paint_rows, skin_xrc, status, title, Rows, State, Ui};
use lorebound_core::art::lpc_look::{self as l};
use lorebound_core::art::pixelate::{self, Asset, Picture};
use lorebound_core::art::{assetlib, assetui};
use lorebound_core::core::config::{Config, DEFAULT_BEDROCK_MODEL, DEFAULT_MODEL, OPENAI_PRESETS};
use lorebound_core::core::hw;
use lorebound_core::social::crew;
use lorebound_core::ui::stage;
use serde_json::{json, Value};
use std::cell::RefCell;
use std::path::PathBuf;
use std::rc::Rc;
use wxdragon::prelude::*;
use wxdragon::xrc::{WindowXrcMethods, XmlResource, XrcSupport};

const PROVIDERS: [(&str, &str); 3] = [("anthropic", "Anthropic Claude  (your API key)"), ("bedrock", "AWS Bedrock  (your AWS account)"),
                                      ("openai", "OpenAI-compatible  (OpenAI, Gemini, Mistral, local\u{2026})")];
const FFX: [(&str, &str); 2] = [("on", "On"), ("off", "Off")];

thread_local! {
    /// The modal dialog up now: a script's view / close steps (python script.dialog: the top-level wx.Dialog IsModal).
    pub static MODAL: std::cell::Cell<Option<Dialog>> = const { std::cell::Cell::new(None) };
}

/// show_modal, kept in MODAL while it is up; true = OK.
fn modal(dlg: Dialog) -> bool {
    MODAL.with(|m| m.set(Some(dlg)));
    crate::script::place(&dlg);
    let ok = dlg.show_modal() == ID_OK;
    MODAL.with(|m| m.set(None));
    ok
}

fn load(ui: &Ui, name: &str) -> (Dialog, Dialog) {
    let dlg = XmlResource::get().load_dialog(Some(&ui.frame), name).unwrap_or_else(|| panic!("{name}"));
    skin_xrc(ui, &dlg, name);
    (dlg, dlg)
}

fn pairs(v: &Value) -> Vec<(String, String)> {
    v.as_array().into_iter().flatten().map(|p| (p[0].as_str().unwrap_or("").to_string(), p[1].as_str().unwrap_or("").to_string())).collect()
}

// ------------------------------------------------------------------ SETTINGS
/// Show Settings; true = saved (the next engine reads the new config).
pub fn settings(ui: &Rc<Ui>, st: &Rc<State>) -> bool {
    let (dlg, d) = load(ui, "settings_dlg");
    let c = Rc::new(RefCell::new(Config::load())); // what config.json holds (the window's copy may be the --fake / --games one)
    let app = lorebound_core::memory::memory::app();
    let s = |v: &[(&str, &str)]| v.iter().map(|(a, b)| (a.to_string(), b.to_string())).collect::<Vec<_>>();
    let rows: Rc<Vec<(&str, Vec<(String, String)>)>> = Rc::new(vec![("turn", pairs(&app["settings"])), ("crew", pairs(&app["crew_sizes"])),
        ("len", pairs(&app["scene_lengths"])), ("ffx", s(&FFX)), ("profile", s(&hw::CHOICES))]);
    let ch = |n: &str| -> Choice { w(&d, &format!("st_{n}")) };
    let tx = |n: &str| -> TextCtrl { w(&d, &format!("st_{n}")) };
    {
        let c = c.borrow();
        for (_, lab) in PROVIDERS { ch("provider").append(lab); }
        ch("provider").set_selection(PROVIDERS.iter().position(|p| p.0 == c.provider).unwrap_or(0) as u32);
        ch("preset").append("custom");
        for (n, _) in OPENAI_PRESETS { ch("preset").append(n); }
        ch("preset").set_selection(OPENAI_PRESETS.iter().position(|p| p.1 == c.base_url).map_or(0, |i| i + 1) as u32);
        let cur = [("turn", c.turn_mode().to_string()), ("crew", crew::size(&c.crew)), ("len", crew::scene_length(&c.scene_length)),
                   ("ffx", if c.feedback_fx_on() { "on" } else { "off" }.into()), ("profile", hw::choice(&c))];
        for (k, v) in cur {
            let r = &rows.iter().find(|r| r.0 == k).unwrap().1;
            for (_, lab) in r { ch(k).append(lab); }
            ch(k).set_selection(r.iter().position(|x| x.0 == v).unwrap_or(0) as u32);
        }
        let ctx = if c.ollama_num_ctx > 0 { c.ollama_num_ctx.to_string() } else { String::new() };
        for (n, v) in [("model", &c.model), ("api_key", &c.anthropic_api_key), ("aws_region", &c.aws_region), ("aws_key", &c.aws_access_key_id),
                       ("aws_secret", &c.aws_secret_access_key), ("base_url", &c.base_url), ("openai_key", &c.openai_api_key), ("ollama_ctx", &ctx),
                       ("games", &c.games_dir), ("json_model", &c.json_model), ("alias", &c.player_alias)] {
            tx(n).change_value(v);
        }
    }
    w::<StaticText>(&d, "l_st_turn").set_label(app["settings_label"].as_str().unwrap_or("").split("  ").next().unwrap_or(""));
    w::<StaticText>(&d, "st_profile_line").set_label(&hw::settings_line());
    let msg: StaticText = w(&d, "st_msg");
    msg.set_label(if st.fake.is_some() { "Offline fake GM: Save writes nothing." } else { " " });

    let sync = move || {
        let p = PROVIDERS[w::<Choice>(&d, "st_provider").get_selection().unwrap_or(0) as usize].0;
        for k in ["anthropic", "bedrock", "openai"] { w::<Panel>(&d, &format!("st_p_{k}")).show(p == k); }
        dlg.layout();
        dlg.fit();
    };
    w::<Choice>(&d, "st_provider").on_selection_changed(move |_| sync());
    w::<Choice>(&d, "st_preset").on_selection_changed(move |_| {
        let i = w::<Choice>(&d, "st_preset").get_selection().unwrap_or(0) as usize;
        if i > 0 { w::<TextCtrl>(&d, "st_base_url").change_value(OPENAI_PRESETS[i - 1].1); }
    });
    {
        let (c, rows, fake) = (c.clone(), rows.clone(), st.fake.is_some());
        w::<Button>(&d, "st_save").on_click(move |_| {
            let v = |n: &str| w::<TextCtrl>(&d, &format!("st_{n}")).get_value().trim().to_string();
            let pick = |k: &str| { let r = &rows.iter().find(|r| r.0 == k).unwrap().1; r[w::<Choice>(&d, &format!("st_{k}")).get_selection().unwrap_or(0) as usize].0.clone() };
            let mut c = c.borrow_mut();
            c.provider = PROVIDERS[w::<Choice>(&d, "st_provider").get_selection().unwrap_or(0) as usize].0.into();
            c.model = v("model");
            if c.model.is_empty() { c.model = match c.provider.as_str() { "bedrock" => DEFAULT_BEDROCK_MODEL, "anthropic" => DEFAULT_MODEL, _ => "" }.into(); }
            (c.anthropic_api_key, c.aws_region, c.aws_access_key_id) = (v("api_key"), v("aws_region"), v("aws_key"));
            (c.aws_secret_access_key, c.base_url, c.openai_api_key) = (v("aws_secret"), v("base_url"), v("openai_key"));
            c.ollama_num_ctx = v("ollama_ctx").parse().unwrap_or(0);
            let g = v("games");
            if !g.is_empty() { c.games_dir = g; }
            (c.turn_mode, c.crew, c.scene_length, c.feedback_fx) = (pick("turn"), pick("crew"), pick("len"), pick("ffx"));
            c.json_model = v("json_model");
            c.player_alias = v("alias").chars().take(40).collect();
            hw::set_choice(&mut c, &pick("profile"));
            let m: StaticText = w(&d, "st_msg");
            if !c.is_ready() { m.set_label("Fill in the credentials (and model) for the chosen storyteller."); return; }
            if fake { m.set_label("Offline fake GM: nothing written (run without --fake to save)."); return; }
            if let Err(e) = c.save() { m.set_label(&format!("Could not save: {e}")); return; }
            dlg.end_modal(ID_OK);
        });
    }
    w::<Button>(&d, "st_cancel").on_click(move |_| dlg.end_modal(ID_CANCEL));
    sync();
    dlg.centre();
    let ok = modal(dlg);
    dlg.destroy();
    if ok { crate::settings_saved(ui, st, c.borrow().clone()); }
    ok
}

// ------------------------------------------------------------------ IMPORT PICTURE
/// One import: the picture, its conversion for the tag (asset pixels, or LOOK rows + the LPC figure they give).
struct Imp {
    g: PathBuf,
    tags: Vec<String>,
    pic: Option<Picture>,
    source: String,
    asset: Option<Asset>,
    rows: l::Rows,
    fig: Option<Value>,
    typed: bool,
    px: Rows,
    key: u64,
}

type Ctx = (Rc<Ui>, Rc<State>, Dialog, Dialog, Rc<RefCell<Imp>>);

fn tag(c: &Ctx) -> String { let i = c.4.borrow(); i.tags[w::<Choice>(&c.3, "imp_tag").get_selection().unwrap_or(0) as usize].clone() }
fn kind(c: &Ctx) -> String { tag(c).split(':').next().unwrap_or("").to_string() }
fn target(c: &Ctx) -> String { w::<TextCtrl>(&c.3, "imp_target").get_value().trim().to_string() }
fn say(c: &Ctx, t: &str) { w::<StaticText>(&c.3, "imp_msg").set_label(t); c.2.layout(); }

fn existing(c: &Ctx) -> Option<assetlib::Entry> {
    if assetui::LOOK_KINDS.contains(&kind(c).as_str()) { return None; }
    let (t, g) = assetlib::parse_tag(&tag(c), &target(c)).ok()?;
    assetlib::find(&c.4.borrow().g, &t, if t.starts_with("outfit") { "" } else { &g })
}

/// Existing art for (tag, target) + the preview: the picture converted for this tag, else the stored art.
fn refresh(c: &Ctx) {
    let (e, k, tg, tgt) = (existing(c), kind(c), tag(c), target(c));
    w::<Button>(&c.3, "imp_remove").show(e.is_some());
    if !c.4.borrow().typed { w::<TextCtrl>(&c.3, "imp_caption").change_value(e.as_ref().map_or("", |e| &e.caption)); }
    let caption = w::<TextCtrl>(&c.3, "imp_caption").get_value();
    let mut errs = None;
    let line = {
        let mut i = c.4.borrow_mut();
        (i.asset, i.rows, i.fig) = (None, vec![], None);
        if let Some(pic) = i.pic.clone() {
            begin_busy_cursor(None); // ponytail: converts on the UI thread (~0.1-1 s); a worker if big pictures lag
            if !assetui::LOOK_KINDS.contains(&k.as_str()) {
                match pixelate::convert(&pic, assetlib::target_of(&k)) { Ok(a) => i.asset = Some(a), Err(x) => errs = Some(x) }
            }
            if assetui::LOOK_KINDS.contains(&k.as_str()) || assetui::WORN_KINDS.contains(&k.as_str()) {
                let who = assetui::who_for(&tg, &tgt);
                if let Some(sp) = stage::save_look_spec(&i.g, if who == "hero" { "@protagonist" } else { &who }) {
                    i.rows = l::from_picture(&pic, &tg, &tgt, &caption, Some(&sp));
                    if !i.rows.is_empty() {
                        let gear = if assetui::LOOK_KINDS.contains(&k.as_str()) { vec![] } else { vec![json!({"name": tgt})] };
                        i.fig = Some(l::dress(&sp, &gear, Some(&i.rows), "teen"));
                    }
                }
            }
            end_busy_cursor();
            let note = match (&i.asset, i.rows.is_empty()) {
                (None, true) => "\u{26a0} no colours to match in that picture".to_string(),
                (None, false) => format!("LPC look: {} \u{2014} Accept saves it (Look adjusts)", i.rows.iter().map(|r| r.0.as_str()).collect::<Vec<_>>().join(", ")),
                (Some(a), _) => format!("{}x{} {} ready{} \u{2014} Accept saves it", a.w, a.h, a.kind, if i.rows.is_empty() { "" } else { " + its LPC look" }),
            };
            Some(format!("loaded {}\u{d7}{} \u{b7} {} \u{b7} {note}", pic.w, pic.h, i.source))
        } else { None }
    };
    if let Some(x) = errs { say(c, &format!("\u{26a0} {x}")); }
    if let Some(t) = line { say(c, &t); }
    {
        let mut i = c.4.borrow_mut();
        let shown = i.asset.clone().or_else(|| e.as_ref().filter(|_| i.pic.is_none()).and_then(|e| assetlib::load(&i.g, &e.id)));
        i.px = match (&i.fig, &i.asset) {
            (Some(f), None) => figures(&[(String::new(), f.clone())], 0).0,
            _ => shown.map(|a| assetui::pixels(&a)).unwrap_or_default(),
        };
        i.key += 1;
    }
    w::<Panel>(&c.3, "imp_preview").refresh(false, None);
    c.2.layout();
}

fn loaded(c: &Ctx, pic: Picture, src: &str) {
    { let mut i = c.4.borrow_mut(); i.pic = Some(pic); i.source = src.into(); }
    refresh(c);
}

fn load_text(c: &Ctx) {
    let v = assetui::clean_path(&w::<TextCtrl>(&c.3, "imp_src").get_value());
    if v.is_empty() { say(c, "type a file path or an image link first \u{2014} or Browse\u{2026} / Paste Image"); return; }
    begin_busy_cursor(None);
    let low = v.to_lowercase();
    let got = if low.starts_with("http://") || low.starts_with("https://") {
        pixelate::from_url(&v).and_then(|p| Ok((p, pixelate::source_for_url(&v)?)))
    } else {
        pixelate::from_path(&v).map(|p| (p, "file".to_string()))
    };
    end_busy_cursor();
    match got { Ok((p, s)) => loaded(c, p, &s), Err(e) => say(c, &format!("\u{26a0} {e}")) }
}

fn browse(c: &Ctx) {
    let exts = pixelate::IMAGE_EXTS.iter().map(|e| format!("*{e}")).collect::<Vec<_>>().join(";");
    let fd = FileDialog::builder(&c.2).with_message("Choose a picture").with_wildcard(&format!("Pictures ({exts})|{exts}"))
        .with_style(FileDialogStyle::Open | FileDialogStyle::FileMustExist).build();
    if fd.show_modal() == ID_OK {
        if let Some(p) = fd.get_path() {
            w::<TextCtrl>(&c.3, "imp_src").change_value(&p);
            load_text(c);
        }
    }
}

fn paste(c: &Ctx) {
    match pixelate::from_clipboard() {
        Err(e) => say(c, &format!("\u{26a0} clipboard: {e}")),
        Ok(None) => say(c, "no picture on the clipboard \u{2014} paste a file path or link as text instead"),
        Ok(Some(p)) => { w::<TextCtrl>(&c.3, "imp_src").change_value("(clipboard image)"); loaded(c, p, "clipboard"); }
    }
}

fn accept(c: &Ctx) {
    let Some(pic) = c.4.borrow().pic.clone() else { say(c, "load a picture first: Browse\u{2026}, a path / link (Enter), or Paste Image"); return };
    let (tg, tgt, cap) = (tag(c), target(c), w::<TextCtrl>(&c.3, "imp_caption").get_value().trim().to_string());
    let (g, source, rows) = { let i = c.4.borrow(); (i.g.clone(), i.source.clone(), i.rows.clone()) };
    let r: Result<String, String> = (|| {
        if assetui::LOOK_KINDS.contains(&kind(c).as_str()) { // lpc-look.md: LOOK rows, no pixels
            if rows.is_empty() { return Err("no colours to match in that picture".into()); }
            let who = assetui::who_for(&tg, &tgt);
            assetui::save_look(&g, &who, &rows).map_err(|e| e.to_string())?;
            return Ok(format!("\u{1f4cc} saved as the LPC look of {who} \u{2014} Look adjusts it"));
        }
        let (stored, t) = assetlib::parse_tag(&tg, &tgt)?;
        let a = pixelate::convert(&pic, assetlib::target_of(&stored))?;
        let sep = if t.is_empty() { String::new() } else { format!(" \u{b7} {t}") };
        let msg = match existing(c) {
            Some(e) => { assetlib::replace(&g, &e.id, &a, Some(&cap), Some(&source), None)?; format!("\u{1f4cc} art replaced \u{b7} {stored}{sep}") }
            None => { assetlib::add(&g, &a, &stored, &t, &cap, &source, None)?; format!("\u{1f4cc} art saved \u{b7} {stored}{sep}") }
        };
        if !rows.is_empty() { assetui::save_look(&g, "hero", &rows).map_err(|e| e.to_string())?; } // a weapon / worn item in the hero's hands
        Ok(msg)
    })();
    match r {
        Err(e) => say(c, &format!("\u{26a0} {e}")),
        Ok(m) => { status(&c.0, &[Some(&m)]); c.2.end_modal(ID_OK); }
    }
}

fn remove(c: &Ctx) {
    let Some(e) = existing(c) else { say(c, "no art saved for this tag + target yet"); return };
    let _ = assetlib::remove(&c.4.borrow().g, &e.id);
    status(&c.0, &[Some(format!("\u{1f4cc} art removed \u{b7} {} {}", e.tag, e.target).trim_end())]);
    c.2.end_modal(ID_OK);
}

/// The import dialog for (tag, target); true = something was saved / removed.
pub fn import(ui: &Rc<Ui>, st: &Rc<State>, tg: &str, tgt: &str) -> bool {
    let (dlg, d) = load(ui, "import_dlg");
    let mut tags: Vec<String> = assetui::TAGS.iter().map(|s| s.to_string()).collect();
    if !tags.iter().any(|t| t == tg) { tags.push(tg.into()); }
    let tc: Choice = w(&d, "imp_tag");
    for t in &tags { tc.append(t); }
    tc.set_selection(tags.iter().position(|t| t == tg).unwrap_or(0) as u32);
    w::<TextCtrl>(&d, "imp_target").change_value(tgt);
    let imp = Rc::new(RefCell::new(Imp { g: st.game_dir.borrow().clone().unwrap_or_default(), tags, pic: None, source: "file".into(), asset: None,
                                         rows: vec![], fig: None, typed: false, px: vec![], key: 0 }));
    let c: Ctx = (ui.clone(), st.clone(), dlg, d, imp);
    let pv: Panel = w(&d, "imp_preview");
    pv.set_background_style(BackgroundStyle::Paint);
    { let c = c.clone(); pv.on_paint(move |_| { let i = c.4.borrow(); let fr = if i.px.is_empty() { vec![] } else { vec![i.px.clone()] };
        paint_rows(&c.0, &pv, &fr, i.px.first().map_or(0, |r| r.len()), i.px.len(), &format!("imp{}", i.key), 0, "well", 0); }); }
    let acts: [(&str, fn(&Ctx)); 4] = [("imp_browse", browse), ("imp_paste", paste), ("imp_accept", accept), ("imp_remove", remove)];
    for (n, f) in acts { let c = c.clone(); w::<Button>(&d, n).on_click(move |_| f(&c)); }
    w::<Button>(&d, "imp_cancel").on_click(move |_| dlg.end_modal(ID_CANCEL));
    { let c = c.clone(); tc.on_selection_changed(move |_| refresh(&c)); }
    { let c = c.clone(); w::<TextCtrl>(&d, "imp_src").on_text_enter(move |_| load_text(&c)); }
    { let c = c.clone(); w::<TextCtrl>(&d, "imp_target").on_text_changed(move |_| refresh(&c)); }
    { let c = c.clone(); w::<TextCtrl>(&d, "imp_caption").on_text_changed(move |_| c.4.borrow_mut().typed = true); }
    refresh(&c);
    dlg.fit();
    dlg.centre();
    let ok = modal(dlg);
    dlg.destroy();
    ok
}

const POSES: [&str; 3] = ["front", "side", "attack"];
const GAP: usize = 8; // px between the figures

pub fn w<T: XrcSupport + WxWidget>(p: &impl WxWidget, n: &str) -> T { p.find_child_by_xrc_name(n).unwrap_or_else(|| panic!("{n}")) }

/// LPC figures side by side at 1x, one pose (lookui FigView): (rows, the pose label, the labels). Each figure's name
/// in the 5x7 font over it. The crop is the union of every pose of every figure, so nothing jumps.
pub fn figures(figs: &[(String, Value)], pose: usize) -> (Rows, &'static str, Vec<&'static str>) {
    let sets: Vec<_> = figs.iter().map(|(_, sp)| l::poses(sp)).collect();
    let labels: Vec<&'static str> = POSES.into_iter().filter(|p| sets.iter().any(|s| s.iter().any(|x| x.0 == *p))).collect();
    if labels.is_empty() { return (vec![], "", vec![]); }
    let lab = labels[pose % labels.len()];
    let get = |s: &[(&'static str, lorebound_core::art::lpc::Frame)], k: &str| s.iter().find(|x| x.0 == k).map(|x| x.1.clone());
    let frames: Vec<_> = sets.iter().map(|s| get(s, lab).or_else(|| get(s, "side")).unwrap()).collect();
    let mut all: Vec<&lorebound_core::art::lpc::Frame> = frames.iter().collect();
    all.extend(sets.iter().flat_map(|s| s.iter().map(|x| &x.1)));
    let n = l::canvas();
    let pxs: Vec<Rows> = l::crop(&all, n, n).into_iter().take(frames.len()).collect();
    let (fw, fh) = (pxs[0][0].len(), pxs[0].len());
    let head = if figs.iter().any(|(nm, _)| !nm.is_empty()) { 10 } else { 0 };
    let wd = fw * pxs.len() + GAP * (pxs.len() - 1);
    let mut img: Rows = vec![vec![None; wd]; fh + head];
    for (i, ((name, _), px)) in figs.iter().zip(&pxs).enumerate() {
        let x0 = i * (fw + GAP);
        for (y, r) in px.iter().enumerate() {
            for (x, p) in r.iter().enumerate() {
                if p.is_some() { img[head + y][x0 + x] = *p; }
            }
        }
        let cut: String = name.to_uppercase().chars().take(1.max((fw + GAP) / 6)).collect();
        let cx = x0 as i64 + 0.max((fw as i64 - cut.chars().count() as i64 * 6).div_euclid(2));
        title::text(&mut img, cx, 1, &cut, title::CREAM, 1);
    }
    (img, lab, labels)
}
