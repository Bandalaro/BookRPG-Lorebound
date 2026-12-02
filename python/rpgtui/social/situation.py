"""Situational difficulty (docs/features/situational-difficulty.md, Phase 2e). The New Game dial (difficulty.py) is
the world's BASELINE harshness; this module shifts each hero check from facts in the save, never from AI whim:
condition (hunger / fatigue via needs, wounds), gear, preparation vs rushing, who present is for / against the hero
(RELATIONSHIPS.md), and grudges with a live thread (THREADS.md). The shift is bounded (cap), a prepared, rested,
skilled hero is never pushed past the baseline, the best roll always still wins, and rewards are never touched.

Turn order: difficulty.apply -> needs.apply -> situation.apply -> pipeline.roll_checks. The needs penalty (applied by
needs on capability) is counted inside the cap here, never applied twice. Tuning + wording: data/situation.json.
Twin: rust/src/social/situation.rs (data/situation_vectors.json). Self-check: `python -m rpgtui.social.situation` (--regen).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from ..ai import prompts
from ..items import charsheet
from ..core import clock, records
from ..world import difficulty
from ..power import ladder, practice, skillfx
from ..core.engine_native import state_map
from ..core.store import P

D = prompts.resolve_tree(json.loads((Path(__file__).parent.parent / "data" / "situation.json").read_text(encoding="utf-8")))
VEC = Path(__file__).parent.parent / "data" / "situation_vectors.json"


# ---------------------------------------------------------------- small helpers

def _read(root, rel: str) -> str:
    p = P(root) / rel
    try:
        return p.read_bytes().decode("utf-8").replace("\r\n", "\n").replace("\r", "\n") if p.is_file() else ""
    except (OSError, UnicodeDecodeError):
        return ""


def _int(s) -> int:
    m = re.search(r"\d+", str(s or ""))
    return int(m.group()) if m else 0


def _num(s: str):
    s = s.strip()
    if not (s and set(s) <= set("+-.0123456789") and any(c.isdigit() for c in s)):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _fill(s: str, v: dict) -> str:
    for k, x in v.items():
        s = s.replace("{" + k + "}", str(x))
    return s


def _toks(text: str) -> str:
    return " " + " ".join(re.sub(r"[^a-z0-9]+", " ", text.lower()).split()) + " "


def _slug(s: str) -> str:
    return charsheet.slug(s)


def _key(npc: str) -> str:
    """An id or a name -> the RELATIONSHIPS key ('Garrick Vale' -> npc:garrick-vale)."""
    n = npc.strip().lower()
    return n if ":" in n or n.startswith("@") else "npc:" + _slug(n)


def name_of(npc: str) -> str:
    """npc:garrick-vale -> Garrick Vale; a plain name stays as written."""
    s = npc.strip()
    if ":" not in s:
        return s
    return " ".join(w[:1].upper() + w[1:] for w in s.split(":", 1)[1].replace("-", " ").replace("_", " ").split())


def _variants(npc: str) -> list[str]:
    """Token phrases that name this NPC in a thread row: the id, the full name, the first name (4+ letters)."""
    k = _key(npc)
    words = re.sub(r"[^a-z0-9]+", " ", k.split(":", 1)[-1]).split()
    out = [" ".join(re.sub(r"[^a-z0-9]+", " ", k).split())]
    if words:
        out.append(" ".join(words))
        if len(words[0]) >= 4:
            out.append(words[0])
    return out


def _rows(text: str, need: tuple) -> list[dict]:
    """Table rows under the last header that has all `need` columns (rows after a blank line still count; a header
    without them ends the run)."""
    lines, head, out = text.split("\n"), None, []
    for i, ln in enumerate(lines):
        s = ln.strip()
        if not s.startswith("|"):
            continue
        if records._is_sep(ln):
            continue
        if i + 1 < len(lines) and records._is_sep(lines[i + 1]):
            h = [c.lower() for c in records._cells(ln)]
            head = h if set(need) <= set(h) else None
            continue
        if head:
            c = records._cells(ln)
            out.append({k: (c[j] if j < len(c) else "") for j, k in enumerate(head)} | {"_line": s})
    return out


# ---------------------------------------------------------------- facts from the save

def _hero_targets(hero: str) -> set:
    return {"@protagonist", "hero", hero.lower()}


def relations(root, hero: str) -> dict:
    """{source id (lower): {axis: value}} toward the hero; latest non-blank cell per axis wins."""
    out: dict = {}
    tg = _hero_targets(hero)
    for r in _rows(_read(root, "RELATIONSHIPS.md"), ("source", "target")):
        if r["target"].strip().lower() not in tg:
            continue
        ax = out.setdefault(r["source"].strip().lower(), {})
        for a in D["rel_axes"]:
            v = _num(r.get(a, ""))
            if v is not None:
                ax[a] = v
    return out


def threads(root) -> list[dict]:
    """Open THREADS.md rows (latest row per id wins): [{id, opened, toks}] in first-seen order."""
    by: dict = {}
    for r in _rows(_read(root, "THREADS.md"), ("id", "status")):
        tid = r["id"].strip()
        if tid:
            by[tid] = r
    out = []
    for tid, r in by.items():
        st = (r["status"].strip().lower().split() or [""])[0]
        if st not in D["closed_status"]:
            out.append({"id": tid, "opened": _int(r.get("opened", "")), "toks": _toks(r["_line"])})
    return out


def wounds(st: dict) -> dict | None:
    """The first health track in STATE `tracks` ('health=4/6') -> {key, cur, max, n} when it costs something."""
    for part in re.split(r"[,;]", st.get("tracks", "")):
        p = part.strip()
        for key in D["health_tracks"]:
            if not p.lower().startswith(key):
                continue
            rest = p[len(key):].lstrip()
            if not rest[:1] in ("=", ":"):
                continue
            m = re.match(r"\s*(\d+)\s*/\s*(\d+)", rest[1:])
            if not m:
                continue
            cur, mx = int(m.group(1)), int(m.group(2))
            n = next((s for pct, s in D["wounds"] if mx > 0 and cur * 100 <= mx * pct), 0)
            return {"key": key, "cur": cur, "max": mx, "n": n}
    return None


def _needs_penalty(root) -> int:
    try:
        from ..world import needs
        return needs.roll_penalty(root)
    except Exception:   # needs not wired / no STATE: no penalty
        return 0


def facts(root, needs_penalty: int | None = None) -> dict:
    """Everything assess() reads, gathered once per plan."""
    root = P(root)
    st = state_map(root) if (root / "STATE.md").is_file() else {}
    hero = practice.hero_id(root) if st else "hero"
    sheet = charsheet.parse(root)
    present = [x.strip().strip('"') for x in re.split(r"[,;]", st.get("present", "").strip('"'))]
    return {
        "turn": _int(st.get("last_turn")) + 1,
        "hero": hero,
        "warn_turns": difficulty.D["levels"][difficulty.read(root)]["warn_turns"],
        "needs": _needs_penalty(root) if needs_penalty is None else needs_penalty,
        "wounds": wounds(st),
        "present": [x for x in present if x and x.lower() not in ("none", "-", "nobody")],
        "rels": relations(root, hero),
        "threads": threads(root),
        "gear_toks": _toks(" ".join(i["item"] for i in sheet["items"]) + " " + st.get("resources", "")),
        "ledger": [r for r in practice.ledger_text(_read(root, practice.LEDGER)) if r["actor"] == hero],
        "dress": _dress(root) if st else None,   # appearance-dress.md: the hero's look vs this place's dress code
    }


def _dress(root):
    from . import appearance
    try:
        return appearance.fit(root)
    except Exception:   # noqa: BLE001 — a half-built save: neutral
        return None


def disposition(f: dict, npc: str) -> tuple[str, dict]:
    """('ally' | 'hostile' | '', axes) of an NPC toward the hero."""
    ax = f["rels"].get(_key(npc)) or f["rels"].get(npc.strip().lower())
    if not ax:
        return "", {}
    d = sum(ax.get(a, 0.0) * D["rel_axes"][a] for a in sorted(D["rel_axes"]))
    return ("ally" if d >= D["ally_at"] else "hostile" if d <= D["hostile_at"] else ""), ax


def _thread_for(f: dict, npc: str) -> dict | None:
    vs = _variants(npc)
    return next((t for t in f["threads"] if any(f" {v} " in t["toks"] for v in vs)), None)


def is_hero(f: dict, actor: str) -> bool:
    a = actor.strip().lower()
    return a in D["hero_ids"] or a == f["hero"].lower() or a.startswith("@")


def skill_terms(capability_from: str) -> list[str]:
    """'stealth 3 + body 1' -> ['stealth'] (attribute words dropped)."""
    out = []
    for t in re.split(r"[+,;&/]", capability_from.lower().replace(" and ", "+")):
        w = " ".join(re.sub(r"[^a-z ]+", " ", t).split())
        if w and w not in practice.CFG["attribute_words"] and w not in out:
            out.append(w)
    return out


def term_tag(root, term: str) -> str:
    """skill-ladder.md: a check's skill term -> its ladder tag: a sheet / tagged skill of that name -> its primary
    tag, else the tag the word names (ladder.canon); '' = none."""
    sid = practice.normalize_skill(term, [])[0]
    sk = next((s for s in ladder.skills(root) if s["skill"] == sid), None) if sid else None
    return sk["tags"][0] if sk and sk["tags"] else ladder.canon(term)


# ---------------------------------------------------------------- the assessment

def appearance_shift(f: dict, terms: list[str]) -> int:
    from . import appearance
    return appearance.presence_shift(f.get("dress"), terms)


def _fname(s: str) -> str:
    """A faction id or name -> its plain words ('gang:red-knives' / 'Red Knives' -> 'red knives')."""
    from ..art import looks
    s = s.strip().strip("`*")
    return _toks(looks.slug_of(s) if looks.is_id(s) else s).strip()


def enemies_of(root, group: str) -> list[str]:
    """FACTIONS.md enmity (the AI writes `rivals:` / `enemies:` on a faction entry; either side naming the other is
    enough) -> the plain names of every faction hostile to `group`, in file order."""
    from ..art import looks
    g, out = _fname(group), []
    for e in looks.entries(_read(root, "FACTIONS.md")):
        me = {_fname(e["id"]), _fname(e["fields"].get("name", ""))} - {""}
        foes = [_fname(x) for k in D["enmity_fields"] for x in re.split(r"[,;]", e["fields"].get(k, ""))]
        foes = [x for x in foes if x]
        for x in (foes if g in me else sorted(me) if g in foes else []):
            if x not in out and x != g:
                out.append(x)
    return out


def rival_mark_mod(root, npc: str, terms: list[str]) -> dict | None:
    """On a social / fear check: a body mark of a group whose enemy the NPC's card or this place names (the Red Knives'
    ink in Blue Fang territory) -> +1 (harder), inside the cap. appearance.mark_mod is the friendly twin (-1)."""
    from . import appearance, crew, fame
    from ..power import learning
    if not fame.shift_for("infamy", "legendary", True, " ".join(terms)):
        return None
    try:
        mk = [m for m in learning.marks(root) if m.get("group")]
    except Exception:   # noqa: BLE001 — no learning ledger: no marks
        return None
    if not mk:
        return None
    text = _toks((crew.cards(root).get(_key(npc), "") if npc else "") + " " + appearance.place_text(root))
    for m in mk:
        r = next((x for x in enemies_of(root, m["group"]) if f" {x} " in text), None)
        if r:
            return _mod("rival_mark", 1, _fill(D["why"]["rival_mark"], {"mark": m["name"], "group": m["group"],
                                                                         "rival": r, "n": 1}))
    return None


def _mod(key: str, shift: int, why: str, play: str = "") -> dict:
    return {"key": key, "shift": shift, "why": why, "play": play}


def assess(root, check: dict, plan: dict, f: dict | None = None) -> dict | None:
    """One hero check -> {shift, needs, total, mods[], why[]}; None for an NPC's own check. shift = what this module
    adds (T or opp_capability); needs = needs.apply's penalty, counted in the cap; total = shift + needs."""
    f = f or facts(root)
    if not is_hero(f, str(check.get("actor", ""))):
        return None
    W, P = D["why"], D["play"]
    cap, sit = int(check.get("capability", 0)), max(-3, min(3, int(check.get("situational", 0))))
    T, opp = int(check.get("target", 10)), str(check.get("opposed_by", "")).strip()
    oc, osit = int(check.get("opp_capability", 0)), max(-3, min(3, int(check.get("opp_situational", 0))))
    terms = skill_terms(str(check.get("capability_from", "")))
    mods = []
    if f["needs"]:
        mods.append(_mod("needs", f["needs"], _fill(W["needs"], {"n": f["needs"]})))
    w = f["wounds"]
    if w and w["n"]:
        mods.append(_mod("wounds", w["n"], _fill(W["wounds"], w)))
    from ..items import cookfish   # fishing-cooking.md: a fine / exquisite dish eaten lately (lazy: cookfish -> world)
    fed = cookfish.well_fed(root) if cookfish.is_save(root) else 0
    if fed:
        mods.append(_mod("fed", -fed, _fill(W["fed"], {"n": -fed})))
    G = D["skills"]["gear"]   # skill-ladder.md: the gear map is keyed by TAG (a sheet skill: its primary tag)
    for t in terms:   # gear: one missing tool is enough to say so
        tag = term_tag(root, t)
        if tag in G and not any(f" {g} " in f["gear_toks"] for g in G[tag]):
            mods.append(_mod("gear", 1, _fill(W["gear"], {"gear": G[tag][0], "skill": t, "n": 1})))
            break
    dn = appearance_shift(f, terms)
    if dn:   # appearance-dress.md: dressed for the place (or not) on a presence check, inside the cap below
        from . import appearance
        mods.append(_mod("dress", dn, appearance.why(f["dress"], dn)))
    outmatched = bool(opp) and oc - cap >= D["outmatched_gap"]
    if outmatched:
        mods.append(_mod("outmatched", 0, _fill(W["outmatched"], {"name": name_of(opp), "opp": oc, "cap": cap}),
                         _fill(P["outmatched"], {"name": name_of(opp)})))
    tag = str(check.get("prep") or plan.get("prep") or "").strip().lower()
    trained = next((t for t in terms for r in f["ledger"]
                    if r["minutes"] > 0 and r["last_turn"] >= f["turn"] - D["train_recent_turns"]
                    and r["skill"] == practice.normalize_skill(t, [r["name"]])[0]), None)
    prepared = bool(trained) or tag == "prepared"
    pv = skillfx.val(root, "situation.prepared", D["prepared"]) if prepared else 0
    if trained:
        mods.append(_mod("prepared", pv, _fill(W["trained"], {"skill": trained, "n": pv})))
    elif prepared:
        mods.append(_mod("prepared", pv, _fill(W["prepared"], {"n": pv})))
    elif tag == "rushed":
        th = _thread_for(f, opp) if opp else None
        if th and f["turn"] - th["opened"] < f["warn_turns"]:
            mods.append(_mod("unwarned", 0, _fill(W["unwarned"], {"thread": th["id"]})))
        else:
            n = skillfx.val(root, "situation.rushed_outmatched", D["rushed_outmatched"]) if outmatched else skillfx.val(root, "situation.rushed", D["rushed"])
            mods.append(_mod("rushed", n, _fill(W["rushed"], {"n": n}), P["rushed"]))
    involved = []
    for x in [*plan.get("actors", []), *[r.get("npc", "") for r in plan.get("npc_reactions", [])], *f["present"]]:
        k = _key(str(x))
        if str(x).strip() and not is_hero(f, str(x)) and k != (_key(opp) if opp else "") and k not in involved:
            involved.append(k)
    rel, rel_mods = 0, []
    for k in sorted(involved):
        kind, _ = disposition(f, k)
        if kind:
            n = 1 if kind == "hostile" else -1
            key = "obstruct" if kind == "hostile" else "ally"
            rel_mods.append(_mod(key, n, _fill(W[key], {"name": name_of(k), "n": n}),
                                 _fill(P[key], {"name": name_of(k)})))
    for m in rel_mods:   # bounded: rel_cap each way
        n = max(-D["rel_cap"] - rel, min(D["rel_cap"] - rel, m["shift"]))
        rel += n
        if n:
            mods.append(m)
    if opp:
        _, ax = disposition(f, opp)
        th = _thread_for(f, opp)
        if th and ax and (ax.get("trust", 0.0) <= D["grudge_trust_at"] or ax.get("rivalry", 0.0) >= D["grudge_rivalry_at"]):
            v = {"name": name_of(opp), "thread": th["id"], "n": 1}
            mods.append(_mod("grudge", 1, _fill(W["grudge"], v), _fill(P["grudge"], v)))
    from . import appearance, fame, karma   # reputation / karma / marks: each ±1, all inside the cap below
    who = str(check.get("opposed_by") or check.get("npc") or "").strip()
    for m in (fame.situation_mod(root, check),
              karma.situation_mod(root, check, who) if who and not disposition(f, who)[1] else None,
              appearance.mark_mod(root, who, terms), rival_mark_mod(root, who, terms)):
        if m:
            mods.append(m)
    need = f["needs"]
    s = sum(m["shift"] for m in mods if m["key"] != "needs")
    notes = []
    cd, cu = skillfx.val(root, "situation.cap_down", D["cap_down"]), skillfx.val(root, "situation.cap_up", D["cap_up"])
    lo, hi = cd - need, cu - need
    if not lo <= s <= hi:
        s = max(lo, min(hi, s))
        notes.append(_fill(W["cap"], {"cap": f"{cu if s == hi else cd:+d}"}))
    skilled = max([ladder.level(root, term_tag(root, t))["rank"] for t in terms] or [0]) >= D["skills"]["skilled"][1] \
        or (bool(opp) and cap >= oc)
    if prepared and need == 0 and not (w and w["n"]) and skilled and s > 0:
        s = 0
        notes.append(W["floor"])
    bound = (cap + sit + 9 - oc - osit) if opp else (12 + cap + sit - T)
    if s > max(0, bound):
        s = max(0, bound)
        notes.append(W["norig"])
    if not opp and T + s < 2:
        s = 2 - T
        notes.append(W["tfloor"])
    return {"shift": s, "needs": need, "total": s + need, "mods": mods, "why": [m["why"] for m in mods] + notes}


