"""Low-end mode, phase B (docs/features/low-end-phase-AB.md): the pure pieces. Twin: rust/src/ai/lowend.rs; presets,
budgets, prompts and the single-call schema: data/lowend.json (+ prompts/lowend/). Vectors: data/lowend_vectors.json.

profile(cfg)            the `local_profile` preset (+ its budget) or None = today's behaviour everywhere
pick(chunks, cap, ...)  budget trim: chunks kept in order, the most relevant first while they fit
prefix(...)             the SHARED PREFIX every role's call starts with (rules + campaign + dial; stable turn to turn)
shape(msgs, prefix)     legacy [system, user, ...] -> [prefix, role instructions + user, ...]
SceneTap                streams the `story` string out of a structured reply as it arrives
parse_single(text, ids) the single call's reply -> plan / intents / changes / story (JSON closed by code, defaults)
call_record(role, done) Ollama's final-chunk timings -> one metrics entry (phase A)

Self-check: `python -m rpgtui.ai.lowend` (`--regen` rewrites the vectors from this implementation).
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from ..core import pipeline
from . import prompts
from ..art.looks import toks

DATA = Path(__file__).parent.parent / "data"
D = prompts.resolve_tree(json.loads((DATA / "lowend.json").read_text(encoding="utf-8")))
SCHEMA = D["single_schema"]
STORY = "story"
END_RULES = "\n\n=== end rules ==="


def profile(cfg) -> dict | None:
    """The preset named by cfg.local_profile (case/space-insensitive) with its budget dict under "b"; None when
    blank or unknown (today's behaviour)."""
    name = str(getattr(cfg, "local_profile", "") or "").strip().lower()
    p = D["profiles"].get(name)
    if not p:
        return None
    return dict(p, name=name, b=D["budgets"][p["budget"]])


def threads(lp: dict, logical: int | None = None) -> int | None:
    """num_thread for a CPU preset: 'physical' = logical / 2 when there are 4+ (SMT assumed), else logical.
    ponytail: the SMT guess; phase C's hardware probe (physical core count) replaces it."""
    if lp.get("num_thread") != "physical":
        return None
    n = logical or os.cpu_count() or 1
    return max(1, n // 2) if n >= 4 else n


def sampling(lp: dict, kind: str) -> dict:
    """Ollama sampling options for a call kind (json | single | prose): the profile's own, else lowend.json's."""
    return dict((lp.get("sampling") or D["sampling"]).get(kind) or {})


def words(*texts: str) -> set[str]:
    """Relevance words: the index's word reader (looks.toks) over the texts, 4+ letters."""
    return {w for w in toks(" ".join(texts)) if len(w) >= 4}


def pick(chunks: list[str], cap: int, want: set[str], keep: int = 0, sep: int = 1) -> list[str]:
    """Budget trim (cap in chars; 0 = no budget): everything when it fits; else the first `keep` chunks, then the
    others by relevance (distinct `want` words in the chunk, most first; ties by position) while they still fit, each
    joined by `sep` chars. Kept chunks stay in their original order."""
    n = len(chunks)
    size = lambda idx: sum(len(chunks[i]) for i in idx) + sep * max(0, len(idx) - 1)  # noqa: E731
    if cap <= 0 or size(range(n)) <= cap:
        return list(chunks)
    score = [len(want & set(toks(c))) if want else 0 for c in chunks]
    chosen = list(range(min(keep, n)))
    total = size(chosen)
    for i in sorted(range(min(keep, n), n), key=lambda i: (-score[i], i)):
        add = len(chunks[i]) + (sep if chosen else 0)
        if total + add <= cap:
            chosen.append(i)
            total += add
    return [chunks[i] for i in sorted(chosen)]


def pick_lines(text: str, cap: int, want: set[str], keep: int = 0) -> str:
    return "\n".join(pick(text.split("\n"), cap, want, keep)) if text else text


def prefix(sections: list[str], campaign: str, dial: str, b: dict) -> str:
    """The shared prefix: rule sections (already in prefix_parts order) whole while they fit b.rules, the CAMPAIGN.md
    lines that fit b.campaign (in order), the consequence dial. Nothing per-turn: it must not change between turns."""
    rules = "\n\n".join(pick([s for s in sections if s], b["rules"], set(), 0, 2))
    camp = "\n".join(pick(campaign.replace("\r\n", "\n").strip().split("\n"), b["campaign"], set())) \
        if campaign.strip() else ""
    return pipeline.fill(D["prefix"], {"rules": rules, "campaign": camp or D["no_campaign"],
                                       "dial": ("\n\n" + dial) if dial else ""})


def strip_rules(text: str) -> str:
    """Drop every EMPTY '=== rules (...) ===' / '=== end rules ===' block (under a profile the rules live in the
    prefix; a block still holding role extras stays)."""
    while True:
        e = text.find(END_RULES)
        if e < 0:
            return text
        s = text.rfind("=== rules", 0, e)
        if s < 0 or "\n" in text[s:e]:
            return text
        text = text[:s].rstrip() + text[e + len(END_RULES):]


def shape(msgs: list[dict], pre: str) -> list[dict]:
    """[system, user, ...rest] -> [system = the shared prefix, user = the role's own instructions + its user text,
    ...rest]: every role's call starts with the same bytes (Ollama reuses the cached prefix)."""
    if not msgs or msgs[0].get("role") != "system":
        return msgs
    role = strip_rules(msgs[0]["content"]).strip()
    user = msgs[1]["content"] if len(msgs) > 1 else ""
    return [{"role": "system", "content": pre},
            {"role": "user", "content": f"{role}\n\n{user}" if user else role}] + msgs[2:]


# ---------------------------------------------------------------- the single call
class SceneTap:
    """Streamed structured reply in -> the decoded text of its top-level `story` string as it arrives (JSON escapes
    decoded, split escapes held until complete). Anything before / after the story is never shown."""

    def __init__(self, key: str = STORY):
        self.key, self.mode = key, "scan"   # scan -> value (inside the story string) -> done
        self.depth, self.in_str, self.esc = 0, False, False
        self.cur: list[str] | None = None   # the depth-1 string being read (a key candidate)
        self.last: str | None = None        # the depth-1 string just closed
        self.pending = False                # saw "story" then ':' at depth 1: the next string is the story
        self.u: str | None = None           # a \\u escape's hex digits so far
        self.hi: int | None = None          # a high surrogate waiting for its pair
        self.found = False

    def _cp(self, cp: int, out: list[str]) -> None:
        if 0xD800 <= cp < 0xDC00:
            if self.hi is not None:
                out.append("�")
            self.hi = cp
            return
        if 0xDC00 <= cp < 0xE000:
            out.append(chr(0x10000 + ((self.hi - 0xD800) << 10) + (cp - 0xDC00)) if self.hi is not None else "�")
            self.hi = None
            return
        if self.hi is not None:
            out.append("�")
            self.hi = None
        out.append(chr(cp))

    def feed(self, text: str) -> str:
        out: list[str] = []
        for ch in text:
            if self.mode == "done":
                break
            if self.mode == "value":
                if self.u is not None:
                    self.u += ch
                    if len(self.u) == 4:
                        h, self.u = self.u, None
                        try:
                            self._cp(int(h, 16), out)
                        except ValueError:
                            self._cp(0xFFFD, out)
                    continue
                if self.esc:
                    self.esc = False
                    if ch == "u":
                        self.u = ""
                        continue
                    self._cp(ord({"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f"}.get(ch, ch)), out)
                    continue
                if ch == "\\":
                    self.esc = True
                elif ch == '"':
                    if self.hi is not None:
                        out.append("�")
                        self.hi = None
                    self.mode = "done"
                else:
                    self._cp(ord(ch), out)
                continue
            if self.in_str:
                if self.esc:
                    self.esc = False
                elif ch == "\\":
                    self.esc = True
                elif ch == '"':
                    self.in_str = False
                    self.last = "".join(self.cur) if self.cur is not None else None
                    self.cur = None
                    continue
                if self.cur is not None:
                    self.cur.append(ch)
                continue
            if ch == '"':
                if self.pending:
                    self.mode, self.found, self.pending = "value", True, False
                    continue
                self.in_str, self.cur, self.last = True, ([] if self.depth == 1 else None), None
            elif ch in "{[":
                self.depth += 1
                self.pending, self.last = False, None
            elif ch in "}]":
                self.depth -= 1
                self.pending, self.last = False, None
            elif ch == ":":
                self.pending = self.depth == 1 and self.last == self.key
                self.last = None
            elif not ch.isspace():
                self.pending, self.last = False, None
        return "".join(out)


def close_json(s: str) -> str:
    """A cut-off JSON text closed: a dangling escape dropped, an open string closed, a trailing ',' removed, a trailing
    ':' given null, every open {/[ closed in order."""
    stack: list[str] = []
    in_str = esc = False
    for c in s:
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
        elif c == '"':
            in_str = True
        elif c in "{[":
            stack.append("}" if c == "{" else "]")
        elif c in "}]" and stack:
            stack.pop()
    out = s[:-1] if esc else s
    if in_str:
        out += '"'
    out = out.rstrip()
    if out.endswith(","):
        out = out[:-1].rstrip()
    if out.endswith(":"):
        out += "null"
    return out + "".join(reversed(stack))


def _loads_obj(s: str):
    try:
        v, _ = json.JSONDecoder().raw_decode(s)
    except ValueError:
        return None
    return v if isinstance(v, dict) else None


def first_object(text: str) -> tuple[dict | None, int, str]:
    """(the reply's JSON object, where it starts, how it was read: "" whole | "closed" | "cut"); a <think> block is
    skipped. A reply cut short is closed; one that still fails is cut back at its last ',' and closed (up to 64
    times). (None, -1, "") when no '{' gives an object."""
    k = text.rfind("</think>")
    base = k + len("</think>") if k >= 0 else 0
    i = text.find("{", base)
    while i >= 0:
        s = text[i:]
        v = _loads_obj(s)
        if v is not None:
            return v, i, ""
        v = _loads_obj(close_json(s))
        if v is not None:
            return v, i, "closed"
        cut = s
        for _ in range(64):
            j = cut.rfind(",")
            if j <= 0:
                break
            cut = cut[:j]
            v = _loads_obj(close_json(cut))
            if v is not None:
                return v, i, "cut"
        i = text.find("{", i + 1)
    return None, -1, ""


def _coerce_into(full: dict, part: dict, notes: list) -> dict:
    """The single call's fields coerced by the single schema (notes kept), then the full plan schema's other fields
    filled with their defaults (silently: the single call never asks for them)."""
    s = {"type": "object", "required": [k for k in SCHEMA["required"] if k in pipeline.SCHEMA["properties"]],
         "properties": {k: SCHEMA["properties"][k] for k in SCHEMA["required"] if k in pipeline.SCHEMA["properties"]}}
    plan = pipeline.coerce({k: part[k] for k in s["required"] if k in part}, s, "plan", notes)
    return pipeline.coerce(plan, full, "plan", [])


def _s(v) -> str:
    return " ".join(str(v if v is not None else "").split()) if not isinstance(v, (dict, list)) else ""


def parse_single(text: str, ids: list[str]) -> dict:
    """The single call's reply -> {plan (full plan schema), intents (crew intent dicts, cast ids only, cast order),
    changes (the change requests), story, notes (what code repaired), json ("" | "closed" | "cut" | "none")}.
    No JSON at all: the whole reply is the story and the plan is all defaults."""
    notes: list[str] = []
    v, at, how = first_object(text)
    if v is None:
        notes.append("story: no JSON (the whole reply is the story)")
        v, how = {}, "none"
    elif how:
        notes.append(f"json: {how}")
    plan = _coerce_into(pipeline.SCHEMA, v, notes)
    story = v.get(STORY)
    if not isinstance(story, str) or not story.strip():
        story = text[:at].strip() if at > 0 else ("" if v else text.strip())
        if v:
            notes.append("plan.story: default")
    got: dict[str, dict] = {}
    for x in v.get("npcs") if isinstance(v.get("npcs"), list) else []:
        if not isinstance(x, dict):
            continue
        it = {k: _s(x.get(k, "")) for k in ("npc", "wants", "does", "says", "feels")}
        it["npc"] = it["npc"].lower()
        if it["npc"] in ids and it["npc"] not in got and (it["does"] or it["wants"] or it["says"]):
            got[it["npc"]] = dict(it, toward_hero="", hides="", pronouns="")
    ch = v.get("changes")
    changes = [c for c in ch if isinstance(c, dict)] if isinstance(ch, list) else []
    if ch is not None and not isinstance(ch, list):
        notes.append("plan.changes: replaced")
    return {"plan": plan, "intents": [got[i] for i in ids if i in got], "changes": changes, "story": story,
            "notes": notes, "json": how}


def dice_offer(seed: int, cursor: int, n: int | None = None) -> str:
    """The next n 2d6 pairs of the campaign's dice stream (the same draws pipeline.roll_checks will make)."""
    rng = pipeline.Mulberry32(seed, cursor)
    return " ".join(f"[{rng.d6()}+{rng.d6()}]" for _ in range(n or D["dice_pairs"]))


def cast_text(inputs: list[dict], b: dict) -> str:
    """The single call's CAST: each NPC's id, name and its own card capped at b.card, at most b.cast NPCs."""
    out = [f"--- {i['name']} ({i['id']}) ---\n{_cap(i.get('card', ''), b['card'])}" for i in inputs[:b["cast"]]]
    return "\n\n".join(out) or D["no_cast"]


def _cap(text: str, n: int) -> str:
    t = (text or "").strip()
    return t if len(t) <= n else t[:n].rstrip() + "…"


def single_messages(rules: str, player: str, last_scene: str, cast: str, dice: str, memory: str, tables: str,
                    ops: str, length: str = "") -> list[dict]:
    """The single call in legacy shape [system = the role's instructions, user = its data]; the engine shapes it
    behind the shared prefix like every other role."""
    kinds = ", ".join(SCHEMA["properties"]["action_kind"]["enum"])
    v = {"rules": rules, "kinds": kinds, "formatting": pipeline.P["formatting"], "ops": ops, "tables": tables,
         "player": player, "last_scene": last_scene, "cast": cast, "dice": dice, "memory": memory}
    t = D["single"]
    system = pipeline.fill(t["system"], v)
    return [{"role": "system", "content": system + ("\n\n" + length if length else "")},
            {"role": "user", "content": pipeline.fill(t["user"], v)}]


def call_record(role: str, done: dict) -> dict:
    """Ollama's final chunk -> one metrics entry: load_ms, prompt_n / prompt_ms (prompt eval: what was NOT cached),
    eval_n / eval_ms, and pp / tg = tokens per second (0 when a duration is 0)."""
    ms = lambda k: (int(done.get(k) or 0) + 500_000) // 1_000_000  # noqa: E731 - nanoseconds -> ms, half up
    pn, en = int(done.get("prompt_eval_count") or 0), int(done.get("eval_count") or 0)
    pd, ed = done.get("prompt_eval_duration") or 0, done.get("eval_duration") or 0
    th, out = int(done.get("_think") or 0), int(done.get("_out") or 0)
    return {"role": role, "load_ms": ms("load_duration"), "prompt_n": pn, "prompt_ms": ms("prompt_eval_duration"),
            "eval_n": en, "eval_ms": ms("eval_duration"),
            "pp": round(pn / (pd / 1e9), 1) if pd else 0, "tg": round(en / (ed / 1e9), 1) if ed else 0,
            "think_chars": th, "think_n": (en * th + (th + out) // 2) // (th + out) if th else 0}


# ---------------------------------------------------------------- vectors
VECTORS = DATA / "lowend_vectors.json"
_SECTIONS = ["INTRO rules.", "HARD RULES " + "x" * 60, "phases " + "y" * 30, "authority.", "S0 knowledge classes.",
             "S4 the check: 2d6 + capability."]
_CAMPAIGN = "# CAMPAIGN — Vale\n\n| field | value |\n|---|---|\n| genre | " + "long " * 30 + "|\n| tone | grim |\n| rng_seed | 7 |"


def _cases() -> dict:
    """Fixed inputs (the vectors' left side); regen computes the right side from this implementation."""
    return {
        "pick": [
            [["a" * 5, "b" * 5, "c" * 5], 0, [], 0, 1],
            [["a" * 5, "b" * 5, "c" * 5], 11, [], 0, 1],
            [["- time: dusk", "- hunger: peckish", "- the cellar key is under the stair", "- guild debt: 40"], 50,
             ["cellar", "stair"], 1, 1],
            [["ops menu", "loot rules: chests and coffers", "party rules: companions", "mounts and pets"], 40,
             ["party", "companions"], 1, 1],
            [["Velóra speaks", "nothing here", "VELORA again"], 20, ["velora"], 0, 1],
        ],
        "prefix": [[_SECTIONS, _CAMPAIGN, "", "compact_small"], [_SECTIONS, "", "DIAL: hard", "compact_small"]],
        "budgets": {"compact_small": {"rules": 120, "campaign": 60}},
        "strip": ["You are X.\n\n=== rules (actors) ===\n\n=== end rules ===",
                  "A\n=== rules (director) ===\nkeep me\n=== end rules ===\nB",
                  "A\n\n=== rules (x) ===\n\n=== end rules ===\n\nB {formatting}"],
        "shape": [[[{"role": "system", "content": "You are the Director.\n\n=== rules (director) ===\n\n=== end rules ==="},
                    {"role": "user", "content": "PLAYER MOVE:\nI wait."},
                    {"role": "assistant", "content": "{}"}, {"role": "user", "content": "fix it"}], "PREFIX"]],
        "tap": [["{\"mode\":\"PLAY\",\"npcs\":[{\"npc\":\"x\",\"says\":\"story: \\\"no\\\"\"}],\"story\":\"Rain ",
                 "falls.\\nThe ", "door \\u00e9", "\\ud83d", "\\ude00 opens\\", "\"!\",\"changes\":[]}"],
                ["{\"story\"", " : ", "\"a\\", "tb\"}"],
                ["{\"x\":{\"story\":\"no\"},\"story\":\"yes\"}"],
                ["Plain prose, no JSON."]],
        "close": ["{\"a\":1,\"b\":\"cut he", "{\"a\":[1,2,", "{\"a\":", "{\"s\":\"x\\", "{\"a\":{\"b\":[{\"c\":1}"],
        "single": [
            "{\"mode\":\"play\",\"intent\":\"ask\",\"beat\":\"Bo knocks\",\"checks\":[{\"actor\":\"@protagonist\","
            "\"action\":\"persuade\",\"capability\":\"3\",\"situational\":1,\"target\":10,\"opposed_by\":\"\","
            "\"opp_capability\":0,\"opp_situational\":0}],\"npcs\":[{\"npc\":\"NPC:Bo\",\"wants\":\"coin\",\"does\":"
            "\"knocks\",\"says\":\"Open up!\",\"feels\":\"angry\"},{\"npc\":\"npc:ghost\",\"does\":\"x\"}],\"minutes\":5,"
            "\"action_kind\":\"talk\",\"story\":\"Bo knocks.\\n[roll 12 — success]\",\"changes\":[{\"op\":\"stat\","
            "\"key\":\"health\",\"delta\":-1},\"junk\"]}",
            "<think>hm</think>{\"mode\":\"PLAY\",\"beat\":\"\",\"checks\":[],\"npcs\":[],\"story\":\"The rain keeps fall",
            "The scene, no JSON at all.",
            "Prose first. {\"mode\":\"PLAY\",\"checks\":[]}",
        ],
        "single_ids": ["npc:bo", "npc:nella"],
        "dice": [[7, 3, 4], [483917265, 0, 2]],
        "messages": [["(situation lines)", "I ask Bo about the debt.", "=== LAST SCENE ===\nRain.\n=== end ===",
                      "--- Bo (npc:bo) ---\n| voice | loud |", "[3+4] [6+1]", "CODE FACTS\n- time: dusk",
                      "KNOWLEDGE.md: | owner | content |", "[{\"op\":\"stat\"}]", ""]],
        "cast": [[[{"id": "npc:bo", "name": "Bo", "card": "| voice | loud |\n" + "z" * 50},
                   {"id": "npc:nella", "name": "Nella", "card": ""}, {"id": "npc:c", "name": "C", "card": "c"}],
                  {"card": 30, "cast": 2}], [[], {"card": 30, "cast": 2}]],
        "call": [{"done": True, "load_duration": 1500000000, "prompt_eval_count": 1200, "prompt_eval_duration": 800000000,
                  "eval_count": 300, "eval_duration": 6000000000, "_think": 1500, "_out": 500},
                 {"done": True, "prompt_eval_count": 5}],
        "threads": [["cpu8", 16], ["cpu8", 2], ["g4", 16]],
        "sampling": [["cpu8", "json"], ["g4", "single"], ["g8", "prose"]],
        "think": [["<think>plan the turn</think>\n\nRain falls."], ["<th", "ink>a</th", "ink>Rain"],
                  ["reasoning without an opening tag</think>Rain ", "falls.</", "p>"], ["Plain ", "text."],
                  ["  <thin"], ["x</thi"], ["<|channel>thought<channel|>The ", "story."],
                  ["Mid <think>aside</think>text."], ["<|chan", "nel>thought plan<chan", "nel|>Go."]],
    }


def _results(c: dict) -> dict:
    return {
        "pick": [pick(ch, cap, set(w), k, sep) for ch, cap, w, k, sep in c["pick"]],
        "prefix": [prefix(s, camp, dial, c["budgets"][b]) for s, camp, dial, b in c["prefix"]],
        "strip": [strip_rules(t) for t in c["strip"]],
        "shape": [shape(m, p) for m, p in c["shape"]],
        "tap": [(lambda t: [t.feed(x) for x in feeds])(SceneTap()) for feeds in c["tap"]],
        "close": [close_json(s) for s in c["close"]],
        "single": [parse_single(t, c["single_ids"]) for t in c["single"]],
        "dice": [dice_offer(s, cur, n) for s, cur, n in c["dice"]],
        "messages": [single_messages(*a) for a in c["messages"]],
        "cast": [cast_text(i, b) for i, b in c["cast"]],
        "call": [call_record("director", d) for d in c["call"]],
        "threads": [threads(D["profiles"][p], n) for p, n in c["threads"]],
        "sampling": [sampling(D["profiles"][p], k) for p, k in c["sampling"]],
        "think": [_think(f) for f in c["think"]],
    }


def _think(feeds: list[str]) -> list:
    """[events per feed..., finish tail, think chars, out chars, strip_think(whole)] (vectors)."""
    from .ollama import ThinkStrip, strip_think
    t = ThinkStrip()
    evs = [[list(e) for e in t.feed(x)] for x in feeds]
    return evs + [t.finish(), t.think, t.out, strip_think("".join(feeds))]


def _tap_all(feeds: list[str]) -> str:
    t = SceneTap()
    return "".join(t.feed(x) for x in feeds)


def check(regen: bool = False) -> None:
    c = _cases()
    got = _results(c)
    if regen:
        VECTORS.write_text(json.dumps({"_doc": "lowend.py / lowend.rs parity (python -m rpgtui.ai.lowend --regen)",
                                       "cases": c, "want": got}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    v = json.loads(VECTORS.read_text(encoding="utf-8"))
    assert v["cases"] == json.loads(json.dumps(c, ensure_ascii=False)), "cases changed: run --regen"
    want = v["want"]
    for k in want:
        assert json.loads(json.dumps(got[k], ensure_ascii=False)) == want[k], (k, got[k], want[k])
    # behaviour the vectors pin
    assert _tap_all(c["tap"][0]) == "Rain falls.\nThe door é😀 opens\"!", _tap_all(c["tap"][0])
    assert _tap_all(c["tap"][2]) == "yes" and _tap_all(c["tap"][3]) == ""
    s0 = got["single"][0]
    assert s0["plan"]["mode"] == "PLAY" and s0["plan"]["checks"][0]["capability"] == 3, s0["plan"]
    assert [i["npc"] for i in s0["intents"]] == ["npc:bo"] and len(s0["changes"]) == 1, s0
    assert set(s0["plan"]) == set(pipeline.SCHEMA["required"]) and not pipeline._validate(s0["plan"], pipeline.SCHEMA, "plan")
    assert got["single"][1]["json"] == "closed" and got["single"][1]["story"] == "The rain keeps fall"
    assert got["single"][2]["story"] == "The scene, no JSON at all." and got["single"][2]["json"] == "none"
    assert got["single"][3]["story"] == "Prose first."
    from ..core import pipeline as pl
    outs = pl.roll_checks({"checks": [dict(pipeline.coerce({}, pipeline.SCHEMA["properties"]["checks"]["items"], "c", []),
                                           opposed_by="")] * 2}, 7, 3)
    assert got["dice"][0].startswith(" ".join(f"[{o['dice'][0]}+{o['dice'][1]}]" for o in outs) + " "), \
        "dice_offer = roll_checks' draws"
    # no profile = today's behaviour
    from ..core.config import Config
    assert profile(Config()) is None and profile(Config(local_profile="nope")) is None
    lp = profile(Config(local_profile=" CPU8 "))
    assert lp and lp["name"] == "cpu8" and lp["single_call"] and lp["b"]["recall"] == 4
    assert json.loads(json.dumps(SCHEMA)) and SCHEMA["properties"]["action_kind"] == \
        pipeline.SCHEMA["properties"]["action_kind"] and SCHEMA["properties"]["mode"] == pipeline.SCHEMA["properties"]["mode"]
    print(f"lowend: {sum(len(x) for x in want.values())} vectors ok")


if __name__ == "__main__":
    check("--regen" in sys.argv)
