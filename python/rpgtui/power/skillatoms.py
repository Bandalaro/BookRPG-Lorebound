"""skillatoms.py — the KIND layer under skillfx (docs/features/combinatorial-skills.md). Twin: rust/src/power/skillatoms.rs;
both read data/skillatoms.json and are pinned by data/skillatoms_vectors.json.

AI-FIRST: the AI invents a skill freely (skillfx effect text), THEN tags it with a few free words. Code maps each word
to the closest atom (exact id, a listed word, a simple stem, or each word of a phrase) or keeps it as `wild:<word>`;
it never refuses a skill and never rewrites its effect. Atoms say what a skill IS (verb, element, form, target,
delivery, mods, body); the skillfx rank envelope still says how BIG it is. Integer + FNV math only (parity).

  validate(atoms)                     -> {atoms ['axis:id' | 'wild:word'], notes}
  compose(atoms, rank, flaws, affinity) -> {atoms, kind_key, id, line, budget, spend, steps, fatigue, roles, notes}
  kind_key / kind_id / kind_line(atoms), roles(atoms), capability(primary, secondary), success(atoms, attrs)
  power(atoms) / ceiling(genre)       -> tiers mundane / heightened / supernatural / mythic (reported, never enforced)
  scale_for(genre, step=0) / scaled(env, scale) -> GENRE SCALE of the envelope's world-size numbers (no genre word = x1)
  role_map(attribute_words)           -> {role: world word} (6 roles incl. presence; few words -> one word, many roles)
  suggest(genre, seed, n)             -> seeded kinds [{atoms, kind_key, id, line}] (code-side only, never a prompt menu)
  react(a_atoms, b_atoms)             -> {result cancel|merge|amplify|none, step, pair, into} (phase 2 synergy)

Check: python -m rpgtui.power.skillatoms          (--regen rewrites the expected values in the vectors)
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from ..ui.hud import fnv1a32

DATA = Path(__file__).parent.parent / "data"
D = json.loads((DATA / "skillatoms.json").read_text(encoding="utf-8"))
AXES, T = D["axes"], D["text"]
ATOM = {f"{ax}:{a['id']}": a for ax in AXES for a in D["atoms"][ax]}   # 'axis:id' -> row


def _key(s) -> str:
    return "-".join(re.sub(r"[^a-z0-9]+", " ", str(s).lower()).split())


def _index() -> dict:
    """term -> 'axis:id': every id first (axis order), then every listed word (first wins)."""
    out = {}
    for ax in AXES:
        for a in D["atoms"][ax]:
            out.setdefault(a["id"], f"{ax}:{a['id']}")
    for ax in AXES:
        for a in D["atoms"][ax]:
            for w in a["words"]:
                out.setdefault(_key(w), f"{ax}:{a['id']}")
    return out


IDX = _index()


def _look(k: str):
    """One key -> 'axis:id' or None: the key, then the key with a stem ending swapped (enemies -> enemy, slips -> slip)."""
    for v in [k] + [k[:-len(s)] + r for s, r in D["stems"] if k.endswith(s) and len(k) - len(s) >= D["min_stem"]]:
        if v in IDX:
            return IDX[v]
    return None


def _map(word: str) -> tuple[list[str], str]:
    """A free AI tag -> (canonical atoms, wild key or '')."""
    raw = str(word).strip().lower()
    pre, sep, rest = raw.partition(":")
    if sep and pre == "wild":
        k = _key(rest)[:D["wild_len"]]
        return ([f"wild:{k}"], "") if k else ([], "")
    if sep and pre in AXES:
        k = _key(rest)
        if f"{pre}:{k}" in ATOM:
            return [f"{pre}:{k}"], ""
        raw = rest
    k = _key(raw)
    if not k:
        return [], ""
    hit = _look(k)
    if hit:
        return [hit], ""
    hits = [h for h in (_look(t) for t in k.split("-")) if h]
    if hits:
        return hits, ""
    k = k[:D["wild_len"]]
    return [f"wild:{k}"], k


def validate(atoms) -> dict:
    """The AI's tags (a list of words, or one comma string) -> {atoms (input order, deduped), notes}. Over an axis
    limit the extra tags are dropped with a note; nothing is ever refused."""
    if isinstance(atoms, str):
        atoms = atoms.split(",")
    out, notes, n = [], [], {}
    for w in (atoms if isinstance(atoms, list) else [])[:D["max_input"]]:
        if not isinstance(w, str):
            continue
        got, wild = _map(w)
        if wild:
            notes.append(T["wild"].replace("{word}", " ".join(w.split())[:40]).replace("{key}", wild))
        for a in got:
            if a in out:
                continue
            ax = a.partition(":")[0]
            if n.get(ax, 0) >= D["limits"][ax]:
                notes.append(T["dropped"].replace("{atom}", a).replace("{axis}", ax).replace("{max}", str(D["limits"][ax])))
                continue
            n[ax] = n.get(ax, 0) + 1
            out.append(a)
    return {"atoms": out, "notes": notes}


def kind_key(atoms: list) -> str:
    return "+".join(sorted(set(atoms)))


def kind_id(atoms: list) -> str:
    """Seeded FNV-1a of the sorted atoms: 16 hex, the same in every save and both apps."""
    k, s = kind_key(atoms), D["id_seed"]
    return f"{fnv1a32(f'{s}|{k}'.encode()):08x}{fnv1a32(f'{k}|{s}'.encode()):08x}" if k else ""


def power(atoms: list) -> str:
    """A kind's power tier = its highest atom's (wild atoms: mundane). Reported, never enforced."""
    P_ = D["powers"]
    return P_[max([P_.index(ATOM[a]["power"]) for a in set(atoms) if a in ATOM] or [0])]


def ceiling(genre: str) -> str:
    """The genre's power ceiling (lens word -> tier; several words -> the highest; none -> ceiling_default). Steers
    suggest() and the doc / kind_line report only: code never rejects or rewrites a skill above it."""
    hits = _hits(genre)
    return D["powers"][max(hits)] if hits else D["ceiling_default"]


def _hits(genre) -> list[int]:
    return [D["powers"].index(D["ceilings"][t]) for t in _key(genre).split("-") if t in D["ceilings"]]


def scale_for(genre: str, step: int = 0) -> dict:
    """GENRE SCALE: {tier, factor, unit, keys} for the skillfx envelope's world-size numbers. No ceiling word in the
    genre (old saves, 'your own world') = factor 1, today's numbers. step = a later ladder beyond Master (default 0):
    factor * ladder_mult^step."""
    S, hits = D["scale"], _hits(genre)
    st = max(0, min(S["max_step"], int(step)))
    if not hits:
        return {"tier": "", "factor": S["ladder_mult"] ** st, "unit": "", "keys": S["keys"]}
    t = D["powers"][max(hits)]
    return {"tier": t, "factor": S["tiers"][t]["factor"] * S["ladder_mult"] ** st, "unit": S["tiers"][t]["unit"],
            "keys": S["keys"]}


def scaled(env: dict, scale: dict) -> dict:
    """A skillfx envelope with the scale's keys multiplied (harm / heal / roll never: per person, +3 cap)."""
    return {k: v * scale["factor"] if k in scale["keys"] and isinstance(v, int) and not isinstance(v, bool) else v
            for k, v in env.items()}


