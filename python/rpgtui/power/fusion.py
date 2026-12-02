"""fusion.py — SYNERGY + FUSION, phase 2 of combinatorial skills (docs/features/combinatorial-skills.md). Twin:
rust/src/power/fusion.rs; both pinned by data/fusion_vectors.json, knobs + texts in data/skillatoms.json.

The AI still invents (names, effects, the story of the pairing); code owns the reaction and the sizes.
  combo(root, c)  {"op":"skill_combo","skills":[lead, partner],"situation","changes",flags?,distance?}
                  -> {uses [2 skill_use requests], step, react, note, events} | {error}: both skills pay their cost and
                  a use; the lead carries the AI's changes at its envelope moved by the reaction (amplify +1, cancel
                  -1, merge 0 + a combined effect line); every cap still holds (envelope max, loot +3 bonus cap).
  fuse(root, c)   {"op":"skill_fuse","skills":[a, b],"name","effect","atoms"?,flaws?,uses?,resources?}
                  -> {ops, note, events} | {error}: both sources Adept+, the new skill lands on the sheet at the lower
                  source rank - rank_drop with its effect (skillfx.define) and a kind merged from the AI's tags + both
                  sources' atoms; the sources stay.
  retag(root, c)  {"op":"skill_tag","skill","atoms"} -> {ops, note, events} | {error}: a defined hero skill gets new
                  tags (its ## Kinds row) WITHOUT a rank-up, once per rank (a rank-up re-tags through skill_upgrade).
  Once per rank: a source fuses at most once per rank it holds, a skill re-tags at most once per rank (SKILLLOG
                  fuse / tag rows carry `<- sid@rank`).
  run(root, c, use, cursor) -> (result, cursor): the engine's one dispatch line; use(request, step, cursor) runs one
                  skill_use through the engine's normal path (guards, roll mods, ripple, SKILLLOG).
A refusal is {error: reason}: phase3_ops refuses it and the reason reaches the AI through the usual nudge path.

Check: python -m rpgtui.power.fusion          (--regen rewrites the expected values in the vectors)
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

from . import practice, skillatoms, skillfx
from ..core import records

D = skillatoms.D
T = D["text"]


def _fill(s: str, v: dict) -> str:
    for k, x in v.items():
        s = s.replace("{" + k + "}", str(x))
    return s


def _two(root, c: dict):
    """The request's two skills -> [kind_of a, kind_of b] or None (missing / the same skill twice)."""
    sk = c.get("skills")
    if not isinstance(sk, list) or len(sk) != 2 or not all(isinstance(x, str) and x.strip() for x in sk):
        return None
    got = [skillfx.kind_of(root, x) for x in sk]
    return got if got[0]["sid"] and got[1]["sid"] and got[0]["sid"] != got[1]["sid"] else None


def _event(kind: str, ks: list, reason: str, shape: str) -> dict:
    return {"kind": kind, "skill": "+".join(sorted(k["sid"] for k in ks)), "reason": reason, "shape": shape, "prec": ""}


def _at(ks: list) -> str:
    """'<- sid@rank ...': the ranks a fuse / tag event was made at (the once-per-rank memory in SKILLLOG)."""
    return "<- " + " ".join(f"{k['sid']}@{k['rank']}" for k in ks)


def _done(root, kind: str, k: dict) -> bool:
    """This skill already made a `kind` (fuse / tag) event at its current rank (SKILLLOG rows)."""
    from ..memory import referee   # lazy: referee imports skillfx
    me = f"{k['sid']}@{k['rank']}"
    return any(h.get("kind") == kind and me in str(h.get("reason") or "").partition("<-")[2].split()
               for h in referee.skill_log(root))


