"""Before/after previews of the sprite engine in the apps (docs/features/sprite-engine-in-apps.md).
before = LPC sheets (lpc.frame), after = engine (art/engine.py). Writes spritegen/out/app_*.png and, with --raw, the
after-frames as raw RGBA for the Rust comparison (rust test engine::tests::previews writes the same from Rust).
    py -3.12 spritegen/rust/parity/app_previews.py"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "python"), str(ROOT / "spritegen")]
from PIL import Image, ImageDraw  # noqa: E402

from rpgtui.art import engine, lpc, lpc_look as L, lpc_words as LW  # noqa: E402

OUT = ROOT / "spritegen" / "out"
Z = 3
NPCS = [("ann-vey", "she/her", "A tall woman with long red hair, an eye patch over her left eye, black plate armour and a katana."),
        ("old-tom", "he/him", "An old fat innkeeper with a grey beard, an apron and a ladle."),
        ("mira", "she/her", "A short young thief with a black bob, green eyes, a dark leather vest and two daggers."),
        ("brak", "he/him", "A huge orc warrior with a scar across his right eye, chainmail and a battle axe."),
        ("sel", "they/them", "A gaunt elf mage in a purple robe with glowing blue eyes and a gnarled staff."),
        ("dovan", "he/him", "A dwarf smith, bald, with a braided beard, leather apron and a hammer."),
        ("lia", "she/her", "A cheerful farm girl with blonde pigtails, a white blouse, a green skirt and sandals."),
        ("kesh", "he/him", "A lizardfolk hunter with a recurve bow and a hooded cloak."),
        ("vara", "she/her", "A blind old priestess in a white robe with a silver crook."),
        ("ghul", "he/him", "A skeleton knight with a rusted longsword and a round shield.")]
GEAR = [{"name": "Iron Helm", "kind": "armor"}, {"name": "Crimson Cloak", "kind": "outfit"}, {"name": "War Axe", "kind": "weapon", "upgrade": 2}]


def img(f):
    h, w = len(f), len(f[0])
    im = Image.new("RGBA", (w, h))
    im.putdata([tuple(p) for r in f for p in r])
    return im.resize((w * Z, h * Z), Image.NEAREST)


def sheet(rows, path):
    """rows: [(label, [frames])] -> one PNG, a labelled row per entry."""
    cw = max(len(f[0]) for _, fs in rows for f in fs) * Z
    ch = max(len(f) for _, fs in rows for f in fs) * Z
    W = max(cw * max(len(fs) for _, fs in rows), 900)
    im = Image.new("RGBA", (W, len(rows) * (ch + 16)), (40, 40, 50, 255))
    d = ImageDraw.Draw(im)
    for i, (lab, fs) in enumerate(rows):
        for j, f in enumerate(fs):
            im.alpha_composite(img(f), (j * cw, i * (ch + 16) + 16))
        d.text((4, i * (ch + 16) + 2), lab, fill=(230, 230, 230, 255))
    im.save(path)
    return path


def npc(nid, pro, text, gear=()):
    sp = LW.spec("preview-world", "npc:" + nid, [pro, text], None, (), (), None, None, "teen")
    return L.dress(sp, list(gear)) if gear else sp


POSE = (("walk", "down", 0, 64), ("walk", "right", 0, 64), ("slash", "right", 3, 128))


def poses(fn, sp):
    return [fn(sp, r, d, c, n) for r, d, c, n in POSE]


def main():
    OUT.mkdir(exist_ok=True)
    hero = LW.spec("preview-world", "@protagonist", ["she/her", "A tall woman with long silver hair, a scar on her left cheek, "
                                                     "a blue longcoat, leather boots and a rapier."], None, (), (), None, None, "teen")
    one = npc(*NPCS[3])
    out = [sheet([("hero BEFORE (LPC sheets)", poses(lpc.frame, hero)), ("hero AFTER (engine)", poses(engine.frame, hero))],
                 OUT / "app_hero_before_after.png"),
           sheet([("NPC brak BEFORE", poses(lpc.frame, one)), ("NPC brak AFTER", poses(engine.frame, one))],
                 OUT / "app_npc_before_after.png")]
    cast = [(n, npc(n, p, t)) for n, p, t in NPCS]
    out.append(sheet([(f"{n}: {' '.join(engine.tags(s))[:150]}", [engine.frame(s, "walk", "down", 0, 64), engine.frame(s, "walk", "right", 0, 64)])
                      for n, s in cast], OUT / "app_npcs_distinct.png"))
    g = npc(*NPCS[0], gear=GEAR)
    out.append(sheet([("ann-vey", poses(engine.frame, cast[0][1])), ("ann-vey after gear: iron helm, crimson cloak, war axe +2",
                                                                   poses(engine.frame, g))], OUT / "app_npc_gear_change.png"))
    arms = ["a wooden staff", "a long spear", "a war axe", "a warhammer", "a magic wand", "a silver crook", "two daggers",
            "a rusted longsword and a round shield", "a greatsword", "a rapier"]
    out.append(sheet([(f"{w} -> {[t for t in engine.tags(s) if t.startswith(('weapon', 'offhand'))]}",
                       [engine.frame(s, "walk", "down", 0, 64), engine.frame(s, "walk", "right", 0, 64)])
                      for w in arms for s in [npc("arms-" + w.split()[-1], "he/him", "A guard with " + w + ".")]],
                     OUT / "app_weapon_words.png"))
    # scene: a dressed env tavern with the cast standing in it, LPC sheets vs engine
    import env as E
    sc = E.dress(E.scene(["place:tavern_room", "time:dusk"], 14, 10, 4))
    for tag, fn in (("before", lpc.frame), ("after", engine.frame)):
        im, dep = [list(r) for r in sc["image"]], [list(r) for r in sc["depth"]]
        for k, (n, s) in enumerate(cast[:6]):
            spr = fn(s, "walk", "down" if k % 2 else "right", 0, 64)
            E.place(im, spr, 80 + 48 * k, 200 + 30 * (k % 3), dep)
        sheet([(f"scene {tag}", [im])], OUT / f"app_scene_{tag}.png")
        out.append(OUT / f"app_scene_{tag}.png")
    if "--raw" in sys.argv:
        raw = OUT / "app_after_py.bin"
        frames = [engine.frame(s, r, d, c, n) for s in [hero, one] + [s for _, s in cast] + [g] for r, d, c, n in POSE]
        raw.write_bytes(b"".join(bytes(v for r in f for p in r for v in p) for f in frames))
        (OUT / "app_specs.json").write_text(json.dumps([hero, one] + [s for _, s in cast] + [g]), encoding="utf-8")
        out.append(raw)
    for p in out:
        print(p)


if __name__ == "__main__":
    main()
