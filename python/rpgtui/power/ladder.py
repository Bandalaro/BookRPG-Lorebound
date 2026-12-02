"""ladder.py — the generalized skill ladder (docs/features/skill-ladder.md). Twin: rust/src/power/ladder.rs; both pinned by
data/ladder_vectors.json, tuned by data/ladder.json.

Skills are free (the AI invents any); EFFECTS are a closed tag list. The AI tags a skill once (1 primary + up to 2
secondary tags), code validates against the list and stores the row in SKILLTAGS.md (actor, skill, name, tags,
techniques, grown) through Records ops these functions RETURN (the .md is the truth, so skill-only saves and exports
carry it). Every code system then asks `level(root, tag)` instead of a skill name:
  rank of a tag = best skill carrying it (primary = full rank, secondary = rank - 1; never stacked); ranks come from
  practice.py. Each rank gives bonus / info tier / efficiency from ladder.json; `read` and `risky` are opposed seeded
  rolls (pipeline.roll_checks, ledger-ready); `allowed` checks access needs [tag, min_rank] or a technique name.
A sheet / ledger skill with no SKILLTAGS row whose name is a tag alias gets that tag automatically (Cooking -> cook).

Check: python -m rpgtui.power.ladder          (--regen rewrites the expected values in the vectors)
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
from pathlib import Path

from ..items import charsheet
from ..core import pipeline, records
from . import practice
from ..ai import prompts
from ..core.store import P

D = json.loads((Path(__file__).parent.parent / "data" / "ladder.json").read_text(encoding="utf-8"))
FILE = D["file"]
MAX_TAGS = D["max_tags"]
MAX_RANK = practice.MAX_RANK
T = D["text"]


def _key(s) -> str:
    return "_".join(re.sub(r"[^a-z0-9]+", " ", str(s).lower()).split())


_ALIAS = {}
for _t, _v in D["tags"].items():
    for _a in [_t] + _v["aliases"]:
        _ALIAS[_key(_a)] = _t


def canon(s) -> str:
    """A tag word or alias -> the tag ('' = not on the list)."""
    return _ALIAS.get(_key(s), "")


_ALIAS_WORDS = max(len(k.split("_")) for k in _ALIAS)


def auto_tags(description) -> list[str]:
    """A skill that only has a description (world-ripple.md 5): its tags by alias match, no model call. Left to right,
    the longest word run that is a tag or alias wins (a plain plural falls back to its singular); first max_tags kept.
    [] = ask the AI once in the idle wave, else narrative-only."""
    w = [x for x in _key(description).split("_") if x]
    out, i = [], 0
    while i < len(w) and len(out) < MAX_TAGS:
        n, t = min(_ALIAS_WORDS, len(w) - i), ""
        while n and not t:
            t = _ALIAS.get("_".join(w[i:i + n])) or (n == 1 and w[i].endswith("s") and _ALIAS.get(w[i][:-1])) or ""
            n -= 0 if t else 1
        if t and t not in out:
            out.append(t)
        i += max(n, 1)
    return out


def _fill(s: str, v: dict) -> str:
    for k, x in v.items():
        s = s.replace("{" + k + "}", str(x))
    return s


def _clean(s) -> str:
    return " ".join(re.sub(r"[\[\];|]", " ", str(s or "")).split())


def _read(root, rel: str) -> str:
    p = root / rel
    return p.read_text(encoding="utf-8").replace("\r\n", "\n") if p.is_file() else ""


# ---------------------------------------------------------------- tags

def validate_tags(proposal) -> dict:
    """The AI's tags -> {tags (first = primary), notes}: unknown dropped, duplicates merged, max_tags kept."""
    items = proposal.split(",") if isinstance(proposal, str) else list(proposal or [])
    tags, notes = [], []
    for p in items:
        p = str(p).strip()
        t = canon(p)
        if not p or t in tags:
            continue
        if not t:
            notes.append(_fill(T["unknown"], {"tag": p}))
        elif len(tags) >= MAX_TAGS:
            notes.append(_fill(T["over"], {"max": MAX_TAGS, "tag": t}))
        else:
            tags.append(t)
    return {"tags": tags, "notes": notes}


# ---------------------------------------------------------------- reading the save

