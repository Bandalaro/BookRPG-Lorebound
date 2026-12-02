"""evomap.py — the SKILL EVOLUTION MAP (docs/features/evolution-map.md, power-system.md §8). Twin: rust/src/power/evomap.rs;
both read data/evomap.json and are pinned by data/evomap_vectors.json.

A skill's KIND is a point in skillatoms space, so code can PREDICT what is near it before the AI ever names it:
  deepen (rank / realm up) · branch (+1 atom) · shift (swap one atom in its axis) · fuse (pair with another OWNED
  skill) · awaken (one power tier up, only under the genre ceiling) · mutate (a body atom, with a priced drawback).
Predicted nodes are SILHOUETTES ("??? · fire · lance · foe"): code fixes their shape, distance and unlock; the AI names
one when the hero reaches it. Fusion = skillatoms.react (merge / amplify; its step moves the node's step). Deterministic (seeded FNV), bounded (<= show per skill, best first). The genre ceiling
steers suggestions only: an owned skill above it is shown as it is, never rejected.

  neighbours(atoms, rank, realm, genre, seed, others=()) -> [{edge, atoms, kind_key, kind_line, roles, power, rank,
                                                              realm, step, unlock, distance, partner, drawback}]
  map(root)            -> {hero, genre, ceiling, seed, owned [{..., next [nodes]}], witnessed [...]}
  rows(m) / detail(m, key) -> the Grimoire tab's lines (both apps style them; text identical)
  facts_lines(root, n=2) -> <= n silhouette lines for the hero's most-used skill (CODE FACTS seam, not wired here)

Check: python -m rpgtui.power.evomap          (--regen rewrites the expected values in the vectors)
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

from ..games import diceledger
from . import ladder, practice, skillatoms as SA
from ..core import records
from ..core.engine_native import state_map
from ..ui.hud import fnv1a32
from ..core.store import P

DATA = Path(__file__).parent.parent / "data"
D = json.loads((DATA / "evomap.json").read_text(encoding="utf-8"))
A, T, U = SA.D, D["text"], D["unlock"]
PW = A["powers"]
SFR = practice.CFG["sessions_for_rank"]
VECTORS = DATA / "evomap_vectors.json"


def _fill(s: str, **v) -> str:
    for k, x in v.items():
        s = s.replace("{" + k + "}", str(x))
    return s


def _ax(a: str) -> str:
    return a.partition(":")[0]


def _cost(a: str) -> int:
    return A["wild_cost"] if a not in SA.ATOM else SA.ATOM[a]["cost"]


def _pi(a: str) -> int:
    return PW.index(SA.ATOM[a]["power"]) if a in SA.ATOM else 0


def _cancels(atoms, a: str) -> bool:
    """Adding `a` beside an atom it cancels (skillatoms reactions: fire + frost, harm + heal) is never suggested."""
    i, ids = a.partition(":")[2], {x.partition(":")[2] for x in atoms}
    return any(r == "cancel" and i in (x, y) and ({x, y} - {i}) & ids for x, y, r in A["reactions"])


def neighbours(atoms, rank: int, realm: int, genre: str, seed: int, others=()) -> list[dict]:
    """The predicted next forms of one skill (atoms 'axis:id' / 'wild:x'), best first, <= D['show'].
    others = [{name, atoms}] the hero's OTHER owned skills (fusion partners; their kinds are never suggested)."""
    at = sorted({a for a in atoms if isinstance(a, str) and a})
    rank, realm = max(0, int(rank)), max(0, int(realm))
    key, top, p = SA.kind_key(at), PW.index(SA.ceiling(genre)), PW.index(SA.power(at))
    lean = {x for t in SA._key(genre).split("-") for x in A["lean"].get(t, [])}
    n_ax = lambda ax: sum(1 for x in at if _ax(x) == ax)
    # branch / shift / mutate stay at the kind's own tier (and under the ceiling); a tier up is awaken's job
    pool = lambda ax, cap=min(top, p): [f"{ax}:{r['id']}" for r in A["atoms"][ax] if PW.index(r["power"]) <= cap]
    cands = {e: [] for e in D["edges"]}   # edge -> [(distance, hash, node)]

    def add(edge, new, unlock, extra=0, rk=rank, rl=realm, partner="", drawback=False, lean_atom="", st=0):
        new = sorted(set(new))
        d = D["base"][edge] + extra - (D["lean_bonus"] if lean_atom.partition(":")[2] in lean else 0)
        nk = SA.kind_key(new)
        cands[edge].append((max(1, d), fnv1a32(f"{seed}|{key}|{edge}|{nk}".encode()), {
            "edge": edge, "atoms": new, "kind_key": nk, "kind_line": f"{T['silhouette']} · {SA.kind_line(new)}",
            "roles": SA.roles(new), "power": SA.power(new), "rank": rk, "realm": rl,
            "step": max(0, min(D["max_step"], rk + st)), "unlock": unlock, "distance": max(1, d), "partner": partner,
            "drawback": drawback}))

    if not at:
        return []
    if rank < D["max_rank"]:   # deepen: the next rank (size), by practice
        add("deepen", at, _fill(U["deepen"], n=SFR[rank + 1] - SFR[rank]), rk=rank + 1)
    else:                      # Master: the next realm, by a breakthrough (ladder step seam)
        add("deepen", at, U["realm"], rl=realm + 1)
    for ax in D["branch_axes"]:
        if n_ax(ax) >= A["limits"][ax]:
            continue
        for a in pool(ax):
            if a not in at and not _cancels(at, a):
                u = _fill(U["branch_mod"], n=_cost(a) * D["branch_sessions"]) if ax == "mod" else \
                    U["branch_element"] if ax == "element" else U["branch"]
                add("branch", at + [a], u, _cost(a), lean_atom=a)
    for ax in D["shift_axes"]:
        for old in [x for x in at if _ax(x) == ax]:
            rest = [x for x in at if x != old]
            for a in pool(ax):
                if a not in at and not _cancels(rest, a):
                    add("shift", rest + [a], U["shift"], _cost(a), lean_atom=a)
    for o in others:
        oa = sorted({a for a in o.get("atoms", []) if isinstance(a, str) and a})
        r = SA.react(at, oa) if oa and oa != at else {"result": "none"}
        if r["result"] in ("merge", "amplify"):   # only a reaction that pays fuses (cancel / none never)
            new = SA.validate(at + oa)["atoms"]
            if set(new) != set(at):    # the axis limits can leave nothing new: no fusion node then
                add("fuse", new, _fill(U["fuse"], name=o.get("name", "")), partner=o.get("name", ""), st=r["step"])
    if p + 1 <= top:           # awaken: one power tier up, only where the genre reaches
        for ax in D["awaken_axes"]:
            have = [x for x in at if _ax(x) == ax]
            for a in pool(ax, p + 1):
                if _pi(a) != p + 1 or a in at or _cancels(at, a):
                    continue
                if len(have) < A["limits"][ax]:
                    new = at + [a]
                else:          # the axis is full: the lowest-tier atom of it is replaced
                    low = min(have, key=lambda x: (_pi(x), x))
                    new = [x for x in at if x != low] + [a]
                add("awaken", new, U["awaken"], _cost(a), rl=realm + 1, lean_atom=a)
    if not n_ax("body"):
        for a in pool("body"):
            add("mutate", at + [a], _fill(U["mutate"], tier=D["mutate_tier"]), _cost(a), drawback=True, lean_atom=a)
    skip = {SA.kind_key(sorted(set(o.get("atoms", [])))) for o in others}
    picked = []
    for e, cs in cands.items():
        cs.sort(key=lambda c: (c[0], c[1]))
        picked += [(c[0], D["edges"].index(e), c[1], c[2]) for c in cs if c[2]["kind_key"] not in skip][:D["per_edge"]]
    picked.sort(key=lambda c: c[:3])
    out, seen = [], set()
    for c in picked:
        k = c[3]["kind_key"]
        if k not in seen and len(out) < D["show"]:
            seen.add(k)
            out.append(c[3])
    return out