def role_map(words) -> dict:
    """World attribute words -> {role: word}, once at genesis (old saves: their existing attribute words). A role with
    no word of its own borrows a mapped fallback role's word (worlds with few attributes map one word to several
    roles); nothing mapped at all -> the first word. {} for no words."""
    ws = [w for w in (words if isinstance(words, list) else []) if isinstance(w, str) and _key(w)]
    if not ws:
        return {}
    out = {}
    for r in D["roles"]:
        hit = next((w for w in ws if _key(w) in D["role_words"][r]), None)
        if hit:
            out[r] = hit
    for _ in D["roles"]:
        for r in D["roles"]:
            if r not in out:
                fb = next((out[f] for f in D["role_fallback"][r] if f in out), None)
                if fb:
                    out[r] = fb
    return {r: out.get(r, ws[0]) for r in D["roles"]}


def kind_line(atoms: list) -> str:
    """'harm · frost · lance · foe · ranged · +chained' (verb, element, form, target, delivery, body, +mods, wild;
    ' [tier]' when above mundane)."""
    parts = []
    for ax in ("verb", "element", "form", "target", "delivery", "body", "mod", "wild"):
        for a in sorted(x for x in set(atoms) if x.partition(":")[0] == ax):
            i = a.partition(":")[2]
            parts.append("+" + i if ax == "mod" else "~" + i if ax == "wild" else i)
    pw = power(atoms)
    return " · ".join(parts) + (f" [{pw}]" if parts and pw != D["powers"][0] else "")


