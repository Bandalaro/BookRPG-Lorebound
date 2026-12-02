"""Hero appearance + dress codes (docs/features/appearance-dress.md). No AI: code reads what the hero WEARS (equipped
items + the LOOK.md hero part names), the finish (lpc_look grade ladder), condition (torn gear, wounds, grime from
needs) and visible signals (a weapon at hand, armour, holy symbols, cyberware, marks), then the place's dress code
(venue words in the place kind / name, the genre lens can re-skin what a venue expects) -> a fit score -2..+2:

  presence checks   situation.assess adds -score (bounded inside situation's cap; intimidation never worse than 0)
  prices            trade.stock: -score * price_per_fit %, + stand_out_pct when the hero's finery stands out
  first impressions per present NPC by MBTI weight (CODE FACTS) and the merchant's tone band (merchant.react)
  access            a gated venue at score <= gate_at: guards may refuse; the line names the ways in (never a block)

Old saves / nothing worn / a place with no dress code: neutral (no line, no shift). Tuning + words: data/appearance.json.
Twin: rust/src/social/appearance.rs (data/appearance_vectors.json). Self-check: `python -m rpgtui.social.appearance` (--regen).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

DATA = Path(__file__).parent.parent / "data"
D = json.loads((DATA / "appearance.json").read_text(encoding="utf-8"))
VEC = DATA / "appearance_vectors.json"
T = D["text"]


def _t(text: str) -> str:
    return " " + " ".join(re.findall(r"[a-z0-9]+", (text or "").lower())) + " "


def _has(toks: str, words) -> str:
    """The first word / phrase of `words` in the token string, else ''."""
    return next((w for w in words if f" {w} " in toks), "")


def _fill(s: str, v: dict) -> str:
    for k, x in v.items():
        s = s.replace("{" + k + "}", str(x))
    return s


def _sgn(n: int) -> str:
    return f"{n:+d}"


# ---------------------------------------------------------------- the profile (what the hero wears)

def worn(root) -> list[dict]:
    """Equipped items: [{name, kind, slot, rarity, upgrade, durability}] (CHARACTER.md + LOOT.md)."""
    from ..items import charsheet, loot
    lr = loot.loot_rows(root)
    out = []
    for it in charsheet.parse(root)["items"]:
        if it["slot"] in charsheet.SLOTS:
            row = lr.get(it["item"].lower()) or {}
            out.append({"name": it["item"], "kind": it["kind"], "slot": it["slot"], "rarity": row.get("rarity"),
                        "upgrade": row.get("upgrade", 0), "durability": row.get("durability")})
    return out


def look_parts(root) -> list[str]:
    """The hero's LOOK.md part names ('torso_clothes_robe'), set in /look or from a picture."""
    from ..art import lpc_look
    return [r["item"] for r in lpc_look.load(root).get("hero", {}).values() if r.get("item") not in ("", "-", "none")]


def build(items: list[dict], parts: list[str], grime: int = 0, wounded: bool = False) -> dict | None:
    """Pure: worn items + LOOK part names + grime (0..100) + wounded -> the appearance profile, None = nothing worn."""
    from ..art import lpc_look
    from ..world import needs
    if not items and not parts:
        return None
    wslots = D["weapon_slots"]
    texts = [_t(f"{i['name']} {i.get('kind') or ''}") for i in items] + [_t(p.replace("_", " ")) for p in parts]
    styles = [s for s in D["style_order"] if any(_has(x, D["styles"][s]) for x in texts)] or [D["default_style"]]
    clothes = [i for i in items if i.get("slot") not in wslots and i.get("kind") != "weapon"]
    q = max([lpc_look.finish_step(i) for i in clothes] or [0])
    if "ragged" in styles:
        q = 0
    cond = []
    if any(i.get("durability") and i["durability"][0] * 100 <= i["durability"][1] * D["torn_pct"] for i in items):
        cond.append("torn")
    if wounded:
        cond.append("bloodied")
    gs = needs.grime_stage(grime)
    if gs:
        cond.append(needs.D["grime"]["stages"][gs][1])
    weapon = next((i["name"] for i in items if i.get("slot") in wslots and i.get("kind") == "weapon"), "")
    sig = [f"{weapon} at hand"] if weapon else []
    if any(i.get("slot") == "armor" or i.get("kind") == "armor" for i in items):
        sig.append("armoured")
    sig += [s for s in D["signal_order"] if any(_has(x, D["signals"][s]) for x in texts)]
    disguised = any(_has(x, D["disguise_words"]) for x in texts)
    return {"styles": styles, "quality": q, "condition": cond, "grime": grime, "grime_stage": gs, "signals": sig,
            "armed": bool(weapon), "disguised": disguised}