# ---------------------------------------------------------------- the hero's map from the save

def _read(root, rel: str) -> str:
    p = root / rel
    return p.read_text(encoding="utf-8").replace("\r\n", "\n") if p.is_file() else ""


def _fx_tables(root) -> tuple[list[dict], list[dict]]:
    """SKILLFX.md -> (## Kinds rows, ## Skills rows) as cell dicts (skillfx's own table rule: atoms -> kinds,
    effect -> skills)."""
    text = _read(root, "SKILLFX.md")
    lines, kinds, skills = text.split("\n"), [], []
    for t in records.tables(text):
        h = t["head"]
        dst = kinds if "atoms" in h else None if ("hook" in h or "situation" in h or "res" in h) else \
            skills if "effect" in h else None
        if dst is not None:
            dst += [dict(zip(h, records._cells(lines[i]))) for i in t["rows"]]
    return kinds, skills


def _n(s) -> int:
    try:
        return int(str(s).strip() or 0)
    except ValueError:
        return 0


def _atoms_cell(s: str) -> list[str]:
    return sorted({x.strip() for x in str(s).split("+") if x.strip()})


def map(root) -> dict:   # noqa: A001 - the spec's name; this module never uses the builtin
    """The hero's owned skills (sheet + practice + SKILLFX ## Kinds), each with its predicted neighbours, + skills of
    other actors with a ## Kinds row (witnessed: distant, learnable nodes)."""
    root = P(root)
    hero = practice.hero_id(root)
    c = state_map(root, "CAMPAIGN.md") if (root / "CAMPAIGN.md").is_file() else {}
    genre = f"{c.get('genre_lens', '')} {c.get('genre', '')}".strip()
    seed = diceledger.seed_of(root)
    kinds, fx = _fx_tables(root)
    kmine = {r.get("skill"): r for r in kinds if r.get("actor") == hero}
    fxmine = {r.get("skill"): r for r in fx if r.get("actor") == hero}
    used = {r["skill"]: r["sessions"] for r in practice.ledger_text(_read(root, practice.LEDGER)) if r["actor"] == hero}
    sks = [(s["skill"], s["name"], s["rank"]) for s in ladder.skills(root)]
    have = {s[0] for s in sks}
    sks += [(sid, (fxmine.get(sid) or {}).get("name") or sid, _n((fxmine.get(sid) or {}).get("rank")))
            for sid in list(fxmine) + list(kmine) if sid and sid not in have and not have.add(sid)]
    from . import ascend   # ladder-breakthroughs-trials.md: the hero's realm (one per hero; 0 = old saves)
    rl = ascend.realm(root)
    owned = []
    for sid, name, rank in sks:
        k, f = kmine.get(sid) or {}, fxmine.get(sid) or {}
        at = _atoms_cell(k.get("atoms", ""))
        placed = not at
        if placed:   # no tags: placed on the map at the atoms its name lands on (wild: words kept)
            at = sorted(set(SA.validate([name])["atoms"]))
        nfl = len([x for x in f.get("flaws", "").split(";") if x.strip()])
        step = min(D["max_step"], max(rank + min(nfl, A["max_flaw_steps"]), _n(k.get("floor"))))
        owned.append({"skill": sid, "name": name, "rank": rank, "rank_name": practice.rank_name(rank), "realm": rl,
                      "step": step, "atoms": at, "kind_line": SA.kind_line(at), "roles": SA.roles(at),
                      "power": SA.power(at), "placed": placed, "used": used.get(sid, 0)})
    for o in owned:
        o["next"] = neighbours(o["atoms"], o["rank"], o["realm"], genre, seed,
                               [{"name": x["name"], "atoms": x["atoms"]} for x in owned if x is not o])
        for n in o["next"]:    # the owner's flaw steps / reward floor carry over to its predicted forms
            n["step"] = max(0, min(D["max_step"], n["step"] + o["step"] - o["rank"]))
    from ..social.situation import name_of   # lazy: situation -> skillfx -> ... (keep evomap import-light)
    seen = []
    for r in kinds:
        at = _atoms_cell(r.get("atoms", ""))
        if r.get("actor") and r.get("actor") != hero and at:
            name = next((x.get("name") for x in fx if x.get("actor") == r["actor"] and x.get("skill") == r.get("skill")
                         and x.get("name")), "") or r.get("skill", "")
            dist = min([len(set(at) ^ set(o["atoms"])) for o in owned] or [len(at)])
            seen.append({"actor": r["actor"], "skill": r.get("skill", ""), "name": name, "atoms": at,
                         "kind_line": SA.kind_line(at), "roles": SA.roles(at), "power": SA.power(at),
                         "distance": dist, "actor_name": name_of(r["actor"]),
                         "unlock": _fill(U["witness"], actor=name_of(r["actor"]))})
    seen.sort(key=lambda w: (w["distance"], w["actor"], w["skill"]))
    m = {"hero": hero, "genre": genre, "ceiling": SA.ceiling(genre), "seed": seed, "owned": owned,
         "witnessed": seen[:D["witness_show"]]}
    from . import learning   # learning-items.md hook: studied nodes + the carried grimoire ("grimoire" only if any)
    learning.decorate(root, m)
    return m


