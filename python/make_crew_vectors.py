"""Writes crew_vectors.json (python crew.py -> rust crew.rs prompt parity). Run (from python/): python make_crew_vectors.py
from the python/ folder. A plain .md fixture folder: cast, npc_inputs, the three cast/scene prompts, tables, prep_text."""
import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rpgtui.social import crew  # noqa: E402
from rpgtui.core import pipeline  # noqa: E402

FILES = {
    "STATE.md": "| field | value |\n|---|---|\n| present | npc:bo-renn, Jian Lian with sword, a guard |\n| last_turn | T0003 |\n",
    "NPCS.md": "# NPCS\n## npc:bo-renn [T0001]\n| name | Bo Renn |\n| voice | dry |\n| type | intp |\n\n## npc:old-tam [T0002]\n| voice | slow |\n"
               "\n## npc:mira [T0003]\nidentity: Mira, a clerk\n- **type:** INTP\n",
    "NPCS/ann.md": "# Ann\nname: Ann Vey\nlook: red coat\n",
    "KNOWLEDGE.md": "| owner | content | class | turn |\n|---|---|---|---|\n| npc:bo-renn | the mill floods | character-known | T0001 |\n"
                    "| npc:ann | Bo stole flour | character-known | T0002 |\n",
    "RELATIONSHIPS.md": "## Edges\n| source | target | trust | affection | turn |\n|---|---|---|---|---|\n"
                        "| npc:ann | npc:bo-renn | 0.1 | 0.30 | T0002 |\n| npc:bo-renn | npc:ann | 0.9 | 0.95 | T0002 |\n",
    "THREADS.md": "| id | status | owed |\n|---|---|---|\n| thread:mill | open | find the miller |\n| thread:old | resolved | x |\n",
    "JOURNAL.md": "| T0003 | day 1 | player-visible | Bo smiled. |\n",
}
PLAYER = "I ask Ann and old tam about the flood."
LAST = "Rain on the roof. " * 300
FACTS = ("CODE FACTS (the app's code owns these)\n- time: Day 2, dusk\n- npc:bo-renn owes the guild 3 coins\n"
         "- Ann Vey's stall is shut\n- hero skill: blade 2\n- Bobby sings at the inn\n- old tam: limps")   # npc_facts
PLAN = {"beat": "rain", "intent": "ask", "n": 2}
INTENTS = [{"npc": "npc:bo-renn", "wants": "hide", "does": "runs", "says": "Not me!", "feels": "afraid",
            "toward_hero": "wary", "hides": "the flour"},
           {"npc": "npc:ann", "wants": "truth", "does": "points", "says": "", "feels": "angry", "toward_hero": "warm",
            "hides": ""}]
PREP = {"world": {"world": "dusk; rain", "offscreen": [{"npc": "npc:old-tam", "where": "bridge", "does": "waits"}]},
        "heart": {"kind": "warmth", "beat": "Bo shares bread", "pair": ["npc:ann", "npc:bo-renn"]},
        "director": {"pushes": ["the collector knocks", "the river rises"]}}
DUE = [["flood", "Old Mill", "the river", "the river floods"]]
SHIFT = {"trust": 0.5, "affection": 0.1, "tension": -0.05}
PRONOUNS = [{"npc": "npc:bo-renn", "pronouns": "He/Him"}, {"npc": "npc:ann", "pronouns": "she/her"},
            {"npc": "npc:old-tam", "pronouns": "they/them"}, {"npc": "npc:jian-lian", "pronouns": "he/him"}]
_ALL = ["INTJ", "INTP", "ENTJ", "ENTP", "INFJ", "INFP", "ENFJ", "ENFP", "ISTJ", "ISFJ", "ESTJ", "ESFJ", "ISTP", "ISFP",
        "ESTP", "ESFP"]
TYPES = [   # distinct-npcs.md: crew.assign_types cases
    [["npc:a", "## npc:a\n| name | A |"]],                                                # missing
    [["npc:a", "| type | ENFP |"], ["npc:b", "type: enfp"], ["npc:c", "type: merchant"]],  # duplicate, not a type
    [[f"npc:n{i}", f"| type | {t} |"] for i, t in enumerate(_ALL)]                        # all 16 used, then least-used
    + [["npc:x", "| type | INTJ |"], ["npc:y", "| type | INTJ |"], ["npc:z", "voice: soft"]],
]
# test 1b scene checks: (prose, move, hero, names) -> scene_faults / short_lines; recall questions; the focus block
FRAG = "Clutching the vial.\nTheir fingers trembling.\nThey look up.\nAt Lin Yue.\nEyes wide.\nThey whisper.\nLin Yue doesn't answer.\nA bell tolls."
GOOD = ("You slip after the cloaked man into the alley, keeping low in the shadows of the kiln wall. The ash is soft.\n\n"
        "[roll 2d6+1 = 9 vs 8: success]\n\nHe stops by a door... You hold your breath and wait, the jian cold at your hip.\n\n"
        "*Referee: harm capped at 0.*\n\nWhat do you do?")