def _with(items: list[dict], extra: dict | None) -> list[dict]:
    """A try-on ware takes the place of the worn item of its kind (an outfit for the outfit, a blade for the blade)."""
    if not extra:
        return items
    k = extra.get("kind") or ""
    slot = "main-hand" if k == "weapon" else "armor" if k == "armor" else "body"
    return [i for i in items if (i.get("kind") or "") != k] + [{**extra, "slot": slot, "durability": None}]


def profile(root, extra: dict | None = None, parts: list[str] | None = None) -> dict | None:
    """The hero's appearance now (extra = a ware tried on; parts = /look rows not saved yet)."""
    from ..world import needs
    from . import situation
    from ..core.store import P
    root = P(root)
    st = needs._st(root)
    w = situation.wounds(st) if st else None
    p = build(_with(worn(root), extra), look_parts(root) if parts is None else parts, needs.grime(root),
              bool(w and w["n"]))
    if p:   # learning-items.md marks(): body marks are always visible signals
        p["signals"] += [m["name"] for m in _marks(root) if m["name"] and m["name"] not in p["signals"]]
        from ..power import mutations   # body-mutations.md: the parts others can see (clothing hides concealable ones)
        texts = [f"{i['name']} {i.get('kind') or ''}" for i in _with(worn(root), extra)] + \
            [x.replace("_", " ") for x in (look_parts(root) if parts is None else parts)]
        p["signals"] += [n for n in mutations.visible(root, texts) if n not in p["signals"]]
    return p


def _marks(root) -> list[dict]:
    from ..power import learning
    try:
        return learning.marks(root)
    except Exception:   # noqa: BLE001 — a save without the learning ledger: no marks
        return []


def mark_mod(root, npc: str, terms: list[str]) -> dict | None:
    """situation.assess: on a presence check, a body mark whose group the NPC's card or this place names (gang ink in
    gang territory) reads as one of theirs: -1 (+ = harder), inside situation's cap. None = no such mark."""
    if not terms or not _has(_t(" ".join(terms)), D["presence_words"]):
        return None
    mk = [m for m in _marks(root) if m["group"]]
    kin = _kin_parts(root)
    if not mk and not kin:
        return None
    from . import crew, situation
    text = _t((crew.cards(root).get(situation._key(npc), "") if npc else "") + " " + place_text(root))
    m = next((m for m in mk if f" {_t(m['group']).strip()} " in text), None)
    if m:
        return {"key": "mark", "shift": -1, "why": _fill(T["mark_kin"], {"mark": m["name"], "group": m["group"], "n": "-1"}),
                "play": ""}
    # body-mutations.md: a visible part (or the new species) the NPC / place shares reads as kin: -1, same seam
    k = next(((nm, w) for nm, ws in kin for w in ws if f" {_t(w).strip()} " in text), None)
    return {"key": "mark", "shift": -1, "why": _fill(T["mutation_kin"], {"mark": k[0], "group": k[1], "n": "-1"}),
            "play": ""} if k else None