def _techs(cell: str) -> list[dict]:
    """'Ghost Deal [sleight 2]; Card Sense [gamble 4]' -> [{name, tag, rank}]."""
    out = []
    for part in cell.split(";"):
        part = part.strip()
        i = part.rfind("[")
        if i < 0 or not part.endswith("]"):
            continue
        w = part[i + 1:-1].split()
        if len(w) == 2 and canon(w[0]) and w[1].isascii() and w[1].isdigit() and part[:i].strip():
            out.append({"name": part[:i].strip(), "tag": canon(w[0]), "rank": int(w[1])})
    return out


def rows(root) -> list[dict]:
    """SKILLTAGS.md rows: [{actor, skill, name, tags, techniques, grown}] (tags re-validated)."""
    root = P(root)
    text = _read(root, FILE)
    lines, out = text.split("\n"), []
    for t in records.tables(text):
        if not {"actor", "skill", "tags"} <= set(t["head"]):
            continue
        for i in t["rows"]:
            c = dict(zip(t["head"], records._cells(lines[i])))
            if c.get("actor") and c.get("skill"):
                out.append({"actor": c["actor"], "skill": c["skill"], "name": c.get("name") or c["skill"],
                            "tags": validate_tags(c.get("tags", "").split(","))["tags"],
                            "techniques": _techs(c.get("techniques", "")), "grown": practice._int(c.get("grown"))})
    return out


def _actor(root, actor) -> str:
    return str(actor or "").strip() or practice.hero_id(root)


def skills(root, actor: str = "") -> list[dict]:
    """Every skill the actor has, tagged or not: SKILLTAGS rows, then (hero) sheet skills, then practice ledger rows,
    one per skill id. -> [{skill, name, tags, auto, techniques, grown, row, rank}]. ponytail: rank_of re-reads the
    save per skill; cache per turn if a system calls level() in a hot loop."""
    root = P(root)
    actor = _actor(root, actor)
    tagged = [r for r in rows(root) if r["actor"] == actor]
    names = [r["name"] for r in tagged]
    descs = {}
    if actor == practice.hero_id(root) and (root / "CHARACTER.md").is_file():
        sheet = charsheet.parse(root)["skills"]
        names += [s["name"] for s in sheet]
        descs = {s["name"]: s["desc"] for s in sheet}
    names += [r["name"] for r in practice.ledger_text(_read(root, practice.LEDGER)) if r["actor"] == actor]
    out, seen = [], set()
    for n in names:
        sid, name = practice.normalize_skill(n, [o["name"] for o in out])
        if not sid or sid in seen:
            continue
        seen.add(sid)
        row = next((r for r in tagged if r["skill"] == sid), None)
        auto = [] if row else [t for t in [canon(sid)] if t] or auto_tags(descs.get(n, ""))
        out.append({"skill": sid, "name": row["name"] if row else name, "tags": row["tags"] if row else auto,
                    "auto": row is None, "techniques": row["techniques"] if row else [],
                    "grown": row["grown"] if row else 0, "row": row is not None,
                    "rank": practice.rank_of(root, actor, row["name"] if row else name)[0]})
    return out


def _on(sk: dict, tag: str) -> int:
    """The skill's rank on `tag` (primary full, secondary - secondary_drop, not carried 0)."""
    if tag not in sk["tags"]:
        return 0
    return sk["rank"] if sk["tags"][0] == tag else max(0, sk["rank"] - D["secondary_drop"])


# ---------------------------------------------------------------- the ladder

def _tier(r: int) -> int:
    return sum(1 for x in D["info_at"] if r >= x)


def _eff(r: int) -> int:
    return min(D["efficiency_cap"], D["efficiency"][r])


def level(root, tag: str, actor: str = "") -> dict:
    """{tag, rank, skill, bonus, info_tier, efficiency}: the best skill carrying `tag` (first wins a tie)."""
    t = canon(tag)
    r, name = 0, ""
    if t:
        for sk in skills(root, actor):
            x = _on(sk, t)
            if x > r:
                r, name = x, sk["name"]
    return {"tag": t, "rank": r, "skill": name, "bonus": D["bonus"][r], "info_tier": _tier(r),
            "efficiency": _eff(r)}


def info_tier(root, tag: str, actor: str = "") -> int:
    """0 none, 1 odds, 2 best move, 3 hidden info (info_names)."""
    return level(root, tag, actor)["info_tier"]


def efficiency(root, tag: str, actor: str = "") -> int:
    """% less time / cost / wear."""
    return level(root, tag, actor)["efficiency"]


