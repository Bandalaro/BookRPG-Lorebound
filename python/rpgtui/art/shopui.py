"""The MERCHANT screen (/shop, /buy with no ware): docs/features/ui-merchant-skilltree-design.md section 2.1.
KEEPER (the merchant's LPC figure 1x, persona / MBTI / standing chips, mood meter, last reaction, memory) | WARES
(every ware: its LPC layer as an icon, else the bag icon; price band floor / haggled / asking, haggle rounds, coins
before -> after, sold-out restock) | TRY ON (NOW vs WITH IT at 1x via FigView, CHANGES, DRESS).
Numbers come from social/shop.view_model; enter / h / s run /buy /haggle /sell through the app's own command path
(on_cmd), so the screen never invents a price. 80 cols: one panel, tab cycles.
Twin: rust/src/art/shopui.rs (to port). Check: python -m rpgtui.art.shopui (layout helpers).
"""
from __future__ import annotations

import re

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import Screen
from textual.widgets import Static

from . import assetui, engine, lpc, lpc_look as L
from .lookui import FigView, _banner
from ..social import shop
from ..ui import hud, pointer, theme

PANELS = ("WARES", "TRY ON", "KEEPER")            # 80-col tab order
KINDS = (("ALL", ()), ("armour", ("armor",)), ("weapons", ("weapon",)), ("clothes", ("clothing",)),
         ("goods", None))                           # goods = every other class
KEYS = (("←↑↓→", "ware"), ("tab", "panel"), ("enter", "buy"), ("h", "haggle"), ("t", "try on"), ("v", "pose"),
        ("s", "sell"), ("esc", "back"))
KEYS_80 = (("↑↓", "ware"), ("enter", "buy"), ("h", "haggle"), ("tab", "panel"), ("esc", "back"))
TILE_W, TILE_H = 19, 12
CSS = """
.vbanner { height: 1; background: $lb-panel; } .vkeys { height: 1; background: $lb-panel; }
#sbody { height: 1fr; } #skeep { height: 1fr; } #sware { height: 1fr; } #stry { height: 1fr; }
#sfig { height: 1fr; } #schg { height: auto; }
#skeep, #sware, #schg { text-wrap: nowrap; text-overflow: clip; }
"""
REACT = {"big_buy": ("emote", 3, 0.25), "haggle_win": ("emote", 3, 0.25), "haggle_big_win": ("emote", 3, 0.25),
         "haggle_soured": ("hurt", 1, 0.5)}  # situation -> (LPC row, frames, s per frame), played once