def first_meeting(root, check: dict, f: dict) -> dict | None:
    """A hero check aimed at a carded NPC with no RELATIONSHIPS row yet (karma.md "just met") -> the neutral row op
    that makes them 'met' from the next turn on (the first impression counts on this turn only); None otherwise."""
    who = str(check.get("opposed_by") or check.get("npc") or "").strip()
    k = _key(who) if who else ""
    if not k or is_hero(f, who) or disposition(f, who)[1]:
        return None
    from . import crew
    if k not in crew.cards(root):
        return None
    return {"op": "row", "file": "RELATIONSHIPS.md", "why": "first meeting (situation, code)",
            "values": {"source": k, "target": "@protagonist", "trust": "0.00", "affection": "0.00"}}


def apply(plan: dict, root, f: dict | None = None) -> list[dict]:
    """After difficulty.apply and needs.apply, before pipeline.roll_checks: shift each hero check in place (T for an
    unopposed check, opp_capability for an opposed one). Returns the assessments ({check: index, ...})."""
    f = f or facts(root)
    out, met = [], set()
    for i, c in enumerate(plan.get("checks", [])):
        a = assess(root, c, plan, f)
        if a is None:
            continue
        op = first_meeting(root, c, f)
        if op and op["values"]["source"] not in met:   # drained into this turn's commit (engine: _pending_fx)
            met.add(op["values"]["source"])
            skillfx.PENDING.append(op)
        if a["shift"]:
            if str(c.get("opposed_by", "")).strip():
                c["opp_capability"] = int(c.get("opp_capability", 0)) + a["shift"]
            else:
                c["target"] = int(c.get("target", 10)) + a["shift"]
        out.append({"check": i} | a)
    return out


