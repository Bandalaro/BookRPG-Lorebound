"""Context compaction (spec: docs/features/compaction-and-memory.md, problem 1 + v2-A).

After each player turn the engine shrinks OLD history in place, scene-aware (v2): turns of the LIVE scene stay
verbatim (tool traffic stubbed at age >= KEEP_FULL only once the live scene is longer than LIVE_MAX turns), the most
recent finished scene gets tool traffic stubbed, every older scene also gets its prose capped at PROSE_CAP. Turns of
age >= KEEP_FULL lose their leading MEMORY block (except the first turn's brief, verbatim forever). Messages are never
removed or reordered, so every tool_use keeps its tool_result. Twin: rust compaction.rs; contract:
data/compaction_vectors.json.

`python -m rpgtui.memory.compaction` asserts the vectors + a native round-trip per provider; `--write` regenerates them.
"""
from __future__ import annotations
import json
import re
import sys
import time
from pathlib import Path

from .memory import FOOT as MEM_FOOT, HEAD as MEM_HEAD, REMIND
from ..core.store import P

KEEP_FULL = 2
HARD_PROSE = 2   # hard mode: turns whose prose stays verbatim (the newest ones)
LIVE_MAX = 10
PROSE_CAP = 400
STUB_MIN = 120
TRIMMED = " …[earlier scene trimmed]"
_STUBBED = re.compile(r"\[\d+ chars\]")   # already-stubbed content stays (keeps compact idempotent)
_HEADING = re.compile(r"^## ", re.M)       # a "## " scene title line starts a new scene
VECTORS = Path(__file__).parent.parent / "data" / "compaction_vectors.json"


def stub_result(tool_name: str, args: dict, result: str) -> str:
    if len(result) <= STUB_MIN or result.startswith("ERROR"):
        return result
    if tool_name == "rules":
        p = args.get("part", "")
        return f'[rules {p} — fetched earlier; call rules("{p}") again if needed]'
    if tool_name == "topic":
        return f"[topic {args.get('id', '')} — fetched earlier; call topic again if needed]"
    if tool_name == "read_file":
        return f"[{args.get('path', '')} — read earlier; read_file again if you need it now]"
    if tool_name == "list_dir":
        return f"[listing of {args.get('path', '.')} — earlier]"
    return result


def _stub(content):
    if not isinstance(content, str) or _STUBBED.fullmatch(content):
        return content
    return f"[{len(content)} chars]"


def stub_input(tool_name: str, args: dict) -> dict:
    if tool_name in ("write_file", "append_file") and "content" in args:
        return {**args, "content": _stub(args["content"])}
    if tool_name == "save" and isinstance(args.get("files"), list):
        return {**args, "files": [{**f, "content": _stub(f["content"])} if isinstance(f, dict) and "content" in f
                                  else f for f in args["files"]]}
    return args


def stub_block(text: str) -> str:
    """App-driven turns: an @@SAVE .. @@END block (markers at line start, as engine.parse_block reads them; an
    unclosed block runs to the end) -> "[saved: <paths>]". Text outside the block stays."""
    if "@@SAVE" not in text:
        return text
    from ..core.engine import SAVE_MARK, parse_block   # engine imports this module
    lines = re.findall(r"[^\n]*\n|[^\n]+", text)
    out, k = [], 0
    while k < len(lines):
        if not lines[k].lstrip(" \t").startswith(SAVE_MARK):
            out.append(lines[k])
            k += 1
            continue
        m = k + 1
        while m < len(lines) and not (lines[m].lstrip(" \t").startswith("@@") and lines[m].split(None, 1)[0] == "@@END"):
            m += 1
        span = lines[k:m + 1]
        paths = list(dict.fromkeys(f["path"] for f in sum(parse_block("".join(span)), [])))
        out.append(f"[saved: {', '.join(paths)}]" + ("\n" if span[-1].endswith("\n") else ""))
        k = m + 1
    return "".join(out)


def trim_prose(text: str) -> str:
    return text[:PROSE_CAP] + TRIMMED if len(text) > PROSE_CAP else text


