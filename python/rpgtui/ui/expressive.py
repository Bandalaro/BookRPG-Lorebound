"""Low-end mode, expressive pack for single-model machines (docs/features/low-end-phase-CDE.md): the pure pieces.
Twin: rust/src/ui/expressive.rs; data: data/expressive.json (+ prompts/lowend/expressive-*.md, style-head.md, style/).
Only used under a local_profile (the engine gates every call); blank profile = today's behaviour.

schema(base)            base plan schema + the REQUIRED expressive fields (before `story` when there is one)
voice_card(card, rels, agenda)  one VOICE line from stored NPC data (speech, tics, topics, mood, nature, toward the hero)
voiced(inp)             the NPC input's card with its VOICE line first
cast_lines(inputs, voices)  "- Name (id): VOICE ..." per present NPC (the Director's PRESENT, the scene's VOICES)
director_text / scene_text  the instructions appended to the Director (or single call) and the Scene Writer
fill(v, cast)           the model's expressive fields, every missing one defaulted by code (notes; no re-ask)
style(campaign)         the tone's example passages for the shared prefix ("" while the file is a placeholder)
check(scene)            stock phrases found + dialogue not in straight double quotes (metrics only)

Self-check: `python -m rpgtui.ui.expressive` (`--regen` rewrites data/expressive_vectors.json).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from ..core import pipeline
from ..ai import prompts

DATA = Path(__file__).parent.parent / "data"
D = prompts.resolve_tree(json.loads((DATA / "expressive.json").read_text(encoding="utf-8")))
V = D["voice"]


def schema(base: dict) -> dict:
    """A copy of `base` (an object schema) with plan_fields added: in properties and required, right before
    `story` when base has one (the single call: the plan comes before the streamed scene), else at the end."""
    props, req = dict(base["properties"]), list(base["required"])
    at = req.index("story") if "story" in req else len(req)
    req[at:at] = [k for k in D["plan_order"] if k not in req]
    keys = list(props)
    k_at = keys.index("story") if "story" in keys else len(keys)
    keys[k_at:k_at] = [k for k in D["plan_order"] if k not in props]
    props.update({k: D["plan_fields"][k] for k in D["plan_order"]})
    return dict(base, required=req, properties={k: props[k] for k in keys})


def _clean(s: str) -> str:
    """Turn tags ([T0042]) dropped, whitespace collapsed, trailing separators trimmed."""
    out, i = [], 0
    while i < len(s):
        if s.startswith("[T", i):
            j = i + 2
            while j < len(s) and s[j].isdigit():
                j += 1
            if j > i + 2 and j < len(s) and s[j] == "]":
                i = j + 1
                continue
        out.append(s[i])
        i += 1
    return " ".join("".join(out).split()).strip(" ;,")


def _cap(t: str, n: int) -> str:
    return t if len(t) <= n else t[:n].rstrip() + "…"


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _value(text: str, key: str) -> str:
    """The first '| key | value |' row or 'key: value' line (key case-insensitive; '- ' / '*' bullets allowed)."""
    for ln in text.split("\n"):
        s = ln.strip()
        if s.startswith("|"):
            c = _cells(s)
            if len(c) >= 2 and c[0].lower() == key:
                v = _clean(c[1])
                if v:
                    return v
        else:
            s = s.lstrip("-* ").replace("**", "")
            if s.lower().startswith(key + ":"):
                v = _clean(s[len(key) + 1:])
                if v:
                    return v
    return ""


def _toward_hero(nid: str, rels: str) -> str:
    """The NPC's latest RELATIONSHIPS row toward the hero: its filled feeling columns ('trust 0.7, affection 0.85')."""
    head, got = None, ""
    for ln in rels.split("\n"):
        if not ln.strip().startswith("|"):
            continue
        c = [x.lower() for x in _cells(ln)]
        if any(x in V["id_cols"] for x in c):
            head = c
            continue
        if not head or all(set(x) <= set("-: ") for x in c):
            continue
        row = dict(zip(head, _cells(ln)))
        ids = [row.get(k, "").lower() for k in V["id_cols"] if k != "turn"]
        src = row.get("source", row.get("from", row.get("a", ""))).lower()
        if (not nid or src == nid) and any(x in V["hero"] for x in ids):
            got = ", ".join(f"{k} {_clean(v)}" for k, v in row.items() if k not in V["id_cols"] and _clean(v))
    return got


