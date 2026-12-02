"""karma.py — KARMA: a code-kept moral track (docs/features/karma.md; power-system.md step 6). Twin: rust/src/social/karma.rs;
both read data/karma.json and are pinned by data/karma_vectors.json.

The AI tags a deed {op: karma, deed, kind: merit|sin, weight 1-5, why}; code clamps the weight by the deed's tier
(deed_tier_now: this commit's deeds, none = minor), writes a KARMA.md row (turn = provenance), and sums the rows with a slow
decay toward neutral into a band -3..+3. The word is the genre's (power_profiles.json lenses.<id>.karma: karma /
honor / sin / heat / alignment); no word = tracked but hidden and neutral: no effects, no gates. The player always
sees the band as a felt line (CODE FACTS + the /standing tab); every effect is a +-1 inside the +3 cap family.

  add(root, p)                      the op -> {ops, note} | {error}
  state(root)                       {word, score, band}
  tilt(root, kind)                  -1 / 0 / +1 ('luck' = seeded world rolls, 'tribulation' = the ascend tribulation)
  allows(root, req)                 a karma gate ('holy' / 'pure' / 'saintly' / 'dark' / 'demonic' / 'abyssal')
  first_impression(root, npc_type)  -1 / 0 / +1 (NF types feel it at band 1, others at band 3)
  facts_lines(root) / view_lines(root)   the CODE FACTS line / the /standing tab lines
Check: python -m rpgtui.social.karma   (--regen rewrites the vectors' expected values)
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
from pathlib import Path

from ..power import power, rewards
from ..core import records
from ..power.ascend import _read, table_rows
from ..core.engine_native import state_map
from ..core.store import P

DATA = Path(__file__).parent.parent / "data"
D = json.loads((DATA / "karma.json").read_text(encoding="utf-8"))
T = D["text"]
VECTORS = DATA / "karma_vectors.json"
MBTI = re.compile(r"\b([EI][SN][TF][JP])\b")


def _fill(s: str, **v) -> str:
    for k, x in v.items():
        s = s.replace("{" + k + "}", str(x))
    return s


def _tn(s) -> int:
    """The number in a turn label ('T0042' / '42'), else 0."""
    d = "".join(ch for ch in str(s or "") if ch.isdigit())[:12]
    return int(d) if d else 0


# ---------------------------------------------------------------- pure (the vectors)

def word_for(lens: str, genre: str = "") -> str:
    """The genre's karma word: the lens profile's `karma`, else a `derive` keyword in the genre text, else ''."""
    if lens in power.L:
        return power.L[lens].get("karma", "")
    k = power.key(genre)
    return next((w for kw, w in D["derive"] if kw in k), "")


def weight(asked, tier: str) -> int:
    """The AI's weight clamped to 1-5, then to the deed tier's cap (no deed this commit = minor)."""
    n = asked if isinstance(asked, int) and not isinstance(asked, bool) else 1
    return max(1, min(n, 5, D["cap"].get(tier, D["cap"][""])))


def score(rows: list, now: int) -> int:
    """Sum of the rows in order (merit +w, sin -w); between rows and up to `now` the score moves 1 toward 0 per
    decay_every turns."""
    s, prev, ev = 0, None, D["decay_every"]

    def decay(s, gap):
        k = max(0, gap) // ev
        return max(0, s - k) if s > 0 else min(0, s + k)
    for r in rows:
        t = _tn(r.get("turn"))
        if prev is not None:
            s = decay(s, t - prev)
        w = min(5, max(0, _tn(r.get("weight"))))
        s += w if r.get("kind") == "merit" else -w if r.get("kind") == "sin" else 0
        prev = t
    return decay(s, now - prev) if prev is not None else 0


def band(s: int) -> int:
    b = sum(abs(s) >= x for x in D["bands"])
    return b if s >= 0 else -b


def felt(word: str, b: int) -> str:
    return D["felt"][word][b + 3] if word in D["felt"] else ""


def gate(b: int, req: str) -> bool:
    need = dict(D["gates"]).get(str(req or "").strip().lower())
    return True if need is None else b >= need if need > 0 else b <= need


def tilt_of(b: int, kind: str) -> int:
    at = D["tilt_at"].get(kind, D["tilt_default"])
    return (b > 0) - (b < 0) if abs(b) >= at else 0


def impression_of(b: int, npc_type: str) -> int:
    m = MBTI.search(str(npc_type or "").upper())
    at = 1 if m and m.group(1) in D["sensitive"] else D["others_at"]
    return (b > 0) - (b < 0) if abs(b) >= at else 0


# ---------------------------------------------------------------- the campaign

def rows(root) -> list[dict]:
    return table_rows(_read(root, D["file"]), {"deed", "kind", "weight", "turn"})


def word(root) -> str:
    c = state_map(P(root), "CAMPAIGN.md") if (P(root) / "CAMPAIGN.md").is_file() else {}
    return word_for(power.profile_of(root)["lens"], f"{c.get('genre_lens', '')} {c.get('genre', '')}")


def state(root) -> dict:
    """{word, score, band}; band is what every effect reads (0 when the world has no word: hidden, neutral)."""
    w = word(root)
    s = score(rows(root), _tn(state_map(P(root)).get("last_turn")))
    return {"word": w, "score": s, "band": band(s) if w else 0}


def tilt(root, kind: str) -> int:
    """+-1 on a seeded roll's situational: kind 'luck' (road / night / stir events), 'tribulation' (ascend)."""
    return tilt_of(state(root)["band"], kind)


