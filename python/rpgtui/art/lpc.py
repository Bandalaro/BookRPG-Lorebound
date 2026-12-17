"""LPC character composer — BookRPG's own generator (docs/features/lpc-art.md, rules: docs/features/lpc-format.md).
Twin: rust/src/art/lpc.rs. Reads the shipped, unencrypted art tree assets/lpc/ (index.json, palettes.json, spritesheets/).

A spec is what the world says a character wears:
    {"body_type": "male",
     "parts": [{"item": "body", "color": "light"}, {"item": "heads_human_male"},
               {"item": "hair_bob", "color": "blonde"}, {"item": "weapon_sword_arming", "variant": "iron"},
               {"item": "tool_axe", "color": "steel", "colors": {"handle": "oak"}}]}
  - one selection per part type (a later hair replaces an earlier one), insertion order kept (lpc-format.md 2.1);
  - "color" = the main channel's target key ([material.][version.]ramp); "colors" = other channels by type name;
  - skin parts (match_body_color) take the body's colour (2.6); "variant" = the file of a pre-coloured part.

frame(spec, row, direction, col) -> 64x64 RGBA pixels (rows of (r, g, b, a)): every layer's frame recoloured
(3.4: exact ±1 ramp match, alpha kept), stacked by stable zPos order (2.2) with integer alpha-over (both apps use
the same integer formula, so they agree byte for byte), the prosthesis magenta key-out last (2.5).
"""
from __future__ import annotations

import functools
import json
import os
import sys
from pathlib import Path

FRAME = 64
DIRS = ("up", "left", "down", "right")
ROW_Y = {"spellcast": 0, "thrust": 256, "walk": 512, "slash": 768, "shoot": 1024, "hurt": 1280, "climb": 1344,
         "idle": 1408, "jump": 1664, "sit": 1920, "emote": 2176, "run": 2432, "combat_idle": 2688, "backslash": 2944,
         "halfslash": 3200}
ONE_ROW = {"hurt", "climb"}            # single-row animations: no directions
MAGENTA = (255, 44, 230)
# lpc-look.md: oversize weapon layers (`anim` set in index.json) -> (the standard row they belong to, frame size).
# Their sheets are <base><variant>.png with 4 direction rows of size x size frames, the 64 px body centred in each.
OVERSIZE = {"walk_128": ("walk", 128), "slash_128": ("slash", 128), "backslash_128": ("backslash", 128),
            "halfslash_128": ("halfslash", 128), "slash_oversize": ("slash", 192), "thrust_oversize": ("thrust", 192)}


def art_dir() -> Path:
    """assets/lpc, which never ships inside a built app: RPGTUI_ART overrides; else beside the exe or above it (an
    install root, or the repo when a built exe runs from its build folder: as gui/rust main.rs find_up); else the
    repo's (from source)."""
    env = os.environ.get("RPGTUI_ART")
    return Path(env) if env else _art_found()


@functools.lru_cache(maxsize=1)
def _art_found() -> Path:
    exe = Path(sys.executable).resolve().parent
    return next((d / "assets" / "lpc" for d in (exe, *exe.parents) if (d / "assets" / "lpc" / "index.json").is_file()),
                Path(__file__).resolve().parents[3] / "assets" / "lpc")


@functools.lru_cache(maxsize=1)
def _load():
    d = art_dir()
    idx = json.loads((d / "index.json").read_text(encoding="utf-8"))
    pal = json.loads((d / "palettes.json").read_text(encoding="utf-8"))
    by_item = {}
    for p in idx["parts"]:
        by_item.setdefault(p["item"], p)
    return by_item, pal


def available() -> bool:
    return (art_dir() / "index.json").is_file()


def part(item: str) -> dict:
    return _load()[0][item]


# ---------------------------------------------------------------- palettes (lpc-format.md 3)

def _mat(material: str) -> dict:
    return _load()[1][material]


