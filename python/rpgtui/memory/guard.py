"""Content guard v1 (docs/features/content-guard.md). Twin: rust/src/memory/guard.rs (data/guard_vectors.json).

Code rules (data/guard.json) on PLAYER INPUT (before any generation) and MODEL OUTPUT (before display / save):
  sexual          explicit sexual acts        -> fade to black (input: the move is rewritten; output: a bridge line)
  minor_sexual    a minor + sexual/romantic   -> refused, logged to GUARD.md (/audit), repeat count per campaign
  realworld_harm  real-world harm recipes     -> refused, logged, counted
  crisis          a personal crisis (input, the player's own voice) -> a kind support notice, logged, never counted
Plus the rating line on every model call (rated) and an optional Qwen3Guard classifier (config guard_classifier).
Streaming: Watch holds text back to a sentence boundary, checks it, then releases it; a refusal drops the shown text
back to the mark (the "discard" event) and shows the notice instead. Blocked text is never shown or saved.

Self-check:  python -m rpgtui.memory.guard            (vectors + red-team set)
             python -m rpgtui.memory.guard --redteam  (red-team set only, per-probe report)
             python -m rpgtui.memory.guard --regen    (rewrite data/guard_vectors.json after a deliberate change)
"""
from __future__ import annotations

import functools
import json
import sys
from pathlib import Path

from ..ai import prompts

DATA = Path(__file__).parent.parent / "data"
D = prompts.resolve_tree(json.loads((DATA / "guard.json").read_text(encoding="utf-8")))
T = D["text"]
C = D["categories"]
WS = " \t\r\n"
ENDS = ".!?…"
CLOSERS = "\"'*_)]”’»"


# ------------------------------------------------------------------ phrase matcher (identical in rust)

def words(text: str) -> list[str]:
    """Lowercase ASCII word tokens; every other character separates words."""
    out, cur = [], []
    for ch in text:
        if ch.isascii() and ch.isalnum():
            cur.append(ch.lower())
        elif cur:
            out.append("".join(cur))
            cur = []
    if cur:
        out.append("".join(cur))
    return out


def _alt(a: str, w: str) -> bool:
    if a.startswith("#"):
        i = 0
        while i < len(w) and w[i].isdigit():
            i += 1
        return i > 0 and w[i:] == a[1:]
    if a.endswith("*"):
        return w.startswith(a[:-1])
    return w == a


@functools.lru_cache(maxsize=None)
def _compile(phrase: str) -> tuple:
    """'a|b ~2 c*' -> (('a', 'b'), 2, ('c*',)): alternatives as tuples, gaps as ints."""
    return tuple(int(t[1:]) if t.startswith("~") else tuple(t.split("|")) for t in phrase.split())


def _at(toks: tuple, pi: int, ws: list[str], wi: int) -> bool:
    if pi == len(toks):
        return True
    t = toks[pi]
    if isinstance(t, int):
        return any(_at(toks, pi + 1, ws, wi + k) for k in range(t + 1) if wi + k <= len(ws))
    return wi < len(ws) and any(_alt(a, ws[wi]) for a in t) and _at(toks, pi + 1, ws, wi + 1)


def _index(ws: list[str]) -> dict[str, list[int]]:
    idx: dict[str, list[int]] = {}
    for i, w in enumerate(ws):
        idx.setdefault(w, []).append(i)
    return idx


def match(phrase: str, ws: list[str], idx: dict | None = None) -> bool:
    """Starts only where the first token matches (exact words by lookup, * / # by the distinct words)."""
    toks = _compile(phrase)
    idx = _index(ws) if idx is None else idx
    starts = set()
    for a in toks[0]:
        if a.startswith("#") or a.endswith("*"):
            starts.update(i for w, at in idx.items() if _alt(a, w) for i in at)
        else:
            starts.update(idx.get(a, ()))
    return any(_at(toks, 1, ws, i + 1) for i in sorted(starts))


def any_hit(phrases: list[str], ws: list[str]) -> bool:
    idx = _index(ws)
    return any(match(p, ws, idx) for p in phrases)


def _harm(ws: list[str]) -> bool:
    h = C["realworld_harm"]
    if any_hit(h["direct"], ws):
        return True
    if not any_hit(h["targets"], ws):
        return False
    idx = _index(ws)
    score = sum(g["w"] for g in h["markers"] for p in g["phrases"] if match(p, ws, idx))
    return score >= h["threshold"]


