"""SKILL TREE (key k) and GRIMOIRE (key g inside it): docs/features/ui-merchant-skilltree-design.md sections 2.2, 3.3.
Twin: rust/src/ui/skilltree.rs (PENDING PORT; round-4 build log in the design doc lists what it must mirror).

Three panels (160 cols): HERO | SKILL TREE or GRIMOIRE | NODE + FUSION PREVIEW.
  HERO     the hero's LPC figure (stage.look_spec, the band's spec) acting out the focused skill: the LPC row of
           power/skillview.cast(atoms), 2 ticks per frame at 8 fps, then 1 s standing, then again; on frames >= 2 the
           skill's fx clip (ui/fx.py, drawn by the sprite engine) is drawn over it at native size, CUT to the window
           (never scaled; alpha cut 128): a beam / arc / bolt leaves the casting hand (`hand`: the engine's weapon
           anchors for that frame), any other fx sits by the body. Under it: POOLS bars (the focused skill's cost
           dimmed on its pool), USES, REALM, scale.
  TREE     one box per skill CHAIN (nodes sharing an id before '@': "Cloudstep Sword" T3 + "@5" = one box), the
           full name on up to 2 lines, 5 rank pips + rank name (owned) or the DP cost, the pool tag on the top
           border. Lanes = branches, rows = the chains' entry tiers, edges as the old tree (met = accent-dim).
  NODE     views.node_detail + views.fx_detail of the chain's current node + the chain's next node + the next
           evolution step (evomap: the lowest-distance edge).
  FUSION   f on an owned chain, then move to a second owned chain: skillatoms.react + the fused kind from
           evomap.neighbours(..., others); enter on a ready fusion queues an app line for the GM (the GM names
           it; code never fuses). Without f: every other owned skill's reaction with the focused one.
  GRIMOIRE g: the owned-skill strip on top (left/right), the centre skill in a double box with its predicted forms
           (evomap next, <= 6) around it, 3 left + 3 right, joined by lines (dotted = not reached, solid accent =
           the focused path), WITNESSED below. Text = evomap.rows / evomap.detail (unchanged); only the drawing is new.
Widths: >= 120 three panels; 100..119 HERO 40 | TREE, NODE + FUSION as a 9-row strip toggled with d (the
Grimoire stacks the 6 forms under the centre box); < 100 one panel at a time, tab cycles TREE -> HERO -> NODE
(15-col nodes; the Grimoire is today's evomap text rows).

Zero model calls. Enter (buy a node / stage a fusion) only queues an app line (the bag's equip queue), the GM
decides. Check: python -m rpgtui.ui.skilltree  (fixture save, layout, chains, cast window, fusion, a headless run).
"""
from __future__ import annotations

import json
import math
import textwrap
from functools import lru_cache

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, ScrollableContainer, Vertical
from textual.geometry import Region
from textual.screen import Screen
from textual.widget import Widget
from textual.widgets import Static

from ..art import assetui, engine, lpc
from ..core.store import P
from ..items import charsheet
from ..power import skillview
from . import theme
from .views import (BANNER_CSS, GRIM_LEGEND, LEGEND, _banner, _fit, _keys, find_node, fx_detail, grimoire_detail,
                    grimoire_text, node_detail, node_state, who)

# ---------------------------------------------------------------- sizes (Rust mirrors these numbers)
FRAME = 64                 # LPC frame px
FEET_UP = 2                # art_standard.json cast_view.feet_up: feet 2 px above the window bottom
FX_MAX = 40                # at most 40 x 40 px of an fx frame, around its centre
KEEP = 8                   # px of a hand-cast fx kept inside the window when the hand is past its right edge
DRAW_S = 0.125             # 8 fps (DRAW_MS 125)
TICKS_PER_FRAME = 2        # LPC frame every 2 ticks
IDLE_TICKS = 8             # 1 s standing between loops
FX_MS = 100                # an fx clip frame lasts 100 ms (sprite-engine effects, fx.FPS 10)
CAST_ROWS_MAX = 26         # 160x48: 26 rows = 52 px (art_standard cast_view w160x48 = 42 x 52)
HERO_W = (44, 40)          # HERO panel cols at >= 120 / 100..119
SIDE_W = 32                # NODE + FUSION column at >= 120
OVER_H = 9                 # the d strip at 100..119
NODE_W = (19, 15)          # node box cols (>= 100 / < 100)
NH, GAP_X, GAP_Y, LANE_GAP, TOP = 5, 1, 2, 1, 3
PIPS = 5
ANIM_ROWS = ("slash", "thrust", "spellcast", "shoot")    # `a` steps the skill's own row, then these
ROW_FRAMES = {r["row"]: r["frames"] for r in skillview.D["rules"]} | {"backslash": 6, "walk": 9,
                                                                       skillview.D["mundane"]["row"]: skillview.D["mundane"]["frames"]}
POOL_ST = {"power": "$lb-accent", "stamina": "$lb-good", "vital": "$lb-bad"}
STATE_ST = {   # state -> (border, name, mark, mark style)
    "owned": ("$lb-accent", "bold $lb-accent", "●", "$lb-accent"),
    "affordable": ("$lb-text", "bold $lb-text", "◈", "bold $lb-good"),
    "available": ("$lb-muted", "$lb-text", "○", "$lb-muted"),
    "locked": ("$lb-frame", "$lb-muted", "×", "$lb-frame")}
MASK = {1: "│", 4: "│", 5: "│", 2: "─", 8: "─", 10: "─", 6: "╭", 12: "╮", 3: "╰", 9: "╯",
        7: "├", 13: "┤", 14: "┬", 11: "┴", 15: "┼"}
N_, E_, S_, W_ = 1, 2, 4, 8
BOX = {"light": "╭╮╰╯─│", "double": "╔╗╚╝═║", "ghost": "┌┐└┘╌╎"}
PANELS = ("TREE", "HERO", "NODE")          # 80-col tab order
TREE_KEYS = (("←↑↓→", "node"), ("enter", "buy"), ("f", "fuse with…"), ("a", "anim"), ("g", "grimoire"), ("i", "bag"),
             ("esc", "back"))
GRIM_KEYS = (("↑↓", "path"), ("←→", "skill"), ("a", "anim"), ("g", "tree"), ("esc", "back"))


# ---------------------------------------------------------------- a cell grid (chars + styles) -> Text
class Grid:
    def __init__(self, w: int, h: int):
        self.w, self.h = max(1, w), max(1, h)
        self.ch = [[" "] * self.w for _ in range(self.h)]
        self.st = [[""] * self.w for _ in range(self.h)]

    def put(self, x: int, y: int, s: str, style: str = "") -> None:
        for k, c in enumerate(s):
            if 0 <= x + k < self.w and 0 <= y < self.h:
                self.ch[y][x + k], self.st[y][x + k] = c, style

    def text(self) -> Text:
        out = Text(no_wrap=True, overflow="crop")
        for y in range(self.h):
            if y:
                out.append("\n")
            run, rs = "", None
            for x in range(self.w):
                if self.st[y][x] != rs and run:
                    out.append(run, style=theme.s(rs) if rs else None)
                    run = ""
                run, rs = run + self.ch[y][x], self.st[y][x]
            if run:
                out.append(run, style=theme.s(rs) if rs else None)
        return out


def wrap2(name: str, w: int) -> list[str]:
    """A node name on at most 2 lines of w cols (long words broken, the rest ends in …)."""
    ls = textwrap.wrap(name, max(1, w)) or [""]
    return ls[:1] + ([_fit(" ".join(ls[1:]), w)] if len(ls) > 1 else [""])


def pips(rank: int) -> str:
    r = max(0, min(PIPS, rank))
    return "◆" * r + "◇" * (PIPS - r)


