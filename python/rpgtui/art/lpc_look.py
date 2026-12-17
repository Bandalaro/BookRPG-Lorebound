"""LPC look + wardrobe (docs/features/lpc-look.md). Twin: rust/src/art/lpc_look.rs (to port; checklist in the doc).
Data: data/lpc_look.json (+ the `harmony` section of data/lpc_vocab.json). Vectors: data/lpc_look_vectors.json.

Every character stays LPC; nothing here makes pixels from a photo. Layering of the hero's look, highest first:
    player override (LOOK.md slot rows) > equipped gear (item_look, grade = finish) > description words > harmonised fill
LOOK.md (per campaign, travels with the save; dropped from world packs: a new hero starts fresh):
    | who | slot | item | color |     who = hero | npc:<id>; slot = a look slot, or item:<slug> = how that item looks
                                      when worn (from an imported picture); item - = keep, none = take off; color - = keep
API: load / save (LOOK.md), put / apply (merge), item_look / dress (gear), candidates / colours (the /look cycles),
poses / crop (previews), from_picture (image -> parts + nearest colours), section_of (wardrobe sections).
Self-check: python -m rpgtui.art.lpc_look        Rewrite the vectors: python -m rpgtui.art.lpc_look --regen
"""
from __future__ import annotations

import functools
import json
from pathlib import Path

from . import engine, lpc, lpc_words as W, pixelate
from .assetlib import slug
from .looks import toks
from ..core.store import P, write_atomic

D = json.loads((Path(__file__).parent.parent / "data" / "lpc_look.json").read_text(encoding="utf-8"))
VECTORS = Path(__file__).parent.parent / "data" / "lpc_look_vectors.json"
DOC = "LOOK.md"
HEAD = ("# LOOK\n\nThe LPC look set in the app (/look, imported pictures); presentation only. Slots not listed follow "
        "the description and the gear.\n\n| who | slot | item | color |\n|---|---|---|---|\n")
KEEP = ("", "-")


def V() -> dict:
    return W._load()


def slot_of(item: str) -> str | None:
    return V()["slot"].get(item)


def fits(item: str, bt: str, rating: str = "teen") -> bool:
    """A part this body can wear: drawn for the body type, not broken, has a walk row, not banned by the rating."""
    p = V()["P"].get(item)
    return bool(p and p["layers"] and bt in p["layers"][0]["paths"] and bt not in p.get("broken", ())
                and lpc.has_row(p, "walk") and item not in V()["rating_ban"].get(rating, ())
                and item not in V()["skip_items"])


def who_key(nid: str) -> str:
    return "hero" if nid in ("@protagonist", "hero", "") else nid


def npc_key(text: str) -> str:
    """The one npc id form, used where LOOK.md rows are saved (assetui.who_for) and looked up (stage.npc_id):
    npc:<tokens joined by ->, a typed `npc:` prefix never doubled (a `present` npc:ann-vey with no card was npc:npc-ann-vey)."""
    t = (text or "").strip()
    return "npc:" + "-".join(toks(t[4:] if t.lower().startswith("npc:") else t))


# ---------------------------------------------------------------- LOOK.md
def parse_md(text: str) -> dict:
    out: dict = {}
    for ln in text.splitlines():
        c = [x.strip() for x in ln.strip().strip("|").split("|")] if ln.strip().startswith("|") else []
        if len(c) == 4 and c[0] not in ("who", "") and not c[0].startswith("---"):
            out.setdefault(c[0], {})[c[1]] = {"item": c[2] or "-", "color": c[3] or "-"}
    return out


def dump_md(looks: dict) -> str:
    return HEAD + "".join(f"| {w} | {k} | {r['item']} | {r['color']} |\n" for w, rows in looks.items() for k, r in rows.items())


def load(game_dir) -> dict:
    """{who: {slot | item:<slug>: {"item", "color"}}} from LOOK.md ({} without one)."""
    p = P(game_dir) / DOC if game_dir is not None else None
    return parse_md(p.read_text(encoding="utf-8")) if p is not None and p.is_file() else {}