SCENES = [[FRAG, "I sneak after the cloaked man into the alley, keeping to the shadows.", "Lin Yue", ["Little Rui"]],
          [GOOD, "I sneak after the cloaked man into the alley, keeping to the shadows.", "Lin Yue", ["Little Rui"]],
          [GOOD, "I haggle with Fat Bao for moon-moss.", "Lin Yue", ["Fat Bao"]],
          [GOOD.replace("You slip", "Lin Yue’s hand shakes. You slip"), "/wait 1 hour", "Lin Yue", []],
          ["Bo said: \"Lin Yue knows. Lin Yue walks.\" You nod. It rains.\n\nYou wait. Bo waits too.", "I wait", "Lin Yue", []],
          ["", "I go", "Lin Yue", []],
          # test 1c: a trailing option menu (bullets / numbers, one short line after allowed); a lone bullet is fine
          [GOOD.replace("What do you do?", "Will you:\n- snatch the tile\n* run for the gate\n**3.** wait\n\nOr something else?"),
           "I sneak after the cloaked man into the alley, keeping to the shadows.", "Lin Yue", []],
          [GOOD + "\n\n1. Fight\n2) Flee", "I sneak after the cloaked man into the alley, keeping to the shadows.", "Lin Yue", []],
          [GOOD + "\n\n- a lone note", "I sneak after the cloaked man into the alley, keeping to the shadows.", "Lin Yue", []]]
RECALL = ["What do I remember about the Sunken Sect and the history of this region?", "I draw my sword.",
          "Who was the old mayor?", "remind me of the oath"]
FOCUS = {"focus/KNOWLEDGE.md": "| owner | status | content | class | turn |\n|---|---|---|---|---|\n"
                               "| @protagonist | known | the Sunken Sect built the tower | character-known | T0001 |\n"
                               "| @protagonist | false | the sect still lives | character-known | T0002 |\n"
                               "| npc:bo | known | Bo hides gold | character-known | T0002 |\n"
                               "| @protagonist | known | the secret vault opens at dawn | gm-secret | T0003 |\n"
                               "| @protagonist | known | the river floods in spring | player-visible | T0004 |\n",
         "focus/WORLD.md": "## Facts\n| class | fact | turn |\n|---|---|---|\n| player-visible | The region was founded in Year 1. | T0000 |\n"
                           "| gm-secret | The sect hides below. | T0000 |\n| player-visible | The sunken  bell rings. | T0000 |\n"}
FOCUS_MOVE = "What do I remember about the sunken sect?"
TOUCHED = [{"op": "section", "file": "NPCS.md", "heading": "## npc:old-tam [T0004]", "text": "x"}]
# paid GUI round 1: crew.touch_threads (rows + scenes from that run's THREADS.md / turns; the GM's own row; a closed one)
TOUCH = {"touch/THREADS.md": "| id | status | opened | owed / payoff (what still has to happen) | last_touched |\n|---|---|---|---|---|\n"
         "| thread:nine-sorrows | open | T0000 | The Tower of Nine Sorrows waits near Emberfall: three floors, a bronze key, "
         "Wen the Ninth Sorrow and his inheritance. | T0000 |\n"
         "| thread:caged-beast-child | open | T0000 | KARMA CHOICE: a horned beast-child is caged in the Bone Kennels of the "
         "tower; Tie Gang will pay well for her. Free her (merit) or sell her (sin). | T0000 |\n"
         "| thread:gang-war | open | T0000 | The Red Lotus Knives and the Azure Fang fight over Lowstack; each wants the "
         "hero inked or on their payroll. | T0000 |\n"
         "| thread:missing-prince | open | T0000 | The Ninth Prince vanished last year; the Emperor offers a marquisate. | T0000 |\n"
         "| thread:oath | open | T0000 | Bram swore an oath to Hask. | T0000 |\n| thread:feud | open | T0000 | Bram owes Hask a blade. | T0000 |\n"
         "| thread:oath | resolved | T0000 | Bram swore an oath to Hask. | T0002 |\n\n## Resolved\n| id | opened | resolved | outcome |\n|---|---|---|---|\n"}
