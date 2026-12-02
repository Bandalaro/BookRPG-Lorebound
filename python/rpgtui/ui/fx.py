"""Pixel-effect rendering for the TUI.

Turns a pixelfx sprite sheet (PNG grid + JSON meta) into terminal frames:
  - half-block Unicode (▀) with truecolor fg/bg — works in ANY terminal (the
    guaranteed path and the fallback for "both")

The GM emits `{{fx:category/name}}` markers in narration; the app strips them
(parse_markers) and plays the matching bundled sheet (load_clip) with FxClip.

Caller: app.py (play markers), engine.py (advertise available effects).
"""
from __future__ import annotations
import json
import os
import re
import shutil
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from PIL import Image

from ..art import assetpack

RESET = "\x1b[0m"
UPPER, LOWER = "▀", "▄"
ALPHA_CUT = 128
ASSETS = Path(__file__).resolve().parents[3] / "assets" / "fx"   # <repo>/assets/fx (dev)
_MARKER = re.compile(r"\{\{\s*fx:\s*([a-z0-9][a-z0-9/_-]*)\s*\}\}", re.IGNORECASE)

# Affinity -> effect ids present in <repo>/assets/fx/. Documentation + GM guidance.


@dataclass
class FxClip:
    frames: list[Image.Image]   # RGBA, one per animation frame
    fps: int = 12
    loop: bool = False

    def halfblock(self, index: int, max_w: int | None = None, max_rows: int | None = None) -> str:
        img = self.frames[index % len(self.frames)]
        if max_w or max_rows:
            img = _fit(img, max_w, max_rows)
        return frame_halfblock(img)


def _fit(img: Image.Image, max_w: int | None, max_rows: int | None) -> Image.Image:
    w, h = img.size
    tw = min(w, max_w) if max_w else w
    scale = tw / w
    th = round(h * scale)
    if max_rows and th > max_rows * 2:
        th = max_rows * 2
        tw = round(w * (th / h))
    return img.resize((max(1, tw), max(1, th)), Image.NEAREST)


def load_sheet(png: bytes, meta: bytes) -> FxClip:
    """Load a pixelfx sprite sheet from raw bytes (PNG + meta JSON). pixelfx JSON
    has top-level {frameSize:[w,h], columns, frames, fps, loop}; also tolerates
    meta.pixelfx and Aseprite-style {frames:[{frame:{x,y,w,h}}]}."""
    sheet = Image.open(BytesIO(png)).convert("RGBA")
    m = json.loads(meta.decode("utf-8"))
    px = m.get("meta", {}).get("pixelfx") or m.get("pixelfx") or m
    frames: list[Image.Image] = []

    fs = px.get("frameSize")
    fw = px.get("frameWidth") or px.get("frame_w") or (fs[0] if fs else None)
    fh = px.get("frameHeight") or px.get("frame_h") or (fs[1] if fs else None)
    count = px.get("frames") or px.get("count")

    if fw and fh:
        cols = px.get("columns") or px.get("cols") or max(1, sheet.width // fw)
        count = count if isinstance(count, int) else (sheet.width // fw) * (sheet.height // fh)
        for i in range(count):
            cx, cy = (i % cols) * fw, (i // cols) * fh
            frames.append(sheet.crop((cx, cy, cx + fw, cy + fh)))
    elif isinstance(m.get("frames"), list):
        for fr in m["frames"]:
            r = fr["frame"]
            frames.append(sheet.crop((r["x"], r["y"], r["x"] + r["w"], r["y"] + r["h"])))
    else:
        frames.append(sheet)

    return FxClip(frames=frames, fps=int(px.get("fps") or 12), loop=bool(px.get("loop", False)))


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


# --- marker parsing + asset resolution ---
def parse_markers(text: str) -> tuple[str, list[str]]:
    """Return (text with {{fx:...}} removed, list of effect ids found)."""
    ids = [m.group(1).lower() for m in _MARKER.finditer(text)]
    clean = _MARKER.sub("", text)
    clean = re.sub(r"\n{3,}", "\n\n", clean).strip()
    return clean, ids


def load_clip(effect_id: str) -> FxClip | None:
    pack = assetpack.load()
    png, meta = pack.get(f"{effect_id}/sheet.png"), pack.get(f"{effect_id}/meta.json")
    if png and meta:
        try:
            return load_sheet(png, meta)
        except Exception:
            return None
    return None


def available_effects() -> list[str]:
    return sorted(
        k[: -len("/sheet.png")]
        for k in assetpack.load()
        if k.endswith("/sheet.png")
    )


# --- Sixel seam (crisp pixels where supported) ---
def sixel_supported() -> bool:
    flag = os.environ.get("RPGTUI_SIXEL")
    if flag in ("0", "1"):
        return flag == "1"
    return shutil.which("img2sixel") is not None


def demo() -> None:
    clean, ids = parse_markers("The mage casts. {{fx:ice/freeze}} Frost spreads.\n\n\n")
    assert ids == ["ice/freeze"], ids
    assert "{{" not in clean and clean.endswith("Frost spreads.")
    effs = available_effects()
    print("available effects:", len(effs), effs[:4], "…" if len(effs) > 4 else "")
    if effs:  # verify a real rendered asset loads + renders
        clip = load_clip(effs[0])
        assert clip and clip.frames, "clip failed to load"
        mid = len(clip.frames) // 2  # frame 0 is often a blank "wind-up"
        art = clip.halfblock(mid, max_w=40, max_rows=16)
        rows = art.split("\n")
        assert len(rows) <= 16 and art.strip(), "downscale/render failed"
        print(f"loaded {effs[0]}: {len(clip.frames)} frames @ {clip.fps}fps, "
              f"render {len(rows)} rows, sixel={sixel_supported()}")
    print("fx demo ok")


if __name__ == "__main__":
    demo()
