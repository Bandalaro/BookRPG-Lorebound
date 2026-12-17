"""The title as one pixel picture: the world's LPC place, its LPC hero breathing on the stand point, the logo plaque
(the TUI's title.py layers, drawn whole at 1x), and the menu + world switch drawn INTO the scene in the shared
gui/ui/font5x7.json. The GUI zooms it by an integer, nearest only, and extends it to cover the whole pane (the TUI
title's camera: a view larger than the art is centred, its edges repeated), so a full screen has no dark bars.
Alive as the TUI title: the world's own background runs its ambient loop (palette colour cycling, DT_MS per title
tick; a shipped LPC place is a still picture) and 12 dust motes drift up with a sine sway.
Twin: gui/rust/src/title.rs (same pixels for the same world, tick, selection and pane size; same hit boxes)."""
import json
import math

from rpgtui.art import lpc, lpc_words
from rpgtui.ui import pixfont, theme, title
from rpgtui.ui.pixfont import hx, lerp
from rpgtui.ui.scene_view import load_scene, world_name

from rpgtui.ui.hud import fnv1a32

from . import ui_bytes

FONT = {k: v.split("/") for k, v in json.loads(ui_bytes("font5x7.json")).items() if k != "_"}
MENU = [("new", "NEW GAME"), ("load", "LOAD GAME"), ("settings", "SETTINGS"), ("quit", "QUIT")]
CREAM, SHADOW, PLAQUE = (0xf3, 0xe9, 0xd2), (0x12, 0x0b, 0x10), (0x14, 0x0e, 0x1c)
MOTE = (0xff, 0xf4, 0xd6)      # rpgtui title.MOTE
DT_MS = 62                     # rpgtui scene_view.DT_MS: one title tick of the background's ambient loop


def worlds() -> list[str]:
    """The title worlds in carousel order (= rpgtui title.WORLDS = the lpc_heroes.json keys, sorted)."""
    return sorted(lpc_words.heroes())


def hint(world: str) -> str:
    """The world's one-line character (the New Game hint)."""
    return load_scene(world).character


def layout(w: int, h: int, world: str) -> list[tuple[str, int, int, int, int]]:
    """Hit boxes in art px: (action, x0, y0, x1, y1). Menu items left of the hero (vertically centred), the world
    switch "< NAME >" bottom right; actions: new / load / settings / quit / prev / next."""
    s = 2 if h >= 150 else 1
    step, n = 12 * s, len(MENU)
    y0 = (h - (n * 7 * s + (n - 1) * 5 * s)) // 2 + 4 * s
    x0 = 11 * s
    out = [(k, x0 - 8 * s, y0 + i * step - 2 * s, x0 + len(label) * 6 * s + s, y0 + i * step + 9 * s)
           for i, (k, label) in enumerate(MENU)]
    name = f"< {world_name(world).upper()} >"
    tx, ty = w - len(name) * 6 - 6, h - 13
    out.append(("prev", tx - 2, ty - 2, tx + 6, ty + 9))
    out.append(("next", tx + (len(name) - 1) * 6 - 1, ty - 2, tx + len(name) * 6 + 1, ty + 9))
    return out


def text(img: list, x: int, y: int, s: str, col, scale: int = 1) -> None:
    """s in the 5x7 font at (x, y), scale x scale px per font px, with a 1-font-px drop shadow."""
    lit = set()
    for i, ch in enumerate(s):
        for r, row in enumerate(FONT.get(ch, FONT[" "])):
            for c, bit in enumerate(row):
                if bit == "1":
                    for dy in range(scale):
                        for dx in range(scale):
                            lit.add((x + (i * 6 + c) * scale + dx, y + r * scale + dy))
    for px, py in sorted(lit):
        sx, sy = px + scale, py + scale
        if (sx, sy) not in lit and 0 <= sy < len(img) and 0 <= sx < len(img[0]):
            img[sy][sx] = SHADOW
    for px, py in sorted(lit):
        if 0 <= py < len(img) and 0 <= px < len(img[0]):
            img[py][px] = col