def allows(root, req: str) -> bool:
    """A karma gate on an item / skill: holy gear needs clean karma, demonic arts dark karma. No word = no gates."""
    st = state(root)
    return True if not st["word"] else gate(st["band"], req)


def first_impression(root, npc_type: str) -> int:
    """How an NPC of this type reads the hero at a first meeting: +1 / 0 / -1 (feeds a presence check's situational)."""
    return impression_of(state(root)["band"], npc_type)


def situation_mod(root, check: dict, npc: str) -> dict | None:
    """situation.assess: a presence check with an NPC the hero just met (no RELATIONSHIPS row) -> the NPC's
    first_impression as a shift (+ = harder) inside situation's cap; None = nothing felt."""
    from . import crew, fame, situation
    terms = " ".join(situation.skill_terms(str(check.get("capability_from", ""))))
    if not fame.shift_for("infamy", "legendary", True, terms):   # not a social / fear check
        return None
    st = state(root)
    k = situation._key(npc)
    imp = impression_of(st["band"], crew.type_of(crew.cards(root).get(k, ""))) if st["band"] else 0
    if not imp:
        return None
    return {"key": "karma", "shift": -imp, "play": "",
            "why": _fill(T["why_first"], name=situation.name_of(k), word=st["word"], n=f"{-imp:+d}")}


def deed_tier_now() -> str:
    """The highest tier among THIS commit's deeds ('' = none). Not rewards.current_tier: that also counts deeds still
    owed, so an old unpaid epic deed would widen every later karma cap (karma.md)."""
    ts = [rewards._ti(e["tier"]) for e in rewards.EVENTS if "tier" in e]
    return rewards.TIERS[max(ts)] if ts else ""


def add(root, p) -> dict:
    """The AI's {op: karma, deed, kind, weight, why} -> {ops: [the KARMA.md row], note} | {error}."""
    p = p if isinstance(p, dict) else {}
    deed = records._clean(str(p.get("deed") or ""))[:80]
    kind = str(p.get("kind") or "").strip().lower()
    asked = p.get("weight")
    if not deed or kind not in D["kinds"] or not isinstance(asked, int) or isinstance(asked, bool):
        return {"error": T["bad"]}
    tier = deed_tier_now()
    w, w0 = weight(asked, tier), max(1, min(asked, 5))
    wd = word(root)
    note = _fill(T["note"], word=wd or "karma", kind=kind, weight=w, deed=deed)
    if w < w0:
        note += _fill(T["capped"], asked=w0, tier=tier or "minor", cap=w)
    if not wd:
        note += T["hidden"]
    return {"ops": [{"op": "row", "file": D["file"], "create": D["head"], "why": "karma (code)", "values": {
        "deed": deed, "kind": kind, "weight": str(w), "why": records._clean(str(p.get("why") or ""))[:120]}}],
        "note": note}


def _effects(b: int) -> list[str]:
    out = [_fill(T[k], n=f"{tilt_of(b, k):+d}") for k in ("luck", "tribulation") if tilt_of(b, k)]
    if b:
        out.append(_fill(T["sense"], who=T["sense_all"] if abs(b) >= D["others_at"] else T["sense_few"]))
    g = [k for k, n in D["gates"] if gate(b, k) and (n > 0) == (b > 0) and b]
    if g:
        out.append(_fill(T["open"], gates=", ".join(g)))
    return out


