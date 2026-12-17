"""learning.py — LEARNING ITEMS (docs/features/learning-items.md; power-system.md §6). Twin: rust/src/power/learning.rs; both
read data/learning.json and are pinned by data/learning_vectors.json.

The AI invents a learning item as a loot request with a `learn` block ({op: loot, name, rarity, learn: {kind, teaches
[{name?, atoms, effect}], memory?}}); loot.add calls on_loot, which gates it (the world's era words: an instant skill
book / chip only where the era has one), sizes it by grade (= loot rarity) and writes LEARNING.md rows. Then:
  study    {item, duration, skill?}  manual / grimoire / inheritance: sessions of comprehension rolls (mind) on the dice
                                     stream while the clock passes; a consumable book / rune: learned at once (rank 1)
  install  {item}                    a chip / memory chip into a slot (slot limit, a glitch roll = the risk)
  remove   {item | mark, broken?}    a chip out (free), or a body mark off (it costs blood; a cursed one holds)
  inscribe {item | place, skill?, name?, mark? {kind, group}, rarity?, curse?, materials}  a rune on gear, or a
                                     MARK on the body (tattoo, brand, sect mark, cyber-tattoo), inside LOOT caps
Done -> the skill on the sheet at rank 1 (skillfx.define with the item's atoms, envelope lifted to the grade floor),
or a predicted evolution-map node opened (a manual whose atoms ARE that node). Names the AI left blank are the
Skill-smith's (hidden in game.db until studied), else smith.template_name.

  on_loot(root, name, prop) / run(root, op, c, cursor) / facts_lines(root) / marks(root) / smith_jobs(root)
  decorate(root, m)  the evolution map hook: studied nodes + the carried grimoire's skills
Check: python -m rpgtui.power.learning   (--regen rewrites the vectors' expected values)
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from . import ascend, power, practice, skillatoms, skillfx
from ..items import charsheet
from ..core import clock, pipeline
from ..world import difficulty, needs
from ..core.engine_native import state_map
from ..core.store import P

DATA = Path(__file__).parent.parent / "data"
D = json.loads((DATA / "learning.json").read_text(encoding="utf-8"))
T = D["text"]
RAR = ["common", "uncommon", "rare", "epic", "legendary"]   # = loot.json rarities (grade index)
GRADES = ["common", "fine", "masterwork"]                    # = trade.json grades (the ware price path)
VECTORS = DATA / "learning_vectors.json"
WHY = "learning (code)"


def _fill(s: str, **v) -> str:
    for k, x in v.items():
        s = s.replace("{" + k + "}", str(x))
    return s


def _clean(v, n: int) -> str:
    return " ".join(str(v).split()).replace("|", "/")[:n].strip() if isinstance(v, (str, int)) and not isinstance(v, bool) else ""


def _n(s) -> int:
    s = str(s or "").strip()
    return int(s) if s.isascii() and s.isdigit() and len(s) <= 9 else 0


def _g(r: dict) -> int:
    return RAR.index(r["grade"]) if r.get("grade") in RAR else 0


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(s).lower()).strip("-")[:40] or "item"


def _atoms(cell) -> list[str]:
    return sorted({x for x in str(cell or "").split("+") if x and x != "-"})


# ---------------------------------------------------------------- the world's words

def era(root) -> dict:
    """The era row for this campaign: the profile's lens id, then any era key in the genre text, then derived from
    the profile's power tier."""
    pf = power.profile_of(root)
    c = power._campaign(root)
    text = skillatoms._key(f"{c.get('genre_lens', '')} {c.get('genre', '')}")
    for e in D["eras"]:
        if pf["lens"] and pf["lens"] in e["keys"]:
            return e
    for e in D["eras"]:
        if any(k in text for k in e["keys"]):
            return e
    want = D["derived"].get(pf["power"], "mythic")
    return next(e for e in D["eras"] if e["id"] == want)


def word(e: dict, kind: str) -> str:
    return e.get(kind) or e["manual"]


# ---------------------------------------------------------------- the save

def _text(root) -> str:
    p = P(root) / D["file"]
    return p.read_text(encoding="utf-8").replace("\r\n", "\n") if p.is_file() else ""


def items(root) -> list[dict]:
    """LEARNING.md learning-item rows (the latest row per item + n)."""
    out = {}
    for r in ascend.table_rows(_text(root), {"item", "n", "teaches"}):
        out[(r["item"].lower(), r["n"])] = r
    return list(out.values())


def inscriptions(root) -> list[dict]:
    return [r for r in ascend.table_rows(_text(root), {"on", "mark", "curse"}) if r.get("state") == "active"]


