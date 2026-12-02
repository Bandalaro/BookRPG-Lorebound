"""Merchant reactions (docs/features/merchant-reactions.md). No AI: code reads the trade numbers and picks a line.

  situation   from the numbers only: the hero's coins vs local prices (greet_rich / greet / greet_poor), a pricey ware
              looked at (browse_expensive, and it becomes this visit's {hope}), what was bought (buy / bulk / big_buy /
              cheap_after_hope), the haggle round (haggle_big_win / _win / _hold / _soured), a short purse
              (cant_afford), and a later day's first greeting (return_visit, voiced from the remembered impression).
  personality the merchant's name, then its NPCS card words (cue table), else shrewdness >= sly_rank, else a seed;
              fixed the first time and stored.
  standing    the merchant's faction tier -> a band -> a tone (a stage direction before, a spoken tail after) and
              the {hero} form of address.
  the pick    seed = fnv("merchant|day|situation|n"), n = this merchant's reaction counter; never the same line
              twice in a row for a merchant + situation (the last index is stored).

Lines: data/merchant_lines.json (5 personalities x 15 situations, + sell); numbers, cues, tones, address, memory lines:
data/merchant_react.json. Own tables (in game.db, beside trade's; not mirrored to TRADE.md: a lost mood is harmless).
Twin: rust/src/social/merchant.rs (data/merchant_react_vectors.json). Self-check: `python -m rpgtui.social.merchant` (--regen).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from . import crew, trade
from ..world import needs
from ..games.boardgames import fnv

DATA = Path(__file__).parent.parent / "data"
R = json.loads((DATA / "merchant_react.json").read_text(encoding="utf-8"))
LINES = json.loads((DATA / "merchant_lines.json").read_text(encoding="utf-8"))["personalities"]
SCHEMA = (
    "CREATE TABLE IF NOT EXISTS merchant_mood (merchant TEXT PRIMARY KEY, persona TEXT, n INTEGER, seen INTEGER, "
    "hope TEXT, hope_price INTEGER, hope_day INTEGER, last_sit TEXT, last_day INTEGER, last_ware TEXT)",
    "CREATE TABLE IF NOT EXISTS merchant_line (merchant TEXT, situation TEXT, idx INTEGER, PRIMARY KEY (merchant, situation))",
)
MOOD = ("persona", "n", "seen", "hope", "hope_price", "hope_day", "last_sit", "last_day", "last_ware")


# ---------------------------------------------------------------- pure parts (the vectors pin these)

def _words(text: str) -> set[str]:
    return set(re.split(r"[^a-z0-9]+", (text or "").lower())) - {""}


def personality(mid: str, name: str, card: str, rank: int) -> str:
    """The merchant's own name first, then its card's words (cue table); else shrewd = sly; else a seed."""
    for text in (name, card):
        ws = _words(text)
        for p in R["personalities"]:
            if ws & set(R["cues"][p]):
                return p
    if rank >= R["sly_rank"]:
        return "sly"
    return R["personalities"][fnv(mid) % len(R["personalities"])]


def situation(x: dict) -> str | None:
    """The situation from the numbers (x: kind + what that kind needs). None = no reaction (a plain browse)."""
    k, u = x["kind"], R["units"]
    if k == "greet":
        c = x.get("coins")
        if x.get("remembered"):
            return "return_visit"
        if c is None:
            return "greet"
        return "greet_rich" if c >= u["rich"] * x["unit"] else "greet_poor" if c < u["poor"] * x["unit"] else "greet"
    if k == "browse":
        return "browse_expensive" if x["pricey"] else None
    if k == "sell":   # ui-merchant-skilltree-design.md: the hero sells to the merchant (trade.sell)
        return "sell"
    if k == "buy":
        purse, hope = x.get("purse"), x.get("hope_price")
        if x["qty"] >= R["bulk_qty"]:
            return "bulk"
        if x["grade"] in R["big_grades"] or (purse is not None and purse > 0 and x["total"] * 100 >= purse * R["big_purse_pct"]):
            return "big_buy"
        if hope is not None and hope > 0 and x["total"] * 100 <= hope * R["cheap_pct"]:
            return "cheap_after_hope"
        return "buy"
    if k == "haggle":
        if x["soured"]:
            return "haggle_soured"
        if x["new"] < x["old"]:
            return "haggle_big_win" if (x["asking"] - x["new"]) * 100 >= x["asking"] * R["big_win_pct"] else "haggle_win"
        return "haggle_hold"
    return "cant_afford" if k == "cant_afford" else None


def pick(key: str, size: int, last: int) -> int:
    """Seeded index into a pool of `size`; never `last` again when there is another line."""
    i = fnv(key) % size
    return (i + 1) % size if i == last and size > 1 else i


def render(key: str, name: str, sit: str, persona: str, band: str, line: str, vals: dict) -> dict:
    """Fill the placeholders ({hero} by standing band), capitalise, add the band's tone."""
    addr = R["address"][band]
    v = {**vals, "hero": addr[fnv(key + "|hero") % len(addr)], "name": name}
    for k, x in v.items():
        line = line.replace("{" + k + "}", str(x))
    line = line[:1].upper() + line[1:]
    tones = R["tones"][band]
    pre, post = tones[fnv(key + "|tone") % len(tones)]
    post = "" if sit in R["no_post"] else post
    speech = R["speech"].replace("{pre}", pre).replace("{line}", line).replace("{post}", post)
    text = R["text"].replace("{name}", name).replace("{speech}", speech)
    fact = R["fact"]
    for k, x in (("name", name), ("personality", persona), ("band", band), ("situation", sit.replace("_", " ")),
                 ("speech", speech)):
        fact = fact.replace("{" + k + "}", x)
    return {"situation": sit, "personality": persona, "band": band, "line": line, "speech": speech, "text": text,
            "note": R["note"].replace("{text}", text), "fact": fact}