def voice_card(card: str, rels: str = "", agenda: str = "", nid: str = "") -> str:
    """'VOICE: speaks: ...; tics: ...; talks about: ...; mood: ...; nature: ...; toward the hero: trust 0.7' from the
    stored data (agenda first: its mood is the newest), each part capped, the whole line capped; "" = nothing known."""
    text = (agenda or "") + "\n" + (card or "")
    from ..social.crew import type_cue
    cue = type_cue(card or "")   # distinct-npcs.md: the personality type + its voice cue first
    parts = [f"type: {cue}"] if cue else []
    for label, keys in V["parts"]:
        v = next((x for x in (_value(text, k) for k in keys) if x), "")
        if v:
            parts.append(f"{label}: {_cap(v, V['part_cap'])}")
    th = _toward_hero(nid, rels or "")
    if th:
        parts.append(f"toward the hero: {_cap(th, V['part_cap'])}")
    return _cap("VOICE: " + "; ".join(parts), V["cap"]) if parts else ""


def voiced(inp: dict) -> str:
    """The input's card with its VOICE line first (the lowend card budget then caps both together)."""
    v = voice_card(inp.get("card", ""), inp.get("rels", ""), inp.get("agenda", ""), inp.get("id", ""))
    return f"{v}\n{inp.get('card', '')}" if v else inp.get("card", "")


def cast_lines(inputs: list[dict], voices: bool) -> str:
    """'- Name (id)' per present NPC, + ': VOICE ...' when voices (taken from the card's first line)."""
    out = []
    for i in inputs:
        first = (i.get("card") or "").split("\n", 1)[0]
        out.append(f"- {i['name']} ({i['id']})" + (f": {first[len('VOICE: '):]}" if voices and first.startswith("VOICE: ") else ""))
    return "\n".join(out)


def director_text(inputs: list[dict], voices: bool = True) -> str:
    return pipeline.fill(D["director"], {"cast": cast_lines(inputs, voices) or D["no_cast"]})


def scene_text(inputs: list[dict], voices: bool = True) -> str:
    lines = cast_lines(inputs, True) if voices else ""
    vs = "\n" + D["voices_head"] + "\n" + lines if lines and ": " in lines else ""
    return pipeline.fill(D["scene"], {"cliches": ", ".join(f'"{c}"' for c in D["cliches"][:D["cliche_hint"]]),
                                      "voices": vs})


def _s(v) -> str:
    return " ".join(v.split()) if isinstance(v, str) else ""


def _list(v, n: int, dflt: list[str]) -> list[str]:
    got = [_s(x) for x in v if _s(x)][:n] if isinstance(v, list) else []
    return got + dflt[len(got):n]


def fill(v, cast: list[tuple[str, str]]) -> tuple[dict, list[str]]:
    """The reply object's expressive fields for the present cast [(id, name)]: one feelings entry per cast member
    (matched by id, id without "npc:", or name; others dropped), each blank field defaulted; hook; sensory = 3, choices = 2 (padded with
    defaults). -> (fields, notes)."""
    v = v if isinstance(v, dict) else {}
    dflt, notes = D["defaults"], []
    raw = [x for x in v.get("feelings") if isinstance(x, dict)] if isinstance(v.get("feelings"), list) else []
    feelings = []
    for nid, name in cast:
        keys = (nid.lower(), name.lower(), nid.split(":", 1)[-1].lower())   # small models drop the "npc:" prefix
        hit = next((x for x in raw if _s(x.get("npc")).lower() in keys), None)
        if hit is None:
            notes.append(f"feelings.{nid}: default")
            hit = {}
        e = {"npc": nid}
        for k in D["feeling_keys"]:
            e[k] = _s(hit.get(k)) or dflt[k]
            if hit and not _s(hit.get(k)):
                notes.append(f"feelings.{nid}.{k}: default")
        feelings.append(e)
    hook = _s(v.get("hook"))
    if not hook:
        notes.append("hook: default")
    out = {"feelings": feelings, "hook": hook or dflt["hook"]}
    for k, n in (("sensory", 3), ("choices", 2)):
        out[k] = _list(v.get(k), n, dflt[k])
        if out[k] != _list(v.get(k), n, []):
            notes.append(f"{k}: default")
    return out, notes


