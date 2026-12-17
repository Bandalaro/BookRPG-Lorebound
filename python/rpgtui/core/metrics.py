"""Per-turn metrics (v2-C): one JSON line per player turn appended to ~/.rpgtui/metrics.log, never the UI.
Quality watch + the loop diagnostic (rounds / repeated tools). Mirror: rust/src/core/metrics.rs.

Field semantics (rs-C matches these):
  rounds            model calls this turn, the silent commit-nudge round included (one per prompt sent)
  tools             tool names in dispatch order, nudge round included
  nudge             the commit-nudge round ran
  saved             Sandbox.writes grew during the turn (nudge included)
  prompt_chars_max  largest len(system) + len(json.dumps(messages, ensure_ascii=False)) sent — the
                    prompt-size.log measure
  prose_chars       len() of the "delta" text send() yields to the app, minus text dropped by a later
                    "discard" (pre-tool notes, leak refusals replace the blocked text). Nudge text is never
                    yielded so never counted. Best effort: the app's own fx-marker strip is not subtracted.
  scene             the engine's _turn_scenes[-1] = compaction.scene_key(campaign) after the turn (v2-A key: "{scene}|{hud.place(position)}",
                    lower-cased, whitespace collapsed; no campaign / no STATE -> "")
  secs              wall seconds from send() start to its end (nudge round + compaction included), 2 decimals
  first_secs        wall seconds from send() start to the first non-blank streamed text (the model's), null = none
  mode              "app" (app-driven turns) | "tools" (classic) | "pipeline" (stage 4) — config.turn_mode
  roles             pipeline: wall seconds per role {"plan", "narrate", "bookkeep"} (2 decimals; a role that did
                    not run is absent); {} in the other modes
  repair            pipeline: the one plan-repair round ran
  fallback          pipeline: the plan was still bad after the repair -> this turn ran in app mode
  block_files       files the @@SAVE block(s) wrote this turn (nudge included; ERROR lines not counted); 0 in tools mode
  ctx               num_ctx sent to a native Ollama server (stage 3); null on every other path
  prompt_tokens     largest prompt_eval_count Ollama reported this turn; null when unknown
  tokens_in/out     sum of the provider-reported input / output tokens over every model call this turn (usage());
                    null when no call reported usage. Read by tokens.py (/status token meter)
  tokens_cached     sum of the input tokens the provider served from its prompt cache (Anthropic cache reads, OpenAI
                    cached_tokens, Bedrock cacheReadInputTokens); null when none reported (token-cuts.md)
  tok_calls         one entry per model call that reported usage: {role, in, out, cached} (token-cuts.md; roles as calls)
  campaign          the campaign folder name (slug) this turn played in, "" in setup; tokens.py totals by it
  calls             native Ollama calls this turn, one entry each (low-end phase A, lowend.call_record): role
                    (director | npc:<id> | cast | scene | single | plan | narrate | bookkeep | gm | repair | ...),
                    load_ms, prompt_n / prompt_ms (prompt eval = the part NOT reused from the KV cache), eval_n /
                    eval_ms, pp / tg tokens per second, think_chars / think_n (reasoning a thinking model wrote; stripped)
  gpu               /api/ps after the turn's first Ollama call {size, size_vram} (under a local profile or
                    RPGTUI_OLLAMA_PS=1); null otherwise
  idle_calls        the previous turn's idle-wave Ollama calls (same entries; roles world | heart | prep | fill)
  profile           config local_profile ("" = none); single: the single call's repairs {"json", "notes"}

Self-check: `python -m rpgtui.core.metrics`.
"""
from __future__ import annotations
import json
import itertools
import threading
import time
from datetime import datetime
from pathlib import Path

from . import store
from .config import turn_mode
from .store import P


_USAGE_LOCK = threading.Lock()
_TURNS = itertools.count(1)   # player turns since launch (all engines)
_ROLE = threading.local()     # the role the calling thread's model call plays (calls[].role)
_IDLE: list[dict] = []        # the last idle wave's calls, until the next turn's line takes them