# ---------------------------------------------------------------- chains (one box per skill chain)
def chains(sheet: dict, owned: list[dict]) -> list[dict]:
    """Nodes sharing an id before '@' -> one chain, in first-seen order. owned = evomap.map(root)['owned'] (rank,
    atoms, next forms). -> [{key, idx (tree indices by tier), name (the first node's), branch, tier (entry), state,
    cur (the node the panel shows: the highest owned, else the first), nxt (the first not-owned node after the owned
    ones, or None), rank, rank_name, owned (the evomap entry or None), atoms, cost (DP of the next step: nxt for an
    owned chain, else the entry node)}]."""
    from ..power import practice, skillatoms as SA
    tree = sheet["tree"]
    by: dict[str, list[int]] = {}
    for i, n in enumerate(tree):
        by.setdefault(n["node"].lower().partition("@")[0], []).append(i)
    om = {}
    for o in owned:
        om.setdefault(o["name"].lower(), o)
        om.setdefault(o["skill"], o)
    out = []
    for key, idx in by.items():
        idx = sorted(idx, key=lambda i: tree[i]["tier"])
        own = [i for i in idx if tree[i]["status"] == "owned"]
        top = tree[own[-1]]["tier"] if own else None
        nxt = next((i for i in idx if tree[i]["status"] != "owned" and (top is None or tree[i]["tier"] > top)), None)
        first = tree[idx[0]]
        o = next((om[k] for i in idx for k in (tree[i]["name"].lower(), charsheet.slug(tree[i]["name"])) if k in om), None)
        rank = (o["rank"] if o else min(PIPS, max(1, top))) if own else 0
        at = o["atoms"] if o else sorted(set(SA.validate([first["name"]])["atoms"]))
        out.append({"key": key, "idx": idx, "name": first["name"], "branch": first["branch"] or "—",
                    "tier": first["tier"], "state": "owned" if own else node_state(sheet, first),
                    "cur": own[-1] if own else idx[0], "nxt": nxt, "rank": rank, "rank_name": practice.rank_name(rank),
                    "owned": o if own else None, "atoms": at,
                    "cost": tree[nxt]["cost_dp"] if nxt is not None else None if own else first["cost_dp"]})
    return out


def chain_edges(sheet: dict, chs: list[dict]) -> list[tuple[int, int, bool]]:
    """(parent chain, child chain, met): every requirement of a chain's node on another chain (met = all met)."""
    tree, of = sheet["tree"], {}
    for c, ch in enumerate(chs):
        for i in ch["idx"]:
            of[i] = c
    got: dict[tuple[int, int], bool] = {}
    for c, ch in enumerate(chs):
        for i in ch["idx"]:
            for (rid, mn), met in charsheet.requirement_status(sheet, tree[i]):
                p = find_node(tree, rid, mn)
                if p is not None and of[p] != c:
                    got[(of[p], c)] = got.get((of[p], c), True) and met
    return [(p, c, m) for (p, c), m in got.items()]


def layout(chs: list[dict], edges: list, nw: int) -> dict:
    """Lanes (branches, first-seen) x rows (distinct entry tiers); chains on one lane + tier sit side by side.
    -> {lanes [(branch, x, width)], boxes [(x, y, row)], edges, w, h, nw}."""
    tiers = sorted({c["tier"] for c in chs})
    row_of = {t: r for r, t in enumerate(tiers)}
    ncol: dict[str, int] = {}
    col, taken = [], set()
    for c in chs:
        k = 0
        while (c["branch"], k, c["tier"]) in taken:
            k += 1
        taken.add((c["branch"], k, c["tier"]))
        ncol[c["branch"]] = max(ncol.get(c["branch"], 0), k + 1)
        col.append(k)
    lanes, lane_x, x = [], {}, 1
    for b, n in ncol.items():
        span = n * nw + (n - 1) * GAP_X
        lw = max(len(b) + 2, span)
        lanes.append((b, x, lw))
        lane_x[b] = x + (lw - span) // 2
        x += lw + LANE_GAP
    boxes = [(lane_x[c["branch"]] + k * (nw + GAP_X), TOP + row_of[c["tier"]] * (NH + GAP_Y), row_of[c["tier"]])
             for c, k in zip(chs, col)]
    return {"lanes": lanes, "boxes": boxes, "edges": edges, "nw": nw,
            "w": x - LANE_GAP + 1, "h": TOP + len(tiers) * (NH + GAP_Y) - GAP_Y}


def box_at(lay: dict, x: int, y: int) -> int | None:
    nw = lay["nw"]
    return next((i for i, (bx, by, _) in enumerate(lay["boxes"]) if bx <= x < bx + nw and by <= y < by + NH), None)


