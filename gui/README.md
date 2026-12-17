# Lorebound desktop GUI (phases 1-3)

A second front end next to the TUI: a classic native desktop window (menu bar, toolbar, wxAUI docks, property grid,
status bar) on wxWidgets 3.3.4, built twice to show Rust = Python. Both load the same layout and skin:

| Shared (gui/ui) | What it holds |
|---|---|
| `main.xrc` | the frame (menu bar, toolbar, status bar) and the four dock panels: `shelf_pane`, `story_pane`, `hero_pane`, `move_bar` |
| `skin.json` | the pixel-kit palette, wxAUI dock-art colours and metrics, wxPropertyGrid colours, story text colours |
| `icons/*.png` | toolbar icons, 2x nearest from the gui-spike pixel kit (`python gui/tools/make_icons.py`) |
| `fake_gm.json` | the offline GM for `--fake` |

| | Rust (`gui/rust`) | Python (`gui/python`) |
|---|---|---|
| toolkit | wxDragon 0.9.25 | wxPython 4.3.2 |
| engine | `lorebound-core`: the unchanged `rust/src` modules as a library (`core/lib.rs`, `#[path]`; `rust/` is a binary-only crate) | `python/rpgtui` on `sys.path` |
| wx calls the binding lacks | `src/skin.cpp` (AUI dock art, PropertyGrid colours, RichTextCtrl Remove/SetStyle) | none |

Open a save: `store.open_campaign` -> the last scene (`export.last_scene`), HUD (`hud`), sheet (`charsheet`), the hero's
LPC walk frames (`stage.resolve` + `lpc_words.action`, integer zoom, nearest) -> an `Engine` with `loaded` set runs the
TUI's resume turn. A move runs `Engine.send` on a worker thread; events go through one channel/queue polled every 40 ms;
the GM entry is re-rendered from its markdown (`story.rs` / `story.py`, on top of the app's own `richtext::inline` /
`gmtext.inline`). Closing the window runs `store.export_all()` + `close_all()` like the TUI.

## Run

```powershell
# Python (wxPython + python/requirements.txt in a venv)
cd D:\TUI_Based\gui\python; python -m lorebound_gui [--fake] [--games DIR] [--open SLUG] [--move "text"] [--world ID] [--ng "k=v;..."] [--still]
# Rust: release only (env.ps1 reuses the gui-spike Release wxWidgets build: no 26-37 min wx rebuild)
D:\TUI_Based\gui\rust\build.ps1      # -> gui\rust\target-gnu\release\lorebound-gui.exe, same flags
# side-by-side shots (throwaway USERPROFILE, a COPY of a save in --games):
D:\TUI_Based\gui\shot.ps1 -Exe <exe or venv python.exe> -ArgList "..." -Out gui\shots\x.png -UserHome <scratch dir>
```

`--fake` serves `fake_gm.json` from a local OpenAI-compatible SSE server and points the in-memory config at it
(`turn_mode` tools): the real engine runs, no AI is called, `config.json` is not written. Without it the GUIs use the
same `~/.rpgtui/config.json` and keys as the TUI.

`shots/python.png` and `shots/rust.png` (fake turn on a copy of a save) are pixel-identical.

## Phase 2: title, New Game, scene strip

