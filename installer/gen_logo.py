"""Build-time: turn the crest PNG into the installer's wizard images.

Run from repo root:  python installer/gen_logo.py
Reads assets/installer/crest.png and writes (in assets/installer/):
  wizard-large.bmp   164x314  Inno WizardImageFile (left banner)
  wizard-small.bmp   55x55    Inno WizardSmallImageFile (top-right)
The app icon is NOT generated here: assets/icons/app-icon.ico is THE icon (exe, setup.exe, shortcuts).
"""
import pathlib
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "installer"
SRC = OUT / "crest.png"
BG = (20, 12, 34)  # deep purple, matches the crest


def _fit_on_bg(crest: Image.Image, size: tuple[int, int], pad: float = 0.9) -> Image.Image:
    w, h = size
    canvas = Image.new("RGB", size, BG)
    c = crest.copy()
    c.thumbnail((int(w * pad), int(h * pad)), Image.LANCZOS)
    canvas.paste(c, ((w - c.width) // 2, (h - c.height) // 2), c)
    return canvas


def main() -> None:
    crest = Image.open(SRC).convert("RGBA")
    _fit_on_bg(crest, (164, 314)).save(OUT / "wizard-large.bmp")
    _fit_on_bg(crest, (55, 55)).save(OUT / "wizard-small.bmp")
    print(f"wrote wizard-large.bmp, wizard-small.bmp -> {OUT}")


if __name__ == "__main__":
    main()