def tree_grid(chs: list[dict], lay: dict, focus: int | None, src: int | None = None,
              pools: list[tuple[str, str]] | None = None) -> Grid:
    """The tree canvas. src = the fusion source chain (green double border); pools[i] = (tag, role) or ("", "")."""
    W, H, nw = lay["w"], lay["h"], lay["nw"]
    g = Grid(W, H)
    mask = [[0] * W for _ in range(H)]
    mcol = [[""] * W for _ in range(H)]
    arrows: dict[tuple[int, int], tuple[str, str]] = {}
    for b, x, lw in lay["lanes"]:
        g.put(x + (lw - len(b)) // 2, 0, b.upper(), "bold $lb-accent")
        g.put(x, 1, "━" * lw, "$lb-frame")
    # edges (unmet first, met on top): parent side -> a channel next to the child -> an arrow at the child
    for pi, ci, met in sorted(lay["edges"], key=lambda e: e[2]):
        (px, py, pr), (cx, cy, cr) = lay["boxes"][pi], lay["boxes"][ci]
        pcx, ccx = px + nw // 2, cx + nw // 2
        if cr > pr:
            y0, chan, into = py + NH, cy - 1, "▼"
        elif cr < pr:
            y0, chan, into = py - 1, cy + NH, "▲"
        else:
            y0, chan, into = py + NH, cy + NH, "▲"
        col = "$lb-accent-dim" if met else "$lb-frame"
        step = 1 if chan >= y0 else -1
        pts = [(pcx, y) for y in range(y0, chan + step, step)]
        sx = 1 if ccx >= pcx else -1
        pts += [(x, chan) for x in range(pcx + sx, ccx + sx, sx)] if ccx != pcx else []
        to_parent = N_ if y0 > py else S_
        seq = [None] + pts + [None]
        for k, (x, y) in enumerate(pts):
            if not (0 <= x < W and 0 <= y < H):
                continue
            m = to_parent if k == 0 else 0
            if k == len(pts) - 1:
                m |= S_ if into == "▼" else N_
            for nb in (seq[k], seq[k + 2]):
                if nb is not None:
                    dx, dy = nb[0] - x, nb[1] - y
                    m |= E_ if dx > 0 else W_ if dx < 0 else S_ if dy > 0 else N_
            mask[y][x] |= m
            mcol[y][x] = col
        arrows[(ccx, chan)] = (into, col)
    for y in range(H):
        for x in range(W):
            if mask[y][x]:
                g.put(x, y, MASK.get(mask[y][x], "┼"), mcol[y][x])
    for (x, y), (a, col) in arrows.items():
        g.put(x, y, a, col)
    # boxes on top: border + pool tag / mark + name (2 lines) / pips + rank name or DP cost
    for i, c in enumerate(chs):
        bx, by, _ = lay["boxes"][i]
        foc, fsrc = i == focus, i == src
        border, text, mark, mst = STATE_ST[c["state"]]
        tl, tr, bl, br, hz, vt = BOX["double" if foc or fsrc else "light"]
        bg = " on $lb-panel-hi" if foc else ""
        bs = ("bold $lb-good" if fsrc else "bold $lb-accent" if foc else border) + bg
        g.put(bx, by, tl + hz * (nw - 2) + tr, bs)
        tag, role = (pools[i] if pools else ("", ""))
        if tag and len(tag) + 4 <= nw - 2:
            g.put(bx + nw - 3 - len(tag), by, f" {tag} ", POOL_ST.get(role, "$lb-muted") + bg)
        l1, l2 = wrap2(c["name"], nw - 5)
        for j, (left, body, bst) in enumerate(((f" {mark} ", l1, text), ("   ", l2, text))):
            g.put(bx, by + 1 + j, vt, bs)
            g.put(bx + 1, by + 1 + j, left, (mst if j == 0 else "") + bg)
            g.put(bx + 4, by + 1 + j, body.ljust(nw - 5), bst + bg)
            g.put(bx + nw - 1, by + 1 + j, vt, bs)
        right = c["rank_name"] if c["state"] == "owned" else (f"{c['cost']} DP" if c.get("cost") is not None else "")
        right = _fit(right, nw - 10)
        g.put(bx, by + 3, vt + " " * (nw - 2) + vt, bs)
        g.put(bx + 1, by + 3, " " * (nw - 2), bg.strip())
        g.put(bx + 2, by + 3, pips(c["rank"]), ("$lb-accent" if c["state"] == "owned" else "$lb-frame") + bg)
        g.put(bx + nw - 2 - len(right), by + 3, right,
              ("$lb-muted" if c["state"] == "owned" else "bold $lb-good" if c["state"] == "affordable" else "$lb-muted") + bg)
        g.put(bx, by + 4, bl + hz * (nw - 2) + br, bs)
    return g


# ---------------------------------------------------------------- the cast window (CastView)
def spec_key(spec: dict) -> str:
    return json.dumps({k: spec[k] for k in ("body_type", "parts", "engine") if k in spec}, sort_keys=True)


@lru_cache(maxsize=256)
def frame_px(key: str, row: str, direction: str, col: int) -> tuple:
    """One LPC frame of the spec as rows of (r, g, b) | None (alpha >= 128). A row the body has no art for (an
    empty frame) falls back to standing: walk, col 0."""
    f = engine.frame(json.loads(key), row, direction, col, FRAME)
    px = tuple(tuple(c[:3] if c[3] >= 128 else None for c in r) for r in f)
    if row != "walk" and not any(c for r in px for c in r):
        return frame_px(key, "walk", direction, 0)
    return px


@lru_cache(maxsize=64)
def body_box(key: str) -> tuple[int, int, int, int]:
    """(x0, y0, x1, y1) of the standing figure (walk, down, col 0): the reference every cast frame is placed by,
    so the figure never jumps between frames."""
    px = frame_px(key, "walk", "down", 0)
    ys = [y for y, r in enumerate(px) if any(r)]
    xs = [x for r in px for x, c in enumerate(r) if c]
    return (min(xs), min(ys), max(xs), max(ys)) if xs else (16, 14, 47, 61)


_CLIPS: dict = {}           # clip id -> FxClip | None (loaded once)


def fx_frames(clip: str) -> int:
    c = _clip(clip)
    return len(c.frames) if c else 0


def _clip(clip: str):
    if clip not in _CLIPS:
        from . import fx
        _CLIPS[clip] = fx.load_clip(clip) if clip else None
    return _CLIPS[clip]


class FxPx(tuple):
    """fx_px's rows (rgb | None) + launch: the (x, y) in them that leaves the casting hand (None: placed by the body)."""
    launch = None


@lru_cache(maxsize=256)
def fx_px(clip: str, i: int) -> FxPx | None:
    """Frame i of an fx clip (alpha >= 128). One cast from a hand (fx.LAUNCHED: a launch point) is the whole frame;
    any other is cut to its opaque box, then to at most FX_MAX x FX_MAX px around its centre. Native size, never
    scaled."""
    c = _clip(clip)
    if not c or not c.frames:
        return None
    im = c.frames[i % len(c.frames)].convert("RGBA")
    w, h = im.size
    d = list(im.getdata())
    px = [[d[y * w + x][:3] if d[y * w + x][3] >= 128 else None for x in range(w)] for y in range(h)]
    ys = [y for y, r in enumerate(px) if any(r)]
    xs = [x for r in px for x, p in enumerate(r) if p]
    if not xs:
        return None
    if c.launch:
        out = FxPx(tuple(r) for r in px)
        out.launch = c.launch
        return out
    x0, x1, y0, y1 = min(xs), max(xs) + 1, min(ys), max(ys) + 1
    if x1 - x0 > FX_MAX:
        x0 += (x1 - x0 - FX_MAX) // 2
        x1 = x0 + FX_MAX
    if y1 - y0 > FX_MAX:
        y0 += (y1 - y0 - FX_MAX) // 2
        y1 = y0 + FX_MAX
    return FxPx(tuple(r[x0:x1]) for r in px[y0:y1])


def place(key: str, ph: int) -> int:
    """The frame's top row in a ph px tall window: feet FEET_UP px above the bottom when the body fits with that
    margin, feet on the bottom row when it just fits, else head-down (the head on the top row, the feet cut)."""
    _, y0, _, y1 = body_box(key)
    bh = y1 - y0 + 1
    if ph >= bh + FEET_UP:
        return ph - FEET_UP - (y1 + 1)
    return ph - (y1 + 1) if ph >= bh else -y0


def hand(row: str, direction: str, col: int) -> tuple[float, float] | None:
    """The casting hand in the 64 px frame, from the engine's weapon anchors (spritegen anchors.json, weapon.anchor):
    the sword hand; the bow hand on shoot; on spellcast (no weapon template) the shield arm's hand, mirrored facing
    down / up so it is the hand on the right, where every fx clip flies. None = no anchor for the pose (run)."""
    from . import fx
    if not fx._engine():
        return None
    import weapon  # noqa: PLC0415  (spritegen's, on the path once fx loaded the engine)
    grip = "bow" if row == "shoot" else "off" if row == "spellcast" else "hand"
    an = weapon.anchor(row, direction, col, grip)[0]
    if an is None:
        return None
    return (FRAME - an["x"] if grip == "off" and direction in ("down", "up") else an["x"]), an["y"]


def cast_grid(key: str, row: str, direction: str, col: int, fx: tuple | None, pw: int, ph: int) -> list[list]:
    """One HERO window frame, pw x ph px (rgb | None, ph even): the 64 px LPC frame centred, placed by `place`, 1x;
    the fx frame (fx_px) over it: a hand-cast fx's launch point on the casting hand (`hand`; at most pw - 1 - KEEP
    across, so some of it shows when the hand is past the edge), any other fx (or a pose without a hand anchor)
    centred at 3/4 of the body's width and 2/5 of its height; all cut to the window."""
    out = [[None] * pw for _ in range(ph)]
    x0, y0, x1, y1 = body_box(key)
    ox, oy = (pw - FRAME) // 2, place(key, ph)
    layers = [(frame_px(key, row, direction, col), ox, oy)]
    at = getattr(fx, "launch", None) if fx else None
    h = hand(row, direction, col) if at else None
    if h:
        ax, ay = min(ox + math.floor(h[0]), pw - 1 - KEEP), oy + math.floor(h[1])
        layers.append((fx, ax - at[0], ay - at[1]))
    elif fx:
        ax, ay = ox + x0 + (x1 - x0 + 1) * 3 // 4, oy + y0 + (y1 - y0 + 1) * 2 // 5
        layers.append((fx, ax - len(fx[0]) // 2, ay - len(fx) // 2))
    for px, lx, ly in layers:
        for j, r in enumerate(px):
            yy = ly + j
            if 0 <= yy < ph:
                for i, c in enumerate(r):
                    if c and 0 <= lx + i < pw:
                        out[yy][lx + i] = c
    return out


def cast_at(cast: dict, tick: int, locked: bool = False) -> tuple[str, str, int, int]:
    """The loop: frames x 2 ticks of the row (fx from LPC frame 2 at FX_MS per clip frame, while the clip lasts),
    then IDLE_TICKS standing. -> (row, direction, col, fx index or -1). Locked = standing + fx frame 0 (a 'not yet')."""
    d = cast["dir"]
    if locked:
        return "walk", d, 0, 0 if cast["fx"] else -1
    n = ROW_FRAMES.get(cast["row"], cast.get("frames", 1))
    t = tick % (n * TICKS_PER_FRAME + IDLE_TICKS)
    if t >= n * TICKS_PER_FRAME:
        return "walk", d, 0, -1
    col = t // TICKS_PER_FRAME
    if not cast["fx"] or col < 2:
        return cast["row"], d, col, -1
    k = (t - 2 * TICKS_PER_FRAME) * int(DRAW_S * 1000) // FX_MS
    return cast["row"], d, col, k if k < fx_frames(cast["fx"]) else -1


class CastView(Static):
    """The hero acting out a skill (skillview.cast), 1x half-blocks, 8 fps; redraws only when the frame changes."""

    def __init__(self, **kw):
        super().__init__("", **kw)
        self.key, self.cast, self.locked, self.tick, self._shown = None, None, False, 0, None

    def on_mount(self) -> None:
        self.set_interval(DRAW_S, self._step)

    def show(self, spec: dict | None, cast: dict | None, locked: bool = False) -> None:
        key = spec_key(spec) if spec else None
        if (key, cast, locked) != (self.key, self.cast, self.locked):
            self.key, self.cast, self.locked, self.tick = key, cast, locked, 0
        self.redraw()

    def _step(self) -> None:
        self.tick += 1
        self.redraw()

    def redraw(self) -> None:
        w, h = self.content_size.width, self.content_size.height
        if not self.key or not self.cast or w < 8 or h < 4:
            if self._shown is not None:
                self._shown = None
                self.update("")
            return
        row, d, col, fi = cast_at(self.cast, self.tick, self.locked)
        k = (self.key, row, d, col, fi, w, h, theme.s("$lb-panel"))
        if k == self._shown:
            return
        self._shown = k
        try:
            g = cast_grid(self.key, row, d, col, fx_px(self.cast["fx"], fi) if fi >= 0 else None, w, 2 * h)
        except Exception:   # noqa: BLE001 - a view never breaks on bad art
            self.update("")
            return
        self.update(Text("\n").join(assetui.half_lines(g, theme.s("$lb-panel"))))


# ---------------------------------------------------------------- HERO panel text
def bar_line(name: str, v: float, mx: float, cost: int, w: int, style: str) -> Text:
    """Label (8) + bar + ' v/max'; the cost's share of the bar (its last filled cells) drawn dim."""
    nums = f" {int(v)}/{int(mx)}"
    n = max(4, w - 8 - len(nums))
    full = max(0, min(n, round(n * v / mx))) if mx else 0
    dim = min(full, -(-cost * n // int(mx))) if mx and cost else 0
    t = Text(f"{name.capitalize()[:7]:<8}", style=theme.s("$lb-muted"), no_wrap=True)
    t.append("█" * (full - dim), style=theme.s(style))
    t.append("█" * dim, style=theme.s("$lb-accent-dim"))
    t.append("░" * (n - full), style=theme.s("$lb-frame"))
    t.append(nums, style=theme.s("$lb-text"))
    return t


def hero_text(info: dict, w: int, chips: list[str], on: str) -> Text:
    """Chips (the animations `a` steps) + POOLS + cast cost + USES + REALM + scale."""
    out = []
    t = Text(no_wrap=True)
    for c in chips:
        if len(t) + len(c) + 2 > w:      # chips that do not fit stay off (`a` still steps them)
            break
        t.append(f" {c} ", style=theme.s("bold $lb-text on $lb-panel-hi" if c == on else "$lb-muted"))
    out.append(t)
    if info["tracks"]:
        out.append(Text("POOLS", style=theme.s("bold $lb-muted")))
        for tr in info["tracks"]:
            out.append(bar_line(tr["name"], tr["value"], tr["max"], info["cost"] if tr["name"] == info["pool"] else 0,
                                w, POOL_ST.get(tr["role"], "$lb-text")))
    if info["pool"]:
        out.append(Text(f"cast: −{info['cost']} {info['pool'].capitalize()}", style=theme.s("$lb-accent")))
    if info["uses"]:
        left, n, per = info["uses"]
        t = Text("USES  ", style=theme.s("bold $lb-muted"))
        t.append("●" * min(left, 8) + "○" * max(0, min(n, 8) - min(left, 8)), style=theme.s("$lb-accent"))
        t.append(f" {left}/{n} per {per}", style=theme.s("$lb-text"))
        out.append(t)
    out.append(Text(f"REALM {info['realm']}", style=theme.s("$lb-text"), no_wrap=True, overflow="ellipsis"))
    if info["scale"]:
        out.append(Text(info["scale"], style=theme.s("$lb-muted"), no_wrap=True, overflow="ellipsis"))
    t = Text("\n").join(out)
    t.no_wrap, t.overflow = True, "crop"
    return t


# ---------------------------------------------------------------- fusion preview
def fusion_lines(m: dict, a: dict, b: dict | None, others: list[dict], realm: int) -> list[tuple[str, str]]:
    """[(style, line)]: a + b's reaction (skillatoms.react) and the fused kind (evomap.neighbours fuse edge) with its
    step, power and realm need; b None = every other owned skill's reaction with a (cancel / none in the frame
    colour, so the player learns why)."""
    from ..power import evomap, skillatoms as SA
    out = []
    if b is None:
        out.append(("$lb-muted", "f: pick a second owned skill"))
        for o in others:
            r = SA.react(a["atoms"], o["atoms"])
            ok = r["result"] in ("merge", "amplify")
            out.append(("$lb-good" if ok else "$lb-frame",
                        f"{'+' if ok else '×'} {o['name']}: {r['result']}" + (f" {r['step']:+d}" if r["step"] else "")))
        return out
    r = SA.react(a["atoms"], b["atoms"])
    out.append(("bold $lb-text", f"{a['name']} + {b['name']}"))
    ok = r["result"] in ("merge", "amplify")
    out.append(("$lb-good" if ok else "$lb-frame", f"react: {r['result']}" + (f" ({r['pair']}, step {r['step']:+d})"
                                                                              if r["pair"] else "")))
    if not ok:
        out.append(("$lb-frame", "no fusion: " + ("these cancel" if r["result"] == "cancel" else "nothing reacts")))
        return out
    n = next((x for x in evomap.neighbours(a["atoms"], a["rank"], a["realm"], m.get("genre", ""), m.get("seed", 0),
                                           [{"name": b["name"], "atoms": b["atoms"]}]) if x["edge"] == "fuse"), None)
    if n is None:
        out.append(("$lb-frame", "no fusion: nothing new (the atoms are already there)"))
        return out
    out += [("$lb-accent", n["kind_line"]), ("$lb-muted", f"step {n['step']} · power {n['power']}")]
    ready = n["realm"] <= realm
    out.append(("$lb-good" if ready else "$lb-bad", "realm ✓ · enter: ask the GM" if ready else
                f"needs realm {n['realm']} · unlock: {n['unlock']}"))
    return out


def fusion_ready(lines: list[tuple[str, str]]) -> bool:
    return bool(lines) and lines[-1][1].startswith("realm ✓")


# ---------------------------------------------------------------- GRIMOIRE map
def grim_keys(m: dict, oi: int) -> list[str]:
    """The ↑↓ order: the centre skill, its forms, then the witnessed skills."""
    o = m["owned"][oi] if m["owned"] else None
    return ([f"o{oi}"] + [f"o{oi}.{j}" for j in range(min(6, len(o["next"])))] if o else []) + \
        [f"w{k}" for k in range(len(m["witnessed"]))]


def grim_grid(m: dict, oi: int, key: str, W: int) -> tuple[Grid, list]:
    """The map of owned skill oi in W cols. -> (grid, hits [(x0, y0, x1, y1, key)]). Wide (W >= 70): forms 3 left +
    3 right of the centre; narrow: stacked under it as evomap.rows draws them."""
    from ..power import evomap
    T = evomap.T
    o = m["owned"][oi]
    forms = o["next"][:6]
    hits, rows_ = [], []
    wide = W >= 70
    H = (3 + 15 if wide else 3 + 5 + 2 * len(forms)) + 2 + 2 * len(m["witnessed"]) + 1
    g = Grid(W, H)
    x = 0
    for i, s in enumerate(m["owned"]):                      # the owned strip (←→)
        chip = f" ● {s['name']} · {s['rank_name']} "
        g.put(x, 0, chip, "bold $lb-panel on $lb-accent" if i == oi else "$lb-accent on $lb-panel-hi")
        hits.append((x, 0, x + len(chip), 1, f"o{i}"))
        x += len(chip) + 1
    for k, w_ in enumerate(m["witnessed"]):
        chip = f" ◇ {w_['name']} "
        g.put(x, 0, chip, "$lb-muted")
        hits.append((x, 0, x + len(chip), 1, f"w{k}"))
        x += len(chip) + 1
    path_on = key.startswith(f"o{oi}.")

    def box(bx, by, bw, lines, foc, owner=False):
        tl, tr, bl, br, hz, vt = BOX["double" if foc or owner else "ghost"]
        bst = ("bold $lb-accent" if foc or owner else "$lb-frame") + (" on $lb-panel-hi" if foc else "")
        g.put(bx, by, tl + hz * (bw - 2) + tr, bst)
        for j, (s, st) in enumerate(lines):
            g.put(bx, by + 1 + j, vt, bst)
            g.put(bx + 1, by + 1 + j, _fit(s, bw - 2).ljust(bw - 2), st + (" on $lb-panel-hi" if foc else ""))
            g.put(bx + bw - 1, by + 1 + j, vt, bst)
        g.put(bx, by + 1 + len(lines), bl + hz * (bw - 2) + br, bst)

    def form_lines(j, n, foc):
        return [(f" {'◉' if foc else '◌'} {n['kind_line']}", "bold $lb-text" if foc else "$lb-muted"),
                (f"   {n['edge']} · {n['unlock']}", "$lb-text" if foc else "$lb-frame")]

    kl = textwrap.wrap(o["kind_line"], 40) or [""]
    if wide:
        bw = min(30, max(20, (W - 6) // 3))
        cw = W - 2 * (bw + 3)
        cx, cy = bw + 3, 8
        order = sorted(range(len(forms)), key=lambda j: f"o{oi}.{j}" == key)   # the lit path drawn last (on top)
        for j in order:
            foc = f"o{oi}.{j}" == key
            left = j < 3
            by = 3 + (j % 3) * 5
            bx = 0 if left else W - bw
            vc = cx - 2 if left else cx + cw + 1
            hz, vt, st = ("━", "┃", "bold $lb-accent") if foc else ("╌", "╎", "$lb-frame")
            a, b = (bw, vc) if left else (vc + 1, bx)
            g.put(min(a, b), by + 1, hz * abs(b - a), st)
            for yy in range(min(by + 1, cy + 2), max(by + 1, cy + 2) + 1):
                g.put(vc, yy, vt, st)
            g.put(vc + (1 if left else -1), cy + 2, hz, st)
        for j, n in enumerate(forms):
            foc = f"o{oi}.{j}" == key
            bx, by = (0 if j < 3 else W - bw), 3 + (j % 3) * 5
            box(bx, by, bw, form_lines(j, n, foc), foc)
            hits.append((bx, by, bx + bw, by + 4, f"o{oi}.{j}"))
        box(cx, cy, cw, [(f"● {o['name']} · {o['rank_name']}", "bold $lb-accent"), (kl[0], "$lb-accent-dim"),
                         (" ".join(kl[1:]), "$lb-accent-dim")], key == f"o{oi}", owner=True)
        hits.append((cx, cy, cx + cw, cy + 5, f"o{oi}"))
        y = 3 + 15 + 1
    else:
        cw = min(W, 44)
        box(0, 2, cw, [(f"● {o['name']} · {o['rank_name']}", "bold $lb-accent"), (kl[0], "$lb-accent-dim"),
                       (" ".join(kl[1:]), "$lb-accent-dim")], key == f"o{oi}", owner=True)
        hits.append((0, 2, cw, 7, f"o{oi}"))
        y = 7
        fi = int(key.rpartition(".")[2]) if path_on else -1
        for j, n in enumerate(forms):                       # evomap.rows' own text, lit down to the focused form
            last, foc = j == len(forms) - 1, j == fi
            lit = j <= fi
            g.put(0, y, f"  {'└' if last else '├'}─", "bold $lb-accent" if lit else "$lb-frame")
            g.put(4, y, f"{'◉' if foc else '◌'} {n['kind_line']}",
                  ("bold $lb-text on $lb-panel-hi" if foc else "$lb-muted"))
            g.put(0, y + 1, f"  {' ' if last else '│'}    {n['edge']} · {n['unlock']}", "italic $lb-frame")
            if lit and not last and j < fi:
                g.put(2, y + 1, "│", "bold $lb-accent")
            hits.append((0, y, W, y + 2, f"o{oi}.{j}"))
            y += 2
        y += 1
    if m["witnessed"]:
        g.put(0, y, T["seen"], "bold $lb-accent")
        for k, w_ in enumerate(m["witnessed"]):
            foc = key == f"w{k}"
            g.put(0, y + 1 + 2 * k, f"◇ {w_['name']} ({w_['actor_name']}) · {w_['kind_line']}",
                  "bold $lb-text on $lb-panel-hi" if foc else "$lb-muted")
            g.put(0, y + 2 + 2 * k, f"    {w_['unlock']}", "italic $lb-frame")
            hits.append((0, y + 1 + 2 * k, W, y + 3 + 2 * k, f"w{k}"))
    return g, hits


def _evo():
    from ..power import evomap   # lazy: evomap pulls the save stack
    return evomap


# ---------------------------------------------------------------- the screen
class KCanvas(Widget):
    """The middle panel's canvas (tree or map); mouse: hover / click select, wheel scrolls (the container)."""

    def render(self) -> Text:
        return self.screen.canvas

    def _at(self, event):
        off = event.get_content_offset(self)
        if off is None:
            return None
        return next((k for x0, y0, x1, y1, k in self.screen.hits if x0 <= off.x < x1 and y0 <= off.y < y1), None)

    def on_mouse_move(self, event) -> None:
        if not self.screen.grim:
            self.screen.set_hover(self._at(event))

    def on_leave(self, _) -> None:
        self.screen.set_hover(None)

    def on_click(self, event) -> None:
        k = self._at(event)
        if k is None:
            return
        if self.screen.grim:
            self.screen.set_gkey(k)
        elif k == self.screen.focus and event.chain >= 2:
            self.screen.action_enter()
        else:
            self.screen.set_focus_node(k)


class KScroll(ScrollableContainer, can_focus=False):
    pass


class SkillScreen(Screen):
    DEFAULT_CSS = BANNER_CSS + """
    #kbody { height: 1fr; }
    #khero { height: 1fr; } #kcast { height: 26; } #kstats { height: 1fr; }
    #kmid { width: 1fr; height: 1fr; } #kscroll { height: 1fr; overflow: auto auto; }
    #kover { height: 9; } #kover_node { width: 1fr; } #kover_fuse { width: 1fr; }
    #kside { height: 1fr; } #knode { height: 1fr; } #kfuse { height: 1fr; }
    """
    BINDINGS = [Binding("escape", "back", show=False), Binding("k", "close", show=False),
                Binding("i", "switch", show=False), Binding("g", "grimoire", show=False),
                Binding("enter", "enter", show=False), Binding("f", "fuse", show=False), Binding("a", "anim", show=False),
                Binding("d", "detail", show=False), Binding("tab", "panel(1)", show=False, priority=True),
                Binding("shift+tab", "panel(-1)", show=False, priority=True),
                Binding("ctrl+o", "import_art", show=False)] + [
        Binding(k, f"step({dx},{dy})", show=False) for k, dx, dy in
        (("left", -1, 0), ("right", 1, 0), ("up", 0, -1), ("down", 0, 1))]

    def __init__(self, game_dir, hero: str = "", on_line=None, grim: bool = False):
        """on_line(text): queue an app line for the next turn (default: the app's equip queue)."""
        super().__init__()
        self.game_dir, self.hero, self.on_line = P(game_dir), hero, on_line
        self.hover = self.src = None
        self.grim, self.panel, self.over, self.anim = False, 0, False, 0
        self.canvas, self.hits = Text(""), []
        self.load()
        self.focus = next((i for i, c in enumerate(self.chs) if c["state"] == "affordable"), 0 if self.chs else None)
        self.oi, self.gkey = 0, "o0"
        self._start_grim = grim

    # ------------------------------------------------------------ data (re-read on open; a view never breaks)
    def load(self) -> None:
        from ..power import ascend, evomap, power, skillatoms as SA
        from ..core.engine_native import state_map
        from . import hud
        root = self.game_dir
        self.sheet = charsheet.parse(root)
        try:
            self.m = evomap.map(root)
        except Exception:   # noqa: BLE001
            self.m = {"genre": "", "ceiling": "", "seed": 0, "owned": [], "witnessed": []}
        self.chs = chains(self.sheet, self.m["owned"])
        self.lays = {nw: layout(self.chs, chain_edges(self.sheet, self.chs), nw) for nw in NODE_W}
        try:
            self.prof = power.profile_of(root)
            st = state_map(root) if (root / "STATE.md").is_file() else {}
            camp = state_map(root, "CAMPAIGN.md") if (root / "CAMPAIGN.md").is_file() else {}
            self.tracks = [{"name": t.name, "value": t.value, "max": t.max, "role": power.pool_role(t.name, self.prof)}
                           for t in hud.parse_tracks(st.get("tracks", ""), camp.get("tracks", ""))
                           if t.value is not None and t.max]
            self.realm = ascend.realm(root)
            self.realm_name = ascend.realm_name(self.prof, self.realm)
        except Exception:   # noqa: BLE001
            self.prof, self.tracks, self.realm, self.realm_name = {}, [], 0, ""
        names = [t["name"] for t in self.tracks]
        self.pools = []
        for c in self.chs:
            try:
                pf = power.pool_for_atoms(SA.roles(c["atoms"]), self.prof, SA.power(c["atoms"]), names, c["atoms"])
                w = pf["word"] if pf["word"] in names else ""
                self.pools.append((w.capitalize(), power.pool_role(w, self.prof) if w else ""))
            except Exception:   # noqa: BLE001
                self.pools.append(("", ""))
        try:
            from . import stage
            self.spec = stage.look_spec(root)
        except Exception:   # noqa: BLE001 - no LPC / a bad save: the panel shows the text only
            self.spec = None

    def info(self, o: dict | None) -> dict:
        """HERO panel numbers for an owned skill o (evomap entry; None = not owned): pools, its cost + pool, uses,
        realm, scale."""
        from ..power import practice, skillatoms as SA, skillfx
        out = {"tracks": self.tracks, "cost": 0, "pool": "", "uses": None,
               "realm": self.realm_name + (f" · realm {self.realm}" if self.realm else ""), "scale": ""}
        try:
            sc = SA.scale_for(self.m.get("genre", ""), self.realm)
            out["scale"] = f"scale ×{sc['factor']}" + (f" · {sc['unit']}" if sc["unit"] else "")
            if o:
                p = skillfx._pay(self.game_dir, practice.hero_id(self.game_dir), o["skill"], o["rank"])
                if p["word"] in [t["name"] for t in self.tracks]:
                    out["pool"], out["cost"] = p["word"], p["bar"] or p["cost"]
                row = skillfx._find(self.game_dir, o["name"])[3]
                if row:
                    u = skillfx.usable(self.game_dir, o["name"])
                    out["uses"] = (u["left"], row["uses"]["n"], row["uses"]["per"])
        except Exception:   # noqa: BLE001
            pass
        return out

    # ------------------------------------------------------------ layout
    def compose(self) -> ComposeResult:
        yield Static(id="kbanner", classes="vbanner")
        with Horizontal(id="kbody"):
            with Vertical(id="khero", classes="window"):
                yield CastView(id="kcast")
                yield Static(id="kstats")
            with Vertical(id="kmid"):
                with KScroll(id="kscroll", classes="window"):
                    yield KCanvas(id="kcanvas")
                with Horizontal(id="kover"):
                    yield Static(id="kover_node", classes="window")
                    yield Static(id="kover_fuse", classes="window")
            with Vertical(id="kside"):
                yield Static(id="knode", classes="window")
                yield Static(id="kfuse", classes="window")
        with Horizontal(classes="vkeys"):
            yield Static(id="kkeys")
            yield assetui.PinButton(id="kpin")

    def on_mount(self) -> None:
        if self._start_grim:
            self.action_grimoire()
        self.refresh_all()
        self.call_after_refresh(self._show_focus)

    def on_resize(self, _=None) -> None:
        self.refresh_all()

    def mode(self) -> str:
        W = self.size.width or 160
        return "wide" if W >= 120 else "mid" if W >= 100 else "narrow"

    def chain(self) -> dict | None:
        i = self.hover if self.hover is not None else self.focus
        return self.chs[i] if i is not None and self.chs else None

    def refresh_all(self) -> None:
        mode, W = self.mode(), self.size.width or 160
        hero, mid, side, over = (self.query_one(f"#{i}") for i in ("khero", "kmid", "kside", "kover"))
        if mode == "narrow":
            for i, p in enumerate((mid, hero, side)):
                p.display, p.styles.width = i == self.panel, "1fr"
            over.display = False
        else:
            hero.display = mid.display = True
            hero.styles.width = HERO_W[mode == "mid"]
            side.display, side.styles.width = mode == "wide", SIDE_W
            over.display = mode == "mid" and self.over
        nw = NODE_W[mode == "narrow"]
        c = self.chain()
        # banner + keys
        title = "GRIMOIRE" if self.grim else "SKILL TREE"
        line = who(self.game_dir, self.hero) + (f" · {self.realm_name}" if self.realm else "")
        self.query_one("#kbanner", Static).update(_banner(title, line, self.sheet["dp"], W))
        keys = list(GRIM_KEYS if self.grim else TREE_KEYS)
        if mode == "mid" and not self.grim:
            keys.insert(-2, ("d", "detail"))
        if mode == "narrow":
            keys.insert(-1, ("tab", "/".join(p for p in PANELS if p != PANELS[self.panel]).lower()))
        self.query_one("#kkeys", Static).update(_keys(tuple(keys)))
        # middle canvas
        sc, cv = self.query_one("#kscroll"), self.query_one(KCanvas)
        if self.grim:
            sc.border_title, sc.border_subtitle = "GRIMOIRE · evolution map", GRIM_LEGEND
            self.draw_grim(mode, max(20, (sc.content_size.width or W - 80)))
        else:
            sc.border_title = "SKILL TREE"
            sc.border_subtitle = LEGEND + (" · derived from your sheet" if self.sheet["tree_derived"] else "")
            lay = self.lays[nw]
            g = tree_grid(self.chs, lay, self.focus, self.src, self.pools)
            self.canvas = g.text()
            self.hits = [(bx, by, bx + nw, by + NH, i) for i, (bx, by, _) in enumerate(lay["boxes"])]
            cv.styles.width, cv.styles.height = lay["w"], lay["h"]
        cv.refresh()
        # HERO
        cast, owner, locked = self.cast_of(c)
        hw = (W if mode == "narrow" else HERO_W[mode == "mid"]) - 4      # border + the window's padding
        chips = [cast["row"]] + [r for r in ANIM_ROWS if r != cast["row"]] if cast else []
        on = chips[self.anim % len(chips)] if chips else ""
        info = self.info(owner)
        stats = hero_text(info, hw, chips, on)
        inner = (self.size.height or 48) - 4
        cview = self.query_one(CastView)
        cview.styles.height = max(6, min(CAST_ROWS_MAX, inner - len(stats.plain.split("\n")) - 1))
        hero.border_title = (owner["name"].upper() if owner else "HERO") + (f" · {on}" if on else "")
        if cast and on != cast["row"]:
            cast = {**cast, "row": on, "dir": skillview.D["rules"][[r["row"] for r in skillview.D["rules"]].index(on)]["dir"]
                    if on in [r["row"] for r in skillview.D["rules"]] else "right"}
        cview.show(self.spec, cast, locked)
        self.query_one("#kstats", Static).update(stats)
        # NODE + FUSION
        node_t, fuse_t = self.node_text(c, SIDE_W - 2 if mode != "narrow" else W - 2), self.fuse_text()
        for nid, fid in (("#knode", "#kfuse"), ("#kover_node", "#kover_fuse")):
            self.query_one(nid).border_title = "GRIMOIRE NODE" if self.grim else "NODE"
            self.query_one(fid).border_title = "FUSION PREVIEW"
            self.query_one(fid).border_subtitle = "enter: ask the GM" if self.src is not None else "f fuse"
            self.query_one(nid, Static).update(node_t)
            self.query_one(fid, Static).update(fuse_t)
        if mode == "narrow":
            side.query_one("#kfuse").display = not self.grim

    def cast_of(self, c: dict | None) -> tuple[dict | None, dict | None, bool]:
        """(skillview.cast, the owned evomap entry, locked) of the focused chain, or of the Grimoire's centre skill."""
        if self.grim:
            o = self.m["owned"][self.oi] if self.m["owned"] else None
            return (skillview.cast(o["atoms"]) if o else None), o, False
        if c is None:
            return None, None, False
        return skillview.cast(c["atoms"]), c["owned"], c["state"] == "locked"

    def node_text(self, c: dict | None, w: int) -> Text:
        if self.grim:
            return grimoire_detail(self.m, self.gkey, w) if self.m["owned"] or self.gkey.startswith("w") else Text("")
        if c is None:
            return node_detail(self.sheet, None, w)
        tree = self.sheet["tree"]
        n = tree[c["cur"]]
        t = Text()
        a = assetui.skill_art(self.game_dir, n)          # player-assets.md: the node's imported art
        if a:
            from .views import asset_cells
            t = Text("\n").join(assetui.half_lines(asset_cells(a, 16, 8), theme.s("$lb-panel"))) + Text("\n")
        t.append(pips(c["rank"]) + f" {c['rank_name']}\n" if c["state"] == "owned" else "",
                 style=theme.s("$lb-accent"))
        t += node_detail(self.sheet, n, w) + fx_detail(self.game_dir, n)
        if c["nxt"] is not None and c["state"] == "owned":
            nx = tree[c["nxt"]]
            st = node_state(self.sheet, nx)
            t.append(f"\n{'◈' if st == 'affordable' else '○' if st == 'available' else '×'} next: {nx['name']} · "
                     f"{nx['cost_dp']} DP", style=theme.s("bold $lb-good" if st == "affordable" else "$lb-muted"))
        o = c["owned"]
        if o and o["next"]:
            e = min(o["next"], key=lambda x: x["distance"])
            t.append(f"\nevolves: {e['edge']} → {e['unlock']}", style=theme.s("$lb-accent"))
        return t

    def fuse_text(self) -> Text:
        if self.grim:
            return Text("")
        a = self.chs[self.src] if self.src is not None else self.chain()
        if a is None or a["owned"] is None:
            return Text("Fusion needs an owned skill.", style=theme.s("italic $lb-muted"))
        b = None
        if self.src is not None and self.focus is not None and self.focus != self.src:
            b = self.chs[self.focus]["owned"]
            if b is None:
                return Text(f"{a['name']} + …\npick a second OWNED skill", style=theme.s("$lb-muted"))
        others = [c["owned"] for c in self.chs if c["owned"] and c is not a]
        t = Text()
        for st, s in fusion_lines(self.m, a["owned"], b, others, self.realm):
            t.append(s + "\n", style=theme.s(st))
        return t

    # ------------------------------------------------------------ Grimoire
    def draw_grim(self, mode: str, w: int) -> None:
        from ..power import evomap
        cv = self.query_one(KCanvas)
        if mode == "narrow" or not self.m["owned"]:       # 80 cols / no owned skills: today's text rows
            rows = evomap.rows(self.m)
            fi = next((i for i, r in enumerate(rows) if r["k"] == self.gkey), 0)
            self.canvas = grimoire_text(rows, fi)
            self.hits = [(0, i, 200, i + 1, r["k"]) for i, r in enumerate(rows) if r["k"]]
            cv.styles.width, cv.styles.height = max([len(r["t"]) for r in rows] + [1]) + 1, len(rows)
            return
        g, self.hits = grim_grid(self.m, self.oi, self.gkey, w)
        self.canvas = g.text()
        cv.styles.width, cv.styles.height = g.w, g.h

    def set_gkey(self, k: str) -> None:
        if k.startswith("o"):
            self.oi = int(k[1:].partition(".")[0])
        self.gkey = k
        self.refresh_all()
        self._show_focus()

    # ------------------------------------------------------------ actions
    def set_hover(self, i) -> None:
        if i != self.hover:
            self.hover = i
            self.refresh_all()

    def set_focus_node(self, i: int) -> None:
        self.focus, self.hover = i, None
        self.refresh_all()
        self._show_focus()

    def _show_focus(self) -> None:
        sc = self.query_one(KScroll)
        if self.grim:
            h = next(((x0, y0, x1 - x0, y1 - y0) for x0, y0, x1, y1, k in self.hits if k == self.gkey), None)
            if h:
                sc.scroll_to_region(Region(*h), animate=False)
        elif self.focus is not None:
            nw = NODE_W[self.mode() == "narrow"]
            bx, by, _ = self.lays[nw]["boxes"][self.focus]
            sc.scroll_to_region(Region(bx, by, nw, NH), animate=False)

    def action_step(self, dx: int, dy: int) -> None:
        if self.grim:
            if dx and self.m["owned"]:
                self.set_gkey(f"o{(self.oi + dx) % len(self.m['owned'])}")
            elif dy:
                ks = grim_keys(self.m, self.oi) if self.m["owned"] else \
                    [r["k"] for r in _evo().rows(self.m) if r["k"]]
                if ks:
                    i = ks.index(self.gkey) if self.gkey in ks else -1
                    self.set_gkey(ks[max(0, min(len(ks) - 1, i + dy))])
            return
        if self.focus is None:
            return
        boxes = self.lays[NODE_W[self.mode() == "narrow"]]["boxes"]
        fx_, fy, _ = boxes[self.focus]
        best, score = None, None
        for i, (x, y, _) in enumerate(boxes):
            ax, ay = x - fx_, y - fy
            along = ax * dx + ay * dy
            if i == self.focus or along <= 0:
                continue
            s = along + 2 * abs(ax * dy + ay * dx)     # prefer straight ahead
            if score is None or s < score:
                best, score = i, s
        if best is not None:
            self.set_focus_node(best)

    def queue(self, line: str) -> None:
        cb = self.on_line or getattr(self.app, "_equip_changed", None)
        if cb:
            cb(line)
        self.app.notify(line, timeout=5)

    def action_enter(self) -> None:
        """Fusion picked: a ready fusion -> an app line asking the GM to stage it. Else buy the focused chain's next
        node when the DP cover it (an app line too: the GM spends DP, code never does)."""
        if self.grim or self.focus is None:
            return
        if self.src is not None:
            a, b = self.chs[self.src]["owned"], self.chs[self.focus]["owned"]
            if a and b and a is not b:
                ls = fusion_lines(self.m, a, b, [], self.realm)
                if fusion_ready(ls):
                    self.queue(f"(The player asks to fuse {a['name']} with {b['name']}: {ls[1][1]}; {ls[2][1]}. "
                               "The GM names the new skill and stages it.)")
                    self.src = None
                    self.refresh_all()
            return
        c = self.chs[self.focus]
        i = c["nxt"] if c["state"] == "owned" else c["cur"]
        if i is None:
            return
        n = self.sheet["tree"][i]
        if node_state(self.sheet, n) == "affordable":
            self.queue(f"(The player spends {n['cost_dp']} DP on {n['name']} from the skill tree.)")
        else:
            self.app.notify(f"{n['name']}: not buyable now ({n['cost_dp']} DP, you have {self.sheet['dp']}).", timeout=4)

    def action_fuse(self) -> None:
        if self.grim or self.focus is None:
            return
        self.src = None if self.src is not None or self.chs[self.focus]["owned"] is None else self.focus
        self.refresh_all()

    def action_anim(self) -> None:
        self.anim += 1
        self.refresh_all()

    def action_detail(self) -> None:
        self.over = not self.over
        self.refresh_all()

    def action_panel(self, d: int) -> None:
        if self.mode() == "narrow":
            self.panel = (self.panel + d) % len(PANELS)
            self.refresh_all()

    def action_grimoire(self) -> None:
        self.grim, self.hover, self.src, self.anim = not self.grim, None, None, 0
        if self.grim:
            self.gkey = f"o{self.oi}" if self.m["owned"] else next(
                (r["k"] for r in _evo().rows(self.m) if r["k"]), "")
        self.refresh_all()
        self.call_after_refresh(self._show_focus)

    def action_import_art(self) -> None:
        """📌: import art for the focused node."""
        c = self.chs[self.focus] if self.focus is not None and self.chs else None
        n = self.sheet["tree"][c["cur"]] if c else None
        self.app.push_screen(assetui.ImportDialog(self.game_dir, "skill", n["node"] if n else ""),
                             lambda r: r and self.refresh_all())

    def action_back(self) -> None:
        if self.src is not None:          # esc leaves the fusion pick first
            self.src = None
            self.refresh_all()
            return
        self.dismiss(None)

    def action_close(self) -> None:
        self.dismiss(None)

    def action_switch(self) -> None:
        self.dismiss("inventory")


# ---------------------------------------------------------------- fixture + self-check
FIXTURE = {
    "CAMPAIGN.md": "# CAMPAIGN\n| field | value |\n|---|---|\n| genre | xianxia cultivation |\n| genre_lens | xianxia |\n"
                   "| rng_seed | skilltree-1 |\n",
    "STATE.md": "# STATE\n| field | value |\n|---|---|\n| character_id | qin-shou |\n| last_turn | T0019 |\n| dp | 28 |\n"
                "| tracks | health=15/18, qi=14/14, stamina=6/6 |\n",
    "CHARACTER.md": "# CHARACTER\n| field | value |\n|---|---|\n| name | Qin Shou |\n| look | a lean young swordsman "
                    "in a grey road robe, black topknot |\n\n## Skills (0-5)\n| skill | rating | desc |\n|---|---|---|\n"
                    "| Cloudstep Sword | 5 | a wind-borne cut |\n| Qi Sense | 2 | feels qi |\n| Lore | 1 | old texts |\n"
                    "| Survival | 1 | lives off the land |\n\n## Skill tree\n"
                    "| node | name | branch | kind | tier | requires | cost_dp | status | desc | since |\n"
                    "|---|---|---|---|---|---|---|---|---|---|\n"
                    "| sk:iron-jian | Iron Jian Basics | Sword | skill | 1 | - | 4 | owned | the straight sword | T0001 |\n"
                    "| sk:drifting-cloud-step | Drifting Cloud Step | Sword | skill | 2 | sk:iron-jian | 8 | owned | light feet | T0004 |\n"
                    "| sk:cloudstep-sword | Cloudstep Sword | Sword | skill | 3 | sk:drifting-cloud-step | 10 | owned | a wind-borne cut that lands before the step | T0008 |\n"
                    "| sk:cloudstep-sword@5 | Cloudstep Sword Master | Sword | skill | 5 | sk:cloudstep-sword | 30 | owned | mastered | T0017 |\n"
                    "| sk:severing-wind | Severing Wind | Sword | technique | 4 | sk:cloudstep-sword | 20 | available | a cut carried by the wind | |\n"
                    "| ab:qi-sense | Qi Sense | Cultivation | ability | 1 | - | 5 | owned | feels qi in the air | T0002 |\n"
                    "| ab:qi-condensation | Qi Condensation | Cultivation | realm | 2 | ab:qi-sense | 12 | owned | the first realm | T0018 |\n"
                    "| ab:meridian-sight | Meridian Sight | Cultivation | ability | 3 | ab:qi-condensation | 40 | available | sees the meridians | |\n"
                    "| sk:lore | Lore | Scholar | skill | 1 | - | 3 | owned | old texts | T0000 |\n"
                    "| sp:sutra-reading | Sutra Reading | Scholar | specialization | 2 | sk:lore>=3 | 15 | locked | reads sect sutras | |\n"
                    "| sk:survival | Survival | Survival | skill | 1 | - | 3 | owned | lives off the land | T0000 |\n"
                    "| sk:herb-lore | Herb Lore | Survival | skill | 2 | sk:survival | 10 | available | knows the herbs | |\n",
    "PRACTICE.md": "# PRACTICE\n\n| actor | skill | name | sessions | minutes | turn |\n|---|---|---|---|---|---|\n"
                   "| qin-shou | cloudstep-sword | Cloudstep Sword | 40 | 2400 | 17 |\n"
                   "| qin-shou | qi-sense | Qi Sense | 9 | 300 | 12 |\n| qin-shou | lore | Lore | 1 | 30 | 3 |\n"
                   "| qin-shou | survival | Survival | 2 | 60 | 5 |\n",
    "SKILLFX.md": "# SKILLFX\n\n## Skills\n| actor | skill | name | effect | flaws | uses | rank | used | turn |\n"
                  "|---|---|---|---|---|---|---|---|---|\n"
                  "| qin-shou | cloudstep-sword | Cloudstep Sword | a wind-borne cut that lands before the step | loud | 3/day | 5 | day1:1 | T0017 |\n"
                  "| qin-shou | qi-sense | Qi Sense | feels qi in the air | | 5/day | 2 | | T0012 |\n\n"
                  "## Kinds\n| actor | skill | atoms | kind | line | floor | turn |\n|---|---|---|---|---|---|---|\n"
                  "| qin-shou | cloudstep-sword | verb:harm+element:storm+element:wind+form:blade+mod:swift | x | x | | T0017 |\n"
                  "| qin-shou | qi-sense | verb:sense+element:spirit+delivery:passive+target:area | x | x | | T0012 |\n"
                  "| qin-shou | survival | verb:endure+element:plant+target:self | x | x | | T0005 |\n"
                  "| npc:elder-mo | frost-palm | verb:harm+element:frost+delivery:touch+target:foe | x | x | | T0010 |\n",
    "ASCEND.md": "# ASCEND\n\n| hero | from | to | result | turn |\n|---|---|---|---|---|\n| qin-shou | 0 | 1 | success | T0018 |\n",
}


def fixture(d) -> P:
    """The mockups' hero (Qin Shou, xianxia, DP 28) in a temp save under d. Used by check() and the renders."""
    from ..core import store
    save = store.Save.open(P(d) / "skills")
    for name, text in FIXTURE.items():
        (save.root / name).write_text(text, encoding="utf-8")
    return save.root


def check() -> None:
    import asyncio
    from ..core import store
    assert wrap2("Qi Condensation", 14) == ["Qi", "Condensation"] and wrap2("Lore", 14) == ["Lore", ""]
    assert wrap2("A Very Long Skill Name Indeed", 10)[1].endswith("…")
    assert pips(3) == "◆◆◆◇◇" and pips(9) == "◆◆◆◆◆"
    c = {"row": "slash", "dir": "right", "frames": 6, "fx": ""}
    assert [cast_at(c, t)[2] for t in (0, 1, 2, 11)] == [0, 0, 1, 5] and cast_at(c, 12)[0] == "walk"
    assert cast_at(c, 12 + IDLE_TICKS) == ("slash", "right", 0, -1) and cast_at(c, 3, True) == ("walk", "right", 0, -1)
    with store.tempdir() as d:
        root = fixture(d)
        sheet = charsheet.parse(root)
        from ..power import evomap
        m = evomap.map(root)
        chs = chains(sheet, m["owned"])
        cs = {x["name"]: x for x in chs}
        assert len(chs) == 11 and "Cloudstep Sword Master" not in cs, [x["name"] for x in chs]
        cw = cs["Cloudstep Sword"]
        assert cw["state"] == "owned" and cw["rank"] == 5 and cw["owned"] and len(cw["idx"]) == 2, cw
        assert cs["Severing Wind"]["state"] == "affordable" and cs["Sutra Reading"]["state"] == "locked"
        ed = chain_edges(sheet, chs)
        names = [(chs[p]["name"], chs[q]["name"]) for p, q, _ in ed]
        assert ("Cloudstep Sword", "Severing Wind") in names and ("Qi Sense", "Qi Condensation") in names, names
        lay = layout(chs, ed, 19)
        assert [b for b, _, _ in lay["lanes"]] == ["Sword", "Cultivation", "Scholar", "Survival"]
        boxes = lay["boxes"]
        assert len({(x, y) for x, y, _ in boxes}) == len(boxes), "no two boxes on one spot"
        assert all(x2 >= x1 + 19 or y2 != y1 for (x1, y1, _), (x2, y2, _) in zip(boxes, boxes[1:]) if x2 > x1)
        g = tree_grid(chs, lay, 0).text().plain
        assert "Cloudstep" in g and "Drifting" in g and "◆◆◆◆◆" in g and "20 DP" in g, g
        assert box_at(lay, boxes[3][0] + 1, boxes[3][1] + 1) == 3
        ls = fusion_lines(m, cw["owned"], cs["Survival"]["owned"], [], 1)
        assert ls[0][1] == "Cloudstep Sword + Survival" and ls[1][1].startswith("react: "), ls
        assert fusion_lines(m, cw["owned"], None, [cs["Qi Sense"]["owned"]], 1)[1][1].startswith(("+ Qi", "× Qi"))
        gg, hits = grim_grid(m, 0, "o0.0", 82)
        assert {k for *_, k in hits} >= {"o0", "o0.0"} and "◉" in gg.text().plain
        gn, _ = grim_grid(m, 0, "o0.1", 56)
        assert "├─" in gn.text().plain
        from . import stage
        sp = stage.look_spec(root)
        if sp and lpc.available():
            k = spec_key(sp)
            for row in ("slash", "spellcast", "thrust"):
                gr = cast_grid(k, row, "right", 3, fx_px("moves/sword-combo", 5), 42, 52)
                assert len(gr) == 52 and len(gr[0]) == 42
            cl = fx_px("chain-lightning", 5)                  # a hand-cast fx: its launch point on the hand
            hx, hy = hand("slash", "right", 3)
            ax, ay = min((42 - FRAME) // 2 + math.floor(hx), 42 - 1 - KEEP), place(k, 52) + math.floor(hy)
            gr = cast_grid(k, "slash", "right", 3, cl, 42, 52)
            assert cl.launch and gr[ay][ax] == cl[cl.launch[1]][cl.launch[0]] is not None
            assert all(hand("spellcast", "down", c)[0] > FRAME / 2 for c in range(7)), "the hand on the right"
            short = cast_grid(k, "walk", "down", 0, None, 38, 38)
            assert any(short[0]) and place(k, 38) == -body_box(k)[1], "head-down: the head on the top row"
            x0, y0, x1, y1 = body_box(k)
            ph = (y1 - y0 + 1 + FEET_UP + 1) // 2 * 2
            full = cast_grid(k, "walk", "down", 0, None, 42, ph)
            assert any(full[ph - FEET_UP - 1]) and not any(full[ph - FEET_UP]), "feet 2 px above the bottom"

        async def run():
            from textual.app import App

            class A(App):
                CSS = theme.CSS

                def get_css_variables(self):
                    return {**super().get_css_variables(), **theme.variables(None)}

                def on_mount(self):
                    self.push_screen(SkillScreen(root, "Qin Shou", on_line=lines.append))
            lines: list[str] = []
            for size in ((160, 48), (100, 30), (80, 24)):
                app = A()
                async with app.run_test(size=size) as p:
                    await p.pause(0.2)
                    for k in ("right", "f", "down", "g", "down", "g", "tab"):
                        await p.press(k)
                    await p.pause(0.1)
            return lines
        asyncio.run(run())
    print("skilltree ok")


if __name__ == "__main__":
    from rpgtui.ui import skilltree as _s   # one module instance (store.VPath identity)
    _s.check()
