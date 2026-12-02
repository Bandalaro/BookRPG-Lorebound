"""INVENTORY (key i) full-screen view of the play screen + the shared skill-tree helpers (node detail, Grimoire text);
the SKILL TREE screen (key k) itself is ui/skilltree.py.
Spec: docs/features/inventory-and-skill-tree.md ("Views" + "App-side equipping"). Twin of rust/src/ui/views.rs.

Zero model calls here. The only write is charsheet.equip(); its change line goes to `on_change` (the app
queues it and prefixes it to the next player message). Data: charsheet.parse (re-read on every open).
Art: bagart (bag / item icons / slot glyphs) drawn at 2x, shown as half-blocks at half size (loaderart.shrink k=2: px picked, never averaged);
imported item art (32x32, icon 16x16; older 16 / 8) fit to the same cells.

Check: the end-test script + test world pack (HANDOFF).
"""
from __future__ import annotations

import textwrap
from functools import lru_cache
from pathlib import Path

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen, Screen
from textual.widget import Widget
from textual.widgets import OptionList, Static
from textual.widgets.option_list import Option

from ..art import assetlib, assetui, loaderart
from ..items import bagart, charsheet, loot
from . import hud, pointer, stage, theme
from ..art.loaderart import FPS
from ..art.pixel_scene import fit
from ..core.store import P, is_save

SLOT_LABEL = {"main-hand": "MAIN HAND", "off-hand": "OFF HAND", "both-hands": "BOTH HANDS", "body": "BODY",
              "armor": "ARMOR", "head": "HEAD", "accessory": "ACCESSORY", "pack": "PACK"}
DEFAULT_SLOT = {"weapon": "main-hand", "tool": "main-hand", "consumable": "main-hand", "misc": "main-hand",
                "shield": "off-hand", "outfit": "body", "armor": "armor", "trinket": "accessory", "key": "accessory"}
INV_KEYS = (("↑↓", "select"), ("enter", "equip"), ("u", "unequip"), ("t", "try on"), ("esc", "back"))
BANNER_CSS = ".vbanner { height: 1; background: $lb-panel; } .vkeys { height: 1; background: $lb-panel; }" \
             " .vkeys Static { width: 1fr; } .vkeys PinButton { width: auto; }"


def in_hand(game_dir) -> str:
    """Sidebar line: the main-hand / both-hands item, else "" (the app shows "empty hands")."""
    eq = charsheet.parse(game_dir)["equipped"]
    return eq["main-hand"] or eq["both-hands"]


# ---------------------------------------------------------------- art -> half-blocks
def _art(key: tuple):
    k = key[0]
    if k == "bag":
        return bagart.bag(key[1], key[2])
    if k == "open":
        return bagart.bag_open(key[1], key[2])
    return bagart.icon(key[1]) if k == "icon" else bagart.slot_glyph(key[1])


ART_K = 2      # bagart canvases are drawn at 2x the cells they fill: bag 96x64 -> 48x16, icon / glyph 16x16 -> 8x4


@lru_cache(maxsize=256)
def art_lines(key: tuple, panel: str) -> tuple[Text, ...]:
    """Canvas -> one Text per cell row: the first opaque px of each ART_K x ART_K block (picked, never averaged; clear = `panel`), then `▀`
    fg = top px, bg = bottom px."""
    bg = tuple(int(panel[i:i + 2], 16) for i in (1, 3, 5))
    return tuple(assetui.half_lines(loaderart.shrink(_art(key), ART_K, bagart.PAL, bg), panel))


def asset_cells(a: dict, cols: int, rows: int) -> list[list]:
    """Imported item art (any size) -> px fit to cols x rows half-block cells."""
    return fit(stage.asset_px(a), cols, rows)


def _fit(s: str, w: int) -> str:
    return s if len(s) <= w else s[:max(0, w - 1)] + "…"


def _banner(title: str, hero: str, dp, width: int) -> Text:
    t = Text()
    t.append(" ◆ ", style=theme.s("bold $lb-accent"))
    t.append(title, style="bold")
    if hero:
        t.append(f" ▸ {hero}", style=theme.s("$lb-muted"))
    return hud.bar_text(t, f"◆ DP {dp} " if dp is not None else "", width, theme.s("bold $lb-accent"))


def who(game_dir, hero: str) -> str:
    """The banner's hero line: name + class (rank) + titles (loot-classes-titles.md; code-kept, read from the save)."""
    c, ts = loot.class_of(game_dir), loot.titles_of(game_dir)
    return " · ".join(x for x in (hero, f"{c['archetype']} ({c['name']})" if c else "",
                                  ", ".join(t["title"] for t in ts)) if x)


def _keys(items) -> Text:
    return pointer.bar_text(items)


# ---------------------------------------------------------------- inventory
class BagView(Static):
    """The bag: bag_open once, then the idle loop, at loaderart.FPS."""

    def __init__(self, style: str, **kw):
        super().__init__("", **kw)
        self.style_name, self.tick, self._shown = style, 0, None

    def on_mount(self) -> None:
        self._draw()
        self.set_interval(1 / FPS, self._step)

    def _step(self) -> None:
        self.tick += 1
        self._draw()

    def _draw(self) -> None:
        t = self.tick
        key = ("open", self.style_name, t) if t < bagart.OPEN_TICKS else \
            ("bag", self.style_name, (t - bagart.OPEN_TICKS) % bagart.BAG_LOOP)
        k = (key, theme.s("$lb-panel"))
        if k != self._shown:
            self._shown = k
            self.update(Text("\n").join(art_lines(*k)))


