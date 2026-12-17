"""Which LPC sheets the apps no longer read once characters are generated (sprite-engine-in-apps.md).
A sheet folder is droppable when only mapped / dropped parts (engine_map.json) use it; any kept part (wear:) or the
body / heads keep it. Prints MB per group and writes spritegen/out/droppable.txt (folder list)."""
import json
import os
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
LPC = ROOT / "assets" / "lpc"
SS = LPC / "spritesheets"
M = json.loads((ROOT / "python/rpgtui/data/engine_map.json").read_text(encoding="utf-8"))
idx = json.loads((LPC / "index.json").read_text(encoding="utf-8"))
gen = set(M["hair"]) | set(M["beard"]) | set(M["mustache"]) | set(M["cloth"]) | set(M["weapon"]) | set(M["shield"])


def group(item):
    if item in gen:
        return "generated"
    if any(item.startswith(p) for p in M["drop"]):
        return "dropped"
    return "kept"


use = defaultdict(set)                                     # top folder (2 levels) -> groups
for p in idx["parts"]:
    g = group(p["item"])
    for lay in p.get("layers") or []:
        for path in (lay.get("paths") or {}).values():
            top = "/".join(path.strip("/").split("/")[:2])
            use[top].add(g)


def size(d: Path) -> int:
    t = 0
    for r, _, fs in os.walk(d):
        t += sum(os.path.getsize(os.path.join(r, f)) for f in fs)
    return t


tot = {"drop": 0, "keep": 0}
lines = []
for top, gs in sorted(use.items()):
    d = SS / top
    if not d.exists():
        continue
    b = size(d)
    k = "keep" if "kept" in gs else "drop"
    tot[k] += b
    lines.append(f"{k}\t{b / 1e6:9.2f} MB\t{top}\t{','.join(sorted(gs))}")
allb = size(SS)
(ROOT / "spritegen/out/droppable.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
print(f"spritesheets {allb / 1e6:.1f} MB: droppable {tot['drop'] / 1e6:.1f} MB, kept {tot['keep'] / 1e6:.1f} MB, "
      f"unreferenced {(allb - tot['drop'] - tot['keep']) / 1e6:.1f} MB")
sys.exit(0)
