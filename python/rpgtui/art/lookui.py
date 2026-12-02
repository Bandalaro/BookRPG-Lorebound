"""The LOOK setting (/look) and the WARDROBE try-on (/buy with no ware, `t` in the bag): docs/features/lpc-look.md.
Twin of rust/src/art/lookui.rs (to port). Logic + data live in lpc_look.py; these screens only show it.

LookScreen: per slot, cycle the LPC part (←→) and its colour (, .) among what fits; a live preview of the whole
look acting front / side / attack (v steps the pose, else it cycles); r resets the slot, R everything; s saves to
LOOK.md (or hands the rows to on_save: the New Game forge, no campaign folder yet). Only changed slots are stored.
WardrobeScreen: the items (a merchant's wares here, or the bag) in sections clothes / armour / accessories / weapons;
the selected one shows the hero NOW vs WITH IT. Read-only: buying and equipping are unchanged.

Check: the end-test script + test world pack (docs/test-plan in HANDOFF); in-module checks
(the merchant's wares in the wardrobe); the logic: python -m rpgtui.art.lpc_look.
"""
from __future__ import annotations

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal
from textual.screen import Screen
from textual.widgets import Static

from . import assetui, lpc_look as L
from ..ui import hud, pointer, theme
from ..social import merchant
from ..core.store import P

POSE_S = 1.2                       # seconds per pose while the preview cycles
LOOK_KEYS = (("↑↓", "slot"), ("←→", "part"), (", .", "colour"), ("v", "pose"), ("r", "reset slot"), ("R", "reset all"),
             ("s", "save"), ("esc", "back"))
WARD_KEYS = (("↑↓", "item"), ("v", "pose"), ("esc", "back"))
CSS = """
.vbanner { height: 1; background: $lb-panel; } .vkeys { height: 1; background: $lb-panel; }
#lbody { height: 1fr; } #llist { width: 52; height: 1fr; } #lfig { width: 1fr; height: 1fr; }
"""


def _name(item: str) -> str:
    return item.replace("_", " ")


