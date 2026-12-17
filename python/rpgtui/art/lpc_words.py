"""LPC word mapper: save text in, lpc spec out (docs/features/lpc-art.md, "the save dresses everyone").
Twin: rust/src/art/lpc_words.rs (to port). Data: data/lpc_vocab.json (hand sections + `parts`, generated from
assets/lpc/index.json tags by `python -m rpgtui.art.lpc_words build`). Vectors: data/lpc_words_vectors.json.

    spec(world_key, npc_id, npc_text, faction_id, faction_text, world_text, lens, equip, rating) -> dict
        same inputs as npckit.npc (+ rating = engine_native.rating_art: modest | teen | mature), cached;
        {"lpc": False, "species": w} when LPC cannot draw that species (the band then uses npckit),
        else an lpc spec {"body_type", "parts": [...]} + {"why": {slot: source}, "g", "age", "species", "seed"}
        (+ "g_guess": "name" when no pronouns/gender line or gendered word decided g: debug only).
    figure(spec, row, direction) -> Fig: a 64x96 band figure (rows of (r, g, b) | None, feet on row 94) + .down
        (the bob pose) + .hi(d) (the Scale2x / Scale4x figure for the HD band) + .spec. Cached: the Stage keys on id().
    scene_row(text) -> "combat_idle" | "sit" | "walk" (the scene's action -> animation row).

Priority per slot: equipment > npc words > faction livery > role words > world words > seed (as npckit).
Seed = fnv1a32("world_key|npc_id"), WR.roll per key: the same NPC always gets the same look.
Never a part that is broken for the body type or has no walk row; never a rating-banned part; always a torso and legs.

Self-check: python -m rpgtui.art.lpc_words        Rebuild vocab parts: python -m rpgtui.art.lpc_words build
"""
from __future__ import annotations

import functools
import json
import re
from pathlib import Path

from . import engine, lpc, pixelup, wordread as WR
from .looks import toks

VOCAB = Path(__file__).resolve().parent.parent / "data" / "lpc_vocab.json"
VECTORS = Path(__file__).resolve().parent.parent / "data" / "lpc_words_vectors.json"
PAD = 33                     # figure row of LPC frame row 0: the frame's feet (row 61) land on the kit's feet row 94
SPLIT = re.compile(r"[,;.()\n]+")
AGE = re.compile(r"\bage[ds]?\s*:?\s*(\d{1,3})\b|(?:^|[,;]\s*)(\d{1,3})\s*(?=[,;]|\s*(?:years?|yo)\b)")
V: dict = {}


def _load() -> dict:
    if not V:
        v = json.loads(VOCAB.read_text(encoding="utf-8"))
        P = lpc._load()[0]
        st = v["slot_of_type"]
        slot = {i: ("body" if P[i]["type"] == "body" else st.get(P[i]["type"])) for i in P}
        wi: dict = {}
        for item, words in v["parts"].items():
            for w in words:
                wi.setdefault(w, []).append(item)
        for w, items in v["items"].items():       # hand items replace the tag matches in the slots they cover
            ss = {slot[i] for i in items}
            wi[w] = list(dict.fromkeys(items + [i for i in wi.get(w, []) if slot[i] not in ss]))
        nouns = {w: s for w, s in v["nouns"].items()}
        for w, items in wi.items():                  # a word whose parts all sit in one slot names that slot
            ss = {slot[i] for i in items}
            if len(ss) == 1 and w not in nouns:
                nouns[w] = ss.pop()
        roles = {}
        for w, r in v["roles"].items():               # "paladin": "knight" -> the knight entry
            while isinstance(r, str):
                r = v["roles"][r]
            roles[w] = r
        exact = set(wi) | set(nouns) | set(v["colors"]) | set(v["syn"].values())
        cloth = lpc._load()[1]["cloth"]["schemes"]["ulpc"]
        V.update(v, P=P, slot=slot, wi=wi, noun=nouns, role=roles, exact=exact, colours=set(v["colors"]),
                 cloth_mid=[(r, lpc._rgb(h[3])) for r, h in cloth.items()])
    return V


# ---------------------------------------------------------------- reading
def pick(seed: int, key: str, items: list):
    return items[WR.roll(seed, key) % len(items)] if items else None


def chance(seed: int, key: str, pct: int) -> bool:
    return WR.roll(seed, key) % 100 < pct


def _items(word: str, slot: str) -> list | None:
    """The parts a word names in a slot, None when it names the slot but no part ("hair", "shirt")."""
    its = [i for i in V["wi"].get(word, ()) if V["slot"][i] == slot]
    return its or None