TOUCH_SCENES = [["“Move sharp! Marquis Tie‑gang wants the gate clear before sundown.” ... the skyline—the Tower of Nine "
                 "Sorrows. Marquis Tie‑gang—the Mayor of Emberfall—has been gathering sellswords.", []],
                ["“They hire out of the Red Lotus for picking off runners. Cheap knives, cheaper morals.”", []],
                ["“They hire out of the Red Lotus.”", [{"op": "thread", "values": {"id": "thread:gang-war", "status": "advancing"}}]],
                ["The road runs on toward Emberfall; Lowstack smokes.", []],
                ["Hask waits for Bram at the gate.", []],
                ["", []]]


def main() -> None:
    d = Path(tempfile.mkdtemp(prefix="lbcrew-"))
    try:
        for rel, text in {**FILES, **FOCUS, **TOUCH}.items():
            (d / rel).parent.mkdir(parents=True, exist_ok=True)
            (d / rel).write_bytes(text.encode("utf-8"))
        present = ["npc:bo-renn", "Jian Lian with sword", "a guard"]
        cast = crew.cast(d, {"present_raw": present}, PLAYER + "\n" + LAST)
        inputs = [crew.npc_inputs(d, n) for n, _ in cast if n != "npc:jian-lian"]
        out = {"note": "crew.py prompt parity (rust crew.rs); regenerate with make_crew_vectors.py",
               "files": {**FILES, **FOCUS, **TOUCH}, "touch_scenes": TOUCH_SCENES, "scenes": SCENES, "recall": RECALL, "focus_move": FOCUS_MOVE, "present": present, "player": PLAYER, "last_scene": LAST, "plan": PLAN, "facts": FACTS,
               "intents": INTENTS, "prep": PREP, "due": DUE, "shift": SHIFT, "pronouns": PRONOUNS, "touched": TOUCHED, "types": TYPES,
               "expect": {
                   "cast": [list(c) for c in cast],
                   "inputs": inputs,
                   "npc_facts": crew.npc_facts(FACTS, [(inputs[0]["id"], inputs[0]["name"])]),
                   "npc_messages": crew.npc_messages("RULES", PLAYER, LAST, inputs[0],
                                                     crew.npc_facts(FACTS, [(inputs[0]["id"], inputs[0]["name"])])),
                   "cast_messages": crew.cast_messages("RULES", PLAYER, LAST, inputs,
                                                       crew.npc_facts(FACTS, [(i["id"], i["name"]) for i in inputs])),
                   "tables": crew.tables(d),
                   "scene_messages": crew.scene_messages("RULES", PLAYER, PLAN, INTENTS, [], "MEMORY", crew.tables(d)),
                   "threads": crew.threads_text(d),
                   "between": crew.between(d, "npc:ann", "npc:bo-renn"),
                   "heart_changes": crew.heart_changes(d, "npc:ann", "npc:bo-renn", SHIFT, "T0004"),
                   "prep_text": crew.prep_text(PREP, [tuple(x) for x in DUE]),
                   "pronoun_changes": crew.pronoun_changes(d, PRONOUNS, TOUCHED),
                   "assign_types": [crew.assign_types([tuple(e) for e in case]) for case in TYPES],
                   "type_fixes": [list(x) for x in crew.type_fixes(d, "T0004")],
                   "offscreen": [o["id"] for o in crew.offscreen(d, [c[0] for c in cast])],
                   "scene_faults": [crew.scene_faults(*s) for s in SCENES],
                   "short_lines": [crew.short_lines(s[0]) for s in SCENES],
                   "fix_prompt": crew.fix_prompt(["fragments", "move", "person", "menu"], SCENES[0][1]),
                   "recall_ask": [crew.recall_ask(m) for m in RECALL],
                   "focus_text": crew.focus_text(d / "focus", FOCUS_MOVE),
                   "touch_threads": [crew.touch_threads(d / "touch", sc, ch) for sc, ch in TOUCH_SCENES],
               }}
        (Path(__file__).parent / "rpgtui" / "data" / "crew_vectors.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n",
                                                                 encoding="utf-8", newline="\n")   # LF: Rust include_str!
        print("wrote crew_vectors.json")
    finally:
        shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    main()