def tone(campaign: str) -> str:
    """The style tone from CAMPAIGN.md's tone, then genre words; else the default."""
    S = D["style"]
    for key in ("tone", "genre"):
        ws = set(re.findall(r"[a-z]+", _value(campaign, key).lower()))
        for name, kws in S["tones"]:
            if ws & set(kws):
                return name
    return S["default"]


def style(campaign: str, files: dict | None = None, cap: int | None = None) -> str:
    """The style-example slot for the shared prefix: '\\n\\n' + head + the tone's passages (capped), "" when the
    file (and the default's) is still a placeholder. Stable per campaign, so the prefix stays cached."""
    S = D["style"]
    files = S["files"] if files is None else files
    t = tone(campaign)
    for name in (t, S["default"]):
        text = (files.get(name) or "").strip()
        if text and not text.lower().startswith(S["placeholder"]):
            return "\n\n" + S["head"] + "\n" + _cap(text, cap or S["cap"])
    return ""


def check(scene: str) -> dict:
    """After the scene (metrics only, never re-asked): stock phrases found (list order) + dialogue marks that are not
    straight double quotes (curly quotes, lines opening with a dash)."""
    low = scene.lower()
    bad = scene.count("“") + scene.count("”") + sum(1 for ln in scene.split("\n") if ln.lstrip().startswith(("—", "–")))
    return {"cliches": [c for c in D["cliches"] if c in low], "dialogue": bad}


# ---------------------------------------------------------------- vectors
VECTORS = DATA / "expressive_vectors.json"
_NELLA = ("## npc:nella-saye [T0000]\n| field | value |\n|---|---|\n| temperament | Warm, distractible, touchy [T0000] |\n"
          "| expression | Runs ahead of her sentences, loses a word then laughs [T0316] |\n| speaks_about | lunch boxes; "
          "circuits |")
_RELS = ("| source | target | trust | respect | affection | fear | turn |\n|---|---|---|---|---|---|---|\n"
         "| @protagonist | npc:nella-saye | 0.9 | | 0.8 | | T0000 |\n| npc:nella-saye | @protagonist | 0.7 | | 0.85 | | T0000 |\n"
         "| npc:nella-saye | @protagonist | 0.6 | 0.02 | 0.9 | | T0008 |")


def _cases() -> dict:
    return {
        "voice": [[_NELLA, _RELS, "goal: finish the hearth\nplan: ask Rian\nmood: anxious [T0009]", "npc:nella-saye"],
                  ["# Bo\nvoice: loud, clipped\n- **tics:** cracks his knuckles\npersonality: " + "blunt " * 40, "", "", "npc:bo"],
                  ["# Ghost\n(no card in the save yet)", "(none recorded)", "(none yet)", "npc:ghost"],
                  ["# Vey\n- **Type:** estp (code T0003; missing)\nvoice: loud, clipped\nmood: bored", "", "", "npc:vey"]],
        "schema": [{"type": "object", "required": ["mode", "story", "changes"],
                    "properties": {"mode": {"type": "string"}, "story": {"type": "string"}, "changes": {"type": "array"}}},
                   {"type": "object", "required": ["mode", "beat"], "properties": {"mode": {"type": "string"},
                                                                                   "beat": {"type": "string"}}}],
        "inputs": [{"id": "npc:bo", "name": "Bo", "card": "VOICE: speaks: loud\n# Bo"},
                   {"id": "npc:nella", "name": "Nella", "card": "# Nella"}],
        "fill": [
            {"feelings": [{"npc": "Bo", "feeling": "angry", "subtext": " wants  coin ", "tell": "fists", "voice_line": "Pay up!"},
                          {"npc": "npc:ghost", "feeling": "x"}, "junk"],
                     "hook": "a knock", "sensory": ["rain", "", "smoke", "wet wool", "extra"], "choices": ["run"]},
            {"feelings": [{"npc": "npc:nella", "feeling": "", "tell": 5}], "sensory": "rain", "choices": ["a", "b", "c"]},
            None],
        "cast": [["npc:bo", "Bo"], ["npc:nella", "Nella"]],
        "tone": ["| field | value |\n|---|---|\n| tone | grim, low-magic |\n| genre | heroic fantasy |",
                 "genre: Cozy slice of life", "tone: whatever\ngenre: space opera", ""],
        "style": [["| tone | grim |", {"grim": "placeholder: x", "default": "placeholder: y"}],
                  ["| tone | grim |", {"grim": "Rain on iron.\n\nA second passage.", "default": "D"}],
                  ["| tone | grim |", {"grim": "placeholder", "default": "Default passage " + "z" * 30}],
                  ["genre: horror", {"horror": "  " + "h" * 40 + "  "}]],
        "style_cap": 20,
        "check": ["She let out a breath. “Fine,” she said.\n— Go.\nIt was a testament to A Sense Of dread.",
                  "\"Fine,\" she said. The rain kept on."],
    }