def strip_memory(text: str) -> str:
    """Drop a leading MEMORY block (head .. foot + the blank line after it) and a trailing app-mode save reminder
    (memory.REMIND); the player text stays."""
    text = text.removesuffix(REMIND)
    if not text.startswith(MEM_HEAD) or (j := text.find(MEM_FOOT)) < 0:
        return text
    return text[j + len(MEM_FOOT):].removeprefix("\n").removeprefix("\n")


def scene_key(game_dir) -> str:
    """Recorded by the engine after each turn: "{scene}|{location}" from STATE.md, lower-cased, whitespace
    collapsed (location = hud.place(position), the same reader the HUD uses). No campaign / no STATE -> ""."""
    try:
        if game_dir is None or not (P(game_dir) / "STATE.md").is_file():
            return ""
        from ..core import engine_native
        from ..ui import hud
        st = engine_native.state_map(P(game_dir))
        return " ".join(f"{hud.clean(st.get('scene'))}|{hud.place(st.get('position'))}".lower().split())
    except Exception:  # noqa: BLE001 — a key is an extra, never a blocker
        return ""


def plan(keys: list, proses: list, hard: bool = False) -> list:
    """keys[i] = turn i's scene key, proses[i] = its GM prose texts -> per turn (stub tools, cap prose, strip memory).
    A scene = a run of turns with the same (key, "## " headings so far); the trailing run is the live scene.
    hard (app / pipeline modes, speed pass): by age only. Compaction runs right after a turn, so the next request
    already carries every turn — the one just played too — without its MEMORY/FILES block (the next turn brings fresh
    ones), tool traffic or save block; only the newest HARD_PROSE turns keep their prose verbatim. The first turn's
    brief stays verbatim, as always."""
    n = len(keys)
    if hard:
        return [(True, n - 1 - i >= HARD_PROSE, i > 0) for i in range(n)]
    h, sid, prev = 0, [], None
    for k, texts in zip(keys, proses):
        h += sum(len(_HEADING.findall(stub_block(t))) for t in texts)   # a save block's "## " lines are no title
        sid.append(0 if prev is None else sid[-1] + ((k, h) != prev))
        prev = (k, h)
    live = sid[-1] if sid else 0
    long_live = sid.count(live) > LIVE_MAX
    out = []
    for i, s in enumerate(sid):
        old = n - 1 - i >= KEEP_FULL
        stub = (long_live and old) if s == live else True
        out.append((stub, s < live - 1, old and i > 0))
    return out


def compact(turns: list, hard: bool = False) -> list:
    """Neutral form: [{"user": str, "scene": key, "events": [{"text": str} | {"call": {name, args}, "result": str}]}]."""
    modes = plan([t.get("scene", "") for t in turns], [[e["text"] for e in t["events"] if "text" in e] for t in turns], hard)
    out = []
    for t, (stub, cap, strip) in zip(turns, modes):
        evs = []
        for e in t["events"]:
            if "text" in e:
                text = stub_block(e["text"]) if stub else e["text"]
                evs.append({"text": trim_prose(text) if cap else text})
            elif stub:
                name, args = e["call"]["name"], e["call"]["args"]
                evs.append({"call": {"name": name, "args": stub_input(name, args)},
                            "result": stub_result(name, args, e["result"])})
            else:
                evs.append(e)
        out.append({**t, "user": strip_memory(t["user"]) if strip else t["user"], "events": evs})
    return out


# ---- provider-native: same rules applied in place to RPGEngine.messages ----
# fmt: "anthropic" (content blocks, SDK objects or dicts) · "openai" (tool_calls + role tool) · "converse" (toolUse/toolResult)

def _block(b):
    """Anthropic SDK block -> plain dict (the API accepts dicts), so it can be rewritten."""
    if isinstance(b, dict):
        return dict(b)
    if b.type == "text":
        return {"type": "text", "text": b.text}
    if b.type == "tool_use":
        return {"type": "tool_use", "id": b.id, "name": b.name, "input": dict(b.input)}
    return b.model_dump(exclude_none=True) if hasattr(b, "model_dump") else b


