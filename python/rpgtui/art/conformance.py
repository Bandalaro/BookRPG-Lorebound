"""Art conformance check for docs/ART-STANDARD.md (LOCKED). Twin: rust/src/art/conformance.rs (#[cfg(test)] only).

Renders every pixel surface off-screen at the standard terminal sizes (fixtures, shipped art and the world LPC
heroes only; no saves written, no AI calls) and fails when a rule breaks:
  - sizes match the table in data/art_standard.json (shared with the Rust twin)
  - every output colour exists in the source art (nothing averaged or blended)
  - scale factors are whole numbers (EPX only behind the opt-in)
  - figures are whole, head to feet, on the band and in the scene view
  - Python and Rust give the same pixels (digests in data/art_standard.json, checked by the Rust twin)

NEVER imported by the app (boot speed): run only as `python -m rpgtui.art.conformance` (`--write` refreshes the
parity digests after an owner-approved art change). make_compiled.py keeps it out of the Nuitka build.

KNOWN lists violations already filed in docs/test-issues.md (round 1c, "Art standard: ..."): they print as OPEN and
do not fail the run; any other violation fails it. Drop an id from KNOWN (both apps) once it is fixed.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

STD = Path(__file__).resolve().parent.parent / "data" / "art_standard.json"
KNOWN: dict[str, str] = {}   # round 1c's 4 (kit-figure-cut, bag-art-mean, tall-hero-54px, wardrobe-head-cut) fixed 2026-12-01


def digest(grid) -> str:
    s = "/".join(",".join("------" if p is None else "%02x%02x%02x" % p[:3] for p in row) for row in grid)
    return hashlib.sha256(s.encode()).hexdigest()[:16]


def colours(grid) -> set:
    return {p[:3] for r in grid for p in r if p is not None}


def body(rows):
    """(top, bottom) opaque rows of a figure frame (RGB or RGBA with alpha >= 128)."""
    ys = [y for y, r in enumerate(rows) if any(p is not None and (len(p) < 4 or p[3] >= 128) for p in r)]
    return (ys[0], ys[-1]) if ys else (0, -1)


def fixture():
    """The sceneview fixture (python sceneview._fixture / the Rust test): a 384x192 gradient room, floor 150."""
    from ..ui import sceneview
    return sceneview._fixture()


def marker(frame, c=(1, 2, 3)):
    """A frame with every opaque px set to colour c (to count what the view keeps)."""
    return [[c if p is not None else None for p in r] for r in frame]


def whole(src, floor, frame, vw, vh, margin, top=0, side=0) -> bool:
    """Is the figure whole (every px inside the view, below `top` reserved rows, clear of `side` curtain cols) when
    compose_fit frames it in a vw x vh px view? Checked on the z-times view compose_fit picks from."""
    from ..ui import sceneview
    z = sceneview.zoom(vh, margin)
    m = marker(frame)
    g, _ = sceneview.compose(src, floor, [(m, m)], vw * z, vh * z, 0, vh * z - margin)
    got = sum(p == (1, 2, 3) for r in g[top * z:] for p in r[side * z:len(r) - side * z])
    return got == sum(p is not None for r in frame for p in r)


def figures():
    """(name, frame) for every world's LPC hero (64x96), plus the npckit fallback figures as the band / scene view
    draw them (sceneview.frames_of: picked to the standard height)."""
    from . import lpc, lpc_words, npckit
    from ..ui import sceneview, title
    out = []
    if lpc.available():
        for w in title.WORLDS:
            f = lpc_words.world_hero(w)
            if f:
                out += [(f"lpc:{w}", list(f)), (f"lpc:{w}:low", f.down)]
    kit = [npckit.npc("w", "@protagonist", "a grey coat"), npckit.npc("w", "npc:a", "a red scarf")]
    return out + [(f"kit:{i}", list(sceneview.frames_of(f)[0])) for i, f in enumerate(kit)]


def parity_digests() -> dict:
    """The pixels the Rust twin must reproduce (fixtures only, no shipped art)."""
    from ..art import pixel_scene
    from ..ui import sceneview
    std = json.loads(STD.read_text(encoding="utf-8"))
    src, figs = fixture()
    out = {}
    for rows, _ in std["band_zoom"]:
        g, xs, z = sceneview.compose_fit(src, 150, figs, 96, 2 * rows, 5, std["band_margin"])
        out[f"band 96x{rows}"] = [digest(g), xs, z]
    for w, h in std["terminals"]:
        g, xs, z = sceneview.compose_fit(src, 150, figs, w, 2 * (h - 8), 7)
        out[f"scene {w}x{h}"] = [digest(g), xs, z]
    pic = [[None if (x * y) % 11 == 0 else ((x * 5) % 256, (y * 9) % 256, (x ^ y) % 256) for x in range(60)]
           for y in range(40)]
    for c, r in ((30, 10), (60, 20), (130, 45), (17, 9)):
        out[f"fit {c}x{r}"] = digest(pixel_scene.fit(pic, c, r))
        out[f"fit_crisp {c}x{r}"] = digest(pixel_scene.fit_crisp(pic, c, r))
    out.update(shop_digests(std))
    return out


SHOP_WARES = (("lamellar cuirass", "armor"), ("masterwork glaive", "weapon"), ("iron helm", "armor"), ("whetstone", "tool"))
KEEPER = {"body_type": "male", "parts": [{"item": "body"}, {"item": "heads_human_male"},
                                         {"item": "torso_aprons_apron"}, {"item": "legs_pantaloons"}]}


def shop_digests(std: dict) -> dict:
    """The shop's LPC picks (ware icons, the keeper 1x) the Rust twin must reproduce; {} without the LPC art."""
    from . import lpc, lpc_look, shopui
    if not lpc.available():
        return {}
    sk, out = std["shop_keeper"], {}
    for name, rows in (("shop_keeper_160", sk["max_rows"]), ("shop_keeper_100", sk["small_rows"])):
        out[name] = digest(shopui.keeper_px(KEEPER, "walk", 0, sk["cols"], 2 * rows))
    for _, t in std["ware_icon"]:
        for ware, kind in SHOP_WARES:
            g, src = lpc_look.ware_icon({"name": ware, "kind": kind}, t)
            out[f"ware_icon {ware} {t}"] = [digest(g), src]
    return out


