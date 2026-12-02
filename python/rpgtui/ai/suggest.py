"""New Game dice (docs/features/new-game-dice.md): one short, tool-less call on the player's provider that
invents a value for one Character Forge field. Prompts + cleanup live in data/suggest_prompts.json, shared
with rust/src/ai/suggest.rs. No GM prompt, no skill rules, so no leak guard.

suggest(cfg, field, genre, rating, filled, previous) -> str  (raises SuggestError with a short message)
"""
from __future__ import annotations

import json
import random
from pathlib import Path

from . import prompts
from ..memory import guard
from ..core.client import is_bedrock_claude, make_client
from ..core.config import Config
from ..core.engine_native import RATINGS

P = prompts.resolve_tree(json.loads((Path(__file__).parent.parent / "data" / "suggest_prompts.json").read_text(encoding="utf-8")))
FIELDS = tuple(P["fields"])
NOT_CONFIGURED = "Set up a provider in Settings (ctrl+s) to roll ideas."


class SuggestError(Exception):
    pass


def configured(cfg: Config) -> bool:
    """The provider has what a call needs: same test as the app's play gate."""
    return cfg.is_ready()


def rating_text(rating: str) -> str:
    """The New Game label from either the label or the content_rating value (unknown = Standard)."""
    return next((t for v, t, _ in RATINGS if rating in (v, t)), "Standard")


def build(field: str, genre: str, rating: str, filled: dict[str, str], previous: str, nonce: int) -> tuple[str, str]:
    """(system, user) for one roll."""
    lines = [f"- {lab}: {filled[k].strip()}" for k, lab in P["context_labels"].items()
             if k != field and (filled.get(k) or "").strip()]
    f = P["fields"][field]
    user = (P["user"].replace("{genre}", genre or "(open)").replace("{rating}", rating_text(rating))
            .replace("{filled}", "\n".join(lines) or "(nothing yet)")
            .replace("{previous}", previous.strip() or "(none)").replace("{nonce}", f"{nonce:06d}")
            .replace("{label}", f["label"]).replace("{instruction}", f["instruction"]))
    return P["system"], user


def clean(field: str, reply: str) -> str:
    """The JSON's cleanup rule, as rust/src/ai/suggest.rs reads it: every * _ # ` is removed; a 'Label:' prefix
    matches the field label or its context label; quotes are stripped only when the value starts with one;
    the word-boundary cut also drops trailing ' ,;:-'."""
    line = next((l for l in (reply or "").splitlines() if l.strip()), "")
    s = line.translate({ord(c): None for c in "*_#`"}).strip()
    for lab in (P["fields"][field]["label"], P["context_labels"].get(field, "")):
        if lab and s.lower().startswith(lab.lower() + ":"):
            s = s[len(lab) + 1:].strip()
            break
    if s[:1] in "\"'“”‘’":         # only a value that STARTS quoted: "Kael 'the Blade'" stays whole
        s = s.strip("\"'“”‘’").strip()
    n = P["max_chars"]
    if len(s) > n:
        cut = s[:n + 1]
        s = (cut.rsplit(" ", 1)[0] if " " in cut else s[:n]).rstrip(" ,;:-")
    if not s:
        raise SuggestError("the model returned nothing")
    return s


def _call(cfg: Config, system: str, user: str, max_tokens: int | None = None) -> str:
    """One non-streamed, tool-less model call (New Game dice; the export's NPC diaries pass their own budget)."""
    mt = max_tokens or P["max_tokens"]
    client = make_client(cfg)
    if cfg.provider == "openai":
        r = client.chat.completions.create(model=cfg.model, max_tokens=mt, messages=[
            {"role": "system", "content": system}, {"role": "user", "content": user}])
        return (r.choices[0].message.content or "") if r.choices else ""
    if cfg.provider == "bedrock" and not is_bedrock_claude(cfg):
        r = client.converse(modelId=cfg.model, system=[{"text": system}],
                            messages=[{"role": "user", "content": [{"text": user}]}],
                            inferenceConfig={"maxTokens": mt})
        return "".join(b.get("text", "") for b in r["output"]["message"]["content"])
    r = client.messages.create(model=cfg.model, max_tokens=mt, system=system,
                               messages=[{"role": "user", "content": user}])
    return "".join(getattr(b, "text", "") for b in r.content)


def suggest(cfg: Config, field: str, genre: str, rating: str, filled: dict[str, str], previous: str = "") -> str:
    if not configured(cfg):
        raise SuggestError(NOT_CONFIGURED)
    system, user = build(field, genre, rating, filled, previous, random.randint(0, 999999))
    try:
        reply = _call(cfg, guard.rated(system, guard.rating_line(rating)), user)   # content-guard.md: rating line
    except Exception as e:  # auth / network / model errors -> one short line for a toast
        raise SuggestError(f"{type(e).__name__}: {e}"[:140]) from None
    return clean(field, reply)