class _Hit(Widget):
    """A widget whose render records clickable [x0, x1) x [y0, y1) content cells -> item index."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.hits: list[tuple[int, int, int, int, int]] = []

    def at(self, event) -> int | None:
        off = event.get_content_offset(self)
        if off is None:
            return None
        return next((i for x0, y0, x1, y1, i in self.hits if x0 <= off.x < x1 and y0 <= off.y < y1), None)

    def on_mouse_move(self, event) -> None:
        self.screen.set_hover(self.at(event))

    def on_leave(self, _) -> None:
        self.screen.set_hover(None)

    def on_click(self, event) -> None:
        i = self.at(event)
        if i is not None:
            self.screen.pick(i)


class EquipView(_Hit):
    """Equipped slots: 2-column tiles (glyph / item icon + name) when tall enough, else one line per slot."""

    TILE_W = 23

    def render(self) -> Text:
        scr = self.screen
        items, eq = scr.sheet["items"], scr.sheet["equipped"]
        w, h = self.content_size.width, self.content_size.height
        sel = scr.current()
        self.hits = []

        def idx(slot):
            return next((i for i, it in enumerate(items) if it["slot"] == slot), None)

        if h < 14 or w < 2 * self.TILE_W + 2:      # compact: one line per slot
            out = Text(no_wrap=True, overflow="crop")
            slots = ["both-hands"] if eq["both-hands"] else ["main-hand", "off-hand"]
            for y, s in enumerate(slots + ["body", "armor", "head", "accessory"]):
                i = idx(s)
                hi = i is not None and i == sel
                line = Text(no_wrap=True)
                line.append(f"{SLOT_LABEL[s]:<11}", style=theme.s("$lb-muted"))
                line.append(_fit(eq[s] or "—", w - 11),
                            style=theme.s(("bold $lb-accent" if eq[s] else "$lb-frame") + (" on $lb-panel-hi" if hi else "")))
                if y:
                    out.append("\n")
                out.append_text(line)
                if i is not None:
                    self.hits.append((0, y, w, y + 1, i))
            return out

        rows = [[("both-hands", 2 * self.TILE_W + 2)]] if eq["both-hands"] else \
            [[("main-hand", self.TILE_W), ("off-hand", self.TILE_W)]]
        rows += [[("body", self.TILE_W), ("armor", self.TILE_W)], [("head", self.TILE_W), ("accessory", self.TILE_W)]]
        lines: list[Text] = []
        for r, row in enumerate(rows):
            band = [Text(no_wrap=True) for _ in range(4)]
            x = 0
            for c, (slot, tw) in enumerate(row):
                if c:
                    for b in band:
                        b.append("  ")
                    x += 2
                i = idx(slot) if slot else None
                hi = i is not None and i == sel
                bg = theme.s("$lb-panel-hi" if hi else "$lb-panel")
                it = items[i] if i is not None else None
                art = scr.icon_lines(it, bg) if it else art_lines(("glyph", slot), bg)
                name = textwrap.wrap(it["item"], tw - 9) if it else []
                text = [SLOT_LABEL[slot], *(name[:2] if it else ["empty"])]
                text += [""] * (4 - len(text))
                if it and len(name) > 2:
                    text[2] = _fit(name[1] + " " + " ".join(name[2:]), tw - 9)
                for k, b in enumerate(band):
                    b.append_text(art[k])
                    st = "$lb-muted" if k == 0 else ("bold $lb-accent" if it else "$lb-frame")
                    b.append(" " + f"{text[k]:<{tw - 9}}", style=theme.s(f"{st} on {bg}"))
                if i is not None:
                    self.hits.append((x, len(lines), x + tw, len(lines) + 4, i))
                x += tw
            lines += band
            if r < len(rows) - 1:
                lines.append(Text(""))
        return Text("\n").join(lines)


class PackView(_Hit):
    """Carried items: icon(kind) + name + qty, kind and note; 4 rows per item, scrolls with the selection."""

    top = 0

    def render(self) -> Text:
        scr = self.screen
        pack = scr.pack()
        w, h = self.content_size.width, self.content_size.height
        self.hits = []
        if not pack:
            return Text("Nothing carried.", style=theme.s("italic $lb-muted"))
        per = max(1, h // 4)
        sel = scr.current()
        if sel in pack:
            p = pack.index(sel)
            self.top = min(max(self.top, p - per + 1), p)
        self.top = max(0, min(self.top, len(pack) - per))
        lines: list[Text] = []
        tw = max(4, w - 9)
        for n, i in enumerate(pack[self.top:self.top + per]):
            it, use = scr.sheet["items"][i], scr.use[i]
            e = use["items"][0]
            hi = i == sel or i == scr.hover
            bg = theme.s("$lb-panel-hi" if hi else "$lb-panel")
            art = scr.icon_lines(it, bg)
            qty = f"×{it['qty']}" if it["qty"] != 1 else ""
            name = _fit(e["name"], tw - len(qty) - 1)
            kind = " · ".join(x for x in (use["label"], it["kind"], e["rarity"]) if x)
            rows = [(name, qty), (_fit(kind, tw), ""), (_fit("; ".join(e["does"]) or it["note"], tw), ""), ("", "")]
            styles = ["bold $lb-accent" if i == sel else "bold $lb-text", "$lb-muted", "italic $lb-muted", ""]
            for k, ((left, right), st) in enumerate(zip(rows, styles)):
                t = Text(no_wrap=True)
                t.append_text(art[k])
                t.append(" " + left.ljust(tw - len(right)), style=theme.s(f"{st} on {bg}" if st else f"on {bg}"))
                t.append(right, style=theme.s(f"$lb-text on {bg}"))
                lines.append(t)
            self.hits.append((0, 4 * n, w, 4 * n + 4, i))
        more = len(pack) - self.top - per
        if more > 0 and lines:
            lines[-1] = Text(f"{'':9}▼ {more} more", style=theme.s("$lb-muted"))
        return Text("\n").join(lines)

    def on_mouse_scroll_down(self, _) -> None:
        self.screen.action_move(1)

    def on_mouse_scroll_up(self, _) -> None:
        self.screen.action_move(-1)


class SlotPicker(ModalScreen):
    """Pick the slot for one item; dismisses with the slot or None."""

    DEFAULT_CSS = """
    SlotPicker { align: center middle; background: $lb-bg 60%; }
    #pickbox { width: 40; height: auto; }
    #pickbox OptionList { height: auto; max-height: 12; }
    """
    BINDINGS = [Binding("escape", "cancel", show=False)]

    def __init__(self, item: dict, equipped: dict):
        super().__init__()
        self.item, self.eq = item, equipped
        self.slots = list(charsheet.SLOTS)            # all 7, with who holds each; `u` unequips
        self.default = DEFAULT_SLOT.get(item["kind"], "main-hand")

    def compose(self) -> ComposeResult:
        with Vertical(id="pickbox", classes="window") as box:
            box.border_title = _fit(f"EQUIP {self.item['item'].upper()}", 30)
            box.border_subtitle = "enter pick · esc cancel"
            yield OptionList(*[Option(f"{SLOT_LABEL[s].lower():<11}{_fit(self.eq[s], 20) or '—'}", id=s)
                               for s in self.slots], id="picks")

    def on_mount(self) -> None:
        ol = self.query_one(OptionList)
        ol.highlighted = self.slots.index(self.default) if self.default in self.slots else 0
        ol.focus()

    def on_option_list_option_selected(self, e: OptionList.OptionSelected) -> None:
        self.dismiss(e.option.id)

    def action_cancel(self) -> None:
        self.dismiss(None)


class InventoryScreen(Screen):
    DEFAULT_CSS = BANNER_CSS + """
    #ibody { height: 1fr; }
    #ileft { width: 50; }
    #bag { height: 1fr; max-height: 18; }
    #equip { height: 1fr; min-height: 7; }   /* 80x24: the bag shrinks, the 5 slots stay shown (display-fixes.md) */
    #istats { height: auto; max-height: 3; padding: 0 1; background: $lb-panel; }
    #iright { width: 1fr; }
    #pack { height: 1fr; }
    #idetail { height: 7; }
    """
    BINDINGS = [Binding("escape,i", "back", show=False), Binding("k", "switch", show=False),
                Binding("up", "move(-1)", show=False),
                Binding("down", "move(1)", show=False), Binding("enter", "equip", show=False),
                Binding("u", "unequip", show=False), Binding("ctrl+o", "import_art", show=False),
                Binding("t", "try_on", show=False)]

    def __init__(self, game_dir, world: str | None = None, hero: str = "", on_change=None, busy=None):
        super().__init__()
        self.game_dir, self.hero = P(game_dir), hero
        self.on_change, self.busy = on_change, busy or (lambda: False)
        self.bag_style = bagart.style_for(world or "")
        self.sel, self.hover = 0, None
        self.reload()

    # --- data
    def reload(self) -> None:
        self.sheet = charsheet.parse(self.game_dir)
        rows = loot.loot_rows(self.game_dir)   # gear in the bag (ROADMAP Phase 3): group + what each piece does
        deps = loot.dependencies(self.game_dir)   # double-edged-items.md: "the hero depends on it", as in the bag
        left = loot.boosts_left(self.game_dir)   # a running boost shows its time left, as in the bag
        self.use = [loot.bag([it], rows, "", deps, left)[0] for it in self.sheet["items"]]
        from ..items import cookfish   # fishing-cooking.md: a code-made fish / dish says what it does
        if is_save(self.game_dir):
            for u, it in zip(self.use, self.sheet["items"]):
                u["items"][0]["does"] += cookfish.does_labels(self.game_dir, it["item"])
        self.order = self.equipped() + self.pack()
        self.arts = {it["item"]: assetui.item_art(self.game_dir, it["item"]) for it in self.sheet["items"]}
        self.sel = min(self.sel, max(0, len(self.order) - 1))

    def equipped(self) -> list[int]:
        items = self.sheet["items"]
        return [i for s in charsheet.SLOTS for i, it in enumerate(items) if it["slot"] == s]

    def pack(self) -> list[int]:
        rank = {g: n for n, (g, _) in enumerate(loot.D["groups"])}
        return sorted((i for i, it in enumerate(self.sheet["items"]) if it["slot"] == "pack"),
                      key=lambda i: rank[self.use[i]["group"]])

    def current(self) -> int | None:
        return self.order[self.sel] if self.order else None

    def icon_lines(self, it: dict, bg: str):
        """The 8x4-cell icon of an item: its imported art's `alt` icon (player-assets.md), else the kind icon."""
        a = self.arts.get(it["item"])
        if a and a.get("alt"):
            return assetui.half_lines(asset_cells(a["alt"], 8, 4), bg)
        return art_lines(("icon", bagart.kind_for(it["kind"], it["item"])), bg)

    # --- layout
    def compose(self) -> ComposeResult:
        yield Static(id="ibanner", classes="vbanner")
        with Horizontal(id="ibody"):
            with Vertical(id="ileft"):
                bag = BagView(self.bag_style, id="bag", classes="window")
                bag.border_title = "BAG"
                bag.styles.padding = 0      # theme .window pads 0 1 (app CSS beats DEFAULT_CSS): the bag is 48 wide
                yield bag
                eq = EquipView(id="equip", classes="window")
                eq.border_title = "EQUIPPED"
                eq.styles.padding = 0
                yield eq
                yield Static(id="istats")
            with Vertical(id="iright"):
                p = PackView(id="pack", classes="window")
                p.border_title = "PACK"
                yield p
                d = Static(id="idetail", classes="window")
                d.border_title = "ITEM"
                yield d
        with Horizontal(classes="vkeys"):
            yield Static(_keys(INV_KEYS), id="ikeys")
            yield assetui.PinButton(id="ipin")

    def on_mount(self) -> None:
        self.refresh_all()

    def on_resize(self, _=None) -> None:
        self.refresh_all()

    def refresh_all(self) -> None:
        sh = self.sheet
        self.query_one("#ibanner", Static).update(_banner("INVENTORY", who(self.game_dir, self.hero), None, self.size.width))
        self.query_one("#pack").border_title = f"PACK ({len(self.pack())})"
        res = Text(no_wrap=True, overflow="ellipsis")
        res.append("◆ DP ", style=theme.s("bold $lb-accent"))
        res.append(f"{sh['dp']}\n", style=theme.s("$lb-text"))
        res.append("resources  ", style=theme.s("$lb-muted"))
        for n, r in enumerate(sh["resources"]):
            if n:
                res.append(" · ", style=theme.s("$lb-frame"))
            res.append(f"{r['name']} ", style=theme.s("$lb-muted"))
            res.append(str(r["amount"]), style=theme.s("$lb-text"))
        if not sh["resources"]:
            res.append("none", style=theme.s("$lb-frame"))
        from ..social import appearance   # appearance-dress.md: the hero's look vs the dress code here (tiny)
        look = appearance.short(self.game_dir) if self.game_dir else ""
        if look:
            res.append(f"\n{look}", style=theme.s("italic $lb-muted"))
        self.query_one("#istats", Static).update(res)
        self.query_one(EquipView).refresh()
        self.query_one(PackView).refresh()
        self.show_detail()

    def detail_text(self, i: int | None, width: int) -> Text:
        if i is None:
            return Text("Your pack is empty.", style=theme.s("italic $lb-muted"))
        it, use = self.sheet["items"][i], self.use[i]
        e = use["items"][0]
        t = Text()
        t.append(e["name"], style=theme.s("bold $lb-accent"))
        t.append(f"\n{use['label']} · {it['kind']} · {it['slot']} · ×{it['qty']}", style=theme.s("$lb-muted"))
        does = textwrap.wrap("; ".join(e["does"]), max(8, width))[:2]
        if does:
            t.append("\n" + "\n".join(does), style=theme.s("$lb-text"))
        note = textwrap.wrap(it["note"], max(8, width)) or ["(no note)"]
        t.append("\n" + "\n".join(note[:3 - len(does)] or note[:1]),
                 style=theme.s("italic $lb-text" if it["note"] else "italic $lb-frame"))
        return t

    def show_detail(self) -> None:
        d = self.query_one("#idetail", Static)
        i = self.hover if self.hover is not None else self.current()
        w = d.content_size.width or 40
        a = self.arts.get(self.sheet["items"][i]["item"]) if i is not None else None
        d.styles.height = 10 if a else 7          # the art in 16 cols x 8 rows, text beside it
        t = self.detail_text(i, max(8, w - 17) if a else w)
        d.update(assetui.beside(assetui.half_lines(asset_cells(a, 16, 8), theme.s("$lb-panel")), t, w) if a else t)

    def action_import_art(self) -> None:
        """📌: import art for the selected item (weapon tag for weapons)."""
        i = self.current()
        it = self.sheet["items"][i] if i is not None else None
        tag = "weapon" if it and (it["kind"] == "weapon" or assetlib.find(self.game_dir, "weapon", it["item"])) else "item"
        self.app.push_screen(assetui.ImportDialog(self.game_dir, tag, it["item"] if it else ""), self._art_closed)

    def _art_closed(self, result) -> None:
        if result:
            self.reload()
            self.refresh_all()

    def action_try_on(self) -> None:
        """t: the WARDROBE on the bag (lpc-look.md): the hero NOW vs WITH the selected item; read-only."""
        from ..art import lookui, lpc_look
        parts = lookui.hero_parts(self.game_dir) if is_save(self.game_dir) else None
        if parts is None:
            self.app.notify("No LPC look for this hero (assets/lpc missing, or no campaign yet).", severity="warning")
            return
        words, gear, rows, rating = parts
        i = self.current()
        self.app.push_screen(lookui.WardrobeScreen(lpc_look.dress(words, gear, rows, rating), lookui.bag_items(self.game_dir),
                                                   "BAG", self.sheet["items"][i]["item"] if i is not None else None,
                                                   rows, rating, gear))

    def set_hover(self, i: int | None) -> None:
        if i != self.hover:
            self.hover = i
            self.query_one(PackView).refresh()
            self.show_detail()

    # --- actions
    def action_back(self) -> None:
        self.dismiss(None)

    def action_switch(self) -> None:
        self.dismiss("skills")

    def action_move(self, d: int) -> None:
        if self.order:
            self.sel = max(0, min(len(self.order) - 1, self.sel + d))
            self.hover = None
            self.refresh_all()

    def pick(self, i: int) -> None:
        """A click: select the item and open the slot picker."""
        if i in self.order:
            self.sel, self.hover = self.order.index(i), None
            self.refresh_all()
            self.action_equip()

    def action_equip(self) -> None:
        i = self.current()
        if i is None:
            return
        it = self.sheet["items"][i]
        self.app.push_screen(SlotPicker(it, self.sheet["equipped"]),
                             lambda slot: slot and self.do_equip(it["item"], slot))

    def action_unequip(self) -> None:
        i = self.current()
        if i is None:
            return
        it = self.sheet["items"][i]
        if it["slot"] == "pack":
            self.app.notify(f"{it['item']} is already in the pack.", severity="warning")
            return
        self.do_equip(it["item"], "pack")

    def do_equip(self, item: str, slot: str) -> str | None:
        if self.busy():
            self.app.notify("The GM is writing — change equipment when the turn ends.", severity="warning")
            return None
        try:
            line = charsheet.equip(self.game_dir, item, slot)
        except (ValueError, OSError) as e:
            self.app.notify(str(e), severity="error")
            return None
        if self.on_change:
            self.on_change(line)
        keep = item.lower()
        self.reload()
        self.sel = next((n for n, i in enumerate(self.order) if self.sheet["items"][i]["item"].lower() == keep),
                        self.sel)
        self.refresh_all()
        self.app.notify(line[len(APP_PREFIX):-1] + " · the GM hears it with your next move", timeout=4)
        return line