# ---------------------------------------------------------------- the save

def _db(root):
    save = trade._db(root)
    if save is not None:
        with save.lock:
            for s in SCHEMA:
                save.con.execute(s)
    return save


def _mood(save, mid: str) -> dict:
    r = trade._q(save, f"SELECT {', '.join(MOOD)} FROM merchant_mood WHERE merchant=?", (mid,))
    return dict(zip(MOOD, r[0])) if r else dict(zip(MOOD, (None, 0, None, "", 0, None, "", None, "")))


def react(root, mid: str, ev: dict, now: int | None = None) -> dict | None:
    """One merchant moment. ev = {kind: greet | browse | buy | haggle | cant_afford, ware?, qty?, total?, old?, new?,
    soured?}. -> {merchant, name, situation, personality, band, recall, index, line, speech, text, note, fact} or None
    (no merchant / a plain browse). Writes the merchant's mood (inside the caller's transaction, if any)."""
    save = _db(root)
    m = trade._merchant(save, mid) if save else None
    if not m:
        return None
    day = trade._day(root, now)
    key, coins = needs._coins(needs._st(root))
    unit = trade._base(save, m["place"], "food", 0)
    mo = _mood(save, mid)
    persona = mo["persona"] or personality(mid, m["name"], crew.cards(root).get(mid, ""), m["rank"])
    kind, ware = ev["kind"], str(ev.get("ware") or "")
    w = next((x for x in trade.stock(root, mid, now) if x["name"].lower() == ware.lower()), None) if ware else None
    pricey = w is not None and (w["grade"] in R["big_grades"] or w["price"] >= R["units"]["pricey"] * unit)
    hope_ok = mo["hope_day"] == day and bool(mo["hope"]) and mo["hope"].lower() != ware.lower()
    sit = situation({"kind": kind, "coins": coins, "unit": unit, "pricey": pricey,
                     "remembered": mo["seen"] is not None and mo["seen"] < day,
                     "qty": ev.get("qty", 1), "total": ev.get("total", 0), "grade": w["grade"] if w else "",
                     "purse": coins, "hope_price": mo["hope_price"] if hope_ok else None,
                     "asking": w["price"] if w else 0, "old": ev.get("old", 0), "new": ev.get("new", 0),
                     "soured": bool(ev.get("soured"))})
    if kind in ("browse", "haggle") and pricey:   # the expensive look this visit (cheap_after_hope's {hope})
        mo.update(hope=w["name"], hope_price=w["price"], hope_day=day)
    out = None
    if sit:
        recall = mo["last_sit"] if sit == "return_visit" and mo["last_sit"] in R["memory"] else ""
        pool, lkey = (R["memory"][recall], "mem:" + recall) if recall else (LINES[persona][sit], sit)
        last = trade._q(save, "SELECT idx FROM merchant_line WHERE merchant=? AND situation=?", (mid, lkey))
        seed = f"{mid}|{day}|{sit}|{mo['n']}"
        i = pick(seed, len(pool), last[0][0] if last else -1)
        name = w["name"] if w else ware
        band = R["bands"][trade.standing(root, m["faction"])[1]]
        from . import appearance   # appearance-dress.md: the merchant's first look at the hero shifts the tone a band
        band, look = appearance.merchant_band(band, mid, root)
        out = {"merchant": mid, "name": m["name"], "recall": recall, "index": i, **render(
            seed, m["name"], sit, persona, band, pool[i],
            {"ware": mo["last_ware"] if recall else name, "coin": key or trade._coin(save), "total": ev.get("total", 0),
             "qty": ev.get("qty", 1), "hope": mo["hope"] if hope_ok else ""})}
        out["fact"] += look
        trade._x(save, "INSERT OR REPLACE INTO merchant_line(merchant, situation, idx) VALUES (?,?,?)", (mid, lkey, i))
        mo.update(n=mo["n"] + 1, seen=day)
        if sit in R["impress"]:
            mo.update(last_sit=sit, last_day=day, last_ware=name)
        if kind == "buy":
            mo.update(hope="", hope_price=0, hope_day=None)
    mo["persona"] = persona
    trade._x(save, f"INSERT OR REPLACE INTO merchant_mood(merchant, {', '.join(MOOD)}) VALUES (?{',?' * len(MOOD)})",
             (mid, *(mo[k] for k in MOOD)))
    return out