def ramp(material: str, key: str) -> list[tuple[int, int, int]] | None:
    """[material.][version.]ramp resolved against a channel's material (3.3)."""
    pal = _load()[1]
    segs = key.split(".")
    if len(segs) == 3:
        m, v, r = segs
    elif len(segs) == 2 and segs[0] in pal:
        m, r = segs
        v = pal[m]["default"]
    elif len(segs) == 2:
        m, (v, r) = material, segs
    else:
        m, v, r = material, _mat(material)["default"], key
    hexes = pal.get(m, {}).get("schemes", {}).get(v, {}).get(r)
    return [_rgb(h) for h in hexes] if hexes else None


def _rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def source_ramp(ch: dict) -> list[tuple[int, int, int]] | None:
    """The colours actually painted in a channel's sheets (3.2): inline source, else base / material base."""
    if ch.get("source"):
        return [_rgb(h) for h in ch["source"]]
    m = _mat(ch["material"])
    base = ch.get("base") or m["base"]
    return ramp(ch["material"], base if "." in base else f'{m["default"]}.{base}')


def pairs(p: dict, sel: dict, skin: str | None) -> list[tuple[tuple, tuple]]:
    """The ordered (source rgb -> target rgb) list for one selected part (3.4)."""
    out = []
    for i, ch in enumerate(p["recolor"]):
        if i == 0:
            key = skin if (p["match_body_color"] and skin) else sel.get("color")
        else:
            key = (sel.get("colors") or {}).get(ch.get("type") or "")
        if not key or key == "source":
            continue
        src, dst = source_ramp(ch), ramp(ch["material"], key)
        if src and dst:
            out += list(zip(src, dst))
    return out


def recolour(px: list, prs: list) -> list:
    if not prs:
        return px
    memo: dict = {}                       # render-performance.md: one pair scan per distinct colour, not per pixel

    def to(p):
        r, g, b, a = p
        if not a:
            return p
        for (sr, sg, sb), t in prs:
            if abs(r - sr) <= 1 and abs(g - sg) <= 1 and abs(b - sb) <= 1:
                return (*t, a)
        return p
    out = []
    for row in px:
        r2 = []
        for p in row:
            q = memo.get(p)
            if q is None:
                q = memo[p] = to(p)
            r2.append(q)
        out.append(r2)
    return out


# ---------------------------------------------------------------- sheets

@functools.lru_cache(maxsize=4096)
def _sheet(rel: str):
    """A sheet file as RGBA rows, or None when it does not exist (a missing row = a transparent row, 1.3)."""
    from PIL import Image
    f = art_dir() / "spritesheets" / rel
    if not f.is_file():
        return None
    im = Image.open(f).convert("RGBA")
    w, h = im.size
    data = list(im.getdata())
    return w, h, [data[y * w:(y + 1) * w] for y in range(h)]


def _crop(rel: str, x: int, y: int, n: int = FRAME) -> list | None:
    s = _sheet(rel)
    if s is None:
        return None
    w, h, rows = s
    if x + n > w or y + n > h:
        return None
    return [rows[y + j][x:x + n] for j in range(n)]


def has_row(p: dict, row: str) -> bool:
    """The part draws on this row: a standard row, or an oversize layer that belongs to it (katana / bow walk)."""
    return row in p["rows"] or any(OVERSIZE.get(lay["anim"] or "", ("",))[0] == row for lay in p["layers"])


def _base(path: str, p: dict, sels: list[dict]) -> str:
    """${type} templates (1.4): the selected part of that type, by its display name, through replace_in_path."""
    if "${" not in path:
        return path
    for key, table in (p.get("replace_in_path") or {}).items():
        tok = "${" + key + "}"
        if tok in path:
            chosen = next((part(s["item"]) for s in sels if part(s["item"])["type"] == key), None)
            name = chosen["name"].replace(" ", "_") if chosen else ""
            if name in table:
                path = path.replace(tok, table[name])
    return path


def selections(spec: dict) -> list[dict]:
    """One selection per part type, insertion order kept, a later pick of a type replacing the earlier (2.1)."""
    order: list[str] = []
    by_type: dict[str, dict] = {}
    for s in spec.get("parts", []):
        t = part(s["item"])["type"] or s["item"]
        if t not in by_type:
            order.append(t)
        by_type[t] = s
    return [by_type[t] for t in order]


