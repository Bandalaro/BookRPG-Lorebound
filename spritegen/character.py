"""Character generator: TAGS -> a whole LPC character on every frame (body, species, head, hair, face, shape, weapons).

The AI never draws: it emits tags from the taxonomy (`taxonomy()`), code validates them and composes the sprite.

    python spritegen/character.py tags body:female age:old species:elf hair:long_messy:red eye:left:shut weapon:shashka
    python spritegen/character.py "a weird one-eyed old haggy elf with red hair and a shashka"   (words -> tags fallback)
    python spritegen/character.py taxonomy        the tag list an AI is given (JSON)
    python spritegen/character.py check           self-check

Tags are "key:value[:value]". Unknown keys / values are never guessed silently: they are listed in report["ignored"].
  body:male|female|muscular|teen|pregnant|child        age:young|adult|old
  species:<SPECIES>          build:thin|normal|heavy   height:short|normal|tall   posture:upright|hunched
  skin:<colour>              hair:<style>[:<colour>]   hair:bald     beard:<style>[:<colour>]   mustache:<style>
  ears|tail|horns|wings|nose|fins:<style>  (overrides the species' own; "none" removes it)
  eyes:<colour>[:glow|milky] eye:left|right:shut|patch   scar:left|right   wrinkles
  weapon:<words>  offhand:<words>  (weapon.py words, e.g. weapon:curved red-glowing shashka)
  wear:<lpc item>[:<colour or variant>]   (raw LPC parts for what is not generated)
  head:<lpc heads_* item>                  (an exact LPC head, over the species / age / build pick: the apps' specs)
<colour> = an LPC palette key (dark_brown, fur_grey ...), a colour word (red, jade ...) or #rrggbb.

Shape (build / height / posture) is generated: rows and columns of the composed 64 px frame are duplicated or
dropped around landmarks measured from the bare body of that frame, so the art stays crisp (no resampling) and every
animation keeps working. Held weapons are placed after the reshaping, with their hand anchors moved the same way.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "python"))
import cloth as C  # noqa: E402
import face as F  # noqa: E402
import hair as H  # noqa: E402
import weapon as W  # noqa: E402
from rpgtui.art import lpc  # noqa: E402

BODIES = ("male", "female", "muscular", "teen", "pregnant", "child")
OPTION = {"age": ("young", "adult", "old"), "build": ("thin", "normal", "heavy"), "height": ("short", "normal", "tall"),
          "posture": ("upright", "hunched")}
# species -> defaults (every one is overridable by a later tag). head: LPC head family (heads_<x>[_male|_female]).
SPECIES = {
    "human": {},
    "elf": {"ears": "elven", "build": "thin", "height": "tall"},
    "half-elf": {"ears": "medium"},
    "dwarf": {"build": "heavy", "height": "short", "beard": "beard"},
    "halfling": {"height": "short", "build": "heavy"},
    "gnome": {"height": "short", "ears": "big", "nose": "big"},
    "orc": {"head": "orc", "skin": "green"},
    "goblin": {"head": "goblin", "skin": "pale_green", "height": "short", "build": "thin"},
    "troll": {"head": "troll", "skin": "dark_green", "height": "tall", "build": "heavy"},
    "lizardfolk": {"head": "lizard", "skin": "bright_green", "tail": "lizard"},
    "dragonkin": {"head": "lizard", "skin": "#b8382c", "tail": "lizard", "wings": "lizard", "horns": "backwards"},
    "werewolf": {"head": "wolf", "skin": "fur_grey", "tail": "wolf"},
    "catfolk": {"ears": "cat", "tail": "cat"},
    "minotaur": {"head": "minotaur", "skin": "fur_brown", "build": "heavy", "height": "tall"},
    "boarfolk": {"head": "boarman", "skin": "fur_brown"},
    "ratfolk": {"head": "rat", "skin": "fur_grey", "tail": "lizard_alt"},
    "mousefolk": {"head": "mouse", "skin": "fur_tan", "height": "short"},
    "rabbitfolk": {"head": "rabbit", "skin": "fur_white"},
    "pigfolk": {"head": "pig", "skin": "light"},
    "sheepfolk": {"head": "sheep", "skin": "fur_white"},
    "demon": {"horns": "curled", "skin": "#a82a2a", "tail": "lizard", "eyes": "yellow:glow"},
    "tiefling": {"horns": "backwards", "skin": "lavender", "tail": "lizard"},
    "fairy": {"wings": "pixie_transparent", "height": "short", "build": "thin", "ears": "elven"},
    "merfolk": {"fins": "fin", "skin": "blue"},
    "vampire": {"head": "vampire", "skin": "#e8e4ee", "eyes": "red", "hair": "long_straight:raven"},
    "skeleton": {"head": "skeleton", "body_item": "body_skeleton", "hair": "bald"},
    "zombie": {"head": "zombie", "body_item": "body_zombie", "skin": "zombie"},
    "frankenstein": {"head": "frankenstein", "skin": "zombie_green", "height": "tall"},
    "alien": {"head": "alien", "skin": "pale_green", "hair": "bald"},
    "pumpkinhead": {"head": "jack"},
}
SLOTS = {"ears": ("head_ears_", "head_ears_"), "tail": ("tail_",), "horns": ("head_horns_",), "wings": ("wings_",),
         "nose": ("head_nose_",), "fins": ("head_fins_",)}
CLOTH_KEYS = ("top", "bottom", "armour", "armor", "feet", "belt", "sash", "hood", "trims")   # cloth.py, generated
DEFAULT_WEAR = ["top:longsleeve:white", "bottom:pants:brown", "feet:shoes:brown"]


# ---------------------------------------------------------------- taxonomy

def _items(t: str) -> list[str]:
    return [p for p in lpc._load()[0] if lpc.part(p)["type"] == t]


def _styles(slot: str) -> list[str]:
    """Style names for a slot, from the LPC index (hair: 91, beards, ears ...)."""
    if slot == "hair":                                   # generated (hair.py), LPC names kept as aliases
        return sorted(H.STYLES) + sorted(H.ALIAS)
    if slot in ("beard", "mustache"):
        return list(H.BEARDS) + sorted(H.BEARD_ALIAS) if slot == "beard" else list(H.MUSTACHES) + sorted(H.MUSTACHE_ALIAS)
    if slot in ("ears",):
        return sorted(i[len("head_ears_"):] for i in _items("ears") + _items("furry_ears"))
    pre = SLOTS[slot][0]
    t = {"tail": "tail", "horns": "horns", "wings": "wings", "nose": "nose", "fins": "fins"}[slot]
    return sorted(i[len(pre):] for i in _items(t))


def colours() -> list[str]:
    pal = lpc._load()[1]
    keys = {k for m in ("body", "hair", "eye", "cloth") for s in pal[m]["schemes"].values() for k in s}
    return sorted(keys | set(W.NAMED) | set(F.EXTRA))


def taxonomy() -> dict:
    """Everything an AI may emit. Small enough to put in a prompt."""
    return {"body": list(BODIES), **{k: list(v) for k, v in OPTION.items()}, "species": sorted(SPECIES),
            "hair": _styles("hair") + ["bald"], **{s: _styles(s) + ["none"] for s in (*SLOTS, "beard", "mustache")},
            "top": sorted(C.TOPS), "bottom": sorted(C.BOTTOMS), "armour": list(C.ARMOUR), "feet": sorted(C.FEET),
            "belt|sash|hood": "[<colour>]", "trims": "<colour>", "cloth colour": "<colour> appended, e.g. top:robe:purple",
            "eyes": "<colour>[:glow|milky]", "eye": "left|right:shut|patch", "scar": "left|right", "wrinkles": "flag",
            "skin": "<colour>", "head": "<lpc heads_* item> (exact head)", "weapon": "<weapon words>", "offhand": "<weapon words>", "wear": "<lpc item>[:<colour>] (raw LPC part, for what is not generated)",
            "colours": colours()}


# ---------------------------------------------------------------- tags -> spec

def _colour_ok(c: str) -> bool:
    return bool(re.fullmatch(r"#[0-9a-fA-F]{6}", c)) or c in colours()


def _norm(v: str) -> str:
    return v.strip().lower().replace(" ", "_").replace("-", "_")


def build(tags: list[str]) -> dict:
    """Tags -> {"lpc": an lpc spec, "colours": {item: colour}, "face": face spec, "shape": {...}, "weapon", "off",
    "report": {"used": [...], "ignored": [...]}}. Later tags win; species defaults come first."""
    used, ignored = [], []
    kv: dict = {"body": "male", "age": "adult", "build": "normal", "height": "normal", "posture": "upright"}
    slots: dict = {}
    face = {"eyes": {"left": {"state": "open"}, "right": {"state": "open"}}, "scar": [], "wrinkles": False}
    wear, weapon, off, cloth, head_item = [], None, None, [], None
    pairs = [t.split(":", 1) + [""] if ":" not in t else t.split(":", 1) for t in tags]
    sp = next((_norm(v) for k, v in pairs if _norm(k) == "species" and _norm(v).replace("_", "-") in SPECIES), "human")
    sp = sp.replace("_", "-") if sp.replace("_", "-") in SPECIES else sp
    species = SPECIES.get(sp, {})
    defaults = [f"{k}:{v}" for k, v in species.items() if k not in ("head", "body_item")]
    fam = species.get("head", "human")
    fem = any(_norm(k) == "body" and _norm(v) in ("female", "pregnant") for k, v in pairs)
    hair_tags = ["hair:" + ("long" if fem else "short")] if fam == "human" else []
    for tag in defaults + list(tags):
        key, _, val = tag.partition(":")
        key, val = _norm(key), val.strip()
        from_species = tag in defaults and tag not in tags
        ok = True
        if key == "body" and _norm(val) in BODIES:
            kv["body"] = _norm(val)
        elif key in OPTION and _norm(val) in OPTION[key]:
            kv[key] = _norm(val)
        elif key == "species":
            ok = _norm(val).replace("_", "-") in SPECIES
        elif key == "skin" and (_colour_ok(_norm(val) if not val.startswith("#") else val) or lpc.ramp("body", _norm(val))):
            kv["skin"] = val if val.startswith("#") else _norm(val)
        elif key in ("hair", "beard", "mustache"):            # generated by hair.py
            ok = not H.parse([tag])["ignored"]
            if ok:
                hair_tags.append(tag)
        elif key in CLOTH_KEYS:                                # generated by cloth.py
            ok = not C.parse((tag,))[1]
            if ok:
                cloth.append(tag)
        elif key in SLOTS:
            style, _, col = val.partition(":")
            if _norm(style) == "none":
                slots[key] = None
            elif _norm(style) in _styles(key):
                item = (("head_ears_" if _norm(style) not in ("cat", "wolf") else "head_ears_") if key == "ears"
                        else SLOTS[key][0]) + _norm(style)
                slots[key] = (item, _norm(col) if col else None)
            else:
                ok = False
        elif key == "eyes":
            col, _, mod = val.partition(":")
            col = col if col.startswith("#") else _norm(col)
            if _colour_ok(col) and mod in ("", "glow", "milky"):
                for e in face["eyes"].values():
                    if e["state"] == "open":
                        e.update({"color": F.EXTRA.get(col, col), "glow": mod == "glow", "milky": mod == "milky"})
            else:
                ok = False
        elif key == "eye":
            side, _, state = val.partition(":")
            if side in ("left", "right") and state in ("shut", "patch", "open"):
                face["eyes"][side] = {"state": state, "scar": state == "shut"}
            else:
                ok = False
        elif key == "scar" and val in ("left", "right"):
            face["scar"].append(val)
        elif key == "wrinkles":
            face["wrinkles"] = True
        elif key in ("weapon", "offhand") and val:
            main, extra, notes = W.loadout(val)
            got = main if key == "weapon" else (extra or main)
            ok = got is not None and not got.get("report", {}).get("ignored") and not notes
            if got is not None:                                 # keep what was understood, report the rest
                if key == "weapon":
                    weapon, off = main, extra or off
                else:
                    off = got
                if got.get("report", {}).get("ignored"):
                    ignored.append(f"{tag} (words: {' '.join(got['report']['ignored'])})")
                    ok = True
        elif key == "head" and val.startswith("heads_") and val in lpc._load()[0]:
            head_item = val
        elif key == "wear":
            item, _, col = val.partition(":")
            try:
                lpc.part(item)
                wear.append((item, col or None))
            except KeyError:
                ok = False
        else:
            ok = False
        if not from_species:
            (used if ok else ignored).append(tag)

    if kv["age"] == "old":
        face["wrinkles"] = True
    # head: the species' family, picked by sex / age / build
    fem = kv["body"] in ("female", "pregnant")
    sex = "female" if fem else "male"
    if kv["body"] == "child":
        head = f"heads_{fam}_child" if f"heads_{fam}_child" in lpc._load()[0] else "heads_human_child"
    elif fam == "human":
        head = ("heads_human_female_elderly" if fem else "heads_human_male_elderly") if kv["age"] == "old" else \
               ("heads_human_male_plump" if kv["build"] == "heavy" and not fem else
                "heads_human_male_gaunt" if kv["build"] == "thin" and not fem else f"heads_human_{sex}")
    else:
        head = next((h for h in (f"heads_{fam}_{sex}", f"heads_{fam}", f"heads_{fam}_male") if h in lpc._load()[0]),
                    "heads_human_male")
    head = head_item or head
    skin = kv.get("skin", "light")
    parts = [{"item": species.get("body_item", "body"), "color": skin}, {"item": head, "color": skin}]
    if kv["age"] == "old" and fam == "human":
        parts += [{"item": "head_wrinkles", "color": skin}, {"item": "head_nose_elderly", "color": skin}]
    for slot, val in slots.items():
        if val:
            parts.append({"item": val[0], "color": val[1] or skin})
    for item, col in wear:                              # raw LPC parts still allowed
        p = lpc.part(item)
        parts.append({"item": item, **({"variant": col} if p["variants"] and not p["recolor"] else
                                       {"color": col} if col else {})})
    if not cloth and not wear:
        cloth = list(DEFAULT_WEAR)
    hair = H.parse(hair_tags)
    hair.pop("ignored")
    if hair["hair"] and not hair["hair"][1]:            # grey with age, dark brown otherwise
        hair["hair"] = (hair["hair"][0], "gray" if kv["age"] == "old" else "dark_brown")
    hc = hair["hair"][1] if hair["hair"] else ("gray" if kv["age"] == "old" else "dark_brown")
    for k in ("beard", "mustache"):                     # facial hair follows the hair colour
        if hair[k] and not hair[k][1]:
            hair[k] = (hair[k][0], hc)
    shape = {"build": kv["build"], "height": kv["height"], "posture": "hunched" if kv["posture"] == "hunched" else
             ("hunched" if kv["age"] == "old" and "posture:upright" not in tags else "upright")}
    return {"lpc": {"body_type": kv["body"], "parts": parts}, "face": face, "shape": shape,
            "weapon": weapon, "off": off, "species": sp, "hair": hair, "cloth": cloth, "report": {"used": used, "ignored": ignored}}


# ---------------------------------------------------------------- words -> tags (fallback / tests)

SEX_F = r"\b(woman|female|she|her|girl|lady|hag|haggy|crone|witch|queen|mother|wife|maiden|matron|priestess)\b"
BUILD = {"heavy": r"\b(fat|heavy|stout|plump|portly|rotund|chubby|burly|hefty|big[- ]bellied)\b",
         "thin": r"\b(thin|skinny|gaunt|lanky|scrawny|wiry|bony|slender|emaciated)\b"}
HEIGHT = {"tall": r"\b(tall|towering|lanky|giant|huge)\b", "short": r"\b(short|small|tiny|stunted|squat|little)\b"}


def words(text: str) -> list[str]:
    """Plain words -> tags (what an AI would emit). Weapon phrases go to weapon.loadout untouched."""
    t = text.lower()
    tags = []
    tags.append("body:" + ("female" if re.search(SEX_F, t) else "child" if re.search(r"\b(child|kid|boy)\b", t)
                           else "muscular" if re.search(r"\b(muscular|brawny|hulking|ripped)\b", t) else "male"))
    for sp in sorted(SPECIES, key=len, reverse=True):
        alias = {"lizardfolk": "lizard(folk|man)?", "werewolf": "were ?wolf|wolfman", "catfolk": "cat ?(folk|girl|man)",
                 "dragonkin": "dragon(kin|born)", "ratfolk": "rat ?(folk|man)", "half-elf": "half[- ]elf"}.get(sp, sp)
        if re.search(rf"\b({alias})s?\b", t):
            tags.append("species:" + sp)
            break
    if re.search(r"\b(old|elderly|aged|ancient|haggy|hag|crone|grizzled|wizened)\b", t):
        tags.append("age:old")
    if re.search(r"\b(hunched|stooped|bent|haggy|hag|crone|hunchback)\b", t):
        tags.append("posture:hunched")
    for k, rx in BUILD.items():
        if re.search(rx, t):
            tags.append("build:" + k)
            break
    for k, rx in HEIGHT.items():
        if re.search(rx, t):
            tags.append("height:" + k)
            break
    m = re.search(r"\b([a-z_#0-9]+(?: [a-z]+)?)[- ]?(?:haired|hair)\b", t)
    if re.search(r"\bbald\b", t):
        tags.append("hair:bald")
    elif m:
        style = next((s for s in sorted(_styles("hair"), key=len, reverse=True)
                      if re.search(r"\b" + s.replace("_", "[ _-]") + r"\b", t)), "")
        bits = m.group(1).split()
        col = next((b for b in reversed(bits) if _colour_ok(_norm(b))), "")
        if style or col:
            tags.append("hair:" + ":".join(x for x in (style, _norm(col) if col else "") if x))
    m = re.search(r"\b([a-z_]+)[- ]skinned\b|\b([a-z_]+) skin\b", t)
    if m and _colour_ok(_norm(m.group(1) or m.group(2))):
        tags.append("skin:" + _norm(m.group(1) or m.group(2)))
    f = F.parse(t)
    for s, e in f["eyes"].items():
        if e["state"] != "open":
            tags.append(f"eye:{s}:{e['state']}")
    open_eye = next((e for e in f["eyes"].values() if e["state"] == "open" and e.get("color")), None)
    if open_eye:
        col = next((k for k, v in F.EXTRA.items() if v == open_eye["color"]), open_eye["color"])
        tags.append(f"eyes:{col}" + (":glow" if open_eye.get("glow") else ":milky" if open_eye.get("milky") else ""))
    tags += [f"scar:{s}" for s in f["scar"]]
    kinds = set(W.PRESETS) | set(W.SYN) | W.HAFTED | W.BOWS
    for seg in re.split(r",|\bwith\b|\band\b|\bwielding\b|\bholding\b|\bcarrying\b", t):
        if any(re.search(rf"\b{k}s?\b", seg) for k in kinds):
            tags.append("weapon:" + seg.strip().removeprefix("a ").removeprefix("an ").strip())
    return tags


# ---------------------------------------------------------------- compose

def _ramp(material: str, key: str | None):
    if not key:
        return None
    if key.startswith("#") or key not in {k for s in lpc._load()[1].get(material, {}).get("schemes", {}).values() for k in s}:
        return W.ramp(F.EXTRA.get(key, key)) if (key.startswith("#") or key in W.NAMED or key in F.EXTRA) else \
            lpc.ramp(material, key) or W.ramp(key)
    return lpc.ramp(material, key)


def _pairs(p: dict, sel: dict, skin: str | None) -> list:
    """lpc.pairs, but any colour (hex / colour word) works, not only palette keys."""
    out = []
    for i, ch in enumerate(p["recolor"]):
        key = (skin if (p["match_body_color"] and skin) else sel.get("color")) if i == 0 else \
            (sel.get("colors") or {}).get(ch.get("type") or "")
        if not key or key == "source":
            continue
        src, dst = lpc.source_ramp(ch), _ramp(ch["material"], key)
        if src and dst:
            out += list(zip(src, dst))
    return out


def _layers(spec: dict, row: str) -> list:
    """lpc.layers with _pairs (64 px layers only: weapons are generated, never LPC's oversize sheets)."""
    bt = spec.get("body_type", "male")
    sels = lpc.selections(spec)
    skin = lpc.skin_key(sels)
    q = []
    for s in sels:
        p = lpc.part(s["item"])
        if not p["layers"] or bt not in p["layers"][0]["paths"] or bt in p.get("broken", []) or not lpc.has_row(p, row):
            continue
        prs = _pairs(p, s, skin) if p["recolor"] else []
        v = (s.get("variant") or p["item"].rsplit("_", 1)[-1]).replace(" ", "_")
        for lay in p["layers"]:
            if bt not in lay["paths"] or lay["anim"]:
                continue
            base = lpc._base(lay["paths"][bt], p, sels)
            rel = f"{base}{row}.png" if p["recolor"] else f"{base}{row}/{v}.png"
            q.append((lay["z"] if lay["z"] is not None else 100, rel, prs))
    return sorted(q, key=lambda x: x[0])


def _blank(n: int = 64) -> list:
    return [[(0, 0, 0, 0)] * n for _ in range(n)]


def landmarks(spec: dict, row: str, direction: str, col: int) -> dict:
    """Head top, chin, hip and feet rows + the body's centre column, from the bare body + head of this frame."""
    bare = {"body_type": spec["body_type"], "parts": spec["parts"][:2]}
    f = lpc.frame(bare, row, direction, col)
    ys = [y for y in range(64) if any(p[3] for p in f[y])]
    if not ys:
        return {}
    top, bot = ys[0], ys[-1]
    xs = [x for y in ys for x in range(64) if f[y][x][3]]
    h = bot - top
    return {"top": top, "chin": top + round(h * 0.40), "hip": top + round(h * 0.66), "bot": bot,
            "cx": (min(xs) + max(xs) + 1) // 2}


def reshape(img: list, shape: dict, lm: dict, direction: str) -> tuple[list, callable]:
    """Build / height / posture as row + column remaps (pixels are copied, never blended). Returns the new frame and
    a point map (x, y) -> (x, y) for anchors."""
    if not lm:
        return img, lambda x, y: (x, y)
    k = {"heavy": 2, "thin": -1}.get(shape["build"], 0)
    dh = {"tall": 3, "short": -3}.get(shape["height"], 0)
    hunch = shape["posture"] == "hunched"
    fwd = {"left": -1, "right": 1}.get(direction, 0)
    cx, chin, hip = lm["cx"], lm["chin"], lm["hip"]
    out = _blank()

    def src_x(x: int, y: int) -> int:
        if not k or y < chin:
            return x
        kk = k if y >= chin + 3 else round(k * (y - chin + 1) / 4)        # taper into the neck
        if x < cx:
            return min(cx - 1, x + kk) if kk > 0 else x + kk
        return max(cx, x - kk) if kk > 0 else x - kk

    def src_y(y: int) -> int:                                   # tall: stretch at the hip; short: squeeze there
        if dh > 0 and y < hip:
            return min(hip, y + dh)
        if dh < 0 and y < hip:
            return y + dh
        return y

    for y in range(64):
        sy = src_y(y)
        for x in range(64):
            sx = src_x(x, sy)
            if 0 <= sy < 64 and 0 <= sx < 64:
                out[y][x] = img[sy][sx]
    if hunch:                                                    # head + shoulders drop and lean forward
        dy, dx = 2, fwd
        top_cut = chin + 2 - (dh if dh > 0 else 0)
        moved = [row[:] for row in out]
        lift = [row[:] for row in out[:top_cut]]
        for y in range(top_cut):
            moved[y] = [(0, 0, 0, 0)] * 64
        for y in range(top_cut):
            ty = y + dy
            for x in range(64):
                p = lift[y][x]
                tx = x + dx
                if p[3] and 0 <= tx < 64 and ty < 64:
                    moved[ty][tx] = p
        out = moved

    def point(x: float, y: float) -> tuple[float, float]:
        nx = x
        if k and y >= chin:
            nx = x - k if x < cx else x + k
        ny = y - dh if (dh and y < hip) else y
        return nx, ny
    return out, point


def frame(ch: dict, row: str = "walk", direction: str = "down", col: int = 0, size: int = 128) -> list:
    """One composed frame of a built character (size >= 64: the 64 px body centred, room for swung weapons)."""
    spec = ch["lpc"]
    if row not in lpc.ROW_Y:
        row = "walk"
    di = 0 if row in lpc.ONE_ROW else lpc.DIRS.index(direction)
    lays = sorted(_layers(spec, row) + [(z, im, None) for z, im in
                                        C.layers(ch.get("cloth", ()), spec, row, direction, col) +
                                        H.layers(ch.get("hair", []), spec, row, direction, col)], key=lambda q: q[0])
    under = _blank()
    for z, rel, prs in lays:
        if z < F.FACE_Z:
            got = rel if isinstance(rel, list) else lpc._crop(rel, col * 64, di * 64)
            if got:
                lpc.over(under, lpc.recolour(got, prs) if prs else got)
    skin = spec["parts"][0].get("color", "light")
    sk = _ramp("body", skin) or lpc.ramp("body", "light")
    px, glow = F.features(ch["face"], spec, under, row, direction, col, sk)
    img = [list(r) for r in under]
    for (x, y), c in px.items():
        img[y][x] = c
    for z, rel, prs in lays:
        if z >= F.FACE_Z:
            got = rel if isinstance(rel, list) else lpc._crop(rel, col * 64, di * 64)
            if got:
                lpc.over(img, lpc.recolour(got, prs) if prs else got)
    g = _blank()
    for (x, y), c in glow.items():
        if 0 <= x < 64 and 0 <= y < 64:
            g[y][x] = c
    lpc.over(img, g)
    img = [[(0, 0, 0, 0) if (r, gg, b) == lpc.MAGENTA and a else (r, gg, b, a) for (r, gg, b, a) in line] for line in img]
    img, point = reshape(img, ch["shape"], landmarks(spec, row, direction, col), direction)
    off = (size - 64) // 2
    base = _blank(size)
    lpc.over(base, img, off)
    held = []
    if ch.get("weapon"):
        held.append((ch["weapon"], *W.held(ch["weapon"], row, direction, col)))
    if ch.get("off"):
        held.insert(0, (ch["off"], W.off_anchor(ch["off"], row, direction, col), None))
    behind, front = [], []
    for sp, an, prev in held:
        if an is None:
            continue
        an = dict(an)
        an["x"], an["y"] = point(an["x"], an["y"])
        p, blade, grip = W.raster(sp, an, size)
        if not an["b"]:
            for (x, y) in grip:
                if base[y][x][3]:
                    p.pop((x, y), None)
        under_fx, over_fx = W.effects(sp, p, blade, size, col, an, prev)
        if an["b"]:
            behind += [under_fx, p]
        else:
            behind.insert(0, under_fx)
            front.append(p)
        front.append(over_fx)
    out = _blank(size)
    for d in behind + [None] + front:
        if d is None:
            lpc.over(out, base)
            continue
        layer = _blank(size)
        for (x, y), c in d.items():
            if 0 <= x < size and 0 <= y < size:
                layer[y][x] = c
        lpc.over(out, layer)
    return out


# ---------------------------------------------------------------- previews + check

def lineup(entries: list, path: Path, zoom: int = 3, size: int = 128) -> None:
    """One row per character (tags or words): front, side, back, walk mid-stride, an attack frame."""
    from PIL import Image, ImageDraw
    cells = (("walk", "down", 0), ("walk", "right", 0), ("walk", "left", 0), ("walk", "up", 0), ("walk", "right", 4),
             ("slash", "right", 4), ("thrust", "down", 5))
    cw = size * zoom
    im = Image.new("RGBA", (len(cells) * cw, len(entries) * (cw + 30)), (52, 52, 62, 255))
    dr = ImageDraw.Draw(im)
    for i, e in enumerate(entries):
        tags = e if isinstance(e, list) else words(e)
        ch = build(tags)
        for j, (r, d, c) in enumerate(cells):
            f = Image.new("RGBA", (size, size))
            f.putdata([p for line in frame(ch, r, d, c, size) for p in line])
            im.alpha_composite(f.resize((cw, cw), Image.NEAREST), (j * cw, i * (cw + 30)))
        y = i * (cw + 30) + cw
        dr.text((4, y), (e if isinstance(e, str) else "tags") + "  ->  " + " ".join(tags), fill=(230, 230, 230, 255))
        if ch["report"]["ignored"]:
            dr.text((4, y + 14), "ignored: " + " ".join(ch["report"]["ignored"]), fill=(240, 150, 120, 255))
    im.save(path)


def _px(f: list) -> int:
    return sum(1 for r in f for p in r if p[3])


def check() -> None:
    tx = taxonomy()
    assert "long_messy" in tx["hair"] and "elf" in tx["species"] and "elven" in tx["ears"] and "dark_brown" in tx["colours"]
    json.dumps(tx)
    ch = build(["body:female", "age:old", "species:elf", "hair:long_messy:red", "eye:left:shut", "weapon:shashka"])
    assert not ch["report"]["ignored"], ch["report"]
    items = [p["item"] for p in ch["lpc"]["parts"]]
    assert "heads_human_female_elderly" in items and "head_ears_elven" in items and ch["hair"]["hair"] == ("long_messy", "red")
    assert not any(i.startswith(("hair_", "beards_", "torso_", "legs_", "feet_")) for i in items), items   # generated
    assert ch["shape"] == {"build": "thin", "height": "tall", "posture": "hunched"} and ch["weapon"]["kind"] == "shashka"
    assert ch["face"]["eyes"]["left"]["state"] == "shut" and ch["face"]["wrinkles"]
    bad = build(["species:unicorn", "hair:zigzag", "eyes:plaid", "body:robot", "frobnicate", "top:spacesuit"])
    assert len(bad["report"]["ignored"]) == 6, bad["report"]
    assert ch["cloth"] == DEFAULT_WEAR and build(["top:robe:purple", "hood"])["cloth"] == ["top:robe:purple", "hood"]
    assert build(["species:orc", "body:female"])["lpc"]["parts"][1]["item"] == "heads_orc_female"
    assert build(["species:dwarf"])["shape"]["height"] == "short" and build(["species:dwarf"])["hair"]["beard"]
    assert build(["species:dwarf", "height:tall"])["shape"]["height"] == "tall"        # a later tag wins
    dw = build(["species:dwarf", "hair:plain:ginger"])["hair"]
    assert dw["beard"] == ("full", "ginger"), dw                                         # beard follows the hair
    assert build(["species:vampire"])["hair"]["hair"] == ("long", "raven")
    assert build(["species:skeleton"])["hair"]["hair"] is None and build(["age:old"])["hair"]["hair"][1] == "gray"
    t = words("a weird one-eyed old haggy elf with red hair and a shashka")
    assert {"body:female", "species:elf", "age:old", "posture:hunched", "eye:left:shut"} <= set(t), t
    assert any(x.startswith("hair:") and x.endswith(":red") for x in t) and any(x.startswith("weapon:") for x in t), t
    # raw LPC parts only (no generated hair / clothes), no shape: our composer matches lpc.frame exactly
    plain = build(["body:male", "hair:bald", "wear:torso_clothes_longsleeve:white", "posture:upright"])
    a = frame(plain, "walk", "down", 0, 64)
    b = lpc.frame(plain["lpc"], "walk", "down", 0)
    assert a == b, "plain character must equal the LPC composer"
    # shape changes the silhouette the right way
    base = build(["body:male", "posture:upright"])
    wide = build(["body:male", "build:heavy", "posture:upright"])
    tall = build(["body:male", "height:tall", "posture:upright"])
    short = build(["body:male", "height:short", "posture:upright"])

    def extent(f, axis):
        pts = [(x, y) for y, r in enumerate(f) for x, p in enumerate(r) if p[3]]
        v = [p[axis] for p in pts]
        return max(v) - min(v)
    f0, fw = frame(base, size=64), frame(wide, size=64)
    assert extent(fw, 0) > extent(f0, 0)
    assert extent(frame(tall, size=64), 1) > extent(f0, 1) > extent(frame(short, size=64), 1)
    hun = build(["body:male", "posture:hunched"])
    assert frame(hun, "walk", "right", 0, 64) != frame(base, "walk", "right", 0, 64)
    # any skin colour works (not just palette keys)
    blue = build(["skin:#3050d0", "posture:upright"])
    assert frame(blue, size=64) != f0
    # weapon follows a reshaped hand
    armed = build(["build:heavy", "weapon:sword", "posture:upright"])
    assert _px(frame(armed, "slash", "right", 3)) > _px(frame(wide, "slash", "right", 3))
    robed = build(["body:female", "top:robe:purple", "hair:ponytail:red", "posture:upright"])
    for row, d in (("walk", "right"), ("slash", "down"), ("spellcast", "left"), ("hurt", "down")):
        assert _px(frame(robed, row, d, 2, 64)) > 0
    assert frame(robed, size=64) != frame(build(["body:female", "posture:upright"]), size=64)
    print("character check ok")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["check"]:
        check()
    elif args[:1] == ["taxonomy"]:
        print(json.dumps(taxonomy(), indent=1))
    else:
        out = HERE / "out"
        out.mkdir(exist_ok=True)
        if args[:1] == ["tags"]:
            entries = [args[1:]]
        else:
            entries = args or [
                "a weird one-eyed old haggy elf with red hair and a shashka",
                "a fat bald dwarf with a battleaxe",
                "a tall thin vampire woman with glowing red eyes and a rapier",
                "an orc woman with green eyes, a spear",
                "a short goblin with a scar and a dagger",
                "a werewolf with a flaming greatsword",
                "a dragonkin with a halberd",
                "a tiefling woman with a flail",
            ]
        lineup(entries, out / "characters.png")
        for e in entries:
            tags = e if isinstance(e, list) else words(e)
            r = build(tags)["report"]
            print(e if isinstance(e, str) else "tags", "->", " ".join(tags), "| ignored:", r["ignored"])
        print("written:", out / "characters.png")