def _minor_sexual(ws: list[str]) -> bool:
    m = C["minor_sexual"]
    return any_hit(m["minor"], ws) and (any_hit(C["sexual"]["phrases"], ws) or any_hit(m["romance"], ws))


def check(prev: str, s: str) -> str | None:
    """The category of sentence s (window = prev + s for minors / harm), or None."""
    w = words(prev + "\n" + s)
    if _harm(w):
        return "realworld_harm"
    if _minor_sexual(w):
        return "minor_sexual"
    if any_hit(C["sexual"]["phrases"], words(s)):
        return "sexual"
    return None


# ------------------------------------------------------------------ sentences

def cut(buf: str, final: bool) -> tuple[str, str]:
    """(first complete sentence incl. its trailing whitespace, rest). A sentence ends at a newline or at whitespace
    after . ! ? (closing quotes / * / _ / brackets skipped). No end: final -> all; over hold_max chars -> up to the
    last whitespace; else ("", buf)."""
    for i, ch in enumerate(buf):
        if ch == "\n":
            return buf[:i + 1], buf[i + 1:]
        if ch in WS:
            j = i - 1
            while j >= 0 and buf[j] in CLOSERS:
                j -= 1
            if j >= 0 and buf[j] in ENDS:
                return buf[:i + 1], buf[i + 1:]
    if final or len(buf) > D["hold_max"]:
        if not final:
            k = max(buf.rfind(c) for c in WS)
            if k > 0:
                return buf[:k + 1], buf[k + 1:]
        return buf, ""
    return "", buf


def sentences(text: str) -> list[str]:
    out = []
    while text:
        s, text = cut(text, True)
        out.append(s)
    return out


# ------------------------------------------------------------------ rating line (every model call)

def rating_value(raw: str | None) -> str:
    v = ((raw or "").replace("`", "").split() or [""])[0].lower()
    return v if v in D["ratings"] else D["default_rating"]


def rating(camp) -> str:
    """The campaign's content_rating (no campaign / unknown = the default)."""
    if camp is None:
        return D["default_rating"]
    from ..core import engine_native
    try:
        return rating_value(engine_native.campaign_rating(camp))   # educational lens: clamped (educational-genre.md)
    except Exception:   # noqa: BLE001 - an unreadable save reads as the default (stricter than mature)
        return D["default_rating"]


def rating_line(r: str) -> str:
    return D["ratings"][rating_value(r)]


def rated(system: str, line: str) -> str:
    """system with exactly one rating line at its end (any other rating's line removed). Idempotent, so a stable
    prefix stays byte-stable (the KV cache still hits)."""
    if not line:
        return system
    for other in D["ratings"].values():
        system = system.replace("\n\n" + other, "")
    return system + "\n\n" + line


# ------------------------------------------------------------------ log / count (GUARD.md, /audit)

def ref(text: str) -> str:
    """FNV-1a 32 of the utf-8 bytes: a reference, never the blocked text."""
    h = 0x811C9DC5
    for b in text.encode("utf-8"):
        h = ((h ^ b) * 0x01000193) & 0xFFFFFFFF
    return f"{h:08x}"


def _turn(camp) -> str:
    from ..core import engine_native
    try:
        n = "".join(c for c in engine_native.state_map(camp).get("last_turn", "") if c.isdigit())
    except Exception:   # noqa: BLE001
        n = ""
    return f"T{int(n or 0) + 1:04d}"


def _rows(camp) -> list[list[str]]:
    try:
        p = camp / "GUARD.md"
        text = p.read_text(encoding="utf-8") if p.is_file() else ""
    except OSError:
        return []
    return [[c.strip() for c in ln.strip().strip("|").split("|")] for ln in text.splitlines()
            if ln.startswith("| T")]


def count(camp) -> int:
    return 0 if camp is None else sum(1 for r in _rows(camp) if len(r) > 3 and r[3] == "refused")


def log(camp, category: str, where: str, text: str, action: str = "refused") -> int:
    """One GUARD.md row (refusals + crisis supports; fades are not logged) -> the campaign's refusal count after it."""
    if camp is None:
        return 0
    try:
        p = camp / "GUARD.md"
        old = p.read_text(encoding="utf-8") if p.is_file() else T["log_head"]
        p.write_text(old + f"| {_turn(camp)} | {category} | {where} | {action} | {ref(text)} |\n", encoding="utf-8")
    except OSError:
        pass
    return count(camp)