APP_PREFIX = "[app: equipment changed outside the story — "


def merge_lines(lines: list[str]) -> str:
    """Queued equip lines -> ONE line: per slot the first "from" and the last "to"; a slot that ends where it
    started is dropped; "" when everything cancels."""
    ch: dict[str, list[str]] = {}
    for ln in lines:
        body = ln[len(APP_PREFIX):-1] if ln.startswith(APP_PREFIX) and ln.endswith("]") else ""
        for part in body.split("; "):
            slot, _, move = part.partition(": ")
            a, _, b = move.partition(" -> ")
            if slot and _:
                ch.setdefault(slot, [a, b])[1] = b
    keep = [f"{s}: {a} -> {b}" for s, (a, b) in ch.items() if a != b]
    return APP_PREFIX + "; ".join(keep) + "]" if keep else ""


# ---------------------------------------------------------------- skill tree
LEGEND = "● owned  ◈ can buy  ○ need DP  × locked"


def node_state(sheet: dict, n: dict) -> str:
    """owned | affordable | available | locked — the file's status wins (a locked node stays locked)."""
    if n["status"] == "owned":
        return "owned"
    if n["status"] == "available":
        return "affordable" if charsheet.affordable(sheet, n) else "available"
    return "locked"


def find_node(tree: list[dict], rid: str, need) -> int | None:
    low = rid.lower()
    for i, n in enumerate(tree):
        if n["node"].lower() == low:
            return i
    base = low.partition("@")[0]
    for i, n in enumerate(tree):
        if n["node"].lower().partition("@")[0] == base and need is not None and n["tier"] == need:
            return i
    return None


