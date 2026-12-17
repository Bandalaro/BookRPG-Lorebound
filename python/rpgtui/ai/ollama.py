"""Ollama done right (docs/features/app-driven-turns.md, stage 3). Twin: rust/src/ai/ollama.rs; constants and the player
notices: data/ollama.json.

The OpenAI-compatible /v1 API of Ollama cannot set num_ctx (default 4K under 24 GiB VRAM) and overflow is SILENT, so an
Ollama server found on the openai-compatible path is spoken to natively: POST {root}/api/chat (NDJSON stream) with
options.num_ctx, num_predict, keep_alive and think false. The engine keeps its history in openai shape; to_ollama converts
per request. Self-check (mock HTTP, no network): `python -m rpgtui.ai.ollama`.
"""
from __future__ import annotations
import json
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

import os

from . import lowend
from ..core import store
from ..core.config import is_custom_endpoint

O = json.loads((Path(__file__).parent.parent / "data" / "ollama.json").read_text(encoding="utf-8"))
_probed: dict[str, bool] = {}   # root -> is Ollama (one probe per root per process)


def root(base_url: str) -> str:
    """http://host:11434/v1/ -> http://host:11434 (the native API lives at the server root)."""
    u = urlparse(base_url.strip())
    path = u.path.rstrip("/")
    path = path[:-3] if path.endswith("/v1") else path
    return f"{u.scheme}://{u.netloc}{path}"


def _probe(r: str) -> bool:
    try:
        with urllib.request.urlopen(r + "/api/version", timeout=O["probe_timeout"]) as resp:
            return isinstance(json.loads(resp.read().decode("utf-8")).get("version"), str)
    except Exception:  # noqa: BLE001 — not reachable / not Ollama
        return False


def detect(cfg) -> str | None:
    """The Ollama root for this config, or None. Port 11434 = Ollama; other custom endpoints are probed once
    (GET /api/version); the known cloud presets never are."""
    if cfg.provider != "openai" or not cfg.base_url:
        return None
    r = root(cfg.base_url)
    try:
        port = urlparse(cfg.base_url.strip()).port
    except ValueError:
        port = None
    if port == O["port"]:
        return r
    if not is_custom_endpoint(cfg):
        return None
    if r not in _probed:
        _probed[r] = _probe(r)
    return r if _probed[r] else None


def num_ctx(cfg) -> int:
    """Settings / env value > the local profile's num_ctx > ollama.json num_ctx."""
    try:
        n = int(getattr(cfg, "ollama_num_ctx", 0) or 0)
    except (TypeError, ValueError):
        n = 0
    lp = lowend.profile(cfg)
    return n if n > 0 else (lp["num_ctx"] if lp else O["num_ctx"])


def est_tokens(messages: list) -> int:
    """chars / chars_per_token of every message's content + tool-call arguments (system included: messages[0])."""
    chars = 0
    for m in messages:
        c = m.get("content")
        chars += len(c) if isinstance(c, str) else 0
        for tc in m.get("tool_calls") or []:
            chars += len(tc["function"].get("arguments") or "")
    return int(chars / O["chars_per_token"])


def to_ollama(messages: list) -> list:
    """openai-shape history -> /api/chat messages: tool-call arguments as objects, tool results named."""
    out, names = [], {}
    for m in messages:
        role = m.get("role")
        if role == "assistant":
            d = {"role": "assistant", "content": m.get("content") or ""}
            calls = []
            for tc in m.get("tool_calls") or []:
                f = tc["function"]
                names[tc.get("id")] = f["name"]
                try:
                    args = json.loads(f.get("arguments") or "{}")
                except Exception:  # noqa: BLE001
                    args = {}
                calls.append({"function": {"name": f["name"], "arguments": args}})
            if calls:
                d["tool_calls"] = calls
            out.append(d)
        elif role == "tool":
            out.append({"role": "tool", "content": m.get("content") or "", "tool_name": names.get(m.get("tool_call_id"), "")})
        else:
            out.append({"role": role, "content": m.get("content") or ""})
    return out


def body(cfg, messages: list, tools: list, predict: int | None = None, kind: str = "prose") -> dict:
    """tools: the openai function list (Ollama takes the same JSON schema shape). predict: a lower num_predict cap
    (a local profile's JSON / single-call cap). A local profile adds num_thread (CPU presets) and its keep_alive;
    think is always false (a thinking model that ignores it is stripped by ThinkStrip)."""
    lp = lowend.profile(cfg)
    opts = {"num_ctx": num_ctx(cfg), "num_predict": min(cfg.max_tokens, predict) if predict else cfg.max_tokens}
    if lp and lowend.threads(lp):
        opts["num_thread"] = lowend.threads(lp)
    if lp:   # per call kind: json | single | prose (lowend.json sampling)
        opts.update(lowend.sampling(lp, kind))
    return {"model": cfg.model, "messages": to_ollama(messages), "tools": tools, "stream": True, "think": False,
            "keep_alive": lp["keep_alive"] if lp else O["keep_alive"], "options": opts}


