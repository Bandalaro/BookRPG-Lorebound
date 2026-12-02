"""World lineage (docs/features/world-lineage.md): a world that passes through many hands.

A pack carries its ledger (LINEAGE.md): one CHAPTER per run (fact_run: hero, parent run, world start/end minute,
fate, summary, ghost story) + a history star schema — facts: fact_beat (the run's ghost beats, absolute minutes),
fact_death, fact_deed, fact_change (the run's world deltas: each changed '## ' section of a world file, text before +
after), fact_whatif (hand-back: what became of a ghost hero in this run); dims: dim_hero, dim_place, dim_faction,
dim_era. Chapters form a tree (parent run); the head line = the ancestors of the open run ('current') or of the newest
own chapter.

- append_chapter (export): this run's chapter, from the live save vs its .genesis snapshot.
- timeline (import screen) + start_at(date): runs ending before the date are settled (deltas applied), runs spanning
  it walk again as ghosts from that date (ghost.attach + their beats), later runs are hidden (a future that has not
  happened in this line; their already-baked deltas are rewound with the 'before' text).
- branch_import (butterfly): another branch of the same world -> its differences since the common ancestor become
  ripple seeds (ripple.on_commit), never an overwrite.
- schedule (idle wave): which ghosts get an AI call this wave. ghost.tick stays the only firer / rewriter.

Truth = the tables in game.db; LINEAGE.md is their .md copy (travels in packs). Tuning + text: data/lineage.json.
Twin: rust/src/world/lineage.rs (parity: data/lineage_vectors.json). Self-check: `python -m rpgtui.world.lineage` (--regen).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from ..core import clock, records
from ..social import ghost
from ..pack import legacy
from ..core.engine_native import state_map
from ..core.store import is_save

D = json.loads((Path(__file__).parent.parent / "data" / "lineage.json").read_text(encoding="utf-8"))
OPEN = D["open_id"]
# (table, columns, integer columns, primary key)
TABLES = (
    ("fact_run", ("id", "ord", "parent", "hero", "start", "end", "fate", "era", "summary", "story", "compact", "baked", "via"),
     ("ord", "start", "end", "compact", "baked"), ("id",)),
    ("fact_beat", ("run", "id", "at", "place", "who", "what", "public", "needs", "effects"), ("at", "public"), ("run", "id")),
    ("fact_death", ("run", "who", "at", "place", "cause"), ("at",), ("run", "who")),
    ("fact_deed", ("run", "ord", "text"), ("ord",), ("run", "ord")),
    ("fact_change", ("run", "ord", "file", "heading", "before", "after"), ("ord",), ("run", "ord")),
    ("fact_whatif", ("run", "ghost", "hero", "fate", "was", "now", "changes"), (), ("run", "ghost")),
    ("dim_hero", ("id", "name", "alias", "card", "goal", "legend"), (), ("id",)),
    ("dim_place", ("id", "name", "parent"), (), ("id",)),
    ("dim_faction", ("id", "name"), (), ("id",)),
    ("dim_era", ("id", "start", "end"), ("start", "end"), ("id",)),
)
BY_RUN = ("fact_beat", "fact_death", "fact_deed", "fact_change", "fact_whatif")


# ---------------------------------------------------------------- the ledger as .md (pure)

def _cell(v) -> str:
    """A table cell: ints plain, text JSON-escaped (newlines kept as \\n, '|' as \\u007c) so it reads back exactly."""
    return str(v) if isinstance(v, int) else json.dumps(str(v or ""), ensure_ascii=False)[1:-1].replace("|", "\\u007c")


def _uncell(c: str, is_int: bool):
    if is_int:
        return int(c) if re.fullmatch(r"-?\d+", c) else 0
    try:
        return json.loads('"' + c + '"')
    except ValueError:
        return c


def empty() -> dict:
    return {t[0]: [] for t in TABLES}


def render_doc(T: dict) -> str:
    """Pure: the ledger -> LINEAGE.md (rows sorted by primary key)."""
    out = D["doc_head"]
    for name, cols, ints, pk in TABLES:
        out += f"\n## {name}\n| {' | '.join(cols)} |\n|{'---|' * len(cols)}\n"
        for r in sorted(T.get(name, []), key=lambda r: [str(r[k]) if k not in ints else f"{r[k]:020d}" for k in pk]):
            out += "| " + " | ".join(_cell(r.get(c, 0 if c in ints else "")) for c in cols) + " |\n"
    return out


def parse_doc(text: str) -> dict:
    """Pure: LINEAGE.md -> the ledger {table: [row dicts]}."""
    T, cur = empty(), None
    by = {t[0]: t for t in TABLES}
    for line in (text or "").split("\n"):
        if line.startswith("## "):
            cur = by.get(line[3:].strip())
            continue
        if not cur or not line.startswith("|"):
            continue
        c = [x.strip() for x in line.strip()[1:-1].split("|")] if line.strip().endswith("|") else []
        if len(c) != len(cur[1]) or c == list(cur[1]) or set("".join(c)) <= set("-: "):
            continue
        T[cur[0]].append({k: _uncell(x, k in cur[2]) for k, x in zip(cur[1], c)})
    return T


# ---------------------------------------------------------------- game.db + LINEAGE.md

def ensure_schema(con) -> None:
    """The lineage tables; a save without them (new, or imported from .md / a pack) fills them from LINEAGE.md."""
    if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='fact_run'").fetchone():
        return
    for name, cols, ints, pk in TABLES:
        con.execute(f"CREATE TABLE IF NOT EXISTS {name} ("
                    + ", ".join(f"{c} {'INTEGER' if c in ints else 'TEXT'}" for c in cols) + f", PRIMARY KEY ({', '.join(pk)}))")
    r = con.execute("SELECT body FROM doc WHERE path=?", (D["doc"],)).fetchone()
    _insert(con, parse_doc(bytes(r[0]).decode("utf-8", errors="replace") if r else ""))


def _insert(con, T: dict) -> None:
    for name, cols, _, _ in TABLES:
        con.executemany(f"INSERT OR REPLACE INTO {name}({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                        [[r.get(c) for c in cols] for r in T.get(name, [])])


def tables(root) -> dict:
    """The whole ledger of this save (a plain folder: parsed from LINEAGE.md)."""
    if not is_save(root):
        p = Path(root) / D["doc"]
        return parse_doc(p.read_text(encoding="utf-8") if p.is_file() else "")
    with root.save.tx():
        con = root.save.con
        ensure_schema(con)
        return {name: [dict(zip(cols, r)) for r in con.execute(f"SELECT {', '.join(cols)} FROM {name} ORDER BY {', '.join(pk)}")]
                for name, cols, _, pk in TABLES}


def _save(root, T: dict) -> None:
    """Replace the ledger (one transaction) + rewrite LINEAGE.md. ponytail: whole-ledger rewrite (a few hundred rows)."""
    with root.save.tx():
        con = root.save.con
        ensure_schema(con)
        for name, *_ in TABLES:
            con.execute(f"DELETE FROM {name}")
        _insert(con, T)
        root.save.put(D["doc"], render_doc(T))


# ---------------------------------------------------------------- the tree (pure)

def _runs(T: dict) -> dict:
    return {r["id"]: r for r in T["fact_run"]}


def head(T: dict) -> str:
    """The run this world continues from: the open run, else the newest own chapter (not merged from a branch)."""
    rs = T["fact_run"]
    if any(r["id"] == OPEN for r in rs):
        return OPEN
    own = [r for r in rs if not r["via"]] or rs
    return max(own, key=lambda r: (r["ord"], r["id"]))["id"] if own else ""


def line(T: dict, top: str | None = None) -> list[dict]:
    """The ancestor chain of `top` (default: head), oldest first."""
    rs, out, x = _runs(T), [], head(T) if top is None else top
    while x in rs and x not in {r["id"] for r in out}:
        out.append(rs[x])
        x = rs[x]["parent"]
    return out[::-1]


def split(T: dict, date: int) -> dict:
    """Pure: the head line's runs at a start date -> settled (ended by then: history), mid (spanning it: their heroes
    walk again as ghosts from that date), future (not happened yet in this line)."""
    out = {"settled": [], "mid": [], "future": []}
    for r in line(T):
        if r["id"] != OPEN:
            out["settled" if r["end"] <= date else "future" if r["start"] > date else "mid"].append(r["id"])
    return out


def compact_rows(T: dict, keep: int) -> list[str]:
    """Pure: all but the newest `keep` chapters keep beats + summary + deltas; their story goes, deeds are capped."""
    old = sorted((r for r in T["fact_run"] if r["id"] != OPEN), key=lambda r: r["ord"])[:-keep or None]
    out = []
    for r in old:
        if r["compact"]:
            continue
        r.update(story="", compact=1)
        ds = sorted((d for d in T["fact_deed"] if d["run"] == r["id"]), key=lambda d: d["ord"])
        T["fact_deed"] = [d for d in T["fact_deed"] if d["run"] != r["id"]] + ds[:D["compact_deeds"]]
        out.append(r["id"])
    return out


def _sections(text: str) -> dict:
    out, cur = {}, None
    for ln in (text or "").split("\n"):
        if ln.startswith("## "):
            cur = ln.rstrip()
            out[cur] = []
        elif cur:
            out[cur].append(ln)
    return {h: "\n".join(b).strip("\n") for h, b in out.items()}


def section_diff(old: str, new: str) -> list[list[str]]:
    """Pure: the '## ' sections of a world file that are new or changed -> [[heading, before, after]] in file order
    (before '' = new). ponytail: removed sections and text above the first heading are not deltas."""
    a, b = _sections(old), _sections(new)
    return [[h, a.get(h, ""), t] for h, t in b.items() if a.get(h) != t]


def branch_diff(ours: dict, theirs: dict) -> dict:
    """Pure: their head line vs ours -> {ancestor, theirs [run ids after it], events [ripple seeds]}: each section
    their branch changed differently from ours since the common ancestor (latest wins), and each death we never had."""
    mine = [r["id"] for r in line(ours)]
    tl = line(theirs)
    anc = next((r["id"] for r in reversed(tl) if r["id"] in mine), "")
    after = lambda ln, a: ln[[r["id"] for r in ln].index(a) + 1:] if a else ln   # noqa: E731
    new, ours_after = after(tl, anc), {r["id"] for r in after(line(ours), anc)} if anc else set(mine)

    def net(T, runs):
        out, o = {}, {r["id"]: r["ord"] for r in T["fact_run"]}
        for c in sorted((c for c in T["fact_change"] if c["run"] in runs), key=lambda c: (o[c["run"]], c["ord"])):
            out[(c["file"], c["heading"])] = (c["after"], c["run"])
        return out
    hero = {r["id"]: r["hero"] for r in theirs["fact_run"]}
    mine_net, their_net = net(ours, ours_after), net(theirs, {r["id"] for r in new})
    events = []
    for (f, h), (txt, run) in their_net.items():
        if mine_net.get((f, h), (None,))[0] != txt:
            events.append({"op": "section", "file": f, "heading": h, "text": txt,
                           "why": ghost._fill(D["why_change"], {"hero": hero.get(run, run), "heading": h})})
    dead_here = {d["who"] for d in ours["fact_death"]}
    for d in sorted(theirs["fact_death"], key=lambda d: (d["at"], d["who"])):
        if d["run"] in {r["id"] for r in new} and d["who"] not in dead_here:
            events.append({"op": "death", "npc": d["who"], "place": d["place"],
                           "why": ghost._fill(D["why_death"], {"hero": hero.get(d["run"], d["run"]), "who": d["who"]})})
    return {"ancestor": anc, "theirs": [r["id"] for r in new], "events": events}


# ---------------------------------------------------------------- export: append this run's chapter

def ghost_id(run: str) -> str:
    return ghost.D["id_prefix"] + ghost._slug(run)


def _genesis_changes(root) -> list[list[str]]:
    g = root / ".genesis"
    if not g.is_dir():
        return []
    out = []
    for name in sorted(p.name for p in g.glob("*.md")):
        if name not in D["delta_skip"]:
            out += [[name, *x] for x in section_diff((g / name).read_text(encoding="utf-8", errors="replace"),
                                                     ghost._read(root, name))]
    return out


def _whatif(root, run: str) -> list[dict]:
    """Hand-back: what became of each ghost hero in this run (its fate beat now + the beats the hero bent)."""
    out = []
    for g in ghost.ghosts(root):
        f, vs = ghost.fate(root, g["id"]), ghost.versions(root, g["id"], False)
        if not f and not vs:
            continue
        out.append({"run": run, "ghost": g["id"], "hero": g["name"], "fate": f.get("state", ""), "was": f.get("was", ""),
                    "now": f.get("now", ""), "changes": ghost._js([{k: x[k] for k in ("was", "now", "cause")}
                                                                    for x in vs[:D["whatif_max"]]])})
    return out


def append_chapter(root, alias: str = "", fate: str = "", rec: dict | None = None, summary: str = "") -> dict:
    """Export / pack hook: write (or refresh) this run's chapter — hero, parent, dates, fate, summary, ghost story,
    deeds, deaths, world deltas vs .genesis, what-if hand-backs, dims — then compact. -> {run, parent, changes,
    deaths, whatif, compacted} or {error}."""
    if not is_save(root):
        return {"error": D["err_db"]}
    rec, info, T = rec or {}, legacy.info(root), tables(root)
    rs = _runs(T)
    rid = info.get("id") or rec.get("id") or f"run-{len(rs) + 1}"
    old = rs.get(rid) or rs.get(OPEN)
    now = clock.now(root)
    parent = old["parent"] if old else head(T)
    start = old["start"] if old else (legacy._int(info.get("born")) or 0)
    fate = fate or rec.get("fate") or info.get("state") or "alive"
    hero = rec.get("hero") or legacy.hero_name(root)
    chron = [ln.strip("- ").strip() for ln in ghost._read(root, "CHRONICLE.md").split("\n") if ln.strip().startswith("-")]
    summ = ghost._txt(summary or rec.get("legend") or (chron[-1] if chron else ""), D["summary_max"])
    era = root.save.meta("world_era") or ""
    for name in BY_RUN:
        T[name] = [r for r in T[name] if r["run"] not in (rid, OPEN)]
    T["dim_hero"] = [r for r in T["dim_hero"] if r["id"] not in (rid, OPEN)]
    T["fact_run"] = [r for r in T["fact_run"] if r["id"] not in (rid, OPEN)] + [{
        "id": rid, "ord": old["ord"] if old else max([r["ord"] for r in T["fact_run"]] + [0]) + 1, "parent": parent,
        "hero": hero, "start": start, "end": now, "fate": fate, "era": era, "summary": summ,
        "story": ghost.story_doc(root, rec)[:D["story_max"]], "compact": 0, "baked": 0, "via": ""}]
    T["fact_change"] += [{"run": rid, "ord": i, "file": f, "heading": h, "before": a, "after": b}
                         for i, (f, h, a, b) in enumerate(_genesis_changes(root))]
    T["fact_deed"] += [{"run": rid, "ord": i, "text": ghost._txt(x)} for i, x in enumerate(legacy.deeds(root))]
    gone = {d["who"] for d in T["fact_death"]}
    dead = [w for w in ghost.live(root)["dead"] if w not in gone] + ([hero] if fate in D["gone_fates"] else [])
    T["fact_death"] += [{"run": rid, "who": w, "at": now, "place": "", "cause": ""} for w in dict.fromkeys(dead)]
    T["fact_whatif"] += _whatif(root, rid)
    T["dim_hero"].append({"id": rid, "name": hero, "alias": ghost._txt(alias) or D["alias_default"],
                          "card": ghost._read(root, "CHARACTER.md").strip()[:D["card_max"]],
                          "goal": ghost._txt(rec.get("unfinished")), "legend": ghost._txt(rec.get("legend"))})
    with root.save.tx():
        con = root.save.con
        places = {a: {"id": a, "name": b or "", "parent": c or ""} for a, b, c in con.execute("SELECT id, name, parent FROM place")}
        from ..social import trade
        trade.ensure_schema(con)
        facs = {a: {"id": a, "name": b or a} for a, b in con.execute("SELECT key, name FROM standing")}
    T["dim_place"] = list({**{r["id"]: r for r in T["dim_place"]}, **places}.values())
    T["dim_faction"] = list({**{r["id"]: r for r in T["dim_faction"]}, **facs}.values())
    eras = {}
    for r in T["fact_run"]:
        if r["era"] and r["id"] != OPEN:
            e = eras.setdefault(r["era"], {"id": r["era"], "start": r["start"], "end": r["end"]})
            e["start"], e["end"] = min(e["start"], r["start"]), max(e["end"], r["end"])
    T["dim_era"] = list(eras.values())
    comp = compact_rows(T, D["full_runs"])
    _save(root, T)
    n = lambda t: sum(1 for r in T[t] if r["run"] == rid)   # noqa: E731
    return {"run": rid, "parent": parent, "changes": n("fact_change"), "deaths": n("fact_death"),
            "whatif": n("fact_whatif"), "compacted": comp}


def record_beats(root, gid: str) -> int:
    """After a lineage ghost's extraction pass: keep its ORIGINAL beats in fact_beat (absolute minutes) so later
    imports replay them without asking the AI again. -> rows stored (0 if the run already has beats)."""
    T = tables(root)
    run = next((r["id"] for r in T["fact_run"] if ghost_id(r["id"]) == gid), "")
    if not run or any(b["run"] == run for b in T["fact_beat"]):
        return 0
    bs = [b for b in ghost.beats(root, gid) if not b["src"]]
    T["fact_beat"] += [{"run": run, "id": b["id"], "at": b["at"], "place": b["place"], "who": ghost._js(b["who"]),
                        "what": b["what"], "public": int(b["public"]), "needs": ghost._js(b["needs"]),
                        "effects": ghost._js(b["effects"])} for b in bs]
    _save(root, T)
    return len(bs)


# ---------------------------------------------------------------- import: the timeline + the start year

def timeline(src) -> list[dict]:
    """The import screen: every chapter, oldest start first, with what-ifs; `line` = on the pack's head line.
    src = a .lbworld pack path or a game folder / save."""
    p = Path(str(src))
    if p.suffix == ".lbworld":
        from ..pack import worldpack
        T, root = parse_doc(worldpack.read(p)["files"].get(D["doc"], "")), None
    else:
        T, root = tables(src), src
    on = {r["id"] for r in line(T)}
    cal = clock.calendar(root) if root is not None and is_save(root) else None
    heroes = {h["id"]: h for h in T["dim_hero"]}
    out = []
    for r in sorted(T["fact_run"], key=lambda r: (r["start"], r["ord"])):
        if r["id"] == OPEN:
            continue
        out.append({"id": r["id"], "hero": r["hero"], "alias": heroes.get(r["id"], {}).get("alias", ""),
                    "parent": r["parent"], "start": r["start"], "end": r["end"], "fate": r["fate"], "summary": r["summary"],
                    "line": r["id"] in on, "via": r["via"], "compact": bool(r["compact"]),
                    "start_text": clock.render(r["start"], cal) if cal else "", "end_text": clock.render(r["end"], cal) if cal else "",
                    "whatif": [{k: w[k] for k in ("ghost", "hero", "fate", "was", "now")}
                               for w in sorted(T["fact_whatif"], key=lambda w: w["ghost"]) if w["run"] == r["id"]]})
    return out


def start_choices(tl: list[dict], alias: str = "") -> list[dict]:
    """Pure: the import screen's start dates from timeline(): per head-line run its start (that hero walks again
    from there) and its midpoint, "after the last run" (everything settled; the default, last), and — for a what-if
    about one of this player's own heroes (their run's alias == `alias`) on the head line — "start from it" (the
    friend's run's end). -> [{label, date}]."""
    on = [r for r in tl if r["line"]]
    if not on:
        return []
    t = lambda r, k: r[k + "_text"] or str(r[k])   # noqa: E731
    out = []
    for r in on:
        out.append({"label": ghost._fill(D["pick_start"], {"hero": r["hero"], "date": t(r, "start")}), "date": r["start"]})
        if r["end"] - r["start"] > 1:
            out.append({"label": ghost._fill(D["pick_mid"], {"hero": r["hero"]}), "date": (r["start"] + r["end"]) // 2})
    mine = {ghost_id(r["id"]) for r in tl if alias and r["alias"] == alias}
    out += [{"label": ghost._fill(D["pick_whatif"], {"hero": w["hero"], "in_hero": r["hero"], "date": t(r, "end")}),
             "date": r["end"]} for r in on for w in r["whatif"] if w["ghost"] in mine]
    last = max(on, key=lambda r: (r["end"], r["start"]))
    return out + [{"label": ghost._fill(D["pick_after"], {"date": t(last, "end")}), "date": last["end"]}]


def ai_beats(rows: list[dict], gid: str, date: int, dm: int) -> list[dict]:
    """Pure: a run's stored beats from `date` on, in the AI form ghost.load_beats takes (day / hour after the date);
    a need on a beat that already happened before the date is dropped (it is history now)."""
    gs = ghost._gs(gid) + "-"
    keep = sorted((b for b in rows if b["at"] >= date), key=lambda b: (b["at"], b["id"]))
    ids = {b["id"] for b in keep}
    out = []
    for b in keep:
        needs = [n for n in json.loads(b["needs"] or "[]") if n.get("kind") != "beat" or n["beat"] in ids]
        out.append({"id": b["id"][len(gs):] if b["id"].startswith(gs) else b["id"], "day": (b["at"] - date) // dm,
                    "hour": (b["at"] - date) % dm // 60, "where": b["place"], "who": json.loads(b["who"] or "[]"),
                    "what": b["what"], "public": bool(b["public"]),
                    "needs": [{"beat": n["beat"][len(gs):]} if n.get("kind") == "beat" else n for n in needs],
                    "effects": json.loads(b["effects"] or "[]")})
    return out


def _attach(root, r: dict, hero: dict) -> str:
    """A run's hero walks this world as a ghost (its LEGENDS.md card + ghost row). -> the ghost id ('' if refused)."""
    gid = ghost_id(r["id"])
    old = ghost._read(root, ghost.D["legends_doc"])
    if not ghost._section(old, f"## {gid}"):
        (root / ghost.D["legends_doc"]).write_text((old.rstrip("\n") + "\n" if old else legacy.D["legends_head"]) + ghost._fill(
            ghost.D["legend_card"], {"id": gid, "hero": r["hero"], "goal": hero.get("goal") or "-", "card": hero.get("card", "")}),
            encoding="utf-8")
    return gid if ghost.attach(root, gid, r["hero"], hero.get("goal", ""), hero.get("legend", "") or r["summary"],
                               r["story"] or r["summary"], "lineage").get("ghost") else ""