def _carried(root) -> dict:
    root = P(root)
    return {it["item"].lower(): it for it in charsheet.parse(root)["items"]} if (root / "CHARACTER.md").is_file() else {}


def _mine(root, name) -> list[dict]:
    """The carried learning item's rows (n order)."""
    low = str(name or "").strip().lower()
    if not low or low not in _carried(root):
        return []
    return sorted([r for r in items(root) if r["item"].lower() == low], key=lambda r: _n(r["n"]))


def _key(r: dict) -> str:
    return f"learn:{_slug(r['item'])}#{r['n']}"


def _row_op(vals: dict, match: dict | None = None) -> dict:
    op = {"op": "row", "file": D["file"], "values": vals, "why": WHY}
    if match:
        op["match"] = match
    else:
        op["create"] = D["head"] if "item" in vals else D["ihead"]
    return op


def _known(root) -> set:
    from . import ladder
    return {s["skill"] for s in ladder.skills(P(root))}


def _realm_gate(root, g: int) -> int:
    """The realm a grade needs (0 = none: no ladder in this world, or a low grade)."""
    return D["realm_need"][g] if power.profile_of(root).get("ladder") else 0


def _name(root, r: dict) -> tuple[str, str]:
    """(name, about) of what a row teaches: the AI's, the Smith's hidden one (now revealed), or the code name."""
    if r["teaches"] not in ("", "?"):
        return r["teaches"], ""
    from . import smith
    s = smith.name_for(P(root), _key(r))
    if s and s["state"] in ("hidden", "shown"):
        x = smith.reveal(P(root), _key(r))
        return x["name"], x["about"]
    return smith.template_name(_atoms(r["atoms"])), ""


def _learn(root, r: dict) -> dict:
    """The row's skill at rank 1: sheet row + skillfx.define (atoms) with the grade's envelope floor."""
    nm, about = _name(root, r)
    sid = practice.normalize_skill(nm)[0]
    if sid in _known(root):
        return {"error": _fill(T["known"], skill=nm)}
    eff = r["effect"] if r["effect"] not in ("", "-") else _fill(T["desc"], item=r["item"])
    d = skillfx.define(root, nm, {"effect": eff, "atoms": _atoms(r["atoms"])}, 1, granted=1)
    if "error" in d:
        return {"error": d["error"]}
    fl = D["floor"][_g(r)]
    for o in d["ops"]:
        v = o.get("values") or {}
        if fl and o.get("file") == skillfx.FILE and "atoms" in v:
            v["floor"] = str(max(fl, _n(v.get("floor"))))
    sheet = practice._sheet_ops(practice._read(P(root), "CHARACTER.md"), nm, sid, None, 1, False)
    for o in sheet:
        if "desc" in (o.get("values") or {}):
            o["values"]["desc"] = _fill(T["desc"], item=r["item"])
    return {"ops": sheet + d["ops"], "name": nm, "about": about}


# ---------------------------------------------------------------- a new learning item (loot.add hook)

def _teaches(L: dict) -> list:
    t = L.get("teaches")
    return [t] if isinstance(t, dict) else [x for x in t if isinstance(x, dict)] if isinstance(t, list) else []


