"""Housing (full property) + mounts / pets (docs/features/housing-mounts.md, Phase 3 wave 2).

The AI invents the home, its story, the staff's characters, the upgrades' names and the animals' personalities; code
keeps every number:
  - holdings: rent a room / house / manor, buy a house / manor, or buy land (a deed: use x acres = yield). Prices in
    era units (the cheapest meal) x settlement size, like trade.py. `settle` runs on the code clock: rent + staff wages
    charged per calendar day, income (land yield + income upgrades) paid per day; what can't be paid is owed: warned
    first, then after grace_days the consequences (evicted / staff leave / a boarded animal sold off).
  - stash (item slots per holding; Records item ops move items between the hero and the stash), upgrades (AI-named,
    small capped bonuses: rest quality, crafting, storage, income), staff (NPC ids with a daily wage).
  - animals: own any number; ONE active mount + ONE active pet/familiar travel with the hero (outside party's cap),
    the rest kept at a holding's stable or boarded at a settlement (a daily fee). Mount = travel speed % + carry
    (`travel_mod`, for the travel track); pet = +1 to checks of its terms, maybe keeps watch (`pet_perk`).
  - limits: the AI declares them (no horses on this island, max 1 familiar), code stores + enforces them.
Every money move is a Records op the caller commits with the turn; the module writes its own tables right away (like
trade.buy): call it inside the turn transaction. Own tables (ensure_schema) in game.db. Tuning + text:
data/housing.json. Twin: rust/src/world/housing.rs (data/housing_vectors.json). Self-check: `python -m rpgtui.world.housing`
(--regen rewrites `want`).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from ..items import charsheet
from ..core import clock
from ..power import ladder, skillfx
from . import needs, world
from ..core.store import is_save

D = json.loads((Path(__file__).parent.parent / "data" / "housing.json").read_text(encoding="utf-8"))
NPC = re.compile(r"npc:[a-z0-9][a-z0-9_-]*")
SCHEMA = (
    "CREATE TABLE IF NOT EXISTS holding (id TEXT PRIMARY KEY, ord INTEGER, name TEXT, place TEXT, kind TEXT, "
    "tenure TEXT, land_use TEXT, acres INTEGER, status TEXT, day INTEGER, owed INTEGER, warned INTEGER, note TEXT)",
    "CREATE TABLE IF NOT EXISTS upgrade (holding TEXT, ord INTEGER, name TEXT, kind TEXT, PRIMARY KEY (holding, name))",
    "CREATE TABLE IF NOT EXISTS staff (holding TEXT, ord INTEGER, npc TEXT, name TEXT, role TEXT, tier TEXT, "
    "PRIMARY KEY (holding, npc))",
    "CREATE TABLE IF NOT EXISTS stash (holding TEXT, ord INTEGER, item TEXT, kind TEXT, qty INTEGER, "
    "PRIMARY KEY (holding, item))",
    "CREATE TABLE IF NOT EXISTS animal (id TEXT PRIMARY KEY, ord INTEGER, name TEXT, kind TEXT, class TEXT, "
    "species TEXT, personality TEXT, kept TEXT, active INTEGER, day INTEGER, owed INTEGER, warned INTEGER)",
    "CREATE TABLE IF NOT EXISTS animal_limit (kind TEXT, species TEXT, place TEXT, cap INTEGER, why TEXT, "
    "PRIMARY KEY (kind, species, place))",
)
H_COLS = ("id", "name", "place", "kind", "tenure", "land_use", "acres", "status", "day", "owed", "warned", "note")
A_COLS = ("id", "name", "kind", "class", "species", "personality", "kept", "active", "day", "owed", "warned")
DOC = "HOUSING.md"   # the tables' .md copy (phase3-wave2-integration.md), one "## <table>" section each
MIRROR = {"holding": ("ord",) + H_COLS, "upgrade": ("holding", "ord", "name", "kind"),
          "staff": ("holding", "ord", "npc", "name", "role", "tier"), "stash": ("holding", "ord", "item", "kind", "qty"),
          "animal": ("ord",) + A_COLS, "animal_limit": ("kind", "species", "place", "cap", "why")}
INTS = {"ord", "acres", "day", "owed", "warned", "qty", "active", "cap"}


def ensure_schema(con) -> None:
    """The housing tables (one execute each: executescript would COMMIT an open turn transaction). A save without them
    (new, or just imported from .md) fills them from HOUSING.md."""
    if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='animal_limit'").fetchone():
        return
    for s in SCHEMA:
        con.execute(s)
    r = con.execute("SELECT body FROM doc WHERE path=?", (DOC,)).fetchone()
    sec = ""
    for line in (bytes(r[0]).decode("utf-8", errors="replace") if r else "").split("\n"):
        if line.startswith("## "):
            sec = line[3:].strip()
            continue
        cols, c = MIRROR.get(sec), [x.strip() for x in line.strip().strip("|").split("|")]
        if not cols or not line.startswith("|") or len(c) != len(cols) or c == list(cols) or all(set(x) <= {"-"} for x in c):
            continue
        con.execute(f"INSERT OR REPLACE INTO {sec}({', '.join(cols)}) VALUES ({', '.join('?' * len(c))})",
                    [(int(x) if x.lstrip("-").isdigit() else 0) if k in INTS else x for k, x in zip(cols, c)])


def _save_doc(save) -> None:
    """Rewrite HOUSING.md from the tables (inside the caller's lock / transaction)."""
    cell = lambda x: "" if x is None else " ".join(str(x).split()).replace("|", "/")   # noqa: E731
    out = D["doc_head"]
    for t, cols in MIRROR.items():
        out += (f"\n## {t}\n\n| {' | '.join(cols)} |\n|{'---|' * len(cols)}\n" + "".join(
            "| " + " | ".join(cell(x) for x in r) + " |\n"
            for r in save.con.execute(f"SELECT {', '.join(cols)} FROM {t} ORDER BY {cols[0]}, {cols[1]}")))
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
    """Every housing write goes through here, so HOUSING.md follows each one.
    ponytail: the whole doc per statement (a settle with many holdings rewrites it a few times); batch if it costs."""
    with save.lock:
        save.con.execute(sql, args)
        _save_doc(save)


def _day(root, now: int | None) -> int:
    return (clock.now(root) if now is None else now) // clock.day_minutes(clock.calendar(root))


def _template(save) -> dict:
    try:
        return world.template(save.meta("world_era") or world.D["default"])
    except KeyError:
        return world.template(world.D["default"])


def _int(v):
    return v if isinstance(v, int) and not isinstance(v, bool) else None


def _str(v) -> str:
    return v.strip() if isinstance(v, str) else ""


def _chain(save, pid: str) -> list[dict]:
    return world._chain_rows(save, pid) if pid else []


def _settlement(save, pid: str) -> str:
    return next((r["id"] for r in _chain(save, pid) if r["level"] == "settlement"), pid)


def _coins(save, pid: str, units: int) -> int:
    """units -> coins at the place's settlement (era meal unit x size %); 0 stays 0."""
    if units <= 0:
        return 0
    t = _template(save)
    unit = (t["services"].get("meal") or {"tiers": [["", 1]]})["tiers"][0][1]
    size = (world._row(save, _settlement(save, pid)) or {}).get("size", "")
    pct = next((s[1] for s in t["sizes"] if s[0] == size), 100)
    return max(1, (unit * units * pct + 50) // 100)


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "x"


def _new_id(save, table: str, prefix: str, name: str) -> str:
    base = prefix + _slug(name)
    i, out = 2, base
    while _q(save, f"SELECT 1 FROM {table} WHERE id=?", (out,)):
        out, i = f"{base}-{i}", i + 1
    return out


def _next_ord(save, table: str, where: str = "", args=()) -> int:
    return _q(save, f"SELECT COALESCE(MAX(ord), -1) + 1 FROM {table}{where}", args)[0][0]


def _hero_chain(root, save) -> list[str]:
    pid = world.find(root, world.here(needs._st(root).get("position", "")))
    return [r["id"] for r in _chain(save, pid)]


def _money(root, save) -> tuple[str, int | None, str]:
    """(coin resource key or '', amount carried, coin word for notes)."""
    key, have = needs._coins(needs._st(root))
    return key, have, key or _template(save)["coin"]


def _op(key: str, coin: str, delta: int) -> dict:
    op = {"op": "stat", "key": key or coin, "delta": delta, "why": D["why"]}
    if not key:
        op["new"] = True
    return op


def _pay(root, save, total: int) -> tuple[list, str, str]:
    """-> (ops, coin word, error) for spending `total` coins now."""
    key, have, coin = _money(root, save)
    if not key:
        return [], coin, D["err_no_money"]
    if have is not None and have < total:
        return [], coin, _fill(D["err_coins"], {"coin": coin, "total": total, "have": have})
    return ([_op(key, coin, -total)] if total else []), coin, ""


def _qty(n) -> int | None:
    n = _int(n)
    return n if n is not None and n >= 1 else None


# ---------------------------------------------------------------- holdings

def _holding(save, hid: str) -> dict | None:
    r = _q(save, f"SELECT {', '.join(H_COLS)} FROM holding WHERE id=?", (hid,))
    return dict(zip(H_COLS, r[0])) if r else None


def _holdings(save) -> list[dict]:
    return [dict(zip(H_COLS, r)) for r in _q(save, f"SELECT {', '.join(H_COLS)} FROM holding ORDER BY ord")]


def _bonus(save, hid: str, kind: str) -> int:
    n = _q(save, "SELECT COUNT(*) FROM upgrade WHERE holding=? AND kind=?", (hid, kind))[0][0]
    u = D["upgrades"][kind]
    return min(u["cap"], n * u["bonus"])


def _units(kind: str, tenure: str, use: str, acres: int) -> tuple[int, int, int]:
    """(rent units a day, price units, yield units a day) of a holding's terms."""
    k = D["kinds"][kind]
    y = D["uses"].get(use, 0) * acres if kind == "land" else 0
    price = y * D["payback_days"] if kind == "land" else k["buy"]
    return (k["rent"] if tenure == "rent" else 0), price, y


def _rates(save, h: dict) -> tuple[int, int, int]:
    """(rent, wages, income) coins a day; nothing while evicted."""
    if h["status"] != "active":
        return 0, 0, 0
    rent, _, y = _units(h["kind"], h["tenure"], h["land_use"], h["acres"])
    rent = skillfx.val(save.root, f"housing.kinds.{h['kind']}.rent", rent) if rent else 0
    wages = sum(_coins(save, h["place"], skillfx.val(save.root, f"housing.wages.{t}", D["wages"][t])) for (t,) in
                _q(save, "SELECT tier FROM staff WHERE holding=?", (h["id"],)))
    return _coins(save, h["place"], rent), wages, _coins(save, h["place"], y + _bonus(save, h["id"], "income"))


def _cap(save, h: dict) -> int:
    return skillfx.val(save.root, f"housing.kinds.{h['kind']}.stash", D["kinds"][h["kind"]]["stash"]) + _bonus(save, h["id"], "storage")


def _used(save, hid: str) -> int:
    return _q(save, "SELECT COALESCE(SUM(qty), 0) FROM stash WHERE holding=?", (hid,))[0][0]


def _terms(root, save, data) -> tuple[dict, list[str]]:
    """Validate an AI holding {name, place, kind, tenure, use?, acres?, note?} -> (terms, errors)."""
    if not isinstance(data, dict):
        return {}, ["holding: expected a JSON object"]
    errs = []
    name, kind = _str(data.get("name")), _str(data.get("kind")).lower()
    tenure = _str(data.get("tenure")).lower() or "own"
    if not name:
        errs.append("holding: no name")
    pid = world.find(root, _str(data.get("place")))
    if not pid:
        errs.append(f"holding: unknown place '{_str(data.get('place'))}'")
    if kind not in D["kinds"]:
        errs.append(f"holding: kind '{kind}' must be one of {', '.join(sorted(D['kinds']))}")
        return {}, errs
    if tenure not in ("rent", "own"):
        errs.append("holding: tenure must be rent or own")
    use, acres = "", 0
    if kind == "land":
        use, acres = _str(data.get("use")).lower(), _int(data.get("acres", 1))
        if use not in D["uses"]:
            errs.append(f"land: use '{use}' must be one of {', '.join(sorted(D['uses']))}")
        if acres is None or not 1 <= acres <= D["max_acres"]:
            errs.append(f"land: acres must be 1..{D['max_acres']}")
        if tenure == "rent":
            errs.append("land: deeds are bought, not rented")
    elif tenure == "rent" and not D["kinds"][kind]["rent"]:
        errs.append(f"a {kind} can't be rented")
    elif tenure == "own" and not D["kinds"][kind]["buy"]:
        errs.append(f"a {kind} can't be bought")
    return {"name": name, "place": pid, "kind": kind, "tenure": tenure, "land_use": use, "acres": acres or 0,
            "note": _str(data.get("note"))[:200]}, errs


def quote(root, data) -> dict:
    """What a holding would cost: {rent (a day), upfront (paid now), yield (a day), coin} or {error}."""
    save = _db(root)
    if save is None:
        return {"error": D["err_no_world"]}
    t, errs = _terms(root, save, data)
    if errs:
        return {"error": "; ".join(errs)}
    rent, price, y = _units(t["kind"], t["tenure"], t["land_use"], t["acres"])
    rent = _coins(save, t["place"], rent)
    return {"rent": rent, "upfront": rent * D["rent_days"] if t["tenure"] == "rent" else _coins(save, t["place"], price),
            "yield": _coins(save, t["place"], y), "coin": _money(root, save)[2]}


def acquire(root, data, now: int | None = None) -> dict:
    """Rent / buy an AI-invented holding (a deed for land). -> {id, upfront, ops (Records: coins), note} or {error}."""
    q = quote(root, data)
    if "error" in q:
        return q
    save = _db(root)
    t = _terms(root, save, data)[0]
    ops, coin, err = _pay(root, save, q["upfront"])
    if err:
        return {"error": err}
    hid = _new_id(save, "holding", "home:", t["name"])
    with save.tx():
        _x(save, f"INSERT INTO holding(ord, {', '.join(H_COLS)}) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
           (_next_ord(save, "holding"), hid, t["name"], t["place"], t["kind"], t["tenure"], t["land_use"], t["acres"],
            "active", _day(root, now), -q["upfront"] if t["tenure"] == "rent" else 0, -1, t["note"]))
    paid = _fill(D["paid_rent"] if t["tenure"] == "rent" else D["paid_buy"],
                 {"total": q["upfront"], "coin": coin, "days": D["rent_days"], "rent": q["rent"]})
    return {"id": hid, "upfront": q["upfront"], "ops": ops, "note": _fill(D["acquire_note"], {
        "name": t["name"], "id": hid, "tenure": D["tenure_word"][t["tenure"]], "kind": t["kind"],
        "place": (world._row(save, t["place"]) or {}).get("name", t["place"]), "use": _use_text(t), "paid": paid})}


def _use_text(h: dict) -> str:
    return f" ({h['acres']} acres of {h['land_use']})" if h["kind"] == "land" else ""


def release(root, hid: str) -> dict:
    """Give a holding up: a lease ends (no refund), owned property sells back at sell_pct (upgrades not refunded).
    Debts must be paid and the stash + stable empty. -> {ops, note} or {error}. Call settle first."""
    save = _db(root)
    h = _holding(save, hid) if save else None
    if not h:
        return {"error": D["err_no_world"] if save is None else _fill(D["err_holding"], {"id": hid})}
    coin = _money(root, save)[2]
    if h["owed"] > 0:
        return {"error": _fill(D["err_debt"], {"name": h["name"], "owed": h["owed"], "coin": coin})}
    if _used(save, hid) or _q(save, "SELECT 1 FROM animal WHERE kept=?", (hid,)):
        return {"error": _fill(D["err_not_empty"], {"name": h["name"]})}
    ops, refund = [], ""
    if h["tenure"] == "own":
        total = _coins(save, h["place"], _units(h["kind"], "own", h["land_use"], h["acres"])[1]) * D["sell_pct"] // 100
        key = _money(root, save)[0]
        ops, refund = [_op(key, coin, total)], _fill(D["refund_note"], {"total": total, "coin": coin})
    with save.tx():
        for t in ("upgrade", "staff", "stash"):
            _x(save, f"DELETE FROM {t} WHERE holding=?", (hid,))
        _x(save, "DELETE FROM holding WHERE id=?", (hid,))
    return {"ops": ops, "note": _fill(D["release_note"], {"name": h["name"], "id": hid, "refund": refund})}


def hire(root, hid: str, data) -> dict:
    """Hire an AI-invented NPC {npc, name, role, tier (menial / skilled / expert)}. -> {wage, note} or {error}."""
    save = _db(root)
    h = _holding(save, hid) if save else None
    if not h:
        return {"error": D["err_no_world"] if save is None else _fill(D["err_holding"], {"id": hid})}
    data = data if isinstance(data, dict) else {}
    npc, tier = _str(data.get("npc")), _str(data.get("tier")).lower() or "menial"
    name, role = _str(data.get("name")) or npc, _str(data.get("role"))[:60] or "servant"
    if not NPC.fullmatch(npc):
        return {"error": f"staff id '{npc}' must look like npc:name"}
    if tier not in D["wages"]:
        return {"error": f"staff tier '{tier}' must be one of {', '.join(sorted(D['wages']))}"}
    if h["status"] != "active":
        return {"error": _fill(D["err_not_active"], {"name": h["name"], "owed": h["owed"], "coin": _money(root, save)[2]})}
    cap = skillfx.val(root, f"housing.kinds.{h['kind']}.staff", D["kinds"][h["kind"]]["staff"])
    if not _q(save, "SELECT 1 FROM staff WHERE holding=? AND npc=?", (hid, npc)) and \
            _q(save, "SELECT COUNT(*) FROM staff WHERE holding=?", (hid,))[0][0] >= cap:
        return {"error": _fill(D["err_staff_cap"], {"name": h["name"], "n": cap})}
    o = _q(save, "SELECT ord FROM staff WHERE holding=? AND npc=?", (hid, npc))
    _x(save, "INSERT OR REPLACE INTO staff(holding, ord, npc, name, role, tier) VALUES (?,?,?,?,?,?)",
       (hid, o[0][0] if o else _next_ord(save, "staff", " WHERE holding=?", (hid,)), npc, name, role, tier))
    wage = _coins(save, h["place"], D["wages"][tier])
    return {"wage": wage, "note": _fill(D["hire_note"], {"name": name, "npc": npc, "home": h["name"], "role": role,
                                                         "tier": tier, "wage": wage, "coin": _money(root, save)[2]})}


def fire(root, hid: str, npc: str) -> dict:
    save = _db(root)
    h = _holding(save, hid) if save else None
    r = _q(save, "SELECT name FROM staff WHERE holding=? AND npc=?", (hid, npc)) if h else []
    if not r:
        return {"error": _fill(D["err_holding"], {"id": hid}) if not h else f"{npc} does not work at {h['name']}"}
    _x(save, "DELETE FROM staff WHERE holding=? AND npc=?", (hid, npc))
    return {"note": _fill(D["fire_note"], {"name": r[0][0], "npc": npc, "home": h["name"]})}


def upgrade(root, hid: str, data) -> dict:
    """Build an AI-named upgrade {name, kind (rest / craft / storage / income)} on owned property.
    -> {cost, bonus (the holding's new total for that kind), ops (Records: coins), note} or {error}."""
    save = _db(root)
    h = _holding(save, hid) if save else None
    if not h:
        return {"error": D["err_no_world"] if save is None else _fill(D["err_holding"], {"id": hid})}
    data = data if isinstance(data, dict) else {}
    name, kind = _str(data.get("name"))[:60], _str(data.get("kind")).lower()
    if not name:
        return {"error": "upgrade: no name"}
    if kind not in D["upgrades"]:
        return {"error": f"upgrade kind '{kind}' must be one of {', '.join(sorted(D['upgrades']))}"}
    coin = _money(root, save)[2]
    if h["tenure"] != "own":
        return {"error": _fill(D["err_owned_only"], {"name": h["name"]})}
    if h["status"] != "active":
        return {"error": _fill(D["err_not_active"], {"name": h["name"], "owed": h["owed"], "coin": coin})}
    n = _q(save, "SELECT COUNT(*) FROM upgrade WHERE holding=?", (hid,))[0][0]
    if _q(save, "SELECT 1 FROM upgrade WHERE holding=? AND lower(name)=?", (hid, name.lower())):
        return {"error": _fill(D["err_dup"], {"name": h["name"], "upgrade": name})}
    if n >= D["kinds"][h["kind"]]["upgrades"]:
        return {"error": _fill(D["err_slots"], {"name": h["name"], "n": n})}
    u = D["upgrades"][kind]
    if _bonus(save, hid, kind) >= u["cap"]:
        return {"error": _fill(D["err_capped"], {"name": h["name"], "kind": kind, "cap": u["cap"]})}
    cost = _coins(save, h["place"], u["cost"])
    ops, coin, err = _pay(root, save, cost)
    if err:
        return {"error": err}
    _x(save, "INSERT INTO upgrade(holding, ord, name, kind) VALUES (?,?,?,?)", (hid, n, name, kind))
    total = _bonus(save, hid, kind)
    return {"cost": cost, "bonus": total, "ops": ops, "note": _fill(D["upgrade_note"], {
        "home": h["name"], "name": name, "kind": kind, "bonus": u["bonus"], "total": total, "cost": cost, "coin": coin})}


# ---------------------------------------------------------------- stash + home here

def stash(root, hid: str) -> list[dict]:
    save = _db(root)
    return [{"item": i, "kind": k, "qty": q} for i, k, q in
            _q(save, "SELECT item, kind, qty FROM stash WHERE holding=? ORDER BY ord", (hid,))] if save else []


def _access(root, save, hid: str) -> tuple[dict | None, str]:
    """The holding if the hero can use it now: usable (active, or its debt paid) and the hero is there."""
    h = _holding(save, hid) if save else None
    if not h:
        return None, D["err_no_world"] if save is None else _fill(D["err_holding"], {"id": hid})
    if h["status"] != "active" and h["owed"] > 0:
        return None, _fill(D["err_not_active"], {"name": h["name"], "owed": h["owed"], "coin": _money(root, save)[2]})
    if h["place"] not in _hero_chain(root, save):
        return None, _fill(D["err_not_here"], {"name": h["name"]})
    return h, ""


def stash_put(root, hid: str, item: str, qty: int = 1) -> dict:
    """Store carried items at the holding. -> {ops (Records: item -qty), note} or {error}."""
    save = _db(root)
    h, err = _access(root, save, hid)
    if err:
        return {"error": err}
    n = _qty(qty)
    if n is None:
        return {"error": D["err_qty"]}
    it = next((x for x in charsheet.parse(root)["items"] if x["item"].lower() == (item or "").strip().lower()), None)
    if not it or it["qty"] < n:
        return {"error": _fill(D["err_not_carried"], {"qty": n, "item": item})}
    used, cap = _used(save, hid), _cap(save, h)
    if used + n > cap:
        return {"error": _fill(D["err_stash_full"], {"name": h["name"], "left": max(0, cap - used)})}
    r = _q(save, "SELECT ord, qty FROM stash WHERE holding=? AND lower(item)=?", (hid, it["item"].lower()))
    _x(save, "INSERT OR REPLACE INTO stash(holding, ord, item, kind, qty) VALUES (?,?,?,?,?)",
       (hid, r[0][0] if r else _next_ord(save, "stash", " WHERE holding=?", (hid,)), it["item"], it["kind"],
        (r[0][1] if r else 0) + n))
    return {"ops": [{"op": "item", "name": it["item"], "qty": -n, "why": D["why"]}],
            "note": _fill(D["stash_put_note"], {"qty": n, "item": it["item"], "home": h["name"], "used": used + n,
                                                "cap": cap})}


def stash_take(root, hid: str, item: str, qty: int = 1) -> dict:
    """Take stored items back. -> {ops (Records: item +qty), note} or {error}."""
    save = _db(root)
    h, err = _access(root, save, hid)
    if err:
        return {"error": err}
    n = _qty(qty)
    if n is None:
        return {"error": D["err_qty"]}
    r = _q(save, "SELECT item, kind, qty FROM stash WHERE holding=? AND lower(item)=?", (hid, (item or "").strip().lower()))
    if not r or r[0][2] < n:
        return {"error": _fill(D["err_not_stored"], {"name": h["name"], "qty": n, "item": item})}
    name, kind, have = r[0]
    if have == n:
        _x(save, "DELETE FROM stash WHERE holding=? AND item=?", (hid, name))
    else:
        _x(save, "UPDATE stash SET qty=? WHERE holding=? AND item=?", (have - n, hid, name))
    return {"ops": [{"op": "item", "name": name, "qty": n, "new": True, "kind": kind, "why": D["why"]}],
            "note": _fill(D["stash_take_note"], {"qty": n, "item": name, "home": h["name"], "used": _used(save, hid),
                                                 "cap": _cap(save, h)})}


def home_here(root) -> str:
    """The id of the hero's usable home (room / house / manor) at the hero's place (the nearest up the tree), or ''."""
    save = _db(root)
    if save is None:
        return ""
    chain = _hero_chain(root, save)
    best = [(chain.index(h["place"]), h["id"]) for h in _holdings(save) if h["place"] in chain
            and D["kinds"][h["kind"]]["home"] and h["status"] == "active"]
    return min(best)[1] if best else ""


def apply_system(root, op: dict) -> dict:
    """skillfx.md must-fix 5: a skill use's home op {delta, holding?} (delta clamped by the skill's envelope): what the
    holding owes (rent / wages, in coins) moves by delta (- = forgiven / paid by favour, never below 0). holding
    default = the hero's home here. -> {ops, note} / {story} (no delta) / {error}."""
    d = skillfx.sys_n(op, "delta", "amount", "owed", default=0)
    if not d:
        return {"story": True}
    save = _db(root)
    hid = str(op.get("holding") or "").strip() or home_here(root)
    h = _holding(save, hid) if save and hid else None
    if not h:
        return {"error": D["err_no_world"] if save is None else _fill(skillfx.T["sys_no_home"], {})}
    owed = max(0, h["owed"] + d)
    with save.tx():
        _x(save, "UPDATE holding SET owed=? WHERE id=?", (owed, hid))
        _save_doc(save)
    return {"ops": [], "note": _fill(skillfx.T["sys_owed"], {"name": h["name"], "old": h["owed"], "new": owed})}


def rest_bonus(root) -> int:
    """Rest quality steps from the home here (needs.sleep adds it at home), capped."""
    hid = home_here(root)
    return _bonus(_db(root), hid, "rest") if hid else 0


def craft_bonus(root) -> int:
    """Crafting check bonus from the home here (workshop upgrades), capped."""
    hid = home_here(root)
    return _bonus(_db(root), hid, "craft") if hid else 0


# ---------------------------------------------------------------- the code clock

def settle(root, now: int | None = None) -> dict:
    """Run rent, wages, income and boarding fees up to `now` (calendar days since each was last settled). Each
    holding's income pays its own bills first, the rest goes to the hero; then debts are paid from the coins in order.
    -> {ops (Records: one coins op), evicted [holding ids], left [npc ids], sold [animal ids], notes, note}.
    Call once per turn (after the clock moved) inside the turn transaction."""
    save = _db(root)
    if save is None:
        return {"error": D["err_no_world"]}
    day, grace = _day(root, now), D["grace_days"]
    key, have, coin = _money(root, save)
    have, delta = have or 0, 0
    out = {"evicted": [], "left": [], "sold": [], "notes": []}
    todo = []   # [holding or animal, owed, income left over, (rent, wages, income), days]
    for h in _holdings(save):
        days = max(0, day - h["day"])
        rent, wages, income = r = _rates(save, h)
        owed = h["owed"] + days * (rent + wages)
        use = min(max(owed, 0), days * income)
        todo.append([h, owed - use, days * income - use, r, days])
        have, delta = have + days * income - use, delta + days * income - use
    homes = {h["id"] for h in _holdings(save)}
    for a in _animals(save):
        board = 0 if a["active"] or a["kept"] in homes else _coins(save, a["kept"], _class(a)["board"])
        todo.append([a, a["owed"] + max(0, day - a["day"]) * board, 0, None, 0])
    with save.tx():
        for row, owed, gain, r, days in todo:
            pay = min(max(owed, 0), max(have, 0))
            owed, have, delta = owed - pay, have - pay, delta - pay
            warned, status, gone = row["warned"], row.get("status", ""), False
            if r and days and status == "active" and any(r):
                out["notes"].append(_fill(D["settle_line"], {
                    "name": row["name"], "days": days, "rent": r[0], "wages": r[1], "income": r[2], "coin": coin,
                    "delta": f"{gain - pay:+d}", "owe": _fill(D["owe_note"], {"owed": owed}) if owed > 0 else ""}))
            what = (D["warn_rent" if row["tenure"] == "rent" else "warn_wages"] if r else
                    _fill(D["warn_board"], {"name": row["name"]}))
            if owed <= 0:
                warned = -1
            elif warned < 0:
                warned = day
                out["notes"].append(_fill(D["warn_note"], {"name": row["name"], "owed": owed, "coin": coin,
                                                           "grace": grace, "what": what}))
            elif day - warned >= grace and r is None:
                gone = True
                _x(save, "DELETE FROM animal WHERE id=?", (row["id"],))
                out["sold"].append(row["id"])
                out["notes"].append(_fill(D["sold_note"], {"name": row["name"]}))
            elif day - warned >= grace and status == "active":
                who = _q(save, "SELECT npc, name FROM staff WHERE holding=? ORDER BY ord", (row["id"],))
                _x(save, "DELETE FROM staff WHERE holding=?", (row["id"],))
                out["left"] += [n for n, _ in who]
                if row["tenure"] == "rent":
                    status = "evicted"
                    out["evicted"].append(row["id"])
                    out["notes"].append(_fill(D["evict_note"], {"name": row["name"], "owed": owed, "coin": coin}))
                else:   # owned: only wages were owed; the staff walk out and the debt goes with them
                    owed, warned = 0, -1
                    out["notes"].append(_fill(D["left_note"], {"name": row["name"],
                                                               "who": ", ".join(n for _, n in who) or "nobody"}))
            if r:
                _x(save, "UPDATE holding SET status=?, day=?, owed=?, warned=? WHERE id=?",
                   (status, day, owed, warned, row["id"]))
            elif not gone:
                _x(save, "UPDATE animal SET day=?, owed=?, warned=? WHERE id=?", (day, owed, warned, row["id"]))
    out["ops"] = [_op(key, coin, delta)] if delta else []
    out["note"] = "\n".join(out["notes"])
    return out


# ---------------------------------------------------------------- animals

def _animal(save, aid: str) -> dict | None:
    r = _q(save, f"SELECT {', '.join(A_COLS)} FROM animal WHERE id=?", (aid,))
    return dict(zip(A_COLS, r[0])) if r else None


def _animals(save) -> list[dict]:
    return [dict(zip(A_COLS, r)) for r in _q(save, f"SELECT {', '.join(A_COLS)} FROM animal ORDER BY ord")]


def _class(a: dict) -> dict:
    return D["mounts" if a["kind"] == "mount" else "pets"][a["class"]]


def _slot(kind: str) -> str:
    return "mount" if kind == "mount" else "pet"


def _match(lim: dict, a: dict) -> bool:
    return lim["kind"] in ("any", a["kind"]) and (not lim["species"] or lim["species"] in
                                                  (a["species"].lower(), a["class"].lower()))


def _limits(save) -> list[dict]:
    return [dict(zip(("kind", "species", "place", "cap", "why"), r)) for r in
            _q(save, "SELECT kind, species, place, cap, why FROM animal_limit ORDER BY kind, species, place")]


def _blocked(save, a: dict, chain: list[str]) -> str:
    """Why a place limit forbids using this animal where the hero is ('' = fine)."""
    return next((lim["why"] or _limit_text(save, lim) for lim in _limits(save)
                 if lim["place"] and lim["place"] in chain and lim["cap"] < 1 and _match(lim, a)), "")


def _limit_text(save, lim: dict) -> str:
    place = (world._row(save, lim["place"]) or {}).get("name", lim["place"]) if lim["place"] else ""
    return _fill(D["limit_text"], {"kind": lim["kind"], "species": f" {lim['species']}" if lim["species"] else "",
                                   "cap": lim["cap"], "place": f" in {place}" if place else ""})


def set_limit(root, data) -> dict:
    """Store an AI-declared limit {kind (mount / pet / familiar / any), species?, place?, max >= 0, why, lift?}.
    No place: the most the hero may own; with a place: such animals can't be used inside it. -> {note} or {error}."""
    save = _db(root)
    if save is None:
        return {"error": D["err_no_world"]}
    data = data if isinstance(data, dict) else {}
    kind, species = _str(data.get("kind")).lower() or "any", _str(data.get("species")).lower()
    if kind not in D["limit_kinds"]:
        return {"error": f"limit kind '{kind}' must be one of {', '.join(D['limit_kinds'])}"}
    place = ""
    if _str(data.get("place")):
        place = world.find(root, _str(data.get("place")))
        if not place:
            return {"error": f"limit: unknown place '{_str(data.get('place'))}'"}
    cap = _int(data.get("max", 0))
    if cap is None or cap < 0:
        return {"error": "limit: max must be a whole number >= 0"}
    lim = {"kind": kind, "species": species, "place": place, "cap": cap, "why": _str(data.get("why"))[:120]}
    if data.get("lift") is True:
        _x(save, "DELETE FROM animal_limit WHERE kind=? AND species=? AND place=?", (kind, species, place))
        return {"note": _fill(D["limit_lift"], {"text": _limit_text(save, lim)})}
    _x(save, "INSERT OR REPLACE INTO animal_limit(kind, species, place, cap, why) VALUES (?,?,?,?,?)",
       (kind, species, place, cap, lim["why"]))
    return {"note": _fill(D["limit_note"], {"text": _limit_text(save, lim)})}


def _where_text(save, a: dict, coin: str) -> str:
    if a["active"]:
        return D["where_active"]
    h = _holding(save, a["kept"])
    if h:
        return _fill(D["where_home"], {"home": h["name"]})
    return _fill(D["where_board"], {"place": (world._row(save, a["kept"]) or {}).get("name", a["kept"]),
                                    "board": _coins(save, a["kept"], _class(a)["board"]), "coin": coin})


def _stow(root, save, a: dict, chain: list[str], where: str = "") -> tuple[str, str]:
    """Where to keep an animal: `where` (a holding of the hero here), else the home here with room, else boarded at
    the hero's settlement. -> (kept, error)."""
    def room(h):
        if a["kind"] != "mount":
            return True
        n = _q(save, "SELECT COUNT(*) FROM animal WHERE kept=? AND kind='mount' AND id<>?", (h["id"], a["id"]))[0][0]
        return n < D["kinds"][h["kind"]]["stable"]
    if where:
        h = _holding(save, where)
        if not h or h["place"] not in chain or h["status"] != "active":
            return "", _fill(D["err_not_yours"] if not h else D["err_not_here"], {"name": h["name"] if h else where})
        if not room(h):
            return "", _fill(D["err_stable_full"], {"home": h["name"], "n": D["kinds"][h["kind"]]["stable"]})
        return h["id"], ""
    homes = sorted((chain.index(h["place"]), i, h["id"]) for i, h in enumerate(_holdings(save))
                   if h["place"] in chain and h["status"] == "active" and room(h))
    if homes:
        return homes[0][2], ""
    if not chain:
        return "", _fill(D["err_nowhere"], {"name": a["name"]})
    return _settlement(save, chain[0]), ""


def add_animal(root, data, buy: bool = False, now: int | None = None) -> dict:
    """The hero gains an AI-invented animal {name, kind (mount / pet / familiar), class, species?, personality?}.
    Owned-count limits are enforced; it travels with the hero if that slot is free (and no place limit forbids it),
    else it is kept at the home here / boarded here. buy=True charges its value. -> {id, active, kept, ops, note} or
    {error}."""
    save = _db(root)
    if save is None:
        return {"error": D["err_no_world"]}
    data = data if isinstance(data, dict) else {}
    a = {"name": _str(data.get("name"))[:60], "kind": _str(data.get("kind")).lower(), "class": _str(data.get("class")).lower(),
         "species": _str(data.get("species")).lower()[:40], "personality": _str(data.get("personality"))[:200]}
    if not a["name"]:
        return {"error": "animal: no name"}
    if a["kind"] not in D["animal_kinds"]:
        return {"error": f"animal kind '{a['kind']}' must be one of {', '.join(D['animal_kinds'])}"}
    classes = D["mounts" if a["kind"] == "mount" else "pets"]
    if a["class"] not in classes:
        return {"error": f"{a['kind']} class '{a['class']}' must be one of {', '.join(sorted(classes))}"}
    a["species"] = a["species"] or a["class"]
    owned = _animals(save)
    for lim in _limits(save):
        if not lim["place"] and _match(lim, a) and sum(_match(lim, x) for x in owned) + 1 > lim["cap"]:
            return {"error": _fill(D["err_limit"], {"text": _limit_text(save, lim), "why": lim["why"]})}
    a["id"] = _new_id(save, "animal", "animal:", a["name"])
    chain = _hero_chain(root, save)
    free = not any(x["active"] and _slot(x["kind"]) == _slot(a["kind"]) for x in owned)
    a["active"] = int(free and not _blocked(save, a, chain))
    a["kept"], err = ("", "") if a["active"] else _stow(root, save, a, chain)
    if err:
        return {"error": err}
    ops, paid = [], ""
    if buy:
        total = _coins(save, chain[0] if chain else "", classes[a["class"]]["value"])
        ops, coin, err = _pay(root, save, total)
        if err:
            return {"error": err}
        paid = _fill(D["animal_paid"], {"total": total, "coin": coin})
    _x(save, f"INSERT INTO animal(ord, {', '.join(A_COLS)}) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
       (_next_ord(save, "animal"), a["id"], a["name"], a["kind"], a["class"], a["species"], a["personality"],
        a["kept"], a["active"], _day(root, now), 0, -1))
    return {"id": a["id"], "active": bool(a["active"]), "kept": a["kept"], "ops": ops,
            "note": _fill(D["animal_note"], {"name": a["name"], "id": a["id"], "kind": a["kind"], "class": a["class"],
                                             "where": _where_text(save, a, _money(root, save)[2]), "paid": paid})}


def _usable(root, save, aid: str) -> tuple[dict | None, list[str], str]:
    a = _animal(save, aid) if save else None
    if not a:
        return None, [], D["err_no_world"] if save is None else _fill(D["err_animal"], {"id": aid})
    return a, _hero_chain(root, save), ""


def activate(root, aid: str, now: int | None = None) -> dict:
    """Bring a kept animal along (it must be where the hero is, its board paid, no place limit against it). The one
    in that slot swaps into its old spot. -> {note} or {error}."""
    save = _db(root)
    a, chain, err = _usable(root, save, aid)
    if err:
        return {"error": err}
    if a["active"]:
        return {"error": _fill(D["err_active"], {"name": a["name"]})}
    h = _holding(save, a["kept"])
    spot = h["place"] if h else a["kept"]
    if spot not in chain:
        return {"error": _fill(D["err_far"], {"name": a["name"],
                                              "where": _where_text(save, a, _money(root, save)[2])})}
    if a["owed"] > 0 or (h and h["status"] != "active" and h["owed"] > 0):
        owed = a["owed"] if a["owed"] > 0 else h["owed"]
        return {"error": _fill(D["err_not_active"], {"name": a["name"], "owed": owed, "coin": _money(root, save)[2]})}
    why = _blocked(save, a, chain)
    if why:
        return {"error": _fill(D["err_blocked"], {"name": a["name"], "why": why})}
    day = _day(root, now)
    old = next((x for x in _animals(save) if x["active"] and _slot(x["kind"]) == _slot(a["kind"])), None)
    with save.tx():
        if old:
            _x(save, "UPDATE animal SET active=0, kept=?, day=?, owed=0, warned=-1 WHERE id=?", (a["kept"], day, old["id"]))
        _x(save, "UPDATE animal SET active=1, kept='', day=?, owed=0, warned=-1 WHERE id=?", (day, aid))
    if not old:
        return {"note": _fill(D["keep_note"], {"name": a["name"], "where": D["where_active"]})}
    return {"note": _fill(D["swap_note"], {"name": a["name"], "old": old["name"],
                                           "where": _where_text(save, _animal(save, old["id"]),
                                                                _money(root, save)[2])})}


def keep(root, aid: str, where: str = "", now: int | None = None) -> dict:
    """Put the active animal away: at `where` (a holding of the hero here) or the home here, else boarded here."""
    save = _db(root)
    a, chain, err = _usable(root, save, aid)
    if err:
        return {"error": err}
    if not a["active"]:
        return {"error": _fill(D["err_far"], {"name": a["name"],
                                              "where": _where_text(save, a, _money(root, save)[2])})}
    kept, err = _stow(root, save, a, chain, where)
    if err:
        return {"error": err}
    _x(save, "UPDATE animal SET active=0, kept=?, day=?, owed=0, warned=-1 WHERE id=?", (kept, _day(root, now), aid))
    return {"note": _fill(D["keep_note"], {"name": a["name"],
                                           "where": _where_text(save, _animal(save, aid), _money(root, save)[2])})}


def remove_animal(root, aid: str) -> dict:
    """The animal is gone (sold, freed, died: the AI's story). -> {note} or {error}."""
    save = _db(root)
    a = _animal(save, aid) if save else None
    if not a:
        return {"error": D["err_no_world"] if save is None else _fill(D["err_animal"], {"id": aid})}
    _x(save, "DELETE FROM animal WHERE id=?", (aid,))
    return {"note": _fill(D["remove_note"], {"name": a["name"], "id": aid})}


def _active(root, save, slot: str) -> tuple[dict | None, str]:
    a = next((x for x in _animals(save) if x["active"] and _slot(x["kind"]) == slot), None) if save else None
    return a, _blocked(save, a, _hero_chain(root, save)) if a else ""


def travel_mod(root) -> dict:
    """For the travel track: {mount (id or ''), name, speed_pct (100 = on foot), carry, blocked (why, or '')}."""
    a, why = _active(root, _db(root), "mount")
    if not a or why:
        return {"mount": a["id"] if a else "", "name": a["name"] if a else "", "speed_pct": 100, "carry": 0,
                "blocked": why}
    c = _class(a)
    return {"mount": a["id"], "name": a["name"], "speed_pct": c["speed"], "carry": c["carry"], "blocked": ""}


def pet_perk(root, terms=()) -> dict:
    """The active pet / familiar's perk for one check with these skill terms: {pet, bonus, watch, blocked}."""
    a, why = _active(root, _db(root), "pet")
    if not a or why:
        return {"pet": a["id"] if a else "", "bonus": 0, "watch": False, "blocked": why}
    c = _class(a)
    tags = {ladder.canon(x) for x in c["terms"]} - {""}   # skill-ladder.md: a term counts by its tag too
    hit = any(str(t).strip().lower() in c["terms"] or ladder.canon(t) in tags for t in terms or ())
    return {"pet": a["id"], "bonus": D["pet_bonus"] if hit else 0, "watch": c["watch"], "blocked": ""}


# ---------------------------------------------------------------- CODE FACTS

def facts_lines(root, now: int | None = None) -> str:
    """Holdings (terms, stash, staff, upgrades, daily money, debts + warnings), the home here, animals, limits."""
    save = _db(root)
    if save is None:
        return ""
    coin, lines = _money(root, save)[2], []
    for h in _holdings(save):
        rent, wages, income = _rates(save, h)
        ups = ", ".join(f"{n} ({k} +{D['upgrades'][k]['bonus']})" for n, k in
                        _q(save, "SELECT name, kind FROM upgrade WHERE holding=? ORDER BY ord", (h["id"],))) or "none"
        staff = ", ".join(f"{n} ({i}, {r}, {t})" for i, n, r, t in
                          _q(save, "SELECT npc, name, role, tier FROM staff WHERE holding=? ORDER BY ord", (h["id"],)))
        owe = _fill(D["facts_owe"], {"owed": h["owed"], "coin": coin, "warned": h["warned"],
                                     "due": h["warned"] + D["grace_days"],
                                     "what": D["warn_rent" if h["tenure"] == "rent" else "warn_wages"]}) \
            if h["owed"] > 0 and h["status"] == "active" else ""
        lines.append(_fill(D["facts_holding"], {
            "name": h["name"], "id": h["id"], "tenure": D["tenure_word"][h["tenure"]], "kind": h["kind"],
            "place": (world._row(save, h["place"]) or {}).get("name", h["place"]), "use": _use_text(h),
            "status": "" if h["status"] == "active" else _fill(D["evicted_owing" if h["owed"] > 0 else "evicted_paid"],
                                                               {"owed": h["owed"], "coin": coin}),
            "used": _used(save, h["id"]), "cap": _cap(save, h),
            "staff": staff or "none", "ups": ups, "rent": rent, "wages": wages, "income": income, "coin": coin,
            "owe": owe}))
    hid = home_here(root)
    if hid:
        lines.append(_fill(D["facts_home"], {"name": _holding(save, hid)["name"], "rest": rest_bonus(root),
                                             "craft": craft_bonus(root)}))
    chain, items = _hero_chain(root, save), []
    for a in _animals(save):
        c, why = _class(a), _blocked(save, a, chain)
        if not a["active"]:
            state = _where_text(save, a, coin)
        elif why:
            state = _fill(D["facts_blocked"], {"why": why})
        elif a["kind"] == "mount":
            state = _fill(D["facts_mount"], {"speed": c["speed"], "carry": c["carry"]})
        else:
            state = _fill(D["facts_pet"], {"kind": a["kind"], "bonus": D["pet_bonus"], "terms": ", ".join(c["terms"]),
                                           "watch": D["facts_watch"] if c["watch"] else ""})
        items.append(f"{a['name']} ({a['id']}, {a['kind']}, {a['species']}): {state}")
    if items:
        lines.append(_fill(D["facts_animals"], {"list": "; ".join(items)}))
    lims = _limits(save)
    if lims:
        lines.append(_fill(D["facts_limits"], {"list": "; ".join(
            _limit_text(save, x) + (f" ({x['why']})" if x["why"] else "") for x in lims)}))
    return "\n".join(lines)


# ---------------------------------------------------------------- self-check (parity vectors)

VEC = Path(__file__).parent.parent / "data" / "housing_vectors.json"


def _scenario(v: dict) -> dict:
    """Run the vectors' steps on a fresh save; returns what the Rust twin must reproduce."""
    from ..core import store
    sc, got = v["scenario"], {}
    with store.tempdir() as d:
        save = store.Save.open(Path(d) / "vale")
        root = save.root
        assert world.store_world(save, v["world"]) == []
        for name, text in sc["files"].items():
            (root / name).write_text(text, encoding="utf-8")
        for i, s in enumerate(sc["steps"]):
            fn, a = s[0], s[1:]
            if fn == "state":   # set the hero's coins + position (Records would have applied the ops)
                (root / "STATE.md").write_text(_fill(sc["state"], {"coins": a[0], "position": a[1]}), encoding="utf-8")
                continue
            got[f"{i:02d} {fn}"] = {
                "quote": lambda: quote(root, a[0]),
                "acquire": lambda: acquire(root, a[0], a[1]),
                "release": lambda: release(root, a[0]),
                "hire": lambda: hire(root, a[0], a[1]),
                "fire": lambda: fire(root, a[0], a[1]),
                "upgrade": lambda: upgrade(root, a[0], a[1]),
                "stash_put": lambda: stash_put(root, a[0], a[1], a[2]),
                "stash_take": lambda: stash_take(root, a[0], a[1], a[2]),
                "stash": lambda: stash(root, a[0]),
                "home": lambda: [home_here(root), rest_bonus(root), craft_bonus(root)],
                "settle": lambda: settle(root, a[0]),
                "limit": lambda: set_limit(root, a[0]),
                "add_animal": lambda: add_animal(root, a[0], a[1], a[2]),
                "activate": lambda: activate(root, a[0], a[1]),
                "keep": lambda: keep(root, a[0], a[1], a[2]),
                "remove_animal": lambda: remove_animal(root, a[0]),
                "travel": lambda: travel_mod(root),
                "pet": lambda: pet_perk(root, a[0]),
                "facts": lambda: facts_lines(root, a[0]),
            }[fn]()
        save.close()
    return json.loads(json.dumps(got))


def check(regen: bool = False) -> None:
    v = json.loads(VEC.read_text(encoding="utf-8"))
    got = _scenario(v)
    if regen:
        v["want"] = got
        VEC.write_text(json.dumps(v, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print("housing vectors regenerated")
        return
    for k, w in v["want"].items():
        assert got.get(k) == w, (k, got.get(k), w)
    assert set(got) == set(v["want"]), set(got) ^ set(v["want"])
    print("housing check ok")


if __name__ == "__main__":
    check("--regen" in sys.argv)