def start_at(root, date: int) -> dict:
    """The player picked the start date (import screen): rewind baked deltas of runs not settled by then, apply the
    settled ones, set the clock, attach every mid-story hero as a ghost (+ its beats from that date, or listed in
    `extract` for the AI pass) and every settled hero still alive (no beats: a living legend), open this run's row.
    -> {settled, mid, future, ghosts, extract, applied, reverted, rejected} or {error}."""
    if not is_save(root):
        return {"error": D["err_db"]}
    T = tables(root)
    rs = _runs(T)
    if OPEN in rs:
        return {"error": D["err_open"]}
    sp = split(T, date)
    ops, rev, app = [], [], []
    for rid in sorted((x for x in sp["mid"] + sp["future"] if rs[x]["baked"]), key=lambda x: -rs[x]["ord"]):
        why = ghost._fill(D["why_revert"], {"run": rid, "hero": rs[rid]["hero"]})
        ops += [{"op": "section", "file": c["file"], "heading": c["heading"], "text": c["before"], "why": why}
                for c in sorted((c for c in T["fact_change"] if c["run"] == rid), key=lambda c: -c["ord"])]
        rs[rid]["baked"] = 0
        rev.append(rid)
    for rid in [x for x in sp["settled"] if not rs[x]["baked"]]:
        why = ghost._fill(D["why_apply"], {"run": rid, "hero": rs[rid]["hero"]})
        ops += [{"op": "section", "file": c["file"], "heading": c["heading"], "text": c["after"], "why": why}
                for c in sorted((c for c in T["fact_change"] if c["run"] == rid), key=lambda c: c["ord"])]
        rs[rid]["baked"] = 1
        app.append(rid)
    rej = records.apply(root, ops, {}, turn_file=False)["rejected"] if ops else []
    clock.set_now(root, date)
    heroes, dm = {h["id"]: h for h in T["dim_hero"]}, clock.day_minutes(clock.calendar(root))
    out_g, extract = [], []
    for rid in sp["mid"] + [x for x in sp["settled"] if rs[x]["fate"] not in D["gone_fates"]]:
        gid = _attach(root, rs[rid], heroes.get(rid, {}))
        if not gid:
            continue
        out_g.append(gid)
        if rid in sp["mid"]:
            rows = [b for b in T["fact_beat"] if b["run"] == rid]
            if rows:
                rej += [[gid + ":" + a, b] for a, b in ghost.load_beats(root, gid, {"beats": ai_beats(rows, gid, date, dm)})["errors"]]
            else:
                extract.append(gid)
        else:   # a living legend (settled run): no beats, never the extraction pass (its story already happened)
            asked = [x for x in (root.save.meta("ghost_asked") or "").split(",") if x]
            root.save.set_meta("ghost_asked", ",".join(dict.fromkeys(asked + [gid])))
    last = max((rs[x] for x in sp["settled"]), key=lambda r: (r["end"], r["ord"]), default=None)
    T["fact_run"].append({"id": OPEN, "ord": max([r["ord"] for r in T["fact_run"]] + [0]) + 1, "parent": last["id"] if last else "",
                          "hero": "", "start": date, "end": date, "fate": "open", "era": "", "summary": "", "story": "",
                          "compact": 0, "baked": 0, "via": ""})
    _save(root, T)
    return {**sp, "ghosts": out_g, "extract": extract, "applied": app, "reverted": rev, "rejected": rej}


