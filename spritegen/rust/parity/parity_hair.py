"""hair.py vs Rust: every style + beards/mustaches x bodies x rows x directions x frames (hair.compose)."""
from common import flat, run
import hair as H

COLS = ("dark_brown", "blonde", "redhead", "raven", "silver", "#6a3fa0", "red", "jade", "ginger", "white")
TAGSETS = [[f"hair:{s}:{COLS[i % len(COLS)]}"] for i, s in enumerate(H.STYLES)] + [
    ["hair:short:black", "beard:full"], ["hair:receding:grey", "beard:long:white", "mustache:walrus:white"],
    ["hair:buzz:ginger", "beard:braided:ginger"], ["hair:topknot:raven", "beard:goatee", "mustache:handlebar"],
    ["hair:long:platinum"], ["hair:afro:#3a2418"], ["hair:mohawk:green", "beard:stubble"], ["beard:short", "mustache:thin"],
    ["hair:plain", "hair:red", "beard:huge"], ["hair:bald", "beard:full:silver"]]
BODIES = [("male", None), ("female", None), ("teen", None), ("child", None), ("muscular", None), ("male", "heads_wolf_male"),
          ("male", "heads_orc_male"), ("female", "heads_human_female_elderly")]
FRAMES = [("walk", d, c) for d in ("up", "left", "down", "right") for c in (0, 1, 2, 3, 5, 7)] + \
         [("hurt", "down", c) for c in (0, 2, 4)] + [("slash", "left", 3), ("climb", "down", 1), ("backslash", "right", 3),
                                                     ("run", "right", 4), ("spellcast", "down", 2), ("sit", "left", 1)]


def py(j):
    return 64, 64, flat(H.compose(j["tags"], j["bt"], j["row"], j["dir"], j["col"], j["head"]))


jobs = []
for i, tags in enumerate(TAGSETS):
    for k, (r, d, c) in enumerate(FRAMES):
        bt, head = BODIES[(i + k) % len(BODIES)]
        jobs.append({"mod": "hair", "tags": tags, "bt": bt, "head": head, "body": H._spec(bt, head), "row": r, "dir": d, "col": c})
if __name__ == "__main__":
    import sys
    sys.exit(0 if run("hair", jobs, py) else 1)