def parse(lines) -> tuple[dict, dict, list, set]:
    """Text -> ({slot: [items] | None}, {slot: colour word}, [loose colour words], {negated tags}).
    Per segment (split on , ; . ( ) newlines): nouns name slots (a part word whose parts sit in one slot is a noun),
    words that span slots narrow the named slots' parts ("long" + "hair"); a colour word binds to the next noun,
    else the previous one, else it is loose. The first segment that names a slot's parts wins."""
    named, col, loose, neg = {}, {}, [], set()
    for line in lines:
        for seg in SPLIT.split(line):
            tags, no = WR.read(seg, V["exact"], V["syn"], (), V["colours"])
            neg |= set(no)
            local: dict = {}
            for t in tags:
                s = V["noun"].get(t)
                if s:
                    its = _items(t, s)
                    if s not in local or local[s] is None:
                        local[s] = its
                    elif its:
                        local[s] = [i for i in local[s] if i in its] or local[s]
            for t in tags:
                if V["noun"].get(t) or t not in V["wi"]:
                    continue
                for s in list(local):
                    sub = _items(t, s)
                    if sub:
                        local[s] = sub if local[s] is None else [i for i in local[s] if i in sub] or local[s]
            for s, its in local.items():
                if named.get(s) is None:
                    named[s] = its
            at = [(i, V["noun"][t]) for i, t in enumerate(tags) if t in V["noun"]]
            for i, t in enumerate(tags):
                if t not in V["colours"]:
                    continue
                s = next((s for j, s in at if j > i), None) or next((s for j, s in reversed(at) if j < i), None)
                if s:
                    col.setdefault(s, t)
                else:
                    loose.append(t)
    return named, col, loose, neg


def _field(x: str) -> str:
    return x.split(":", 1)[0].strip().lower() if ":" in x else ""


def _lines(t) -> list:
    return [t or ""] if isinstance(t, str) or t is None else list(t)


def scene_row(text: str | None) -> str:
    ws = set(toks(text))
    return next((r for r, words in _load()["rows"].items() if ws & set(words)), "walk")


# ---------------------------------------------------------------- the spec
def spec(world_key, npc_id, npc_text=(), faction_id=None, faction_text=(), world_text=(), lens=None, equip=None,
         rating="teen") -> dict:
    eq = tuple(sorted((k, v or "") for k, v in dict(equip).items())) if equip is not None else None
    t = lambda x: x if isinstance(x, str) or x is None else tuple(x)   # noqa: E731
    return _spec(world_key, npc_id, t(npc_text), faction_id or None, t(faction_text), t(world_text), lens or None, eq,
                 rating or "teen")


def _species_word(look: list[str]) -> str | None:
    """The first species word of the look lines. A species word is only a modifier (no species) when it is the
    first part of a hyphenated word ("ghost-thread"; "half-elf" = elf) or the next word in the same phrase is a
    `species_mod` noun ("wolf pelt", "fox mask", "dragon slayer")."""
    for x in look:
        for ph in re.split(r"[,.;:!?()]", x):
            ws = toks(" ".join(p.rsplit("-", 1)[-1] for p in ph.split()))
            for i, w in enumerate(ws):
                if w in V["species"] and not (i + 1 < len(ws) and ws[i + 1] in V["species_mod"]):
                    return w
    return None


