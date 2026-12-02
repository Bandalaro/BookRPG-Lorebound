"""Arena ladder + races (docs/features/arena-races.md, Phase 3 wave 3).

Combat stays an AI exchange: no tactical engine. Code keeps the numbers:
  - arena: the hero's rank (bouts won), AI-invented foes with a code-set tier + capability, bouts booked on the code
    clock (fee paid at booking, missed past a window), `pin` fixes the foe's capability in the turn plan's opposed
    checks, `score` reads the turn's rolled outcomes (pipeline) into points; first to to_win with a lead ends the
    bout: purse (Records coin op) + hooks (title on rank up -> loot.add_title, house reaction -> trade.shift).
  - races: foot or mount; the AI names the rivals, code rates them, computes exact fair odds, takes bets and runs
    legs x (2d6 + rating) on the seeded dice (pipeline Mulberry32 at the rng cursor). Payouts via Records ops.
Own tables (ensure_schema) in game.db + ARENA.md mirror. Tuning + text: data/arena.json.
Twin: rust/src/games/arena.rs (data/arena_vectors.json). Self-check: `python -m rpgtui.games.arena` (--regen rewrites `want`).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from ..core import clock, pipeline
from ..world import needs, world
from ..power import practice, skillfx
from ..power import ladder as _ladder
from ..core.store import is_save

D = json.loads((Path(__file__).parent.parent / "data" / "arena.json").read_text(encoding="utf-8"))
NPC = re.compile(r"npc:[a-z0-9][a-z0-9_-]*")
S = 1_000_000_000   # odds fixed point
SCHEMA = (
    "CREATE TABLE IF NOT EXISTS arena_foe (id TEXT PRIMARY KEY, ord INTEGER, name TEXT, style TEXT, house TEXT, "
    "tier INTEGER, wins INTEGER, losses INTEGER)",
    "CREATE TABLE IF NOT EXISTS arena_bout (id TEXT PRIMARY KEY, ord INTEGER, foe TEXT, tier INTEGER, fee INTEGER, "
    "purse INTEGER, at INTEGER, state TEXT, hero_pts INTEGER, foe_pts INTEGER)",
    "CREATE TABLE IF NOT EXISTS race (id TEXT PRIMARY KEY, ord INTEGER, name TEXT, kind TEXT, house TEXT, "
    "tier INTEGER, fee INTEGER, purse INTEGER, state TEXT, winner TEXT)",
    "CREATE TABLE IF NOT EXISTS race_runner (race TEXT, ord INTEGER, id TEXT, name TEXT, style TEXT, rating INTEGER, "
    "odds INTEGER, hero INTEGER, total INTEGER, place INTEGER, PRIMARY KEY (race, id))",
    "CREATE TABLE IF NOT EXISTS race_bet (race TEXT, ord INTEGER, runner TEXT, stake INTEGER, odds INTEGER, "
    "paid INTEGER, PRIMARY KEY (race, ord))",
)
DOC = "ARENA.md"
# (table, heading key, columns, integer column indexes, ORDER BY)
MIRROR = (("arena_foe", "doc_foes", ("id", "ord", "name", "style", "house", "tier", "wins", "losses"), (1, 5, 6, 7), "ord"),
          ("arena_bout", "doc_bouts", ("id", "ord", "foe", "tier", "fee", "purse", "at", "state", "hero_pts", "foe_pts"),
           (1, 3, 4, 5, 6, 8, 9), "ord"),
          ("race", "doc_races", ("id", "ord", "name", "kind", "house", "tier", "fee", "purse", "state", "winner"),
           (1, 5, 6, 7), "ord"),
          ("race_runner", "doc_runners", ("race", "ord", "id", "name", "style", "rating", "odds", "hero", "total", "place"),
           (1, 5, 6, 7, 8, 9), "race, ord"),
          ("race_bet", "doc_bets", ("race", "ord", "runner", "stake", "odds", "paid"), (1, 3, 4, 5), "race, ord"))
FOE = ("id", "ord", "name", "style", "house", "tier", "wins", "losses")
BOUT = ("id", "ord", "foe", "tier", "fee", "purse", "at", "state", "hero_pts", "foe_pts")
RACE = ("id", "ord", "name", "kind", "house", "tier", "fee", "purse", "state", "winner")
RUNNER = ("race", "ord", "id", "name", "style", "rating", "odds", "hero", "total", "place")


def ensure_schema(con) -> None:
    """The arena tables (one execute each: never COMMIT an open turn). A save without them fills them from ARENA.md."""
    if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='arena_foe'").fetchone():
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
    """Rewrite ARENA.md from the tables (inside the caller's transaction)."""
    cell = lambda x: "" if x is None else " ".join(str(x).split()).replace("|", "/")   # noqa: E731
    out = D["doc_head"]
    for t, head, cols, _, order in MIRROR:
        out += D[head] + "".join("| " + " | ".join(cell(x) for x in r) + " |\n" for r in
                                 save.con.execute(f"SELECT {', '.join(cols)} FROM {t} ORDER BY {order}"))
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


def _txt(v) -> str:
    s = " ".join(v.split()).replace("|", "/") if isinstance(v, str) else ""
    return s[:D["text_max"]].strip()


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def _int(v):
    return v if isinstance(v, int) and not isinstance(v, bool) else None


def _template(save) -> dict:
    try:
        return world.template(save.meta("world_era") or world.D["default"])
    except KeyError:
        return world.template(world.D["default"])


def _keep(save) -> int:
    """The era's cheapest lodging + meal: the money unit (= quests.day_keep)."""
    t = _template(save)["services"]
    return max(1, t["lodging"]["tiers"][0][1] + t["meal"]["tiers"][0][1])


def _coin(save) -> str:
    return _template(save)["coin"]


def _pay(root, save, total: int, why: str):
    """(ops, error) for the hero paying `total` (no money resource in STATE: free, like trade.buy)."""
    key, have = needs._coins(needs._st(root))
    if key and have is not None and have < total:
        return [], _fill(D["err_coins"], {"coin": key, "total": total, "have": have})
    return ([{"op": "stat", "key": key, "delta": -total, "why": why}] if key else []), ""


def _gain(root, total: int, why: str) -> dict:
    key = needs._coins(needs._st(root))[0]
    op = {"op": "stat", "key": key or D["coin_key"], "delta": total, "why": why}
    return op if key else {**op, "new": True}


def _rank(wins: int, at: list) -> int:
    return max(1, sum(wins >= t for t in at))


def _odds_text(o: int) -> str:
    return f"{o // 100}.{o % 100:02d}"


def _next_ord(save, table: str, where: str = "", args=()) -> int:
    return _q(save, f"SELECT COALESCE(MAX(ord), -1) + 1 FROM {table} {where}", args)[0][0]


# ---------------------------------------------------------------- arena ladder

def _record(save) -> tuple[int, int]:
    w = _q(save, "SELECT COUNT(*) FROM arena_bout WHERE state='won'")[0][0]
    return w, _q(save, "SELECT COUNT(*) FROM arena_bout WHERE state IN ('lost', 'forfeit')")[0][0]


def hero_rank(root) -> int:
    save = _db(root)
    return _rank(_record(save)[0], D["rank_at"]) if save else 1


def _foe(save, fid: str) -> dict | None:
    r = _q(save, f"SELECT {', '.join(FOE)} FROM arena_foe WHERE id=?", (fid,))
    return dict(zip(FOE, r[0])) if r else None


def _booked(save) -> dict | None:
    r = _q(save, f"SELECT {', '.join(BOUT)} FROM arena_bout WHERE state='scheduled' ORDER BY ord")
    return dict(zip(BOUT, r[0])) if r else None


def _live(b, now: int) -> bool:
    return bool(b) and b["at"] <= now and (b["hero_pts"] + b["foe_pts"] > 0 or now <= b["at"] + D["window_minutes"])


def add_foe(root, data) -> dict:
    """Store an AI-invented foe {id npc:.., name, style?, house? (the arena's patron faction), challenge? easy|even|
    challenge}; code sets the tier from the hero's rank. Re-adding an id keeps its record. -> {id, name, tier, cap,
    note} or {error}."""
    save = _db(root)
    if save is None:
        return {"error": D["err_no_world"]}
    data = data if isinstance(data, dict) else {}
    fid, name = str(data.get("id") or "").strip(), _txt(data.get("name"))
    errs = ([] if NPC.fullmatch(fid) else [_fill(D["err_foe_id"], {"id": fid})]) + ([] if name else [D["err_name"]])
    if errs:
        return {"error": "; ".join(errs)}
    tier = max(1, min(5, hero_rank(root) + D["challenge"].get(str(data.get("challenge") or "even").strip().lower(), 0)))
    old = _foe(save, fid)
    with save.tx():
        _x(save, f"INSERT OR REPLACE INTO arena_foe({', '.join(FOE)}) VALUES (?,?,?,?,?,?,?,?)",
           (fid, old["ord"] if old else _next_ord(save, "arena_foe"), name, _txt(data.get("style")),
            _txt(data.get("house")), tier, old["wins"] if old else 0, old["losses"] if old else 0))
        _save_doc(save)
    cap = D["foe_cap"][tier - 1]
    return {"id": fid, "name": name, "tier": tier, "cap": cap,
            "note": _fill(D["foe_note"], {"name": name, "id": fid, "tier": tier, "cap": cap})}


def book(root, fid: str, now: int | None = None) -> dict:
    """Book a bout vs `fid` at bout_hour on the first day at least lead_minutes ahead; the fee is paid now.
    -> {bout, foe, tier, at, when, fee, purse, ops, note} or {error}."""
    save = _db(root)
    if save is None:
        return {"error": D["err_no_world"]}
    f = _foe(save, fid)
    if not f:
        return {"error": _fill(D["err_foe"], {"id": fid})}
    b = _booked(save)
    if b:
        return {"error": _fill(D["err_booked"], {"bout": b["id"]})}
    ok = _ladder.allowed(root, D["skills"]["access"]["champion_tier"]) if f["tier"] >= len(D["foe_cap"]) else {"ok": True}
    if not ok["ok"]:   # skill-ladder.md access: the champion tier needs the bout tag at its rank
        return {"error": ok["reason"]}
    now = clock.now(root) if now is None else now
    cal = clock.calendar(root)
    dm = clock.day_minutes(cal)
    at = now // dm * dm + D["bout_hour"] * 60
    at += dm if at < now + D["lead_minutes"] else 0
    keep, tier = _keep(save), f["tier"]
    fee, purse = keep * skillfx.val(root, "arena.fee", D["fee"][tier - 1]), keep * skillfx.val(root, "arena.purse", D["purse"][tier - 1])
    ops, err = _pay(root, save, fee, "arena entry fee (arena, code)")
    if err:
        return {"error": err}
    o = _next_ord(save, "arena_bout")
    bid = f"bout:{o + 1}"
    with save.tx():
        _x(save, f"INSERT INTO arena_bout({', '.join(BOUT)}) VALUES (?,?,?,?,?,?,?,?,?,?)",
           (bid, o, fid, tier, fee, purse, at, "scheduled", 0, 0))
        _save_doc(save)
    when = clock.render(at, cal)
    return {"bout": bid, "foe": fid, "tier": tier, "at": at, "when": when, "fee": fee, "purse": purse, "ops": ops,
            "note": _fill(D["book_note"], {"bout": bid, "hero": practice.hero_id(root), "name": f["name"], "tier": tier,
                                           "when": when, "fee": fee, "purse": purse, "coin": _coin(save)})}


def tick(root, now: int | None = None) -> dict:
    """The clock: a booked bout never started past its window is missed (fee lost). -> {missed, note}."""
    save = _db(root)
    b = _booked(save) if save else None
    now = clock.now(root) if now is None and b else now
    if not b or b["hero_pts"] + b["foe_pts"] > 0 or now <= b["at"] + D["window_minutes"]:
        return {"missed": "", "note": ""}
    with save.tx():
        _x(save, "UPDATE arena_bout SET state='missed' WHERE id=?", (b["id"],))
        _save_doc(save)
    return {"missed": b["id"], "note": _fill(D["missed_note"], {"bout": b["id"], "name": _foe(save, b["foe"])["name"]})}


def pin(root, plan: dict, now: int | None = None) -> list[str]:
    """Fix the live foe's capability in the plan's opposed checks (in place). -> notes for the changed checks."""
    save = _db(root)
    b = _booked(save) if save else None
    now = clock.now(root) if now is None and b else now
    if not _live(b, now):
        return []
    cap, notes = D["foe_cap"][b["tier"] - 1], []
    for c in plan.get("checks") or []:
        if isinstance(c, dict) and c.get("opposed_by") == b["foe"] and c.get("opp_capability") != cap:
            notes.append(_fill(D["pin_note"], {"foe": b["foe"], "cap": cap, "was": c.get("opp_capability")}))
            c["opp_capability"] = cap
    return notes


def score(root, outcomes: list, now: int | None = None) -> dict:
    """Read the turn's rolled outcomes (pipeline.roll_checks) into the live bout's points. -> {bout, foe, exchanges,
    hero, foe_pts, ended, result (won|lost|''), ops (Records: the purse), hooks (title / reaction), note} or {error}."""
    save = _db(root)
    b = _booked(save) if save else None
    now = clock.now(root) if now is None and b else now
    if not _live(b, now):
        return {"error": D["err_no_bout"]}
    f = _foe(save, b["foe"])
    h, fp, items = b["hero_pts"], b["foe_pts"], []
    for o in outcomes:
        if max(h, fp) >= D["to_win"] and h != fp:
            break
        if o.get("opposed_by") != b["foe"] or o.get("degree") not in D["points"]:
            continue
        dh, df = (skillfx.val(root, "arena.points." + o["degree"], x) for x in D["points"][o["degree"]])
        df = D["crush_pts"] if o["degree"] == "failure" and o.get("margin", 0) <= D["crush_at"] else df
        h, fp = h + dh, fp + df
        items.append(_fill(D["score_item"], {"degree": o["degree"], "dh": dh, "df": df}))
    ended = max(h, fp) >= D["to_win"] and h != fp
    result = ("won" if h > fp else "lost") if ended else ""
    wins0, losses0 = _record(save)
    ops, hooks, end = [], [], ""
    with save.tx():
        _x(save, "UPDATE arena_bout SET hero_pts=?, foe_pts=?, state=? WHERE id=?",
           (h, fp, result or "scheduled", b["id"]))
        if ended:
            _x(save, f"UPDATE arena_foe SET {'losses=losses' if result == 'won' else 'wins=wins'} + 1 WHERE id=?", (f["id"],))
        _save_doc(save)
    v = {"purse": b["purse"], "coin": _coin(save), "wins": wins0 + (result == "won"),
         "losses": losses0 + (result == "lost")}
    if result == "won":
        ops.append(_gain(root, b["purse"], "arena purse (arena, code)"))
        if f["house"]:
            hooks.append({"op": "reaction", "faction": f["house"], "reaction": D["reaction"]})
        r0, r1 = _rank(wins0, D["rank_at"]), _rank(wins0 + 1, D["rank_at"])
        if r1 > r0:
            hooks.append({"op": "title", "title": D["ranks"][r1 - 1], "perk": D["title_perk"],
                          "reason": _fill(D["title_reason"], {"rank": D["ranks"][r1 - 1]})})
        end = _fill(D["won_end"], {**v, "rank": D["ranks"][r1 - 1]})
    elif result == "lost":
        end = _fill(D["lost_end"], v)
    return {"bout": b["id"], "foe": f["id"], "exchanges": len(items), "hero": h, "foe_pts": fp, "ended": ended,
            "result": result, "ops": ops, "hooks": hooks,
            "note": _fill(D["score_note"], {"bout": b["id"], "name": f["name"], "list": ", ".join(items) or "-",
                                            "h": h, "f": fp, "to_win": D["to_win"], "end": end})}


def apply_system(root, op: dict, now: int | None = None) -> dict:
    """skillfx.md must-fix 5: a skill use's arena op {delta} on the live bout (delta clamped by the skill's envelope,
    + = the hero's points, - = the foe's lose that many, never below 0; a bout is decided only by score()).
    -> {ops, note} / {story} (no delta) / {error} (no live bout)."""
    d = skillfx.sys_n(op, "delta", "amount", "points", default=0)
    if not d:
        return {"story": True}
    save = _db(root)
    b = _booked(save) if save else None
    if not _live(b, clock.now(root) if now is None else now):
        return {"error": D["err_no_bout"]}
    h, fp = (b["hero_pts"] + d, b["foe_pts"]) if d > 0 else (b["hero_pts"], max(0, b["foe_pts"] + d))
    h = max(b["hero_pts"], min(h, D["to_win"] - 1))   # a skill never wins the bout by itself
    with save.tx():
        _x(save, "UPDATE arena_bout SET hero_pts=?, foe_pts=? WHERE id=?", (h, fp, b["id"]))
        _save_doc(save)
    return {"ops": [], "note": _fill(skillfx.T["sys_points"], {"bout": b["id"], "h": h, "f": fp})}


def forfeit(root) -> dict:
    """Yield / withdraw from the booked bout: a loss, fee kept. -> {bout, note} or {error}."""
    save = _db(root)
    b = _booked(save) if save else None
    if not b:
        return {"error": D["err_no_booking"]}
    with save.tx():
        _x(save, "UPDATE arena_bout SET state='forfeit' WHERE id=?", (b["id"],))
        _x(save, "UPDATE arena_foe SET wins=wins + 1 WHERE id=?", (b["foe"],))
        _save_doc(save)
    return {"bout": b["id"], "note": _fill(D["forfeit_note"], {"bout": b["id"], "name": _foe(save, b["foe"])["name"]})}


def ladder(root) -> dict:
    """The /arena view: {rank, rank_name, wins, losses, next_at (0 = top), bout (booked row | None), foes [rows]}."""
    save = _db(root)
    if save is None:
        return {"error": D["err_no_world"]}
    w, lo = _record(save)
    r = _rank(w, D["rank_at"])
    return {"rank": r, "rank_name": D["ranks"][r - 1], "wins": w, "losses": lo,
            "next_at": D["rank_at"][r] if r < len(D["rank_at"]) else 0, "bout": _booked(save),
            "foes": [dict(zip(FOE, x)) for x in _q(save, f"SELECT {', '.join(FOE)} FROM arena_foe ORDER BY ord")]}


# ---------------------------------------------------------------- races

def race_rank(root) -> int:
    save = _db(root)
    return _rank(_q(save, "SELECT COUNT(*) FROM race_runner WHERE hero=1 AND place=1")[0][0], D["race_rank_at"]) \
        if save else 1


def _dist(legs: int) -> list[int]:
    """Ways to roll each sum of 2*legs d6 (index = sum)."""
    d = [1]
    for _ in range(2 * legs):
        n = [0] * (len(d) + 6)
        for s, c in enumerate(d):
            for f in range(1, 7):
                n[s + f] += c
        d = n
    return d


def odds(ratings: list[int], legs: int | None = None) -> list[int]:
    """Fair odds_x100 per runner: the exact chance of winning legs x (2d6 + rating), ties to the higher rating then
    the earlier runner, in S fixed point (integer floor at each step, same in rust)."""
    legs = legs or D["legs"]
    dist = _dist(legs)
    n, cum = 6 ** (2 * legs), []
    run = 0
    for c in dist:
        run += c
        cum.append(run)

    def le(j: int, t: int) -> int:   # outcomes with runner j's total <= t
        s = t - legs * ratings[j]
        return 0 if s < 0 else cum[min(s, len(cum) - 1)]

    out = []
    for i, ri in enumerate(ratings):
        p = 0
        for s, c in enumerate(dist):
            if not c:
                continue
            t, acc = s + legs * ri, c * S // n
            for j, rj in enumerate(ratings):
                if j != i:
                    acc = acc * le(j, t if (ri > rj or (ri == rj and i < j)) else t - 1) // n
            p += acc
        out.append(max(D["odds_min"], min(D["odds_max"], S * (100 - D["house_pct"]) // max(1, p))))
    return out


def _race(save, rid: str) -> dict | None:
    r = _q(save, f"SELECT {', '.join(RACE)} FROM race WHERE id=?", (rid,))
    return dict(zip(RACE, r[0])) if r else None


def _runners(save, rid: str) -> list[dict]:
    return [dict(zip(RUNNER, x)) for x in _q(save, f"SELECT {', '.join(RUNNER)} FROM race_runner WHERE race=? ORDER BY ord",
                                              (rid,))]


def _field_text(rs: list[dict]) -> str:
    return "; ".join(_fill(D["card_item"], {"name": r["name"], "rating": r["rating"], "odds": _odds_text(r["odds"])})
                     for r in rs)


def card(root, data, enter: bool = True, speed_pct: int = 100, mods: int = 0) -> dict:
    """Open a race from the AI's card {name, kind foot|mount, tier? 1-5, house?, rivals [{name, style?}]}. Code clamps
    the tier to the hero's race rank + 1, rates every runner, fixes the odds and (enter) charges the entry fee.
    speed_pct = housing.travel_mod(root)['speed_pct'] (a number: 100 = on foot); mods = the caller's harm / needs
    shift (-3..3). -> {race, name, kind, tier, legs, field [rows], fee, purse, ops, note} or {error}."""
    save = _db(root)
    if save is None:
        return {"error": D["err_no_world"]}
    op = _q(save, "SELECT id FROM race WHERE state='open'")
    if op:
        return {"error": _fill(D["err_race_open"], {"race": op[0][0]})}
    data = data if isinstance(data, dict) else {}
    kind, name = str(data.get("kind") or "").strip().lower(), _txt(data.get("name"))
    rivals = [(_txt(r.get("name")), _txt(r.get("style"))) for r in data.get("rivals") or [] if isinstance(r, dict)]
    rivals = [r for r in rivals if r[0]]
    errs = ([] if kind in D["skills"]["race"] else [D["err_kind"]]) + ([] if name else [D["err_name"]]) + \
        ([] if D["min_rivals"] <= len(rivals) <= D["max_rivals"] else
         [_fill(D["err_rivals"], {"min": D["min_rivals"], "max": D["max_rivals"]})])
    if enter and kind == "mount" and speed_pct <= 100:
        errs.append(D["err_no_mount"])
    if errs:
        return {"error": "; ".join(errs)}
    tier = max(1, min(_int(data.get("tier")) or 1, race_rank(root) + 1, 5))
    keep, hero = _keep(save), practice.hero_id(root)
    fee, purse = keep * D["race_fee"][tier - 1], keep * D["race_purse"][tier - 1]
    ops, err = _pay(root, save, fee, "race entry fee (arena, code)") if enter else ([], "")
    if err:
        return {"error": err}
    o = _next_ord(save, "race")
    rid = f"race:{o + 1}"
    field = []
    if enter:
        bonus = max(0, min(D["mount_max"], (speed_pct - 100) // D["mount_step"])) if kind == "mount" else 0
        r = _ladder.level(root, D["skills"]["race"][kind])["rank"] + bonus + max(-3, min(3, mods))   # skill-ladder.md
        field.append({"id": hero, "name": hero, "style": "", "rating": max(0, r), "hero": 1})
    seen = set()
    for nm, st in rivals:
        base = "rival:" + (_slug(nm) or "x")
        rv, k = base, 2
        while rv in seen:
            rv, k = f"{base}-{k}", k + 1
        seen.add(rv)
        r = D["tier_rating"][tier - 1] + pipeline.seed_from(f"{rid}|{nm}") % 3 - 1
        field.append({"id": rv, "name": nm, "style": st, "rating": max(0, r), "hero": 0})
    for r, x in zip(field, odds([r["rating"] for r in field])):
        r["odds"] = x
    with save.tx():
        _x(save, f"INSERT INTO race({', '.join(RACE)}) VALUES (?,?,?,?,?,?,?,?,?,?)",
           (rid, o, name, kind, _txt(data.get("house")), tier, fee if enter else 0, purse, "open", ""))
        for i, r in enumerate(field):
            _x(save, f"INSERT INTO race_runner({', '.join(RUNNER)}) VALUES (?,?,?,?,?,?,?,?,?,?)",
               (rid, i, r["id"], r["name"], r["style"], r["rating"], r["odds"], r["hero"], 0, 0))
        _save_doc(save)
    rs = _runners(save, rid)
    entry = _fill(D["entry_note"], {"hero": hero, "fee": fee, "purse": purse, "coin": _coin(save)}) if enter else ""
    return {"race": rid, "name": name, "kind": kind, "tier": tier, "legs": D["legs"], "field": rs,
            "fee": fee if enter else 0, "purse": purse, "ops": ops,
            "note": _fill(D["card_note"], {"race": rid, "name": name, "kind": kind, "tier": tier, "legs": D["legs"],
                                           "field": _field_text(rs), "entry": entry})}


def _open_race(save, rid: str):
    r = _race(save, rid)
    return r if r and r["state"] == "open" else None


def bet(root, rid: str, runner: str, stake) -> dict:
    """Bet on an open race at its fixed odds (by runner id or name). -> {race, runner, stake, odds, pays, ops, note}
    or {error}. The tier caps the hero's total stake per race."""
    save = _db(root)
    if save is None:
        return {"error": D["err_no_world"]}
    r = _open_race(save, rid)
    if not r:
        return {"error": _fill(D["err_race"], {"race": rid})}
    want = (runner or "").strip().lower()
    ru = next((x for x in _runners(save, rid) if want in (x["id"].lower(), x["name"].lower())), None)
    if not ru:
        return {"error": _fill(D["err_runner"], {"runner": runner, "race": rid})}
    left = _keep(save) * D["max_bet"][r["tier"] - 1] - _q(save, "SELECT COALESCE(SUM(stake), 0) FROM race_bet WHERE race=?",
                                                           (rid,))[0][0]
    if _int(stake) is None or not 1 <= stake <= left:
        return {"error": _fill(D["err_stake"], {"left": left, "coin": _coin(save)})}
    ops, err = _pay(root, save, stake, "race bet (arena, code)")
    if err:
        return {"error": err}
    with save.tx():
        _x(save, "INSERT INTO race_bet(race, ord, runner, stake, odds, paid) VALUES (?,?,?,?,?,?)",
           (rid, _next_ord(save, "race_bet", "WHERE race=?", (rid,)), ru["id"], stake, ru["odds"], 0))
        _save_doc(save)
    pays = stake * ru["odds"] // 100
    return {"race": rid, "runner": ru["id"], "stake": stake, "odds": ru["odds"], "pays": pays, "ops": ops,
            "note": _fill(D["bet_note"], {"stake": stake, "coin": _coin(save), "name": ru["name"],
                                          "odds": _odds_text(ru["odds"]), "pays": pays})}


def run(root, rid: str, seed: int | None = None, cursor: int | None = None) -> dict:
    """Run an open race on the seeded dice: legs x (2d6 + rating) per runner, leg-major in field order. -> {race,
    legs [[{id, name, roll, total}]] (standings after each leg, leader first), order [ids], winner, rolls (pipeline-
    shaped outcomes for diceledger.append), drawn, cursor, ops (purse + bet payouts), hooks, practice, note} or
    {error}: nothing changed, no dice drawn."""
    save = _db(root)
    if save is None:
        return {"error": D["err_no_world"]}
    r = _open_race(save, rid)
    if not r:
        return {"error": _fill(D["err_race"], {"race": rid})}
    if seed is None:
        from . import diceledger
        seed = diceledger.seed_of(root)
    if cursor is None:
        cursor = needs._int(needs._st(root).get("rng_cursor")) or 0
    rs, rng = _runners(save, rid), pipeline.Mulberry32(seed, cursor)
    tot, legs, rolls = [0] * len(rs), [], []
    for leg in range(1, D["legs"] + 1):
        rolled = []
        for i, x in enumerate(rs):
            dice = [rng.d6(), rng.d6()]
            t, m = sum(dice) + x["rating"], sum(dice) - 7
            tot[i] += t
            rolled.append(t)
            rolls.append({"actor": x["id"], "action": f"{r['name']} leg {leg}", "stakes": "the race", "dice": dice,
                          "capability": x["rating"], "situational": 0, "target": 7 + x["rating"], "total": t,
                          "opposed_by": "", "opp_dice": [], "opp_total": 0, "margin": m, "degree": pipeline.degree(m)})
        order = sorted(range(len(rs)), key=lambda i: (-tot[i], -rs[i]["rating"], i))
        legs.append([{"id": rs[i]["id"], "name": rs[i]["name"], "roll": rolled[i], "total": tot[i]} for i in order])
    order = sorted(range(len(rs)), key=lambda i: (-tot[i], -rs[i]["rating"], i))
    win = rs[order[0]]
    bets = _q(save, "SELECT ord, runner, stake, odds FROM race_bet WHERE race=? ORDER BY ord", (rid,))
    paid = sum(s * o // 100 for _, ru, s, o in bets if ru == win["id"])
    hero = next((x for x in rs if x["hero"]), None)
    hplace = order.index(rs.index(hero)) + 1 if hero else 0
    won0 = _q(save, "SELECT COUNT(*) FROM race_runner WHERE hero=1 AND place=1")[0][0]
    with save.tx():
        for p, i in enumerate(order):
            _x(save, "UPDATE race_runner SET total=?, place=? WHERE race=? AND id=?", (tot[i], p + 1, rid, rs[i]["id"]))
        for o_, ru, s, o in bets:
            _x(save, "UPDATE race_bet SET paid=? WHERE race=? AND ord=?", (s * o // 100 if ru == win["id"] else 0, rid, o_))
        _x(save, "UPDATE race SET state='run', winner=? WHERE id=?", (win["id"], rid))
        _save_doc(save)
    ops, hooks, coin = [], [], _coin(save)
    if hplace == 1:
        ops.append(_gain(root, r["purse"], "race purse (arena, code)"))
        if r["house"]:
            hooks.append({"op": "reaction", "faction": r["house"], "reaction": D["reaction"]})
        r0, r1 = _rank(won0, D["race_rank_at"]), _rank(won0 + 1, D["race_rank_at"])
        if r1 > r0:
            hooks.append({"op": "title", "title": D["race_ranks"][r1 - 1], "perk": D["title_perk"],
                          "reason": _fill(D["race_title_reason"], {"rank": D["race_ranks"][r1 - 1]})})
    if paid:
        ops.append(_gain(root, paid, "race bets paid (arena, code)"))
    legs_text = "; ".join(_fill(D["leg_item"], {"leg": k + 1, "order": ", ".join(
        _fill(D["leg_runner"], {"name": x["name"], "total": x["total"]}) for x in lg)}) for k, lg in enumerate(legs))
    htext = _fill(D["hero_place"], {"hero": hero["name"], "place": hplace, "n": len(rs), "purse": _fill(
        D["hero_purse"], {"purse": r["purse"], "coin": coin}) if hplace == 1 else ""}) if hero else ""
    btext = (_fill(D["bets_won"], {"paid": paid, "coin": coin}) if paid else D["bets_lost"]) if bets else ""
    drawn = len(rolls) * 2
    return {"race": rid, "legs": legs, "order": [rs[i]["id"] for i in order], "winner": win["id"], "rolls": rolls,
            "drawn": drawn, "cursor": cursor + drawn, "ops": ops, "hooks": hooks,
            "practice": [{"actor": hero["id"], "skill": _ladder.level(root, D["skills"]["race"][r["kind"]])["skill"]
                          or D["skills"]["practice"][r["kind"]], "minutes": D["practice_minutes"],
                          "kind": "use"}] if hero else [],
            "note": _fill(D["race_note"], {"name": r["name"], "legs": legs_text, "winner": win["name"], "hero": htext,
                                           "bets": btext})}


def race_view(root, rid: str = "") -> dict:
    """The /race view: the given race (default: the open one, else the latest) with its field + bets, or {}."""
    save = _db(root)
    if save is None:
        return {}
    rid = rid or next(iter(x[0] for x in _q(save, "SELECT id FROM race ORDER BY state='open' DESC, ord DESC LIMIT 1")), "")
    r = _race(save, rid) if rid else None
    if not r:
        return {}
    return {**r, "field": _runners(save, rid),
            "bets": [dict(zip(("runner", "stake", "odds", "paid"), x)) for x in
                     _q(save, "SELECT runner, stake, odds, paid FROM race_bet WHERE race=? ORDER BY ord", (rid,))]}


# ---------------------------------------------------------------- CODE FACTS

def facts_lines(root, now: int | None = None) -> str:
    """Arena record + the booked bout (live: the foe's pinned capability and the score) + the open race card."""
    save = _db(root)
    if save is None:
        return ""
    lines, coin, hero = [], _coin(save), practice.hero_id(root)
    w, lo = _record(save)
    b = _booked(save)
    if w or lo or b:
        r = _rank(w, D["rank_at"])
        nxt = _fill(D["facts_next"], {"at": D["rank_at"][r]}) if r < len(D["rank_at"]) else ""
        lines.append(_fill(D["facts_arena"], {"hero": hero, "rank": D["ranks"][r - 1], "wins": w, "losses": lo, "next": nxt}))
    if b:
        f, cal = _foe(save, b["foe"]), clock.calendar(root)
        now = clock.now(root) if now is None else now
        live = _fill(D["facts_live"], {"id": f["id"], "cap": D["foe_cap"][b["tier"] - 1], "h": b["hero_pts"],
                                       "f": b["foe_pts"], "to_win": D["to_win"]}) if _live(b, now) else ""
        lines.append(_fill(D["facts_bout"], {"bout": b["id"], "name": f["name"], "id": f["id"], "style": f["style"] or "-",
                                             "tier": b["tier"], "when": clock.render(b["at"], cal), "purse": b["purse"],
                                             "coin": coin}) + live)
    for (rid,) in _q(save, "SELECT id FROM race WHERE state='open' ORDER BY ord"):
        r = _race(save, rid)
        lines.append(_fill(D["facts_race"], {"race": rid, "name": r["name"], "kind": r["kind"], "tier": r["tier"],
                                             "field": _field_text(_runners(save, rid))}))
    return "\n".join(lines)


# ---------------------------------------------------------------- self-check (parity vectors)

VEC = Path(__file__).parent.parent / "data" / "arena_vectors.json"


def _scenario(v: dict) -> dict:
    from ..core import store
    sc, got = v["scenario"], {}
    with store.tempdir() as d:
        save = store.Save.open(Path(d) / "vale")
        root = save.root
        for name, text in sc["files"].items():
            (root / name).write_text(text, encoding="utf-8")
        t, seed = sc["now"], sc["seed"]
        got["foe_bad"] = add_foe(root, sc["foe_bad"])
        got["foes"] = [add_foe(root, f) for f in sc["foes"]]
        got["book"] = book(root, "npc:brakka", t)
        got["book_again"] = book(root, "npc:vell", t)
        got["score_early"] = score(root, [], t)
        at = got["book"]["at"]
        plan = {"checks": [{"opposed_by": "npc:brakka", "opp_capability": 4}, {"opposed_by": "", "opp_capability": 0}]}
        got["pin"] = [pin(root, plan, at + 5), plan]
        got["facts_live"] = facts_lines(root, at + 5)
        got["score"] = [score(root, pipeline.roll_checks({"checks": c}, seed, cur), at + 10 * k)
                        for k, (c, cur) in enumerate(sc["exchanges"])]
        got["ladder"] = ladder(root)
        got["book2"] = book(root, "npc:vell", at + 600)
        got["tick_early"] = tick(root, got["book2"]["at"] + 10)
        got["tick"] = tick(root, got["book2"]["at"] + 241)
        got["book3"] = book(root, "npc:vell", got["book2"]["at"] + 300)
        got["forfeit"] = forfeit(root)
        got["forfeit_none"] = forfeit(root)
        got["odds"] = [odds(r) for r in v["odds_cases"]]
        got["card_bad"] = card(root, sc["card_bad"], True, 100, 0)
        got["card_nomount"] = card(root, sc["card_mount"], True, 100, 0)
        got["card"] = card(root, sc["card"], True, 100, -1)
        got["card_open"] = card(root, sc["card_mount"], True, 150, 0)
        rid = got["card"]["race"]
        got["bets"] = [bet(root, rid, rn, st) for rn, st in sc["bets"]]
        got["run"] = run(root, rid, seed, 40)
        got["run_again"] = run(root, rid, seed, 40)
        got["card2"] = card(root, sc["card_mount"], True, 160, 0)
        got["run2"] = run(root, got["card2"]["race"], seed, 100)
        got["card3"] = card(root, sc["card"], False, 100, 0)
        got["race_view"] = race_view(root)
        got["facts"] = facts_lines(root, t)
        got["ladder_end"] = ladder(root)
        got["race_view_1"] = race_view(root, rid)
        # ARENA.md round trip: tables rebuilt from the .md copy (an import) read the same
        with save.tx():
            _save_doc(save)
            for tb in ("arena_foe", "arena_bout", "race", "race_runner", "race_bet"):
                save.con.execute(f"DROP TABLE {tb}")
        assert facts_lines(root, t) == got["facts"]
        assert ladder(root) == got["ladder_end"] and race_view(root, rid) == got["race_view_1"]
        save.close()
    return json.loads(json.dumps(got))


def check(regen: bool = False) -> None:
    v = json.loads(VEC.read_text(encoding="utf-8"))
    for w, want in v["rank_cases"]:
        assert _rank(w, D["rank_at"]) == want, (w, want)
    got = _scenario(v)
    if regen:
        v["want"] = got
        VEC.write_text(json.dumps(v, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print("arena vectors regenerated")
        return
    for k, w in v["want"].items():
        assert got[k] == w, (k, got[k], w)
    # fairness: with house_pct 0 the field's implied chances add up to ~100% (unclamped cases)
    for o in got["odds"]:
        assert 0.99 < sum(100 / x for x in o) < 1.01 or D["odds_max"] in o or D["odds_min"] in o, o
    assert all(x.get("error") for x in (got["foe_bad"], got["book_again"], got["card_bad"], got["card_nomount"],
                                         got["card_open"], got["run_again"], got["forfeit_none"]))
    print("arena check ok")


if __name__ == "__main__":
    check("--regen" in sys.argv)
