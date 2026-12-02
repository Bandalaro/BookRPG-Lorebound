"""Legacy + Ironman (docs/features/legacy-ironman.md, Phase 3 wave 3).

Code: the Ironman flag (chosen at New Game, any difficulty), the death check, sealing a finished run (read-only),
the Hall of Fame (legend records outside any single save), the Ironman ledger (refuses rewinds, copies, a stripped
flag) and the New Game+ seed (the legend's world pack + LEGENDS.md, the Phase 4 ghost-hero hook). AI: the epitaph,
the legend, the cause in words, how the world remembers them (prompts/legacy/epitaph.md).

In the save: LEGACY.md (code-owned field table). Outside: <games>/.legacy/{hall.json, ironman.json, packs/}.
Tuning + text: data/legacy.json. Twin: rust/src/pack/legacy.rs (parity: data/legacy_vectors.json).
Self-check: `python -m rpgtui.pack.legacy` (--regen rewrites the expected values).
"""
from __future__ import annotations

import json
import re
import sys
import uuid
from pathlib import Path

from ..core import clock
from ..social import situation
from . import worldpack, securepack
from ..core.engine_native import state_map
from ..core.store import is_save, write_atomic

D = json.loads((Path(__file__).parent.parent / "data" / "legacy.json").read_text(encoding="utf-8"))
DOC, LEGENDS = D["doc"], D["legends_doc"]


# ---------------------------------------------------------------- small helpers

def _txt(v, n: int | None = None) -> str:
    """One clean line from an AI/save string: whitespace collapsed, '|' -> '/', at most n characters."""
    s = " ".join(v.split()).replace("|", "/") if isinstance(v, str) else ""
    return s[:n or D["text_max"]].strip()


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def _int(s) -> int | None:
    s = str(s or "").strip()
    return int(s) if s.lstrip("-").isdigit() else None


def _fill(s: str, v: dict) -> str:
    for k, x in v.items():
        s = s.replace("{" + k + "}", str(x))
    return s


def _read(root, name: str) -> str:
    p = root / name
    return p.read_text(encoding="utf-8", errors="replace") if p.is_file() else ""