class FigView(Static):
    """LPC figures side by side, 1x half-blocks, one pose at a time (cycling, or pinned with v)."""

    def __init__(self, **kw):
        super().__init__("", **kw)
        self.figs: list[tuple[str, dict]] = []
        self.pose, self.pinned, self.tick, self.note = 0, False, 0, ""

    def on_mount(self) -> None:
        self.set_interval(POSE_S, self._step)

    def _step(self) -> None:
        if not self.pinned:
            self.pose += 1
            self.redraw()

    def show(self, figs: list[tuple[str, dict]], note: str = "", pose: str | None = None) -> None:
        """note: a line under the figures (the try-on's "looks the same as ..."); pose: start (and hold) on that pose."""
        self.figs, self.note = figs, note
        if pose:
            labels = [lab for lab in ("front", "side", "attack") if any(lab in dict(L.poses(sp)) for _, sp in figs)]
            if pose in labels:
                self.pose, self.pinned = labels.index(pose), pose != "front"
        self.redraw()

    def step_pose(self) -> None:
        self.pinned, self.pose = True, self.pose + 1
        self.redraw()

    def redraw(self) -> None:
        w, h = self.content_size.width or 80, self.content_size.height or 30
        if not self.figs or w < 8 or h < 6:
            self.update("")
            return
        sets = [dict(L.poses(sp)) for _, sp in self.figs]
        labels = [lab for lab in ("front", "side", "attack") if any(lab in s for s in sets)]
        lab = labels[self.pose % len(labels)]
        gap = 4
        fw = max(8, (w - gap * (len(self.figs) - 1)) // len(self.figs))
        frames = [s.get(lab) or s["side"] for s in sets]
        pxs = L.crop(frames + [f for s in sets for f in s.values()], fw, 2 * (h - 2))[:len(frames)]
        bg = theme.s("$lb-panel")
        cols = [assetui.half_lines(px, bg) for px in pxs]
        width = sum(len(px[0]) for px in pxs) + gap * (len(pxs) - 1)
        pad = " " * max(0, (w - width) // 2)
        head = Text(pad, no_wrap=True)
        for i, ((name, _), px) in enumerate(zip(self.figs, pxs)):
            head.append(name[:len(px[0])].center(len(px[0])) + (" " * gap if i < len(pxs) - 1 else ""),
                        style=theme.s("bold $lb-accent"))
        out = [head]
        for k in range(len(cols[0])):
            t = Text(pad, no_wrap=True)
            for i, c in enumerate(cols):
                t.append_text(c[k])
                if i < len(cols) - 1:
                    t.append(" " * gap)
            out.append(t)
        chips = Text(pad, no_wrap=True)
        for x in labels:
            chips.append(f" {x} ", style=theme.s("bold $lb-text on $lb-panel-hi" if x == lab else "$lb-muted"))
        out.append(chips)
        if self.note:
            out.append(Text(pad + self.note, style=theme.s("italic $lb-accent"), no_wrap=True))
        self.update(Text("\n").join(out))


def _banner(title: str, width: int) -> Text:
    t = Text()
    t.append(" ◆ ", style=theme.s("bold $lb-accent"))
    t.append(title, style="bold")
    return t


class LookScreen(Screen):
    DEFAULT_CSS = CSS
    BINDINGS = [Binding("escape", "back", show=False), Binding("up", "slot(-1)", show=False),
                Binding("down", "slot(1)", show=False), Binding("left", "part(-1)", show=False),
                Binding("right", "part(1)", show=False), Binding("comma", "colour(-1)", show=False),
                Binding("full_stop", "colour(1)", show=False), Binding("v", "pose", show=False),
                Binding("r", "reset", show=False), Binding("R", "reset_all", show=False), Binding("s", "save", show=False)]

    def __init__(self, game_dir, words: dict, gear: list | None = None, rows: dict | None = None, who: str = "hero",
                 rating: str = "teen", on_save=None, title: str = "LOOK"):
        """words = the character's spec from the description (lpc_words.spec), gear = equipped items (the hero),
        rows = the LOOK rows to start from (LOOK.md's, or a picture's not yet saved)."""
        super().__init__()
        self.game_dir, self.words, self.gear, self.who, self.rating = (P(game_dir) if game_dir else None), words, \
            gear or [], who, rating
        self.rows = {k: dict(r) for k, r in (rows if rows is not None else L.load(self.game_dir).get(who, {})).items()}
        self.on_save, self.title = on_save, title
        self.slots = [s for s, _ in L.D["slots"]]
        self.sel = 0
        self.gear_slots = {r[0] for g in self.gear if (r := L.item_look(g, words["body_type"], self.rows, rating))}

    def compose(self) -> ComposeResult:
        yield Static(id="lbanner", classes="vbanner")
        with Horizontal(id="lbody"):
            yield Static(id="llist", classes="window")
            yield FigView(id="lfig", classes="window")
        yield Static(pointer.bar_text(LOOK_KEYS), classes="vkeys")

    def on_mount(self) -> None:
        self.query_one("#llist").border_title = "SLOTS"
        self.query_one("#lfig").border_title = "PREVIEW"
        self.refresh_all()

    def on_resize(self, _=None) -> None:
        self.refresh_all()

    def spec(self) -> dict:
        return L.dress(self.words, self.gear, self.rows, self.rating)

    def source(self, slot: str) -> str:
        if slot in self.rows:
            return "you"
        if slot in self.gear_slots:
            return "gear"
        return {"npc": "words", "equip": "gear", "faction": "livery", "role": "role"}.get(self.words.get("why", {}).get(slot),
                                                                                         "fill")

    def refresh_all(self) -> None:
        sp = self.spec()
        fitn = ""
        if self.game_dir and self.who == "hero":   # appearance-dress.md: the dress fit here with these rows
            from ..social import appearance
            fitn = appearance.look_note(self.game_dir, [r["item"] for r in self.rows.values()
                                                        if r.get("item") not in ("", "-", "none")])
        self.query_one("#lbanner", Static).update(_banner(f"{self.title} — {'saved per campaign' if self.game_dir else 'new hero'}"
                                                          + (f" · {fitn}" if fitn else ""), self.size.width))
        t = Text(no_wrap=True, overflow="ellipsis")
        for i, (slot, label) in enumerate(L.D["slots"]):
            s = L.selection(sp, slot)
            hi = i == self.sel
            st = "bold $lb-accent" if hi else "$lb-text"
            t.append(("▸ " if hi else "  ") + f"{label:<10}", style=theme.s(st))
            name = _name(s["item"]).split(" ", 1)[-1] if s else "—"          # "torso clothes robe" -> "clothes robe"
            t.append(f"{name:<18.18}", style=theme.s(st if s else "$lb-frame"))
            t.append(f" {(L._key(s) or '') if s else '':<9.9}", style=theme.s("$lb-muted"))
            t.append(f" {self.source(slot):<5}\n", style=theme.s("italic $lb-accent" if slot in self.rows else "$lb-frame"))
        self.query_one("#llist", Static).update(t)
        self.query_one(FigView).show([("", sp)])

    # --- actions
    def _row(self, slot: str) -> dict:
        return self.rows.setdefault(slot, {"item": "-", "color": "-"})

    def action_slot(self, d: int) -> None:
        self.sel = (self.sel + d) % len(self.slots)
        self.refresh_all()

    def action_part(self, d: int) -> None:
        slot, sp = self.slots[self.sel], self.spec()
        cands = L.candidates(slot, sp["body_type"], self.rating)
        if len(cands) < 2:
            return
        cur = L.selection(sp, slot)
        i = cands.index(cur["item"]) if cur and cur["item"] in cands else (cands.index("none") if "none" in cands else -1)
        self._row(slot)["item"] = cands[(i + d) % len(cands)]
        self.refresh_all()

    def action_colour(self, d: int) -> None:
        slot = self.slots[self.sel]
        cur = L.selection(self.spec(), slot)
        if not cur:
            return
        cs = L.colours(cur["item"])
        if not cs:
            return
        k = L._key(cur)
        i = cs.index(k) if k in cs else -1
        self._row(slot)["color"] = cs[(i + d) % len(cs)]
        self.refresh_all()

    def action_pose(self) -> None:
        self.query_one(FigView).step_pose()

    def action_reset(self) -> None:
        self.rows.pop(self.slots[self.sel], None)
        self.refresh_all()

    def action_reset_all(self) -> None:
        self.rows = {k: r for k, r in self.rows.items() if k.startswith("item:")}   # a picture's item looks stay
        self.refresh_all()

    def action_save(self) -> None:
        if self.on_save:
            self.on_save(dict(self.rows))
        elif self.game_dir is not None:
            try:
                L.save(self.game_dir, self.who, self.rows)
            except OSError as e:
                self.app.notify(str(e), severity="error")
                return
        self.app.notify("Look saved — the band, portrait and scene view show it.", timeout=4)
        self.dismiss("saved")

    def action_back(self) -> None:
        self.dismiss(None)


class WardrobeScreen(Screen):
    DEFAULT_CSS = CSS
    BINDINGS = [Binding("escape", "back", show=False), Binding("up", "move(-1)", show=False),
                Binding("down", "move(1)", show=False), Binding("v", "pose", show=False)]

    def __init__(self, now: dict, items: list[dict], title: str = "WARDROBE", start: str | None = None,
                 rows: dict | None = None, rating: str = "teen", gear: list | None = None, game=None):
        """now = the hero as on the band (lpc_look.dress); items = [{name, kind, grade?, rarity?, upgrade?, price?,
        merchant?}]; gear = the equipped items (lpc_look.gear_of), for the "looks the same as your ..." note;
        game = the campaign: the selected ware's merchant greets and reacts (merchant-reactions.md)."""
        super().__init__()
        self.now, self.title, self.gear, self.game = now, title, gear or [], game
        self.say: dict[str, tuple[str, str]] = {}      # merchant id -> (name, speech): the line under the name
        found = []
        for it in items:
            r = L.item_look(it, now["body_type"], rows, rating)
            sec = L.section_of(r[0], r[1]) if r else None
            if sec:
                found.append((sec, it, r))
        order = [s for s, _ in L.D["sections"]]
        self.list = sorted(found, key=lambda f: order.index(f[0]))      # stable: the shop's / bag's own order inside
        self.skipped = len(items) - len(found)
        self.sel = next((i for i, (_, it, _) in enumerate(self.list) if it["name"] == start), 0)
        self.react()

    def react(self) -> None:
        """merchant-reactions.md: the selected ware's merchant greets on the first look (entering), then reacts to a
        pricey ware being tried on (browse_expensive); a plain ware keeps the last line."""
        mid = self.list[self.sel][1].get("merchant") if self.game is not None and self.list else None
        if mid:
            r = merchant.react(self.game, mid, {"kind": "browse", "ware": self.list[self.sel][1]["name"]} if mid in self.say
                               else {"kind": "greet"})
            if r:
                self.say[mid] = (r["name"], r["speech"])
            else:
                self.say.setdefault(mid, ("", ""))

    def compose(self) -> ComposeResult:
        yield Static(id="lbanner", classes="vbanner")
        with Horizontal(id="lbody"):
            yield Static(id="llist", classes="window")
            yield FigView(id="lfig", classes="window")
        yield Static(pointer.bar_text(WARD_KEYS), classes="vkeys")

    def on_mount(self) -> None:
        self.query_one("#llist").border_title = "TRY ON"
        self.query_one("#lfig").border_title = "NOW · WITH IT"
        self.refresh_all()

    def on_resize(self, _=None) -> None:
        self.refresh_all()

    def refresh_all(self) -> None:
        self.query_one("#lbanner", Static).update(_banner(f"{self.title} — try on (buying and equipping stay as they are)",
                                                          self.size.width))
        t = Text(no_wrap=True, overflow="ellipsis")
        name, speech = self.say.get(self.list[self.sel][1].get("merchant") if self.list else None) or ("", "")
        if name:   # merchant-reactions.md: the merchant's name, the line under it
            t.append(name + "\n", style=theme.s("bold $lb-accent"))
            for ln in hud.wrap(speech, max(16, self.query_one("#llist").size.width - 2), 4):
                t.append(ln + "\n", style=theme.s("italic $lb-text"))
            t.append("\n")
        last = None
        labels = dict(L.D["sections"])
        for i, (sec, it, r) in enumerate(self.list):
            if sec != last:
                t.append(f"{labels[sec].upper()}\n", style=theme.s("bold $lb-muted"))
                last = sec
            hi = i == self.sel
            fin = it.get("rarity") or it.get("grade") or ""
            t.append(("▸ " if hi else "  ") + f"{it['name'][:24]:<25}", style=theme.s("bold $lb-accent" if hi else "$lb-text"))
            t.append(f"{fin:<10.10}", style=theme.s("$lb-muted"))
            t.append(f"{it['price']}\n" if it.get("price") is not None else "\n", style=theme.s("$lb-text"))
        if self.list and self.game is not None:   # appearance-dress.md: the dress fit here with the selected ware on
            from ..social import appearance
            fitn = appearance.try_note(self.game, self.list[self.sel][1])
            if fitn:
                t.append(f"\nDress here · {fitn}\n", style=theme.s("italic $lb-accent"))
        if not self.list:
            t.append("Nothing here changes how the hero looks.", style=theme.s("italic $lb-muted"))
        elif self.skipped:
            t.append(f"\n({self.skipped} more: no look to try on)", style=theme.s("italic $lb-frame"))
        self.query_one("#llist", Static).update(t)
        if self.list:
            self.query_one(FigView).show(*self.preview())

    def preview(self) -> tuple[list, str, str]:
        """(figures, note, first pose) of the selected item: NOW vs WITH, or NOW alone + why WITH would look the same
        (lpc_look.try_on); weapons open on the attack frame (lpc_look.default_pose)."""
        sec, it, r = self.list[self.sel]
        w, note = L.try_on(self.now, r, it["name"], self.gear)
        figs = [("NOW", self.now)] + ([] if note else [("WITH " + it["name"], w)])
        return figs, note, L.default_pose(sec)

    def action_move(self, d: int) -> None:
        if self.list:
            self.sel = (self.sel + d) % len(self.list)
            self.react()
            self.refresh_all()

    def action_pose(self) -> None:
        self.query_one(FigView).step_pose()

    def action_back(self) -> None:
        self.dismiss(None)


# ---------------------------------------------------------------- item lists
def shop_items(camp) -> list[dict]:
    """The wares of every merchant at the hero's settlement (trade.stock: restocked, priced)."""
    from ..world import needs, world
    from ..social import trade
    pid = world.find(camp, world.here(needs._st(camp).get("position", "")))
    return [{"name": w["name"], "kind": w["class"], "grade": w["grade"], "price": w["price"], "merchant": m}
            for m in (trade.merchants_at(camp, pid) if pid else []) for w in trade.stock(camp, m)]


def bag_items(game_dir) -> list[dict]:
    from ..items import charsheet, loot
    lr = loot.loot_rows(game_dir)
    return [{"name": it["item"], "kind": it["kind"], "rarity": (lr.get(it["item"].lower()) or {}).get("rarity"),
             "upgrade": (lr.get(it["item"].lower()) or {}).get("upgrade", 0)} for it in charsheet.parse(game_dir)["items"]]


def hero_parts(game_dir):
    """(words spec, gear, LOOK rows, art rating) of the save's hero, the inputs of stage.look_spec; None without LPC."""
    from . import lpc, lpc_words
    from ..ui import stage
    if not lpc.available():
        return None
    c = stage._ctx(game_dir)
    sp = lpc_words.spec(c["wk"], "@protagonist", stage._lines(c["look"]("@protagonist")), None, (), c["ww"], c["lens"],
                        c["eq"], c["rating"])
    return (sp, L.gear_of(game_dir), c["looks"].get("hero", {}), c["rating"]) if sp["lpc"] else None
