"""cloth.py vs Rust: outfits x body types x every row / direction (sampled frames) (cloth.compose)."""
from common import flat, run
import cloth as C
from rpgtui.art import lpc

EXTRA = [["top:robe:purple", "sash:gold", "hood:purple", "trims:gold"], ["hood:red"], ["sash"], ["belt", "top:coat:navy"],
         ["top:cloak:#2a4a3a", "armour:leather"], ["armour:chain", "bottom:kilt"], ["top:tunic", "feet:sandals", "trims:silver"]]
OUTFITS = C.OUTFITS + EXTRA
BTS = ("male", "female", "muscular", "teen", "pregnant", "child")


def py(j):
    return 64, 64, flat(C.compose(j["tags"], j["body"], j["row"], j["dir"], j["col"]))


jobs = []
k = 0
for row in lpc.ROW_Y:
    for d in ((lpc.DIRS[2],) if row in lpc.ONE_ROW else lpc.DIRS):
        for bt in BTS:
            n = C._cols(bt, row)
            for c in sorted({0, 1, n // 2, n - 1} - {-1}):
                if c < n:
                    jobs.append({"mod": "cloth", "tags": OUTFITS[k % len(OUTFITS)], "body": C._body(bt), "row": row, "dir": d, "col": c})
                    k += 1
jobs.append({"mod": "cloth", "tags": ["hood"], "body": {"body_type": "male", "parts": [{"item": "body"}, {"item": "heads_minotaur"}]},
             "row": "walk", "dir": "down", "col": 0})
if __name__ == "__main__":
    import sys
    sys.exit(0 if run("cloth", jobs, py) else 1)
