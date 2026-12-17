"""Environment generator: TAGS -> terrain tiles, autotiled transitions, 3/4 walls and whole scenes, all pixel art made
in code (LPC look: top-down 3/4 view, 32 px tiles, light from the top-left, 64 px characters).

    python spritegen/env.py                         previews -> spritegen/out/tiles.png, scenes.png, water_lava.gif
    python spritegen/env.py scene place:cave time:night weather:fog     one scene -> spritegen/out/scene.png
    python spritegen/env.py taxonomy                the tag list an AI is given (JSON)
    python spritegen/env.py check [full]            self-check (seconds; full = every mask / seed / place)

The AI never draws: it emits tags, code validates them and draws. Unknown tags are never guessed: they are listed in
report["ignored"].
  place:<PLACES>   floor:<terrain>[:<colour>]   wall:<material>[:<colour>]   terrain:<terrain>:<colour> (recolour)
  time:dawn|day|dusk|night   weather:rain|snow|fog   mood:<MOOD>|<colour>   light:torch|none   seed:<n>
<colour> = #rrggbb or a colour word from weapon.NAMED.

Terrain is a grid of VERTICES (corner-based autotiling, the 16-mask): every tile has 4 corner terrains, and each
pixel takes the highest terrain whose corner field (smoothstep-bilinear of the corners + world-space value noise)
passes 0.5, so blobs, edges, inner and outer corners, shorelines and 3-terrain tiles all come from one rule, and edges
match across tiles. Built terrains (planks, tile, carpet) use square quadrants instead. Rims then add the 3/4 look: a
dark lip under raised edges, a lit top-left edge, a cast shadow on the lower side, foam on water, glow on lava, a gold
trim on carpet. Textures are 32 px tiles in seeded variants whose border noise is shared by every variant, so any
variant sits next to any other without a seam. Pixels are tone indices into a 5-tone hue-shifted ramp (+2 accents);
fades are ordered (Bayer) dithering; nothing is resampled or blurred.
"""
from __future__ import annotations

import colorsys
import math
import sys
import zlib
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "python"))
import weapon as W  # noqa: E402

TS = 32                      # tile size (LPC)
NV = 6                       # seeded variants per terrain
BAYER = (0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5)


def _hx(s: str) -> tuple:
    return tuple(tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) for h in s.split())


# ---------------------------------------------------------------- vocabulary

# 5 tones dark -> light (hue-shifted: shadows cooler, lights warmer) + 2 accents
PAL = {
    "grass": _hx("264a28 3a682e 52863a 70a242 96be58 ecd050 f0f0e8"),
    "dirt": _hx("4a3224 684830 86603e a07a50 bc9868 3a2a20 d8c0a0"),
    "sand": _hx("96764a ba9862 d6b87c e8d096 f6e6b4 b48c5c fff4d8"),
    "stone": _hx("3a3a42 54545e 6e6e76 8a888e aaa8aa 2c2c32 c8c6c6"),
    "cobble": _hx("36343a 565256 726c6c 8e8882 b0aaa0 2a282c d0c8bc"),
    "planks": _hx("42281a 623e26 805634 9c6e44 b88a58 2e1c12 d0a470"),
    "tile": _hx("464450 7a7476 aaa29c c8c2b8 e2ded4 5a5660 f4f0e8"),
    "carpet": _hx("42121a 6e1c26 962830 b6403e d06656 d6aa48 f6d678"),
    "snow": _hx("788aaa a4b6d2 c8d6ea e2ecf6 f8fcff 9aa6c0 ffffff"),
    "ice": _hx("3c6ea0 609cc8 8cc6e4 b8e4f4 e8faff 2a5480 ffffff"),
    "mud": _hx("281c16 3c2a1e 523a28 6a4c34 887056 1c140e a89070"),
    "water": _hx("183468 224e8c 306caa 5696cc c6e6f6 1a3e78 ffffff"),
    "lava": _hx("3c0e0a 821c0e d44614 fa9628 ffe678 2a0a08 fff6c8"),
    "swamp": _hx("142220 1e3230 2a4438 4a6450 8aa486 5e9a3a de96be"),     # murky green-black water, pale sheen
    "ash": _hx("2c2a2c 423e3e 5a5654 76706c 96908a fa8c28 c83214"),
    "rock": _hx("3a3430 56504a 726a62 8e857a aca294 2a2522 c4baa8"),
    "field": _hx("3e2a1c 5a3e28 74522f 8e6a3c a8864e 4e8a32 8cc04a"),
}
ORDER = ("water", "lava", "swamp", "mud", "ice", "rock", "sand", "dirt", "ash", "snow", "grass", "field", "stone",
         "cobble", "planks", "tile", "carpet")                 # draw order: later terrains lie over earlier ones
PRIO = {n: i for i, n in enumerate(ORDER)}
LIQUID = {"water", "lava", "swamp"}                  # not walkable
HARD = {"planks", "tile", "carpet", "field"}                  # built: square edges
FRAMES = {"water": 4, "lava": 4}
# world-space light/dark patches on a terrain's base tone: (base, cell px, below lo -> darker, above hi -> lighter)
PATCH = {"grass": (2, 32, 0.22, 0.76), "dirt": (2, 16, 0.25, 0.74), "sand": (3, 32, 0.32, 0.72), "snow": (3, 32, 0.3, 0.7),
         "ice": (3, 32, 0.33, 0.7), "mud": (2, 16, 0.3, 0.7), "water": (2, 32, 0.3, 9.0), "swamp": (1, 32, 0.26, 0.8),
         "ash": (2, 16, 0.3, 0.7), "lava": (2, 16, -9.0, 0.6), "rock": (2, 16, 0.3, 0.7)}
TER_SYN = {"wood": "planks", "boards": "planks", "plank": "planks", "floorboards": "planks", "flagstone": "stone",
           "flagstones": "stone", "crag": "rock", "boulders": "rock", "farmland": "field", "crops": "field", "tilled": "field", "cobblestone": "cobble", "cobbles": "cobble", "tiles": "tile",
           "marble": "tile", "rug": "carpet", "earth": "dirt", "soil": "dirt", "gravel": "dirt", "beach": "sand",
           "lake": "water", "sea": "water", "river": "water", "magma": "lava", "bog": "swamp", "marsh": "swamp",
           "cinder": "ash", "cinders": "ash", "frost": "ice", "lawn": "grass", "meadow": "grass", "muck": "mud"}

WPAL = {   # wall tones + 2 accents (brick: mortar; plaster: baseboard wood)
    "stone": _hx("28283a 44445a 60606e 7e7c88 a09ea8 1e1e28 b8b6be"),
    "brick": _hx("3e1814 6e2c22 964230 b45e44 ce8466 968c80 6e665e"),
    "wood": _hx("342014 543620 744e2e 92683e b08654 24160e c89c66"),
    "cave": _hx("221c1e 3a302e 54463e 706052 8e7e6c 161214 a8987e"),
    "hedge": _hx("16301c 244826 34642e 4e823c 70a050 0e2012 94bc64"),
    "plaster": _hx("6e6052 a0927e c8bca6 e0d6c2 f0eada 543620 744e2e"),
    "cliff": _hx("2e2622 4a3e36 66584c 84745f a29078 1e1816 b8a68a"),
}
EXTRA = _hx("140f14 2a2026 3c5070 7aa0c4 c8e4f4 2a2a30")   # wall tones 7.. : doorway dark x2, glass x3, iron
FH = {"stone": 2, "brick": 2, "wood": 2, "plaster": 2, "cave": 1, "hedge": 1, "cliff": 1}   # face height, tiles
ORGANIC = {"cave", "hedge", "cliff"}                 # ragged edges
WALL_SYN = {"rock": "cave", "cavern": "cave", "bricks": "brick", "timber": "wood", "log": "wood", "logs": "wood",
            "bush": "hedge", "hedges": "hedge", "stucco": "plaster", "whitewash": "plaster", "masonry": "stone"}

TIME = {"day": (1.0, 1.0, 1.0), "dawn": (1.0, 0.84, 0.86), "dusk": (0.92, 0.68, 0.64), "night": (0.34, 0.4, 0.62)}
DIM = (0.56, 0.52, 0.6)                               # unlit interiors (cave, dungeon) when no time is given
WEATHER = ("rain", "snow", "fog")
MOOD = {"warm": ((1.08, 1.0, 0.86), 0.0), "cold": ((0.86, 0.96, 1.1), 0.2), "gloomy": ((0.84, 0.84, 0.9), 0.5),
        "eerie": ((0.8, 1.02, 0.88), 0.35), "bloody": ((1.12, 0.74, 0.74), 0.2), "holy": ((1.1, 1.06, 0.9), 0.0),
        "sickly": ((0.98, 1.04, 0.7), 0.3), "dreamy": ((1.04, 0.92, 1.1), 0.1)}
LIGHTS = {"torch": 76, "hearth": 104, "campfire": 112, "lamp": 84, "brazier": 92, "candle": 52, "vent": 70}


def I(name, w=1, h=1, where="any", n=1, block=True):   # noqa: E743 - an item rule: slot name, footprint, where, count
    return (name, w, h, where, n, block)


PLACES = {   # kind room | out | cave; items are slots another module fills with props
    "tavern_room": {"kind": "room", "floor": "planks", "wall": "wood", "doors": ("south", "north"), "windows": 2,
                    "items": [I("bar", 4, 1, "north"), I("hearth", 2, 1, "north"), I("table", 2, 1, "free", 3),
                              I("barrel", 1, 1, "corner", 2), I("torch", 1, 1, "face", 2, False)], "tags": ["light:torch"]},
    "bedroom": {"kind": "room", "floor": "planks", "wall": "plaster", "doors": ("south",), "windows": 1, "rug": True,
                "items": [I("bed", 1, 2, "north"), I("wardrobe", 2, 1, "north"), I("chest", 1, 1, "free"),
                          I("table", 1, 1, "corner"), I("painting", 1, 1, "face", 1, False)]},
    "shop": {"kind": "room", "floor": "planks", "wall": "brick", "doors": ("south",), "windows": 2,
             "items": [I("shelf", 2, 1, "north", 2), I("counter", 3, 1, "center"), I("crate", 1, 1, "corner", 2),
                       I("barrel", 1, 1, "side"), I("sign", 1, 1, "face", 1, False)]},
    "library": {"kind": "room", "floor": "planks", "wall": "plaster", "doors": ("south",), "windows": 2, "rug": True,
                "items": [I("bookshelf", 2, 1, "north", 3), I("bookshelf", 3, 1, "rows", 4), I("desk", 2, 1, "free"),
                          I("candle", 1, 1, "face", 2, False)]},
    "throne_room": {"kind": "room", "floor": "tile", "wall": "stone", "doors": ("south",), "windows": 2, "runner": True,
                    "items": [I("throne", 2, 1, "north_center"), I("pillar", 1, 1, "columns", 6),
                              I("banner", 1, 1, "face", 2, False), I("brazier", 1, 1, "corner", 2)]},
    "temple": {"kind": "room", "floor": "tile", "wall": "plaster", "doors": ("south",), "windows": 2, "runner": True,
               "items": [I("altar", 2, 1, "north_center"), I("pillar", 1, 1, "columns", 4), I("pew", 3, 1, "rows", 4),
                         I("candle", 1, 1, "face", 2, False)]},
    "dungeon_cell": {"kind": "room", "floor": "stone", "wall": "stone", "doors": ("north",), "windows": 1, "bars": True,
                     "dim": True, "items": [I("bed", 1, 2, "side"), I("bucket", 1, 1, "corner"),
                                            I("chains", 1, 1, "face", 1, False), I("torch", 1, 1, "face", 1, False)],
                     "tags": ["light:torch"]},
    "alchemist_shop": {"kind": "room", "floor": "planks", "wall": "stone", "doors": ("south",), "windows": 1,
                       "items": [I("shelf", 2, 1, "north", 3), I("cauldron", 1, 1, "center"), I("table", 2, 1, "free"),
                                 I("crystal", 1, 1, "corner", 2), I("candle", 1, 1, "face", 2, False),
                                 I("barrel", 1, 1, "side")]},
    "inn_bedroom": {"kind": "room", "floor": "planks", "wall": "plaster", "doors": ("south",), "windows": 2, "rug": True,
                    "items": [I("bed", 1, 2, "north"), I("cupboard", 1, 1, "north"), I("table", 2, 1, "free"),
                              I("chest", 1, 1, "corner"), I("candle", 1, 1, "face", 1, False),
                              I("painting", 1, 1, "face", 1, False)]},
    "kitchen": {"kind": "room", "floor": "tile", "wall": "brick", "doors": ("south", "east"), "windows": 2,
                "items": [I("hearth", 2, 1, "north"), I("cupboard", 1, 1, "north", 2), I("herbs", 1, 1, "north"),
                          I("table", 2, 1, "free"), I("cookpot", 1, 1, "free"), I("barrel", 1, 1, "corner", 2),
                          I("sacks", 1, 1, "side", 2), I("torch", 1, 1, "face", 1, False)]},
    "mage_tower": {"kind": "room", "floor": "tile", "wall": "stone", "doors": ("south",), "windows": 2, "rug": True,
                   "items": [I("bookwall", 3, 1, "north"), I("potion_shelf", 1, 1, "north", 2), I("lectern", 1, 1, "center"),
                             I("alembic", 1, 1, "free"), I("cauldron", 1, 1, "free"), I("scroll_rack", 1, 1, "side"),
                             I("crystal", 1, 1, "corner", 2), I("candle", 1, 1, "face", 2, False)]},
    "crypt": {"kind": "room", "floor": "stone", "wall": "stone", "doors": ("south",), "windows": 0, "dim": True,
              "tags": ["light:torch"], "items": [I("statue", 1, 1, "north_center"), I("sarcophagus", 1, 2, "rows", 6),
                                                 I("pillar", 1, 1, "columns", 4), I("candle", 1, 1, "face", 3, False)]},
    "sewer": {"kind": "room", "floor": "stone", "wall": "brick", "doors": ("west", "east"), "windows": 0, "channel": True,
              "dim": True, "tags": ["light:torch"], "items": [I("torch", 1, 1, "face", 2, False), I("barrel", 1, 1, "corner"),
                                                              I("pots", 1, 1, "side", 2), I("bones", 1, 1, "any", 3, False)]},
    "arena": {"kind": "room", "floor": "sand", "wall": "stone", "doors": ("west", "east"), "windows": 0,
              "items": [I("brazier", 1, 1, "corner", 4), I("banner", 1, 1, "face", 3, False), I("rack", 2, 1, "side", 2),
                        I("torch", 1, 1, "face", 2, False)]},
    "mine": {"kind": "cave", "floor": "rock", "wall": "cave", "patches": [("dirt", 0.64, 2.5)], "exits": ("west", "east"),
             "path": "dirt", "dim": True, "tags": ["light:torch"],
             "items": [I("torch", 1, 1, "face", 3, False), I("crystal", 1, 1, "any", 4), I("cart", 2, 1, "pathside"),
                       I("crate", 1, 1, "any", 2), I("beam", 1, 1, "any", 3), I("rock", 1, 1, "any", 3)]},
    "ship_deck": {"kind": "deck", "floor": "planks", "items": [I("mast", 1, 1, "center"), I("helm", 1, 1, "top"),
                                                               I("cannon", 2, 1, "shore", 4), I("barrel", 1, 1, "any", 3),
                                                               I("rope", 1, 1, "any", 2), I("crate", 1, 1, "any", 2),
                                                               I("lamp", 1, 1, "any", 2)]},
    "harbour": {"kind": "out", "floor": "cobble", "band": ("water", 5, "south"), "piers": 2, "exits": ("west", "east"),
                "path": "cobble", "items": [I("building", 4, 3, "back", 2), I("crate", 1, 1, "shore", 3),
                                            I("barrel", 1, 1, "shore", 3), I("rope", 1, 1, "shore", 2),
                                            I("boat", 2, 1, "shore", 2, False), I("lamp", 1, 1, "pathside", 2),
                                            I("cannon", 2, 1, "shore", 1)]},
    "market_street": {"kind": "out", "floor": "cobble", "patches": [("dirt", 0.8, 2)], "exits": ("west", "east"),
                      "path": "cobble", "path_w": 3,
                      "items": [I("building", 4, 3, "back", 3), I("stall", 2, 1, "pathside", 5), I("produce", 1, 1, "pathside", 4),
                                I("lamp", 1, 1, "pathside", 3), I("cart", 2, 1, "any"), I("barrel", 1, 1, "any", 2),
                                I("crate", 1, 1, "any", 2)]},
    "ruins": {"kind": "out", "floor": "grass", "wall": "stone", "patches": [("dirt", 0.68, 2.5), ("rock", 0.74, 2)],
              "ruin_walls": 6, "exits": ("west", "east"), "path": "dirt",
              "items": [I("pillar_broken", 1, 1, "any", 4), I("statue", 1, 1, "any"), I("rock", 1, 1, "any", 4),
                        I("bush", 1, 1, "any", 4), I("tree", 1, 1, "edge", 6)]},
    "farm": {"kind": "out", "floor": "grass", "patches": [("dirt", 0.76, 2)], "fields": 3, "exits": ("west", "east"),
             "path": "dirt", "items": [I("building", 4, 3, "back"), I("well", 1, 1, "pathside"), I("produce", 1, 1, "any", 4),
                                       I("cart", 2, 1, "pathside"), I("sacks", 1, 1, "any", 2), I("tree", 1, 1, "edge", 6),
                                       I("fence", 1, 1, "pathside", 4)]},
    "oasis": {"kind": "out", "floor": "sand", "pond": ("water", 3.2, "grass"), "exits": ("west", "east"),
              "items": [I("palm", 1, 1, "shore", 6), I("tent", 2, 2, "any"), I("rock", 1, 1, "any", 3),
                        I("bush", 1, 1, "any", 2)]},
    "jungle": {"kind": "out", "floor": "grass", "patches": [("mud", 0.64, 2.5), ("swamp", 0.78, 3)], "pal": {"grass": "#3d8a38"},
               "exits": ("west", "east"), "path": "mud",
               "items": [I("palm", 1, 1, "any", 8), I("tree", 1, 1, "edge", 16), I("bush", 1, 1, "any", 8),
                         I("flowers", 1, 1, "any", 4, False), I("mushroom", 1, 1, "any", 3, False)]},
    "mountain_pass": {"kind": "out", "floor": "grass", "patches": [("rock", 0.6, 2.5)], "cliffs": 0.56,
                      "exits": ("west", "east"), "path": "dirt",
                      "items": [I("pine", 1, 1, "edge", 8), I("rock", 1, 1, "any", 5), I("bush", 1, 1, "any", 3)]},
    "cave": {"kind": "cave", "floor": "dirt", "wall": "cave", "patches": [("mud", 0.62, 2.5), ("water", 0.8, 3)],
             "exits": ("west", "east"), "dim": True, "tags": ["light:torch"],
             "items": [I("rock", 1, 1, "any", 4), I("crystal", 1, 1, "any", 3), I("mushroom", 1, 1, "any", 3, False),
                       I("chest", 1, 1, "any"), I("torch", 1, 1, "face", 2, False)]},
    "forest_clearing": {"kind": "out", "floor": "grass", "patches": [("dirt", 0.7, 3)], "exits": ("west", "east"),
                        "path": "dirt", "items": [I("tree", 1, 1, "edge", 24), I("campfire", 1, 1, "center"),
                                                  I("bush", 1, 1, "any", 5), I("stump", 1, 1, "any", 2),
                                                  I("rock", 1, 1, "any", 2)]},
    "camp": {"kind": "out", "floor": "grass", "patches": [("dirt", 0.72, 3)], "exits": ("west", "east"), "path": "dirt",
             "items": [I("campfire", 1, 1, "center"), I("tree", 1, 1, "edge", 18), I("bush", 1, 1, "any", 3),
                       I("cart", 2, 1, "pathside"), I("rock", 1, 1, "any", 2)]},
    "road": {"kind": "out", "floor": "grass", "patches": [("dirt", 0.76, 2)], "exits": ("west", "east"), "path": "dirt",
             "path_w": 2, "items": [I("tree", 1, 1, "edge", 8), I("signpost", 1, 1, "pathside"),
                                    I("bush", 1, 1, "any", 4), I("rock", 1, 1, "any", 3)]},
    "beach": {"kind": "out", "floor": "sand", "band": ("water", 4), "patches": [("grass", 0.74, 2.5)],
              "exits": ("west", "east"), "items": [I("palm", 1, 1, "any", 4), I("rock", 1, 1, "shore", 3),
                                                   I("boat", 2, 1, "shore", 1, False), I("driftwood", 1, 1, "any", 2)]},
    "town_square": {"kind": "out", "floor": "cobble", "patches": [("dirt", 0.78, 2)], "exits": ("west", "east", "south"),
                    "path": "cobble", "items": [I("building", 4, 3, "back", 3), I("well", 2, 2, "center"),
                                                I("stall", 2, 1, "any", 3), I("lamp", 1, 1, "pathside", 4),
                                                I("barrel", 1, 1, "any", 2)]},
    "graveyard": {"kind": "out", "floor": "grass", "patches": [("dirt", 0.72, 2)], "exits": ("south", "north"),
                  "path": "dirt", "items": [I("mausoleum", 3, 2, "back"), I("grave", 1, 1, "grid", 14),
                                            I("tree", 1, 1, "edge", 5), I("lamp", 1, 1, "pathside")]},
    "swamp": {"kind": "out", "floor": "mud", "patches": [("swamp", 0.52, 3), ("grass", 0.72, 2)],
              "exits": ("west", "east"), "path": "mud", "items": [I("dead_tree", 1, 1, "any", 5),
                                                                 I("reeds", 1, 1, "shore", 6, False), I("log", 2, 1, "any")]},
    "snowfield": {"kind": "out", "floor": "snow", "patches": [("ice", 0.66, 3), ("rock", 0.76, 2)], "cliffs": 0.64,
                  "exits": ("west", "east"), "items": [I("pine", 1, 1, "edge", 14), I("rock", 1, 1, "any", 3)]},
    "volcano": {"kind": "out", "floor": "ash", "patches": [("lava", 0.62, 3), ("rock", 0.7, 2)], "cliffs": 0.68,
                "exits": ("west", "east"), "items": [I("rock", 1, 1, "any", 5), I("vent", 1, 1, "shore", 3, False)]},
}
PLACE_SYN = {"tavern": "tavern_room", "inn": "tavern_room", "forest": "forest_clearing", "clearing": "forest_clearing",
             "dungeon": "dungeon_cell", "cell": "dungeon_cell", "prison": "dungeon_cell", "jail": "dungeon_cell",
             "cavern": "cave", "path": "road", "shore": "beach", "coast": "beach", "square": "town_square",
             "town": "town_square", "market": "town_square", "throne": "throne_room", "hall": "throne_room",
             "study": "library", "cemetery": "graveyard", "bog": "swamp", "marsh": "swamp", "tundra": "snowfield",
             "volcanic": "volcano", "alchemist": "alchemist_shop", "apothecary": "alchemist_shop",
             "lab": "alchemist_shop", "campsite": "camp", "forest_camp": "camp", "inn_room": "inn_bedroom",
             "guest_room": "inn_bedroom", "galley": "kitchen", "tower": "mage_tower", "wizard_tower": "mage_tower",
             "tomb": "crypt", "catacomb": "crypt", "sewers": "sewer", "colosseum": "arena", "pit": "arena", "mines": "mine",
             "ship": "ship_deck", "deck": "ship_deck", "docks": "harbour", "harbor": "harbour", "port": "harbour",
             "pier": "harbour", "market_street": "market_street", "bazaar": "market_street", "ruin": "ruins",
             "farmstead": "farm", "desert": "oasis", "rainforest": "jungle", "mountains": "mountain_pass",
             "pass": "mountain_pass", "highlands": "mountain_pass", "store": "shop", "chapel": "temple", "church": "temple", "bedchamber": "bedroom"}


