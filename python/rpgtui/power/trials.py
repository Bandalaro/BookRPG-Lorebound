"""trials.py — TESTS: sect tests, class advancement, guild exams, academy entrance... (docs/features/ladder-breakthroughs-
trials.md; power-system.md §5). Twin: rust/src/power/trials.rs; both read data/trials.json, pinned by data/trials_vectors.json.

One code-run shape for every institution. trial_start {institution, grade, kind} fixes 3-5 stages from the fixed set
(aptitude, endurance, bout, insight, character) and their targets (grade x the dial); trial_stage {approach, role?}
rolls one stage on the dice stream (one per turn) — ingenuity may swap the stage's role when the approach names it;
the last stage places the hero by score (outer / inner / core disciple, class granted / advanced, a rank badge) with
a TITLES.md row, rivals placed near (the AI names them) and a deed at the place's tier (rewards). A fail = a retry
date (or another institution). The AI invents the institution, examiners and flavour; code fixes stages, odds,
placement. TRIALS.md is code-owned.

  start(root, p, level)                      {ops, note} | {error}
  stage(root, p, cursor, seed, level)        {ops, note, rolls [(before, outcome, after)], cursor, deed?, title?} | {error}
  facts_lines(root)                          the open trial's next stage (or a pending retry date)
Check: python -m rpgtui.power.trials   (--regen rewrites the vectors' expected values)
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from . import ascend, power, rewards, skillatoms
from ..world import catalog, codex, difficulty
from ..core import clock, records
from ..games import diceledger
from ..items import loot
from .ascend import _fill
from ..core.store import P

DATA = Path(__file__).parent.parent / "data"
D = json.loads((DATA / "trials.json").read_text(encoding="utf-8"))
T = D["text"]
VECTORS = DATA / "trials_vectors.json"


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:40] or "trial"


def rows(root) -> list[dict]:
    return ascend.table_rows(ascend._read(root, D["file"]), {"trial", "state"})


def _latest(root) -> list[dict]:
    last = {}
    for r in rows(root):
        last[r["trial"]] = r
    return list(last.values())


def open_trial(root) -> dict | None:
    return next((r for r in _latest(root) if r["state"] == "open"), None)


def kind_of(kind, institution: str) -> str:
    k = str(kind or "").strip().lower()
    if k in D["kinds"]:
        return k
    text = f"{k} {institution}".lower()
    return next((kd for kd, ws in D["kind_words"] if any(w in text for w in ws)), "rank")


def n_stages(grade: int) -> int:
    return 3 + (grade >= 3) + (grade >= D["grade_max"])


def target(grade: int, level: str) -> int:
    return difficulty.adjust_target(D["target_base"] + grade, level)


def best_role(a: dict) -> str:
    return max(D["role_list"], key=lambda r: (a.get(r, 0), -D["role_list"].index(r)))


def stage_roles(stage: str, a: dict) -> list[str]:
    return [best_role(a)] if stage == "aptitude" else list(D["roles"][stage])


def _cap(a: dict, roles: list) -> int:
    return ascend.cap(a, roles[0], roles[1]) if len(roles) > 1 else skillatoms.capability(int(a.get(roles[0], 0)))


def swap_ok(approach: str, role: str, root=None) -> bool:
    """The ingenuity rule: the approach text names the role or a world attribute word feeding it."""
    text = f" {re.sub(r'[^a-z0-9]+', ' ', str(approach).lower())} "
    if f" {role} " in text:
        return True
    if root is None:
        return False
    from ..items import charsheet
    pf = power.profile_of(P(root))
    names = [a["name"] for a in charsheet.parse(P(root))["attributes"]] if (P(root) / "CHARACTER.md").is_file() else []
    return any(role in power.role_of(w, names, pf) and f" {re.sub(r'[^a-z0-9]+', ' ', w.lower()).strip()} " in text
               for w in names)


def placement(kind: str, pct: int) -> list | None:
    """[min %, label, tier, title] of the highest place the score reaches (None = failed)."""
    got = None
    for p in D["kinds"][kind]["places"]:
        if pct >= p[0]:
            got = p
    return got


def _stage_text(stages: list, i: int, grade: int, a: dict, lv: str) -> tuple[str, str, int]:
    roles = stage_roles(stages[i], a)
    return stages[i], "/".join(roles), target(grade, lv)


def start(root, p, level: str | None = None) -> dict:
    """The AI's {op: trial_start, institution, grade?, kind?}."""
    root = P(root)
    p = p if isinstance(p, dict) else {}
    inst = records._clean(str(p.get("institution") or ""))[:60]
    if not inst:
        return {"error": T["no_inst"]}
    o = open_trial(root)
    if o:
        return {"error": _fill(T["open"], institution=o["institution"])}
    lv = difficulty.read(root) if level is None else level
    sl = _slug(inst)
    mine = [r for r in rows(root) if r["trial"].rpartition(":")[0] == "trial:" + sl]
    if mine and mine[-1]["state"] == "failed" and ascend._n(mine[-1].get("retry_after")) > clock.now(root):
        return {"error": _fill(T["wait"], institution=inst,
                               date=clock.render(ascend._n(mine[-1]["retry_after"]), clock.calendar(root)))}
    g = p.get("grade")
    grade = min(D["grade_max"], max(1, g)) if isinstance(g, int) and not isinstance(g, bool) else 1
    kind = kind_of(p.get("kind"), inst)
    once = ascend.once(root)
    if once:
        return {"error": once}
    stages = D["kinds"][kind]["stages"][:n_stages(grade)]
    st, roles, tg = _stage_text(stages, 0, grade, ascend.attrs(root, power.profile_of(root)), lv)
    tid = f"trial:{sl}:{len({r['trial'] for r in mine}) + 1}"
    return {"ops": [{"op": "row", "file": D["file"], "create": D["head"], "why": "trial (code)", "values": {
        "trial": tid, "institution": inst, "kind": kind, "grade": str(grade), "stages": ",".join(stages), "scores": "",
        "state": "open", "placement": "", "retry_after": ""}}],
        "note": _fill(T["start"], institution=inst, kind=kind, grade=grade, stages=", ".join(stages), stage=st,
                      roles=roles, target=tg)}


