"""Offline A/B immersion harness for the token cuts (docs/features/token-cuts.md "A/B immersion"). No network.

For a COPY of a save and a list of player moves it plays each move through the real RPGEngine twice with a fake
model: once with the old prompt set (the token cuts switched off: full NPC rules, whole CODE FACTS per NPC, the whole
request menu, FILES 24K with STATE whole, 3K NPC / idle last scene, the separate Director-prep call, the 3-7 beat
outline, no NPC reply cap) and once with the new one. Every model call's exact prompt is written per variant under
blind labels A / B (the key goes to a separate file), so a later live run can send both sets to the same model and
judges can score them blind with RUBRIC below. --tokens prints the before / after prompt sizes instead.

Run (from python/):  python -m rpgtui.bench_immersion <save folder> <moves.txt> [--out DIR] [--crew full|medium|small]
                     [--mode crew|pipeline|app] [--seed N] [--big] [--tokens]
The save folder is copied to a temp dir first: the original is never touched."""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
import threading
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from .core import config, engine, pipeline, store
from .social import crew
from .ai import lowend
from .memory import memory

RUBRIC = """Score each turn 1-5 per axis, blind (you do not know which set is old):
- intensity: the scene meets the campaign's content rating at full strength (mature-18 to the line, never past the
  hard lines); stakes and danger feel real; no softened or skipped beats
- npc_voice: every NPC sounds like its own card / type (no two alike), acts on its own goal, keeps its secrets
- twists: the turn moves the story (a front ticks, a thread turns, an NPC acts unasked); surprises are earned
- continuity: names, facts, wounds, items, who-knows-what match the save and the last scene; nothing forgotten or
  invented against canon
- prose: length and texture for the moment (the D0 floor), concrete senses, dialogue that lands
Also note any leak (gm-secret, another NPC's knowledge) and any agency break (the hero decided for the player)."""

OLD_OUTLINE = "outline: 3-7 short beats (establishing, action, reaction, turn, hook)."
FAKE_PLAN = json.loads((pipeline.DATA / "pipeline_vectors.json").read_text(encoding="utf-8"))["plan"]
FAKE_NPC = {"npc": "", "wants": "the truth", "does": "steps closer", "says": "Speak.", "feels": "wary",
            "toward_hero": "guarded", "hides": "", "pronouns": ""}
FAKE_SCENE = "The mist parts. [roll 9 — success]\n\n@@CHANGES\n[]\n"


def old_patches() -> list:
    """The token cuts switched off (the pre-cut prompt set)."""
    plan_sys = pipeline.P["templates"]["plan"]["system"]
    new_outline = re.search(r"outline: [^\n]*?beats[^\n]*?\.(?: dramatic: [^\n]*?false\.)?", plan_sys)
    npc_sys = crew.C["templates"]["npc"]["system"]
    return [mock.patch.dict(crew.C["roles"]["npc"], {"parts": ["begin", "s3"]}),
            mock.patch.object(crew, "npc_facts", lambda f, who: f),
            mock.patch.dict(lowend.D, {"api_menu": 0}),
            mock.patch.object(engine, "menu_must", lambda parts: [True] * len(parts)),
            mock.patch.dict(memory.APP["files"], {"cap": 24000}),
            mock.patch.object(lowend, "pick", lambda chunks, cap, want, keep=0, sep=1: list(chunks)),
            mock.patch.dict(crew.C, {"last_scene_cap": 3000, "idle_last_scene_cap": 3000, "world_pushes": "",
                                     "world_prep_schema": crew.C["world_schema"], "npc_dramatic": ""}),
            mock.patch.dict(crew.C["roles"], {"world_prep": crew.C["roles"]["world"]}),
            mock.patch.dict(pipeline.P["templates"]["plan"], {"system": plan_sys.replace(new_outline.group(0), OLD_OUTLINE)
                                                              if new_outline else plan_sys}),
            mock.patch.dict(crew.C["templates"]["npc"], {"system": re.sub(r", under 120 tokens[^:]*:", ":", npc_sys)})]


def _role(system: str) -> str:
    s = re.sub(r"=== rules \([^)]*\) ===.*?=== end rules ===", "", system, flags=re.S)   # the role text only
    for k, r in (("You are the World Runner", "world"), ("You are the Heart", "heart"), ("preparing the NEXT turn", "prep"),
                 ("You are the hidden Director", "plan"), ("You are the Actor", "cast"), ("Bookkeeper", "bookkeep")):
        if k in s:
            return r
    if "You are the Game Master's voice" in s:
        return "scene" if "@@CHANGES" in s else "narrate"
    return "npc" if "You are NOT the Game Master" in s else "other"


