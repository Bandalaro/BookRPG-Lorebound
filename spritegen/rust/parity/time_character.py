"""Timing: one character, 108 frames (walk x 4 dirs x 9 cols x 3 repeats), Python vs Rust (startup excluded)."""
import time
from common import rust
import character as CH
T = ["body:female", "species:elf", "hair:long_messy:red", "top:robe:purple", "weapon:staff"]
jobs = [{"mod": "character", "tags": T, "row": "walk", "dir": d, "col": c, "size": 128}
        for _ in range(3) for d in ("up", "left", "down", "right") for c in range(9)]
t = time.perf_counter()
ch = CH.build(T)
for j in jobs:
    CH.frame(ch, j["row"], j["dir"], j["col"], 128)
py = time.perf_counter() - t
rust(jobs[:1])                                   # warm the OS file cache
r1 = min(rust(jobs[:1])[1] for _ in range(3))
rn = min(rust(jobs)[1] for _ in range(3))
print(f"character x{len(jobs)}: python {py:.2f} s, rust {rn - r1:.3f} s (+{r1:.2f} s startup+1 frame) -> {py / max(rn - r1, 1e-3):.0f}x")