def stage(root, p, cursor: int | None = None, seed: int | None = None, level: str | None = None) -> dict:
    """The AI's {op: trial_stage, approach, role?}: the open trial's next stage."""
    root = P(root)
    p = p if isinstance(p, dict) else {}
    o = open_trial(root)
    if not o:
        return {"error": T["none"]}
    approach = records._clean(str(p.get("approach") or ""))
    if not approach:
        return {"error": T["no_approach"]}
    once = ascend.once(root)
    if once:
        return {"error": once}
    lv = difficulty.read(root) if level is None else level
    pf = power.profile_of(root)
    a = ascend.attrs(root, pf)
    stages, grade = [s for s in o["stages"].split(",") if s], ascend._n(o["grade"]) or 1
    scores = [ascend._n(x) for x in o["scores"].split(",") if x.strip()]
    i, inst = len(scores), o["institution"]
    sname = stages[i]
    roles, swap = stage_roles(sname, a), ""
    want = str(p.get("role") or "").strip().lower()
    if want in D["role_list"] and want not in roles:
        if swap_ok(approach, want, root):
            roles, swap = [want], _fill(T["swap"], role=want)
        else:
            swap = _fill(T["swap_no"], role=want)
    seed, cursor = ascend.seed_cursor(root, seed, cursor)
    ob = ascend.roll(f"trial {sname}", _cap(a, roles), 0, target(grade, lv), seed, cursor)
    pts = D["degree_points"].get(ob["degree"], 0)
    scores.append(pts)
    ops, extra = [], []
    if sname == "aptitude":
        extra.append(_fill(T["affinity"], aff=" · ".join(f"{r} {a.get(r, 0)}" for r in D["role_list"])))
    if sname == "endurance":
        sta = ascend._tracks(root, pf).get("stamina")
        if sta:
            ops.append({"op": "stat", "key": sta[0], "delta": -grade, "why": "trial endurance (code)"})
            extra.append(_fill(T["strain"], pool=sta[0], n=grade))
    note = _fill(T["stage"], institution=inst, i=i + 1, n=len(stages), stage=sname,
                 roll=ascend.roll_text("", ob).strip(), pts=pts, swap=swap)
    note += "".join(" " + x for x in extra)
    vals = {"scores": ",".join(map(str, scores))}
    out = {"rolls": [(cursor, ob, cursor + 2)], "cursor": cursor + 2}
    if i + 1 < len(stages):
        st, rs, tg = _stage_text(stages, i + 1, grade, a, lv)
        note += _fill(T["next"], stage=st, roles=rs, target=tg)
    else:
        pct = min(100, sum(scores) * 100 // (3 * len(stages)))
        pl, places = placement(o["kind"], pct), D["kinds"][o["kind"]]["places"]
        if pl:
            k = places.index(pl)
            title = _fill(pl[3], institution=inst)[:loot.D["name_max"]]
            t = loot.add_title(root, {"title": title, "perk": "renown", "reason": f"{inst} trial"})
            if "ops" in t:
                ops += t["ops"]
                out["title"] = title
            d = rewards.deed(root, {"what": f"{pl[1]} at {inst}", **D["deed"][pl[2]]})
            if "deed" in d:
                out["deed"] = d
            vals.update(state="passed", placement=pl[1])
            note += "\n" + _fill(T["placed"], institution=inst, pct=pct, label=pl[1], tier=pl[2],
                                 above=places[k + 1][1] if k + 1 < len(places) else T["rival_top"],
                                 below=places[k - 1][1] if k else T["rival_none"])
            if loot.class_of(root) is None:   # the institution grants a class (catalog menu, CLASS-01 store)
                gc = grant_class(root, inst, o["kind"], p.get("archetype"), a)
                ops += gc.get("ops") or []
                note += gc["note"]
        else:
            retry = clock.now(root) + D["retry_days"] * grade * 1440
            vals.update(state="failed", retry_after=str(retry))
            note += "\n" + _fill(T["failed"], institution=inst, pct=pct, date=clock.render(retry, clock.calendar(root)))
    ops.append({"op": "row", "file": D["file"], "match": {"trial": o["trial"]}, "values": vals, "why": "trial (code)"})
    out.update(ops=ops, note=note)
    return out


def facts_lines(root) -> str:
    """clock.FACTS provider: the open trial's next stage, or a pending retry date ('' otherwise)."""
    root = P(root)
    o = open_trial(root)
    if o:
        stages = [s for s in o["stages"].split(",") if s]
        scores = [x for x in o["scores"].split(",") if x.strip()]
        if len(scores) >= len(stages):
            return ""
        grade = ascend._n(o["grade"]) or 1
        st, rs, tg = _stage_text(stages, len(scores), grade, ascend.attrs(root, power.profile_of(root)), difficulty.read(root))
        line = _fill(T["fact"], institution=o["institution"], kind=o["kind"], grade=grade, i=len(scores) + 1,
                     n=len(stages), stage=st, roles=rs, target=tg, scores=",".join(scores) or "-")
        from . import institution   # skill-smith.md: the Institution writer's record (examiners, creed) once it exists
        rec = institution.get(root, o["institution"])
        return line + ("\n" + institution.facts_line(rec) if rec else "")
    now = clock.now(root)
    wait = [r for r in _latest(root) if r["state"] == "failed" and ascend._n(r.get("retry_after")) > now]
    return _fill(T["retry_fact"], institution=wait[-1]["institution"],
                 date=clock.render(ascend._n(wait[-1]["retry_after"]), clock.calendar(root))) if wait else ""


def lens_of(root) -> str:
    """The lens text catalog resolves: the profile's lens id, else the campaign's genre words."""
    c = power._campaign(P(root))
    return power.profile_of(P(root))["lens"] or f"{c.get('genre_lens', '')} {c.get('genre', '')}".strip()


def grant_class(root, inst: str, kind: str, archetype, a: dict) -> dict:
    """A placement for a classless hero: the archetype the AI named if this institution can grant it
    (catalog.trial_classes), else the best fit to the hero's roles (primary x2 + secondary; first on a tie);
    stored through loot.set_class(card proposal). -> {ops, note}."""
    lens = lens_of(root)
    cards = catalog.trial_classes(lens, f"{inst} {kind}")
    want = catalog.class_for(lens, archetype) if isinstance(archetype, str) and archetype.strip() else None
    card = want if want and want["id"] in {c["id"] for c in cards} else None
    if card is None and cards:
        card = max(cards, key=lambda c: (2 * a.get(c["roles"][0], 0) + a.get(c["roles"][1], 0), -cards.index(c)))
    r = loot.set_class(root, card["proposal"]) if card else {"error": "no card"}
    if "error" in r:
        return {"ops": [], "note": T["class_ask"]}
    return {"ops": r["ops"], "note": _fill(T["class_granted"], name=card["proposal"]["archetype"],
                                           skills=", ".join(card["proposal"]["skills"]), institution=inst)}


# ---------------------------------------------------------------- foes (the bestiary in play)

F = D["foes"]
FT = F["text"]


def foe_rows(root) -> list[dict]:
    return ascend.table_rows(ascend._read(root, F["file"]), {"foe", "family", "state"})


def _card(root, r: dict) -> dict | None:
    c = catalog.monster(r["family"], r["role"], r["tier"], lens_of(root), ascend._n(r["seed"]))
    if c:
        c = dict(c, name=r["name"] or c["name"], foe=r["foe"])
    return c


def room_foes(root, seen=()) -> list[dict]:
    """The foes of the filled, uncleared dungeon room the hero stands in (explore room contents) as cards: each foe
    text whose family catalog.room_foe can read (the lair's first foe is its boss). Id `foe:<room slug>-<n>`, seed =
    dice seed + room num * 10 + n. A foe with a FOES.md row (`seen`: slain / gone / present) is left out."""
    from ..world import explore
    rid = explore._pos(root)["here"]
    r = explore.room(root, rid) if rid.startswith("room:") else None
    if not r or r["state"] != "filled" or r["cleared"]:
        return []
    out = []
    for i, t in enumerate((r["contents"] or {}).get("foes") or []):
        f, fid = catalog.room_foe(t, bool(r["final"]) and i == 0), f"foe:{rid[5:]}-{i + 1}"
        sd = diceledger.seed_of(root) + int(r["num"]) * 10 + i
        c = catalog.monster(f["family"], f["role"], f["tier"], lens_of(root), sd) if f and fid not in seen else None
        if c:
            out.append(dict(c, name=records._clean(t)[:60] or c["name"], foe=fid, room=rid, seed=sd))
    return out


def present(root) -> list[dict]:
    """Cards of the foes present: FOES.md rows in state present, in order, then the foes of the dungeon room the
    hero stands in (room_foes)."""
    last = {}
    for r in foe_rows(root):
        last[r["foe"]] = r
    return [c for c in (_card(root, r) for r in last.values() if r["state"] == "present") if c] + room_foes(root, last)


def foe(root, p) -> dict:
    """The AI's {op: foe, family, role, tier, name?} (a fight starts) or {op: foe, act: slain|gone, id}."""
    root = P(root)
    p = p if isinstance(p, dict) else {}
    act = str(p.get("act") or "").strip().lower()
    here = present(root)
    if act:
        if act not in ("slain", "gone"):
            return {"error": FT["act"]}
        fid = str(p.get("id") or "").strip()
        c = next((x for x in here if x["foe"] == fid), None)
        if not c:
            return {"error": _fill(FT["none"], id=fid or "?")}
        row = {"op": "row", "file": F["file"], "match": {"foe": fid}, "values": {"state": act}, "why": "foe (code)"}
        if c.get("room"):   # a room foe has no FOES.md row yet: its end writes one
            row = {"op": "row", "file": F["file"], "create": F["head"], "why": "foe (code)", "values": {
                "foe": fid, "family": c["family"], "role": c["role"], "tier": c["tier"], "name": c["name"],
                "seed": str(c["seed"]), "state": act}}
        out = {"ops": [row],
               "note": _fill(FT[act], name=c["name"], hunt=c["hunt"]["tier"])}
        if act == "slain" and c["hunt"]["tier"] in F["deed"]:
            d = rewards.deed(root, {"what": f"{c['name']} slain", **F["deed"][c["hunt"]["tier"]]})
            if "deed" in d:
                out["deed"] = d
        return out
    rows = foe_rows(root)
    seed = diceledger.seed_of(root) + len(rows)
    fam, role, tier = (str(p.get(k) or "").strip().lower() for k in ("family", "role", "tier"))
    c = catalog.monster(fam, role, tier, lens_of(root), seed)
    if not c:
        return {"error": _fill(FT["bad"], families=", ".join(f["id"] for f in catalog.B["families"]),
                               roles=", ".join(sorted(catalog.B["roles"])), tiers=", ".join(catalog.B["tier_order"]))}
    if len(here) >= F["max_present"]:
        return {"error": _fill(FT["full"], n=len(here))}
    fid = f"foe:{len(rows) + 1}"
    name = records._clean(str(p.get("name") or ""))[:60] or c["name"]
    note = _fill(FT["here"], id=fid, name=name, family=fam, role=role, tier=tier)
    ce = catalog.codex_entry(c)
    if store_save(root) and not any(e["id"] == ce["id"] for e in codex.all_entries(root)):
        if not codex.add(root, ce).get("errors"):   # first meeting: the family's entry, locked until learned
            note += _fill(FT["codex"], title=ce["title"])
    return {"ops": [{"op": "row", "file": F["file"], "create": F["head"], "why": "foe (code)", "values": {
        "foe": fid, "family": fam, "role": role, "tier": tier, "name": name, "seed": str(seed), "state": "present"}}],
        "note": note}


def store_save(root) -> bool:
    from ..core.store import is_save
    return is_save(root)


def foes_facts(root) -> str:
    """clock.FACTS provider: catalog.facts_lines for the foes present + their ids ('' none)."""
    cs = present(root)
    if not cs:
        return ""
    return catalog.facts_lines(root, cs) + "\n" + _fill(FT["ids"], list=", ".join(f"{c['foe']} = {c['name']}" for c in cs))


def run(root, op: str, c: dict, cursor=None) -> dict:
    """engine dispatch for breakthrough / trial_start / trial_stage / foe."""
    p = {k: v for k, v in c.items() if k not in ("op", "why")}
    if op == "foe":
        return foe(root, p)
    if op == "breakthrough":
        return ascend.breakthrough(root, p, cursor)
    return start(root, p) if op == "trial_start" else stage(root, p, cursor)


# ---------------------------------------------------------------- vectors + self-check

def call(root, fn: str, a: dict):
    if fn == "kind_of":
        return kind_of(a.get("kind"), a["institution"])
    if fn == "placement":
        return placement(a["kind"], a["pct"])
    if fn == "swap_ok":
        return swap_ok(a["approach"], a["role"], root if a.get("save") else None)
    if fn == "facts":
        return facts_lines(root)
    if fn == "foe":
        return foe(root, a["p"])
    if fn == "foes_facts":
        return foes_facts(root)
    if fn in ("start", "stage"):
        ascend._DONE.clear()
        r = start(root, a["p"], a.get("level")) if fn == "start" else stage(root, a["p"], 0, a.get("seed", 1), a.get("level"))
        if "rolls" in r:
            r["rolls"] = [[b, o, e] for b, o, e in r["rolls"]]
        return r
    raise ValueError(fn)


ROOM_FIXTURE = {
    "CAMPAIGN.md": "# CAMPAIGN\n| field | value |\n|---|---|\n| genre | dark fantasy |\n| rng_seed | 7 |\n",
    "STATE.md": "# STATE\n| field | value |\n|---|---|\n| character_id | mira |\n| position | location=room:barrow-1-2 |\n",
    "EXPLORE.md": "# Explore\n\n## dungeon\n\n| id | place | name | theme | boss | floors | state | since |\n"
                  "|---|---|---|---|---|---|---|---|\n| dungeon:barrow | loc:barrow | The Barrow | a damp tomb | the Barrow-King "
                  "| [\"The Halls\"] | open | 0 |\n\n## room\n\n| id | dungeon | floor | num | name | key | final | state | "
                  "cleared | contents | since |\n|---|---|---|---|---|---|---|---|---|---|---|\n| room:barrow-1-2 | "
                  "dungeon:barrow | 1 | 2 | Bone Hall |  | 0 | filled | 0 | {\"desc\":\"Niches of skulls.\",\"foes\":"
                  "[\"Ghoul sentry\",\"Ghoul caster\",\"a strange glimmer\"],\"items\":[],\"keys\":[],\"traps\":[]} | 0 |\n"}


def _room_check() -> None:
    """dungeon room foes are present cards (rust: trials_room_foes)."""
    from ..core import store
    with store.tempdir() as td:
        src = Path(td) / "src"
        src.mkdir()
        for f, t in ROOM_FIXTURE.items():
            (src / f).write_text(t, encoding="utf-8")
        save = store.import_folder(src, Path(td) / "db")
        root = save.root
        got = [(c["foe"], c["family"], c["role"], c["tier"], c["name"]) for c in present(root)]
        assert got == [("foe:barrow-1-2-1", "undead", "brute", "standard", "Ghoul sentry"),
                       ("foe:barrow-1-2-2", "undead", "caster", "standard", "Ghoul caster")], got
        assert "foe:barrow-1-2-2 = Ghoul caster" in foes_facts(root)
        r = foe(root, {"act": "slain", "id": "foe:barrow-1-2-1"})
        assert r["ops"][0]["values"]["state"] == "slain" and r["ops"][0]["create"], r
        records.apply(root, r["ops"], {})
        assert [c["foe"] for c in present(root)] == ["foe:barrow-1-2-2"]
        save.close()


def demo(regen: bool = False) -> None:
    assert n_stages(1) == 3 and n_stages(3) == 4 and n_stages(5) == 5
    assert kind_of("", "Azure Cloud Sect") == "sect" and kind_of("guild", "Hunters") == "rank"
    assert kind_of("class", "x") == "class" and kind_of(None, "Job Advancement Hall") == "class"
    assert placement("sect", 34) is None and placement("sect", 65)[1] == "inner disciple"
    assert placement("sect", 100)[2] == "epic"
    assert swap_ok("I read the seal's logic with my mind", "mind") and not swap_ok("I punch it", "mind")
    assert best_role({"mind": 3, "spirit": 3}) == "mind" and best_role({}) == "force"
    _room_check()
    v = json.loads(VECTORS.read_text(encoding="utf-8"))
    n = ascend.run_vectors(v, regen, call)
    if regen:
        VECTORS.write_text(json.dumps(v, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"trials: {n} vector cases ok")


if __name__ == "__main__":
    from rpgtui.power import trials as _t   # one module instance (store.VPath identity)
    _t.demo("--regen" in sys.argv)