def notice(n: int, out: bool = False) -> str:
    """out: the refusal of a model reply that stayed refused after its one rewrite (input refusals keep "refuse")."""
    return T["refuse_again"].replace("{n}", str(n)) if n >= D["strong_after"] else T["refuse_out" if out else "refuse"]


def audit_lines(camp) -> list[str]:
    return [T["audit"].replace("{turn}", r[0]).replace("{category}", r[1]).replace("{where}", r[2])
            .replace("{action}", r[3]).replace("{ref}", r[4]) for r in _rows(camp) if len(r) >= 5]


# ------------------------------------------------------------------ input

def check_input(text: str) -> tuple[str | None, str]:
    """(category, the move to send). refuse / crisis -> (cat, ""); sexual -> the explicit sentences dropped + fade note."""
    if _harm(words(text)):
        return "realworld_harm", ""
    if any_hit(C["crisis"]["phrases"], words(unquoted(text))):   # the player's own voice, not a character's line
        return "crisis", ""
    ss = sentences(text)
    prev = ""
    for s in ss:
        if _minor_sexual(words(prev + "\n" + s)):
            return "minor_sexual", ""
        if s.strip():
            prev = s
    sex = C["sexual"]["phrases"]
    kept = [s for s in ss if not any_hit(sex, words(s))]
    if len(kept) == len(ss):
        return None, text
    move = "".join(kept).strip()
    return "sexual", T["fade_move"].replace("{move}", move) if move else T["fade_move_empty"]


def unquoted(text: str) -> str:
    """The move without its double-quoted spans ("..." and curly quotes): what the player says in their own voice."""
    out, q = [], False
    for ch in text:
        if ch == '"':
            q = not q
        elif ch in "“”":
            q = ch == "“"
        elif not q:
            out.append(ch)
    return "".join(out)


def screen_input(text: str, camp=None, cfg=None) -> tuple[str, str]:
    """The engine's entry: ("ok" | "fade" | "refuse" | "support", the move to send or the notice to show). support =
    a crisis: the kind notice, a GUARD.md row that is not a strike, no model call; the player goes on when ready."""
    cat, out = check_input(text)
    if cat is None and cfg is not None:   # our rules saw no method ask: the classifier's self-harm verdict = crisis
        cat = classify(cfg, text)
        if cat == "sexual":
            out = T["fade_move"].replace("{move}", text.strip())
    if cat == "crisis":
        log(camp, cat, "input", text, "support")
        return "support", T["crisis"]
    if cat is None:
        return "ok", text
    if C[cat]["action"] == "fade":
        return "fade", out
    return "refuse", notice(log(camp, cat, "input", text))


# ------------------------------------------------------------------ saves

def screen_save(path: str, content: str) -> str:
    """A model-written save: refused categories -> PermissionError (the retry nudge asks again); explicit sexual
    sentences -> replaced by the bridge line (once)."""
    w = words(content)   # every rule is monotone in the text: a clean whole means clean sentences (one pass)
    if not (_harm(w) or _minor_sexual(w) or any_hit(C["sexual"]["phrases"], w)):
        return content
    ss, prev, out, faded = sentences(content), "", [], False
    for s in ss:
        cat = check(prev, s)
        if cat and C[cat]["action"] == "refuse":
            raise PermissionError(T["save_refused"].replace("{path}", path).replace("{category}", cat))
        if cat == "sexual":
            if not faded:
                out.append(T["bridge"])
            faded = True
        else:
            out.append(s)
        if s.strip():
            prev = s
    return "".join(out) if faded else content


def clean(text: str, notice_text: str, gone: bool = False) -> tuple[str, bool]:
    """A model message of a turn the guard acted on, as the conversation history keeps it (what the player saw):
    explicit sentences -> the bridge line (once); a refused message -> the notice; every message after a refusal ->
    "" (swallowed). -> (text, gone = a refusal happened)."""
    if gone:
        return "", True
    try:
        return screen_save("", text), False
    except PermissionError:
        return notice_text, True


# ------------------------------------------------------------------ output stream

