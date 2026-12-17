//! 16-bit menu screens (ratatui) — twin of python/rpgtui/ui/screens.py:
//! NewGame (character creator), LoadGame (save cards + delete confirm), Settings.
//! Each screen: `key(KeyEvent) -> Outcome<T>` + `draw(f, area, theme)`. ratatui has no form
//! widgets, so a tiny single-line `Field` lives here too.
use crate::core::config::{Config, DEFAULT_BEDROCK_MODEL, DEFAULT_MODEL, OPENAI_PRESETS};
use std::cell::{Cell, RefCell};
use std::sync::mpsc;
use crate::ui::hallart;
use crate::ui::hud::trunc;
use crate::art::pixel_scene::{AnimPlayer, Background, Px, Scene};
use crate::ui::pixfont::Rgb;
use crate::ui::pointer::{self, Act};
use crate::core::saves::{self, SaveInfo};
use crate::core::validate::RATINGS;
use crate::ui::theme::{Theme, DEFAULT_ACCENT};
use crossterm::event::{KeyCode, KeyEvent, KeyModifiers, MouseEvent};
use ratatui::prelude::*;
use ratatui::widgets::{Block, BorderType, Borders, Clear, Paragraph};

/// Render clipped to the frame — hand-placed rects can't run off a tiny terminal.
fn put<W: Widget>(f: &mut Frame, w: W, r: Rect) {
    let r = r.intersection(f.area());
    if r.width > 0 && r.height > 0 {
        f.render_widget(w, r);
    }
}

/// Click targets of one frame: draw() pushes (rect, what it is), mouse() takes the newest one under the cell.
type Hits<T> = RefCell<Vec<(Rect, T)>>;
fn hit_at<T: Clone>(hits: &Hits<T>, x: u16, y: u16) -> Option<(Rect, T)> {
    hits.borrow().iter().rev().find(|(r, _)| pointer::inside(*r, x, y)).cloned()
}
/// A bottom key bar's items as click targets (cells = pointer::bar_spans, what Theme::keys draws).
fn bar_hits<T>(hits: &Hits<T>, row: Rect, pairs: &[(&str, &str)], what: impl Fn(usize) -> T) {
    for (i, (x0, x1)) in pointer::bar_spans(pairs).into_iter().enumerate() {
        hits.borrow_mut().push((Rect::new(row.x + x0, row.y, x1 - x0, 1).intersection(row), what(i)));
    }
}

pub enum Outcome<T> {
    Continue,
    Done(T),
    Cancel,
}

// ------------------------------------------------------------------ text field
pub struct Field {
    pub label: &'static str,
    pub placeholder: &'static str,
    pub value: String,
    cursor: usize, // char index
    mask: bool,
}

impl Field {
    pub fn new(label: &'static str, placeholder: &'static str, value: &str) -> Self {
        Field { label, placeholder, value: value.to_string(), cursor: value.chars().count(), mask: false }
    }
    pub fn masked(mut self) -> Self {
        self.mask = true;
        self
    }
    fn byte(&self, ci: usize) -> usize {
        self.value.char_indices().nth(ci).map_or(self.value.len(), |(b, _)| b)
    }
    /// true if the key was an editing key this field consumed
    pub fn key(&mut self, k: &KeyEvent) -> bool {
        let n = self.value.chars().count();
        match k.code {
            KeyCode::Char(c) if !k.modifiers.contains(KeyModifiers::CONTROL) => {
                let b = self.byte(self.cursor);
                self.value.insert(b, c);
                self.cursor += 1;
            }
            KeyCode::Backspace if self.cursor > 0 => {
                self.cursor -= 1;
                let b = self.byte(self.cursor);
                self.value.remove(b);
            }
            KeyCode::Delete if self.cursor < n => {
                let b = self.byte(self.cursor);
                self.value.remove(b);
            }
            KeyCode::Left => self.cursor = self.cursor.saturating_sub(1),
            KeyCode::Right => self.cursor = (self.cursor + 1).min(n),
            KeyCode::Home => self.cursor = 0,
            KeyCode::End => self.cursor = n,
            _ => return false,
        }
        true
    }
    pub fn v(&self) -> String {
        self.value.trim().to_string()
    }
    pub fn set(&mut self, v: &str) {
        self.value = v.to_string();
        self.cursor = v.chars().count();
    }
    /// label row + input row (2 rows)
    pub fn draw(&self, f: &mut Frame, area: Rect, t: &Theme, focused: bool) {
        let lbl = Line::from(Span::styled(self.label, if focused { t.label() } else { t.muted() }));
        put(f, Paragraph::new(lbl), Rect { height: 1, ..area });
        let row = Rect { y: area.y + 1, height: 1, ..area };
        let shown: String = if self.mask { "•".repeat(self.value.chars().count()) } else { self.value.clone() };
        let mut spans = vec![Span::styled(if focused { "▸ " } else { "  " }, Style::default().fg(t.accent))];
        if shown.is_empty() && !focused {
            spans.push(Span::styled(self.placeholder, Style::default().fg(t.frame).add_modifier(Modifier::ITALIC)));
        } else {
            // keep the cursor visible on narrow rows
            let w = row.width.saturating_sub(3) as usize;
            let chars: Vec<char> = shown.chars().collect();
            let start = (self.cursor + 1).saturating_sub(w);
            let before: String = chars[start..self.cursor.min(chars.len())].iter().collect();
            let at = chars.get(self.cursor).copied().unwrap_or(' ');
            let after: String = chars.iter().skip(self.cursor + 1).take(w.saturating_sub(before.chars().count() + 1)).collect();
            spans.push(Span::raw(before));
            if focused {
                spans.push(Span::styled(at.to_string(), Style::default().bg(t.accent).fg(t.bg)));
            } else {
                spans.push(Span::raw(at.to_string()));
            }
            spans.push(Span::raw(after));
            if shown.is_empty() && focused {
                spans.push(Span::styled(format!(" {}", self.placeholder), Style::default().fg(t.frame).add_modifier(Modifier::ITALIC)));
            }
        }
        put(f, Paragraph::new(Line::from(spans)).style(Style::default().bg(t.panel_hi).fg(t.text)), row);
    }
}

pub(crate) fn world_name(id: &str) -> String {
    id.split('_').map(|w| { let mut c = w.chars(); c.next().map_or(String::new(), |f| f.to_uppercase().chain(c).collect()) }).collect::<Vec<_>>().join(" ")
}

/// Animated scene preview (bg + sprite), falls back to the `settings` loop after a reaction.
pub struct Preview {
    pub scene: Scene,
    pub bg: Background,
    pub player: AnimPlayer,
}
impl Preview {
    pub fn new(scene: Scene, bg: Background, anim: &str) -> Self {
        let player = AnimPlayer::new(&scene, anim);
        Preview { scene, bg, player }
    }
    pub fn tick(&mut self, dt: u32) {
        if self.player.done {
            self.player = AnimPlayer::new(&self.scene, "settings");
        }
        self.player.tick(&self.scene, dt);
        self.bg.tick(dt);
    }
}

// ------------------------------------------------------------------ new game (Character Forge §3.2)
pub struct NewGameResult {
    pub world: Option<String>,
    pub genre: String,
    pub campaign: String,
    pub rating: String,
    /// consequence dial level id (difficulty::LEVELS), New Game only, locked for the campaign
    pub difficulty: String,
    pub pitch: String,
    pub hero: Vec<(&'static str, String)>, // name, role, age, look, personality, goal
    pub cloak: String,                     // swatch name, "" = own colours (cosmetic only)
    pub pack: Option<std::path::PathBuf>,  // "From a world pack": the chosen .lbworld
    pub pack_game: Option<String>,         // set by the caller after unpacking (games/<slug>)
    /// legacy-ironman.md: opt-in permadeath (any difficulty); New Game+ = the picked legend's id ("" = none)
    pub ironman: bool,
    pub ng_plus: String,
}

/// legacy-ironman.md New Game+: the legends that left a world pack -> (pack path, id, "✦ New Game+: <hero>'s world (w)").
fn legends_of(games_dir: &str) -> Vec<(std::path::PathBuf, String, String)> {
    let g = std::path::Path::new(games_dir);
    let dir = crate::pack::legacy::d()["dir"].as_str().unwrap_or(".legacy").to_string();
    crate::pack::legacy::hall(g).into_iter().filter(|h| h["pack"].as_str().is_some_and(|p| !p.is_empty())).map(|h| {
        let s = |k: &str| h[k].as_str().unwrap_or("").to_string();
        let w = s("world");
        (g.join(&dir).join(s("pack")), s("id"), format!("✦ New Game+: {}'s world ({})", s("hero"), if w.is_empty() { "?".into() } else { w }))
    }).collect()
}

/// test 1c: a hero built on the setup screen is never re-asked (python screens.BUILT).
pub const BUILT: &str = "The player built this hero on the setup screen: do NOT run the questionnaire and ask the player nothing. Synthesize the hero (P4) straight from these choices: attributes 0-5 from the role and class mapped onto the campaign's attributes, skills, the starting kit and coin per P5 from their own history and role; then lock CHARACTER.md (LOCKED: true) and register @protagonist, all in this reply.";

/// group1: a pack start whose hero was built on the setup screen (python screens.PACK_BUILT).
pub const PACK_BUILT: &str = "The app has already done the Pack start re-init: every world file (campaign contract, world, people, places, factions, secrets, knowledge, relationships, threads) is saved and stays exactly as it is, PACK.md is claimed, the former hero is an ordinary NPC and the @protagonist row names the new hero. Never write, rewrite or re-save any of those files. Do NOT run the questionnaire and ask the player nothing: synthesize this hero (P4) from the choices above (attributes 0-5 from the role and class mapped onto the campaign's attributes, skills, the starting kit and coin per P5 from their own history and role, never the former hero's). The story owes nothing to the original player's plot. Your reply: the opening scene as story prose first (never phase names, file names, sheets or a word about the pack), then ONE @@SAVE block holding only @@FILE {slug}/CHARACTER.md (the whole sheet, LOCKED: true) and @@ROW {slug}/STATE.md with the hero rows character_id, hero_age, resources, equipped, dp, tracks, conditions, last_event, open_decision (+ scene, present, position when the hero starts somewhere else).";

/// The New Game result as the player's opening message to the GM (same text as Python).
pub fn brief_text(r: &NewGameResult) -> String {
    let built = r.hero.iter().any(|(k, v)| *k == "name" && !v.is_empty());
    let mut given: Vec<String> = r.hero.iter().filter(|(_, v)| !v.is_empty()).map(|(k, v)| format!("- {k}: {v}")).collect();
    if !r.cloak.is_empty() {
        given.push(format!("- cloak colour: {} (cosmetic)", r.cloak));
    }
    if let (Some(slug), true) = (&r.pack_game, built) { // group1: the app did the re-init (worldpack::claim)
        let mut lines = vec![
            "[NEW CAMPAIGN FROM A WORLD PACK — the player loaded another player's world]".to_string(),
            format!("Game folder: games/{slug}/ (already created and claimed; its files are below)"),
            "Hero (player's choices — keep them):".into(),
        ];
        lines.extend(given);
        lines.push(crate::world::difficulty::brief_line(&r.difficulty));
        lines.push(PACK_BUILT.replace("{slug}", slug));
        return lines.join("\n");
    }
    if let Some(slug) = &r.pack_game {
        let mut lines = vec![
            "[NEW CAMPAIGN FROM A WORLD PACK — the player loaded another player's world]".to_string(),
            format!("Game folder: games/{slug}/ (already created; read its PACK.md first)"),
            crate::world::difficulty::brief_line(&r.difficulty),
        ];
        if !given.is_empty() {
            lines.push("Hero (player's choices — keep them):".into());
            lines.extend(given);
        }
        lines.push(format!("Run the Pack start path in your rules: the world, campaign contract and secrets already exist. \
Create this player's NEW hero ({}), skip campaign design and world genesis, \
then the P6 re-init: the former hero becomes an ordinary NPC, and relationships, knowledge, state and threads \
are re-anchored on the new hero. The story owes nothing to the original player's plot. Do the re-init silently: your first output is only story prose, never phase names, file names or sheets.",
            if built { "from the choices above" } else { "questionnaire, synthesis, acceptance" }));
        if built { lines.push(BUILT.into()); }
        return lines.join("\n");
    }
    let mut lines = vec![
        "[NEW CAMPAIGN — the player filled in the setup screen]".to_string(),
        format!("Genre: {}", r.genre),
        format!("Content rating: {}", r.rating),
        crate::world::difficulty::brief_line(&r.difficulty),
    ];
    if let Some(m) = edu_mode_of(&r.genre) { lines.push(edu_line(m)); }
    if !r.campaign.is_empty() {
        lines.push(format!("Campaign name: {}", r.campaign));
    }
    if !r.pitch.is_empty() {
        lines.push(format!("Story pitch: {}", r.pitch));
    }
    if !given.is_empty() {
        lines.push("Hero (player's choices — keep them):".into());
        lines.extend(given);
    }
    lines.push(format!("These are the player's own answers — a genre choice and hero wishes, nothing more. \
Run your normal new-campaign setup exactly as your rules say (design, {}, \
world genesis): use these answers where they apply and don't re-ask them; everything else \
goes through your usual process.", if built { "synthesis" } else { "the full questionnaire, synthesis, acceptance" }));
    if built { lines.push(BUILT.into()); }
    // era-world.md: the world tree is genesis data the app validates and stores (tools::Sandbox::genesis)
    let seed = [r.genre.as_str(), r.pitch.as_str()].into_iter().filter(|x| !x.is_empty()).collect::<Vec<_>>().join(" ");
    lines.push(String::new());
    lines.push(crate::world::world::text("genesis_ask").to_string());
    lines.push(crate::world::world::genesis_prompt(&crate::world::world::pick_era(&seed), &seed).unwrap_or_default());
    lines.join("\n")
}

const STEPS: [&str; 4] = ["World", "Campaign", "Hero", "Begin"];

/// educational-genre.md: the Educational tile's three modes (id, label) + its art (the gentlest world). Twin: python forge.
pub const EDU_MODES: [(&str, &str); 3] = [("puzzle-story", "Puzzle story — lateral thinking, many answers (teens + adults)"),
    ("kids", "Kids (8-12) — simple words, encouraging, mild peril"),
    ("classroom", "Classroom / training — scenarios + a LEARNING.md skills report")];
const EDU_WORLD: &str = "mystery";

/// The educational mode a New Game genre names ("Educational (kids)" -> "kids"), else None.
fn edu_mode_of(genre: &str) -> Option<&str> {
    genre.strip_prefix("Educational (")?.strip_suffix(')').filter(|m| EDU_MODES.iter().any(|e| e.0 == *m))
}

/// educational-genre.md: the brief line that sets the educational lens + mode and its rating ceiling. Twin: python edu_line.
pub fn edu_line(mode: &str) -> String {
    format!("Genre lens: educational — set `genre_lens: educational` and `educational_mode: {mode}` in CAMPAIGN.md \
and run references/genre-lenses/educational.md. content_rating is locked: standard (all-ages allowed), never mature-18{}",
        if mode == "classroom" { "; keep LEARNING.md as the lens says." } else { "." })
}

/// Theme-coloured heavy window, padding 0 (the Forge/Hall pixel panels).
fn window0<'a>(t: &Theme, title: &'a str, border: Color) -> Block<'a> {
    Block::default().borders(Borders::ALL).border_type(BorderType::QuadrantOutside).border_style(Style::default().fg(border))
        .title(Span::styled(format!(" {title} "), Style::default().fg(t.accent).add_modifier(Modifier::BOLD)))
        .style(Style::default().bg(t.panel).fg(t.text))
}

/// Rows 1 (banner) [+1 gap], step/body…, footer; `gap` = wide layout margins.
fn rgb_of(c: Color) -> Rgb { if let Color::Rgb(r, g, b) = c { (r, g, b) } else { DEFAULT_ACCENT } }

