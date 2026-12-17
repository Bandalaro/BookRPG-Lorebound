"""gui/ui/icons/*.png from the gui-spike pixel kit's 16 px ASCII icons (gui-spike/rust/src/pixel.rs ICON_*), upscaled
2x NEAREST (32 px, never smoothed). Both GUIs load them through the shared XRC toolbar. Run once after editing pixel.rs:
    python gui/tools/make_icons.py"""
import re
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
SRC = (ROOT / "gui-spike" / "rust" / "src" / "pixel.rs").read_text(encoding="utf-8")
OUT = ROOT / "gui" / "ui" / "icons"
Z = 2

pal_src = SRC[SRC.index("ICON_PAL"):].split("];", 1)[0]
PAL = {k: (int(r, 16), int(g, 16), int(b, 16)) for k, r, g, b in
       re.findall(r"\(b'(.)', \[0x(..), 0x(..), 0x(..)\]\)", pal_src)}


def icons():
    for name, body in re.findall(r"pub const ICON_(\w+): \[&str; 16\] = \[(.*?)\];", SRC, re.S):
        yield name.lower(), re.findall(r'"([^"]{16})"', body)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, rows in icons():
        im = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
        for y, row in enumerate(rows):
            for x, ch in enumerate(row):
                if ch in PAL:
                    im.putpixel((x, y), PAL[ch] + (255,))
        im.resize((16 * Z, 16 * Z), Image.NEAREST).save(OUT / f"{name}.png")
        print("wrote", OUT / f"{name}.png")


if __name__ == "__main__":
    main()