def on_loot(root, name: str, prop: dict) -> dict:
    """loot.add's hook for a prop with a `learn` block -> {rarity, kind (CHARACTER item kind), ops, note} or {error}."""
    root = P(root)
    L = prop.get("learn") if isinstance(prop.get("learn"), dict) else {}
    kind = str(L.get("kind") or "").strip().lower()
    if kind not in D["kinds"]:
        return {"error": T["bad_kind"]}
    e = era(root)
    if kind == "instant" and not e["instant"]:
        return {"error": _fill(T["no_instant"], manual=e["manual"])}
    if kind == "memory" and not e["memory"]:
        return {"error": T["no_memory"]}
    rarity = str(prop.get("rarity") or "").strip().lower()
    rarity = rarity if rarity in RAR else RAR[0]
    tier, cnt = "", 0
    if kind == "inheritance":
        from . import rewards
        tier = rewards.current_tier(root)
        if not tier:
            return {"error": T["no_deed"]}
        cnt, rarity = D["inherit"][tier]
    g = RAR.index(rarity)
    cnt = cnt if kind == "inheritance" else D["teach_max"][g] if kind == "grimoire" else 1
    known, ents = _known(root), []
    if kind == "memory":
        txt = _clean(L.get("memory"), D["effect_max"])
        if not txt:
            return {"error": T["no_memtext"]}
        ents = [("-", [], txt)]
    for t in _teaches(L)[:cnt] if kind != "memory" else []:
        a = t.get("atoms")
        at = skillatoms.validate(a.split(",") if isinstance(a, str) else a if isinstance(a, list) else [])["atoms"]
        if not at:
            continue
        nm = _clean(t.get("name"), D["name_max"])
        if nm and practice.normalize_skill(nm)[0] in known:
            return {"error": _fill(T["known"], skill=nm)}
        ents.append((nm or "?", sorted(set(at)), _clean(t.get("effect"), D["effect_max"]) or "-"))
    if not ents:
        return {"error": _fill(T["no_teach"], name=name)}
    form = "install" if kind == "memory" else e["form"] if kind == "instant" else "study"
    unl, owner, line = "-", "", ""
    if kind == "manual":   # a manual whose atoms ARE a predicted node of an owned skill opens that node
        from . import evomap
        k = skillatoms.kind_key(ents[0][1])
        for o in evomap.map(root)["owned"]:
            hit = next((n for n in o["next"] if n["kind_key"] == k), None)
            if hit and unl == "-":
                unl, owner, line = k, o["name"], skillatoms.kind_line(ents[0][1])
    rows = []
    for i, (nm, at, eff) in enumerate(ents):
        rows.append({"item": name, "n": str(i + 1), "kind": kind, "form": form, "grade": rarity, "teaches": nm,
                     "atoms": skillatoms.kind_key(at) or "-", "effect": eff,
                     "rank": str(D["grimoire_rank"][g] if kind in ("grimoire", "inheritance") else 1),
                     "unlocks": unl if i == 0 else "-", "sessions": "0",
                     "need": str(D["need"][g] if form == "study" else 0), "state": "sealed"})
    ops, extra = [], ""
    if kind == "inheritance":   # the master's first technique passes to the hero at once
        got = _learn(root, rows[0])
        if "error" in got:
            return got
        ops += got["ops"]
        rows[0].update(teaches=got["name"], state="learned")
        extra = " " + _fill(T["inherit"], word=word(e, kind), tier=tier, n=len(rows), grade=rarity) + " " + \
            _fill(T["learned"], skill=got["name"], rank=practice.rank_name(1), item=name,
                  about=f" ({got['about']})" if got["about"] else "", fx=T["fx_learn"])
    ops = [_row_op(r) for r in rows] + ops
    cls, gi = D["ware"][g]
    if unl != "-":
        note = _fill(T["added_unlock"], word=word(e, kind), grade=rarity, owner=owner, line=line)
    elif kind == "memory":
        note = _fill(T["added_memory"], word=word(e, kind), grade=rarity)
    else:
        what = ", ".join(f"{r['teaches'] if r['teaches'] != '?' else T['unread']} ({skillatoms.kind_line(_atoms(r['atoms']))})"
                         for r in rows)
        note = _fill(T["added"], word=word(e, kind), grade=rarity, what=what, cls=cls, g=GRADES[gi])
    ck = "consumable" if form == "consume" else "trinket" if form == "install" else "misc"
    return {"rarity": rarity, "kind": ck, "ops": ops, "note": note + extra}


# ---------------------------------------------------------------- study / install / remove / inscribe

def _roll(what: str, cap: int, target: int, seed: int, cursor: int) -> dict:
    return pipeline.roll_checks({"checks": [{"actor": "hero", "action": what, "stakes": "learning", "capability": cap,
                                             "situational": 0, "target": target, "opposed_by": "",
                                             "opp_capability": 0, "opp_situational": 0}]}, seed, cursor)[0]


def _pick(rows: list, which) -> dict | None:
    w = str(which or "").strip().lower()
    if w:
        return next((r for r in rows if r["teaches"].lower() == w or r["n"] == w), None)
    return next((r for r in rows if r["state"] != "learned"), None)


def _karma_gate(root, item: str) -> str:
    from ..items import loot   # lazy: loot imports learning; karma.md gates (a holy sutra, a demonic grimoire)
    return loot.karma_gate(root, item)