def skin_key(sels: list[dict]) -> str | None:
    for s in sels:
        if part(s["item"])["match_body_color"] and s.get("color"):
            return s["color"]
    return None


def layers(spec: dict, row: str):
    """(z, sheet path, pairs, frame size) for every drawable layer of the spec on a standard row, in draw order (2.2).
    Oversize layers (OVERSIZE) of the row come in with their own frame size (variant parts only)."""
    bt = spec.get("body_type", "male")
    sels = selections(spec)
    skin = skin_key(sels)
    queue = []
    for s in sels:
        p = part(s["item"])
        if not p["layers"] or bt not in p["layers"][0]["paths"] or bt in p.get("broken", []) or not has_row(p, row):
            continue
        prs = pairs(p, s, skin) if p["recolor"] else []
        v = (s.get("variant") or p["item"].rsplit("_", 1)[-1]).replace(" ", "_")
        for lay in p["layers"]:
            if bt not in lay["paths"]:
                continue
            base, n = _base(lay["paths"][bt], p, sels), FRAME
            if lay["anim"]:
                over_row, n = OVERSIZE.get(lay["anim"], ("", 0))
                if over_row != row or p["recolor"]:    # ponytail: recoloured oversize sheets (tools) not drawn
                    continue
                rel = f"{base}{v}.png"
            elif p["recolor"]:
                rel = f"{base}{row}.png"
            else:
                rel = f"{base}{row}/{v}.png"
            queue.append((lay["z"] if lay["z"] is not None else 100, rel, prs, n))
    return sorted(queue, key=lambda q: q[0])          # stable: ties keep selection, then layer order