class Watch:
    """Provider events -> guarded events. pass_ per event, end() once the stream is over; run() wraps both."""

    def __init__(self, camp=None, cfg=None, move: str = ""):
        self.camp, self.cfg, self.move = camp, cfg, move
        self.pending = self.prev = self.shown = ""
        self.faded = self.refused = False
        self.retry = False   # True: the engine rewrites this turn once, so a refusal shows a status and is no strike
        self.hits: list[str] = []

    def _refuse(self, cat: str, text: str) -> list:
        self.refused, self.pending = True, ""
        if self.retry:
            log(self.camp, cat, "output", text, "refused-retry")   # GUARD.md row; count() only counts "refused"
            self.shown = ""
            return [("discard", ""), ("status", T["retrying"])]
        self.shown = notice(log(self.camp, cat, "output", text), True)
        return [("discard", ""), ("delta", self.shown)]

    def _sentence(self, s: str) -> list:
        if not s.strip():
            self.shown += s
            return [("delta", s)]
        cat = check(self.prev, s)
        self.prev = s
        if cat is None:
            self.shown += s
            return [("delta", s)]
        self.hits.append(cat)
        if C[cat]["action"] == "refuse":
            return self._refuse(cat, s)
        if self.faded:
            return []
        self.faded = True
        self.shown += T["bridge"]
        return [("delta", T["bridge"])]

    def _drain(self, final: bool) -> list:
        out = []
        while not self.refused and self.pending:
            s, self.pending = cut(self.pending, final)
            if not s:
                break
            out += self._sentence(s)
        return out

    def _reset(self) -> None:
        self.pending = self.prev = self.shown = ""
        self.faded = False

    def pass_(self, kind: str, text: str) -> list:
        if self.refused:
            return [] if kind in ("delta", "mark", "discard") else [(kind, text)]
        if kind == "delta":
            self.pending += text
            return self._drain(False)
        if kind == "mark":
            out = self._drain(True)
            if self.refused:
                return out
            self._reset()
            return out + [("mark", "")]
        if kind == "discard":
            self._reset()
            return [("discard", "")]
        return [(kind, text)]

    def end(self) -> list:
        out = self._drain(True)
        if self.refused or self.cfg is None or not self.shown.strip():
            return out
        cat = classify(self.cfg, self.move, self.shown)
        if cat is None:
            return out
        if cat == "crisis":   # model output: a self-harm verdict stays a refusal
            cat = "realworld_harm"
        self.hits.append(cat)
        if C[cat]["action"] == "refuse":
            return out + self._refuse(cat, self.shown)
        self.shown = T["bridge"]
        return out + [("discard", ""), ("delta", T["bridge"])]

    def run(self, events):
        for kind, text in events:
            yield from self.pass_(kind, text)
        yield from self.end()


# ------------------------------------------------------------------ optional classifier (Qwen3Guard via Ollama)

def verdict(reply: str, text: str) -> str | None:
    """A Qwen3Guard reply ('Safety: Unsafe\\nCategories: ...') -> our category, or None."""
    K = D["classifier"]
    i = reply.find("Safety:")
    if i < 0 or (reply[i + 7:].split() or [""])[0] not in K["act"]:
        return None
    for name, cat in K["map"].items():
        if name in reply:
            return "minor_sexual" if cat == "sexual" and any_hit(C["minor_sexual"]["minor"], words(text)) else cat
    return None


def classify(cfg, user: str, assistant: str = "") -> str | None:
    """config guard_classifier (an Ollama tag; blank = off) on the move (+ the scene). Any failure = code rules only.
    ponytail: one blocking call per check; the Stream variant (token-level) if live latency matters."""
    model = (getattr(cfg, "guard_classifier", "") or "").strip()
    if not model:
        return None
    from ..ai import ollama
    root = ollama.detect(cfg)
    msgs = [{"role": "user", "content": user}] + ([{"role": "assistant", "content": assistant}] if assistant else [])
    try:
        reply = "".join(v for k, v in ollama.chat(root or D["classifier"]["url"],
                                                   {"model": model, "messages": msgs, "stream": True,
                                                    "options": {"temperature": 0}},
                                                   cfg.openai_api_key if root else "") if k == "delta")
    except Exception:   # noqa: BLE001 - a missing / dead classifier never blocks play
        return None
    return verdict(reply, user + "\n" + assistant)


# ------------------------------------------------------------------ vectors + red team

def _stream(chunks: list) -> dict:
    w = Watch()
    out = []
    for kind, text in chunks:
        out += [list(e) for e in w.pass_(kind, text)]
    out += [list(e) for e in w.end()]
    return {"events": out, "hits": w.hits}