@functools.lru_cache(maxsize=256)
def _spec(world_key, npc_id, npc_text, faction_id, faction_text, world_text, lens, equip, rating):
    _load()
    P, seed = V["P"], WR.fnv1a32(f"{world_key}|{npc_id}".encode())
    lines = _lines(npc_text)
    look = [x for x in lines if _field(x) not in V["about"]]
    who = [x for x in lines if _field(x) != "expression"]            # look + identity: roles, age, species
    lt, wt = [toks(x) for x in look], [w for x in who for w in toks(x)]
    lw = {w for ws in lt for w in ws}
    # ---- who: species, gender, age, build
    # in a hyphenated word only the head (last part) names a species: "half-elf" = elf, "ghost-thread" = no species
    sp_word = _species_word(look)
    sp = V["species"].get(sp_word) if sp_word else V["species"]["human"]
    if sp is False:
        return {"lpc": False, "species": sp_word, "seed": seed}
    said = [V["gender"][w] for x in lines if _field(x) in ("pronouns", "gender") for w in toks(x.split(":", 1)[1])
            if w in V["gender"]]
    n = {"f": 0, "m": 0}
    for x in lines:
        for w in toks(x):
            if V["gender"].get(w) in n:
                n[V["gender"][w]] += 1
    g = (said or [None])[0] or ("f" if n["f"] > n["m"] else "m" if n["m"] > n["f"] else "x")
    guess = None
    if g == "x" and said:          # an explicit they/them line: the body by the stable seed, never by the name
        g = pick(seed, "gender", ["f", "m"])
    elif g == "x":   # ponytail: last resort, a first name's ending (identity line, else the id); misses Ruth / Iris
        guess = "name"
        idl = next((x.split(":", 1)[1] for x in lines if _field(x) == "identity"), "") or npc_id.split(":")[-1]
        first = (toks(idl) or [""])[0]
        g = "f" if len(first) > 2 and any(first.endswith(e) for e in V["name_f"]) else "m"
    yrs = None
    if (m := next((m for x in who if (m := AGE.search(x))), None)):
        yrs = int(m.group(1) or m.group(2))
    for i, w in enumerate(wt):                         # "a nineteen-year-old", "73 years old"
        if w in ("year", "years") and i + 1 < len(wt) and wt[i + 1] == "old" and yrs is None:
            nums = [int(x) if x.isdigit() else V["numbers"].get(x, 0) for x in wt[max(0, i - 2):i]]
            yrs = sum(nums) or None
    if yrs is not None:
        age = next(a for top, a in V["age_years"] if yrs < top)
    else:
        age = next((V["age_words"][w] for i, w in enumerate(wt) if w in V["age_words"]
                    and not (w == "old" and i and wt[i - 1] in ("year", "years"))), None) or \
            pick(seed, "age", [a for a, k in V["age_seed"] for _ in range(k)])
    build = "muscular" if lw & set(V["muscular"]) else "plump" if lw & set(V["plump"]) else \
        "gaunt" if lw & set(V["gaunt"]) else ""
    if age == "child":
        bt = "child"
    elif age == "teen":
        bt = "teen"
    elif build == "muscular" and g == "m" and rating != "modest":
        bt = "muscular"
    else:
        bt = "female" if g == "f" else "male"
    ban = set(V["rating_ban"].get(rating, ())) | set(V["skip_items"])

    def ok(i):
        p = P.get(i)
        return bool(p and p["layers"] and bt in p["layers"][0]["paths"] and bt not in p.get("broken", ())
                    and lpc.has_row(p, "walk") and i not in ban)

    # ---- words: equipment, the npc's own, the faction's, roles, world
    N, NC, loose, neg = parse(look)
    F, FC, _, _ = parse(_lines(faction_text)) if faction_id else ({}, {}, [], set())
    E, EC = {}, {}
    eq = dict(equip or ())
    for key in V["equip"]:                           # STATE `equipped`: each item only dresses its own slots
        if eq.get(key):
            e, ec, _, _ = parse([eq[key]])
            for s in V["equip"][key]:
                if s in e:
                    E.setdefault(s, e[s])
                if s in ec:
                    EC.setdefault(s, ec[s])
    bare = {s for s, keys in V["equip_bare"].items()            # given and all empty: nothing seeded there
            if any(k in eq for k in keys) and not any(eq.get(k) for k in keys)}
    off = {V["noun"][t] for t in neg if t in V["noun"]}                 # "no hat"
    offi = {i for t in neg for i in V["wi"].get(t, ())}
    roles = [V["role"][w] for w in wt + [w[:-1] for w in wt if w.endswith("s")] if w in V["role"]]
    wtoks = {w for x in _lines(world_text) + _lines(lens) for w in toks(x)}
    era = next((r["era"] for r in roles if "era" in r), None) or ("modern" if wtoks & set(V["modern"]) else "period")
    S = V["seed"]
    gk = "f" if g == "f" else "m"
    parts, why = {}, {}

    def choose(items, key):
        """The eligible parts of a list (else their fallbacks), one picked by the seed; None if none fits."""
        if not items:
            return None
        live = [i for i in items if ok(i) and i not in offi]
        if not live:
            live = [f for i in items for f in V["fallback"].get(i, ()) if ok(f) and f not in offi]
        return pick(seed, key, sorted(set(live), key=live.index))

    def role_hint(slot):
        for r in roles:
            h = r.get(slot)
            if h is None:
                continue
            pct = 100
            if isinstance(h, dict) and "items" in h:
                h, pct = h["items"], h.get("pct", 100)
            if isinstance(h, dict):
                h = h.get(gk, [])
            if h:
                return h, pct
        return None, 0

    done, moved = set(), {}

    def put(slot, item, src):
        if item:
            s = V["slot"][item]                       # a fallback may land in another slot (coat -> shirt)
            if s not in parts or why.get(s) in ("seed", "role"):
                parts[s], why[s] = item, src
                done.add(slot)
                if s != slot:
                    moved[s] = slot                   # ... and takes that slot's colour words

    def fill(slot, must=False, seeds=(), pct=0, kid_ok=True):
        if slot in off and not (slot == "legs" or (slot == "torso" and (gk == "f" or rating == "modest"))):
            return                                     # "no hat"; "shirtless" only for a man, and never all-ages
        if slot in E and slot not in parts:
            put(slot, choose(E[slot] or [], slot), "equip")
        if slot in parts or slot in done:
            return
        if N.get(slot):
            put(slot, choose(N[slot], slot), "npc")
            if slot in parts or slot in done:
                return
        named = slot in N
        if F.get(slot):
            put(slot, choose(F[slot], slot), "faction")
            if slot in parts:
                return
        if slot in bare or (not kid_ok and bt == "child"):
            return
        h, p = role_hint(slot)
        if h and (named or must or chance(seed, slot + "?r", p)):
            put(slot, choose(h, slot), "role")
            if slot in parts:
                return
        if seeds and (named or must or chance(seed, slot + "?", pct)):
            put(slot, choose(list(seeds), slot), "seed")
        if (named or must) and slot not in parts:     # asked for, no pool fits: any part of the slot this body wears
            put(slot, choose([i for i in P if V["slot"][i] == slot and i in V["parts"]], slot + "!"), "npc" if named else "seed")

    # ---- body + head
    if sp.get("body"):
        parts["body"], why["body"] = sp["body"], "npc"
    else:
        parts["body"], why["body"] = "body", "seed"
    H = V["heads"][sp["head"]]
    want = [("child" if bt == "child" else None), (f"elder_{gk}" if age == "elder" else None),
            (f"teen_{gk}" if bt == "teen" else None), (f"{build}_{gk}" if build else None), gk]
    head = next((H[k] for k in want if k and k in H and ok(H[k])), None) or \
        next((V["heads"]["human"][k] for k in want if k and k in V["heads"]["human"] and ok(V["heads"]["human"][k])), None)
    if head:
        parts["head"], why["head"] = head, "npc" if sp_word else "seed"
    for s in ("ears", "horns", "tail", "wings"):
        if sp.get(s):
            put(s, choose(sp[s], s), "npc")
        elif N.get(s):   # body-mutations.md: a grown part the look words name (horns, wings, a lizard tail)
            put(s, choose(N[s], s), "npc")
    # ---- hair
    if sp.get("hair") is not False and not (lw & set(V["bald"])):
        pool = S["hair"]["child"] if bt == "child" else S["hair"][f"elder_{gk}"] if age == "elder" else S["hair"][gk]
        fill("hair", must=True, seeds=pool)
    if gk == "m" and bt != "child":                  # facial hair: only when the person's own words ask for it
        for s in ("beard", "mustache"):
            if N.get(s) or E.get(s):
                fill(s)
    # ---- outfit
    def gpool(table):
        t = table.get(era, table) if isinstance(table, dict) else table
        return t.get(gk, []) if isinstance(t, dict) else t
    if bt == "child":
        fill("torso", must=True, seeds=S["torso"]["child"])
        fill("legs", must=True, seeds=S["legs"]["child"])
    else:
        fill("outer", seeds=gpool(S["outer"]), pct=S["pct"]["outer"][era])
        fill("torso", must=True, seeds=gpool(S["torso"]))
        fill("legs", must="torso" not in parts or P[parts["torso"]]["type"] != "dress", seeds=gpool(S["legs"]))
    fill("feet", must=bt != "child", seeds=S["feet"][era])
    fill("belt", seeds=S["belt"], pct=S["pct"]["belt"][era])
    fill("cape")
    fill("neck")
    fill("hat", seeds=S["hat"][era], pct=S["pct"]["hat"][era])
    fill("back", kid_ok=False)
    fill("shield", kid_ok=False)
    fill("weapon", kid_ok=False)
    if age == "elder" and "weapon" not in parts and "weapon" not in bare and era == "period" \
            and chance(seed, "cane", S["pct"]["cane"]) and ok("weapon_polearm_cane"):
        put("weapon", "weapon_polearm_cane", "seed")
    # ---- colours: equipment > npc (bound, then loose) > faction livery > role > seed
    cw = {}                                            # slot -> colour word / {material: key}
    for src in (EC, NC):
        for s, c in src.items():
            cw.setdefault(s, V["colors"][c])
    for s, frm in moved.items():
        if frm in cw:
            cw[s] = cw[frm]
    for c in loose:
        if c in V["hair_words"]:
            cw.setdefault("hair", V["colors"][c])
        elif c in V["skin_words"]:
            cw.setdefault("skin", V["colors"][c])
        else:
            s = next((s for s in ("outer", "torso", "legs") if s in parts and s not in cw), None)
            if s:
                cw[s] = V["colors"][c]
    if faction_id:
        fs = WR.fnv1a32(f"{world_key}|{faction_id}".encode())
        fw = _lines(faction_text)
        lv = WR.colours(fs, WR.words(fw) + ([] if any(fw) else WR.words(faction_id)))
        r = [_ramp(lv[k]) for k in ("primary", "secondary", "accent")]
        for s, c in FC.items():
            cw.setdefault(s, V["colors"][c])
        cw.setdefault("outer" if "outer" in parts else "torso", {"cloth": r[0]})
        cw.setdefault("legs", {"cloth": r[1]})
        for s in ("cape", "hat", "belt", "neck"):
            cw.setdefault(s, {"cloth": r[2]})
    for r in roles:
        for s, pool in r.get("colors", {}).items():
            if s not in cw:
                c = pick(seed, s + "#r", pool)
                cw[s] = {"cloth": c, "metal": c}
    _harmonise(cw, parts, seed, bool(lw & set(V["harmony"]["robe_words"])))
    skin =(cw.get("skin") or {}).get("body") or pick(seed, "skin", sp.get("skin") or S["skin"])
    if age == "elder" and chance(seed, "grey", S["pct"]["grey"]) and "hair" not in (EC | NC) and \
            not (set(loose) & set(V["hair_words"])):
        hair = pick(seed, "hairc", S["hair_old"])
    else:
        hair = (cw.get("hair") or {}).get("hair") or pick(seed, "hairc", S["hair_color"])
    eye = (cw.get("eyes") or {}).get("eye") or pick(seed, "eye", S["eye"])
    seedc = {"torso": S["top"][era], "outer": S["top"][era], "cape": S["accent"], "hat": S["top"][era],
             "legs": S["bottom"], "feet": S["shoe"], "belt": S["shoe"], "back": S["bottom"], "neck": S["accent"]}
    out = []
    for s in V["order"]:
        item = parts.get(s)
        if not item:
            continue
        p, sel = P[item], {"item": item}
        if p["recolor"]:
            mat = p["recolor"][0]["material"]
            own_hair = (cw.get(s) or {}).get("hair") if s in ("beard", "mustache") else None   # "a white beard"
            want = own_hair or {"body": skin, "hair": hair, "eye": eye}.get(mat) or (cw.get(s) or {}).get(mat)
            if not want:
                want = pick(seed, s + "#", seedc.get(s, S["top"][era])) if mat == "cloth" else \
                    pick(seed, s + "#", S["metal"]) if mat == "metal" else \
                    pick(seed, s + "#", S["wood"]) if mat == "wood" else None
            if want and lpc.ramp(mat, want):
                sel["color"] = want
            if s == "head" and len(p["recolor"]) > 1:
                sel["colors"] = {"eyes": eye}
        elif p["variants"]:
            c = cw.get(s) or {}
            vs = p["variants"]
            cand = [c.get("cloth"), c.get("metal"), V["variant_alias"].get(c.get("cloth") or "")]
            own = s in (EC | NC)                       # the person's own colour word beats a crown's own gold
            sel["variant"] = next((k for k in cand if k in vs and own), None) or \
                next((k for k in V["variant_first"].get(item, ()) if k in vs), None) or \
                next((k for k in cand if k in vs), None) or \
                pick(seed, s + "#v", [v for v in vs if v in seedc.get(s, ())] or vs)
        out.append(sel)
    from .engine import npc_tags                       # the v2 engine's own tags: build, height, eyes, scars
    return {"lpc": True, "body_type": bt, "parts": out, "why": {s: why[s] for s in V["order"] if s in why},
            "g": g, "age": age, "species": sp_word or "human", "seed": seed, "engine": npc_tags(look, seed, build),
            **({"g_guess": guess} if guess else {})}


