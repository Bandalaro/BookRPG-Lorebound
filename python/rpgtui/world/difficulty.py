"""Consequence dial (docs/features/consequence-dial.md): Gentle / Fair / Brutal, picked in New Game only and
stored as CAMPAIGN.md `difficulty`. The dial scales risk, harm, foes and roll targets; it never cuts rewards
(the fairness floor rides in every prompt). Table + prompt text: data/difficulty.json. Twin: rust/src/world/difficulty.rs.

Self-check: `python -m rpgtui.world.difficulty` (runs data/difficulty_vectors.json).
"""
from __future__ import annotations
import json
from pathlib import Path

from ..ai import prompts

D = prompts.resolve_tree(json.loads((Path(__file__).parent.parent / "data" / "difficulty.json").read_text(encoding="utf-8")))
LEVELS = list(D["levels"])          # gentle, fair, brutal (New Game order)
DEFAULT = D["default"]


def level_of(value: str | None) -> str:
    """A CAMPAIGN.md value -> a level: first word, case-insensitive ('Brutal (locked)' -> brutal); unknown = fair."""
    w = (value or "").strip().split()
    w = w[0].strip("*_`.,;:()").lower() if w else ""
    return w if w in D["levels"] else DEFAULT


def read(camp: Path) -> str:
    """The campaign's level from CAMPAIGN.md `difficulty` (missing / unknown = fair)."""
    from ..core import engine_native
    return level_of(engine_native.state_map(camp, "CAMPAIGN.md").get("difficulty"))


def _vars(level: str) -> dict:
    t = D["levels"][level_of(level)]
    return {"level": level_of(level), "label": t["label"], "risk": t["risk"], "target": f"{t['target']:+d}",
            "enemy": f"{t['enemy']:+d}", "warn_turns": str(t["warn_turns"])}


def _fill(s: str, v: dict) -> str:
    for k, x in v.items():
        s = s.replace("{" + k + "}", x)
    return s


def prompt_lines(level: str) -> str:
    """The Director / Scene Writer / single-GM fragment: the level + the fairness floor."""
    v = _vars(level)
    return "\n".join(_fill(line, v) for line in D["prompt"])


def brief_line(level: str) -> str:
    """The New Game brief line (screens.brief_text) that tells the GM to write the field into CAMPAIGN.md."""
    return _fill(D["brief"], _vars(level))


def adjust_target(target: int, level: str) -> int:
    """An unopposed check's target T for this level (never below 2: 2d6 can always reach it)."""
    return max(2, target + D["levels"][level_of(level)]["target"])


def apply(plan: dict, level: str) -> dict:
    """Shift the Director's checks in place before pipeline.roll_checks: unopposed T via adjust_target, opposed
    checks via the foe's capability. Returns the plan."""
    e = D["levels"][level_of(level)]["enemy"]
    for c in plan.get("checks", []):
        if c.get("opposed_by"):
            c["opp_capability"] = c.get("opp_capability", 0) + e
        else:
            c["target"] = adjust_target(c["target"], level)
    return plan


def check() -> None:
    v = json.loads((Path(__file__).parent.parent / "data" / "difficulty_vectors.json").read_text(encoding="utf-8"))
    for raw, want in v["level_of"]:
        assert level_of(raw) == want, (raw, want)
    for t, lv, want in v["adjust_target"]:
        assert adjust_target(t, lv) == want, (t, lv, want)
    for case in v["apply"]:
        assert apply(json.loads(json.dumps(case["plan"])), case["level"]) == case["want"], case
    for lv, want in v["prompt_lines"].items():
        assert prompt_lines(lv) == want, (lv, prompt_lines(lv))
    for lv, want in v["brief_line"].items():
        assert brief_line(lv) == want, (lv, brief_line(lv))
    for lv in LEVELS:   # the fairness floor is in every level's prompt
        assert "never cuts rewards" in prompt_lines(lv) and "signposted" in prompt_lines(lv), lv
    from ..core import store
    with store.tempdir() as d:
        g = Path(d) / "vale"
        g.mkdir()
        assert read(g) == "fair"
        (g / "CAMPAIGN.md").write_text("| field | value |\n|---|---|\n| difficulty | Brutal |\n", encoding="utf-8")
        assert read(g) == "brutal"
    print("difficulty check ok")


if __name__ == "__main__":
    check()
