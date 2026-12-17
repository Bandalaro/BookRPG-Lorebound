"""face.py vs Rust: face words x bodies x frames (face.frame), plus CPython set-order emulation."""
import random
from common import flat, run
import face as F
import weapon as W

TEXTS = ["plain", "one-eyed", "eyepatch over the left eye", "eyepatch over his right eye", "glowing red eyes",
         "green eyes", "scar across the right eye", "a scar across her left cheek", "old and wrinkled", "blind",
         "one-eyed old hag with glowing green eyes", "amber eyes", "golden eyes", "violet glowing eyes", "glowing eyes",
         "blind old crone", "scarred grizzled veteran with hazel eyes", "lost his right eye, silver eyes"]
FRAMES = [("walk", d, c) for d in ("up", "left", "down", "right") for c in range(9)] + \
         [(r, d, c) for r in ("slash", "thrust", "spellcast", "shoot", "idle") for d in ("left", "down", "right") for c in (0, 3)] + \
         [("hurt", "down", c) for c in range(6)]
FEMALE = {"body_type": "female", "parts": [{"item": "body", "color": "olive"}, {"item": "heads_human_female"},
                                           {"item": "hair_bob", "color": "blonde"}]}
BODIES = [F.MAN, F.CRONE, FEMALE, W.BODY]


def py(j):
    if j["mod"] == "setorder":
        s = list({tuple(t) for t in j["items"]})
        idx = [j["items"].index(list(t)) for t in s]
        return len(idx), 1, bytes(b for i in idx for b in (i & 255, i >> 8, 0, 0))
    return 64, 64, flat(F.frame(j["body"], F.parse(j["text"]), j["row"], j["dir"], j["col"]))


rnd = random.Random(7)
jobs = [{"mod": "face", "body": BODIES[i % len(BODIES)], "text": t, "row": r, "dir": d, "col": c}
        for i, t in enumerate(TEXTS) for (r, d, c) in FRAMES]
jobs += [{"mod": "setorder", "items": [[rnd.randrange(256) for _ in range(rnd.choice((2, 3)))] for _ in range(rnd.randrange(1, 300))]}
         for _ in range(40)]
if __name__ == "__main__":
    import sys
    sys.exit(0 if run("face", jobs, py) else 1)