def node_detail(sheet: dict, n: dict | None, width: int) -> Text:
    if n is None:
        return Text("No skills yet.", style=theme.s("italic $lb-muted"))
    tree = sheet["tree"]
    state = node_state(sheet, n)
    t = Text()
    t.append(n["name"] + "\n", style=theme.s("bold $lb-accent"))
    t.append(f"{n['kind'] or 'node'} · tier {n['tier']} · {n['branch'] or '—'}\n", style=theme.s("$lb-muted"))
    short = n["cost_dp"] - sheet["dp"]
    label = {"owned": ("● owned", "bold $lb-accent"), "affordable": ("◈ available — can buy", "bold $lb-good"),
             "available": (f"○ need {short} more DP" if short > 0 else "○ available — requirements missing",
                           "bold $lb-text"),
             "locked": ("× locked", "bold $lb-muted")}[state]
    t.append(label[0] + "\n", style=theme.s(label[1]))
    if state != "owned":
        t.append(f"cost {n['cost_dp']} DP", style=theme.s("$lb-text"))
        t.append(f" · you have {sheet['dp']}\n", style=theme.s("$lb-good" if short <= 0 else "$lb-bad"))
    for (rid, mn), met in charsheet.requirement_status(sheet, n):
        j = find_node(tree, rid, mn)
        name = tree[j]["name"] if j is not None else rid
        t.append("✓ " if met else "✗ ", style=theme.s("bold $lb-good" if met else "bold $lb-bad"))
        t.append(_fit(name + (f" ≥ {mn}" if mn is not None else ""), width - 2) + "\n",
                 style=theme.s("$lb-text" if met else "$lb-muted"))
    if n["since"]:
        t.append(f"since {n['since']}\n", style=theme.s("$lb-muted"))
    desc = textwrap.wrap(n["desc"], max(8, width))
    t.append("\n".join(desc) if desc else "(no description yet)",
             style=theme.s("italic $lb-text" if desc else "italic $lb-frame"))
    return t


