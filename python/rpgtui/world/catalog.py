"""catalog.py — CLASS + MONSTER (bestiary) CATALOGUES (docs/features/class-bestiary-catalogues.md; power-system step 4b,
HANDOFF A phase 4). Twin: rust/src/world/catalog.rs; both read data/classes.json + data/bestiary.json and are pinned by
data/catalog_vectors.json.

AI LEADS, code supports: classes are a MENU (CLASS-01..03 unchanged: archetype text + 2-4 skills, rank by practice; the
AI may invent any archetype). Monsters are composed from skillatoms (traits via compose at the tier's rank = the same
envelope as a hero's skill: fair by construction); weaknesses = what react() CANCELS against the family's nature (the
counters are systematic); a weakness shows only once a hero-visible KNOWLEDGE row teaches it (codex unlock rules).

  class_for(lens, archetype)  -> reskinned class card | None     classes_for(lens) -> [cards] (New Game menu)
  class_text(card)            -> "Cultivator — Meditation, ..."   trial_classes(lens, test="") -> [cards] (sect tests)
  monster(family, role, tier, lens, seed=0) -> monster stat card | None    families_for(lens) -> [{id, name, native}]
  codex_entry(card)           -> a codex.add() proposal (kind beast; sections locked until the hero learns them)
  weakness_hint(card, rows) -> [{atom, status, turn, text}] the hero KNOWS
  facts_line(card, rows) / facts_lines(root, cards) -> the CODE FACTS bestiary line (not registered here)

Check: python -m rpgtui.world.catalog          (--regen rewrites the expected values in the vectors)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from . import codex
from ..power import power, rewards, skillatoms
from ..ui.hud import fnv1a32
from ..power.skillatoms import _key as key
from ..core.store import P   # a save root may be a VPath (game.db): Path() would drop it

DATA = Path(__file__).parent.parent / "data"
C = json.loads((DATA / "classes.json").read_text(encoding="utf-8"))
B = json.loads((DATA / "bestiary.json").read_text(encoding="utf-8"))
T = B["text"]


def _fill(s: str, v: dict) -> str:
    for k, x in v.items():
        s = s.replace("{" + k + "}", str(x))
    return s


def _resolve(lens) -> tuple[str, str, dict]:
    """Any lens id / genre text -> (lens id or '', reskin group or '', power profile)."""
    p = power.profile_for(str(lens or ""))
    g = C["groups"].get(p["lens"]) or next((C["words"][w] for w in key(str(lens or "")).split("-") if w in C["words"]), "")         or (C["tier_groups"].get(p["power"], "") if p["derived"] else "")
    return p["lens"], g, p


def _name(e: dict, lens: str, group: str) -> str:
    return e.get("lens", {}).get(lens) or e["reskins"].get(group) or e["name"]


# ---------------------------------------------------------------- classes

def _card(a: dict, lens: str, group: str) -> dict:
    n = _name(a, lens, group)
    c = {"id": a["id"], "name": n, "base": a["name"], "family": a["family"], "roles": list(a["roles"]),
         "atoms": skillatoms.validate(a["atoms"])["atoms"], "affinity": list(a["atoms"]), "skills": list(a["skills"]),
         "lens": lens, "group": group}
    c["text"] = class_text(c)
    c["proposal"] = {"archetype": n[:40], "skills": list(a["skills"][:4])}   # = loot.set_class input (CLASS-01)
    return c


def own_label() -> str:
    """The New Game pick's "Your own" label (no catalogue class: the player types a role, the GM shapes it)."""
    return C["own"]


def class_text(card: dict) -> str:
    return _fill(C["text"]["class"], {"name": card["name"], "skills": ", ".join(card["skills"])})


def classes_for(lens) -> list[dict]:
    """Every archetype as it reads in this lens (catalogue order)."""
    ln, g, _p = _resolve(lens)
    return [_card(a, ln, g) for a in C["archetypes"]]