def allowed(root, need, actor: str = "") -> dict:
    """need = [tag, min_rank] (a system's access entry) or a technique name. -> {ok, reason}."""
    if isinstance(need, str):
        name = _clean(need).lower()
        for sk in skills(root, actor):
            for te in sk["techniques"]:
                if te["name"].lower() == name:
                    have = _on(sk, te["tag"])
                    v = {"name": te["name"], "tag": te["tag"], "rank": practice.rank_name(te["rank"]),
                         "have": practice.rank_name(have)}
                    return {"ok": have >= te["rank"], "reason": _fill(T["tech_ok" if have >= te["rank"] else "tech_low"], v)}
        return {"ok": False, "reason": _fill(T["tech_none"], {"name": _clean(need)})}
    t, need_r = canon(need[0]), int(need[1])
    if not t:
        return {"ok": False, "reason": _fill(T["unknown_need"], {"tag": need[0]})}
    lv = level(root, t, actor)
    ok = lv["rank"] >= need_r
    v = {"tag": t, "have": practice.rank_name(lv["rank"]), "rank": practice.rank_name(need_r),
         "skill": lv["skill"] if ok else (f" ({lv['skill']})" if lv["skill"] else "")}
    return {"ok": ok, "reason": _fill(T["ok" if ok else "need"], v)}


def _opposed(root, tag, opp_rank, seed, cursor, actor, opp, kind) -> dict:
    t = canon(tag)
    if not t:
        return {"error": _fill(T["unknown_need"], {"tag": tag})}
    a = _actor(P(root), actor)
    lv = level(root, t, a)
    o_r = max(0, min(MAX_RANK, int(opp_rank)))
    plan = {"checks": [{"actor": a, "action": f"{kind} ({t})", "stakes": "", "capability": lv["rank"],
                        "situational": 0, "target": 0, "opposed_by": str(opp or "").strip() or "opponent",
                        "opp_capability": o_r, "opp_situational": 0}]}
    outs = pipeline.roll_checks(plan, seed, cursor)
    n = pipeline.drawn(outs)
    return {"tag": t, "rank": lv["rank"], "skill": lv["skill"], "opp_rank": o_r, "degree": outs[0]["degree"],
            "margin": outs[0]["margin"], "rolls": outs, "drawn": n, "cursor": cursor + n}


def read(root, tag: str, npc_rank: int, seed: int, cursor: int, actor: str = "", npc: str = "") -> dict:
    """Opposed seeded roll: the actor's rank on `tag` (read_people, perceive...) vs the NPC's rank. -> {tag, rank,
    skill, opp_rank, degree, margin, reveal (none / hint / tell / deep), rolls (diceledger.append), drawn, cursor}."""
    r = _opposed(root, tag, npc_rank, seed, cursor, actor, npc, "read")
    if "error" not in r:
        r["reveal"] = D["read_reveal"][r["degree"]]
    return r


def risky(root, tag: str, opp_rank: int, seed: int, cursor: int, actor: str = "", opp: str = "") -> dict:
    """A risky action (cheat, stunt, bluff) as an opposed seeded roll. outcome = clean / noticed / caught; the
    consequences are the caller's data (applied through Records), the AI narrates."""
    r = _opposed(root, tag, opp_rank, seed, cursor, actor, opp, "risky")
    if "error" not in r:
        r["outcome"] = D["risky_outcome"][r["degree"]]
    return r


# ---------------------------------------------------------------- tagging + evolving (ops for Records)

def _find(root, skill: str, actor: str):
    sks = skills(root, actor)
    sid, name = practice.normalize_skill(skill, [s["name"] for s in sks])
    return sid, name, next((s for s in sks if s["skill"] == sid), None)


def tag_skill(root, skill: str, tags, actor: str = "") -> dict:
    """Tag a skill once. -> {ops, tags, notes, note} or {error, notes}."""
    root = P(root)
    a = _actor(root, actor)
    sid, name, sk = _find(root, skill, a)
    v = validate_tags(tags)
    if not sid:
        return {"error": T["no_name"], "notes": v["notes"]}
    if sk and sk["row"]:
        return {"error": _fill(T["tagged"], {"skill": sk["name"], "tags": ", ".join(sk["tags"])}), "notes": v["notes"]}
    if not v["tags"]:
        return {"error": _fill(T["no_tags"], {"skill": name}), "notes": v["notes"]}
    rank = sk["rank"] if sk else practice.rank_of(root, a, name)[0]
    op = {"op": "row", "file": FILE, "values": {"actor": a, "skill": sid, "name": name, "tags": ", ".join(v["tags"]),
                                                "techniques": "", "grown": str(rank)}, "why": "ladder"}
    return {"ops": [op], "tags": v["tags"], "notes": v["notes"],
            "note": _fill(T["added_tags"], {"skill": name, "tags": ", ".join(v["tags"])})}