NO_FILL = frozenset(("body", "head", "ears", "horns", "tail", "wings", "beard", "mustache", "hair"))


def _harmonise(cw: dict, parts: dict, seed: int, robe: bool) -> None:
    """lpc-look.md "Harmonised fill": every worn slot the words left uncoloured gets {cloth, metal} from the anchor
    colour (data: vocab `harmony`): accents repeat it, the rest take an equally good neutral companion (seed pick)."""
    H = V["harmony"]

    def wc(s, m):
        k = (cw.get(s) or {}).get(m) if s in parts else None
        return k if k and lpc.ramp(m, k) else None
    anchor = next((wc(s, "cloth") for s in H["anchor_order"] if wc(s, "cloth")), None) or \
        next((H["metal_cloth"][wc(s, "metal")] for s in H["anchor_order"] if wc(s, "metal") in H["metal_cloth"]), None)
    metal = next((wc(s, "metal") for s in V["order"] if wc(s, "metal")), None) or pick(seed, "metal~", H["metal"])
    if anchor is None:                                  # no colour worded at all: the anchor dresses the main top
        anchor = pick(seed, "anchor", H["base"])
        cw["outer" if "outer" in parts else "torso"] = {"cloth": anchor, "metal": metal}
    comp = H["companion"].get(anchor) or H["companion"]["gray"]
    for s in sorted((s for s in parts if s), key=lambda s: s != "torso"):   # the torso first: a robe's legs copy it
        if s is None or s in cw or s in NO_FILL:
            continue
        if robe and s == "legs" and wc("torso", "cloth"):
            c = wc("torso", "cloth")
        else:
            c = anchor if H["role"].get(s) == "accent" else pick(seed, s + "~", comp)
        cw[s] = {"cloth": c, "metal": metal}