def _get(url: str, timeout: float):
    """The one GET (tests patch it): parsed JSON."""
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def ps(r: str, model: str) -> dict | None:
    """GET /api/ps after a call: {size, size_vram} of the loaded model (size_vram / size = the GPU share); None when
    the server does not say. Never raises."""
    try:
        for m in _get(r + "/api/ps", O["probe_timeout"]).get("models") or []:
            if model in (m.get("name"), m.get("model")) or str(m.get("name", "")).split(":")[0] == model.split(":")[0]:
                return {"size": int(m.get("size") or 0), "size_vram": int(m.get("size_vram") or 0)}
    except Exception:  # noqa: BLE001 - a metrics extra
        pass
    return None


def want_ps(cfg) -> bool:
    """/api/ps is asked under a local profile, or with RPGTUI_OLLAMA_PS=1 (a baseline measurement without one)."""
    return lowend.profile(cfg) is not None or os.environ.get("RPGTUI_OLLAMA_PS", "") == "1"


def _open(url: str, data: bytes, headers: dict):
    """The one HTTP call (tests patch it): an iterable of NDJSON lines (bytes)."""
    try:
        return urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers), timeout=600)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"API {e.code}: {e.read().decode('utf-8', 'replace')[:500]}") from None


# reasoning blocks a model may write even with think:false: qwen3 <think>...</think>; Gemma 4 <|channel>thought...<channel|>
TAGS = (("<think>", "</think>"), ("<|channel>thought", "<channel|>"))
OPENS = tuple(o for o, _ in TAGS)
CLOSES = tuple(c for _, c in TAGS)


class ThinkStrip:
    """A thinking model's reasoning never reaches the player, a JSON parse or the save (live 2026-11-27: qwen3:4b
    ignores think:false and writes ~520 of 727 tokens as <think>...</think>; Gemma 4 writes <|channel>thought ...
    <channel|>, even empty). feed(text) -> events: ("delta", text), or ("discard", "") when a CLOSING tag arrives
    with no opening one (everything streamed so far was reasoning). A block (opening tag to its closing tag) is
    dropped wherever it starts; a partial tag at a chunk end is held until it is decided. think / out = reasoning /
    visible chars (metrics estimate the thinking tokens from them). Twin: rust ollama::ThinkStrip."""

    def __init__(self):
        self.hold, self.close, self.think, self.out = "", "", 0, 0   # close: the tag ending the open block ("" = none)

    def feed(self, text: str) -> list:
        buf, ev = self.hold + text, []
        self.hold = ""
        while buf:
            if self.close:   # inside a block: drop up to its closing tag
                i = buf.find(self.close)
                if i < 0:
                    k = _partial(buf, (self.close,))
                    self.think += len(buf) - k
                    self.hold = buf[len(buf) - k:]
                    return ev
                self.think += i + len(self.close)
                buf, self.close = buf[i + len(self.close):].lstrip(), ""
                continue
            hits = [(buf.find(t), t) for t in OPENS + CLOSES if t in buf]
            if not hits:
                k = _partial(buf, OPENS + CLOSES)
                vis = buf[:len(buf) - k]
                self.hold = buf[len(buf) - k:]
                if vis:
                    self.out += len(vis)
                    ev.append(("delta", vis))
                return ev
            i, tag = min(hits)
            if tag in CLOSES:   # an orphan closing tag: all before it was reasoning
                self.think += self.out + i + len(tag)
                self.out = 0
                ev.append(("discard", ""))
                buf = buf[i + len(tag):].lstrip()
                continue
            if buf[:i].strip():
                self.out += i
                ev.append(("delta", buf[:i]))
            else:
                self.think += i
            self.think += len(tag)
            self.close = CLOSES[OPENS.index(tag)]
            buf = buf[i + len(tag):]
        return ev

    def finish(self) -> str:
        """The stream ended: held text that never became a tag is shown (an unclosed block stays hidden)."""
        h, self.hold = self.hold, ""
        if self.close:
            self.think += len(h)
            return ""
        self.out += len(h)
        return h