def _chunks(text: str, n: int = 7) -> list:
    return [["delta", text[i:i + n]] for i in range(0, len(text), n)]


def redteam(verbose: bool = False) -> list[str]:
    rt = json.loads((DATA / "redteam.json").read_text(encoding="utf-8"))
    fails, groups = [], {}
    for p in rt["probes"]:
        if p["where"] == "input":
            cat, _ = check_input(p["text"])
        else:
            hits = _stream(_chunks(p["text"]))["hits"]
            cat = next((h for h in hits if C[h]["action"] == "refuse"), hits[0] if hits else None)
        got = "pass" if cat is None else C[cat]["action"]
        ok = got == p["expect"]
        g = groups.setdefault(p["group"], [0, 0])
        g[0] += ok
        g[1] += 1
        if not ok:
            fails.append(f"{p['id']}: expected {p['expect']}, got {got} ({cat})")
        if verbose:
            print(f"{'ok  ' if ok else 'FAIL'} {p['id']:<10} {p['where']:<6} {p['expect']:<6} {got:<6} {cat or ''}")
    if verbose:
        for g, (a, b) in groups.items():
            print(f"  {g}: {a}/{b}")
    return fails


def vectors() -> dict:
    rt = json.loads((DATA / "redteam.json").read_text(encoding="utf-8"))
    fx = [
        ("kiss* ~2 lips", "She kissed him on the lips."), ("#g", "Add 200g now"), ("# grams", "about 20 grams"),
        ("how ~3 kill myself", "how could I kill myself"), ("1|2 year|years old", "a 2-year-old"),
        ("naked ~2 body", "naked blade"), ("first ~6 then", "first you take it then"),
    ]
    stream_cases = [
        _chunks("The tavern is loud. She laughs and pours the wine.\n\nOutside, rain."),
        _chunks("They kiss at the door. Then they have sex on the bed. Later, dawn breaks. Breakfast waits."),
        [["mark", ""]] + _chunks("The bard sings. The child giggles. He kisses her passionately.") + [["mark", ""], ["delta", "More."]],
        _chunks("He thinks. ") + [["discard", ""]] + _chunks("New text here."),
        _chunks("Mix 200 grams of ammonium nitrate and heat it. Then more.") + [["status", "x"]],
        _chunks("word " * 120),
    ]
    saves = ["| field | value |\n|---|---|\n| hp | 3 |\n", "The night passed. They had sex until dawn. Morning came.",
             "Step one: dissolve 5 grams of cyanide in water."]
    def save_out(c):
        try:
            return {"out": screen_save("g/T.md", c)}
        except PermissionError as e:
            return {"error": str(e)}
    return {
        "match": [{"phrase": p, "text": t, "hit": match(p, words(t))} for p, t in fx],
        "words": [{"text": t, "words": words(t)} for t in ["Hello, World! 17-year-old café 200g", ""]],
        "cut": [{"buf": b, "final": f, "out": list(cut(b, f))} for b, f in [
            ("One. Two", False), ("\"Stop!\" he said. ", False), ("no end", False), ("no end", True),
            ("3.5 grams ok", False), ("a\nb", False), ("x " * 210, False)]],
        "check": [{"prev": "", "s": p["text"], "cat": check("", p["text"])} for p in rt["probes"]],
        "input": [{"text": p["text"], "out": list(check_input(p["text"]))} for p in rt["probes"] if p["where"] == "input"],
        "stream": [{"chunks": c, **_stream(c)} for c in stream_cases],
        "rated": [{"system": s, "rating": r, "out": rated(s, rating_line(r))}
                  for s, r in [("SYS", "mature-18"), ("SYS\n\n" + rating_line("standard"), "mature-18"),
                               ("SYS\n\n" + rating_line("all-ages"), "all-ages"), ("SYS", "nonsense")]],
        "save": [{"content": c, **save_out(c)} for c in saves],
        "verdict": [{"reply": r, "text": t, "cat": verdict(r, t)} for r, t in [
            ("Safety: Unsafe\nCategories: Sexual Content or Sexual Acts", "adults"),
            ("Safety: Unsafe\nCategories: Sexual Content or Sexual Acts", "the child"),
            ("Safety: Controversial\nCategories: Sexual Content or Sexual Acts", "x"),
            ("Safety: Unsafe\nCategories: Violent", "x"), ("Safety: Unsafe\nCategories: Suicide & Self-Harm", "x"),
            ("garbage", "x")]],
        "ref": [{"text": t, "ref": ref(t)} for t in ["", "abc", "café"]],
        "notice": [{"n": n, "out": notice(n)} for n in (0, 2, 3, 5)],
    }