- **Title** (`title_pane`): one 384x192 pixel picture per world: the LPC place (else the world's own background),
  its LPC hero breathing, the logo, and the menu (NEW GAME / LOAD GAME / SETTINGS / QUIT) plus the `< WORLD >` switch
  drawn into the scene in `ui/font5x7.json`. It is drawn at an integer zoom, nearest-neighbour only, letterboxed in a
  darkened ground colour. Keys: up/down/enter, left/right (world). Mouse: hover lights an item, click opens it.
  Code: `title.py` / `title.rs`.
- **New Game** (`newgame_pane`): the TUI's Character Forge in 4 steps (world / campaign / hero / begin).
  - It has the worlds, Educational, Your own world, and From a world pack (plus New Game+).
  - Rating, difficulty, ironman and class are on the steps. Each AI field has a ⚄ die (`suggest`); world and rating
    roll locally.
  - Begin: `brief_text(result)` goes to a fresh engine, then the play view of the campaign it writes, then
    `commit_dice`.
  - Code: `newgame.py` / `newgame.rs`.
- **Scene strip** (`scene_pane`, AUI top of the story, resizable): the TUI theatre band.
  - It draws the `stage.resolve` place, else the HUD backdrop, else the world's.
  - The cast is LPC only: a kit figure becomes the world's LPC hero.
  - It ticks with the poll and refreshes after every turn.
- Args: `--world ID` (title world), `--ng "world=wuxia;camp-name=...;hero-name=...;step=2;roll=pitch;begin=1"` (a
  scripted forge), `--still` (no animation; for side-by-side shots). `fake_gm.json` has `new_game` (an app-mode
  `@@SAVE` reply that creates "The Ember Road") and `dice` (one reply per field).
- `shots/{python,rust}-{title,new-game,play-loaded,play-new-game}.png`: title and play-new-game are pixel-identical.
  new-game and play-loaded differ only by window state: mouse hover on the toolbar, and the active/inactive title bar
  and focus underline.

## Launcher, updates, full screen

- **Launcher** (`launcher.py` / `launcher.rs`): a borderless popup centred on screen before the main window:
  `ui/launcher.png` 1:1 (836x471: the key art with the book swapped for `assets/icons/logo.png`, sampled 1/2 nearest by
  `python gui/tools/make_launcher.py` from `tools/launcher_src.png`) over a status strip in `ui/font5x7.json`.
  CHECKING FOR UPDATES -> STARTING -> the main window.
- **Update check**: `VERSION` (1.0.2, one constant per app, = `installer/RPGDungeon.iss` AppVer) vs the `tag_name` of
  `GET api.github.com/repos/Bandalaro/BookRPG-Lorebound/releases/latest` (4 s timeout, User-Agent `Lorebound-launcher`,
  nothing else sent). Newer (semver): "VERSION X IS OUT. UPDATE NOW?" [UPDATE] [LATER] (mouse, left/right, enter, esc).
  Update downloads the release's setup `.exe` (only from that repo's releases/download URL) to `%TEMP%` with the bar and
  "x MB / y MB (z MB/s)", runs it and quits. No network, timeout, 404, rate limit or any error: straight into the game
  (a 5 s deadline covers a hanging DNS lookup).
- Flags: `--no-launcher`; `--fake` and `--still` skip it too; `--launcher-shot ask|download` freezes a state, no
  network (screenshots).
- **Full screen**: View > Full Screen, F11 or Alt+Enter (XRC `extra-accels`). Kept in `~/.rpgtui/gui.json`
  (`{"fullscreen": true}`) and restored at start. Every pixel view repaints on resize at the new integer zoom, nearest.
- Shots (Rust = Python, pixel-identical): `shots/{python,rust}-launcher.png` (download), `shots/{python,rust}-launcher-ask.png`,
  `shots/{python,rust}-title.png` (the new two-line logo; hover/title-bar differ), `shots/{python,rust}-fullscreen-title.png`.

## Phase 3: hero views, Settings, Import, title polish, embedded UI

- **Hero views = the TUI's own screens** (Hero menu Ctrl+I / Ctrl+K / Ctrl+L, toolbar Bag). One centre pane `tui`
  hosts the real TUI screen and paints its cells as pixels (`tuihost` + `cells` + `tuiview`, .py / .rs):
  - Python runs the rpgtui Textual screen headless (`App.run_test` on a worker thread) and reads its compositor.
    Rust draws the ratatui twin (`charview::View`, `lookui::Screen`) on a `TestBackend`. No view logic is forked.
  - `cells`: an 8x16 cell; box lines, half / quadrant / eighth blocks and shades are drawn by code (crisp, joined),
    other characters by wx (Consolas 15 px; Rust through `skin.cpp lb_glyph`, the same wx calls). Integer zoom
    (2x only when a 120x36 screen still fits at 2x), nearest only.
  - INVENTORY: the animated bag (`bag_open` zip + peek, then the idle loop; `style_for(world)`), item icons, empty slot
    glyphs, PACK, ITEM; keys enter / u / t (wardrobe) / ctrl+o (import) / esc.
  - SKILL TREE + GRIMOIRE: HERO (the LPC hero acting out the focused skill + fx clip, POOLS, USES, REALM), TREE (chain
    boxes, pips), NODE + FUSION; keys arrows, enter (buy), f (fuse), g (grimoire), d, a, i, esc.
  - LOOK and WARDROBE: the TUI's /look and try-on screens.
  - Equip / buy / fusion lines go to the app line queue (sent before the next move); notices go to the status bar.
  - ctrl+o opens the window's Import dialog in both twins (the Python host intercepts the Textual ImportDialog).