def shade(img: list, x0: int, y0: int, x1: int, y1: int, to, t: float) -> None:
    for y in range(max(0, y0), min(len(img), y1)):
        for x in range(max(0, x0), min(len(img[0]), x1)):
            img[y][x] = lerp(img[y][x], to, t)


def bg_frame(frames: list, ms: int) -> int:
    """The frame of an ambient loop [(ms, grid), ...] showing `ms` into it (Background.tick from 0, as a pure function)."""
    ms %= max(1, sum(f[0] for f in frames))
    for i, f in enumerate(frames):
        if ms < f[0]:
            return i
        ms -= f[0]
    return 0


def zoom(img_w: int, img_h: int, pw: int, ph: int) -> int:
    """The integer zoom of the title art in a pw x ph pane (1..6): the largest that shows the whole art."""
    return max(1, min(pw // img_w, ph // img_h, 6)) if img_w and img_h else 1


def scene(world: str, t: int, sel: int = 0, pw: int = 0, ph: int = 0) -> tuple[list[list], int]:
    """(H x W rows of (r,g,b), zoom): the place + hero (title.scene_px; a world background on its ambient frame for tick
    t), extended by the camera to cover a pw x ph pane at the zoom, the motes, the logo, the menu (item `sel` lit) and
    the world switch. No pane size: the art alone at zoom 1."""
    if not lpc.available():
        return [], 1
    sc, bg = load_scene(world), title.world_bg(world)      # the shipped LPC place, else the world's own background
    if hasattr(bg, "i"):                                    # a world background: its ambient loop (colour cycling)
        bg.i = bg_frame(bg.frames, t * DT_MS)
    cx, floor = title.stand(bg, sc)
    img = title.scene_px(bg, sc.anim("settings").frames[0], title.hero_frame(world, "settings", t), cx, floor)
    z = 1
    if pw and ph:
        z = zoom(len(img[0]), len(img), pw, ph)
        cw, ch = -(-pw // z), -(-ph // z)
        img = title.camera(img, cw, ch, cx, floor, title.view_foot(ch))
    w, h = len(img[0]), len(img)
    for i in range(12):   # dust motes (rpgtui TitleScene._pixels): drift up 0.1 px/tick with a sine sway, 50% over
        s = fnv1a32(f"mote{i}".encode())
        y = int(((s >> 16) % h - t * 0.1) % h)
        x = (s % w + round(1.5 * math.sin(t * 0.05 + i))) % w
        img[y][x] = lerp(img[y][x], MOTE, .5)
    acc = hx(theme.accent_for(world))
    s = title.logo_scale(w, h)
    if s:
        pixfont.draw_logo(img, (w - pixfont.logo_size(s)[0]) // 2, 2, s, acc, t)
    boxes = layout(w, h, world)
    ms = 2 if h >= 150 else 1
    for i, ((k, x0, y0, x1, y1), (_, label)) in enumerate(zip(boxes, MENU)):
        on = i == sel
        shade(img, x0, y0, x1, y1, PLAQUE, .7 if on else .5)
        if on:   # the lit item: an accent glow on its backing + the pixel cursor
            shade(img, x0, y0, x1, y1, acc, .15)
            text(img, x0 + 2 * ms, y0 + 2 * ms, ">", acc, ms)
        text(img, x0 + 8 * ms, y0 + 2 * ms, label, acc if on else lerp(CREAM, PLAQUE, .2), ms)
    name = f"< {world_name(world).upper()} >"
    _, px0, py0, _, _ = boxes[-2]
    shade(img, px0, py0, px0 + 2 + len(name) * 6 + 3, py0 + 11, PLAQUE, .6)
    text(img, px0 + 2, py0 + 2, name, acc)
    return img, z


def letterbox(img: list) -> tuple[int, int, int]:
    """The scene-matching margin colour: the picture's bottom-left pixel, darkened (the ground runs into the margin)."""
    return lerp(img[-1][0], PLAQUE, .5) if img else PLAQUE