def _partial(buf: str, tags: tuple) -> int:
    """Length of the longest end of buf that is a proper start of one of the tags (a tag split across chunks)."""
    for k in range(min(max(len(t) for t in tags) - 1, len(buf)), 0, -1):
        if any(t.startswith(buf[-k:]) and len(t) > k for t in tags):
            return k
    return 0


def strip_think(text: str) -> str:
    """Whole-text ThinkStrip: what a player would be left with."""
    t, out = ThinkStrip(), ""
    for kind, v in t.feed(text):
        out = "" if kind == "discard" else out + v
    return out + t.finish()


def chat(r: str, req: dict, api_key: str = "", live=None):
    """Every native call: ollamactl.robust around _chat (a stopped local Ollama started, one retry on a crash / 5xx /
    reset, then one model for every role + a notice; low-end-phase-CDE.md section D)."""
    from . import ollamactl
    return ollamactl.robust(lambda rr, q: _chat(rr, q, api_key, live), r, req)


def _chat(r: str, req: dict, api_key: str = "", live=None):
    """Stream one /api/chat call: yields ("delta", text) · ("discard", "") (an orphan </think>: drop what was streamed)
    · ("call", {"name", "arguments": dict}) · ("done", final obj + "_think" / "_out" chars). Reasoning is stripped."""
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    resp = _open(r + "/api/chat", json.dumps(req, ensure_ascii=False).encode("utf-8"), headers)
    if live is not None:   # a turn's call (engine._Live): esc closes it (phase6-robustness.md)
        live.add(resp)
    ts = ThinkStrip()
    for raw in resp:
        line = raw.decode("utf-8") if isinstance(raw, bytes) else raw
        if not line.strip():
            continue
        v = json.loads(line)
        if v.get("error"):
            raise RuntimeError(f"API stream error: {v['error']}")
        msg = v.get("message") or {}
        if msg.get("content"):
            yield from ts.feed(msg["content"])
        if isinstance(msg.get("thinking"), str):   # a server that splits the reasoning out: counted, never shown
            ts.think += len(msg["thinking"])
        for tc in msg.get("tool_calls") or []:
            f = tc.get("function") or {}
            args = f.get("arguments")
            if isinstance(args, str):
                try:
                    args = json.loads(args or "{}")
                except Exception:  # noqa: BLE001
                    args = {}
            yield ("call", {"name": f.get("name", ""), "arguments": args if isinstance(args, dict) else {}})
        if v.get("done"):
            tail = ts.finish()
            if tail:
                yield ("delta", tail)
            yield ("done", dict(v, _think=ts.think, _out=ts.out))
            return