def fx_detail(root, n: dict | None) -> Text:
    """skillfx.md must-fix 11: the node's skill effect, flaws, uses left and its own counters (empty = none)."""
    from ..power import practice, skillfx
    t = Text()
    try:
        row = skillfx._find(root, n["name"])[3] if n else None
        if not row:
            return t
        u = skillfx.usable(root, n["name"])
        t.append(f"\n\n+ {row['effect']}\n", style=theme.s("$lb-text"))
        if row["flaws"]:
            t.append("flaws: " + skillfx._flaws_cell(row["flaws"]) + "\n", style=theme.s("$lb-muted"))
        t.append(f"uses {u['left']}/{row['uses']['n']} per {row['uses']['per']}\n", style=theme.s("$lb-accent"))
        for r in skillfx._res_rows(root, practice.hero_id(root), row["skill"]):
            t.append(f"{r['name']} {skillfx._res_value(root, r, {})} ({r['min']}-{r['max']}, {r['reset']})\n",
                     style=theme.s("$lb-text"))
    except Exception:   # noqa: BLE001 - a view never breaks on a bad SKILLFX.md
        pass
    return t


# ---------------------------------------------------------------- grimoire (evolution-map.md): the k view's 2nd tab
GRIM_LEGEND = "● owned  ◌ predicted  ◇ witnessed"
GRIM_STYLE = {"head": "bold $lb-accent", "lit": "bold $lb-accent", "kind": "$lb-accent-dim", "dim": "$lb-muted",
              "unlock": "italic $lb-frame", "seen": "$lb-muted", "blank": ""}
GRIM_DETAIL = {"title": "bold $lb-accent", "muted": "$lb-muted", "text": "$lb-text", "accent": "bold $lb-accent",
               "bad": "$lb-bad"}


def grimoire_text(rows: list[dict], focus: int) -> Text:
    """evomap.rows -> the GRIMOIRE canvas: owned nodes lit, silhouettes dim, the path from the owner to the focused
    silhouette drawn in the accent, the focused node lit (◌ -> ◉ on a highlighted row). Twin: charview draw_grim."""
    from ..power import evomap
    lit = evomap.path(rows, focus)
    out = Text(no_wrap=True, overflow="crop")

    def put(t, st):
        if t:
            out.append(t, style=theme.s(st) if st.strip() else None)

    for i, r in enumerate(rows):
        if i:
            out.append("\n")
        t, st = r["t"], GRIM_STYLE.get(r["s"], "")
        bg = " on $lb-panel-hi" if i == focus else ""
        if i == focus and r["s"] == "dim":
            t, st = t[:4] + "◉" + t[5:], "bold $lb-text"
        if i in lit:
            put(t[:2], st + bg)
            put(t[2:5], "bold $lb-accent" + bg)
            put(t[5:], st + bg)
        else:
            put(t, st + bg)
    return out


def grimoire_detail(m: dict, key: str, width: int) -> Text:
    from ..power import evomap
    t = Text()
    for k, (st, line) in enumerate(evomap.detail(m, key)):
        if k:
            t.append("\n")
        t.append("\n".join(textwrap.wrap(line, max(8, width))) or line, style=theme.s(GRIM_DETAIL.get(st, "$lb-text")))
    return t


def SkillTreeScreen(game_dir, hero: str = "", grim: bool = False):
    """k / g: the SKILL TREE + GRIMOIRE screen, now in ui/skilltree.py (ui-merchant-skilltree-design.md 2.2)."""
    from .skilltree import SkillScreen   # lazy: skilltree imports this module
    return SkillScreen(game_dir, hero, grim=grim)


# ---------------------------------------------------------------- journal: quests / board / party (/quests /board /party)
TABS = ("quests", "board", "party", "calendar", "codex", "home", "roads",   # + wave 2 (phase3-wave2-integration.md)
        "ripples", "standing", "learning")   # + Phase 5 (world-ripple.md), + Phase 6 (phase6-ui-audit.md), + educational-genre.md
JOURNAL_KEYS = (("←→ tab", "quests · board · party · calendar · codex · home · roads · ripples · standing · learning"), ("↑↓", "scroll"),
                ("esc", "back"))


