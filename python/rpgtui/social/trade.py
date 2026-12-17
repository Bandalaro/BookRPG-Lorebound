"""Reputation + merchants + haggling (docs/features/reputation-merchants-haggling.md, Phase 3 wave 1).

The AI invents the merchant (character, wares, how shrewd) and says how a faction REACTS; code keeps every number:
  - standing: a -100..100 meter per faction with named tiers; a named reaction moves it, capped per calendar day.
    It sets the price (same +25%..-25% curve as world.price), gates shops (a merchant's min tier) and haggle mods.
  - merchants: stock rows priced from the era (cheapest meal = 1 unit) x ware class x grade x settlement size,
    restocked on the code clock (restock_qty per calendar day, up to the starting stock).
  - haggling: one round per call = an opposed 2d6 (hero haggling/persuasion rank + mods vs the merchant's rank),
    seeded like pipeline; the degree cuts the asking price, never below the merchant's floor; rounds capped per day;
    a failed round closes the haggle and sours the merchant (RELATIONSHIPS row op for Records). Each round is a
    `haggling` practice entry (practice.log) whatever skill rolled, so haggling improves with use. `buy` moves the coins (Records ops).
Own tables (ensure_schema) in game.db: standing, merchant, ware, haggle. Tuning + text: data/trade.json.
Twin: rust/src/social/trade.rs (data/trade_vectors.json). Self-check: `python -m rpgtui.social.trade` (--regen rewrites `want`).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from ..core import clock, pipeline
from ..power import ladder, practice, skillfx
from ..world import needs, world
from . import situation
from ..core.store import is_save

D = json.loads((Path(__file__).parent.parent / "data" / "trade.json").read_text(encoding="utf-8"))
TIERS = [n for _, n in D["tiers"]]
GRADES = [n for n, _ in D["grades"]]
NPC = re.compile(r"npc:[a-z0-9][a-z0-9_-]*")
SCHEMA = (
    "CREATE TABLE IF NOT EXISTS standing (key TEXT PRIMARY KEY, name TEXT, value INTEGER, day INTEGER, moved INTEGER)",
    "CREATE TABLE IF NOT EXISTS merchant (id TEXT PRIMARY KEY, ord INTEGER, name TEXT, place TEXT, faction TEXT, "
    "rank INTEGER, min_tier TEXT, day INTEGER)",
    "CREATE TABLE IF NOT EXISTS ware (merchant TEXT, ord INTEGER, name TEXT, class TEXT, grade INTEGER, base INTEGER, "
    "qty INTEGER, max_qty INTEGER, PRIMARY KEY (merchant, name))",
    "CREATE TABLE IF NOT EXISTS haggle (merchant TEXT, ware TEXT, day INTEGER, rounds INTEGER, price INTEGER, "
    "closed INTEGER, PRIMARY KEY (merchant, ware))",
)


DOC = "TRADE.md"   # the tables' .md copy (phase3-wave1-integration.md); the per-day haggle table is not kept
MIRROR = (("standing", "doc_standing", ("key", "name", "value", "day", "moved"), (2, 3, 4)),
          ("merchant", "doc_merchants", ("id", "ord", "name", "place", "faction", "rank", "min_tier", "day"), (1, 5, 7)),
          ("ware", "doc_wares", ("merchant", "ord", "name", "class", "grade", "base", "qty", "max_qty"), (1, 4, 5, 6, 7)))


def ensure_schema(con) -> None:
    """The trade tables (one execute each: executescript would COMMIT an open turn transaction). A save without them
    (new, or just imported from .md) fills them from TRADE.md."""
    if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='standing'").fetchone():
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
    """Rewrite TRADE.md from the tables (inside the caller's transaction)."""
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
    """The save (tables ensured), or None for a plain folder."""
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


def ware_names(root) -> list[str]:
    """Every ware name any merchant stocks (the backstop's unowned-gear check). [] for a plain folder."""
    save = _db(root)
    return [r[0] for r in _q(save, "SELECT DISTINCT name FROM ware")] if save is not None else []


def _day(root, now: int | None) -> int:
    return (clock.now(root) if now is None else now) // clock.day_minutes(clock.calendar(root))


def _template(save) -> dict:
    try:
        return world.template(save.meta("world_era") or world.D["default"])
    except KeyError:
        return world.template(world.D["default"])


def _settlement(save, pid: str) -> str:
    """The place's settlement id (itself or the nearest above), else the place id itself."""
    seen, r = set(), world._row(save, pid)
    while r and r["id"] not in seen:
        if r["level"] == "settlement":
            return r["id"]
        seen.add(r["id"])
        r = world._row(save, r["parent"]) if r["parent"] else None
    return pid


# ---------------------------------------------------------------- reputation

def tier(value: int) -> str:
    return [n for lo, n in D["tiers"] if max(value, D["min"]) >= lo][-1]


def standing(root, faction: str) -> tuple[int, str]:
    """(value, tier) of a faction; no row / no faction = 0 (neutral)."""
    save = _db(root)
    r = _q(save, "SELECT value FROM standing WHERE key=?", ((faction or "").strip().lower(),)) if save else []
    v = r[0][0] if r else 0
    return v, tier(v)


def rep_price(base: int, value: int) -> int:
    """base x standing: -100..100 -> +25%..-25% (= world.price with standing value/100, kept integer here)."""
    v = max(D["min"], min(D["max"], value))
    return max(1, (base * (10000 - 25 * v) + 5000) // 10000)


def allowed(root, faction: str, min_tier: str) -> bool:
    """A shop / quest gated at `min_tier` is open to the hero (no faction = always open)."""
    if not (faction or "").strip():
        return True
    mt = min_tier if min_tier in TIERS else D["default_min_tier"]
    return TIERS.index(standing(root, faction)[1]) >= TIERS.index(mt)


def shift(root, faction: str, reaction: str, now: int | None = None) -> dict:
    """The AI said how `faction` reacts (a reactions name); code moves the meter, capped at day_cap points of
    movement per faction per calendar day. -> {faction, from, to, tier, capped, note} or {error}."""
    if reaction not in D["reactions"]:
        return {"error": _fill(D["err_reaction"], {"reaction": reaction, "list": ", ".join(sorted(D["reactions"]))})}
    save, name = _db(root), (faction or "").strip()
    if save is None or not name:
        return {"error": D["err_no_world"] if save is None else "no faction named"}
    day = _day(root, now)
    r = _q(save, "SELECT value, day, moved FROM standing WHERE key=?", (name.lower(),))
    v, moved = (r[0][0], r[0][2] if r[0][1] == day else 0) if r else (0, 0)
    want, room = skillfx.val(root, f"trade.reactions.{reaction}", D["reactions"][reaction]), max(0, skillfx.val(root, "trade.day_cap", D["day_cap"]) - moved)
    to = max(D["min"], min(D["max"], v + max(-room, min(room, want))))
    with save.tx():
        _x(save, "INSERT OR REPLACE INTO standing(key, name, value, day, moved) VALUES (?,?,?,?,?)",
           (name.lower(), name, to, day, moved + abs(to - v)))
        _save_doc(save)
    capped = abs(want) > room
    return {"faction": name, "from": v, "to": to, "tier": tier(to), "capped": capped,
            "note": _fill(D["shift_note"], {"faction": name, "from": v, "to": to, "tier": tier(to),
                                            "capped": D["capped_note"] if capped else ""})}


def _pct(v: int) -> str:
    return f"{'-' if v > 0 else '+'}{25 * abs(v) // 100}%"


# ---------------------------------------------------------------- merchants + stock

def _merchant(save, mid: str) -> dict | None:
    r = _q(save, "SELECT id, name, place, faction, rank, min_tier, day FROM merchant WHERE id=?", (mid,))
    return dict(zip(("id", "name", "place", "faction", "rank", "min_tier", "day"), r[0])) if r else None


def _base(save, pid: str, cls: str, grade: int) -> int:
    t = _template(save)
    unit = (t["services"].get("meal") or {"tiers": [["", 1]]})["tiers"][0][1]
    size = (world._row(save, _settlement(save, pid)) or {}).get("size", "")
    pct = next((s[1] for s in t["sizes"] if s[0] == size), 100)
    return max(1, (unit * D["classes"][cls] * D["grades"][grade][1] * pct + 50) // 100)


def add_merchant(root, data, now: int | None = None) -> list[str]:
    """Store an AI-invented merchant {id npc:.., name, place (id or name), faction?, shrewdness 0..max_rank?,
    min_tier?, wares [{name, class, grade?, qty?}]}; replaces a merchant with that id. Code prices every ware.
    Returns the errors ([] = stored)."""
    save = _db(root)
    if save is None:
        return [D["err_no_world"]]
    if not isinstance(data, dict):
        return ["merchant: expected a JSON object"]
    errs = []
    mid, name = str(data.get("id") or "").strip(), str(data.get("name") or "").strip()
    if not NPC.fullmatch(mid):
        errs.append(f"merchant id '{mid}' must look like npc:name")
    if not name:
        errs.append("merchant: no name")
    pid = world.find(root, str(data.get("place") or "").strip())
    if not pid:
        errs.append(f"merchant: unknown place '{data.get('place')}'")
    wares, seen = [], set()
    for w in data.get("wares") if isinstance(data.get("wares"), list) else []:
        wn = str((w or {}).get("name") or "").strip() if isinstance(w, dict) else ""
        cls = str(w.get("class") or "").strip().lower() if wn else ""
        if not wn:
            errs.append("ware: no name")
            continue
        if cls not in D["classes"]:
            errs.append(f"ware {wn}: class '{cls}' must be one of {', '.join(sorted(D['classes']))}")
            continue
        g = w.get("grade", 0)
        g = GRADES.index(g.strip().lower()) if isinstance(g, str) and g.strip().lower() in GRADES else \
            g if isinstance(g, int) and not isinstance(g, bool) and 0 <= g < len(GRADES) else 0
        q = w.get("qty", 1)
        q = max(1, min(D["max_stock"], q if isinstance(q, int) and not isinstance(q, bool) else 1))
        if wn.lower() not in seen:
            seen.add(wn.lower())
            wares.append((wn, cls, g, q))
    if not wares:
        errs.append("merchant: no wares")
    if errs:
        return errs
    rank = data.get("shrewdness", D["default_rank"])
    rank = max(0, min(D["max_rank"], rank if isinstance(rank, int) and not isinstance(rank, bool) else D["default_rank"]))
    mt = str(data.get("min_tier") or "").strip().lower()
    with save.tx():
        for t in ("ware", "haggle"):
            _x(save, f"DELETE FROM {t} WHERE merchant=?", (mid,))
        o = _q(save, "SELECT COALESCE(MAX(ord), -1) + 1 FROM merchant WHERE id<>?", (mid,))[0][0]
        _x(save, "INSERT OR REPLACE INTO merchant(id, ord, name, place, faction, rank, min_tier, day) "
                 "VALUES (?,?,?,?,?,?,?,?)", (mid, o, name, pid, str(data.get("faction") or "").strip(), rank,
                                              mt if mt in TIERS else D["default_min_tier"], _day(root, now)))
        for i, (wn, cls, g, q) in enumerate(wares):
            _x(save, "INSERT INTO ware(merchant, ord, name, class, grade, base, qty, max_qty) VALUES (?,?,?,?,?,?,?,?)",
               (mid, i, wn, cls, g, _base(save, pid, cls, g), q, q))
        _save_doc(save)
    return []


def _restock(save, m: dict, day: int) -> None:
    if day > m["day"]:
        _x(save, "UPDATE ware SET qty=MIN(max_qty, qty + ?) WHERE merchant=?", ((day - m["day"]) * D["restock_qty"], m["id"]))
        _x(save, "UPDATE merchant SET day=? WHERE id=?", (day, m["id"]))
        m["day"] = day


def stock(root, mid: str, now: int | None = None) -> list[dict]:
    """The merchant's wares after restocking to `now`: [{name, class, grade, qty, max_qty, base, floor, price}];
    price = the asking price (base x standing, floor-bound)."""
    save = _db(root)
    m = _merchant(save, mid) if save else None
    if not m:
        return []
    _restock(save, m, _day(root, now))
    v = standing(root, m["faction"])[0]
    fp = D["floor_base"] + D["floor_per_rank"] * m["rank"]
    from . import appearance, fame   # appearance-dress.md: the look here moves the asking price a few %;
    lc = D["look_fame_cap"]           # reputation-fame.md: a merchant who knows the name -10% (fame) / +10% (infamy)
    pct = max(-lc, min(lc, appearance.price_pct(root) + fame.recognition(root, "", mid)["price_pct"]))
    out = []
    for n, c, g, b, q, mx in _q(save, "SELECT name, class, grade, base, qty, max_qty FROM ware WHERE merchant=? "
                                      "ORDER BY ord", (mid,)):
        fl = max(1, b * fp // 100)
        out.append({"name": n, "class": c, "grade": GRADES[g], "qty": q, "max_qty": mx, "base": b, "floor": fl,
                    "price": max(fl, rep_price(b, v) * (100 + pct) // 100)})
    return out


def merchants_at(root, place: str) -> list[str]:
    """Merchant ids in the place's settlement (or at the place itself when it has none), in creation order."""
    save = _db(root)
    if save is None or not place:
        return []
    sid = _settlement(save, place)
    return [i for i, p in _q(save, "SELECT id, place FROM merchant ORDER BY ord") if _settlement(save, p) == sid]


def _open(root, mid: str, ware: str, now):
    """-> (save, merchant, ware row, error)."""
    save = _db(root)
    if save is None:
        return None, None, None, D["err_no_world"]
    m = _merchant(save, mid)
    if not m:
        return save, None, None, _fill(D["err_merchant"], {"id": mid})
    w = next((x for x in stock(root, mid, now) if x["name"].lower() == (ware or "").strip().lower()), None)
    v = {"name": m["name"], "ware": ware, "faction": m["faction"], "tier": standing(root, m["faction"])[1]}
    if not allowed(root, m["faction"], m["min_tier"]):
        return save, m, w, _fill(D["err_closed"], v)
    if w is None:
        return save, m, w, _fill(D["err_ware"], v)
    if w["qty"] < 1:
        return save, m, w, _fill(D["err_sold_out"], v)
    return save, m, w, ""


def _coin(save) -> str:
    return _template(save)["coin"]


# ---------------------------------------------------------------- haggling

def _mod(key: str, n: int, v: dict) -> dict:
    return {"key": key, "shift": n, "why": _fill(D["mod_why"][key], v)}


def haggle(root, mid: str, ware: str, seed: int | None = None, cursor: int | None = None,
           now: int | None = None) -> dict:
    """One haggle round. -> {merchant, ware, round, max_rounds, skill, rank, merchant_rank, mods, roll (pipeline
    outcome for diceledger.append), drawn, cursor (rng_cursor after), old, price, floor, closed, soured, ops (Records:
    the souring), practice (entries for practice.log), note} or {error}: nothing changed, no dice drawn."""
    now = clock.now(root) if now is None else now
    save, m, w, err = _open(root, mid, ware, now)
    if err:
        return {"error": err}
    day = _day(root, now)
    h = _q(save, "SELECT day, rounds, price, closed FROM haggle WHERE merchant=? AND ware=?", (mid, w["name"]))
    rounds, old, closed = (h[0][1], h[0][2], h[0][3]) if h and h[0][0] == day else (0, w["price"], 0)
    if closed or rounds >= D["max_rounds"]:
        return {"error": _fill(D["err_rounds"], {"name": m["name"], "ware": w["name"]})}
    hero = practice.hero_id(root)
    S = D["skills"]   # skill-ladder.md: the trade tag, else persuade; practice goes to the skill that rolled
    lt, lp = ladder.level(root, S["roll"]), ladder.level(root, S["fallback"])
    lv = lt if lt["rank"] >= lp["rank"] else lp
    skill, hr = lv["skill"] or S["practice"], lv["rank"]
    v, tr = standing(root, m["faction"])
    mods = []
    tm = skillfx.val(root, f"trade.tier_mods.{tr}", D["tier_mods"][tr])
    if m["faction"] and tm:
        mods.append(_mod("reputation", tm, {"faction": m["faction"], "tier": tr}))
    disp, ax = situation.disposition(situation.facts(root, 0), mid)
    if disp:
        mods.append(_mod("relationship", 1 if disp == "ally" else -1, {"name": m["name"], "disp": disp}))
    from . import appearance, fame   # reputation-fame.md / appearance-dress.md: renown and the look move the roll too
    r = fame.recognition(root, "", mid)
    fs = -fame.shift_for(r["kind"], r["tier"], r["recognised"], "haggle")
    if fs:
        mods.append(_mod("fame", fs, {"name": m["name"], "kind": r["kind"], "tier": r["tier"]}))
    try:
        f = appearance.fit(root)
    except Exception:   # noqa: BLE001 — a half-built save: the look stays neutral (as appearance.price_pct)
        f = None
    ds = -appearance.presence_shift(f, ["haggle"])
    if ds:
        mods.append(_mod("dress", ds, {"desc": appearance.desc(f["profile"]), "venue": f["label"]}))
    if w["qty"] <= D["scarce_at"]:
        mods.append(_mod("scarcity", -1, {}))
    part = clock.day_part(now, clock.calendar(root))
    if D["day_part_mods"].get(part):
        mods.append(_mod("time", D["day_part_mods"][part], {"part": part, "mood": D["time_mood"][part]}))
    if seed is None:
        from ..games import diceledger
        seed = diceledger.seed_of(root)
    if cursor is None:
        cursor = needs._int(needs._st(root).get("rng_cursor")) or 0
    roll = pipeline.roll_checks({"checks": [{
        "actor": hero, "action": f"haggle over {w['name']}", "stakes": "the price", "capability": hr,
        "situational": sum(x["shift"] for x in mods), "target": 0, "opposed_by": mid,
        "opp_capability": m["rank"], "opp_situational": 0}]}, seed, cursor)[0]
    cut = skillfx.val(root, "trade.cut_pct." + roll["degree"], D["cut_pct"][roll["degree"]])
    new = max(w["floor"], old - max(1, old * cut // 100)) if cut else old
    rounds += 1
    soured = roll["degree"] == "failure"
    closed = soured or rounds >= D["max_rounds"] or new <= w["floor"]
    _x(save, "INSERT OR REPLACE INTO haggle(merchant, ware, day, rounds, price, closed) VALUES (?,?,?,?,?,?)",
       (mid, w["name"], day, rounds, new, int(closed)))
    ops = []
    if soured:
        trust = max(-1.0, (ax or {}).get("trust", 0.0) - D["sour"])
        ops.append({"op": "row", "file": "RELATIONSHIPS.md", "values": {
            "source": mid, "target": D["hero_target"], "trust": f"{trust:.2f}"}, "why": "a failed haggle (trade, code)"})
    end = D["haggle_soured"] if soured else D["haggle_floor"] if new <= w["floor"] else \
        D["haggle_last"] if closed else ""
    if not closed and ladder.info_tier(root, S["info"]) >= 2:   # an Expert trader reads the merchant's floor
        end += _fill(D["haggle_info"], {"floor": w["floor"], "coin": _coin(save)})
    mtext = "; mods " + ", ".join(f"{x['why']} {x['shift']:+d}" for x in mods) if mods else ""
    note = _fill(D["haggle_note"], {"round": rounds, "max": D["max_rounds"], "name": m["name"], "ware": w["name"],
                                    "skill": skill, "hr": hr, "mr": m["rank"], "mods": mtext, "total": roll["total"],
                                    "opp": roll["opp_total"], "degree": roll["degree"], "old": old, "new": new,
                                    "coin": _coin(save), "end": end})
    drawn = pipeline.drawn([roll])
    return {"merchant": mid, "ware": w["name"], "round": rounds, "max_rounds": D["max_rounds"], "skill": skill,
            "rank": hr, "merchant_rank": m["rank"], "mods": mods, "roll": roll, "drawn": drawn,
            "cursor": cursor + drawn, "old": old, "price": new, "floor": w["floor"], "closed": closed,
            "soured": soured, "ops": ops,
            "practice": [{"actor": hero, "skill": skill, "minutes": D["practice_minutes"], "kind": "use"}],
            "note": note}


def apply_system(root, op: dict, now: int | None = None) -> dict:
    """skillfx.md must-fix 5: a skill use's price op {ware, merchant?, pct} (pct clamped by the skill's envelope;
    + = cheaper for the hero, - = dearer): today's price of the ware moves, kept like a haggled price (never under the
    floor; haggle rounds untouched). merchant default = the first one here selling it. -> {ops, note} / {error}."""
    now = clock.now(root) if now is None else now
    ware, mid = " ".join(str(op.get("ware") or op.get("name") or "").split()), str(op.get("merchant") or "").strip()
    if not mid and is_save(root):
        pid = world.find(root, world.here(needs._st(root).get("position", "")))
        mid = next((m for m in (merchants_at(root, pid) if pid else [])
                    if any(w["name"].lower() == ware.lower() for w in stock(root, m, now))), "")
    save, m, w, err = _open(root, mid, ware, now)
    if err:
        return {"error": err}
    pct = max(-99, min(99, skillfx.sys_n(op, "pct", "amount", default=0)))
    day = _day(root, now)
    h = _q(save, "SELECT day, rounds, price, closed FROM haggle WHERE merchant=? AND ware=?", (mid, w["name"]))
    rounds, old, closed = (h[0][1], h[0][2], h[0][3]) if h and h[0][0] == day else (0, w["price"], 0)
    new = max(w["floor"], old - old * pct // 100)
    _x(save, "INSERT OR REPLACE INTO haggle(merchant, ware, day, rounds, price, closed) VALUES (?,?,?,?,?,?)",
       (mid, w["name"], day, rounds, new, closed))
    return {"ops": [], "note": skillfx.sys_text("sys_price", {"name": m["name"], "ware": w["name"], "old": old,
                                                               "new": new, "coin": _coin(save)})}


def buy(root, mid: str, ware: str, qty: int = 1, now: int | None = None) -> dict:
    """Buy at today's haggled price (else the asking price). -> {merchant, ware, qty, price, total, coin, ops (Records:
    coins + item), note} or {error (+ short: the total when the purse is short)}: nothing changed. Stock drops and the haggle closes here (own tables)."""
    now = clock.now(root) if now is None else now
    save, m, w, err = _open(root, mid, ware, now)
    if err:
        return {"error": err}
    if not isinstance(qty, int) or isinstance(qty, bool) or not 1 <= qty <= w["qty"]:
        return {"error": _fill(D["err_qty"], {"left": w["qty"]})}
    h = _q(save, "SELECT day, price FROM haggle WHERE merchant=? AND ware=?", (mid, w["name"]))
    price = h[0][1] if h and h[0][0] == _day(root, now) else w["price"]
    total = price * qty
    key, have = needs._coins(needs._st(root))
    coin = key or _coin(save)
    if key and have is not None and have < total:
        return {"error": _fill(D["err_coins"], {"coin": coin, "total": total, "have": have}), "short": total}
    from ..power import learning
    word = learning.era(root)["manual"]   # a ware named like the era's learning item: the GM must register what it teaches
    learns = bool(word) and word in w["name"].lower()
    kind = D["learn_kind"] if learns else D["item_kinds"].get(w["class"], "misc")
    ops = ([{"op": "stat", "key": key, "delta": -total, "why": "bought (trade, code)"}] if key else []) + \
        [{"op": "item", "name": w["name"], "qty": qty, "new": True, "kind": kind, "why": "bought (trade, code)"}]
    with save.tx():
        _x(save, "UPDATE ware SET qty=qty-? WHERE merchant=? AND name=?", (qty, mid, w["name"]))
        _x(save, "DELETE FROM haggle WHERE merchant=? AND ware=?", (mid, w["name"]))
        _save_doc(save)
    return {"merchant": mid, "ware": w["name"], "qty": qty, "price": price, "total": total, "coin": key, "ops": ops,
            "note": _fill(D["buy_note"], {"qty": qty, "ware": w["name"], "name": m["name"], "total": total,
                                          "coin": coin, "price": price}) +
            (_fill(D["learn_note"], {"ware": w["name"], "word": word}) if learns else "")}


def sell(root, mid: str, item: str, qty: int = 1, now: int | None = None) -> dict:
    """Sell a carried item (code-priced): the merchant must be open to the hero and deal in the item's class (one of
    its wares' classes); offer = the merchant's floor for that class/grade x sell_pct. mid '' = the first merchant here
    who buys it. -> {merchant, item, qty, price, total, coin, ops (coins + item -qty), note} or {error}. A ware of the
    same name goes back on the shelf (up to its max)."""
    from ..items import loot
    now = clock.now(root) if now is None else now
    save = _db(root)
    if save is None:
        return {"error": D["err_no_world"]}
    name = " ".join(str(item or "").split())
    held = next((x for x in loot._carried(root) if x["item"].lower() == name.lower()), None)
    if held is None:
        return {"error": _fill(D["err_sell_none"], {"item": name})}
    if not isinstance(qty, int) or isinstance(qty, bool) or not 1 <= qty <= held["qty"]:
        return {"error": _fill(D["err_qty"], {"left": held["qty"]})}
    if not mid:
        pid = world.find(root, world.here(needs._st(root).get("position", "")))
        ms = merchants_at(root, pid) if pid else []
        mid = next((m for m in ms if "error" not in sell_offer(root, m, held, now)), ms[0] if ms else "")
        if not mid:
            return {"error": _fill(D["err_sell_nobody"], {"item": held["item"]})}
    o = sell_offer(root, mid, held, now)
    if "error" in o:
        return o
    m, total = o["m"], o["price"] * qty
    key, _ = needs._coins(needs._st(root))
    ops = ([{"op": "stat", "key": key, "delta": total, "why": "sold (trade, code)"}] if key else []) +         [{"op": "item", "name": held["item"], "qty": -qty, "why": "sold (trade, code)"}]
    with save.tx():
        _x(save, "UPDATE ware SET qty=MIN(max_qty, qty+?) WHERE merchant=? AND lower(name)=?", (qty, mid, held["item"].lower()))
        _save_doc(save)
    coin = key or _coin(save)
    return {"merchant": mid, "item": held["item"], "qty": qty, "price": o["price"], "total": total, "coin": key,
            "ops": ops, "note": _fill(D["sell_note"], {"qty": qty, "item": held["item"], "name": m["name"],
                                                       "total": total, "coin": coin, "price": o["price"]})}


def sell_offer(root, mid: str, held: dict, now: int | None = None) -> dict:
    """What `mid` pays for one of a carried item {item, kind}: -> {m, cls, grade, price} or {error}."""
    save = _db(root)
    m = _merchant(save, mid) if save else None
    if not m:
        return {"error": _fill(D["err_merchant"], {"id": mid})}
    v = {"name": m["name"], "ware": held["item"], "faction": m["faction"], "tier": standing(root, m["faction"])[1]}
    if not allowed(root, m["faction"], m["min_tier"]):
        return {"error": _fill(D["err_closed"], v)}
    wares = stock(root, mid, now)
    same = next((w for w in wares if w["name"].lower() == held["item"].lower()), None)
    seen = _q(save, "SELECT class FROM ware WHERE lower(name)=?", (held["item"].lower(),))   # a bought item sells at its ware class
    cls = same["class"] if same else seen[0][0] if seen else \
        (held.get("kind") if held.get("kind") in D["classes"] else D["default_class"])
    if not any(w["class"] == cls for w in wares):
        return {"error": _fill(D["err_sell_class"], dict(v, cls=cls))}
    g = GRADES.index(same["grade"]) if same else 0
    fl = max(1, _base(save, m["place"], cls, g) * (D["floor_base"] + D["floor_per_rank"] * m["rank"]) // 100)
    return {"m": m, "cls": cls, "grade": GRADES[g], "price": max(1, fl * D["sell_pct"] // 100)}


# ---------------------------------------------------------------- CODE FACTS

def facts_lines(root, now: int | None = None) -> str:
    """Standing per faction + the merchants in the hero's settlement with today's asking prices."""
    save = _db(root)
    if save is None:
        return ""
    lines = []
    rows = _q(save, "SELECT name, value FROM standing ORDER BY key")
    low = TIERS.index(D["default_min_tier"])
    if rows:
        lines.append(_fill(D["facts_standing"], {"list": "; ".join(_fill(D["facts_standing_item"], {
            "faction": n, "value": v, "tier": tier(v), "pct": _pct(v)}) + (D["facts_closed"] if TIERS.index(tier(v)) < low
                                                                           else "") for n, v in rows)}))
    pid = world.find(root, world.here(needs._st(root).get("position", "")))
    for mid in merchants_at(root, pid):
        m = _merchant(save, mid)
        place = (world._row(save, m["place"]) or {}).get("name", m["place"])
        v = {"name": m["name"], "id": mid, "place": place, "faction": m["faction"],
             "tier": standing(root, m["faction"])[1], "coin": _coin(save)}
        if not allowed(root, m["faction"], m["min_tier"]):
            lines.append(_fill(D["facts_merchant_closed"], v))
            continue
        v["wares"] = ", ".join(_fill(D["facts_ware"], {"name": w["name"], "price": w["price"],
                                                       "qty": f" x{w['qty']}" if w["qty"] else " sold out"})
                               for w in stock(root, mid, now))
        lines.append(_fill(D["facts_merchant"], v))
    return "\n".join(lines)


def price_lines(root, text: str, now: int | None = None) -> str:
    """CODE FACTS: today's price (haggled if haggled) of each ware the move text names, at the merchants here."""
    save = _db(root)
    low = " ".join(str(text or "").lower().split())
    if save is None or not low:
        return ""
    pid = world.find(root, world.here(needs._st(root).get("position", "")))
    out, shelf = [], []
    for mid in merchants_at(root, pid):
        m = _merchant(save, mid)
        if not allowed(root, m["faction"], m["min_tier"]):
            continue
        wares = []
        for w in stock(root, mid, now):
            h = _q(save, "SELECT day, price FROM haggle WHERE merchant=? AND ware=?", (mid, w["name"]))
            hag = bool(h) and h[0][0] == _day(root, now)
            price = h[0][1] if hag else w["price"]
            if w["qty"]:
                wares.append(f"{w['name']} {price}")
            if w["name"].lower() not in low:
                continue
            how = _fill(D["price_haggled"], {"ask": w["price"]}) if hag and price != w["price"] else ""
            out.append("- " + _fill(D["price_line"], {"ware": w["name"], "name": m["name"], "price": price, "coin": _coin(save),
                                                      "how": how}))
        if wares:
            shelf.append("- " + _fill(D["price_list"], {"name": m["name"], "coin": _coin(save), "wares": ", ".join(wares)}))
    # live 12-16: "browse his wares" names no ware and the GM made up 200 taels: a browse / haggle move gets the shelf
    if not out and set(re.findall(r"[a-z]+", low)) & set(D["browse_words"]):
        return "\n".join(shelf)
    return "\n".join(out)


# ---------------------------------------------------------------- self-check (parity vectors)

VEC = Path(__file__).parent.parent / "data" / "trade_vectors.json"


def _scenario(v: dict) -> dict:
    """Run the vectors' save scenario; returns what the Rust twin must reproduce."""
    from ..core import store
    sc, got = v["scenario"], {}
    with store.tempdir() as d:
        save = store.Save.open(Path(d) / "vale")
        root = save.root
        assert world.store_world(save, v["world"]) == []
        for name, text in sc["files"].items():
            (root / name).write_text(text, encoding="utf-8")
        t = sc["now"]
        got["add_bad"] = add_merchant(root, sc["bad_merchant"], t)
        got["add"] = [add_merchant(root, m, t) for m in sc["merchants"]]
        got["stock"] = stock(root, "npc:hilda", t)
        got["shift"] = [shift(root, f, r, t + i) for i, (f, r) in enumerate(sc["shifts"])]
        got["shift_next_day"] = shift(root, "Fenwick Traders", "grateful", t + 1440)
        got["stock_rep"] = stock(root, "npc:hilda", t + 1440)
        got["haggle"] = [haggle(root, "npc:hilda", w, sc["seed"], c, t + 1440 + 60 * h) for w, c, h in sc["haggles"]]
        got["buy"] = buy(root, "npc:hilda", "Lantern", 1, t + 1440 + 400)
        got["buy_broke"] = buy(root, "npc:hilda", "Longsword", 1, t + 1440 + 600)
        got["buy_closed"] = buy(root, "npc:grub", "Lockpicks", 1, t + 1440 + 600)
        got["sell"] = [sell(root, mid, it, q, t + 1440 + 700) for mid, it, q in sc["sells"]]
        got["restocked"] = stock(root, "npc:hilda", t + 4 * 1440)
        got["merchants_here"] = merchants_at(root, "loc:tankard")
        got["facts"] = facts_lines(root, t + 4 * 1440)
        got["price_lines"] = price_lines(root, "I want to haggle over the lantern and buy bread", t + 4 * 1440)
        got["price_browse"] = price_lines(root, "I browse her wares", t + 4 * 1440)   # no ware named: the shelf
        # TRADE.md round trip: the tables rebuilt from the .md copy (an import) trade the same
        with save.tx():
            _save_doc(save)
            for tb in ("standing", "merchant", "ware", "haggle"):
                save.con.execute(f"DROP TABLE {tb}")
        assert stock(root, "npc:hilda", t + 4 * 1440) == got["restocked"]
        assert facts_lines(root, t + 4 * 1440) == got["facts"]
        # rags + a rusty blade at the palace: the look moves the haggle roll (a `dress` mod), not just the price
        for name, text in sc["look_files"].items():
            (root / name).write_text(text, encoding="utf-8")
        got["haggle_look"] = haggle(root, "npc:hilda", "Bread", sc["seed"], 40, t + 5 * 1440)
        assert any(x["key"] == "dress" for x in got["haggle_look"]["mods"]), got["haggle_look"]
        save.close()
    return json.loads(json.dumps(got))


def check(regen: bool = False) -> None:
    v = json.loads(VEC.read_text(encoding="utf-8"))
    for val, want in v["tier"]:
        assert tier(val) == want, (val, tier(val))
    for base, val, want in v["rep_price"]:
        assert rep_price(base, val) == want, (base, val, rep_price(base, val))
    got = _scenario(v)
    if regen:
        v["want"] = got
        VEC.write_text(json.dumps(v, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print("trade vectors regenerated")
        return
    for k, w in v["want"].items():
        assert got[k] == w, (k, got[k], w)
    assert got["add_bad"] and all(e == [] for e in got["add"])
    assert all(x.get("error") for x in (got["buy_broke"], got["buy_closed"]))
    assert all(w["price"] >= w["floor"] for w in got["stock_rep"])
    print("trade check ok")


if __name__ == "__main__":
    check("--regen" in sys.argv)