def _kin_parts(root) -> list[tuple[str, list[str]]]:
    """[(name, kin words)] of the hero's visible mutations (part id + species); [] = none / no ledger."""
    from ..power import mutations
    try:
        p = profile(root)
        sig = set(p["signals"]) if p else set()
        out = [(r["name"], [r["part"].replace("_", " ")]) for r in mutations.active(root) if r["name"] in sig]
        sp = mutations.look_words(root)["species"]
        return out + ([(sp, [sp])] if sp else [])
    except Exception:   # noqa: BLE001 — a half-built save: no kin reading
        return []


# ---------------------------------------------------------------- the dress code (where the hero is)

def venue_of(text: str) -> str:
    """A place text -> the venue key (first in venue_order whose words it has), '' = no dress code."""
    x = _t(text)
    return next((v for v in D["venue_order"] if _has(x, D["venues"][v]["words"])), "")


def place_text(root) -> str:
    from ..world import needs
    from ..core.store import P
    root = P(root)
    st = needs._st(root)
    return needs._place_text(root, st) if st else ""


def _lens(root) -> str:
    try:
        from ..power import power
        return power.profile_of(root).get("lens") or ""
    except Exception:   # noqa: BLE001 — no CAMPAIGN.md: no lens
        return ""


def score(p: dict, venue: str, lens: str = "") -> dict:
    """Pure: profile x venue -> {venue, label, expects, score (-2..+2), why[], gate, stand_out, price_pct}."""
    v = D["venues"][venue]
    expects = D["lens"].get(lens, {}).get(venue, v["expects"])
    s, why = 0, []
    hit = next((x for x in p["styles"] if x in expects), "")
    bad = next((x for x in p["styles"] if x in v["frowns"]), "")
    if hit:
        s, why = s + 1, why + [f"{hit} fits"]
    elif bad:
        s, why = s - 1, why + [f"{bad} is frowned on"]
    q, stand = p["quality"], False
    if q < v["min"]:
        s, why = s - (2 if v["min"] - q >= 2 else 1), why + ["below the expected finish"]
    elif v["max"] is not None and q > v["max"]:
        s, why, stand = s - 1, why + ["finery stands out"], True
    elif v["min"] >= 2 and q > v["min"]:
        s, why = s + 1, why + ["fine finish"]
    if v["clean"] and (p["grime_stage"] >= 2 or "torn" in p["condition"] or "bloodied" in p["condition"]):
        s, why = s - 1, why + ["unkempt"]
    if v["arms"] and p["armed"]:
        s, why = s - 1, why + ["armed"]
    s = max(-2, min(2, s))
    return {"venue": venue, "label": v["label"], "expects": expects, "score": s, "why": why,
            "gate": bool(v["gate"]) and s <= D["gate_at"], "stand_out": stand,
            "price_pct": -s * D["price_per_fit"] + (D["stand_out_pct"] if stand else 0),
            "blend": v["max"] is not None and s > 0}


def fit(root, extra: dict | None = None, parts: list[str] | None = None) -> dict | None:
    """profile + score at the hero's place; None = nothing worn or no dress code here (neutral)."""
    p = profile(root, extra, parts)
    v = venue_of(place_text(root)) if p else ""
    return {**score(p, v, _lens(root)), "profile": p} if v else None


def desc(p: dict) -> str:
    """'noble, fine, grimy, bloodied, Longsword at hand'."""
    qw = [D["quality_words"][p["quality"]]] if p["quality"] else []
    return ", ".join(p["styles"][:2] + qw + p["condition"] + p["signals"])


def line(f: dict) -> str:
    extra = ""
    if f["gate"]:
        extra += T["gate"]
    if f["stand_out"]:
        extra += _fill(T["stand_out"], {"pct": f"{f['price_pct']:+d}%"})
    elif f["price_pct"]:
        extra += _fill(T["price"], {"pct": f"{f['price_pct']:+d}%"})
    if f["blend"]:
        extra += T["blend"]
    if f["profile"]["disguised"]:
        extra += T["disguise"]
    return _fill(T["line"], {"desc": desc(f["profile"]), "venue": f["label"], "expects": " / ".join(f["expects"]),
                             "score": _sgn(f["score"]), "extra": extra})