def hero_row(game_dir, row: dict | None) -> dict | None:
    """body-mutations.md: the hero's looks row with the active mutations' look words appended (the new species leads:
    lpc_words takes the first species word). LOOK.md rows still win over words (apply / dress)."""
    from ..power import mutations
    try:
        w = mutations.look_words(game_dir)
    except (OSError, ValueError):
        return row
    if not w["species"] and not w["words"]:
        return row
    text = "\n".join(x for x in [w["species"], (row or {}).get("text") or "", ", ".join(w["words"])] if x)
    return {**(row or {}), "text": text}


def save(game_dir, who: str, rows: dict) -> None:
    """Replace one character's rows (empty = the character follows words + gear again)."""
    looks = load(game_dir)
    looks[who] = {k: r for k, r in rows.items() if r["item"] not in KEEP or r["color"] not in KEEP}
    if not looks[who]:
        del looks[who]
    write_atomic(P(game_dir) / DOC, dump_md(looks))


# ---------------------------------------------------------------- merge
def colours(item: str) -> list[str]:
    """What a part's colour cycles through: its main material's schemes (+ extras), or its variants."""
    p = lpc.part(item)
    if p["recolor"]:
        mat = p["recolor"][0]["material"]
        pal = lpc._load()[1][mat]
        return list(pal["schemes"][pal["default"]]) + D["extra_colours"].get(mat, [])
    return list(p["variants"])


def _colour(sel: dict, key: str | None) -> dict:
    """Set a colour key on a selection when the part takes it (recolour ramp / variant); a variant part always ends with
    a variant (its first when the key does not fit)."""
    p = lpc.part(sel["item"])
    if p["recolor"]:
        if key and lpc.ramp(p["recolor"][0]["material"], key):
            sel["color"] = key
    elif p["variants"]:
        alias = V()["variant_alias"].get(key or "")
        sel["variant"] = next((k for k in (key, alias) if k in p["variants"]), p["variants"][0])
    return sel


def _key(sel: dict) -> str | None:
    return sel.get("color") or sel.get("variant")


def put(spec: dict, slot: str, item: str = "-", color: str = "-") -> dict:
    """A copy of spec with one slot changed: item '-' keeps the part, 'none' takes it off; color '-' keeps the old
    colour when the new part takes it. Gear / a row in the weapon or shield slot drops the words' engine weapon tag
    (engine.worded_weapon): what is equipped now is what is held."""
    if slot in ("weapon", "shield") and spec.get("engine"):
        spec = {**spec, "engine": [t for t in spec["engine"] if not t.startswith("weapon:")]}
    parts = [dict(s) for s in spec["parts"]]
    i = next((k for k, s in enumerate(parts) if (slot_of(s["item"]) or s["item"]) == slot), None)
    old = parts[i] if i is not None else {}
    if item == "none":
        if i is not None:
            del parts[i]
        return {**spec, "parts": parts}
    it = old.get("item") if item in KEEP else item
    if not it:
        return spec
    sel = {"item": it}
    if it == old.get("item") and old.get("colors"):
        sel["colors"] = old["colors"]
    _colour(sel, color if color not in KEEP else _key(old))
    if i is None:
        parts.append(sel)
    else:
        parts[i] = sel
    return {**spec, "parts": parts}


def apply(spec: dict, rows: dict | None) -> dict:
    """The player's slot rows over a spec (item:<slug> rows are read by item_look)."""
    for k, r in (rows or {}).items():
        if not k.startswith("item:"):
            spec = put(spec, k, r["item"], r["color"])
    return spec


# ---------------------------------------------------------------- items (gear + wardrobe)
def finish_step(it: dict) -> int:
    Wd, top = D["finish"]["words"], len(D["finish"]["steps"]) - 1
    s = next((Wd[x] for x in (it.get("rarity"), it.get("grade")) if x in Wd), None)
    if s is None:
        s = next((Wd[w] for w in toks(it.get("name")) if w in Wd), 0)
    return min(top, s + (1 if (it.get("upgrade") or 0) > 0 else 0))


NO_WEAR = ("consumable", "key", "misc", "manual", "book", "scroll")   # item kinds nothing wears (twin: rust NO_WEAR)