def combo(root, c: dict) -> dict:
    """Two skills in one beat -> the reaction + the two skill_use requests (the lead first, then the partner)."""
    ks = _two(root, c)
    if not ks:
        return {"error": T["combo_two"]}
    ctx = dict(skillfx.context(root), flags=c.get("flags") or [], distance=c.get("distance", 0))
    for k in ks:   # both must be usable BEFORE either pays (no half combo)
        u = skillfx.usable(root, k["name"], ctx)
        if not u["ok"]:
            return {"error": u["reason"]}
    rx = skillatoms.react(ks[0]["atoms"], ks[1]["atoms"])
    what = _fill(T[rx["result"]], {"pair": rx["pair"], "into": rx["into"]})
    note = _fill(T["combo"], {"a": ks[0]["name"], "b": ks[1]["name"], "what": what})
    base = {"op": "skill_use", "flags": c.get("flags") or [], "distance": c.get("distance", 0)}
    lead = dict(base, skill=ks[0]["name"], situation=c.get("situation") or "",
                changes=c.get("changes") if isinstance(c.get("changes"), list) else [])
    return {"uses": [lead, dict(base, skill=ks[1]["name"])], "step": rx["step"], "react": rx, "note": note,
            "events": [_event("combo", ks, rx["result"] + (" " + rx["pair"] if rx["pair"] else ""), what)]}


def _merge(*lists) -> list:
    """Canonical atoms, first come first kept inside the axis limits: the AI's tags first, then each source's kind."""
    out, n = [], {}
    for a in (x for xs in lists for x in xs):
        ax = a.partition(":")[0]
        if a not in out and n.get(ax, 0) < D["limits"].get(ax, 0):
            n[ax] = n.get(ax, 0) + 1
            out.append(a)
    return out


def fuse(root, c: dict) -> dict:
    """Two Adept+ skills -> a NEW skill (the AI's name / effect / tags) at the lower source rank - rank_drop."""
    ks = _two(root, c)
    if not ks:
        return {"error": T["fuse_two"]}
    F = D["fusion"]
    for k in ks:
        if k["rank"] < F["min_rank"]:
            return {"error": _fill(T["fuse_rank"], {"skill": k["name"], "have": practice.rank_name(k["rank"]),
                                                     "need": practice.rank_name(F["min_rank"])})}
        if _done(root, "fuse", k):   # one fusion per rank-up per source
            return {"error": _fill(T["fuse_again"], {"skill": k["name"], "rank": practice.rank_name(k["rank"])})}
    nm = " ".join(str(c.get("name") or "").split())[:60]
    if not nm:
        return {"error": T["fuse_name"]}
    new = skillfx.kind_of(root, nm)
    if not new["sid"] or new["rank"] > 0 or new["defined"] or new["sid"] in (ks[0]["sid"], ks[1]["sid"]):
        return {"error": _fill(T["fuse_exists"], {"skill": new["name"] or nm})}
    rank = max(1, min(ks[0]["rank"], ks[1]["rank"]) - F["rank_drop"])
    tags = c.get("atoms")
    tags = tags.split(",") if isinstance(tags, str) else tags if isinstance(tags, list) else []
    prop = {k: v for k, v in c.items() if k not in ("op", "act", "why", "skills", "name")}
    prop["atoms"] = _merge(skillatoms.validate(tags)["atoms"], ks[0]["atoms"], ks[1]["atoms"])
    d = skillfx.define(root, new["name"], prop, rank, granted=rank)
    if "error" in d:
        return {"error": d["error"]}
    sheet = practice._sheet_ops(practice._read(root, "CHARACTER.md"), new["name"], new["sid"], None, rank, False)
    for o in sheet:   # the sheet row says where the skill came from (practice writes "learned by practice")
        if "desc" in (o.get("values") or {}):
            o["values"]["desc"] = _fill(T["fused_desc"], {"a": ks[0]["name"], "b": ks[1]["name"]})
    note = "; ".join([_fill(T["fused"], {"a": ks[0]["name"], "b": ks[1]["name"], "skill": new["name"],
                                         "rank": practice.rank_name(rank)}), d["note"]] + d["notes"])
    return {"ops": sheet + d["ops"], "note": note, "rank": rank,
            "events": [_event("fuse", ks, f"{new['name']} {_at(ks)}", (d.get("kind") or {}).get("line", ""))]}


