"""Pixel effects for the TUI, drawn at run time by the sprite engine (spritegen/effect.py). No asset pack ships.

data/fx_tags.json maps each effect name to engine tags (kind, element or colour word, size). Its names are the GM's
whole {{fx:name}} vocabulary (available_effects -> the wrapper prompt's {fx_list}) and the ids the code plays
(skillview.json, ascend.json, hud.CRIT_FX). The app strips the GM's markers (parse_markers) and plays the named effect
(load_clip) as an FxClip: the engine's frames cut to the box they share, shown as half-block Unicode (▀) with
truecolor fg/bg, which works in any terminal. Pixel art is never shrunk: a small effect grows by a whole number, a big
one is cut to the box.

Callers: app.py (STORY overlay), core/engine.py (fx_list), skilltree.py (cast clips). Twin: rust/src/ui/fx.rs.
Self-check: python -m rpgtui.ui.fx
"""
from __future__ import annotations
import functools
import json
import math
import os
import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from ..art import engine

RESET = "\x1b[0m"
UPPER, LOWER = "▀", "▄"
ALPHA_CUT = 128
FPS = 10              # an engine effect is 6-14 frames; spritegen previews them at ~110 ms a frame
SMALL = (32, 18)      # px: an effect up to this size is shown doubled in the STORY overlay (whole-number upscale)
LAUNCHED = ("beam", "arc", "bolt", "arrow")   # cast from a hand (skilltree); orbs (charges) hover where drawn
DATA = Path(__file__).resolve().parent.parent / "data"
TAGS: dict[str, list[str]] = json.loads((DATA / "fx_tags.json").read_text(encoding="utf-8"))["fx"]
_MARKER = re.compile(r"\{\{\s*fx:\s*([a-z0-9][a-z0-9/_-]*)\s*\}\}", re.IGNORECASE)


@dataclass
class FxClip:
    frames: list[Image.Image]   # RGBA, one per animation frame
    fps: int = FPS
    loop: bool = False          # loops seamlessly (orbs, rain, status marks); else plays once
    launch: tuple[int, int] | None = None   # px where a LAUNCHED kind leaves the hand (effect.launch); else None

    def halfblock(self, index: int, max_w: int | None = None, max_rows: int | None = None) -> str:
        img = self.frames[index % len(self.frames)]
        if max_w or max_rows:
            img = _fit(img, max_w, max_rows)
        return frame_halfblock(img)


def _fit(img: Image.Image, max_w: int | None, max_rows: int | None) -> Image.Image:
    """Never shrinks: a small frame (SMALL) is doubled when that fits the box (max_w px x max_rows half-block rows); a
    frame bigger than the box is cut around its centre."""
    w, h = img.size
    bw, bh = max_w or w, 2 * max_rows if max_rows else h
    if w <= SMALL[0] and h <= SMALL[1] and 2 * w <= bw and 2 * h <= bh:
        return img.resize((2 * w, 2 * h), Image.NEAREST)
    x0, y0 = max(0, (w - bw) // 2), max(0, (h - bh) // 2)
    return img.crop((x0, y0, x0 + min(w, bw), y0 + min(h, bh)))


def frame_halfblock(img: Image.Image) -> str:
    """Render one RGBA frame as half-block text (2 pixel rows per character row)."""
    img = img.convert("RGBA")
    w, h = img.size
    px = img.load()
    out = []
    for y in range(0, h, 2):
        line = []
        for x in range(w):
            tr, tg, tb, ta = px[x, y]
            br, bg, bb, ba = px[x, y + 1] if y + 1 < h else (0, 0, 0, 0)
            top, bot = ta >= ALPHA_CUT, ba >= ALPHA_CUT
            if not top and not bot:
                line.append(" ")
            elif top and bot:
                line.append(f"\x1b[38;2;{tr};{tg};{tb}m\x1b[48;2;{br};{bg};{bb}m{UPPER}{RESET}")
            elif top:
                line.append(f"\x1b[38;2;{tr};{tg};{tb}m{UPPER}{RESET}")
            else:
                line.append(f"\x1b[38;2;{br};{bg};{bb}m{LOWER}{RESET}")
        out.append("".join(line))
    return "\n".join(out)


# --- marker parsing + the engine ---
def parse_markers(text: str) -> tuple[str, list[str]]:
    """Return (text with {{fx:...}} removed, list of effect ids found)."""
    ids = [m.group(1).lower() for m in _MARKER.finditer(text)]
    clean = _MARKER.sub("", text)
    clean = re.sub(r"\n{3,}", "\n\n", clean).strip()
    return clean, ids


@functools.lru_cache(maxsize=1)
def _engine():
    """spritegen's effect module, found the way art/engine finds the character modules (sg_dir, or compiled in when
    built). None = no engine, so no effects."""
    d = str(engine.sg_dir())
    if d not in sys.path:
        sys.path.insert(0, d)
    try:
        import effect  # noqa: PLC0415  (spritegen's flat module)
    except Exception:  # noqa: BLE001 - no engine plays nothing; the story goes on
        return None
    return effect


def _image(rows: list) -> Image.Image:
    im = Image.new("RGBA", (len(rows[0]), len(rows)))
    im.putdata([p for r in rows for p in r])
    return im


@functools.lru_cache(maxsize=64)
def _clip(tags: tuple[str, ...]) -> FxClip | None:
    """One tag set's frames, drawn once and kept in memory, all cut to the box they share (the effect never jumps)."""
    try:
        spec = _engine().build(list(tags))
        frames = [_image(f) for f in _engine().frames(spec)]
    except Exception:  # noqa: BLE001 - no engine or a bad effect: nothing plays
        return None
    boxes = [b for b in (f.getbbox() for f in frames) if b]
    if not boxes:
        return None
    box = (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))
    pt = _engine().launch(spec) if spec["kind"] in LAUNCHED else None
    return FxClip([f.crop(box) for f in frames], FPS, spec["loop"],
                  (math.floor(pt[0]) - box[0], math.floor(pt[1]) - box[1]) if pt else None)