def band_line(floor: int, haggled: int | None, asking: int, base: int, n: int) -> str:
    """floor ├──◆──●──┤ base on n cells: ◆ = today's haggled price, ● = asking (the design's price band)."""
    span = max(1, base - floor)
    cells = ["─"] * n
    pos = lambda v: min(n - 1, max(0, (v - floor) * (n - 1) // span))
    cells[pos(asking)] = "●"
    if haggled is not None:
        cells[pos(haggled)] = "◆"
    return "├" + "".join(cells) + "┤"


def keeper_px(spec: dict, row: str, col: int, max_w: int, max_h: int) -> list:
    """The keeper 1x: the frame cut to its edges, max_w wide around the centre, head kept, feet cut below max_h px
    (the Title surface's head-down rule; never scaled). Height made even."""
    px = L._bbox([[c[:3] if c[3] >= 128 else None for c in r] for r in engine.frame(spec, row, "down", col, 64)])
    if len(px[0]) > max_w:
        k = (len(px[0]) - max_w) // 2
        px = [r[k:k + max_w] for r in px]
    px = px[:max_h]
    return px[:len(px) - len(px) % 2]


class ShopScreen(Screen):
    DEFAULT_CSS = CSS
    BINDINGS = [Binding("escape", "back", show=False), Binding("up", "move(0,-1)", show=False),
                Binding("down", "move(0,1)", show=False), Binding("left", "move(-1,0)", show=False),
                Binding("right", "move(1,0)", show=False), Binding("tab", "panel(1)", show=False, priority=True),
                Binding("shift+tab", "panel(-1)", show=False, priority=True), Binding("enter", "buy", show=False),
                Binding("h", "haggle", show=False), Binding("t", "pin", show=False), Binding("v", "pose", show=False),
                Binding("n", "now", show=False), Binding("plus,equals_sign", "qty(1)", show=False),
                Binding("minus", "qty(-1)", show=False), Binding("s", "sell", show=False)] + \
        [Binding(str(i + 1), f"kind({i})", show=False) for i in range(len(KINDS))]

    def __init__(self, game, hero: dict, gear: list, rows: dict | None = None, rating: str = "teen",
                 mid: str | None = None, on_cmd=None, now: int | None = None):
        """hero = the hero's spec as on the band (lpc_look.dress); on_cmd(text) -> the result note (the app runs it
        exactly as if typed: /buy /haggle /sell); now = a fixed clock (tests / renders)."""
        super().__init__()
        self.game, self.hero, self.gear, self.rows, self.rating = game, hero, gear, rows, rating
        self.on_cmd, self.now = on_cmd, now
        self.mids = shop.merchants_here(game)
        self.mid = mid if mid in self.mids else (self.mids[0] if self.mids else None)
        self.sel = self.kind = self.panel = 0
        self.qty, self.selling, self.show_now, self.last = 1, False, False, ""
        self.anim: tuple[str, int] | None = None     # (row, col) while a reaction plays
        self.speech, self.hits = "", []
        from ..social import merchant
        r = merchant.react(game, self.mid, {"kind": "greet"}, now) if self.mid else None
        self.speech = r["speech"] if r else ""
        self.load()

    # ------------------------------------------------------------ data
    def load(self) -> None:
        self.vm = shop.view_model(self.game, self.mid, self.now) if self.mid else None
        self.items = self._filter()
        self.sel = min(self.sel, max(0, len(self.items) - 1))

    def _filter(self) -> list[dict]:
        if self.vm is None:
            return []
        if self.selling:
            from ..items import charsheet
            from ..social import trade
            out = []
            for it in charsheet.parse(self.game)["items"]:
                o = trade.sell_offer(self.game, self.mid, it, self.now)
                if "error" not in o:
                    out.append({"name": it["item"], "class": it.get("kind") or "", "grade": o.get("grade", ""),
                                "qty": it.get("qty") or 1, "offer": o["price"]})
            return out
        cls = KINDS[self.kind][1]
        known = {c for _, cs in KINDS for c in (cs or ())}
        return [w for w in self.vm["wares"] if not cls and cls is not None or
                (cls is None and w["class"] not in known) or (cls and w["class"] in cls)]

    def ware(self) -> dict | None:
        return self.items[self.sel] if self.items else None

    def today(self, w: dict) -> int:
        return w["haggled"] if w.get("haggled") is not None else w["price"]

    # ------------------------------------------------------------ layout
    def compose(self) -> ComposeResult:
        yield Static(id="sbanner", classes="vbanner")
        with Horizontal(id="sbody"):
            yield Static(id="skeep", classes="window")
            yield Static(id="sware", classes="window")
            with Vertical(id="stry", classes="window"):
                yield FigView(id="sfig")
                yield Static(id="schg")
        yield Static(id="skeys", classes="vkeys")

    def on_mount(self) -> None:
        self.refresh_all()

    def on_resize(self, _=None) -> None:
        self.refresh_all()

    def refresh_all(self) -> None:
        W = self.size.width or 160
        narrow, mid = W < 100, 100 <= W < 120
        kp, wp, tp = (self.query_one(f"#{i}") for i in ("skeep", "sware", "stry"))
        if narrow:
            for i, p in enumerate((wp, tp, kp)):
                p.display, p.styles.width = i == self.panel, "1fr"
        else:
            for p in (kp, wp, tp):
                p.display = True
            kp.styles.width, wp.styles.width, tp.styles.width = (28, 38, "1fr") if mid else (36, 62, "1fr")
        vm = self.vm
        name = vm["name"] if vm else "no merchant here"
        kp.border_title = f"{name.upper()}" + (f" · {vm['persona']}" if vm and mid else "")
        wp.border_title = "SELL" if self.selling else "WARES"
        tp.border_title = "WITH IT · n now" if mid and not self.show_now else ("NOW · n with it" if mid else "TRY ON · NOW → WITH IT")
        ban = f"MERCHANT ▸ {name}" + (f" · {vm['persona']} · {vm['tier']}" if vm and narrow else "")
        if vm:
            ban += f"   {vm['coin'].capitalize()} {vm['coins'] if vm['coins'] is not None else '?'}"
        self.query_one("#sbanner", Static).update(_banner(ban, W))
        bar = pointer.bar_text(KEYS_80 if narrow else KEYS)
        if narrow:
            bar.append(f"   tab: {' · '.join(p for p in PANELS if p != PANELS[self.panel])}", style=theme.s("$lb-muted"))
        self.query_one("#skeys", Static).update(bar)
        h = (self.size.height or 48) - 4
        self.query_one("#skeep", Static).update(self.keeper_text(kp.styles.width.value if not narrow else W - 2, h, W))
        self.query_one("#sware", Static).update(self.wares_text(W, h))
        self.try_on(W)

    # ------------------------------------------------------------ KEEPER
    def keeper_text(self, w: int, h: int, W: int) -> Text:
        vm = self.vm
        if vm is None:
            return Text("No merchant here.", style=theme.s("italic $lb-muted"))
        out: list[Text] = []
        sp = None
        try:
            from ..ui import stage
            sp = stage.look_spec(self.game, self.mid)
        except Exception:   # noqa: BLE001 - a keeper without art still trades
            sp = None
        if sp:
            row, col = self.anim or ("walk", 0)
            rows_px = 2 * (h - 10) if W >= 120 else 30     # full figure at >= 120 cols, else head-down 15 rows
            px = keeper_px(sp, row, col, int(w) - 6, rows_px)
            pad = " " * max(0, (int(w) - 4 - len(px[0])) // 2)
            for ln in assetui.half_lines(px, theme.s("$lb-panel")):
                out.append(Text(pad) + ln)
        t = Text()
        t.append(f" {vm['persona']} ", style=theme.s("bold $lb-text on $lb-accent"))
        if vm["mbti"]:
            t.append(f" {vm['mbti']} ", style=theme.s("bold $lb-text on $lb-panel-hi"))
        t.append(f" {vm['tier']} {vm['price_pct']:+d}% ", style=theme.s("bold $lb-text on $lb-panel-hi"))
        out.append(t)
        t = Text("mood ", style=theme.s("$lb-muted"))
        t.append("◆" * (vm["step"] + 1) + "◇" * (4 - vm["step"]), style=theme.s("$lb-accent"))
        t.append(f" {vm['band']}", style=theme.s("$lb-muted"))
        out.append(t)
        out.append(Text(""))
        for i, ln in enumerate(hud.wrap(self.speech, max(16, int(w) - 6), 5)):
            out.append(Text(("▸ " if i == 0 else "  ") + ln, style=theme.s("$lb-text")))
        out.append(Text(""))
        mem = f"knows you: {vm['visits']} talks" if vm["visits"] else "first meeting"
        out.append(Text(mem + (f" · last: {vm['last']}" if vm["last"] else ""), style=theme.s("$lb-muted")))
        return Text("\n", no_wrap=True, overflow="crop").join(out)

    # ------------------------------------------------------------ WARES
    def wares_text(self, W: int, h: int) -> Text:
        out: list[Text] = []
        tabs = Text()
        for i, (lab, _) in enumerate(KINDS):
            short = lab if W >= 120 else {"ALL": "ALL", "goods": "gds"}.get(lab, lab[:3])
            on = i == self.kind and not self.selling
            tabs.append(f" {short} ", style=theme.s("bold $lb-text on $lb-accent" if on else "$lb-muted"))
        tabs.append(" │ ", style=theme.s("$lb-frame"))
        tabs.append(" SELL ", style=theme.s("bold $lb-text on $lb-accent" if self.selling else "$lb-muted"))
        out.append(tabs)
        self.hits = []
        if not self.items:
            out.append(Text("Nothing to show here." if self.vm else "No merchant at this place.",
                            style=theme.s("italic $lb-muted")))
            return Text("\n", no_wrap=True, overflow="crop").join(out)
        bg = theme.s("$lb-panel")
        sel_st = theme.s("bold $lb-accent")
        if W >= 120:                                         # 3 x N tiles, 16 px icons
            per, vis = 3, max(1, (h - 16) // TILE_H)
            top = max(0, self.sel // per - vis + 1)
            for r in range(top, min(top + vis, -(-len(self.items) // per))):
                tiles = self.items[r * per:(r + 1) * per]
                icons = [assetui.half_lines(L.ware_icon(self._it(w), 16, self.hero["body_type"], self.rows, self.rating)[0], bg)
                         for w in tiles]
                lines = [Text() for _ in range(TILE_H - 2)]
                nl, gl = Text(), Text()
                for k, (w, ic) in enumerate(zip(tiles, icons)):
                    i = r * per + k
                    hi = i == self.sel
                    st = sel_st if hi else theme.s("$lb-panel")
                    lines[0].append("┏" + "━" * 16 + "┓ " if hi else " " * TILE_W, style=st)
                    for j in range(8):
                        lines[1 + j].append("┃" if hi else " ", style=st)
                        lines[1 + j].append_text(ic[j])
                        lines[1 + j].append("┃ " if hi else "  ", style=st)
                    lines[9].append("┗" + "━" * 16 + "┛ " if hi else " " * TILE_W, style=st)
                    self.hits.append((k * TILE_W, 1 + (r - top) * TILE_H, (k + 1) * TILE_W, 1 + (r - top + 1) * TILE_H, i))
                    nl.append(f" {w['name'][:TILE_W - 2]:<{TILE_W - 1}}", style=sel_st if hi else theme.s("$lb-text"))
                    gl.append(f" {str(w.get('grade', ''))[:10]:<10}", style=theme.s(self._grade_st(w)))
                    gl.append(self._price(w, TILE_W - 11), style=theme.s("$lb-text"))
                out.extend(lines)
                out.extend([nl, gl])
            out.append(Text("─" * 58, style=theme.s("$lb-frame")))
        elif W >= 100:                                       # a list: 10 px icon + 3 text rows
            vis = max(1, (h - 11) // 5)
            top = max(0, self.sel - vis + 1)
            for i in range(top, min(top + vis, len(self.items))):
                w = self.items[i]
                ic = assetui.half_lines(L.ware_icon(self._it(w), 10, self.hero["body_type"], self.rows, self.rating)[0], bg)
                txt = [Text(w["name"][:20], style=sel_st if i == self.sel else theme.s("bold $lb-text")),
                       Text(f"{str(w.get('grade', ''))[:10]:<11}", style=theme.s(self._grade_st(w))) + Text(self._price(w, 9)),
                       Text(self._stock(w), style=theme.s("$lb-muted")), Text("")]
                self.hits.append((0, 1 + (i - top) * 5, 36, 1 + (i - top + 1) * 5, i))
                for j in range(5):
                    t = Text("▸ " if i == self.sel and j == 1 else "  ", style=sel_st)
                    t.append_text(ic[j])
                    t.append("  ")
                    t.append_text(txt[j] if j < 4 else Text(""))
                    out.append(t)
            if top + vis < len(self.items):
                out.append(Text(f"  … {len(self.items) - top - vis} more ↓", style=theme.s("$lb-muted")))
        else:                                                # 80 cols: a text table, a one-cell kind glyph
            vis = max(1, h - 10)
            top = max(0, self.sel - vis + 1)
            for i in range(top, min(top + vis, len(self.items))):
                w, hi = self.items[i], i == self.sel
                t = Text(" ◈ " if L.item_look(self._it(w), self.hero["body_type"]) else " ◇ ", style=theme.s("$lb-muted"))
                t.append(("▸ " if hi else "  ") + f"{w['name'][:28]:<29}", style=sel_st if hi else theme.s("$lb-text"))
                t.append(f"{str(w.get('grade', ''))[:11]:<12}", style=theme.s(self._grade_st(w)))
                t.append(self._price(w, 8) + "  ", style=theme.s("$lb-text"))
                t.append(self._stock(w, short=True), style=theme.s("$lb-muted"))
                self.hits.append((0, 1 + i - top, W, 2 + i - top, i))
                out.append(t)
            out.append(Text("─" * (W - 4), style=theme.s("$lb-frame")))
        out.extend(self.detail(W))
        return Text("\n", no_wrap=True, overflow="crop").join(out)

    def _it(self, w: dict) -> dict:
        return {"name": w["name"], "kind": w["class"], "grade": w.get("grade")}

    def _grade_st(self, w: dict) -> str:
        return {"fine": "$lb-good", "masterwork": "$lb-warn"}.get(str(w.get("grade")), "$lb-text")

    def _price(self, w: dict, n: int) -> str:
        p = w["offer"] if self.selling else self.today(w)
        return f"{p:>{n - 2}} ¤"

    def _stock(self, w: dict, short: bool = False) -> str:
        if self.selling:
            return f"carried {w['qty']}"
        if w["qty"] < 1:
            return f"sold out · {w['restock']}d" if short else f"sold out · restocks in {w['restock']} day" + ("s" if w["restock"] > 1 else "")
        return f"{w['qty']}/{w['max_qty']}" if short else f"stock {w['qty']}/{w['max_qty']}"

    def detail(self, W: int) -> list[Text]:
        """The selected ware: name line, price band, haggle rounds, coins before -> after, the last result, chips."""
        w, vm = self.ware(), self.vm
        if w is None or vm is None:
            return []
        out = [Text.assemble((w["name"], theme.s("bold $lb-accent")),
                             (f" · {w['class']} · {w.get('grade', '')} · {self._stock(w)}", theme.s("$lb-muted")))]
        coins, coin = vm["coins"], "¤"
        if self.selling:
            total = w["offer"] * self.qty
            out.append(Text(f"OFFER {w['offer']} ¤ each · {vm['name']} buys it back"))
            if coins is not None:
                out.append(Text(f"YOU {coins} {coin} → {coins + total} {coin} after selling {self.qty}"))
        else:
            n = 20 if W >= 120 else 12
            out.append(Text.assemble(("PRICE ", theme.s("$lb-muted")), f"floor {w['floor']} ",
                                     (band_line(w["floor"], w["haggled"], w["price"], w["base"], n), theme.s("$lb-accent")),
                                     f" {w['base']} base"))
            hg = f"haggled {w['haggled']}" if w["haggled"] is not None else "not haggled"
            out.append(Text(f"      asking {w['price']} · {hg}"))
            left = 0 if w["closed"] else w["max_rounds"] - w["rounds"]
            out.append(Text.assemble(("HAGGLE ", theme.s("$lb-muted")),
                                     ("●" * w["rounds"] + "○" * (w["max_rounds"] - w["rounds"]), theme.s("$lb-accent")),
                                     f" {left} round{'s' if left != 1 else ''} left today" + (" · closed" if w["closed"] else "")))
            total = self.today(w) * self.qty
            if coins is not None:
                after = coins - total
                out.append(Text.assemble(("YOU ", theme.s("$lb-muted")), f"{coins} {coin} → ",
                                         (f"{after} {coin}", theme.s("$lb-bad" if after < 0 else "$lb-text")),
                                         f" after buying {self.qty}"))
        if self.last:
            for ln in hud.wrap(self.last, max(20, (62 if W >= 120 else 36 if W >= 100 else W) - 4), 3):
                out.append(Text(ln, style=theme.s("italic $lb-text")))
        chips = Text()
        for k, lab in ((("enter", f"sell {w['offer'] * self.qty}") if self.selling else ("enter", f"buy {self.today(w) * self.qty}")),
                       ("h", "haggle"), ("t", "try"), ("+-", f"qty {self.qty}"), ("s", "wares" if self.selling else "sell")):
            if self.selling and k == "h":
                continue
            chips.append(f" {k} ", style=theme.s("bold $lb-text on $lb-accent"))
            chips.append(f" {lab}  ")
        out.append(chips)
        return out

    # ------------------------------------------------------------ TRY ON
    def try_on(self, W: int) -> None:
        w = self.ware()
        fig, chg = self.query_one("#sfig", FigView), self.query_one("#schg", Static)
        if w is None:
            fig.show([])
            chg.update("")
            return
        it = self._it(w)
        r = L.item_look(it, self.hero["body_type"], self.rows, self.rating)
        t = Text()
        if r is None:
            fig.show([("NOW", self.hero)], "no look: this ware does not change the figure")
        else:
            wth, note = L.try_on(self.hero, r, w["name"], self.gear)
            figs = [("NOW", self.hero), ("WITH IT", wth)]
            if 100 <= W < 120:
                figs = [figs[0] if self.show_now else figs[1]]
            fig.show(figs, note, L.default_pose(L.section_of(r[0], r[1])))
            old = L.selection(self.hero, r[0])
            t.append("CHANGES\n", style=theme.s("bold $lb-muted"))
            t.append(f"+ {r[0]}: {w['name']}", style=theme.s("$lb-good"))
            t.append(f"   − {old['item'].split('_')[-1]}\n" if old else "\n", style=theme.s("$lb-bad"))
        t.append(f"+ {w['class']} · {w.get('grade', '')}\n", style=theme.s("$lb-good"))
        from ..social import appearance
        fitn = appearance.try_note(self.game, it)
        t.append("DRESS\n", style=theme.s("bold $lb-muted"))
        t.append(f"here: {fitn or 'no code'}", style=theme.s("$lb-text"))
        if 100 <= W < 120:   # 100 cols: the haggle summary + the effect line under the 1x figure
            hg = f" → haggled {w['haggled']}" if w.get("haggled") is not None else ""
            t = Text.assemble(f"{w.get('offer', w['price'])} ¤{hg}  ",
                              ("●" * w.get("rounds", 0) + "○" * (w.get("max_rounds", 0) - w.get("rounds", 0)),
                               theme.s("$lb-accent")),
                              (f"\n+ {w['class']} · {w.get('grade', '')}", theme.s("$lb-good")))
        chg.update(t)

    # ------------------------------------------------------------ actions
    def _run(self, text: str) -> None:
        """/buy /haggle /sell exactly as typed (the app's code path); the keeper reacts with the stored situation."""
        if self.on_cmd is None:
            return
        from ..social import merchant
        before = merchant._mood(merchant._db(self.game), self.mid)["last_sit"]
        self.last = self.on_cmd(text) or ""
        mo = merchant._mood(merchant._db(self.game), self.mid)
        if mo["last_sit"] != before or mo["last_sit"] in REACT:
            self.play(mo["last_sit"] or "")
        said = re.findall(r'[“"](.+?)[”"]', "\n".join(ln for ln in self.last.split("\n") if not ln.startswith("[trade]")))
        self.speech = said[-1] if said else self.speech
        self.load()
        self.refresh_all()

    def play(self, sit: str) -> None:
        if sit not in REACT:
            return
        row, n, dt = REACT[sit]
        for k in range(n):
            self.set_timer(dt * k + 0.01, lambda k=k: self._frame((row, k)))
        self.set_timer(dt * n, lambda: self._frame(None))

    def _frame(self, a) -> None:
        self.anim = a
        self.refresh_all()

    def action_move(self, dx: int, dy: int) -> None:
        if self.items:
            per = 3 if (self.size.width or 160) >= 120 else 1
            step = dx if per > 1 else dx + dy
            step += dy * per if per > 1 else 0
            self.sel = max(0, min(len(self.items) - 1, self.sel + step))
            self.qty = 1
            self.refresh_all()

    def action_panel(self, d: int) -> None:
        self.panel = (self.panel + d) % len(PANELS)
        self.refresh_all()

    def action_kind(self, i: int) -> None:
        self.kind, self.selling, self.sel = i, False, 0
        self.load()
        self.refresh_all()

    def action_qty(self, d: int) -> None:
        w = self.ware()
        if w:
            self.qty = max(1, min(w["qty"] or 1, self.qty + d))
            self.refresh_all()

    def action_buy(self) -> None:
        w = self.ware()
        if w:
            self._run(f"/sell {w['name']} {self.qty}" if self.selling else f"/buy {w['name']} {self.qty}")

    def action_haggle(self) -> None:
        w = self.ware()
        if w and not self.selling:
            self._run(f"/haggle {w['name']}")

    def action_sell(self) -> None:
        self.selling, self.sel, self.qty = not self.selling, 0, 1
        self.load()
        self.refresh_all()

    def action_pin(self) -> None:
        self.query_one("#sfig", FigView).pinned = True

    def action_pose(self) -> None:
        self.query_one("#sfig", FigView).step_pose()

    def action_now(self) -> None:
        self.show_now = not self.show_now
        self.refresh_all()

    def action_back(self) -> None:
        self.dismiss(None)

    def on_click(self, ev) -> None:
        """Click a tile / row = select; a second click on the selected one = buy; a click on a panel focuses it."""
        wp = self.query_one("#sware")
        off = ev.get_content_offset(wp)
        if off is None:
            return
        hit = next((i for x0, y0, x1, y1, i in self.hits if x0 <= off.x < x1 and y0 <= off.y < y1), None)
        if hit is None:
            return
        if hit == self.sel and ev.chain >= 2:
            self.action_buy()
        else:
            self.sel, self.qty = hit, 1
            self.refresh_all()

    def on_mouse_scroll_down(self, _ev) -> None:
        self.action_move(0, 1)

    def on_mouse_scroll_up(self, _ev) -> None:
        self.action_move(0, -1)


def check() -> None:
    assert band_line(30, 36, 40, 46, 16) == "├─────◆───●──────┤", band_line(30, 36, 40, 46, 16)
    assert band_line(10, None, 10, 10, 4) == "├●───┤"
    print("shopui ok")


if __name__ == "__main__":
    check()
