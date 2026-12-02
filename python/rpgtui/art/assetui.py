"""Player assets, Phase 2 UI (docs/features/player-assets.md "Input UI"): the 📌 pin + the import dialog, and the
small art helpers the views use. Twin of rust/src/art/assetui.rs.

ImportDialog(game_dir, tag, target): Browse… (native Open dialog, worker thread) | a path / http(s) link box (enter
loads; a dropped / pasted existing image path loads by itself) | Paste image (ctrl+v) -> the picture is converted
for the tag's size off the UI thread -> live preview (half-blocks, + Sixel when HD is on) re-made when the tag
changes -> Accept writes the library (an entry with the same tag + target is replaced in place) | Remove | Cancel.
Dismisses with "saved" / "removed" / None. game_dir None (New Game: no campaign folder yet) = pending mode: Accept
dismisses with {"asset", "tag", "target", "caption", "source"} (+ "look", "who"); the app writes it on the campaign's
first save (flush_pending).
lpc-look.md: a hero / npc / outfit picture is never stored as pixels: it becomes LOOK rows (the nearest LPC parts and
colours, lpc_look.from_picture), previewed on the LPC figure. A weapon / worn item keeps its pixels as the bag icon and
also gets an item:<slug> LOOK row (how it looks when wielded / worn).

Check: the end-test script + test world pack (HANDOFF)
"""
from __future__ import annotations

from pathlib import Path

from rich.style import Style
from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, Select, Static

from . import assetlib, lpc_look, pixelate, sixel
from ..ui import theme
from .pixel_scene import fit, grid_rich
from ..ui.stage import asset_px
from ..core.store import P

TAGS = ("hero", "outfit:head", "outfit:torso", "outfit:legs", "outfit:cloak", "item", "weapon", "background",
        "scene", "npc", "skill")
PIN = "📌"
PV_W, PV_H = 44, 12          # preview content: cells x rows
LOOK_KINDS = ("hero", "npc", "outfit")          # lpc-look.md: pictures that become LOOK rows only (no pixels)
WORN_KINDS = ("weapon", "item")                 # pixels for the bag + an item:<slug> LOOK row when LPC can wear it


# ---------------------------------------------------------------- art helpers
def half_lines(px: list[list], panel: str) -> list[Text]:
    """Pixel rows (rgb | None) -> one Text per cell row (`▀`, transparent = `panel`), like views.art_lines."""
    out = []
    for y in range(0, len(px) - 1, 2):
        t = Text(no_wrap=True)
        for top, bot in zip(px[y], px[y + 1]):
            t.append("▀", Style(color=panel if top is None else "#%02x%02x%02x" % top,
                                bgcolor=panel if bot is None else "#%02x%02x%02x" % bot))
        out.append(t)
    return out


def find_art(game_dir, kinds: tuple[str, ...], keys) -> dict | None:
    """First stored asset of these kinds for any of these targets (kinds outer, keys inner) -> the asset."""
    if game_dir is None:
        return None
    for kind in kinds:
        for k in keys:
            if k and (e := assetlib.find(game_dir, kind, k)):
                return assetlib.load(game_dir, e["id"])
    return None


def item_art(game_dir, name: str) -> dict | None:
    return find_art(game_dir, ("item", "weapon"), [name])


def skill_art(game_dir, node: dict) -> dict | None:
    return find_art(game_dir, ("skill",), [node.get("node", ""), node.get("name", "")])


def beside(art: list[Text], text: Text, width: int) -> Text:
    """Art block on the left, `text` (re-wrapped) to its right."""
    aw = art[0].cell_len if art else 0
    tw = max(4, width - aw - 1)
    lines = []
    for ln in text.split("\n"):
        lines += ln.wrap(theme_console(), tw) or [Text("")]
    out = []
    for k in range(max(len(art), len(lines))):
        t = Text(no_wrap=True)
        t.append_text(art[k] if k < len(art) else Text(" " * aw))
        t.append(" ")
        if k < len(lines):
            t.append_text(lines[k])
        out.append(t)
    return Text("\n").join(out)