def class_for(lens, archetype) -> dict | None:
    """One archetype by id, base name or any of its names (case / punctuation free), reskinned for the lens."""
    k = key(archetype)
    ln, g, _p = _resolve(lens)
    for a in C["archetypes"]:
        if k in [a["id"], key(a["name"])] + [key(x) for x in a["reskins"].values()] + [key(x) for x in a.get("lens", {}).values()]:
            return _card(a, ln, g)
    return None


def trial_classes(lens, test: str = "") -> list[dict]:
    """THE SECT-TEST HOOK (trials agent): the archetypes an institution of this lens can grant. Institution words come
    from `test` (e.g. 'inner-disciple trial') or, when empty, the lens's power-profile tests; each keyword hit adds
    its families (classes.json institutions). No hit -> every archetype (a menu, never a gate)."""
    _ln, _g, p = _resolve(lens)
    words = key(test or " ".join(p["tests"])).split("-")
    fams = [f for kw, fs in C["institutions"] if kw in words for f in fs]
    cards = classes_for(lens)
    return [c for c in cards if c["family"] in fams] if fams else cards


# ---------------------------------------------------------------- bestiary

FAMILY = {f["id"]: f for f in B["families"]}
P_ = skillatoms.D["powers"]


def _nature(f: dict, seed) -> list[str]:
    nat = list(f["nature"])
    if f.get("pick"):
        nat[0] = f["pick"][fnv1a32(f"{seed}|{f['id']}|pick".encode()) % len(f["pick"])]
    return nat


def _weak(nature: list[str]) -> list[tuple[str, str]]:
    """(weakness id, the nature id it cancels): cancel-row atoms in reaction-table order that react() CANCELS."""
    cand = []
    for x, y, r in skillatoms.D["reactions"]:
        if r == "cancel":
            cand += [a for a in (x, y) if a not in cand and a not in nature and a not in B["skip_weak"]]
    out = []
    for c in cand:   # one nature atom at a time: validate's axis limits never hide a nature atom
        n = next((n for n in nature if skillatoms.react([c], [n])["result"] == "cancel"), None)
        if n:
            out.append((c, n))
    return out[:B["max_weak"]]


def _comp(atoms: list[str], rank: int) -> dict:
    c = skillatoms.compose(atoms, rank)
    return {"atoms": c["atoms"], "id": c["id"], "line": c["line"]}