# ---------------------------------------------------------------- the Grimoire tab (text; the apps add the styles)

def rows(m: dict) -> list[dict]:
    """[{t: text, s: head|lit|kind|dim|unlock|seen|blank, k: node key ('o3' owned, 'o3.1' predicted, 'w0'
    witnessed, '' not selectable), o: owner index (-1 none)}]."""
    os_ = m["owned"]
    from . import learning   # learning-items.md: the "in your grimoire" section
    if not os_:   # skillatoms.suggest: a few kinds native to this genre (code-side only, never a prompt)
        nat = [{"t": f"  ◌ ??? · {x['line']}", "s": "dim", "k": "", "o": -1}
               for x in SA.suggest(m.get("genre", ""), 0, D["native_show"])]   # seed 0: the same per genre
        return [{"t": T["none"], "s": "kind", "k": "", "o": -1}] + (
            [{"t": T["native"], "s": "head", "k": "", "o": -1}] + nat if nat else []) + learning.grimoire_rows(m)
    out = [{"t": _fill(T["head"], owned=len(os_), pl="" if len(os_) == 1 else "s",
                       paths=sum(len(o["next"]) for o in os_)), "s": "head", "k": "", "o": -1}]
    for i, o in enumerate(os_):
        out.append({"t": "", "s": "blank", "k": "", "o": -1})
        out.append({"t": f"● {o['name']} · {o['rank_name']}", "s": "lit", "k": f"o{i}", "o": i})
        out.append({"t": f"  {o['kind_line']}" + (f"  ({T['placed']})" if o["placed"] else ""), "s": "kind", "k": "",
                    "o": i})
        for j, n in enumerate(o["next"]):
            last = j == len(o["next"]) - 1
            out.append({"t": f"  {'└' if last else '├'}─◌ {n['kind_line']}", "s": "dim", "k": f"o{i}.{j}", "o": i})
            out.append({"t": f"  {' ' if last else '│'}    {n['edge']} · {n['unlock']}", "s": "unlock", "k": "", "o": i})
    if m["witnessed"]:
        out += [{"t": "", "s": "blank", "k": "", "o": -1}, {"t": T["seen"], "s": "head", "k": "", "o": -1}]
        for k, w in enumerate(m["witnessed"]):
            out.append({"t": f"◇ {w['name']} ({w['actor_name']}) · {w['kind_line']}", "s": "seen", "k": f"w{k}", "o": -1})
            out.append({"t": f"    {w['unlock']}", "s": "unlock", "k": "", "o": -1})
    return out + learning.grimoire_rows(m)