def _prose(m: dict, fmt: str) -> list:
    """The GM prose texts of one message (assistant only)."""
    if m.get("role") != "assistant":
        return []
    c = m.get("content")
    if isinstance(c, str):
        return [c]
    if not isinstance(c, list):
        return []
    if fmt == "converse":
        return [b["text"] for b in c if "text" in b]
    return [b["text"] if isinstance(b, dict) else b.text for b in c
            if (b.get("type") if isinstance(b, dict) else getattr(b, "type", None)) == "text"]


def _strip_user(m: dict) -> None:
    c = m.get("content")
    if isinstance(c, str):
        m["content"] = strip_memory(c)
    elif isinstance(c, list) and c and isinstance(c[0], dict) and isinstance(c[0].get("text"), str):
        c[0]["text"] = strip_memory(c[0]["text"])


def compact_native(messages: list, starts: list, keys: list, fmt: str, hard: bool = False) -> None:
    """starts[i] = index in `messages` of player turn i's user message, keys[i] = its scene key (scene_key).
    Applies `plan` in place."""
    n = len(starts)
    spans = [(starts[i], starts[i + 1] if i + 1 < n else len(messages)) for i in range(n)]
    modes = plan(list(keys) + [""] * (n - len(keys)),
                 [[t for m in messages[a:b] for t in _prose(m, fmt)] for a, b in spans], hard)
    for (a, b), (stub, cap, strip) in zip(spans, modes):
        if strip:
            _strip_user(messages[a])
        if not stub:
            continue
        calls: dict = {}   # tool id -> (name, original args)
        for m in messages[a + 1:b]:
            role, c = m.get("role"), m.get("content")
            if fmt == "openai":
                if role == "assistant":
                    if isinstance(c, str):
                        c = stub_block(c)
                        m["content"] = trim_prose(c) if cap else c
                    for tc in m.get("tool_calls") or []:
                        f = tc["function"]
                        try:
                            args = json.loads(f["arguments"] or "{}")
                        except Exception:
                            args = {}
                        calls[tc["id"]] = (f["name"], args)
                        new = stub_input(f["name"], args)
                        if new != args:
                            f["arguments"] = json.dumps(new, ensure_ascii=False)
                elif role == "tool" and m.get("tool_call_id") in calls:
                    name, args = calls[m["tool_call_id"]]
                    m["content"] = stub_result(name, args, m["content"])
                continue
            if not isinstance(c, list):
                continue   # the nudge's own text: never changed
            if fmt == "anthropic":
                blocks = [_block(b) for b in c]
                for b in blocks:
                    t = b.get("type")
                    if t == "text" and role == "assistant":
                        b["text"] = stub_block(b["text"])
                        if cap:
                            b["text"] = trim_prose(b["text"])
                    elif t == "tool_use":
                        calls[b["id"]] = (b["name"], b["input"])
                        b["input"] = stub_input(b["name"], b["input"])
                    elif t == "tool_result" and b.get("tool_use_id") in calls and isinstance(b.get("content"), str):
                        b["content"] = stub_result(*calls[b["tool_use_id"]], b["content"])
                m["content"] = blocks
            else:  # converse
                for b in c:
                    if "text" in b and role == "assistant":
                        b["text"] = stub_block(b["text"])
                        if cap:
                            b["text"] = trim_prose(b["text"])
                    elif "toolUse" in b:
                        tu = b["toolUse"]
                        calls[tu["toolUseId"]] = (tu["name"], tu.get("input", {}))
                        tu["input"] = stub_input(tu["name"], tu.get("input", {}))
                    elif "toolResult" in b and b["toolResult"]["toolUseId"] in calls:
                        for part in b["toolResult"].get("content", []):
                            if "text" in part:
                                part["text"] = stub_result(*calls[b["toolResult"]["toolUseId"]], part["text"])


def _jsonable(o):
    return o.model_dump(exclude_none=True) if hasattr(o, "model_dump") else str(o)


def log_prompt_size(system: str, messages: list) -> None:
    """Debug line before each model call (never the UI): ~/.rpgtui/prompt-size.log."""
    try:
        from ..core.config import HOME
        size = len(system) + len(json.dumps(messages, default=_jsonable, ensure_ascii=False))
        HOME.mkdir(parents=True, exist_ok=True)
        with open(HOME / "prompt-size.log", "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} prompt_chars={size} messages={len(messages)}\n")
    except Exception:
        pass