def study(root, c: dict, cursor=None, seed=None, level=None) -> dict:
    root = P(root)
    rows = _mine(root, c.get("item"))
    if not rows:
        return {"error": _fill(T["not_item"], name=_clean(c.get("item"), 60))}
    if rows[0]["form"] == "install":
        return {"error": _fill(T["install_it"], name=rows[0]["item"])}
    kg = _karma_gate(root, rows[0]["item"])
    if kg:
        return {"error": kg}
    r = _pick(rows, c.get("skill"))
    if r is None or r["state"] == "learned":
        return {"error": _fill(T["done_all"], name=rows[0]["item"])}
    g = _g(r)
    need_r = _realm_gate(root, g)
    if need_r > ascend.realm(root):
        return {"error": _fill(T["realm"], name=r["item"], grade=r["grade"], realm=need_r, have=ascend.realm(root))}
    match = {"item": r["item"], "n": r["n"]}
    if r["form"] == "consume":   # a skill book / rune: learned at once, spent
        got = _learn(root, r)
        if "error" in got:
            return got
        note = _fill(T["learned"], skill=got["name"], rank=practice.rank_name(1), item=r["item"],
                     about=f" ({got['about']})" if got["about"] else "", fx=T["fx_learn"]) + " " + _fill(T["used_up"], item=r["item"])
        return {"ops": [{"op": "item", "name": r["item"], "qty": -1, "why": WHY}] + got["ops"] +
                [_row_op({"teaches": got["name"], "state": "learned"}, match)], "note": note,
                "fx": [{"event": "level_up", "archetype": "Learned", "rank": got["name"]}]}
    lv = difficulty.read(root) if level is None else level
    cal = clock.calendar(root)
    dur = str(c.get("duration") or "").strip()
    want = clock.parse_duration(dur, cal) if dur else None
    spent = c.get("spent") if want is None and isinstance(c.get("spent"), int) and c["spent"] > 0 else 0
    if want is None and not spent:   # live 12-16: no duration = the time this turn already passed (engine "spent")
        return {"error": T["no_duration"]}
    sm = D["session_minutes"]
    if (want or spent) < sm:
        return {"error": _fill(T["short"], mins=sm)}
    t0 = clock.now(root)
    if spent:   # the turn's clock already moved and ticked the needs: count its sessions, pass nothing again
        res, ops = {"minutes": min(spent // sm, D["max_sessions"]) * sm, "stopped": False, "due": []}, []
    else:
        res = clock.pass_time(root, min(want // sm, D["max_sessions"]) * sm, "timeskip")
        if "error" in res:
            return {"error": res["error"]}
        t1 = t0 + res["minutes"]
        needs.tick(root, t0, t1)
        ops = list(needs.effects(root, lv, t0, t1)["ops"])
    seed, cursor = ascend.seed_cursor(root, seed, cursor)
    a = ascend.attrs(root, power.profile_of(root))
    cap = skillatoms.capability(int(a.get("mind", 0)), int(a.get("spirit", 0)))
    tg = difficulty.adjust_target(D["target"][g], lv)
    rolls, cc, prog, said = [], cursor, 0, []
    for _ in range(res["minutes"] // sm):
        o = _roll("comprehension", cap, tg, seed, cc)
        rolls.append((cc, o, cc + 2))
        cc += 2
        prog += D["progress"].get(o["degree"], 0)
        said.append(_fill(T["session"], total=o["total"], target=tg, degree=o["degree"]))
    need = _n(r["need"])
    have = min(need, _n(r["sessions"]) + prog)
    note = _fill(T["study"], item=r["item"], spent=clock.span_text(res["minutes"], cal), n=len(rolls),
                 rolls="; ".join(said) or "-", have=have, need=need)
    if res["stopped"]:
        note += " " + _fill(T["interrupted"], item=r["item"], spent=clock.span_text(res["minutes"], cal),
                            why="; ".join(w for *_x, w in res["due"]) or "a timed event")
    vals, fx = {"sessions": str(have), "state": "studying"}, []
    if have >= need and r["unlocks"] not in ("", "-"):
        from . import evomap
        owner = next((o["name"] for o in evomap.map(root)["owned"] for n in o["next"] if n["kind_key"] == r["unlocks"]), "?")
        vals["state"] = "learned"
        note += " " + _fill(T["unlocked"], item=r["item"], owner=owner, line=skillatoms.kind_line(_atoms(r["unlocks"])),
                            atoms=", ".join(_atoms(r["unlocks"])), fx=T["fx_learn"])
        fx.append({"event": "level_up", "archetype": "Studied", "rank": r["item"]})
    elif have >= need:
        got = _learn(root, r)
        if "error" in got:
            return got
        ops += got["ops"]
        vals.update(state="learned", teaches=got["name"])
        note += " " + _fill(T["learned"], skill=got["name"], rank=practice.rank_name(1), item=r["item"],
                            about=f" ({got['about']})" if got["about"] else "", fx=T["fx_learn"])
        fx.append({"event": "level_up", "archetype": "Learned", "rank": got["name"]})
    ops.append(_row_op(vals, match))
    return {"ops": ops, "note": note, "rolls": rolls, "cursor": cc, "fx": fx}


def _slots(root) -> tuple[int, int]:
    used = len({r["item"].lower() for r in items(root) if r["state"] == "installed"})
    return used, D["chip_slots"] + ascend.realm(root)


def _what(r: dict) -> str:
    if r["kind"] == "memory":
        return "a memory"
    nm = r["teaches"] if r["teaches"] not in ("", "?") else T["unread"]
    return f"{nm} at {practice.rank_name(_n(r['rank']))}"


def install(root, c: dict, cursor=None, seed=None, level=None) -> dict:
    root = P(root)
    rows = _mine(root, c.get("item"))
    if not rows:
        return {"error": _fill(T["not_item"], name=_clean(c.get("item"), 60))}
    r = rows[0]
    if r["form"] != "install":
        return {"error": _fill(T["study_it"], name=r["item"])}
    if r["state"] == "installed":
        return {"error": _fill(T["installed"], name=r["item"])}
    e = era(root)   # full-4: an era with no chips installs none, whatever the item row says (the GM's word too)
    if not e["instant"] and not e["memory"]:
        return {"error": _fill(T["no_instant"], manual=e["manual"])}
    kg = _karma_gate(root, r["item"])
    if kg:
        return {"error": kg}
    need_r = _realm_gate(root, _g(r))
    if need_r > ascend.realm(root):
        return {"error": _fill(T["realm"], name=r["item"], grade=r["grade"], realm=need_r, have=ascend.realm(root))}
    used, mx = _slots(root)
    if used >= mx:
        return {"error": _fill(T["slots"], used=used, max=mx)}
    lv = difficulty.read(root) if level is None else level
    seed, cursor = ascend.seed_cursor(root, seed, cursor)
    tg = difficulty.adjust_target(D["glitch_target"][_g(r)], lv)
    o = _roll("install", ascend.cap(ascend.attrs(root, power.profile_of(root)), "vigor", "spirit"), tg, seed, cursor)
    ops, vals = [], {"state": "installed", "sessions": "1"}
    if o["degree"] in ("failure", "complication"):
        hops, vital, loss = ascend._hurt(ascend._tracks(root, power.profile_of(root)), D["glitch_vital_pct"])
        ops += hops
        roll = _fill(T["glitch"], vital=vital, loss=loss)
    else:
        roll = T["clean"]
    if r["kind"] == "memory" and r["sessions"] == "0":   # the memory joins what the hero knows (knows-scoped)
        ops.append({"op": "row", "file": "KNOWLEDGE.md", "why": WHY,
                    "values": {"owner": "@protagonist", "status": "known", "class": "character-known",
                               "content": _fill(T["memory_row"], item=r["item"], text=r["effect"]), "source": r["item"]}})
    elif r["kind"] != "memory" and r["teaches"] == "?":
        nm, _a = _name(root, r)
        vals["teaches"] = nm
        r = {**r, "teaches": nm}
    ops.append(_row_op(vals, {"item": r["item"], "n": r["n"]}))
    return {"ops": ops, "rolls": [(cursor, o, cursor + 2)], "cursor": cursor + 2,
            "note": _fill(T["install"], item=r["item"], used=used + 1, max=mx, what=_what(r), roll=roll) + " " + T["fx_install"],
            "fx": [{"event": "item_get", "name": r["item"], "rarity": r["grade"]}]}


def remove(root, c: dict) -> dict:
    root = P(root)
    name = _clean(c.get("item") or c.get("mark") or c.get("place"), 60)
    rows = _mine(root, name)
    if rows and rows[0]["form"] == "install":
        r = rows[0]
        if r["state"] != "installed":
            return {"error": _fill(T["not_installed"], name=r["item"])}
        return {"ops": [_row_op({"state": "sealed"}, {"item": r["item"], "n": r["n"]})],
                "note": _fill(T["uninstall"], item=r["item"], what=_what(r))}
    low = name.lower()
    m = next((x for x in inscriptions(root) if x["kind"] == "mark" and low in
              (x["name"].lower(), x["on"].lower(), x["on"].lower().removeprefix("body:"))), None)
    if not m:
        return {"error": _fill(T["no_mark"], name=name)}
    if m["curse"] not in ("", "-") and c.get("broken") is not True:
        return {"error": _fill(T["cursed"], name=m["name"], breaks=m["curse"])}
    hops, vital, loss = ascend._hurt(ascend._tracks(root, power.profile_of(root)), D["remove_vital_pct"])
    return {"ops": hops + [_row_op({"state": "removed"}, {"on": m["on"], "state": "active"})],
            "note": _fill(T["unmark"], name=m["name"], place=m["on"].removeprefix("body:"), vital=vital, loss=loss)}


def _spend(root, mats, need: int) -> dict:
    """{ops} spending the offered materials (carried items / resources), or {error}: at least `need` units."""
    if need <= 0:
        return {"ops": []}
    have, want, units = ascend._carried(root), {}, 0
    for x in mats if isinstance(mats, list) else []:
        nm, q = (x, 1) if isinstance(x, str) else (str(x.get("name") or ""), x.get("qty", 1)) if isinstance(x, dict) else ("", 0)
        q = q if isinstance(q, int) and not isinstance(q, bool) and q > 0 else 1
        if nm.strip():
            want[nm.strip().lower()] = want.get(nm.strip().lower(), 0) + q
            units += q
    if units < need:
        return {"error": _fill(T["materials"], n=need)}
    ops = []
    for nm, q in want.items():
        got = have.get(nm)
        if not got or got[1] < q:
            return {"error": _fill(T["bad_res"], name=got[0] if got else nm, qty=q)}
        ops.append({"op": "item", "name": got[0], "qty": -q, "why": WHY} if got[2] == "item" else
                   {"op": "stat", "key": got[0], "delta": -q, "why": WHY})
    return {"ops": ops}


def inscribe(root, c: dict) -> dict:
    """A rune on carried loot (its rarity caps the rank, LOOT-01; one per item), or a MARK on the body (marks_max;
    a skill and / or a social mark {kind, group}; a cursed mark needs curse.breaks)."""
    root = P(root)
    from ..items import loot
    place = _clean(c.get("place"), 40)
    body = bool(place) or str(c.get("item") or "").strip().lower() == "body"
    sk = _clean(c.get("skill"), 60)
    k = skillfx.kind_of(root, sk) if sk else None
    if k and (not k["sid"] or not k["atoms"] or k["rank"] < 1):
        return {"error": T["no_skill"]}
    if body:
        if not place:
            return {"error": T["no_place"]}
        if len([x for x in inscriptions(root) if x["kind"] == "mark"]) >= D["marks_max"]:
            return {"error": _fill(T["marks_full"], max=D["marks_max"])}
        mk = c.get("mark") if isinstance(c.get("mark"), dict) else {}
        mkind, group = str(mk.get("kind") or "").strip().lower(), _clean(mk.get("group"), 60)
        if mk and mkind not in D["mark_kinds"]:
            return {"error": _fill(T["bad_mark"], kinds=", ".join(D["mark_kinds"]))}
        if not k and not group:
            return {"error": T["no_skill"]}
        rar = str(c.get("rarity") or "uncommon").strip().lower()
        rar = rar if rar in RAR else "uncommon"
        on, kind, need = "body:" + place, "mark", D["mark_materials"]
        cu = c.get("curse")
        cu = cu if isinstance(cu, dict) else {"breaks": cu} if isinstance(cu, str) else {}
        breaks = _clean(cu.get("breaks"), 120)
        if c.get("curse") and not breaks:
            return {"error": T["no_breaks"]}
        name = _clean(c.get("name"), 60) or word(era(root), "mark")
    else:
        row, it = loot._find(root, c.get("item"))
        if not it:
            return {"error": _fill(T["no_gear"], name=_clean(c.get("item"), 60))}
        rar = row["rarity"]
        if not D["rune_cap"][RAR.index(rar)]:
            return {"error": _fill(T["no_cap"], name=row["item"], rarity=rar)}
        if any(x["on"].lower() == row["item"].lower() for x in inscriptions(root)):
            return {"error": _fill(T["taken"], name=row["item"])}
        if not k:
            return {"error": T["no_skill"]}
        on, kind, need, mkind, group, breaks = row["item"], "rune", D["materials"][RAR.index(rar)], "", "", ""
        name = _clean(c.get("name"), 60) or f"{k['name']} rune"
    sp = _spend(root, c.get("materials"), need)
    if "error" in sp:
        return sp
    rank = min(k["rank"], D["rune_cap"][RAR.index(rar)]) if k else 0
    vals = {"on": on, "kind": kind, "name": name, "skill": k["name"] if k else "-",
            "atoms": "+".join(k["atoms"]) if k else "-", "rank": str(rank) if k else "-", "group": group or "-",
            "mark": mkind or "-", "curse": breaks or "-", "state": "active"}
    what = ", ".join(x for x in [f"{k['name']} at {practice.rank_name(rank)}" if k else "",
                                 f"{mkind} mark of {group}" if group else "", f"cursed until {breaks}" if breaks else ""] if x)
    return {"ops": sp["ops"] + [_row_op(vals)],
            "note": _fill(T["inscribed"], name=name, on=on.removeprefix("body:"), what=what) + " " + T["fx_mark"],
            "fx": [{"event": "item_get", "name": name, "rarity": rar}]}


def run(root, op: str, c: dict, cursor=None) -> dict:
    """The engine's dispatch for study / install / remove / inscribe (rolls as (before, outcome, after))."""
    c = c if isinstance(c, dict) else {}
    if op == "study":
        return study(root, c, cursor)
    if op == "install":
        return install(root, c, cursor)
    if op == "remove":
        return remove(root, c)
    return inscribe(root, c)


# ---------------------------------------------------------------- reads: marks, CODE FACTS, Smith, evolution map

def marks(root) -> list[dict]:
    """THE APPEARANCE CONTRACT: the hero's active body marks, oldest first: [{name, place, kind (gang|sect|noble|
    holy|guild|clan|crew|order|brand|''), group ('' = no affiliation), skill ('' = none), rank (0 = none), cursed}].
    A mark is always visible on the body (its group drives standing / first-impression reactions)."""
    return [{"name": x["name"], "place": x["on"].removeprefix("body:"), "kind": "" if x["mark"] == "-" else x["mark"],
             "group": "" if x["group"] == "-" else x["group"], "skill": "" if x["skill"] == "-" else x["skill"],
             "rank": _n(x["rank"]), "cursed": x["curse"] not in ("", "-")}
            for x in inscriptions(root) if x["kind"] == "mark"]


def facts_lines(root) -> str:
    root = P(root)
    if not (root / "CHARACTER.md").is_file():
        return ""
    e = era(root)
    ws = [f"{k} = {e[k]}" for k in ("manual", "instant", "grimoire", "inheritance", "memory", "mark") if e[k]]
    pf = power.profile_of(root)
    out = [_fill(T["facts_era"], words="; ".join(ws) + (f" (also: {', '.join(pf['learning'])})" if pf["learning"] else ""))]
    car = _carried(root)
    a = ascend.attrs(root, pf)
    cap = skillatoms.capability(int(a.get("mind", 0)), int(a.get("spirit", 0)))
    lv = difficulty.read(root)
    used, mx = _slots(root)
    for r in sorted(items(root), key=lambda r: (r["item"].lower(), _n(r["n"]))):
        if r["item"].lower() not in car:
            continue
        nm = r["teaches"] if r["teaches"] not in ("", "?") else T["unread"]
        if r["form"] == "install":
            from ..items import loot   # a black-market chip's price (LOOT-08 drawback) bites while it is installed
            eb = loot._edge_bits(loot.loot_rows(root)[r["item"].lower()]) if r["item"].lower() in loot.loot_rows(root) else []
            out.append(_fill(T["facts_installed" if r["state"] == "installed" else "facts_uninstalled"], item=r["item"],
                             what=_what(r), used=used, max=mx, price=f"; {', '.join(eb)}" if eb else ""))
        elif r["state"] == "learned" and r["unlocks"] not in ("", "-"):
            out.append(_fill(T["facts_studied"], item=r["item"], line=skillatoms.kind_line(_atoms(r["unlocks"])),
                             atoms=", ".join(_atoms(r["unlocks"]))))
        elif r["state"] != "learned" and r["form"] == "study":
            rg = _realm_gate(root, _g(r))
            out.append(_fill(T["facts_grimoire" if r["kind"] in ("grimoire", "inheritance") else "facts_study"],
                             item=r["item"], grade=r["grade"], word=word(e, r["kind"]), what=nm + ":", skill=nm,
                             rank=practice.rank_name(max(1, _n(r["rank"]) - 1)), rank1=practice.rank_name(1),
                             have=r["sessions"], need=r["need"], target=difficulty.adjust_target(D["target"][_g(r)], lv),
                             cap=f"{cap:+d}", mins=D["session_minutes"],
                             gate=_fill(T["facts_gate"], realm=rg) if rg > ascend.realm(root) else ""))
    for x in inscriptions(root):
        if x["kind"] == "rune":
            out.append(_fill(T["facts_rune"], on=x["on"], skill=x["skill"], rank=practice.rank_name(_n(x["rank"]))))
        else:
            out.append(_fill(T["facts_mark"], name=x["name"], place=x["on"].removeprefix("body:"),
                             group=f" ({x['mark']} mark of {x['group']})" if x["group"] != "-" else "",
                             skill=f", {x['skill']} at {practice.rank_name(_n(x['rank']))}" if x["skill"] != "-" else "",
                             curse=f", cursed until {x['curse']}" if x["curse"] != "-" else ""))
    return "\n".join(out)


def smith_jobs(root) -> list[dict]:
    """skill-smith.md `learn` jobs: unnamed teachings of learning items not yet learned and not yet named."""
    from . import smith
    have = {r["key"] for r in smith.names(P(root))}
    return [{"kind": "learn", "key": _key(r), "owner": r["item"], "edge": "learn",
             "line": f"{r['item']} ({r['grade']} {r['kind']}) teaches {skillatoms.kind_line(_atoms(r['atoms']))}"}
            for r in items(root) if r["teaches"] == "?" and r["state"] != "learned" and r["atoms"] != "-"
            and _key(r) not in have]


def decorate(root, m: dict) -> None:
    """evomap.map hook: a node a studied manual opened shows it; the carried grimoires' unlearned skills ->
    m['grimoire'] (only when there are some)."""
    rs = items(root)
    done = {r["unlocks"]: r["item"] for r in rs if r["state"] == "learned" and r["unlocks"] not in ("", "-")}
    for o in m["owned"]:
        for n in o["next"]:
            if n["kind_key"] in done:
                n["unlock"] = _fill(T["studied_unlock"], item=done[n["kind_key"]])
    car = _carried(root)
    g = [{"item": r["item"], "skill": r["teaches"] if r["teaches"] not in ("", "?") else T["unread"],
          "line": skillatoms.kind_line(_atoms(r["atoms"])), "rank": practice.rank_name(max(1, _n(r["rank"]) - 1))}
         for r in rs if r["kind"] in ("grimoire", "inheritance") and r["state"] != "learned" and r["item"].lower() in car]
    if g:
        m["grimoire"] = g


def grimoire_rows(m: dict) -> list[dict]:
    """The Grimoire tab's 'in your grimoire' section (evomap.rows style)."""
    if not m.get("grimoire"):
        return []
    out = [{"t": "", "s": "blank", "k": "", "o": -1}, {"t": T["grimoire_head"], "s": "head", "k": "", "o": -1}]
    for x in m["grimoire"]:
        out.append({"t": _fill(T["grimoire_row"], skill=x["skill"], line=x["line"]), "s": "seen", "k": "", "o": -1})
        out.append({"t": _fill(T["grimoire_sub"], item=x["item"], rank=x["rank"]), "s": "unlock", "k": "", "o": -1})
    return out


# ---------------------------------------------------------------- vectors + self-check

def call(root, fn: str, a: dict):
    from ..items import loot
    from ..core import records
    if fn == "era":
        return era(root)["id"]
    if fn == "steps":   # a scenario: each step's result, its ops applied before the next
        out = []
        for s in a["steps"]:
            f, x = s["fn"], s.get("args", {})
            if f == "loot":
                r = loot.add(root, x)
            elif f in ("study", "install"):
                r = globals()[f](root, x, x.get("cursor", 0), 1, "fair")
            elif f in ("remove", "inscribe"):
                r = globals()[f](root, x)
            elif f == "use":
                r = loot.use(root, x["name"])
            elif f == "facts":
                r = facts_lines(root)
            elif f == "marks":
                r = marks(root)
            elif f == "evomap":
                from . import evomap
                m = evomap.map(root)
                r = {"grimoire": m.get("grimoire", []), "rows": [x["t"] for x in evomap.rows(m)][-4:]}
            else:
                raise ValueError(f)
            if isinstance(r, dict) and r.get("ops"):
                rep = records.apply(root, r["ops"], {})
                assert not rep["rejected"], (f, rep["rejected"])
            if isinstance(r, dict) and "rolls" in r:
                r = {**r, "rolls": [[b, o, e] for b, o, e in r["rolls"]]}
            out.append(r)
        out.append({f: (P(root) / f).read_text(encoding="utf-8") for f in ("LEARNING.md", "CHARACTER.md")
                    if (P(root) / f).is_file()})
        return out
    raise ValueError(fn)


def demo(regen: bool = False) -> None:
    assert [e["id"] for e in D["eras"]] == ["eastern", "system", "cyber", "steam", "modern", "mythic"]
    assert all(len(D[k]) == 5 for k in ("need", "target", "realm_need", "floor", "grimoire_rank", "teach_max",
                                        "rune_cap", "materials", "glitch_target", "ware"))
    assert _slug("Jade Slip of the  North!") == "jade-slip-of-the-north"
    v = json.loads(VECTORS.read_text(encoding="utf-8"))
    n = ascend.run_vectors(v, regen, call)
    if regen:
        VECTORS.write_text(json.dumps(v, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"learning: {n} vector cases ok")


if __name__ == "__main__":
    from rpgtui.power import learning as _m   # one module instance (store.VPath identity)
    _m.demo("--regen" in sys.argv)