- **VITALS** (hero pane, `hero_vitals`): the TUI sidebar block, `hud.vitals_text` (Rust twin `hud::vitals_text`,
  new): gradient gauges with half cells, ghost bar + red flash on a drop, green pulse on a rise (0.9 / 0.6 s), prose
  track chips, DP, resources, in hand.
- **Settings** (Game > Settings, Ctrl+S, the title's SETTINGS; `settings_dlg`, `dialogs.py` / `dialogs.rs`):
  - The TUI's ctrl+s fields: provider (with its keys/region/preset panel), model, saves folder, turn engine, crew,
    scene length, JSON model, alias, feedback FX, and local profile (with the calibration line).
  - It saves through `Config.save`, so keys stay DPAPI-sealed in `~/.rpgtui/config.json`, as the TUI keeps them.
  - Under `--fake` it writes nothing.
  - Content rating and theme are not settings in the TUI either: the rating is per campaign (New Game) and the
    accent is per world.
- **Import picture** (Hero > Import Picture, ctrl+o in a view; `import_dlg`): the TUI's pin dialog.
  - Input: a file (Browse), a path or link (Enter), or the clipboard.
  - The picture is pixelated for the chosen tag; hero / npc / outfit pictures become LPC LOOK rows instead.
  - A preview is shown. Accept writes the campaign's art library (`assetlib`); Remove drops a stored picture.
- **Forge cloak**: New Game > Hero has the TUI's cloak swatches (`forge.SWATCHES` / `hallart::SWATCHES`). They recolour
  the forge hero, and the result carries `cloak`. `--ng "...;cloak=crimson"`.
- **Title polish**: 12 dust motes, and a world background's ambient loop (palette colour cycling; a shipped LPC place
  is still).
- **Full-screen edges**: the title is extended to cover the whole pane with the TUI title camera (centred, edges
  repeated) at an integer zoom. Nearest only: no dark bars, no blur.
- **Embedded UI**: the exe and the package need no `gui/ui` on disk.
  - Rust: `include_str!` / `include_bytes!` for `main.xrc`, `skin.json`, `font5x7.json`, `fake_gm.json`,
    `launcher.png` and the icons. The XRC and icons go into wx's memory filesystem (`skin.cpp lb_memfs_add`) and load
    as `memory:main.xrc`.
  - Python: `ui_bytes(name)` reads `lorebound_gui/ui/` (package data) when present, else `gui/ui`. Nuitka:
    `--include-data-dir=gui/ui=lorebound_gui/ui`.
- `gui/rust/core/Cargo.toml` also has `spritegen` (path dep, `default-features = false`), the same line as `rust/Cargo.toml`.
- Args: `--view inventory|skills|grimoire|look|wardrobe|journal|why|settings|import` opens it once the save is open;
  `--still --tick N` holds the hosted screens' animation clock at tick N (bag open frames, skill cast) for side-by-side
  shots. `shot.ps1 -Win "<title>"` captures a dialog; `-Err file` keeps stderr.
- `--script FILE --out DIR [--turn-timeout S]` (both GUIs: `script.py` / `script.rs`) plays a steps file in the window
  for the end tests. The window is shown without being activated, and script mode skips the launcher. The driver is
  `tests/live/gui_run.py --gui py|rs` (docs/features/gui-tests.md).
- App icon: `assets/icons/app-icon.ico`. Rust embeds it as icon resource 1 (`ui/app.rc`, windres), which gives the
  exe's own icon in Explorer and on shortcuts, and `skin.cpp lb_frame_icons` sets all its sizes on the main window
  and the launcher (title bar and taskbar).
