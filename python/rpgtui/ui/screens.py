"""16-bit menu screens: New Game (Character Forge, game-ui-v2 §3.2), Load Game (Hall of Saves, §3.1),
and Settings. The Forge/Hall pixel art is drawn by forge.py / hall.py. All use theme.CSS window styling + the $lb-* colour variables the
host App provides (see theme.variables).

NewGameScreen dismisses with a dict (world, campaign, hero…) or None.
LoadGameScreen dismisses with a slug or None (d burns a book -> games/.trash/).  SettingsScreen dismisses with Config or None.
"""
from __future__ import annotations

import json
from pathlib import Path

from rich.text import Text
from textual import work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.color import Color
from textual.containers import Container, Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen, Screen
from textual.widgets import (
    Button, Checkbox, ContentSwitcher, Footer, Input, Label, OptionList,
    RadioButton, RadioSet, Select, Static,
)
from textual.widget import Widget
from textual.widgets.option_list import Option

import random

from ..art import assetui, lookui, lpc, lpc_look, lpc_words, pixelup, sixel
from ..world import catalog, difficulty
from ..social import crew, hall
from ..pack import export, worldpack
from . import forge, hud, pointer, theme
from ..core import saves, store, engine_native
from ..ai import suggest
from ..core.config import Config, DEFAULT_ANTHROPIC_MODEL, DEFAULT_BEDROCK_MODEL, OPENAI_PRESETS, switch_on, turn_mode
from ..memory.memory import APP
from ..ai.ollama import O as OLLAMA
from ..art.pixel_scene import Player
from .pixfont import hx
from .scene_view import list_scenes, load_scene, world_name
from .theme import accent_for, s as S

OWN, PACK, EDU = forge.OWN, forge.PACK, forge.EDU


def banner(title: str, sub: str = "") -> Static:
    """Top bar shared by every screen: ◆ BOOKRPG ▸ TITLE   sub"""
    t = Text()
    t.append(" ◆ ", style=S(S("bold $lb-accent")))
    t.append("BOOKRPG", style="bold")
    t.append("  ▸  ", style="dim")
    t.append(title.upper(), style="bold")
    if sub:
        t.append(f"   {sub}", style="dim")
    return Static(t, classes="banner")


BANNER_CSS = ".banner { height: 1; background: $lb-panel; color: $lb-text; margin-bottom: 1; }"


def _settle_band(scr, panel) -> None:
    """Top band vs side panel for New Game / Load Game: hud.band_layout's hysteresis, applied once the size has
    held for hud.BAND_SETTLE s (the first layout at once); nothing changes while the layout stays the same
    (test-issues round 1: the forge hero flickered big / small while the window resized at launch)."""
    def go() -> None:
        band = hud.band_layout(scr.app.size.width, getattr(scr, "_band", None))
        if band != getattr(scr, "_band", None):
            scr._band = band
            scr.set_class(band, "band")
            scr.query_one(panel).band = band
    if (t := getattr(scr, "_band_timer", None)) is not None:
        t.stop()
    if getattr(scr, "_band", None) is None:
        go()
    else:
        scr._band_timer = scr.set_timer(hud.BAND_SETTLE, go)


GENRES = Path(__file__).resolve().parent.parent / "data" / "genre_groups.json"


def genre_groups() -> list[dict]:
    """[{"name", "lenses": [{"lens", "name", "text", "world"}]}] — the New Game genre list (data/genre_groups.json)."""
    global _GENRES
    if _GENRES is None:
        _GENRES = json.loads(GENRES.read_text(encoding="utf-8"))["groups"]
    return _GENRES


_GENRES: list | None = None


def genre_entries() -> list[dict]:
    return [e for g in genre_groups() for e in g["lenses"]]


def genre_entry(oid: str) -> dict:
    gi, _, li = oid[1:].partition("_")
    return genre_groups()[int(gi)]["lenses"][int(li)]


def genre_options() -> list:
    """The grouped genre list: a group heading (not selectable), then its genres; ids g<group>_<n>."""
    out = []
    for gi, g in enumerate(genre_groups()):
        out.append(Option(Text(g["name"].upper(), style="bold"), disabled=True))
        out += [Option(f"  {e['name']}", id=f"g{gi}_{li}") for li, e in enumerate(g["lenses"])]
    return out


# ---------------------------------------------------------------- new game (Character Forge, §3.2)
STEPS = [("p-world", "World"), ("p-campaign", "Campaign"), ("p-hero", "Hero"), ("p-ready", "Begin")]
FPS = 16