def theme_console():
    from rich.console import Console
    return Console(width=200)


def flush_pending(game_dir, pending: list[dict]) -> int:
    """New Game imports held in memory -> the campaign's library / LOOK.md, once its folder exists. -> how many."""
    n = 0
    while pending:
        p = pending.pop(0)
        if p.get("asset"):
            assetlib.add(game_dir, p["asset"], p["tag"], p["target"], p["caption"], p["source"])
        if p.get("look"):
            save_look(game_dir, p.get("who", "hero"), p["look"])
        n += 1
    return n


def save_look(game_dir, who: str, rows: dict) -> None:
    """Merge LOOK rows (a picture's) into the character's saved ones."""
    lpc_look.save(game_dir, who, {**lpc_look.load(game_dir).get(who, {}), **rows})


def who_for(tag: str, target: str) -> str:
    if tag.split(":")[0] != "npc":
        return "hero"
    return lpc_look.npc_key(target)


# ---------------------------------------------------------------- widgets
class PinButton(Static):
    """The 📌 pin: a click runs the screen's (or app's) import_art action."""

    DEFAULT_CSS = "PinButton { width: auto; height: 1; background: $lb-panel-hi; color: $lb-accent; }" \
                  "PinButton:hover { background: $lb-frame; }"

    def __init__(self, label: str = f" {PIN} art ", **kw):
        super().__init__(label, **kw)

    async def on_click(self) -> None:
        scr = self.screen
        await self.app.run_action("import_art", scr if hasattr(scr, "action_import_art") else None)


class Preview(Static):
    """The converted asset, fitted into the box (half-blocks); with HD on, the same at 2x as a Sixel on top."""

    def __init__(self, **kw):
        super().__init__("", **kw)
        self.asset: dict | None = None
        self.painter = sixel.Painter()

    def show_fig(self, spec: dict) -> None:
        """lpc-look.md: the LPC figure the picture's rows give, 1x from the head down (never scaled)."""
        from ..ui import hud
        from . import lpc_words
        self.asset = None
        self.painter.reset()
        w, h = self.content_size.width or PV_W, self.content_size.height or PV_H
        self.update(grid_rich(hud.portrait_crop(lpc_words.figure(spec), 2 * h, w)))

    def show(self, asset: dict | None, note: str = "") -> None:
        self.asset = asset
        self.painter.reset()
        if asset is None:
            self.update(Text(note or "no picture yet", style=theme.s("italic $lb-muted")))
            return
        w, h = self.content_size.width or PV_W, self.content_size.height or PV_H
        self.update(grid_rich(fit(asset_px(asset), w, h)))
        if sixel.CELL:
            self.call_after_refresh(self._hd)

    def _hd(self) -> None:
        r = self.content_region
        if self.asset is None or not r.width or self.screen is not self.app.screen:
            return
        px = fit(asset_px(self.asset), 2 * r.width, 2 * r.height)
        gw, gh = 2 * r.width, 4 * r.height                     # centred, like the half-block text
        x0, y0 = (gw - len(px[0])) // 4 * 2, (gh - len(px)) // 8 * 4
        grid = [[None] * gw for _ in range(gh)]
        for y, row in enumerate(px):
            grid[y0 + y][x0:x0 + len(row)] = row
        sixel.write(self.app, self.painter.paint(r.x, r.y, grid, sixel.edges(2 * r.width, sixel.CELL[0], 2),
                                                 sixel.edges(4 * r.height, sixel.CELL[1], 4)))


