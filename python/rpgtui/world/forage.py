"""Search / forage / scavenge finds (docs/features/forage-finds.md, power-system.md §7).

Natural language ("search the ruins", "forage for herbs") -> the AI's {op: forage, focus?, approach, role?, place?,
set_name?}, or the /forage [focus] [approach] command (code only). `/search` stays the memory command.
Code: one seeded 2d6 find roll (dice ledger) + capability from the focus's two roles (ingenuity may swap a role the
approach names: trials.swap_ok) vs target x the difficulty dial; the degree gives [rarity step, count]; the rarity is
capped by the place's danger (its roads; a dungeon room counts as dangerous) + the dungeon floor depth + the dial.
Each place has `tries` a day; the last try picks it clean for `restock_days` (no farming). A success with doubles is
a PIECE of a set (2-3 pieces); the last piece completes it -> a rewards deed (a bigger reward: the hook).
The AI invents WHAT is found inside the rolled rarity + count + category (items via the loot op, clues via codex /
knowledge rows). FORAGE.md is code-owned (Records row ops); the latest row per place / set wins.

  forage(root, p, seed, cursor, now, level)  {place, roll, drawn, cursor, find, piece, deed, ops, note, minutes} | {error}
  run(root, c, cursor)                       engine dispatch (one forage per turn)
  facts_lines(root, now)                     the CODE FACTS lines (here's tries / cap / best odds, picked-clean, sets)
Tuning + text: data/forage.json. Twin: rust/src/world/forage.rs (data/forage_vectors.json).
Self-check: `python -m rpgtui.world.forage` (--regen rewrites `want`).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from ..power import ascend, power, rewards, trials
from ..core import clock, pipeline, records
from . import difficulty, explore
from ..items import loot
from ..core.store import P, is_save

D = json.loads((Path(__file__).parent.parent / "data" / "forage.json").read_text(encoding="utf-8"))
T, RAR = D["text"], loot.RAR
VEC = Path(__file__).parent.parent / "data" / "forage_vectors.json"
_DONE: list[str] = []   # "<campaign>|<last_turn>" keys: one forage op per turn (ponytail: process memory)


def _fill(s: str, v: dict) -> str:
    for k, x in v.items():
        s = s.replace("{" + k + "}", str(x))
    return s


def _n(v) -> int:
    return int(v) if re.fullmatch(r"\s*-?\d+\s*", str(v if v is not None else "")) else 0


def _toks(s: str) -> str:
    return f" {re.sub(r'[^a-z0-9]+', ' ', str(s or '').lower()).strip()} "


# ---------------------------------------------------------------- pure rules (the parity vectors)

def focus_of(focus, approach) -> str:
    """A focus key from the AI's focus word, else a word in focus + approach, else the default."""
    f = str(focus or "").strip().lower()
    if f in D["focus"]:
        return f
    t = _toks(f"{f} {approach or ''}")
    return next((k for k in D["focus_order"] if any(f" {w} " in t for w in D["focus"][k]["words"])), D["focus_default"])


def cap(danger: int, depth: int, level: str) -> int:
    """The rarity index a find may reach here: danger_cap[danger] + depth steps + the dial (0..legendary)."""
    d = max(0, min(len(D["danger_cap"]) - 1, danger))
    s = D["danger_cap"][d] + max([n for at, n in D["depth_cap"] if depth >= at], default=0) + D["dial_cap"].get(level, 0)
    return max(0, min(len(RAR) - 1, s))