# ---------------------------------------------------------------- branches meeting (butterfly)

def branch_import(root, path) -> dict:
    """Another branch of this world (a pack whose ledger shares an ancestor): its differences become ripple events
    (ripple.on_commit seeds: news travels, owners react) and its chapters join our tree as a side branch (via =
    the pack's name). Nothing is overwritten. -> {ancestor, theirs, events, ripple} or {error}."""
    from . import ripple
    from ..pack import worldpack
    try:
        doc = worldpack.read(Path(path))
    except (OSError, ValueError) as e:
        return {"error": str(e)}
    theirs = parse_doc(doc["files"].get(D["doc"], ""))
    if not theirs["fact_run"]:
        return {"error": D["err_pack"]}
    T = tables(root)
    diff = branch_diff(T, theirs)
    have, top = set(_runs(T)), max([r["ord"] for r in T["fact_run"]] + [0])
    new = [r for r in theirs["fact_run"] if r["id"] not in have and r["id"] != OPEN]
    for i, r in enumerate(sorted(new, key=lambda r: r["ord"]), 1):
        T["fact_run"].append({**r, "ord": top + i, "via": ghost._txt(str(doc.get("name", ""))) or "branch", "baked": 0})
    ids = {r["id"] for r in new}
    for name in BY_RUN:
        T[name] += [x for x in theirs[name] if x["run"] in ids]
    T["dim_hero"] += [h for h in theirs["dim_hero"] if h["id"] in ids]
    _save(root, T)
    turn = records._turn_no(state_map(root))
    rip = ripple.on_commit(root, diff["events"], turn) if diff["events"] else {"code_ops": [], "queued": [], "news": [],
                                                                               "rejected": []}
    return {**diff, "ripple": rip}


