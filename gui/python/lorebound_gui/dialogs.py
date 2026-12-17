"""The two XRC dialogs (gui/ui/main.xrc): SETTINGS (settings_dlg) and IMPORT PICTURE (import_dlg).

Settings = the TUI's ctrl+s (rpgtui ui/screens.SettingsScreen): the same fields, the same defaults, the same
Config.save (~/.rpgtui/config.json; API keys sealed with DPAPI there, as the TUI keeps them, nowhere else). The
terminal-only rows (pixels, pixel detail, mouse) keep their values. Offline fake (--fake): nothing is written.
Import = the TUI's pin / ctrl+o (art/assetui.ImportDialog): a file, a link or the clipboard -> pixelate (a hero / npc /
outfit picture -> LOOK rows on the LPC figure, no pixels) -> preview -> Accept writes the campaign's art library.
Twin: gui/rust/src/dialogs.rs (same rows, same messages, same writes)."""
import wx
import wx.xrc as xrc

from rpgtui.art import assetlib, assetui, lpc_look, pixelate
from rpgtui.core import hw
from rpgtui.core.config import Config, DEFAULT_ANTHROPIC_MODEL, DEFAULT_BEDROCK_MODEL, OPENAI_PRESETS, switch_on, turn_mode
from rpgtui.memory.memory import APP
from rpgtui.social import crew
from rpgtui.ui import stage

from . import title

POSES = ("front", "side", "attack")
GAP = 8                  # px between the figures