def evolve(root, skill: str, add, rank: int, actor: str = "") -> dict:
    """An evolution at a rank-up. add = a tag (rank = the rank the skill just reached; one new tag per rank-up, max
    max_tags) or a technique {name, tag} (rank = its threshold on that tag). -> {ops, note} or {error}."""
    root = P(root)
    a = _actor(root, actor)
    sid, name, sk = _find(root, skill, a)
    if not sk or not sk["row"]:
        return {"error": _fill(T["untagged"], {"skill": sk["name"] if sk else name})}
    rank, name = int(rank), sk["name"]
    match = {"actor": a, "skill": sid}
    if isinstance(add, dict):
        tn, tag = _clean(add.get("name")), canon(add.get("tag", ""))
        if not tn:
            return {"error": T["no_name"]}
        if tag not in sk["tags"]:
            return {"error": _fill(T["not_its_tag"], {"skill": name, "tag": tag or str(add.get("tag", ""))})}
        if not 1 <= rank <= MAX_RANK:
            return {"error": _fill(T["bad_rank"], {"max": MAX_RANK})}
        if _on(sk, tag) < rank:
            return {"error": _fill(T["too_low"], {"skill": f"{name} ({tag})", "have": practice.rank_name(_on(sk, tag)),
                                                  "rank": practice.rank_name(rank)})}
        if any(te["name"].lower() == tn.lower() for te in sk["techniques"]):
            return {"error": _fill(T["has_tech"], {"skill": name, "name": tn})}
        cell = "; ".join(f"{te['name']} [{te['tag']} {te['rank']}]" for te in sk["techniques"] + [
            {"name": tn, "tag": tag, "rank": rank}])
        return {"ops": [{"op": "row", "file": FILE, "match": match, "values": {"techniques": cell}, "why": "ladder"}],
                "note": _fill(T["new_tech"], {"skill": name, "name": tn, "tag": tag, "rank": practice.rank_name(rank)})}
    tag = canon(add)
    if not tag:
        return {"error": _fill(T["unknown"], {"tag": add})}
    if tag in sk["tags"]:
        return {"error": _fill(T["has_tag"], {"skill": name, "tag": tag})}
    if len(sk["tags"]) >= MAX_TAGS:
        return {"error": _fill(T["full"], {"skill": name, "max": MAX_TAGS})}
    if rank > sk["rank"]:
        return {"error": _fill(T["too_low"], {"skill": name, "have": practice.rank_name(sk["rank"]),
                                              "rank": practice.rank_name(rank)})}
    if rank <= sk["grown"]:
        return {"error": _fill(T["grown"], {"skill": name, "rank": practice.rank_name(sk["grown"])})}
    return {"ops": [{"op": "row", "file": FILE, "match": match,
                     "values": {"tags": ", ".join(sk["tags"] + [tag]), "grown": str(rank)}, "why": "ladder"}],
            "note": _fill(T["new_tag"], {"skill": name, "tag": tag})}


# ---------------------------------------------------------------- CODE FACTS + the prompt

def facts_lines(root) -> list[str]:
    """The hero's skills with tags + rank per tag (+ techniques), then the untagged ones. [] = no skills."""
    sks = skills(root)
    out, bare = [], []
    for sk in sks:
        if not sk["tags"]:
            bare.append(sk["name"])
            continue
        line = f"- {sk['name']}: " + ", ".join(f"{t} {practice.rank_name(_on(sk, t))}" for t in sk["tags"])
        line += T["facts_auto"] if sk["auto"] else ""
        if sk["techniques"]:
            line += _fill(T["facts_tech"], {"list": ", ".join(f"{te['name']} [{te['tag']} {te['rank']}]"
                                                                for te in sk["techniques"])})
        out.append(line)
    if bare:
        out.append("- " + _fill(T["facts_untagged"], {"list": ", ".join(bare)}))
    return [T["facts_head"]] + out if out else []