# ---- vectors + self-check ----

def _cases():
    long = "x" * 200
    sr = [
        ["rules", {"part": "s4"}, "R" * 500],
        ["rules", {"part": "s4"}, "short rules text"],
        ["topic", {"id": "resolution"}, "T" * 300],
        ["read_file", {"path": "vale/STATE.md"}, "S" * 400],
        ["list_dir", {"path": "vale"}, "L" * 130],
        ["list_dir", {}, "L" * 130],
        ["save", {"files": []}, "wrote 10 chars to a.md\n" * 10],
        ["write_file", {"path": "a.md", "content": "c"}, "W" * 200],
        ["append_file", {"path": "a.md", "content": "c"}, "A" * 200],
        ["read_file", {"path": "vale/STATE.md"}, "ERROR: " + long],
        ["read_file", {"path": "p.md"}, "y" * STUB_MIN],
        ["read_file", {"path": "p.md"}, "y" * (STUB_MIN + 1)],
        ["unknown_tool", {}, long],
    ]
    si = [
        ["write_file", {"path": "a.md", "content": "hello world"}],
        ["append_file", {"path": "TURNS.md", "content": "é…ü"}],
        ["save", {"files": [{"path": "S.md", "content": "abc"}, {"path": "T.md", "content": "de", "append": True}]}],
        ["write_file", {"path": "a.md", "content": "[11 chars]"}],
        ["rules", {"part": "s1"}],
        ["read_file", {"path": "a.md"}],
    ]

    def turn(k, scene="gate|north gate", prose_len=500, mem=True, title="", block=""):
        user = f"player action {k}"
        if mem:   # the exact memory.memory_block shape
            user = "\n".join([MEM_HEAD, f"- T{k:04d} · fact {k}", "- · an untagged fact", MEM_FOOT, "", user])
        return {"user": user, "scene": scene, "events": [
            {"text": f"note {k}"},
            {"call": {"name": "rules", "args": {"part": "s4"}}, "result": "R" * 300},
            {"call": {"name": "read_file", "args": {"path": "vale/STATE.md"}}, "result": "ERROR: not a file: " + "z" * 150},
            {"text": title + (("é" + "p" * (prose_len - 1)) if prose_len else "") + block},
            {"call": {"name": "save", "args": {"files": [{"path": "vale/STATE.md", "content": "s" * 900}]}},
             "result": "wrote 900 chars to vale/STATE.md"},
            {"call": {"name": "write_file", "args": {"path": "vale/J.md", "content": "j" * 50}}, "result": "wrote 50 chars"},
        ]}
    gate, inn = "gate|north gate", "tavern|the drowned rat"
    first = {**turn(0, "", mem=False), "user": "SETUP: campaign 'Vale of Ash', hero Kaelen Rook. " + "brief " * 100}
    # setup | gate x3 | inn x2 | inn x2 split by a "## " title -> older, older, last-finished, live
    scenes = ([first] + [turn(k, gate) for k in (1, 2, 3)] + [turn(4, inn), turn(5, inn, title="### not a title\n")]
              + [turn(6, inn, title="## The Cellar\n"), turn(7, inn)])
    long_live = [turn(k) for k in range(LIVE_MAX + 2)]                      # > LIVE_MAX: ages >= KEEP_FULL stubbed
    max_live = [turn(k) for k in range(LIVE_MAX)]                           # == LIVE_MAX: verbatim (memory still stripped)
    by_key = [turn(0, "a|x"), turn(1, "a|x"), turn(2, "b|x"), turn(3, "b|y"), turn(4, "b|y")]   # location change splits
    by_title = [turn(0), turn(1, title="intro\n## Night Falls\n"), turn(2), turn(3, title="x ## not a title\n")]
    exact = [turn(0, "old|a", PROSE_CAP), turn(1, "old|a", PROSE_CAP + 1), turn(2, "mid|b"), turn(3, "now|c")]
    back = [turn(0, "a|x"), turn(1, "b|y"), turn(2, "a|x")]                 # returning to a place is a NEW live scene
    # first turn keeps even a memory block (verbatim forever); a head without a foot is not a block
    odd_mem = [turn(0), {**turn(1), "user": MEM_HEAD + "\n- · no foot\n\nhi"}, turn(2), turn(3)]
    # app-driven turns: the @@SAVE block in older turns' prose -> "[saved: <paths>]" (same stub rule as tool inputs);
    # a "## " line inside a saved file is no scene title; the live scene keeps its blocks verbatim
    def blk(k, extra=""):
        return (f"\n@@SAVE\n@@FILE vale/STATE.md\n| scene | Gate |\n## Not a title {k}\n" + "s" * 300
                + f"\n@@APPEND vale/TURNS/{k:04d}.md\nturn {k}\n@@APPEND vale/TURNS/{k:04d}.md\nmore\n@@END\n" + extra)
    saves = [turn(0, "a|x", block=blk(0)), turn(1, "a|x", block=blk(1, "after the block\n")),
             turn(2, "b|y", block=blk(2)), turn(3, "c|z", block=blk(3)), turn(4, "c|z", block=blk(4))]
    unclosed = [turn(0, "a|x", prose_len=10, block="\n```text\n  @@SAVE\n@@FILE v/S.md\nx"),
                turn(1, "b|y", prose_len=0, block="@@SAVE\n@@FILE \n@@END"), turn(2, "c|z")]
    # app mode: the save reminder ends every player message; it goes with the MEMORY block
    remind = [{**t, "user": t["user"] + REMIND} for t in (turn(0), turn(1), turn(2, mem=False), turn(3))]
    cp = [scenes, long_live, max_live, by_key, by_title, exact, back, odd_mem, [turn(0, "")], [first, turn(1, "")],
          saves, unclosed, remind]
    sb = [["no block here\n", "no block here\n"],
          ["Scene.\n@@SAVE\n@@FILE a/S.md\nx\n@@APPEND a/T.md\ny\n@@APPEND a/T.md\nz\n@@END\n", "Scene.\n[saved: a/S.md, a/T.md]\n"],
          ["Scene.\n  @@SAVE\n@@FILE a/S.md\n## x\n@@END   \ntail", "Scene.\n[saved: a/S.md]\ntail"],
          ["Scene.\n@@SAVE\n@@FILE a/S.md\nunclosed", "Scene.\n[saved: a/S.md]"],
          ["talk of @@SAVE mid-line\n@@ENDING\n", "talk of @@SAVE mid-line\n@@ENDING\n"],
          ["@@SAVE\n@@ENDING x\n@@END\n@@SAVE\n@@FILE b/B.md\n@@END", "[saved: ]\n[saved: b/B.md]"],
          ["[saved: a/S.md]\n", "[saved: a/S.md]\n"]]
    return sr, si, cp, sb