# ---------------------------------------------------------------- seeded noise

def _r(*k) -> float:
    """Seeded 0..1 (weapon._hash mixed by the murmur3 finaliser: neighbouring keys stay uncorrelated)."""
    h = W._hash(*(zlib.crc32(x.encode()) if isinstance(x, str) else x for x in k))
    h = ((h ^ (h >> 16)) * 0x85EBCA6B) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 0xC2B2AE35) & 0xFFFFFFFF
    return (h ^ (h >> 16)) / 4294967296


def _sm(t: float) -> float:
    return t * t * (3 - 2 * t)


def _lerp4(a, b, c, d, tx, ty):
    return a + (b - a) * tx + (c - a) * ty + (a - b - c + d) * tx * ty


_lat = lru_cache(maxsize=1 << 18)(lambda key, i, j: _r(key, i, j))


def _noise(x: float, y: float, cell: float, key: int) -> float:
    """World-space value noise, 0..1."""
    fx, fy = x / cell, y / cell
    ix, iy = math.floor(fx), math.floor(fy)
    return _lerp4(_lat(key, ix, iy), _lat(key, ix + 1, iy), _lat(key, ix, iy + 1), _lat(key, ix + 1, iy + 1),
                  _sm(fx - ix), _sm(fy - iy))


def _tnoise(x: int, y: int, cell: int, key: int, v: int) -> float:
    """Tile-periodic value noise; lattice points on the tile border ignore the variant, so variants meet seamlessly."""
    n = TS // cell
    fx, fy = x / cell, y / cell
    ix, iy = math.floor(fx), math.floor(fy)

    def lat(i, j):
        i, j = i % n, j % n
        return _r(key, i, j, v if i and j else 7777)
    return _lerp4(lat(ix, iy), lat(ix + 1, iy), lat(ix, iy + 1), lat(ix + 1, iy + 1), _sm(fx - ix), _sm(fy - iy))


def _keep(x: int, y: int, f: float) -> bool:
    return BAYER[(y & 3) * 4 + (x & 3)] < f * 16


def _dith(x: int, y: int) -> float:
    return (BAYER[(y & 3) * 4 + (x & 3)] - 7.5) / 16


# ---------------------------------------------------------------- terrain textures (tone grids)

def _put(g, x, y, t):
    g[y % TS][x % TS] = t


def _stamp(g, x, y, rows):
    for j, row in enumerate(rows):
        for i, ch in enumerate(row):
            if ch != ".":
                _put(g, x + i, y + j, int(ch))


def _blob(g, cx, cy, rx, ry, b):
    """A pebble / plate: lit top-left, dark bottom-right, contact shadow cast down-right."""
    for y in range(math.floor(cy - ry) - 1, math.ceil(cy + ry) + 2):
        for x in range(math.floor(cx - rx) - 1, math.ceil(cx + rx) + 2):
            dx, dy = (x + 0.5 - cx) / rx, (y + 0.5 - cy) / ry
            if dx * dx + dy * dy <= 1:
                s = dx + dy
                _put(g, x, y, min(4, b + 1) if s < -0.55 else max(0, b - 1) if s > 0.6 else b)
            else:
                ex, ey = (x - 0.5 - cx) / rx, (y - 0.5 - cy) / ry
                if ex * ex + ey * ey <= 1:
                    _put(g, x, y, max(0, min(4, g[y % TS][x % TS]) - 1))


def _patch(v, key, base, *_):
    return [[base] * TS for _ in range(TS)]       # flat: the patches are laid in world space (_pdelta / _block)


# ---------------------------------------------------------------- macro tables (speed): world patterns that repeat
# only every MP px, so 32 px blocks are cached per (terrain, variant, frame, palette, macro offset)

MP = 128


@lru_cache(maxsize=None)
def _ptile(key: int, cell: int) -> tuple:
    """MP x MP periodic value noise (cell divides MP), 0..1, row-major; index ((y & 127) << 7) | (x & 127)."""
    n = MP // cell
    lat = [[_r(key, i, j) for i in range(n)] for j in range(n)]
    out = []
    for y in range(MP):
        iy, ty = y // cell, _sm(y % cell / cell)
        r0, r1 = lat[iy % n], lat[(iy + 1) % n]
        for x in range(MP):
            ix, tx = x // cell, _sm(x % cell / cell)
            out.append(_lerp4(r0[ix % n], r0[(ix + 1) % n], r1[ix % n], r1[(ix + 1) % n], tx, ty))
    return tuple(out)


@lru_cache(maxsize=None)
def _edge_tab() -> tuple:
    """Edge wobble for soft transitions: a long wave (breaks edges away from the tile grid) + a short fringe."""
    return tuple((p - 0.5) * 0.8 + (q - 0.5) * 0.3 for p, q in zip(_ptile(91, 32), _ptile(92, 8)))


@lru_cache(maxsize=None)
def _pdelta(name: str, t: int = 0) -> tuple:
    """World patches: -1 / 0 / +1 on the base tone (dithered edges), periodic in MP."""
    base, cell, lo, hi = PATCH[name]
    a, b = _ptile(PRIO[name] + 900, cell), _ptile(PRIO[name] + 920, 8)
    out = []
    for i in range(MP * MP):
        n = a[i] * 0.8 + b[i] * 0.2 + _dith(i & 127, i >> 7) * 0.16
        if name == "lava":
            n += 0.06 * math.sin(2 * math.pi * t / 4 + b[i] * 6)
        out.append((n > hi) - (n < lo))
    return tuple(out)


@lru_cache(maxsize=16384)
def _block(name: str, v: int, t: int, pal: tuple, bx: int, by: int) -> tuple:
    """32 x 32 colours of a terrain tile: texture + world patches at macro offset (bx, by)."""
    tex = _tex(name, v, t)
    if name not in PATCH:
        return tuple(tuple(pal[k] for k in row) for row in tex)
    base, d = PATCH[name][0], _pdelta(name, t % FRAMES.get(name, 1))
    return tuple(tuple(pal[k + d[(((by + y) & 127) << 7) | ((bx + x) & 127)] if k == base else k]
                       for x, k in enumerate(row)) for y, row in enumerate(tex))


def _crack(g, x, y, n, R, k, t=1, lit=None):
    for i in range(n):
        _put(g, x, y, t)
        if lit is not None:
            _put(g, x + 1, y, lit)
        d = R(k, i)
        x += 1 if d < 0.35 else -1 if d < 0.6 else 0
        y += 1 if d > 0.25 else 0


TUFTS = (("3...3", ".3.3.", ".1.1."), ("4..", "3.4", "1.3", "..1"), (".4.", "3.3", "1.1"), ("4.4", "3.3"))


def _grass(v, t, R):
    g = _patch(v, 1, 2)
    for i in range(6 + int(R(0) * 6)):
        _stamp(g, 2 + int(R(1, i) * 25), 2 + int(R(2, i) * 25), TUFTS[int(R(3, i) * len(TUFTS))])
    if v % 3 == 2:                                                  # every third variant flowers
        for i in range(2 + int(R(4) * 3)):
            _stamp(g, 3 + int(R(5, i) * 25), 3 + int(R(6, i) * 25), ("5.", "1.") if R(7, i) < 0.5 else (".6", "61"))
    return g


def _dirt(v, t, R):
    g = _patch(v, 2, 2)
    for i in range(14):
        _put(g, int(R(1, i) * TS), int(R(2, i) * TS), 1 if R(3, i) < 0.6 else 3)
    for i in range(1 + int(R(4) * 3)):
        _blob(g, 5 + R(5, i) * 22, 5 + R(6, i) * 22, 1.3 + R(7, i) * 1.3, 1.0 + R(8, i) * 0.8, 3)
    return g


def _sand(v, t, R):
    g = _patch(v, 3, 3, 16, 0.25)
    for k in range(4):
        a, b = (R(1, k) - 0.5) * 4, (R(2, k) - 0.5) * 3
        for x in range(TS):
            if _tnoise(x, k * 8, 8, 4, v) < 0.5:
                continue
            y = k * 8 + 4 + round(a * math.sin(math.pi * x / TS) + b * math.sin(2 * math.pi * x / TS))
            _put(g, x, y, 4)
            _put(g, x, y + 1, 2)
    for i in range(8):
        _put(g, int(R(3, i) * TS), int(R(4, i) * TS), 1 if i % 3 else 5)
    return g


def _slabs(g, y0, y1, xs, R, key, rnd=False):
    for a, (x0, x1) in enumerate(zip(xs, xs[1:])):
        b = 2 + (R(key, a) > 0.7) - (R(key + 1, a) < 0.2)
        for y in range(y0, y1):
            for x in range(x0, x1):
                if x == x0 or y == y0 or (rnd and (x in (x0 + 1, x1 - 1)) and (y in (y0 + 1, y1 - 1))):
                    t = 0
                elif y == y0 + 1 or x == x0 + 1:
                    t = b + 1
                elif y == y1 - 1 or x == x1 - 1:
                    t = b - 1
                else:
                    t = b - (R(key + 2, x, y) > 0.92) + (R(key + 3, x, y) > 0.96)
                _put(g, x, y, max(0, min(4, t)))


def _stone(v, t, R):
    g = [[2] * TS for _ in range(TS)]
    ys = (0, 12 + int(R(0) * 9), TS)
    for r in range(2):
        c1 = 9 + int(R(1, r) * 14)
        xs = [0, c1, TS]
        if R(2, r) > 0.5 and c1 <= 17:
            xs.insert(2, c1 + 7 + int(R(3, r) * (25 - c1 - 7)))
        _slabs(g, ys[r], ys[r + 1], xs, R, 10 * (r + 1))
    if R(5) > 0.5:
        _crack(g, 6 + int(R(6) * 18), 4 + int(R(7) * 18), 6, R, 8, 0)
    return g


def _cuts(a, b, R, *k):
    e = [a]
    while b - e[-1] > 10:
        e.append(e[-1] + 6 + int(R(*k, len(e)) * 5))
    if b - e[-1] < 5 and len(e) > 1:
        e.pop()
    return e + [b]


def _cobble(v, t, R):
    g = [[0] * TS for _ in range(TS)]
    fixed = lambda *k: _r(zlib.crc32(b"cobble"), 7777, *k)   # noqa: E731 - the stone across the tile border
    for r in range(4):
        y0 = r * 8
        if r % 2:
            _slabs(g, y0, y0 + 8, [-4, 4], fixed, 40 + r, True)
            _slabs(g, y0, y0 + 8, _cuts(4, 28, R, 30, r), R, 50 + r * 4, True)
        else:
            _slabs(g, y0, y0 + 8, _cuts(0, 32, R, 30, r), R, 50 + r * 4, True)
    return g


def _planks(v, t, R):
    g = [[2] * TS for _ in range(TS)]
    for k in range(4):
        y0 = k * 8
        for x in range(TS):
            g[y0][x], g[y0 + 6][x], g[y0 + 7][x] = 3, 1, 0
        for i in range(2 + int(R(1, k) * 2)):                       # grain
            y, x, n = y0 + 2 + int(R(2, k, i) * 4), int(R(3, k, i) * TS), 4 + int(R(4, k, i) * 9)
            for j in range(n):
                _put(g, x + j, y, 1)
        if R(5, k) < 0.75:                                          # a butt joint with nails
            x = 3 + int(R(6, k) * 26)
            for y in range(y0, y0 + 7):
                _put(g, x, y, 0)
                _put(g, x + 1, y, 3)
            for dx in (-2, 3):
                _put(g, x + dx, y0 + 2, 0)
                _put(g, x + dx, y0 + 4, 0)
        if R(7, k) < 0.2:                                           # knot
            x = 4 + int(R(8, k) * 24)
            _stamp(g, x, y0 + 2, (".1.", "101", ".1."))
    return g


def _tile(v, t, R):
    g = []
    for y in range(TS):
        row = []
        for x in range(TS):
            u, w = x % 16, y % 16
            row.append(1 if u == 0 or w == 0 else 4 if u == 1 or w == 1 else 2 if u == 15 or w == 15
                       else 3 - (R(1, x, y) > 0.95))
        g.append(row)
    if R(2) < 0.5:                                                  # a chipped corner
        sx, sy = 16 * int(R(3) * 2), 16 * int(R(4) * 2)
        _stamp(g, sx + 1, sy + 1, ("12", "2."))
    if R(5) < 0.35:
        _crack(g, 4 + int(R(6) * 6) + 16 * int(R(7) * 2), 3 + 16 * int(R(8) * 2), 7, R, 9, 2)
    return g


def _carpet(v, t, R):
    g = []
    for y in range(TS):
        row = []
        for x in range(TS):
            d = abs(x % 16 - 8) + abs(y % 16 - 8)
            tone = {0: 6, 3: 4, 6: 5}.get(d, 1 if d >= 14 else 2)
            if tone == 2 and _tnoise(x, y, 8, 12, v) > 0.7 and _keep(x, y, 0.5):
                tone = 3                                            # worn pile
            row.append(tone)
        g.append(row)
    return g


def _snow(v, t, R):
    g = _patch(v, 6, 3, 16, 0.3, 0.33, 0.67)
    for k in range(3):
        a = (R(1, k) - 0.5) * 6
        for x in range(TS):
            if _tnoise(x, k * 11, 8, 13, v) < 0.6:
                continue
            y = k * 11 + 5 + round(a * math.sin(math.pi * x / TS))
            _put(g, x, y, 4)
            _put(g, x, y + 1, 2)
    for i in range(5):
        _put(g, 2 + int(R(2, i) * 28), 2 + int(R(3, i) * 28), 6)
    return g


def _ice(v, t, R):
    g = _patch(v, 7, 3, 16, 0.25)
    for i in range(1 + v % 2):                                      # shine streaks
        x, y = 4 + int(R(8, i) * 14), 12 + int(R(9, i) * 14)
        for j in range(5 + int(R(10, i) * 6)):
            _put(g, x + j, y - j, 4)
            if j % 3:
                _put(g, x + j + 1, y - j, 4)
    for i in range(1 + int(R(1) * 2)):
        _crack(g, 6 + int(R(2, i) * 16), 5 + int(R(3, i) * 14), 7, R, 4 + i, 1, 4)
    return g