def _results(c: dict) -> dict:
    st = [style(camp, files, c["style_cap"]) for camp, files in c["style"]]
    ins = c["inputs"]
    return {
        "voice": [voice_card(*a) for a in c["voice"]],
        "voiced": [voiced({"id": a[3], "card": a[0], "rels": a[1], "agenda": a[2]}) for a in c["voice"]],
        "schema": [schema(s) for s in c["schema"]],
        "cast_lines": [cast_lines(ins, True), cast_lines(ins, False), cast_lines([], True)],
        "director": [director_text(ins), director_text(ins, False), director_text([])],
        "scene": [scene_text(ins), scene_text(ins, False), scene_text([])],
        "fill": [list(fill(v, [tuple(x) for x in c["cast"]])) for v in c["fill"]],
        "tone": [tone(t) for t in c["tone"]],
        "style": st,
        "style_shipped": style("| tone | grim |"),
        "check": [check(s) for s in c["check"]],
    }


def run(regen: bool = False) -> None:
    c = _cases()
    got = json.loads(json.dumps(_results(c), ensure_ascii=False))
    if regen:
        VECTORS.write_text(json.dumps({"_doc": "expressive.py / expressive.rs parity (python -m rpgtui.ui.expressive --regen)",
                                       "cases": c, "want": got}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    v = json.loads(VECTORS.read_text(encoding="utf-8"))
    assert v["cases"] == json.loads(json.dumps(c, ensure_ascii=False)), "cases changed: run --regen"
    for k in v["want"]:
        assert got[k] == v["want"][k], (k, got[k], v["want"][k])
    # behaviour the vectors pin
    w = got
    assert w["voice"][0].startswith("VOICE: speaks: Runs ahead") and "mood: anxious" in w["voice"][0] \
        and w["voice"][0].endswith("toward the hero: trust 0.6, respect 0.02, affection 0.9"), w["voice"][0]
    assert w["voice"][3].startswith("VOICE: type: ESTP (loud, bold") and w["voice"][2] == "", w["voice"][3]
    assert "tics: cracks his knuckles" in w["voice"][1] and len(w["voice"][1]) <= V["cap"] + 1 and w["voice"][2] == ""
    assert w["schema"][0]["required"] == ["mode", "feelings", "hook", "sensory", "choices", "story", "changes"]
    assert list(w["schema"][1]["properties"])[-4:] == D["plan_order"]
    f0, n0 = w["fill"][0]
    assert f0["feelings"][0]["subtext"] == "wants coin" and f0["feelings"][1]["feeling"] == D["defaults"]["feeling"]
    assert f0["sensory"] == ["rain", "smoke", "wet wool"] and f0["choices"] == ["run", D["defaults"]["choices"][1]]
    assert w["fill"][2][0]["hook"] == "" and len(w["fill"][2][1]) == 5
    assert w["tone"] == ["grim", "light", "default", "default"] and w["style"][0] == "" and w["style_shipped"] == ""
    assert w["style"][2].endswith("Default passage zzzz…") and w["check"][1] == {"cliches": [], "dialogue": 0}
    assert w["check"][0]["dialogue"] == 3 and w["check"][0]["cliches"] == ["a testament to", "let out a breath", "a sense of"]
    assert fill({"feelings": [{"npc": "nella-saye", "feeling": "anxious"}]}, [("npc:nella-saye", "Nella")])[0]         ["feelings"][0]["feeling"] == "anxious", "live finding: the id without its npc: prefix matches"
    # the single call's schema = lowend's + the plan fields before `story`
    from ..ai import lowend
    req = schema(lowend.SCHEMA)["required"]
    assert req.index("choices") + 1 == req.index("story")
    print(f"expressive: {sum(len(x) if isinstance(x, list) else 1 for x in v['want'].values())} vectors ok")


if __name__ == "__main__":
    run("--regen" in sys.argv)