def item_look(it: dict, bt: str = "male", rows: dict | None = None, rating: str = "teen") -> tuple | None:
    """An item {name, kind?, grade?, rarity?, upgrade?} -> (slot, item, colour) or None (nothing LPC can wear).
    Shape: the first slot the name's words name (slot_rank), its parts then the slot's default, else the kind's
    default; the first that fits the body. Finish: a colour / metal word bound in the name, else the grade ladder
    (legendary arming / longsword -> the glowing sword). A picture's item:<slug> row wins over both."""
    if str(it.get("kind") or "").strip().lower() in NO_WEAR:   # live 12-16: a "manual of Cloudstep Sword" is no sword
        return None
    v = V()
    N, NC, loose, _ = W.parse([it.get("name") or ""])
    s = next((s for s in D["slot_rank"] if s in N), None)
    cands = (N[s] or []) + D["slot_default"].get(s, []) if s else D["kind_default"].get(it.get("kind") or "", [])
    pick = next((i for i in cands if fits(i, bt, rating)), None) or \
        next((f for i in cands for f in v["fallback"].get(i, ()) if fits(f, bt, rating)), None)
    row = (rows or {}).get("item:" + slug(it.get("name") or ""))
    if row and row["item"] not in KEEP + ("none",) and fits(row["item"], bt, rating):
        pick = row["item"]
    if pick is None:
        return None
    slot = slot_of(pick)
    if row and row["color"] not in KEEP:
        return slot, pick, _key(_colour({"item": pick}, row["color"]))
    c = NC.get(slot) or (loose[0] if loose else None)
    words = v["colors"].get(c, {}) if c else {}
    step = D["finish"]["steps"][finish_step(it)]
    p = lpc.part(pick)
    if p["recolor"]:
        mat = p["recolor"][0]["material"]
        key = words.get(mat) or (step["metal"] if mat == "metal" else "-")
        return slot, pick, key if key == "-" or lpc.ramp(mat, key) else "-"
    if step.get("glow") and not words and pick in D["glow"] and fits(D["glow"][pick][0], bt, rating):
        return slot, *D["glow"][pick]
    cand = [words.get("metal"), words.get("cloth"), v["variant_alias"].get(words.get("cloth") or ""), step["metal"]]
    return slot, pick, next((k for k in cand if k and k in p["variants"]), "-")    # "-": keeps the worn colour


def dress(spec: dict, gear: list[dict], rows: dict | None = None, rating: str = "teen") -> dict:
    """Spec (words) -> + equipped gear (item_look) -> + the player's slot rows: the layering order."""
    for g in gear:
        r = item_look(g, spec["body_type"], rows, rating)
        if r:
            spec = put(spec, *r)
    return covered(apply(spec, rows), rating)


def covered(spec: dict, rating: str = "teen") -> dict:
    """Never bare below the waist: gear that swaps a dress for a shirt (or a row taking the legs off) leaves no
    legs part, so plain trousers go back on. Twin: rust covered."""
    ps = spec["parts"]
    if any(slot_of(s["item"]) == "legs" or (V()["P"].get(s["item"]) or {}).get("type") == "dress" for s in ps):
        return spec
    it = next((i for i in ("legs_pants", "legs_childpants") if fits(i, spec["body_type"], rating)), None)
    return put(spec, "legs", it) if it else spec


def gear_of(game_dir) -> list[dict]:
    """The hero's equipped items with their finish facts (LOOK.md-free; read from CHARACTER.md + LOOT.md)."""
    from ..items import charsheet, loot
    lr = loot.loot_rows(game_dir)
    out = []
    for it in charsheet.parse(game_dir)["items"]:
        if it["slot"] in charsheet.SLOTS:
            row = lr.get(it["item"].lower()) or {}
            out.append({"name": it["item"], "kind": it["kind"], "rarity": row.get("rarity"), "upgrade": row.get("upgrade", 0)})
    return out