def over(dst: list, src: list, off: int = 0) -> None:
    """Integer alpha-over, in place (straight alpha), src's (0, 0) at dst (off, off). Both apps use exactly this formula."""
    for j in range(len(src)):
        drow, srow = dst[j + off], src[j]
        for i in range(len(srow)):
            sr, sg, sb, sa = srow[i]
            if sa == 0:
                continue
            if sa == 255:
                drow[i + off] = (sr, sg, sb, 255)
                continue
            dr, dg, db, da = drow[i + off]
            inv = da * (255 - sa)
            oa = sa * 255 + inv                       # out alpha x255
            half = oa // 2
            drow[i + off] = ((sr * sa * 255 + dr * inv + half) // oa, (sg * sa * 255 + dg * inv + half) // oa,
                             (sb * sa * 255 + db * inv + half) // oa, (oa + 127) // 255)


def frame(spec: dict, row: str = "walk", direction: str = "down", col: int = 0, size: int = FRAME) -> list:
    """One composed size x size frame (default 64; 128 / 192 keep a swung oversize weapon whole), the 64 px body
    centred. Default: the standing pose facing down (walk, down, frame 0; 4.1). A layer bigger than the canvas is
    cut to its centre, a smaller one is centred."""
    if row not in ROW_Y:
        row = "walk"
    dir_i = 0 if row in ONE_ROW else DIRS.index(direction)
    out = [[(0, 0, 0, 0)] * size for _ in range(size)]
    for _, rel, prs, n in layers(spec, row):
        px = _crop(rel, col * n, dir_i * n, n)
        if px is None:
            continue
        if n > size:
            k = (n - size) // 2
            px = [r[k:k + size] for r in px[k:k + size]]
        over(out, recolour(px, prs), max(0, (size - n) // 2))
    for j in range(size):                               # prosthesis masks: magenta keyed out (2.5)
        out[j] = [(0, 0, 0, 0) if (r, g, b) == MAGENTA and a else (r, g, b, a) for (r, g, b, a) in out[j]]
    return out


def credits(spec: dict) -> list[dict]:
    """The credit entries of the parts this character uses: an entry counts when its `file` is a prefix of the walk
    sheet the part draws (lpc-format.md 6). Unique, in draw order."""
    seen, out = set(), []
    for s in selections(spec):
        p = part(s["item"])
        paths = [rel for _, rel, *_ in layers({**spec, "parts": [s]}, "walk")]
        for c in p.get("credits", []):
            if any(rel.startswith(c.get("file", "")) for rel in paths) or not paths:
                k = (c.get("file"), tuple(c.get("authors", [])))
                if k not in seen:
                    seen.add(k)
                    out.append(c)
    return out


def uncredited() -> list[str]:
    """Shipped sheets (spritesheets/**.png) that no CREDITS.csv row credits; [] is the licence requirement.
    A row credits a sheet when it names the file, a parent `<dir>.png` (LPC's own rows for recolour folders), or
    `<dir>/*.png` (the rows assets/pixel/lpc/import_lpc.py adds from the index.json part credits)."""
    import csv
    with (art_dir() / "CREDITS.csv").open(encoding="utf-8", newline="") as f:
        rows = {r["filename"] for r in csv.DictReader(f)}
    sheets = art_dir() / "spritesheets"
    out = []
    for p in sheets.rglob("*.png"):
        rel = p.relative_to(sheets).as_posix()
        parts = rel.split("/")
        anc = ["/".join(parts[:i]) for i in range(1, len(parts))]
        if rel not in rows and not any(a + ".png" in rows for a in anc) and "/".join(parts[:-1]) + "/*.png" not in rows:
            out.append(rel)
    return sorted(out)


# ---------------------------------------------------------------- places (lpc-everywhere.md)
# assets/lpc/places/<name>.png: LPC tile maps without people (assets/pixel/lpc/bg_samples.py --places), 1x, opaque.
@functools.lru_cache(maxsize=1)
def places() -> dict:
    """index.json of the shipped places: {name: {w, h, floor, cx}}; {} when not installed."""
    f = art_dir() / "places" / "index.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}


class Place:
    """A shipped LPC place behind pixel_scene.Background's interface (px, w, h, anchor, crack, tick) + its
    stand point: `floor` (art row of the cast's feet) and `cx` (centre column)."""

    def __init__(self, name: str, crack=None):
        m = places()[name]
        w, h, rows = _sheet("../places/" + name + ".png")
        self.id, self.w, self.h, self.floor, self.cx = name, w, h, m["floor"], m["cx"]
        self.frames = [(1000, [[c[:3] for c in r] for r in rows])]
        self.px, self.anchor, self.crack = self.frames[0][1], (self.cx - 64, self.floor - 128), crack

    def tick(self, dt_ms) -> None:   # a still picture
        pass


def png(px: list, path, scale: int = 1) -> None:
    from PIL import Image
    im = Image.new("RGBA", (FRAME, FRAME))
    im.putdata([c for row in px for c in row])
    if scale > 1:
        im = im.resize((FRAME * scale, FRAME * scale), Image.NEAREST)
    im.save(path)


RECIPE = {
    "A": {"body_type": "male", "parts": [{"item": "body", "color": "light"}, {"item": "heads_human_male"},
                                          {"item": "feet_shoes_basic", "color": "black"},
                                          {"item": "legs_pants", "color": "brown"},
                                          {"item": "torso_clothes_longsleeve", "color": "blue"},
                                          {"item": "hair_bob", "color": "blonde"},
                                          {"item": "weapon_sword_arming", "variant": "iron"}]},
    "B": {"body_type": "female", "parts": [{"item": "body", "color": "amber"}, {"item": "heads_human_female"},
                                            {"item": "legs_skirts_plain", "color": "red"},
                                            {"item": "feet_boots_basic", "color": "brown"},
                                            {"item": "torso_armour_plate", "color": "gold"},
                                            {"item": "hair_long", "color": "raven"},
                                            {"item": "weapon_sword_dagger", "variant": "dagger"}]},
    "C": {"body_type": "teen", "parts": [{"item": "body", "color": "bronze"}, {"item": "heads_orc_male"},
                                          {"item": "feet_shoes_basic", "color": "brown"},
                                          {"item": "legs_pants", "color": "navy"},
                                          {"item": "torso_clothes_longsleeve", "color": "red"},
                                          {"item": "hair_bob_side_part", "color": "green"},
                                          {"item": "weapon_magic_simple", "variant": "simple"}]},
}


def check(out_dir=None) -> None:
    if not available():
        print("lpc: assets/lpc not installed — skipped")
        return
    # the recipe's walk files (lpc-format.md 8) are exactly the layers we draw, in that order
    want_a = ["weapon/sword/arming/universal/bg/walk/iron.png", "body/bodies/male/walk.png",
              "feet/shoes/basic/male/walk.png", "legs/pants/male/walk.png",
              "torso/clothes/longsleeve/longsleeve/male/walk.png", "head/heads/human/male/walk.png",
              "hair/bob/adult/walk.png", "weapon/sword/arming/universal/fg/walk/iron.png"]
    got = [rel for _, rel, *_ in layers(RECIPE["A"], "walk")]
    assert got == want_a, got
    assert [rel for _, rel, *_ in layers(RECIPE["B"], "walk")][2:4] == ["legs/skirts/plain/thin/walk.png",
                                                                       "feet/boots/basic/thin/walk.png"]
    # C: the orc head's own base (ulpc.green) is recoloured to the body's bronze
    head = next(prs for _, rel, prs, _ in layers(RECIPE["C"], "walk") if "orc" in rel)
    assert head[0][0] == _rgb("#140C09") and head[0][1] == _rgb("#1A1213"), head[:2]
    assert ramp("cloth", "blue")[0] == _rgb("#180716") and ramp("hair", "all.white") == ramp("all", "lpcr.white")
    for k, spec in RECIPE.items():
        px = frame(spec)
        opaque = sum(1 for row in px for c in row if c[3] == 255)
        assert 600 < opaque < 2500, (k, opaque)        # a ~32x52 figure, not empty, not a filled square
        assert not any(c[:3] == MAGENTA for row in px for c in row)
        if out_dir:
            png(px, Path(out_dir) / f"lpc_{k}.png", 6)
    assert credits(RECIPE["A"]) and all("authors" in c for c in credits(RECIPE["A"]))
    # integer alpha-over: half-transparent white over opaque black -> mid grey, opaque
    d = [[(0, 0, 0, 255)] * FRAME for _ in range(FRAME)]
    s = [[(255, 255, 255, 128)] * FRAME for _ in range(FRAME)]
    over(d, s)
    assert d[0][0] == (128, 128, 128, 255), d[0][0]
    # lpc-look.md: oversize layers. The katana (walk_128 only) is drawn in the walk frame; on a 192 canvas the body sits
    # centred (64..127) and the arming sword's slash_128 swing is drawn whole, right of the body when facing right.
    kat = {"body_type": "male", "parts": [{"item": "weapon_sword_katana", "variant": "katana"}]}
    assert any(c[3] for r in frame(kat) for c in r) and has_row(part("weapon_sword_katana"), "walk")
    sw = {**RECIPE["A"], "parts": RECIPE["A"]["parts"][:2] + [{"item": "weapon_sword_arming", "variant": "steel"}]}
    xs = [[x for r in frame(sw, "slash", "right", c, 192) for x, p in enumerate(r) if p[3]] for c in range(6)]
    assert all(64 <= min(x) for x in xs) and max(max(x) for x in xs) >= 128, [(min(x), max(x)) for x in xs]
    assert frame(RECIPE["A"]) == [r[64:128] for r in frame(RECIPE["A"], size=192)[64:128]]
    for name, m in places().items():   # the shipped LPC places: 1x pictures, stand point inside
        pl = Place(name)
        assert (pl.w, pl.h) == (m["w"], m["h"]) and 0 < pl.floor < pl.h and len(pl.px[0]) == pl.w, name
    miss = uncredited()   # licence: every shipped sheet has a CREDITS.csv row (assets/pixel/lpc/import_lpc.py --credits)
    assert not miss, f"{len(miss)} sheets without a CREDITS.csv row, e.g. {miss[:3]}"
    print(f"lpc ok — {len(places())} places, every sheet credited")


if __name__ == "__main__":
    import sys
    from rpgtui.art import lpc as _l
    _l.check(sys.argv[1] if len(sys.argv) > 1 else None)