def _js(v) -> str:
    return json.dumps(v, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"


def _table(text: str) -> dict:
    """`| k | v |` rows -> {k: v}, first wins (LEGACY.md; code writes it, so no other layout)."""
    out = {}
    for line in text.split("\n"):
        c = [x.strip() for x in line.strip().strip("|").split("|")]
        if line.startswith("|") and len(c) == 2 and c[0] not in ("field", "") and not c[0].startswith("-"):
            out.setdefault(c[0], c[1])
    return out


def _slug_of(root) -> str:
    return root.save.dir.name if is_save(root) else Path(root).name


def _turn(root) -> int:
    return int("".join(ch for ch in state_map(root).get("last_turn", "") if ch.isdigit()) or 0)


def hero_name(root) -> str:
    first = (_read(root, "CHARACTER.md").split("\n") or [""])[0]
    if "—" in first and first.split("—", 1)[1].strip():
        return _txt(first.split("—", 1)[1])
    return _txt(state_map(root).get("character_id", "")) or "the hero"


def _world(root) -> str:
    for line in _read(root, "CAMPAIGN.md").split("\n"):
        if line.startswith("# "):
            return _txt(re.sub(r"^(?:CAMPAIGN)?[ \t—–:-]*", "", line[2:].strip()))
    return ""


# ---------------------------------------------------------------- LEGACY.md (this run)

def info(root) -> dict:
    """This run's LEGACY.md fields ({} for a save from before legacy existed: not Ironman, alive)."""
    return _table(_read(root, DOC))


def _write(root, v: dict) -> None:
    (root / DOC).write_text(D["doc_head"] + "".join(f"| {k} | {_txt(str(v.get(k, '')))} |\n" for k in D["fields"]),
                            encoding="utf-8")


def is_ironman(root) -> bool:
    return info(root).get("ironman") == "on"


def writable(root) -> str:
    """'' while the run is alive; else why the save is read-only (integration: Records + every write path)."""
    st = info(root).get("state", "alive") or "alive"
    return "" if st == "alive" else _fill(D["sealed_note"], {"state": st})


def start(root, games_dir, ironman: bool, lid: str | None = None) -> dict:
    """New Game (after setup): write LEGACY.md (keeping from_legend of an NG+ seed) and register an Ironman run in
    the ledger. -> the LEGACY fields."""
    v = {k: "" for k in D["fields"]}
    v.update(id=lid or uuid.uuid4().hex[:16], ironman="on" if ironman else "off", state="alive",
             born=str(clock.now(root)), from_legend=info(root).get("from_legend", ""))
    _write(root, v)
    if ironman:
        _run(games_dir, v["id"], slug=_slug_of(root), turn=_turn(root), sealed=False)
    return info(root)


# ---------------------------------------------------------------- the ledger + the hall (outside any save)

def _path(games_dir, name: str) -> Path:
    return Path(games_dir) / D["dir"] / name


def _load(games_dir, name: str, key: str) -> dict:
    try:
        v = json.loads(_path(games_dir, name).read_text(encoding="utf-8"))
        return v if isinstance(v, dict) and isinstance(v.get(key), (dict, list)) else {}
    except (OSError, ValueError):
        return {}


def ledger(games_dir) -> dict:
    """{run id: {slug, turn, sealed}} of every Ironman run under this games folder."""
    return _load(games_dir, D["ledger_file"], "runs").get("runs", {})


def _run(games_dir, rid: str, **kv) -> None:
    runs = ledger(games_dir)
    runs[rid] = {**runs.get(rid, {}), **kv}
    write_atomic(_path(games_dir, D["ledger_file"]), _js({"format": "lorebound-ironman", "runs": runs, "version": 1}))


def hall(games_dir) -> list[dict]:
    """The Hall of Fame: every legend record, oldest first."""
    return _load(games_dir, D["hall_file"], "legends").get("legends", [])


def load_check(root, games_dir) -> str:
    """Before the app opens a save for play: '' = fine, else why an Ironman save is refused (rewound to an older
    state, a copy of another folder's run, sealed in the ledger but alive here, or its flag stripped).
    ponytail: client-side ledger; deleting <games>/.legacy defeats it (unknown runs are adopted, not refused)."""
    v, slug = info(root), _slug_of(root)
    runs = ledger(games_dir)
    if v.get("ironman") != "on":
        rid = v.get("id", "")
        stripped = (rid and rid in runs) or any(r.get("slug") == slug and not rid for r in runs.values())
        return D["refuse_stripped"] if stripped else ""
    rid, r, turn = v.get("id", ""), runs.get(v.get("id", "")), _turn(root)
    if r is None:
        _run(games_dir, rid, slug=slug, turn=turn, sealed=v.get("state", "alive") != "alive")
        return ""
    if r.get("slug") != slug:
        if (Path(games_dir) / r.get("slug", "")).is_dir() and r.get("slug"):
            return _fill(D["refuse_copy"], {"slug": r.get("slug")})
        _run(games_dir, rid, slug=slug)               # the folder was renamed / moved: follow it
    if turn < r.get("turn", 0):
        return _fill(D["refuse_rewound"], {"have": f"{turn:04d}", "want": f"{r['turn']:04d}"})
    if r.get("sealed") and v.get("state", "alive") == "alive":
        return D["refuse_sealed"]
    return ""


# ---------------------------------------------------------------- death, the end of a run

def dead(root) -> str:
    """'' while the hero lives; else what killed them, in code terms: life_state's FIRST word is a dead word
    ('nearly dead' is alive), or the first health track is at 0 of a max above 0."""
    st = state_map(root)
    life = " ".join(st.get("life_state", "").split())
    m = re.match(r"[a-z]+", life.lower())
    if m and m.group(0) in D["dead_words"]:
        return _fill(D["cause_life"], {"life": _txt(life)})
    w = situation.wounds(st)
    if w and w["max"] > 0 and w["cur"] <= 0:
        return _fill(D["cause_health"], {"key": w["key"]})
    return ""


def _end(root, games_dir, fate: str, cause: str) -> dict:
    v = info(root)
    v.update(state=fate, cause=cause, turn_end=str(_turn(root)))
    _write(root, v)
    if v.get("ironman") == "on":
        r = ledger(games_dir).get(v.get("id", ""), {})
        _run(games_dir, v.get("id", ""), slug=_slug_of(root), turn=max(r.get("turn", 0), _turn(root)), sealed=True)
    return {"ended": fate, "cause": cause}


def on_turn(root, games_dir) -> dict:
    """After every committed turn: bump the Ironman ledger; an Ironman hero who died is sealed at once.
    -> {ended: 'dead' | '', cause}: cause without ended = a non-Ironman hero died (offer retire / the story)."""
    v = info(root)
    if v.get("state", "alive") not in ("alive", ""):
        return {"ended": "", "cause": ""}
    cause = dead(root)
    if v.get("ironman") == "on":
        if cause:
            return _end(root, games_dir, "dead", cause)
        r = ledger(games_dir).get(v.get("id", ""), {})
        _run(games_dir, v.get("id", ""), slug=_slug_of(root), turn=max(r.get("turn", 0), _turn(root)), sealed=False)
    return {"ended": "", "cause": cause}


def retire(root, games_dir) -> dict:
    """The player ends the run by choice (any save): the hero retires, or a dead non-Ironman hero is laid to
    rest. Seals the run. -> {ended, cause} or {error}."""
    v = info(root)
    if v.get("state", "alive") not in ("alive", ""):
        return {"error": D["err_over"]}
    if not v:
        _write(root, {"id": uuid.uuid4().hex[:16], "ironman": "off", "state": "alive"})
    cause = dead(root)
    return _end(root, games_dir, "dead" if cause else "retired", cause)


# ---------------------------------------------------------------- the legend

def deeds_from(p: dict) -> list[str]:
    """Pure: the deed lines from what the save's tables hold. p = {class: {archetype, name} | None, titles [..],
    quests [done titles], standing [[name, value, tier]], party [names]}."""
    out = []
    if p.get("class"):
        out.append(_fill(D["deed_class"], {"archetype": p["class"]["archetype"], "rank": p["class"]["name"]}))
    out += [_fill(D["deed_title"], {"title": t}) for t in p.get("titles", [])]
    out += [_fill(D["deed_quest"], {"title": t}) for t in p.get("quests", [])]
    out += [_fill(D["deed_standing"], {"tier": t, "name": n}) for n, _v, t in p.get("standing", [])]
    if p.get("party"):
        out.append(_fill(D["deed_party"], {"names": ", ".join(p["party"])}))
    return [_txt(x) for x in out][:D["deeds_max"]]


def deeds(root) -> list[str]:
    """Gather the deeds from the save's tables: class rank + titles (loot), done quests, the strongest standings
    (trade), companions (party)."""
    from ..items import loot
    from ..social import party, trade
    from ..world import quests
    p = {"class": loot.class_of(root), "titles": [r["title"] for r in loot.titles_of(root)], "quests": [],
         "standing": [], "party": []}
    if is_save(root):
        p["quests"] = [q["title"] for q in quests.log(root) if q["state"] == "done"]
        p["party"] = [m["name"] for m in party.members(root)]
        with root.save.tx():
            trade.ensure_schema(root.save.con)
            rows = root.save.con.execute("SELECT name, value FROM standing WHERE value != 0 "
                                         "ORDER BY ABS(value) DESC, name LIMIT ?", (D["standing_top"],)).fetchall()
        p["standing"] = [[n, v, trade.tier(v)] for n, v in rows]
    return deeds_from(p)


def facts(root) -> dict:
    """The legend's code half (what the epitaph prompt is given): who, where, how long, how it ended, the deeds."""
    v, cal, now = info(root), clock.calendar(root), clock.now(root)
    born = _int(v.get("born"))
    genre = state_map(root, "CAMPAIGN.md").get("genre", "") if (root / "CAMPAIGN.md").is_file() else ""
    return {"hero": hero_name(root), "world": _world(root), "genre": _txt(genre.split(";")[0]),
            "era": (root.save.meta("world_era") or "") if is_save(root) else "", "slug": _slug_of(root),
            "ironman": v.get("ironman") == "on", "fate": v.get("state", "alive") or "alive", "turns": _turn(root),
            "days": None if born is None else max(0, now - born) // clock.day_minutes(cal),
            "ended": clock.render(now, cal), "cause_code": v.get("cause", ""), "deeds": deeds(root)}


def epitaph_prompt(rec: dict) -> str:
    """The legend writer's instructions (prompts/legacy/epitaph.md) with the facts. Needs make_promptpack.py to
    have sealed the prompt (integration)."""
    from ..ai import prompts
    return _fill(prompts.get("legacy/epitaph"), {
        "hero": rec["hero"], "world": rec["world"] or "-", "era": rec["era"] or "-", "genre": rec["genre"] or "-",
        "fate": rec["fate"], "cause": rec["cause_code"] or "-", "days": "?" if rec["days"] is None else rec["days"],
        "turns": rec["turns"], "ironman": "yes" if rec["ironman"] else "no", "deeds": "; ".join(rec["deeds"]) or "-",
        "notable_max": D["notable_max"]})


def legend(rec: dict, ai, taken: list[str]) -> dict:
    """Pure: the facts + the AI's JSON {cause, epitaph, legend, notable [..], remembered, unfinished} -> the hall
    record. Missing / bad AI fields fall back (cause = code's, a plain epitaph), so a failed call loses nothing."""
    ai = ai if isinstance(ai, dict) else {}
    base, n = _slug(rec["hero"]) or "hero", 2
    lid = base
    while lid in taken:
        lid, n = f"{base}-{n}", n + 1
    notable = ai.get("notable") if isinstance(ai.get("notable"), list) else []
    return {**rec, "id": lid, "cause": _txt(ai.get("cause")) or rec["cause_code"],
            "epitaph": _txt(ai.get("epitaph"), D["epitaph_max"]) or _fill(D["epitaph_default"], {"hero": rec["hero"]}),
            "legend": _txt(ai.get("legend"), D["legend_max"]), "remembered": _txt(ai.get("remembered"), D["epitaph_max"]),
            "unfinished": _txt(ai.get("unfinished")), "notable": [x for x in map(_txt, notable) if x][:D["notable_max"]],
            "pack": ""}


def enshrine(root, games_dir, ai, alias: str = "") -> dict:
    """A finished run (dead / retired) -> its legend in the Hall of Fame, with the world it lived in packed for New
    Game+ (none when the save has no world snapshot); the run's lineage chapter is written first (alias = the
    player alias setting, world-lineage.md). -> {legend} or {error}."""
    v = info(root)
    if v.get("state", "alive") in ("alive", ""):
        return {"error": D["err_alive"]}
    if v.get("legend"):
        return {"error": D["err_done"]}
    legends = hall(games_dir)
    rec = legend(facts(root), ai, [x.get("id") for x in legends])
    try:
        from ..world import lineage   # late: lineage imports legacy
        lineage.append_chapter(root, alias=alias, rec=rec)   # world-lineage.md: the run's chapter rides in the pack
    except Exception:   # noqa: BLE001 - a bare / old save: the legend is still enshrined
        pass
    try:
        raw = worldpack.build(root, rec)   # + GHOST_STORY.md (ghost-hero.md) + LINEAGE.md
        rel = f"{D['packs_dir']}/{rec['id']}.lbworld"
        _path(games_dir, rel).parent.mkdir(parents=True, exist_ok=True)
        _path(games_dir, rel).write_bytes(securepack.seal(raw, worldpack.pack_key()))
        rec["pack"] = rel
    except (OSError, ValueError):
        pass
    write_atomic(_path(games_dir, D["hall_file"]),
                 _js({"format": "lorebound-hall", "legends": legends + [rec], "version": 1}))
    v["legend"] = rec["id"]
    _write(root, v)
    return {"legend": rec}


# ---------------------------------------------------------------- New Game+ + CODE FACTS

def legend_section(rec: dict) -> str:
    """The legend as an NPC section of LEGENDS.md (npc:legend-<id>: the ghost-hero hook of Phase 4)."""
    return _fill(D["legend_section"], {
        "id": rec["id"], "hero": rec["hero"], "fate": rec["fate"], "days": "?" if rec["days"] is None else rec["days"],
        "ended": rec["ended"], "cause": rec["cause"] or "-", "epitaph": rec["epitaph"],
        "deeds": "; ".join(rec["deeds"]) or "-", "notable": "; ".join(rec["notable"]) or "-",
        "remembered": rec["remembered"] or "-", "unfinished": rec["unfinished"] or "-", "legend": rec["legend"]})


def ng_plus(games_dir, lid: str) -> dict:
    """New Game+: unwrap the legend's world into a NEW campaign folder, add the legend to its LEGENDS.md and mark
    the run (LEGACY.md from_legend). The New Game flow then makes the new hero and calls start(). -> {game} or
    {error}."""
    rec = next((x for x in hall(games_dir) if x.get("id") == lid), None)
    if rec is None:
        return {"error": _fill(D["err_none"], {"id": lid})}
    if not rec.get("pack"):
        return {"error": _fill(D["err_nopack"], {"id": lid})}
    try:
        game = worldpack.unpack(_path(games_dir, rec["pack"]), games_dir)
    except (OSError, ValueError) as e:
        return {"error": str(e)}
    old = _read(game, LEGENDS)
    (game / LEGENDS).write_text((old.rstrip("\n") + "\n" if old else D["legends_head"]) + legend_section(rec),
                                encoding="utf-8")
    _write(game, {"from_legend": lid, "state": "alive", "ironman": "off"})
    return {"game": str(game)}


def facts_lines(root) -> str:
    """CODE FACTS (clock.register at integration): the Ironman warning + the legends walking this world."""
    lines = []
    if is_ironman(root) and not writable(root):
        w = situation.wounds(state_map(root))
        lines.append(_fill(D["fact_ironman"], {"key": w["key"] if w else "health"}))
    names = [_txt(line.strip().strip("|").split("|")[1]) for line in _read(root, LEGENDS).split("\n")
             if line.startswith("| name |")]
    if names:
        lines.append(_fill(D["fact_legends"], {"names": ", ".join(names)}))
    return "\n".join(lines)


def guard(changes: list) -> list[list]:
    """AI change requests Records must refuse: direct writes of LEGACY.md / LEGENDS.md (code keeps them)."""
    own = {DOC.lower(), LEGENDS.lower()}
    return [[json.dumps(c, ensure_ascii=False, sort_keys=True), f"{c['file']} is kept by code (legacy)"]
            for c in changes or [] if isinstance(c, dict)
            and str(c.get("file") or "").replace("\\", "/").strip().lstrip("/").lower() in own]


# ---------------------------------------------------------------- self-check (parity vectors)

VEC = Path(__file__).parent.parent / "data" / "legacy_vectors.json"


def _edit(root, subs: dict) -> None:
    t = (root / "STATE.md").read_text(encoding="utf-8")
    for k, val in subs.items():
        t = t.replace(k, val)
    (root / "STATE.md").write_text(t, encoding="utf-8")


def _scenario(v: dict) -> dict:
    """Run the vectors' scenario: an Ironman run that dies, a copy + a rewind refused, the hall, NG+."""
    from ..world import quests
    from ..core import store
    from ..social import trade
    sc, got = v["scenario"], {}
    with store.tempdir() as d:
        games = Path(d)
        save = store.Save.open(games / "vale")
        root = save.root
        for name, text in sc["files"].items():
            (root / name).write_text(text, encoding="utf-8")
        got["start"] = start(root, games, True, "run1")
        got["writable"] = writable(root)
        got["facts_lines"] = facts_lines(root)
        got["enshrine_alive"] = enshrine(root, games, {})
        for qid, to in sc["quests"]["moves"]:
            if to == "offer":
                quests.offer(root, sc["quests"]["proposals"][qid])
            else:
                quests.move(root, qid, to)
        with save.tx():
            trade.ensure_schema(save.con)
            save.con.executemany("INSERT INTO standing(key, name, value, day, moved) VALUES (?,?,?,0,0)",
                                 [(n.lower(), n, x) for n, x in sc["standing"]])
        _edit(root, sc["turn2"])
        got["turn_alive"] = on_turn(root, games)
        got["load_ok"] = load_check(root, games)
        worldpack.snapshot(root)
        # a copy in another folder + an older backup of the same run are refused
        copy = store.Save.open(games / "vale-copy").root
        for name in sc["files"]:
            (copy / name).write_bytes((root / name).read_bytes())
        (copy / DOC).write_bytes((root / DOC).read_bytes())
        got["load_copy"] = load_check(copy, games)
        old = store.Save.open(games / "vale-old").root
        (old / "STATE.md").write_text(sc["files"]["STATE.md"], encoding="utf-8")
        (old / DOC).write_bytes((root / DOC).read_bytes())
        _run(games, "run1", slug="vale-old-gone")      # pretend vale-old is the run, moved; its turn is behind
        got["load_rewound"] = load_check(old, games)
        _run(games, "run1", slug="vale")
        clock.set_now(root, clock.now(root) + sc["skip"])
        _edit(root, sc["die"])
        got["dead"] = dead(root)
        got["turn_dead"] = on_turn(root, games)
        got["writable2"] = writable(root)
        got["retire_again"] = retire(root, games)
        got["ledger"] = ledger(games)
        got["enshrined"] = enshrine(root, games, sc["ai"])
        got["enshrine_twice"] = enshrine(root, games, sc["ai"])
        got["hall"] = hall(games)
        got["doc"] = (root / DOC).read_text(encoding="utf-8")
        got["hall_bytes"] = _path(games, D["hall_file"]).read_text(encoding="utf-8")
        got["ledger_bytes"] = _path(games, D["ledger_file"]).read_text(encoding="utf-8")
        # a non-Ironman run retires by choice; stripping an Ironman flag is caught
        calm = store.Save.open(games / "calm").root
        for name, text in sc["files"].items():
            (calm / name).write_text(text, encoding="utf-8")
        got["calm_start"] = start(calm, games, False, "run2")["ironman"]
        got["calm_load"] = load_check(calm, games)
        got["calm_retire"] = retire(calm, games)
        (root / DOC).write_text((root / DOC).read_text(encoding="utf-8").replace("| ironman | on |", "| ironman | off |"),
                                encoding="utf-8")
        got["load_stripped"] = load_check(root, games)
        # New Game+ in the legend's world
        ng = ng_plus(games, got["enshrined"]["legend"]["id"])
        g = Path(ng["game"])
        got["ng_game"] = g.name
        got["ng_legends"] = (g / LEGENDS).read_text(encoding="utf-8")
        got["ng_info"] = info(g)
        got["ng_facts"] = facts_lines(g)
        got["ng_missing"] = ng_plus(games, "nobody")
    return json.loads(json.dumps(got))


def check(regen: bool = False) -> None:
    v = json.loads(VEC.read_text(encoding="utf-8"))
    pure = (("deeds", lambda c: deeds_from(c[0])), ("legend", lambda c: legend(*c[:3])), ("table", lambda c: _table(c[0])))
    for k, fn in pure:
        for c in v[k]:
            if regen:
                c[-1] = fn(c)
            assert fn(c) == c[-1], (k, c, fn(c))
    got = _scenario(v)
    if regen:
        v["want"] = got
        VEC.write_text(json.dumps(v, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print("legacy vectors regenerated")
        return
    for k, w in v["want"].items():
        assert got[k] == w, (k, got[k], w)
    # invariants: alive can't be enshrined, death seals, the ledger refuses copies + rewinds, NG+ carries the legend
    assert got["enshrine_alive"].get("error") and got["turn_alive"]["ended"] == ""
    assert got["turn_dead"]["ended"] == "dead" and got["writable2"] and got["retire_again"].get("error")
    assert got["load_ok"] == "" and got["load_copy"] and got["load_rewound"] and got["load_stripped"]
    assert got["ledger"]["run1"]["sealed"] and got["enshrine_twice"].get("error")
    assert got["enshrined"]["legend"]["pack"] and "npc:legend-" in got["ng_legends"]
    assert got["ng_info"]["from_legend"] == got["enshrined"]["legend"]["id"] and got["ng_missing"].get("error")
    assert got["calm_load"] == "" and got["calm_retire"]["ended"] == "retired"
    print("legacy check ok")


if __name__ == "__main__":
    check("--regen" in sys.argv)