class ImportDialog(ModalScreen):
    DEFAULT_CSS = f"""
    ImportDialog {{ align: center middle; background: $lb-bg 60%; }}
    #impbox {{ width: 92; max-width: 100%; height: auto; max-height: 100%; }}
    #imp-src-row, #imp-btns {{ height: 3; }}
    #imp-src {{ width: 1fr; }}
    #imp-src-row Button {{ margin-left: 1; }}
    #imp-msg {{ height: 1; color: $lb-muted; }}
    #imp-mid {{ height: {PV_H + 2}; }}
    #imp-fields {{ width: 36; }}
    #imp-fields Label {{ height: 1; color: $lb-accent; text-style: bold; }}
    #imp-preview {{ width: {PV_W + 4}; height: {PV_H + 2}; margin-left: 1; content-align: center middle; }}
    #imp-btns {{ align-horizontal: right; }}
    #imp-btns Button {{ margin-left: 2; }}
    """
    BINDINGS = [Binding("escape", "cancel", show=False), Binding("ctrl+v", "paste_image", show=False, priority=True),
                Binding("ctrl+o", "browse", show=False, priority=True)]

    def __init__(self, game_dir, tag: str = "background", target: str = "", pending: bool = False,
                 spec: dict | None = None):
        """spec = the character the picture dresses (the forge's hero; else read from the save when needed)."""
        super().__init__()
        self.spec0, self.rows = spec, {}
        self.game_dir = P(game_dir) if game_dir else None
        self.pending = pending or self.game_dir is None
        self.tag0, self.target0 = tag, target
        self.pic = None
        self.source = "file"
        self.asset: dict | None = None
        self.seq = 0                          # only the newest conversion lands
        self.autocap = ""                     # the caption filled in from a stored entry (not typed)

    def compose(self) -> ComposeResult:
        tags = TAGS if self.tag0 in TAGS else TAGS + (self.tag0,)
        with Vertical(id="impbox", classes="window") as box:
            box.border_title = f"{PIN} IMPORT ART"
            box.border_subtitle = "enter load · ctrl+v paste image · esc cancel"
            with Horizontal(id="imp-src-row"):
                yield Input(placeholder="drop / paste an image path, or an http(s) image link + enter", id="imp-src")
                yield Button("Browse…", id="imp-browse")
                yield Button("Paste image", id="imp-paste")
            yield Static("Pick a picture: it is pixelated here, on this PC.", id="imp-msg")
            with Horizontal(id="imp-mid"):
                with Vertical(id="imp-fields"):
                    yield Label("tag")
                    yield Select([(t, t) for t in tags], value=self.tag0, allow_blank=False, id="imp-tag")
                    yield Label("target (what it belongs to)")
                    yield Input(self.target0, placeholder="place / item / npc id / node", id="imp-target")
                    yield Label("caption (the GM may mention it)")
                    yield Input(placeholder="optional, e.g. wolf-head banners", id="imp-caption")
                pv = Preview(id="imp-preview", classes="window")
                pv.border_title = "PREVIEW"
                yield pv
            with Horizontal(id="imp-btns"):
                yield Button("Remove", id="imp-remove", variant="error")
                yield Button("Cancel", id="imp-cancel")
                yield Button("Accept", id="imp-accept", variant="primary")

    def on_mount(self) -> None:
        self.query_one(Preview).show(None)
        self._sync_existing()
        self.query_one("#imp-src", Input).focus()

    # --- state
    def tag(self) -> str:
        return str(self.query_one("#imp-tag", Select).value)

    def target(self) -> str:
        return self.query_one("#imp-target", Input).value.strip()

    def existing(self) -> dict | None:
        if self.pending or self.game_dir is None:
            return None
        try:
            tag, target = assetlib.parse_tag(self.tag(), self.target())
        except ValueError:
            return None
        return assetlib.find(self.game_dir, tag, target)

    def _sync_existing(self) -> None:
        e = self.existing()
        self.query_one("#imp-remove").display = e is not None
        self.query_one("#imp-preview").border_subtitle = f"saved: {e['id']}" if e else ""
        cap = self.query_one("#imp-caption", Input)
        if cap.value in ("", self.autocap):  # the stored caption follows the tag + target unless the player typed
            cap.value = self.autocap = e["caption"] if e else ""
        if self.pic is None:                # nothing picked yet: show what is stored for this tag + target
            self.query_one(Preview).show(assetlib.load(self.game_dir, e["id"]) if e else None)

    def msg(self, text: str, style: str = "$lb-muted") -> None:
        self.query_one("#imp-msg", Static).update(Text(text, style=theme.s(style)))

    # --- inputs
    def on_button_pressed(self, e: Button.Pressed) -> None:
        bid = e.button.id
        if bid == "imp-browse":
            self.action_browse()
        elif bid == "imp-paste":
            self.action_paste_image()
        elif bid == "imp-accept":
            self.accept()
        elif bid == "imp-remove":
            self.remove_art()
        else:
            self.dismiss(None)

    def action_cancel(self) -> None:
        self.dismiss(None)

    def action_browse(self) -> None:
        self.msg("Choose an image in the window that opened…")

        def pick():
            path = pixelate.pick_file()
            self.app.call_from_thread(self._picked, path)
        self.run_worker(pick, thread=True, group="browse", exclusive=True)

    def _picked(self, path: str | None) -> None:
        if path:
            self.query_one("#imp-src", Input).value = path
            self.load("file", path)
        else:
            self.msg("No file chosen.")

    def action_paste_image(self) -> None:
        self.load("clipboard", "")

    @staticmethod
    def clean_src(v: str) -> str:
        v = v.strip()
        if v.startswith("& "):                       # PowerShell drag-drop: & 'C:\x.png'
            v = v[2:].strip()
        return v.strip("\"'").strip()

    def on_input_submitted(self, e: Input.Submitted) -> None:
        if e.input.id == "imp-src":
            v = self.clean_src(e.value)
            if v.lower().startswith(("http://", "https://")):
                self.load("url", v)
            elif v:
                self.load("file", v)
        elif e.input.id == "imp-caption":
            self.accept()

    def on_input_changed(self, e: Input.Changed) -> None:
        if e.input.id == "imp-src":                  # a dropped / pasted path loads by itself
            v = self.clean_src(e.value)
            if v.lower().endswith(pixelate.IMAGE_EXTS) and Path(v).is_file():
                self.load("file", v)
        elif e.input.id == "imp-target":
            self._sync_existing()

    def on_select_changed(self, e: Select.Changed) -> None:
        self._sync_existing()
        self.convert()

    # --- work (never on the UI thread)
    def load(self, kind: str, arg: str) -> None:
        self.msg("downloading…" if kind == "url" else "reading the picture…", "$lb-accent")

        def run():
            try:
                if kind == "url":
                    pic, src = pixelate.from_url(arg), pixelate.source_for_url(arg)
                elif kind == "clipboard":
                    pic, src = pixelate.from_clipboard(), "clipboard"
                    if pic is None:
                        raise ValueError("the clipboard holds no image")
                else:
                    pic, src = pixelate.from_path(arg), "file"
                err = ""
            except Exception as ex:                 # noqa: BLE001 - every failure is a message, never a crash
                pic, src, err = None, "", str(ex) or type(ex).__name__
            self.app.call_from_thread(self._loaded, pic, src, err)
        self.run_worker(run, thread=True, group="load", exclusive=True)

    def _loaded(self, pic, src: str, err: str) -> None:
        if err:
            self.msg(f"⚠ {err}", "$lb-bad")
            return
        self.pic, self.source = pic, src
        self.convert()

    def base_spec(self, who: str) -> dict | None:
        """The character the picture dresses: the given spec, else the save's (worker thread: the index sync)."""
        if self.spec0 is not None or self.game_dir is None:
            return self.spec0
        from ..ui import stage
        return stage.look_spec(self.game_dir, "@protagonist" if who == "hero" else who)

    def convert(self) -> None:
        if self.pic is None:
            return
        self.seq += 1
        seq, pic, tag, target = self.seq, self.pic, self.tag(), self.target()
        kind, caption = tag.split(":")[0], self.query_one("#imp-caption", Input).value
        self.msg("matching LPC parts…" if kind in LOOK_KINDS else "pixelating…", "$lb-accent")

        def run():
            a = rows = sp = None
            try:
                if kind not in LOOK_KINDS:
                    a = pixelate.convert(pic, assetlib.TARGET_OF[kind])
                if kind in LOOK_KINDS + WORN_KINDS:
                    sp = self.base_spec(who_for(tag, target))
                    rows = lpc_look.from_picture(pic, tag, target, caption, sp) if sp else {}
                    if sp and rows:
                        sp = lpc_look.dress(sp, [{"name": target}] if kind in WORN_KINDS else [], rows)
                err = ""
            except Exception as ex:                 # noqa: BLE001
                err = str(ex) or type(ex).__name__
            self.app.call_from_thread(self._converted, seq, a, err, rows or {}, sp)
        self.run_worker(run, thread=True, group="convert")

    def _converted(self, seq: int, asset: dict | None, err: str, rows: dict | None = None, spec: dict | None = None) -> None:
        if seq != self.seq:
            return
        self.asset, self.rows = asset, rows or {}
        if self.rows and spec and asset is None:
            self.query_one(Preview).show_fig(spec)
        else:
            self.query_one(Preview).show(asset, err)
        if err:
            self.msg(f"⚠ {err}", "$lb-bad")
        elif asset is None and not self.rows:
            self.msg("⚠ no colours to match in that picture", "$lb-bad")
        elif asset is None:
            self.msg(f"LPC look: {', '.join(k for k in self.rows)} — Accept saves it (/look adjusts)", "$lb-good")
        else:
            self.msg(f"{asset['w']}x{asset['h']} {asset['kind']} ready" + (" + its LPC look" if self.rows else "")
                     + " — Accept saves it", "$lb-good")

    # --- results
    def accept(self) -> None:
        kind = self.tag().split(":")[0]
        if kind in LOOK_KINDS:                      # lpc-look.md: LOOK rows, no pixels
            if not self.rows:
                self.msg("Pick a picture first." if self.pic is None else "still matching…", "$lb-bad")
                return
            who = who_for(self.tag(), self.target())
            if self.pending:
                self.dismiss({"asset": None, "tag": self.tag(), "target": self.target(), "caption": "",
                              "source": self.source, "look": self.rows, "who": who})
                return
            try:
                save_look(self.game_dir, who, self.rows)
            except OSError as ex:
                self.msg(f"⚠ {ex}", "$lb-bad")
                return
            self.app.notify(f"{PIN} saved as the LPC look of {who} — /look adjusts it", timeout=4)
            self.dismiss("saved")
            return
        if self.asset is None:
            self.msg("Pick a picture first.", "$lb-bad")
            return
        want = assetlib.TARGET_OF[kind]
        if self.asset["kind"] != want:              # tag changed while converting
            self.msg("still pixelating…", "$lb-accent")
            return
        cap = self.query_one("#imp-caption", Input).value.strip()
        try:
            tag, target = assetlib.parse_tag(self.tag(), self.target())
        except ValueError as ex:
            self.msg(f"⚠ {ex}", "$lb-bad")
            return
        if self.pending:
            self.dismiss({"asset": self.asset, "tag": tag, "target": target, "caption": cap, "source": self.source,
                          "look": self.rows, "who": "hero"})
            return
        e = self.existing()
        try:
            if e:
                assetlib.replace(self.game_dir, e["id"], self.asset, cap, self.source)
            else:
                assetlib.add(self.game_dir, self.asset, tag, target, cap, self.source)
            if self.rows:                           # a weapon / worn item: how it looks in the hero's hands
                save_look(self.game_dir, "hero", self.rows)
        except OSError as ex:
            self.msg(f"⚠ {ex}", "$lb-bad")
            return
        self.app.notify(f"{PIN} {tag}{' · ' + target if target else ''} saved to this campaign's art", timeout=4)
        self.dismiss("saved")

    def remove_art(self) -> None:
        e = self.existing()
        if e and assetlib.remove(self.game_dir, e["id"]):
            self.app.notify(f"{PIN} {e['tag']} · {e['target']} removed", timeout=4)
            self.dismiss("removed")
