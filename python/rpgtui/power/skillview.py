"""Skill -> cast animation (docs/features/ui-merchant-skilltree-design.md section 3.3): which LPC row the hero acts
out for a skill, and which fx clip (a data/fx_tags.json name, drawn by the sprite engine) plays over it.
Data: data/skillview.json. Twin: power/skillview.rs,
pinned by data/skillview_vectors.json.

Check: python -m rpgtui.power.skillview  (--write regenerates the vectors)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
D = json.loads((DATA / "skillview.json").read_text(encoding="utf-8"))


def words(atoms: list[str]) -> list[str]:
    """'form:blade' / '+swift' / '~stepped' -> 'blade' / 'swift' / 'stepped' (lower case, in order)."""
    return [a.rpartition(":")[2].strip("+~ ").lower() for a in atoms if a.strip()]


def cast(atoms: list[str]) -> dict:
    """{row, dir, frames, fx}: the first rule with a matching word; fx "" = no clip."""
    ws = words(atoms)
    for r in D["rules"]:
        if any(w in ws for w in r["any"]):
            row, fx = r["row"], r["fx"]
            if r.get("swift_row") and "swift" in ws:
                row = r["swift_row"]
            for key in ("element_fx", "spell_fx"):
                if r.get(key):
                    fx = next((D[key][w] for w in ws if w in D[key]), fx)
            return {"row": row, "dir": r["dir"], "frames": r["frames"], "fx": fx}
    return dict(D["mundane"])


CASES = [["form:blade", "verb:harm", "element:storm", "+swift"], ["form:sword"], ["verb:cut", "element:fire"],
         ["form:lance"], ["verb:pierce", "element:frost"], ["form:bow"], ["form:bow", "element:lightning"],
         ["element:qi", "verb:sense"], ["verb:heal"], ["element:shadow", "verb:harm"], ["element:earth"],
         ["element:water", "delivery:touch"], ["element:mind", "verb:reveal"], ["~stepped", "verb:move"],
         ["verb:dash"], ["element:lore", "verb:reveal", "delivery:item"], ["verb:forage"], [],
         ["form:blade", "~stepped"], ["element:rune", "form:spear"]]


def vectors() -> list[dict]:
    return [{"atoms": a, "want": cast(a)} for a in CASES]


def check() -> None:
    assert cast(["form:blade", "+swift", "element:storm"]) == {"row": "backslash", "dir": "right", "frames": 6,
                                                               "fx": "chain-lightning"}
    assert cast(["element:qi"])["fx"] == "qi-charge" and cast(["element:qi"])["row"] == "spellcast"
    assert cast(["verb:forage"]) == D["mundane"]
    names = json.loads((DATA / "fx_tags.json").read_text(encoding="utf-8"))["fx"]
    for f in {c["want"]["fx"] for c in vectors()} - {""}:
        assert f in names, f"fx not in fx_tags.json: {f}"
    got = json.loads((DATA / "skillview_vectors.json").read_text(encoding="utf-8"))
    assert got == vectors(), "skillview_vectors.json is stale: run with --write"


if __name__ == "__main__":
    if "--write" in sys.argv:
        (DATA / "skillview_vectors.json").write_text(json.dumps(vectors(), indent=1) + "\n", encoding="utf-8")
    check()
    print("skillview ok")