def path(rs: list[dict], focus: int) -> set[int]:
    """Row indices whose connector (cols 2-3) is drawn lit: the owner's node down to a focused predicted node."""
    k = rs[focus]["k"] if 0 <= focus < len(rs) else ""
    if "." not in k:
        return set()
    o = rs[focus]["o"]
    top = next(i for i, r in enumerate(rs) if r["k"] == f"o{o}")
    return {i for i in range(top + 2, focus + 1) if rs[i]["o"] == o and rs[i]["s"] in ("dim", "unlock")}


def detail(m: dict, key: str) -> list[list[str]]:
    """The selected node's panel: [[style title|muted|text|accent|bad, text]]."""
    def env(step, realm):
        sc = SA.scale_for(m["genre"], realm)
        return f"envelope step {step} · scale ×{sc['factor']}" + (f" · {sc['unit']}" if sc["unit"] else "")

    def roles(r):
        return ["muted", "succeeds on " + (" + ".join(r) if r else "any role (the GM's call)")]

    if key.startswith("w") and key[1:].isdigit() and int(key[1:]) < len(m["witnessed"]):
        w = m["witnessed"][int(key[1:])]
        return [["title", w["name"]], ["muted", f"witnessed · {w['actor_name']}"], ["text", w["kind_line"]], roles(w["roles"]),
                ["muted", f"power {w['power']} · {w['distance']} atoms from your nearest skill"],
                ["accent", "unlock: " + w["unlock"]]]
    o, _, j = key[1:].partition(".")
    if not key.startswith("o") or not o.isdigit() or int(o) >= len(m["owned"]):
        return [["muted", T["none"]]]
    s = m["owned"][int(o)]
    if not j:
        out = [["title", s["name"]], ["muted", f"{s['rank_name']} · {env(s['step'], s['realm'])}"],
               ["text", s["kind_line"]], roles(s["roles"]), ["muted", f"power {s['power']} · genre ceiling {m['ceiling']}"],
               ["muted", f"{s['used']} practice sessions · {len(s['next'])} paths ahead"]]
        return out + ([["muted", T["placed"] + " (no tags yet)"]] if s["placed"] else [])
    n = s["next"][int(j)] if j.isdigit() and int(j) < len(s["next"]) else None
    if n is None:
        return [["muted", T["none"]]]
    out = [["title", T["silhouette"]], ["muted", f"{n['edge']} of {s['name']}"], ["text", n["kind_line"]],
           roles(n["roles"]), ["muted", f"{practice.rank_name(n['rank'])} · {env(n['step'], n['realm'])}"],
           ["accent", "unlock: " + n["unlock"]]]
    if n["drawback"]:
        out.append(["bad", "drawback: a priced cost comes with it"])
    return out + [["muted", "the GM names it when you reach it"]]