def _mud(v, t, R):
    g = _patch(v, 8, 2, 8, 0.25)
    for i in range(1 + int(R(1) * 2)):                              # puddles reflecting the sky
        cx, cy, rx, ry = 8 + R(2, i) * 16, 8 + R(3, i) * 16, 3 + R(4, i) * 3, 2 + R(5, i) * 1.5
        for y in range(math.floor(cy - ry), math.ceil(cy + ry) + 1):
            for x in range(math.floor(cx - rx), math.ceil(cx + rx) + 1):
                if ((x + 0.5 - cx) / rx) ** 2 + ((y + 0.5 - cy) / ry) ** 2 <= 1:
                    _put(g, x, y, 1)
        for j in range(max(1, int(rx) - 1)):
            _put(g, int(cx - rx / 2) + j, int(cy - ry / 2), 4)
    for i in range(10):
        _put(g, int(R(6, i) * TS), int(R(7, i) * TS), 0 if i % 2 else 3)
    return g


def _water(v, t, R):
    g = _patch(v, 9, 2, 16, 0.25, 0.3, 2.0)
    for i in range(5 + int(R(0) * 3)):
        x, y, n, ph = 4 + int(R(1, i) * 20), 3 + int(R(2, i) * 26), 3 + int(R(3, i) * 4), R(4, i)
        s = math.sin(2 * math.pi * (t / 4 + ph))
        x += round(1.4 * s)
        for j in range(n):
            _put(g, x + j, y, 3)
        for j in range(1, n - 1):
            _put(g, x + j, y + 1, 1)
        if s > 0.2:
            _put(g, x + n // 2, y, 4)
    for i in range(3):
        if (t + int(R(5, i) * 4)) % 4 == 0:
            _put(g, 3 + int(R(6, i) * 26), 3 + int(R(7, i) * 26), 4)
    return g


def _lava(v, t, R):
    g = [[2] * TS for _ in range(TS)]
    crust = set()
    for i in range(3 + int(R(1) * 3)):
        cx, cy, rx, ry = 6 + R(2, i) * 20, 6 + R(3, i) * 20, 2.5 + R(4, i) * 3, 2 + R(5, i) * 2
        for y in range(math.floor(cy - ry), math.ceil(cy + ry) + 1):
            for x in range(math.floor(cx - rx), math.ceil(cx + rx) + 1):
                dx, dy = (x + 0.5 - cx) / rx, (y + 0.5 - cy) / ry
                if dx * dx + dy * dy <= 1:
                    crust.add((x % TS, y % TS))
                    _put(g, x, y, 1 if dx + dy < -0.5 else 0)
    for (x, y) in list(crust):
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if (nx % TS, ny % TS) not in crust:
                _put(g, nx, ny, 4 if (t + nx + ny) % 4 == 0 else 3)
    bx, by, bt = 4 + int(R(6) * 24), 4 + int(R(7) * 24), int(R(8) * 4)
    if (bx % TS, by % TS) not in crust:
        if t == bt:
            _stamp(g, bx - 1, by - 1, (".4.", "424", ".4."))
        elif t == (bt + 1) % 4:
            _put(g, bx, by, 4)
    return g


LILY = ("55.5", "5555", ".55.", ".00.")


REED = ("5.5.", "5.55", "5.5.", "35.5", "3.3.")


def _swamp(v, t, R):
    """Still bog water: a flat dark surface (so it reads as water, not as more ground), pale sheen streaks lying
    flat, scum bubbles, lily pads and reed clumps."""
    g = _patch(v, 10, 1)
    for i in range(3 + int(R(0) * 3)):                              # sheen: flat streaks, a bright core
        x, y, n = 2 + int(R(1, i) * 22), 2 + int(R(2, i) * 28), 4 + int(R(3, i) * 5)
        for j in range(n):
            _put(g, x + j, y, 3 if 0 < j < n - 1 else 2)
        _put(g, x + n // 2, y, 4)
    for i in range(2 + int(R(5) * 3)):                              # scum bubbles
        x, y = 2 + int(R(6, i) * 28), 2 + int(R(7, i) * 28)
        _stamp(g, x, y, (".2.", "2.2", ".2.") if R(8, i) < 0.5 else ("2", ))
    for i in range(int(R(9) * 3)):
        x, y = 3 + int(R(2, i, 1) * 24), 3 + int(R(3, i, 1) * 24)
        _stamp(g, x, y, LILY)
        if R(4, i) < 0.4:
            _put(g, x + 1, y + 1, 6)
    if v % 3 == 1:                                                  # reeds in every third variant
        _stamp(g, 4 + int(R(10) * 22), 4 + int(R(11) * 22), REED)
    return g


def _ash(v, t, R):
    g = _patch(v, 11, 2, 8, 0.25)
    for i in range(12):
        _put(g, int(R(1, i) * TS), int(R(2, i) * TS), 0 if i % 3 else 4)
    for i in range(int(R(3) * 3)):
        x, y = 3 + int(R(4, i) * 26), 3 + int(R(5, i) * 26)
        _put(g, x, y, 5)
        _put(g, x, y + 1, 6)
    return g


def _rock(v, t, R):
    g = _patch(v, 0, 2)
    for i in range(2 + int(R(1) * 2)):
        _crack(g, 4 + int(R(2, i) * 22), 3 + int(R(3, i) * 20), 6 + int(R(4, i) * 5), R, 5 + i, 0, 3)
    for i in range(2 + int(R(6) * 3)):
        _blob(g, 5 + R(7, i) * 22, 5 + R(8, i) * 22, 1.5 + R(9, i) * 2, 1.2 + R(10, i), 3)
    for i in range(10):
        _put(g, int(R(11, i) * TS), int(R(12, i) * TS), 1 if i % 2 else 3)
    return g


def _field(v, t, R):
    """Tilled rows (period 8: seamless), crops on the ridges with a few gaps."""
    g = [[(4, 3, 3, 2, 1, 1, 0, 2)[y % 8]] * TS for y in range(TS)]
    for y in range(0, TS, 8):
        for x in range(1, TS, 4):
            if R(1, x, y) > 0.2:
                _put(g, x, y + 1, 5)
                _put(g, x, y, 6)
                _put(g, x + 1, y + 1, 5)
    return g


TEX = {"rock": _rock, "field": _field, "grass": _grass, "dirt": _dirt, "sand": _sand, "stone": _stone, "cobble": _cobble, "planks": _planks,
       "tile": _tile, "carpet": _carpet, "snow": _snow, "ice": _ice, "mud": _mud, "water": _water, "lava": _lava,
       "swamp": _swamp, "ash": _ash}


@lru_cache(maxsize=None)
def _tex(name: str, v: int, t: int) -> tuple:
    kid = zlib.crc32(name.encode())
    g = TEX[name](v, t % FRAMES.get(name, 1), lambda *k: _r(kid, v, *k))
    return tuple(tuple(row) for row in g)


# ---------------------------------------------------------------- walls (face + cap tone functions)

def _face(m, x, ry, fh, s):
    """Tone of a wall face pixel: x (periodic in MP), ry = rows below the cap, fh = face height in px."""
    if m in ("stone", "brick"):
        rh, bw = (8, 16) if m == "stone" else (6, 12)
        r = ry // rh
        xx = x + (r & 1) * (bw // 2)
        u, v, b = xx % bw, ry % rh, (xx // bw) % (MP // bw)
        if u == 0 or v == rh - 1:
            return 0 if m == "stone" else 5
        base = 2 + (_r(s, 11, b, r) > 0.75) - (_r(s, 12, b, r) > 0.8)
        if v == 0 or u == 1:
            return min(4, base + 1)
        if v == rh - 2 or u == bw - 1:
            return base - 1
        return base - (_r(s, 13, x, ry) > 0.93)
    if m == "wood":
        if ry < 4:
            return 3 if ry == 1 else 1
        if ry >= fh - 5:
            return 3 if ry == fh - 5 else 1
        u = x % 8
        if u == 0:
            return 0
        if u == 1:
            return 3
        if u == 7:
            return 1
        return 1 if u in (3, 5) and _r(s, 21, x, ry // 3) > 0.75 else 2
    i = ((ry & 127) << 7) | ((x + s * 37) & 127)
    if m in ("cave", "cliff"):
        n = _ptile(31, 8)[i] * 0.65 + _ptile(32, 4)[i] * 0.35
        if m == "cliff":                                            # vertical strata + cracks
            n = n * 0.7 + _ptile(33, 16)[(x * 5 + s) & 127] * 0.3
            if (x + int(_ptile(34, 8)[i] * 6)) % 11 == 0:
                return 0
        tone = max(0, min(4, int(n * 4.4 + _dith(x, ry) * 0.6)))
        if ry < 3:
            tone = min(4, tone + 1)
        elif ry > fh * 0.65:
            tone = max(0, tone - 1)
        return tone
    if m == "hedge":
        tone = 1 + int(_ptile(41, 4)[i] * 2.6 + _dith(x, ry) * 0.5)
        if x % 3 == 0 and ry % 3 == 1 and _r(s, 42, x, ry) > 0.55:
            tone = 4
        if ry > fh - 6:
            tone = max(0, tone - 1)
        return max(0, min(4, tone))
    # plaster: smooth, a timber dado and a skirting board
    if ry >= fh - 6:
        return 6 if ry == fh - 6 else 5
    if ry == fh // 2:
        return 1
    return 3 - (_r(s, 51, x, ry) > 0.9) + (ry < 2)


def _cap(m, x, y, s):
    i = ((y & 127) << 7) | ((x + s * 37) & 127)
    if m == "hedge":
        return 2 + (_ptile(43, 4)[i] > 0.55) - (_ptile(44, 4)[i] < 0.3)
    if m in ("cave", "cliff"):
        return 1 if _ptile(35, 4)[i] + _dith(x, y) * 0.3 > 0.55 else 0
    if m == "wood":
        return 1 if y % 8 else 0
    if m == "plaster":
        return 2
    u, v = (x + ((y // 8) & 1) * 8) % 16, y % 8                    # stone / brick tops: blocks seen from above
    return 1 if u == 0 or v == 0 else 2


@lru_cache(maxsize=8192)
def _cap_row(m, x0, y, s):
    """32 cap tones from x0 on row y; _cap is 128-periodic so (x0, y, s) are taken mod 128."""
    return tuple(_cap(m, x0 + px, y, s) for px in range(TS))


def _door_tone(m, px, ry, fh):
    u = px - 15.5
    top = fh - 46 if fh > 40 else 4
    top_u = top + 10 - math.sqrt(max(0.0, 100 - u * u)) if m in ("stone", "brick", "plaster") else top
    if abs(u) < 10 and ry >= top_u:
        return 8 if ry >= fh - 4 else 7
    if abs(u) < 12 and ry >= top_u - 2:
        return 4 if u < 0 else 1
    return None


def _window_tone(px, ry, fh, bars):
    u = px - 15.5
    top, bot = (10, 32) if fh > 40 else (6, 22)
    au = abs(u)
    if au < 8 and top <= ry <= bot:
        if au > 6.5 or ry in (top, bot):
            return 0
        if bars:
            return 4 if px % 4 == 0 else 7
        if px in (15, 16) or ry == (top + bot) // 2:
            return 1
        return 11 if (px + ry) % 12 < 2 else 10 if ry < (top + bot) // 2 else 9
    if au < 9 and ry == bot + 1:
        return 4
    if au < 9 and ry == bot + 2:
        return 0
    return None


def _stair_tone(px, ry):
    """Stone steps cut into a cliff face: pale treads with a lit nosing, risers in shade, a dark line under each step,
    rock cheeks either side (lit left, shaded right)."""
    if px < 4:
        return 3 if px == 0 else 2 if px < 3 else 0
    if px > 27:
        return 0 if px == 28 else 1
    b = ry % 6
    return 6 if b == 0 else 4 if b == 1 else 2 if b < 4 else 1 if b == 4 else 0


@lru_cache(maxsize=8192)
def _face_block(m, xi, k, fhc, lft, rgt, door, win, bars, stairs, seed, pal):
    """One 32 x 32 face cell (colours) + the pixels that are passable (doorway / stairs: depth -1)."""
    fh, rows, holes = fhc * TS, [], []
    for py in range(TS):
        ry, row = (k - 1) * TS + py, []
        for px in range(TS):
            X = xi * TS + px
            tone = _stair_tone(px, ry) if stairs else _door_tone(m, px, ry, fh) if door else None
            if tone is None and win:
                tone = _window_tone(px, ry, fh, bars)
            if tone is None:
                tone = _face(m, X, ry, fh, seed)
                jag = int(_ptile(96, 8)[X & 127] * 6) if m in ORGANIC and k == 1 else 0
                if ry < jag:                                            # ragged top: the cap's rock spills over
                    tone = 0 if ry == jag - 1 else _cap(m, X, ry, seed)
                elif ry == 0:
                    tone = 0
                elif ry >= fh - 2 and tone < 5:
                    tone = max(0, tone - 1)
                if px == 0 and not lft and tone < 5:
                    tone = min(4, tone + 1)
                elif px == TS - 1 and not rgt and tone < 5:
                    tone = max(0, tone - 1)
            elif stairs or tone in (7, 8):
                holes.append((px, py))
            row.append(pal[tone])
        rows.append(tuple(row))
    return tuple(rows), tuple(holes)


def _faces(cap: dict, h: int) -> dict:
    """{(x, y): (material, k, cap_row)}: the k-th face row under every cap that has no cap below it."""
    out = {}
    for (x, y0), m in cap.items():
        if (x, y0 + 1) in cap:
            continue
        for k in range(1, FH[m] + 1):
            if y0 + k >= h or (x, y0 + k) in cap:
                break
            out[(x, y0 + k)] = (m, k, y0)
    return out


# ---------------------------------------------------------------- the renderer

def _render(L: dict, t: int = 0):
    """Layout -> (flat RGB list, flat depth list, faces). L: w, h, V ((h+1) x (w+1) vertex terrains), pal, seed, and
    optionally origin (world tile offset: chunks render seamlessly), cap {(x, y): material}, wpal, door / window
    {(x, cap_row)}, bars, side_window {cap cells}, bridge {(x, y): "h"|"v"}, stairs {face cells},
    cliff_top {(x, y): terrain of a raised plateau}."""
    w, h, V, seed = L["w"], L["h"], L["V"], L["seed"]
    gx, gy = L.get("origin", (0, 0))
    OX, OY = gx * TS + int(_r(seed, 3) * MP), gy * TS + int(_r(seed, 4) * MP)   # world px -> macro tables
    Wp, Hp = w * TS, h * TS
    names = sorted({n for row in V for n in row}, key=PRIO.get)     # index order == draw order
    tid = {n: i for i, n in enumerate(names)}
    pals = [L["pal"][n] for n in names]
    liquid = [n in LIQUID for n in names]
    hard = [n in HARD for n in names]
    lava, water, swamp, carpet = (tid.get(n, -1) for n in ("lava", "water", "swamp", "carpet"))
    vi = [[tid[n] for n in row] for row in V]
    edge = _edge_tab()
    own = bytearray(Wp * Hp)
    uni = [[-1] * w for _ in range(h)]
    sms = [_sm((p + 0.5) / TS) for p in range(TS)]
    for cy in range(h):
        for cx in range(w):
            a, b, c, d = vi[cy][cx], vi[cy][cx + 1], vi[cy + 1][cx], vi[cy + 1][cx + 1]
            if a == b == c == d:
                uni[cy][cx] = a
                row = bytes([a]) * TS
                for py in range(TS):
                    i = (cy * TS + py) * Wp + cx * TS
                    own[i:i + TS] = row
                continue
            ups, low = sorted({a, b, c, d})[1:], min(a, b, c, d)
            for py in range(TS):
                Y, sy, top = cy * TS + py, sms[py], py < 16
                er, i0, xo = ((Y + OY) & 127) << 7, Y * Wp + cx * TS, cx * TS + OX
                fs = []
                for T in ups:                                       # bilinear field as A + B * sx along the row
                    ia, ib, ic, id_ = a >= T, b >= T, c >= T, d >= T
                    fs.append((T, hard[T], ia + (ic - ia) * sy - 0.5, (ib - ia) + (ia - ib - ic + id_) * sy,
                               ((a if top else c) >= T, (b if top else d) >= T)))
                for px in range(TS):
                    o, sx, e = low, sms[px], edge[er | ((xo + px) & 127)]
                    for T, hd, A, B, q in fs:
                        if (q[px >= 16] if hd else A + B * sx + e > 0):
                            o = T
                    own[i0 + px] = o
    W2 = Wp + 4
    own2 = bytearray()
    for yy in range(-2, Hp + 2):
        s0 = min(max(yy, 0), Hp - 1) * Wp
        r = own[s0:s0 + Wp]
        own2 += r[:1] * 2 + r + r[-1:] * 2

    img = [None] * (Wp * Hp)
    for cy in range(h):
        for cx in range(w):
            T, rim = uni[cy][cx], range(TS)
            if T >= 0:                                                  # uniform cell: rims only reach 2 px in
                n = names[T]
                blk = _block(n, int(_r(seed, 77, cx + gx, cy + gy, PRIO[n]) * NV), t % FRAMES.get(n, 1), pals[T],
                             (cx * TS + OX) & 127, (cy * TS + OY) & 127)
                for py in range(TS):
                    i = (cy * TS + py) * Wp + cx * TS
                    img[i:i + TS] = blk[py]
                if all(uni[ny][nx] == T for ny in range(max(0, cy - 1), min(h, cy + 2))
                       for nx in range(max(0, cx - 1), min(w, cx + 2))):
                    continue
                rim = (0, 1, TS - 2, TS - 1)
            texs = {}
            for py in range(TS):
                Y = cy * TS + py
                pr = ((Y + OY) & 127) << 7
                for px in (range(TS) if py < 2 or py >= TS - 2 else rim):
                    X = cx * TS + px
                    i, j = Y * Wp + X, (Y + 2) * W2 + X + 2
                    o = own2[j]
                    tx = texs.get(o)
                    if tx is None:
                        n = names[o]
                        v_, f_ = int(_r(seed, 77, cx + gx, cy + gy, PRIO[n]) * NV), t % FRAMES.get(n, 1)
                        tx = texs[o] = (_tex(n, v_, f_), PATCH[n][0] if n in PATCH else -9,
                                        _pdelta(n, f_) if n in PATCH else None,
                                        _block(n, v_, f_, pals[o], (cx * TS + OX) & 127, (cy * TS + OY) & 127))
                    up, lf, rt, dn = own2[j - W2], own2[j - 1], own2[j + 1], own2[j + W2]
                    if up == lf == rt == dn == o and o != water and o != carpet:
                        img[i] = tx[3][py][px]                               # inside: the cached tile block
                        continue
                    tone = tx[0][py][px]
                    if tone == tx[1]:
                        tone += tx[2][pr | ((X + OX) & 127)]
                    hi, lo = max(up, lf, rt, dn) > o, min(up, lf, rt, dn) < o
                    if hi:
                        if liquid[o]:
                            tone = 3 if o == swamp else 4                       # foam / glowing lava rim
                        elif (up > o or lf > o) and tone < 5:
                            tone = max(0, tone - 1)                             # shadow cast down-right
                    elif o == water and max(own2[j - 2 * W2], own2[j - 2], own2[j + 2], own2[j + 2 * W2]) > o:
                        if (X + Y + t) % 3 == 0:
                            tone = 4                                            # broken outer foam line
                    if lo and not hi:
                        if lava in (up, lf, rt, dn):
                            tone = 0                                            # scorched shore
                        elif hard[o] or dn < o:
                            tone = 0                                            # lip of a raised edge
                        elif rt < o:
                            tone = 1
                        elif tone < 5:
                            tone = min(4, tone + 1)                             # lit top-left edge
                    elif o == carpet and min(own2[j - 2 * W2], own2[j - 2], own2[j + 2], own2[j + 2 * W2]) < o:
                        tone = 5                                                # gold trim
                    img[i] = pals[o][tone]

    for (x, y), ori in L.get("bridge", {}).items():
        _bridge(img, Wp, x, y, ori, L.get("wpal", WPAL)["wood"])
    depth = [-1] * (Wp * Hp)
    cap = L.get("cap", {})
    if not cap:
        return img, depth, {}
    faces = _faces(cap, h)
    wpal = {m: tuple(L["wpal"][m]) + EXTRA for m in set(cap.values())}
    J = _ptile(95, 8)
    capm = bytearray(Wp * Hp)
    for (x, y), m in cap.items():
        opn = [0 < x and (x - 1, y) not in cap and (x - 1, y) not in faces,
               x < w - 1 and (x + 1, y) not in cap and (x + 1, y) not in faces,
               0 < y and (x, y - 1) not in cap and (x, y - 1) not in faces,
               y < h - 1 and (x, y + 1) not in cap and (x, y + 1) not in faces]
        jag = m in ORGANIC and any(opn)
        for py in range(TS):
            Y, i0 = y * TS + py, (y * TS + py) * Wp + x * TS
            if not jag:
                capm[i0:i0 + TS] = b"\x01" * TS
                continue
            for px in range(TS):
                X = x * TS + px
                if not ((opn[0] and px < 1 + int(J[(((Y + OY) & 127) << 7) | ((x * 7) & 127)] * 4)) or
                        (opn[1] and TS - 1 - px < 1 + int(J[(((Y + OY) & 127) << 7) | ((x * 7 + 61) & 127)] * 4)) or
                        (opn[2] and py < 1 + int(J[((y * 7 & 127) << 7) | ((X + OX) & 127)] * 4)) or
                        (opn[3] and TS - 1 - py < 1 + int(J[(((y * 7 + 61) & 127) << 7) | ((X + OX) & 127)] * 4))):
                    capm[i0 + px] = 1
    C2 = bytearray(b"\x01" * (2 * W2))
    for y in range(Hp):
        C2 += b"\x01\x01" + capm[y * Wp:(y + 1) * Wp] + b"\x01\x01"
    C2 += b"\x01" * (2 * W2)

    stairs, doors, wins, bars = L.get("stairs", ()), L.get("door", ()), L.get("window", ()), bool(L.get("bars"))
    for (x, y), (m, k, y0) in faces.items():
        rows, holes = _face_block(m, (x + gx) & 3, k, FH[m], (x - 1, y) in faces, (x + 1, y) in faces, (x, y0) in doors,
                                  (x, y0) in wins, bars, (x, y) in stairs, seed, wpal[m])
        z = (y0 + FH[m] + 1) * TS
        for py in range(TS):
            i = (y * TS + py) * Wp + x * TS
            img[i:i + TS] = rows[py]
            depth[i:i + TS] = [z] * TS
        for (px, py) in holes:
            depth[(y * TS + py) * Wp + x * TS + px] = -1
    for (x, y), (m, k, y0) in faces.items():                           # cliffs cast a ragged shadow on the ground
        if m == "cliff" and k == FH[m] and y + 1 < h and (x, y + 1) not in cap and (x, y + 1) not in faces:
            for px in range(TS):
                X = x * TS + px
                d = 3 + int(J[((X + OX) & 127)] * 4)
                for py in range(d):
                    i = ((y + 1) * TS + py) * Wp + X
                    c = img[i]
                    img[i] = (c[0] * 5 // 8, c[1] * 5 // 8, c[2] * 3 // 4)
    side, ctop = L.get("side_window", ()), L.get("cliff_top", {})
    for (x, y), m in cap.items():
        pal, cliff = wpal[m], m == "cliff"
        z = -1 if cliff else (y + FH[m] + 1) * TS
        lip = y == h - 1 and not cliff                                  # the bottom wall shows its front edge
        if cliff:
            tn = ctop.get((x, y), "grass")
            tp = L["pal"][tn]
            tpal = (tp[1], tp[2], tp[3], tp[4], tp[4]) + tuple(tp[5:])      # a plateau top: one tone lighter
            blk = _block(tn, int(_r(seed, 77, x + gx, y + gy, PRIO[tn]) * NV), t % FRAMES.get(tn, 1), tpal,
                         (x * TS + OX) & 127, (y * TS + OY) & 127)
        inner = not lip and (x, y) not in side and all(
            (x + dx, y + dy) in cap or not (0 <= x + dx < w and 0 <= y + dy < h) for dx in (-1, 0, 1) for dy in (-1, 0, 1))
        for py in range(TS):
            Y = y * TS + py
            i0, j0 = Y * Wp + x * TS, (Y + 2) * W2 + x * TS + 2
            if inner:                                                    # no edge within reach: plain fill
                img[i0:i0 + TS] = blk[py] if cliff else [pal[k] for k in _cap_row(m, x * TS & 127, Y & 127, seed & 127)]
                depth[i0:i0 + TS] = [z] * TS
                continue
            pxs = range(TS)
            if 6 <= py < 24 and (x, y) not in side:                    # jag + edge tones stay within 6 px of the rim
                img[i0 + 6:i0 + 26] = blk[py][6:26] if cliff else                     [pal[k] for k in _cap_row(m, x * TS & 127, Y & 127, seed & 127)[6:26]]
                depth[i0 + 6:i0 + 26] = [z] * 20
                pxs = (0, 1, 2, 3, 4, 5, 26, 27, 28, 29, 30, 31)
            for px in pxs:
                i, j = i0 + px, j0 + px
                if not capm[i]:
                    continue
                X = x * TS + px
                if lip and py >= 24:
                    tone = 0 if py == 24 else _face(m, X, FH[m] * TS - 32 + py, FH[m] * TS, seed)
                elif not (C2[j - 1] and C2[j + 1] and C2[j - W2] and C2[j + W2] and C2[j - W2 - 1] and C2[j - W2 + 1]
                          and C2[j + W2 - 1] and C2[j + W2 + 1]):
                    tone = 0
                elif not C2[j - 2 * W2] or not C2[j - 2]:
                    tone = -3
                elif not C2[j + 2 * W2] or not C2[j + 2]:
                    tone = -1
                else:
                    tone = None
                if (x, y) in side and abs(px - 15.5) < 5 and 5 <= py <= 26:   # a window in a side wall
                    tone = 0 if abs(px - 15.5) > 3.6 or py in (5, 26) else 1 if py == 15 else \
                        11 if (px + py) % 9 < 2 else 10 if py < 15 else 9
                if cliff:
                    img[i] = tp[0] if tone == 0 else tpal[1] if tone == -1 else tpal[4] if tone == -3 else blk[py][px]
                elif tone is None:
                    img[i] = pal[_cap_row(m, x * TS & 127, Y & 127, seed & 127)[px]]
                else:
                    img[i] = pal[-tone if tone < 0 else tone]
                depth[i] = z
    return img, depth, faces


def _bridge(img, Wp, x, y, ori, pal):
    """Plank bridge cell: boards across the way, lit rail + posts on the far side, dark rail and underside near."""
    for py in range(TS):
        for px in range(TS):
            along, across = (x * TS + px, py) if ori == "h" else (y * TS + py, px)
            if across == 0 or across == 31:
                continue
            if across in (1, 2) or across in (28, 29):
                post = along % 16 in (0, 1)
                tone = (4 if across == 1 else 3) if across < 3 else (2 if across == 28 else 1)
                if post:
                    tone = 4 if along % 16 == 0 else 1
            elif across == 30:
                tone = 0
            else:
                b = along % 6
                tone = 0 if b == 0 else 3 if b == 1 else 1 if across in (6, 25) and b == 3 else 2
            img[(y * TS + py) * Wp + x * TS + px] = pal[tone]


def _rows(img, Wp, Hp):
    rgba = {c: (*c, 255) for c in set(img)}
    return [[rgba[c] for c in img[y * Wp:(y + 1) * Wp]] for y in range(Hp)]


# ---------------------------------------------------------------- tiles API

def _ramp5(c: str) -> list:
    c = W.NAMED.get(c, c)
    if not c.startswith("#"):
        return [tuple(x) for x in W.ramp(c)[1:6]]
    h, s, v = colorsys.rgb_to_hsv(*(int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)))
    out = []
    for vm, sm, dh in ((0.45, 1.1, -0.035), (0.68, 1.05, -0.018), (1.0, 1.0, 0.0), (1.2, 0.88, 0.015), (1.4, 0.7, 0.03)):
        out.append(tuple(round(255 * x) for x in colorsys.hsv_to_rgb((h + dh) % 1, min(1, s * sm), min(1, v * vm))))
    return out


def _is_col(c: str) -> bool:
    return (c.startswith("#") and len(c) == 7 and all(ch in "0123456789abcdef" for ch in c[1:])) or c in W.NAMED


def _recol(pal: tuple, col: str | None) -> tuple:
    return pal if not col else tuple(_ramp5(col)) + pal[5:]


def tile(terrain: str, variant: int = 0, t: int = 0, color: str | None = None) -> list:
    """One 32 x 32 RGBA terrain tile (variant 0..NV-1, frame t for water / lava, optional recolour)."""
    v = variant % NV
    blk = _block(terrain, v, t % FRAMES.get(terrain, 1), _recol(PAL[terrain], color), (v * 32) & 127, (v * 64) & 127)
    return [[(*c, 255) for c in row] for row in blk]


def transition(lower: str, upper: str, mask: int, t: int = 0, seed: int = 0) -> list:
    """One 32 x 32 autotile: mask bits = corners covered by `upper` (1 TL, 2 TR, 4 BL, 8 BR); 0..15 = the 16-mask."""
    c = [upper if mask & b else lower for b in (1, 2, 4, 8)]
    L = {"w": 1, "h": 1, "V": [[c[0], c[1]], [c[2], c[3]]], "pal": PAL, "seed": seed}
    return _rows(_render(L, t)[0], TS, TS)


# ---------------------------------------------------------------- tags

def build(tags: list[str]) -> dict:
    """Tags -> scene spec {place, floor, wall, time, weather, mood, light, seed, recolor, wrecolor, report}."""
    sp = {"place": None, "floor": None, "wall": None, "time": None, "weather": None, "mood": None, "light": None,
          "seed": None, "recolor": {}, "wrecolor": {}}
    used, ignored = [], []
    for tag in tags:
        key, sep, val = tag.strip().lower().partition(":")
        if not sep:
            key, val = "", key
        val = val.strip().replace(" ", "_")
        parts = val.split(":")
        ok = False
        if not key:
            for k, table, syn in (("place", PLACES, PLACE_SYN), ("time", TIME, {}), ("weather", WEATHER, {}),
                                  ("mood", MOOD, {})):
                if val in table or val in syn:
                    sp[k], ok = syn.get(val, val), True
                    break
        elif key == "place":
            v = PLACE_SYN.get(val, val)
            if v in PLACES:
                sp["place"], ok = v, True
        elif key in ("floor", "ground", "terrain") and len(parts) <= 2:
            ter, col = TER_SYN.get(parts[0], parts[0]), parts[1] if len(parts) > 1 else None
            if key != "terrain" and col is None and _is_col(ter) and ter not in PRIO:
                ter, col = None, ter                                   # floor:#hex = recolour the place's floor
            if (ter is None or ter in PRIO) and (col is None or _is_col(col)) and not (key == "terrain" and not (ter and col)):
                ok = True
                if key != "terrain" and ter:
                    sp["floor"] = ter
                if col:
                    sp["recolor"][ter or "<floor>"] = col
        elif key == "wall" and len(parts) <= 2:
            m, col = WALL_SYN.get(parts[0], parts[0]), parts[1] if len(parts) > 1 else None
            if col is None and _is_col(m) and m not in WPAL:
                m, col = None, m
            if (m is None or m in WPAL) and (col is None or _is_col(col)):
                ok = True
                if m:
                    sp["wall"] = m
                if col:
                    sp["wrecolor"][m or "<wall>"] = col
        elif key == "time" and val in TIME or key == "weather" and val in WEATHER:
            sp[key], ok = val, True
        elif key == "mood" and (val in MOOD or _is_col(val)):
            sp["mood"], ok = val, True
        elif key == "light" and val in ("torch", "none"):
            sp["light"], ok = val, True
        elif key == "seed" and val.isdigit():
            sp["seed"], ok = int(val), True
        (used if ok else ignored).append(tag)
    sp["report"] = {"used": used, "ignored": ignored}
    return sp


def taxonomy() -> dict:
    """The tag list an AI is given."""
    return {"place": sorted(PLACES), "floor": list(ORDER) + ["<terrain>:<colour>"], "wall": sorted(WPAL) + ["<material>:<colour>"],
            "terrain": ["<terrain>:<colour> (recolour wherever it appears)"], "time": list(TIME), "weather": list(WEATHER),
            "mood": sorted(MOOD) + ["<colour>"], "light": ["torch", "none"], "seed": ["<integer>"],
            "colour": ["#rrggbb"] + sorted(k for k, v in W.NAMED.items())}


# ---------------------------------------------------------------- scene layouts

def _reach(walk, start) -> set:
    h, w = len(walk), len(walk[0])
    seen, st = {start}, [start]
    while st:
        x, y = st.pop()
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < w and 0 <= ny < h and walk[ny][nx] and (nx, ny) not in seen:
                seen.add((nx, ny))
                st.append((nx, ny))
    return seen


def _curve(a, b, R, k, w, h) -> list:
    """Cells of a smooth curving way from a to b: a sine bow + a smaller S, 4-connected, kept inside the map."""
    (ax, ay), (bx, by) = a, b
    ln = max(1.0, math.hypot(bx - ax, by - ay))
    nx, ny = -(by - ay) / ln, (bx - ax) / ln
    amp, amp2 = (R(k, 1) - 0.5) * ln * 0.3, (R(k, 2) - 0.5) * 3
    out, prev = [], None
    steps = int(ln * 4) + 1
    for i in range(steps + 1):
        s = i / steps
        off = (amp * math.sin(math.pi * s) + amp2 * math.sin(2 * math.pi * s)) * math.sin(math.pi * s)
        c = (min(w - 1, max(0, round(ax + (bx - ax) * s + nx * off))), min(h - 1, max(0, round(ay + (by - ay) * s + ny * off))))
        if prev is not None and c != prev:
            if c[0] != prev[0] and c[1] != prev[1]:
                out.append((c[0], prev[1]))
            out.append(c)
        elif prev is None:
            out.append(c)
        prev = c
    return out


def _straight_bridges(cells: list, wet, w: int, h: int) -> list:
    """A way (ordered cells) that crosses water in a straight span: each wet run between two dry cells a, b becomes one
    straight row (or column) of bridge, joined to a and b by short dry jogs. Kept as is when no straight span fits."""
    out, i, n = list(cells), 0, len(cells)
    while i < len(out):
        if not wet(out[i]) or i == 0:
            i += 1
            continue
        j = i
        while j < len(out) and wet(out[j]):
            j += 1
        if j >= len(out):
            break
        (ax, ay), (bx, by) = out[i - 1], out[j]
        horiz = abs(bx - ax) >= abs(by - ay)
        best = None
        lo, hi = (min(ay, by), max(ay, by)) if horiz else (min(ax, bx), max(ax, bx))
        mid = (lo + hi) / 2
        for r in sorted(range(lo - 2, hi + 3), key=lambda r: (abs(r - mid), r)):
            if horiz:
                j1 = [(ax, y) for y in range(ay, r, 1 if r > ay else -1)][1:] + [(ax, r)] if r != ay else []
                run = [(x, r) for x in range(ax, bx, 1 if bx > ax else -1)][1:] + [(bx, r)]
                j2 = [(bx, y) for y in range(r, by, 1 if by > r else -1)][1:] if r != by else []
            else:
                j1 = [(x, ay) for x in range(ax, r, 1 if r > ax else -1)][1:] + [(r, ay)] if r != ax else []
                run = [(r, y) for y in range(ay, by, 1 if by > ay else -1)][1:] + [(r, by)]
                j2 = [(x, by) for x in range(r, bx, 1 if bx > r else -1)][1:] if r != bx else []
            flags = [wet(c) for c in run]
            span = [k for k, f in enumerate(flags) if f]
            if any(not (0 <= x < w and 0 <= y < h) for x, y in j1 + run + j2):
                continue
            if any(wet(c) for c in j1 + j2) or (span and flags[span[0]:span[-1] + 1].count(False)):
                continue                                            # dry jogs + one unbroken wet span (or none)
            best = j1 + run + j2
            break
        if best is None:
            i = j
            continue
        out[i:j] = [c for c in best if c != out[j]]
        i += len(best)
    seen, res = set(), []
    for c in out:
        if c not in seen:
            seen.add(c)
            res.append(c)
    return res


def _edge_cell(side, w, h, R, k):
    if side in ("west", "east"):
        return (0 if side == "west" else w - 1, h // 2 + int((R(k, 1) - 0.5) * h / 2))
    return (w // 2 + int((R(k, 2) - 0.5) * w / 2), 0 if side == "north" else h - 1)


def _patches(V, cfg, seed, gx, gy):
    """Noise patches on the vertex grid, in WORLD vertex coordinates (seamless across chunks)."""
    h, w = len(V) - 1, len(V[0]) - 1
    for (ter, thr, cell) in cfg.get("patches", []):
        k = zlib.crc32(ter.encode()) + seed
        for vy in range(h + 1):
            for vx in range(w + 1):
                if _noise(vx + gx, vy + gy, cell, k) > thr:
                    V[vy][vx] = ter


def scene(tags: list[str], w: int = 16, h: int = 12, seed: int = 0, t: int = 0, origin: tuple = (0, 0)) -> dict:
    """Tags -> {"tiles": h x w names, "image": RGBA rows, "walkable": h x w bools, "slots": [...], "depth": rows,
    "lights": [(x, y, r, colour)], "report"}. w, h in 32 px tiles (min 8 x 8, any size: 48 x 32 is fine);
    t = animation frame (water / lava, 0..3); origin = world tile offset of this map (terrain noise is world-space).
    A slot = {"name", "x", "y", "w", "h" (cells), "foot": (px, py) bottom centre, "z": depth key, "block", "on":
    "floor"|"wall"|"edge"}. Draw props with place(image, sprite, *slot["foot"], depth, slot["z"]) or use dress()."""
    w, h = max(8, w), max(8, h)
    sp = build(tags)
    place_name = sp["place"] or "forest_clearing"
    cfg = PLACES[place_name]
    sp2 = build(cfg.get("tags", []) + tags)                         # place defaults first, the caller's tags win
    for k in ("time", "light"):
        sp[k] = sp2[k]
    seed = sp["seed"] if sp["seed"] is not None else seed
    R = lambda *k: _r(seed, 501, *k)                                 # noqa: E731
    floor, wall = sp["floor"] or cfg["floor"], sp["wall"] or cfg.get("wall")
    kind, (gx, gy) = cfg["kind"], origin
    V = [[floor] * (w + 1) for _ in range(h + 1)]
    cap, door, window, side_win, slots, reserved, path, exits = {}, set(), set(), set(), [], set(), set(), []
    bridge, stairs, ctop = {}, set(), {}

    def dom(x, y):
        c4 = (V[y][x], V[y][x + 1], V[y + 1][x], V[y + 1][x + 1])
        return max(set(c4), key=lambda n: (c4.count(n), PRIO[n]))

    def setv(cells, ter):
        for (x, y) in cells:
            for vx, vy in ((x, y), (x + 1, y), (x, y + 1), (x + 1, y + 1)):
                if ter or V[vy][vx] in LIQUID:
                    V[vy][vx] = ter or floor

    def add(name, x, y, sw=1, sh=1, block=False, on="floor"):
        if on == "wall":                                            # (x, y) = the cap; the slot covers its face
            m = cap[(x, y)]
            foot, z = (x * TS + sw * TS // 2, (y + FH[m] + 1) * TS - 1), (y + FH[m] + 1) * TS
            y, sh = y + 1, FH[m]
        else:
            foot = (x * TS + sw * TS // 2, (y + sh) * TS - 1)
            z = foot[1]
        slots.append({"name": name, "x": x, "y": y, "w": sw, "h": sh, "foot": foot, "z": z, "block": block, "on": on})

    def carve(cells, ter, bridges=True):
        """A way: over liquid it becomes a bridge (or fills, bridges=False), elsewhere the way's terrain."""
        wet = {c for c in cells if dom(*c) in LIQUID} if bridges else set()
        for c in list(wet):                                         # a 1-2 cell dip at a shore: fill it, no stub bridge
            if c in wet:
                comp, st = {c}, [c]
                while st:
                    x, y = st.pop()
                    for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                        if q in wet and q not in comp:
                            comp.add(q)
                            st.append(q)
                if len(comp) <= 2:
                    wet -= comp
        for (x, y) in wet:
            bridge[(x, y)] = "h" if ((x - 1, y) in cells or (x + 1, y) in cells) and not (
                (x, y - 1) in cells or (x, y + 1) in cells) else "v"
        setv([c for c in cells if c not in wet], ter)
        path.update(cells)

    if kind == "room":
        fh = FH[wall]
        for x in range(w):
            cap[(x, 0)] = cap[(x, h - 1)] = wall
        for y in range(h):
            cap[(0, y)] = cap[(w - 1, y)] = wall
        for i, side in enumerate(cfg["doors"]):
            if side == "south":
                x = 2 + int(R(1, i) * (w - 4)) if not cfg.get("runner") else w // 2
                del cap[(x, h - 1)]
                exits.append((x, h - 1))
                reserved.add((x, h - 2))
                add("door", x, h - 1, on="edge")
            elif side == "north":
                x = 2 + int(R(2, i) * (w - 4))
                door.add((x, 0))
                exits.append((x, fh))
                reserved.add((x, fh + 1))
                add("door", x, fh)
            else:
                lo_, hi_ = (fh + 2, (h + fh) // 2) if side == "west" else ((h + fh) // 2 + 1, h - 2)
                ys = [y for y in range(lo_, max(lo_ + 1, hi_)) if not cfg.get("channel")
                      or not (h + fh) // 2 - 1 <= y <= (h + fh) // 2 + 2] or [fh + 2 if side == "west" else h - 2]
                y = ys[int(R(3, i) * len(ys))]                         # (never a door onto the water channel)
                x = w - 1 if side == "east" else 0
                del cap[(x, y)]
                exits.append((x, y))
                reserved.add((x - 1 if x else 1, y))
                add("door", x, y, on="edge")
        cols = [x for x in range(2, w - 2) if all(abs(x - d[0]) > 1 for d in door)]
        for i in range(cfg.get("windows", 0)):
            if cols:
                x = cols[int(R(4, i) * len(cols))]
                window.add((x, 0))
                cols = [c for c in cols if abs(c - x) > 1]
        if cfg.get("windows", 0) >= 2:                              # side walls get a window each
            for x in (0, w - 1):
                y = fh + 2 + int(R(6, x) * (h - fh - 4))
                if (x, y) in cap and all(abs(y - e[1]) > 1 for e in exits if e[0] == x):
                    side_win.add((x, y))
        if cfg.get("rug"):
            for vy in range(fh + 3, h - 2):
                for vx in range(4, w - 3):
                    V[vy][vx] = "carpet"
        if cfg.get("runner"):
            for vy in range(fh + 2, h):
                for vx in (w // 2, w // 2 + 1):
                    V[vy][vx] = "carpet"
        if cfg.get("channel"):                                      # a water channel with plank crossings
            m_ = (fh + h) // 2
            for vy in (m_, m_ + 1, m_ + 2):
                for vx in range(1, w):
                    V[vy][vx] = "water"
            for i in range(1 + (w > 12)):
                x = 2 + int(R(7, i) * (w - 4))
                for y in (m_, m_ + 1):
                    bridge[(x, y)] = "v"
        box = (1, fh + 1, w - 2, h - 2)
    elif kind == "deck":                                            # a ship: plank hull on open water
        V = [["water"] * (w + 1) for _ in range(h + 1)]
        cxv, cyv, rx, ry = w / 2, h / 2 - 0.5, w * 0.4, h * 0.4
        for vy in range(h + 1):
            for vx in range(w + 1):
                nx, ny = (vx - cxv) / rx, (vy - cyv) / ry
                if nx * nx + ny * ny <= 1 and abs(nx) <= 1 - max(0.0, -ny - 0.2) * 0.9:   # pointed bow up
                    V[vy][vx] = floor
        x = w // 2
        ys = [y for y in range(h) if dom(x, y) not in LIQUID]
        gang = [(x, y) for y in range(max(ys) + 1, h)]
        carve(gang, None)
        exits.append((x, h - 1))
        add("exit", x, h - 1, on="edge")
        box = (0, 0, w - 1, h - 1)
    else:
        _patches(V, cfg, seed, gx, gy)
        if cfg.get("band"):
            ter, depth_, *side = cfg["band"]
            for vx in range(w + 1):
                d_ = depth_ + int(_noise(vx + gx, 0, 3, seed + 5) * 3)
                for vy in (range(min(h, d_)) if side != ["south"] else range(max(0, h + 1 - d_), h + 1)):
                    V[vy][vx] = ter
        if cfg.get("pond"):
            ter, rad, ring = cfg["pond"]
            pcx, pcy = w / 2 + (R(30) - 0.5) * w / 4, h / 2 + (R(31) - 0.5) * h / 4
            for vy in range(h + 1):
                for vx in range(w + 1):
                    d_ = math.hypot((vx - pcx) / rad, (vy - pcy) / (rad * 0.75)) + (_noise(vx, vy, 2, seed + 7) - 0.5) * 0.5
                    if d_ < 1:
                        V[vy][vx] = ter
                    elif d_ < 1.7 and ring:
                        V[vy][vx] = ring
        for i in range(cfg.get("fields", 0)):                       # tilled plots
            fw_, fh_ = 4 + int(R(32, i) * 3), 3 + int(R(33, i) * 2)
            fx, fy = 1 + int(R(34, i) * (w - fw_ - 2)), 2 + int(R(35, i) * (h - fh_ - 3))
            for vy in range(fy, fy + fh_ + 1):
                for vx in range(fx, fx + fw_ + 1):
                    V[vy][vx] = "field"
        for i in range(cfg.get("piers", 0)):                        # wooden piers out over the water
            x = 2 + int((i + 0.5) / cfg["piers"] * (w - 4))
            wet = [vy for vy in range(h + 1) if V[vy][x] in LIQUID]
            if wet:
                for vy in range(max(0, wet[0] - 1), h + 1):
                    V[vy][x] = V[vy][x + 1] = "planks"
        if kind == "cave":
            wallc = [[x in (0, w - 1) or y in (0, h - 1) or R(5, x, y) < 0.42 for x in range(w)] for y in range(h)]
            for _ in range(4):
                wallc = [[x in (0, w - 1) or y in (0, h - 1) or sum(
                    wallc[yy][xx] if 0 <= xx < w and 0 <= yy < h else 1
                    for yy in (y - 1, y, y + 1) for xx in (x - 1, x, x + 1)) >= 5 for x in range(w)] for y in range(h)]
        for i, side in enumerate(cfg["exits"]):
            e = _edge_cell(side, w, h, R, 10 + i)
            along = [(e[0], y) for y in range(h)] if side in ("west", "east") else [(x, e[1]) for x in range(w)]
            e = min((c for c in along if dom(*c) not in LIQUID), key=lambda c: abs(c[0] - e[0]) + abs(c[1] - e[1]),
                    default=e)                                      # never an exit into the water
            exits.append(e)
            add("exit", *e, on="edge")
        for i, e in enumerate(exits[1:]):
            cells = _curve(exits[0], e, R, 20 + i, w, h)
            if cfg.get("bridges", True):
                cells = _straight_bridges(cells, lambda c: dom(*c) in LIQUID, w, h)
            if cfg.get("path_w", 1) > 1:
                cells += [(x, y + 1) for (x, y) in cells if y + 1 < h] + \
                         ([(x + 1, y) for (x, y) in cells if x + 1 < w] if cfg["path_w"] > 2 else [])
            carve(set(cells), cfg.get("path"), cfg.get("bridges", True))
        if kind == "cave":
            for (x, y) in path:
                for yy in range(max(0, y - FH[wall]), y + 1):
                    wallc[yy][x] = False
            cap = {(x, y): wall for y in range(h) for x in range(w) if wallc[y][x]}
        for i in range(cfg.get("ruin_walls", 0)):                   # broken wall runs
            x, y, n = 1 + int(R(40, i) * (w - 3)), 1 + int(R(41, i) * (h - 4)), 2 + int(R(42, i) * 4)
            horiz = R(43, i) < 0.6
            for j in range(n):
                c = (x + j, y) if horiz else (x, y + j)
                if 0 < c[0] < w - 1 and 0 < c[1] < h - 3 and R(44, i, j) > 0.2 and all(
                        (c[0], c[1] + k) not in path for k in range(3)):
                    cap[c] = wall or "stone"
        if cfg.get("cliffs"):                                       # a raised plateau with cliff faces + stairs
            for y in range(1, h - 2):
                for x in range(w):
                    if _noise(x + gx, y + gy, 4, seed + 66) > cfg["cliffs"] and all(
                            abs(x - e[0]) + abs(y - e[1]) > 2 for e in exits):
                        ctop[(x, y)] = dom(x, y)
                        cap[(x, y)] = "cliff"
            seen = set()
            for c0 in sorted(ctop):                                 # plateaus: drop slivers, give each a stair
                if c0 in seen:
                    continue
                comp, st = {c0}, [c0]
                while st:
                    x, y = st.pop()
                    for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                        if q in ctop and q not in comp:
                            comp.add(q)
                            st.append(q)
                seen |= comp
                if len(comp) < 4:
                    for c in comp:
                        del ctop[c], cap[c]
            fc = _faces(cap, h)
            for (x, y), (m, k, y0) in fc.items():
                if (x, y) in path and m == "cliff":
                    stairs.add((x, y))
            seen = set()
            for c0 in sorted(ctop):
                if c0 in seen:
                    continue
                comp, st = {c0}, [c0]
                while st:
                    x, y = st.pop()
                    for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                        if q in ctop and q not in comp:
                            comp.add(q)
                            st.append(q)
                seen |= comp
                ters = sorted(ctop[c] for c in comp if c not in path)   # one ground per plateau top (the way stays)
                top_t = max(ters, key=lambda n: (ters.count(n), PRIO[n])) if ters else None
                for c in comp:
                    if c not in path and top_t:
                        ctop[c] = top_t
                ok = [(x, y + 1) for (x, y) in comp if (x, y + 1) in fc and y + 2 < h and (x, y + 2) not in cap
                      and dom(x, y + 2) not in LIQUID and (x - 1, y + 1) in fc and (x + 1, y + 1) in fc]
                if ok and not any((x, y + 1) in stairs for (x, y) in comp):
                    stairs.add(min(ok, key=lambda c: R(67, *c)))
        reserved |= set(exits)
        box = (0, 0, w - 1, h - 1)

    faces = _faces(cap, h)
    door_cells = {(x, y0 + FH[cap[(x, y0)]]) for (x, y0) in door}
    walk = [[(dom(x, y) not in LIQUID or (x, y) in bridge) and ((x, y) not in cap or cap[(x, y)] == "cliff")
             and ((x, y) not in faces or (x, y) in door_cells or (x, y) in stairs) for x in range(w)] for y in range(h)]
    for e in exits:
        walk[e[1]][e[0]] = True
    walk0 = [r[:] for r in walk]
    taken = set()

    def cands(where, sw, sh):
        x0, y0, x1, y1 = box
        allc = [(x, y) for y in range(y0, y1 - sh + 2) for x in range(x0, x1 - sw + 2)]
        shuf = lambda cs: sorted(cs, key=lambda c: R(where, sw, *c))  # noqa: E731
        if where == "north":
            return shuf([(x, y0) for x in range(x0, x1 - sw + 2)])
        if where == "back":                                         # tall things: a row deep enough for their height
            return shuf([(x, min(3, h - sh - 2)) for x in range(x0, x1 - sw + 2)])
        if where == "north_center":
            return [(w // 2 - sw // 2 + (sw % 2 == 0), y0)]
        if where == "top":
            return sorted(allc, key=lambda c: (c[1], abs(c[0] + sw / 2 - w / 2)))
        if where == "free":
            return shuf([(x, y) for (x, y) in allc if x0 < x and x + sw - 1 < x1 and y0 < y and y + sh - 1 < y1])
        if where == "corner":
            return [(x, y) for (x, y) in ((x0, y0), (x1 - sw + 1, y0), (x0, y1 - sh + 1), (x1 - sw + 1, y1 - sh + 1))]
        if where == "side":
            return shuf([(x, y) for (x, y) in allc if x in (x0, x1 - sw + 1)])
        if where == "columns":
            return [(x, y) for y in range(y0 + 1, y1, 2) for x in (x0 + 1, x1 - 1)]
        if where == "rows":
            return [(x, y) for y in range(y0 + 2, y1 - sh + 1, sh + 1) for x in (x0 + 1, x1 - sw)]
        if where == "center":
            return sorted(allc, key=lambda c: (abs(c[0] + sw / 2 - w / 2) + abs(c[1] + sh / 2 - h / 2), R(9, *c)))
        if where == "edge":
            return shuf([c for c in allc if min(c[0], c[1], w - 1 - c[0], h - 1 - c[1]) <= 1])
        if where == "grid":
            return shuf([c for c in allc if c[0] % 2 == 1 and c[1] % 2 == 0 and c[1] > 2])
        if where == "shore":
            return shuf([c for c in allc if any(0 <= c[0] + dx < w and 0 <= c[1] + dy < h and dom(c[0] + dx, c[1] + dy)
                                                in LIQUID for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))])
        if where == "pathside":
            return shuf([c for c in allc if c not in path and any((c[0] + dx, c[1] + dy) in path
                                                                  for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))])
        if where == "face":
            return shuf([(x, y0_) for (x, y), (m, k, y0_) in faces.items() if m != "cliff"
                         and k == 1 and (x, y0_) not in door and (x, y0_) not in window and (x, y) not in taken])
        return shuf(allc)

    items = list(cfg["items"])
    if sp["light"] == "torch" and not any(it[0] in LIGHTS for it in items):
        items.append(I("torch", 1, 1, "face" if any(m != "cliff" for m, *_ in faces.values()) else "pathside", 2, False))
    for (name, sw, sh, where, n, block) in items:
        got = 0
        for (x, y) in cands(where, sw, sh):
            if got >= n:
                break
            if where == "face":
                if (x, y + 1) in taken:
                    continue
                taken.add((x, y + 1))
                add(name, x, y, on="wall")
                got += 1
                continue
            cells = [(x + i, y + j) for j in range(sh) for i in range(sw)]
            if any(not (0 <= cx < w and 0 <= cy < h) or not walk[cy][cx] or c in taken or c in reserved
                   or c in bridge or (c in path and where != "pathside" and block) for c in cells for cx, cy in [c]):
                continue
            if block:
                before = _reach(walk, exits[0])
                for cx, cy in cells:
                    walk[cy][cx] = False
                after = _reach(walk, exits[0])
                if len(after) != len(before - set(cells)) or not all(e in after for e in exits):
                    for cx, cy in cells:
                        walk[cy][cx] = True
                    continue
            taken.update(cells)
            add(name, x, y, sw, sh, block)
            got += 1

    tint = cfg.get("pal", {})
    pal = {n: _recol(PAL[n], sp["recolor"].get(n) or (sp["recolor"].get("<floor>") if n == floor else None)
                     or tint.get(n)) for n in PRIO}
    wpal = {m: _recol(WPAL[m], sp["wrecolor"].get(m) or (sp["wrecolor"].get("<wall>") if m == wall else None))
            for m in WPAL}
    L = {"w": w, "h": h, "V": V, "pal": pal, "cap": cap, "wpal": wpal, "door": door, "window": window,
         "bars": cfg.get("bars"), "seed": seed, "origin": origin, "side_window": side_win, "bridge": bridge,
         "stairs": stairs, "cliff_top": ctop}
    img, depth, _ = _render(L, t)
    Wp, Hp = w * TS, h * TS
    lights = []
    if sp["light"] == "torch":
        for s in slots:
            if s["name"] in LIGHTS:
                fx, fy = s["foot"]
                cyo = s["h"] * TS * 0.55 if s["on"] == "wall" else 18
                lights.append((fx, int(fy - cyo), LIGHTS[s["name"]], None))
    amb = TIME[sp["time"]] if sp["time"] else DIM if cfg.get("dim") else TIME["day"]
    ctx = {"base": img[:], "Wp": Wp, "Hp": Hp, "amb": amb, "mood": sp["mood"], "weather": sp["weather"],
           "time": sp["time"], "seed": seed, "t": t, "cap": cap, "faces": faces, "door": door, "window": window,
           "kind": kind, "box": box, "path": path, "exits": exits, "reserved": reserved, "walk0": walk0,
           "place": place_name, "wall": wall, "w": w, "h": h, "bridge": bridge}
    _post(img, Wp, Hp, amb, sp["mood"], sp["weather"], lights, seed, t)
    tiles = [[("wall:" + cap[(x, y)]) if (x, y) in cap and cap[(x, y)] != "cliff" else
              ("cliff:" + ctop.get((x, y), dom(x, y))) if (x, y) in cap else "door" if (x, y) in door_cells else
              "stairs" if (x, y) in stairs else "bridge" if (x, y) in bridge else
              ("face:" + faces[(x, y)][0]) if (x, y) in faces else dom(x, y) for x in range(w)] for y in range(h)]
    return {"place": place_name, "tiles": tiles, "image": _rows(img, Wp, Hp), "walkable": walk, "slots": slots,
            "depth": [depth[y * Wp:(y + 1) * Wp] for y in range(Hp)], "lights": lights, "report": sp["report"],
            "_ctx": ctx}


def terrain_map(tags: list[str], x0: int, y0: int, w: int, h: int, seed: int = 0, t: int = 0) -> list:
    """World terrain only (the place's floor + patches, no walls / ways / slots) for tiles x0..x0+w, y0..y0+h.
    Rendered with a 1-tile margin, so neighbouring pieces of the same seed join without a seam (world-map chunks)."""
    sp = build(tags)
    cfg = PLACES[sp["place"] or "forest_clearing"]
    floor = sp["floor"] or cfg["floor"]
    V = [[floor] * (w + 3) for _ in range(h + 3)]
    _patches(V, cfg, seed, x0 - 1, y0 - 1)
    pal = {n: _recol(PAL[n], sp["recolor"].get(n) or cfg.get("pal", {}).get(n)) for n in PRIO}
    img = _render({"w": w + 2, "h": h + 2, "V": V, "pal": pal, "seed": seed, "origin": (x0 - 1, y0 - 1)}, t)[0]
    Wp = (w + 2) * TS
    return [[(*img[(y + TS) * Wp + x + TS], 255) for x in range(w * TS)] for y in range(h * TS)]


def chunk(tags: list[str], cx: int, cy: int, size: int = 16, seed: int = 0, t: int = 0) -> list:
    """World-map chunk (cx, cy) of size x size tiles: terrain_map at (cx * size, cy * size)."""
    return terrain_map(tags, cx * size, cy * size, size, size, seed, t)


INTERIOR = {"cottage": "bedroom", "shop": "shop", "smithy": "kitchen", "tavern": "tavern_room", "temple": "temple",
            "tower": "mage_tower", "hut": "inn_bedroom", "longhouse": "tavern_room", "ruin": "crypt",
            "castle": "throne_room"}


def interior(dressed: dict, entry: dict, w: int = 12, h: int = 10) -> dict:
    """The room behind a placed building's door (an entry of dress()["placed"] with prop "building:<kind>"). Its seed
    comes from the outdoor seed + the building's tile, so the same door always opens on the same room; the room's
    "link" says where its door leads back to."""
    ctx = dressed["_ctx"]
    kind = entry["prop"].split(":", 1)[1]
    s = entry["data"]["interior"]["seed"]
    sc = scene(["place:" + INTERIOR.get(kind, "bedroom")] + ([f"time:{ctx['time']}"] if ctx["time"] else []), w, h, s)
    sc["link"] = {"door": next((d["x"], d["y"]) for d in sc["slots"] if d["name"] == "door"),
                  "out": {"place": ctx["place"], "seed": ctx["seed"], "tile": entry["data"]["entry"]}}
    return sc


# ---------------------------------------------------------------- light, time, mood, weather

def _col3(c) -> tuple:
    if isinstance(c, (tuple, list)):
        return tuple(c[:3])
    c = W.NAMED.get(c, c)
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) if c.startswith("#") else tuple(W.ramp(c)[3])


@lru_cache(maxsize=512)
def _pool(r, mx, my):
    """Light pool stamp: per row, (dx, band) pairs with band > 0; dither phase (mx, my) = light pos mod 4."""
    rows = []
    for dy in range(-r, r + 1):
        row = []
        for dx in range(-r, r + 1):
            d = math.hypot(dx, dy * 1.15) / r                        # pools a little flattened: ground plane
            if d < 1:
                b = max(0, min(3, int((1 - d) * 3 + 0.5 + _dith(mx + dx, my + dy) * 0.9)))
                if b:
                    row.append((dx, b))
        rows.append(row)
    return rows


@lru_cache(maxsize=64)
def _fogmask(fk: int) -> bytes:
    """128 x 128 fog dither mask at offset fk: 1 = a thick fog pixel."""
    fogn = _ptile(97, 64)
    return bytes(_keep(x, y, 0.15 + 0.6 * fogn[(((y + fk) & 127) << 7) | ((x + fk) & 127)]) for y in range(MP) for x in range(MP))


def _post(img, Wp, Hp, amb, mood, weather, lights, seed, t):
    mult, desat = MOOD.get(mood, ((1, 1, 1), 0.0)) if not (mood and mood.startswith("#") or mood in W.NAMED) else \
        (tuple(0.8 + 0.3 * c / 255 for c in _ramp5(mood)[2]), 0.15)
    wet = {"rain": (0.84, 0.88, 0.98), "snow": (1.0, 1.02, 1.08), "fog": (0.95, 0.96, 1.0)}.get(weather, (1, 1, 1))
    if amb == TIME["day"] and mult == (1, 1, 1) and not desat and wet == (1, 1, 1) and not lights and not weather:
        return
    band, lid, tints, lit = bytearray(Wp * Hp), bytearray(Wp * Hp), [], set()
    for k_, (lx, ly, r, col) in enumerate(lights[:255]):
        tints.append((1.14, 1.0, 0.78) if not col else tuple(0.5 + 0.7 * c / 255 for c in _col3(col)))
        for dy, row in enumerate(_pool(r, lx & 3, ly & 3)):
            y = ly - r + dy
            if 0 <= y < Hp:
                for dx, b in row:
                    x = lx + dx
                    if 0 <= x < Wp:
                        i = y * Wp + x
                        if b > band[i]:
                            band[i], lid[i] = b, k_
                            lit.add(i)
    fk = seed * 31 & 127
    fogc = tuple(round(c * (0.3 + 0.7 * a)) for c, a in zip((196, 202, 212), amb))   # fog is dark at night

    def f(c, b, k_):
        g = sum(c) / 3
        c = [(ch + (g - ch) * desat) * m * wm for ch, m, wm in zip(c, mult, wet)]
        lo = [ch * a for ch, a in zip(c, amb)]
        hi = [ch * k for ch, k in zip(c, tints[k_] if b else (1, 1, 1))]
        q = b / 3
        return tuple(max(0, min(255, round(l_ * (1 - q) + h_ * q))) for l_, h_ in zip(lo, hi))

    src = img[:]                                                    # unlit pixels map by colour alone (fast path)
    m = {c: f(c, 0, 0) for c in set(src)}
    img[:] = [m[c] for c in src]
    ml = {}
    for i in lit:
        k = (src[i], band[i], lid[i])
        c = ml.get(k)
        if c is None:
            c = ml[k] = f(*k)
        img[i] = c
    if weather == "fog":
        fmask, mix, pre = _fogmask(fk), {}, {i: img[i] for i in lit}

        def fog(c, keep, b):                                        # lights cut through the fog
            k = (0.34 if keep else 0.12) * (1 - b / 4)
            return tuple(round(ch + (fc - ch) * k) for ch, fc in zip(c, fogc))
        for y in range(Hp):
            i0, fr = y * Wp, (y & 127) << 7
            mrow = fmask[fr:fr + 128]
            row = img[i0:i0 + Wp]
            out = []
            for x, c in enumerate(row):
                key = (c, mrow[x & 127])
                q = mix.get(key)
                if q is None:
                    q = mix[key] = fog(c, key[1], 0)
                out.append(q)
            img[i0:i0 + Wp] = out
        for i in lit:                                               # redo the lit pixels with their band
            y, x = divmod(i, Wp)
            img[i] = fog(pre[i], fmask[((y & 127) << 7) | (x & 127)], band[i])
    if weather in ("rain", "snow"):
        rnd = lambda *k: _r(seed, 400 + t, *k)                       # noqa: E731
        for n in range(Wp * Hp // (220 if weather == "rain" else 260)):
            x, y = int(rnd(1, n) * Wp), int(rnd(2, n) * Hp)
            if weather == "rain":
                pts = [(x - j // 2, y + j, (176, 196, 226)) for j in range(5)]
                if rnd(3, n) < 0.15:
                    pts += [(x - 3, y + 6, (150, 170, 200)), (x - 1, y + 6, (150, 170, 200))]
            else:
                pts = [(x, y, (250, 250, 255))]
                if rnd(3, n) < 0.25:
                    pts += [(x + dx, y + dy, (206, 216, 232)) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))]
            for (px, py, c) in pts:
                if 0 <= px < Wp and 0 <= py < Hp:
                    img[py * Wp + px] = c


# ---------------------------------------------------------------- props: y-sorted placement

def place(image: list, sprite: list, x: int, y: int, depth: list | None = None, z: int | None = None) -> None:
    """Draw sprite (RGBA rows) with its bottom-centre pixel at (x, y) onto image (RGBA rows), in place.
    With the scene's depth map this is y-sorting by depth buffer: a pixel is drawn only if nothing nearer the viewer
    (a wall, a sprite with a lower foot) is already there, then it claims the pixel; so call order does not matter.
    z = the sprite's depth key (default y; wall-hung props pass slot["z"])."""
    _blit(image, depth, sprite, x - len(sprite[0]) // 2, y - len(sprite) + 1, y if z is None else z)


def _blit(image, depth, sprite, x0, y0, z, claim=True):
    """Sprite's top-left at (x0, y0). Opaque pixels claim the depth; translucent ones (shadows) only blend."""
    Hh, Ww = len(image), len(image[0])
    for j, row in enumerate(sprite):
        py = y0 + j
        if not 0 <= py < Hh:
            continue
        for i, p in enumerate(row):
            px = x0 + i
            if not p[3] or not 0 <= px < Ww or (depth is not None and depth[py][px] > z):
                continue
            if p[3] == 255:
                image[py][px] = p
                if depth is not None and claim:
                    depth[py][px] = z
            else:
                d, a = image[py][px], p[3]
                image[py][px] = tuple((s * a + q * (255 - a) + 127) // 255 for s, q in zip(p[:3], d[:3])) + (255,)


# ---------------------------------------------------------------- dressing: props.py props placed into a scene

# scene slot -> (prop tags, fill the slot's width with copies?)
SLOT_PROPS = {"bar": (["table"], True), "counter": (["table"], True), "desk": (["table"], False),
              "table": (["table"], False), "shelf": (["bookshelf"], True), "bookshelf": (["bookshelf"], True),
              "wardrobe": (["cupboard"], True), "cupboard": (["cupboard"], True), "bed": (["bed"], False),
              "chest": (["chest"], False), "barrel": (["barrel"], False), "crate": (["crate"], False),
              "bucket": (["pots"], False), "throne": (["throne"], False), "altar": (["altar"], False),
              "pillar": (["pillar"], False), "pillar_broken": (["pillar", "broken"], False), "pew": (["stool"], True),
              "brazier": (["brazier"], False), "hearth": (["hearth"], False), "torch": (["torch"], False),
              "banner": (["banner"], False), "candle": (["candle"], False), "sign": (["banner", "blue"], False),
              "painting": (["icon"], False), "chains": (["shackles"], False), "tree": (["tree"], False),
              "pine": (["tree", "pine"], False), "palm": (["tree", "palm"], False), "dead_tree": (["tree", "dead"], False),
              "bush": (["bush"], False), "stump": (["stump"], False), "rock": (["rock"], False),
              "campfire": (["campfire"], False), "signpost": (["signpost"], False), "lamp": (["lantern"], False),
              "well": (["well"], False), "stall": (["stall"], False), "cart": (["cart"], False),
              "grave": (["gravestone"], False), "mausoleum": (["sarcophagus"], False), "log": (["log"], False),
              "reeds": (["bush", "small", "moss"], False), "driftwood": (["log", "deadwood"], False),
              "vent": (["rock", "burning"], False), "crystal": (["crystals"], False), "mushroom": (["mushrooms"], False),
              "cauldron": (["cauldron"], False), "herbs": (["herbs"], False), "cookpot": (["cookpot"], False),
              "sacks": (["sacks"], False), "bookwall": (["bookwall"], False), "potion_shelf": (["potion_shelf"], True),
              "lectern": (["lectern"], False), "alembic": (["alembic"], False), "scroll_rack": (["scroll_rack"], True),
              "statue": (["statue"], False), "sarcophagus": (["sarcophagus"], False), "bones": (["bones"], False),
              "rack": (["rack"], False), "beam": (["pillar", "wood"], False), "mast": (["pillar", "wood", "large"], False),
              "helm": (["helm"], False), "cannon": (["cannon"], False), "rope": (["rope_coil"], False),
              "produce": (["produce"], False), "fence": (["fence"], True), "tent": (["tent"], False),
              "flowers": (["flowers"], False), "boat": (["log", "deadwood"], False)}   # boat: props.py has none yet
SOFT = {"flowers", "mushrooms", "bones", "rug", "candle", "bedroll"}  # do not block walking
WALL_MOUNT = {"torch": 6, "banner": 2, "candle": 22, "lantern": 20, "icon": 10, "shackles": 4}  # px above the face foot
MIRROR = {"cart", "wagon", "cannon"}                                  # side-facing sprites: flipped on the east half
CLUTTER = {"tavern_room": ("barrel", "sacks", "crate", "keg"), "shop": ("crate", "sacks", "pots", "barrel"),
           "alchemist_shop": ("pots", "crystals", "herbs", "pots"), "library": ("pots", "candle"),
           "bedroom": ("pots", "chest"), "inn_bedroom": ("pots", "chest"), "throne_room": (),
           "temple": ("candle", "offering_bowl"), "dungeon_cell": ("bones", "pots"), "cave": ("bones", "rock", "mushrooms"),
           "forest_clearing": ("flowers", "rock", "mushrooms"), "camp": ("sacks", "flowers", "rock"),
           "road": ("flowers", "rock"), "beach": ("rock",), "town_square": ("barrel", "crate", "sacks"),
           "graveyard": ("flowers", "bones", "rock"), "swamp": ("mushrooms",), "snowfield": ("rock",),
           "volcano": ("rock", "bones"), "kitchen": ("sacks", "barrel", "pots", "produce"),
           "market_street": ("crate", "barrel", "sacks", "produce"), "harbour": ("crate", "barrel", "rope_coil"),
           "ship_deck": ("barrel", "rope_coil", "crate"), "sewer": ("bones", "pots"), "mine": ("rock", "crate", "sacks"),
           "ruins": ("rock", "flowers", "bones"), "crypt": ("bones", "candle", "pots"), "mage_tower": ("pots", "candle"),
           "arena": ("bones", "barrel"), "farm": ("sacks", "flowers", "produce"), "oasis": ("rock", "flowers"),
           "jungle": ("bush", "flowers", "mushrooms"), "mountain_pass": ("rock",)}
BUILDS = {"farm": ("cottage", "longhouse", "hut"), "harbour": ("shop", "tavern", "hut"),
          "market_street": ("shop", "tavern", "smithy", "shop"), "town_square": ("tavern", "shop", "temple", "cottage")}
DEFAULT_AT = {"bed": "north", "bookshelf": "north", "cupboard": "north", "banner": "wall", "torch": "wall",
              "icon": "wall", "shackles": "wall", "table": "free", "rug": "center", "throne": "north_center",
              "altar": "north_center", "tree": "edge", "chest": "edge", "tent": "any", "statue": "north_center",
              "bookwall": "north", "hearth": "north", "potion_shelf": "north"}
_PCACHE: dict = {}


def _prop(tags: tuple, time: str | None = None, weather: str | None = None) -> dict:
    """props.prop, cached; time/weather go in as props' scene (it wets, snows and night-lights props itself)."""
    import props as P
    key = (tags, time, weather)
    if key not in _PCACHE:
        _PCACHE[key] = P.prop(list(tags), scene={"time": time or "day", "weather": weather or "clear"})
    return _PCACHE[key]


def dress(sc: dict, props_tags: list[str] | None = None, density: float | str | None = None, seed: int | None = None,
          frames: int = 1, auto: bool | None = None) -> dict:
    """Scene (from scene()) -> the scene with props placed, lit and y-sorted. props_tags None = fill by the place's
    rules; else a list of AI-given props, one string each: "<prop tags> [at:center|north|south|east|west|corner|edge|
    free|any|<x>,<y>] [wall:north] [near:<prop>] [x<N>] [trait:<t>]" (e.g. "prop:chest trait:trapped near:bed").
    density = clutter per free floor cell (float) or low|normal|high. frames > 1 = flickering light frames.
    auto = also run the place's rules when props_tags are given (default: rules only without props_tags).
    Returns a new scene dict: image (+ "frames"), depth, walkable, lights, "placed" [{prop, tags, tile, footprint, on,
    anchor, z, traits, data, light, block, slot}], "report"."""
    ctx = sc["_ctx"]
    w, h, cap, faces, box = ctx["w"], ctx["h"], ctx["cap"], ctx["faces"], ctx["box"]
    exits, path, reserved, place_name = ctx["exits"], ctx["path"], set(ctx["reserved"]), ctx["place"]
    seed = ctx["seed"] if seed is None else seed
    R = lambda *k: _r(seed, 777, *k)                                 # noqa: E731
    walk = [r[:] for r in ctx["walk0"]]
    taken, rugs, placed, used, ignored, dais = set(), set(), [], [], [], []
    tw = (ctx["time"] if ctx["time"] in ("day", "dusk", "night") else "night" if ctx["amb"] == DIM else "day",
          ctx["weather"])
    used_faces = set()
    room = ctx["kind"] == "room"

    def ok_reach(cells):
        before = _reach(walk, exits[0])
        for x, y in cells:
            walk[y][x] = False
        after = _reach(walk, exits[0])
        if len(after) == len(before - set(cells)) and all(e in after for e in exits):
            return True
        for x, y in cells:
            walk[y][x] = True
        return False

    def put(tags, x, y, slot=None, traits=()):
        """Place a floor prop with its footprint's top-left tile at (x, y). Returns the entry or None."""
        tg = tuple(tags) + tuple(f"trait:{t}" for t in traits) + (f"seed:{int(R(1, x, y) * 1e6)}",)
        out = _prop(tg, *tw)
        name = out["spec"]["name"]
        (fw, fh), ground = out["footprint"], out.get("layer") == "ground"
        cells = [(x + i, y + j) for j in range(fh) for i in range(fw)]
        if any(not (0 <= cx < w and 0 <= cy < h) or not ctx["walk0"][cy][cx] for cx, cy in cells):
            return None
        if y * TS - out["tile_origin"][1] < 0:                       # its top would be cut off by the map edge
            return None
        if ground:
            if any(c in rugs for c in cells):
                return None
            rugs.update(cells)
        else:
            if any(c in taken or c in reserved or (c in path and name not in SOFT) for c in cells):
                return None
            block = name not in SOFT
            if block and not ok_reach(cells):
                return None
            taken.update(cells)
        return _entry(out, name, tg, (x, y), "ground" if ground else "floor", slot, traits)

    def put_wall(tags, x, y0, slot=None, traits=()):
        """Hang a prop on the face column under cap (x, y0)."""
        if any((x + d, y0) in used_faces for d in (-1, 0, 1)) or cap.get((x, y0)) in (None, "cliff") \
                or (x, y0 + 1) not in faces:
            return None
        if (x, y0) in ctx["door"] or (x, y0) in ctx["window"]:
            return None
        used_faces.add((x, y0))
        tg = tuple(tags) + tuple(f"trait:{t}" for t in traits) + (f"seed:{int(R(2, x, y0) * 1e6)}",)
        out = _prop(tg, *tw)
        return _entry(out, out["spec"]["name"], tg, (x, y0 + 1), "wall", slot, traits)

    def _entry(out, name, tg, tile, on, slot, traits):
        imgs = out.get("images") or [out["image"]]
        (fw, fh), (ax, ay), (ox, oy) = out["footprint"], out["anchor"], out["tile_origin"]
        x0b, _, x1b, _ = box
        facing = "south" if on == "wall" or tile[1] <= box[1] else "east" if tile[0] <= x0b else \
            "west" if tile[0] + fw - 1 >= x1b else "south"
        flip = 0
        if name in MIRROR and tile[0] * 2 + fw > w:                  # props has no facing yet: mirror side views
            flip = len(imgs[0][0])
            imgs, ax, ox = [[r[::-1] for r in im] for im in imgs], flip - 1 - ax, flip - fw * TS - ox
            facing = "west"
        if on == "wall":
            m = cap[(tile[0], tile[1] - 1)]
            foot = (tile[1] + FH[m]) * TS - 1 - WALL_MOUNT.get(name, 8)
            x0, y0, z = tile[0] * TS + TS // 2 - ax, foot - ay, (tile[1] + FH[m]) * TS
        else:
            x0, y0 = tile[0] * TS - ox, tile[1] * TS - oy
            z = -1 if on == "ground" else y0 + ay
        trs = [t_["name"] for t_ in out.get("traits") or [] if t_.get("tell") or t_.get("drawn")]
        trs = list(dict.fromkeys(list(traits) + trs))
        lpx = [(x0 + (flip - 1 - L_["pos"][0] if flip else L_["pos"][0]), y0 + L_["pos"][1],
                round(L_["radius"] * TS), L_.get("colour"), L_.get("flicker", 0.3) * 0.3)
               for L_ in out.get("light") or [] if not L_.get("dark")]   # ponytail: "dark" (void) lights not drawn
        e = {"prop": name, "tags": [t_ for t_ in tg if not t_.startswith("seed:")],
             "tile": tile, "footprint": (fw, fh), "on": on, "anchor": (x0 + ax, y0 + ay), "z": z, "traits": trs,
             "facing": facing, "data": out.get("data") or {}, "light": lpx,
             "block": on == "floor" and name not in SOFT, "slot": slot, "_imgs": imgs, "_xy": (x0, y0)}
        placed.append(e)
        return e

    def near_cells(x, y, fw, fh, r=1):
        return sorted(((x + dx, y + dy) for dy in range(-r, fh + r) for dx in range(-r, fw + r)
                       if not (0 <= dx < fw and 0 <= dy < fh)), key=lambda c: R(3, *c))

    def chairs_around(e):
        x, y = e["tile"]
        fw = e["footprint"][0]
        seat = "stool" if place_name in ("tavern_room", "shop", "camp", "kitchen") else "chair"
        side = [(x + i, y - 1) for i in range(fw)] + ([(x + i, y + 1) for i in range(fw)] if seat == "stool" else [])
        for cx, cy in [(x - 1, y), (x + fw, y)] + side:              # chairs face the table: front view = north side
            if R(4, cx, cy) < 0.85:
                put([seat], cx, cy)

    def spots(where, fw, fh):
        x0, y0, x1, y1 = box
        allc = [(x, y) for y in range(y0, y1 - fh + 2) for x in range(x0, x1 - fw + 2)]
        sh_ = lambda cs: sorted(cs, key=lambda c: R(5, where, *c))  # noqa: E731
        if "," in where:
            a, _, b = where.partition(",")
            return [(int(a), int(b))] if a.lstrip("-").isdigit() and b.lstrip("-").isdigit() else []
        return {"north": lambda: sh_([c for c in allc if c[1] == y0]),
                "south": lambda: sh_([c for c in allc if c[1] == y1 - fh + 1]),
                "west": lambda: sh_([c for c in allc if c[0] == x0]),
                "east": lambda: sh_([c for c in allc if c[0] == x1 - fw + 1]),
                "corner": lambda: [(x0, y0), (x1 - fw + 1, y0), (x0, y1 - fh + 1), (x1 - fw + 1, y1 - fh + 1)],
                "north_center": lambda: [(w // 2 - fw // 2 + (fw % 2 == 0), y0)],
                "center": lambda: sorted(allc, key=lambda c: (abs(c[0] + fw / 2 - w / 2) + abs(c[1] + fh / 2 - h / 2),
                                                              R(6, *c))),
                "free": lambda: sh_([c for c in allc if x0 < c[0] and c[0] + fw - 1 < x1 and y0 < c[1]
                                     and c[1] + fh - 1 < y1]),
                "edge": lambda: sh_([c for c in allc if min(c[0] - x0, c[1] - y0, x1 - c[0] - fw + 1,
                                                            y1 - c[1] - fh + 1) <= 0]),
                "any": lambda: sh_(allc)}.get(where, lambda: None)()

    def put_at(tags, where, traits=(), n=1, slot=None):
        got = []
        if where in ("wall", "wall:north") or where.startswith("wall"):
            for (x, y0) in sorted({(x, y0) for (x, y), (m, k, y0) in faces.items() if k == 1},
                                  key=lambda c: R(7, *c)):
                if len(got) >= n:
                    break
                e = put_wall(tags, x, y0, slot, traits)
                if e:
                    got.append(e)
            return got
        fw, fh = _prop(tuple(tags) + ("seed:1",))["footprint"]
        if where.startswith("near:"):
            target = where[5:]
            cs = [c for e in placed if e["prop"] == target or e["slot"] == target
                  for c in near_cells(*e["tile"], *e["footprint"])]
            cs += [c for s in sc["slots"] if s["name"] == target for c in near_cells(s["x"], s["y"], s["w"], s["h"])]
        else:
            cs = spots(where, fw, fh)
            if cs is None:
                return None
        for (x, y) in cs:
            if len(got) >= n:
                break
            e = put(tags, x, y, slot, traits)
            if e:
                got.append(e)
        return got

    if (props_tags is None) if auto is None else auto:               # the place's own rules, slot by slot
        trees = set()
        for s in sc["slots"]:
            name = s["name"]
            if name in ("door", "exit"):
                continue
            if name == "building":
                ks = BUILDS.get(place_name, ("cottage", "shop", "smithy", "hut"))
                for kind in ks[int(R(8, s["x"]) * len(ks)):] + ks[:int(R(8, s["x"]) * len(ks))] + ("hut",):
                    if _building(sc, ctx, s, kind, walk, taken, reserved, ok_reach, placed, R):
                        break
                continue
            if name not in SLOT_PROPS:
                continue
            tags, fill = SLOT_PROPS[name]
            if s["on"] == "wall":
                if name == "hearth":                                 # a fireplace on the floor against the wall
                    put(tags, s["x"], s["y"] + s["h"], name) or put(tags, s["x"] - 1, s["y"] + s["h"], name)
                else:
                    put_wall(tags, s["x"], s["y"] - 1, name)
                continue
            if name in ("tree", "pine", "palm", "dead_tree"):
                if any(abs(s["x"] - a) <= 1 and abs(s["y"] - b) <= 1 for a, b in trees):
                    continue                                         # trees keep a tile of air between them
                if put(tags, s["x"], s["y"], name):
                    trees.add((s["x"], s["y"]))
                continue
            fw = _prop(tuple(tags) + ("seed:1",))["footprint"][0]
            if name in ("table", "desk") and room:                   # tables spread out, room for seats around
                tabs = [e["tile"] for e in placed if e["slot"] in ("table", "desk")]
                for (x, y) in sorted(spots("free", fw + 2, 3) or [], key=lambda c: (-min(
                        [abs(c[0] + 1 - a) + abs(c[1] + 1 - b) * 1.5 for a, b in tabs] or [0]), R(12, *c))):
                    if not any((x + i, y + j) in taken for j in range(3) for i in range(fw + 2)):
                        e = put(tags, x + 1, y + 1, name)
                        if e:
                            chairs_around(e)
                            if place_name in ("bedroom", "alchemist_shop", "library"):
                                put(["rug", "red"], *e["tile"])
                            if place_name == "alchemist_shop":
                                put(["candle"], e["tile"][0] - 1, e["tile"][1] - 1)
                            break
                continue
            xs = range(s["x"], s["x"] + s["w"] - fw + 1, fw) if fill else [s["x"] + (s["w"] - fw) // 2]
            for x in xs:
                e = put(tags, x, s["y"], name)
                if not e:
                    continue
                if name == "throne":
                    dais.append((e["tile"][0] - 1, e["tile"][1], 3, 1))
                if name in ("table", "desk") and room:
                    chairs_around(e)
                    if place_name in ("bedroom", "alchemist_shop", "library") and name != "bar":
                        put(["rug", "red"], *e["tile"])
                if name == "bed":
                    put(["rug", "blue"], e["tile"][0], e["tile"][1] + 1) or put(["rug", "blue"], e["tile"][0] - 1,
                                                                                 e["tile"][1] + 1)
                    put(["chest"], e["tile"][0] + 1, e["tile"][1] + 1)
                if name == "stall":
                    put(["produce"], e["tile"][0] + 2, e["tile"][1]) or put(["crate"], e["tile"][0] - 1, e["tile"][1])
                if name in ("mausoleum", "sarcophagus") and R(13, *e["tile"]) < 0.6:
                    put(["candle"], e["tile"][0] + 1, e["tile"][1])
                if name == "campfire":
                    x0, y0 = e["tile"]
                    put(["stump"], x0 - 1, y0)
                    put(["stump"], x0 + 1, y0 - 1)
                    put(["log"], x0, y0 + 1)
                    if place_name == "camp":                         # tents in a ring, doors to the fire
                        for dx, dy in ((-4, -3), (2, -3), (-5, 1), (3, 1), (-1, -4)):
                            put(["tent"], x0 + dx, y0 + dy)
                if name == "bush":
                    for c in near_cells(*e["tile"], 1, 1)[:2]:
                        put(["bush", "small"], *c)
                if name == "table" and place_name == "alchemist_shop":
                    put(["candle"], e["tile"][0] - 1, e["tile"][1] - 1)
        mood_k = 1.6 if ctx["mood"] in ("gloomy", "eerie", "bloody", "sickly") else 1.0
        dens = {"low": 0.025, "normal": 0.06, "high": 0.12}.get(density, density) if density is not None else 0.06
        free = [(x, y) for y in range(h) for x in range(w) if walk[y][x] and (x, y) not in taken
                and (x, y) not in reserved and (x, y) not in path]
        n = int(len(free) * float(dens) * mood_k)
        x0b, y0b, x1b, y1b = box
        hug = lambda c: (min(c[0] - x0b, c[1] - y0b, x1b - c[0], y1b - c[1]) if room else  # noqa: E731
                         -sum((c[0] + dx, c[1] + dy) in taken for dx in (-1, 0, 1) for dy in (-1, 0, 1)))
        pool = CLUTTER.get(place_name, ("pots",))
        for c in sorted(free, key=lambda c: (hug(c), R(9, *c)))[: n * 3]:
            if n <= 0 or not pool:
                break
            item = pool[int(R(10, *c) * len(pool))]
            if put([item], *c):
                n -= 1
                if item == "flowers":
                    for c2 in near_cells(*c, 1, 1)[:2]:
                        put(["flowers"], *c2)
    if props_tags:
        for entry in props_tags:
            toks = entry.split()
            where, n, traits, tags = None, 1, [], []
            for tk in toks:
                k, sep, v = tk.lower().partition(":")
                if k in ("at", "near") and sep:
                    where = tk.lower() if k == "near" else v
                elif k == "wall" and sep:
                    where = "wall"
                elif k == "trait" and sep:
                    traits.append(v)
                elif k in ("count",) and v.isdigit() or (k[:1] == "x" and k[1:].isdigit() and not sep):
                    n = int(v if sep else k[1:])
                else:
                    tags.append(tk)
            name = _prop(tuple(tags) + ("seed:1",))["spec"]["name"]
            where = where or DEFAULT_AT.get(name, "any")
            got = put_at(tags, where, traits, n)
            if got is None:
                ignored.append(entry + " (unknown place)")
            elif not got:
                ignored.append(entry + " (no room)")
            else:
                used.append(entry)
                bad = _prop(tuple(tags) + ("seed:1",))["report"]["ignored"]
                if bad:
                    ignored.append(f"{entry} (prop ignored: {' '.join(bad)})")
                for e in got:
                    if e["prop"] == "throne":
                        dais.append((e["tile"][0] - 1, e["tile"][1], 3, 1))
                    if e["prop"] == "table" and room:
                        chairs_around(e)
    reach = _reach(walk, exits[0])
    assert all(e in reach for e in exits), "dress broke the paths between doors"
    occ = [c for e in placed if e["on"] == "floor" for c in
           [(e["tile"][0] + i, e["tile"][1] + j) for j in range(e["footprint"][1]) for i in range(e["footprint"][0])]]
    assert len(occ) == len(set(occ)), "props overlap"

    out = dict(sc)
    shots = []
    for f in range(max(1, frames)):
        rows = _rows(ctx["base"], ctx["Wp"], ctx["Hp"])
        depth = [r[:] for r in sc["depth"]]
        for (dx, dy, dw, dh) in dais:
            _dais(rows, dx, dy, dw, dh)
        lights = []
        for e in sorted(placed, key=lambda e: (e["on"] != "ground", e["z"])):
            img = e["_imgs"][f % len(e["_imgs"])]
            _blit(rows, depth, img, *e["_xy"], e["z"], claim=e["on"] != "ground")
            for k, (lx, ly, r, c, fl) in enumerate(e["light"]):
                ph = 2 * math.pi * (f / max(1, frames) + _r(seed, 31, lx, ly, k))
                lights.append((lx, ly, max(1, int(r * (1 + (fl or 0) * math.sin(ph)))), c))
        flat = [p[:3] for row in rows for p in row]
        _post(flat, ctx["Wp"], ctx["Hp"], ctx["amb"], ctx["mood"], ctx["weather"], lights, ctx["seed"], ctx["t"])
        shots.append(_rows(flat, ctx["Wp"], ctx["Hp"]))
        if f == 0:
            out["depth"], out["lights"] = depth, lights
    out["image"], out["frames"] = shots[0], shots
    out["walkable"] = walk
    out["placed"] = [{k: v for k, v in e.items() if not k.startswith("_")} for e in placed]
    out["report"] = {"used": used, "ignored": ignored}
    return out


def _dais(rows, x, y, w, h):
    """A raised stone platform under a throne: lit top, dark front step, outline."""
    pal = WPAL["stone"]
    x0, y0, x1, y1 = x * TS - 4, y * TS - 6, (x + w) * TS + 4, (y + h) * TS + 10
    for py in range(max(0, y0), min(len(rows), y1)):
        for px in range(max(0, x0), min(len(rows[0]), x1)):
            if px in (x0, x1 - 1) or py in (y0, y1 - 1):
                t = 0
            elif py >= y1 - 9:
                t = 1 if py > y1 - 8 else 0
            elif py == y0 + 1 or px == x0 + 1:
                t = 4
            else:
                t = _cap("stone", px, py, 0) + 1
            rows[py][px] = (*pal[t], 255)


def _building(sc, ctx, s, kind, walk, taken, reserved, ok_reach, placed, R) -> bool:
    """A props.py building on a building slot; its door links to an interior scene by seed (see interior())."""
    import props as P
    tg = (kind,) + (("snowy",) if ctx["weather"] == "snow" else ()) + (f"seed:{int(R(11, s['x']) * 1e6)}",)
    if tg not in _PCACHE:
        _PCACHE[tg] = P.building(list(tg))
    b = _PCACHE[tg]
    (fw, fh), (ex, ey), (ox, oy) = b["footprint"], b.get("entry", (0, b["footprint"][1])), b["tile_origin"]
    w, h = ctx["w"], ctx["h"]
    for y in range(s["y"], h - fh):                                  # shift down until the roof fits on the map
        for x in range(max(0, s["x"] - 1), min(w - fw, s["x"] + 1) + 1):
            cells = [(x + i, y + j) for j in range(fh) for i in range(fw)]
            ent = (x + ex, y + ey)
            if y * TS - oy < 0 or any(not (0 <= cx < w and 0 <= cy < h) or not walk[cy][cx] or c in taken
                                      or c in reserved or c in ctx["path"] for c in cells for cx, cy in [c]):
                continue
            if not (0 <= ent[1] < h and walk[ent[1]][ent[0]] and ent not in taken):
                continue
            if not ok_reach(cells):
                continue
            taken.update(cells)
            reserved.add(ent)
            ax, ay = b["anchor"]
            x0, y0 = x * TS - ox, y * TS - oy
            placed.append({"prop": "building:" + kind, "tags": [kind], "tile": (x, y), "footprint": (fw, fh),
                           "on": "floor", "anchor": (x0 + ax, y0 + ay), "z": y0 + ay, "traits": [], "facing": "south",
                           "data": {"door": b.get("door"), "entry": ent, "interior": {
                               "place": INTERIOR.get(kind, "bedroom"), "seed": int(_r(ctx["seed"], 404, x, y) * 1e9)}},
                           "light": [], "block": True, "slot": "building",
                           "_imgs": b.get("images") or [b["image"]], "_xy": (x0, y0)})
            return True
    return False


# ---------------------------------------------------------------- previews + check

DRESSED = ((["place:tavern_room", "time:night"], None), (["place:throne_room"], ["prop:banner:red wall:north x2"]),
           (["place:library", "time:dusk"], None), (["place:dungeon_cell"], ["prop:chest trait:trapped near:bed"]),
           (["place:camp", "time:dusk"], None), (["place:graveyard", "time:night", "weather:fog"], None),
           (["place:alchemist_shop", "time:night"], ["prop:crystals trait:enchanted at:center", "prop:statue trait:runed at:corner"]),
           (["place:town_square", "weather:rain"], None))


def dressed_png(path: Path, w: int = 16, h: int = 12) -> None:
    from PIL import Image, ImageDraw
    cols, Wp, Hp = 4, w * TS, h * TS
    im = Image.new("RGBA", (cols * (Wp + 8), 2 * (Hp + 22)), (24, 24, 30, 255))
    dr = ImageDraw.Draw(im)
    for i, (tags, pt) in enumerate(DRESSED):
        d = dress(scene(tags, w, h, seed=i + 1), pt, auto=True)
        x, y = (i % cols) * (Wp + 8), (i // cols) * (Hp + 22)
        im.alpha_composite(_pil(d["image"]), (x, y))
        dr.text((x + 2, y + Hp + 4), " ".join(tags) + f"  props {len(d['placed'])}" + (f"  + {'; '.join(pt)}" if pt else ""),
                fill=(230, 230, 230, 255))
    im.save(path)


PLACES_NEW = ("inn_bedroom", "kitchen", "market_street", "harbour", "ship_deck", "sewer", "mine", "ruins", "crypt",
              "mage_tower", "arena", "farm", "oasis", "jungle", "mountain_pass")


def places_png(path: Path, w: int = 16, h: int = 12) -> None:
    from PIL import Image, ImageDraw
    cols, Wp, Hp = 5, w * TS, h * TS
    im = Image.new("RGBA", (cols * (Wp + 8), 3 * (Hp + 22)), (24, 24, 30, 255))
    dr = ImageDraw.Draw(im)
    for i, p in enumerate(PLACES_NEW):
        d = dress(scene([f"place:{p}"], w, h, seed=i + 3))
        x, y = (i % cols) * (Wp + 8), (i // cols) * (Hp + 22)
        im.alpha_composite(_pil(d["image"]), (x, y))
        dr.text((x + 2, y + Hp + 4), f"{p}  props {len(d['placed'])}", fill=(230, 230, 230, 255))
    im.save(path)


def tavern_gif(path: Path, zoom: int = 2) -> None:
    d = dress(scene(["place:tavern_room", "time:night"], 12, 9, seed=1), frames=6)
    shots = [_pil(f).resize((12 * TS * zoom, 9 * TS * zoom), 0).convert("RGB") for f in d["frames"]]
    shots[0].save(path, save_all=True, append_images=shots[1:], duration=130, loop=0)


def _pil(rows):
    from PIL import Image
    im = Image.new("RGBA", (len(rows[0]), len(rows)))
    im.putdata([p for row in rows for p in row])
    return im


PAIRS = (("dirt", "grass"), ("water", "sand"), ("water", "grass"), ("lava", "ash"), ("ice", "snow"),
         ("sand", "grass"), ("mud", "grass"), ("swamp", "mud"), ("dirt", "cobble"), ("grass", "stone"),
         ("planks", "carpet"), ("dirt", "planks"), ("water", "snow"), ("lava", "stone"))
DEMO = ("..........", "..##...#..", ".####.###.", ".#####.##.", "..###.....", "..........")


def _wall_demo(m: str, seed: int = 3) -> list:
    w, h = 8, 4 + FH[m] + 1
    cap = {(x, y): m for x in range(w) for y in range(h) if x in (0, w - 1) or y in (0, h - 1)}
    del cap[(5, h - 1)]                                              # a gap in the south wall
    cap[(3, 2 + FH[m])] = m                                         # a free-standing pillar: corners + its own face
    door = {(2, 0)}
    win = {(5, 0)} if m not in ("cave", "hedge") else set()
    fl = {"stone": "stone", "brick": "planks", "wood": "planks", "cave": "dirt", "hedge": "grass", "plaster": "tile", "cliff": "grass"}[m]
    L = {"w": w, "h": h, "V": [[fl] * (w + 1) for _ in range(h + 1)], "pal": PAL, "cap": cap, "wpal": WPAL,
         "door": door, "window": win, "seed": seed}
    return _rows(_render(L)[0], w * TS, h * TS)


def tiles_png(path: Path, zoom: int = 2) -> None:
    from PIL import Image, ImageDraw
    lab, gap, rowh = 70, 4, 2 * TS + 14
    width = lab + 16 * (TS + 2) + 8 + 8 * TS
    height = len(ORDER) * rowh + len(PAIRS) * (6 * TS + 10) + 2 * (7 * TS + 16) + 40
    im = Image.new("RGBA", (width, height), (30, 30, 38, 255))
    labels = []
    y = 4
    for n in ORDER:
        labels.append((4, y + 20, n))
        for v in range(NV):
            im.alpha_composite(_pil(tile(n, v)), (lab + v * (TS + 2), y))
        for f in range(FRAMES.get(n, 1)):
            im.alpha_composite(_pil(tile(n, 0, f)), (lab + f * (TS + 2), y + TS + 2))
        L = {"w": 8, "h": 2, "V": [[n] * 9 for _ in range(3)], "pal": PAL, "seed": 11}
        im.alpha_composite(_pil(_rows(_render(L)[0], 8 * TS, 2 * TS)), (lab + 7 * (TS + 2), y))
        y += rowh
    for lo, up in PAIRS:
        labels.append((4, y + 20, f"{up}/{lo}"))
        for m in range(16):
            im.alpha_composite(_pil(transition(lo, up, m)), (lab + m * (TS + 2), y))
        V = [[up if DEMO[r][c] == "#" else lo for c in range(10)] for r in range(6)]
        L = {"w": 9, "h": 5, "V": V, "pal": PAL, "seed": 5}
        demo = _rows(_render(L)[0], 9 * TS, 5 * TS)
        im.alpha_composite(_pil(demo), (lab, y + TS + 4))
        y += 6 * TS + 10
    x = 4
    for i, m in enumerate(WPAL):
        demo = _wall_demo(m)
        if i == 3:
            x, y = 4, y + 7 * TS + 16
        labels.append((x, y, "wall:" + m))
        im.alpha_composite(_pil(demo), (x, y + 12))
        x += 8 * TS + 12
    im = im.resize((im.width * zoom, im.height * zoom), Image.NEAREST)
    dr = ImageDraw.Draw(im)
    for (lx, ly, s) in labels:
        dr.text((lx * zoom, ly * zoom), s, fill=(240, 240, 240, 255))
    im.save(path)


SHOWCASE = (["place:tavern_room", "time:dusk"], ["place:forest_clearing"], ["place:dungeon_cell"],
            ["place:cave", "weather:fog"], ["place:road", "weather:rain"], ["place:beach", "time:dawn"],
            ["place:town_square", "time:night", "light:torch"], ["place:throne_room"], ["place:library", "mood:warm"],
            ["place:graveyard", "time:night", "weather:fog", "light:torch"], ["place:swamp", "mood:eerie"],
            ["place:volcano"])


def scenes_png(path: Path, w: int = 16, h: int = 12) -> None:
    from PIL import Image, ImageDraw
    cols, Wp, Hp = 4, w * TS, h * TS
    rows_ = (len(SHOWCASE) + cols - 1) // cols
    im = Image.new("RGBA", (cols * (Wp + 8), rows_ * (Hp + 22)), (24, 24, 30, 255))
    dr = ImageDraw.Draw(im)
    for i, tags in enumerate(SHOWCASE):
        sc = scene(tags, w, h, seed=i + 1)
        x, y = (i % cols) * (Wp + 8), (i // cols) * (Hp + 22)
        im.alpha_composite(_pil(sc["image"]), (x, y))
        for s in sc["slots"]:                                         # slot footprints: yellow blocks, cyan free, pink doors
            c = (255, 120, 220, 255) if s["name"] in ("door", "exit") else (250, 220, 80, 255) if s["block"]                 else (90, 230, 240, 255)
            sx, sy = x + s["x"] * TS, y + s["y"] * TS
            dr.rectangle((sx + 2, sy + 2, sx + s["w"] * TS - 3, sy + s["h"] * TS - 3), outline=c)
            dr.text((sx + 4, sy + 4), s["name"][:6], fill=c)
        dr.text((x + 2, y + Hp + 4), " ".join(tags) + f"  slots {len(sc['slots'])}", fill=(230, 230, 230, 255))
    im.save(path)


def gif(path: Path, zoom: int = 3) -> None:
    from PIL import Image
    pond = [list(r) for r in ("ssssssss", "sswwwwss", "swwwwwws", "swwwwwss", "sswwssss", "ssssssss")]
    V1 = [["water" if c == "w" else "sand" for c in r] + ["sand"] for r in pond]
    V2 = [["lava" if c == "w" else "ash" for c in r] + ["ash"] for r in pond]
    V1, V2 = V1[:6], V2[:6]
    shots = []
    for t in range(4):
        im = Image.new("RGBA", (2 * 8 * TS + 8, 5 * TS), (24, 24, 30, 255))
        for k, V in enumerate((V1, V2)):
            L = {"w": 8, "h": 5, "V": V, "pal": PAL, "seed": 4}
            im.alpha_composite(_pil(_rows(_render(L, t)[0], 8 * TS, 5 * TS)), (k * (8 * TS + 8), 0))
        shots.append(im.resize((im.width * zoom, im.height * zoom), Image.NEAREST).convert("RGB"))
    shots[0].save(path, save_all=True, append_images=shots[1:], duration=200, loop=0)


def check(full: bool = False) -> None:
    """Self-check in a few seconds; full=True (`env.py check full`) also runs every transition mask, both seeds of
    every place, more dressed places and the 48 x 32 map."""
    import time
    t0 = time.perf_counter()
    for n in ORDER:
        tl = [tile(n, v, f) for v in range(NV) for f in range(FRAMES.get(n, 1))]
        assert all(len(t_) == TS and all(len(r) == TS and all(p[3] == 255 for p in r) for r in t_) for t_ in tl), n
        assert tile(n, 2) == tile(n, 2) and len({str(t_) for t_ in tl}) > NV // 2, n   # deterministic + varied
        cols = {p for t_ in tl for r in t_ for p in r}
        assert 3 <= len(cols) <= 7, (n, len(cols))                                    # palette shading, not noise
        if n in FRAMES:
            assert tile(n, 0, 0) != tile(n, 0, 1) and tile(n, 0, 0) == tile(n, 0, FRAMES[n]), n   # animates + loops
        assert tile(n, 0, color="#6a4a2a") != tile(n, 0), n
    for a in ORDER:
        for b in ORDER:
            if PRIO[a] < PRIO[b]:
                for m in (range(16) if full else (1, 6, 9, 14)):
                    t_ = transition(a, b, m)
                    assert len(t_) == TS and all(p[3] == 255 for r in t_ for p in r), (a, b, m)
    assert transition("dirt", "grass", 5) == transition("dirt", "grass", 5)
    assert transition("dirt", "grass", 0) != transition("dirt", "grass", 15)
    for m in WPAL:
        d = _wall_demo(m)
        assert d == _wall_demo(m) and len({p for r in d for p in r}) > 6, m
    for name in PLACES:
        for seed in ((1, 2) if full or name in ("tavern_room", "oasis", "mountain_pass") else (1,)):
            sc = scene(["place:" + name], 12, 10, seed)
            assert not sc["report"]["ignored"] and sc["place"] == name
            walk, slots = sc["walkable"], sc["slots"]
            ends = [(s["x"], s["y"]) for s in slots if s["name"] in ("door", "exit")]
            assert ends and sum(map(sum, walk)) > 8, name
            reach = _reach(walk, ends[0])
            assert all(e in reach for e in ends), (name, seed, ends)             # doors / exits connect
            for s in slots:
                if s["block"]:
                    assert all(not walk[s["y"] + j][s["x"] + i] for j in range(s["h"]) for i in range(s["w"])), s
            assert len(sc["image"]) == 320 and len(sc["image"][0]) == 384
            if seed == 2:
                assert scene(["place:" + name], 12, 10, 2)["image"] == sc["image"], name    # deterministic
                assert scene(["place:" + name], 12, 10, 1)["image"] != sc["image"], name
    s = build(["place:cave", "floor:planks:#6a4a2a", "wall:brick", "time:night", "weather:rain", "mood:eerie",
               "light:torch", "zork", "place:moon", "floor:lava:notacolour", "time:noon", "dusk", "fog"])
    assert s["report"]["ignored"] == ["zork", "place:moon", "floor:lava:notacolour", "time:noon"], s["report"]
    assert (s["place"], s["floor"], s["wall"], s["time"], s["weather"]) == ("cave", "planks", "brick", "dusk", "fog")
    a = scene(["place:tavern_room"], 12, 10, 3)["image"]
    b = scene(["place:tavern_room", "floor:planks:#2a6a4a"], 12, 10, 3)["image"]
    assert a != b
    sc = scene(["place:tavern_room"], 12, 10, 3)
    img, dep = [list(r) for r in sc["image"]], [list(r) for r in sc["depth"]]
    spr = [[(255, 0, 255, 255)] * 8 for _ in range(40)]
    place(img, spr, 5 * TS, TS + 10, dep)                          # foot inside the north wall face: hidden
    assert all((255, 0, 255, 255) not in r for r in img), "sprite behind the wall must hide"
    place(img, spr, 5 * TS, 8 * TS, dep)                           # in the room: shows
    assert any((255, 0, 255, 255) in r for r in img)
    for name in ("tavern_room", "camp", "dungeon_cell", "town_square", "graveyard")[:None if full else 2]:
        sc = scene(["place:" + name], 12, 10, 4)
        d1, d2 = dress(sc), dress(sc)
        assert d1["placed"] == d2["placed"] and d1["image"] == d2["image"] and d1["placed"], name   # same seed, same
        assert dress(sc, seed=9)["placed"] != d1["placed"], name
        reach = _reach(d1["walkable"], sc["_ctx"]["exits"][0])
        assert all(e in reach for e in sc["_ctx"]["exits"]), name                             # doors stay connected
        cells = [(e["tile"][0] + i, e["tile"][1] + j) for e in d1["placed"] if e["on"] == "floor"
                 for j in range(e["footprint"][1]) for i in range(e["footprint"][0])]
        assert len(cells) == len(set(cells)), name                                           # never overlap
        assert all(not d1["walkable"][y][x] for e in d1["placed"] if e["block"] for (x, y) in
                   [(e["tile"][0] + i, e["tile"][1] + j) for j in range(e["footprint"][1]) for i in range(e["footprint"][0])])
    d = dress(scene(["place:alchemist_shop", "time:night"], 12, 10, 2),
              ["prop:crystals trait:enchanted at:center", "prop:torch wall:north x2", "prop:zork at:center",
               "prop:chest at:moon"], auto=False)
    names = [e["prop"] for e in d["placed"]]
    assert "crystals" in names and names.count("torch") == 2, names
    assert any(e["light"] and e["traits"] == ["enchanted"] for e in d["placed"])                  # traits give light
    assert all(e["on"] == "wall" for e in d["placed"] if e["prop"] == "torch")
    assert any("prop:chest at:moon" in r for r in d["report"]["ignored"]), d["report"]
    assert any("zork" in r for r in d["report"]["ignored"]), d["report"]
    for tags in (["place:forest_clearing"], ["place:snowfield"]):                    # chunks join without a seam
        whole = terrain_map(tags, 0, 0, 8, 4, seed=5)
        a_, b_ = terrain_map(tags, 0, 0, 4, 4, seed=5), terrain_map(tags, 4, 0, 4, 4, seed=5)
        assert whole == [ra + rb for ra, rb in zip(a_, b_)], tags
    bw, bh = (48, 32) if full else (24, 16)
    big = scene(["place:forest_clearing"], bw, bh, 2)
    assert len(big["image"]) == bh * TS and len(big["image"][0]) == bw * TS
    for name, seeds in (("oasis", range(1, 5 if full else 3)), ("swamp", range(1, 4 if full else 2))):   # straight bridges
        for sd in seeds:
            br = scene(["place:" + name], 16, 12, sd)["_ctx"]["bridge"]
            for c0 in br:
                comp, st = {c0}, [c0]
                while st:
                    x, y = st.pop()
                    for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                        if q in br and q not in comp:
                            comp.add(q)
                            st.append(q)
                assert len({x for x, _ in comp}) == 1 or len({y for _, y in comp}) == 1, (name, sd, sorted(comp))
    stairs = 0
    for sd in (1, 2, 3):                                                          # plateaus: no slivers, stairs up
        tl = scene(["place:mountain_pass"], 16, 12, sd)["tiles"]
        cl = {(x, y) for y, r in enumerate(tl) for x, c in enumerate(r) if c.startswith("cliff:")}
        stairs += sum(r.count("stairs") for r in tl)
        for c in cl:
            comp, st = {c}, [c]
            while st:
                x, y = st.pop()
                for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    if q in cl and q not in comp:
                        comp.add(q)
                        st.append(q)
            assert len(comp) >= 4, (sd, sorted(comp))
    assert stairs >= 2, stairs
    d = dress(scene(["place:town_square"], 16, 12, 1))
    bs = [e for e in d["placed"] if e["prop"].startswith("building:")]
    assert bs and all("interior" in e["data"] for e in bs)
    i1, i2 = interior(d, bs[0]), interior(d, bs[0])                                 # a door always opens the same room
    assert i1["image"] == i2["image"] and i1["link"]["out"]["tile"] == bs[0]["data"]["entry"]
    print("env check ok:", len(ORDER), "terrains x", NV, "variants,", len(ORDER) * (len(ORDER) - 1) // 2 * (16 if full else 4),
          "transitions,", len(WPAL), "walls,", len(PLACES), "places", "(full)" if full else "(quick; `check full` for all)",
          f"({time.perf_counter() - t0:.1f} s)")


if __name__ == "__main__":
    import json
    args = sys.argv[1:]
    out = HERE / "out"
    out.mkdir(exist_ok=True)
    if args[:1] == ["check"]:
        check(args[1:2] == ["full"])
    elif args[:1] == ["taxonomy"]:
        print(json.dumps(taxonomy(), indent=1))
    elif args[:1] == ["scene"]:
        sc = scene(args[1:], 16, 12, 1)
        print(sc["place"], sc["report"], [(s["name"], s["x"], s["y"]) for s in sc["slots"]])
        _pil(sc["image"]).resize((16 * TS * 2, 12 * TS * 2), 0).save(out / "scene.png")
        print("written:", out / "scene.png")
    elif args[:1] == ["dressed"]:
        dressed_png(out / "dressed.png")
        tavern_gif(out / "tavern_night.gif")
        print("written:", out / "dressed.png", out / "tavern_night.gif")
    elif args[:1] == ["places"]:
        places_png(out / "places.png")
        print("written:", out / "places.png")
    else:
        tiles_png(out / "tiles.png")
        scenes_png(out / "scenes.png")
        gif(out / "water_lava.gif")
        dressed_png(out / "dressed.png")
        tavern_gif(out / "tavern_night.gif")
        places_png(out / "places.png")
        print("written:", *(out / f for f in ("tiles.png", "scenes.png", "water_lava.gif", "dressed.png",
                                              "tavern_night.gif", "places.png")))