def monster(family: str, role: str, tier: str, lens, seed=0) -> dict | None:
    """A seeded monster stat card: family x role x tier in this lens. None for an unknown family / role / tier. The
    AI names and narrates the specimen; code holds tier, traits, weak / resist, health, cap, size, hunt tier."""
    f, ro, ti = FAMILY.get(family), B["roles"].get(role), B["tiers"].get(tier)
    if not (f and ro and ti):
        return None
    ln, g, p = _resolve(lens)
    nat = _nature(f, seed)
    natc = [a for n in nat for a in skillatoms.validate([n])["atoms"][:1]]
    rank = ti["rank"]
    mod = [ro["mod"]] if rank >= B["mod_rank"] else []
    el = [a.partition(":")[2] for a in natc if a.startswith("element:")]
    traits = [dict(name="attack", **_comp(ro["atoms"] + el[:1] + mod, rank))]
    if ti["traits"] >= 2:
        traits.append(dict(name="ward", **_comp(["ward"] + nat + ["self", "passive"], rank)))
    if ti["traits"] >= 3:
        traits.append(dict(name="signature", **_comp(ro["atoms"][:2] + nat + ["area", "ranged"] + mod, rank)))
    pw = skillatoms.power(natc + [a for t in traits for a in t["atoms"]])
    sc = skillatoms.D["scale"]["tiers"][p["power"]]
    weak = _weak(nat)
    named = bool(ti.get("named") or ro.get("named"))
    native = P_.index(pw) <= P_.index(p["power"])
    h = fnv1a32(f"{seed}|{family}|{role}|{tier}|{ln}".encode())
    fam_name = _name(f, ln, g)
    return {"id": f"mon:{family}-{role}-{tier}-{h:08x}", "family": family, "role": role, "tier": tier, "lens": ln,
            "group": g, "name": _fill(T["name"], {"family": fam_name, "role": ro["name"]}), "family_name": fam_name,
            "nature": natc, "traits": traits, "weak": [w for w, _n in weak], "cancels": [n for _w, n in weak],
            "resist": el, "health": max(1, ti["health"] * ro["hp_pct"] // 100), "cap": ti["cap"], "rank": rank,
            "size": {"power": p["power"], "unit": sc["unit"], "reach": sc["factor"] * ti["reach"]},
            "power": pw, "native": native, "named": named,
            "hunt": {"tier": ti["hunt"], "floor": rewards.floors(ti["hunt"])},
            "notes": ([T["named"]] if named else []) +
                     ([] if native else [_fill(T["native_no"], {"power": pw, "ceiling": p["power"]})])}


def room_foe(text: str, boss: bool = False) -> dict | None:
    """A dungeon room's free-text foe ("a pack of ghoul sentries") -> {family, role, tier} for monster(), or None
    when no family word hits (the foe stays story text). Family = the first family (data order) whose id or words
    appear; role = the first role id named (A-Z), else swarm for a swarm family, else brute; tier = boss for the lair's
    boss, else standard. ponytail: word hits only, an AI-tagged room foe can replace this later."""
    ws = set(key(text).split("-"))
    f = next((f for f in B["families"] if f["id"] in ws or ws & set(f["words"])), None)
    if not f:
        return None
    role = next((r for r in sorted(B["roles"]) if r in ws), "swarm" if f["id"] == "swarm" else "brute")
    return {"family": f["id"], "role": role, "tier": "boss" if boss else "standard"}


def families_for(lens) -> list[dict]:
    """Every family as it reads in this lens; native = its nature fits under the lens's power ceiling."""
    ln, g, p = _resolve(lens)
    return [{"id": f["id"], "name": _name(f, ln, g),
             "native": P_.index(skillatoms.power([a for n in f["nature"] for a in skillatoms.validate([n])["atoms"][:1]]))
             <= P_.index(p["power"])}
            for f in B["families"]]


def _keys(tpl: list[str], w: str) -> list[str]:
    return [" ".join(codex.toks(k.replace("{w}", w))) for k in tpl][:codex.D["max_keys"]]


def codex_entry(card: dict) -> dict:
    """The family's codex entry for codex.add (kind beast): its nature, one section per weakness, one per resist.
    Every section stays locked until a hero KNOWLEDGE row holds one of its keys (CODEX-02); an id per family + lens,
    so the same family grows one entry."""
    f = FAMILY[card["family"]]
    line = skillatoms.kind_line(card["nature"])
    secs = [{"text": _fill(T["nature"], {"name": card["family_name"], "family": f["name"].lower(), "line": line}),
             "keys": f["words"][:codex.D["max_keys"]]}]
    secs += [{"text": _fill(T["weak"], {"w": w, "n": n}), "keys": _keys(B["weak_keys"], w)}
             for w, n in zip(card["weak"], card["cancels"])]
    secs += [{"text": _fill(T["resist"], {"w": w}), "keys": _keys(B["resist_keys"], w)} for w in card["resist"]]
    return {"id": f"codex:{card['family']}-{card['lens'] or 'any'}", "kind": "beast", "title": card["family_name"],
            "sections": secs[:codex.D["max_sections"]]}


def _fam_words(card: dict) -> set:
    return set(FAMILY[card["family"]]["words"]) | set(codex.toks(card["family_name"]))


def weakness_hint(card: dict, rows: list[dict]) -> list[dict]:
    """The weaknesses the hero KNOWS: a hero-visible row (codex.hero_rows) that names the family (its words or this
    lens's family name) AND holds a weak key for the atom (codex.unlock: known beats rumour, earliest turn)."""
    fw = _fam_words(card)
    about = [r for r in rows if fw & set(r["words"])]
    out = []
    for w, n in zip(card["weak"], card["cancels"]):
        u = codex.unlock(_keys(B["weak_keys"], w), about)
        if u:
            out.append({"atom": w, "status": u[0], "turn": u[1], "text": _fill(T["weak"], {"w": w, "n": n})})
    return out


def facts_line(card: dict, rows: list[dict]) -> str:
    """One monster's CODE FACTS text: what code holds + only the weaknesses the hero knows."""
    hs = weakness_hint(card, rows)
    left = len(card["weak"]) - len(hs)
    weak = (_fill(T["fact_weak"], {"list": ", ".join(h["atom"] + (" (rumour)" if h["status"] == "rumour" else "")
                                                     for h in hs)}) if hs else "") + \
        (_fill(T["fact_left"], {"n": left}) if hs and left else "" if hs else T["fact_none"])
    return _fill(T["fact"], {"name": card["name"], "family": card["family"], "role": card["role"], "tier": card["tier"],
                             "cap": card["cap"], "health": card["health"], "hunt": card["hunt"]["tier"], "weak": weak})


def facts_lines(root, cards: list[dict]) -> str:
    """THE FACTS-LINE FUNCTION (another agent registers it): the monsters present -> one CODE FACTS line ('' none)."""
    cs = [c for c in cards if isinstance(c, dict) and c.get("family") in FAMILY]
    if not cs:
        return ""
    rows = codex._known(P(root))
    return T["fact_head"] + " | ".join(facts_line(c, rows) for c in cs)


# ---------------------------------------------------------------- vectors + self-check

VECTORS = DATA / "catalog_vectors.json"


def call(fn: str, a: dict):
    if fn == "room_foe":
        return room_foe(a["text"], a.get("boss", False))
    if fn == "class_for":
        return class_for(a["lens"], a["archetype"])
    if fn == "names":
        return [c["name"] for c in classes_for(a["lens"])]
    if fn == "trial":
        return [c["id"] for c in trial_classes(a["lens"], a.get("test", ""))]
    if fn == "monster":
        return monster(a["family"], a["role"], a["tier"], a["lens"], a.get("seed", 0))
    if fn == "families":
        return families_for(a["lens"])
    if fn == "codex":
        return codex_entry(monster(a["family"], a["role"], a["tier"], a["lens"], a.get("seed", 0)))
    if fn == "hint":
        m = monster(a["family"], a["role"], a["tier"], a["lens"], a.get("seed", 0))
        rows = codex.hero_rows(a["knowledge"])
        return {"hint": weakness_hint(m, rows), "fact": facts_line(m, rows)}
    raise ValueError(fn)


def _check_data() -> None:
    ids = {a["id"] for ax in skillatoms.AXES for a in skillatoms.D["atoms"][ax]}
    lenses = set(power.L)
    assert set(C["groups"]) <= lenses, set(C["groups"]) - lenses
    assert set(C["groups"].values()) | set(C["words"].values()) <= set(C["group_order"]) and set(C["tier_groups"].values()) <= set(C["group_order"])
    arch = C["archetypes"]
    assert len({a["id"] for a in arch}) == len(arch) >= 50
    for a in arch:
        assert set(a["atoms"]) <= ids, a["id"]
        assert set(a["roles"]) <= set(skillatoms.D["roles"]) and a["family"] in C["families"], a["id"]
        assert 2 <= len(a["skills"]) <= 4 and set(a["reskins"]) == set(C["group_order"]), a["id"]
        assert set(a.get("lens", {})) <= lenses, a["id"]
        assert all(len(n) <= 40 for n in [a["name"], *a["reskins"].values(), *a.get("lens", {}).values()]), a["id"]
    assert all(set(fs) <= set(C["families"]) for _k, fs in C["institutions"])
    assert set(B["tier_order"]) == set(B["tiers"]) and all(t["hunt"] in rewards.TIERS for t in B["tiers"].values())
    for r in B["roles"].values():
        assert set(r["atoms"] + [r["mod"]]) <= ids
    for f in B["families"]:
        assert set(f["nature"] + f.get("pick", [])) <= ids and set(f["reskins"]) == set(C["group_order"]), f["id"]
        for n in [f["nature"]] + [[p] + f["nature"][1:] for p in f.get("pick", [])]:
            assert _weak(n), f"{f['id']}: every family has at least one systematic weakness"


def demo(regen: bool = False) -> None:
    _check_data()
    assert class_for("wuxia", "mystic")["name"] == "Cultivator" and class_for("cyberpunk", "mystic")["name"] == "Netrunner"
    assert class_for("gothic", "Mystic")["name"] == "Medium" and class_for("legal-drama", "warrior")["name"] == "Trial Litigator"
    assert class_for("some world nobody wrote", "mystic")["name"] == "Mystic", "unknown genre -> base name"
    assert class_for("Crime", "mystic")["name"] == "Fortune-Teller", "a built-in world tile's genre word"
    assert class_for("Wuxia", "netrunner")["id"] == "mystic" and class_for("wuxia", "nobody") is None
    c = class_for("wuxia", "mystic")
    assert c["proposal"]["archetype"] == "Cultivator" and 2 <= len(c["proposal"]["skills"]) <= 4
    assert all(a.startswith(("verb:", "element:", "form:", "target:", "delivery:", "mod:", "body:")) for a in c["atoms"])
    assert len(classes_for("noir")) == len(C["archetypes"])
    assert trial_classes("wuxia") and all(x["family"] in ("warrior", "caster", "healer", "oddity", "rogue")
                                          for x in trial_classes("wuxia"))
    assert len(trial_classes("wuxia", "nothing matches here")) == len(C["archetypes"])
    m = monster("undead", "brute", "boss", "fantasy", 7)
    assert m["weak"][:2] == ["light", "life"] or set(m["weak"]) >= {"light", "life"}, m["weak"]
    assert m["named"] and m["hunt"]["tier"] == "epic" and len(m["traits"]) == 3 and m == monster("undead", "brute", "boss", "fantasy", 7)
    assert monster("nope", "brute", "boss", "fantasy") is None
    # the same seed, the same elemental; the counter follows the element (fire -> frost)
    els = {monster("elemental", "caster", "standard", "fantasy", s)["resist"][0] for s in range(12)}
    assert len(els) > 1
    for s in range(12):
        e = monster("elemental", "caster", "standard", "fantasy", s)
        assert all(skillatoms.react([w], [n])["result"] == "cancel" for w, n in zip(e["weak"], e["cancels"]))
    # fair: a monster's traits are composed at its tier's rank, the same envelope a hero skill uses
    assert all(t["atoms"] for t in m["traits"])
    # discovery: nothing shown until the hero learns it; a row naming another family never unlocks
    kn = ("| owner | class | status | content | turn |\n|---|---|---|---|---|\n"
          "| @protagonist | character-known | known | the old corpse is weak to light | T0004 |\n"
          "| @protagonist | character-known | known | the wolf is weak to life | T0005 |\n")
    hs = weakness_hint(m, codex.hero_rows(kn))
    assert [h["atom"] for h in hs] == ["light"], hs
    assert weakness_hint(m, []) == [] and "weaknesses unknown" in facts_line(m, [])
    e = codex_entry(m)
    assert codex.validate(e)["errors"] == [] and e["kind"] == "beast"
    vec = json.loads(VECTORS.read_text(encoding="utf-8")) if VECTORS.is_file() else {"cases": []}
    for case in vec["cases"]:
        got = json.loads(json.dumps(call(case["fn"], case["args"]), ensure_ascii=False))
        if regen:
            case["want"] = got
        assert got == case["want"], (case["name"], got)
    if regen:
        VECTORS.write_text(json.dumps(vec, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(f"catalog: {len(C['archetypes'])} archetypes x {len(C['group_order'])} groups, "
          f"{len(B['families'])} families x {len(B['roles'])} roles x {len(B['tiers'])} tiers, "
          f"{len(vec['cases'])} vector cases ok")


if __name__ == "__main__":
    demo("--regen" in sys.argv)