def check() -> dict[str, list[str]]:
    """-> {violation id: [details]} (empty = the art standard holds)."""
    from . import lpc_look, loaderart, pixel_scene, pixelup
    from ..items import bagart
    from ..ui import forge, hud, loader, sceneview, stage, title
    from ..ui.scene_view import load_background
    std = json.loads(STD.read_text(encoding="utf-8"))
    bad: dict[str, list[str]] = {}

    def fail(key, msg):
        bad.setdefault(key, []).append(msg)

    # 1. the size table (shared with Rust)
    for h, rows in std["band_rows"]:
        if stage.rows_for(h, None) != rows:
            fail("size-table", f"band rows for H={h}: {stage.rows_for(h, None)} != {rows}")
    for rows, z in std["band_zoom"]:
        if stage.zoom(rows) != z:
            fail("size-table", f"band zoom at {rows} rows: {stage.zoom(rows)} != {z}")
    for kit, key in ((False, "portrait_lpc"), (True, "portrait_kit")):
        for mh, rows in std[key]:
            if hud.portrait_rows(mh, kit) != rows:
                fail("size-table", f"{key} main_h={mh}: {hud.portrait_rows(mh, kit)} != {rows}")
    for w, prev, want in std["band_layout"]:
        if hud.band_layout(w, prev) != want:
            fail("size-table", f"band_layout({w}, {prev}) != {want}")
    consts = {"fig_h": sceneview.FIG_H, "band_margin": stage.BAND_MARGIN, "scene_margin": sceneview.MARGIN,
              "pitch": sceneview.PITCH, "portrait_w": hud.PORTRAIT_W, "band_hyst": hud.BAND_HYST,
              "world_tile": [forge.TILE_W, 2 * forge.TILE_H], "bag": [bagart.BW, bagart.BH]}
    for k, v in consts.items():
        if std[k] != v:
            fail("size-table", f"{k} = {v}, table says {std[k]}")
    for m in ("dice", "book", "quill", "tree"):
        for hd, key in ((False, "loader_sb"), (True, "loader_hd")):
            c = loader._canvas(m, 0, 3, "calm", 1, hd)
            if [c.w, c.h] != std[key]:
                fail("size-table", f"loader {m} hd={hd}: {c.w}x{c.h} != {std[key]}")

    # 2. whole-number scaling; EPX only behind the opt-in
    g = [[(x, y, 0) for x in range(5)] for y in range(3)]
    old = (pixelup.DETAIL, pixelup.SMOOTH)
    try:
        pixelup.setup(None)
        if (pixelup.DETAIL, pixelup.SMOOTH) != (1, False):
            fail("scale", "pixel detail default is not native 1x nearest")
        for s in ("hd2", "hd4", "native", ""):
            pixelup.setup(s)
            d = pixelup.factor(s)
            if pixelup.SMOOTH or pixelup.upscale(g, d) != pixelup.nearest(g, d):
                fail("scale", f"setting {s!r} is not whole-number nearest")
    finally:
        pixelup.DETAIL, pixelup.SMOOTH = old
    for z in {stage.zoom(r) for r in range(5, 40)} | {sceneview.zoom(v) for v in range(10, 140)}:
        if not isinstance(z, int) or z < 1:
            fail("scale", f"zoom {z!r} is not a whole number")

    # 3. no averaged colours: fit / fit_crisp, world thumbnails, title camera, loaders, bag art
    for w in title.WORLDS:
        art = load_background(w).frames[0][1]
        src = colours(art)
        for cols, rows in std["terminals"]:
            for f in (pixel_scene.fit, pixel_scene.fit_crisp):
                out = f(art, cols, rows)
                if not colours(out) <= src:
                    fail("averaged", f"{f.__name__} {w} at {cols}x{rows}")
                if len(out[0]) > len(art[0]) and len(out[0]) % len(art[0]):
                    fail("scale", f"{f.__name__} {w} at {cols}x{rows}: {len(art[0])} -> {len(out[0])} px wide")
        if not colours(forge.world_tile(w)) <= src:
            fail("averaged", f"New Game world thumbnail {w}")
    for m in ("dice", "book", "quill", "tree"):
        for hd in (False, True):
            c = loader._canvas(m, 4, 3, "calm", 1, hd)
            pal = {tuple(int(h[i:i + 2], 16) for i in (1, 3, 5)) for h in loaderart.LPAL} | {(0, 0, 0)}
            if not colours(loaderart.shrink(c, 1, loaderart.LPAL, (0, 0, 0))) <= pal:
                fail("averaged", f"loader {m} hd={hd}")
    from ..ui import views
    pal = {bagart.rgb(i) for i in range(len(bagart.PAL))} | {(0, 0, 0)}
    for name, c in (("bag", bagart.bag("leather", 0)), ("icon", bagart.icon("potion")), ("glyph", bagart.slot_glyph("hand"))):
        if not colours(loaderart.shrink(c, views.ART_K, bagart.PAL, (0, 0, 0))) <= pal:
            fail("bag-art-mean", f"{name}: shrink k={views.ART_K} invents colours")

    # 4. the theatre band + scene view: whole figures, nothing averaged
    figs = figures()
    room, rfloor = fixture()[0], 150
    for name, fr in figs:
        top, feet = body(fr)
        key = "kit-figure-cut" if name.startswith("kit") else "tall-hero-54px" if feet - top == 53 else "figure-cut"
        for rows, _ in std["band_zoom"]:
            if not whole(room, rfloor, fr, 96, 2 * rows, stage.BAND_MARGIN, top=1, side=3):
                fail(key, f"band {rows} rows: {name} not whole (top {body(fr)[0]}, feet {body(fr)[1]})")
        for w, h in std["terminals"]:
            if not whole(room, rfloor, fr, max(40, w - 36 * (w >= 100)), 2 * (h - 8), sceneview.MARGIN, top=1):
                fail(key, f"scene view {w}x{h}: {name} not whole")
    lpc_figs = [f for n, f in figs if n.startswith("lpc") and not n.endswith(":low")][:3]
    st = stage.Stage("detective", "docks")
    for w, h in std["terminals"]:
        rows = stage.rows_for(h, None) or 10
        bw = w - 36 * (w >= 100)
        g, _ = st.grid(bw, rows, ["A", "B", "C"], None, None, 1, lpc_figs)
        allowed = colours(st.bg.px) | {p for f in lpc_figs for r in f for p in r if p} | set(stage.CURTAIN) \
            | {stage.RAIL, stage.INK}
        if not colours(g) <= allowed:
            fail("averaged", f"band {bw}x{rows}: {len(colours(g) - allowed)} colours not in the art")

    # 5. title: the hero's head is never cut (short views frame him head-down)
    for w in title.WORLDS:
        top, feet = body(title.hero_frame(w, "settings", 0))
        for _, h in std["terminals"]:
            if title.view_foot(2 * h) - (feet - top) < 0:
                fail("tall-hero-54px" if feet - top == 53 else "figure-cut", f"title {w} at H={h}: head above the view")

    # 6. wardrobe / look preview: crop keeps head to feet, picked when short (panel ~ H - 8 rows; ponytail: approx.)
    for name, fr in [f for f in figs if f[0].startswith("lpc") and not f[0].endswith(":low")][:2]:
        rgba = [[(*p, 255) if p else (0, 0, 0, 0) for p in r] for r in fr]
        top, feet = body(fr)
        for _, h in std["terminals"]:
            mh = 2 * (h - 8 - 2)
            out = lpc_look.crop([rgba], 40, mh)[0]
            z = -(-(feet - top + 1) // mh)
            t, b = body(out)
            if len(out) > mh or (b - t + 1) * z < feet - top + 1 - (z - 1) or not colours(out) <= colours(fr):
                fail("wardrobe-head-cut", f"{name} at H={h}: {b - t + 1} px rows (every {z}) of {feet - top + 1} shown")

    # 8. shop (ui-merchant-skilltree-design.md 2.1): shop_keeper_{160,100} 1x, head row kept, colours from the frame;
    #    ware_icon_{cuirass,glaive,helm}_{16,10} + the bag icon: T x T, colours from the layer (no averaging)
    from . import engine, lpc, shopui
    if lpc.available():
        sk = std["shop_keeper"]
        kspec = {"body_type": "male", "parts": [{"item": "body"}, {"item": "heads_human_male"},
                                                {"item": "torso_aprons_apron"}, {"item": "legs_pantaloons"}]}
        # the frame keeper_px draws from (engine.frame)
        src = colours([[c[:3] if c[3] >= 128 else None for c in r] for r in engine.frame(kspec, "walk", "down", 0, 64)])
        for name, rows in (("shop_keeper_160", sk["max_rows"]), ("shop_keeper_100", sk["small_rows"])):
            g = shopui.keeper_px(kspec, "walk", 0, sk["cols"], 2 * rows)
            if len(g) > 2 * rows or len(g[0]) > sk["cols"] or not colours(g) <= src or not any(g[0]):
                fail("shop-keeper", f"{name}: {len(g[0])}x{len(g)} px, head row {'kept' if any(g[0]) else 'cut'}")
        for t in (t for _, t in std["ware_icon"]):
            for ware, kind in (("lamellar cuirass", "armor"), ("masterwork glaive", "weapon"), ("iron helm", "armor"),
                               ("whetstone", "tool")):
                g, src_kind = lpc_look.ware_icon({"name": ware, "kind": kind}, t)
                r = lpc_look.item_look({"name": ware, "kind": kind})
                full = lpc_look._layer("male", *r) if r else \
                    [[None if v < 0 else bagart.rgb(v) for v in q] for q in bagart.icon(bagart.kind_for(kind, ware)).px]
                if len(g) != t or any(len(q) != t for q in g) or not colours(g) <= colours(full) or not colours(g):
                    fail("ware-icon", f"ware_icon_{ware.split()[-1]}_{t} ({src_kind}): not a {t}x{t} pick of its layer")

    # 6b. skill cast view (ui/skilltree.py; Rust side: PENDING PORT): window size, colours from the frame + fx only,
    #    1x (the window is the frame's own px), head row present; a figure that fits is whole, feet feet_up px above
    #    the bottom (on the bottom row when only the figure fits: skilltree.place), a taller one head-down
    cast = cast_fixtures()
    for name, (g, srcc, bh) in cast.items():
        cv = std["cast_view"]
        want_wh = cv["w160x48"] if name.endswith("_160") else [38, 38]
        if [len(g[0]), len(g)] != want_wh:
            fail("cast-view", f"{name}: {len(g[0])}x{len(g)} px != {want_wh}")
        if not colours(g) <= srcc:
            fail("averaged", f"{name}: colours not in the LPC frame / fx clip")
        t, b = body(g)
        fits = len(g) >= bh
        feet = len(g) - 1 - (cv["feet_up"] if len(g) >= bh + cv["feet_up"] else 0)
        if t != 0 and not fits:
            fail("cast-view", f"{name}: head-down view does not start at the head (row {t})")
        if fits and b != feet:
            fail("cast-view", f"{name}: feet on row {b}, want {feet}")
    if cast and std.get("cast_digests") and std["cast_digests"] != {k: digest(v[0]) for k, v in cast.items()}:
        fail("parity", "cast digests changed: run with --write only for an owner-approved change")

    # 7. parity digests (the Rust twin asserts the same values)
    want = std.get("digests", {})
    got = parity_digests()
    if want != json.loads(json.dumps(got)):
        fail("parity", "digests changed: run with --write only for an owner-approved change, then cargo test")
    return bad


def cast_fixtures() -> dict:
    """cast_{slash,spellcast,thrust}_160 + cast_slash_100: the wuxia world hero (lpc_words.heroes) in the HERO window
    (160: 42 x 52 px, 100: 38 x 38 px) at LPC frame 3, the skill's fx (skillview.cast) at clip frame 5.
    -> {name: (grid, allowed colours, the standing figure's height in px)}; {} without LPC art. Rust: pending port."""
    from . import lpc, lpc_words
    from ..power import skillview
    from ..ui import skilltree as S
    hero = lpc_words.heroes().get("wuxia") if lpc.available() else None
    if not hero:
        return {}
    k = S.spec_key(hero["spec"])
    out = {}
    for name, atoms, pw, ph in (("cast_slash_160", ["form:blade", "element:storm"], 42, 52),
                                ("cast_spellcast_160", ["element:qi"], 42, 52),
                                ("cast_thrust_160", ["form:lance"], 42, 52),
                                ("cast_slash_100", ["form:blade", "element:storm"], 38, 38)):
        c = skillview.cast(atoms)
        fx = S.fx_px(c["fx"], 5) if c["fx"] else None
        g = S.cast_grid(k, c["row"], c["dir"], 3, fx, pw, ph)
        src = colours(S.frame_px(k, c["row"], c["dir"], 3)) | (colours(fx) if fx else set())
        _, y0, _, y1 = S.body_box(k)
        out[name] = (g, src, y1 - y0 + 1)
    return out


def main(argv) -> int:
    if "--write" in argv:
        std = json.loads(STD.read_text(encoding="utf-8"))
        std["digests"] = parity_digests()
        std["cast_digests"] = {k: digest(v[0]) for k, v in cast_fixtures().items()}
        STD.write_text(json.dumps(std, indent=1) + "\n", encoding="utf-8")
        print("art_standard.json digests written")
    bad = check()
    new = {k: v for k, v in bad.items() if k not in KNOWN}
    for k, v in bad.items():
        print(("OPEN (known) " if k in KNOWN else "VIOLATION ") + k + f": {len(v)} case(s), e.g. {v[0]}")
    for k in KNOWN.keys() - bad.keys():
        print(f"fixed: {k} now passes; drop it from KNOWN (py + rust) and close it in docs/test-issues.md")
    if new:
        print("art conformance FAILED (docs/ART-STANDARD.md)")
        return 1
    print(f"art conformance ok — {len(bad)} known open issue(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