def facts_lines(root) -> str:
    """The CODE FACTS line ('' when the world has no karma word: tracked, hidden, neutral)."""
    st = state(root)
    if not st["word"]:
        return ""
    e = _effects(st["band"])
    return _fill(T["fact"], WORD=st["word"].upper(), felt=felt(st["word"], st["band"]), band=f"{st['band']:+d}",
                 effects="; " + "; ".join(e) if e else "")


def view_lines(root) -> list[str]:
    """The /standing tab block: the felt line, its effects, the last 3 deeds ([] when hidden)."""
    st = state(root)
    if not st["word"]:
        return []
    out = [_fill(T["view_head"], WORD=st["word"].upper()), "   " + felt(st["word"], st["band"]).capitalize() + "."]
    out += ["   " + x for x in _effects(st["band"])]
    out += [_fill(T["view_row"], turn=r["turn"], kind=r["kind"], weight=r["weight"], deed=r["deed"])
            for r in rows(root)[-3:]]
    return out


# ---------------------------------------------------------------- self-check

def _cases() -> list[dict]:
    R = [{"kind": "sin", "weight": "4", "turn": "T0001"}, {"kind": "sin", "weight": "5", "turn": "T0002"},
         {"kind": "merit", "weight": "2", "turn": "T0040"}]
    return ([{"fn": "word_for", "args": [a, b]} for a, b in
             [("wuxia", ""), ("noir", ""), ("cozy", ""), ("", "a samurai drama"), ("", "space trucker"), ("", "Xianxia sect")]]
            + [{"fn": "weight", "args": [a, t]} for a, t in
               [(5, ""), (5, "minor"), (5, "major"), (5, "epic"), (5, "legendary"), (9, "legendary"), (0, "epic"),
                (True, "epic"), ("3", "major")]]
            + [{"fn": "score", "args": [r, n]} for r, n in
               [([], 10), (R[:2], 2), (R[:2], 31), (R[:2], 92), (R, 40), (R, 400), ([{"kind": "x", "weight": "3", "turn": "1"}], 1)]]
            + [{"fn": "band", "args": [s]} for s in (0, 2, 3, -3, 7, 8, -14, 15, 99, -99)]
            + [{"fn": "felt", "args": [w, b]} for w, b in [("karma", -2), ("heat", 3), ("honor", 0), ("", 1)]]
            + [{"fn": "gate", "args": [b, g]} for b, g in
               [(0, "holy"), (1, "holy"), (1, "pure"), (-1, "dark"), (-1, "demonic"), (-3, "Abyssal"), (2, "dark"),
                (0, "mithril")]]
            + [{"fn": "tilt_of", "args": [b, k]} for b, k in
               [(1, "luck"), (2, "luck"), (-3, "luck"), (1, "tribulation"), (-1, "tribulation"), (2, "other"), (0, "luck")]]
            + [{"fn": "impression_of", "args": [b, t]} for b, t in
               [(1, "INFP"), (1, "ISTJ"), (-2, "enfj"), (-2, "ESTP"), (3, "ISTJ (code T0012; missing)"), (-1, "")]])