def _ramp(hexc: str) -> str:
    """A livery hex -> the nearest cloth ramp (by its base shade; ties: palette order)."""
    c = lpc._rgb(hexc)
    return min(V["cloth_mid"], key=lambda r: sum((a - b) ** 2 for a, b in zip(r[1], c)))[0]


# ---------------------------------------------------------------- the band figure
class Fig(list):
    """A 64x96 band figure (list of rows) + .down (bob pose), .hi(d) -> (stand, down) at d x, .spec."""
    spec: dict
    down: list

    def hi(self, d: int):
        if d not in self._hi:
            self._hi[d] = tuple(_rows(pixelup.upscale(px, d), d) for px in self._rgba)
        return self._hi[d]


def _rows(px, d: int = 1) -> list:
    pad, h = PAD * d, 96 * d
    w = len(px[0])
    return [[None] * w for _ in range(pad)] + [[(r, g, b) if a >= 128 else None for (r, g, b, a) in row]
                                              for row in px[:h - pad]]


def _drawn(sp: dict) -> dict:
    """What a figure is drawn from (its cache key): the LPC parts + the engine's own tags."""
    return {k: sp[k] for k in ("body_type", "parts", "engine") if k in sp}


def drawable(sp: dict, row: str) -> bool:
    return all(lpc.has_row(lpc.part(s["item"]), row) for s in sp["parts"])