def check() -> None:
    from types import SimpleNamespace as NS
    from unittest import mock
    import sys
    me = sys.modules[__name__]   # not "from . import suggest": under -m that is a second copy

    # prompt building
    _, u = build("hero-name", "Wuxia", "standard", {"hero-role": " monk ", "pitch": "", "hero-name": "Li"}, "", 42)
    assert "World / genre: Wuxia" in u and "Content rating: Standard." in u, u
    assert "- Role: monk" in u and "Hero name" not in u.split("Field")[0] and "Pitch" not in u, u
    assert "earlier suggestion: (none)" in u and "Variety token: 000042" in u and "Field to invent: hero name." in u, u
    _, u = build("camp-name", "x", "mature-18", {}, "Old Title", 7)
    assert "(nothing yet)" in u and "Mature 18+" in u and "suggestion: Old Title" in u, u
    assert "{" not in u, u
    assert [rating_text(r) for r in ("all-ages", "All ages", "standard", "x")] == ["All ages", "All ages", "Standard", "Standard"]
    # cleanup
    c = lambda f, r: clean(f, r)
    assert c("hero-name", '"Kael Ashborn"') == "Kael Ashborn"
    assert c("hero-name", "Hero name: “Mira Vey”") == "Mira Vey"
    assert c("hero-role", "**Role:** _rookie hacker_") == "rookie hacker"
    assert c("camp-name", "\n\n# The Ember Road\nSecond line") == "The Ember Road"
    assert c("hero-age", "  'ageless'  ") == "ageless"
    assert c("hero-name", "Kael 'the Blade'") == "Kael 'the Blade'"
    long = c("pitch", "word " * 60)
    assert len(long) <= P["max_chars"] and not long.endswith(" ") and long.endswith("word"), long
    assert len(c("pitch", "x" * 300)) == P["max_chars"]
    for bad in ("", "\n  \n", '""', "**"):
        try:
            c("pitch", bad)
            raise AssertionError(bad)
        except SuggestError as e:
            assert str(e) == "the model returned nothing"
    # fake-client round trips, one per provider shape (no network)
    seen = {}

    def rec(name, out):
        def f(**kw):
            seen[name] = kw
            return out
        return f
    anth = NS(messages=NS(create=rec("anthropic", NS(content=[NS(type="text", text="Hero name: Kael")]))))
    oai = NS(chat=NS(completions=NS(create=rec("openai", NS(choices=[NS(message=NS(content="'Rin'\nwhy"))])))))
    conv = NS(converse=rec("converse", {"output": {"message": {"content": [{"text": "`Sora`"}]}}}))
    cases = [(Config(provider="anthropic", anthropic_api_key="k", model="m"), anth, "Kael"),
             (Config(provider="bedrock", aws_access_key_id="a", aws_secret_access_key="b",
                     model="us.anthropic.claude-x"), anth, "Kael"),
             (Config(provider="openai", base_url="http://x", model="m"), oai, "Rin"),
             (Config(provider="bedrock", aws_access_key_id="a", aws_secret_access_key="b", model="qwen.q3"), conv, "Sora")]
    for cfg, fake, want in cases:
        with mock.patch.object(me, "make_client", lambda c, f=fake: f):
            assert suggest(cfg, "hero-name", "Noir", "standard", {}, "") == want, (cfg.provider, cfg.model)
    assert "tools" not in seen["anthropic"] and seen["anthropic"]["max_tokens"] == P["max_tokens"]
    assert seen["openai"]["messages"][0]["role"] == "system" and seen["converse"]["inferenceConfig"]["maxTokens"] == 80
    # errors: not configured, API failure
    for cfg, msg in ((Config(provider="openai"), NOT_CONFIGURED),
                     (cases[0][0], "AuthenticationError: bad key")):
        class AuthenticationError(Exception):
            pass
        boom = NS(messages=NS(create=lambda **kw: (_ for _ in ()).throw(AuthenticationError("bad key"))))
        with mock.patch.object(me, "make_client", lambda c: boom):
            try:
                suggest(cfg, "pitch", "g", "standard", {})
                raise AssertionError(msg)
            except SuggestError as e:
                assert str(e) == msg, e
    assert not configured(Config(provider="anthropic", model="m")) and configured(cases[2][0])
    print("suggest check ok")


if __name__ == "__main__":
    check()
