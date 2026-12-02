"""World ripple — the butterfly effect for the whole world (docs/features/world-ripple.md).

One dependency web: every dynamic thing (open quests, ghost beats, timed events, NPC agendas, festivals, merchant
stock, companions, hired staff, holdings, arena foes, + anything `register`ed) declares what it DEPENDS ON with
ghost.py's need vocabulary (+ `skill`, `price`, `relation`, kept here). A committed change hits every dependent whose
need subject it mentions; each hit carries a MAGNITUDE (op / words x the subject's importance) that decays per hop and
per place-tree step, so small acts fade and big ones travel. A broken need with a code answer (a quest whose giver
died fails, a timed event is called off, a shop shuts, staff / a companion leave) is applied at once and ripples on;
anything needing judgement is queued for the idle wave as one AI job per owner (scoped to what that owner knows) and
waits until the NEWS reaches it on the clock. Ghost beats are only logged here: ghost.tick owns them (no double fire).

Truth = ripple_dep / ripple_log / ripple_news in game.db; RIPPLE.md is their .md copy. Tuning + text:
data/ripple.json. Twin: rust/src/world/ripple.rs (parity: data/ripple_vectors.json). Self-check: `python -m rpgtui.world.ripple`
(--regen rewrites the expected values).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from ..core import clock, records
from ..social import crew, ghost
from ..power import ladder
from . import world
from ..core.engine_native import state_map
from ..core.store import is_save

D = json.loads((Path(__file__).parent.parent / "data" / "ripple.json").read_text(encoding="utf-8"))
HERO = D["hero"]
NPC = re.compile(r"npc:[a-z0-9][a-z0-9_-]*")
DCOLS = ("owner_kind", "owner_id", "subject", "need", "place", "label", "src")
LCOLS = ("id", "turn", "at", "hop", "parent", "subject", "owner_kind", "owner_id", "magnitude", "kind", "state", "why",
         "cause", "place", "public")
NCOLS = ("id", "log", "who", "at", "state", "content")
SQL = ("CREATE TABLE IF NOT EXISTS ripple_dep (owner_kind TEXT, owner_id TEXT, subject TEXT, need TEXT, place TEXT, "
       "label TEXT, src TEXT, PRIMARY KEY (owner_kind, owner_id, subject, need))",
       "CREATE TABLE IF NOT EXISTS ripple_log (id INTEGER PRIMARY KEY, turn INTEGER, at INTEGER, hop INTEGER, "
       "parent INTEGER, subject TEXT, owner_kind TEXT, owner_id TEXT, magnitude INTEGER, kind TEXT, state TEXT, "
       "why TEXT, cause TEXT, place TEXT, public INTEGER)",
       "CREATE TABLE IF NOT EXISTS ripple_news (id INTEGER PRIMARY KEY, log INTEGER, who TEXT, at INTEGER, state TEXT, "
       "content TEXT)")
# (table, doc heading key, columns, integer column indexes, ORDER BY)
MIRROR = (("ripple_dep", "doc_deps", DCOLS, (), "owner_kind, owner_id, subject, need"),
          ("ripple_log", "doc_log", LCOLS, (0, 1, 2, 3, 4, 8, 14), "id"),
          ("ripple_news", "doc_news", NCOLS, (0, 1, 3), "id"))


def _txt(v, n: int | None = None) -> str:
    return ghost._txt(v, n or D["text_max"])


def _fill(s: str, v: dict) -> str:
    return ghost._fill(s, v)


def _int(v) -> int | None:
    return ghost._int(v)


# ---------------------------------------------------------------- the tables + RIPPLE.md

def ensure_schema(con) -> None:
    """The ripple tables; a save without them (new, or just imported from .md) fills them from RIPPLE.md."""
    if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ripple_log'").fetchone():
        return
    for s in SQL:
        con.execute(s)
    r = con.execute("SELECT body FROM doc WHERE path=?", (D["doc"],)).fetchone()
    table = None
    for line in (bytes(r[0]).decode("utf-8", errors="replace") if r else "").split("\n"):
        table = next((m for m in MIRROR if line.strip() == D[m[1]].strip().split("\n")[0]), table)
        c = [x.strip() for x in line.strip().strip("|").split("|")]
        if not (table and line.startswith("|") and len(c) == len(table[2])) or c[0] == table[2][0] or \
                set("".join(c)) <= set("-: "):
            continue
        if all(c[i].lstrip("-").isdigit() for i in table[3]):
            con.execute(f"INSERT OR REPLACE INTO {table[0]}({', '.join(table[2])}) VALUES ({', '.join('?' * len(c))})",
                        [int(x) if i in table[3] else x for i, x in enumerate(c)])


def _save_doc(con, save) -> None:
    """Rewrite RIPPLE.md from the tables (inside the caller's transaction)."""
    cell = lambda x: "" if x is None else " ".join(str(x).split()).replace("|", "/")   # noqa: E731
    out = D["doc_head"]
    for t, head, cols, _, order in MIRROR:
        out += D[head] + "".join("| " + " | ".join(cell(x) for x in r) + " |\n"
                                 for r in con.execute(f"SELECT {', '.join(cols)} FROM {t} ORDER BY {order}"))
    save.put(D["doc"], out)


def _q(root, sql: str, args=()) -> list:
    if not is_save(root):
        return []
    with root.save.tx():
        ensure_schema(root.save.con)
        return root.save.con.execute(sql, args).fetchall()


def _x(root, stmts: list) -> list:
    """Run [(sql, args)] in one transaction, rewrite RIPPLE.md; -> the lastrowid of each."""
    with root.save.tx():
        con = root.save.con
        ensure_schema(con)
        ids = [con.execute(s, a).lastrowid for s, a in stmts]
        _save_doc(con, root.save)
    return ids


# ---------------------------------------------------------------- needs: ghost.py's vocabulary + skill / price / relation

def _who(rf: dict, v) -> str:
    x = _txt(v).lower() if isinstance(v, str) else ""
    return x if x == HERO or x in rf["npcs"] else ""


def _range(n: dict, lo: int, hi: int) -> tuple[int, int] | None:
    a, b = n.get("min", lo), n.get("max", hi)
    return (a, b) if _int(a) is not None and _int(b) is not None and a <= b else None


def need(rf: dict, n, known=()) -> tuple[dict | None, str]:
    """One need (AI or stored form) -> its stored form. skill {skill: tag, rank, who?} (who = an npc, default the
    hero), price {price: ware, merchant, min?, max?}, relation {relation: [a, b], min?, max?} (trust 0-100); the rest
    is ghost._need (npc alive / at, item, faction, place, quest, beat)."""
    if not isinstance(n, dict):
        return None, "an object"
    k = n.get("kind")
    if "skill" in n or k == "skill":
        tag = ladder.canon(n.get("skill") or n.get("tag") or "")
        rank, who = n.get("rank", 1), _who(rf, n.get("who", HERO))
        if not tag:
            return None, "skill: a tag from the skill ladder"
        if _int(rank) is None or not 0 <= rank <= ladder.MAX_RANK:
            return None, f"rank: 0-{ladder.MAX_RANK}"
        return ({"kind": "skill", "tag": tag, "rank": rank, "who": who}, "") if who else (None, "who: an npc or the hero")
    if "price" in n or k == "price":
        ware = _txt(n.get("price") or n.get("ware") or "") if isinstance(n.get("price") or n.get("ware"), str) else ""
        mid = _txt(n.get("merchant")).lower() if isinstance(n.get("merchant"), str) else ""
        r = _range(n, 0, D["price_max"])
        if not ware or not NPC.fullmatch(mid):
            return None, "price: a ware and its merchant (npc id)"
        return ({"kind": "price", "ware": ware, "merchant": mid, "min": r[0], "max": r[1]}, "") if r else \
            (None, "price: min <= max, whole numbers")
    if "relation" in n or k == "relation":
        ab = n.get("relation") if "relation" in n else [n.get("a"), n.get("b")]
        ab = [_who(rf, x) for x in ab] if isinstance(ab, list) and len(ab) == 2 else ["", ""]
        r = _range(n, 0, 100)
        if not all(ab) or ab[0] == ab[1]:
            return None, "relation: two different npcs (or the hero)"
        return ({"kind": "relation", "a": ab[0], "b": ab[1], "min": r[0], "max": r[1]}, "") if r else \
            (None, "relation: min <= max, whole numbers 0-100")
    if "beat" in n:   # a full beat id (ghost._need would prefix the ghost's slug)
        x = _txt(n["beat"]) if isinstance(n["beat"], str) else ""
        return ({"kind": "beat", "beat": x}, "") if x in known else (None, f"beat '{x}' is not an earlier beat")
    got, e = ghost._need(rf, n, set(known))
    return (got, "") if got else (None, D["err_need"] if e.startswith("one of") else e)


def subjects(n: dict) -> list[str]:
    """What a need is about (lowercase): ghost.subjects + beat / skill / price / relation."""
    k = n["kind"]
    out = [n["beat"]] if k == "beat" else [n["tag"]] if k == "skill" else [n["ware"], n["merchant"]] if k == "price" \
        else [n["a"], n["b"]] if k == "relation" else ghost.subjects(n)
    return [s.lower() for s in out if s]


def _trust(root, a: str, b: str) -> int | None:
    """RELATIONSHIPS.md trust a -> b (the last row), as 0-100."""
    text = ghost._read(root, "RELATIONSHIPS.md")
    lines, out = text.split("\n"), None
    for t in records.tables(text):
        h = t["head"]
        if not {"source", "target", "trust"} <= set(h):
            continue
        for i in t["rows"]:
            c = records._cells(lines[i]) + [""] * len(h)
            v = records._num(c[h.index("trust")])
            if c[h.index("source")].lower() == a and c[h.index("target")].lower() == b and v is not None:
                out = int(v * 100 + 0.5) if v <= 1 else int(v)
    return out


def live(root, needs: list[dict]) -> dict:
    """ghost.live + what this module's needs read: skill ranks, ware prices, trust."""
    from ..social import trade
    lv = ghost.live(root)
    lv.update(skill={}, price={}, trust={})
    for n in needs:
        if n["kind"] == "skill":
            lv["skill"][f"{n['who']}|{n['tag']}"] = ladder.level(root, n["tag"], "" if n["who"] == HERO else n["who"])["rank"]
        elif n["kind"] == "price":
            lv["price"][f"{n['merchant']}|{n['ware'].lower()}"] = next(
                (w["price"] for w in trade.stock(root, n["merchant"]) if w["name"].lower() == n["ware"].lower()), None)
        elif n["kind"] == "relation":
            lv["trust"][f"{n['a']}|{n['b']}"] = _trust(root, n["a"], n["b"])
    return lv


def broken(n: dict, lv: dict) -> str:
    """Pure: '' = the need holds now, else why not (ghost.broken with due = now; 'wait' counts as holding)."""
    W, k = D["why"], n["kind"]
    if k == "skill":
        have = lv["skill"].get(f"{n['who']}|{n['tag']}", 0)
        return _fill(W["skill"], {"who": n["who"], "tag": n["tag"], "rank": n["rank"], "have": have}) if have < n["rank"] else ""
    if k == "price":
        p = lv["price"].get(f"{n['merchant']}|{n['ware'].lower()}")
        if p is None:
            return _fill(W["price_gone"], {"merchant": n["merchant"], "ware": n["ware"]})
        return "" if n["min"] <= p <= n["max"] else _fill(W["price"], {**n, "have": p})
    if k == "relation":
        t = lv["trust"].get(f"{n['a']}|{n['b']}")
        return "" if t is None or n["min"] <= t <= n["max"] else _fill(W["relation"], {**n, "have": t})
    r = ghost.broken(n, lv, True)
    return "" if r == "wait" else r


# ---------------------------------------------------------------- the dependency index

def register(root, owner_kind: str, owner_id: str, needs, place: str = "", label: str = "") -> dict:
    """Something dynamic (a rumour, a dungeon outline, a faction plan...) declares what it depends on. Needs are
    validated against this world; each becomes index rows (one per subject). -> {stored, errors [[#i, why]]}."""
    if not is_save(root):
        return {"stored": 0, "errors": [["-", D["err_db"]]]}
    rf = ghost.refs(root, "")
    known = [b["id"] for b in ghost.beats(root)]
    pid = world.find(root.save, place) if place else ""
    rows, errs = [], []
    for i, n in enumerate((needs if isinstance(needs, list) else [])[:D["needs_max"]], 1):
        got, e = need(rf, n, known)
        subs = subjects(got) if got else []
        if got and not subs:
            e = D["err_subject"]
        if e:
            errs.append([f"#{i}", e])
            continue
        rows += [(owner_kind, owner_id, s, ghost._js(got), pid, _txt(label), "reg") for s in subs]
    _x(root, [(f"INSERT OR REPLACE INTO ripple_dep({', '.join(DCOLS)}) VALUES (?,?,?,?,?,?,?)", r) for r in rows])
    return {"stored": len(rows), "errors": errs}


def unregister(root, owner_kind: str, owner_id: str) -> int:
    n = len(_q(root, "SELECT 1 FROM ripple_dep WHERE owner_kind=? AND owner_id=?", (owner_kind, owner_id)))
    if n:
        _x(root, [("DELETE FROM ripple_dep WHERE owner_kind=? AND owner_id=?", (owner_kind, owner_id))])
    return n


def _world_deps(root) -> list[tuple]:
    """(owner_kind, owner_id, need, place, label) of everything already in the world's tables."""
    from . import almanac, housing, quests
    from ..games import arena
    from ..social import party, trade
    save, out = root.save, []
    cards = crew.cards(root)

    def npc_place(nid: str) -> str:
        loc = ghost._card_get(cards.get(nid, ""), ghost.D["where_keys"])
        return world.find(save, loc) if loc else ""

    alive = lambda nid: {"kind": "alive", "npc": nid, "alive": True}   # noqa: E731
    with save.tx():
        con = save.con
        for fn in (quests.ensure_schema, almanac.ensure_schema, trade.ensure_schema, housing.ensure_schema,
                   arena.ensure_schema, party.ensure_schema, ghost.ensure_schema):
            fn(con)
        has = lambda t: con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone()  # noqa: E731
        q = lambda sql: [tuple("" if x is None else x for x in r) for r in con.execute(sql)]   # noqa: E731
        place = {a: (b, c) for a, b, c in q("SELECT id, parent, ruler_npc FROM place")}
        quest = q("SELECT id, giver, place, title FROM quest WHERE state IN ('offered', 'accepted') ORDER BY ord")
        beat = q("SELECT id, needs, place, what FROM ghost_beat WHERE state='pending' ORDER BY at, ord")
        event = q("SELECT id, who, place, what FROM timed_event WHERE state='pending' ORDER BY at, id") \
            if has("timed_event") else []
        agenda = q("SELECT npc, goal, plan FROM agenda ORDER BY npc")
        fest = q("SELECT id, place, title FROM almanac ORDER BY ord")
        merch = q("SELECT id, place, name FROM merchant ORDER BY ord")
        comp = q("SELECT npc, quest, name FROM party WHERE status IN ('joined', 'away') ORDER BY npc")
        staff = q("SELECT s.holding, s.npc, h.place, s.name FROM staff s LEFT JOIN holding h ON h.id = s.holding "
                  "ORDER BY s.holding, s.ord")
        hold = q("SELECT id, place, name FROM holding ORDER BY ord")
        foe = q("SELECT id, house, name FROM arena_foe ORDER BY ord")

    def ruled(pid: str) -> dict | None:
        """The place need on whoever rules the place (or the nearest ruled place above)."""
        seen = set()
        while pid in place and pid not in seen:
            seen.add(pid)
            if place[pid][1]:
                return {"kind": "place", "place": pid, "ruler": place[pid][1].lower(), "state": ""}
            pid = place[pid][0]
        return None

    for i, g, p, t in quest:
        if NPC.fullmatch(g.lower()):
            out.append(("quest", i, alive(g.lower()), p, t))
    for i, ns, p, w in beat:
        out += [("beat", i, n, p, w) for n in json.loads(ns or "[]")]
    for i, who, p, w in event:
        out += [("event", i, alive(n), p, w) for n in NPC.findall(who.lower())]
    for nid, goal, plan in agenda:
        for n in dict.fromkeys(NPC.findall(f"{goal} {plan}".lower())):
            if n != nid:
                out.append(("agenda", nid, alive(n), npc_place(nid), ghost._card_get(cards.get(nid, ""), ["name"])))
    for i, p, t in fest:
        n = ruled(p)
        if n:
            out.append(("festival", i, n, p, t))
    for i, p, nm in merch:
        out.append(("stock", i, alive(i), p, nm))
    for nid, qid, nm in comp:
        out.append(("companion", nid, alive(nid), npc_place(nid), nm))
        if qid:
            out.append(("companion", nid, {"kind": "quest", "quest": qid, "state": ["offered", "accepted"]},
                        npc_place(nid), nm))
    for h, nid, p, nm in staff:
        out.append(("staff", f"{h}/{nid}", alive(nid.lower()), p, nm))
    for i, p, nm in hold:
        n = ruled(p)
        if n:
            out.append(("holding", i, n, p, nm))
    for i, house, nm in foe:
        if house:
            out.append(("foe", i, {"kind": "faction", "faction": house.lower(), "min": -100, "max": 100}, "", nm))
    return out


def index_from_world(root) -> int:
    """Rebuild the world part of the index (src 'world') from the live tables; registered rows stay. -> rows.
    ponytail: a full rebuild per commit (a few SELECTs); incremental if metrics ever show it."""
    if not is_save(root):
        return 0
    rows = sorted({(k, i, s, ghost._js(n), p, _txt(lb), "world") for k, i, n, p, lb in _world_deps(root)
                   for s in subjects(n)})
    _x(root, [("DELETE FROM ripple_dep WHERE src='world'", ())] +
       [(f"INSERT OR REPLACE INTO ripple_dep({', '.join(DCOLS)}) VALUES (?,?,?,?,?,?,?)", r) for r in rows])
    return len(rows)


def _deps(root) -> list[tuple]:
    return [(k, i, s, json.loads(n), p, lb) for k, i, s, n, p, lb in
            _q(root, "SELECT owner_kind, owner_id, subject, need, place, label FROM ripple_dep "
                     "ORDER BY subject, owner_kind, owner_id, need")]


# ---------------------------------------------------------------- the walk (hops, magnitude, decay, reactions, news)

def _chain(save, pid: str) -> list[str]:
    return [r["id"] for r in world._chain_rows(save, pid)] if pid else []


def distance(save, a: str, b: str) -> int:
    """Steps on the place tree between two places (up to the common ancestor and down); unknown = unknown_steps."""
    ca, cb = _chain(save, a), _chain(save, b)
    if not ca or not cb:
        return D["unknown_steps"]
    for i, x in enumerate(ca):
        if x in cb:
            return i + cb.index(x)
    return len(ca) + len(cb)


def _says(c: dict) -> str:
    """A committed change in a few words (the journal's 'your act')."""
    what = str(c.get("heading") or c.get("name") or c.get("key") or c.get("npc") or c.get("id") or c.get("merchant")
               or "").lstrip("#").strip()
    v = str(c.get("text") or c.get("value") or c.get("to") or c.get("state") or c.get("act") or "")
    v = "; ".join(": ".join(x.strip() for x in ln.strip().strip("|").split("|") if x.strip()) for ln in v.split("\n")
                  if ln.strip().strip("|").strip())   # a card's '| k | v |' rows read as 'k: v'
    if isinstance(c.get("values"), dict):
        v = "; ".join(f"{k}={x}" for k, x in sorted(c["values"].items()))
    return _txt(f"{what}: {v}" if what and v else what or v or str(c.get("op", "")), D["says_max"])


def _base(sd: dict) -> int:
    words = set(re.findall(r"[a-z]+", sd["text"]))
    return max([D["op_magnitude"].get(sd["op"], D["op_default"])] + [m for ws, m in D["words"] if words & set(ws)])


def _skind(n: dict, subj: str, offices: set) -> str:
    k = n["kind"]
    if k == "place" and subj == n["ruler"]:
        return "ruler"
    return ("ruler" if subj in offices else "npc") if k in ("alive", "at") else k


def _seed(c: dict, hop: int, cap, place: str, parent, cause: str, owner=None) -> dict:
    return {"text": ghost._js(c).lower(), "op": str(c.get("op", "")), "says": _says(c), "hop": hop, "cap": cap,
            "place": place, "parent": parent, "cause": cause, "owner": owner}


def _code_op(act: str, kind: str, oid: str, why: str) -> dict:
    if act == "quest_fail":
        return {"op": "quest", "id": oid, "to": "failed", "why": why}
    if act == "event_cancel":
        return {"op": "event", "id": oid, "state": "cancelled", "why": why}
    if act == "stock_close":
        return {"op": "stock", "merchant": oid, "qty": 0, "why": why}
    if act == "staff_leave":
        h, _, n = oid.partition("/")
        return {"op": "staff", "holding": h, "npc": n, "why": why}
    return {"op": "party", "act": "leave", "npc": oid, "by": "hero", "why": why}


def apply_code(root, ops: list[dict]) -> list[list]:
    """Apply code reactions through their owners (quests.move, the clock's events, the merchant's wares,
    housing.fire, Records for party ops). -> refusals [[op, why]]."""
    from . import housing, quests
    from ..social import trade
    rej = []
    for op in ops:
        o, err = op["op"], ""
        if o == "quest":
            err = quests.move(root, op["id"], op["to"]).get("error", "")
        elif o == "event":
            with root.save.tx():
                root.save.con.execute("UPDATE timed_event SET state=? WHERE id=? AND state='pending'", (op["state"], op["id"]))
                clock._save_events(root)
        elif o == "stock":
            save = trade._db(root)
            with save.tx():
                save.con.execute("UPDATE ware SET qty=0, max_qty=0 WHERE merchant=?", (op["merchant"],))
                trade._save_doc(save)
        elif o == "staff":
            err = housing.fire(root, op["holding"], op["npc"]).get("error", "")
        else:
            rej += records.apply(root, [op], {}, turn_file=False)["rejected"]
        if err:
            rej.append([ghost._js(op), err])
    return rej


def _hits(subj: str, text: str) -> bool:
    """The subject as a whole id / word in the change's text: npc:bo never hits npc:bob (no [a-z0-9_-] either side).
    Twin: rust ripple::hits."""
    return re.search(r"(?<![a-z0-9_-])" + re.escape(subj) + r"(?![a-z0-9_-])", text) is not None


def _walk(root, seeds: list[dict], turn: int) -> dict:
    """Hop by hop: hit the dependents each seed's text names, strongest first; code reactions apply now and seed the
    next hop, AI reactions queue (capped), news is put on the road."""
    out = {"code_ops": [], "queued": [], "news": [], "rejected": []}
    save, now = root.save, clock.now(root)
    speed = D["news_speed"].get(save.meta("world_era") or "", D["news_default"])
    hero_at = (ghost.here_chain(root) or [""])[0]
    offices = {(r[0] or "").lower() for r in _q(root, "SELECT npc FROM office")}
    news_n = 0

    def log(turn_, hop, parent, subj, kind, oid, m, rk, state, why, cause, place, public) -> int:
        return _x(root, [(f"INSERT INTO ripple_log({', '.join(LCOLS[1:])}) VALUES ({', '.join('?' * 14)})",
                          (turn_, now, hop, parent or 0, subj, kind, oid, m, rk, state, why, cause, place, int(public)))])[0]

    def news(lid: int, who: str, steps: int, content: str) -> None:
        nonlocal news_n
        if news_n >= D["max_news"]:
            return
        news_n += 1
        at = now + steps * speed
        _x(root, [("INSERT INTO ripple_news(log, who, at, state, content) VALUES (?,?,?,?,?)",
                   (lid, who, at, "pending", _txt(content)))])
        out["news"].append({"log": lid, "who": who, "at": at})

    while seeds:
        index_from_world(root)
        deps = _deps(root)
        lv = live(root, [d[3] for d in deps])
        best = {}
        for si, sd in enumerate(seeds):
            if sd["hop"] + 1 > D["max_hops"]:
                continue
            base = _base(sd)
            for dep in deps:
                kind, oid, subj, n, place, _ = dep
                if len(subj) < 3 or not _hits(subj, sd["text"]) or (kind, oid) == sd["owner"]:
                    continue
                m = base * D["importance"][_skind(n, subj, offices)] // 100
                m = (m if sd["cap"] is None else min(m, sd["cap"])) * D["hop_keep"] // 100
                for _ in range(distance(save, sd["place"], place)):
                    m = m * D["step_keep"] // 100
                if m >= D["min_magnitude"] and ((kind, oid) not in best or m > best[(kind, oid)]["m"]):
                    best[(kind, oid)] = {"m": m, "dep": dep, "seed": si}
        nxt, queued, roots = [], 0, {}
        for h in sorted(best.values(), key=lambda h: (-h["m"], h["dep"][0], h["dep"][1])):
            kind, oid, subj, n, place, label = h["dep"]
            sd, m = seeds[h["seed"]], h["m"]
            why_b = broken(n, lv)
            act = D["code"].get(kind, {}).get(n["kind"]) if why_b else None
            rk = "ghost" if kind == "beat" else "code" if act else "ai" if m >= D["ai_min"] else ""
            if rk == "ai":
                open_ = _q(root, "SELECT id, magnitude FROM ripple_log WHERE kind='ai' AND state IN ('queued', 'asked') "
                                 "AND owner_kind=? AND owner_id=? ORDER BY id", (kind, oid))
                if open_:   # already waiting for its answer: it only grows stronger
                    if m > open_[0][1]:
                        _x(root, [("UPDATE ripple_log SET magnitude=? WHERE id=?", (m, open_[0][0]))])
                    continue
                queued += 1
            if not rk or (rk == "ai" and queued > D["max_queue"]):
                continue
            parent = sd["parent"]
            if parent is None:   # hop 0: the hero's act is logged once it touched something
                if h["seed"] not in roots:
                    roots[h["seed"]] = log(turn, 0, 0, "", "act", HERO, _base(sd), "act", "done", sd["says"], sd["cause"],
                                           sd["place"], True)
                parent = roots[h["seed"]]
            owner = label or oid
            reason = why_b or _fill(D["why"]["touched"], {"what": sd["says"]})
            why = _txt(_fill(D["code_why"][act] if rk == "code" else D[rk + "_why"], {"owner": owner, "reason": reason}))
            public = kind in D["public_kinds"]
            lid = log(turn, sd["hop"] + 1, parent, subj, kind, oid, m, rk, "queued" if rk == "ai" else "done", why,
                      sd["cause"], place or sd["place"], public)
            if public:
                news(lid, HERO, distance(save, place or sd["place"], hero_at), why)
            if rk == "ai":
                news(lid, oid, distance(save, sd["place"], place), _fill(D["news_text"], {"what": sd["says"]}))
                out["queued"].append({"id": lid, "owner_kind": kind, "owner_id": oid, "why": why, "magnitude": m,
                                      "hop": sd["hop"] + 1})
            elif rk == "code":
                op = _code_op(act, kind, oid, why)
                out["code_ops"].append(op)
                out["rejected"] += apply_code(root, [op])
                nxt.append(_seed(op, sd["hop"] + 1, m, place or sd["place"], lid, sd["cause"], (kind, oid)))
        seeds = nxt
    return out


def on_commit(root, changes: list, turn: int) -> dict:
    """The Records commit hook: the hero's committed changes (hop 0) -> {code_ops (applied now), queued (AI jobs for
    the idle wave), news (who learns when), rejected}."""
    if not is_save(root):
        return {"code_ops": [], "queued": [], "news": [], "rejected": []}
    here = (ghost.here_chain(root) or [""])[0]
    return _walk(root, [_seed(c, 0, None, here, None, f"T{turn:04d}") for c in changes or [] if isinstance(c, dict)],
                 turn)


def due_news(root, now: int | None = None) -> list[dict]:
    """News whose time has come is known now: -> KNOWLEDGE row ops (Records) for the NPCs and the hero it reached
    (other owners just become ready for the wave)."""
    if not is_save(root):
        return []
    now = clock.now(root) if now is None else now
    rows = _q(root, "SELECT id, who, content FROM ripple_news WHERE state='pending' AND at <= ? ORDER BY at, id", (now,))
    if rows:
        _x(root, [("UPDATE ripple_news SET state='known' WHERE id=?", (r[0],)) for r in rows])
    return [{"file": "KNOWLEDGE.md", "op": "row", "values": {"owner": w, "content": c, "class": "character-known"},
             "why": "ripple news"} for _, w, c in rows if w == HERO or NPC.fullmatch(w)]


# ---------------------------------------------------------------- the idle wave: AI reactions, in parallel

def _entry(root, lid) -> dict | None:
    r = _q(root, f"SELECT {', '.join(LCOLS)} FROM ripple_log WHERE id=?", (lid,))
    return dict(zip(LCOLS, r[0])) if r else None


def wave(root, budget: int) -> list[dict]:
    """The strongest queued AI reactions whose news has reached their owner (at most `budget`), marked asked. Each
    job = one model call, run them concurrently: {id, owner_kind, owner_id, hop, magnitude, why, prompt, vars} — vars
    hold ONLY what that owner knows (an NPC: its own crew.npc_inputs slice; others: their own record + the news that
    reached them)."""
    rows = _q(root, "SELECT id FROM ripple_log l WHERE kind='ai' AND state='queued' AND NOT EXISTS (SELECT 1 FROM "
                    "ripple_news n WHERE n.log = l.id AND n.who = l.owner_id AND n.state='pending') "
                    "ORDER BY magnitude DESC, id LIMIT ?", (max(0, budget),))
    if not rows:
        return []
    _x(root, [("UPDATE ripple_log SET state='asked' WHERE id=?", (r[0],)) for r in rows])
    cal, now, jobs = clock.calendar(root), clock.now(root), []
    for (lid,) in rows:
        e = _entry(root, lid)
        k, oid = e["owner_kind"], e["owner_id"]
        mine = _q(root, "SELECT need, label FROM ripple_dep WHERE owner_kind=? AND owner_id=? ORDER BY subject, need", (k, oid))
        label = next((lb for _, lb in mine if lb), "") or oid
        if k in D["npc_kinds"]:
            inp = crew.npc_inputs(root, oid)
            record, knows = inp["card"] + "\n" + inp["agenda"], inp["knows"]
        else:
            record, knows = label + "\n" + "\n".join(f"- depends on: {n}" for n in dict.fromkeys(n for n, _ in mine)), "-"
        notes = [c for (c,) in _q(root, "SELECT content FROM ripple_news WHERE who=? AND state='known' ORDER BY at, id", (oid,))]
        jobs.append({"id": lid, "owner_kind": k, "owner_id": oid, "hop": e["hop"], "magnitude": e["magnitude"],
                     "why": e["why"], "prompt": D["prompt"],
                     "vars": {"owner": label, "id": oid, "kind": k, "record": record.strip() or "-", "knows": knows,
                              "notes": "\n".join(f"- {c}" for c in notes[-D["notes_max"]:]) or "-", "why": e["why"],
                              "now": clock.render(now, cal), "changes_max": D["changes_max"],
                              "files": ", ".join(D["react_files"]), "needs_max": D["needs_max"],
                              "need_kinds": D["need_kinds"],
                              "agenda": "yes" if k in D["npc_kinds"] else "no"}})
    return jobs


def prompt(job: dict) -> str:
    """Needs make_promptpack.py to have sealed prompts/ripple/react.md (integration)."""
    from ..ai import prompts
    return _fill(prompts.get(job["prompt"]), job["vars"])


def apply_reaction(root, job: dict, ai) -> dict:
    """One owner's answer {changes: [Records ops], agenda?: {goal, plan, mood} (NPC owners), needs?: [...], note?}
    -> validated + applied onto the current turn, its needs re-registered, and the next hop walked from what it
    changed. -> {id, applied, rejected, needs, next} or {error}."""
    e = _entry(root, job.get("id")) if isinstance(job, dict) else None
    if not e or e["state"] != "asked" or e["kind"] != "ai":
        return {"error": _fill(D["err_job"], {"id": job.get("id") if isinstance(job, dict) else "?"})}
    k, oid = e["owner_kind"], e["owner_id"]
    _x(root, [("UPDATE ripple_log SET state='answered' WHERE id=?", (e["id"],))])
    if not isinstance(ai, dict):
        return {"id": e["id"], "applied": [], "rejected": [["-", D["err_ai"]]], "needs": {"stored": 0, "errors": []},
                "next": {"code_ops": [], "queued": [], "news": [], "rejected": []}}
    files = {f.lower(): f for f in D["react_files"]}
    items = ai.get("changes") if isinstance(ai.get("changes"), list) else []
    ops, rej = [], [[ghost._js(c), D["err_over"].replace("{max}", str(D["changes_max"]))] for c in items[D["changes_max"]:]]
    for c in items[:D["changes_max"]]:
        f = str(c.get("file") or "").replace("\\", "/").strip().lstrip("/").lower() if isinstance(c, dict) else ""
        if not isinstance(c, dict) or c.get("op") not in D["react_ops"]:
            rej.append([ghost._js(c), _fill(D["err_op"], {"ops": ", ".join(D["react_ops"])})])
        elif f not in files:
            rej.append([ghost._js(c), _fill(D["err_file"], {"file": c.get("file"), "files": ", ".join(D["react_files"])})])
        elif f == "knowledge.md" and k not in D["npc_kinds"]:
            rej.append([ghost._js(c), D["err_knows"]])
        else:
            c = {**ghost._tree(c), "file": files[f], "why": f"ripple {e['id']} ({oid})"}
            if f == "knowledge.md" and isinstance(c.get("values"), dict):
                c["values"]["owner"] = oid
            ops.append(c)
    applied = []
    if ops:
        rep = records.apply(root, ops, {}, turn_file=False)
        applied, rej = rep["applied"], rej + rep["rejected"]
    ag = ai.get("agenda")
    if k in D["npc_kinds"] and isinstance(ag, dict):
        with root.save.tx():
            root.save.con.execute(
                "INSERT INTO agenda(npc, goal, plan, mood, updated_turn) VALUES (?,?,?,?,?) ON CONFLICT(npc) DO UPDATE "
                "SET goal=excluded.goal, plan=excluded.plan, mood=excluded.mood, updated_turn=excluded.updated_turn",
                (oid, _txt(ag.get("goal")), _txt(ag.get("plan")), _txt(ag.get("mood")), records._turn_no(state_map(root))))
    reg = register(root, k, oid, ai["needs"], e["place"]) if isinstance(ai.get("needs"), list) else {"stored": 0, "errors": []}
    turn = e["turn"]
    nxt = _walk(root, [_seed(c, e["hop"], e["magnitude"], e["place"], e["id"], e["cause"], (k, oid)) for c in applied], turn)
    return {"id": e["id"], "applied": applied, "rejected": rej, "needs": reg, "next": nxt}


# ---------------------------------------------------------------- what the hero sees

def journal(root) -> list[dict]:
    """The Ripples tab (and /why): each act of the hero that rippled, with ONLY the consequences the hero has heard
    of (hidden ripples stay hidden until the news arrives). -> [{cause, act, chain [..], text}], oldest first."""
    es = [dict(zip(LCOLS, r)) for r in _q(root, f"SELECT {', '.join(LCOLS)} FROM ripple_log ORDER BY id")]
    known = {r[0] for r in _q(root, "SELECT log FROM ripple_news WHERE who=? AND state='known'", (HERO,))}
    kids: dict[int, list] = {}
    for e in es:
        kids.setdefault(e["parent"], []).append(e)
    out = []
    for r in (e for e in es if e["hop"] == 0):
        chain, stack = [], list(reversed(kids.get(r["id"], [])))
        while stack:
            e = stack.pop()
            if e["id"] in known:
                chain.append(e["why"])
            stack += reversed(kids.get(e["id"], []))
        if chain:
            out.append({"cause": r["cause"], "act": r["why"], "chain": chain,
                        "text": _fill(D["journal_line"], {"cause": r["cause"], "act": r["why"], "chain": " -> ".join(chain)})})
    return out


def facts_lines(root) -> str:
    """CODE FACTS (clock.register at integration): the newest ripples the hero knows of."""
    j = journal(root)
    return "\n".join([D["facts_head"]] + [f"- {x['text']}" for x in j[-D["facts_max"]:]]) if j else ""


# ---------------------------------------------------------------- self-check (parity vectors)

VEC = Path(__file__).parent.parent / "data" / "ripple_vectors.json"


def _scenario(v: dict) -> dict:
    """A world with a quest, a timed event, an agenda, a companion and a registered rumour all hanging on Bo; the
    hero kills Bo -> the quest fails and the market is called off (code, same turn), the companion whose quest failed
    and the agenda that needed Bo queue AI reactions; news travels; the wave asks; an answer ripples on."""
    from . import quests
    from ..core import store
    sc, got = v["scenario"], {}
    with store.tempdir() as d:
        save = store.Save.open(Path(d) / "vale")
        root = save.root
        assert world.store_world(save, v["world"]) == []
        save.set_meta("world_era", "medieval")
        for name, text in sc["files"].items():
            (root / name).write_text(text, encoding="utf-8")
        clock.set_now(root, sc["t0"])
        got["offer"] = quests.offer(root, sc["quest"])["quest"]["id"]
        got["schedule"] = clock.schedule(root, sc["events"])
        with save.tx():
            for a in sc["agendas"]:
                save.con.execute("INSERT INTO agenda(npc, goal, plan, mood, updated_turn) VALUES (?,?,?,?,0)", a)
        got["join"] = records.apply(root, sc["join"], {}, turn_file=False)["rejected"]
        got["register"] = register(root, "rumour", "rumour:mill", sc["rumour_needs"], "loc:tankard", "the mill rumour")
        got["index"] = index_from_world(root)
        got["deps"] = _deps(root)
        rep = records.apply(root, sc["hero_changes"], {"player_input": "I settle it."})
        got["commit"] = on_commit(root, sc["hero_changes"], rep["turn"])
        got["quest_state"] = quests.get(root, got["offer"])["state"]
        got["news_now"] = due_news(root)
        records.apply(root, got["news_now"], {}, turn_file=False)
        clock.set_now(root, sc["t0"] + sc["step"])
        got["news_later"] = due_news(root)
        got["wave"] = wave(root, sc["budget"])
        got["wave_again"] = wave(root, sc["budget"])
        got["react"] = apply_reaction(root, got["wave"][0], sc["answer"])
        got["react_again"] = apply_reaction(root, got["wave"][0], sc["answer"])
        got["journal"] = journal(root)
        got["facts"] = facts_lines(root)
        got["unregister"] = unregister(root, "rumour", "rumour:mill")
        got["doc"] = save.get(D["doc"]).decode("utf-8")
        log_rows = _q(root, "SELECT * FROM ripple_log ORDER BY id")
        with save.tx():
            for t in ("ripple_dep", "ripple_log", "ripple_news"):
                save.con.execute(f"DROP TABLE {t}")
        got["reimport"] = _q(root, "SELECT * FROM ripple_log ORDER BY id") == log_rows
    return json.loads(json.dumps(got))


def check(regen: bool = False) -> None:
    assert _hits("npc:bo", '{"npc": "npc:bo"}') and _hits("npc:bo", "npc:bo@loc:inn") and not _hits("npc:bo", '"npc:bob"')
    v = json.loads(VEC.read_text(encoding="utf-8"))
    rf = v["refs"]
    pure = (("need", lambda c: list(need(rf, c[0], c[1]))), ("broken", lambda c: broken(c[0], c[1])),
            ("subjects", lambda c: subjects(c[0])), ("says", lambda c: _says(c[0])),
            ("base", lambda c: _base(_seed(c[0], 0, None, "", None, "T0001"))))
    for k, fn in pure:
        for c in v[k]:
            if regen:
                c[-1] = json.loads(json.dumps(fn(c)))
            assert json.loads(json.dumps(fn(c))) == c[-1], (k, c, fn(c))
    got = _scenario(v)
    if regen:
        v["want"] = got
        VEC.write_text(json.dumps(v, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print("ripple vectors regenerated")
        return
    for k, w in v["want"].items():
        assert got[k] == w, (k, got[k], w)
    # invariants: code reactions same turn, AI queued + gated by news, the wave is capped, hidden stays hidden
    ops = {o["op"] for o in got["commit"]["code_ops"]}
    assert {"quest", "event"} <= ops and got["quest_state"] == "failed", got["commit"]
    assert len(got["wave"]) <= v["scenario"]["budget"] and len(got["wave"]) + len(got["wave_again"]) == len(got["commit"]["queued"])
    assert got["react"]["applied"] and got["react"]["rejected"] and got["react_again"].get("error")
    assert got["journal"] and got["facts"] and got["register"]["errors"] and got["reimport"]
    assert not any("agenda" in c for j in got["journal"] for c in j["chain"])   # an agenda's turn is never public
    print("ripple check ok")


if __name__ == "__main__":
    from rpgtui.world import ripple as _r   # one module instance (store.VPath identity)
    _r.check("--regen" in sys.argv)
