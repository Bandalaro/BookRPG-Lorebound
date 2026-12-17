"""New Game: the TUI's Character Forge (rpgtui ui/screens.NewGameScreen) on the shared XRC page set `newgame_pane`.
World (worlds + Educational + your own world + from a world pack) -> Campaign -> Hero -> Begin. The result is the
TUI's result() dict; Begin unwraps a pack / New Game+ like title._new_done and hands the brief to the window.
The cloak swatches (forge.SWATCHES, the TUI's c key) recolour the forge hero (forge.swap) and go in the result.
Not here yet: hero picture import, ctrl+l Look in the forge, the pack year picker.
Twin: gui/rust/src/newgame.rs (same widgets, same rows, same result)."""
import random
import threading
from pathlib import Path

import wx
import wx.xrc as xrc

from rpgtui.ai import suggest
from rpgtui.art import lpc, lpc_words
from rpgtui.core import engine_native
from rpgtui.pack import legacy, worldpack
from rpgtui.ui import forge
from rpgtui.ui.scene_view import world_name
from rpgtui.ui.screens import genre_groups
from rpgtui.world import catalog, difficulty

from . import title

STEPS = ["World", "Campaign", "Hero", "Begin"]
PAGES = ["p_world", "p_campaign", "p_hero", "p_ready"]
EDU_TILE, OWN_TILE, PACK_TILE = "Educational", "Your own world", "From a world pack"
HERO_FIELDS = ["hero-name", "hero-role", "hero-age", "hero-look", "hero-personality", "hero-goal"]
PAGE_FIELDS = {0: ["own-genre"], 1: ["camp-name", "pitch"], 2: HERO_FIELDS, 3: []}