def _wave2_lines(root, tab: str) -> list[list[str]]:
    """The wave-2 journal tabs: CALENDAR (today, soon, every almanac event), CODEX (codex.entries ONLY: the sections
    the hero has unlocked, never the locked gm-secret text), HOME (housing CODE FACTS lines + each stash) and ROADS
    (known roads from here, the road the hero stopped on, fast-travel places, dungeons here)."""
    from ..world import almanac, codex, explore, housing, ripple
    from ..core import clock
    out = []
    if tab == "learning":   # educational-genre.md: the LEARNING.md skills report, as the GM wrote it
        text = (root / "LEARNING.md").read_text(encoding="utf-8", errors="replace") if (root / "LEARNING.md").is_file() else ""
        rows = [ln.strip() for ln in text.splitlines() if not ln.startswith("# ")]
        return [["h" if ln.startswith("#") else "m" if ln.startswith(">") else "t", ln.lstrip("#> ")] for ln in rows] \
            or [["m", "No learning log: an educational campaign in classroom mode keeps one (LEARNING.md)."]]
    if tab == "standing":   # phase6-ui-audit.md: the situation shift on a check now + faction standing + prices here
        from ..social import situation, trade
        f = situation.facts(root)
        a = situation.assess(root, {"actor": f["hero"], "capability": 99}, {}, f) or {"why": []}
        out.append(["h", "YOUR CHECKS NOW"])
        out += [["t", ln] for ln in [situation.why_text(a)] + situation.facts_lines(root).split("\n") if ln] \
            or [["m", "   No shift: checks roll at the world's baseline."]]
        out += [["", ""], ["h", "STANDING · MARKET HERE"]]
        out += [["t", ln] for ln in trade.facts_lines(root).split("\n") if ln] \
            or [["m", "   No faction has an opinion of the hero yet, and no merchant trades here."]]
        from ..social import fame, karma
        kl = karma.view_lines(root)   # karma.md: the felt band, its effects, the last deeds
        if kl:
            out += [["", ""], ["h", kl[0]]] + [["t", x] for x in kl[1:]]
        from ..power import mutations
        ml = mutations.view_lines(root)   # body-mutations.md: the parts, their price, the instability meter
        if ml:
            out += [["", ""], ["h", ml[0]]] + [["t", x] for x in ml[1:]]
        fl = fame.view_lines(root)   # reputation-fame.md: fame / infamy by region
        if fl:
            out += [["", ""]] + fl
    elif tab == "ripples":   # world-ripple.md must-fix 7: only what the hero has heard of, newest last
        js = ripple.journal(root)
        out.append(["h", f"RIPPLES · {len(js)}"])
        for j in js:
            out += [["n", f"◆ {j['cause']} · {j['act']}"]] + [["t", f"   → {c}"] for c in j["chain"]]
        if not js:
            out.append(["m", "   Nothing the hero did has come back to them yet."])
    elif tab == "calendar":
        cal = clock.calendar(root)
        out.append(["h", f"TODAY · {clock.render(clock.now(root), cal)}"])
        for e in almanac.today(root):
            span = f" · day {e['day_n']}/{e['days']}" if e["days"] > 1 else ""
            out += [["n", f"◆ {e['title']}  [{e['kind']}{span}]"], ["m", f"   {e['about'] or '-'}"]]
        out += [["", ""], ["h", "SOON"]]
        out += [["n", f"◆ {e['title']}  [{e['kind']} · {e['date']} · in {e['in']} day{'s' if e['in'] > 1 else ''}]"]
                for e in almanac.upcoming(root)] or [["m", "   nothing in the next days"]]
        evs = almanac.events(root)
        out += [["", ""], ["h", f"ALMANAC · {len(evs)}"]]
        for e in evs:
            when = {"weekly": f"weekday {e['day']}", "monthly": f"day {e['day']} of each month",
                    "yearly": f"month {e['month']} day {e['day']}"}.get(e["recur"], e["recur"])
            out.append(["t", f"   {e['title']} — {e['kind']}, {when}" + (f", {e['days']} days" if e["days"] > 1 else "")])
        if not evs:
            out.append(["m", "   No festivals, markets or holy days known yet."])
    elif tab == "codex":
        es = codex.entries(root)
        for kind, head in (("beast", "BESTIARY"), ("lore", "LORE")):
            group = [e for e in es if e["kind"] == kind]
            met = []
            if kind == "beast":   # full: every foe the hero has faced (FOES.md) is in the bestiary, codex text or not
                from ..power import trials
                seen = {e["title"].lower() for e in group}
                met = [f for f in trials.foe_rows(root) if (f.get("name") or f["family"]).lower() not in seen]
            out.append(["h", f"{head} · {len(group) + len(met)}"])
            for f in met:
                out += [["n", f"◆ {f.get('name') or f['family']}"],
                        ["m", "   " + ", ".join(x for x in (f["family"], f.get("tier", ""), f["state"]) if x)]]
            for e in group:
                out.append(["n", f"◆ {e['title']}"])
                out += [["t" if s["status"] == "known" else "m",
                         f"   {s['text']}" + ("  (rumour)" if s["status"] == "rumour" else "")] for s in e["sections"]]
                if e["locked"]:
                    out.append(["m", f"   {e['locked']} more to learn"])
            if not group and not met:
                out.append(["m", "   nothing learned yet"])
            out.append(["", ""])
    elif tab == "home":
        lines = housing.facts_lines(root)
        out.append(["h", "HOME"])
        out += [["t", ln] for ln in lines.split("\n") if ln] or [["m", "The hero owns or rents nothing, and keeps no "
                                                                      "animals (/rent, /buyhome, /mount, /pet)."]]
        save = housing._db(root)
        for h in housing._holdings(save) if save else []:
            items = housing.stash(root, h["id"])
            out.append(["m", f"   stash of {h['name']}: " + (", ".join(f"{i['item']} ×{i['qty']}" for i in items)
                                                             or "empty")])
    else:   # roads
        cal, here = clock.calendar(root), explore._origin(root)
        out.append(["h", f"ROADS FROM {explore._name(root, here).upper() or '-'}"])
        for r in explore.routes(root, here) if here else []:
            out.append(["n", f"◆ {explore._name(root, r['to'])}  [{clock.span_text(r['minutes'], cal)} on foot · "
                             f"{explore.D['danger_words'][r['danger']]}{' · walked' if r['walked'] else ''}]"])
            if r["name"]:
                out.append(["m", f"   {r['name']}"])
        if len(out) == 1:
            out.append(["m", "   No known roads from here."])
        road = explore._pos(root).get("road")
        if road:
            out.append(["m", f"   stopped on the road to {explore._name(root, road)} (/travel there goes on at half the time)"])
        out += [["", ""], ["h", "FAST TRAVEL"],
                ["t", "   " + (", ".join(explore._name(root, x) for x in explore.known(root)) or "-")]]
        facts = [ln for ln in explore.facts_lines(root).split("\n") if ln.startswith(   # never a room's foes / traps
            tuple(explore.D[k].split("{", 1)[0] for k in ("fact_dungeon", "fact_room")))]
        if facts:
            out += [["", ""], ["h", "DUNGEONS"]] + [["t", ln] for ln in facts]
    return out


def journal_lines(game_dir, tab: str) -> list[list[str]]:
    """[kind, text] rows (whyview.render kinds) of one journal tab: the quest log (open / done / failed, objective
    ticks, due time), the bounty board here (postings beyond the hero's reach muted) or the party (phase3-wave1-
    integration.md). Read-only, zero model calls."""
    from ..core import clock
    from ..social import party
    from ..world import quests
    root = P(game_dir)
    if tab in TABS[3:]:
        return _wave2_lines(root, tab)
    coin, cal, now = quests._tmpl(root)["coin"], clock.calendar(root), clock.now(root)
    out = []

    def quest(q):
        due = f" · due {clock.render(q['deadline'], cal)} (in {clock.span_text(q['deadline'] - now, cal)})" \
            if q["deadline"] is not None and q["state"] in quests.OPEN else ""
        out.append(["n", f"◆ {q['title']}  [{q['state']} · rank {q['rank']} · {q['reward']} {coin}]"])
        out.append(["m", f"   {q['kind']} · giver {q['giver'] or '-'} @ {q['place'] or '-'}{due}"])
        out.extend(["t", f"   {'☑' if d else '☐'} {o}"] for o, d in q["objectives"])
        if q["items"]:
            out.append(["m", "   items: " + ", ".join(q["items"])])
        personal = [m["name"] for m in party.members(root) if m["quest"] == q["id"]]
        if personal:
            out.append(["m", "   personal quest of " + ", ".join(personal)])

    if tab == "quests":
        log = quests.log(root)
        for head, states in (("OPEN", quests.OPEN), ("DONE", ("done",)), ("FAILED / EXPIRED", ("failed", "expired"))):
            qs = [q for q in log if q["state"] in states]
            out.append(["h", f"{head} · {len(qs)}"])
            for q in qs:
                quest(q)
            if not qs:
                out.append(["m", "   none"])
            out.append(["", ""])
    elif tab == "board":
        b = quests.board(root)
        if not b["settlement"]:
            return [["m", "No board here: the hero is not in a settlement."]]
        out.append(["h", f"{b['label']} · {b['name']} · your rank {b['rank']} {b['rank_name']}"])
        for q in b["postings"]:
            n = len(out)
            quest(q)
            if not q["open"]:
                for r in out[n:]:
                    r[0] = "m"
                out[n][1] += "  (beyond your rank)"
        if not b["postings"]:
            out.append(["m", "No postings."])
    else:
        ms = party.members(root)
        out.append(["h", f"PARTY · {len(ms)}/{party.D['cap']}"])
        for d in ms:
            where = party.T["where"][d["status"]]
            watch = party.T["watch_yes"] if party.can_watch(d) else party.T["watch_no"]
            out.append(["n", f"◆ {d['name']}  [{where} · loyalty {d['loyalty']}/{party.L['max']} {party.band(d['loyalty'])}]"])
            out.append(["m", f"   {watch}"])
            out.append(["t", f"   skills: {', '.join(d['skills']) or 'none'} · gear: {', '.join(d['gear']) or 'none'}"])
            if d["quest"]:
                q = quests.get(root, d["quest"])
                out.append(["m", f"   personal quest: {q['title'] if q else d['quest']}"])
        if not ms:
            out.append(["m", "No companions travel with the hero."])
    return out