def figures(figs: list[tuple[str, dict]], pose: int, bg) -> tuple[list, str, list[str]]:
    """LPC figures side by side at 1x, one pose (lookui FigView): (rows, the pose label, the labels). Each figure's
    name in the 5x7 font over it. The crop is the union of every pose of every figure, so nothing jumps."""
    sets = [dict(lpc_look.poses(sp)) for _, sp in figs]
    labels = [lab for lab in POSES if any(lab in s for s in sets)]
    if not labels:
        return [], "", []
    lab = labels[pose % len(labels)]
    frames = [s.get(lab) or s["side"] for s in sets]
    n = lpc_look.D["canvas"]
    pxs = lpc_look.crop(frames + [f for s in sets for f in s.values()], n, n)[:len(frames)]
    fw, fh = len(pxs[0][0]), len(pxs[0])
    head = 10 if any(name for name, _ in figs) else 0
    w = fw * len(pxs) + GAP * (len(pxs) - 1)
    img = [[bg] * w for _ in range(fh + head)]
    for i, ((name, _), px) in enumerate(zip(figs, pxs)):
        x0 = i * (fw + GAP)
        for y, row in enumerate(px):
            for x, p in enumerate(row):
                if p is not None:
                    img[head + y][x0 + x] = p
        cut = name.upper()[:max(1, (fw + GAP) // 6)]
        title.text(img, x0 + max(0, (fw - len(cut) * 6) // 2), 1, cut, title.CREAM)
    return img, lab, labels

PROVIDERS = [("anthropic", "Anthropic Claude  (your API key)"), ("bedrock", "AWS Bedrock  (your AWS account)"),
             ("openai", "OpenAI-compatible  (OpenAI, Gemini, Mistral, local…)")]
FFX = [("on", "On"), ("off", "Off")]


def load(win, name: str):
    dlg = win.res.LoadDialog(win.frame, name)
    win.skin_xrc(dlg)
    return dlg


# ------------------------------------------------------------------ SETTINGS
def settings(win) -> bool:
    """Show Settings; True = saved (the window then restarts nothing: the next engine reads the new config)."""
    dlg = load(win, "settings_dlg")
    X = lambda n: xrc.XRCCTRL(dlg, n)  # noqa: E731
    c = Config.load()          # what config.json holds (the window's copy may be the --fake / --games one)
    rows = {"turn": APP["settings"], "crew": APP["crew_sizes"], "len": APP["scene_lengths"], "ffx": FFX, "profile": hw.CHOICES}
    X("st_provider").Set([lab for _, lab in PROVIDERS])
    X("st_provider").SetSelection(next((i for i, (k, _) in enumerate(PROVIDERS) if k == c.provider), 0))
    X("st_preset").Set(["custom"] + list(OPENAI_PRESETS))
    X("st_preset").SetSelection(next((i + 1 for i, u in enumerate(OPENAI_PRESETS.values()) if u == c.base_url), 0))
    for k, v in (("turn", turn_mode(c)), ("crew", crew.size(c)), ("len", crew.scene_length(c)),
                 ("ffx", "on" if switch_on(c.feedback_fx) else "off"), ("profile", hw.choice(c))):
        X("st_" + k).Set([lab for _, lab in rows[k]])
        X("st_" + k).SetSelection(next((i for i, (val, _) in enumerate(rows[k]) if val == v), 0))
    for n, v in (("model", c.model), ("api_key", c.anthropic_api_key), ("aws_region", c.aws_region),
                 ("aws_key", c.aws_access_key_id), ("aws_secret", c.aws_secret_access_key), ("base_url", c.base_url),
                 ("openai_key", c.openai_api_key), ("ollama_ctx", str(c.ollama_num_ctx or "")), ("games", c.games_dir),
                 ("json_model", c.json_model), ("alias", c.player_alias)):
        X("st_" + n).ChangeValue(v)
    X("l_st_turn").SetLabel(APP["settings_label"].split("  ")[0])
    X("st_profile_line").SetLabel(hw.settings_line(c))
    X("st_msg").SetLabel("Offline fake GM: Save writes nothing." if win.fake else " ")

    def sync() -> None:
        p = PROVIDERS[X("st_provider").GetSelection()][0]
        for k in ("anthropic", "bedrock", "openai"):
            X("st_p_" + k).Show(p == k)
        dlg.Layout()
        dlg.Fit()

    def preset() -> None:
        i = X("st_preset").GetSelection()
        if i > 0:
            X("st_base_url").ChangeValue(list(OPENAI_PRESETS.values())[i - 1])

    def save() -> None:
        v = lambda n: X("st_" + n).GetValue().strip()  # noqa: E731
        pick = lambda k: rows[k][X("st_" + k).GetSelection()][0]  # noqa: E731
        c.provider = PROVIDERS[X("st_provider").GetSelection()][0]
        c.model = v("model") or {"bedrock": DEFAULT_BEDROCK_MODEL, "anthropic": DEFAULT_ANTHROPIC_MODEL}.get(c.provider, "")
        c.anthropic_api_key, c.aws_region, c.aws_access_key_id = v("api_key"), v("aws_region"), v("aws_key")
        c.aws_secret_access_key, c.base_url, c.openai_api_key = v("aws_secret"), v("base_url"), v("openai_key")
        c.ollama_num_ctx = int(v("ollama_ctx")) if v("ollama_ctx").isdigit() else 0
        c.games_dir = v("games") or c.games_dir
        c.turn_mode, c.crew, c.scene_length, c.feedback_fx = pick("turn"), pick("crew"), pick("len"), pick("ffx")
        c.json_model, c.player_alias = v("json_model"), v("alias")[:40]
        hw.set_choice(c, pick("profile"))
        if not c.is_ready():
            X("st_msg").SetLabel("Fill in the credentials (and model) for the chosen storyteller.")
            return
        if win.fake:
            X("st_msg").SetLabel("Offline fake GM: nothing written (run without --fake to save).")
            return
        try:
            c.save()
        except OSError as e:
            X("st_msg").SetLabel(f"Could not save: {e}")
            return
        dlg.EndModal(wx.ID_OK)

    dlg.Bind(wx.EVT_CHOICE, lambda e: sync(), X("st_provider"))
    dlg.Bind(wx.EVT_CHOICE, lambda e: preset(), X("st_preset"))
    dlg.Bind(wx.EVT_BUTTON, lambda e: save(), X("st_save"))
    dlg.Bind(wx.EVT_BUTTON, lambda e: dlg.EndModal(wx.ID_CANCEL), X("st_cancel"))
    sync()
    dlg.CentreOnParent()
    ok = dlg.ShowModal() == wx.ID_OK
    dlg.Destroy()
    if ok:
        win.settings_saved(c)
    return ok


# ------------------------------------------------------------------ IMPORT PICTURE
class Import:
    """One import: the picture, its conversion for the tag (asset pixels, or LOOK rows + the LPC figure they give)."""

    def __init__(self, win, tag: str, target: str):
        self.win, self.g = win, win.game_dir
        self.dlg = dlg = load(win, "import_dlg")
        self.X = lambda n: xrc.XRCCTRL(dlg, n)  # noqa: E731
        tags = list(assetui.TAGS)
        self.tags = tags if tag in tags else tags + [tag]
        self.X("imp_tag").Set(self.tags)
        self.X("imp_tag").SetSelection(self.tags.index(tag))
        self.X("imp_target").ChangeValue(target)
        self.pic, self.source, self.asset, self.rows, self.fig, self.typed = None, "file", None, {}, None, False
        self.px, self.key = [], 0
        pv = self.X("imp_preview")
        pv.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        pv.Bind(wx.EVT_PAINT, lambda e: win.paint_rows(pv, [self.px] if self.px else [], len(self.px[0]) if self.px else 0,
                                                       len(self.px), ("imp", self.key), 0))
        b = dlg.Bind
        b(wx.EVT_BUTTON, lambda e: self.browse(), self.X("imp_browse"))
        b(wx.EVT_BUTTON, lambda e: self.paste(), self.X("imp_paste"))
        b(wx.EVT_BUTTON, lambda e: self.accept(), self.X("imp_accept"))
        b(wx.EVT_BUTTON, lambda e: self.remove(), self.X("imp_remove"))
        b(wx.EVT_BUTTON, lambda e: dlg.EndModal(wx.ID_CANCEL), self.X("imp_cancel"))
        b(wx.EVT_CHOICE, lambda e: self.refresh(), self.X("imp_tag"))
        self.X("imp_src").Bind(wx.EVT_TEXT_ENTER, lambda e: self.load_text())
        self.X("imp_target").Bind(wx.EVT_TEXT, lambda e: self.refresh())
        self.X("imp_caption").Bind(wx.EVT_TEXT, lambda e: setattr(self, "typed", True))
        self.refresh()

    def tag(self) -> str:
        return self.tags[self.X("imp_tag").GetSelection()]

    def kind(self) -> str:
        return self.tag().split(":")[0]

    def say(self, text: str) -> None:
        self.X("imp_msg").SetLabel(text)
        self.dlg.Layout()

    def existing(self) -> dict | None:
        if self.kind() in assetui.LOOK_KINDS:
            return None
        try:
            t, g = assetlib.parse_tag(self.tag(), self.X("imp_target").GetValue().strip())
        except ValueError:
            return None
        return assetlib.find(self.g, t, "" if t.startswith("outfit") else g)

    def refresh(self) -> None:
        """Existing art for (tag, target) + the preview: the picture converted for this tag, else the stored art."""
        e, kind = self.existing(), self.kind()
        self.X("imp_remove").Show(e is not None)
        if not self.typed:
            self.X("imp_caption").ChangeValue(e["caption"] if e else "")
        self.asset, self.rows, self.fig = None, {}, None
        if self.pic is not None:
            with wx.BusyCursor():   # ponytail: converts on the UI thread (~0.1-1 s); a worker if big pictures lag
                try:
                    if kind not in assetui.LOOK_KINDS:
                        self.asset = pixelate.convert(self.pic, assetlib.TARGET_OF[kind])
                    if kind in assetui.LOOK_KINDS + assetui.WORN_KINDS:
                        target = self.X("imp_target").GetValue().strip()
                        who = assetui.who_for(self.tag(), target)
                        sp = stage.look_spec(self.g, "@protagonist" if who == "hero" else who)
                        if sp:
                            self.rows = lpc_look.from_picture(self.pic, self.tag(), target, self.X("imp_caption").GetValue(), sp)
                            if self.rows:
                                self.fig = lpc_look.dress(sp, [] if kind in assetui.LOOK_KINDS else [{"name": target}], self.rows)
                except Exception as ex:   # noqa: BLE001 - one line in the dialog, never a crash
                    self.say(f"⚠ {ex}")
            if self.asset is None and not self.rows:
                note = "⚠ no colours to match in that picture"
            elif self.asset is None:
                note = f"LPC look: {', '.join(self.rows)} — Accept saves it (Look adjusts)"
            else:
                note = f"{self.asset['w']}x{self.asset['h']} {self.asset['kind']} ready" + (" + its LPC look" if self.rows else "") + " — Accept saves it"
            self.say(f"loaded {self.pic.w}×{self.pic.h} · {self.source} · {note}")
        shown = self.asset or (assetlib.load(self.g, e["id"]) if e and self.pic is None else None)
        if self.fig is not None and self.asset is None:
            self.px = figures([("", self.fig)], 0, self.win.rgb("well"))[0]
        else:
            self.px = stage.asset_px(shown) if shown else []
        self.key += 1
        self.X("imp_preview").Refresh(False)
        self.dlg.Layout()

    def loaded(self, pic, src: str) -> None:
        self.pic, self.source = pic, src
        self.refresh()

    def load_text(self) -> None:
        v = assetui.ImportDialog.clean_src(self.X("imp_src").GetValue())
        if not v:
            self.say("type a file path or an image link first — or Browse… / Paste Image")
            return
        try:
            with wx.BusyCursor():
                if v.lower().startswith(("http://", "https://")):
                    self.loaded(pixelate.from_url(v), pixelate.source_for_url(v))
                else:
                    self.loaded(pixelate.from_path(v), "file")
        except Exception as ex:   # noqa: BLE001
            self.say(f"⚠ {ex}")

    def browse(self) -> None:
        exts = ";".join("*" + e for e in pixelate.IMAGE_EXTS)
        with wx.FileDialog(self.dlg, "Choose a picture", wildcard=f"Pictures ({exts})|{exts}",
                           style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST) as fd:
            if fd.ShowModal() == wx.ID_OK:
                self.X("imp_src").ChangeValue(fd.GetPath())
                self.load_text()

    def paste(self) -> None:
        try:
            pic = pixelate.from_clipboard()
        except Exception as ex:   # noqa: BLE001
            self.say(f"⚠ clipboard: {ex}")
            return
        if pic is None:
            self.say("no picture on the clipboard — paste a file path or link as text instead")
            return
        self.X("imp_src").ChangeValue("(clipboard image)")
        self.loaded(pic, "clipboard")

    def accept(self) -> None:
        if self.pic is None:
            self.say("load a picture first: Browse…, a path / link (Enter), or Paste Image")
            return
        tag, target, cap = self.tag(), self.X("imp_target").GetValue().strip(), self.X("imp_caption").GetValue().strip()
        try:
            if self.kind() in assetui.LOOK_KINDS:      # lpc-look.md: LOOK rows, no pixels
                if not self.rows:
                    self.say("⚠ no colours to match in that picture")
                    return
                who = assetui.who_for(tag, target)
                assetui.save_look(self.g, who, self.rows)
                msg = f"📌 saved as the LPC look of {who} — Look adjusts it"
            else:
                stored, tgt = assetlib.parse_tag(tag, target)
                e = self.existing()
                if e:
                    assetlib.replace(self.g, e["id"], pixelate.convert(self.pic, assetlib.TARGET_OF[stored.split(":")[0]]), cap, self.source)
                    msg = f"📌 art replaced · {stored}{' · ' + tgt if tgt else ''}"
                else:
                    assetlib.add(self.g, pixelate.convert(self.pic, assetlib.TARGET_OF[stored.split(":")[0]]), stored, tgt, cap, self.source)
                    msg = f"📌 art saved · {stored}{' · ' + tgt if tgt else ''}"
                if self.rows:                           # a weapon / worn item: how it looks in the hero's hands
                    assetui.save_look(self.g, "hero", self.rows)
        except (OSError, ValueError) as ex:
            self.say(f"⚠ {ex}")
            return
        self.win.status(msg)
        self.dlg.EndModal(wx.ID_OK)

    def remove(self) -> None:
        e = self.existing()
        if not e:
            self.say("no art saved for this tag + target yet")
            return
        assetlib.remove(self.g, e["id"])
        self.win.status(f"📌 art removed · {e['tag']} {e['target']}".rstrip())
        self.dlg.EndModal(wx.ID_OK)

    def run(self) -> bool:
        self.dlg.Fit()
        self.dlg.CentreOnParent()
        ok = self.dlg.ShowModal() == wx.ID_OK
        self.dlg.Destroy()
        return ok