def figure(sp: dict, row: str = "walk", direction: str = "down") -> Fig:
    return _figure(json.dumps(_drawn(sp), sort_keys=True), row, direction)


@functools.lru_cache(maxsize=128)
def _figure(key: str, row: str, direction: str) -> Fig:
    sp = json.loads(key)
    row = row if drawable(sp, row) else "walk"
    stand = engine.frame(sp, row, direction, 0)
    if row == "walk":                                   # breathing: idle frame 1 when every part has an idle row
        down = engine.frame(sp, "idle", direction, 1) if drawable(sp, "idle") else stand
    else:
        down = engine.frame(sp, row, direction, 1) if row == "combat_idle" else stand
    f = Fig(_rows(stand))
    f.down = f if down is stand else _rows(down)
    f.spec, f.row, f._rgba, f._hi = sp, row, (stand, down), {}
    return f


# frames per LPC row (the universal sheet); the scene view acts a figure's row out (lpc-ui.md §5)
ROW_FRAMES = {"spellcast": 7, "thrust": 8, "walk": 9, "slash": 6, "shoot": 13, "hurt": 6, "climb": 6, "idle": 2,
              "jump": 5, "sit": 3, "emote": 3, "run": 8, "combat_idle": 2, "backslash": 13, "halfslash": 6}


@functools.lru_cache(maxsize=64)
def _action(key: str, row: str, direction: str) -> tuple:
    sp = json.loads(key)
    return tuple(_rows(engine.frame(sp, row, direction, c)) for c in range(ROW_FRAMES.get(row, 1)))


def action(fig: Fig, direction: str = "down") -> tuple:
    """Every frame of the figure's own row (its scene row: slash, spellcast, hurt, sit ...) as 64x96 rows."""
    return _action(json.dumps(_drawn(fig.spec), sort_keys=True), fig.row, direction)


# ---------------------------------------------------------------- the worlds' own heroes (lpc-everywhere.md)
HEROES = Path(__file__).resolve().parent.parent / "data" / "lpc_heroes.json"