def role(name: str) -> None:
    """The role of this thread's next model calls (the crew sets it per agent thread)."""
    _ROLE.name = name


def stash_idle(calls: list[dict]) -> None:
    with _USAGE_LOCK:
        _IDLE[:] = list(calls)


class Turn:
    def __init__(self):
        self.t0 = time.monotonic()
        self.rounds = 0
        self.tools: list[str] = []
        self.prompt_chars_max = 0
        self.block_files = 0
        self.ctx = None             # Ollama num_ctx sent (stage 3); None off Ollama
        self.prompt_tokens = None   # largest prompt_eval_count the server reported this turn, when known
        self._shown = self._cur = 0     # prose committed by a "mark" / since the last "mark"
        self.roles: dict[str, float] = {}   # pipeline: secs per role
        self.repair = self.fallback = False
        self.crew = ""                      # crew mode: small | medium | full (agent-crew.md)
        self.plan_error = ""                # why the Director's plan failed (repair / fallback), "" = it parsed
        self.plan_fixed: list[str] = []     # fields the lenient parse repaired (pipeline.coerce)
        self.tokens_in = self.tokens_out = None   # provider-reported usage summed over the turn's calls
        self.tokens_cached = None           # of tokens_in, the part read from the provider's prompt cache
        self.tok_calls: list[dict] = []     # per call: {role, in, out, cached}
        self.campaign = ""                  # campaign slug (tokens.py totals by it)
        self.first = None                   # secs to the first shown text (referee.speed first_secs)
        self.calls: list[dict] = []         # native Ollama calls (lowend.call_record)
        self.gpu = None                     # /api/ps {size, size_vram} after the first call
        self.single: dict = {}              # the single call's repairs
        self.expressive: dict = {}          # expressive pack: {cliches, dialogue, filled} (local profile only)
        self.scene_fix: dict = {}           # test 1b: the Scene Writer repair {faults, after, kept} (crew turns)
        self.events: list[list[str]] = []   # the engine's own notes [kind, text]: opening, recall, npc_error, rejected ...

    def call(self, done: dict) -> None:
        """One native Ollama call ended (its final chunk). Thread-safe."""
        from ..ai.lowend import call_record
        with _USAGE_LOCK:
            self.calls.append(call_record(getattr(_ROLE, "name", "call"), done))

    def usage(self, tokens_in: int | None, tokens_out: int | None, cached: int | None = None) -> None:
        """One model call's reported usage (None = not reported). Thread-safe: the crew's agents call in parallel."""
        with _USAGE_LOCK:
            if tokens_in is not None or tokens_out is not None:
                self.tok_calls.append({"role": getattr(_ROLE, "name", "call"), "in": tokens_in, "out": tokens_out,
                                       "cached": cached})
            if cached is not None:
                self.tokens_cached = (self.tokens_cached or 0) + int(cached)
            if tokens_in is not None:
                self.tokens_in = (self.tokens_in or 0) + int(tokens_in)
            if tokens_out is not None:
                self.tokens_out = (self.tokens_out or 0) + int(tokens_out)

    def prompt(self, system: str, messages: list) -> None:
        """Before each model call (next to log_prompt_size)."""
        from ..memory.compaction import _jsonable
        self.rounds += 1
        size = len(system) + len(json.dumps(messages, default=_jsonable, ensure_ascii=False))
        self.prompt_chars_max = max(self.prompt_chars_max, size)

    def event(self, kind: str, text: str) -> None:
        """Every event send() yields to the app."""
        if kind == "mark":
            self._shown += self._cur
            self._cur = 0
        elif kind == "discard":
            self._cur = 0
        elif kind == "delta":
            self._cur += len(text)
            if self.first is None and text.strip():   # referee.md must-fix 5: seconds to the first scene text
                self.first = time.monotonic() - self.t0
        elif kind not in ("status", "error") and len(self.events) < 20:   # paid GUI round 1: they were dropped
            self.events.append([kind, str(text)[:200]])

    def line(self, cfg, nudge: bool, saved: bool, scene: str) -> dict:
        return {"ts": datetime.now().isoformat(timespec="seconds"), "app": "python",
                "provider": cfg.provider, "model": cfg.model, "turn": next(_TURNS), "rounds": self.rounds,
                "tools": self.tools, "nudge": nudge, "saved": saved, "prompt_chars_max": self.prompt_chars_max,
                "prose_chars": self._shown + self._cur, "scene": scene,
                "secs": round(time.monotonic() - self.t0, 2),
                "first_secs": None if self.first is None else round(self.first, 2),
                "mode": turn_mode(cfg), "block_files": self.block_files,
                "ctx": self.ctx, "prompt_tokens": self.prompt_tokens,
                "roles": {k: round(v, 2) for k, v in self.roles.items()}, "repair": self.repair,
                "fallback": self.fallback, "crew": self.crew, "plan_error": self.plan_error,
                "plan_fixed": self.plan_fixed[:20], "campaign": self.campaign,
                "tokens_in": self.tokens_in, "tokens_out": self.tokens_out, "tokens_cached": self.tokens_cached,
                "tok_calls": self.tok_calls,
                "calls": self.calls, "gpu": self.gpu, "idle_calls": _take_idle(), "single": self.single, "expressive": self.expressive, "scene_fix": self.scene_fix,
                "profile": str(getattr(cfg, "local_profile", "") or "").strip().lower(), "events": self.events}


