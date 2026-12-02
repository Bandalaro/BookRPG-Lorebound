"""Offline recall test (docs/features/recall-upgrades.md): no API, no network.

data/recall_questions.json holds a synthetic 44-turn campaign (`fixture`) and 40 questions in 4 groups (reworded,
unnamed, thematic, exact-name controls), each with its expected turns. Every row of the ladder rebuilds the index of a
temp copy and asks every question through ftsindex.recall; the score is the top-5 hit rate (any expected turn in the
first 5) and MRR@10 (1 / rank of the first expected turn) per group.

Rows 1-4, the /recall path (the question alone), cumulative: today's AND query (approximation: the raw question as one
FTS5 MATCH), + the OR-of-words query, + porter stemming, + LINKS.md (the commit's `link` requests). Rows 5-7, the MEMORY
path BEFORE the scene snippets (memory.facts' query: question + present cast + place): no expansion, + app mode's code
expansion (expand_terms), + the Director's `recall` terms (simulated per question). Back then only `known` facts reached
the prompt, never these turns. Rows 8-9, the MEMORY path NOW: memory.scenes (the turns whose snippets the block quotes,
firewalled, the newest turn skipped as the last scene), app mode (no expansion) and with the Director's terms.

EMBED_LEG is the slot for the future embedding leg: a callable (game_dir, question) -> ranked turns, fused by RRF
with recall's turns when set.  Run: python -m rpgtui.bench_recall [-v]
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

from .memory import ftsindex, memory
from .art import looks

DATA = looks.DATA / "recall_questions.json"
GROUPS = ("reworded", "unnamed", "thematic", "exact")
TOP, MRR_AT = 5, 10
EMBED_LEG = None   # future: callable(game_dir, question) -> [turn, ...]; fused as a third RRF list
ROWS = (   # (label, stemming, links, mode)
    ("today: AND query", False, False, "and"),
    ("+ OR query", False, False, "q"),
    ("+ stemming", True, False, "q"),
    ("+ links", True, True, "q"),
    ("before: MEMORY query", True, True, "memory"),
    ("before: + app expansion", True, True, "app"),
    ("before: + Director", True, True, "director"),
    ("MEMORY scenes (app)", True, True, "scenes"),
    ("MEMORY scenes + Director", True, True, "scenes+director"),
)


def _seed(root: Path, files: dict, links: bool) -> None:
    for rel, body in files.items():
        if rel == "LINKS.md" and not links:
            continue
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body, encoding="utf-8", newline="\n")


def _ask(game: Path, q: dict, mode: str, state: dict) -> list[int]:
    if mode == "and":   # today's recall: the question itself was the MATCH (implicit AND of every word)
        orig = ftsindex.or_query
        ftsindex.or_query = lambda _t: q["q"]
        try:
            rc = ftsindex.recall(game, q["q"])
        finally:
            ftsindex.or_query = orig
    elif mode == "q":
        rc = ftsindex.recall(game, q["q"])
    elif mode.startswith("scenes"):   # the real MEMORY path: memory.scenes, the last scene skipped as in a turn
        sc = memory.scenes(game, q["q"], q["director"] if mode.endswith("director") else None, MRR_AT,
                           memory.skip_turns(game))
        return [s["turn"] for s in sc]
    else:   # the MEMORY path: memory.facts' query; app = code expansion, director = the plan's terms when it has some
        ex = [] if mode == "memory" else (q["director"] if mode == "director" and q["director"] else
                                          ftsindex.expand_terms(game, state["present"]))
        rc = ftsindex.recall(game, memory.build_query(q["q"], state["present"], state["position"]), expand=ex)
    assert not any(k["class"] == "gm-secret" for k in rc["known"]), "gm-secret leaked into recall"
    turns = [t["turn"] for t in rc["turns"]]
    if EMBED_LEG is not None:
        turns = ftsindex._rrf([turns, list(EMBED_LEG(game, q["q"]))])
    return turns


def run(verbose: bool = False) -> list[dict]:
    v = json.loads(DATA.read_text(encoding="utf-8"))
    state = {"present": ["Mara Quell"], "position": "location=loc:harbor"}
    out = []
    tok0 = ftsindex.TOKENIZE
    try:
        for label, stem, links, mode in ROWS:
            ftsindex.TOKENIZE = tok0 if stem else "unicode61"
            with tempfile.TemporaryDirectory() as tmp:
                game = Path(tmp) / "fixture"
                _seed(game, v["fixture"], links)
                ftsindex.rebuild(game)
                per = {g: [0, 0.0, 0] for g in GROUPS}   # hits, rr sum, n
                misses = []
                for q in v["questions"]:
                    turns = _ask(game, q, mode, state)
                    want = set(q["expect"])
                    rank = next((i + 1 for i, t in enumerate(turns[:MRR_AT]) if t in want), None)
                    s = per[q["group"]]
                    s[0] += rank is not None and rank <= TOP
                    s[1] += 1.0 / rank if rank else 0.0
                    s[2] += 1
                    if not (rank and rank <= TOP):
                        misses.append(f"    [{q['group']}] {q['q']!r} want {q['expect']} got {turns[:TOP]}")
                row = {"label": label, "groups": {g: (h / n, rr / n) for g, (h, rr, n) in per.items()}}
                h = sum(x[0] for x in per.values())
                n = sum(x[2] for x in per.values())
                row["all"] = (h / n, sum(x[1] for x in per.values()) / n)
                row["misses"] = misses
                out.append(row)
    finally:
        ftsindex.TOKENIZE = tok0
    print(f"recall test: {len(v['questions'])} questions, hit@{TOP} / MRR@{MRR_AT}")
    print(f"  {'':24}" + "".join(f"{g:>16}" for g in (*GROUPS, "all")))
    for r in out:
        cells = [r["groups"][g] for g in GROUPS] + [r["all"]]
        print(f"  {r['label']:24}" + "".join(f"{h:>8.0%} {m:>6.2f} " for h, m in cells))
    if verbose:
        for r in (out[3], out[8]):
            print(f"\nmisses ({r['label']}):")
            print("\n".join(r["misses"]))
    return out


if __name__ == "__main__":
    rows = run("-v" in sys.argv)
    assert rows[3]["all"][0] > rows[0]["all"][0], "the upgrades must not lose recall"
    assert rows[6]["all"][1] >= rows[4]["all"][1], "the Director's terms must not lose recall"
    assert rows[7]["all"][0] > rows[4]["all"][0], "MEMORY scenes must beat the old MEMORY query"
    assert rows[8]["all"][1] >= rows[7]["all"][1], "the Director's terms must not lose MEMORY recall"
    assert rows[3]["groups"]["unnamed"][0] > rows[2]["groups"]["unnamed"][0], "links must help the unnamed group"