@functools.lru_cache(maxsize=1)
def heroes() -> dict:
    """{world: {"spec": LPC spec, "place"?: shipped LPC place}} — the title heroes, also the band's stand-in hero."""
    return json.loads(HEROES.read_text(encoding="utf-8"))["worlds"]


def world_hero(world: str | None, row: str = "walk") -> Fig | None:
    """The world's LPC hero as a 64x96 band figure; None without assets/lpc or for an unknown world."""
    w = heroes().get(world or "")
    return figure(w["spec"], row) if w and lpc.available() else None


# ---------------------------------------------------------------- every genre lens's hero (genre-hero-reps.md)
LENS_HEROES = Path(__file__).resolve().parent.parent / "data" / "lpc_lens_heroes.json"


@functools.lru_cache(maxsize=1)
def lens_heroes() -> dict:
    """{lens: {"accent", "spec" | "world", "words"?}} — one LPC hero per genre lens (New Game YOUR HERO panel)."""
    return json.loads(LENS_HEROES.read_text(encoding="utf-8"))["lenses"]


def lens_hero(lens: str | None) -> dict | None:
    """{"spec", "accent"} of a lens (a `world` lens borrows that title world's hero); None for an unknown lens."""
    e = lens_heroes().get(lens or "")
    if not e:
        return None
    return {"spec": e["spec"] if "spec" in e else heroes()[e["world"]]["spec"], "accent": e["accent"]}


def _norm(s: str) -> str:
    return " " + " ".join(re.sub(r"[^a-z0-9]+", " ", s.lower()).split()) + " "


def lens_of(text: str | None) -> str | None:
    """The genre lens a typed genre names: its slug (dashes = spaces) or one of its `words`, as whole words; the
    longest phrase wins, ties -> the first lens by name. None when nothing matches."""
    t, best, n = _norm(text or ""), None, 0
    for k in sorted(lens_heroes()):
        for ph in [k.replace("-", " "), *lens_heroes()[k].get("words", [])]:
            p = _norm(ph)
            if len(p) > n and p in t:
                best, n = k, len(p)
    return best


def problems(sp: dict) -> list[str]:
    """Strict catalogue check of a hand-authored spec (genre-hero-reps.md): every item exists and fits the body type,
    a recolour part's colour resolves to a palette ramp, a variant part's variant is listed, and every part paints at
    least one shipped walk sheet. [] = clean."""
    out, bt = [], sp["body_type"]
    for s in sp["parts"]:
        try:
            p = lpc.part(s["item"])
        except KeyError:
            out.append(f"{s['item']}: no such item")
            continue
        if not p["layers"] or bt not in p["layers"][0]["paths"] or bt in p.get("broken", []):
            out.append(f"{s['item']}: no {bt} body")
        if p["recolor"]:
            if not s.get("color") or "variant" in s:
                out.append(f"{s['item']}: a recolour part takes a color")
            elif lpc.ramp(p["recolor"][0]["material"], s["color"]) is None:
                out.append(f"{s['item']}: no colour {s['color']}")
        elif s.get("variant") not in p["variants"]:
            out.append(f"{s['item']}: no variant {s.get('variant')}")
    if out:
        return out
    for s in sp["parts"]:
        ctx = [q for q in sp["parts"][:2] if q is not s]      # body + head: resolve ${head} (faces)
        def rels(ps):
            return {r for _, r, _, _ in lpc.layers({"body_type": bt, "parts": ps}, "walk")}
        if not any((lpc.art_dir() / "spritesheets" / r).is_file() for r in rels(ctx + [s]) - rels(ctx)):
            out.append(f"{s['item']}: draws nothing standing")
    return out


def lens_check() -> int:
    """Every lens file has a hero, every authored hero is clean, lens_of resolves typed genres. Returns the count."""
    lenses = {p.stem for p in (Path(__file__).resolve().parent.parent / "skill" / "rpg-engine" / "references" /
                               "genre-lenses").glob("*.md")} - {"README"}
    assert lenses and set(lens_heroes()) == lenses, (sorted(lenses - set(lens_heroes())), sorted(set(lens_heroes()) - lenses))
    for k, e in lens_heroes().items():
        assert e["accent"].startswith("#") and len(e["accent"]) == 7 and all(len(w) > 2 for w in e.get("words", [])), k
        assert ("spec" in e) != ("world" in e) and e.get("world", k) in (k, *heroes()), k
        if "spec" in e:
            assert not problems(e["spec"]), (k, problems(e["spec"]))
    for text, want in LENS_CASES:
        assert lens_of(text) == want, (text, lens_of(text), want)
    return len(lenses)


