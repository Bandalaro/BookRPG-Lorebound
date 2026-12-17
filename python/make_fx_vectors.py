"""Writes rpgtui/data/fx_vectors.json (python ui/fx.py -> rust ui/fx.rs frame parity). Run: python python/make_fx_vectors.py
Per data/fx_tags.json name: its tags, the engine's frame count and loop flag, the box the frames share on the 64 px
canvas, the px where a hand-cast effect leaves the hand (clip.launch, null for the rest) and a digest of every frame
as fx.load_clip plays it (sha256 of its RGBA bytes, 16 hex). Re-run after changing
spritegen/effect.py or fx_tags.json; rust ui/fx.rs tests::fx_vectors_match_python checks it."""
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from rpgtui.ui import fx  # noqa: E402


def case(name: str, tags: list) -> dict:
    spec = fx._engine().build(list(tags))
    raw = [fx._image(f) for f in fx._engine().frames(spec)]
    boxes = [b for b in (f.getbbox() for f in raw) if b]
    box = [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)]
    clip = fx.load_clip(name)
    assert [f.tobytes() for f in clip.frames] == [f.crop(box).tobytes() for f in raw], name   # what fx.py plays
    return {"name": name, "tags": tags, "frames": len(raw), "loop": spec["loop"], "box": box,
            "launch": list(clip.launch) if clip.launch else None,
            "digests": [hashlib.sha256(f.tobytes()).hexdigest()[:16] for f in clip.frames]}


if __name__ == "__main__":
    assert fx._engine(), "spritegen/effect.py not found"
    out = {"_doc": "Written by python/make_fx_vectors.py (python ui/fx.py, the reference); rust ui/fx.rs tests must "
                   "match: per effect name its frames, loop, shared box [x0, y0, x1, y1], launch [x, y] | null and frame "
                   "digests.",
           "fps": fx.FPS, "cases": [case(n, t) for n, t in fx.TAGS.items()]}
    dest = HERE / "rpgtui" / "data" / "fx_vectors.json"
    dest.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(f"fx vectors: {len(out['cases'])} effects -> {dest}")