def check(regen: bool = False) -> None:
    fns = {"word_for": word_for, "weight": weight, "score": score, "band": band, "felt": felt, "gate": gate,
           "tilt_of": tilt_of, "impression_of": impression_of}
    if regen:
        VECTORS.write_text(json.dumps({"cases": [dict(c, want=fns[c["fn"]](*c["args"])) for c in _cases()]},
                                      indent=1) + "\n", encoding="utf-8")
    cases = json.loads(VECTORS.read_text(encoding="utf-8"))["cases"]
    for c in cases:
        got = fns[c["fn"]](*c["args"])
        assert got == c["want"], (c, got)
    # spot asserts (fair: bounded, clamped, decays, hidden = neutral)
    assert weight(5, "minor") == 2 and weight(5, "legendary") == 5 and band(15) == 3 and band(-8) == -2
    assert score([{"kind": "sin", "weight": "3", "turn": "T0001"}], 61) == -1
    assert set(D["felt"]) >= {w for e in power.L.values() for w in [e.get("karma", "")] if w}
    assert all(len(v) == 7 for v in D["felt"].values())
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        (root / "CAMPAIGN.md").write_text("# Campaign\n\n| field | value |\n|---|---|\n| genre_lens | wuxia |\n",
                                          encoding="utf-8")
        (root / "STATE.md").write_text("| field | value |\n|---|---|\n| last_turn | 12 |\n", encoding="utf-8")
        assert state(root) == {"word": "karma", "score": 0, "band": 0} and facts_lines(root).startswith("- KARMA")
        r = add(root, {"deed": "cheated a poor | farmer", "kind": "sin", "weight": 5, "why": "his last coin"})
        assert r["ops"][0]["values"]["weight"] == "2" and "asked 5" in r["note"], r
        assert "error" in add(root, {"deed": "x", "kind": "evil", "weight": 2})
        (root / "KARMA.md").write_text("# KARMA" + D["head"] + "| burned the shrine | sin | 5 | x | T0010 |\n"
                                       "| sold out his master | sin | 4 | y | T0011 |\n", encoding="utf-8")
        st = state(root)
        assert st == {"word": "karma", "score": -9, "band": -2}, st
        assert tilt(root, "luck") == -1 and tilt(root, "tribulation") == -1 and not allows(root, "holy")
        assert allows(root, "demonic") and first_impression(root, "INFJ") == -1 and first_impression(root, "ESTJ") == 0
        assert "heavy" in facts_lines(root) and view_lines(root)[-1].endswith("sold out his master"), view_lines(root)
        # integration hooks: loot gates + first impressions in situation (Rust: karma::tests::karma_campaign)
        from ..items import loot
        (root / "LOOT.md").write_text("# LOOT\n" + loot.D["karma_head"] + "| Halo Blade | holy | T0001 |\n"
                                      "| Black Sutra | demonic | T0001 |\n", encoding="utf-8")
        assert "holy" in loot.karma_gate(root, "halo blade") and loot.karma_gate(root, "Black Sutra") == ""
        (root / "NPCS.md").write_text("# NPCS\n\n## npc:lin\n- type: INFJ\n\n## npc:bo\n- type: ESTJ\n", encoding="utf-8")
        m = situation_mod(root, {"capability_from": "persuasion 2"}, "Lin")
        assert m and m["shift"] == 1 and "Lin" in m["why"], m
        assert situation_mod(root, {"capability_from": "persuasion 2"}, "Bo") is None
        assert situation_mod(root, {"capability_from": "stealth 2"}, "Lin") is None
        # "just met": the first check with a carded NPC queues a neutral RELATIONSHIPS row; with a row she is met
        from . import situation as S
        op = S.first_meeting(root, {"actor": "hero", "opposed_by": "Lin"}, S.facts(root))
        assert op and op["values"] == {"source": "npc:lin", "target": "@protagonist", "trust": "0.00",
                                       "affection": "0.00"}, op
        assert S.first_meeting(root, {"actor": "hero", "opposed_by": "a stranger"}, S.facts(root)) is None
        (root / "RELATIONSHIPS.md").write_text("| source | target | trust | affection | turn |\n|---|---|---|---|---|\n"
                                               "| npc:lin | @protagonist | 0.00 | 0.00 | T0012 |\n", encoding="utf-8")
        assert S.first_meeting(root, {"actor": "hero", "opposed_by": "Lin"}, S.facts(root)) is None
        (root / "RELATIONSHIPS.md").unlink()
        # current_tier vs this commit: an owed old epic deed no longer widens the cap
        (root / "REWARDS.md").write_text("| deed | tier | state |\n|---|---|---|\n| old war | epic | owed |\n",
                                         encoding="utf-8")
        assert rewards.current_tier(root) == "epic" and deed_tier_now() == ""
        assert add(root, {"deed": "lied", "kind": "sin", "weight": 5})["ops"][0]["values"]["weight"] == "2"
        (root / "CAMPAIGN.md").write_text("| field | value |\n|---|---|\n| genre_lens | cozy |\n", encoding="utf-8")
        assert state(root)["band"] == 0 and facts_lines(root) == "" and view_lines(root) == [] and allows(root, "holy")
    print(f"karma: {len(cases)} vector cases ok")


if __name__ == "__main__":
    check("--regen" in sys.argv)