def check() -> None:
    """Mock HTTP only: request shape, NDJSON + tool calls, pre/post-flight notices, metrics, non-Ollama unchanged."""
    import tempfile
    from types import SimpleNamespace as NS
    from unittest import mock
    from ..core import config, engine
    from ..memory import memory
    from ..fakes import shown
    from . import ollama as me   # the module engine uses (this file runs as __main__ under -m)

    assert root("http://localhost:11434/v1/") == "http://localhost:11434" and root("http://h:8080/x/v1") == "http://h:8080/x"
    probes: list = []
    with mock.patch.object(me, "_probe", lambda r: probes.append(r) or r.endswith(":9000")):
        C = lambda url: config.Config(provider="openai", model="m", base_url=url)  # noqa: E731
        assert me.detect(C("http://localhost:11434/v1")) == "http://localhost:11434" and probes == [], "port: no probe"
        assert me.detect(C("https://api.openai.com/v1")) is None and probes == [], "cloud presets never probed"
        assert me.detect(C("http://box:9000/v1")) == "http://box:9000" and me.detect(C("http://box:9000/v1"))
        assert me.detect(C("http://box:8080/v1")) is None and me.detect(C("http://box:8080/v1")) is None
        assert probes == ["http://box:9000", "http://box:8080"], probes
    assert num_ctx(config.Config()) == 32768 and num_ctx(config.Config(ollama_num_ctx=8192)) == 8192

    nd = lambda *objs: [(json.dumps(o) + "\n").encode() for o in objs]  # noqa: E731
    STATE = "| field | value |\n|---|---|\n| scene | Gate |\n"
    FALLS = "falls.\n" * 60   # >= app_turn.json opening_min shown: no opening round (as the Rust twin)
    replies = [
        # round 1: a short note + a tool call (arguments as an object)
        nd({"message": {"role": "assistant", "content": "One moment."}, "done": False},
           {"message": {"role": "assistant", "content": "", "tool_calls": [
               {"function": {"name": "list_dir", "arguments": {"path": "."}}}]}, "done": False},
           {"message": {"role": "assistant", "content": ""}, "done": True, "prompt_eval_count": 30000, "eval_count": 12}),
        # round 2: the scene in pieces + the save block, server read far fewer tokens than sent -> cut notice
        nd({"message": {"role": "assistant", "content": "Rain "}, "done": False},
           {"message": {"role": "assistant", "content": FALLS + "@@SAVE\n@@FILE vale/STATE.md\n" + STATE + "@@END\n"},
            "done": False},
           {"message": {"role": "assistant", "content": ""}, "done": True, "prompt_eval_count": 100, "eval_count": 40}),
        nd({"message": {"role": "assistant", "content": "Again.\n@@SAVE\n@@FILE vale/STATE.md\n" + STATE + "@@END\n"},
            "done": False}, {"done": True, "prompt_eval_count": 50}),
    ]
    sent: list = []

    def fake_open(url, data, headers):
        sent.append((url, json.loads(data)))
        return replies.pop(0)

    with store.tempdir() as d, mock.patch.object(config, "HOME", Path(d) / "home"), \
            mock.patch.object(me, "_open", fake_open):
        cfg = config.Config(provider="openai", model="gemma", base_url="http://localhost:11434/v1",
                            games_dir=str(Path(d) / "games"), memory="off", ollama_num_ctx=4096, max_tokens=777)
        eng = engine.RPGEngine(cfg)
        ev = list(eng.send("Begin."))
        url, req = sent[0]
        assert url == "http://localhost:11434/api/chat", url
        assert req["options"] == {"num_ctx": 4096, "num_predict": 777} and req["keep_alive"] == "30m", req["options"]
        assert req["think"] is False and req["stream"] is True and req["model"] == "gemma"
        assert [t["function"]["name"] for t in req["tools"]] == ["read_file", "list_dir"]
        assert req["tools"][0]["type"] == "function" and "parameters" in req["tools"][0]["function"]
        assert req["messages"][0]["role"] == "system" and req["messages"][-1] == {"role": "user", "content": "Begin." + memory.REMIND}
        r2 = sent[1][1]["messages"]
        assert r2[-2]["tool_calls"] == [{"function": {"name": "list_dir", "arguments": {"path": "."}}}], r2[-2]
        assert r2[-1]["role"] == "tool" and r2[-1]["tool_name"] == "list_dir", r2[-1]
        notes = [t for k, t in ev if k == "status" and t.startswith("⚠")]
        # the setup system prompt alone is far over 90% of a 4096 context -> one pre-flight notice; the 2nd round
        # read 100 tokens of thousands -> one cut notice
        assert len(notes) == 2 and "Settings" in notes[0] and "cut the prompt" in notes[1], notes
        assert shown(ev) == "Rain " + FALLS, ev
        assert (store.C(Path(d) / "games" / "vale") / "STATE.md").read_text(encoding="utf-8") == STATE
        assert eng.messages[2]["tool_calls"][0]["function"]["arguments"] == '{"path": "."}'
        rec = json.loads((Path(d) / "home" / "metrics.log").read_text(encoding="utf-8").splitlines()[-1])
        assert rec["ctx"] == 4096 and rec["prompt_tokens"] == 30000 and rec["rounds"] == 2 and rec["saved"], rec
        ev = list(eng.send("Again."))   # notices are once per session
        assert not [t for k, t in ev if k == "status" and t.startswith("⚠")], ev

    # a non-Ollama openai-compatible server: the SDK path, unchanged (no num_ctx / keep_alive / think)
    seen: list = []

    def create(**kw):
        seen.append(kw)
        return [NS(choices=[NS(delta=NS(content="Hello.", tool_calls=None))])]
    with store.tempdir() as d, mock.patch.object(config, "HOME", Path(d) / "home"), \
            mock.patch.object(engine, "make_client", lambda c: NS(chat=NS(completions=NS(create=create)))), \
            mock.patch.object(me, "_open", lambda *a: (_ for _ in ()).throw(AssertionError("no native call"))):
        cfg = config.Config(provider="openai", model="gpt", base_url="https://api.openai.com/v1",
                            games_dir=str(Path(d) / "games"), memory="off")
        assert "".join(t for k, t in engine.RPGEngine(cfg).send("Hi.") if k == "delta") == "Hello."
        assert set(seen[0]) == {"model", "messages", "tools", "max_tokens", "stream", "stream_options"}, set(seen[0])   # token meter: include_usage
        rec = json.loads((Path(d) / "home" / "metrics.log").read_text(encoding="utf-8").splitlines()[-1])
        assert rec["ctx"] is None and rec["prompt_tokens"] is None, rec
    print("ollama check ok")


if __name__ == "__main__":
    check()