def facts_lines(root, n: int = 2) -> list[str]:
    """CODE FACTS seam (the lead wires it): <= n silhouette lines of the hero's most-used skill (practice sessions,
    then rank; the first on a tie) for the GM to foreshadow. [] = no skills."""
    os_ = [o for o in map(root)["owned"] if o["next"]]
    if not os_:
        return []
    best = max(os_, key=lambda o: (o["used"], o["rank"]))
    return [_fill(T["facts"], name=best["name"], line=x["kind_line"], edge=x["edge"], unlock=x["unlock"])
            for x in best["next"][:max(0, int(n))]]


# ---------------------------------------------------------------- vectors + self-check

def call(root, fn: str, a: dict):
    if fn == "neighbours":
        return neighbours(a["atoms"], a["rank"], a.get("realm", 0), a["genre"], a["seed"], a.get("others", []))
    if fn == "map":
        return map(root)
    if fn == "rows":
        return [r["t"] for r in rows(map(root))]
    if fn == "detail":
        return detail(map(root), a["key"])
    if fn == "facts":
        return facts_lines(root, a.get("n", 2))
    raise ValueError(fn)


def run_vectors(v: dict, regen: bool = False) -> int:
    for case in v["cases"]:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            for f, t in v["fixtures"].get(case.get("fixture", ""), {}).items():
                (d / f).write_bytes(t.encode("utf-8"))
            got = json.loads(json.dumps(call(d, case["fn"], case.get("args", {})), ensure_ascii=False))
        if regen:
            case["want"] = got
        assert got == case["want"], (case["name"], json.dumps(got, ensure_ascii=False)[:3000])
    return len(v["cases"])


def demo(regen: bool = False) -> None:
    assert set(D["base"]) == set(D["edges"]) and D["show"] >= 1 and D["per_edge"] >= 1
    assert set(D["branch_axes"] + D["shift_axes"] + D["awaken_axes"]) <= set(A["axes"])
    fl = ["verb:harm", "element:fire", "form:lance", "target:foe", "delivery:ranged"]
    ns = neighbours(fl, 1, 0, "high fantasy", 7)
    assert ns == neighbours(list(reversed(fl)), 1, 0, "high fantasy", 7), "deterministic, order-free"
    assert 1 <= len(ns) <= D["show"] and ns[0]["edge"] == "deepen" and ns[0]["unlock"] == "practice 5 sessions", ns[0]
    assert [n["distance"] for n in ns] == sorted(n["distance"] for n in ns), "best first"
    assert all(n["kind_line"].startswith("??? · ") for n in ns)
    assert not any({"element:frost", "element:fire"} <= set(n["atoms"]) for n in ns), "fire never sits beside frost (cancel)"
    # the ceiling steers: a legal drama never suggests above mundane, but an owned mythic skill is still mapped
    assert all(n["power"] == "mundane" for n in neighbours(["verb:deceive", "delivery:voice"], 2, 0, "legal drama", 3))
    mythic = neighbours(["verb:harm", "element:void"], 2, 0, "legal drama", 3)
    assert mythic and not any(n["edge"] == "awaken" for n in mythic)
    assert any(n["edge"] == "awaken" for n in neighbours(fl, 2, 0, "xianxia", 3)), "a mythic genre awakens"
    master = neighbours(fl, 5, 0, "xianxia", 3)[0]
    assert master["edge"] == "deepen" and master["realm"] == 1 and master["unlock"] == "a breakthrough"
    fu = [n for n in neighbours(fl, 1, 0, "fantasy", 7, [{"name": "Gale Step", "atoms": ["verb:move", "element:wind"]}])
          if n["edge"] == "fuse"]
    assert fu and "element:wind" in fu[0]["atoms"] and fu[0]["step"] == 2 and fu[0]["partner"] == "Gale Step", fu
    assert not [n for n in neighbours(fl, 1, 0, "fantasy", 7, [{"name": "Rime", "atoms": ["element:frost"]}])
                if n["edge"] == "fuse"], "fire + frost cancel: never a fusion"
    assert neighbours([], 1, 0, "fantasy", 1) == []
    v = json.loads(VECTORS.read_text(encoding="utf-8"))
    n = run_vectors(v, regen)
    if regen:
        VECTORS.write_text(json.dumps(v, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"evomap: {n} vector cases ok")


if __name__ == "__main__":
    from rpgtui.power import evomap as _e   # one module instance (store.VPath identity)
    _e.demo("--regen" in sys.argv)
