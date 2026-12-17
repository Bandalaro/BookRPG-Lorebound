"""effect.py vs Rust: every kind x elements x frames alone (dirs, targets, sizes), and on characters (body_of / bare
body mask, targets, a summoned figure) (effect.frame / effect.on_character)."""
from common import flat, run
import character as CH
import effect as E

FIG = ["species:orc", "body:muscular"]


def py(j):
    sp = E.build(j["tags"])
    size, d, t = j.get("size", 64), j.get("dir", "right"), j.get("t", 0)
    tg = tuple(j["target"]) if "target" in j else None
    summon = CH.frame(CH.build(j["summon"]), "walk", "left", 0, size) if "summon" in j else None
    if "on" not in j:
        return size, size, flat(E.frame(sp, t, size, d, tg, summon))
    ch = CH.build(j["on"])
    img = CH.frame(ch, j["row"], d, j["col"], size)
    bm = CH.frame({**ch, "weapon": None, "off": None}, j["row"], d, j["col"], size) if j.get("bare") else None
    return size, size, flat(E.on_character(sp, img, t, d, body_mask=bm, target=tg, summon=summon))


jobs = []
for kind in E.KINDS:
    for el in (None, "fire", "frost", "#ff00aa", "crimson", "nature"):
        sp = E.build([kind] + ([el] if el else []))
        for t in range(sp["frames"]):
            jobs.append({"mod": "effect", "tags": [kind] + ([el] if el else []), "t": t})
for tags in (["orb", "large", "intensity:high", "speed:fast"], ["nova", "tiny", "faint", "slow"], ["bolt", "seed:7"],
             ["beam", "huge", "strong"], ["explosion", "big", "quick", "seed:12345"], ["status:poison"], ["dark", "smoke"],
             ["glow", "runes"], ["shield", "small", "low"], ["rain", "wind"], ["circle", "gold"], ["arc", "huge", "strong"]):
    for t in range(E.build(tags)["frames"]):
        for d in ("right", "left", "down", "up"):
            jobs.append({"mod": "effect", "tags": tags, "t": t, "dir": d, "size": 96})
for tags, tg in ((["bolt"], (30, -20)), (["beam", "frost"], (-25, 30)), (["arrow"], (0, 40)), (["orb", "shadow"], (-40, -1)),
                 (["arc"], (35, -15)), (["arc", "fire"], (-20, -30))):
    for t in range(E.build(tags)["frames"]):
        jobs.append({"mod": "effect", "tags": tags, "t": t, "target": tg, "size": 128})
for t in range(14):
    jobs.append({"mod": "effect", "tags": ["portal", "shadow"], "t": t, "summon": FIG, "size": 128})
HERO = ["body:female", "species:elf", "weapon:staff"]
ROWS = ((["flames"], "walk", "down", {}), (["glow", "arcane"], "idle", "down", {}), (["sparks"], "walk", "right", {}),
        (["shield"], "combat_idle", "down", {}), (["slash"], "hurt", "down", {}), (["crit"], "hurt", "down", {}),
        (["smoke"], "walk", "left", {}), (["bolt", "fire"], "spellcast", "right", {}),
        (["bolt", "lightning"], "spellcast", "right", {"target": (38, -26)}),
        (["beam", "frost"], "spellcast", "right", {"target": (42, 22)}), (["arc"], "spellcast", "right", {"target": (40, -10)}),
        (["arc", "frost"], "slash", "left", {}), (["heal"], "idle", "down", {}),
        (["buff"], "walk", "up", {}), (["debuff"], "idle", "down", {}), (["chains"], "idle", "down", {}),
        (["portal", "shadow"], "spellcast", "right", {"summon": FIG}), (["teleport"], "idle", "down", {}),
        (["stun"], "idle", "down", {}), (["sleep"], "sit", "down", {}), (["bubbles"], "walk", "down", {}),
        (["explosion"], "slash", "left", {}), (["pillar"], "spellcast", "up", {}), (["splat"], "hurt", "down", {}))
LEN = {"walk": 9, "idle": 2, "combat_idle": 2, "hurt": 6, "spellcast": 7, "sit": 3, "slash": 6}
for who in (HERO, ["body:male", "species:dwarf", "weapon:war axe", "offhand:shield"], ["body:male", "weapon:spear"]):
    for tags, row, d, kw in ROWS:
        n = E.build(tags)["frames"]
        for t in sorted({0, n // 3, n // 2, n - 1}):
            for bare in (False, True):
                j = {"mod": "effect", "tags": tags, "t": t, "dir": d, "size": 128, "on": who, "row": row,
                     "col": min(t, LEN[row] - 1), "bare": bare}
                if "target" in kw:
                    j["target"] = kw["target"]
                if "summon" in kw:
                    j["summon"] = kw["summon"]
                jobs.append(j)
if __name__ == "__main__":
    import sys
    sys.exit(0 if run("effect", jobs, py) else 1)