def director_lines(assessments: list[dict]) -> str:
    """What the Director / Scene Writer must play out (one line each, no repeats); '' when nothing."""
    seen = []
    for a in assessments:
        for m in a["mods"]:
            if m["play"] and m["play"] not in seen:
                seen.append(m["play"])
    return "\n".join([D["director_head"]] + [f"- {p}" for p in seen]) if seen else ""


def why_text(a: dict) -> str:
    """One check's 'why' for the player / the why view: 'Situation +2: Wounded ... ; ...'."""
    return f"Situation {a['total']:+d}: " + "; ".join(a["why"]) if a["why"] else ""


def prompt_lines() -> str:
    """The Director rule lines for checks[].prep and no double counting (integration adds them to the plan prompt)."""
    return "\n".join(D["prompt"])


def facts_lines(root) -> str:
    """clock.register(situation.facts_lines): wounds + who present is for / against the hero ('- ' lines)."""
    root = P(root)
    if not (root / "STATE.md").is_file():
        return ""
    f = facts(root, needs_penalty=0)
    F, lines = D["facts"], []
    w = f["wounds"]
    if w and w["n"]:
        lines.append(_fill(F["wounds"], w))
    pro, con = [], []
    for x in f["present"]:
        if is_hero(f, x):
            continue
        kind, ax = disposition(f, x)
        th = _thread_for(f, x)
        grudge = th and ax and (ax.get("trust", 0.0) <= D["grudge_trust_at"] or ax.get("rivalry", 0.0) >= D["grudge_rivalry_at"])
        if kind == "ally":
            pro.append(name_of(_key(x)))
        elif kind == "hostile" or grudge:
            con.append(name_of(_key(x)) + (f" (grudge: {th['id']})" if grudge else " (distrusts the hero)"))
    if pro:
        lines.append(_fill(F["for"], {"names": ", ".join(pro)}))
    if con:
        lines.append(_fill(F["against"], {"names": ", ".join(con)}))
    if f["dress"]:   # appearance-dress.md: the look line + the present NPCs' first looks (also the /standing tab)
        from . import appearance
        lines.append(appearance.facts_lines(root, f["dress"], [x for x in f["present"] if not is_hero(f, x)]))
    return "\n".join(lines)


