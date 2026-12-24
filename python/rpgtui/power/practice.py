"""practice.py — practice + skills (docs/features/practice-skills.md). Twin: rust/src/power/practice.rs; both pinned by
data/practice_vectors.json, tuned by data/practice.json.

Code keeps the numbers, the AI keeps the story. Every turn the app tags what the hero (or an NPC) practised (the
plan's check skill, or a `practice` tag), and `log` turns those tags into Records change requests that are committed
WITH the turn (one transaction, listed in the turn file):
  - the ledger row in PRACTICE.md (actor, skill, name, sessions, minutes, turn) — the .md is the truth, so the
    skill-only save carries it; store.derive mirrors it into game.db's `practice` table;
  - after sessions_for_rank[1] sessions the skill is written onto CHARACTER.md's skills table as Novice (rating 1);
  - training time always pays DP (fairness floor); with enough sessions AND DP the rank goes up
    (Novice, Apprentice, Adept, Expert, Master = sheet rating 1-5; cost = resolution.md §6 skill cost).
`facts_lines` is the CODE FACTS block (skills + ranks + practice), `guard` refuses AI requests that would remove or
downgrade a practised skill or touch the ledger.

Check: python -m rpgtui.power.practice          (--regen rewrites the expected values in the vectors)
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
from pathlib import Path

from ..items import charsheet
from ..core import records, tools
from ..core.engine_native import state_map
from ..core.store import P

CFG = json.loads((Path(__file__).parent.parent / "data" / "practice.json").read_text(encoding="utf-8"))
LEDGER = CFG["ledger_file"]
RANKS = CFG["ranks"]
MAX_RANK = len(RANKS) - 1
_ALIAS = {}
for _canon, _alts in CFG["aliases"].items():
    for _a in [_canon] + _alts:
        _ALIAS[charsheet.slug(_a)] = _canon


# ---------------------------------------------------------------- names

def _base(name: str) -> str:
    """lowercase, no (parenthetical), no rating numbers, single spaces; then the alias table."""
    s = re.sub(r"\([^)]*\)", " ", str(name).lower())
    s = re.sub(r"[-+]?\d+(?:/\d+)?", " ", s)
    s = " ".join(s.replace("_", " ").split())
    return _ALIAS.get(charsheet.slug(s), s)


def _stem(s: str) -> str:
    for suf in ("ing", "ery", "ers", "er", "s"):
        if s.endswith(suf) and len(s) - len(suf) >= 3:
            return s[:-len(suf)]
    return s


def _same(a: str, b: str) -> bool:
    if a == b or _stem(a) == _stem(b):
        return True
    return "-" not in a + b and min(len(a), len(b)) >= 4 and (a.startswith(b) or b.startswith(a))


def _title(s: str) -> str:
    return " ".join(w[:1].upper() + w[1:] for w in s.split())


def normalize_skill(name: str, known=()) -> tuple[str, str]:
    """-> (id, display name). `known` = names already on the sheet / in the ledger: a match returns that name's id and
    spelling (cook, Cooking (culinary), cookery -> the sheet's "Cooking"). ponytail: alias table + stem/prefix match,
    no edit distance (same result in both apps); add aliases in practice.json when a spelling slips through."""
    sid = charsheet.slug(_base(name))
    for k in known:
        kid = charsheet.slug(_base(k))
        if kid and sid and _same(kid, sid):
            return kid, k
    return sid, _title(_base(name))


# ---------------------------------------------------------------- reading the save

def _read(root, rel: str) -> str:
    p = root / rel
    return p.read_text(encoding="utf-8") if p.is_file() else ""


def _int(s, default=0) -> int:
    m = re.search(r"\d+", str(s or ""))
    return int(m.group()) if m else default


def ledger_text(text: str) -> list[dict]:
    """PRACTICE.md rows: [{actor, skill, name, sessions, minutes, last_turn}] (store.derive -> `practice` table)."""
    out = []
    for t in records.tables(text):
        if not {"actor", "skill", "sessions"} <= set(t["head"]):
            continue
        lines = text.split("\n")
        for i in t["rows"]:
            c = dict(zip(t["head"], records._cells(lines[i])))
            if c.get("actor") and c.get("skill"):
                out.append({"actor": c["actor"], "skill": c["skill"], "name": c.get("name") or c["skill"],
                            "sessions": _int(c.get("sessions")), "minutes": _int(c.get("minutes")),
                            "last_turn": _int(c.get("turn"))})
    return out


def hero_id(root) -> str:
    return (state_map(root).get("character_id") or "").strip() or "hero"


def _sheet(root) -> dict:
    return charsheet.parse(root)


def _rating(sheet: dict, sid: str):
    """The sheet rating of skill `sid` (max over matching rows), None when not on the sheet."""
    best = None
    for s in sheet["skills"]:
        if _same(charsheet.slug(_base(s["name"])), sid):
            best = s["rating"] if best is None else max(best, s["rating"])
    return best


def _sessions_rank(n: int) -> int:
    return max(r for r, need in enumerate(CFG["sessions_for_rank"]) if n >= need)


def rank_name(r: int) -> str:
    return RANKS[max(0, min(MAX_RANK, r))]


def rank_of(root, actor: str, skill: str) -> tuple[int, str]:
    """(rating, rank name). The hero: the sheet's rating; anyone else: what their practice sessions earned."""
    root = P(root)
    sheet = _sheet(root) if actor == hero_id(root) else None
    rows = ledger_text(_read(root, LEDGER))
    sid, _ = normalize_skill(skill, ([s["name"] for s in sheet["skills"]] if sheet else []) +
                             [r["name"] for r in rows if r["actor"] == actor])
    if sheet is not None:
        r = _rating(sheet, sid) or 0
    else:
        r = next((_sessions_rank(x["sessions"]) for x in rows if x["actor"] == actor and x["skill"] == sid), 0)
    return r, rank_name(r)


# ---------------------------------------------------------------- tagging + logging

def train_dp(minutes: int, kind: str, root=None) -> int:
    """DP one session earns: training always pays (floor), a use in play pays use_dp (skillfx modifiers apply)."""
    from . import skillfx   # skillfx imports practice
    v = lambda k: skillfx.val(root, "practice." + k, CFG[k])   # noqa: E731
    if kind != "train":
        return v("use_dp")
    return min(v("train_dp_cap"), max(v("train_dp_floor"), int(minutes) // v("train_minutes_per_dp")))


def tags_from_plan(root, plan: dict, minutes: int = 0) -> list[dict]:
    """Practice entries a turn plan implies: each check's skill (the first non-attribute term of capability_from,
    "stealth 3 + body 1" -> stealth) plus the Director's explicit `practice` tags [{actor, skill, minutes?, kind?}]."""
    root = P(root)
    hero = hero_id(root)
    sheet = _sheet(root) if (root / "CHARACTER.md").is_file() else {"attributes": [], "abilities": []}
    skip = {charsheet.slug(w) for w in CFG["attribute_words"]}
    skip |= {charsheet.slug(_base(a["name"])) for a in sheet["attributes"] + sheet["abilities"]}

    def who(a) -> str:
        a = str(a or "").strip()
        return hero if a.lower() in ("", "hero", "player", "pc", "you", hero.lower()) else a

    out = []
    for c in plan.get("checks") or []:
        for term in re.split(r"[+,;&]", str(c.get("capability_from") or "")):
            b = charsheet.slug(_base(term))
            if b and b not in skip:
                out.append({"actor": who(c.get("actor")), "skill": term.strip(), "minutes": int(minutes), "kind": "use"})
                break
    for t in plan.get("practice") or []:
        if isinstance(t, dict) and str(t.get("skill") or "").strip():
            out.append({"actor": who(t.get("actor")), "skill": str(t["skill"]).strip(),
                        "minutes": int(t.get("minutes") or minutes), "kind": t.get("kind") or "use"})
    return out


def _hm(m: int) -> str:
    h, m = divmod(int(m), 60)
    return f"{h}h {m}m" if h and m else f"{h}h" if h else f"{m}m"


def _skills_table(text: str):
    """(heading line, table) of CHARACTER.md's skills table (a `skill` column under a '## Skills...' heading)."""
    for t in records.tables(text):
        if "skill" in t["head"] and t["section"][3:].strip().lower().startswith("skills"):
            return t["section"], t
    return None, None


def _new_cell(old: str, r: int) -> str:
    return re.sub(r"\d+", str(r), old, count=1) if re.search(r"\d+", old) else str(r)


def _sheet_ops(text: str, name: str, sid: str, old: int | None, new: int, tree: bool) -> list[dict]:
    """Change requests that put `name` at rating `new` on CHARACTER.md."""
    ops = []
    head, t = _skills_table(text)
    lines = text.split("\n")
    row = None
    if t:
        si = t["head"].index("skill")
        for i in t["rows"]:
            c = records._cells(lines[i])
            if si < len(c) and _same(charsheet.slug(_base(c[si])), sid):
                row = dict(zip(t["head"], c))
                break
    if row is not None:
        ops.append({"op": "row", "file": "CHARACTER.md", "table": head, "match": {"skill": row["skill"]},
                    "values": {"rating": _new_cell(row.get("rating", ""), new)}, "why": "practice"})
    elif t:
        v = {"skill": name, "rating": str(new)}
        if "desc" in t["head"]:
            v["desc"] = "learned by practice"
        ops.append({"op": "row", "file": "CHARACTER.md", "table": head, "values": v, "why": "practice"})
    else:
        tab = f"| skill | rating |\n|---|---|\n| {name} | {new} |\n"
        sec = next((h for h, _ in _sections(text) if h[3:].strip().lower().startswith("skills")), None)
        if sec is None:
            ops.append({"op": "section", "file": "CHARACTER.md", "heading": "## Skills", "text": tab, "why": "practice"})
        else:
            body = dict(_sections(text))[sec].rstrip("\n")
            ops.append({"op": "section", "file": "CHARACTER.md", "heading": sec,
                        "text": (body + "\n\n" if body.strip() else "") + tab, "why": "practice"})
    if tree:
        nodes = [r for r in records.tables(text) if "node" in r["head"] and "tier" in r["head"]]
        nid = f"sk:{sid}"
        has = nodes and any(records._cells(lines[i])[nodes[0]["head"].index("node")] == nid for i in nodes[0]["rows"]
                            if len(records._cells(lines[i])) > nodes[0]["head"].index("node"))
        if has:
            ops.append({"op": "row", "file": "CHARACTER.md", "table": nodes[0]["section"], "match": {"node": nid},
                        "values": {"tier": str(new), "status": "owned"}, "why": "practice"})
        elif nodes and old is None:
            ops.append({"op": "row", "file": "CHARACTER.md", "table": nodes[0]["section"],
                        "values": {"node": nid, "name": name, "branch": "Skills", "kind": "skill", "tier": str(new),
                                   "requires": "-", "cost_dp": "0", "status": "owned", "desc": "learned by practice"},
                        "why": "practice"})
    return ops


def _sections(text: str) -> list[tuple[str, str]]:
    """('## heading' line, body) per section."""
    out, head, body = [], None, []
    for ln in text.split("\n"):
        if ln.startswith("## "):
            if head is not None:
                out.append((head, "\n".join(body)))
            head, body = ln.strip(), []
        elif head is not None:
            body.append(ln)
    if head is not None:
        out.append((head, "\n".join(body)))
    return out


def _prior_dp(prior, dp: int) -> int:
    """DP after the turn's other change requests (stat dp delta / set), applied in order before practice's own."""
    for c in prior or []:
        if isinstance(c, dict) and c.get("op") == "stat" and str(c.get("key", "")).strip().lower() == "dp":
            try:
                dp = int(float(c["set"])) if "set" in c else dp + int(float(c.get("delta", 0)))
            except (TypeError, ValueError, OverflowError):   # "inf": Records refuses it, never a crash here
                continue
    return dp


def log(root, entries: list[dict], prior=()) -> dict:
    """Practice entries [{actor, skill, minutes, kind: use|train}] -> {"ops": change requests, "events": [...]}.
    Pure: reads the save, writes nothing. The caller appends ops to the turn's changes (after guard) so Records
    commits them with the turn. Entries for the same actor + skill count as one session each, summed.
    prior = the turn's other change requests (Records applies them first): their DP spend counts before auto-buy, so
    auto-buy never takes DP below 0 (practice-skills.md, must fix at integration)."""
    root = P(root)
    hero = hero_id(root)
    rows = ledger_text(_read(root, LEDGER))
    ch_text = _read(root, "CHARACTER.md")
    sheet = _sheet(root) if ch_text else None
    st_dp = records._num(state_map(root).get("dp"))
    dp = _prior_dp(prior, sheet["dp"] if sheet else 0)
    agg: dict[tuple, dict] = {}
    for e in entries:
        actor = str(e.get("actor") or hero).strip() or hero
        known = ([s["name"] for s in sheet["skills"]] if sheet and actor == hero else []) + \
                [r["name"] for r in rows if r["actor"] == actor]
        sid, name = normalize_skill(e.get("skill", ""), known)
        if not sid:
            continue
        a = agg.setdefault((actor, sid), {"actor": actor, "sid": sid, "name": name, "n": 0, "min": 0, "dp": 0,
                                          "train": 0})
        mins = max(0, int(e.get("minutes") or 0))
        a["n"] += 1
        a["min"] += mins
        a["dp"] += train_dp(mins, e.get("kind") or "use", root) if actor == hero else 0
        a["train"] += mins if e.get("kind") == "train" else 0
    ops, events = [], []

    def ev(kind, a, text):
        events.append({"event": kind, "actor": a["actor"], "skill": a["sid"], "text": text})

    for a in agg.values():
        old_row = next((r for r in rows if r["actor"] == a["actor"] and r["skill"] == a["sid"]), None)
        before = old_row["sessions"] if old_row else 0
        n, mins = before + a["n"], (old_row["minutes"] if old_row else 0) + a["min"]
        name = old_row["name"] if old_row else a["name"]
        v = {"actor": a["actor"], "skill": a["sid"], "name": name, "sessions": str(n), "minutes": str(mins)}
        if old_row:
            ops.append({"op": "row", "file": LEDGER, "match": {"actor": a["actor"], "skill": a["sid"]},
                        "values": {"sessions": str(n), "minutes": str(mins)}, "why": "practice"})
        else:
            ops.append({"op": "row", "file": LEDGER, "values": v, "why": "practice"})
        if a["actor"] != hero or sheet is None:
            r = _sessions_rank(n)
            ev("practice", a, f"{a['actor']} practised {name}: session {n} ({rank_name(r)})")
            continue
        def dp_op(d: int, why: str) -> None:   # STATE has no dp row yet (dp kept in Progression): write it whole
            nonlocal st_dp
            ops.append({"op": "stat", "key": "dp", **({"delta": d} if st_dp is not None else {"set": dp, "new": True}),
                        "why": why})
            st_dp = dp

        if a["dp"]:
            dp += a["dp"]
            dp_op(a["dp"], f"training {name}")
            ev("dp", a, f"+{a['dp']} DP for {_hm(a['train'])} training in {name}")
        old = _rating(sheet, a["sid"])
        r = old or 0
        spent = 0
        if r == 0 and n >= CFG["sessions_for_rank"][1]:
            r = 1
            ev("registered", a, f"{name} is on the sheet: {rank_name(1)}")
        while r < MAX_RANK and n >= CFG["sessions_for_rank"][r + 1]:
            c = charsheet.cost(sheet["costs"], "skill", r + 1)
            if not CFG["auto_buy"] or dp < c:
                if before < CFG["sessions_for_rank"][r + 1]:   # crossed this turn: say it once
                    ev("ready", a, f"{name} is ready for {rank_name(r + 1)}: needs {c} DP (have {dp})")
                break
            r, dp, spent = r + 1, dp - c, spent + c
            ev("ranked", a, f"{name} ranked up: {rank_name(r)} (-{c} DP)")
        if r != (old or 0):
            ops += _sheet_ops(ch_text, name, a["sid"], old, r, not sheet["tree_derived"])
        if spent:
            dp_op(-spent, f"rank up {name}")
        nxt = CFG["sessions_for_rank"][r + 1] if r < MAX_RANK else None
        ev("practice", a, f"{name}: practice session {n} ({rank_name(r)}"
                          + (f"; {rank_name(r + 1)} at {nxt} sessions)" if nxt else ")"))
    return {"ops": ops, "events": events}


# ---------------------------------------------------------------- CODE FACTS + the Records guard

def facts_lines(root, turn: int | None = None) -> list[str]:
    """The CODE FACTS lines: every sheet skill with its rank, practice progress, and what is being learned."""
    root = P(root)
    hero = hero_id(root)
    rows = ledger_text(_read(root, LEDGER))
    sheet = _sheet(root) if (root / "CHARACTER.md").is_file() else None
    if turn is None:
        turn = max([r["last_turn"] for r in rows] + [0])
    out, seen = [], set()
    if sheet:
        for s in sheet["skills"]:
            sid = charsheet.slug(_base(s["name"]))
            row = next((r for r in rows if r["actor"] == hero and _same(r["skill"], sid)), None)
            line = f"{s['name']}: {rank_name(s['rating'])} ({s['rating']}/{MAX_RANK})"
            if row:
                seen.add(row["skill"])
                line += f", practised {row['sessions']} sessions / {_hm(row['minutes'])}"
                if s["rating"] < MAX_RANK:
                    line += f"; {rank_name(s['rating'] + 1)} at {CFG['sessions_for_rank'][s['rating'] + 1]}"
                if turn - row["last_turn"] < CFG["recent_turns"]:
                    line += f"; last T{row['last_turn']:04d}"
            out.append(line)
    for r in rows:
        if r["actor"] == hero and r["skill"] not in seen:
            out.append(f"{r['name']}: learning, {r['sessions']} of {CFG['sessions_for_rank'][1]} sessions to "
                       f"{rank_name(1)}")
    npcs = [r for r in rows if r["actor"] != hero and turn - r["last_turn"] < CFG["recent_turns"]]
    for r in npcs:
        out.append(f"{r['actor']} practises {r['name']}: {rank_name(_sessions_rank(r['sessions']))}, "
                   f"{r['sessions']} sessions")
    if not out:
        return []
    return ["Skills (code-kept: the hero HAS every skill listed; never call one unregistered, never lower a rank):"] + \
        ["- " + x for x in out]


def fact(root) -> str:
    """clock.register(practice.fact): facts_lines as the clock's CODE FACTS provider ('- ' lines, '' = none)."""
    lines = facts_lines(root)
    return "\n".join(["- " + lines[0]] + ["  " + x for x in lines[1:]]) if lines else ""


def _skill_map(text: str) -> dict[str, int]:
    out: dict[str, int] = {}
    lines = text.split("\n")
    for t in records.tables(text):
        if "skill" in t["head"] and t["section"][3:].strip().lower().startswith("skills"):
            si, ri = t["head"].index("skill"), t["head"].index("rating") if "rating" in t["head"] else None
            for i in t["rows"]:
                c = records._cells(lines[i])
                if si < len(c) and c[si]:
                    sid = charsheet.slug(_base(c[si]))
                    r = _int(c[ri]) if ri is not None and ri < len(c) else 0
                    out[sid] = max(out.get(sid, 0), r)
    return out


def guard(changes: list, root) -> list[list]:
    """AI change requests Records must refuse: any edit of the practice ledger, and any CHARACTER.md edit that would
    remove or lower a practised skill. -> [[request json, why]] (Records' rejected format); drop those requests
    before apply. ponytail: each request is checked against the current sheet alone, not chained."""
    root = P(root)
    hero = hero_id(root)
    practised = {r["skill"] for r in ledger_text(_read(root, LEDGER)) if r["actor"] == hero and r["sessions"] > 0}
    text = _read(root, "CHARACTER.md")
    before = _skill_map(text)
    prot = {sid: r for sid, r in before.items() if r > 0 and any(_same(sid, p) for p in practised)}
    out = []
    for c in changes or []:
        if not isinstance(c, dict):
            continue
        f = str(c.get("file") or "").replace("\\", "/").strip().lstrip("/")
        key = json.dumps(c, ensure_ascii=False, sort_keys=True)
        if f.lower() == LEDGER.lower():
            out.append([key, f"{LEDGER} is the app's practice ledger (code keeps it)"])
            continue
        if f != "CHARACTER.md" or not prot:
            continue
        op = c.get("op")
        if op == "field":
            after = tools.patch_row(text, str(c.get("key", "")).strip(), records._clean(c.get("value", "")))
        elif op == "section":
            after = tools.replace_section(text, str(c.get("heading", "")).strip(), str(c.get("text", "")))
        elif op == "append":
            after = text + "\n" + str(c.get("text", ""))
        elif op == "write":   # a whole-file write (pipeline BOOKKEEP's @@FILE), checked as the new text
            after = str(c.get("text", ""))
        elif op == "row":
            vals = {str(k).lower(): v for k, v in (c.get("values") or {}).items()} if isinstance(c.get("values"), dict) else {}
            m = {str(k).lower(): v for k, v in (c.get("match") or {}).items()} if isinstance(c.get("match"), dict) else {}
            name = vals.get("skill") or m.get("skill")
            sid = charsheet.slug(_base(name)) if name else ""
            hit = next((p for p in prot if sid and _same(p, sid)), None)
            if hit and "rating" in vals and _int(vals["rating"]) < prot[hit]:
                out.append([key, f"{name} is a practised skill at {rank_name(prot[hit])}: the AI cannot lower it"])
            continue
        else:
            continue
        now = _skill_map(after)
        lost = [p for p in prot if max([r for s, r in now.items() if _same(s, p)] + [-1]) < prot[p]]
        if lost:
            out.append([key, "would remove or lower practised skill(s): " + ", ".join(sorted(lost))])
    return out


# ---------------------------------------------------------------- vectors + self-check

VECTORS = Path(__file__).parent.parent / "data" / "practice_vectors.json"


def _fixture(root: Path, files: dict) -> Path:
    for n, t in files.items():
        (root / n).parent.mkdir(parents=True, exist_ok=True)
        (root / n).write_bytes(t.encode("utf-8"))
    return root


def run_vectors(v: dict, regen: bool = False) -> int:
    n = 0
    for case in v["normalize"]:
        got = list(normalize_skill(case["name"], case.get("known", [])))
        if regen:
            case["want"] = got
        assert got == case["want"], (case, got)
        n += 1
    for case in v["cases"]:
        with tempfile.TemporaryDirectory() as td:
            d = _fixture(Path(td), v["fixtures"][case["fixture"]])
            got = {}
            if "plan" in case:
                got["tags"] = tags_from_plan(d, case["plan"], case.get("minutes", 0))
            for step in case.get("steps", []):   # each step = one committed turn through Records (practice ops join AFTER guard)
                rep = log(d, step)
                ap = records.apply(d, rep["ops"], {})
                assert not ap["rejected"], ap["rejected"]
                got.setdefault("events", []).append(rep["events"])
                got.setdefault("ops", []).append(rep["ops"])
            if "guard" in case:
                got["guard"] = guard(case["guard"], d)
            got["facts"] = facts_lines(d)
            got["files"] = {f: (d / f).read_text(encoding="utf-8") for f in ("CHARACTER.md", "STATE.md", LEDGER)
                            if (d / f).is_file()}
            got["rank"] = [list(rank_of(d, a, s)) for a, s in case.get("rank", [])]
        got = json.loads(json.dumps(got))
        if regen:
            case["want"] = got
        assert got == case["want"], (case["name"], json.dumps(got, indent=1)[:3000])
        n += 1
    return n


def _check(regen: bool) -> None:
    v = json.loads(VECTORS.read_text(encoding="utf-8"))
    assert train_dp(0, "train") == 1 and train_dp(600, "train") == 4 and train_dp(240, "train") == 2
    assert train_dp(600, "use") == 0
    assert _prior_dp([{"op": "stat", "key": "dp", "delta": -3}, {"op": "item"}], 5) == 2 and \
        _prior_dp([{"op": "stat", "key": "DP", "set": 1}], 5) == 1, "auto-buy sees the AI's DP spend first"
    assert normalize_skill("Cooking (culinary)")[0] == "cooking" and normalize_skill("cook")[0] == "cooking"
    n = run_vectors(v, regen)
    # the ledger reaches game.db (derived view) and survives export -> import
    from ..core import store
    with store.tempdir() as td:
        src = _fixture(Path(td) / "src", v["fixtures"]["basic"])
        save = store.import_folder(src, Path(td) / "db")
        for _ in range(3):
            records.apply(save.root, log(save.root, [{"actor": "", "skill": "cook", "minutes": 60, "kind": "train"}])["ops"], {})
        got = save.con.execute("SELECT actor, skill, name, sessions, minutes, last_turn FROM practice").fetchall()
        assert got == [("mira", "cooking", "Cooking", 3, 180, 3)], got
        store.export(save, Path(td) / "out")
        b = store.import_folder(Path(td) / "out", Path(td) / "db2")
        assert b.con.execute("SELECT sessions FROM practice").fetchall() == [(3,)]
        assert "Cooking | 1" in (b.root / "CHARACTER.md").read_text()
    if regen:
        VECTORS.write_text(json.dumps(v, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"practice: {n} vector cases + store round trip ok")


if __name__ == "__main__":
    from rpgtui.power import practice as _p   # one module instance (store.VPath identity)
    _p._check("--regen" in sys.argv)