# ---------------------------------------------------------------- self-check (parity vectors)

VEC = DATA / "merchant_react_vectors.json"


def _scenario(v: dict) -> list:
    """Run the vectors' steps on trade's vector world (Hilda, Grub); returns what the Rust twin must reproduce."""
    from ..core import store
    from ..world import world
    tv = json.loads(trade.VEC.read_text(encoding="utf-8"))
    sc, got = tv["scenario"], []
    with store.tempdir() as d:
        save = store.Save.open(Path(d) / "vale")
        root = save.root
        assert world.store_world(save, tv["world"]) == []
        for name, text in sc["files"].items():
            (root / name).write_text(text, encoding="utf-8")
        (root / "NPCS.md").write_text(v["npcs"], encoding="utf-8")
        assert all(trade.add_merchant(root, m, sc["now"]) == [] for m in sc["merchants"])
        for at, mid, ev, res in v["steps"]:
            if res is not None:   # the hero's purse for this step
                st = (root / "STATE.md").read_text(encoding="utf-8")
                st = re.sub(r"\| resources \|[^\n]*", f"| resources | {res} |", st)
                (root / "STATE.md").write_text(st, encoding="utf-8")
            if ev["kind"] == "shift":
                trade.shift(root, ev["faction"], ev["reaction"], sc["now"] + at)
                continue
            got.append(react(root, mid, ev, sc["now"] + at))
        save.close()
    return json.loads(json.dumps(got))


def check(regen: bool = False) -> None:
    v = json.loads(VEC.read_text(encoding="utf-8"))
    for p, ls in LINES.items():   # the data: every situation for every personality, only known placeholders
        assert p in R["personalities"] and set(ls) == set(LINES["jovial"]) and len(ls) == 15, p
        for sit, pool in ls.items():
            assert len(pool) >= 30 and not set(re.findall(r"\{(\w+)\}", " ".join(pool))) - {
                "hero", "ware", "coin", "total", "qty", "hope", "name"}, (p, sit)
    assert set(R["memory"]) <= set(R["impress"]) and set(R["bands"].values()) == set(R["tones"]) == set(R["address"])
    got = {"personality": [personality(*c) for c, _ in v["personality"]],
           "situation": [situation(c) for c, _ in v["situation"]],
           "pick": [pick(*c) for c, _ in v["pick"]],
           "scenario": _scenario(v)}
    if regen:
        for k in ("personality", "situation", "pick"):
            v[k] = [[c, g] for (c, _), g in zip(v[k], got[k])]
        v["want"] = got["scenario"]
        VEC.write_text(json.dumps(v, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print("merchant vectors regenerated")
        return
    for k in ("personality", "situation", "pick"):
        assert got[k] == [w for _, w in v[k]], (k, got[k])
    assert got["scenario"] == v["want"], [(g, w) for g, w in zip(got["scenario"], v["want"]) if g != w][:1]
    sits = [r["situation"] for r in got["scenario"] if r]
    assert {"greet", "browse_expensive", "cheap_after_hope", "bulk", "big_buy", "haggle_big_win", "haggle_win",
            "haggle_hold", "haggle_soured", "cant_afford", "return_visit", "greet_rich", "greet_poor"} <= set(sits), sits
    assert any(r and r["recall"] for r in got["scenario"]), "a remembered impression voiced"
    print("merchant check ok")


if __name__ == "__main__":
    check("--regen" in sys.argv)