def try_on(now: dict, look: tuple, name: str, gear: list[dict] = ()) -> tuple[dict, str]:
    """The wardrobe's WITH figure + a note. Every pose of WITH equal to NOW's -> note "looks the same as your <worn
    item>" (the item itself when worn, else the gear item in that slot, else the slot), so two identical pictures are
    never shown without a reason."""
    w = put(now, *look)
    if [f for _, f in poses(w)] != [f for _, f in poses(now)]:
        return w, ""
    worn = next((g["name"] for g in gear if g["name"].lower() == name.lower()), None) or \
        next((g["name"] for g in gear if (item_look(g, now["body_type"]) or ("",))[0] == look[0]), None)
    return w, f"looks the same as your {worn or dict(D['slots']).get(look[0], look[0])}" + \
        (" (worn now)" if worn and worn.lower() == name.lower() else "")


def default_pose(section: str | None) -> str:
    """The wardrobe's first pose: weapons open on the attack frame (where the grade's metal reads best)."""
    return "attack" if section == "weapons" else "front"


def section_of(slot: str, item: str) -> str | None:
    return next((sec for k, sec in D["section_of"] if item.startswith(k) or slot == k), None)


# ---------------------------------------------------------------- /look cycles
def candidates(slot: str, bt: str, rating: str = "teen") -> list[str]:
    """The parts a slot cycles through (vocab parts that fit the body), + 'none' for a slot that may be empty."""
    if slot == "body":
        return ["body"]
    out = [i for i in V()["parts"] if slot_of(i) == slot and fits(i, bt, rating)]
    return out + ([] if slot in D["must"] else ["none"])


def selection(spec: dict, slot: str) -> dict | None:
    return next((s for s in spec["parts"] if (slot_of(s["item"]) or s["item"]) == slot), None)


# ---------------------------------------------------------------- previews
def attack_of(spec: dict) -> tuple[str, int] | None:
    w = selection(spec, "weapon")
    if not w:
        return None
    return next((r, c) for k, r, c in D["attack"] if w["item"].startswith(k))


@functools.lru_cache(maxsize=64)
def _poses(key: str) -> tuple:
    sp, n = json.loads(key), D["canvas"]
    out = [("front", engine.frame(sp, "walk", "down", 0, n)), ("side", engine.frame(sp, "walk", "right", 0, n))]
    a = attack_of(sp)
    if a:
        out.append(("attack", engine.frame(sp, a[0], "right", a[1], n)))
    return tuple(out)


def poses(spec: dict) -> tuple:
    """(label, RGBA canvas x canvas frame): front, side, + the weapon's attack frame (shoot / thrust / spellcast /
    slash), the body centred, oversize weapons whole."""
    return _poses(json.dumps({k: spec[k] for k in ("body_type", "parts", "engine") if k in spec}, sort_keys=True))


