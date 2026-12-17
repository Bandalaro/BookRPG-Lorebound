"""character.py vs Rust: tag sets (species, shape, face, hair, cloth, weapons) x rows / directions (character.frame)."""
from common import flat, run
import character as CH
from rpgtui.art import lpc

TAGS = [
    ["body:female", "age:old", "species:elf", "hair:long_messy:red", "eye:left:shut", "weapon:shashka"],
    ["body:male", "build:heavy", "species:dwarf", "weapon:war axe", "armour:chain"],
    ["body:male", "height:tall", "weapon:staff", "top:robe:purple", "hood:purple", "eyes:blue:glow"],
    ["body:female", "species:orc", "weapon:spear", "offhand:shield", "scar:right"],
    ["body:muscular", "species:minotaur", "weapon:greatsword"],
    ["body:teen", "species:catfolk", "hair:ponytail:ginger", "weapon:bow"],
    ["body:male", "height:short", "build:thin", "species:goblin", "weapon:dagger", "eye:right:patch"],
    ["body:female", "species:vampire", "top:dress:#5a1020", "weapon:curved red-glowing shashka"],
    ["body:male", "species:skeleton", "weapon:crook"],
    ["body:pregnant", "species:fairy", "top:tunic:green"],
    ["body:child", "species:halfling", "hair:curly:blonde"],
    ["body:male", "species:demon", "weapon:mace", "offhand:dagger", "build:heavy", "height:tall"],
    ["body:female", "age:old", "species:tiefling", "posture:upright", "weapon:long staff", "wrinkles"],
    ["body:male", "hair:bald", "wear:torso_clothes_longsleeve:white", "posture:upright"],
    ["body:male", "species:dragonkin", "weapon:crossbow", "beard:goatee"],
    ["body:female", "species:werewolf", "weapon:flail"],
    ["body:male", "head:heads_orc_male", "hair:bald", "posture:upright", "top:coat:navy", "feet:boots"],
    ["body:female", "species:zombie", "head:heads_human_female_elderly", "skin:zombie_green", "head:bogus", "beard:full"],
    ["body:female", "skin:lpcr.honey", "head:heads_human_female", "hair:xlong:white", "top:longsleeve:blue", "weapon:rapier"],
]
ROWS = [("walk", 0), ("walk", 3), ("idle", 0), ("combat_idle", 1), ("slash", 3), ("thrust", 4), ("shoot", 6),
        ("spellcast", 2), ("hurt", 3), ("run", 5), ("jump", 2)]


def py(j):
    return j["size"], j["size"], flat(CH.frame(CH.build(j["tags"]), j["row"], j["dir"], j["col"], j["size"]))


jobs = []
for i, t in enumerate(TAGS):
    for row, c in ROWS:
        if row not in lpc.ROW_Y:
            continue
        for d in ((lpc.DIRS[2],) if row in lpc.ONE_ROW else lpc.DIRS):
            jobs.append({"mod": "character", "tags": t, "row": row, "dir": d, "col": c, "size": 128 if i % 4 else 64 + 64 * (i % 3)})
if __name__ == "__main__":
    import sys
    sys.exit(0 if run("character", jobs, py) else 1)