def prompt_text() -> str:
    """The Director's tagging rules + the tag list (generated from ladder.json, never duplicated in the .md)."""
    return prompts.resolve(D["prompt"]) + "\n" + "\n".join(f"- {t}: {v['means']}" for t, v in D["tags"].items())


# ---------------------------------------------------------------- vectors + self-check

VECTORS = Path(__file__).parent.parent / "data" / "ladder_vectors.json"


def call(root, fn: str, a: dict):
    """One vector step (the Rust test dispatches the same names)."""
    act = a.get("actor", "")
    if fn == "tag_skill":
        return tag_skill(root, a["skill"], a["tags"], act)
    if fn == "evolve":
        return evolve(root, a["skill"], a["add"], a["rank"], act)
    if fn == "level":
        return level(root, a["tag"], act)
    if fn == "allowed":
        return allowed(root, a["need"], act)
    if fn == "read":
        return read(root, a["tag"], a["opp_rank"], a["seed"], a["cursor"], act, a.get("opp", ""))
    if fn == "risky":
        return risky(root, a["tag"], a["opp_rank"], a["seed"], a["cursor"], act, a.get("opp", ""))
    if fn == "facts":
        return facts_lines(root)
    raise ValueError(fn)


def run_vectors(v: dict, regen: bool = False) -> int:
    n = 0
    for case in v["auto_tags"]:
        got = auto_tags(case["in"])
        if regen:
            case["want"] = got
        assert got == case["want"], (case, got)
        n += 1
    for case in v["validate"]:
        got = validate_tags(case["in"])
        if regen:
            case["want"] = got
        assert got == case["want"], (case, got)
        n += 1
    for case in v["cases"]:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            for f, t in v["fixtures"][case["fixture"]].items():
                (d / f).write_bytes(t.encode("utf-8"))
            got = []
            for st in case["steps"]:
                r = json.loads(json.dumps(call(d, st["fn"], st.get("args", {}))))
                if isinstance(r, dict) and r.get("ops"):
                    ap = records.apply(d, r["ops"], {})
                    assert not ap["rejected"], ap["rejected"]
                got.append(r)
            files = {f: (d / f).read_text(encoding="utf-8") for f in (FILE,) if (d / f).is_file()}
        if regen:
            case["want"], case["files"] = got, files
        assert got == case["want"], (case["name"], json.dumps(got, indent=1)[:3000])
        assert files == case["files"], (case["name"], files)
        n += 1
    return n


def _check(regen: bool) -> None:
    seen = {}
    for t, x in D["tags"].items():
        assert t == _key(t) and x["means"], t
        for a in [t] + x["aliases"]:
            assert seen.setdefault(_key(a), t) == t, f"alias {a!r} on {seen[_key(a)]} and {t}"
    assert 30 <= len(D["tags"]) <= 50 and len(D["bonus"]) == len(D["efficiency"]) == MAX_RANK + 1
    assert max(D["bonus"]) <= 3 and len(D["info_names"]) == len(D["info_at"]) + 1
    degs = {"exceptional success", "full success", "complication", "partial success", "failure"}
    assert set(D["read_reveal"]) == set(D["risky_outcome"]) == degs
    assert validate_tags("Sleight of hand, cards, bogus, gambling, melee, stealth") == {
        "tags": ["sleight", "gamble", "melee"], "notes": ["unknown tag dropped: bogus",
                                                          "only 3 tags per skill, dropped: stealth"]}
    assert canon("Swordsmanship") == "melee" and canon("read-people") == "read_people"
    assert _techs("Ghost Deal [sleight 2]; bad; X [nope 1]; Card Sense [gamble 4]") == [
        {"name": "Ghost Deal", "tag": "sleight", "rank": 2}, {"name": "Card Sense", "tag": "gamble", "rank": 4}]
    src = prompts.DIR / "ladder" / "tag-skills.md"
    assert src.is_file() and "skill_tags" in src.read_text(encoding="utf-8")
    v = json.loads(VECTORS.read_text(encoding="utf-8"))
    n = run_vectors(v, regen)
    if regen:
        VECTORS.write_text(json.dumps(v, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"ladder: {len(D['tags'])} tags, {n} vector cases ok")


if __name__ == "__main__":
    from rpgtui.power import ladder as _l   # one module instance (store.VPath identity)
    _l._check("--regen" in sys.argv)