class NewGame:
    def __init__(self, win, pane):
        self.win, self.pane = win, pane
        X = lambda n: xrc.XRCCTRL(pane, n)  # noqa: E731
        self.X = X
        self.f = {k: X("f_" + k) for k in suggest.FIELDS}
        self.d = {k: X("d_" + k) for k in list(suggest.FIELDS) + ["world", "rating"]}
        self.worlds_list, self.genres, self.edu, self.packs_list = X("ng_worlds"), X("ng_genres"), X("ng_edu"), X("ng_packs")
        self.rating, self.diff, self.iron, self.cls, self.card = X("ng_rating"), X("ng_difficulty"), X("ng_ironman"), X("ng_class"), X("ng_card")
        self.pages = [X(p) for p in PAGES]
        self.art = X("ng_hero_art")
        self.cloak = X("ng_cloak")
        self.cloak.Set([name for name, _ in forge.SWATCHES])
        self.busy: set[str] = set()
        self.frames, self.fw, self.fh = [], 0, 0
        for v, label, _ in suggest.RATINGS:
            self.rating.Append(label)
        for v in difficulty.LEVELS:
            t = difficulty.D["levels"][v]
            self.diff.Append(f"{t['label']} — {t['blurb']}")
        for _v, label in forge.EDU_MODES:
            self.edu.Append(label)
        self.genre_ids = []                       # list row -> genre entry (None: a group heading)
        for g in genre_groups():
            self.genres.Append(g["name"].upper())
            self.genre_ids.append(None)
            for e in g["lenses"]:
                self.genres.Append("  " + e["name"])
                self.genre_ids.append(e)
        self.card.InsertColumn(0, "", width=120)
        self.card.InsertColumn(1, "", width=560)
        b = pane.Bind
        b(wx.EVT_LISTBOX, lambda e: self.world_highlighted(), self.worlds_list)
        b(wx.EVT_LISTBOX_DCLICK, lambda e: self.world_picked(), self.worlds_list)
        b(wx.EVT_LISTBOX, lambda e: self.genre_picked(), self.genres)
        b(wx.EVT_CHOICE, lambda e: self.lock_rating(), self.edu)
        b(wx.EVT_CHOICE, lambda e: self.lock_rating(), self.rating)
        b(wx.EVT_CHOICE, lambda e: self.hero_changed(), self.cloak)
        b(wx.EVT_BUTTON, lambda e: self.next(), X("ng_next"))
        b(wx.EVT_BUTTON, lambda e: self.back(), X("ng_back"))
        for k, btn in self.d.items():
            b(wx.EVT_BUTTON, lambda e, k=k: self.roll(k), btn)
        for k, t in self.f.items():
            t.Bind(wx.EVT_TEXT, lambda e, k=k: self.changed(k))
            t.Bind(wx.EVT_TEXT_ENTER, lambda e, k=k: self.entered(k))
        self.art.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        self.art.Bind(wx.EVT_PAINT, lambda e: win.paint_rows(self.art, self.frames, self.fw, self.fh, ("ng", self.key), self.pose(win.tick)))
        self.art.Bind(wx.EVT_SIZE, lambda e: (self.art.Refresh(False), e.Skip()))
        self.key = 0

    # -------------------------------------------------------------- open / state
    def open(self, world: str | None) -> None:
        """A fresh forge (the TUI makes a new NewGameScreen each time), the title's world picked."""
        gd = Path(self.win.cfg.games_dir)
        self.worlds = title.worlds()
        self.packs = worldpack.list_packs(gd)
        self.legends = [h for h in legacy.hall(gd) if h.get("pack")]
        self.ids = self.worlds + ["edu", "own", "pack"]
        lb = self.worlds_list
        lb.Set([world_name(w) for w in self.worlds] + [EDU_TILE, OWN_TILE, PACK_TILE])
        lb.SetSelection(self.worlds.index(world) if world in self.worlds else 0)
        self.packs_list.Set([p.stem for p in self.packs] +
                            [f"✦ New Game+: {h['hero']}'s world ({h.get('world') or '?'})" for h in self.legends])
        for t in self.f.values():
            t.ChangeValue("")
        self.genres.SetSelection(wx.NOT_FOUND)
        self.edu.SetSelection(0)
        self.rating.SetSelection([v for v, _, _ in suggest.RATINGS].index("standard"))
        self.diff.SetSelection(difficulty.LEVELS.index(difficulty.DEFAULT))
        self.iron.SetValue(False)
        self.cloak.SetSelection(0)
        self.class_id = ""
        self.step, self.world = 0, self.worlds[lb.GetSelection()] if self.worlds else None
        self.msg("")
        self.world_highlighted()
        self.show_step()

    def choice(self) -> str:
        i = self.worlds_list.GetSelection()
        return self.ids[i] if i >= 0 else self.ids[0]

    def v(self, k: str) -> str:
        return self.f[k].GetValue().strip()

    def msg(self, t: str) -> None:
        self.X("ng_msg").SetLabel(t)

    def edu_mode(self) -> str:
        return forge.EDU_MODES[max(0, self.edu.GetSelection())][0] if self.choice() == "edu" else ""

    def pack(self):
        """(pack path, legend id) when "From a world pack" has a pick, else (None, "")."""
        i = self.packs_list.GetSelection()
        if self.choice() != "pack" or i < 0:
            return None, ""
        if i < len(self.packs):
            return self.packs[i], ""
        h = self.legends[i - len(self.packs)]
        return Path(self.win.cfg.games_dir) / legacy.D["dir"] / h["pack"], h["id"]

    def genre(self) -> str:
        p, mode = self.pack()[0], self.edu_mode()
        return f"world pack: {p.stem}" if p else self.v("own-genre") if self.choice() == "own" else \
            f"Educational ({mode})" if mode else world_name(self.world)

    # -------------------------------------------------------------- world step
    def world_highlighted(self) -> None:
        tid = self.choice()
        self.X("ng_own_row").Show(tid == "own")
        self.genres.Show(tid == "own")
        self.edu.Show(tid == "edu")
        self.packs_list.Show(tid == "pack" and bool(self.packs or self.legends))
        self.X("ng_hint").SetLabel(
            "Pick a genre below or type your own." if tid == "own" else
            ("Someone else's world, your own story: pick a pack below." if self.packs or self.legends else
             "No packs yet: put .lbworld files in your games/packs folder.") if tid == "pack" else
            "Out-of-the-box thinking: pick a mode below (rating: Standard or All ages)." if tid == "edu" else
            title.hint(tid))
        if tid not in ("own", "pack"):
            self.world = forge.EDU_WORLD if tid == "edu" else tid
        self.lock_rating()
        self.pages[0].Layout()
        self.hero_changed()

    def world_picked(self) -> None:
        tid = self.choice()
        (self.f["own-genre"].SetFocus() if tid == "own" else self.edu.SetFocus() if tid == "edu"
         else self.packs_list.SetFocus() if tid == "pack" else self.next())

    def genre_picked(self) -> None:
        i = self.genres.GetSelection()
        e = self.genre_ids[i] if i >= 0 else None
        if e:
            self.f["own-genre"].SetValue(e["text"])        # fires EVT_TEXT -> the lens hero
            self.f["own-genre"].SetInsertionPointEnd()

    def lock_rating(self) -> None:
        """educational-genre.md: Educational never runs Mature 18+ (kids mode suggests All ages)."""
        mode, vals = self.edu_mode(), [v for v, _, _ in suggest.RATINGS]
        if mode == "kids":
            self.rating.SetSelection(vals.index("all-ages"))
        elif mode and vals[self.rating.GetSelection()] == "mature-18":
            self.rating.SetSelection(vals.index("standard"))

    # -------------------------------------------------------------- YOUR HERO
    def changed(self, k: str) -> None:
        if k in ("own-genre", "hero-name", "hero-role", "hero-age", "hero-look"):
            self.hero_changed()

    def hero_changed(self) -> None:
        """The forge hero (ForgeHero.lpc_spec): the hero words' spec, else the genre lens's hero, else the world's."""
        name, role, age, look = (self.v(k) for k in ("hero-name", "hero-role", "hero-age", "hero-look"))
        self.X("ng_hero_name").SetLabel(name or "YOUR HERO")
        self.X("ng_hero_role").SetLabel(" · ".join(x for x in (role, age) if x) or " ")
        self.X("ng_hero").Layout()
        sp, acc = None, None
        if lpc.available():
            words = [x for x in (look, role, f"age: {age}" if age else "") if x]
            tid = self.choice()
            lens = lpc_words.lens_of(self.v("own-genre")) if tid == "own" else "educational" if tid == "edu" else None
            lh = lpc_words.lens_hero(lens) or {}
            acc = lh.get("accent")
            sp = (lpc_words.spec("forge", "@protagonist", words, None, (), (world_name(self.world),)) if words else None) \
                or lh.get("spec") or lpc_words.heroes().get(self.world, {}).get("spec")
        if sp:
            fig = lpc_words.figure(sp)
            frames = [list(fig), list(fig.down)]
            sw = forge.SWATCHES[max(0, self.cloak.GetSelection())][1]
            if sw:   # the cloak swatch (ForgeHero.render): the accent's hue -> the swatch, per frame
                frames = [forge.swap(f, forge.cloak_hue(self.world, f, acc), sw) for f in frames]
            self.frames, self.fw, self.fh = self.win.crop(frames)
        else:
            self.frames, self.fw, self.fh = [], 0, 0
        self.key += 1
        self.art.Refresh(False)

    def pose(self, tick: int) -> int:
        """The breathing pose (ForgeHero: down for 10 of every 48 frames)."""
        return 1 if tick % 48 < 10 else 0

    # -------------------------------------------------------------- dice (new-game-dice.md)
    def roll(self, k: str) -> None:
        if k == "world":
            pool = [w for w in self.worlds if w != self.choice()] or self.worlds
            self.worlds_list.SetSelection(self.worlds.index(random.choice(pool)))
            self.world_highlighted()
            return
        if k == "rating":
            locked = self.edu_mode()
            vals = [v for v, _, _ in suggest.RATINGS]
            self.rating.SetSelection(vals.index(random.choice([v for v in vals if not (locked and v == "mature-18")])))
            return
        if k in self.busy:
            return
        cfg = self.win.cfg
        if not suggest.configured(cfg):
            self.msg(suggest.NOT_CONFIGURED)
            return
        r = self.result()
        filled = {x: self.v(x) for x in suggest.FIELDS}
        self.busy.add(k)
        self.f[k].Disable()
        self.d[k].SetLabel("…")
        if self.win.fake:
            self.win.fake.arm_dice(k)

        def work():
            try:
                text, err = suggest.suggest(cfg, k, r["genre"], r["rating"], filled, self.v(k)), ""
            except Exception as e:   # noqa: BLE001 - one line for the message row
                text, err = "", str(e) or type(e).__name__
            wx.CallAfter(self.rolled, k, text, err)
        threading.Thread(target=work, daemon=True).start()

    def rolled(self, k: str, text: str, err: str) -> None:
        self.busy.discard(k)
        self.f[k].Enable()
        self.d[k].SetLabel("⚄")
        if err:
            self.msg(err if err == suggest.NOT_CONFIGURED else f"Dice: {err}")
        else:
            self.f[k].SetValue(text)
            self.f[k].SetInsertionPointEnd()
        self.win.ng_rolled()

    # -------------------------------------------------------------- steps
    def entered(self, k: str) -> None:
        """Enter = the next text field of this step, then the next step (NewGameScreen.on_input_submitted)."""
        fs = PAGE_FIELDS[self.step]
        i = fs.index(k) if k in fs else len(fs)
        self.f[fs[i + 1]].SetFocus() if i + 1 < len(fs) else self.next()

    def next(self) -> None:
        if self.step == 0 and self.choice() == "own" and not self.v("own-genre"):
            self.msg("Describe your world first.")
            self.f["own-genre"].SetFocus()
            return
        if self.step == 0 and self.choice() == "pack" and self.pack()[0] is None:
            self.msg("Pick a world pack first." if self.packs else "No world packs found in games/packs.")
            return
        if self.step == len(STEPS) - 1:
            self.begin()
            return
        self.step += 2 if self.step == 0 and self.pack()[0] else 1   # a pack brings its own campaign
        self.show_step()

    def back(self) -> None:
        if self.step == 0:
            self.win.show_title()
            return
        self.step -= 2 if self.step == 2 and self.pack()[0] else 1
        self.show_step()

    def show_step(self, step: int | None = None) -> None:
        if step is not None:
            self.step = step
        self.msg("")
        for i, p in enumerate(self.pages):
            p.Show(i == self.step)
        self.X("ng_steps").SetLabel("  ━━  ".join(
            f"{'◆' if i <= self.step else '◇'} {n.upper()}" for i, n in enumerate(STEPS)) + f"      STEP {self.step + 1}/{len(STEPS)}")
        self.X("ng_next").SetLabel("Begin" if self.step == len(STEPS) - 1 else "Next")
        if self.step == 2:
            self.fill_classes()
        if self.step == 3:
            self.card.DeleteAllItems()
            for i, (k, val) in enumerate(self.summary_rows()):
                self.card.InsertItem(i, k)
                self.card.SetItem(i, 1, val)
        self.pane.Layout()
        first = {0: self.worlds_list, 1: self.f["camp-name"], 2: self.f["hero-name"], 3: self.X("ng_next")}[self.step]
        first.SetFocus()

    def fill_classes(self) -> None:
        """class-bestiary-catalogues.md: the Class pick reskinned for the genre (the pick survives a genre change)."""
        old = self.class_id_now()
        self.cards = catalog.classes_for(self.genre())
        self.cls.Set([f"{catalog.own_label()} — or type a role above"] +
                     [c["name"] if c["name"] == c["base"] else f"{c['name']} ({c['base'].lower()})" for c in self.cards])
        ids = [c["id"] for c in self.cards]
        self.cls.SetSelection(ids.index(old) + 1 if old in ids else 0)

    def class_id_now(self) -> str:
        i = self.cls.GetSelection()
        return self.cards[i - 1]["id"] if i > 0 and i - 1 < len(getattr(self, "cards", [])) else self.class_id

    def class_text(self) -> str:
        cid = self.class_id_now()
        c = catalog.class_for(self.genre(), cid) if cid else None
        return catalog.class_text(c) if c else ""

    # -------------------------------------------------------------- result (NewGameScreen.result)
    def result(self) -> dict:
        own, (pack, legend), mode = self.choice() == "own", self.pack(), self.edu_mode()
        return {
            "pack": str(pack) if pack and not legend else None,
            "ng_plus": legend,
            "ironman": self.iron.GetValue(),
            "world": None if own or pack else self.world,
            "genre": self.genre(),
            "educational_mode": mode,
            "campaign": self.v("camp-name"),
            "rating": engine_native.clamp_rating({
                "genre_lens": "educational" if mode else "", "educational_mode": mode,
                "content_rating": suggest.RATINGS[max(0, self.rating.GetSelection())][0]}),
            "difficulty": difficulty.LEVELS[max(0, self.diff.GetSelection())],
            "pitch": self.v("pitch"),
            "hero_name": self.v("hero-name"), "hero_role": self.v("hero-role"), "hero_age": self.v("hero-age"),
            "hero_look": self.v("hero-look"), "hero_personality": self.v("hero-personality"),
            "hero_goal": self.v("hero-goal"), "hero_class": self.class_text(),
            "cloak": forge.SWATCHES[self.cloak.GetSelection()][0] if self.cloak.GetSelection() > 0 else "", "art": [],
        }

    def summary_rows(self) -> list[tuple[str, str]]:
        r = self.result()
        return [("World", r["genre"]), ("Campaign", r["campaign"]), ("Rating", suggest.rating_text(r["rating"])),
                ("Difficulty", difficulty.D["levels"][difficulty.level_of(r["difficulty"])]["label"]
                 + ("  ·  IRONMAN" if r["ironman"] else "")),
                ("Pitch", r["pitch"]), ("Hero", r["hero_name"]), ("Role", r["hero_role"]), ("Age", r["hero_age"]),
                ("Look", r["hero_look"]), ("Personality", r["hero_personality"]), ("Wants", r["hero_goal"]),
                ("Class", r["hero_class"])] + ([("Cloak", r["cloak"])] if r["cloak"] else [])

    def begin(self) -> None:
        """title._new_done: New Game+ / a pack unwraps only now (a cancelled New Game leaves nothing behind)."""
        r = self.result()
        gd = Path(self.win.cfg.games_dir)
        if r["ng_plus"]:
            x = legacy.ng_plus(gd, r["ng_plus"])
            if "error" in x:
                self.msg(f"Could not start New Game+: {x['error']}")
                return
            r["pack_game"] = Path(x["game"]).name
        elif r["pack"]:
            try:
                r["pack_game"] = worldpack.unpack(Path(r["pack"]), gd).name
            except (OSError, ValueError) as e:
                self.msg(f"Could not load that world pack: {e}")
                return
        self.win.start_new(r)

    # -------------------------------------------------------------- --ng (scripted runs: shots, tests)
    def apply(self, spec: dict) -> list[str]:
        """--ng "world=wuxia;camp-name=...;step=2;roll=pitch": pick, fill, go to a step; -> the fields to roll.
        world=pack;pack=<file stem>: From a world pack, that pack (tests: lorebound-test-world)."""
        if spec.get("world") in self.ids or spec.get("world") in self.worlds:
            self.worlds_list.SetSelection(self.ids.index(spec["world"]))
            self.world_highlighted()
        if "pack" in spec:
            self.packs_list.SetStringSelection(spec["pack"])
        for k in suggest.FIELDS:
            if k in spec:
                self.f[k].SetValue(spec[k])
        if "cloak" in spec:
            self.cloak.SetSelection([n for n, _ in forge.SWATCHES].index(spec["cloak"]))
            self.hero_changed()
        if "rating" in spec:
            self.rating.SetSelection([v for v, _, _ in suggest.RATINGS].index(spec["rating"]))
        if "ironman" in spec:
            self.iron.SetValue(spec["ironman"] == "1")
        if "step" in spec:
            self.show_step(int(spec["step"]))
        return [x for x in spec.get("roll", "").split(",") if x]
