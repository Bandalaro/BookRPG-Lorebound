"""Hall of Saves (game-ui-v2 §3.1): the bookshelf, the preview card and the "Burn this book?" page.

Pure renderers (cell `Canvas` from pixfont) so the Rust mirror (rust/src/social/hall.rs) can match them
number for number; the Textual widgets live in screens.py.  Self-check: `python -m rpgtui.social.hall`.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path

from ..core import engine_native, saves
from ..ui import hud, theme
from ..art.pixel_scene import fit
from ..ui.pixfont import (GOLD, INK, MUTED_INK, ORN, PARCH, RED, RED_DK, SPINE, Canvas, hx, lerp)
from ..ui.scene_view import load_background

WOOD, GRAIN, PLANK, PLANK_LIP = hx("#2a1a10"), hx("#33200f"), hx("#4a2c16"), hx("#5e3a1d")
GLINT = hx("#fff1b0")
STONE, CROSS, GRASS = hx("#5a5a66"), hx("#2a2a33"), hx("#3a5a2a")
TEXT, MUTED, PANEL, BAD = (hx(theme.BASE[k]) for k in ("lb-text", "lb-muted", "lb-panel", "lb-bad"))
BOOK_W, PITCH = 5, 6          # spine width, spine + 1 px gap
LIFT, LIFT_FRAMES = 4, 8      # selected book rises 4 px over 8 frames
X0 = 4                        # first spine column (2 px post + 2 px air)
PREVIEW_W, PREVIEW_BAND = 34, 10
EMPTY = "No tales yet — begin one from the title."
KEYS = "⏎ resume  d delete  e export  f fame"


@dataclass
class Book:
    save: saves.SaveInfo
    title: str
    hero: str
    info: str
    turns: int
    dead: bool
    world: str
    accent: tuple
    date: str


def is_dead(life: str) -> bool:
    return re.search(r"\b(dead|deceased)\b", hud.clean(life).lower()) is not None


def load_books(games_dir: str | Path) -> list[Book]:
    from ..pack import legacy   # legacy-ironman.md: a sealed run (dead / retired) stands as a gravestone
    out = []
    for s in saves.scan(games_dir):
        h = hud.read(s.path)
        world = hud.world_for(s.path)
        life = engine_native.state_map(s.path).get("life_state", "")
        out.append(Book(s, h["title"], h["hero"], h["info"], int(h["turn"][1:] or 0) if h["turn"] else 0,
                        is_dead(life) or bool(legacy.writable(s.path)), world, hx(theme.accent_for(world)), hud.short(h["world_date"])))
    return out


# --- pieces -------------------------------------------------------------------------
def spine_h(turns: int) -> int:
    return max(12, min(34, math.floor(10 + 4 * math.log(1 + turns) + .5)))


def turns_label(n: int) -> str:
    if n < 1000:
        return str(n)
    return f"{n / 1000:.1f}".rstrip("0").rstrip(".") + "k"


def roman(n: int) -> str:
    out = ""
    for v, s in ((1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"),
                 (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        while n >= v:
            out, n = out + s, n - v
    return out


def book_no(turns: int) -> int:
    return max(1, math.ceil(turns / 50))


def progress(turns: int) -> str:
    """■ per completed Book (at most 11 shown) then □ for the current one: 12 glyphs max."""
    return "■" * min(book_no(turns) - 1, 11) + "□"


def spine(h: int, accent) -> list[list]:
    dark, light = tuple(round(v * .65) for v in accent), lerp(accent, (255, 255, 255), .2)
    rows = []
    for y in range(h):
        if y in (3, h - 4):
            rows.append([GOLD] * BOOK_W)
        else:
            rows.append([dark, accent, accent, accent, light])
    return rows


def gravestone() -> list[list]:
    art = [".SSS.", "SSCSS", "SCCCS", "SSCSS", "SSCSS", "SSSSS", "SSSSS", "SSSSS", "GSSSG", "GGGGG"]
    pal = {"S": STONE, "C": CROSS, "G": GRASS, ".": None}
    return [[pal[c] for c in row] for row in art]


def scaled_h(h: int, cap: int) -> int:
    """Shelf too short for 34-px books: squeeze heights linearly so 34 -> cap (6 stays 6)."""
    if cap >= 34:
        return h
    return 6 + math.floor((h - 6) * max(0, cap - 6) / 28 + .5)


def visible(w: int) -> int:
    return max(1, (w - 2 * X0 + 1) // PITCH)


def scroll_for(sel: int, scroll: int, w: int) -> int:
    n = visible(w)
    if sel < scroll:
        return sel
    if sel >= scroll + n:
        return sel - n + 1
    return scroll


def shelf_rows(h: int) -> tuple[int, int]:
    """(plank top px, count row). The unit (40 px of books+lift+glint, 2-row plank, count row) is
    centred; a short shelf pins it to the bottom."""
    unit = 23
    cr = (h - unit) // 2 + unit - 1 if h >= unit else h - 1
    return 2 * (cr - 2), cr


def book_at(x: int, w: int, n: int, scroll: int) -> int | None:
    if x < X0 or (x - X0) % PITCH >= BOOK_W:
        return None
    i = scroll + (x - X0) // PITCH
    return i if i < n and (x - X0) // PITCH < visible(w) else None


# --- the shelf --------------------------------------------------------------------
def shelf(w: int, h: int, books: list[Book], sel: int, lifts: list[int], scroll: int, frame: int) -> Canvas:
    """lifts[i] = 0..LIFT_FRAMES (the screen eases them), scroll = first visible book."""
    P, cr = shelf_rows(h)
    cap = P - LIFT - 2
    px = [[GRAIN if (x + 3 * y) % 11 == 0 else WOOD for x in range(w)] for y in range(2 * h)]
    for y in range(2 * h):                                  # bookcase posts, top board, plinth
        for x in range(w):
            if x in (0, 1, w - 2, w - 1) or y < 3 or y >= 2 * h - 2:
                px[y][x] = PLANK_LIP if y == 2 else PLANK
    for y in range(P, P + 4):
        for x in range(w):
            px[y][x] = PLANK_LIP if y == P else PLANK
    labels = []
    for k in range(visible(w)):
        i = scroll + k
        if i >= len(books):
            break
        b, bx = books[i], X0 + k * PITCH
        art = gravestone() if b.dead else spine(scaled_h(spine_h(b.turns), cap), b.accent)
        top = P - len(art) - lifts[i] // 2
        for yy, row in enumerate(art):
            for xx, p in enumerate(row):
                if p is not None and 0 <= top + yy < 2 * h and bx + xx < w:
                    px[top + yy][bx + xx] = p
        if i == sel and (frame // 4) % 2 == 0 and top - 2 >= 0:
            px[top - 2][bx + 2] = GLINT
        labels.append((bx, turns_label(b.turns), i == sel))
    cv = Canvas(w, h)
    cv.pixels(0, 0, px)
    for bx, lab, on in labels:
        cv.text(bx + (6 - len(lab)) // 2, cr, lab, GLINT if on else MUTED, bg=WOOD, style="bold" if on else "")
    if scroll > 0:
        cv.text(2, cr, "◂", GLINT, bg=WOOD, style="bold")
    if scroll + visible(w) < len(books):
        cv.text(w - 3, cr, "▸", GLINT, bg=WOOD, style="bold")
    if not books:
        cv.text(max(2, (w - len(EMPTY)) // 2), P // 2 - 2, EMPTY, MUTED, bg=WOOD, style="italic")
    return cv


# --- the preview card -------------------------------------------------------------
_TILE: dict[str, list] = {}


def backdrop(world: str) -> list[list]:
    if world not in _TILE:
        _TILE[world] = load_background(world).frames[0][1]
    return _TILE[world]


def preview(w: int, h: int, b: Book, band: bool) -> Canvas:
    """Inner area of the preview window. Wide: picture on top (w x 8 rows), text under it.
    Band (W < 100): picture at the left (32 x h), text to its right."""
    cv = Canvas(w, h, PANEL)
    if band:
        img = fit(backdrop(b.world), 32, h)
        cv.pixels(0, (h - len(img) // 2) // 2, img)
        tx, ty, tw = 34, 0, w - 35
    else:
        img = fit(backdrop(b.world), w, 8)
        cv.pixels((w - len(img[0])) // 2, 0, img)
        tx, ty, tw = 0, 9, w
    if tw < 8:
        return cv
    y = ty
    for ln in hud.wrap(b.hero + (f" · {b.info}" if b.info else ""), tw, 2):
        cv.text(tx, y, ln, TEXT, style="bold")
        y += 1
    if b.dead:
        cv.text(tx, y, "✝ fallen", BAD, style="bold")
        y += 1
    meta = f"Turn {b.turns} · Book {roman(book_no(b.turns))}" + (f" · {b.date}" if b.date else "")
    for ln in hud.wrap(meta, tw, 2):
        cv.text(tx, y, ln, MUTED)
        y += 1
    cv.text(tx, y, progress(b.turns), b.accent)
    y += 2
    if b.save.excerpt and y < h - 1:
        cv.text(tx, y, "Last scene", b.accent, style="bold")
        for ln in hud.wrap(b.save.excerpt, tw, h - y - 1):
            y += 1
            cv.text(tx, y, ln, TEXT, style="italic")
    return cv


# --- "Burn this book?" (Stage 2 parchment page) -------------------------------------
BURN_W, BURN_H = 44, 11
BURN_ROWS = (6, 8)            # No, Yes


def burn_page(sel: int, title: str, w: int = BURN_W, h: int = BURN_H) -> Canvas:
    cv = Canvas(w, h, PARCH)
    for y in range(h):
        cv.cells[y][0] = [" ", None, SPINE, ""]
    cv.text(3, 1, "Burn this book?", RED_DK, style="bold")
    cv.text(3, 2, hud.wrap(title, w - 6, 1)[0], INK, style="italic")
    cv.text(3, 3, "it moves to games/.trash/ — recoverable", MUTED_INK)
    for i, (label, y) in enumerate(zip(("No", "Yes"), BURN_ROWS)):
        cv.text(3, y, label, RED_DK if i == sel else INK, style="bold" if i == sel else "")
        if i == sel:
            for yy in (y, y + 1):
                cv.text(w - 2, yy, "  ", None, bg=RED)
    cv.text((w - 5) // 2, h - 1, "~ ❦ ~", ORN)
    return cv


def burn_hit(y: int) -> int | None:
    for i, r in enumerate(BURN_ROWS):
        if r <= y <= r + 1:
            return i
    return None


def demo() -> None:
    assert [spine_h(t) for t in (0, 7, 42, 353, 3221)] == [12, 18, 25, 33, 34]
    assert [turns_label(t) for t in (7, 250, 1500, 3221, 12345, 100000)] == ["7", "250", "1.5k", "3.2k", "12.3k", "100k"]
    assert roman(65) == "LXV" and roman(1) == "I" and book_no(0) == 1 and book_no(50) == 1 and book_no(51) == 2
    assert progress(10) == "□" and progress(120) == "■■□" and progress(3221) == "■" * 11 + "□"
    assert is_dead("deceased") and is_dead("dead [T0128]") and not is_dead("undead lord") and not is_dead("alive")
    s = spine(20, (200, 100, 0))
    assert s[3] == [GOLD] * 5 and s[16] == [GOLD] * 5 and s[0][0] == (130, 65, 0) and s[0][4] == (211, 131, 51)
    assert scaled_h(34, 34) == 34 and scaled_h(34, 12) == 12 and scaled_h(12, 12) == 7
    assert scroll_for(15, 0, 80) == 15 - visible(80) + 1 and scroll_for(2, 5, 80) == 2
    assert book_at(X0, 80, 3, 0) == 0 and book_at(X0 + 5, 80, 3, 0) is None and book_at(X0 + 6, 80, 3, 0) == 1
    fake = saves.SaveInfo("x", Path("x"), "", "", "", "", "", "", "", 0.0, "Rain on the deck.")
    bks = [Book(fake, "T", "Mara", "smuggler", t, t == 128, "wuxia", (200, 40, 50), "3 Frostmonth")
           for t in (7, 128, 610, 3221)]
    for w, h in ((86, 37), (80, 12)):
        cv = shelf(w, h, bks, 1, [0, 8, 0, 0], 0, 0)
        lines = cv.rich().plain.split("\n")
        assert len(lines) == h and all(len(ln) == w for ln in lines)
        assert "3.2k" in lines[shelf_rows(h)[1]]
    assert EMPTY in shelf(86, 37, [], 0, [], 0, 0).rich().plain
    for band, (w, h) in ((False, (32, 30)), (True, (76, 8))):
        t = preview(w, h, bks[1], band).rich().plain
        assert "Book III" in t and "fallen" in t and "Mara · smuggler" in t, t
    t = burn_page(1, "The Silent Orchard").rich().plain
    assert "Burn this book?" in t and burn_hit(BURN_ROWS[1]) == 1 and burn_hit(0) is None
    print("hall ok — spines, labels, roman, shelf at 2 sizes, preview wide/band, burn page")


if __name__ == "__main__":
    demo()
