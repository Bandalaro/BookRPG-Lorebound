"""weapon.py vs Rust: loadouts x rows x directions x frames, composed on a body (frame())."""
from common import flat, run
import weapon as W

TEXTS = ["shashka", "a long curved red-glowing jagged shashka with a golden hilt", "flaming battleaxe",
         "a curved sabre with a golden hilt and a red kite shield with a cross", "two flaming daggers", "longbow",
         "recurve bow", "crossbow", "frost spear", "poisoned halberd", "lightning warhammer", "shadow scythe",
         "holy mace", "bloody cleaver", "runed greatsword", "glowing staff", "jade wand", "rapier and buckler",
         "katana", "crook", "long staff", "morningstar and tower shield", "heater shield with a stripe", "trident", "crook", "club",
         "falchion", "machete", "knife", "flamberge", "scimitar", "longsword", "thin obsidian dagger", "broad axe"]
FRAMES = [("walk", d, c) for d in ("up", "left", "down", "right") for c in (0, 3)] + \
         [("slash", d, c) for d in ("left", "down", "right") for c in (2, 3, 5)] + \
         [("thrust", "right", 5), ("thrust", "up", 5), ("shoot", "right", 4), ("shoot", "right", 7), ("shoot", "down", 7),
          ("spellcast", "down", 3), ("hurt", "down", 2), ("backslash", "left", 4), ("idle", "down", 0), ("idle", "left", 1), ("combat_idle", "right", 1)]
BODIES = [W.BODY, W.HAG]


def py(j):
    main, off, _ = W.loadout(j["text"])
    return j["size"], j["size"], flat(W.frame(j["body"], main, j["row"], j["dir"], j["col"], j["size"], off))


jobs = [{"mod": "weapon", "body": BODIES[i % 2], "text": t, "row": r, "dir": d, "col": c, "size": 128}
        for i, t in enumerate(TEXTS) for (r, d, c) in FRAMES]
if __name__ == "__main__":
    import sys
    sys.exit(0 if run("weapon", jobs, py) else 1)