def roles(atoms: list) -> list[str]:
    """The attribute roles that drive SUCCESS (never size): verb, element, body, form role order, max 2."""
    out = []
    for ax in ("verb", "element", "body", "form"):
        for a in sorted(x for x in set(atoms) if x.partition(":")[0] == ax):
            r = ATOM.get(a, {}).get("role")
            if r and r not in out and len(out) < 2:
                out.append(r)
    return out


def capability(primary: int, secondary: int = 0) -> int:
    """primary + half the secondary, capped at the best single + 1 (no stat-stacking)."""
    p, s = int(primary), int(secondary)
    return min(p + max(0, s) // 2, max(p, s) + 1)


def success(atoms: list, attrs: dict) -> int:
    """capability() from the hero's attribute values per role ({role: n}); 0 with no roles."""
    r = roles(atoms)
    return capability(int(attrs.get(r[0], 0)), int(attrs.get(r[1], 0)) if len(r) > 1 else 0) if r else 0


def _cost(a: str, aff: set) -> int:
    ax, _, i = a.partition(":")
    c = D["wild_cost"] if ax == "wild" else ATOM[a]["cost"]
    return max(1, c - (1 if a in aff or i in aff else 0))


def compose(atoms, rank: int, flaws: int = 0, affinity=None) -> dict:
    """Tags -> the kind + its budget: budget[rank + min(flaws, 2)], spend = sum of atom costs (each >= 1, class
    affinity -1), over budget drops the costliest mod (scale down, never refuse); leftover / 2 = steps (<= idx)."""
    v = validate(atoms)
    at, notes = v["atoms"], v["notes"]
    aff = {str(x).strip().lower() for x in (affinity or []) if isinstance(x, str)}
    i = max(0, min(len(D["budget"]) - 1, int(rank) + min(max(0, int(flaws)), D["max_flaw_steps"])))
    bud = D["budget"][i]
    spend = max(1, sum(_cost(a, aff) for a in at))
    while spend > bud:
        mods = [a for a in at if a.startswith("mod:")]
        if not mods:
            notes.append(T["still_over"].replace("{spend}", str(spend)).replace("{budget}", str(bud)))
            break
        drop = max(reversed(mods), key=lambda a: _cost(a, aff))   # costliest, the last one on a tie
        at = [a for a in at if a != drop]
        notes.append(T["over"].replace("{atom}", drop).replace("{spend}", str(spend)).replace("{budget}", str(bud)))
        spend = max(1, sum(_cost(a, aff) for a in at))
    nm = sum(1 for a in at if a.startswith("mod:"))
    return {"atoms": at, "kind_key": kind_key(at), "id": kind_id(at), "line": kind_line(at), "budget": bud,
            "spend": spend, "steps": min(max(0, (bud - spend) // 2), i), "fatigue": nm * D["mod_fatigue"],
            "roles": roles(at), "power": power(at), "notes": notes}


def suggest(genre: str, seed: int, n: int = 8) -> list[dict]:
    """n seeded kinds for a genre: atoms up to the genre's power ceiling, its `lean` atoms on even hashes (bestiary /
    class / low-end fallbacks). Code-side only: never sent to the AI as a menu."""
    g, P_ = _key(genre), D["powers"]
    top = P_.index(ceiling(genre))
    lean = {x for t in g.split("-") for x in D["lean"].get(t, [])}
    out = []
    for k in range(int(n)):
        at = []
        for ax in D["core"]:
            pool = [a["id"] for a in D["atoms"][ax] if P_.index(a["power"]) <= top]
            lp = [x for x in pool if x in lean]
            h = fnv1a32(f"{seed}|{g}|{k}|{ax}".encode())
            at.append(f"{ax}:{(lp if lp and h % 2 == 0 else pool)[(h >> 1) % len(lp if lp and h % 2 == 0 else pool)]}")
        h = fnv1a32(f"{seed}|{g}|{k}|mod".encode())
        if h % 3 == 0:
            mods = [a for a in D["atoms"]["mod"] if P_.index(a["power"]) <= top]
            at.append(f"mod:{mods[(h >> 2) % len(mods)]['id']}")
        out.append({"atoms": at, "kind_key": kind_key(at), "id": kind_id(at), "line": kind_line(at)})
    return out


def _ids(atoms) -> set:
    """Tags / canonical atoms / a kind_key ('a+b') -> the set of atom ids (wild words never react)."""
    if isinstance(atoms, str):
        atoms = atoms.replace("+", ",")
    return {a.partition(":")[2] for a in validate(atoms)["atoms"] if not a.startswith("wild:")}


def react(a_atoms, b_atoms) -> dict:
    """Two skills' atoms -> the code-owned reaction (phase 2): the first `reactions` row whose two ids sit one in each
    skill (unordered). cancel / merge / amplify move the use's envelope by react_step (-1 / 0 / +1); merge names what
    the two make (`into`). No row -> none, step 0. Deterministic, the same in every save."""
    A, B = _ids(a_atoms), _ids(b_atoms)
    for x, y, r in D["reactions"]:
        if x in A and y in B or y in A and x in B:
            res, _, into = r.partition(":")
            return {"result": res, "step": D["react_step"][res], "pair": f"{x}+{y}", "into": into}
    return {"result": "none", "step": 0, "pair": "", "into": ""}


# ---------------------------------------------------------------- vectors + self-check

VECTORS = DATA / "skillatoms_vectors.json"


def call(fn: str, a: dict):
    if fn == "validate":
        return validate(a["atoms"])
    if fn == "compose":
        return compose(a["atoms"], a["rank"], a.get("flaws", 0), a.get("affinity"))
    if fn == "suggest":
        return suggest(a["genre"], a["seed"], a.get("n", 8))
    if fn == "success":
        return success(a["atoms"], a["attrs"])
    if fn == "power":
        return {"power": power(validate(a["atoms"])["atoms"]), "ceiling": ceiling(a["genre"])}
    if fn == "scale":
        sc = scale_for(a["genre"], a.get("step", 0))
        return {"scale": sc, "env": scaled(a["env"], sc)}
    if fn == "role_map":
        return role_map(a["words"])
    if fn == "capability":
        return capability(a["primary"], a.get("secondary", 0))
    if fn == "react":
        return react(a["a"], a["b"])
    raise ValueError(fn)


def _check_data() -> None:
    ids = [a["id"] for ax in AXES for a in D["atoms"][ax]]
    assert len(ids) == len(set(ids)), "atom ids must be unique across axes"
    assert set(D["limits"]) == set(AXES) | {"wild"} and set(D["core"]) <= set(AXES)
    for ax in AXES:
        for a in D["atoms"][ax]:
            assert a["cost"] >= 1 and a["role"] in D["roles"] and a["power"] in D["powers"] and _key(a["id"]) == a["id"], a
    assert all(v in D["powers"] for v in D["ceilings"].values()) and D["ceiling_default"] in D["powers"]
    assert set(D["role_words"]) == set(D["role_fallback"]) == set(D["roles"])
    pairs = [frozenset((x, y)) for x, y, _r in D["reactions"]]
    assert len(pairs) == len(set(pairs)), "one reaction per pair"
    assert all(x in ids and y in ids and x != y and (r in ("cancel", "amplify") or r.startswith("merge:") and _key(r[6:]))
               for x, y, r in D["reactions"]), "reactions: two different atom ids, cancel / amplify / merge:<into>"
    assert set(D["react_step"]) == {"cancel", "merge", "amplify"} and D["fusion"]["min_rank"] >= 1
    assert all(x in ids for v in D["lean"].values() for x in v)
    assert D["budget"] == sorted(D["budget"]) and D["budget"][0] >= 1


def demo(regen: bool = False) -> None:
    _check_data()
    # AI-first: free words land on atoms, unknown words stay wild, nothing refused
    v = validate(["Frost", "spear", "enemies", "thrown", "damage", "chain lightning"])
    assert v["atoms"] == ["element:frost", "form:lance", "target:foe", "delivery:ranged", "verb:harm", "element:storm"], v
    assert v["notes"] == ["tag form:chain dropped: form keeps 1"], v
    assert validate(["never slips", "wet ground", "passive", "self"])["atoms"] == [
        "mod:sure", "element:water", "target:place", "delivery:passive"], "phrase words map one by one; target keeps 1"
    assert validate(["glorbing"])["atoms"] == ["wild:glorbing"]
    assert validate("") == {"atoms": [], "notes": []} and validate(None)["atoms"] == []
    c = compose(["harm", "frost", "lance", "foe", "ranged", "chained", "piercing"], 1)
    assert c["spend"] <= c["budget"] or not any(a.startswith("mod:") for a in c["atoms"]), c
    assert compose([], 3)["spend"] == 1 and compose(["self"], 0, 9)["budget"] == D["budget"][2]
    assert kind_id(["verb:harm", "element:fire"]) == kind_id(["element:fire", "verb:harm"]) and len(kind_id(["verb:harm"])) == 16
    assert capability(3, 4) == 5 and capability(4, 0) == 4 and capability(1, 9) == 5
    assert ceiling("legal drama") == "mundane" and ceiling("noir") == "heightened" and ceiling("xuanhuan") == "mythic"
    assert all(power(x["atoms"]) == "mundane" for x in suggest("legal drama", 3, 20)), "suggest stays under the ceiling"
    assert validate(["bluff"])["atoms"] == ["verb:deceive"] and roles(["verb:deceive"]) == ["presence"]
    assert role_map(["body", "mind", "spirit"]) == {"force": "body", "finesse": "body", "mind": "mind", "spirit": "spirit",
                                                   "vigor": "body", "presence": "spirit"}
    assert role_map(["STR", "DEX", "CON", "INT", "WIS", "CHA"])["presence"] == "CHA" and role_map([]) == {}
    assert scale_for("your own world")["factor"] == 1 and scale_for("xuanhuan", 1)["factor"] == 20
    assert scaled({"harm": 3, "reach": 2, "reroll": True}, scale_for("wuxia")) == {"harm": 3, "reach": 8, "reroll": True}
    assert react(["fire", "bolt"], ["frost"]) == {"result": "cancel", "step": -1, "pair": "fire+frost", "into": ""}
    assert react("element:water+verb:harm", ["fire"])["into"] == "steam", "unordered, kind_key strings work"
    assert react(["wind"], ["fire"])["step"] == 1 and react(["glorbing"], ["fire"])["result"] == "none"
    assert react([], []) == {"result": "none", "step": 0, "pair": "", "into": ""}
    s = suggest("dark fantasy horror", 7)
    assert len(s) == 8 and all(x["id"] for x in s) and s == suggest("dark fantasy horror", 7)
    vec = json.loads(VECTORS.read_text(encoding="utf-8")) if VECTORS.is_file() else {"cases": []}
    for case in vec["cases"]:
        got = json.loads(json.dumps(call(case["fn"], case["args"]), ensure_ascii=False))
        if regen:
            case["want"] = got
        assert got == case["want"], (case["name"], got)
    if regen:
        VECTORS.write_text(json.dumps(vec, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    n = sum(len(D["atoms"][ax]) for ax in AXES)
    counts = ", ".join(f"{ax} {len(D['atoms'][ax])}" for ax in AXES)
    print(f"skillatoms: {n} atoms ({counts}), "
          f"{len(vec['cases'])} vector cases ok")


if __name__ == "__main__":
    demo("--regen" in sys.argv)