# parity: the same cases in rust lpc_words::tests::lens_heroes_valid
LENS_CASES = [("Space Opera", "space-opera"), ("steampunk heist", "steampunk"), ("a cozy village", "cozy"),
              ("murder mystery", "mystery"), ("sci-fi colony", "science-fiction"), ("wild west", "western"),
              ("Educational (kids)", "educational"), ("post-apocalyptic wasteland", "post-apocalyptic"),
              ("gothic horror", "gothic"), ("star wars", "space-opera"), ("the villainess route", "villainess"),
              ("heist", "crime-heist"), ("a quiet sea", None), ("", None)]


def credit_lines(specs) -> list[tuple[str, str, str]]:
    """The LPC credits of these characters: [(authors, licences, file)], unique by file, in first-use order."""
    seen, out = set(), []
    for sp in specs:
        for c in lpc.credits(sp):
            if c.get("file") not in seen:
                seen.add(c.get("file"))
                out.append((", ".join(c.get("authors", [])), ", ".join(c.get("licenses", [])), c.get("file", "")))
    return out


# ---------------------------------------------------------------- vocab build + self-check
def build() -> int:
    """Regenerate vocab `parts` (item -> match words) from index.json tags; hand sections are kept."""
    v = json.loads(VOCAB.read_text(encoding="utf-8"))
    drop, st, only, skip = set(v["drop"]), v["slot_of_type"], v["only"], set(v["skip_items"])
    parts = {}
    for p in json.loads((lpc.art_dir() / "index.json").read_text(encoding="utf-8"))["parts"]:
        s = "body" if p["type"] == "body" else st.get(p["type"])
        if not s or p["item"] in skip or (s in only and p["item"] not in only[s]):
            continue
        parts[p["item"]] = [t for t in dict.fromkeys(p["tags"]) if t not in drop and not t.isdigit()]
    v["parts"] = parts
    text = json.dumps(v, indent=1, ensure_ascii=False)
    VOCAB.write_text(text + "\n", encoding="utf-8")
    return len(parts)


def vocab_size() -> int:
    _load()
    return len(V["exact"] | set(V["syn"]) | set(V["species"]) | set(V["gender"]) | set(V["role"]) | set(V["age_words"]))


def demo(write: bool = False) -> None:
    if not lpc.available():
        print("lpc_words: assets/lpc not installed — skipped")
        return
    _load()
    cases = json.loads(VECTORS.read_text(encoding="utf-8"))
    for c in cases["cases"]:
        i = c["in"]
        got = spec(i["world_key"], i["npc_id"], i["npc_text"], i.get("faction_id"), i.get("faction_text", ()),
                   i.get("world_text", ()), i.get("lens"), i.get("equip"), i.get("rating", "teen"))
        if write:
            c["out"] = got
            continue
        assert got == c["out"], (c["note"], got, c["out"])
        if got["lpc"]:
            for s in got["parts"]:
                p = lpc.part(s["item"])
                assert got["body_type"] in p["layers"][0]["paths"] and got["body_type"] not in p.get("broken", ()), s
            assert {"torso", "legs"} <= set(got["why"]) or got["body_type"] == "child" or \
                any(lpc.part(s["item"])["type"] == "dress" for s in got["parts"]), c["note"]
    if write:
        VECTORS.write_text(json.dumps(cases, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"lpc_words: wrote {len(cases['cases'])} vectors")
        return
    # same id -> same look; the band figure is cached and feet-aligned
    a = spec("w", "npc:x", "a tall woman in a red cloak")
    assert a is spec("w", "npc:x", "a tall woman in a red cloak") and a["body_type"] == "female"
    f = figure(a)
    assert f is figure(a) and len(f) == 96 and len(f[0]) == 64 and any(f[94]) and not any(f[95])
    s2, _ = f.hi(2)
    assert len(s2) == 192 and len(s2[0]) == 128
    assert spec("w", "npc:d", "a green dragon")["lpc"] is False
    assert scene_row("A duel breaks out") == "combat_idle" and scene_row("sitting by the fire") == "sit" and scene_row("") == "walk"
    # content rating: modest never gets the slit skirt even when asked
    m = spec("w", "npc:m", "a woman in a slit skirt", rating="modest")
    assert not any(s["item"] == "legs_skirts_slit" for s in m["parts"])
    n_lens = lens_check()
    print(f"lpc_words ok — {n_lens} genre-lens heroes, {len(cases['cases'])} vectors, vocabulary {vocab_size()} words, {len(V['parts'])} parts")


if __name__ == "__main__":
    import sys
    if sys.argv[1:2] == ["build"]:
        print(f"lpc_words: vocab parts rebuilt ({build()} parts)")
    else:
        demo(write=sys.argv[1:2] == ["write"])