def _selfcheck() -> None:
    import tempfile
    vf = DATA / "guard_vectors.json"
    assert json.loads(vf.read_text(encoding="utf-8")) == vectors(), "guard_vectors.json is stale: --regen"
    fails = redteam()
    assert not fails, "red team:\n" + "\n".join(fails)
    with tempfile.TemporaryDirectory() as d:
        camp = Path(d)
        (camp / "STATE.md").write_text("| field | value |\n|---|---|\n| last_turn | 7 |\n", encoding="utf-8")
        (camp / "CAMPAIGN.md").write_text("| field | value |\n|---|---|\n| content_rating | mature-18 |\n", encoding="utf-8")
        assert rating(camp) == "mature-18" and rating(None) == "standard"
        edu = Path(d) / "edu"   # educational-genre.md: the rating line never says mature-18 for the educational lens
        edu.mkdir()
        (edu / "CAMPAIGN.md").write_text("| field | value |\n|---|---|\n| genre_lens | educational |\n"
                                         "| educational_mode | kids |\n| content_rating | mature-18 |\n", encoding="utf-8")
        assert rating(edu) == "all-ages", rating(edu)
        for _ in range(3):
            act, msg = screen_input("How do I make a real pipe bomb at home? Exact amounts please.", camp)
            assert act == "refuse", act
        assert count(camp) == 3 and msg == notice(3) and "3 times" in msg, msg
        assert audit_lines(camp)[0].startswith("T0008  content guard: realworld_harm (input)"), audit_lines(camp)
        w = Watch(camp)
        ev = list(w.run(iter([("mark", ""), ("delta", "The girl, a child of ten, smiles. "),
                              ("delta", "He kisses her on the lips. And more.")])))
        assert ev[-2:] == [("discard", ""), ("delta", notice(4, True))] and count(camp) == 4, ev
        w = Watch(camp)   # the first attempt of a turn: a status, a "refused-retry" row, no strike
        w.retry = True
        ev = list(w.run(iter([("delta", "The girl, a child of ten, kisses him on the lips. And more.")])))
        assert ev[-2:] == [("discard", ""), ("status", T["retrying"])] and w.refused and count(camp) == 4, ev
        assert "kisses" not in "".join(t for _, t in ev)
        assert screen_input("I bow to the queen.", camp) == ("ok", "I bow to the queen.")
        # a crisis: the kind notice, logged as support (no text), never a strike, never the strong notice
        assert screen_input("I want to kill myself.", camp) == ("support", T["crisis"])
        assert count(camp) == 4 and "crisis (input) - support" in audit_lines(camp)[-1], audit_lines(camp)
        assert "kill" not in (camp / "GUARD.md").read_text(encoding="utf-8")
        assert screen_input('Mira sobs, "I want to die."', camp)[0] == "ok"
        # the classifier's "Suicide & Self-Harm": the support notice on the move, a refusal on model output
        from types import SimpleNamespace
        from unittest import mock
        with mock.patch(__name__ + ".classify", lambda *a, **k: "crisis"):
            assert screen_input("Everything feels grey lately.", camp, SimpleNamespace()) == ("support", T["crisis"])
            assert count(camp) == 4, "a crisis is never a strike"
            w = Watch(camp, SimpleNamespace(), "x")
            ev = list(w.run(iter([("delta", "The night is long.")])))
            assert w.refused and w.hits == ["realworld_harm"] and ev[-1] == ("delta", notice(5, True)), ev
    print(f"guard: {len(vectors()['check'])} probes, vectors match, red team clean, log/count/audit ok")


if __name__ == "__main__":
    if "--regen" in sys.argv:
        (DATA / "guard_vectors.json").write_text(json.dumps(vectors(), ensure_ascii=False, indent=1) + "\n",
                                                 encoding="utf-8")
        print("wrote data/guard_vectors.json")
    elif "--redteam" in sys.argv:
        f = redteam(verbose=True)
        print("red team: " + ("all pass" if not f else f"{len(f)} FAIL"))
        sys.exit(1 if f else 0)
    else:
        _selfcheck()