def retag(root, c: dict) -> dict:
    """{"op":"skill_tag","skill","atoms"}: new tags for a defined hero skill without a rank-up, once per rank. The kind
    row is written the way skillfx define / upgrade write it (compose at the rank + flaws; the floor stays)."""
    k = skillfx.kind_of(root, str(c.get("skill") or ""))
    tags = c.get("atoms")
    if not k["sid"] or not k["defined"] or not skillatoms.validate(tags)["atoms"]:
        return {"error": T["tag_none"]}
    if _done(root, "tag", k):
        return {"error": _fill(T["tag_again"], {"skill": k["name"], "rank": practice.rank_name(k["rank"])})}
    row = skillfx._find(root, k["name"])[3]
    ops, comp = skillfx._kind_ops(root, skillfx._hero(root), k["sid"], tags, k["rank"], len(row["flaws"]))
    note = "; ".join([_fill(T["tagged"], {"skill": k["name"], "line": comp["line"]})] + comp["notes"])
    return {"ops": ops, "note": note, "events": [{"kind": "tag", "skill": k["sid"], "reason": _at([k]),
                                                   "shape": comp["line"], "prec": ""}]}


def run(root, c: dict, use, cursor):
    """The engine's dispatch for skill_combo / skill_fuse -> (result {ops, note, events} | {error}, cursor)."""
    if c.get("op") == "skill_fuse":
        return fuse(root, c), cursor
    if c.get("op") == "skill_tag":
        return retag(root, c), cursor
    r = combo(root, c)
    if "error" in r:
        return r, cursor
    ops, notes = [], [r["note"]]
    for i, u in enumerate(r["uses"]):
        g, cursor = use(u, r["step"] if i == 0 else 0, cursor)
        if "error" in g:
            if i == 0:   # usable() said yes a moment ago; a lead that still fails refuses the whole beat
                return {"error": g["error"]}, cursor
            notes.append(g["error"])
            continue
        ops += g.get("ops") or []
        notes += [x for x in [g.get("note", "")] + list(g.get("notes") or []) if x]
    return {"ops": ops, "note": "; ".join(notes), "events": r["events"]}, cursor


# ---------------------------------------------------------------- vectors + self-check

VECTORS = Path(__file__).parent.parent / "data" / "fusion_vectors.json"


def _use(root):
    """The vectors' stand-in for the engine's skill_use path: skillfx.adjudicate at the reaction step."""
    def use(u: dict, step: int, cursor):
        return skillfx.adjudicate(root, u["skill"], u.get("changes") or [],
                                  {"situation": u.get("situation") or "", "step": step}), cursor
    return use


def call(root, fn: str, a: dict):
    if fn == "define":
        return skillfx.define(root, a["skill"], a["proposal"], a["rank"])
    if fn == "combo":
        return combo(root, a)
    if fn == "fuse":
        return fuse(root, a)
    if fn == "retag":
        return retag(root, a)
    if fn == "run":
        return run(root, a, _use(root), 0)[0]
    if fn == "react":
        return skillatoms.react(a["a"], a["b"])
    if fn == "review":
        from ..memory import referee
        return referee.skill_review(a["events"], [], a["log"], a["day"])
    raise ValueError(fn)


def run_vectors(v: dict, regen: bool = False) -> int:
    for case in v["cases"]:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:   # game.db may stay open
            d = Path(td)
            for f, t in v["fixtures"][case["fixture"]].items():
                (d / f).write_bytes(t.encode("utf-8"))
            got = []
            for st in case["steps"]:
                r = json.loads(json.dumps(call(d, st["fn"], st.get("args", {})), ensure_ascii=False))
                if isinstance(r, dict) and r.get("ops"):
                    ap = records.apply(d, r["ops"], {})
                    assert not ap["rejected"], (case["name"], ap["rejected"])
                if isinstance(r, dict) and r.get("events"):   # the commit's SKILLLOG rows (once-per-rank memory)
                    from ..memory import referee
                    records.apply(d, referee.skill_audit(d, r["events"], [], 1)["ops"], {})
                got.append(r)
            files = {f: (d / f).read_text(encoding="utf-8") for f in (skillfx.FILE, "CHARACTER.md") if (d / f).is_file()}
        if regen:
            case["want"], case["files"] = got, files
        assert got == case["want"], (case["name"], json.dumps(got, indent=1, ensure_ascii=False)[:4000])
        assert files == case["files"], (case["name"], files)
    return len(v["cases"])


def _check(regen: bool) -> None:
    v = json.loads(VECTORS.read_text(encoding="utf-8"))
    n = run_vectors(v, regen)
    if regen:
        VECTORS.write_text(json.dumps(v, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"fusion: {n} vector cases ok" + (" (written)" if regen else ""))


if __name__ == "__main__":
    _check("--regen" in sys.argv)