# ---------------------------------------------------------------- effects

def presence_shift(f: dict | None, terms: list[str]) -> int:
    """The situation shift (+ = harder) for a check of these skill terms: -score on presence checks; intimidation is
    never worse than 0 (-1 when armed or bloodied); 0 for every other check."""
    if not f or not terms:
        return 0
    x = _t(" ".join(terms))
    if _has(x, D["intimidate_words"]):
        p = f["profile"]
        return -1 if p["armed"] or "bloodied" in p["condition"] else -max(f["score"], 0)
    return -f["score"] if _has(x, D["presence_words"]) else 0


def why(f: dict, n: int) -> str:
    return _fill(T["why"], {"n": _sgn(n), "desc": desc(f["profile"]), "venue": f["label"]})


def impression(sc: int, mbti: str) -> int:
    """A fit score -> one NPC's first impression (-2..+2): heavy types move a step further from 0, light a step in."""
    if not sc:
        return 0
    d = 1 if sc > 0 else -1
    if mbti in D["mbti"]["heavy"]:
        return max(-2, min(2, sc + d))
    if mbti in D["mbti"]["light"]:
        return sc - d
    return sc


def word(n: int) -> str:
    return D["impressions"][str(n)]


def price_pct(root) -> int:
    """trade.stock: the % the hero's look moves an asking price here (0 = neutral)."""
    try:
        f = fit(root)
    except Exception:   # noqa: BLE001 — a half-built save: prices stay neutral
        return 0
    return f["price_pct"] if f else 0


def merchant_band(band: str, mid: str, root, f: dict | None = None) -> tuple[str, str]:
    """merchant.react: (band, fact tail) after the merchant's first look at the hero (by its card's MBTI)."""
    from . import crew
    f = f if f is not None else fit(root)
    if not f:
        return band, ""
    imp = impression(f["score"], crew.type_of(crew.cards(root).get(mid, "")))
    bands = D["merchant_bands"]
    sh = 1 if imp >= 2 else -1 if imp <= -1 else 0
    if not sh or band not in bands:
        return band, ""
    return bands[max(0, min(len(bands) - 1, bands.index(band) + sh))], _fill(T["merchant"], {"word": word(imp)})


def facts_lines(root, f: dict | None = None, present: list[str] | None = None) -> str:
    """CODE FACTS (via situation.facts_lines): the appearance line + the present NPCs' first looks."""
    from . import crew, situation
    f = f if f is not None else fit(root)
    if not f:
        return ""
    out = [line(f)]
    cards = crew.cards(root)
    firsts = []
    for x in present or []:
        k = situation._key(x)
        ty = crew.type_of(cards.get(k, ""))
        imp = impression(f["score"], ty) if ty else 0
        if imp:
            firsts.append(_fill(T["first_item"], {"name": situation.name_of(k), "type": ty, "word": word(imp)}))
    if firsts:
        out.append(_fill(T["first"], {"list": ", ".join(firsts[:D["max_impressions"]])}))
    return "\n".join(out)


def try_note(root, item: dict) -> str:
    """The wardrobe: 'the court: +1 (now -1)' for a ware tried on here; '' where no dress code applies."""
    try:
        now, w = fit(root), fit(root, extra=item)
    except Exception:   # noqa: BLE001
        return ""
    if not w:
        return ""
    return _fill(T["try"], {"venue": w["label"], "with": _sgn(w["score"]), "now": _sgn(now["score"]) if now else "+0"})