class ForgeHero(Widget):
    """YOUR HERO: the hero as LPC (lpc-look.md: the world's LPC hero until the Look / role / age words or a picture
    dress it; cloak-swapped) on a glowing pedestal with embers. Without assets/lpc: the world's sprite."""

    def __init__(self, world: str, **kw):
        super().__init__(**kw)
        self.frame, self.swatch, self.band = 0, 0, False
        self.name_text = self.role_age = ""
        self.spec: dict | None = None      # the LPC spec from the forge's words (None: the world's LPC hero)
        self.lens: dict | None = None      # genre-hero-reps.md: the chosen / typed genre lens's hero {spec, accent}
        self.look_rows: dict = {}          # LOOK rows from an imported picture / ctrl+l, saved on the first save
        self._hue: dict[str, float] = {}
        self.set_world(world)

    def lpc_spec(self) -> dict | None:
        """The hero as it stands in the forge: the words' spec (or the world's LPC hero) + the pending LOOK rows."""
        if not lpc.available():
            return None
        sp = self.spec or (self.lens or {}).get("spec") or lpc_words.heroes().get(self.world, {}).get("spec")
        return lpc_look.apply(sp, self.look_rows) if sp else None

    def set_world(self, world: str) -> None:
        self.world = world
        self.player = Player(load_scene(world), "settings")
        self.accent = hx((self.lens or {}).get("accent") or accent_for(world))
        if world not in self._hue:
            self._hue[world] = forge.cloak_hue(world, self.player.frame.px)

    def set_lens(self, lens: str | None) -> None:
        """genre-hero-reps.md: a genre lens's hero alone on the panel, its accent on the halo + pedestal (None: the
        world's hero again). Needs assets/lpc; without it the world's sprite stays."""
        self.lens = lpc_words.lens_hero(lens) if lpc.available() else None
        self.accent = hx((self.lens or {}).get("accent") or accent_for(self.world))

    def on_mount(self) -> None:
        self.set_interval(1 / FPS, self._tick)

    def _tick(self) -> None:
        self.player.tick(1000 // FPS)
        self.frame += 1
        self.refresh()

    def render(self) -> Text:
        sp = self.lpc_spec()
        if sp:                            # lpc-look.md: one pixel format, LPC (breathing like the band)
            fig = lpc_words.figure(sp)
            pose = fig.down if self.frame % 48 < 10 else fig
            px = [list(r) for r in pose[next((y for y, r in enumerate(pose) if any(r)), 0):]]
            px = forge.swap(px, forge.cloak_hue(self.world, px, (self.lens or {}).get("accent")),
                            forge.SWATCHES[self.swatch][1])
        else:
            px = forge.swap(self.player.frame.px, self._hue[self.world], forge.SWATCHES[self.swatch][1])
        return forge.hero(self.size.width, self.size.height, px, self.accent, self.frame, self.name_text,
                          self.role_age, self.swatch, self.band).rich()

    def on_click(self, e) -> None:
        k = forge.swatch_at(self.size.width, self.size.height, self.band, e.x, e.y)
        if k is not None:
            self.screen.set_cloak(k)


class WorldGrid(Widget, can_focus=True):
    """WORLD step: 10 world tiles + "your own world" (static noise) + "from a world pack" (crate)."""

    BINDINGS = [Binding("left", "move(-1)", show=False), Binding("right", "move(1)", show=False),
                Binding("up", "move(-6)", show=False), Binding("down", "move(6)", show=False),
                Binding("enter", "pick", "Choose", show=False)]

    def __init__(self, ids: list[str], sel: int, **kw):
        super().__init__(**kw)
        self.ids, self.sel, self.top, self.frame = ids, sel, 0, 0

    def on_mount(self) -> None:
        self.set_interval(1 / FPS, self._tick)

    def _tick(self) -> None:
        self.frame += 1
        self.refresh()

    def render(self) -> Text:
        w, h = self.size.width, self.size.height
        self.top = forge.grid_scroll(self.sel, self.top, w, h)
        return forge.grid(w, h, self.ids, self.sel, self.top, self.frame, hx(theme.CURRENT.get("lb-accent", "#ffb347"))).rich()

    def choose(self, i: int) -> None:
        self.sel = max(0, min(len(self.ids) - 1, i))
        self.refresh()
        self.screen.world_highlighted(self.ids[self.sel])

    def action_move(self, d: int) -> None:
        cols = forge.grid_cols(self.size.width)
        self.choose(self.sel + (d // 6 * cols if abs(d) == 6 else d))

    def action_pick(self) -> None:
        self.screen.world_selected(self.ids[self.sel])

    def on_click(self, e) -> None:
        i = forge.tile_at(self.size.width, self.size.height, len(self.ids), self.top, e.x, e.y)
        if i is None:
            return
        if i == self.sel:
            self.action_pick()
        else:
            self.choose(i)

    def on_mouse_scroll_up(self, _) -> None:
        self.choose(self.sel - 1)

    def on_mouse_scroll_down(self, _) -> None:
        self.choose(self.sel + 1)


class BeginCard(Widget, can_focus=True):
    """BEGIN step: the summary on parchment; `seal_k` drives the wax-seal drop."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.rows: list[tuple[str, str]] = []
        self.seal_k: int | None = None

    def set_rows(self, rows: list[tuple[str, str]]) -> None:
        self.rows = rows
        self.styles.height = forge.card_h(rows)
        self.refresh()

    def render(self) -> Text:
        return forge.card(self.size.width, self.rows, self.seal_k).rich()


DIE = "⚀⚁⚂⚃⚄⚅"


class Dice(Static):
    """The New Game dice right of a field (new-game-dice.md): click = screen.roll(target); spins while busy.
    Not focusable, so Tab / Enter order through the fields is unchanged (Ctrl+R rolls the focused field)."""

    def __init__(self, target: str, label: str = "", **kw):
        super().__init__(f" {DIE[4]} {label}", id=f"dice-{target}", **kw)
        self.target, self.label, self.busy, self._k, self._timer = target, label, False, 0, None

    def on_click(self, e) -> None:
        e.stop()
        self.screen.roll(self.target)

    def spin(self, on: bool) -> None:
        self.busy = on
        self.set_class(on, "busy")
        if self._timer:
            self._timer.stop()
        self._timer = self.set_interval(0.12, self._tick) if on else None
        self.update(f" {DIE[4]} {self.label}")

    def _tick(self) -> None:
        self._k += 1
        self.update(f" {DIE[self._k % 6]} {self.label}")


def _dice_row(inp: Input, row_id: str | None = None) -> Horizontal:
    return Horizontal(inp, Dice(inp.id), classes="dice-row", id=row_id)


class NewGameScreen(Screen):
    """Character Forge: World (tile grid) -> Campaign -> Hero -> Begin (parchment + wax seal).
    YOUR HERO (left; a top band when W < 100) shows the picked world's hero on a pedestal."""

    DEFAULT_CSS = BANNER_CSS + """
    #ng-steps { height: 1; content-align: center middle; margin-bottom: 1; }
    #ng-body { height: 1fr; layout: horizontal; }
    #ng-hero { width: 34; height: 1fr; padding: 0; }
    #ng-hero ForgeHero { width: 1fr; height: 1fr; }
    #ng-pages { width: 1fr; height: 1fr; min-width: 40; overflow-y: auto; }
    #ng-hint { height: 1; width: 72; max-width: 100%; color: $lb-muted; text-align: center; }
    #ng-pages > Vertical { height: auto; }
    #worlds { height: 11; }
    #own-genre-row, #edu-mode, #genres { display: none; }
    #genres { height: auto; max-height: 14; }
    #edu-mode { height: auto; }
    .dice-row { height: auto; }
    .dice-row > Input, .dice-row > RadioSet { width: 1fr; }
    Dice { width: 5; height: 3; border: tall $lb-frame; background: $lb-panel-hi; color: $lb-accent;
           content-align: center middle; text-style: bold; }
    Dice:hover, Dice.busy { border: tall $lb-accent; }
    Dice.busy { color: $lb-text; }
    #ng-hint-row { height: auto; width: 82; max-width: 100%; }   /* a long hint wraps, never cut (display-fixes.md) */
    #ng-hint-row #ng-hint { width: 1fr; height: auto; }
    #dice-world { width: auto; height: 1; border: none; }
    #packs { display: none; height: auto; max-height: 8; }
    #rating, #difficulty { height: auto; }
    #card { width: 1fr; }
    NewGameScreen.band .banner, NewGameScreen.band #ng-steps { margin-bottom: 0; }
    NewGameScreen.band #ng-body { layout: vertical; }
    NewGameScreen.band #ng-hero { width: 1fr; height: 12; }
    NewGameScreen.band #worlds { height: 6; }
    """
    BINDINGS = [Binding("escape", "back", "Back"), Binding("enter", "next", "Next"),
                Binding("ctrl+n", "next", "Next", show=False), Binding("c", "cloak", "Cloak"),
                Binding("ctrl+r", "roll", "Roll"), Binding("ctrl+o", "import_art", "Import art", show=False),
                Binding("ctrl+l", "look", "Look")]

    def __init__(self, start_world: str | None = None, games_dir: str | None = None):
        super().__init__()
        self.art: list[dict] = []        # player-assets.md: pending hero import (no campaign folder yet)
        self.packs = worldpack.list_packs(Path(games_dir)) if games_dir else []
        from ..pack import legacy   # legacy-ironman.md New Game+: a legend's world, listed with the packs
        self.legends = [h for h in legacy.hall(games_dir) if h.get("pack")] if games_dir else []
        self.games_dir = games_dir
        self.worlds = list_scenes()
        self.world = start_world if start_world in self.worlds else (self.worlds[0] if self.worlds else None)
        self.ids = self.worlds + [EDU, OWN, PACK]
        self.step = 0
        self.sealing: int | None = None

    def compose(self) -> ComposeResult:
        yield banner("New Game", "the character forge")
        yield Static(id="ng-steps")
        with Container(id="ng-body"):
            with Vertical(id="ng-hero", classes="window") as pv:
                pv.border_title = "YOUR HERO"
                yield ForgeHero(self.world, id="forge-hero")
                yield assetui.PinButton(f" {assetui.PIN} import your hero's look ", id="forge-pin")
            with ContentSwitcher(id="ng-pages", classes="window", initial="p-world"):
                with Vertical(id="p-world"):
                    yield WorldGrid(self.ids, self.ids.index(self.world), id="worlds")
                    with Horizontal(id="ng-hint-row"):
                        yield Static(id="ng-hint")
                        yield Dice("world", "random world")
                    yield _dice_row(Input(placeholder="Describe your world's genre (e.g. steampunk heist)",
                                          id="own-genre"), "own-genre-row")
                    yield OptionList(*genre_options(), id="genres")   # test-issues round 1: every lens, grouped
                    with RadioSet(id="edu-mode"):   # educational-genre.md: the Educational tile's three modes
                        for i, (v, label) in enumerate(forge.EDU_MODES):
                            yield RadioButton(label, value=i == 0, id=f"m-{v}")
                    yield OptionList(*[Option(f"  {p.stem}", id=str(i)) for i, p in enumerate(self.packs)],
                                     *[Option(f"  ✦ New Game+: {h['hero']}'s world ({h.get('world') or '?'})",
                                              id=f"L{i}") for i, h in enumerate(self.legends)],
                                     id="packs")
                with Vertical(id="p-campaign"):
                    yield Label("Campaign name", classes="label")
                    yield _dice_row(Input(placeholder="e.g. The Ember Road  (blank: decided during setup)", id="camp-name"))
                    yield Label("Content rating", classes="label")
                    with Horizontal(classes="dice-row"):
                        with RadioSet(id="rating"):
                            for v, label, _ in suggest.RATINGS:
                                yield RadioButton(label, value=v == "standard", id=f"r-{v}")
                        yield Dice("rating")
                    yield Label("Difficulty (locked for the campaign)", classes="label")
                    with RadioSet(id="difficulty"):   # consequence-dial.md: New Game only
                        for v in difficulty.LEVELS:
                            t = difficulty.D["levels"][v]
                            yield RadioButton(f"{t['label']} — {t['blurb']}", value=v == difficulty.DEFAULT, id=f"d-{v}")
                    # legacy-ironman.md: opt-in permadeath, any difficulty
                    yield Checkbox("Ironman (permadeath): one save, death is final, the run is sealed", id="ironman")
                    yield Label("Story pitch", classes="label")
                    yield _dice_row(Input(placeholder="One line: what is this story about?", id="pitch"))
                with Vertical(id="p-hero"):
                    yield Label("Hero name", classes="label")
                    yield _dice_row(Input(placeholder="blank: decided during setup", id="hero-name"))
                    yield Label("Role / archetype", classes="label")
                    yield _dice_row(Input(placeholder="e.g. disgraced swordsman, rookie hacker", id="hero-role"))
                    # class-bestiary-catalogues.md: optional, the archetypes reskinned for the chosen genre (a menu, never a gate)
                    yield Label("Class (optional)", classes="label")
                    yield Select([], prompt=f"{catalog.own_label()} — or type a role above", id="hero-class")
                    yield Label("Age", classes="label")
                    yield _dice_row(Input(placeholder="e.g. 27, ageless, mid-forties", id="hero-age"))
                    yield Label("Look", classes="label")
                    yield _dice_row(Input(placeholder="e.g. scarred, tall, ink-stained fingers", id="hero-look"))
                    yield Label("Personality", classes="label")
                    yield _dice_row(Input(placeholder="e.g. quiet, stubborn, secretly kind", id="hero-personality"))
                    yield Label("What do they want?", classes="label")
                    yield _dice_row(Input(placeholder="e.g. clear their master's name", id="hero-goal"))
                with Vertical(id="p-ready"):
                    yield BeginCard(id="card")
        yield Footer()

    def on_mount(self) -> None:
        self.on_resize()
        self.world_highlighted(self.world)
        self._show_step()
        self.set_interval(1 / FPS, self._seal_tick)

    def on_resize(self, event=None) -> None:
        _settle_band(self, ForgeHero)

    # --- world grid callbacks
    def world_highlighted(self, tid: str) -> None:
        self.query_one("#own-genre-row").display = self.query_one("#genres").display = tid == OWN
        self.query_one("#edu-mode").display = tid == EDU
        self._lock_rating()
        self.query_one("#packs").display = tid == PACK and bool(self.packs or self.legends)
        hint = self.query_one("#ng-hint", Static)
        if tid == OWN:
            hint.update("Pick a genre below (Tab ↓ ⏎) or type your own.")
        elif tid == PACK:
            hint.update("Someone else's world, your own story: pick a pack below." if self.packs or self.legends else
                        "No packs yet: put .lbworld files in your games/packs folder.")
        elif tid == EDU:
            hint.update("Out-of-the-box thinking: pick a mode below (rating: Standard or All ages).")
        else:
            hint.update(Text(load_scene(tid).character, style="bold"))
        fh = self.query_one(ForgeHero)
        if tid in (OWN, PACK):
            fh.set_lens(lpc_words.lens_of(self._v("#own-genre")) if tid == OWN else None)
            if tid == OWN:
                self._genre_world(self._v("#own-genre"))
            return
        fh.set_lens("educational" if tid == EDU else None)   # genre-hero-reps.md: the lens's own hero
        tid = forge.EDU_WORLD if tid == EDU else tid
        self.world = tid
        fh.set_world(tid)
        self.app.set_world(tid)

    def world_selected(self, tid: str) -> None:
        if tid == OWN:
            self.query_one("#own-genre", Input).focus()
        elif tid == EDU:
            self.query_one("#edu-mode", RadioSet).focus()
        elif tid == PACK:
            self.query_one("#packs", OptionList).focus()
        else:
            self.action_next()

    def action_import_art(self) -> None:
        self.app.push_screen(assetui.ImportDialog(None, "hero", "", spec=self.query_one(ForgeHero).lpc_spec()),
                             self._art_done)

    def _art_done(self, p) -> None:
        """Pending mode: the import is held here and goes out in result()["art"]; the play app writes it to the
        campaign's ASSETS / LOOK.md on the first save (RPGApp.pending_art). lpc-look.md: a hero picture is LOOK rows
        (the LPC hero takes its parts + colours at once; ctrl+l adjusts them)."""
        if isinstance(p, dict):
            fh = self.query_one(ForgeHero)
            if p.get("look"):
                fh.look_rows = {**fh.look_rows, **p["look"]}
            self.art = [a for a in self.art if a.get("asset")] + ([p] if p.get("asset") else [])
            self.notify(f"{assetui.PIN} {p['tag']} kept — saved with the campaign when the game begins · ctrl+l: look",
                        timeout=4)

    def action_look(self) -> None:
        """ctrl+l: the LOOK setting on the forge's hero (rows held until the first save)."""
        fh = self.query_one(ForgeHero)
        sp = fh.spec or (fh.lens or {}).get("spec") or (lpc_words.heroes().get(self.world, {}).get("spec") if lpc.available() else None)
        if not sp:
            self.notify("The LPC art is not installed (assets/lpc).", severity="warning")
            return
        if "why" not in sp:
            sp = {**sp, "why": {}}

        def saved(rows):
            fh.look_rows = rows
        self.app.push_screen(lookui.LookScreen(None, sp, [], fh.look_rows, on_save=saved, title="YOUR HERO'S LOOK"))

    def set_cloak(self, k: int) -> None:
        self.query_one(ForgeHero).swatch = k % len(forge.SWATCHES)

    def action_cloak(self) -> None:
        self.set_cloak(self.query_one(ForgeHero).swatch + 1)

    # --- dice (new-game-dice.md): world / rating local, every text field asks the model off the UI thread
    def action_roll(self) -> None:
        f = self.focused
        if isinstance(f, Input) and f.id in suggest.FIELDS:
            self.roll(f.id)
        elif isinstance(f, RadioSet) and f.id == "rating":
            self.roll("rating")
        elif isinstance(f, WorldGrid):
            self.roll("world")

    def roll(self, fid: str) -> None:
        if fid == "world":
            self.query_one(WorldGrid).choose(self.ids.index(random.choice([w for w in self.worlds if w != self._choice()]
                                                                          or self.worlds)))
            return
        if fid == "rating":
            locked = self._edu_mode()   # educational-genre.md: never rolls Mature 18+
            self.query_one(f"#r-{random.choice([r for r in suggest.RATINGS if not (locked and r[0] == 'mature-18')])[0]}",
                           RadioButton).value = True
            return
        dice = self.query_one(f"#dice-{fid}", Dice)
        if dice.busy:
            return
        cfg = Config.load()            # every roll: a provider just changed in Settings counts
        if not suggest.configured(cfg):
            self.notify(suggest.NOT_CONFIGURED, severity="warning")
            return
        inp = self.query_one(f"#{fid}", Input)
        r = self.result()
        refocus = inp.has_focus
        inp.disabled = True
        dice.spin(True)
        self._roll(cfg, fid, r["genre"], r["rating"], {k: self._v(f"#{k}") for k in suggest.FIELDS}, inp.value, refocus)

    @work(thread=True)
    def _roll(self, cfg: Config, fid: str, genre: str, rating: str, filled: dict, prev: str, refocus: bool) -> None:
        try:
            text, err = suggest.suggest(cfg, fid, genre, rating, filled, prev), ""
        except Exception as e:
            text, err = "", str(e) or type(e).__name__
        self.app.call_from_thread(self._rolled, fid, text, err, refocus)

    def _rolled(self, fid: str, text: str, err: str, refocus: bool) -> None:
        if not self.is_attached:      # the screen closed mid-roll
            return
        inp = self.query_one(f"#{fid}", Input)
        inp.disabled = False
        self.query_one(f"#dice-{fid}", Dice).spin(False)
        if err:
            self.notify(err if err == suggest.NOT_CONFIGURED else f"Dice: {err}", severity="warning")
        else:
            inp.value = text          # fires Input.Changed -> ForgeHero name / role / age
            inp.cursor_position = len(text)
        if refocus:
            inp.focus()

    def on_input_changed(self, e: Input.Changed) -> None:
        if e.input.id == "own-genre" and self._own():   # genre-hero-reps.md: a typed genre shows its lens's hero
            self.query_one(ForgeHero).set_lens(lpc_words.lens_of(e.value))
            self._genre_world(e.value)
        if e.input.id in ("hero-name", "hero-role", "hero-age", "hero-look"):
            fh = self.query_one(ForgeHero)
            fh.name_text = self._v("#hero-name")
            fh.role_age = " · ".join(v for v in (self._v("#hero-role"), self._v("#hero-age")) if v)
            words = [x for x in (self._v("#hero-look"), self._v("#hero-role"),
                                 f"age: {self._v('#hero-age')}" if self._v("#hero-age") else "") if x]
            fh.spec = lpc_words.spec("forge", "@protagonist", words, None, (), (world_name(self.world),)) \
                if words and lpc.available() else None

    def on_input_submitted(self, event: Input.Submitted) -> None:
        """Enter = the next text field of THIS step (the rating buttons and the hidden steps' fields are skipped),
        then the next step after the last one. (Was focus_next(): Enter in the campaign name jumped past the
        pitch, and Enter in the pitch put the cursor in the hidden hero step.)"""
        page = self.query_one("#ng-pages", ContentSwitcher)
        fields = list(page.query_one(f"#{page.current}").query(Input))
        i = fields.index(event.input) if event.input in fields else len(fields)
        if i + 1 < len(fields):
            fields[i + 1].focus()
        else:
            self.action_next()

    def on_option_list_option_selected(self, e: OptionList.OptionSelected) -> None:
        """The genre list: picking a genre types its name into Own genre (the same lens path as typing it)."""
        if e.option_list.id == "genres" and e.option.id:
            inp = self.query_one("#own-genre", Input)
            inp.value = genre_entry(e.option.id)["text"]     # fires Input.Changed -> lens hero + art world
            inp.cursor_position = len(inp.value)

    def _genre_world(self, text: str) -> None:
        """The art world for an Own genre: a listed genre's nearest world (data/genre_groups.json), else the one
        hud.world_from_fields picks for the typed words; the forge's hero art + theme follow it (self.world stays:
        an Own genre campaign gets its world from CAMPAIGN.md in the game)."""
        t = text.strip()
        if not t:
            return
        w = next((e["world"] for e in genre_entries() if e["text"].lower() == t.lower()), None)             or hud.world_from_fields({"genre": t}, "forge", None)
        fh = self.query_one(ForgeHero)
        if w in self.worlds and w != fh.world:
            fh.set_world(w)                                  # the lens hero + accent stay
            self.app.set_world(w)

    def _choice(self) -> str:
        g = self.query_one("#worlds", WorldGrid)
        return g.ids[g.sel]

    def _own(self) -> bool:
        return self._choice() == OWN

    def _edu_mode(self) -> str:
        """The picked educational mode when the Educational tile is chosen, else ''."""
        if self._choice() != EDU:
            return ""
        return next((v for v, _ in forge.EDU_MODES if self.query_one(f"#m-{v}", RadioButton).value), forge.EDU_MODES[0][0])

    def _lock_rating(self) -> None:
        """educational-genre.md: Educational locks Mature 18+ off (Standard; kids mode suggests All ages)."""
        mode = self._edu_mode()
        m18 = self.query_one("#r-mature-18", RadioButton)
        m18.disabled = bool(mode)
        if mode == "kids":
            self.query_one("#r-all-ages", RadioButton).value = True
        elif mode and m18.value:
            self.query_one("#r-standard", RadioButton).value = True

    def on_radio_set_changed(self, e: RadioSet.Changed) -> None:
        if e.radio_set.id == "edu-mode":
            self._lock_rating()

    def _pack(self) -> Path | None:
        """The chosen pack file when "From a world pack" is selected, else None."""
        ol = self.query_one("#packs", OptionList)
        if self._choice() != PACK or ol.highlighted is None:
            return None
        oid = ol.get_option_at_index(ol.highlighted).id
        if oid.startswith("L"):   # New Game+: the legend's sealed world (legacy.ng_plus unwraps it on Begin)
            from ..pack import legacy
            return Path(self.games_dir) / legacy.D["dir"] / self.legends[int(oid[1:])]["pack"]
        return self.packs[int(oid)]

    def _legend(self) -> str:
        """The New Game+ legend id when one is picked, else ''."""
        ol = self.query_one("#packs", OptionList)
        if self._choice() != PACK or ol.highlighted is None:
            return ""
        oid = ol.get_option_at_index(ol.highlighted).id
        return self.legends[int(oid[1:])]["id"] if oid.startswith("L") else ""

    def action_next(self) -> None:
        if self.sealing is not None:
            return
        if self.step == 0 and self._own() and not self.query_one("#own-genre", Input).value.strip():
            self.notify("Describe your world first.", severity="warning")
            self.query_one("#own-genre", Input).focus()
            return
        if self.step == 0 and self._choice() == PACK and self._pack() is None:
            self.notify("Pick a world pack first." if self.packs else
                        "No world packs found in games/packs.", severity="warning")
            return
        if self.step == len(STEPS) - 1:
            self.sealing = 0                      # the wax seal drops, then the game opens
            return
        self.step += 2 if self.step == 0 and self._pack() else 1   # a pack brings its own campaign
        self._show_step()

    def _seal_tick(self) -> None:
        if self.sealing is None:
            return
        self.sealing += 1
        card = self.query_one(BeginCard)
        card.seal_k = self.sealing
        card.refresh()
        if self.sealing >= forge.SEAL_FRAMES + forge.SEAL_HOLD:
            self.sealing = None
            self.dismiss(self.result())

    def action_back(self) -> None:
        if self.sealing is not None:
            return
        if self.step == 0:
            self.dismiss(None)
            return
        self.step -= 2 if self.step == 2 and self._pack() else 1
        self._show_step()

    def _show_step(self) -> None:
        sid = STEPS[self.step][0]
        self.query_one("#ng-pages", ContentSwitcher).current = sid
        self.query_one("#ng-pages").border_title = f"STEP {self.step + 1}/{len(STEPS)}"
        self.query_one("#ng-pages").border_subtitle = "⏎ begin" if self.step == len(STEPS) - 1 else "⏎ next · esc back"
        t = Text()
        for i, (_, name) in enumerate(STEPS):
            if i:
                t.append(" ━━ ", style=S("$lb-frame"))
            mark, style = ("◆", S("bold $lb-accent")) if i == self.step else (("◆", S("$lb-accent-dim")) if i < self.step else ("◇", S("$lb-muted")))
            t.append(f"{mark} {name.upper()}", style=style)
        self.query_one("#ng-steps", Static).update(t)
        if sid == "p-hero":
            self._fill_classes()
        if sid == "p-ready":
            self.query_one(BeginCard).set_rows(self._summary_rows())
        first = {"p-world": "#worlds", "p-campaign": "#camp-name", "p-hero": "#hero-name", "p-ready": "#card"}[sid]
        self.query_one(first).focus()

    def _v(self, wid: str) -> str:
        return self.query_one(wid, Input).value.strip()

    def _genre(self) -> str:
        own, pack, mode = self._own(), self._pack(), self._edu_mode()
        return f"world pack: {pack.stem}" if pack else self._v("#own-genre") if own else             f"Educational ({mode})" if mode else world_name(self.world)

    def _fill_classes(self) -> None:
        """class-bestiary-catalogues.md: the Class pick reskinned for the genre (the pick survives a genre change)."""
        sel = self.query_one("#hero-class", Select)
        old = sel.value
        cards = catalog.classes_for(self._genre())
        sel.set_options([(c["name"] if c["name"] == c["base"] else f"{c['name']} ({c['base'].lower()})", c["id"])
                         for c in cards])
        if isinstance(old, str) and any(c["id"] == old for c in cards):
            sel.value = old

    def _class(self) -> str:
        v = self.query_one("#hero-class", Select).value
        c = catalog.class_for(self._genre(), v) if isinstance(v, str) and v else None
        return catalog.class_text(c) if c else ""

    def result(self) -> dict:
        own, pack, mode = self._own(), self._pack(), self._edu_mode()
        sw = self.query_one(ForgeHero).swatch
        return {
            "pack": str(pack) if pack and not self._legend() else None,
            "ng_plus": self._legend(),
            "ironman": self.query_one("#ironman", Checkbox).value,
            "world": None if own or pack else self.world,
            "genre": self._genre(),
            "educational_mode": mode,
            "campaign": self._v("#camp-name"),
            "rating": engine_native.clamp_rating({   # educational-genre.md: the lock holds even if a button slipped
                "genre_lens": "educational" if mode else "", "educational_mode": mode,
                "content_rating": next((v for v, _, _ in suggest.RATINGS if self.query_one(f"#r-{v}", RadioButton).value),
                                       "standard")}),
            "difficulty": next((v for v in difficulty.LEVELS if self.query_one(f"#d-{v}", RadioButton).value),
                               difficulty.DEFAULT),
            "pitch": self._v("#pitch"),
            "hero_name": self._v("#hero-name"), "hero_role": self._v("#hero-role"),
            "hero_age": self._v("#hero-age"),
            "hero_look": self._v("#hero-look"), "hero_personality": self._v("#hero-personality"),
            "hero_goal": self._v("#hero-goal"), "hero_class": self._class(),
            "cloak": forge.SWATCHES[sw][0] if sw else "",
            "art": list(self.art) + ([{"asset": None, "tag": "hero", "target": "", "caption": "", "source": "forge",
                                        "look": self.query_one(ForgeHero).look_rows, "who": "hero"}]
                                      if self.query_one(ForgeHero).look_rows else []),
        }

    def _summary_rows(self) -> list[tuple[str, str]]:
        r = self.result()
        rows = [("World", r["genre"]), ("Campaign", r["campaign"]),
                ("Rating", suggest.rating_text(r["rating"])),
                ("Difficulty", difficulty.D["levels"][difficulty.level_of(r["difficulty"])]["label"]
                 + ("  ·  IRONMAN" if r["ironman"] else "")),
                ("Pitch", r["pitch"]), ("Hero", r["hero_name"]), ("Role", r["hero_role"]), ("Age", r["hero_age"]),
                ("Look", r["hero_look"]), ("Personality", r["hero_personality"]), ("Wants", r["hero_goal"]),
                ("Class", r["hero_class"])]
        return rows + ([("Cloak", r["cloak"])] if r["cloak"] else [])


def edu_line(mode: str) -> str:
    """educational-genre.md: the brief line that sets the educational lens + mode and its rating ceiling."""
    return (f"Genre lens: educational — set `genre_lens: educational` and `educational_mode: {mode}` in CAMPAIGN.md "
            "and run references/genre-lenses/educational.md. content_rating is locked: standard (all-ages allowed), "
            "never mature-18" + ("; keep LEARNING.md as the lens says." if mode == "classroom" else "."))


# test 1c: a hero built on the setup screen is never re-asked (the GM ran the 25-question questionnaire on it)
BUILT = ("The player built this hero on the setup screen: do NOT run the questionnaire and ask the player "
         "nothing. Synthesize the hero (P4) straight from these choices: attributes 0-5 from the role and class "
         "mapped onto the campaign's attributes, skills, the starting kit and coin per P5 from their own history "
         "and role; then lock CHARACTER.md (LOCKED: true) and register @protagonist, all in this reply.")


PACK_BUILT = (
    "The app has already done the Pack start re-init: every world file (campaign contract, world, people, places, "
    "factions, secrets, knowledge, relationships, threads) is saved and stays exactly as it is, PACK.md is claimed, the "
    "former hero is an ordinary NPC and the @protagonist row names the new hero. Never write, rewrite or re-save any of "
    "those files. Do NOT run the questionnaire and ask the player nothing: synthesize this hero (P4) from the choices "
    "above (attributes 0-5 from the role and class mapped onto the campaign's attributes, skills, the starting kit and "
    "coin per P5 from their own history and role, never the former hero's). The story owes nothing to the original "
    "player's plot. Your reply: the opening scene as story prose first (never phase names, file names, sheets or a "
    "word about the pack), then ONE @@SAVE block holding only @@FILE {slug}/CHARACTER.md (the whole sheet, LOCKED: "
    "true) and @@ROW {slug}/STATE.md with the hero rows character_id, hero_age, resources, equipped, dp, tracks, "
    "conditions, last_event, open_decision (+ scene, present, position when the hero starts somewhere else).")


def brief_text(r: dict) -> str:
    """The New Game result as the player's opening message to the GM."""
    hero = {k: r.get(f"hero_{k}", "") for k in ("name", "role", "age", "look", "personality", "goal", "class")}
    given = [f"- {k}: {v}" for k, v in hero.items() if v]
    if r.get("cloak"):
        given.append(f"- cloak colour: {r['cloak']} (cosmetic)")
    if r.get("pack_game") and hero["name"]:   # group1: the app did the re-init (worldpack.claim); the GM adds the hero
        slug = r["pack_game"]
        return "\n".join([
            "[NEW CAMPAIGN FROM A WORLD PACK — the player loaded another player's world]",
            f"Game folder: games/{slug}/ (already created and claimed; its files are below)",
            "Hero (player's choices — keep them):", *given,
            difficulty.brief_line(r.get("difficulty") or difficulty.DEFAULT),
            PACK_BUILT.replace("{slug}", slug)])
    if r.get("pack_game"):
        return "\n".join([
            "[NEW CAMPAIGN FROM A WORLD PACK — the player loaded another player's world]",
            f"Game folder: games/{r['pack_game']}/ (already created; read its PACK.md first)",
            *(["Hero (player's choices — keep them):", *given] if given else []),
            difficulty.brief_line(r.get("difficulty") or difficulty.DEFAULT),
            "Run the Pack start path in your rules: the world, campaign contract and secrets already exist. "
            "Create this player's NEW hero (" + ("from the choices above" if hero["name"] else
                                                 "questionnaire, synthesis, acceptance") + "), skip campaign design and "
            "world genesis, then the P6 re-init: the former hero becomes an ordinary NPC, and relationships, "
            "knowledge, state and threads are re-anchored on the new hero. The story owes nothing to the "
            "original player's plot. Do the re-init silently: your first output is only story prose, never phase names, file names or sheets.", *([BUILT] if hero["name"] else [])])
    lines = ["[NEW CAMPAIGN — the player filled in the setup screen]",
             f"Genre: {r['genre']}",
             f"Content rating: {r['rating']}",
             difficulty.brief_line(r.get("difficulty") or difficulty.DEFAULT)]
    if r.get("educational_mode"):
        lines.append(edu_line(r["educational_mode"]))
    if r["campaign"]:
        lines.append(f"Campaign name: {r['campaign']}")
    if r["pitch"]:
        lines.append(f"Story pitch: {r['pitch']}")
    if given:
        lines += ["Hero (player's choices — keep them):", *given]
    lines.append("These are the player's own answers — a genre choice and hero wishes, nothing more. "
                 "Run your normal new-campaign setup exactly as your rules say (design, "
                 + ("synthesis" if hero["name"] else "the full questionnaire, synthesis, acceptance") +
                 ", world genesis): use these answers where they "
                 "apply and don't re-ask them; everything else goes through your usual process.")
    if hero["name"]:
        lines.append(BUILT)
    # era-world.md: the world tree is genesis data the app validates and stores (tools.Sandbox._genesis)
    from ..world import world
    seed = " ".join(x for x in (r.get("genre", ""), r.get("pitch", "")) if x)
    lines += ["", world.D["genesis_ask"], world.genesis_prompt(world.pick_era(seed), seed)]
    return "\n".join(lines)


# ---------------------------------------------------------------- load game (Hall of Saves, §3.1)
class ShelfView(Widget):
    """The bookshelf: one spine (or gravestone) per save, the selected one lifted with a glint."""

    def __init__(self, books: list[hall.Book], **kw):
        super().__init__(**kw)
        self.books, self.sel, self.scroll, self.frame = books, 0, 0, 0
        self.lifts = [0] * len(books)

    def on_mount(self) -> None:
        self.set_interval(1 / FPS, self._tick)

    def _tick(self) -> None:
        self.frame += 1
        self.lifts = [min(hall.LIFT_FRAMES, v + 1) if i == self.sel else max(0, v - 1)
                      for i, v in enumerate(self.lifts)]
        self.refresh()

    def render(self) -> Text:
        w, h = self.size.width, self.size.height
        if w < 12 or h < 4:
            return Text("")
        self.scroll = hall.scroll_for(self.sel, self.scroll, w) if self.books else 0
        return hall.shelf(w, h, self.books, self.sel, self.lifts, self.scroll, self.frame).rich()

    def on_click(self, e) -> None:
        i = hall.book_at(e.x, self.size.width, len(self.books), self.scroll)
        if i is None:
            return
        if i == self.sel:
            self.screen.action_resume()
        else:
            self.screen.select(i)

    def on_mouse_scroll_up(self, _) -> None:
        self.screen.action_step(-1)

    def on_mouse_scroll_down(self, _) -> None:
        self.screen.action_step(1)


class PreviewView(Widget):
    def __init__(self, **kw):
        super().__init__(**kw)
        self.book: hall.Book | None = None
        self.band = False

    def render(self) -> Text:
        if self.book is None or self.size.width < 8:
            return Text("")
        return hall.preview(self.size.width, self.size.height, self.book, self.band).rich()


LOREBOUND_CREDITS = ("BOOKRPG", "", "Design, code and the Game-Master rules: the BookRPG team.",
                     "Pixel effects: pixelfx (MIT). Fonts and other components: see THIRD_PARTY_NOTICES.txt.")


PLACE_CREDITS = (   # lpc-everywhere.md: the tile packs of assets/lpc/places (full text + links: places/CREDITS.txt)
    "  Liberated Pixel Cup (LPC) Base Assets: Lanea Zimmerman (Sharm), Stephen Challener (Redshrike),",
    "    Daniel Armstrong (HughSpectrum), Charles Sanchez (CharlesGabriel), Manuel Riecke (MrBeast)",
    "    licence: CC-BY-SA 3.0, GPL 3.0 - opengameart.org/content/liberated-pixel-cup-lpc-base-assets-sprites-map-tiles",
    "  [LPC] Dungeon Elements: Sharm (artist), William.Thompsonj (contributor)",
    "    licence: CC-BY 3.0/4.0, OGA-BY 3.0, GPL 2.0/3.0 - opengameart.org/content/lpc-dungeon-elements",
    "  The place pictures are BookRPG tile compositions (modified works): CC-BY-SA 3.0 / GPL 3.0.",
)

LICENSE_LINKS = (   # every licence the LPC art uses + its text (CC-BY / CC-BY-SA require the link); twin: screens.rs
    "Licence texts:",
    "  CC0 1.0       creativecommons.org/publicdomain/zero/1.0/",
    "  CC-BY 3.0     creativecommons.org/licenses/by/3.0/       CC-BY 4.0     creativecommons.org/licenses/by/4.0/",
    "  CC-BY-SA 3.0  creativecommons.org/licenses/by-sa/3.0/    CC-BY-SA 4.0  creativecommons.org/licenses/by-sa/4.0/",
    "  OGA-BY 3.0    static.opengameart.org/OGA-BY-3.0.txt",
    "  OGA-BY 4.0    opengameart.org/sites/default/files/archive/oga-by-40.txt",
    "  OGA-SA 3.0    no published text; those files are also CC-BY-SA 3.0 + GPL, which we follow",
    "  GPL 2.0       gnu.org/licenses/old-licenses/gpl-2.0.html  GPL 3.0       gnu.org/licenses/gpl-3.0.html",
)


def credits_lines(specs=()) -> list[str]:
    """The Credits text (lpc-art.md licence duty 1): BookRPG, then every LPC artist + licence of the parts this
    world's characters wear (lpc.credits), then where the full lists are. Pure: the Rust twin builds the same lines."""
    from ..art import lpc_words
    out = list(LOREBOUND_CREDITS) + ["", "ART: LIBERATED PIXEL CUP CONTRIBUTORS",
                                     "Character art from the Universal LPC Spritesheet Character Generator project.", ""]
    rows = lpc_words.credit_lines(specs) if specs else []
    if rows:
        out.append("The characters on this world's stage use:")
        for authors, lic, f in rows:
            out += [f"  {f}", f"    by {authors}", f"    licence: {lic}"]
    else:
        out.append("(No LPC character on the stage right now; the full list is in the files below.)")
    out += ["", "Places (LPC tile maps on the title and the stage, assets/lpc/places):"] + list(PLACE_CREDITS)
    out += [""] + list(LICENSE_LINKS)
    return out + ["", "Every LPC part, its authors, licences and links: assets/lpc/CREDITS.csv",
                  "Licences of the LPC art: assets/lpc/LICENSE-ART.txt",
                  "All third-party components: THIRD_PARTY_NOTICES.txt"]


class CreditsScreen(ModalScreen):
    """Scrollable credits (title: `c`; in game: F1 or /credits). specs = the LPC specs of the band's characters."""

    DEFAULT_CSS = """
    CreditsScreen { align: center middle; background: $lb-bg 70%; }
    #credits { width: 90%; height: 90%; border: round $lb-accent; background: $lb-panel; padding: 0 1; }
    """
    BINDINGS = [Binding("escape,enter,q,c,f1", "close", "Close")]

    def __init__(self, specs=()):
        super().__init__()
        self.specs = list(specs)

    def compose(self) -> ComposeResult:
        with VerticalScroll(id="credits"):
            yield Static("\n".join(credits_lines(self.specs)) + "\n\n(Esc to close)", markup=False)

    def action_close(self) -> None:
        self.dismiss(None)


class YearScreen(ModalScreen[int]):
    """lineage-integration.md: a pack with a lineage -> its timeline (head-line runs bold, branches dim, what-ifs
    under their run) + the start dates (lineage.start_choices). enter = that date; esc = after the last run."""

    DEFAULT_CSS = """
    YearScreen { align: center middle; background: $lb-bg 70%; }
    #year { width: 90%; height: 90%; border: round $lb-accent; background: $lb-panel; padding: 0 1; }
    #year-tl { height: auto; max-height: 60%; }
    #year-pick { height: 1fr; }
    """
    BINDINGS = [Binding("escape", "default", "After the last run")]

    def __init__(self, tl: list[dict], choices: list[dict]):
        super().__init__()
        self.tl, self.choices = tl, choices

    def compose(self) -> ComposeResult:
        from ..world import lineage
        t = Text()
        for r in self.tl:
            t.append(f"{lineage.D['line_mark'] if r['line'] else lineage.D['branch_mark']} {r['hero']} "
                     f"({r['alias'] or '-'}) · {r['start_text'] or r['start']} -> {r['end_text'] or r['end']} · "
                     f"{r['fate']}\n", style="bold" if r["line"] else "dim")
            for w in r["whatif"]:
                t.append(f"    what if: {w['hero']} — {w['was'] or '-'} -> {w['now'] or '-'}\n", style="italic")
        with Vertical(id="year"):
            yield Label(lineage.D["pick_title"], classes="label")
            yield VerticalScroll(Static(t), id="year-tl")
            yield OptionList(*[Option(c["label"], id=str(i)) for i, c in enumerate(self.choices)], id="year-pick")

    def on_mount(self) -> None:
        self.query_one("#year-pick", OptionList).highlighted = len(self.choices) - 1

    def on_option_list_option_selected(self, e: OptionList.OptionSelected) -> None:
        self.dismiss(self.choices[int(e.option.id)]["date"])

    def action_default(self) -> None:
        self.dismiss(self.choices[-1]["date"])


class BurnScreen(ModalScreen[bool]):
    """Delete confirm on the parchment page: Burn this book? No / Yes (No preselected)."""

    DEFAULT_CSS = f"""
    BurnScreen {{ align: center middle; background: $lb-bg 70%; }}
    #burn {{ width: {hall.BURN_W}; height: {hall.BURN_H}; }}
    """
    BINDINGS = [Binding("up,down,left,right,tab", "toggle", show=False), Binding("y", "answer(True)", show=False),
                Binding("n,escape", "answer(False)", show=False), Binding("enter", "enter", show=False)]

    def __init__(self, title: str):
        super().__init__()
        self.title_text, self.sel = title, 0

    def compose(self) -> ComposeResult:
        yield Static(hall.burn_page(self.sel, self.title_text).rich(), id="burn")

    def _draw(self) -> None:
        self.query_one("#burn", Static).update(hall.burn_page(self.sel, self.title_text).rich())

    def action_toggle(self) -> None:
        self.sel ^= 1
        self._draw()

    def action_enter(self) -> None:
        self.dismiss(self.sel == 1)

    def action_answer(self, yes: bool) -> None:
        self.dismiss(yes)

    def on_click(self, e) -> None:
        w = self.query_one("#burn")
        i = hall.burn_hit(e.screen_y - w.region.y) if w.region.contains(e.screen_x, e.screen_y) else None
        if i is not None:
            self.dismiss(i == 1)


class LoadGameScreen(Screen):
    DEFAULT_CSS = BANNER_CSS + f"""
    #lg-body {{ height: 1fr; layout: horizontal; }}
    #shelf {{ width: 1fr; height: 1fr; }}
    #lg-preview {{ width: {hall.PREVIEW_W}; height: 1fr; padding: 0; }}
    #lg-detail {{ width: 1fr; height: 1fr; }}
    LoadGameScreen.band .banner {{ margin-bottom: 0; }}
    LoadGameScreen.band #lg-body {{ layout: vertical; }}
    LoadGameScreen.band #lg-preview {{ width: 1fr; height: {hall.PREVIEW_BAND}; }}
    """
    BINDINGS = [Binding("escape", "back", "Back"), Binding("enter", "resume", "Resume"),
                Binding("delete,d", "trash", "Delete"), Binding("e", "export", "Export"),
                Binding("f", "fame", "Hall of Fame"),
                Binding("left,up", "step(-1)", show=False), Binding("right,down", "step(1)", show=False)]

    def __init__(self, games_dir: str):
        super().__init__()
        self.games_dir = games_dir
        self.books = hall.load_books(games_dir)

    def compose(self) -> ComposeResult:
        yield banner("Hall of Saves", f"{len(self.books)} tale(s)")
        with Container(id="lg-body"):
            yield ShelfView(self.books, id="shelf")
            with Vertical(id="lg-preview", classes="window") as pv:
                pv.border_subtitle = hall.KEYS
                yield PreviewView(id="lg-detail")
        yield Footer()

    def on_mount(self) -> None:
        self.on_resize()
        self.select(0)

    def on_resize(self, event=None) -> None:
        _settle_band(self, PreviewView)

    def select(self, i: int) -> None:
        shelf = self.query_one(ShelfView)
        pv = self.query_one("#lg-preview")
        pv.display = bool(self.books)
        if not self.books:
            return
        shelf.sel = i % len(self.books)
        b = self.books[shelf.sel]
        acc = Color(*b.accent)
        pv.styles.border = ("heavy", acc)
        pv.styles.border_title_color = acc
        pv.border_title = b.title.upper()
        view = self.query_one(PreviewView)
        view.book = b
        view.refresh()

    def _current(self) -> hall.Book | None:
        return self.books[self.query_one(ShelfView).sel] if self.books else None

    def action_step(self, d: int) -> None:
        if self.books:
            self.select(self.query_one(ShelfView).sel + d)

    def action_resume(self) -> None:
        b = self._current()
        if b:
            self.dismiss(b.save.slug)

    def action_fame(self) -> None:   # legacy-ironman.md: the legends' shelf
        from . import views
        self.app.push_screen(views.hall_screen(Path(self.games_dir)))

    def action_back(self) -> None:
        self.dismiss(None)

    def action_export(self) -> None:
        b = self._current()
        if b:
            try:
                self.notify(f"Story book written to {export.export_story(store.campaign_root(b.save.path))}")
            except Exception as e:
                self.notify(f"export failed: {e}", severity="error")

    def action_trash(self) -> None:
        b = self._current()
        if not b:
            return

        def done(yes: bool) -> None:
            if not yes:
                return
            dst = saves.trash(b.save)
            self.notify(f"Moved to {dst.parent.name}/{dst.name} — recoverable.")
            shelf = self.query_one(ShelfView)
            i = self.books.index(b)
            self.books.pop(i)
            shelf.lifts.pop(i)
            self.select(min(i, len(self.books) - 1) if self.books else 0)
        self.app.push_screen(BurnScreen(b.title), done)


# ---------------------------------------------------------------- settings
class SettingsScreen(ModalScreen):
    """Storyteller (provider) + model + credentials + saves folder."""

    DEFAULT_CSS = """
    SettingsScreen { align: center middle; background: $lb-bg 80%; }
    #settings { width: 76; max-width: 100%; height: 90%; }
    #settings Input, #settings Select { margin: 0 0 0 0; }
    #bedrock-models-row { height: auto; }
    #bedrock-models-row Button { width: auto; margin-right: 2; }
    #settings-buttons { height: auto; align-horizontal: right; padding: 1 0; }
    #settings-buttons Button { margin-left: 2; }
    """
    BINDINGS = [Binding("escape", "cancel", "Cancel"), Binding("ctrl+s", "save", "Save")]

    def __init__(self, cfg: Config):
        super().__init__()
        self.cfg = cfg

    def compose(self) -> ComposeResult:
        c = self.cfg
        with VerticalScroll(id="settings", classes="window") as w:
            w.border_title = "⚙ SETTINGS"
            w.border_subtitle = "esc: cancel · ctrl+s: save"
            yield Label("Storyteller", classes="label")
            with RadioSet(id="provider"):
                yield RadioButton("Anthropic Claude  (your API key)", value=c.provider == "anthropic", id="p-anthropic")
                yield RadioButton("AWS Bedrock  (your AWS account)", value=c.provider == "bedrock", id="p-bedrock")
                yield RadioButton("OpenAI-compatible  (OpenAI, Gemini, Mistral, local…)",
                                  value=c.provider == "openai", id="p-openai")
            yield Label("Model", classes="label")
            yield Input(value=c.model, placeholder="model id", id="model")
            yield Label("Credentials", classes="label")
            yield Input(value=c.anthropic_api_key, placeholder="Anthropic API key (sk-...)", password=True, id="api_key")
            yield Input(value=c.aws_region, placeholder="AWS region", id="aws_region")
            yield Input(value=c.aws_access_key_id, placeholder="AWS access key id", password=True, id="aws_key")
            yield Input(value=c.aws_secret_access_key, placeholder="AWS secret access key", password=True, id="aws_secret")
            with Horizontal(id="bedrock-models-row"):
                yield Button("↻ Detect models", id="detect_bedrock")
                yield Select([], prompt="Pick a Bedrock Claude model", id="bedrock_models")
            yield Select([(name, url) for name, url in OPENAI_PRESETS.items()],
                         prompt="Preset provider (fills base URL)", id="preset")
            yield Input(value=c.base_url, placeholder="base URL (e.g. https://api.openai.com/v1)", id="base_url")
            yield Input(value=c.openai_api_key, placeholder="API key (blank for local models)", password=True, id="openai_key")
            yield Input(value=str(c.ollama_num_ctx or ""), restrict=r"[0-9]*", id="ollama_ctx",
                        placeholder=f"{OLLAMA['settings_label']}: {OLLAMA['settings_placeholder']}")
            from .modelpicker import ModelPicker   # low-end-phase-CDE.md §D
            yield ModelPicker(id="model_picker")
            yield Label("Saves folder", classes="label")
            yield Input(value=c.games_dir, placeholder="games folder", id="games_dir")
            yield Label(f"Pixel art  ({sixel.describe()})", classes="label")
            yield Select([("Auto (HD when the terminal supports Sixel)", "auto"), ("Half-blocks", "halfblock"),
                          ("HD pixels (Sixel)", "sixel")],
                         value=c.pixels if c.pixels in sixel.PREFS else "auto", allow_blank=False, id="pixels")
            yield Label("Pixel detail  (LPC characters on the HD band; half-blocks stay native)", classes="label")
            yield Select(list(pixelup.CHOICES), value=pixelup.choice(c.pixel_detail),
                         allow_blank=False, id="pixel_detail")
            yield Label("Mouse  (on / off applies when the next screen opens)", classes="label")
            yield Select([(label, v) for v, label in pointer.MOUSE_CHOICES], value=pointer.mouse_setting(c),
                         allow_blank=False, id="mouse")
            yield Label(APP["settings_label"], classes="label")
            yield Select([(label, v) for v, label in APP["settings"]], value=turn_mode(c),
                         allow_blank=False, id="turn_mode")
            yield Label(APP["crew_label"], classes="label")
            yield Select([(label, v) for v, label in APP["crew_sizes"]], value=crew.size(c),
                         allow_blank=False, id="crew")
            yield Label(APP["scene_length_label"], classes="label")
            yield Select([(label, v) for v, label in APP["scene_lengths"]], value=crew.scene_length(c),
                         allow_blank=False, id="scene_length")
            yield Label(APP["json_model_label"], classes="label")   # token-cuts.md cut 11 (blank = the main model)
            yield Input(value=c.json_model, placeholder=APP["json_model_hint"], id="json_model")
            yield Label("Player alias  (credited in world pack chapters; a nickname, never your real name)",
                        classes="label")
            yield Input(value=c.player_alias, placeholder="e.g. Wren's player", max_length=40, id="player_alias")
            yield Label("Feedback FX  (item get, rank up, quest done, standing, party join)", classes="label")
            yield Select([("On", "on"), ("Off", "off")], value="on" if switch_on(c.feedback_fx) else "off",
                         allow_blank=False, id="feedback_fx")
            from ..core import hw   # low-end-phase-CDE.md §C: tier + calibrated profile; a named profile pins it
            yield Label(hw.settings_line(c), classes="label")
            yield Select([(label, v) for v, label in hw.CHOICES], value=hw.choice(c), allow_blank=False,
                         id="local_profile")
            with Horizontal(id="settings-buttons"):
                yield Button("Cancel", id="cancel")
                yield Button("Save", variant="primary", id="save")

    def on_mount(self) -> None:
        self._sync_fields()

    def on_radio_set_changed(self, _: RadioSet.Changed) -> None:
        self._sync_fields()

    def _provider(self) -> str:
        if self.query_one("#p-bedrock", RadioButton).value:
            return "bedrock"
        if self.query_one("#p-openai", RadioButton).value:
            return "openai"
        return "anthropic"

    def _sync_fields(self) -> None:
        p = self._provider()
        self.query_one("#api_key").display = p == "anthropic"
        for i in ("#aws_region", "#aws_key", "#aws_secret", "#bedrock-models-row"):
            self.query_one(i).display = p == "bedrock"
        for i in ("#preset", "#base_url", "#openai_key", "#ollama_ctx", "#model_picker"):
            self.query_one(i).display = p == "openai"

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.value is Select.BLANK:
            return
        if event.select.id == "preset":
            self.query_one("#base_url", Input).value = str(event.value)
        elif event.select.id == "bedrock_models":
            self.query_one("#model", Input).value = str(event.value)

    @work(thread=True, exclusive=True)
    def _detect_bedrock(self) -> None:
        """List the account's Claude Bedrock inference profiles into the picker."""
        from ..core.config import list_bedrock_models
        region = self.query_one("#aws_region", Input).value.strip() or "us-east-1"
        key = self.query_one("#aws_key", Input).value.strip()
        secret = self.query_one("#aws_secret", Input).value.strip()
        if not (key and secret):
            self.app.call_from_thread(self.notify, "Enter AWS keys first.", severity="warning")
            return
        try:
            ids = list_bedrock_models(region, key, secret)
        except Exception as e:
            self.app.call_from_thread(self.notify, f"Bedrock lookup failed: {e}", severity="error")
            return
        if not ids:
            self.app.call_from_thread(self.notify, "No Claude profiles found in this region.", severity="warning")
            return
        self.app.call_from_thread(self.query_one("#bedrock_models", Select).set_options, [(i, i) for i in ids])
        self.app.call_from_thread(self.notify, f"Found {len(ids)} Claude model(s) — pick one.")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "cancel":
            self.action_cancel()
        elif event.button.id == "detect_bedrock":
            self.notify("Querying Bedrock…")
            self._detect_bedrock()
        elif event.button.id == "save":
            self.action_save()

    def action_cancel(self) -> None:
        self.dismiss(None)

    def action_save(self) -> None:
        c = self.cfg
        c.provider = self._provider()
        model = self.query_one("#model", Input).value.strip()
        if not model and c.provider == "bedrock":
            model = DEFAULT_BEDROCK_MODEL
        elif not model and c.provider == "anthropic":
            model = DEFAULT_ANTHROPIC_MODEL
        c.model = model  # openai: left as typed (user must name the model)
        c.anthropic_api_key = self.query_one("#api_key", Input).value.strip()
        c.aws_region = self.query_one("#aws_region", Input).value.strip()
        c.aws_access_key_id = self.query_one("#aws_key", Input).value.strip()
        c.aws_secret_access_key = self.query_one("#aws_secret", Input).value.strip()
        c.base_url = self.query_one("#base_url", Input).value.strip()
        c.openai_api_key = self.query_one("#openai_key", Input).value.strip()
        c.ollama_num_ctx = int(self.query_one("#ollama_ctx", Input).value.strip() or 0)
        c.games_dir = self.query_one("#games_dir", Input).value.strip() or c.games_dir
        c.pixels = str(self.query_one("#pixels", Select).value)
        c.pixel_detail = str(self.query_one("#pixel_detail", Select).value)
        pointer.apply_mouse_setting(c, str(self.query_one("#mouse", Select).value))
        c.turn_mode = str(self.query_one("#turn_mode", Select).value)
        c.crew = str(self.query_one("#crew", Select).value)
        c.scene_length = str(self.query_one("#scene_length", Select).value)
        c.json_model = self.query_one("#json_model", Input).value.strip()
        c.feedback_fx = str(self.query_one("#feedback_fx", Select).value)
        from ..core import hw
        hw.set_choice(c, str(self.query_one("#local_profile", Select).value))
        c.player_alias = self.query_one("#player_alias", Input).value.strip()
        if not c.is_ready():
            self.notify("Fill in the credentials for the chosen storyteller.", severity="error")
            return
        c.save()
        sixel.setup(c.pixels)
        pixelup.setup(c.pixel_detail)
        self.dismiss(c)
