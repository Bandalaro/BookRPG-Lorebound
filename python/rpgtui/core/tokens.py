"""Token meter (docs/features/consequence-dial.md): per-turn tokens in / out (+ cost when a list price is known;
local and other providers show tokens only) and the campaign total, read from ~/.rpgtui/metrics.log (the
`campaign`, `tokens_in`, `tokens_out` fields of metrics.Turn; `prompt_tokens` stands in for input on old Ollama
lines). Shown by /status, never the HUD. Prices: data/prices.json. Twin: rust/src/core/tokens.rs.

Self-check: `python -m rpgtui.core.tokens` (runs data/tokens_vectors.json).
"""
from __future__ import annotations
import json
from pathlib import Path

PRICES = json.loads((Path(__file__).parent.parent / "data" / "prices.json").read_text(encoding="utf-8"))


def price(provider: str, model: str) -> tuple[float, float] | None:
    """USD per 1M tokens (in, out) for a provider + model id: the longest listed prefix wins; None = unknown."""
    table = PRICES.get(provider or "") or {}
    best = max((k for k in table if k != "_doc" and (model or "").startswith(k)), key=len, default=None)
    return tuple(table[best]) if best else None


def _n(x) -> int | None:
    return x if isinstance(x, int) and not isinstance(x, bool) and x >= 0 else None


def turn_tokens(rec: dict) -> tuple[int | None, int | None, float | None]:
    """(in, out, cost) of one metrics line; None where unknown. Cost needs a price and the input count."""
    tin = _n(rec.get("tokens_in"))
    tin = _n(rec.get("prompt_tokens")) if tin is None else tin
    tout = _n(rec.get("tokens_out"))
    p = price(rec.get("provider", ""), rec.get("model", ""))
    cost = (tin * p[0] + (tout or 0) * p[1]) / 1e6 if p and tin is not None else None
    return tin, tout, cost


def _int(n: int | None) -> str:
    return "?" if n is None else f"{n:,}"


def _usd(x: float) -> str:
    return "<$0.01" if 0 < x < 0.01 else f"~${x:.2f}"


def summarize(lines: list[str], slug: str) -> list[str]:
    """The /status token block for campaign `slug` from metrics.log lines (bad lines skipped)."""
    recs = []
    for ln in lines:
        try:
            r = json.loads(ln)
        except ValueError:
            continue
        if isinstance(r, dict) and slug and r.get("campaign") == slug:
            recs.append(r)
    if not recs:
        return ["Tokens: no turns logged for this campaign yet."]
    rows = [turn_tokens(r) for r in recs]
    tin, tout, cost = rows[-1]
    last = f"Tokens, last turn: {_int(tin)} in / {_int(tout)} out" + (f" ({_usd(cost)})" if cost is not None else "")
    ins = [r[0] for r in rows if r[0] is not None]
    outs = [r[1] for r in rows if r[1] is not None]
    costs = [r[2] for r in rows if r[2] is not None]
    total = (f"Tokens, campaign: {_int(sum(ins) if ins else None)} in / {_int(sum(outs) if outs else None)} out "
             f"over {len(rows)} turn{'s' if len(rows) != 1 else ''}")
    if costs:
        total += f" ({_usd(sum(costs))}" + (", priced turns only)" if len(costs) < len(rows) else ")")
    blind = sum(1 for r in rows if r[0] is None and r[1] is None)
    out = [last, total]
    if blind:
        out.append(f"({blind} turn{'s' if blind != 1 else ''} without token counts from the provider)")
    return out


def status_lines(slug: str, path: Path | None = None) -> list[str]:
    """/status: the token block for this campaign, read from ~/.rpgtui/metrics.log.
    ponytail: reads the whole log per /status; index it if the log ever grows to many MB."""
    if path is None:
        from .config import HOME
        path = HOME / "metrics.log"
    try:
        lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        lines = []
    return summarize(lines, slug)


def check() -> None:
    v = json.loads((Path(__file__).parent.parent / "data" / "tokens_vectors.json").read_text(encoding="utf-8"))
    for prov, model, want in v["price"]:
        assert price(prov, model) == (tuple(want) if want else None), (prov, model)
    for case in v["summarize"]:
        got = summarize(case["lines"], case["slug"])
        assert got == case["want"], (case["name"], got)
    # the metrics line carries the fields this reads
    from . import metrics
    from types import SimpleNamespace as NS
    t = metrics.Turn()
    t.campaign = "vale"
    t.usage(100, 20)
    t.usage(50, None)
    rec = t.line(NS(provider="anthropic", model="claude-opus-5-5", turn_mode="tools"), False, True, "")
    assert (rec["campaign"], rec["tokens_in"], rec["tokens_out"]) == ("vale", 150, 20), rec
    assert summarize([json.dumps(rec)], "vale")[0] == "Tokens, last turn: 150 in / 20 out (<$0.01)", rec
    print("tokens check ok")


if __name__ == "__main__":
    check()
