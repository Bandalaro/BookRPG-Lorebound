"""Fishing + cooking + cooking contests (docs/features/fishing-cooking.md, Phase 3 wave 3).

The AI invents the fish of a place, names the recipe and voices judges and rivals; code keeps every number:
  - fishing: 2d6 + fishing rank + mods (water kind from the place tree, time of day + season from the code clock,
    rod / net / bait from the bag, a spot fished out today) vs a target, seeded like pipeline. A success draws a second
    2d6 for the catch: species from the place's list (rarity gated by the degree), size from the degree + dice.
  - cooking: 2d6 + cooking rank + kitchen (housing.craft_bonus, passed in) + the best ingredient's quality vs a
    target; the margin is the dish quality. Ingredients come out of the bag, the dish goes in (Records ops).
  - eating a dish: hunger falls by the dish's quality (a Records `stat` op) and a fine+ dish leaves a capped
    'well fed' check bonus on the code clock (`well_fed`).
  - contests: the hero's dish vs NPC rivals, every entrant 2d6 + rank + dish quality, ties to the hero; the AI's prize
    is clamped (coins) and paid via Records ops.
Every attempt returns a fishing / cooking practice entry. Own tables (ensure_schema) in game.db + a COOKFISH.md mirror.
Tuning + text: data/cookfish.json. Twin: rust/src/items/cookfish.rs (data/cookfish_vectors.json).
Self-check: `python -m rpgtui.items.cookfish` (--regen rewrites `want`).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from . import charsheet
from ..core import clock, pipeline
from ..power import ladder, practice, skillfx
from ..world import needs, world
from ..core.store import is_save

D = json.loads((Path(__file__).parent.parent / "data" / "cookfish.json").read_text(encoding="utf-8"))
RAR = D["rarities"]
SIZES = D["sizes"]
QUAL = [n for _, n in D["dish_margins"]]
SCHEMA = (
    "CREATE TABLE IF NOT EXISTS cf_species (place TEXT, ord INTEGER, name TEXT, rarity TEXT, water TEXT, "
    "PRIMARY KEY (place, name))",
    "CREATE TABLE IF NOT EXISTS cf_food (key TEXT PRIMARY KEY, name TEXT, kind TEXT, quality INTEGER, label TEXT)",
    "CREATE TABLE IF NOT EXISTS cf_buff (key TEXT PRIMARY KEY, shift INTEGER, until INTEGER)",
    "CREATE TABLE IF NOT EXISTS cf_spot (place TEXT PRIMARY KEY, day INTEGER, casts INTEGER)",
)
DOC = "COOKFISH.md"   # the tables' .md copy; the per-day spot table is not kept
MIRROR = (("cf_species", "doc_species", ("place", "ord", "name", "rarity", "water"), (1,)),
          ("cf_food", "doc_food", ("key", "name", "kind", "quality", "label"), (3,)),
          ("cf_buff", "doc_buff", ("key", "shift", "until"), (1, 2)))


def ensure_schema(con) -> None:
    """The tables (one execute each: never COMMIT an open turn transaction). A save without them fills them from
    COOKFISH.md."""
    if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='cf_species'").fetchone():
        return
    for s in SCHEMA:
        con.execute(s)
    r = con.execute("SELECT body FROM doc WHERE path=?", (DOC,)).fetchone()
    table = None
    for line in (bytes(r[0]).decode("utf-8", errors="replace") if r else "").split("\n"):
        table = next((m for m in MIRROR if line.strip() == D[m[1]].strip().split("\n")[0]), table)
        c = [x.strip() for x in line.strip().strip("|").split("|")]
        if table and line.startswith("|") and len(c) == len(table[2]) and all(c[i].lstrip("-").isdigit() for i in table[3]):
            con.execute(f"INSERT OR REPLACE INTO {table[0]}({', '.join(table[2])}) VALUES ({', '.join('?' * len(c))})",
                        [int(x) if i in table[3] else x for i, x in enumerate(c)])


def _save_doc(save) -> None:
    cell = lambda x: "" if x is None else " ".join(str(x).split()).replace("|", "/")   # noqa: E731
    out = D["doc_head"]
    for t, head, cols, _ in MIRROR:
        out += D[head] + "".join("| " + " | ".join(cell(x) for x in r) + " |\n" for r in
                                 save.con.execute(f"SELECT {', '.join(cols)} FROM {t} ORDER BY {cols[0]}, {cols[1]}"))
    save.put(DOC, out)


# ---------------------------------------------------------------- small helpers

def _fill(s: str, v: dict) -> str:
    for k, x in v.items():
        s = s.replace("{" + k + "}", str(x))
    return s


def _db(root):
    if not is_save(root):
        return None
    save = world._save(root)
    with save.lock:
        ensure_schema(save.con)
    return save


def _q(save, sql: str, args=()) -> list:
    with save.lock:
        return save.con.execute(sql, args).fetchall()


def _x(save, sql: str, args=()) -> None:
    with save.lock:
        save.con.execute(sql, args)


def _str(v) -> str:
    return "" if v is None else v if isinstance(v, str) else json.dumps(v)


def _int(v, default: int) -> int:
    return v if isinstance(v, int) and not isinstance(v, bool) else default


def _hero_place(save, root) -> str:
    return world.find(save, world.here(needs._st(root).get("position", "")))


def _chain(save, pid: str) -> list[dict]:
    out, seen, r = [], set(), world._row(save, pid)
    while r and r["id"] not in seen:
        out.append(r)
        seen.add(r["id"])
        r = world._row(save, r["parent"]) if r["parent"] else None
    return out


def _unit(save) -> int:
    try:
        t = world.template(save.meta("world_era") or world.D["default"])
    except KeyError:
        t = world.template(world.D["default"])
    return (t["services"].get("meal") or {"tiers": [["", 1]]})["tiers"][0][1]


def _carried(root, name: str):
    items = charsheet.parse(root)["items"]
    low = (name or "").strip().lower()
    return next((x for x in items if x["item"].lower() == low), None) or \
        next((x for x in items if low and low in x["item"].lower()), None)


def _food(save, name: str) -> dict | None:
    r = _q(save, "SELECT name, kind, quality, label FROM cf_food WHERE key=?", ((name or "").strip().lower(),))
    return dict(zip(("name", "kind", "quality", "label"), r[0])) if r else None


def _put_food(save, name: str, kind: str, quality: int, label: str) -> None:
    _x(save, "INSERT OR REPLACE INTO cf_food(key, name, kind, quality, label) VALUES (?,?,?,?,?)",
       (name.lower(), name, kind, quality, label))


def _mod(mods: list, key: str, n: int, v: dict) -> None:
    if n:
        mods.append({"key": key, "shift": n, "why": _fill(D["mod_why"][key], v)})


def _mtext(mods: list) -> str:
    return "; mods " + ", ".join(f"{x['why']} {x['shift']:+d}" for x in mods) if mods else ""


def _seed(root, seed, cursor) -> tuple[int, int]:
    if seed is None:
        from ..games import diceledger
        seed = diceledger.seed_of(root)
    if cursor is None:
        cursor = needs._int(needs._st(root).get("rng_cursor")) or 0
    return seed, cursor


def _check(actor: str, action: str, stakes: str, cap: int, sit: int, target: int) -> dict:
    return {"actor": actor, "action": action, "stakes": stakes, "capability": cap, "situational": sit,
            "target": target, "opposed_by": "", "opp_capability": 0, "opp_situational": 0}


# ---------------------------------------------------------------- water, season, gear

def water_of(text: str) -> str:
    """sea / river / lake from a place kind, a name or the player's word; '' when none."""
    return next((w for w in D["water_order"] if needs._has(text or "", D["waters"][w]["words"])), "")