# ---------------------------------------------------------------- the ghost scheduler (idle wave)

def plan(cands: list[dict], budget: int) -> dict:
    """Pure: which ghosts get an AI call this wave. A candidate: {ghost, order (original chronology), diverged [ids],
    public, hidden (diverged counts), pending, present, dist (place-tree steps to its next beat), wait (days until
    it), waited (idle waves it sat in `queued`; optional, 0)}. priority = magnitude x closeness x recency // 10000 +
    waited x age_wave (aging: a far, quiet ghost cannot starve); ghosts with only untouched beats replay as code
    (ghost.tick, 0 calls); a ghost on stage is the Cast agent's (not budgeted). -> {cast, jobs, queued, replay}."""
    S = D["sched"]
    out = {"cast": [], "jobs": [], "queued": [], "replay": []}
    jobs = []
    for c in cands:
        if c["present"]:
            out["cast"].append(c["ghost"])
        if not c["diverged"]:
            if c["pending"]:
                out["replay"].append(c["ghost"])
            continue
        m = c["public"] * S["public"] + c["hidden"] * S["hidden"] + (S["present"] if c["present"] else 0)
        cl = max(S["close_min"], 100 - S["close_step"] * c["dist"])
        rc = max(S["recent_min"], 100 - S["recent_day"] * c["wait"])
        w = c.get("waited", 0)
        jobs.append({"ghost": c["ghost"], "beats": c["diverged"], "priority": m * cl * rc // 10000 + w * S["age_wave"],
                     "magnitude": m, "closeness": cl, "recency": rc, "waited": w, "order": c["order"],
                     "prompt": "ghost/rewrite"})
    jobs.sort(key=lambda j: (-j["priority"], j["order"], j["ghost"]))
    b = max(0, budget)
    out["jobs"], out["queued"] = jobs[:b], jobs[b:]
    return out