/// What a click on the Character Forge lands on.
#[derive(Clone)]
enum NgHit {
    /// the step page (the wheel works anywhere on it)
    Page,
    /// the WORLD tile grid
    Grid,
    /// YOUR HERO (band layout?): the cloak swatches are in it
    Hero(bool),
    /// a text field / the rating row of the step
    Focus(usize),
    /// a content-rating option (index into validate::RATINGS)
    Rating(usize),
    /// educational-genre.md: an Educational mode (index into EDU_MODES)
    EduMode(usize),
    /// a consequence-dial option (index into difficulty::LEVELS)
    Difficulty(usize),
    /// a key of the bottom bar, or the pack chooser's arrows
    Key(KeyEvent),
    Cloak,
    /// a dice button (DICE_* slot)
    Dice(usize),
    /// 📌 import a hero picture
    Pin,
    /// a genre of the All genres list (index into genre_entries().1)
    Genre(usize),
}

/// One genre of the New Game list (python/rpgtui/data/genre_groups.json; test-issues round 1).
pub struct GenreEntry { pub group: usize, pub name: String, pub text: String, pub world: String }

/// (group names, every genre in list order): the grouped genre list under the All genres tile. Twin: python
/// screens.genre_groups / genre_entries.
pub fn genre_entries() -> &'static (Vec<String>, Vec<GenreEntry>) {
    static G: std::sync::OnceLock<(Vec<String>, Vec<GenreEntry>)> = std::sync::OnceLock::new();
    G.get_or_init(|| {
        let v: serde_json::Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/genre_groups.json")).expect("genre_groups.json");
        let (mut names, mut out) = (vec![], vec![]);
        for (gi, g) in v["groups"].as_array().unwrap().iter().enumerate() {
            names.push(g["name"].as_str().unwrap_or("").to_string());
            for e in g["lenses"].as_array().unwrap() {
                let s = |k: &str| e[k].as_str().unwrap_or("").to_string();
                out.push(GenreEntry { group: gi, name: s("name"), text: s("text"), world: s("world") });
            }
        }
        (names, out)
    })
}

/// Dice slots: 0..9 = suggest::FIELDS (model call), then the two local dice.
const DICE_RATING: usize = 9;
const DICE_WORLD: usize = 10;
const DIE: [&str; 6] = ["⚀", "⚁", "⚂", "⚃", "⚄", "⚅"];
/// The model call behind an AI dice (tests swap in a fake): see suggest::suggest.
pub type SuggestFn = fn(&Config, &str, &str, &str, &[(&str, String)], &str) -> Result<String, String>;

pub struct NewGame {
    hits: Hits<NgHit>,
    worlds: Vec<String>, // ids; index == len() is "Educational", len()+1 "your own world", len()+2 "from a world pack"
    /// educational-genre.md: the picked mode (index into EDU_MODES)
    edu_mode: usize,
    sel: usize,
    world: usize, // last real world picked (the hero on the pedestal + the accent)
    tiles: Vec<Vec<Vec<Px>>>,
    names: Vec<String>,
    hues: Vec<f64>,
    cols: Cell<usize>, // grid columns at the last draw (↑↓ step)
    top: Cell<usize>,  // first visible grid row
    card_top: Cell<u16>, // BEGIN card scroll (card rows hidden above the page)
    packs: Vec<std::path::PathBuf>,
    /// legacy-ironman.md New Game+: (pack path, legend id, label) of the legends with a world pack, listed after packs
    legends: Vec<(std::path::PathBuf, String, String)>,
    ironman: bool,
    pack_i: usize,
    step: usize,
    focus: usize,
    own: Field,
    camp: Field,
    /// content rating: index into validate::RATINGS (1 = standard)
    rating: usize,
    /// consequence dial: index into difficulty::LEVELS (1 = fair)
    difficulty: usize,
    pitch: Field,
    hero: [Field; 6],
    /// class-bestiary-catalogues.md: the optional Class pick (catalog archetype id; "" = your own / none), slot 6 of the Hero step
    class_id: String,
    swatch: usize,
    frame: u64,
    seal_at: Option<u64>,
    pub preview: Preview,
    load: fn(&str) -> (Scene, Background),
    pub message: String,
    /// AI dice in flight: (slot, the background call's reply)
    busy: Vec<(usize, mpsc::Receiver<Result<String, String>>)>,
    pub suggest: SuggestFn,
    /// None = Config::load() at roll time (Settings may have changed it)
    pub cfg: Option<Config>,
    /// the 📌 import dialog (hero only) and the hero picture it made: kept in memory, no campaign folder yet
    pub art: Option<crate::art::assetui::ArtDlg>,
    pub hero_art: Option<crate::art::assetui::Pending>,
    /// lpc-look.md: ctrl+l, the LOOK setting on the forge's LPC hero (its rows go into hero_art)
    pub look: Option<crate::art::lookui::LookScreen>,
    /// top band vs side panel, with hysteresis + settle (test-issues round 1: the hero flickered)
    band: crate::ui::hud::BandLatch,
    /// the All genres list: the last picked genre (index into genre_entries().1)
    genre_i: usize,
}