def _water_at(save, pid: str) -> str:
    return next((w for w in (water_of(f"{r['kind']} {r['name']}") for r in _chain(save, pid)) if w), "")


def water_at(root, place: str) -> str:
    """The fishing water at a place (itself or the nearest place above it that has one), '' when none."""
    save = _db(root)
    return _water_at(save, world.find(save, place)) if save else ""


def season(minute: int, cal: dict) -> str:
    day = max(0, minute) // clock.day_minutes(cal)
    if cal.get("gregorian"):
        return D["greg_seasons"][clock._civil_from_days(clock._days_from_civil(*cal["gregorian"]) + day)[1] - 1]
    return D["seasons"][(day % cal["year_length"]) * 4 // cal["year_length"]]


def gear(names) -> dict:
    """{rod, net, bait}: the first carried item name that is one ('' = none)."""
    names = [str(x or "") for x in names or []]
    return {k: next((x for x in names if needs._has(x, D["gear"][k])), "") for k in D["gear_order"]}


def _less(minutes: int, pct: int) -> int:
    """skill-ladder.md efficiency: pct % less time (at least 1 minute)."""
    return max(1, minutes * (100 - pct) // 100)


# ---------------------------------------------------------------- species (AI) + fishing

def add_species(root, place: str, species) -> list[str]:
    """Store the AI's species for a place [{name, rarity (common..legendary), water? (sea/river/lake or a word;
    '' = any)}], replacing that place's list (max max_species kept). -> errors ([] = stored)."""
    save = _db(root)
    if save is None:
        return [D["err_no_world"]]
    errs, rows, seen = [], [], set()
    pid = world.find(save, _str(place).strip())
    if not pid:
        errs.append(f"species: unknown place '{_str(place)}'")
    for s in species if isinstance(species, list) else []:
        name = _str(s.get("name")).strip().replace("|", "/") if isinstance(s, dict) else ""
        if not name:
            errs.append("species: no name")
            continue
        rar = _str(s.get("rarity")).strip().lower() or RAR[0]
        raw = _str(s.get("water")).strip().lower()
        w = water_of(raw) if raw else ""
        if rar not in RAR:
            errs.append(f"species {name}: rarity '{rar}' must be one of {', '.join(RAR)}")
        elif raw and not w:
            errs.append(f"species {name}: " + _fill(D["err_water"], {"water": raw}))
        elif name.lower() not in seen:
            seen.add(name.lower())
            rows.append((name, rar, w))
    if not rows:
        errs.append("species: none given")
    if errs:
        return errs
    with save.tx():
        _x(save, "DELETE FROM cf_species WHERE place=?", (pid,))
        for i, (n, r, w) in enumerate(rows[:D["max_species"]]):
            _x(save, "INSERT INTO cf_species(place, ord, name, rarity, water) VALUES (?,?,?,?,?)", (pid, i, n, r, w))
        _save_doc(save)
    return []


def _species(save, chain: list, water: str) -> tuple[str, list]:
    """(place id, [(name, rarity index)]) from the nearest place up the chain with species for this water."""
    for r in chain:
        pool = [(n, RAR.index(ra) if ra in RAR else 0) for n, ra, w in
                _q(save, "SELECT name, rarity, water FROM cf_species WHERE place=? ORDER BY ord", (r["id"],))
                if w in ("", water)]
        if pool:
            return r["id"], pool
    return "", []


def fish(root, water: str | None = None, seed: int | None = None, cursor: int | None = None,
         now: int | None = None, gear_names=None) -> dict:
    """One cast at the hero's place. -> {place, water, region, rank, mods, roll, rolls (pipeline outcomes for
    diceledger.append), drawn, cursor (rng_cursor after), catch ({item, species, rarity, size, quality} or None), ops
    (Records: the fish, the bait), practice, minutes (clock time to spend), note} or {error[, need_species, water]}:
    nothing changed, no dice drawn."""
    now = clock.now(root) if now is None else now
    save = _db(root)
    if save is None:
        return {"error": D["err_no_world"]}
    pid = _hero_place(save, root)
    if not pid:
        return {"error": D["err_place"]}
    pname = world._row(save, pid)["name"]
    w = water_of(water) if water else _water_at(save, pid)
    if water and not w:
        return {"error": _fill(D["err_water"], {"water": water})}
    if not w:
        return {"error": _fill(D["err_no_water"], {"place": pname})}
    region, pool = _species(save, _chain(save, pid), w)
    if not pool:
        return {"error": _fill(D["err_species"], {"water": w, "place": pname}), "need_species": pid, "water": w}
    hero = practice.hero_id(root)
    SK = D["skills"]["fish"]   # skill-ladder.md: the fish tag (any skill carrying it), its access + efficiency
    lv = ladder.level(root, SK["roll"])
    rank, mins = lv["rank"], _less(D["fish_minutes"], ladder.efficiency(root, SK["efficiency"]))
    g = gear([it["item"] for it in charsheet.parse(root)["items"]] if gear_names is None else gear_names)
    cal = clock.calendar(root)
    part, sea, day = clock.day_part(now, cal), season(now, cal), now // clock.day_minutes(cal)
    sp = _q(save, "SELECT day, casts FROM cf_spot WHERE place=?", (pid,))
    casts = sp[0][1] if sp and sp[0][0] == day else 0
    mods = []
    _mod(mods, "water", skillfx.val(root, f"cookfish.waters.{w}.mod", D["waters"][w]["mod"]), {"water": w})
    _mod(mods, "time", skillfx.val(root, f"cookfish.time_mods.{part}", D["time_mods"].get(part, 0)), {"part": part})
    _mod(mods, "season", D["season_mods"].get(sea, 0), {"season": sea})
    tool = "net" if g["net"] else "rod" if g["rod"] else "none"
    _mod(mods, "gear", skillfx.val(root, f"cookfish.gear_mods.{tool}", D["gear_mods"][tool]), {"gear": g[tool] if tool != "none" else D["no_gear"]})
    if g["bait"]:
        _mod(mods, "bait", skillfx.val(root, "cookfish.gear_mods.bait", D["gear_mods"]["bait"]), {"bait": g["bait"]})
    _mod(mods, "depleted", -(casts // D["deplete_every"]), {"casts": casts})
    seed, cursor = _seed(root, seed, cursor)
    roll = pipeline.roll_checks({"checks": [_check(hero, "fish", "a catch", rank, sum(x["shift"] for x in mods),
                                                   skillfx.val(root, "cookfish.fish_target", D["fish_target"]))]}, seed, cursor)[0]
    deg, rolls, catch = roll["degree"], [roll], None
    result = D["fish_none"]
    if deg in D["degree_rarity"]:
        cr = pipeline.roll_checks({"checks": [_check("the catch", "what bites", "species and size", 0, 0, 0)]},
                                  seed, cursor + pipeline.drawn(rolls))[0]
        rolls.append(cr)
        a, b = cr["dice"]
        top = D["degree_rarity"][deg] + (deg == "exceptional success" and ladder.allowed(root, SK["access"]["legendary"])["ok"])
        can = [x for x in pool if x[1] <= top]
        result = D["fish_away"]
        if can:
            name, r = can[((a - 1) * 6 + b - 1) % len(can)]
            sz = min(len(SIZES) - 1, D["degree_size"][deg] + (a + b >= D["size_bump_at"]))
            item = _fill(D["item_fish"], {"size": SIZES[sz], "name": name})
            catch = {"item": item, "species": name, "rarity": RAR[r], "size": SIZES[sz], "quality": r + (sz >= 2)}
            result = _fill(D["fish_caught"], {"item": item, "rarity": RAR[r]})
    ops = ([{"op": "item", "name": catch["item"], "qty": 1, "new": True, "kind": "food", "why": D["why"]["fish"]}]
           if catch else []) + ([{"op": "item", "name": g["bait"], "qty": -1, "why": D["why"]["bait"]}] if g["bait"] else [])
    with save.tx():
        _x(save, "INSERT OR REPLACE INTO cf_spot(place, day, casts) VALUES (?,?,?)", (pid, day, casts + 1))
        if catch:
            _put_food(save, catch["item"], "fish", catch["quality"], f"{catch['rarity']} {catch['size'].lower()}")
            _save_doc(save)
    drawn = pipeline.drawn(rolls)
    note = _fill(D["fish_note"], {"water": w, "place": pname, "rank": rank, "mods": _mtext(mods),
                                  "total": roll["total"], "target": roll["target"], "degree": deg, "result": result})
    return {"place": pid, "water": w, "region": region, "rank": rank, "mods": mods, "roll": roll, "rolls": rolls,
            "drawn": drawn, "cursor": cursor + drawn, "catch": catch, "ops": ops,
            "practice": [{"actor": hero, "skill": lv["skill"] or SK["practice"], "minutes": mins, "kind": "use"}],
            "minutes": mins, "note": note}


# ---------------------------------------------------------------- cooking

def cook(root, recipe: str, ingredients, seed: int | None = None, cursor: int | None = None,
         kitchen: int = 0) -> dict:
    """Cook the AI-named `recipe` from carried `ingredients` (item names; repeat a name to use more). kitchen =
    housing.craft_bonus(root) at home (capped here). -> {recipe, ingredients [{name, qty}], rank, mods, roll, drawn,
    cursor, dish {item, quality, hunger, buff [shift, minutes]}, ops (Records: ingredients out, dish in), practice,
    minutes, note} or {error}: nothing changed, no dice drawn."""
    save = _db(root)
    if save is None:
        return {"error": D["err_no_world"]}
    recipe = " ".join(_str(recipe).split()).replace("|", "/")
    if not recipe:
        return {"error": D["err_recipe"]}
    ings = ingredients if isinstance(ingredients, list) else []
    if not 1 <= len(ings) <= D["max_ingredients"]:
        return {"error": _fill(D["err_ingredients"], {"max": D["max_ingredients"]})}
    need, have = {}, {}
    for x in ings:
        it = _carried(root, _str(x))
        if it is None:
            return {"error": _fill(D["err_missing"], {"item": _str(x)})}
        need[it["item"]] = need.get(it["item"], 0) + 1
        have[it["item"]] = it["qty"]
    for n, k in need.items():
        if have[n] < k:
            return {"error": _fill(D["err_short"], {"have": have[n], "item": n, "need": k})}
    best = max(((_food(save, n) or {}).get("quality", 0) for n in need), default=0)
    mods = []
    _mod(mods, "kitchen", max(0, min(D["kitchen_cap"], _int(kitchen, 0))), {})
    _mod(mods, "ingredients", min(D["ingredient_cap"], best), {})
    hero = practice.hero_id(root)
    SK = D["skills"]["cook"]
    lv = ladder.level(root, SK["roll"])
    rank, mins = lv["rank"], _less(D["cook_minutes"], ladder.efficiency(root, SK["efficiency"]))
    seed, cursor = _seed(root, seed, cursor)
    roll = pipeline.roll_checks({"checks": [_check(hero, f"cook {recipe}", "the dish", rank,
                                                   sum(x["shift"] for x in mods), D["cook_target"])]}, seed, cursor)[0]
    q = max(i for i, (lo, _) in enumerate(D["dish_margins"]) if roll["margin"] >= lo)
    item = _fill(D["item_dish"], {"name": recipe, "quality": QUAL[q]})
    ops = [{"op": "item", "name": n, "qty": -k, "why": D["why"]["ingredient"]} for n, k in need.items()] + \
        [{"op": "item", "name": item, "qty": 1, "new": True, "kind": "food", "why": D["why"]["cook"]}]
    with save.tx():
        _put_food(save, item, "dish", q, QUAL[q])
        _save_doc(save)
    drawn = pipeline.drawn([roll])
    used = ", ".join(f"{k} x {n}" if k > 1 else n for n, k in need.items())
    note = _fill(D["cook_note"], {"recipe": recipe, "ingredients": used, "rank": rank, "mods": _mtext(mods),
                                  "total": roll["total"], "target": roll["target"], "degree": roll["degree"],
                                  "quality": QUAL[q], "item": item})
    return {"recipe": recipe, "ingredients": [{"name": n, "qty": k} for n, k in need.items()], "rank": rank,
            "mods": mods, "roll": roll, "drawn": drawn, "cursor": cursor + drawn,
            "dish": {"item": item, "quality": QUAL[q], "hunger": D["dish_hunger"][q], "buff": D["dish_buff"][q]},
            "ops": ops, "practice": [{"actor": hero, "skill": lv["skill"] or SK["practice"], "minutes": mins,
                                      "kind": "use"}],
            "minutes": mins, "note": note}


# ---------------------------------------------------------------- eating a dish + the well-fed buff

def food_row(root, name: str) -> dict | None:
    """{name, kind (fish / dish), quality, label} when code made this item, else None."""
    save = _db(root)
    return _food(save, name) if save else None


def apply_system(root, op: dict) -> dict:
    """skillfx.md must-fix 5: a skill use's dish op {name, delta} (delta clamped by the skill's envelope): the quality
    of a code-made fish / dish the hero carries moves by delta (within its scale). -> {ops, note} / {story} / {error}."""
    d = skillfx.sys_n(op, "delta", "amount", "quality", default=0)
    save = _db(root)
    f = _food(save, str(op.get("name") or op.get("item") or "")) if save else None
    if not d or not f:
        return {"story": True} if not d else {"error": _fill(skillfx.T["sys_no_food"], {"name": op.get("name", "")})}
    top = len(QUAL) - 1 if f["kind"] == "dish" else len(RAR)
    q = max(0, min(top, f["quality"] + d))
    with save.tx():
        _put_food(save, f["name"], f["kind"], q, f["label"])
        _save_doc(save)
    return {"ops": [], "note": _fill(skillfx.T["sys_quality"], {"name": f["name"], "old": f["quality"], "new": q})}


def well_fed(root, now: int | None = None) -> int:
    """The active 'well fed' check bonus (0 = none); add it to the hero's situational like needs' penalty."""
    save = _db(root)
    now = clock.now(root) if now is None else now
    r = _q(save, "SELECT shift, until FROM cf_buff WHERE key='hero'") if save else []
    return r[0][0] if r and r[0][1] > now else 0


def eat_dish(root, name: str, now: int | None = None) -> dict:
    """Eat a carried cooked dish. -> {item, quality, h0, hunger, buff ({shift, until} or None), ops (Records: the dish,
    hunger), note} or {error[, not_dish]}: a non-dish goes to needs.eat."""
    now = clock.now(root) if now is None else now
    save = _db(root)
    if save is None:
        return {"error": D["err_no_world"]}
    it = _carried(root, name)
    if it is None:
        return {"error": _fill(D["err_missing"], {"item": name})}
    row = _food(save, it["item"])
    if not row or row["kind"] != "dish":
        return {"error": _fill(D["err_not_dish"], {"item": it["item"]}), "not_dish": True}
    q = row["quality"]
    h0 = needs.values(root)["hunger"]
    h1 = max(0, h0 - D["dish_hunger"][q])
    ops = [{"op": "item", "name": it["item"], "qty": -1, "why": D["why"]["eat"]}] + \
        ([{"op": "stat", "key": "hunger", "delta": h1 - h0, "why": D["why"]["eat"]}] if h1 < h0 else [])
    shift, mins = D["dish_buff"][q]
    buff, btext = None, ""
    if shift:
        r = _q(save, "SELECT shift, until FROM cf_buff WHERE key='hero'")
        live = r and r[0][1] > now
        buff = {"shift": min(D["buff_cap"], max(r[0][0] if live else 0, shift)),
                "until": max(r[0][1] if live else 0, now + mins)}
        with save.tx():
            _x(save, "INSERT OR REPLACE INTO cf_buff(key, shift, until) VALUES ('hero',?,?)", (buff["shift"], buff["until"]))
            _save_doc(save)
        btext = _fill(D["eat_buff"], {"n": buff["shift"], "until": clock.render(buff["until"], clock.calendar(root))})
    return {"item": it["item"], "quality": QUAL[q], "h0": h0, "hunger": h1, "buff": buff, "ops": ops,
            "note": _fill(D["eat_note"], {"item": it["item"], "h0": h0, "h1": h1, "buff": btext})}


# ---------------------------------------------------------------- contests

def contest(root, dish: str, rivals, prize=None, seed: int | None = None, cursor: int | None = None) -> dict:
    """The hero enters a carried dish against AI-named rivals [{id?, name, rank 0..max_rank}]; prize {coins?, item?,
    kind?} is the AI's offer (coins clamped). -> {standings [{who, name, score}], place, won, rolls, drawn, cursor,
    prize {coins, item}, ops (Records: the dish, the prize when won), practice, minutes, note} or {error}."""
    save = _db(root)
    if save is None:
        return {"error": D["err_no_world"]}
    it = _carried(root, dish)
    if it is None:
        return {"error": _fill(D["err_missing"], {"item": dish})}
    given = rivals if isinstance(rivals, list) else []
    rv = [r for r in given if isinstance(r, dict) and _str(r.get("name")).strip()]
    if not 1 <= len(rv) <= D["max_rivals"] or len(rv) != len(given):
        return {"error": _fill(D["err_rivals"], {"max": D["max_rivals"]})}
    row = _food(save, it["item"])
    q = row["quality"] if row else D["plain_quality"]
    hero = practice.hero_id(root)
    SK = D["skills"]["cook"]
    ok = ladder.allowed(root, SK["access"]["contest"])
    if not ok["ok"]:
        return {"error": ok["reason"]}
    lv = ladder.level(root, SK["roll"])
    rank = lv["rank"]
    who, names, caps = [hero], [hero], [rank + q]
    for r in rv:
        rr = max(0, min(D["max_rank"], _int(r.get("rank"), D["default_rank"])))
        who.append(_str(r.get("id")).strip())
        names.append(_str(r.get("name")).strip())
        caps.append(rr + D["rival_quality"][rr])
    seed, cursor = _seed(root, seed, cursor)
    rolls = pipeline.roll_checks({"checks": [_check(w or n, "a cooking contest", "the judges' verdict", c, 0, 0)
                                             for w, n, c in zip(who, names, caps)]}, seed, cursor)
    order = sorted(range(len(who)), key=lambda i: (-rolls[i]["total"], i))
    place = order.index(0) + 1
    won = place == 1
    p = prize if isinstance(prize, dict) else {}
    coins = max(0, min(_int(p.get("coins"), 0), _unit(save) * D["prize_cap_units"]))
    pitem = _str(p.get("item")).strip().replace("|", "/")
    ops = [{"op": "item", "name": it["item"], "qty": -1, "why": D["why"]["contest"]}]
    key, _ = needs._coins(needs._st(root))
    if won and coins and key:
        ops.append({"op": "stat", "key": key, "delta": coins, "why": D["why"]["prize"]})
    if won and pitem:
        ops.append({"op": "item", "name": pitem, "qty": 1, "new": True,
                    "kind": _str(p.get("kind")).strip().lower() or D["prize_kind"], "why": D["why"]["prize"]})
    ptext = " and ".join(x for x in (f"{coins} {key or 'coins'}" if coins else "", pitem) if x)
    standings = [{"who": who[i], "name": names[i], "score": rolls[i]["total"]} for i in order]
    drawn = pipeline.drawn(rolls)
    note = _fill(D["contest_note"], {
        "ranking": ", ".join(_fill(D["contest_entry"], {"name": s["name"], "score": s["score"]}) for s in standings),
        "place": place, "n": len(who),
        "prize": _fill(D["contest_prize"], {"prize": ptext}) if won and ptext else D["contest_lost"] if not won else ""})
    return {"dish": it["item"], "standings": standings, "place": place, "won": won, "rolls": rolls, "drawn": drawn,
            "cursor": cursor + drawn, "prize": {"coins": coins, "item": pitem}, "ops": ops,
            "practice": [{"actor": hero, "skill": lv["skill"] or SK["practice"], "minutes": D["contest_minutes"],
                          "kind": "use"}],
            "minutes": D["contest_minutes"], "note": note}


# ---------------------------------------------------------------- bag labels + CODE FACTS

def does_labels(root, name: str) -> list[str]:
    """loot.bag's 'what it does' labels for a code-made fish / dish ([] for anything else)."""
    row = food_row(root, name)
    if not row:
        return []
    if row["kind"] == "fish":
        return [_fill(D["does"]["fish"], {"label": row["label"]})]
    shift, mins = D["dish_buff"][row["quality"]]
    buff = _fill(D["does"]["buff"], {"n": shift, "span": clock.span_text(mins, clock.calendar(root))}) if shift else ""
    return [_fill(D["does"]["dish"], {"quality": row["label"], "n": D["dish_hunger"][row["quality"]], "buff": buff})]


def facts_lines(root, now: int | None = None) -> str:
    """The well-fed buff + the fishing water and known species at the hero's place."""
    save = _db(root)
    if save is None:
        return ""
    now = clock.now(root) if now is None else now
    lines = []
    r = _q(save, "SELECT shift, until FROM cf_buff WHERE key='hero'")
    if r and r[0][1] > now:
        lines.append(_fill(D["facts_fed"], {"n": r[0][0], "until": clock.render(r[0][1], clock.calendar(root))}))
    pid = _hero_place(save, root)
    w = _water_at(save, pid) if pid else ""
    if w:
        pool = _species(save, _chain(save, pid), w)[1]
        lines.append(_fill(D["facts_fish"], {"water": w, "place": world._row(save, pid)["name"], "species": ", ".join(
            f"{n} ({RAR[x]})" for n, x in pool) or D["facts_no_species"]}))
    return "\n".join(lines)


# ---------------------------------------------------------------- self-check (parity vectors)

VEC = Path(__file__).parent.parent / "data" / "cookfish_vectors.json"


def _carry(root, names: list) -> None:
    """Scenario helper: add rows to CHARACTER.md's equipment table (what Records would do with the item ops)."""
    p = root / "CHARACTER.md"
    p.write_text(p.read_text(encoding="utf-8") + "".join(f"| {n} | 1 | food | pack |  |\n" for n in names),
                 encoding="utf-8")


def _scenario(v: dict) -> dict:
    from ..core import store
    sc, got = v["scenario"], {}
    with store.tempdir() as d:
        save = store.Save.open(Path(d) / "vale")
        root = save.root
        assert world.store_world(save, v["world"]) == []
        for name, text in sc["files"].items():
            (root / name).write_text(text, encoding="utf-8")
        t, seed = sc["now"], sc["seed"]
        got["water"] = [water_at(root, p) for p in sc["water_places"]]
        got["fish_bad_water"] = fish(root, "lava", seed, 0, t)
        got["fish_no_species"] = fish(root, None, seed, 0, t)
        got["add_bad"] = add_species(root, "Nowhere", [{"name": "Eel", "rarity": "mythic"}, {"rarity": "rare"}])
        got["add"] = [add_species(root, p, s) for p, s in sc["species"]]
        got["fish"] = [fish(root, w, seed, c, t + m, g) for w, c, m, g in sc["casts"]]
        caught = [f["catch"]["item"] for f in got["fish"] if f.get("catch")]
        _carry(root, caught[-1:])
        ings = sc["ingredients"] + caught[-1:]
        got["cook_bad"] = [cook(root, "Stew", ["Nothing"], seed, 0), cook(root, "", ["Onion"], seed, 0),
                           cook(root, "Stew", ["Onion", "Onion", "Onion"], seed, 0)]
        got["cook"] = [cook(root, r, ings, seed, c, k) for r, c, k in sc["cooks"]]
        _carry(root, [c["dish"]["item"] for c in got["cook"]])
        got["eat_not_dish"] = eat_dish(root, "Trail Rations", t)
        got["eat"] = [eat_dish(root, c["dish"]["item"], t + 10 * i) for i, c in enumerate(got["cook"])]
        got["well_fed"] = [well_fed(root, t + m) for m in sc["fed_at"]]
        got["does"] = [does_labels(root, n) for n in caught[-1:] + [c["dish"]["item"] for c in got["cook"]] + ["Rope"]]
        got["contest_bad"] = contest(root, got["cook"][0]["dish"]["item"], [{"rank": 3}], None, seed, 0)
        got["contest"] = [contest(root, got["cook"][i]["dish"]["item"], sc["rivals"][r], sc["prize"], seed, c)
                          for i, c, r in sc["contests"]]
        got["season"] = [season(m, clock.parse_calendar(c, e)) for m, c, e in sc["seasons"]]
        got["facts"] = facts_lines(root, t)
        # COOKFISH.md round trip: the tables rebuilt from the .md copy (an import) give the same answers
        with save.tx():
            _save_doc(save)
            for tb in ("cf_species", "cf_food", "cf_buff", "cf_spot"):
                save.con.execute(f"DROP TABLE {tb}")
        assert facts_lines(root, t) == got["facts"]
        assert [does_labels(root, n) for n in caught[-1:] + [c["dish"]["item"] for c in got["cook"]] + ["Rope"]] == \
            got["does"]
        save.close()
    return json.loads(json.dumps(got))


def check(regen: bool = False) -> None:
    v = json.loads(VEC.read_text(encoding="utf-8"))
    for text, want in v["water_of"]:
        assert water_of(text) == want, (text, water_of(text))
    for names, want in v["gear"]:
        assert gear(names) == want, (names, gear(names))
    got = _scenario(v)
    if regen:
        v["want"] = got
        VEC.write_text(json.dumps(v, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print("cookfish vectors regenerated")
        return
    for k, w in v["want"].items():
        assert got[k] == w, (k, got[k], w)
    assert all(f.get("error") for f in (got["fish_bad_water"], got["fish_no_species"], got["contest_bad"]))
    assert got["fish_no_species"]["need_species"] and got["add_bad"] and all(e == [] for e in got["add"])
    assert all(c.get("error") for c in got["cook_bad"]) and got["eat_not_dish"].get("not_dish")
    assert any(f.get("catch") for f in got["fish"]) and any(not f.get("catch") for f in got["fish"])
    print("cookfish check ok")


if __name__ == "__main__":
    check("--regen" in sys.argv)