def conflicts(bs: list[dict], order: dict) -> list[dict]:
    """Pure: ghost-vs-ghost — a pending beat whose effects / people touch what another ghost's pending beat needs.
    The original chronology decides: the earlier run's ghost acts first (start_at loads beats in run order, so
    ghost.tick fires it first on a tie), the other's beat is the one that will diverge and be rewritten.
    -> [{beat, ghost, first, first_ghost}] (data only: ghost.tick stays the one that diverges / fires)."""
    pend = [b for b in bs if b["state"] == "pending"]
    out = {}
    for x in pend:
        touch = (ghost._js(x["effects"]) + " " + " ".join(x["who"])).lower()
        for y in pend:
            if x["ghost"] == y["ghost"] or not any(len(s) >= 3 and s.lower() in touch for n in y["needs"]
                                                   for s in ghost.subjects(n)):
                continue
            first, later = sorted((x, y), key=lambda b: (order.get(b["ghost"], D["sched"]["order_free"]), b["ghost"], b["at"]))
            out[(later["id"], first["id"])] = {"beat": later["id"], "ghost": later["ghost"], "first": first["id"],
                                              "first_ghost": first["ghost"]}
    return [out[k] for k in sorted(out)]


def _order(root) -> dict:
    """ghost id -> original chronology: its lineage run's ord, else after every run (by arrival)."""
    T, gs = tables(root), ghost.ghosts(root)
    by = {ghost_id(r["id"]): r["ord"] for r in T["fact_run"]}
    return {g["id"]: by.get(g["id"], D["sched"]["order_free"] + i) for i, g in enumerate(gs)}