clock.register(facts_lines)


# ---------------------------------------------------------------- self-check (parity vectors)

def _fixture(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(text.encode("utf-8"))
    return root


def _run(v: dict, regen: bool) -> int:
    from ..core import store
    n = 0
    for case in v["cases"]:
        with store.tempdir() as d:
            g = _fixture(Path(d) / "camp", case["files"])
            plan = json.loads(json.dumps(case["plan"]))
            got = apply(plan, g, facts(g, needs_penalty=case.get("needs", 0)))
            out = {"assessments": got, "plan": plan, "director": director_lines(got), "facts": facts_lines(g)}
            if regen:
                case["want"] = out
            else:
                for k in out:
                    assert out[k] == case["want"][k], (case["name"], k, out[k], case["want"][k])
            n += 1
    return n


def check(regen: bool = False) -> None:
    v = json.loads(VEC.read_text(encoding="utf-8"))
    n = _run(v, regen)
    if regen:
        VEC.write_bytes((json.dumps(v, indent=1, ensure_ascii=False) + "\n").encode("utf-8"))
    # invariants on every case: never past the cap, never rigged
    for case in v["cases"]:
        for a in case["want"]["assessments"]:
            assert D["cap_down"] <= a["total"] <= max(D["cap_up"], a["needs"]), (case["name"], a)
    assert skill_terms("Stealth 3 + body 1 and Lockpicking (2)") == ["stealth", "lockpicking"]
    assert name_of("npc:garrick-vale") == "Garrick Vale" and _key("Garrick Vale") == "npc:garrick-vale"
    assert wounds({"tracks": "health=2/6, stress=0/5"}) == {"key": "health", "cur": 2, "max": 6, "n": 1}
    assert wounds({"tracks": "Health: 1/6"})["n"] == 2 and wounds({"tracks": "stress=0/5"}) is None
    print(f"situation check ok ({n} cases)")


if __name__ == "__main__":
    check("--regen" in sys.argv)
