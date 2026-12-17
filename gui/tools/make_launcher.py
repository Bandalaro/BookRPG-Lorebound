"""gui/ui/launcher.png, the launcher splash, from gui/tools/launcher_src.png (the 1672x941 key art): the open book and
its gold ring (about x 600-1080, y 78-395) are covered with the image's own dot-grid background and our logo
(assets/icons/logo.png, 256 px pixel art) is put in their place; the result is sampled 1/2 NEAREST (836x470, never
smoothed). Both GUIs show it 1:1. Run once after changing the art:
    python gui/tools/make_launcher.py"""
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
SRC, LOGO, OUT = ROOT / "gui/tools/launcher_src.png", ROOT / "assets/icons/logo.png", ROOT / "gui/ui/launcher.png"
X0, X1, Y0, Y1, FEATHER = 600, 1080, 78, 395, 24


def best_shift(a: np.ndarray, x: int, sign: int) -> int:
    """The shift (400-540 px) that lines the dot grid up best: the 40 columns beside the patch vs their shifted copy."""
    lum = a[Y0:Y1].mean(2)
    ref = lum[:, x - 40:x] if sign < 0 else lum[:, x:x + 40]
    def score(d):
        o = x + sign * d
        cand = lum[:, o - 40:o] if sign < 0 else lum[:, o:o + 40]
        r, c = ref - ref.mean(), cand - cand.mean()
        return (r * c).sum() / np.sqrt((r * r).sum() * (c * c).sum())
    return max(range(400, 541), key=score)


def main() -> None:
    a = np.asarray(Image.open(SRC).convert("RGB")).astype(float)
    dl, dr = best_shift(a, X0, -1), best_shift(a, X1, 1)
    w = X1 - X0
    left, right = a[Y0:Y1, X0 - dl:X1 - dl], a[Y0:Y1, X0 + dr:X1 + dr]
    t = np.linspace(0, 1, w)[None, :, None]
    fill = left * (1 - t) + right * t          # two phase-aligned copies of the background, cross-faded
    yy, xx = np.mgrid[0:Y1 - Y0, 0:w]
    edge = np.minimum.reduce([xx, w - 1 - xx, yy, Y1 - Y0 - 1 - yy]) / FEATHER
    m = np.clip(edge, 0, 1)[..., None]          # feather into the untouched picture
    a[Y0:Y1, X0:X1] = fill * m + a[Y0:Y1, X0:X1] * (1 - m)
    im = Image.fromarray(a.round().astype(np.uint8)).convert("RGBA")
    logo = Image.open(LOGO).convert("RGBA")
    im.alpha_composite(logo, ((X0 + X1) // 2 - logo.width // 2, (Y0 + Y1) // 2 - logo.height // 2))
    small = Image.fromarray(np.asarray(im.convert("RGB"))[::2, ::2])   # 1/2 nearest sample
    small.save(OUT)
    print(f"{OUT} {small.size} (shifts {dl}, {dr})")


if __name__ == "__main__":
    main()