def _take_idle() -> list[dict]:
    with _USAGE_LOCK:
        out = list(_IDLE)
        _IDLE.clear()
    return out


def write(rec: dict) -> None:
    try:
        from .config import HOME
        HOME.mkdir(parents=True, exist_ok=True)
        with open(HOME / "metrics.log", "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass


def check() -> None:
    """Fake-model turn through the real RPGEngine.send: a 250-char pre-tool note (discarded), a read +
    rules round, then a 400-char scene with no save -> the commit nudge round saves STATE."""
    import tempfile
    from types import SimpleNamespace as NS
    from unittest import mock
    from . import config, engine

    class FakeStream:
        def __init__(self, text, tools):
            self.text_stream, self._tools = [text] if text else [], tools

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def get_final_message(self):
            blocks = [NS(type="tool_use", id=f"t{i}", name=n, input=a) for i, (n, a) in enumerate(self._tools)]
            return NS(content=[NS(type="text", text="".join(self.text_stream))] + blocks)

    with store.tempdir() as d:
        root = P(d)
        (root / "games" / "vale").mkdir(parents=True)
        (store.C(root / "games" / "vale") / "STATE.md").write_text(
            "| field | value |\n|---|---|\n| scene | The  Gate |\n| position | location=Old Mill, posture=standing |\n",
            encoding="utf-8")
        script = [("n" * 250, [("read_file", {"path": "vale/STATE.md"}), ("rules", {"part": "s4"})]),
                  ("s" * 400, []),
                  ("", [("save", {"files": [{"path": "vale/STATE.md", "content": "| scene | Mill Yard |\n", "append": True}]})]),
                  ("", [])]
        fake = NS(messages=NS(stream=lambda **kw: FakeStream(*script.pop(0))))
        cfg = config.Config(provider="anthropic", model="fake-1", games_dir=str(root / "games"), turn_mode="tools")
        with mock.patch.object(engine, "make_client", lambda c: fake), mock.patch.object(config, "HOME", root / "home"):
            eng = engine.RPGEngine(cfg)
            eng.sandbox.campaign = (root / "games" / "vale").resolve()
            list(eng.send("I open the gate."))
            rec = json.loads((root / "home" / "metrics.log").read_text(encoding="utf-8").splitlines()[-1])
    assert rec["rounds"] == 4 and rec["nudge"] is True and rec["saved"] is True, rec
    assert rec["tools"] == ["read_file", "rules", "save"], rec
    assert rec["prose_chars"] == 400 and rec["prompt_chars_max"] > 0 and rec["turn"] == 1, rec
    assert rec["scene"] == "the gate|old mill" and rec["app"] == "python" and rec["model"] == "fake-1", rec
    assert rec["mode"] == "tools" and rec["block_files"] == 0, rec
    print(json.dumps(rec, ensure_ascii=False))
    # problem 3: a model that re-reads forever stops after STRIKES refused calls (turn, then the nudge's fresh
    # budget), repeats get REPEAT
    from .tools import REPEAT, STRIKES
    with store.tempdir() as d:
        root = P(d)
        (root / "games" / "vale").mkdir(parents=True)
        (store.C(root / "games" / "vale") / "STATE.md").write_text("| scene | Gate |\n", encoding="utf-8")
        fake = NS(messages=NS(stream=lambda **kw: FakeStream("", [("read_file", {"path": "vale/STATE.md"})])))
        cfg = config.Config(provider="anthropic", model="fake-1", games_dir=str(root / "games"), turn_mode="tools")
        with mock.patch.object(engine, "make_client", lambda c: fake), mock.patch.object(config, "HOME", root / "home"):
            eng = engine.RPGEngine(cfg)
            eng.sandbox.campaign = (root / "games" / "vale").resolve()
            shown = "".join(t for k, t in eng.send("I wait.") if k == "delta")
            rec = json.loads((root / "home" / "metrics.log").read_text(encoding="utf-8").splitlines()[-1])
        results = [b["content"] for m in eng.messages if m["role"] == "user" and isinstance(m["content"], list)
                   for b in m["content"]]
    assert rec["rounds"] == (1 + STRIKES) + STRIKES and rec["nudge"] is True and rec["saved"] is False, rec
    assert engine.STUCK in shown and results.count(REPEAT) == len(results) - 1, (shown, results[:3])
    # real work is never cut: 30 one-file saves (a model that writes per round, the 2026-11-20 live turn), then the scene
    with store.tempdir() as d:
        root = P(d)
        steps = [("", [("write_file", {"path": f"vale/F{i}.md", "content": "x"})]) for i in range(30)] + [("s" * 400, [])]
        fake = NS(messages=NS(stream=lambda **kw: FakeStream(*steps.pop(0))))
        cfg = config.Config(provider="anthropic", model="fake-1", games_dir=str(root / "games"), turn_mode="tools")
        with mock.patch.object(engine, "make_client", lambda c: fake), mock.patch.object(config, "HOME", root / "home"):
            shown = "".join(t for k, t in engine.RPGEngine(cfg).send("I wait.") if k == "delta")
    assert shown == "s" * 400 and engine.STUCK not in shown, shown[:80]
    # paid GUI round 1: an app-mode setup reply that saved the campaign but showed one plan line -> its line is
    # discarded and one more round writes the opening (recorded as an "opening" event); a real scene -> no extra round
    block = "\n@@SAVE\n@@FILE vale/STATE.md\n| field | value |\n|---|---|\n| scene | Gate |\n@@END\n"
    scene = "Rain hammers the gate while the bell above it swings. " * 9
    for first, rounds, want in (("I'll set the campaign up now.", 2, scene.strip()), (scene + block, 1, scene.strip())):
        with store.tempdir() as d:
            root = P(d)
            steps = [(first + ("" if "@@SAVE" in first else block), []), (scene, [])]
            fake = NS(messages=NS(stream=lambda **kw: FakeStream(*steps.pop(0))))
            cfg = config.Config(provider="anthropic", model="fake-1", games_dir=str(root / "games"), turn_mode="app")
            with mock.patch.object(engine, "make_client", lambda c: fake), mock.patch.object(config, "HOME", root / "home"):
                text, at = "", 0
                for k, t in engine.RPGEngine(cfg).send("Begin a new campaign in the vale."):
                    at, text = (len(text), text) if k == "mark" else (at, text[:at]) if k == "discard" else \
                        (at, text + t) if k == "delta" else (at, text)
                rec = json.loads((root / "home" / "metrics.log").read_text(encoding="utf-8").splitlines()[-1])
        assert text.strip() == want and rec["rounds"] == rounds, (text[:80], rec)
        assert any(e[0] == "opening" for e in rec["events"]) is (rounds == 2), rec["events"]
    print("metrics check ok")


if __name__ == "__main__":
    check()