def odds(capability: int, target: int) -> list[int]:
    """[% any find (partial or better), % good find (full or better)] for 2d6 + capability vs target."""
    hit = lambda m: sum(1 for a in range(1, 7) for b in range(1, 7) if a + b + capability - target >= m)   # noqa: E731
    return [hit(-3) * 100 // 36, hit(0) * 100 // 36]


def outcome(degree: str, dice: list, top: int) -> dict:
    """degree + dice + the cap -> {rarity, count, piece (a set piece?)}; count 0 = nothing."""
    step, count = D["degree"].get(degree, [0, 0])
    return {"rarity": RAR[min(step, top)] if count else "", "count": count,
            "piece": degree in D["piece_degrees"] and dice[0] == dice[1]}


# ---------------------------------------------------------------- FORAGE.md (code-owned)

def _rows(root, col: str) -> dict:
    """{key: latest row} of the FORAGE.md table whose first column is `col`."""
    p = P(root) / D["file"]
    text = p.read_text(encoding="utf-8").replace("\r\n", "\n") if p.is_file() else ""
    lines, out = text.split("\n"), {}
    for t in records.tables(text):
        if t["head"] and t["head"][0] == col:
            for i in t["rows"]:
                r = dict(zip(t["head"], records._cells(lines[i])))
                out[r[col]] = r
    return out


def _row_op(col: str, vals: dict, old: dict) -> dict:
    op = {"op": "row", "file": D["file"], "values": vals, "why": "forage (code)",
          "create": D["head_places" if col == "place" else "head_sets"]}
    if vals[col] in old:
        op["match"] = {col: vals[col]}
    return op


# ---------------------------------------------------------------- where the hero is

def here(root) -> dict | None:
    """{key, name, danger, depth} of the hero's spot: a dungeon room (its floor = depth, at least dungeon_danger) or the
    world place (danger = its worst road). None = nowhere code knows."""
    if not is_save(root):
        return None
    h = explore._pos(root)["here"]
    r = explore.room(root, h) if h.startswith("room:") else None
    if r:
        dg = explore.dungeon(root, r["dungeon"])
        dn = max([D["dungeon_danger"]] + [x["danger"] for x in explore.routes(root, dg["place"])])
        return {"key": r["id"], "name": f"{r['name']} ({dg['name']})", "danger": dn, "depth": r["floor"]}
    pid = explore._origin(root)
    if not pid:
        return None
    return {"key": pid, "name": explore._name(root, pid), "danger": max([0] + [x["danger"] for x in explore.routes(root, pid)]),
            "depth": 0}


def _stock(root, key: str, now: int) -> tuple[int, int]:
    """(tries used today, clean_until minute) at a place."""
    r = _rows(root, "place").get(key)
    day = now // clock.day_minutes(clock.calendar(root))
    return (_n(r["tries"]) if r and _n(r["day"]) == day else 0), (_n(r["clean_until"]) if r else 0)


def _best(root, a: dict) -> tuple[str, int]:
    """(focus, capability) of the hero's best focus (first on a tie)."""
    return max(((f, ascend.cap(a, *D["focus"][f]["roles"])) for f in D["focus_order"]), key=lambda x: x[1])


# ---------------------------------------------------------------- the find

def forage(root, p, seed: int | None = None, cursor: int | None = None, now: int | None = None,
           level: str | None = None) -> dict:
    """One forage at the hero's spot. p = {focus?, approach?, role?, place?, set_name?}. -> {place, roll, drawn,
    cursor, find ({focus, category, rarity, count} or None), piece ({set, name, have, of} or None), deed (a rewards
    deed or None), ops (FORAGE.md rows), note, minutes} or {error}: nothing changed, no dice drawn."""
    root = P(root)
    p = p if isinstance(p, dict) else {}
    if not is_save(root):
        return {"error": T["no_world"]}
    h = here(root)
    if h is None:
        return {"error": T["no_place"]}
    want = records._clean(str(p.get("place") or ""))
    if want and want.lower() not in (h["key"].lower(), h["name"].lower()) and is_save(root):
        from . import world
        pid = world.find(root.save, want)
        if pid and pid != h["key"]:
            return {"error": _fill(T["elsewhere"], {"here": h["name"], "place": explore._name(root, pid)})}
    now = clock.now(root) if now is None else now
    cal = clock.calendar(root)
    used, clean = _stock(root, h["key"], now)
    if clean > now:
        return {"error": _fill(T["clean"], {"place": h["name"], "date": clock.render(clean, cal)})}
    approach = records._clean(str(p.get("approach") or ""))
    focus = focus_of(p.get("focus"), approach)
    roles, swap = list(D["focus"][focus]["roles"]), ""
    role = str(p.get("role") or "").strip().lower()
    if role in trials.D["role_list"] and role not in roles:
        ok = trials.swap_ok(approach, role, root)
        if ok:
            roles, swap = [role, roles[0]], _fill(T["swap"], {"role": role})
        else:
            swap = _fill(T["swap_no"], {"role": role})
    lv = difficulty.read(root) if level is None else level
    a = ascend.attrs(root, power.profile_of(root))
    top = cap(h["danger"], h["depth"], lv)
    seed, cursor = ascend.seed_cursor(root, seed, cursor)
    ob = pipeline.roll_checks({"checks": [{"actor": "hero", "action": f"forage {focus}", "stakes": "a find",
                                           "capability": ascend.cap(a, *roles), "situational": 0,
                                           "target": difficulty.adjust_target(D["target"], lv), "opposed_by": "",
                                           "opp_capability": 0, "opp_situational": 0}]}, seed, cursor)[0]
    o = outcome(ob["degree"], ob["dice"], top)
    words = ", ".join(power.profile_of(root).get("finds") or [])
    find = {"focus": focus, "category": D["focus"][focus]["category"], "rarity": o["rarity"], "count": o["count"]} \
        if o["count"] else None
    result = _fill(T["found"], {"count": o["count"], "rarity": o["rarity"], "category": find["category"],
                                "words": _fill(T["words"], {"words": words}) if words else ""}) if find else T["nothing"]
    day = now // clock.day_minutes(cal)
    used += 1
    places = _rows(root, "place")
    if used >= D["tries"]:
        clean = (day + D["restock_days"]) * clock.day_minutes(cal)
        left = _fill(T["picked"], {"place": h["name"], "date": clock.render(clean, cal)})
    else:
        left = _fill(T["left"], {"n": D["tries"] - used, "tries": D["tries"]})
    ops = [_row_op("place", {"place": h["key"], "day": str(day), "tries": str(used),
                             "clean_until": str(clean if used >= D["tries"] else 0)}, places)]
    piece = deed = None
    if o["piece"] and find:
        sets = _rows(root, "set")
        op_ = next((s for s in sets.values() if _n(s["have"]) < _n(s["of"])), None)
        if op_:
            piece = {"set": op_["set"], "name": op_["name"], "have": _n(op_["have"]) + 1, "of": _n(op_["of"])}
        else:
            name = records._clean(str(p.get("set_name") or ""))[:D["name_max"]] or \
                _fill(T["set_default"], {"place": h["name"]})[:D["name_max"]]
            piece = {"set": f"set-{len(sets) + 1}", "name": name, "have": 1,
                     "of": 3 if ob["dice"][0] >= D["set_three_at"] else 2}
        ops.append(_row_op("set", {"set": piece["set"], "name": piece["name"], "have": str(piece["have"]),
                                   "of": str(piece["of"])}, sets))
        result += _fill(T["piece"], piece)
        if piece["have"] >= piece["of"]:
            d = rewards.deed(root, {"what": f"completed {piece['name']}", **D["set_deed"][str(piece["of"])]})
            deed = d.get("deed")
            if deed:
                result += _fill(T["complete"], {"name": piece["name"], "of": piece["of"], "tier": deed["tier"],
                                                "floor": rewards._floor_text(rewards.floors(deed["tier"], lv))})
    note = _fill(T["note"], {"focus": focus, "roles": "+".join(roles), "swap": swap, "place": h["name"],
                             "total": ob["total"], "target": ob["target"], "degree": ob["degree"], "result": result,
                             "left": left})
    return {"place": h["key"], "roll": ob, "drawn": 2, "cursor": cursor + 2, "find": find, "piece": piece,
            "deed": deed, "ops": ops, "note": note, "minutes": D["minutes"]}


def fallback(find: dict | None) -> dict | None:
    """engine-fixes-2026-12-15.md (paid GUI round 1): a /forage find -> {op: the code-made loot request
    (<rarity> <the focus's plain item>, data fallback), line: the shown line}; None = no count or no fallback (clues are
    never an item). engine queues it (CMD_FINDS) for the turn that narrates the find. Twin: rust forage::fallback."""
    fb = D["fallback"].get(find["focus"]) if find and find.get("count") else None
    if not fb:
        return None
    name = f"{find['rarity']} {fb['item']}"
    return {"op": {"op": "loot", "name": name, "kind": fb["kind"], "rarity": find["rarity"], "qty": find["count"],
                   "why": "forage find (code)"},
            "line": _fill(T["found_code"], {"count": find["count"], "name": name})}


def run(root, c: dict, cursor=None) -> dict:
    """engine dispatch: the AI's {op: forage, ...}; one per turn (a second in the same turn is refused)."""
    from ..core.engine_native import state_map
    root = P(root)
    k = f"{root}|{state_map(root).get('last_turn', '') if (root / 'STATE.md').is_file() else ''}"
    if k in _DONE:
        return {"error": T["once"]}
    r = forage(root, {k2: v for k2, v in c.items() if k2 not in ("op", "why")}, cursor=cursor)
    if "error" not in r:
        _DONE.append(k)
        del _DONE[:-16]
    return r


# ---------------------------------------------------------------- CODE FACTS

def facts_lines(root, now: int | None = None) -> str:
    """Here: tries left / picked clean, the find cap and the hero's best odds; other places picked clean (max 3); open
    sets. '' when the hero is nowhere code knows."""
    root = P(root)
    h = here(root) if is_save(root) else None
    if h is None:
        return ""
    now = clock.now(root) if now is None else now
    cal, lv = clock.calendar(root), difficulty.read(root)
    used, clean = _stock(root, h["key"], now)
    lines = []
    if clean > now:
        lines.append(_fill(T["fact_clean"], {"place": h["name"], "date": clock.render(clean, cal)}))
    else:
        f, c = _best(root, ascend.attrs(root, power.profile_of(root)))
        o = odds(c, difficulty.adjust_target(D["target"], lv))
        words = ", ".join(power.profile_of(root).get("finds") or [])
        lines.append(_fill(T["fact"], {"place": h["name"], "left": D["tries"] - used, "tries": D["tries"],
                                       "cap": RAR[cap(h["danger"], h["depth"], lv)], "focus": f, "any": o[0],
                                       "good": o[1], "words": f"; finds: {words}" if words else ""}))
    other = [f"{explore._name(root, k) if not k.startswith('room:') else k} until {clock.render(_n(r['clean_until']), cal)}"
             for k, r in _rows(root, "place").items() if k != h["key"] and _n(r["clean_until"]) > now][:3]
    if other:
        lines.append(_fill(T["fact_picked"], {"list": "; ".join(other)}))
    sets = [f"{s['name']} {s['have']}/{s['of']}" for s in _rows(root, "set").values() if _n(s["have"]) < _n(s["of"])]
    if sets:
        lines.append(_fill(T["fact_sets"], {"list": "; ".join(sets)}))
    return "\n".join(lines)


# ---------------------------------------------------------------- self-check (parity vectors)

def _scenario(v: dict) -> dict:
    """A save with a world + a dungeon: forage until picked clean, a set piece, the facts."""
    from ..core import store
    from . import world
    sc, got = v["scenario"], {}
    with store.tempdir() as d:
        save = store.Save.open(Path(d) / "vale")
        root = save.root
        assert world.store_world(save, sc["world"]) == []
        for name, text in sc["files"].items():
            (root / name).write_text(text, encoding="utf-8")
        with save.tx():
            got["route"] = explore.add_route(root, sc["route"])["errors"]
        t = sc["now"]
        got["facts0"] = facts_lines(root, t)
        got["runs"] = []
        for seed, cur, p in sc["runs"]:
            r = forage(root, p, seed, cur, t, sc["level"])
            if "ops" in r:
                records.apply(root, r["ops"], {})
            got["runs"].append(r)
        got["facts1"] = facts_lines(root, t)
        got["facts2"] = facts_lines(root, t + D["restock_days"] * 1440)
        save.close()
    return json.loads(json.dumps(got))


def _seek_piece(v: dict) -> None:
    """Find seeds that give a piece (used once to write the vectors' scenario; kept for re-tuning)."""
    for s in range(1, 400):
        o = pipeline.roll_checks({"checks": [{"actor": "h", "action": "", "stakes": "", "capability": 2, "situational": 0,
                                              "target": D["target"], "opposed_by": "", "opp_capability": 0,
                                              "opp_situational": 0}]}, s, 0)[0]
        if outcome(o["degree"], o["dice"], 4)["piece"]:
            print(s, o["dice"], o["degree"])


def check(regen: bool = False) -> None:
    v = json.loads(VEC.read_text(encoding="utf-8"))
    got = {"focus": [focus_of(f, a) for f, a in v["focus"]],
           "cap": [cap(dn, dp, lv) for dn, dp, lv in v["cap"]],
           "odds": [odds(c, t) for c, t in v["odds"]],
           "outcome": [outcome(dg, dc, top) for dg, dc, top in v["outcome"]],
           **_scenario(v)}
    if regen:
        v["want"] = got
        VEC.write_text(json.dumps(v, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print("forage vectors regenerated")
        return
    for k, w in v["want"].items():
        assert got[k] == w, (k, got[k], w)
    runs = got["runs"]
    assert any(r.get("find") for r in runs) and runs[-1].get("error"), runs[-1]   # the last try is refused: clean
    assert any(r.get("piece") for r in runs) and "picked clean" in got["facts1"] and "Forage here" in got["facts2"]
    assert cap(3, 10, "brutal") == 4 and cap(0, 0, "fair") == 1 and odds(0, 9)[0] < odds(3, 9)[0]
    # the code fallback item (paid GUI round 1): kinds charsheet knows, rarities loot.add takes, never for clues
    from ..items import charsheet
    assert all(f["kind"] in charsheet.KINDS for f in D["fallback"].values()) and "clues" not in D["fallback"]
    fb = fallback({"focus": "herbs", "category": "x", "rarity": "uncommon", "count": 2})
    assert fb["op"] == {"op": "loot", "name": "uncommon herbs", "kind": "consumable", "rarity": "uncommon", "qty": 2,
                        "why": "forage find (code)"} and fb["line"] == "Found (code): 2 x uncommon herbs", fb
    assert fallback({"focus": "clues", "rarity": "common", "count": 1}) is None and fallback(None) is None
    print("forage check ok")


if __name__ == "__main__":
    if "--seek" in sys.argv:
        _seek_piece({})
    else:
        check("--regen" in sys.argv)