def build_vectors() -> dict:
    sr, si, cp, sb = _cases()
    for text, want in sb:
        assert stub_block(text) == want, (text, stub_block(text))
    return {"stub_result": [[n, a, r, stub_result(n, a, r)] for n, a, r in sr],
            "stub_input": [[n, a, stub_input(n, a)] for n, a in si],
            "compact": [[t, compact(t)] for t in cp],
            "compact_hard": [[t, compact(t, True)] for t in cp],
            "stub_block": sb}


def _to_native(turns, fmt):
    msgs, starts, k = ([{"role": "system", "content": "SYS"}] if fmt == "openai" else []), [], 0
    for t in turns:
        starts.append(len(msgs))
        msgs.append({"role": "user", "content": [{"text": t["user"]}] if fmt == "converse" else t["user"]})
        for e in t["events"]:
            k += 1
            if "text" in e:
                msgs.append({"role": "assistant", "content": e["text"]} if fmt == "openai" else
                            {"role": "assistant", "content": [{"text": e["text"]}]} if fmt == "converse" else
                            {"role": "assistant", "content": [_Obj(type="text", text=e["text"])]})
                continue
            name, args, tid = e["call"]["name"], json.loads(json.dumps(e["call"]["args"])), f"t{k}"
            if fmt == "openai":
                msgs.append({"role": "assistant", "content": "", "tool_calls": [
                    {"id": tid, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]})
                msgs.append({"role": "tool", "tool_call_id": tid, "content": e["result"]})
            elif fmt == "converse":
                msgs.append({"role": "assistant", "content": [{"toolUse": {"toolUseId": tid, "name": name, "input": args}}]})
                msgs.append({"role": "user", "content": [{"toolResult": {"toolUseId": tid, "content": [{"text": e["result"]}]}}]})
            else:
                msgs.append({"role": "assistant", "content": [_Obj(type="tool_use", id=tid, name=name, input=args)]})
                msgs.append({"role": "user", "content": [{"type": "tool_result", "tool_use_id": tid, "content": e["result"]}]})
    return msgs, starts, [t.get("scene", "") for t in turns]


def _from_native(msgs, fmt):
    turns = []
    for m in msgs:
        role, c = m["role"], m["content"]
        if role == "system":
            continue
        if fmt == "openai":
            if role == "user":
                turns.append({"user": c, "events": []})
            elif role == "assistant" and m.get("tool_calls"):
                f = m["tool_calls"][0]["function"]
                turns[-1]["events"].append({"call": {"name": f["name"], "args": json.loads(f["arguments"])}})
            elif role == "assistant":
                turns[-1]["events"].append({"text": c})
            else:
                turns[-1]["events"][-1]["result"] = c
            continue
        b = c[0] if fmt == "converse" else _block(c[0]) if isinstance(c, list) else None
        if role == "user" and (b is None or "text" in b):
            turns.append({"user": c if b is None else b["text"], "events": []})
        elif fmt == "converse":
            if "text" in b:
                turns[-1]["events"].append({"text": b["text"]})
            elif "toolUse" in b:
                turns[-1]["events"].append({"call": {"name": b["toolUse"]["name"], "args": b["toolUse"]["input"]}})
            else:
                turns[-1]["events"][-1]["result"] = b["toolResult"]["content"][0]["text"]
        elif b["type"] == "text":
            turns[-1]["events"].append({"text": b["text"]})
        elif b["type"] == "tool_use":
            turns[-1]["events"].append({"call": {"name": b["name"], "args": b["input"]}})
        else:
            turns[-1]["events"][-1]["result"] = b["content"]
    return turns


class _Obj:  # stands in for an Anthropic SDK content block
    def __init__(self, **kw):
        self.__dict__.update(kw)


def _with_keys(turns, keys):
    return [{**t, "scene": k} for t, k in zip(turns, keys)]


def check() -> None:
    v = json.loads(VECTORS.read_text(encoding="utf-8"))
    for n, a, r, want in v["stub_result"]:
        assert stub_result(n, a, r) == want, (n, a)
    for n, a, want in v["stub_input"]:
        assert stub_input(n, a) == want, (n, a)
    for text, want in v["stub_block"]:
        assert stub_block(text) == want and stub_block(want) == want, (text, stub_block(text))
    for hard, key in ((False, "compact"), (True, "compact_hard")):
      for turns, want in v[key]:
        assert compact(turns, hard) == want
        assert compact(want, hard) == want, "compact must be idempotent"
        cur: list = []
        for t in turns:   # the engine compacts after every send: step by step == all at once
            cur = compact(cur + [t], hard)
        assert cur == want, "incremental"
        for fmt in ("anthropic", "openai", "converse"):
            msgs, starts, keys = _to_native(turns, fmt)
            for j in range(1, len(starts) + 1):
                compact_native(msgs[:starts[j]] if j < len(starts) else msgs, starts[:j], keys[:j], fmt, hard)
            assert _with_keys(_from_native(msgs, fmt), keys) == want, fmt
            compact_native(msgs, starts, keys, fmt, hard)   # twice changes nothing
            assert _with_keys(_from_native(msgs, fmt), keys) == want, fmt + " (2nd pass)"
    print(f"compaction OK: {len(v['stub_result'])} stub_result, {len(v['stub_input'])} stub_input, "
          f"{len(v['compact'])} compact + {len(v['compact_hard'])} hard vectors; anthropic/openai/converse round-trips, incremental + idempotent pass")


if __name__ == "__main__":
    if "--write" in sys.argv:
        VECTORS.write_text(json.dumps(build_vectors(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"wrote {VECTORS}")
    check()
