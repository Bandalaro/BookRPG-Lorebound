"""LPC background samples: hand-placed tile maps + LPC characters, to judge places and figures together. Authoring only.
    python assets/pixel/lpc/bg_samples.py
Reads tiles.json (catalogue) + the tile packs in D:/_vendor/lpc-tiles (data only). Writes samples/bg_<name>.png (1x)
and bg_<name>@3x.png, bg_sheet.png (all scenes, 2x) and bg_credits.txt.
    python assets/pixel/lpc/bg_samples.py --places   -> assets/lpc/places/ (shipped backdrops, no people)"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import samples as charsamples  # noqa: E402  (also puts python/ on sys.path)
from PIL import Image  # noqa: E402

from rpgtui.art import lpc  # noqa: E402

VENDOR = Path("D:/_vendor/lpc-tiles")
OUT = HERE / "samples"
T = 32
W, H = 12, 7  # tiles per scene (384x224)
CAT = json.loads((HERE / "tiles.json").read_text(encoding="utf-8"))
_sheets: dict[str, Image.Image] = {}


def sheet(name: str) -> Image.Image:
    e = CAT["tiles"][name]
    path = VENDOR / CAT["packs"][e["pack"]] / e["file"]
    if path not in _sheets:
        _sheets[path] = Image.open(path).convert("RGBA")
    return _sheets[path]


def crop(name: str, dx: int = 0, dy: int = 0) -> Image.Image:
    """A catalogue tile (or tile (dx,dy) of a terrain sheet, relative to the entry's x,y)."""
    e = CAT["tiles"][name]
    if "px" in e:
        x, y, w, h = e["px"]
    else:
        x, y, w, h = (e.get("x", 0) + dx) * T, (e.get("y", 0) + dy) * T, e.get("w", 1) * T, e.get("h", 1) * T
        if dx or dy:
            w = h = T
    return sheet(name).crop((x, y, x + w, y + h))


class Scene:
    def __init__(self, w: int = W, h: int = H):
        self.im = Image.new("RGBA", (w * T, h * T), (0, 0, 0, 255))
        self.w, self.h = w, h
        self.objs: list[tuple[int, int, int, Image.Image]] = []  # (sort y, x, y, image) drawn after ground

    def put(self, name: str, tx: float, ty: float) -> None:  # ground layer, now
        self.im.alpha_composite(crop(name), (int(tx * T), int(ty * T)))

    def obj(self, name: str, tx: float, ty: float, sort: float | None = None) -> None:  # object layer, y-sorted
        im = crop(name)
        x, y = int(tx * T), int(ty * T)
        self.objs.append((y + im.height if sort is None else int(sort * T), x, y, im))

    def fill(self, name: str, x0=0, y0=0, x1=None, y1=None) -> None:
        for ty in range(y0, self.h if y1 is None else y1):
            for tx in range(x0, self.w if x1 is None else x1):
                self.put(name, tx, ty)

    def terrain(self, name: str, x0: int, y0: int, x1: int, y1: int, rng: random.Random | None = None) -> None:
        """Rect patch [x0,x1) x [y0,y1) of a terrain, with its own edges. Edges outside the scene are clipped.
        kind=terrain: LPC 3x6 sheet (outer 3x3 at rows 2..4, fill variants row 5); terrain9: a bare 3x3 at x,y."""
        e = CAT["tiles"][name]
        oy = 2 if e["kind"] == "terrain" else 0
        for ty in range(y0, y1):
            for tx in range(x0, x1):
                cx = 0 if tx == x0 else 2 if tx == x1 - 1 else 1
                cy = 0 if ty == y0 else 2 if ty == y1 - 1 else 1
                if (cx, cy) == (1, 1) and rng and e["kind"] == "terrain" and rng.random() < .25:
                    tile = crop(name, rng.randrange(3), 5)
                else:
                    tile = crop(name, cx, oy + cy)
                self.im.alpha_composite(tile, (tx * T, ty * T))

    def grass(self, rng: random.Random) -> None:
        self.terrain("grass", -1, -1, self.w + 1, self.h + 1, rng)

    def tree(self, tx: int, ty: int) -> None:  # oak: canopy 3x3 over trunk 3x2; (tx,ty) = canopy top-left
        self.obj("tree_trunk", tx, ty + 2)
        self.obj("tree_canopy", tx, ty, sort=ty + 4)

    def char(self, spec: dict, fx: float, fy: float, direction: str = "down") -> None:
        """LPC figure, feet at tile point (fx, fy) (fy = the ground line)."""
        im = Image.new("RGBA", (64, 64))
        im.putdata([c for r in lpc.frame(spec, "walk", direction, 0) for c in r])
        x, y = int(fx * T) - 32, int(fy * T) - 62
        self.objs.append((y + 62, x, y, im))

    def render(self) -> Image.Image:
        for _, x, y, im in sorted(self.objs, key=lambda o: o[0]):
            self.im.alpha_composite(im, (x, y))
        self.objs.clear()
        return self.im


def people(seed: int, n: int) -> list[dict]:
    rng = random.Random(seed)
    return [charsamples.character(rng) for _ in range(n)]


# --- scenes -------------------------------------------------------------------------------------------------------
def forest(rng):
    s = Scene(); s.grass(rng)
    s.terrain("dirt", 3, 3, 9, 6, rng)
    for x, y in ((-1, -1), (2, -2), (6, -1), (9, -2), (10, 2)):
        s.tree(x, y)
    s.obj("pine", -1, 2); s.obj("pine_small", 9, 4)
    a, b = people(11, 2)
    s.char(lpc.RECIPE["A"], 5, 5); s.char(a, 7, 5, "left")
    return s


def house(s: Scene, x: int, y: int, door: bool = True) -> None:
    """3-wide house: slate roof (3x4) above a brick face (2 rows), door + window. (x,y) = roof top-left."""
    for gy in (y + 2, y + 3):  # the gable is open: brick behind it
        for i in range(3):
            s.obj("house_wall", x + i, gy, sort=y + 5.9)
    s.obj("roof", x, y, sort=y + 6)
    for i, n in enumerate(("house_wall_l", "house_wall", "house_wall_r")):
        s.obj(n, x + i, y + 4, sort=y + 6)
        s.obj(n.replace("wall", "base"), x + i, y + 5, sort=y + 6)
    s.obj("house_window", x + 2, y + 4, sort=y + 6.01)
    if door:
        s.obj("house_door", x + 1, y + 4, sort=y + 6.01)


def village(rng):
    s = Scene(); s.grass(rng)
    s.terrain("dirt", -1, 5, s.w + 1, 8, rng)
    house(s, 0, -1); house(s, 4, -1); house(s, 8, -1, door=False)
    s.obj("barrel", 7, 3, sort=5)
    a, b = people(23, 2)
    s.char(a, 3.5, 6.2); s.char(b, 6.2, 6.4, "right"); s.char(lpc.RECIPE["B"], 8.4, 6.3, "left")
    return s


def riverside(rng):
    s = Scene(); s.grass(rng)
    s.terrain("water", -1, 3, s.w + 1, 5, rng)
    s.obj("bridge_v", 5, 2.5, sort=2.6)
    for x, y in ((-1, -2), (8, -2)):
        s.tree(x, y)
    s.obj("pine_small", 10, 4.5)
    s.char(lpc.RECIPE["C"], 6, 3.2)
    return s


def tavern(rng):
    s = Scene()
    for tx in range(s.w):
        for ty, n in enumerate(("plaster_wall_top", "plaster_wall", "plaster_wall_bot")):
            s.put(n, tx, ty)
    s.fill("wood_floor", 0, 3)
    s.put("wood_door_double", 5, 1.5)
    s.obj("table_long", 0.5, 3, sort=4.5)
    for x in (8.5, 9.5): s.obj("barrel", x, 2.2)
    for x, y in ((3, 5), (8, 5)):
        s.obj("table_round", x, y); s.obj("chair_e", x - 1, y); s.obj("chair_w", x + 1, y)
    a, b, c = people(31, 3)
    s.char(a, 1.5, 3.9); s.char(b, 6, 6.2, "left"); s.char(c, 2.5, 6.4, "right")
    return s


def castle_hall(rng):
    s = Scene()
    s.fill("castle_tile", 0, 4)
    for x in (0, 2, 8, 10):
        s.put("castle_bay", x, 0)
    s.put("castle_panel", 4, 0)
    s.terrain("carpet_red", 4, 4, 8, s.h + 1)
    for x in (2, 9):
        s.obj("torch_wall", x, 1.2, sort=0)
    a, = people(41, 1)
    s.char(lpc.RECIPE["A"], 6, 5.2); s.char(a, 3, 6.3, "right")
    return s


def dungeon(rng):
    s = Scene()
    for tx in range(s.w):
        s.put("dungeon_wall_top", tx, 0); s.put("dungeon_wall", tx, 1); s.put("dungeon_wall_bot", tx, 2)
    s.fill("dirt_floor", 0, 3)
    for x in (2, 6, 10):
        s.obj("torch_wall", x, 0.6, sort=0)
    s.obj("skeleton", 4, 1.2, sort=0); s.obj("chains", 8, 1.5, sort=0)
    s.obj("web", 0, 3); s.obj("skulls", 1, 5.5); s.obj("bones", 9, 6); s.obj("cauldron", 10.5, 3.2)
    a, = people(53, 1)
    s.char(lpc.RECIPE["B"], 5, 5.2, "right"); s.char(a, 7.5, 5.4, "left")
    return s


SCENES = {"forest": forest, "village": village, "riverside": riverside, "tavern": tavern,
          "castle_hall": castle_hall, "dungeon": dungeon}

CREDITS = """LPC tiles used by bg_samples.py (packs in D:/_vendor/lpc-tiles; licences exactly as stated on each OpenGameArt page)

1. Liberated Pixel Cup (LPC) Base Assets (sprites & map tiles)
   https://opengameart.org/content/liberated-pixel-cup-lpc-base-assets-sprites-map-tiles
   Download: https://opengameart.org/sites/default/files/lpc_base_assets.zip
   Licence(s): CC-BY-SA 3.0, GPL 3.0
   Author: "See CREDITS.TXT" (submitted by bart). Per-file artists are listed in the pack's CREDITS.TXT
   (Lanea Zimmerman (Sharm), Stephen Challener (Redshrike), Charles Sanchez (CharlesGabriel), Manuel Riecke (MrBeast),
   Daniel Armstrong (HughSpectrum) and others) - ship that file verbatim.
   Tiles used: grass, dirt, water, treetop, trunk, house, bridges, inside, castlewalls, castlefloors,
   castle_lightsources, dungeon, barrel.

2. [LPC] Dungeon Elements
   https://opengameart.org/content/lpc-dungeon-elements
   Download: https://opengameart.org/sites/default/files/dungeon_0.zip
   Licence(s): CC-BY 4.0, CC-BY 3.0, GPL 3.0, GPL 2.0, OGA-BY 3.0
   Author: Sharm (submitted by William.Thompsonj). Pack's credit.txt asks: link the OGA page, attribute Sharm as
   graphic artist and William.Thompsonj as contributor.
   Tiles used: dungeonex.png (floor, furniture, skeleton, chains, bones, web, cauldron).

Downloaded for reference, not used in these samples (credit them if used later):
3. LPC Tile Atlas - https://opengameart.org/content/lpc-tile-atlas - Atlas_0.zip - CC-BY-SA 3.0, GPL 3.0 -
   "See Attribution.txt" (submitted by adrix89).
4. LPC Tile Atlas2 - https://opengameart.org/content/lpc-tile-atlas2 - Atlas2.zip - CC-BY-SA 3.0, GPL 3.0 -
   "See Attribution2.txt" (submitted by adrix89).
5. [LPC] Terrains - https://opengameart.org/content/lpc-terrains - lpc-terrains.zip - CC-BY-SA 4.0, CC-BY-SA 3.0 -
   bluecarrot16 (pack's CREDITS-terrain.txt lists the upstream artists).
6. LPC: Interior Castle Tiles - https://opengameart.org/content/lpc-interior-castle-tiles - castle*.png, stairs_1.png
   - CC-BY 4.0, CC-BY 3.0, CC-BY-SA 4.0, CC-BY-SA 3.0, GPL 3.0 - Sharm.

Characters: LPC character art via python/rpgtui/art/lpc.py (per-part credits in assets/lpc/CREDITS.csv).
"""


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    shots = []
    for i, (name, fn) in enumerate(SCENES.items()):
        im = fn(random.Random(100 + i)).render().convert("RGB")
        im.save(OUT / f"bg_{name}.png")
        im.resize((im.width * 3, im.height * 3), Image.NEAREST).save(OUT / f"bg_{name}@3x.png")
        shots.append(im)
    gap, cols = 8, 2
    w, h = shots[0].size
    rows = (len(shots) + cols - 1) // cols
    sh = Image.new("RGB", (cols * w + (cols + 1) * gap, rows * h + (rows + 1) * gap), (20, 16, 28))
    for i, im in enumerate(shots):
        sh.paste(im, (gap + (i % cols) * (w + gap), gap + (i // cols) * (h + gap)))
    sh.resize((sh.width * 2, sh.height * 2), Image.NEAREST).save(OUT / "bg_sheet.png")
    (OUT / "bg_credits.txt").write_text(CREDITS, encoding="utf-8")
    print("wrote", len(shots), "scenes ->", OUT)



# --- shipped places (lpc-everywhere.md): the same scenes WITHOUT characters -> assets/lpc/places/ ---------------------
PLACES = {   # name -> art row the cast stands on (feet) and the centre column; the apps read places/index.json
    # feet raised (lpc-everywhere.md) so a ~92 px camera shows the walls / trees / river, not only floor
    "castle_hall": 150, "dungeon": 124, "tavern": 140, "forest": 112, "village": 180, "riverside": 180}


def places() -> None:
    """Render each place without people to assets/lpc/places/<name>.png (384x224, 1x) + index.json + CREDITS.txt.
    Shipped unencrypted with the rest of assets/lpc (CC-BY-SA 3.0 / GPL 3.0 derivative: same licence)."""
    out = HERE.parents[1] / "lpc" / "places"
    out.mkdir(parents=True, exist_ok=True)
    Scene.char = lambda self, *a, **k: None   # no people in the shipped backdrops
    meta = {}
    for i, (name, floor) in enumerate(PLACES.items()):
        im = SCENES[name](random.Random(100 + list(SCENES).index(name))).render().convert("RGB")
        im.save(out / f"{name}.png")
        meta[name] = {"w": im.width, "h": im.height, "floor": floor, "cx": im.width // 2}
    (out / "index.json").write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")
    packs = "\n\n".join(f"===== {rel} (verbatim) =====\n" + (VENDOR / rel).read_text(encoding="utf-8", errors="replace")
                        for rel in ("base/LPC Base Assets/CREDITS.TXT", "dungeon/credit.txt"))
    (out / "CREDITS.txt").write_text(
        "Lorebound LPC places: tile maps composed from the packs below (no characters) - MODIFIED works of those tiles.\n"
        "Licence of these PNGs:\n"
        "CC-BY-SA 3.0 / GPL 3.0 (as the base tiles); the dungeon props are CC-BY 3.0/4.0, OGA-BY 3.0, GPL 2.0/3.0.\n\n"
        + CREDITS.split("Downloaded for reference")[0] + "\n" + packs + "\n", encoding="utf-8")
    print("wrote", len(meta), "places ->", out)


if __name__ == "__main__":
    places() if "--places" in sys.argv else main()