impl NewGame {
    pub fn new(worlds: Vec<String>, start: &str, load: fn(&str) -> (Scene, Background), games_dir: &str) -> Self {
        let sel = worlds.iter().position(|w| w == start).unwrap_or(0);
        let mut tiles = vec![];
        let mut hues = vec![];
        let mut preview = None;
        for (i, w) in worlds.iter().enumerate() {
            let (sc, bg) = load(w);
            tiles.push(hallart::world_tile(&bg));
            hues.push(hallart::cloak_hue(crate::ui::theme::accent_from(&sc.palette), &sc.anims["settings"].frames[0].px));
            if i == sel { preview = Some(Preview::new(sc, bg, "settings")); }
        }
        let names = worlds.iter().map(|w| world_name(w)).chain(["Educational".to_string(), "All genres".to_string(), "From a world pack".to_string()]).collect();
        NewGame {
            hits: Default::default(),
            sel,
            world: sel,
            tiles,
            names,
            hues,
            cols: Cell::new(6),
            top: Cell::new(0),
            card_top: Cell::new(0),
            packs: {
                let mut v = crate::pack::worldpack::list_packs(std::path::Path::new(games_dir));
                v.extend(legends_of(games_dir).into_iter().map(|l| l.0));
                v
            },
            legends: legends_of(games_dir),
            ironman: false,
            pack_i: 0,
            edu_mode: 0,
            worlds,
            step: 0,
            focus: 0,
            own: Field::new("Your world's genre", "Describe your world's genre (e.g. steampunk heist)", ""),
            camp: Field::new("Campaign name", "e.g. The Ember Road  (blank: decided during setup)", ""),
            rating: 1,
            difficulty: 1,
            pitch: Field::new("Story pitch", "One line: what is this story about?", ""),
            hero: [
                Field::new("Hero name", "blank: decided during setup", ""),
                Field::new("Role / archetype", "e.g. disgraced swordsman, rookie hacker", ""),
                Field::new("Age", "e.g. 27, ageless, mid-forties", ""),
                Field::new("Look", "e.g. scarred, tall, ink-stained fingers", ""),
                Field::new("Personality", "e.g. quiet, stubborn, secretly kind", ""),
                Field::new("What do they want?", "e.g. clear their master's name", ""),
            ],
            class_id: String::new(),
            swatch: 0,
            frame: 0,
            seal_at: None,
            preview: preview.expect("start world loads"),
            load,
            message: String::new(),
            busy: Vec::new(),
            suggest: crate::ai::suggest::suggest,
            cfg: None,
            art: None,
            hero_art: None,
            look: None,
            band: Default::default(),
            genre_i: 0,
        }
    }
    /// The dialog's answer: a hero picture (or its removal) -> kept for the campaign's first save.
    fn art_out(&mut self, out: crate::art::assetui::DOut) {
        use crate::art::assetui::DOut;
        match out {
            DOut::None => return,
            DOut::Pending(p) => {
                self.message = if p.is_some() { "📌 hero look kept — saved with the campaign when the game begins · ctrl+l: look".into() } else { "📌 hero look removed".into() };
                self.hero_art = p;
            }
            DOut::Close | DOut::Saved(_) => {}
        }
        self.art = None;
    }
    /// lpc-look.md: the hero from the forge's Look / role / age words (else the world's LPC hero); None without LPC.
    fn words_spec(&self) -> Option<serde_json::Value> {
        if !crate::art::lpc::available() { return None; }
        let age = self.hero[2].v();
        let words: Vec<String> = [self.hero[3].v(), self.hero[1].v(), if age.is_empty() { age } else { format!("age: {age}") }]
            .into_iter().filter(|x| !x.is_empty()).collect();
        let world = self.worlds.get(self.world).cloned().unwrap_or_default();
        let sp = (!words.is_empty()).then(|| crate::art::lpc_words::spec("forge", "@protagonist", &words, None, &[], &[world_name(&world)], None, None, "teen"))
            .flatten().filter(|s| s["lpc"] == true).map(|s| (*s).clone());
        sp.or_else(|| self.lens().map(|l| l.0)).or_else(|| crate::art::lpc_words::heroes().get(&world).map(|w| w["spec"].clone()))
    }
    /// genre-hero-reps.md: the hero (spec, accent) of the genre lens the World step names — the Educational tile, or
    /// the typed own-world genre (lpc_words::lens_of). None on a world / pack tile or without assets/lpc.
    fn lens(&self) -> Option<(serde_json::Value, Rgb)> {
        if !crate::art::lpc::available() { return None; }
        let l = if self.edu_sel() { Some("educational".to_string()) } else if self.own_sel() { crate::art::lpc_words::lens_of(&self.own.v()) } else { None };
        crate::art::lpc_words::lens_hero(&l?)
    }
    /// The hero as it stands in the forge: the words' spec (or the world's LPC hero) + the pending LOOK rows.
    pub fn lpc_spec(&self) -> Option<serde_json::Value> {
        self.words_spec().map(|sp| crate::art::lpc_look::apply(&sp, self.hero_art.as_ref().map(|p| &p.look)))
    }
    fn dice_field(&mut self, slot: usize) -> &mut Field {
        match slot { 0 => &mut self.own, 1 => &mut self.camp, 2 => &mut self.pitch, i => &mut self.hero[i - 3] }
    }
    fn is_busy(&self, slot: usize) -> bool {
        self.busy.iter().any(|(s, _)| *s == slot)
    }
    /// The dice Ctrl+R rolls: the focused field's (the tile grid's on the World step).
    fn focus_slot(&self) -> Option<usize> {
        match (self.step, self.focus) {
            (0, _) if self.own_sel() => Some(0),
            (0, _) => Some(DICE_WORLD),
            (1, 0) => Some(1),
            (1, 1) => Some(DICE_RATING),
            (1, 2) => None, // the dial is a deliberate choice: no dice
            (1, _) => Some(2),
            (2, 6) => None, // the Class pick is a menu: no dice
            (2, i) => Some(3 + i),
            _ => None,
        }
    }
    /// Roll one dice: world / rating locally, a text field through the model on a background thread.
    fn roll(&mut self, slot: usize) {
        match slot {
            DICE_WORLD => {
                // a built-in world only (never own / pack), and a different one than now
                let n = self.worlds.len();
                let i = if self.sel < n && n > 1 {
                    let i = crate::ai::suggest::rand_below(n - 1);
                    if i >= self.sel { i + 1 } else { i }
                } else { crate::ai::suggest::rand_below(n) };
                self.message.clear();
                self.select(i);
            }
            DICE_RATING => self.rating = crate::ai::suggest::rand_below(self.ratings_open()), // never Mature 18+ for Educational
            _ if self.is_busy(slot) => {}
            _ => {
                let cfg = self.cfg.clone().unwrap_or_else(Config::load);
                if !crate::ai::suggest::configured(&cfg) {
                    self.message = crate::ai::suggest::NOT_CONFIGURED.into();
                    return;
                }
                let genre = self.result().genre;
                let rating = RATINGS[self.rating].1;
                let filled: Vec<(&'static str, String)> = (0..9).map(|i| (crate::ai::suggest::FIELDS[i], self.dice_field(i).v())).collect();
                let previous = self.dice_field(slot).v();
                let (tx, rx) = mpsc::channel();
                let f = self.suggest;
                std::thread::spawn(move || { let _ = tx.send(f(&cfg, crate::ai::suggest::FIELDS[slot], &genre, rating, &filled, &previous)); });
                self.busy.push((slot, rx));
            }
        }
    }
    /// Finished dice fill their field; an error leaves it as it was and says why.
    fn poll_dice(&mut self) {
        let mut done = Vec::new();
        self.busy.retain(|(slot, rx)| match rx.try_recv() {
            Ok(r) => { done.push((*slot, r)); false }
            Err(mpsc::TryRecvError::Empty) => true,
            Err(mpsc::TryRecvError::Disconnected) => { done.push((*slot, Err("the roll was lost".into()))); false }
        });
        for (slot, r) in done {
            match r {
                Ok(v) => self.dice_field(slot).set(&v),
                Err(e) => self.message = format!("Dice: {e}"),
            }
        }
    }
    /// A dice button (3 cells): a fixed face, spinning ⚀..⚅ while its roll is out.
    fn dice(&self, f: &mut Frame, r: Rect, t: &Theme, slot: usize) {
        let face = if self.is_busy(slot) { DIE[(self.frame / 2 % 6) as usize] } else { DIE[4] };
        let r = r.intersection(f.area());
        put(f, Paragraph::new(Span::styled(format!(" {face} "), Style::default().fg(t.accent).bg(t.panel_hi).add_modifier(Modifier::BOLD))), r);
        self.hit(r, NgHit::Dice(slot));
    }
    /// A text field with its dice right of the input row.
    fn field_dice(&self, f: &mut Frame, fld: &Field, r: Rect, t: &Theme, focused: bool, slot: usize) {
        fld.draw(f, Rect { width: r.width.saturating_sub(4), ..r }, t, focused);
        if r.width > 8 { self.dice(f, Rect::new(r.right() - 3, r.y + 1, 3, 1), t, slot); }
    }
    fn edu_sel(&self) -> bool {
        self.sel == self.worlds.len()
    }
    fn own_sel(&self) -> bool {
        self.sel == self.worlds.len() + 1
    }
    fn pack_sel(&self) -> bool {
        self.sel == self.worlds.len() + 2
    }
    /// How many RATINGS can be picked: Educational locks Mature 18+ (the last) off. educational-genre.md
    fn ratings_open(&self) -> usize {
        if self.edu_sel() { RATINGS.len() - 1 } else { RATINGS.len() }
    }
    /// educational-genre.md: Educational locks Mature 18+ off (Standard; kids mode picks All ages). Twin: python _lock_rating.
    fn lock_rating(&mut self) {
        if !self.edu_sel() { return; }
        if EDU_MODES[self.edu_mode].0 == "kids" { self.rating = 0; } else { self.rating = self.rating.min(self.ratings_open() - 1); }
    }
    fn chosen_pack(&self) -> Option<&std::path::PathBuf> {
        if self.pack_sel() { self.packs.get(self.pack_i) } else { None }
    }
    /// The UI keeps the last real world's accent (own world / pack don't change it).
    pub fn theme(&self) -> Theme {
        Theme::for_palette(&self.preview.scene.palette)
    }
    /// 16 fps clock: hero loop, embers, static noise, the wax seal.
    pub fn tick(&mut self, dt: u32, frame: u64) {
        self.preview.tick(dt);
        self.frame = frame;
        self.poll_dice();
        if let Some(d) = self.art.as_mut() { d.tick(); }
    }
    fn seal_k(&self) -> Option<u64> { self.seal_at.map(|s| self.frame.saturating_sub(s)) }
    /// The seal has dropped and held: the caller opens the game with `result()`.
    pub fn sealed(&self) -> bool { self.seal_k().is_some_and(|k| k >= hallart::SEAL_FRAMES + hallart::SEAL_HOLD) }
    pub fn unseal(&mut self) { self.seal_at = None; }
    fn select(&mut self, i: usize) {
        self.sel = i;
        self.lock_rating();
        // Educational shows the gentlest world's art
        let i = if self.edu_sel() { self.worlds.iter().position(|w| w == EDU_WORLD).unwrap_or(self.world) } else { i };
        if self.own_sel() { self.genre_world(); }
        self.show_world(i);
    }
    fn show_world(&mut self, i: usize) {
        if i < self.worlds.len() && i != self.world {
            self.world = i;
            let (sc, bg) = (self.load)(&self.worlds[i]);
            self.preview = Preview::new(sc, bg, "settings");
        }
    }
    /// All genres: the art world for the typed / picked genre: a listed genre's nearest world, else the one
    /// hud::world_from_fields picks for the words (python NewGameScreen._genre_world).
    fn genre_world(&mut self) {
        let t = self.own.v();
        if t.is_empty() { return; }
        let w = genre_entries().1.iter().find(|e| e.text.eq_ignore_ascii_case(&t)).map(|e| e.world.clone())
            .unwrap_or_else(|| crate::ui::hud::world_from_fields(&[("genre".to_string(), t.clone())], "forge", None).to_string());
        if let Some(i) = self.worlds.iter().position(|x| *x == w) { self.show_world(i); }
    }
    /// All genres: pick genre i (types its name into the field: the same lens path as typing it).
    fn pick_genre(&mut self, i: usize) {
        let n = genre_entries().1.len();
        if n == 0 { return; }
        self.genre_i = i % n;
        let text = genre_entries().1[self.genre_i].text.clone();
        self.own.set(&text);
        self.genre_world();
    }
    fn fields_in_step(&self) -> usize {
        match self.step { 1 => 4, 2 => 7, _ => 1 }
    }
    /// The World step's genre text (a world tile's name, the typed genre, Educational (mode), or the pack).
    fn genre(&self) -> String {
        let mode = if self.edu_sel() { EDU_MODES[self.edu_mode].0 } else { "" };
        if let Some(p) = self.chosen_pack() { format!("world pack: {}", p.file_stem().map(|s| s.to_string_lossy().into_owned()).unwrap_or_default()) }
        else if self.own_sel() { self.own.v() } else if !mode.is_empty() { format!("Educational ({mode})") } else { world_name(&self.worlds[self.sel]) }
    }
    /// class-bestiary-catalogues.md: the picked class reskinned for the genre ("" = your own / none).
    fn class_text(&self) -> String {
        if self.class_id.is_empty() { return String::new(); }
        crate::world::catalog::class_for(&self.genre(), &self.class_id).map(|c| crate::world::catalog::class_text(&c)).unwrap_or_default()
    }
    /// ←→ on the Class pick: "your own" then every archetype of the catalogue (catalog order).
    fn cycle_class(&mut self, d: isize) {
        let ids: Vec<String> = crate::world::catalog::classes_for(&self.genre()).iter().map(|c| c["id"].as_str().unwrap_or("").to_string()).collect();
        let n = ids.len() as isize + 1;
        let i = ids.iter().position(|x| *x == self.class_id).map_or(0, |i| i as isize + 1);
        let j = ((i + d) % n + n) % n;
        self.class_id = if j == 0 { String::new() } else { ids[j as usize - 1].clone() };
    }
    pub fn result(&self) -> NewGameResult {
        let own = self.own_sel();
        let pack = self.chosen_pack().cloned();
        let keys = ["name", "role", "age", "look", "personality", "goal"];
        let mode = if self.edu_sel() { EDU_MODES[self.edu_mode].0 } else { "" };
        // educational-genre.md: the lock holds even if a key slipped (validate::clamp_rating, the engine's own clamp)
        let rating = crate::core::validate::clamp_rating(&[("genre_lens".into(), if mode.is_empty() { String::new() } else { "educational".into() }),
            ("educational_mode".into(), mode.into()), ("content_rating".into(), RATINGS[self.rating].0.into())]);
        NewGameResult {
            world: if own || self.pack_sel() { None } else { Some(self.worlds[self.world.min(self.worlds.len() - 1)].clone()) },
            genre: self.genre(),
            campaign: self.camp.v(),
            rating,
            difficulty: crate::world::difficulty::LEVELS[self.difficulty].into(),
            pitch: self.pitch.v(),
            hero: keys.iter().zip(self.hero.iter()).map(|(k, f)| (*k, f.v())).chain([("class", self.class_text())]).collect(),
            cloak: if self.swatch == 0 { String::new() } else { hallart::SWATCHES[self.swatch].0.to_string() },
            ng_plus: pack.as_ref().and_then(|p| self.legends.iter().find(|l| l.0 == *p)).map(|l| l.1.clone()).unwrap_or_default(),
            pack,
            pack_game: None,
            ironman: self.ironman,
        }
    }
    fn summary_rows(&self) -> Vec<(&'static str, String)> {
        let r = self.result();
        let h = |i: usize| r.hero[i].1.clone();
        let mut rows = vec![("World", r.genre.clone()), ("Campaign", r.campaign.clone()),
            ("Rating", crate::ai::suggest::rating_text(&r.rating).into()), ("Difficulty", crate::world::difficulty::label(&r.difficulty).into()), ("Pitch", r.pitch.clone()),
            ("Hero", h(0)), ("Role", h(1)), ("Age", h(2)), ("Look", h(3)), ("Personality", h(4)), ("Wants", h(5)), ("Class", h(6))];
        if !r.cloak.is_empty() { rows.push(("Cloak", r.cloak)); }
        if r.ironman { rows[3].1 += "  ·  IRONMAN"; }
        rows
    }
    fn next(&mut self) -> Outcome<NewGameResult> {
        if self.step == 0 && self.own_sel() && self.own.v().is_empty() {
            self.message = "Describe your world first.".into();
            return Outcome::Continue;
        }
        if self.step == 0 && self.pack_sel() && self.chosen_pack().is_none() {
            self.message = "No world packs found in games/packs.".into();
            return Outcome::Continue;
        }
        if self.step == STEPS.len() - 1 {
            self.seal_at = Some(self.frame); // the wax seal drops, then the game opens (see sealed())
            return Outcome::Continue;
        }
        self.step += if self.step == 0 && self.pack_sel() { 2 } else { 1 }; // a pack brings its own campaign
        self.focus = 0;
        Outcome::Continue
    }
    /// Mouse: tiles (a click on the picked one goes on), cloak swatches, fields, rating, pack arrows, the key
    /// bar; the wheel steps the tiles / the fields / the BEGIN card. Some(key) = feed it to key().
    pub fn mouse(&mut self, m: &MouseEvent) -> Option<KeyEvent> {
        if self.seal_at.is_some() {
            return None;
        }
        if let Some(d) = self.art.as_mut() {
            let out = d.mouse(m);
            self.art_out(out);
            return None;
        }
        let a = pointer::act(m)?;
        let (x, y) = match a { Act::Click(x, y) | Act::Wheel(x, y, _) => (x, y) };
        let (r, hit) = hit_at(&self.hits, x, y)?;
        if let Act::Wheel(_, _, d) = a {
            let k = |up: KeyCode, down: KeyCode| Some(pointer::key(if d < 0 { up } else { down }));
            return match (self.step, hit) {
                (0, NgHit::Grid) => k(KeyCode::Left, KeyCode::Right),
                (1 | 2, NgHit::Page | NgHit::Focus(_) | NgHit::Rating(_) | NgHit::Difficulty(_)) => {
                    self.focus = (self.focus as i32 + d).clamp(0, self.fields_in_step() as i32 - 1) as usize;
                    None
                }
                (3, NgHit::Page) => k(KeyCode::Up, KeyCode::Down),
                (0, NgHit::Genre(_)) => k(KeyCode::BackTab, KeyCode::Tab),
                _ => None,
            };
        }
        match hit {
            NgHit::Key(k) => return Some(k),
            NgHit::Grid => {
                let i = hallart::tile_at(r.width, r.height, self.worlds.len() + 3, self.top.get(), x - r.x, y - r.y)?;
                if i == self.sel { return Some(pointer::key(KeyCode::Enter)); }
                self.message.clear();
                self.select(i);
            }
            NgHit::Hero(band) => self.swatch = hallart::swatch_at(r.width, r.height, band, x - r.x, y - r.y)?,
            NgHit::Cloak => self.swatch = (self.swatch + 1) % hallart::SWATCHES.len(),
            NgHit::Focus(i) => self.focus = i,
            NgHit::Rating(i) => { self.focus = 1; if i < self.ratings_open() { self.rating = i; } }
            NgHit::EduMode(i) => { self.edu_mode = i; self.lock_rating(); }
            NgHit::Difficulty(i) => (self.focus, self.difficulty) = (2, i),
            NgHit::Pin => self.art = Some(crate::art::assetui::ArtDlg::forge(self.hero_art.as_ref(), self.lpc_spec())),
            NgHit::Dice(s) => {
                // the dice focuses its field, then rolls (a busy one ignores the click)
                match s { 1 => self.focus = 0, 2 => self.focus = 3, DICE_RATING => self.focus = 1, 3..=8 => self.focus = s - 3, _ => {} }
                self.roll(s);
            }
            NgHit::Genre(i) => self.pick_genre(i),
            NgHit::Page => {}
        }
        None
    }

    pub fn key(&mut self, k: KeyEvent) -> Outcome<NewGameResult> {
        if self.seal_at.is_some() {
            return Outcome::Continue; // input ignored while sealing
        }
        if let Some(d) = self.art.as_mut() {
            let out = d.key(k);
            self.art_out(out);
            return Outcome::Continue;
        }
        if let Some(l) = self.look.as_mut() {
            match l.key(k) {
                crate::art::lookui::Out::Saved(rows) => {
                    self.hero_art = (!rows.is_empty()).then_some(crate::art::assetui::Pending { look: rows });
                    self.message = "Look kept — saved with the campaign when the game begins.".into();
                    self.look = None;
                }
                crate::art::lookui::Out::Close => self.look = None,
                _ => {}
            }
            return Outcome::Continue;
        }
        self.message.clear();
        let ctrl = k.modifiers.contains(KeyModifiers::CONTROL);
        if ctrl && k.code == KeyCode::Char('l') {
            // lpc-look.md: the LOOK setting on the forge's hero (rows held until the first save)
            match self.words_spec() {
                Some(mut sp) => {
                    if sp.get("why").is_none() { sp["why"] = serde_json::json!({}); }
                    let rows = self.hero_art.as_ref().map_or(vec![], |p| p.look.clone());
                    self.look = Some(crate::art::lookui::LookScreen::new(None, sp, vec![], Some(rows), "hero", "teen", "YOUR HERO'S LOOK"));
                }
                None => self.message = "The LPC art is not installed (assets/lpc).".into(),
            }
            return Outcome::Continue;
        }
        if ctrl && k.code == KeyCode::Char('o') {
            self.art = Some(crate::art::assetui::ArtDlg::forge(self.hero_art.as_ref(), self.lpc_spec()));
            return Outcome::Continue;
        }
        if k.code == KeyCode::Esc {
            if self.step == 0 {
                return Outcome::Cancel;
            }
            self.step -= if self.step == 2 && self.pack_sel() { 2 } else { 1 };
            self.focus = 0;
            return Outcome::Continue;
        }
        if ctrl && k.code == KeyCode::Char('n') {
            return self.next();
        }
        if ctrl && k.code == KeyCode::Char('r') {
            if let Some(s) = self.focus_slot() { self.roll(s); }
            return Outcome::Continue;
        }
        // a field whose dice is rolling is read-only (navigation keys still work below)
        let locked = self.focus_slot().is_some_and(|s| s < DICE_RATING && self.is_busy(s));
        // `c` cycles the cloak anywhere outside a text field
        let typing = matches!(self.step, 1 | 2) || (self.step == 0 && self.own_sel());
        if k.code == KeyCode::Char('c') && !ctrl && !typing {
            self.swatch = (self.swatch + 1) % hallart::SWATCHES.len();
            return Outcome::Continue;
        }
        let n = self.fields_in_step();
        match self.step {
            0 => {
                let (last, cols) = (self.worlds.len() + 2, self.cols.get());
                match k.code {
                    KeyCode::Left => self.select(self.sel.saturating_sub(1)),
                    KeyCode::Right => self.select((self.sel + 1).min(last)),
                    KeyCode::Up => self.select(self.sel.saturating_sub(cols)),
                    KeyCode::Down => self.select((self.sel + cols).min(last)),
                    KeyCode::Enter => return self.next(),
                    KeyCode::Tab | KeyCode::BackTab if self.edu_sel() => { // educational-genre.md: tab = the next mode
                        let n = EDU_MODES.len();
                        self.edu_mode = if k.code == KeyCode::Tab { (self.edu_mode + 1) % n } else { (self.edu_mode + n - 1) % n };
                        self.lock_rating();
                    }
                    KeyCode::Tab | KeyCode::BackTab if self.pack_sel() && !self.packs.is_empty() => {
                        let n = self.packs.len();
                        self.pack_i = if k.code == KeyCode::Tab { (self.pack_i + 1) % n } else { (self.pack_i + n - 1) % n };
                    }
                    KeyCode::Tab | KeyCode::BackTab if self.own_sel() && !locked => { // the genre list: tab = the next genre
                        let n = genre_entries().1.len().max(1);
                        let cur = genre_entries().1.iter().position(|e| e.text == self.own.v());
                        let i = match (cur, k.code) {
                            (None, KeyCode::Tab) => self.genre_i,
                            (None, _) => (self.genre_i + n - 1) % n,
                            (Some(c), KeyCode::Tab) => (c + 1) % n,
                            (Some(c), _) => (c + n - 1) % n,
                        };
                        self.pick_genre(i);
                    }
                    _ if self.own_sel() && !locked => { if self.own.key(&k) { self.genre_world(); } }
                    _ => {}
                }
            }
            1 | 2 => match k.code {
                KeyCode::Up | KeyCode::BackTab => self.focus = (self.focus + n - 1) % n,
                KeyCode::Down | KeyCode::Tab => self.focus = (self.focus + 1) % n,
                KeyCode::Enter => {
                    if self.focus + 1 < n { self.focus += 1 } else { return self.next() }
                }
                _ if self.step == 1 && self.focus == 1 => {
                    match k.code {
                        KeyCode::Left => self.rating = self.rating.saturating_sub(1),
                        KeyCode::Right => self.rating = (self.rating + 1).min(self.ratings_open() - 1),
                        KeyCode::Char(' ') => self.rating = (self.rating + 1) % self.ratings_open(),
                        _ => {}
                    }
                }
                _ if self.step == 1 && self.focus == 2 => {
                    let n = crate::world::difficulty::LEVELS.len();
                    match k.code {
                        KeyCode::Left => self.difficulty = self.difficulty.saturating_sub(1),
                        KeyCode::Right => self.difficulty = (self.difficulty + 1).min(n - 1),
                        KeyCode::Char(' ') => self.difficulty = (self.difficulty + 1) % n,
                        KeyCode::Char('i') => self.ironman = !self.ironman, // legacy-ironman.md: opt-in permadeath
                        _ => {}
                    }
                }
                _ if self.step == 2 && self.focus == 6 => match k.code {
                    KeyCode::Left => self.cycle_class(-1),
                    KeyCode::Right | KeyCode::Char(' ') => self.cycle_class(1),
                    _ => {}
                },
                _ if locked => {}
                _ => {
                    let f = match (self.step, self.focus) {
                        (1, 0) => &mut self.camp,
                        (1, _) => &mut self.pitch,
                        (_, i) => &mut self.hero[i],
                    };
                    f.key(&k);
                }
            },
            _ => match k.code {
                KeyCode::Enter => return self.next(),
                // the card scrolls when the page is shorter than it (e.g. 80x24)
                KeyCode::Up => self.card_top.set(self.card_top.get().saturating_sub(1)),
                KeyCode::Down => self.card_top.set(self.card_top.get().saturating_add(1)),
                KeyCode::PageUp | KeyCode::Home => self.card_top.set(0),
                KeyCode::PageDown | KeyCode::End => self.card_top.set(u16::MAX),
                _ => {}
            },
        }
        Outcome::Continue
    }

    fn hit(&self, r: Rect, h: NgHit) {
        self.hits.borrow_mut().push((r, h));
    }

    pub fn draw(&self, f: &mut Frame, area: Rect, t: &Theme) {
        self.hits.borrow_mut().clear();
        if let Some(l) = &self.look {
            l.draw(f, area, t);
            return;
        }
        let band = self.band.get(area.width);
        let gap = if band { 0 } else { 1 };
        let rows = Layout::vertical([Constraint::Length(1), Constraint::Length(gap), Constraint::Length(1), Constraint::Length(gap), Constraint::Min(4), Constraint::Length(1)]).split(area);
        put(f, Paragraph::new(t.banner("New Game", "the character forge")).style(Style::default().bg(t.panel)), rows[0]);
        let mut steps = Vec::new();
        for (i, s) in STEPS.iter().enumerate() {
            if i > 0 { steps.push(Span::styled(" ━━ ", Style::default().fg(t.frame))); }
            let (mark, st) = if i == self.step { ("◆", t.label()) } else if i < self.step { ("◆", Style::default().fg(t.accent_dim)) } else { ("◇", t.muted()) };
            steps.push(Span::styled(format!("{mark} {}", s.to_uppercase()), st));
        }
        put(f, Paragraph::new(Line::from(steps)).alignment(Alignment::Center), rows[2]);
        let body = rows[4];
        let (hr, pr) = if band {
            // display-fixes.md (broken pages): the All genres field + list (and the Educational modes) live under
            // the grid; on a short terminal (80x24) the hero gave them no rows at all, so it shrinks for them
            let need = if self.step == 0 && (self.own_sel() || self.edu_sel()) { 14 } else { 4 }; // 14: the hero keeps 5 inner rows (name, role, cloak, 📌 apart)
            let hh = hallart::HERO_BAND.min(body.height.saturating_sub(need));
            (Rect { height: hh, ..body }, Rect { y: body.y + hh, height: body.height - hh, ..body })
        } else {
            (Rect { width: hallart::HERO_W, ..body }, Rect { x: body.x + hallart::HERO_W, width: body.width - hallart::HERO_W, ..body })
        };
        // YOUR HERO
        let hb = window0(t, "YOUR HERO", t.frame);
        let hi = hb.inner(hr).intersection(f.area());
        put(f, hb, hr);
        t.bevel(f.buffer_mut(), hr, false);
        if hi.width > 0 && hi.height > 0 {
            self.hit(hi, NgHit::Hero(band));
            let fr = self.preview.player.frame(&self.preview.scene);
            let lens_acc = self.lens().map(|l| l.1); // genre-hero-reps.md: a lens hero's halo + pedestal take its accent
            // lpc-look.md: one pixel format, LPC (breathing like the band; cloak-swapped), else the world's sprite
            let px = match self.lpc_spec() {
                Some(sp) => {
                    let fig = crate::art::lpc_words::figure(&sp, "walk", "down");
                    let pose = if self.frame % 48 < 10 { &fig.down } else { &fig.stand };
                    let px: hallart::Grid = pose[pose.iter().position(|r| r.iter().any(|p| p.is_some())).unwrap_or(0)..].to_vec();
                    let acc = lens_acc.unwrap_or_else(|| crate::ui::theme::accent_from(&self.preview.scene.palette));
                    hallart::swap(&px, hallart::cloak_hue(acc, &px), hallart::SWATCHES[self.swatch].1)
                }
                None => hallart::swap(&fr.px, self.hues[self.world], hallart::SWATCHES[self.swatch].1),
            };
            let role_age = [self.hero[1].v(), self.hero[2].v()].into_iter().filter(|s| !s.is_empty()).collect::<Vec<_>>().join(" · ");
            hallart::hero(f.buffer_mut(), hi, Some(&px), lens_acc.unwrap_or(rgb_of(t.accent)), self.frame, &self.hero[0].v(), &role_age, self.swatch, band);
            // 📌 under the pedestal (also ctrl+o): import a hero picture
            let pin = crate::art::assetui::FORGE_PIN;
            let w = (Span::raw(pin).width() as u16).min(hi.width);
            let pr = Rect::new(hi.x + (hi.width - w) / 2, hi.bottom().saturating_sub(1), w, 1).intersection(hi);
            put(f, Paragraph::new(Span::styled(pin, Style::default().fg(t.accent).bg(t.panel_hi))), pr);
            self.hit(pr, NgHit::Pin);
        }
        // the step page
        let sub = if self.step == STEPS.len() - 1 { "⏎ begin" } else { "⏎ next · esc back" };
        let title = format!("STEP {}/{}", self.step + 1, STEPS.len());
        let pg = t.hint(t.window(&title, true), sub);
        let inner = pg.inner(pr).intersection(f.area());
        put(f, pg, pr);
        t.bevel(f.buffer_mut(), pr, true);
        if inner.width > 0 && inner.height > 0 {
            self.hit(inner, NgHit::Page);
            let field = |y: u16| Rect { y: inner.y + y, height: 2, ..inner }.intersection(inner);
            match self.step {
                0 => self.draw_world(f, inner, t, band),
                1 => {
                    let ys = self.scroll_slots(&[3, 3, 3, 2], inner.height);
                    for (i, y) in ys.iter().enumerate() { if let Some(y) = y { self.hit(field(*y), NgHit::Focus(i)); } }
                    if let Some(y) = ys[0] { self.field_dice(f, &self.camp, Rect { y: inner.y + y, height: 2, ..inner }, t, self.focus == 0, 1); }
                    if let Some(y) = ys[1] {
                        let (y, on) = (inner.y + y, self.focus == 1);
                        // "▸ " then ` ● All ages `, ` ○ Standard `, ` ○ Mature 18+ ` (label + 4 cells), 2 blanks apart
                        put(f, Paragraph::new(Line::styled("Content rating", if on { t.label() } else { t.muted() })), Rect { y, height: 1, ..inner });
                        let mut spans = vec![Span::raw(if on { "▸ " } else { "  " })];
                        let mut x = 2u16;
                        for (i, (_, label, _)) in RATINGS.iter().enumerate() {
                            let (w, active) = (label.chars().count() as u16 + 4, i == self.rating);
                            if i > 0 { spans.push(Span::raw("  ")); x += 2; }
                            self.hit(Rect::new(inner.x + x, y + 1, w, 1).intersection(inner), NgHit::Rating(i));
                            let locked = i >= self.ratings_open(); // educational-genre.md: Mature 18+ greyed out
                            spans.push(Span::styled(format!(" {} {label} ", if active { "●" } else if locked { "×" } else { "○" }),
                                if active { t.selected() } else if locked { t.muted().bg(t.panel) } else { Style::default().fg(t.text).bg(t.panel_hi) }));
                            x += w;
                        }
                        spans.push(Span::styled(if on { "       ←→ to change" } else { "" }, t.muted()));
                        put(f, Paragraph::new(Line::from(spans)), Rect { y: y + 1, height: 1, ..inner });
                        // the rating dice: one blank after ` ○ Mature 18+ `
                        self.dice(f, Rect::new(inner.x + x + 1, y + 1, 3, 1).intersection(inner), t, DICE_RATING);
                    }
                    if let Some(y) = ys[2] {
                        // consequence dial: ` ○ Gentle `, ` ● Fair `, ` ○ Brutal ` (New Game only, locked for the campaign)
                        let (y, on) = (inner.y + y, self.focus == 2);
                        let head = format!("Difficulty (locked for the campaign)  ·  [{}] Ironman (permadeath: one save, death is final) · i",
                                           if self.ironman { "x" } else { " " });
                        put(f, Paragraph::new(Line::styled(head, if on { t.label() } else { t.muted() })), Rect { y, height: 1, ..inner });
                        let mut spans = vec![Span::raw(if on { "▸ " } else { "  " })];
                        let mut x = 2u16;
                        for (i, lv) in crate::world::difficulty::LEVELS.iter().enumerate() {
                            let label = crate::world::difficulty::label(lv);
                            let (w, active) = (label.chars().count() as u16 + 4, i == self.difficulty);
                            if i > 0 { spans.push(Span::raw("  ")); x += 2; }
                            self.hit(Rect::new(inner.x + x, y + 1, w, 1).intersection(inner), NgHit::Difficulty(i));
                            spans.push(Span::styled(format!(" {} {label} ", if active { "●" } else { "○" }),
                                if active { t.selected() } else { Style::default().fg(t.text).bg(t.panel_hi) }));
                            x += w;
                        }
                        spans.push(Span::styled(format!("  {}", crate::world::difficulty::blurb(crate::world::difficulty::LEVELS[self.difficulty])), t.muted()));
                        put(f, Paragraph::new(Line::from(spans)), Rect { y: y + 1, height: 1, ..inner });
                    }
                    if let Some(y) = ys[3] { self.field_dice(f, &self.pitch, Rect { y: inner.y + y, height: 2, ..inner }, t, self.focus == 3, 2); }
                }
                2 => {
                    let ys = self.scroll_slots(&[3; 7], inner.height);
                    for (i, fld) in self.hero.iter().enumerate() {
                        if let Some(y) = ys[i] {
                            self.hit(field(y), NgHit::Focus(i));
                            self.field_dice(f, fld, Rect { y: inner.y + y, height: 2, ..inner }, t, self.focus == i, 3 + i);
                        }
                    }
                    if let Some(y) = ys[6] {
                        // class-bestiary-catalogues.md: the optional Class pick, reskinned for the chosen genre (a menu, never a gate)
                        let (y, on) = (inner.y + y, self.focus == 6);
                        self.hit(field(y - inner.y), NgHit::Focus(6));
                        put(f, Paragraph::new(Line::styled(format!("Class (optional){}", if on { "  ·  ←→ to change" } else { "" }),
                            if on { t.label() } else { t.muted() })), Rect { y, height: 1, ..inner });
                        let card = (!self.class_id.is_empty()).then(|| crate::world::catalog::class_for(&self.genre(), &self.class_id)).flatten();
                        let (name, rest) = match &card {
                            Some(c) => {
                                let (n, b) = (c["name"].as_str().unwrap_or(""), c["base"].as_str().unwrap_or(""));
                                let sk: Vec<&str> = c["skills"].as_array().into_iter().flatten().filter_map(|x| x.as_str()).collect();
                                (n.to_string(), format!("{}{}", if n == b { String::new() } else { format!("{} · ", b.to_lowercase()) }, sk.join(", ")))
                            }
                            None => (crate::world::catalog::own_label(), "or type a role above; the GM shapes it with you".to_string()),
                        };
                        put(f, Paragraph::new(Line::from(vec![Span::raw(if on { "▸ " } else { "  " }),
                            Span::styled(format!(" ‹ {name} › "), if on { t.selected() } else { Style::default().fg(t.text).bg(t.panel_hi) }),
                            Span::styled(format!("  {rest}"), t.muted())])), Rect { y: y + 1, height: 1, ..inner });
                    }
                }
                _ => {
                    let rows = self.summary_rows();
                    // paint the whole card off-screen, show the scrolled window of it (▴/▾ = more)
                    let ch = hallart::card_h(rows.len());
                    let mut off = Buffer::empty(Rect::new(0, 0, inner.width, ch));
                    let area = off.area;
                    hallart::card(&mut off, area, &rows, self.seal_k());
                    let top = self.card_top.get().min(ch.saturating_sub(inner.height));
                    self.card_top.set(top);
                    let buf = f.buffer_mut();
                    for y in 0..ch.saturating_sub(top).min(inner.height) {
                        for x in 0..inner.width { buf[(inner.x + x, inner.y + y)] = off[(x, top + y)].clone(); }
                    }
                    let more = |s: &'static str| Paragraph::new(Span::styled(s, t.label())).alignment(Alignment::Right);
                    if top > 0 { put(f, more(" ▴ "), Rect { height: 1, ..inner }); }
                    if top + inner.height < ch { put(f, more(" ▾ "), Rect { y: inner.bottom() - 1, height: 1, ..inner }); }
                }
            }
        }
        let keys = [("esc", "back"), ("⏎", "next"), ("c", "cloak"), ("ctrl+r", "roll"), ("ctrl+l", "look")];
        let foot = if self.message.is_empty() {
            // a click on `⏎ next` always goes a step on (the key itself walks the fields first)
            bar_hits(&self.hits, rows[5], &keys, |i| [NgHit::Key(pointer::key(KeyCode::Esc)), NgHit::Key(pointer::ctrl('n')), NgHit::Cloak,
                NgHit::Key(pointer::ctrl('r')), NgHit::Key(pointer::ctrl('l'))][i].clone());
            t.keys(&keys)
        } else { Line::styled(format!(" {}", self.message), Style::default().fg(if self.message.starts_with('📌') { t.accent } else { t.bad })) };
        put(f, Paragraph::new(foot).style(Style::default().bg(t.panel)), rows[5]);
        if let Some(d) = &self.art { d.draw(f, area, t); }
    }

    /// Top offsets of slots (each `h` rows, last one may be shorter) scrolled so the focused one
    /// fits in `avail` rows; None = scrolled out of view.
    fn scroll_slots(&self, hs: &[u16], avail: u16) -> Vec<Option<u16>> {
        let tops: Vec<u16> = hs.iter().scan(0u16, |y, h| { let t = *y; *y += h; Some(t) }).collect();
        let fb = tops[self.focus] + hs[self.focus].min(2);
        let off = fb.saturating_sub(avail);
        tops.iter().zip(hs).map(|(&y, &h)| (y >= off && y + h.min(2) - off <= avail).then(|| y - off)).collect()
    }

    /// All genres: the grouped list under the field (group headings; the picked genre highlighted, kept in view).
    fn draw_genres(&self, f: &mut Frame, r: Rect, t: &Theme) {
        if r.height == 0 { return; }
        let (groups, all) = genre_entries();
        let cur = all.iter().position(|e| e.text == self.own.v());
        let mut rows: Vec<(Option<usize>, String)> = vec![]; // (genre index | a group heading, text)
        for (i, e) in all.iter().enumerate() {
            if i == 0 || all[i - 1].group != e.group { rows.push((None, groups[e.group].to_uppercase())); }
            rows.push((Some(i), format!("  {}", e.name)));
        }
        let at = cur.and_then(|c| rows.iter().position(|(g, _)| *g == Some(c))).unwrap_or(0);
        let top = (at + 1).saturating_sub(r.height as usize);
        for (k, (g, text)) in rows.iter().skip(top).take(r.height as usize).enumerate() {
            let row = Rect { y: r.y + k as u16, height: 1, ..r };
            let st = match g { None => t.label(), Some(i) if Some(*i) == cur => t.selected(), _ => Style::default().fg(t.text) };
            put(f, Paragraph::new(Line::from(Span::styled(text.clone(), st))), row);
            if let Some(i) = g { self.hit(row, NgHit::Genre(*i)); }
        }
    }

    /// WORLD step: tile grid (11 rows; band 6), hint row, own-world field / pack chooser.
    fn draw_world(&self, f: &mut Frame, inner: Rect, t: &Theme, band: bool) {
        let gh = (if band { 6 } else { 11 }).min(inner.height);
        let gr = Rect { height: gh, ..inner };
        self.hit(gr, NgHit::Grid);
        self.cols.set(hallart::grid_cols(gr.width));
        self.top.set(hallart::grid_scroll(self.sel, self.top.get(), gr.width, gr.height));
        let mut tiles = self.tiles.clone();
        tiles.push(self.tiles[self.worlds.iter().position(|w| w == EDU_WORLD).unwrap_or(0)].clone()); // Educational
        tiles.push(hallart::noise_tile(self.frame));
        tiles.push(hallart::crate_tile());
        hallart::grid(f.buffer_mut(), gr, &tiles, &self.names, self.sel, self.top.get(), rgb_of(t.accent));
        let y = gr.bottom();
        if y >= inner.bottom() { return; }
        let hint = if self.own_sel() { Span::styled("Pick a genre below (tab / click) or type your own.", t.muted()) }
            else if self.edu_sel() { Span::styled("Out-of-the-box thinking: pick a mode below (rating: Standard or All ages).", t.muted()) }
            else if self.pack_sel() {
                Span::styled(if self.packs.is_empty() { "No packs yet: put .lbworld files in your games/packs folder." } else { "Someone else's world, your own story: pick a pack below." }, t.muted())
            } else { Span::styled(self.preview.scene.character.clone(), Style::default().fg(t.muted).add_modifier(Modifier::BOLD)) };
        let hw = 72.min(inner.width);
        put(f, Paragraph::new(Line::from(hint)).alignment(Alignment::Center), Rect { width: hw, y, height: 1, ..inner });
        // the world dice: right end of the hint row
        self.dice(f, Rect::new(inner.right().saturating_sub(3), y, 3, 1), t, DICE_WORLD);
        if self.own_sel() && y + 3 <= inner.bottom() {
            self.field_dice(f, &self.own, Rect { y: y + 1, height: 2, ..inner }, t, true, 0);
            self.draw_genres(f, Rect { y: y + 3, height: inner.bottom() - (y + 3), ..inner }, t);
        }
        if self.edu_sel() { // educational-genre.md: the three modes, one per row (click or tab)
            for (i, (_, label)) in EDU_MODES.iter().enumerate() {
                let r = Rect { y: y + 1 + i as u16, height: 1, ..inner };
                if r.y >= inner.bottom() { break; }
                let on = i == self.edu_mode;
                put(f, Paragraph::new(Line::from(vec![Span::raw(if on { "▸ " } else { "  " }),
                    Span::styled(format!(" {} {label} ", if on { "●" } else { "○" }), if on { t.selected() } else { Style::default().fg(t.text).bg(t.panel_hi) }),
                    Span::styled(if on { "   tab: next mode" } else { "" }, t.muted())])), r);
                self.hit(r, NgHit::EduMode(i));
            }
        }
        if self.pack_sel() && !self.packs.is_empty() && y + 2 <= inner.bottom() {
            let p = self.chosen_pack().map(|p| match self.legends.iter().find(|l| l.0 == *p) {
                Some(l) => l.2.clone(),
                None => p.file_stem().map(|s| s.to_string_lossy().into_owned()).unwrap_or_default(),
            }).unwrap_or_default();
            let line = Line::from(vec![Span::styled(" ◂ ", t.muted()), Span::styled(p, t.selected()), Span::styled(format!(" ▸   {}/{} · tab", self.pack_i + 1, self.packs.len()), t.muted())]);
            put(f, Paragraph::new(line), Rect { y: y + 1, height: 1, ..inner });
            // ` ◂ ` = the pack before, the rest of the row = the next one
            self.hit(Rect { y: y + 1, height: 1, ..inner }, NgHit::Key(pointer::key(KeyCode::Tab)));
            self.hit(Rect::new(inner.x, y + 1, 3, 1).intersection(inner), NgHit::Key(pointer::key(KeyCode::BackTab)));
        }
    }
}

// ------------------------------------------------------------------ load game (Hall of Saves §3.1)
/// Sprite accent of a world (the colour its books are bound in).
pub fn world_accent(id: &str) -> Rgb {
    Scene::from_json(crate::ui::title::scene_json(id)).map_or(DEFAULT_ACCENT, |s| crate::ui::theme::accent_from(&s.palette))
}

/// What a click on the Hall of Saves lands on.
#[derive(Clone)]
enum LgHit {
    Shelf,
    /// the "Burn this book?" page (while it is open nothing else takes clicks)
    Burn,
    Key(KeyEvent),
}

pub struct LoadGame {
    hits: Hits<LgHit>,
    items: Vec<SaveInfo>,
    accents: Vec<Rgb>,
    sel: usize,
    scroll: Cell<usize>,
    lifts: Vec<u8>, // per book 0..=8, eased +1 selected / -1 others per frame
    frame: u64,
    bgs: Vec<(&'static str, Background)>, // preview pictures (frame 0), per world
    confirm: Option<usize>, // burn page open: 0 = No, 1 = Yes
    message: String,
    band: crate::ui::hud::BandLatch, // top band vs side panel (hysteresis + settle)
}

impl LoadGame {
    pub fn new(games_dir: &str) -> Self {
        let items = saves::scan(games_dir);
        let mut bgs: Vec<(&'static str, Background)> = vec![];
        let mut acc: Vec<(&'static str, Rgb)> = vec![];
        for s in &items {
            if !acc.iter().any(|(w, _)| *w == s.world) {
                acc.push((s.world, world_accent(s.world)));
                bgs.push((s.world, crate::ui::title::load_background(s.world)));
            }
        }
        let accents = items.iter().map(|s| acc.iter().find(|(w, _)| *w == s.world).unwrap().1).collect();
        LoadGame { hits: Default::default(), lifts: vec![0; items.len()], items, accents, sel: 0, scroll: Cell::new(0), frame: 0, bgs, confirm: None, message: String::new(), band: Default::default() }
    }
    /// 16 fps clock: eases the lifts one step per elapsed frame and blinks the glint.
    pub fn tick(&mut self, frame: u64) {
        for _ in 0..frame.saturating_sub(self.frame).min(hallart::LIFT_FRAMES as u64) {
            for (i, l) in self.lifts.iter_mut().enumerate() {
                *l = if i == self.sel { (*l + 1).min(hallart::LIFT_FRAMES) } else { l.saturating_sub(1) };
            }
        }
        self.frame = frame;
    }
    fn burn(&mut self) {
        self.confirm = None;
        if self.sel >= self.items.len() { return; }
        match saves::trash(&self.items[self.sel]) {
            Ok(p) => {
                self.message = format!("Moved to .trash/{} — recoverable.", p.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default());
                self.items.remove(self.sel);
                self.accents.remove(self.sel);
                self.lifts.remove(self.sel);
                self.sel = self.sel.min(self.items.len().saturating_sub(1));
            }
            Err(e) => self.message = format!("Could not move it: {e}"),
        }
    }
    /// Mouse: a book (a click on the picked one resumes it), the wheel over the shelf steps the books, the
    /// key bar, No / Yes on the burn page. Some(key) = feed it to key().
    pub fn mouse(&mut self, m: &MouseEvent) -> Option<KeyEvent> {
        let a = pointer::act(m)?;
        let (x, y) = match a { Act::Click(x, y) | Act::Wheel(x, y, _) => (x, y) };
        let (r, hit) = hit_at(&self.hits, x, y)?;
        match (a, hit, self.confirm.is_some()) {
            (Act::Click(..), LgHit::Burn, true) => hallart::burn_hit(y - r.y).map(|i| pointer::key(if i == 1 { KeyCode::Char('y') } else { KeyCode::Esc })),
            (_, _, true) => None,
            (Act::Wheel(_, _, d), LgHit::Shelf, _) => Some(pointer::key(if d < 0 { KeyCode::Left } else { KeyCode::Right })),
            (Act::Click(..), LgHit::Shelf, _) => {
                let i = hallart::book_at((x - r.x) as usize, r.width as usize, self.items.len(), self.scroll.get())?;
                if i == self.sel { return Some(pointer::key(KeyCode::Enter)); }
                self.message.clear();
                self.sel = i;
                None
            }
            (Act::Click(..), LgHit::Key(k), _) => Some(k),
            _ => None,
        }
    }

    pub fn key(&mut self, k: KeyEvent) -> Outcome<String> {
        if let Some(yes) = self.confirm {
            match k.code {
                KeyCode::Char('y') | KeyCode::Char('Y') => self.burn(),
                KeyCode::Enter if yes == 1 => self.burn(),
                KeyCode::Char('n') | KeyCode::Char('N') | KeyCode::Esc | KeyCode::Enter => self.confirm = None,
                KeyCode::Up | KeyCode::Down | KeyCode::Left | KeyCode::Right | KeyCode::Tab | KeyCode::BackTab => self.confirm = Some(1 - yes),
                _ => {}
            }
            return Outcome::Continue;
        }
        self.message.clear();
        let n = self.items.len();
        match k.code {
            KeyCode::Esc => return Outcome::Cancel,
            KeyCode::Left | KeyCode::Up if n > 0 => self.sel = (self.sel + n - 1) % n,
            KeyCode::Right | KeyCode::Down if n > 0 => self.sel = (self.sel + 1) % n,
            KeyCode::Enter if n > 0 => return Outcome::Done(self.items[self.sel].slug.clone()),
            KeyCode::Delete | KeyCode::Char('d') if n > 0 => self.confirm = Some(0),
            KeyCode::Char('e') if n > 0 => {
                self.message = match crate::pack::export::export_story(&self.items[self.sel].path, ("", "")) {
                    Ok(p) => format!("Story book written to {}", p.display()),
                    Err(e) => format!("Export failed: {e}"),
                };
            }
            _ => {}
        }
        Outcome::Continue
    }

    pub fn draw(&self, f: &mut Frame, area: Rect, t: &Theme) {
        let band = self.band.get(area.width);
        let rows = Layout::vertical([Constraint::Length(1), Constraint::Length(if band { 0 } else { 1 }), Constraint::Min(4), Constraint::Length(1)]).split(area);
        put(f, Paragraph::new(t.banner("Hall of Saves", &format!("{} tale(s)", self.items.len()))).style(Style::default().bg(t.panel)), rows[0]);
        let body = rows[2];
        let (shelf, pv) = if self.items.is_empty() {
            (body, None)
        } else if !band {
            (Rect { width: body.width - hallart::PREVIEW_W, ..body }, Some(Rect { x: body.right() - hallart::PREVIEW_W, width: hallart::PREVIEW_W, ..body }))
        } else {
            let ph = hallart::PREVIEW_BAND.min(body.height.saturating_sub(4));
            (Rect { height: body.height - ph, ..body }, Some(Rect { y: body.bottom() - ph, height: ph, ..body }))
        };
        let shelf = shelf.intersection(f.area());
        self.hits.borrow_mut().clear();
        self.hits.borrow_mut().push((shelf, LgHit::Shelf));
        self.scroll.set(if self.items.is_empty() { 0 } else { hallart::scroll_for(self.sel, self.scroll.get(), shelf.width as usize) });
        let books: Vec<hallart::ShelfBook> = self.items.iter().zip(&self.accents).map(|(s, a)| hallart::ShelfBook { dead: s.dead, turns: s.turns, accent: *a }).collect();
        hallart::shelf(f.buffer_mut(), shelf, &books, self.sel, &self.lifts, self.scroll.get(), self.frame);
        if let (Some(r), Some(s)) = (pv, self.items.get(self.sel)) {
            let acc = self.accents[self.sel];
            let title = s.title.to_uppercase();
            let block = Block::default().borders(Borders::ALL).border_type(BorderType::QuadrantOutside).border_style(Style::default().fg(hallart::col(acc)))
                .title(Span::styled(format!(" {} ", trunc(&title, r.width.saturating_sub(6) as usize)), Style::default().fg(hallart::col(acc)).add_modifier(Modifier::BOLD)))
                // display-fixes.md: cut with … like the title (it overran the corner on a narrow preview)
                .title_bottom(Line::from(Span::styled(format!(" {} ", trunc(hallart::KEYS, r.width.saturating_sub(6) as usize)), t.muted())).right_aligned())
                .style(Style::default().bg(t.panel).fg(t.text));
            let inner = block.inner(r).intersection(f.area());
            put(f, block, r);
            if let Some((_, bg)) = self.bgs.iter().find(|(w, _)| *w == s.world) {
                if inner.width > 0 && inner.height > 0 {
                    let pb = hallart::PreviewBook { hero: &s.hero, info: &s.role, turns: s.turns, dead: s.dead, accent: acc, date: &s.world_date, excerpt: &s.excerpt };
                    hallart::preview(f.buffer_mut(), inner, bg, &pb, band);
                }
            }
        }
        let keys = [("esc", "back"), ("⏎", "resume"), ("d", "delete"), ("e", "export")];
        let foot = if self.message.is_empty() {
            bar_hits(&self.hits, rows[3], &keys, |i| LgHit::Key(pointer::key([KeyCode::Esc, KeyCode::Enter, KeyCode::Char('d'), KeyCode::Char('e')][i])));
            t.keys(&keys)
        } else { Line::styled(format!(" {}", self.message), Style::default().fg(t.accent)) };
        put(f, Paragraph::new(foot).style(Style::default().bg(t.panel)), rows[3]);
        if let (Some(yes), Some(s)) = (self.confirm, self.items.get(self.sel)) {
            let (w, h) = (hallart::BURN.0.min(area.width), hallart::BURN.1.min(area.height));
            let r = Rect::new(area.x + (area.width - w) / 2, area.y + (area.height - h) / 2, w, h);
            hallart::burn_page(f.buffer_mut(), r, yes, &s.title);
            self.hits.borrow_mut().push((r, LgHit::Burn));
        }
    }
}

// ------------------------------------------------------------------ settings
const PROVIDERS: [(&str, &str); 3] = [("anthropic", "Anthropic Claude  (your API key)"), ("bedrock", "AWS Bedrock  (your AWS account)"),
    ("openai", "OpenAI-compatible  (OpenAI, Gemini, Mistral, local…)")];

const SETTINGS_HINT: &str = "↑↓ · ←→ provider · ctrl+s save · esc cancel";

/// What a click on Settings lands on (usize = the slot's place in slots(), i.e. the focus index).
#[derive(Clone)]
enum StHit {
    Slot(usize),
    /// a storyteller option row: (focus index, provider)
    Provider(usize, usize),
    /// a ◂ value ▸ row
    Cycle(usize),
    /// `ctrl+s save` / `esc cancel` in the window's bottom border
    Key(KeyEvent),
}

pub struct Settings {
    hits: Hits<StHit>,
    cfg: Config,
    provider: usize,
    model: Field,
    api_key: Field,
    region: Field,
    aws_key: Field,
    aws_secret: Field,
    base_url: Field,
    openai_key: Field,
    /// slot 14 (openai): num_ctx sent to a native Ollama server (ollama.json settings_label)
    ollama_ctx: Field,
    /// slot 19: lineage-integration.md player alias (a nickname, max 40)
    alias: Field,
    /// slot 20: token-cuts.md cut 11, the JSON roles' model ("" = the main model)
    json_model: Field,
    games: Field,
    focus: usize,
    message: String,
    /// Bedrock models found by "Detect" (slot 9); `pick` = index chosen with ←→
    detected: Vec<String>,
    pick: usize,
    detecting: Option<mpsc::Receiver<Result<Vec<String>, String>>>,
    /// OpenAI-compatible preset chosen with ←→ (slot 10)
    preset: Option<usize>,
    /// pixel art mode chosen with ←→ (slot 11): index into sixel::PREFS
    pixels: usize,
    /// mouse mode chosen with ←→ (slot 12): index into pointer::MOUSE_CHOICES
    mouse_i: usize,
    /// turn engine chosen with ←→ (slot 13): index into app_turn.json "settings" (app | tools)
    turn_i: usize,
    /// agent-crew.md 2.5: crew size chosen with ←→ (slot 15): index into app_turn.json "crew_sizes"
    crew_i: usize,
    /// scene length chosen with ←→ (slot 16): index into app_turn.json "scene_lengths"
    len_i: usize,
    /// lpc-art.md pixel detail chosen with ←→ (slot 17): index into pixelup::CHOICES
    detail_i: usize,
    /// feedback-fx.md: the classic FX overlay On / Off (slot 18)
    ffx_on: bool,
    /// low-end-phase-CDE.md §C: local profile chosen with ←→ (slot 30): index into hw::CHOICES; its label row
    profile_i: usize,
    profile_label: String,
    /// low-end-phase-CDE.md §D: Local models (slot 31): picker rows for this machine + campaign rating, the pick,
    /// a running download, its label line (pros / cons / progress)
    mp_rows: Vec<serde_json::Value>,
    mp_i: usize,
    mp_rx: Option<mpsc::Receiver<MpMsg>>,
    mp_head: String,
}

/// A Local models download thread's messages.
enum MpMsg {
    Progress(u64, u64),
    Log(String),
    Done(Result<String, String>),
}

/// (value, label) rows of an app_turn.json select ("crew_sizes", "scene_lengths") — shared with python.
fn app_choices(key: &str) -> Vec<(&'static str, &'static str)> {
    crate::memory::memory::app()[key].as_array().into_iter().flatten()
        .map(|r| (r[0].as_str().unwrap_or(""), r[1].as_str().unwrap_or(""))).collect()
}
fn crew_choices() -> Vec<(&'static str, &'static str)> {
    app_choices("crew_sizes")
}
fn length_choices() -> Vec<(&'static str, &'static str)> {
    app_choices("scene_lengths")
}

/// ◂ value ▸ rows (cycled with ←→)
fn cycles(s: u8) -> bool {
    matches!(s, 9..=13 | 15..=18 | 30 | 31)
}

/// (value, label) rows of the Turn engine select — shared with python via app_turn.json.
fn turn_choices() -> Vec<(&'static str, &'static str)> {
    crate::memory::memory::app()["settings"].as_array().into_iter().flatten()
        .map(|r| (r[0].as_str().unwrap_or(""), r[1].as_str().unwrap_or(""))).collect()
}

impl Settings {
    pub fn new(cfg: &Config) -> Self {
        let c = cfg.clone();
        Settings {
            provider: PROVIDERS.iter().position(|(k, _)| *k == c.provider).unwrap_or(0),
            model: Field::new("Model", "model id", &c.model),
            api_key: Field::new("Anthropic API key", "sk-ant-…", &c.anthropic_api_key).masked(),
            region: Field::new("AWS region", "us-east-1", &c.aws_region),
            aws_key: Field::new("AWS access key id", "AKIA…", &c.aws_access_key_id).masked(),
            aws_secret: Field::new("AWS secret access key", "", &c.aws_secret_access_key).masked(),
            base_url: Field::new("Base URL", "e.g. https://api.openai.com/v1  ·  http://localhost:11434/v1", &c.base_url),
            openai_key: Field::new("API key", "blank for local models", &c.openai_api_key).masked(),
            ollama_ctx: Field::new(crate::ai::ollama::text("settings_label"), crate::ai::ollama::text("settings_placeholder"),
                                   &if c.ollama_num_ctx > 0 { c.ollama_num_ctx.to_string() } else { String::new() }),
            games: Field::new("Saves folder", "games folder", &c.games_dir),
            alias: Field::new("Player alias  (credited in world pack chapters; a nickname, never your real name)", "e.g. Wren's player", &c.player_alias),
            json_model: Field::new(crate::memory::memory::app_text("json_model_label"), crate::memory::memory::app_text("json_model_hint"), &c.json_model),
            preset: OPENAI_PRESETS.iter().position(|(_, u)| *u == c.base_url),
            pixels: crate::art::sixel::PREFS.iter().position(|(k, _)| *k == c.pixels).unwrap_or(0),
            mouse_i: pointer::mouse_setting(&c.mouse, &c.mouse_sprite),
            turn_i: turn_choices().iter().position(|(v, _)| *v == c.turn_mode()).unwrap_or(0),
            crew_i: crew_choices().iter().position(|(v, _)| *v == crate::social::crew::size(&c.crew)).unwrap_or(0),
            len_i: length_choices().iter().position(|(v, _)| *v == crate::social::crew::scene_length(&c.scene_length)).unwrap_or(0),
            detail_i: crate::art::pixelup::choice(&c.pixel_detail),
            ffx_on: c.feedback_fx_on(),
            profile_i: crate::core::hw::CHOICES.iter().position(|(v, _)| *v == crate::core::hw::choice(&c)).unwrap_or(0),
            profile_label: crate::core::hw::settings_line(),
            hits: Default::default(),
            cfg: c,
            focus: 0,
            message: String::new(),
            detected: Vec::new(),
            pick: 0,
            detecting: None,
            mp_rows: Vec::new(),
            mp_i: 0,
            mp_rx: None,
            mp_head: String::new(),
        }.with_rating("standard")
    }
    /// The open campaign's content rating decides the Local models list (uncensored entries: mature-18 only).
    pub fn with_rating(mut self, rating: &str) -> Self {
        self.mp_rows = crate::ai::ollamactl::rows(rating, &crate::ai::ollamactl::hw_json());
        self.mp_i = self.mp_rows.iter().position(|r| r["default"] == true && r["quant"].is_string()).unwrap_or(0);
        self.mp_say("");
        self
    }
    fn mp_say(&mut self, extra: &str) {
        let r = self.mp_rows.get(self.mp_i);
        let j = |k: &str| r.and_then(|r| r[k].as_array()).map(|a| a.iter().filter_map(|x| x.as_str()).collect::<Vec<_>>().join(" · ")).unwrap_or_default();
        self.mp_head = if extra.is_empty() { format!("Local models  + {}  - {}", j("pros"), j("cons")) } else { format!("Local models  {extra}") };
    }
    fn mp_get(&mut self) {
        let Some(r) = self.mp_rows.get(self.mp_i).filter(|r| r["quant"].is_string() && self.mp_rx.is_none()) else { return };
        let (id, q) = (r["id"].as_str().unwrap_or("").to_string(), r["quant"].as_str().unwrap_or("").to_string());
        let (tx, rx) = mpsc::channel();
        self.mp_rx = Some(rx);
        self.mp_say("⬇ starting…");
        std::thread::spawn(move || {
            let t2 = tx.clone();
            let r = crate::ai::ollamactl::get_model(&id, &q, crate::ai::ollamactl::DEFAULT_ROOT,
                &mut |d, t| { let _ = tx.send(MpMsg::Progress(d, t)); }, &mut |l| { let _ = t2.send(MpMsg::Log(l)); });
            let _ = t2.send(MpMsg::Done(r));
        });
    }
    fn mp_tick(&mut self) {
        let Some(rx) = &self.mp_rx else { return };
        let mut last = None;
        while let Ok(m) = rx.try_recv() { last = Some(m); if matches!(last, Some(MpMsg::Done(_))) { break; } }
        match last {
            Some(MpMsg::Progress(d, t)) if t > 0 => {
                let n = (d * 20 / t) as usize;
                self.mp_say(&format!("⬇ [{}{}] {}%  {:.2}/{:.2} GB", "█".repeat(n), "░".repeat(20 - n.min(20)), d * 100 / t, d as f64 / 1e9, t as f64 / 1e9));
            }
            Some(MpMsg::Log(l)) => self.mp_say(&format!("⬇ {l}")),
            Some(MpMsg::Done(Ok(name))) => {
                self.mp_rx = None;
                self.model = Field::new("Model", "model id", &name);
                if self.base_url.v().trim().is_empty() {
                    self.base_url = Field::new("Base URL", "e.g. https://api.openai.com/v1  ·  http://localhost:11434/v1", crate::ai::ollamactl::LOCAL_URL);
                }
                self.mp_say(&format!("ready: {name} (ctrl+s saves)"));
            }
            Some(MpMsg::Done(Err(e))) => { self.mp_rx = None; self.mp_say(&format!("download failed: {}", e.chars().take(160).collect::<String>())); }
            _ => {}
        }
    }
    /// visible field slots for the current provider: 0 = provider radio, then fields
    fn slots(&self) -> Vec<u8> {
        let mut v = vec![0u8, 1];
        match PROVIDERS[self.provider].0 {
            "anthropic" => v.push(2),
            "bedrock" => v.extend([3, 4, 5, 9]),
            _ => v.extend([10, 6, 7, 14, 31]),
        }
        v.extend([8, 11, 17, 12, 13, 15, 16, 20, 19, 18]);
        v.push(30); // low-end-phase-CDE.md §C: local profile
        v
    }
    fn field(&mut self, slot: u8) -> &mut Field {
        match slot {
            1 => &mut self.model, 2 => &mut self.api_key, 3 => &mut self.region, 4 => &mut self.aws_key,
            5 => &mut self.aws_secret, 6 => &mut self.base_url, 7 => &mut self.openai_key, 14 => &mut self.ollama_ctx,
            19 => &mut self.alias, 20 => &mut self.json_model,
            _ => &mut self.games,
        }
    }
    fn field_ref(&self, slot: u8) -> &Field {
        match slot {
            1 => &self.model, 2 => &self.api_key, 3 => &self.region, 4 => &self.aws_key,
            5 => &self.aws_secret, 6 => &self.base_url, 7 => &self.openai_key, 14 => &self.ollama_ctx, 19 => &self.alias, 20 => &self.json_model, _ => &self.games,
        }
    }
    fn save(&mut self) -> Outcome<Config> {
        let mut c = self.cfg.clone();
        c.provider = PROVIDERS[self.provider].0.into();
        c.model = self.model.v();
        if c.model.is_empty() && c.provider == "anthropic" { c.model = DEFAULT_MODEL.into(); }
        if c.model.is_empty() && c.provider == "bedrock" { c.model = DEFAULT_BEDROCK_MODEL.into(); }
        c.anthropic_api_key = self.api_key.v();
        c.aws_region = self.region.v();
        c.aws_access_key_id = self.aws_key.v();
        c.aws_secret_access_key = self.aws_secret.v();
        c.base_url = self.base_url.v();
        c.openai_api_key = self.openai_key.v();
        c.ollama_num_ctx = self.ollama_ctx.v().trim().parse().unwrap_or(0);
        let g = self.games.v();
        if !g.is_empty() { c.games_dir = g; }
        c.pixels = crate::art::sixel::PREFS[self.pixels].0.into();
        let (mouse, sprite) = pointer::mouse_values(self.mouse_i);
        (c.mouse, c.mouse_sprite) = (mouse.into(), sprite.into());
        c.turn_mode = turn_choices()[self.turn_i].0.into();
        c.crew = crew_choices().get(self.crew_i).map_or("", |c| c.0).into();
        c.scene_length = length_choices().get(self.len_i).map_or("", |c| c.0).into();
        c.pixel_detail = crate::art::pixelup::CHOICES[self.detail_i].1.into();
        c.feedback_fx = (if self.ffx_on { "on" } else { "off" }).into();
        crate::core::hw::set_choice(&mut c, crate::core::hw::CHOICES[self.profile_i].0);
        c.player_alias = self.alias.v().trim().chars().take(40).collect();
        c.json_model = self.json_model.v().trim().to_string();
        if !c.is_ready() {
            self.message = "Fill in the credentials (and model) for the chosen storyteller.".into();
            return Outcome::Continue;
        }
        if let Err(e) = c.save() {
            self.message = format!("Could not save: {e}");
            return Outcome::Continue;
        }
        crate::art::sixel::setup(&c.pixels);
        crate::art::pixelup::setup(&c.pixel_detail);
        pointer::setup(&c.mouse, &c.mouse_sprite);
        let _ = pointer::capture(true); // mouse reports on / off from now on
        Outcome::Done(c)
    }
    /// Call every frame: picks up a finished background "Detect models" query.
    pub fn tick(&mut self) {
        self.mp_tick();
        let Some(rx) = &self.detecting else { return };
        match rx.try_recv() {
            Ok(Ok(ids)) if ids.is_empty() => { self.detecting = None; self.message = "No Claude/Qwen profiles found in this region.".into(); }
            Ok(Ok(ids)) => {
                self.detecting = None;
                self.pick = ids.iter().position(|m| *m == self.model.value).unwrap_or(0);
                self.model = Field::new("Model", "model id", &ids[self.pick]);
                self.message = format!("Found {} model(s) — ←→ to pick one.", ids.len());
                self.detected = ids;
            }
            Ok(Err(e)) => { self.detecting = None; self.message = format!("Bedrock lookup failed: {}", e.chars().take(120).collect::<String>()); }
            Err(mpsc::TryRecvError::Disconnected) => self.detecting = None,
            Err(mpsc::TryRecvError::Empty) => {}
        }
    }
    fn detect(&mut self) {
        let (region, key, secret) = (self.region.v(), self.aws_key.v(), self.aws_secret.v());
        if key.is_empty() || secret.is_empty() {
            self.message = "Enter the AWS keys first.".into();
            return;
        }
        let (tx, rx) = mpsc::channel();
        std::thread::spawn(move || { let _ = tx.send(crate::core::bedrock::list_models(&region, &key, &secret)); });
        self.detecting = Some(rx);
        self.message.clear();
    }
    fn cycle(&mut self, slot: u8, step: isize) {
        let wrap = |i: usize, n: usize| ((i as isize + step).rem_euclid(n as isize)) as usize;
        if slot == 9 && !self.detected.is_empty() {
            self.pick = wrap(self.pick, self.detected.len());
            self.model = Field::new("Model", "model id", &self.detected[self.pick]);
        } else if slot == 10 {
            let i = self.preset.map_or(if step > 0 { OPENAI_PRESETS.len() - 1 } else { 0 }, |i| i);
            let i = wrap(i, OPENAI_PRESETS.len());
            self.preset = Some(i);
            self.base_url = Field::new("Base URL", "e.g. https://api.openai.com/v1  ·  http://localhost:11434/v1", OPENAI_PRESETS[i].1);
        } else if slot == 11 {
            self.pixels = wrap(self.pixels, crate::art::sixel::PREFS.len());
        } else if slot == 12 {
            self.mouse_i = wrap(self.mouse_i, pointer::MOUSE_CHOICES.len());
        } else if slot == 13 {
            self.turn_i = wrap(self.turn_i, turn_choices().len());
        } else if slot == 15 {
            self.crew_i = wrap(self.crew_i, crew_choices().len().max(1));
        } else if slot == 17 {
            self.detail_i = wrap(self.detail_i, crate::art::pixelup::CHOICES.len());
        } else if slot == 16 {
            self.len_i = wrap(self.len_i, length_choices().len().max(1));
        } else if slot == 30 {
            self.profile_i = wrap(self.profile_i, crate::core::hw::CHOICES.len());
        } else if slot == 31 && !self.mp_rows.is_empty() {
            self.mp_i = wrap(self.mp_i, self.mp_rows.len());
            self.mp_say("");
        } else if slot == 18 {
            self.ffx_on = !self.ffx_on;
        }
    }

    /// Mouse: a click focuses a row (a storyteller option picks it; on a ◂ value ▸ row the ◂ end steps back,
    /// the rest steps on), `ctrl+s save` / `esc cancel` in the border act; the wheel walks the rows.
    /// Some(key) = feed it to key().
    pub fn mouse(&mut self, m: &MouseEvent) -> Option<KeyEvent> {
        match pointer::act(m)? {
            Act::Wheel(_, _, d) => self.focus = (self.focus as i32 + d).clamp(0, self.slots().len() as i32 - 1) as usize,
            Act::Click(x, y) => {
                let (r, hit) = hit_at(&self.hits, x, y)?;
                self.message.clear();
                match hit {
                    StHit::Key(k) => return Some(k),
                    StHit::Slot(i) => self.focus = i,
                    StHit::Provider(i, j) => (self.focus, self.provider) = (i, j),
                    StHit::Cycle(i) => {
                        self.focus = i;
                        let detect = self.slots()[i] == 9 && self.detected.is_empty();
                        return Some(pointer::key(if detect { KeyCode::Enter } else if x < r.x + 4 { KeyCode::Left } else { KeyCode::Right }));
                    }
                }
            }
        }
        None
    }

    pub fn key(&mut self, k: KeyEvent) -> Outcome<Config> {
        self.message.clear();
        let slots = self.slots();
        let n = slots.len();
        if k.code == KeyCode::Esc { return Outcome::Cancel; }
        if k.modifiers.contains(KeyModifiers::CONTROL) && k.code == KeyCode::Char('s') { return self.save(); }
        match k.code {
            KeyCode::Up | KeyCode::BackTab => self.focus = (self.focus + n - 1) % n,
            KeyCode::Down | KeyCode::Tab => self.focus = (self.focus + 1) % n,
            KeyCode::Enter if slots[self.focus] == 9 => self.detect(),
            KeyCode::Enter if slots[self.focus] == 31 => self.mp_get(),
            KeyCode::Enter => { if self.focus + 1 < n { self.focus += 1 } else { return self.save() } }
            KeyCode::Left if cycles(slots[self.focus]) => self.cycle(slots[self.focus], -1),
            KeyCode::Right | KeyCode::Char(' ') if cycles(slots[self.focus]) => self.cycle(slots[self.focus], 1),
            _ if cycles(slots[self.focus]) => {}
            _ if slots[self.focus] == 0 => match k.code {
                KeyCode::Left => self.provider = (self.provider + PROVIDERS.len() - 1) % PROVIDERS.len(),
                KeyCode::Right | KeyCode::Char(' ') => self.provider = (self.provider + 1) % PROVIDERS.len(),
                _ => {}
            },
            _ => { let s = slots[self.focus]; self.field(s).key(&k); }
        }
        Outcome::Continue
    }

    pub fn draw(&self, f: &mut Frame, area: Rect, t: &Theme) {
        let w = 78.min(area.width.saturating_sub(2));
        let h = area.height.saturating_sub(2).min(30);
        let r = Rect { x: area.x + (area.width - w) / 2, y: area.y + (area.height - h) / 2, width: w, height: h };
        put(f, Clear, r);
        let win = t.hint(t.window("⚙ SETTINGS", true), SETTINGS_HINT);
        let inner = win.inner(r);
        put(f, win, r);
        t.bevel(f.buffer_mut(), r, true);
        // the hint ends 1 cell before the corner, one blank after it: `ctrl+s save` (11) · `esc cancel` (10)
        let mut hits = vec![];
        if r.width as usize >= SETTINGS_HINT.chars().count() + 4 {
            let end = r.right().saturating_sub(2);
            let row = |x: u16, w: u16| Rect::new(x, r.bottom().saturating_sub(1), w, 1);
            hits.push((row(end - 10, 10), StHit::Key(pointer::key(KeyCode::Esc))));
            hits.push((row(end - 24, 11), StHit::Key(pointer::ctrl('s'))));
        }
        let slots = self.slots();
        // each slot: provider = 5 rows (label + 3 options + gap), field = 3 rows; scroll so focus stays visible
        let height = |s: u8| if s == 0 { 5u16 } else { 3 };
        let mut ys = Vec::new();
        let mut y = 0u16;
        for &s in &slots { ys.push(y); y += height(s); }
        let foc_bottom = ys[self.focus] + height(slots[self.focus]);
        let avail = inner.height.saturating_sub(2);
        let off = foc_bottom.saturating_sub(avail);
        for (i, &s) in slots.iter().enumerate() {
            if ys[i] < off { continue; }
            let yy = inner.y + ys[i] - off;
            if yy + height(s) > inner.y + avail + 1 { break; }
            let on = i == self.focus;
            hits.push((Rect { y: yy, height: height(s) - 1, ..inner }, if cycles(s) { StHit::Cycle(i) } else { StHit::Slot(i) }));
            if s == 0 {
                put(f, Paragraph::new(Line::styled("Storyteller", if on { t.label() } else { t.muted() })), Rect { y: yy, height: 1, ..inner });
                for (j, (_, label)) in PROVIDERS.iter().enumerate() {
                    hits.push((Rect { y: yy + 1 + j as u16, height: 1, ..inner }, StHit::Provider(i, j)));
                    let active = j == self.provider;
                    let st = if active && on { t.selected() } else if active { Style::default().fg(t.accent).add_modifier(Modifier::BOLD) } else { Style::default().fg(t.text) };
                    put(f, Paragraph::new(Line::from(vec![Span::raw("  "), Span::styled(format!(" {} {label} ", if active { "●" } else { "○" }), st)])),
                        Rect { y: yy + 1 + j as u16, height: 1, ..inner });
                }
            } else if cycles(s) {
                let lbl = match s { 9 => "Bedrock models", 10 => "Preset provider", 11 => "Pixel art", 12 => "Mouse", 17 => "Pixel detail",
                                    18 => "Feedback FX  (item get, rank up, quest done, standing, party join)",
                                    30 => self.profile_label.as_str(),
                                    31 => self.mp_head.as_str(),
                                    15 => crate::memory::memory::app_text("crew_label"), 16 => crate::memory::memory::app_text("scene_length_label"), _ => crate::memory::memory::app_text("settings_label") };
                put(f, Paragraph::new(Line::styled(lbl, if on { t.label() } else { t.muted() })), Rect { y: yy, height: 1, ..inner });
                let val = if s == 31 {
                    self.mp_rows.get(self.mp_i).map_or("no models".into(), |r| format!("◂ {} ▸", crate::ai::ollamactl::label(r)))
                } else if s == 30 {
                    format!("◂ {} ▸", crate::core::hw::CHOICES[self.profile_i].1)
                } else if s == 18 {
                    format!("◂ {} ▸", if self.ffx_on { "On" } else { "Off" })
                } else if s == 17 {
                    format!("◂ {} ▸", crate::art::pixelup::CHOICES[self.detail_i].0)
                } else if s == 16 {
                    format!("◂ {} ▸", length_choices().get(self.len_i).map_or("", |c| c.1))
                } else if s == 15 {
                    format!("◂ {} ▸", crew_choices().get(self.crew_i).map_or("", |c| c.1))
                } else if s == 13 {
                    format!("◂ {} ▸", turn_choices()[self.turn_i].1)
                } else if s == 12 {
                    format!("◂ {} ▸", pointer::MOUSE_CHOICES[self.mouse_i].1)
                } else if s == 11 {
                    format!("◂ {} ▸", crate::art::sixel::PREFS[self.pixels].1)
                } else if s == 10 {
                    match self.preset { Some(i) => format!("◂ {} ▸", OPENAI_PRESETS[i].0), None => "◂ custom ▸".into() }
                } else if self.detecting.is_some() {
                    "↻ querying Bedrock…".into()
                } else if self.detected.is_empty() {
                    "↻ press Enter to detect the models in this region".into()
                } else {
                    format!("◂ {} ▸  ({}/{})", self.detected[self.pick], self.pick + 1, self.detected.len())
                };
                let detected = format!("   {}", crate::art::sixel::describe());
                let hint = match (s, on) {
                    (11, true) => detected.as_str(),
                    (10, true) => "   ←→ fills the base URL",
                    (31, true) => "   ←→ pick · enter: download + use",
                    (9, true) if !self.detected.is_empty() => "   ←→ pick · enter: re-detect",
                    _ => "",
                };
                let st = if on { Style::default().fg(t.accent).add_modifier(Modifier::BOLD) } else { Style::default().fg(t.text) };
                put(f, Paragraph::new(Line::from(vec![Span::styled(if on { "▸ " } else { "  " }, Style::default().fg(t.accent)), Span::styled(val, st), Span::styled(hint, t.muted())]))
                    .style(Style::default().bg(t.panel_hi)), Rect { y: yy + 1, height: 1, ..inner });
            } else {
                self.field_ref(s).draw(f, Rect { y: yy, height: 2, ..inner }, t, on);
            }
        }
        if !self.message.is_empty() {
            put(f, Paragraph::new(Line::styled(self.message.clone(), Style::default().fg(t.bad))), Rect { y: inner.bottom().saturating_sub(1), height: 1, ..inner });
        }
        *self.hits.borrow_mut() = hits;
    }
}

// ---------------------------------------------------------------- Credits (lpc-art.md licence duty 1)
const LOREBOUND_CREDITS: [&str; 4] = ["BOOKRPG", "", "Design, code and the Game-Master rules: the BookRPG team.",
    "Pixel effects: pixelfx (MIT). Fonts and other components: see THIRD_PARTY_NOTICES.txt."];

/// lpc-everywhere.md: the tile packs of assets/lpc/places (full text + links: places/CREDITS.txt). Twin of python PLACE_CREDITS.
const PLACE_CREDITS: [&str; 6] = [
    "  Liberated Pixel Cup (LPC) Base Assets: Lanea Zimmerman (Sharm), Stephen Challener (Redshrike),",
    "    Daniel Armstrong (HughSpectrum), Charles Sanchez (CharlesGabriel), Manuel Riecke (MrBeast)",
    "    licence: CC-BY-SA 3.0, GPL 3.0 - opengameart.org/content/liberated-pixel-cup-lpc-base-assets-sprites-map-tiles",
    "  [LPC] Dungeon Elements: Sharm (artist), William.Thompsonj (contributor)",
    "    licence: CC-BY 3.0/4.0, OGA-BY 3.0, GPL 2.0/3.0 - opengameart.org/content/lpc-dungeon-elements",
    "  The place pictures are BookRPG tile compositions (modified works): CC-BY-SA 3.0 / GPL 3.0.",
];

/// Every licence the LPC art uses + its text (CC-BY / CC-BY-SA require the link). Twin of python LICENSE_LINKS.
const LICENSE_LINKS: [&str; 8] = [
    "Licence texts:",
    "  CC0 1.0       creativecommons.org/publicdomain/zero/1.0/",
    "  CC-BY 3.0     creativecommons.org/licenses/by/3.0/       CC-BY 4.0     creativecommons.org/licenses/by/4.0/",
    "  CC-BY-SA 3.0  creativecommons.org/licenses/by-sa/3.0/    CC-BY-SA 4.0  creativecommons.org/licenses/by-sa/4.0/",
    "  OGA-BY 3.0    static.opengameart.org/OGA-BY-3.0.txt",
    "  OGA-BY 4.0    opengameart.org/sites/default/files/archive/oga-by-40.txt",
    "  OGA-SA 3.0    no published text; those files are also CC-BY-SA 3.0 + GPL, which we follow",
    "  GPL 2.0       gnu.org/licenses/old-licenses/gpl-2.0.html  GPL 3.0       gnu.org/licenses/gpl-3.0.html",
];

/// The Credits text: BookRPG, then every LPC artist + licence of the parts the band's characters wear, then where
/// the full lists are. Twin of python screens.credits_lines (same lines).
pub fn credits_lines(specs: &[serde_json::Value]) -> Vec<String> {
    let mut out: Vec<String> = LOREBOUND_CREDITS.iter().map(|s| s.to_string()).collect();
    out.extend(["", "ART: LIBERATED PIXEL CUP CONTRIBUTORS", "Character art from the Universal LPC Spritesheet Character Generator project.", ""].map(String::from));
    let rows = if specs.is_empty() { vec![] } else { crate::art::lpc_words::credit_lines(specs) };
    if rows.is_empty() {
        out.push("(No LPC character on the stage right now; the full list is in the files below.)".into());
    } else {
        out.push("The characters on this world's stage use:".into());
        for (authors, lic, f) in rows { out.extend([format!("  {f}"), format!("    by {authors}"), format!("    licence: {lic}")]); }
    }
    out.extend(["", "Places (LPC tile maps on the title and the stage, assets/lpc/places):"].map(String::from));
    out.extend(PLACE_CREDITS.map(String::from));
    out.push(String::new());
    out.extend(LICENSE_LINKS.map(String::from));
    out.extend(["", "Every LPC part, its authors, licences and links: assets/lpc/CREDITS.csv", "Licences of the LPC art: assets/lpc/LICENSE-ART.txt",
                "All third-party components: THIRD_PARTY_NOTICES.txt"].map(String::from));
    out
}

/// Scrollable credits (title: `c`; in game: F1 or /credits).
pub struct Credits {
    lines: Vec<String>,
    top: usize,
}

impl Credits {
    pub fn new(specs: &[serde_json::Value]) -> Self {
        let mut lines = credits_lines(specs);
        lines.extend(["".into(), "".into(), "(Esc to close)".into()]);
        Credits { lines, top: 0 }
    }
    /// true = close.
    pub fn key(&mut self, k: KeyEvent) -> bool {
        match k.code {
            KeyCode::Esc | KeyCode::Enter | KeyCode::F(1) | KeyCode::Char('q') | KeyCode::Char('c') => return true,
            KeyCode::Up => self.top = self.top.saturating_sub(1),
            KeyCode::Down => self.top = (self.top + 1).min(self.lines.len().saturating_sub(1)),
            KeyCode::PageUp => self.top = self.top.saturating_sub(10),
            KeyCode::PageDown => self.top = (self.top + 10).min(self.lines.len().saturating_sub(1)),
            KeyCode::Home => self.top = 0,
            _ => {}
        }
        false
    }
    pub fn draw(&self, f: &mut Frame, area: Rect, t: &Theme) {
        let (w, h) = (area.width * 9 / 10, area.height * 9 / 10);
        let r = Rect { x: area.x + (area.width - w) / 2, y: area.y + (area.height - h) / 2, width: w, height: h };
        put(f, Clear, r);
        let win = t.window("CREDITS", true);
        let inner = win.inner(r);
        put(f, win, r);
        t.bevel(f.buffer_mut(), r, true);
        let text: Vec<Line> = self.lines.iter().skip(self.top).map(|l| Line::styled(l.clone(), Style::default().fg(t.text))).collect();
        put(f, Paragraph::new(text).style(Style::default().bg(t.panel)), inner);
    }
}

/// lineage-integration.md: a pack with a lineage -> its timeline (head-line runs bold, branches dim, what-ifs italic
/// under their run) + the start dates (lineage::start_choices). enter = that date; esc = after the last run.
/// Twin: python screens.YearScreen.
pub struct YearScreen {
    pub root: std::path::PathBuf,
    tl: Vec<serde_json::Value>,
    choices: Vec<serde_json::Value>,
    sel: usize,
}

impl YearScreen {
    /// None = no lineage (start as before).
    pub fn open(root: std::path::PathBuf, alias: &str) -> Option<Self> {
        let tl = crate::world::lineage::timeline(&root);
        let choices = crate::world::lineage::start_choices(&tl, alias);
        (!choices.is_empty()).then(|| YearScreen { root, tl, sel: choices.len() - 1, choices })
    }
    /// Some(date) = picked (esc = after the last run).
    pub fn key(&mut self, k: KeyEvent) -> Option<i64> {
        let n = self.choices.len();
        match k.code {
            KeyCode::Up => self.sel = (self.sel + n - 1) % n,
            KeyCode::Down | KeyCode::Tab => self.sel = (self.sel + 1) % n,
            KeyCode::Enter => return self.choices[self.sel]["date"].as_i64(),
            KeyCode::Esc => return self.choices[n - 1]["date"].as_i64(),
            _ => {}
        }
        None
    }
    pub fn draw(&self, f: &mut Frame, area: Rect, t: &Theme) {
        let (w, h) = (area.width * 9 / 10, area.height * 9 / 10);
        let r = Rect { x: area.x + (area.width - w) / 2, y: area.y + (area.height - h) / 2, width: w, height: h };
        put(f, Clear, r);
        let win = t.window(crate::world::lineage::text("pick_title"), true);
        let inner = win.inner(r);
        put(f, win, r);
        t.bevel(f.buffer_mut(), r, true);
        let base = Style::default().fg(t.text);
        let mut lines: Vec<Line> = vec![];
        for x in &self.tl {
            let s = |k: &str| x[k].as_str().unwrap_or("").to_string();
            let or_n = |k: &str| { let v = s(&format!("{k}_text")); if v.is_empty() { x[k].to_string() } else { v } };
            let on = x["line"] == true;
            let mark = crate::world::lineage::text(if on { "line_mark" } else { "branch_mark" });
            let alias = if s("alias").is_empty() { "-".into() } else { s("alias") };
            lines.push(Line::styled(format!("{mark} {} ({alias}) · {} -> {} · {}", s("hero"), or_n("start"), or_n("end"), s("fate")),
                                    if on { base.add_modifier(Modifier::BOLD) } else { base.add_modifier(Modifier::DIM) }));
            for wi in x["whatif"].as_array().into_iter().flatten() {
                let d = |k: &str| { let v = wi[k].as_str().unwrap_or(""); if v.is_empty() { "-".to_string() } else { v.to_string() } };
                lines.push(Line::styled(format!("    what if: {} — {} -> {}", d("hero"), d("was"), d("now")), base.add_modifier(Modifier::ITALIC)));
            }
        }
        // the timeline takes at most 60% of the window, the choices the rest
        let keep = (inner.height as usize * 6 / 10).max(1);
        lines.truncate(keep);
        lines.push(Line::raw(""));
        for (i, c) in self.choices.iter().enumerate() {
            let st = if i == self.sel { t.selected() } else { base };
            lines.push(Line::styled(format!("{} {}", if i == self.sel { "▸" } else { " " }, c["label"].as_str().unwrap_or("")), st));
        }
        put(f, Paragraph::new(lines).style(Style::default().bg(t.panel)), inner);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crossterm::event::KeyEventKind;
    fn key(c: KeyCode) -> KeyEvent { KeyEvent::new_with_kind(c, KeyModifiers::NONE, KeyEventKind::Press) }

    #[test]
    fn settings_turn_engine_select() {
        let mut st = Settings::new(&Config::default());
        assert_eq!(turn_choices()[st.turn_i].0, "app", "app-driven by default");
        st.focus = st.slots().iter().position(|&s| s == 13).unwrap();
        st.key(key(KeyCode::Right));
        assert_eq!(turn_choices()[st.turn_i], ("tools", "Classic tools (strong tool-callers)"));
        let st = Settings::new(&Config { turn_mode: "tools".into(), ..Config::default() });
        assert_eq!(turn_choices()[st.turn_i].0, "tools");
    }

    #[test]
    fn settings_preset_fills_base_url_and_detect_needs_keys() {
        let mut c = Config::default();
        c.provider = "openai".into();
        let mut st = Settings::new(&c);
        st.key(key(KeyCode::Down)); st.key(key(KeyCode::Down)); // provider -> model -> preset
        assert_eq!(st.slots()[st.focus], 10);
        st.key(key(KeyCode::Right));
        assert_eq!(st.base_url.value, OPENAI_PRESETS[0].1);
        st.key(key(KeyCode::Left));
        assert_eq!(st.base_url.value, OPENAI_PRESETS[OPENAI_PRESETS.len() - 1].1);
        c.provider = "bedrock".into();
        c.aws_access_key_id.clear();
        let mut st = Settings::new(&c);
        st.focus = st.slots().iter().position(|&s| s == 9).unwrap();
        st.key(key(KeyCode::Enter));
        assert!(st.detecting.is_none() && st.message.contains("AWS keys"));
        // a finished detection fills the model and lets ←→ pick
        let (tx, rx) = mpsc::channel();
        tx.send(Ok(vec!["us.anthropic.a".to_string(), "us.anthropic.b".to_string()])).unwrap();
        st.detecting = Some(rx);
        st.tick();
        assert_eq!(st.model.value, "us.anthropic.a");
        st.key(key(KeyCode::Right));
        assert_eq!(st.model.value, "us.anthropic.b");
    }

    fn fake_suggest(_: &Config, field: &str, genre: &str, rating: &str, filled: &[(&str, String)], previous: &str) -> Result<String, String> {
        if field == "pitch" { return Err("boom".into()); }
        let n = filled.iter().filter(|(_, v)| !v.is_empty()).count();
        Ok(format!("{field}|{genre}|{rating}|{n}|{previous}"))
    }

    fn dice_forge() -> NewGame {
        let load = |id: &str| (Scene::from_json(crate::ui::title::scene_json(id)).ok().unwrap(), crate::ui::title::load_background(id));
        let games = std::env::temp_dir().join("rpg-dice-no-games");
        let mut ng = NewGame::new(vec!["crime".into(), "horror".into(), "wuxia".into()], "wuxia", load, &games.to_string_lossy());
        ng.suggest = fake_suggest;
        let mut cfg = Config::default();
        (cfg.anthropic_api_key, cfg.model) = ("k".into(), "m".into());
        ng.cfg = Some(cfg);
        ng
    }

    #[test]
    fn new_game_genre_list() { // test-issues round 1: every lens + pantheon, browsable; picking = typing its name
        let v: serde_json::Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/genre_groups.json")).unwrap();
        let lens: Vec<String> = v["groups"].as_array().unwrap().iter().flat_map(|g| g["lenses"].as_array().unwrap().iter().map(|e| e["lens"].as_str().unwrap().to_string())).collect();
        let all = &genre_entries().1;
        assert_eq!((all.len(), lens.len()), (77 + 12, 77 + 12));
        for (e, l) in all.iter().zip(&lens) { assert_eq!(crate::art::lpc_words::lens_of(&e.text).as_deref(), Some(l.as_str()), "{}", e.text); }
        let mut ng = dice_forge();
        ng.key(pointer::key(KeyCode::Right)); // crime -> horror
        while !ng.own_sel() { ng.key(pointer::key(KeyCode::Right)); }
        ng.key(pointer::key(KeyCode::Tab));
        assert_eq!(ng.own.v(), all[0].text);
        ng.key(pointer::key(KeyCode::Tab));
        assert_eq!((ng.own.v(), ng.genre()), (all[1].text.clone(), all[1].text.clone()));
        ng.pick_genre(all.iter().position(|e| e.world == "crime").unwrap());
        assert_eq!(ng.worlds[ng.world], "crime", "the art follows the genre's nearest world");
        assert!(ng.result().world.is_none(), "an Own genre campaign: the game picks its world from CAMPAIGN.md");
        let l = crate::ui::hud::BandLatch::default(); // the forge layout: hysteresis + settle
        assert!(!l.get(100) && !l.get(98) && !l.get(96), "a new width waits BAND_SETTLE");
        std::thread::sleep(crate::ui::hud::BAND_SETTLE);
        assert!(l.get(96) && l.get(101));
    }

    fn settle(ng: &mut NewGame) {
        for _ in 0..200 {
            ng.tick(0, 0);
            if ng.busy.is_empty() { return; }
            std::thread::sleep(std::time::Duration::from_millis(5));
        }
        panic!("dice never came back");
    }

    #[test]
    fn new_game_difficulty_dial() {
        let mut ng = dice_forge();
        assert_eq!(ng.result().difficulty, "fair", "default Fair");
        ng.step = 1;
        ng.key(pointer::key(KeyCode::Down));
        ng.key(pointer::key(KeyCode::Down)); // camp -> rating -> difficulty
        assert_eq!(ng.focus, 2);
        let rating = ng.rating;
        ng.key(pointer::key(KeyCode::Right));
        ng.key(pointer::ctrl('r')); // no dice on the dial, and never the rating's
        assert_eq!((ng.result().difficulty.as_str(), ng.rating), ("brutal", rating));
        ng.key(pointer::key(KeyCode::Down));
        assert_eq!(ng.focus, 3, "the pitch comes after the dial");
        assert!(ng.summary_rows().iter().any(|(k, v)| *k == "Difficulty" && v == "Brutal"));
    }

    #[test]
    fn new_game_educational_lock() {
        // educational-genre.md: the Educational tile (after the worlds) locks Mature 18+ off; kids mode picks All ages
        let mut ng = dice_forge();
        ng.rating = 2; // Mature 18+ picked on a world
        ng.key(pointer::key(KeyCode::Right)); // wuxia (last world) -> Educational
        assert!(ng.edu_sel() && ng.rating == 1, "mature-18 -> standard");
        let r = ng.result();
        assert_eq!((r.genre.as_str(), r.rating.as_str(), r.world.as_deref()), ("Educational (puzzle-story)", "standard", Some("wuxia")));
        ng.step = 1;
        ng.focus = 1;
        ng.key(pointer::key(KeyCode::Right));
        ng.key(pointer::key(KeyCode::Char(' ')));
        ng.key(pointer::ctrl('r'));
        assert!(ng.rating < 2, "no key / dice reaches Mature 18+");
        ng.step = 0;
        ng.key(pointer::key(KeyCode::Tab)); // -> kids
        let r = ng.result();
        assert_eq!((r.genre.as_str(), r.rating.as_str()), ("Educational (kids)", "all-ages"));
        let b = brief_text(&r);
        assert!(b.contains("genre_lens: educational") && b.contains("`educational_mode: kids`") && b.contains("never mature-18."), "{b}");
        assert_eq!(edu_line("classroom").matches("LEARNING.md").count(), 1);
        ng.key(pointer::key(KeyCode::Right)); // -> own world: the lock lifts
        assert!(ng.own_sel() && ng.ratings_open() == RATINGS.len() && !brief_text(&ng.result()).contains("genre_lens"));
    }

    #[test]
    fn new_game_class_pick() {
        // class-bestiary-catalogues.md (twin of python screens _class_check): the optional Class pick on the Hero step,
        // reskinned for the genre; "your own" = none; it rides in the brief + the Begin card. 80x24 safe.
        let mut ng = dice_forge(); // starts on the Wuxia tile
        assert_eq!(ng.result().hero.last().unwrap(), &("class", String::new()), "default: your own / none");
        ng.step = 2;
        for _ in 0..6 { ng.key(pointer::key(KeyCode::Down)); }
        assert_eq!(ng.focus, 6);
        ng.key(pointer::ctrl('r')); // no dice on the class pick
        assert!(!ng.is_busy(9));
        for _ in 0..13 { ng.key(pointer::key(KeyCode::Right)); } // 13th archetype = mystic
        assert_eq!(ng.class_id, "mystic");
        let r = ng.result();
        assert_eq!(r.hero.last().unwrap().1, "Cultivator — Meditation, Inner Sight, Spirit Breath");
        assert!(brief_text(&r).contains("- class: Cultivator — Meditation"), "the pick rides in the brief");
        assert!(ng.summary_rows().iter().any(|(k, v)| *k == "Class" && v.starts_with("Cultivator")));
        ng.select(0); // the Crime tile: the same archetype reads native there
        assert!(ng.result().hero.last().unwrap().1.starts_with("Fortune-Teller"));
        ng.key(pointer::key(KeyCode::Left));
        ng.key(pointer::key(KeyCode::Right));
        assert_eq!(ng.class_id, "mystic", "←→ walk the list");
        for _ in 0..13 { ng.key(pointer::key(KeyCode::Left)); }
        assert_eq!(ng.class_id, "", "back to your own");
        ng.key(pointer::key(KeyCode::Left));
        assert_eq!(ng.class_id, "wanderer", "wraps to the last archetype");
        ng.select(2);
        ng.class_id = "mystic".into();
        let mut term = ratatui::Terminal::new(ratatui::backend::TestBackend::new(80, 24)).unwrap();
        term.draw(|f| { let t = ng.theme(); ng.draw(f, f.area(), &t) }).unwrap();
        let buf = term.backend().buffer().clone();
        let text: Vec<String> = (0..24).map(|y| (0..80).map(|x| buf[(x, y)].symbol().to_string()).collect::<String>()).collect();
        if std::env::var("SHOW_FORGE").is_ok() { println!("{}", text.join("
")); }
        assert!(text.iter().any(|l| l.contains("‹ Cultivator ›")), "{}", text.join("
"));
    }

    #[test]
    fn new_game_lens_hero() {
        // genre-hero-reps.md (twin of python test_assets_ui drive_forge): the Educational tile and a typed genre show that
        // lens's hero on its accent; an unknown genre / a world tile shows the world's own hero
        if !crate::art::lpc::available() { return; }
        let mut ng = dice_forge();
        let draw = |ng: &NewGame| {
            let mut term = ratatui::Terminal::new(ratatui::backend::TestBackend::new(120, 40)).unwrap();
            term.draw(|f| { let t = ng.theme(); ng.draw(f, f.area(), &t) }).unwrap();
            term.backend().buffer().clone()
        };
        let world_buf = draw(&ng);
        let rep = |l: &str| crate::art::lpc_words::lens_hero(l).unwrap();
        ng.key(pointer::key(KeyCode::Right)); // wuxia -> Educational
        assert_eq!(ng.lpc_spec(), Some(crate::art::lpc_look::apply(&rep("educational").0, None)));
        assert_eq!(ng.lens().map(|l| l.1), Some(rep("educational").1));
        assert_ne!(draw(&ng), world_buf, "the panel shows the lens hero");
        ng.key(pointer::key(KeyCode::Right)); // -> your own world
        ng.own.set("a steampunk heist");
        assert_eq!(ng.lpc_spec(), Some(crate::art::lpc_look::apply(&rep("steampunk").0, None)));
        assert_eq!(ng.lens().map(|l| l.1), Some(rep("steampunk").1));
        draw(&ng);
        ng.own.set("something nobody wrote a lens for");
        assert!(ng.lens().is_none());
        ng.select(0);
        assert!(ng.lens().is_none());
        assert_eq!(ng.lpc_spec(), Some(crate::art::lpc_look::apply(&crate::art::lpc_words::heroes()[&ng.worlds[ng.world]]["spec"], None)));
    }

    #[test]
    fn dice_roll_fills_field_and_busy_locks_it() {
        let mut ng = dice_forge();
        ng.step = 2;
        ng.hero[1].set("rookie hacker");
        let ctrl_r = KeyEvent::new_with_kind(KeyCode::Char('r'), KeyModifiers::CONTROL, KeyEventKind::Press);
        ng.key(ctrl_r); // hero-name focused
        assert!(ng.is_busy(3));
        ng.key(ctrl_r); // second roll while busy: ignored
        ng.key(key(KeyCode::Char('x'))); // read-only while busy
        assert_eq!(ng.busy.len(), 1);
        assert_eq!(ng.hero[0].value, "");
        settle(&mut ng);
        assert_eq!(ng.hero[0].value, "hero-name|Wuxia|Standard|1|");
        ng.key(key(KeyCode::Char('!')));
        assert!(ng.hero[0].value.ends_with('!'), "editable again, cursor at the end");
        // an error leaves the field alone and says why
        (ng.step, ng.focus) = (1, 3); // the pitch (after rating + difficulty)
        ng.pitch.set("old");
        ng.key(ctrl_r);
        settle(&mut ng);
        assert_eq!((ng.pitch.value.as_str(), ng.message.as_str()), ("old", "Dice: boom"));
        // not configured -> the contract's toast, no call
        ng.cfg.as_mut().unwrap().anthropic_api_key.clear();
        ng.focus = 0;
        ng.key(ctrl_r);
        assert!(ng.busy.is_empty());
        assert_eq!(ng.message, crate::ai::suggest::NOT_CONFIGURED);
    }

    #[test]
    fn local_dice_and_click() {
        let mut ng = dice_forge();
        let before = ng.sel;
        ng.roll(DICE_WORLD);
        assert!(ng.sel != before && ng.sel < 3 && ng.world == ng.sel, "another built-in world, hero preview follows");
        ng.sel = 3; // "your own world" picked: the dice still lands on a built-in tile
        ng.roll(DICE_WORLD);
        assert!(ng.sel < 3);
        let seen: std::collections::HashSet<usize> = (0..64).map(|_| { ng.roll(DICE_RATING); ng.rating }).collect();
        assert_eq!(seen.len(), RATINGS.len(), "rating dice lands on all three");
        // the hero step draws a dice right of each field; a click on one rolls that field
        for (w, h) in [(120u16, 40u16), (80, 30)] {
            let mut ng = dice_forge();
            ng.step = 2;
            let mut term = ratatui::Terminal::new(ratatui::backend::TestBackend::new(w, h)).unwrap();
            term.draw(|f| { let t = ng.theme(); ng.draw(f, f.area(), &t) }).unwrap();
            let buf = term.backend().buffer().clone();
            let dice: Vec<(u16, u16)> = (0..h).flat_map(|y| (0..w).map(move |x| (x, y))).filter(|&(x, y)| buf[(x, y)].symbol() == DIE[4]).collect();
            assert!(dice.len() >= 2, "{w}x{h}: {dice:?}");
            let (x, y) = dice[0];
            let m = MouseEvent { kind: crossterm::event::MouseEventKind::Up(crossterm::event::MouseButton::Left), column: x, row: y, modifiers: KeyModifiers::NONE };
            assert!(ng.mouse(&m).is_none());
            assert!(ng.is_busy(3) && ng.focus == 0, "{w}x{h}: the first field's dice");
            settle(&mut ng);
            assert!(ng.hero[0].value.starts_with("hero-name|"));
        }
    }

    #[test]
    fn field_edits() {
        let mut f = Field::new("x", "", "");
        for c in "héllo".chars() { f.key(&key(KeyCode::Char(c))); }
        f.key(&key(KeyCode::Left));
        f.key(&key(KeyCode::Backspace));
        assert_eq!(f.value, "hélo");
    }

    #[test]
    fn brief_has_no_sprite_name_and_keeps_answers() {
        let r = NewGameResult { world: Some("wuxia".into()), genre: "Wuxia".into(), campaign: "Jade Debt".into(), rating: "standard".into(), difficulty: "brutal".into(),
            pitch: String::new(), hero: vec![("name", "Wei".into()), ("role", String::new()), ("age", "27".into())], cloak: "azure".into(), pack: None, pack_game: None, ironman: false, ng_plus: String::new() };
        let b = brief_text(&r);
        assert!(b.contains("Genre: Wuxia") && b.contains("- name: Wei\n- age: 27\n- cloak colour: azure (cosmetic)") && !b.contains("role:") && !b.contains("full questionnaire") && b.contains(BUILT), "test 1c: a named hero is never re-asked\n{b}");
        assert!(b.contains("Content rating: standard\nDifficulty: Brutal (write `| difficulty | brutal |` in CAMPAIGN.md"), "the dial rides in the brief\n{b}");
    }
}