def candidates(root) -> list[dict]:
    """The live inputs of plan(): one per ghost hero."""
    from . import ripple
    if not is_save(root):
        return []
    now, dm = clock.now(root), clock.day_minutes(clock.calendar(root))
    here, order = (ghost.here_chain(root) or [""])[0], _order(root)
    present = {g for g, _ in ghost.present(root)}
    out = []
    for g in ghost.ghosts(root):
        bs = ghost.beats(root, g["id"])
        div = [b for b in bs if b["state"] == "diverged"]
        nxt = next((b for b in bs if b["state"] in ("pending", "diverged")), None)
        dist = ripple.distance(root.save, here, nxt["place"]) if nxt and here else D["sched"]["unknown_steps"]
        out.append({"ghost": g["id"], "order": order[g["id"]], "diverged": [b["id"] for b in div],
                    "public": sum(1 for b in div if b["public"]), "hidden": sum(1 for b in div if not b["public"]),
                    "pending": sum(1 for b in bs if b["state"] == "pending"), "present": g["id"] in present,
                    "dist": dist, "wait": max(0, nxt["at"] - now) // dm if nxt else 0})
    return out


def schedule(root, budget: int) -> dict:
    """The idle wave's ghost plan: plan(candidates) + conflicts. Run `jobs` (ghost.rewrite_prompt -> JSON ->
    ghost.apply_rewrites) concurrently within the budget; `queued` wait for the next wave; `replay` costs nothing
    (ghost.tick after each turn); `cast` ghosts speak through the Cast agent this turn. Aging: game.db meta
    `lineage_waits` ({ghost: waves queued}) grows for every queued ghost, a ghost asked (or no longer diverged) drops
    out of it."""
    cs = candidates(root)
    waits = json.loads(root.save.meta(D["waits_meta"]) or "{}") if is_save(root) else {}
    for c in cs:
        c["waited"] = waits.get(c["ghost"], 0)
    out = plan(cs, budget)
    if is_save(root):
        root.save.set_meta(D["waits_meta"], json.dumps({j["ghost"]: j["waited"] + 1 for j in out["queued"]},
                                                       sort_keys=True, separators=(",", ":")))
    out["conflicts"] = conflicts(ghost.beats(root), _order(root)) if is_save(root) else []
    return out


def whatifs(T: dict) -> list[dict]:
    """Pure: every fact_whatif row (with its run's hero + end) in /lineage view order (runs by start, then ghost) —
    the numbers of `/lineage letter <n>`."""
    rs = _runs(T)
    key = lambda w: (rs.get(w["run"], {}).get("start", 0), rs.get(w["run"], {}).get("ord", 0), w["ghost"])   # noqa: E731
    return [{**w, "in_run": w["run"], "in_hero": rs.get(w["run"], {}).get("hero", ""), "end": rs.get(w["run"], {}).get("end", 0)}
            for w in sorted(T["fact_whatif"], key=key) if w["run"] in rs]


def whatif_vars(w: dict) -> dict:
    """Pure: a fact_whatif row -> the vars of prompts/lineage/whatif.md (the friend's hand-back letter)."""
    ch = json.loads(w.get("changes") or "[]")
    return {"hero": w["hero"], "was": w["was"] or "-", "now": w["now"] or "-", "fate": w["fate"] or "-",
            "changes": "\n".join(f"- {c['was']} -> {c['now']}" + (f" ({c['cause']})" if c["cause"] else "") for c in ch) or "-"}


def whatif_prompt(w: dict) -> str:
    """Needs make_promptpack.py to have sealed prompts/lineage/whatif.md (integration)."""
    from ..ai import prompts
    return ghost._fill(prompts.get("lineage/whatif"), whatif_vars(w))


# ---------------------------------------------------------------- /lineage

def view(root) -> str:
    tl = timeline(root)
    if not tl:
        return D["view_none"]
    lines = [D["view_head"]]
    for r in tl:
        lines.append(ghost._fill(D["view_run"], {
            "mark": D["line_mark"] if r["line"] else D["branch_mark"], "hero": r["hero"], "alias": r["alias"] or "-",
            "start": r["start_text"] or r["start"], "end": r["end_text"] or r["end"], "fate": r["fate"],
            "compact": D["view_compact"] if r["compact"] else ""}))
        if r["summary"]:
            lines.append("    " + r["summary"])
        lines += [ghost._fill(D["view_whatif"], w) for w in r["whatif"]]
    return "\n".join(lines)


# ---------------------------------------------------------------- self-check (parity vectors)

VEC = Path(__file__).parent.parent / "data" / "lineage_vectors.json"


def _scenario(v: dict) -> dict:
    """Run 1 (Ash) and run 2 (Bryn) exported from one world, a third player imports the pack at a date in the middle of
    Bryn's run: Ash's deltas apply, Bryn walks again as a ghost from that date, a branch meets, the wave is planned."""
    from ..core import store
    from . import world
    sc, got = v["scenario"], {}
    with store.tempdir() as d:
        save = store.Save.open(Path(d) / "vale")
        root = save.root
        assert world.store_world(save, v["world"]) == []
        save.set_meta("world_era", "medieval")
        for name, text in sc["files"].items():
            (root / name).write_text(text, encoding="utf-8")
        save.put(D["doc"], render_doc(sc["ledger"]))
        got["timeline"] = timeline(root)
        got["split"] = split(tables(root), sc["date"])
        got["start"] = start_at(root, sc["date"])
        got["start_again"] = start_at(root, sc["date"])
        got["npcs"] = (root / "NPCS.md").read_text(encoding="utf-8")
        (root / ".genesis" / "NPCS.md").write_text(got["npcs"], encoding="utf-8")   # the snapshot before turn 1
        got["ghosts"] = ghost.ghosts(root)
        got["beats"] = ghost.beats(root)
        clock.set_now(root, sc["date"] + sc["step"])
        got["tick"] = ghost.tick(root)
        got["schedule"] = schedule(root, 1)
        records.apply(root, sc["hero_changes"], {"player_input": "I settle it."})
        got["tick2"] = ghost.tick(root)
        got["schedule2"] = schedule(root, 1)
        pack = Path(d) / "branch.lbworld"
        pack.write_bytes(bytes.fromhex(v["pack_hex"]))
        got["branch"] = branch_import(root, pack)
        legacy._write(root, {"id": "run-3", "state": "alive", "born": str(sc["date"])})
        got["chapter"] = append_chapter(root, alias="Wren's player", summary="Wren kept the bridge.")
        got["record_beats"] = record_beats(root, ghost_id("run-2"))
        got["record_again"] = record_beats(root, ghost_id("run-2"))
        got["view"] = view(root)
        got["doc"] = save.get(D["doc"]).decode("utf-8")
        T = tables(root)
        with save.tx():
            for name, *_ in TABLES:
                save.con.execute(f"DROP TABLE {name}")
        got["reimport"] = tables(root) == T
    return json.loads(json.dumps(got))


def _make_pack(v: dict) -> None:
    from ..pack import securepack, worldpack
    doc = {"files": {**v["scenario"]["files"], D["doc"]: render_doc(v["branch_ledger"])}, "format": worldpack.FORMAT,
           "name": "Other vale", "version": worldpack.VERSION}
    v["pack_hex"] = securepack.seal(json.dumps(doc, ensure_ascii=False).encode("utf-8"), worldpack.pack_key()).hex()


def check(regen: bool = False) -> None:
    v = json.loads(VEC.read_text(encoding="utf-8"))
    if regen or not v.get("pack_hex"):
        _make_pack(v)
    L = v["scenario"]["ledger"]
    pure = (("cell", lambda c: [_cell(c[0]), _uncell(_cell(c[0]), isinstance(c[0], int))]),
            ("section_diff", lambda c: section_diff(c[0], c[1])),
            ("split", lambda c: split(L, c[0])), ("head", lambda c: [head(c[0]), [r["id"] for r in line(c[0])]]),
            ("compact", lambda c: [compact_rows(c[0], c[1]), c[0]]), ("branch_diff", lambda c: branch_diff(c[0], c[1])),
            ("ai_beats", lambda c: ai_beats(c[0], c[1], c[2], c[3])), ("plan", lambda c: plan(c[0], c[1])),
            ("conflicts", lambda c: conflicts(c[0], c[1])), ("start_choices", lambda c: start_choices(c[0], c[1])), ("doc", lambda c: [render_doc(c[0]), parse_doc(render_doc(c[0])) == c[0]]))
    for k, fn in pure:
        for c in v[k]:
            got = json.loads(json.dumps(fn(json.loads(json.dumps(c[:-1])))))
            if regen:
                c[-1] = got
            assert got == c[-1], (k, c, got)
    aged = plan(v["plan"][-1][0], v["plan"][-1][1])   # aging: legend-d (5 waves queued) now outranks b and a
    assert [j["ghost"] for j in aged["jobs"]] == ["npc:legend-d", "npc:legend-b"], aged
    got = _scenario(v)
    if regen:
        v["want"] = got
        VEC.write_text(json.dumps(v, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print("lineage vectors regenerated")
        return
    for k, w in v["want"].items():
        assert got[k] == w, (k, got[k], w)
    st = got["start"]
    assert st["settled"] == ["run-1"] and st["mid"] == ["run-2"] and st["future"] == ["run-4"], st
    assert st["applied"] == ["run-1"] and st["reverted"] == ["run-4"] and got["start_again"].get("error")
    assert "Ash" in got["npcs"] and "Fourth" not in got["npcs"], got["npcs"]   # settled applied, the future rewound
    assert {g["id"] for g in got["ghosts"]} >= {ghost_id("run-2")} and got["beats"]
    assert got["branch"]["ancestor"] == "run-1" and got["branch"]["events"] and got["chapter"]["run"] == "run-3"
    assert got["reimport"] and got["record_beats"] == 0 and got["record_again"] == 0
    print("lineage check ok")


if __name__ == "__main__":
    from rpgtui.world import lineage as _m   # one module instance (store.VPath identity)
    _m.check("--regen" in sys.argv)