def look_note(root, parts: list[str]) -> str:
    """/look: 'the court: +1' for the rows being edited."""
    try:
        f = fit(root, parts=parts)
    except Exception:   # noqa: BLE001
        return ""
    return f"{f['label']}: {_sgn(f['score'])}" if f else ""


def short(root) -> str:
    """The inventory header: 'Look: noble, fine · the court +1' ('' = neutral)."""
    try:
        f = fit(root)
    except Exception:   # noqa: BLE001
        return ""
    return f"Look: {desc(f['profile'])} · {f['label']} {_sgn(f['score'])}" if f else ""


# ---------------------------------------------------------------- self-check (parity vectors)

def _run(v: dict) -> list:
    from ..core import store
    out = []
    for case in v["cases"]:
        with store.tempdir() as d:
            root = Path(d) / "camp"
            for rel, text in case["files"].items():
                p = root / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(text.encode("utf-8"))
            f = fit(root, case.get("extra"))
            terms = case.get("terms", [])
            out.append({"name": case["name"], "profile": profile(root, case.get("extra")),
                        "venue": venue_of(place_text(root)), "fit": {k: x for k, x in (f or {}).items() if k != "profile"},
                        "shift": presence_shift(f, terms), "facts": facts_lines(root, None, case.get("present", [])),
                        "try": try_note(root, case["extra"]) if case.get("extra") else "", "short": short(root),
                        "price": price_pct(root)})
    return json.loads(json.dumps(out))


def check(regen: bool = False) -> None:
    for s in D["style_order"]:
        assert s in D["styles"], s
    for v in D["venue_order"]:
        assert set(D["venues"][v]["expects"]) | set(D["venues"][v]["frowns"]) <= set(D["styles"]), v
    assert venue_of("palace The Gilded Court") == "court" and venue_of("market Black Market") == "black_market"
    assert venue_of("forest Old Wood") == "" and venue_of("street The Rookery") == "slum"
    rag = build([{"name": "Ragged Tunic", "kind": "outfit", "slot": "body"}], [], 70, True)
    silk = build([{"name": "Silk Doublet", "kind": "outfit", "slot": "body", "rarity": "epic"}], [])
    assert rag["styles"] == ["ragged", "common"] and rag["quality"] == 0 and "bloodied" in rag["condition"], rag
    assert score(rag, "court")["score"] == -2 and score(rag, "court")["gate"], score(rag, "court")
    assert score(rag, "slum")["score"] == 1 and score(rag, "slum")["blend"]
    assert score(silk, "court")["score"] == 2 and score(silk, "slum")["stand_out"] and score(silk, "slum")["price_pct"] == 10
    assert impression(1, "ESTJ") == 2 and impression(-1, "INTP") == 0 and impression(-2, "ENFP") == -2
    from ..world import needs   # grime: rises by place, telescopes, a clean old save gets no cell
    from ..core import store
    with store.tempdir() as d:
        root = Path(d)
        (root / "STATE.md").write_text("# STATE\n\n| field | value |\n|---|---|\n| position | deep forest |\n"
                                       "| tracks | hunger=0/100 |\n", encoding="utf-8")
        assert needs.grime_tick(root, 0, 0) == 0 and "grime" not in (root / "STATE.md").read_text(encoding="utf-8")
        assert needs.grime_tick(root, 0, 90) == 3 and needs.grime_tick(root, 90, 600) == 20 and needs.grime(root) == 20
        assert [needs.grime_stage(x) for x in (0, 29, 30, 60, 100)] == [0, 0, 1, 2, 3]
    v = json.loads(VEC.read_text(encoding="utf-8"))
    got = _run(v)
    if regen:
        v["want"] = got
        VEC.write_text(json.dumps(v, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print("appearance vectors regenerated")
        return
    for g, w in zip(got, v["want"]):
        assert g == w, (g["name"], g, w)
    assert len(got) == len(v["want"])
    print(f"appearance check ok ({len(got)} cases)")


if __name__ == "__main__":
    check("--regen" in sys.argv)