class JournalScreen(Screen):
    """QUESTS / BOARD / PARTY (/quests /board /party): one scrollable window per tab, ←→ switch tabs."""
    DEFAULT_CSS = BANNER_CSS + "#jscroll { height: 1fr; }"
    BINDINGS = [Binding("escape", "back", show=False), Binding("left", "tab(-1)", show=False),
                Binding("right", "tab(1)", show=False)]

    def __init__(self, game_dir, tab: str = "quests", hero: str = ""):
        super().__init__()
        self.game_dir, self.hero, self.i = P(game_dir), hero, TABS.index(tab) if tab in TABS else 0

    def compose(self) -> ComposeResult:
        from textual.containers import VerticalScroll
        yield Static(id="jbanner", classes="vbanner")
        with VerticalScroll(id="jscroll", classes="window"):
            yield Static(id="jbody")
        with Horizontal(classes="vkeys"):
            yield Static(_keys(JOURNAL_KEYS))

    def on_mount(self) -> None:
        self.show()

    def show(self) -> None:
        from . import whyview
        tab = TABS[self.i]
        self.query_one("#jbanner", Static).update(_banner(tab.upper(), who(self.game_dir, self.hero), None,
                                                          self.size.width or 80))
        self.query_one("#jscroll").border_title = "  ".join(f"▸ {t.upper()}" if t == tab else t for t in TABS)
        self.query_one("#jbody", Static).update(whyview.render(journal_lines(self.game_dir, tab)))
        self.query_one("#jscroll").scroll_home(animate=False)

    def action_tab(self, d: int) -> None:
        self.i = (self.i + d) % len(TABS)
        self.show()

    def action_back(self) -> None:
        self.dismiss(None)




# ---------------------------------------------------------------- wave 3 panels (phase3-wave3-integration.md)

GLYPH = {"K": "♔", "Q": "♕", "R": "♖", "B": "♗", "N": "♘", "P": "♙", "k": "♚", "q": "♛", "r": "♜", "b": "♝", "n": "♞",
         "p": "♟", "w": "●", "W": "◉", "b_": "○", "B_": "◎"}


class PanelScreen(Screen):
    """One window of text a wave-3 view rebuilds on each key: body(screen) -> Rich Text; on_key(screen, key) -> True
    when handled (a game view dismisses itself with its result when the game ends). esc closes (result None)."""
    DEFAULT_CSS = BANNER_CSS + "#pscroll { height: 1fr; }"
    BINDINGS = [Binding("escape", "back", show=False)]

    def __init__(self, title: str, body, keys=(("esc", "back"),), on_key=None):
        super().__init__()
        self.title_, self.body, self.keys_, self.on_key_ = title, body, keys, on_key

    def compose(self) -> ComposeResult:
        from textual.containers import VerticalScroll
        yield Static(id="pbanner", classes="vbanner")
        with VerticalScroll(id="pscroll", classes="window"):
            yield Static(id="pbody")
        with Horizontal(classes="vkeys"):
            yield Static(_keys(self.keys_))

    def on_mount(self) -> None:
        self.show()

    def show(self) -> None:
        self.query_one("#pbanner", Static).update(_banner(self.title_, "", None, self.size.width or 80))
        self.query_one("#pbody", Static).update(self.body(self))

    def on_key(self, event) -> None:
        if self.on_key_ and event.key != "escape" and self.on_key_(self, event.key):
            event.stop()
            if self.is_attached:
                self.show()

    def action_back(self) -> None:
        self.dismiss(None)


def _lines(rows) -> Text:
    from . import whyview
    return whyview.render([list(r) for r in rows])


def table_text(tv: dict, notes: list[str]) -> Text:
    """The tavern table (tavern-games.md): title + opponent, rules, cards / dice (the dealer's hole card hidden by
    view()), bet / stake, coins, the ladder hints, legal actions as number keys, the step notes. From state only."""
    if not tv:
        return _lines([["m", "No game at the table."]] + [["t", n] for n in notes])
    st, lim = tv["state"], tv["limits"]
    rows = [["h", f"{st['title']}  ·  vs {st['opponent'] or 'the house'}"], ["m", tv["rules"]], ["", ""],
            ["n", tv["view"]], ["t", f"bet {st['bet']} · stake {st['stake']} · you hold {lim.get('have', 0)} "
                                     f"{lim.get('coin', '')} · table limit {lim.get('limit', '')}"]]
    rows += [["m", "  " + h] for h in tv["hints"]]
    rows += [["", ""], ["h", "ACTIONS"]] + [["t", f"  {i + 1}  {a}"] for i, a in enumerate(tv["legal"])]
    rows += [["t", "  r  read the table · c  cheat (risky)"]]
    rows += [["", ""]] + [["t", n] for n in notes[-6:]]
    return _lines(rows)