def load_clip(effect_id: str) -> FxClip | None:
    """The named effect (an fx_tags.json name; an old "category/name" marker plays its name). None = unknown name or
    no engine: no effect, never an error."""
    tags = TAGS.get(effect_id.rpartition("/")[2])
    return _clip(tuple(tags)) if tags else None


def available_effects() -> list[str]:
    """The GM's fx vocabulary: every table name, sorted (none when the engine is missing)."""
    return sorted(TAGS) if _engine() else []


# --- Sixel seam (crisp pixels where supported) ---
def sixel_supported() -> bool:
    flag = os.environ.get("RPGTUI_SIXEL")
    if flag in ("0", "1"):
        return flag == "1"
    return shutil.which("img2sixel") is not None


def demo() -> None:
    """Self-check: every table name renders; markers map to names; unknown names play nothing; no asset pack."""
    opened: list[str] = []
    sys.addaudithook(lambda ev, a: opened.append(str(a[0])) if ev == "open" and a else None)
    fx = _engine()
    assert fx, f"sprite engine not found ({engine.sg_dir()})"
    for name, tags in TAGS.items():
        assert not fx.build(tags)["report"]["ignored"], (name, tags)        # every tag is engine vocabulary
        clip = load_clip(name)
        assert clip and clip.frames and any(f.getbbox() for f in clip.frames), name
        assert not any(any(f.getchannel("A").histogram()[1:255]) for f in clip.frames), name   # crisp, never blended
        art = clip.halfblock(len(clip.frames) // 2, 64, 32)
        assert art.strip() and len(art.split("\n")) <= 32, name
    assert available_effects() == sorted(TAGS)
    # every id the code plays is a table name
    from ..power import skillview
    from . import hud
    sv = skillview.D
    used = {r["fx"] for r in sv["rules"]} | set(sv["element_fx"].values()) | set(sv["spell_fx"].values()) | {hud.CRIT_FX}
    used |= set(json.loads((DATA / "ascend.json").read_text(encoding="utf-8"))["fx"].values())
    assert used - {""} <= set(TAGS), sorted(used - {""} - set(TAGS))
    # markers -> names; an old "category/name" marker plays its name
    clean, ids = parse_markers("The mage casts. {{fx:frost-nova}} Frost spreads.\n\n\n{{ fx:Holy/Sunburst }}")
    assert ids == ["frost-nova", "holy/sunburst"] and "{{" not in clean and clean.endswith("Frost spreads."), ids
    assert load_clip("frost-nova") and load_clip("holy/sunburst") is load_clip("sunburst") is not None
    # unknown names: nothing plays, nothing raises
    for bad in ("no-such-effect", "fire/", "x/../fireball/", "orb fire", "FIREBALL"):
        assert load_clip(bad) is None, bad
    # never shrunk: a small frame is doubled, a big one is cut, the rest is shown as drawn
    assert _fit(Image.new("RGBA", (10, 8)), 64, 32).size == (20, 16)
    assert _fit(Image.new("RGBA", (64, 60)), 44, 18).size == (44, 36)
    assert _fit(Image.new("RGBA", (28, 25)), 64, 32).size == (28, 25)
    # beams, arcs and bolts leave the hand at a point inside their frames; orbs and bursts have none
    for name in ("chain-lightning", "water-jet", "ice-lance"):
        c = load_clip(name)
        assert c.launch and 0 <= c.launch[0] < c.frames[0].width and 0 <= c.launch[1] < c.frames[0].height, name
    assert load_clip("fireball").launch is None and load_clip("frost-nova").launch is None
    # no code path opens assets.blob: the TUI (the GUI hosts its views) and the engine load without the asset pack,
    # every effect is drawn again from scratch, and no app module (TUI or GUI) imports the pack or names the blob
    _clip.cache_clear()
    for name in TAGS:
        load_clip(name)
    from . import app, skilltree  # noqa: F401
    from ..core import engine as _core  # noqa: F401
    assert "rpgtui.art.assetpack" not in sys.modules
    assert not [p for p in opened if re.search(r"assets\.blob$", p)], "the asset pack was opened"
    repo = Path(__file__).resolve().parents[3]
    pat = re.compile(r"\bimport\b.*\bassetpack\b|[\"']assets\.blob[\"']")
    hits = [f"{p.relative_to(repo)}:{i}" for base in (repo / "python" / "rpgtui", repo / "gui" / "python" / "lorebound_gui")
            for p in base.rglob("*.py") if p.name != "assetpack.py"   # the dead module itself, removed with the blob
            for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1) if pat.search(line)]
    assert not hits, hits
    print(f"fx ok: {len(TAGS)} effects drawn by the engine, markers + unknown names + no asset pack checked")


if __name__ == "__main__":
    demo()
