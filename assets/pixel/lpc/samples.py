"""Sample gallery for the LPC composer (python/rpgtui/art/lpc.py). Authoring only.
    python assets/pixel/lpc/samples.py [N] [SEED]
Writes assets/pixel/lpc/samples/: gallery.png (N random characters x 4 directions, 3x), walk.gif / slash.gif /
spellcast.gif (the same characters animated), and characters.txt (what each one wears)."""
from __future__ import annotations

import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "python"))
from PIL import Image, ImageDraw  # noqa: E402

from rpgtui.art import lpc  # noqa: E402

OUT = Path(__file__).parent / "samples"
SCALE = 3


def ok(p: dict, bt: str, row: str = "walk") -> bool:
    return bool(p["layers"]) and bt in p["layers"][0]["paths"] and bt not in p.get("broken", []) and row in p["rows"]


def colour(p: dict, rng: random.Random) -> dict:
    if p["recolor"]:
        ch = p["recolor"][0]
        m = lpc._mat(ch["material"])
        ramps = sorted(m["schemes"].get(m["default"], {}))
        sel = {"color": rng.choice(ramps)} if ramps else {}
        extra = {}
        for c in p["recolor"][1:]:
            mm = lpc._mat(c["material"])
            rr = sorted(mm["schemes"].get(mm["default"], {}))
            if rr and c.get("type"):
                extra[c["type"]] = rng.choice(rr)
        if extra:
            sel["colors"] = extra
        return sel
    return {"variant": rng.choice(p["variants"])} if p["variants"] else {}


def character(rng: random.Random) -> dict:
    parts = list(lpc._load()[0].values())
    bt = rng.choice(["male", "female", "male", "female", "muscular", "teen", "child"])

    def pick(pred):
        cands = [p for p in parts if ok(p, bt) and pred(p)]
        return rng.choice(cands) if cands else None

    body = lpc.part("body")
    sel = [{"item": "body", **colour(body, rng)}]
    head = pick(lambda p: p["type"] == "head" and "human" in p["id"]) if rng.random() < .75 else pick(lambda p: p["type"] == "head")
    for p in (head,
              pick(lambda p: p["category"] == "hair" and p["type"] == "hair") if rng.random() < .9 else None,
              pick(lambda p: p["category"] == "torso" and "clothes" in p["id"]),
              pick(lambda p: p["category"] == "torso" and ("armour" in p["id"] or "jacket" in p["id"] or "cape" in p["id"])) if rng.random() < .5 else None,
              pick(lambda p: p["category"] == "legs"),
              pick(lambda p: p["category"] == "feet"),
              pick(lambda p: p["category"] == "headwear") if rng.random() < .35 else None,
              pick(lambda p: p["category"] == "weapons") if rng.random() < .7 else None):
        if p:
            sel.append({"item": p["item"], **colour(p, rng)})
    return {"body_type": bt, "parts": sel}


def img(px, scale=SCALE) -> Image.Image:
    im = Image.new("RGBA", (64, 64))
    im.putdata([c for r in px for c in r])
    return im.resize((64 * scale, 64 * scale), Image.NEAREST)


def main() -> None:
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 12
    rng = random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 7)
    OUT.mkdir(parents=True, exist_ok=True)
    chars = [character(rng) for _ in range(n)]
    cell = 64 * SCALE
    bg = (34, 28, 44, 255)
    g = Image.new("RGBA", (cell * 4 + 8, cell * n + 4 * n), bg)
    for i, c in enumerate(chars):
        for j, d in enumerate(lpc.DIRS):
            g.alpha_composite(img(lpc.frame(c, "walk", d, 0)), (j * cell + 4, i * (cell + 4)))
    g.save(OUT / "gallery.png")
    for row, frames, d in (("walk", range(1, 9), "down"), ("slash", range(0, 6), "right"),
                           ("spellcast", range(0, 7), "down")):
        cols = 4
        rows_n = (n + cols - 1) // cols
        seq = []
        for f in frames:
            sheet = Image.new("RGBA", (cell * cols, cell * rows_n), bg)
            for i, c in enumerate(chars):
                sheet.alpha_composite(img(lpc.frame(c, row, d, f)), ((i % cols) * cell, (i // cols) * cell))
            seq.append(sheet.convert("RGB"))
        seq[0].save(OUT / f"{row}.gif", save_all=True, append_images=seq[1:], duration=110, loop=0)
    with open(OUT / "characters.txt", "w", encoding="utf-8") as f:
        for i, c in enumerate(chars, 1):
            f.write(f"{i:2}. {c['body_type']:8} " + ", ".join(
                p["item"] + (f"={p.get('color') or p.get('variant')}" if p.get("color") or p.get("variant") else "")
                for p in c["parts"]) + "\n")
    print("wrote", OUT)


if __name__ == "__main__":
    main()