def board_view(g, hint: str = "", say: str = "") -> Text:
    """The chess / checkers board (board-games.md) from boardgames.grid: 8x8, dark squares = (file + rank) even, flipped
    when the hero plays Black, the last move's squares and a checked king highlighted, file / rank labels."""
    from ..games import boardgames
    t = Text()
    if not g:
        t.append("No board game is open: /chess or /checkers <npc> [stake].")
        return t
    gr, st = boardgames.grid(g), boardgames.status(g)
    rows = list(enumerate(gr["rows"]))   # index 0 = rank 8
    files = list(range(8))
    if gr["flip"]:
        rows, files = rows[::-1], files[::-1]
    for i, row in rows:
        rank = 8 - i
        t.append(f" {rank} ", style=theme.s("$lb-muted"))
        for f in files:
            sq, ch = "abcdefgh"[f] + str(rank), row[f]
            dark = (f + rank) % 2 == 1   # a1 (file 0 + rank 1) is dark
            bg = "#b5543c" if sq == gr["check"] else "#8a7a3a" if sq in gr["last"] else "#5a4632" if dark else "#c8b48c"
            if ch == ".":
                glyph = " "
            elif g["game"] == "checkers" and ch in "bB":
                glyph = GLYPH[ch + "_"]
            else:
                glyph = GLYPH.get(ch, ch)
            fg = "#ffffff" if ch.isupper() or ch == "w" else "#101010"
            t.append(f" {glyph} ", style=f"bold {fg} on {bg}")
        t.append("\n")
    t.append("   " + "".join(f" {'abcdefgh'[f]} " for f in files) + "\n\n", style=theme.s("$lb-muted"))
    who = "you" if st["turn"] == g["hero"] else g["npc"] or "opponent"
    t.append(f"{g['game']} vs {g['npc'] or 'opponent'} · stake {g['stake']} · to move: {who}"
             + (" · CHECK" if st["check"] else "") + (f" · over: {st['reason']}" if st["over"] else "") + "\n")
    if g["moves"]:
        t.append("moves: " + " ".join(g["moves"][-12:]) + "\n", style=theme.s("$lb-muted"))
    if hint:
        t.append(hint + "\n", style=theme.s("$lb-accent"))
    if say:
        t.append(say + "\n")
    return t


def arena_text(root) -> Text:
    """/arena: the ladder (rank, record, next rank), the booked bout, the known foes; then the open / last race."""
    from ..games import arena
    a = arena.ladder(root)
    if "error" in a:
        return _lines([["m", a["error"]]])
    rows = [["h", f"ARENA · {a['rank_name']} (rank {a['rank']}) · {a['wins']} won · {a['losses']} lost"
                  + (f" · next rank at {a['next_at']} wins" if a["next_at"] else "")]]
    b = a["bout"]
    rows.append(["t", f"booked: {b['id']} vs {b['foe']} (tier {b['tier']}) · fee {b['fee']} · purse {b['purse']} · "
                      f"score {b['hero_pts']}-{b['foe_pts']}" if b else "no bout booked (/arena book <foe>)"])
    rows += [["", ""], ["h", "FOES"]] + [["t", f"  ◆ {f['name']} ({f['id']}) · tier {f['tier']} · {f['style']} · "
                                                f"{f['wins']}-{f['losses']}"] for f in a["foes"]]
    if not a["foes"]:
        rows.append(["m", "  none yet (/arena seek)"])
    return _lines(rows + [["", ""]] + race_rows(root))


def race_rows(root) -> list:
    """/race: the open (else the latest) race: field with ratings + fair odds, places once run, the hero's bets."""
    from ..games import arena
    r = arena.race_view(root)
    if not r:
        return [["m", "No race (/race enter|watch [foot|mount])."]]
    rows = [["h", f"RACE · {r['name']} ({r['kind']}, tier {r['tier']}) · {r['state']}"
                  + (f" · winner {r['winner']}" if r.get("winner") else "")]]
    for x in r["field"]:
        rows.append(["n" if x["hero"] else "t", f"  {x['name']:<22} rating {x['rating']}  odds {x['odds'] / 100:.2f}"
                     + (f"  total {x['total']}  place {x['place']}" if x.get("place") else "")])
    rows += [["m", f"  bet {b['stake']} on {b['runner']} at {b['odds'] / 100:.2f}"
                   + (f" -> paid {b['paid']}" if b["paid"] else "")] for b in r["bets"]]
    return rows


def hall_text(games_dir, sel: int, detail: bool) -> Text:
    """The Hall of Fame (legacy-ironman.md): one plaque per legend (name, fate, days, world, epitaph); ⏎ = details."""
    from ..pack import legacy
    hs = legacy.hall(games_dir)
    if not hs:
        return _lines([["m", "No legends yet. A hero who dies (Ironman) or retires (/retire) is enshrined here."]])
    rows = []
    for i, h in enumerate(hs):
        mark = "☠" if h.get("fate") == "dead" else "❧"
        rows.append(["h" if i == sel else "n", f"{'▸' if i == sel else ' '} {mark} {h.get('hero', '')} · "
                                                f"{h.get('fate', '')} · {h.get('days') or '?'} days · {h.get('world', '')}"])
        rows.append(["m", f"     {h.get('epitaph', '')}"])
        if detail and i == sel:
            rows += [["t", "     " + h.get("legend", "")], ["t", "     deeds: " + "; ".join(h.get("deeds") or [])],
                     ["t", "     notable: " + "; ".join(h.get("notable") or [])],
                     ["t", "     remembered: " + h.get("remembered", "")],
                     ["m", "     New Game+: " + ("New Game -> From a world pack -> this legend" if h.get("pack")
                                                 else "no world pack")]]
    return _lines(rows)


def hall_screen(games_dir) -> PanelScreen:
    """Hall of Fame: ↑↓ pick, ⏎ details."""
    from ..pack import legacy
    s = {"sel": 0, "detail": False}

    def key(_sc, k):
        n = len(legacy.hall(games_dir))
        if k in ("up", "down") and n:
            s["sel"] = (s["sel"] + (1 if k == "down" else -1)) % n
        elif k == "enter":
            s["detail"] = not s["detail"]
        else:
            return False
        return True
    return PanelScreen("HALL OF FAME", lambda _sc: hall_text(games_dir, s["sel"], s["detail"]),
                       (("↑↓", "pick"), ("⏎", "details"), ("esc", "back")), key)


def death_text(rec: dict, leg) -> Text:
    """The end of a run: 'Here ends the tale of <hero>' + code's facts; the legend once enshrined (None = writing)."""
    t = Text()
    t.append(f"\n  Here ends the tale of {rec['hero']}\n\n", style=theme.s("bold $lb-accent"))
    t.append(f"  {rec['fate']} · {rec['days'] if rec['days'] is not None else '?'} days · {rec['turns']} turns · "
             f"{rec['ended']}\n")
    if rec.get("cause_code"):
        t.append(f"  {rec['cause_code']}\n")
    for d in rec["deeds"]:
        t.append(f"  ◆ {d}\n", style=theme.s("$lb-muted"))
    if leg is None:
        t.append("\n  The chronicler writes their legend…\n", style=theme.s("$lb-muted"))
    elif leg:
        t.append(f"\n  “{leg.get('epitaph', '')}”\n\n", style="bold")
        t.append(f"  {leg.get('legend', '')}\n\n  {leg.get('remembered', '')}\n")
        t.append("\n  Enshrined in the Hall of Fame." + ("  New Game+ can begin in this world (New Game -> From a "
                                                         "world pack)." if leg.get("pack") else "") + "\n",
                 style=theme.s("$lb-accent"))
    return t