def crop(frames: list, max_w: int, max_h: int) -> list[list]:
    """Frames (RGBA, same size) -> the same window of each as rows of (r, g, b) | None (alpha >= 128): the union of
    their opaque px, head to feet: taller than max_h -> every z-th px picked (z whole, the feet row kept, never
    averaged; was cut from the feet up until 2026-12-01), cut to max_w around the centre column; height made even."""
    n = len(frames[0])
    xs = [x for f in frames for r in f for x, c in enumerate(r) if c[3] >= 128]
    ys = [y for f in frames for y, r in enumerate(f) if any(c[3] >= 128 for c in r)]
    if not xs:
        return [[[None] * 2 for _ in range(2)] for _ in frames]
    x0, x1, y0, y1 = min(xs), max(xs) + 1, min(ys), max(ys) + 1
    z = max(1, -(-(y1 - y0) // max(1, max_h)))
    if x1 - x0 > max_w * z:
        x0 = max(x0, min(n // 2 - max_w * z // 2, x1 - max_w * z))
        x1 = x0 + max_w * z
    rows = list(range(y1 - 1, y0 - 1, -z))[::-1]
    if len(rows) % 2:
        rows.insert(0, rows[0] - z)
    cols = range(x0, x1, z)
    return [[[(r, g, b) if a >= 128 else None for (r, g, b, a) in (f[y][x] for x in cols)] if y >= 0
             else [None] * len(cols) for y in rows] for f in frames]


# ---------------------------------------------------------------- ware icons (ui-merchant-skilltree-design.md 3.2)
def _bbox(px: list) -> list:
    ys = [y for y, r in enumerate(px) if any(c is not None for c in r)]
    xs = [x for r in px for x, c in enumerate(r) if c is not None]
    return [list(r[min(xs):max(xs) + 1]) for r in px[min(ys):max(ys) + 1]] if xs else [[None]]


@functools.lru_cache(maxsize=256)
def _layer(bt: str, slot: str, item: str, colour: str) -> tuple:
    """The ware's own LPC layer alone (no body): clothes walk/down 0; polearm / ranged walk/left 0 at 128; other
    weapons slash/right 3 at 128. Rows of (r, g, b) | None (alpha cut 128)."""
    sp = put({"body_type": bt, "parts": []}, slot, item, colour)
    if slot != "weapon":
        a = ("walk", "down", 0, 64)
    elif item.startswith(("weapon_polearm", "weapon_ranged")):
        a = ("walk", "left", 0, 128)
    else:
        a = ("slash", "right", 3, 128)
    return tuple(tuple(c[:3] if c[3] >= 128 else None for c in r) for r in engine.layer(sp, *a))


def ware_icon(it: dict, t: int, bt: str = "male", rows: dict | None = None, rating: str = "teen") -> tuple[list, str]:
    """An item -> (t x t rows of (r, g, b) | None, "lpc" | "bag"): its LPC layer cut to its edges, else the bag icon.
    Fits t: 1x centred; z = 2: every 2nd px; long (sides >= 2:1) with z >= 3: a 1x t x t window on its busiest part
    (most opaque px; ties -> the lowest, then rightmost window, step 2) - never a 3x pick; else every z-th px."""
    r = item_look(it, bt, rows, rating)
    if r:
        px, src = _bbox(_layer(bt, *r)), "lpc"
    else:
        from ..items import bagart
        c = bagart.icon(bagart.kind_for(it.get("kind") or "", it.get("name") or ""))
        px, src = _bbox([[None if v < 0 else bagart.rgb(v) for v in row] for row in c.px]), "bag"
    h, w = len(px), len(px[0])
    z = max(1, -(-max(h, w) // t))
    if z > 2 and max(h, w) >= 2 * min(h, w):
        _, y0, x0 = max((sum(1 for q in px[y:y + t] for c in q[x:x + t] if c is not None), y, x)
                        for y in range(0, max(1, h - t + 1), 2) for x in range(0, max(1, w - t + 1), 2))
        px = [q[x0:x0 + t] for q in px[y0:y0 + t]]
    elif z > 1:
        px = [q[::z] for q in px[::z]]
    out = [[None] * t for _ in range(t)]
    oy, ox = (t - len(px)) // 2, (t - len(px[0])) // 2
    for j, q in enumerate(px):
        for i, c in enumerate(q):
            out[oy + j][ox + i] = c
    return out, src


# ---------------------------------------------------------------- pictures -> parts + colours
def subject_colours(pic) -> list[tuple]:
    """A picture's subject colours, most used first, minus colours that look like its border (= background)."""
    C = D["picture"]
    w, h, raw = pic.w, pic.h, pic.rgba
    step, b = max(1, max(w, h) // C["step_px"]), C["border_pct"]
    cx0, cx1, cy0, cy1 = C["centre"]
    cols, border = [], []
    for y in range(0, h, step):
        for x in range(0, w, step):
            i = (y * w + x) * 4
            if raw[i + 3] < 128:
                continue
            c = (raw[i], raw[i + 1], raw[i + 2])
            if 100 * x < w * b or 100 * x > w * (100 - b) or 100 * y < h * b or 100 * y > h * (100 - b):
                border.append(c)
            elif w * cx0 < 100 * x < w * cx1 and h * cy0 < 100 * y < h * cy1:
                cols.append(c)
    if not cols:
        return []
    clusters = pixelate.median_cut(cols, C["k"])
    bg = pixelate.median_cut(border, C["k_bg"]) if border else []
    count = {c: 0 for c in clusters}
    for c in cols:
        count[min(clusters, key=lambda q: (pixelate.dist(c, q), q))] += 1
    ranked = sorted(clusters, key=lambda c: (-count[c], c))
    return [c for c in ranked if all(pixelate.dist(c, q) > C["bg_dist"] for q in bg)] or ranked


def _ramp_of(item: str, key: str):
    p = lpc.part(item)
    if p["recolor"]:
        return lpc.ramp(p["recolor"][0]["material"], key)
    return lpc.ramp("metal", key) or lpc.ramp("cloth", key) or lpc.ramp("cloth", V()["variant_alias"].get(key, ""))


def nearest(item: str, rgb: tuple) -> str:
    """The colour key of this part whose ramp's lit shade (index len * 2 // 3) is nearest to rgb (ties: list order); '-' if none."""
    best, bd = "-", None
    for k in colours(item):
        r = _ramp_of(item, k)
        if r:
            d = pixelate.dist(r[len(r) * 2 // 3], rgb)
            if bd is None or d < bd:
                best, bd = k, d
    return best


def from_picture(pic, tag: str, target: str = "", words: str = "", spec: dict | None = None) -> dict:
    """Image + tag (+ the target / caption words) -> LOOK rows {slot | item:<slug>: {item, color}}; {} = no look.
    hero / npc: the subject colours dress main (outer, else torso), legs, cape; outfit:<slot>: that slot's part (from
    the words, else the worn one, else the slot default) in the nearest colour; weapon / a worn item: item:<slug>."""
    cols = subject_colours(pic)
    spec = spec or {"body_type": "male", "parts": []}
    bt = spec["body_type"]
    if not cols:
        return {}
    kind, _, sub = tag.partition(":")
    N = W.parse([words])[0]

    def worn(slot):
        named = next((i for i in (N.get(slot) or []) if fits(i, bt)), None)
        cur = selection(spec, slot)
        item = named or (cur["item"] if cur else next((i for i in D["slot_default"].get(slot, []) if fits(i, bt)), None))
        return ("-" if not named and cur else item), item
    rows = {}
    if kind in ("hero", "npc"):
        slots = ["outer" if selection(spec, "outer") else "torso", "legs"] + (["cape"] if selection(spec, "cape") else [])
        for s, c in zip(slots, cols):
            show, item = worn(s)
            if item:
                rows[s] = {"item": show, "color": nearest(item, c)}
    elif kind == "outfit":
        s = next((s for s in D["slot_rank"] if N.get(s)), None) or D["outfit_slot"].get(sub, sub)
        show, item = worn(s) if slot_of_known(s) else ("-", None)
        if item:
            rows[s] = {"item": show if selection(spec, s) else item, "color": nearest(item, cols[0])}
    else:
        r = item_look({"name": f"{target} {words}".strip(), "kind": "weapon" if kind == "weapon" else ""}, bt)
        if r:
            rows["item:" + slug(target)] = {"item": r[1], "color": nearest(r[1], cols[0])}
    return rows


def slot_of_known(slot: str) -> bool:
    return slot in V()["order"]


# ---------------------------------------------------------------- vectors + self-check
POC = {   # the three descriptions of the 2026-11-29 POC (desc_poc.py)
    "red_samurai": ["she/her", "A tall woman with long red hair, wearing black plate armour and a crimson cloak. She carries a katana."],
    "old_wizard": ["he/him", "An old man with a long white beard and grey hair, in a blue robe and a pointed hat, holding a staff."],
    "rogue": ["he/him", "A lean young thief with short black hair, dark leather armour, a hood, brown boots and two daggers."],
}
ITEMS = [   # wardrobe try-on: shape by type words, finish by grade / rarity / +N
    {"name": "Arming Sword", "kind": "weapon", "grade": "common"}, {"name": "Arming Sword", "kind": "weapon", "grade": "fine"},
    {"name": "Arming Sword", "kind": "weapon", "grade": "masterwork"}, {"name": "Arming Sword", "kind": "weapon", "rarity": "epic"},
    {"name": "Arming Sword", "kind": "weapon", "rarity": "legendary"}, {"name": "Katana", "kind": "weapon", "rarity": "epic"},
    {"name": "Rapier", "kind": "weapon"}, {"name": "Steel Longsword", "kind": "weapon", "grade": "common"},
    {"name": "Hunting Spear", "kind": "weapon", "grade": "fine"}, {"name": "Recurve Bow", "kind": "weapon", "rarity": "rare"},
    {"name": "Oak Staff", "kind": "weapon"}, {"name": "War Axe", "kind": "weapon", "upgrade": 2},
    {"name": "Kite Shield", "kind": "shield"}, {"name": "Moon Blade", "kind": "weapon", "rarity": "legendary"},
    {"name": "Leather Armour", "kind": "armor", "grade": "fine"}, {"name": "Plate Armour", "kind": "armor", "rarity": "epic"},
    {"name": "Legion Armour", "kind": "armor"}, {"name": "Iron Helm", "kind": "armor"}, {"name": "Gold Necklace", "kind": "trinket"},
    {"name": "Silver Ring", "kind": "trinket"}, {"name": "Leather Belt", "kind": "outfit"}, {"name": "Steel Bracers", "kind": "armor"},
    {"name": "Crimson Cloak", "kind": "outfit"}, {"name": "Wizard Hat", "kind": "outfit"}, {"name": "Riding Boots", "kind": "outfit"},
    {"name": "Wool Tunic", "kind": "outfit"}, {"name": "Healing Draught", "kind": "consumable"},
]
PICS = [("figure_white.png", "hero", "", ""), ("figure_white.png", "outfit:torso", "", "plate armour"),
        ("sword_alpha.png", "weapon", "Moon Blade", ""), ("scene.png", "outfit:cloak", "", ""),
        ("palette_trns.png", "item", "Silver Ring", "")]


def _desc(name):
    return W.spec("poc-world", "@protagonist", POC[name], None, (), (), None, None, "teen")


def _digest(px) -> str:
    import hashlib
    return hashlib.sha256(bytes(v for r in px for c in r for v in c)).hexdigest()[:16]


def vectors() -> dict:
    hero = _desc("red_samurai")
    rows = {"hair": {"item": "hair_braid", "color": "-"}, "outer": {"item": "none", "color": "-"},
            "torso": {"item": "-", "color": "maroon"}, "item:moon-blade": {"item": "weapon_sword_saber", "color": "-"}}
    gear = [{"name": "Moon Blade", "kind": "weapon", "rarity": "legendary"}, {"name": "Iron Helm", "kind": "armor"}]
    from .pixelate import from_path
    return {
        "desc": {k: _desc(k) for k in POC},
        "items": [{"in": it, "female": list(item_look(it, "female") or []), "male": list(item_look(it, "male") or [])}
                  for it in ITEMS],
        "steps": [finish_step(it) for it in ITEMS],
        "sections": [section_of(r[0], r[1]) if (r := item_look(it)) else None for it in ITEMS],
        "nearest": [[i, list(c), nearest(i, c)] for i, c in (("torso_clothes_longsleeve", (200, 30, 40)),
                    ("torso_armour_plate", (20, 20, 24)), ("weapon_sword_arming", (230, 200, 80)),
                    ("hat_magic_wizard", (40, 60, 160)), ("body", (120, 80, 50)), ("hair_long", (240, 240, 235)))],
        "pictures": [[f, t, tg, w, [list(c) for c in subject_colours(from_path(pixelate.FIXTURES / f))],
                      from_picture(from_path(pixelate.FIXTURES / f), t, tg, w, hero)] for f, t, tg, w in PICS],
        "merge": {"spec": hero, "gear": gear, "rows": rows, "out": dress(hero, gear, rows)},
        "md": dump_md({"hero": rows, "npc:ann-vey": {"torso": {"item": "-", "color": "red"}}}),
        "frames": {k: [[lab, _digest(f)] for lab, f in poses(_desc(k))] for k in POC},
    }


def check(regen: bool = False) -> None:
    if not lpc.available():
        print("lpc_look: assets/lpc not installed — skipped")
        return
    got = vectors()
    if regen:
        VECTORS.write_text(json.dumps(got, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print("lpc_look: vectors rewritten")
        return
    want = json.loads(VECTORS.read_text(encoding="utf-8"))
    for k in want:
        assert json.loads(json.dumps(got[k])) == want[k], f"lpc_look vector {k} differs (run --regen if intended)"
    # 1 faithful hero: words bound to their nouns, long hair not a ponytail, the katana + cape drawn, no clash
    sam, wiz, rog = (got["desc"][k] for k in POC)
    S = {s["item"]: s for s in sam["parts"]}
    assert S["torso_armour_plate"]["color"] == "all.lpcr.black" and any(i.startswith("cape_") and S[i]["color"] == "red" for i in S)
    assert any(i.startswith("hair_") and "tied" not in i and "ponytail" not in i for i in S), S
    kat = {"body_type": "female", "parts": [{"item": "weapon_sword_katana", "variant": "katana"}]}
    assert any(c[3] for r in lpc.frame(kat) for c in r), "the katana is drawn in the walk frame"
    Wz = {s["item"]: s for s in wiz["parts"]}
    assert "hat_magic_wizard" in Wz and Wz["beards_winter"]["color"] == "white"
    top = next(s for s in wiz["parts"] if slot_of(s["item"]) == "torso")
    legs = next(s for s in wiz["parts"] if slot_of(s["item"]) == "legs")
    assert top["color"] == legs["color"] == "blue", (top, legs)       # a robe: the legs follow it
    H = V()["harmony"]
    for sp in (sam, rog):   # every harmonised cloth colour is a worded one or a companion of the anchor
        worded = {_key(s) for s in sp["parts"] if sp["why"].get(slot_of(s["item"]) or "") in ("npc", "equip")}
        for s in sp["parts"]:
            if sp["why"].get(slot_of(s["item"]) or "") == "seed" and slot_of(s["item"]) in ("legs", "feet", "torso"):
                assert _key(s) in worded or any(_key(s) in c for c in H["companion"].values()), s
    # 5 wardrobe: grade ladder on one sword, legendary glows, a consumable has no look
    sw = [r["male"] for r in got["items"][:5]]
    assert [x[2] for x in sw[:4]] == ["iron", "steel", "silver", "gold"] and sw[4][1] == "weapon_sword_glowsword", sw
    assert got["items"][-1]["male"] == [] and got["sections"][0] == "weapons" and "armour" in got["sections"]
    assert {"clothes", "accessories"} <= set(got["sections"])
    # 5b try-on: WITH differs from NOW in some pose, or a note says why not (the bag's equipped letter-opener showed
    # two identical pictures); weapons open on the attack frame
    gear = [{"name": "Arming Sword", "kind": "weapon"}]
    worn = dress(sam, gear)
    for it in ITEMS:
        r = item_look(it, worn["body_type"])
        if r:
            w, note = try_on(worn, r, it["name"], gear)
            assert note or [f for _, f in poses(w)] != [f for _, f in poses(worn)], it
    assert try_on(worn, item_look(ITEMS[0]), "Arming Sword", gear)[1] == "looks the same as your Arming Sword (worn now)"
    assert default_pose("weapons") == "attack" and default_pose("armour") == "front"
    # 3 override: layering player > gear > words; reset = no rows
    m = got["merge"]["out"]
    assert selection(m, "outer") is None and selection(m, "hair")["item"] == "hair_braid"
    assert selection(m, "weapon")["item"] == "weapon_sword_saber" and _key(selection(m, "torso")) == "maroon"
    assert selection(m, "hat")["color"] == "iron" and dress(sam, [], {}) == sam
    assert parse_md(got["md"])["npc:ann-vey"]["torso"]["color"] == "red"
    # 2 pictures: a sword picture gives a weapon row; an empty picture gives no look (the POC IndexError)
    assert "item:moon-blade" in got["pictures"][2][5] and got["pictures"][0][5]
    assert from_picture(pixelate.Picture(1, 1, bytes(4)), "outfit:torso") == {}
    fr = crop([f for _, f in poses(sam)], 60, 40)
    assert len({(len(f), len(f[0])) for f in fr}) == 1 and len(fr[0]) % 2 == 0 and len(fr[0][0]) <= 60
    sh = crop([f for _, f in poses(sam)], 60, 24)          # a short panel: whole figure, picked (head + feet kept)
    assert len(sh[0]) <= 24 and any(any(f[-1]) for f in sh) and any(any(r) for f in sh for r in f[:2])
    print(f"lpc_look ok — {len(ITEMS)} items, {len(PICS)} pictures, 3 POC descriptions")


if __name__ == "__main__":
    import sys
    check("--regen" in sys.argv)