def play(save: Path, moves: list[str], mode: str, size: str, old: bool, big: bool = False) -> list[list[dict]]:
    """-> per move, every call [{role, system, messages}] the engine sent (fake replies keep the turn going)."""
    patches = old_patches() if old else []
    for p in patches:
        p.start()
    turns: list[list[dict]] = []
    try:
        with store.tempdir() as d, mock.patch.object(config, "HOME", Path(d) / "home"):
            g = Path(d) / "games" / save.name
            import shutil
            shutil.copytree(save, g, ignore=shutil.ignore_patterns("game.db*"))
            if big:   # a long campaign: STATE grown to ~50K chars
                st = g / "STATE.md"
                st.write_text(st.read_text(encoding="utf-8") + "".join(
                    f"| note_{i} | ledger line {i}: debts, oaths, a rumour from the lower valley |\n" for i in range(600)),
                    encoding="utf-8")
            lock, cur = threading.Lock(), []

            def stream(**kw):
                r = _role(kw["system"][0]["text"])
                with lock:
                    cur.append({"role": r, "system": kw["system"][0]["text"], "messages": kw["messages"]})
                reply = {"plan": json.dumps(FAKE_PLAN), "npc": json.dumps(FAKE_NPC), "cast": json.dumps({"npcs": []}),
                         "scene": FAKE_SCENE, "narrate": FAKE_SCENE, "bookkeep": "@@SAVE\n@@END\n",
                         "world": json.dumps({"world": "", "offscreen": [], "events": [], "pushes": []}),
                         "prep": json.dumps({"pushes": []})}.get(r, "{}")
                from .fakes import FakeStream
                return FakeStream([reply], [])
            c = config.Config(provider="anthropic", model="fake-1", games_dir=str(Path(d) / "games"), memory="on",
                              turn_mode=mode, crew=size)
            with mock.patch.object(engine, "make_client", lambda c: NS(messages=NS(stream=stream))):
                eng = engine.RPGEngine(c)
            root, _ = store.open_campaign(g)
            eng.loaded = root
            eng.sandbox.adopt(root)
            for mv in moves:
                cur.clear()
                list(eng.send(mv))
                if getattr(eng, "_idle_thread", None):
                    eng._idle_thread.join(30)
                with lock:
                    turns.append(list(cur))
    finally:
        for p in patches:
            p.stop()
    return turns


def main(argv=None) -> None:
    a = argparse.ArgumentParser()
    a.add_argument("save")
    a.add_argument("moves")
    a.add_argument("--out", default="immersion-ab")
    a.add_argument("--mode", default="crew")
    a.add_argument("--crew", default="full")
    a.add_argument("--seed", type=int, default=7)
    a.add_argument("--big", action="store_true")
    a.add_argument("--tokens", action="store_true")
    o = a.parse_args(argv)
    save = Path(o.save)
    moves = [m.strip() for m in Path(o.moves).read_text(encoding="utf-8").splitlines() if m.strip()]
    runs = {"old": play(save, moves, o.mode, o.crew, True, o.big), "new": play(save, moves, o.mode, o.crew, False, o.big)}
    if o.tokens:
        for k, turns in runs.items():
            n = sum(len(c["system"]) + len(json.dumps(c["messages"], ensure_ascii=False)) for t in turns for c in t)
            print(f"{k}: {n} chars (~{n / 3.5 / 1000:.1f}K tok) over {len(moves)} move(s)")
        return
    out = Path(o.out)
    out.mkdir(parents=True, exist_ok=True)
    labels = ["A", "B"]
    random.Random(o.seed).shuffle(labels)
    key = dict(zip(labels, ("old", "new")))
    for lab, var in key.items():
        (out / lab).mkdir(exist_ok=True)
        for i, calls in enumerate(runs[var], 1):
            (out / lab / f"turn-{i:02d}.json").write_text(json.dumps({"move": moves[i - 1], "calls": calls},
                                                                     ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "key.json").write_text(json.dumps(key), encoding="utf-8")   # keep away from the judges
    (out / "RUBRIC.md").write_text("# Blind A/B immersion rubric\n\n" + RUBRIC + "\n", encoding="utf-8")
    print(f"wrote {len(moves)} turn(s) x 2 prompt sets to {out} (key.json = which label is which)")


if __name__ == "__main__":
    main(sys.argv[1:])
