"""Ghost hero (docs/features/ghost-hero.md, Phase 4). The hero of an earlier run (a Hall of Fame legend in its
New Game+ world, or a friend's exported pack: async multiplayer) walks the new world as an NPC with its own agent and
FOLLOWS ITS PAST: the old story, condensed by one AI pass into BEATS on the code clock (when, where, who, what, needs,
effects). Code fires due beats whose needs hold (effects = Records ops; the ghost joins the cast when the hero is
there), and checks every pending beat against the live world: a need the world contradicts = DIVERGED (the butterfly
effect: which hero act, which turn). The ghost's agent rewrites or drops diverged beats in the idle wave; later beats
touching their subjects are flagged for review. Drift = how far the world has moved off the old story.

Truth = the `ghost` + `ghost_beat` tables in game.db; GHOST.md is their .md copy (export / import round trip). The old
run's story travels as GHOST_STORY.md (in packs) and lives on as GHOSTS/<id>.md in the save. Tuning + text:
data/ghost.json. Twin: rust/src/social/ghost.rs (parity: data/ghost_vectors.json). Self-check: `python -m rpgtui.social.ghost`
(--regen rewrites the expected values).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from ..core import clock, records
from . import crew
from ..world import world
from ..core.engine_native import state_map
from ..core.store import is_save

D = json.loads((Path(__file__).parent.parent / "data" / "ghost.json").read_text(encoding="utf-8"))
TIERS = json.loads((Path(__file__).parent.parent / "data" / "trade.json").read_text(encoding="utf-8"))["tiers"]
GCOLS = ("id", "name", "goal", "legend", "t0", "source")
BCOLS = ("id", "ord", "ghost", "at", "place", "who", "what", "public", "needs", "effects", "state", "reason", "cause",
         "src", "fired", "seen")
SQL = ("CREATE TABLE IF NOT EXISTS ghost (id TEXT PRIMARY KEY, name TEXT, goal TEXT, legend TEXT, t0 INTEGER, source TEXT)",
       "CREATE TABLE IF NOT EXISTS ghost_beat (id TEXT PRIMARY KEY, ord INTEGER, ghost TEXT, at INTEGER, place TEXT, "
       "who TEXT, what TEXT, public INTEGER, needs TEXT, effects TEXT, state TEXT, reason TEXT, cause TEXT, src TEXT, "
       "fired INTEGER, seen INTEGER)")
HERO = D["hero"]


# ---------------------------------------------------------------- small helpers

def _txt(v, n: int | None = None) -> str:
    s = " ".join(v.split()).replace("|", "/") if isinstance(v, str) else ""
    return s[:n or D["text_max"]].strip()


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def _int(v) -> int | None:
    return v if isinstance(v, int) and not isinstance(v, bool) else None


def _js(v) -> str:
    return json.dumps(v, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _fill(s: str, v: dict) -> str:
    for k, x in v.items():
        s = s.replace("{" + k + "}", str(x))
    return s


def _read(root, rel: str) -> str:
    p = root / rel
    return p.read_text(encoding="utf-8", errors="replace") if p.is_file() else ""


def _tree(v):
    """AI JSON made safe for a table cell: every string one clean line (no '|'), other scalars kept."""
    if isinstance(v, dict):
        return {str(k): _tree(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_tree(x) for x in v]
    return _txt(v) if isinstance(v, str) else v


def _table(text: str) -> dict:
    """`| k | v |` rows -> {k: v} ('-' = empty), first wins."""
    out = {}
    for line in text.split("\n"):
        c = [x.strip() for x in line.strip().strip("|").split("|")]
        if line.startswith("|") and len(c) == 2 and c[0] not in ("field", "") and not c[0].startswith("-"):
            out.setdefault(c[0], "" if c[1] == "-" else c[1])
    return out


def _card_get(card: str, keys: list[str]) -> str:
    """The first `| key | value |` row or `key: value` line of a card whose key is one of keys."""
    for line in card.split("\n"):
        s = line.strip()
        if s.startswith("|"):
            c = records._cells(s)
            if len(c) >= 2 and c[0].lower() in keys:
                return c[1]
        elif ":" in s and s.split(":", 1)[0].strip().lower() in keys:
            return s.split(":", 1)[1].strip()
    return ""


def _section(text: str, head: str) -> str:
    """The '## ' section whose heading line is exactly `head` (heading included), '' if none."""
    out, on = [], False
    for line in text.split("\n"):
        if line.startswith("## "):
            if on:
                break
            on = line.strip() == head
        if on:
            out.append(line)
    return "\n".join(out).strip("\n")


def _gs(gid: str) -> str:
    return gid.split(":", 1)[-1]


def _beat_ref(gid: str, x) -> str:
    x = _txt(x) if isinstance(x, str) else ""
    return x if x.startswith(_gs(gid) + "-") else (_gs(gid) + "-" + _slug(x) if _slug(x) else "")


# ---------------------------------------------------------------- the tables + GHOST.md

def _parse_doc(text: str) -> tuple[list, list]:
    gs, bs = [], []
    for line in text.split("\n"):
        c = [x.strip() for x in line.strip().strip("|").split("|")]
        if not line.startswith("|"):
            continue
        if len(c) == len(GCOLS) and c[4].lstrip("-").isdigit():
            gs.append((*c[:4], int(c[4]), c[5]))
        elif len(c) == len(BCOLS) and c[1].isdigit() and c[3].lstrip("-").isdigit():
            n = lambda x: int(x) if x.lstrip("-").isdigit() else None   # noqa: E731
            bs.append((c[0], int(c[1]), c[2], int(c[3]), *c[4:7], n(c[7]) or 0, *c[8:14], n(c[14]), n(c[15]) or 0))
    return gs, bs


def ensure_schema(con) -> None:
    """Create the ghost tables; a save without them (new, or just imported from .md) fills them from GHOST.md."""
    if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ghost_beat'").fetchone():
        return
    for s in SQL:
        con.execute(s)
    r = con.execute("SELECT body FROM doc WHERE path=?", (D["doc"],)).fetchone()
    gs, bs = _parse_doc(bytes(r[0]).decode("utf-8", errors="replace") if r else "")
    con.executemany(f"INSERT OR REPLACE INTO ghost({', '.join(GCOLS)}) VALUES (?,?,?,?,?,?)", gs)
    con.executemany(f"INSERT OR REPLACE INTO ghost_beat({', '.join(BCOLS)}) VALUES ({', '.join('?' * 16)})", bs)


def _save_doc(root) -> None:
    """Rewrite GHOST.md from the tables (inside the caller's transaction)."""
    con = root.save.con
    cell = lambda x: "" if x is None else str(x)   # noqa: E731
    row = lambda r: "| " + " | ".join(cell(x) for x in r) + " |\n"   # noqa: E731
    gs = con.execute(f"SELECT {', '.join(GCOLS)} FROM ghost ORDER BY t0, id").fetchall()
    bs = con.execute(f"SELECT {', '.join(BCOLS)} FROM ghost_beat ORDER BY ghost, ord").fetchall()
    root.save.put(D["doc"], D["doc_head"] + "".join(map(row, gs)) + D["beats_head"] + "".join(map(row, bs)))


def _b(r) -> dict:
    b = dict(zip(BCOLS, r))
    for k in ("who", "needs", "effects"):
        b[k] = json.loads(b[k] or "[]")
    b["public"], b["seen"] = bool(b["public"]), bool(b["seen"])
    b["reason"], b["cause"], b["src"] = b["reason"] or "", b["cause"] or "", b["src"] or ""
    return b


def _q(root, sql: str, args=()) -> list:
    if not is_save(root):
        return []
    with root.save.tx():
        ensure_schema(root.save.con)
        return root.save.con.execute(sql, args).fetchall()


def ghosts(root) -> list[dict]:
    """Every ghost hero of this world: {id, name, goal, legend, t0, source}."""
    return [dict(zip(GCOLS, r)) for r in _q(root, f"SELECT {', '.join(GCOLS)} FROM ghost ORDER BY t0, id")]


def ghost(root, gid: str) -> dict | None:
    return next((g for g in ghosts(root) if g["id"] == gid), None)


def beats(root, gid: str | None = None) -> list[dict]:
    """A ghost's beats (all ghosts' when gid is None), in time order."""
    w, a = ("WHERE ghost=?", (gid,)) if gid else ("", ())
    return [_b(r) for r in _q(root, f"SELECT {', '.join(BCOLS)} FROM ghost_beat {w} ORDER BY at, ord", a)]


def _set(root, bid: str, **kv) -> None:
    with root.save.tx():
        for k, x in kv.items():
            root.save.con.execute(f"UPDATE ghost_beat SET {k}=? WHERE id=?", (x, bid))
        _save_doc(root)


def _insert(root, bs: list[dict]) -> None:
    with root.save.tx():
        con = root.save.con
        ensure_schema(con)
        o = con.execute("SELECT COALESCE(MAX(ord), -1) + 1 FROM ghost_beat").fetchone()[0]
        for i, b in enumerate(bs):
            b["ord"] = o + i
            row = [_js(b[k]) if k in ("who", "needs", "effects") else int(b[k]) if k in ("public", "seen") else b[k]
                   for k in BCOLS]
            con.execute(f"INSERT INTO ghost_beat({', '.join(BCOLS)}) VALUES ({', '.join('?' * 16)})", row)
        _save_doc(root)


# ---------------------------------------------------------------- the world's refs (validation) + the live world

def refs(root, gid: str = "") -> dict:
    """What a beat may name: places [[id, name]], npcs (card ids, office holders, routines, ghosts), quests,
    factions (standing rows; any name is allowed in a need, these are for the prompt)."""
    from ..world import quests
    from . import trade
    out = {"places": [], "npcs": [], "quests": [], "factions": [], "ghost": gid}
    if not is_save(root):
        return out
    with root.save.tx():
        con = root.save.con
        ensure_schema(con)
        trade.ensure_schema(con)
        out["places"] = [[a, b or ""] for a, b in con.execute("SELECT id, name FROM place ORDER BY ord, id")]
        npc = {r[0] for r in con.execute("SELECT npc FROM office UNION SELECT npc FROM routine UNION SELECT id FROM ghost")}
        out["factions"] = [r[0] for r in con.execute("SELECT name FROM standing ORDER BY name")]
    npc |= set(crew.cards(root))
    out["npcs"] = sorted({(x or "").strip().lower() for x in npc} - {""})
    out["quests"] = [q["id"] for q in quests.log(root)]
    return out


def _place(rf: dict, key) -> str:
    k = _txt(key) if isinstance(key, str) else ""
    if not k:
        return ""
    return next((i for i, _ in rf["places"] if i == k), "") or \
        next((i for i, n in rf["places"] if n.lower() == k.lower()), "")


def _resolve(save, x: str) -> str:
    return world.find(save, x) or x.strip().lower()


def here_chain(root) -> list[str]:
    """The hero's place id and its parents up to (and including) the first settlement: 'here' for a beat."""
    if not is_save(root):
        return []
    pid = world.find(root.save, world.here(state_map(root).get("position", "")))
    out = []
    for r in (world._chain_rows(root.save, pid) if pid else []):
        out.append(r["id"])
        if r["level"] == "settlement":
            return out
    return out[:1]


def live(root) -> dict:
    """The world as the needs see it (JSON-able): the hero's items + place, dead NPCs, where NPCs are (card location +
    today's routines), place rulers / states, faction standing, quest states, beat states (+ rewrite successors)."""
    from ..world import almanac, quests
    from . import trade
    out = {"items": [], "dead": [], "where": {}, "places": {}, "standing": {}, "quests": {}, "beats": {}, "succ": {},
           "here": here_chain(root), "trust": _trusts(root),
           "hero_knows": " ".join(ln.lower() for ln in _read(root, "KNOWLEDGE.md").split("\n") if HERO in ln)}
    t = [t for t in records.tables(_read(root, "CHARACTER.md")) if "item" in t["head"]]
    if t:
        lines, col = _read(root, "CHARACTER.md").split("\n"), t[0]["head"].index("item")
        out["items"] = sorted({records._cells(lines[i])[col].lower() for i in t[0]["rows"]
                               if len(records._cells(lines[i])) > col and records._cells(lines[i])[col]})
    cards = crew.cards(root)
    for nid, card in sorted(cards.items()):
        m = re.match(r"[a-z]+", " ".join(_card_get(card, D["life_keys"]).split()).lower())
        if m and m.group(0) in D["dead_words"]:
            out["dead"].append(nid)
    if not is_save(root):
        return out
    for nid, card in sorted(cards.items()):
        loc = _card_get(card, D["where_keys"])
        if loc:
            out["where"].setdefault(nid, []).append(_resolve(root.save, loc))
    for r in almanac.routines(root):
        if r["place"] and r["npc"]:
            out["where"].setdefault(r["npc"].lower(), []).append(_resolve(root.save, r["place"]))
    with root.save.tx():
        con = root.save.con
        trade.ensure_schema(con)
        out["places"] = {a: {"ruler": (b or "").lower(), "state": (c or "").lower()}
                         for a, b, c in con.execute("SELECT id, ruler_npc, state FROM place")}
        out["standing"] = {a: b for a, b in con.execute("SELECT key, value FROM standing")}
    out["quests"] = {q["id"]: q["state"] for q in quests.log(root)}
    for b in beats(root):
        out["beats"][b["id"]] = b["state"]
        if b["src"]:
            out["succ"][b["src"]] = b["id"]
    return out


def _trusts(root) -> dict:
    """RELATIONSHIPS.md trust 'a|b' -> 0-100 (the last row wins). ponytail: the same table walk as ripple._trust (one
    pair there); fold the two if a third reader appears."""
    text, out = _read(root, "RELATIONSHIPS.md"), {}
    lines = text.split("\n")
    for t in records.tables(text):
        h = t["head"]
        if not {"source", "target", "trust"} <= set(h):
            continue
        for i in t["rows"]:
            c = records._cells(lines[i]) + [""] * len(h)
            v = records._num(c[h.index("trust")])
            if v is not None:
                out[f"{c[h.index('source')].lower()}|{c[h.index('target')].lower()}"] = int(v * 100 + 0.5) if v <= 1 else int(v)
    return out


# ---------------------------------------------------------------- a beat: validation + its needs

def _need(rf: dict, n, known: set) -> tuple[dict | None, str]:
    """One AI precondition -> its stored form (also a valid input: the rewrite pass sends beats back as stored)."""
    gid = rf["ghost"]
    if not isinstance(n, dict):
        return None, "an object"
    npcs = set(rf["npcs"]) | {gid}
    if "beat" in n:
        x = _beat_ref(gid, n["beat"])
        return ({"kind": "beat", "beat": x}, "") if x in known else (None, f"beat '{x}' is not an earlier beat")
    if "relation" in n or n.get("kind") == "relation":   # the ghost's own ties: an ally loyal, a rival hostile (0-100)
        ab = n.get("relation", [n.get("a"), n.get("b")])
        ab = ab if isinstance(ab, list) and len(ab) == 2 else ["", ""]
        ab = [_txt(x).lower() if isinstance(x, str) else "" for x in ab]
        lo, hi = n.get("min", 0), n.get("max", 100)
        if not all(x in npcs or x == HERO for x in ab) or ab[0] == ab[1]:
            return None, "relation: two different npcs (or the ghost / the hero)"
        if _int(lo) is None or _int(hi) is None or not 0 <= lo <= hi <= 100:
            return None, "relation: min <= max, whole numbers 0-100"
        return {"kind": "relation", "a": ab[0], "b": ab[1], "min": lo, "max": hi}, ""
    if "secret" in n:   # something only the ghost knows: broken once the hero knows it
        x = _txt(n["secret"]) if isinstance(n["secret"], str) else ""
        return ({"kind": "secret", "secret": x}, "") if x else (None, "secret: a few words")
    if "npc" in n:
        nid = _txt(n["npc"]).lower() if isinstance(n["npc"], str) else ""
        if nid not in npcs:
            return None, f"npc '{nid}' is not an NPC of this world"
        if "at" in n:
            pid = _place(rf, n["at"])
            return ({"kind": "at", "npc": nid, "at": pid}, "") if pid else (None, f"at '{_txt(str(n['at']))}': no such place")
        alive = n.get("alive", True)
        return ({"kind": "alive", "npc": nid, "alive": alive}, "") if isinstance(alive, bool) else (None, "alive: true/false")
    if "item" in n:
        name = _txt(n["item"]) if isinstance(n["item"], str) else ""
        owner = _txt(n.get("owner") if isinstance(n.get("owner"), str) else "").lower()
        owner = owner if owner == HERO or owner in npcs else "world"   # the ghost's own blade, an npc's, or loose
        return ({"kind": "item", "item": name, "owner": owner}, "") if name else (None, "item: a name")
    if "faction" in n:
        key = _txt(n["faction"]).lower() if isinstance(n["faction"], str) else ""
        if not key:
            return None, "faction: a name"
        names = [t[1] for t in TIERS]
        if "tier" in n:
            if n["tier"] not in names:
                return None, f"tier: one of {', '.join(names)}"
            i = names.index(n["tier"])
            lo, hi = TIERS[i][0], TIERS[i + 1][0] - 1 if i + 1 < len(TIERS) else D["faction_max"]
        else:
            lo, hi = n.get("min", D["faction_min"]), n.get("max", D["faction_max"])
            if _int(lo) is None or _int(hi) is None or lo > hi:
                return None, "faction: min <= max, whole numbers (or a tier)"
        return {"kind": "faction", "faction": key, "min": lo, "max": hi}, ""
    if "place" in n:
        pid = _place(rf, n["place"])
        ruler = _txt(n["ruler"]).lower() if isinstance(n.get("ruler"), str) else ""
        st = _txt(n["state"]).lower() if isinstance(n.get("state"), str) else ""
        if not pid:
            return None, f"place '{_txt(str(n['place']))}': no such place"
        return ({"kind": "place", "place": pid, "ruler": ruler, "state": st}, "") if ruler or st else \
            (None, "place: needs a ruler or a state")
    if "quest" in n:
        qid = _txt(n["quest"]) if isinstance(n["quest"], str) else ""
        sts = n.get("state")
        sts = [sts] if isinstance(sts, str) else sts if isinstance(sts, list) else []
        sts = [_txt(x).lower() for x in sts if isinstance(x, str) and _txt(x)]
        if qid not in rf["quests"]:
            return None, f"quest '{qid}' is not in the quest log"
        return ({"kind": "quest", "quest": qid, "state": sts}, "") if sts else (None, "quest: a state (or a list)")
    return None, "one of npc / item / faction / place / quest / beat / relation / secret"


def _effect(rf: dict, e) -> tuple[dict | None, str]:
    if not isinstance(e, dict):
        return None, "an object"
    op = e.get("op")
    if op not in D["effect_ops"]:
        return None, f"op must be one of {', '.join(D['effect_ops'])}"
    if op == "npc":
        nid = _txt(e.get("npc")).lower() if isinstance(e.get("npc"), str) else ""
        st = e.get("set")
        if nid not in rf["npcs"]:
            return None, f"npc '{nid}' is not an NPC of this world"
        if not isinstance(st, dict) or not st or not all(isinstance(v, str) for v in st.values()):
            return None, "set: {field: text}"
        return {"op": "npc", "npc": nid, "set": {_txt(str(k)).lower(): _txt(v) for k, v in st.items()}}, ""
    f = str(e.get("file") or "").replace("\\", "/").strip().lstrip("/").lower()
    if f in D["effect_deny"] or f.startswith(D["story_dir"].lower() + "/"):
        return None, f"{e.get('file')} is not the ghost's to write"
    return _tree(e), ""


def validate(rf: dict, b, t0: int, day_min: int, known: set) -> tuple[dict | None, list[str]]:
    """Pure: an AI beat {id, day, hour?, where, who?, what, public?, needs?, effects?} -> (stored beat, errors).
    day = whole days after the ghost entered this world (t0), hour 0-23. Refs are checked against `rf` (refs())."""
    if not isinstance(b, dict):
        return None, ["beat: needs a JSON object"]
    errs, gid = [], rf["ghost"]
    bs = _slug(_txt(b.get("id")) if isinstance(b.get("id"), str) else "")
    if not bs:
        errs.append("id: required")
    day, hour = _int(b.get("day")), b.get("hour", D["hour_default"])
    if day is None or day < 0:
        errs.append("day: whole days after the start (0 = the first day)")
    if _int(hour) is None or not 0 <= hour <= 23:
        errs.append("hour: 0-23")
    where = _place(rf, b.get("where"))
    if not where:
        errs.append(f"where: '{_txt(str(b.get('where')))}' is not a place of this world")
    who = b.get("who") or []
    who = [_txt(w).lower() for w in who if isinstance(w, str)] if isinstance(who, list) else None
    if who is None:
        errs.append("who: a list of npc ids")
        who = []
    for w in who:
        if w not in rf["npcs"] and w != gid:
            errs.append(f"who: '{w}' is not an NPC of this world")
    what = _txt(b.get("what"))
    if not what:
        errs.append("what: required")
    out = {}
    for key, fn, cap in (("needs", lambda x: _need(rf, x, known), D["needs_max"]),
                         ("effects", lambda x: _effect(rf, x), D["effects_max"])):
        v = b.get(key) or []
        if not isinstance(v, list) or len(v) > cap:
            errs.append(f"{key}: a list of at most {cap}")
            v = []
        out[key] = []
        for i, x in enumerate(v, 1):
            got, e = fn(x)
            if e:
                errs.append(f"{key}[{i}]: {e}")
            else:
                out[key].append(got)
    if errs:
        return None, errs
    return {"id": f"{_gs(gid)}-{bs}", "ord": 0, "ghost": gid, "at": t0 + day * day_min + hour * 60, "place": where,
            "who": who[:D["who_max"]], "what": what, "public": b.get("public") is True, "needs": out["needs"],
            "effects": out["effects"], "state": "pending", "reason": "", "cause": "", "src": "", "fired": None,
            "seen": False}, []


def subjects(n: dict) -> list[str]:
    """What a need is about (for the hero's-cause search and the effect -> precondition links)."""
    k = n["kind"]
    return [n["npc"]] if k in ("alive", "at") else [n["item"]] if k == "item" else [n["faction"]] if k == "faction" \
        else [n["place"], n["ruler"]] if k == "place" else [n["quest"]] if k == "quest" else [n["a"], n["b"]] \
        if k == "relation" else []


def _beat_state(lv: dict, x: str) -> str:
    seen = set()
    while lv["beats"].get(x) == "rewritten" and x in lv["succ"] and x not in seen:
        seen.add(x)
        x = lv["succ"][x]
    return lv["beats"].get(x, "dropped")


def broken(n: dict, lv: dict, due: bool) -> str:
    """Pure: '' = the need holds, 'wait' = not yet (an earlier beat pending), else why it is broken. Some breaks show at
    once (a needed NPC dead, a world item now the hero's, a needed beat dropped); the rest only once the beat is due
    (NPCs move, standings swing, a quest may still turn)."""
    W, k = D["why"], n["kind"]
    if k in ("alive", "at") and n.get("alive", True) and n["npc"] in lv["dead"]:
        return _fill(W["npc_dead"], {"npc": n["npc"]})
    if k == "item" and n["owner"] != HERO and n["item"].lower() in lv["items"]:
        return _fill(W["item_taken"], {"item": n["item"]})
    if k == "secret" and n["secret"].lower() in lv.get("hero_knows", ""):
        return _fill(W["secret_out"], {"secret": n["secret"]})
    if k == "beat":
        st = _beat_state(lv, n["beat"])
        return "" if st == "done" else _fill(W["beat_gone"], {"beat": n["beat"]}) if st == "dropped" else "wait"
    if not due:
        return ""
    if k == "alive" and not n["alive"] and n["npc"] not in lv["dead"]:
        return _fill(W["npc_alive"], {"npc": n["npc"]})
    if k == "at" and lv["where"].get(n["npc"]) and n["at"] not in lv["where"][n["npc"]]:
        return _fill(W["npc_moved"], {"npc": n["npc"], "place": n["at"]})
    if k == "item" and n["owner"] == HERO and n["item"].lower() not in lv["items"]:
        return _fill(W["item_lost"], {"item": n["item"]})
    if k == "faction":
        v = lv["standing"].get(n["faction"], 0)
        if not n["min"] <= v <= n["max"]:
            return _fill(W["faction"], {"faction": n["faction"], "value": v, "min": n["min"], "max": n["max"]})
    if k == "place":
        p = lv["places"].get(n["place"], {"ruler": "", "state": ""})
        if n["ruler"] and p["ruler"] != n["ruler"]:
            return _fill(W["ruler"], {"place": n["place"], "have": p["ruler"] or "no one", "want": n["ruler"]})
        if n["state"] and p["state"] != n["state"]:
            return _fill(W["place_state"], {"place": n["place"], "have": p["state"] or "-", "want": n["state"]})
    if k == "relation":
        t = lv.get("trust", {}).get(f"{n['a']}|{n['b']}")
        if t is not None and not n["min"] <= t <= n["max"]:
            return _fill(W["relation"], {"a": n["a"], "b": n["b"], "have": t, "min": n["min"], "max": n["max"]})
    if k == "quest" and lv["quests"].get(n["quest"], "") not in n["state"]:
        return _fill(W["quest"], {"quest": n["quest"], "have": lv["quests"].get(n["quest"], "") or "gone"})
    return ""


def drift_of(bs: list[dict]) -> int:
    """Pure: weighted diverged / rewritten / dropped beats per original beat, %, capped 100."""
    orig = sum(1 for b in bs if not b["src"])
    return min(100, sum(D["weights"].get(b["state"], 0) for b in bs) * 100 // max(1, orig))


def _cause(root, subs: list[str]) -> str:
    """The newest hero turn (TURNS/ committed deltas) that touched one of the subjects: 'T0012: <target> (<change>)'.
    ponytail: scans the last cause_scan turn files per divergence; a subject index if long campaigns feel it."""
    subs = [s.lower() for s in subs if s and len(s) >= 3 and s != HERO]   # the hero is in every turn
    d = root / "TURNS"
    if not subs or not d.is_dir():
        return ""
    files = sorted(((int(m.group(1)), p) for p in d.iterdir() if p.is_file()
                    for m in [re.fullmatch(r"[Tt]?(\d+)\.md", p.name)] if m), key=lambda x: -x[0])
    for n, p in files[:D["cause_scan"]]:
        on = False
        for ln in p.read_text(encoding="utf-8", errors="replace").split("\n"):
            if ln.startswith("## "):
                on = ln.strip() == "## Committed deltas"
                continue
            c = records._cells(ln) if on and ln.strip().startswith("|") and not records._is_sep(ln) else []
            if c and c[0] != "target" and any(s in ln.lower() for s in subs):
                return _txt(f"T{n:04d}: {c[0]} ({c[1] if len(c) > 1 else ''})")
    return ""


# ---------------------------------------------------------------- bringing a ghost in

def story_doc(root, rec: dict | None = None) -> str:
    """GHOST_STORY.md for a finished / exported run (integration: worldpack.build + legacy.enshrine put it in the
    pack): the hero, goal + legend (hall record), days lived, the chronicle, the quests, the moves."""
    from ..pack import legacy
    from ..world import quests
    rec = rec or {}
    born = legacy._int(legacy.info(root).get("born"))
    days = rec.get("days")
    if days is None and born is not None:
        days = max(0, clock.now(root) - born) // clock.day_minutes(clock.calendar(root))
    out = _fill(D["story_head"], {"hero": _txt(rec.get("hero")) or legacy.hero_name(root),
                                  "goal": _txt(rec.get("unfinished")) or "-", "legend": _txt(rec.get("legend")) or "-",
                                  "days": "?" if days is None else days})
    out += "\n## Chronicle\n" + _read(root, "CHRONICLE.md").strip()[-D["chronicle_cap"]:] + "\n"
    out += "\n## Quests\n" + "".join(f"- {q['state']}: {q['title']} ({q['giver'] or '-'}, {q['place'] or '-'})\n"
                                     for q in quests.log(root) if q["state"] in ("done", "failed"))
    moves = []
    d = root / "TURNS"
    for p in sorted((p for p in d.iterdir() if p.is_file()) if d.is_dir() else [], key=lambda p: p.name):
        m = re.fullmatch(r"[Tt]?(\d+)\.md", p.name)
        said = _card_get(p.read_text(encoding="utf-8", errors="replace"), ["player_input"]).strip('"') if m else ""
        if said:
            moves.append(f"- T{int(m.group(1)):04d}: {_txt(said)}\n")
    return out + "\n## Moves\n" + "".join(moves[-D["moves_max"]:])


def attach(root, gid: str, name: str, goal: str, legend: str, story: str, source: str) -> dict:
    """A ghost enters this world now (t0 = the clock): its row + its story (GHOSTS/<id>.md). -> {ghost, t0}/{error}."""
    if not is_save(root):
        return {"error": D["err_db"]}
    if ghost(root, gid):
        return {"error": _fill(D["err_exists"], {"id": gid})}
    t0 = clock.now(root)
    with root.save.tx():
        root.save.con.execute(f"INSERT INTO ghost({', '.join(GCOLS)}) VALUES (?,?,?,?,?,?)",
                              (gid, _txt(name), _txt(goal), _txt(legend), t0, source))
        root.save.put(f"{D['story_dir']}/{_gs(gid)}.md", story)
        _save_doc(root)
    return {"ghost": gid, "t0": t0}


def attach_legend(root, rec: dict) -> dict:
    """New Game+: the hall record's hero (already in LEGENDS.md via legacy.ng_plus) becomes a ghost. Its story is the
    pack's GHOST_STORY.md (else a stand-in from the record's deeds)."""
    from ..pack import legacy
    gid = D["id_prefix"] + rec["id"]
    story = _read(root, D["story_doc"]) or (_fill(D["story_head"], {
        "hero": rec["hero"], "goal": rec.get("unfinished") or "-", "legend": _txt(rec.get("legend")) or "-",
        "days": "?" if rec.get("days") is None else rec["days"]}) + "\n## Deeds\n" +
        "".join(f"- {x}\n" for x in rec.get("deeds", []) + rec.get("notable", [])))
    old = _read(root, D["legends_doc"])
    if not _section(old, f"## {gid}"):
        (root / D["legends_doc"]).write_text((old.rstrip("\n") + "\n" if old else legacy.D["legends_head"])
                                             + legacy.legend_section(rec), encoding="utf-8")
    return attach(root, gid, rec["hero"], rec.get("unfinished", ""), rec.get("legend") or rec.get("remembered", ""),
                  story, "legend")


def import_pack(root, path) -> dict:
    """Async multiplayer: a friend's exported pack -> its hero walks THIS world as a ghost (LEGENDS.md card from the
    pack's FORMER_HERO.md + its GHOST_STORY.md). -> {ghost, t0} or {error}."""
    from ..pack import worldpack
    try:
        doc = worldpack.read(Path(path))
    except (OSError, ValueError) as e:
        return {"error": str(e)}
    story = doc["files"].get(D["story_doc"], "")
    if not story.strip():
        return {"error": D["err_story"]}
    f = _table(story)
    hero = _txt(f.get("hero")) or "the stranger"
    base = D["id_prefix"] + (_slug(hero) or "hero")
    old = _read(root, D["legends_doc"])
    gid, n = base, 2
    while ghost(root, gid) or _section(old, f"## {gid}"):
        gid, n = f"{base}-{n}", n + 1
    card = doc["files"].get("FORMER_HERO.md", "").strip()[:D["card_cap"]]
    from ..pack import legacy
    (root / D["legends_doc"]).write_text((old.rstrip("\n") + "\n" if old else legacy.D["legends_head"]) + _fill(
        D["legend_card"], {"id": gid, "hero": hero, "goal": f.get("goal") or "-", "card": card}), encoding="utf-8")
    return attach(root, gid, hero, f.get("goal", ""), f.get("legend", ""), story, "pack")


def load_beats(root, gid: str, ai) -> dict:
    """The extraction pass's JSON {beats: [...]} -> validated + stored (bad beats are listed, never stored; a beat may
    only need beats before it). -> {stored: [ids], errors: [[label, why]]} or {error}."""
    g = ghost(root, gid)
    if not g:
        return {"error": _fill(D["err_none"], {"id": gid})}
    items = ai.get("beats") if isinstance(ai, dict) else ai
    items = items[:D["max_beats"]] if isinstance(items, list) else []
    rf, dm = refs(root, gid), clock.day_minutes(clock.calendar(root))
    known = {b["id"] for b in beats(root, gid)}
    out, errs = [], []
    for i, b in enumerate(items, 1):
        got, e = validate(rf, b, g["t0"], dm, known)
        if got and got["id"] in known:
            e = [f"id: '{got['id']}' is taken"]
        if e:
            errs.append([b.get("id") if isinstance(b, dict) and isinstance(b.get("id"), str) else f"#{i}", "; ".join(e)])
            continue
        known.add(got["id"])
        out.append(got)
    if out:
        _insert(root, out)
    return {"stored": [b["id"] for b in out], "errors": errs}


# ---------------------------------------------------------------- every turn: replay + the butterfly check

def _npc_op(root, e: dict) -> dict | None:
    from ..core import tools
    head, _, body = crew.cards(root).get(e["npc"], "").partition("\n")
    if not head.startswith("## "):
        return None   # ponytail: cards in NPCS/<file>.md are not patched (no Records op for a card file's rows)
    for k, v in sorted(e["set"].items()):
        body = tools.patch_row(body, k, v)
    return {"file": "NPCS.md", "heading": head.strip(), "op": "section", "text": body}


def _ops(root, b: dict, seen: bool) -> tuple[list[dict], list[list]]:
    """A firing beat's Records ops: its effects (npc sugar -> the card's section) + what the ghost (and a witnessing
    hero) now knows."""
    why, ops, rej = f"ghost beat {b['id']} (ghost, code)", [], []
    for e in b["effects"]:
        op = _npc_op(root, e) if e["op"] == "npc" else dict(e)
        if op is None:
            rej.append([json.dumps(e, ensure_ascii=False, sort_keys=True), f"{e['npc']}: no card section in NPCS.md"])
            continue
        op["why"] = op.get("why") or why
        ops.append(op)
    for owner in [b["ghost"]] + ([HERO] if seen else []):
        ops.append({"file": "KNOWLEDGE.md", "op": "row", "values": {"class": "character-known", "content": b["what"],
                                                                     "owner": owner}, "why": why})
    return ops, rej


def tick(root) -> dict:
    """After the turn's clock advance (and Records commit): check every pending beat against the live world (broken ->
    diverged, with the hero's act that broke it), then fire the due beats whose needs hold, in time order (effects via
    Records onto the current turn). -> {fired [{id, ghost, seen, what, place}], diverged [{id, ghost, reason, cause}],
    cast [ghost ids now with the hero], rejected [[request, why]]}."""
    out = {"fired": [], "diverged": [], "cast": [], "rejected": []}
    if not is_save(root) or not ghosts(root):
        return out
    now, lv = clock.now(root), live(root)
    for b in [b for b in beats(root) if b["state"] == "pending"]:
        due = b["at"] <= now
        res = [broken(n, lv, due) for n in b["needs"]]
        bad = next(((r, n) for r, n in zip(res, b["needs"]) if r not in ("", "wait")), None)
        if bad:
            cause = _cause(root, subjects(bad[1]))
            _set(root, b["id"], state="diverged", reason=bad[0], cause=cause)
            lv["beats"][b["id"]] = "diverged"
            out["diverged"].append({"id": b["id"], "ghost": b["ghost"], "reason": bad[0], "cause": cause})
            if cause:   # the ghost remembers the stranger who bent its path (its rewrites come from this)
                out["rejected"] += records.apply(root, [{"file": "KNOWLEDGE.md", "op": "row", "why": f"ghost {b['id']} (code)",
                    "values": {"class": "character-known", "owner": b["ghost"],
                               "content": _txt(_fill(D["remember"], {"hero": HERO, "cause": cause, "reason": bad[0]}))}}],
                    {}, turn_file=False)["rejected"]
            continue
        if not due or "wait" in res:
            continue
        seen = b["place"] in lv["here"]
        ops, rej = _ops(root, b, seen)
        rep = records.apply(root, ops, {}, turn_file=False)
        _set(root, b["id"], state="done", fired=now, seen=int(seen))
        out["fired"].append({"id": b["id"], "ghost": b["ghost"], "seen": seen, "what": b["what"], "place": b["place"]})
        out["rejected"] += rej + rep["rejected"]
        if seen and b["ghost"] not in out["cast"]:
            out["cast"].append(b["ghost"])
        lv = live(root)   # its effects may break (or free) the beats after it
    return out


def apply_rewrites(root, gid: str, ai) -> dict:
    """The ghost agent's answer for its diverged beats {rewrites: [{id, beat: {...}} | {id, drop: true} |
    {id, keep: true}]}: a rewrite replaces the beat (old -> rewritten, new '<id>-rN' pending, src = old); keep = back to
    pending if its needs hold now. Every later pending beat that needs a changed beat or touches its effects' subjects
    is flagged (diverged, 'review') for the next wave. -> {rewritten, dropped, kept, flagged, errors}."""
    g = ghost(root, gid)
    if not g:
        return {"error": _fill(D["err_none"], {"id": gid})}
    items = ai.get("rewrites") if isinstance(ai, dict) else ai
    out = {"rewritten": [], "dropped": [], "kept": [], "flagged": [], "errors": []}
    rf, dm, now = refs(root, gid), clock.day_minutes(clock.calendar(root)), clock.now(root)
    bs = {b["id"]: b for b in beats(root, gid)}
    changed = []
    for i, r in enumerate(items if isinstance(items, list) else [], 1):
        bid = _beat_ref(gid, r.get("id")) if isinstance(r, dict) else ""
        b = bs.get(bid)
        if not b or b["state"] != "diverged":
            out["errors"].append([bid or f"#{i}", "not a diverged beat of this ghost"])
            continue
        if r.get("drop") is True:
            _set(root, bid, state="dropped")
            b["state"] = "dropped"
            out["dropped"].append(bid)
            changed.append(b)
        elif r.get("keep") is True:
            lv = live(root)
            bad = [x for x in (broken(n, lv, b["at"] <= now) for n in b["needs"]) if x not in ("", "wait")]
            if bad:
                out["errors"].append([bid, "still broken: " + bad[0]])
                continue
            _set(root, bid, state="pending", reason="", cause="")
            b["state"] = "pending"
            out["kept"].append(bid)
        else:
            got, e = validate(rf, r.get("beat"), g["t0"], dm, set(bs))
            if e:
                out["errors"].append([bid, "; ".join(e)])
                continue
            k = 1
            while f"{bid}-r{k}" in bs:
                k += 1
            got.update(id=f"{bid}-r{k}", src=bid)
            _insert(root, [got])
            _set(root, bid, state="rewritten")
            b["state"] = "rewritten"
            bs[got["id"]] = got
            out["rewritten"].append(got["id"])
            changed.append(b)
    th = ai.get("toward_hero") if isinstance(ai, dict) else None
    if isinstance(th, dict) and _txt(th.get("feeling")):   # gratitude / grudge / trust / fear toward the hero
        tr = th["trust"] if _int(th.get("trust")) is not None and 0 <= th["trust"] <= 100 else 50
        feel, why = _txt(th["feeling"], 40), f"ghost {gid} (toward the hero)"
        rep = records.apply(root, [
            {"file": "KNOWLEDGE.md", "op": "row", "why": why, "values": {
                "class": "character-known", "owner": gid, "content": _fill(D["feel_row"], {"feeling": feel, "hero": HERO, "trust": tr})}},
            {"file": "RELATIONSHIPS.md", "op": "row", "why": why, "values": {"source": gid, "target": HERO, "trust": str(tr)}}],
            {}, turn_file=False)
        out["feeling"] = {"feeling": feel, "trust": tr}
        out["errors"] += rep["rejected"]
    for x in changed:
        touch = (_js(x["effects"]) + " " + " ".join(x["who"])).lower()
        for y in sorted(bs.values(), key=lambda b: (b["at"], b["ord"])):
            if y["state"] != "pending" or y["src"] == x["id"] or y["at"] < x["at"]:
                continue
            if any(n["kind"] == "beat" and n["beat"] == x["id"] for n in y["needs"]) or \
                    any(len(s) >= 3 and s.lower() in touch for n in y["needs"] for s in subjects(n)):
                why = _fill(D["why"]["review"], {"beat": x["id"], "state": x["state"]})
                _set(root, y["id"], state="diverged", reason=why, cause="")
                y["state"] = "diverged"
                out["flagged"].append(y["id"])
    return out


# ---------------------------------------------------------------- what the world, the hero and the ghost see

def _names(root) -> dict:
    return {i: n for i, n in refs(root)["places"]}


def _date(m, cal) -> str:
    return clock.render(m, cal) if m is not None else "?"


def present(root) -> list[list[str]]:
    """[ghost id, name] of each ghost the hero is with now: its last beat fired here, seen, within `linger` minutes
    (integration: these join crew.cast; their inputs come from agent_input)."""
    now, here, out = clock.now(root), here_chain(root), []
    for g in ghosts(root):
        done = sorted((b for b in beats(root, g["id"]) if b["state"] == "done"), key=lambda b: (b["fired"], b["ord"]))
        if done and done[-1]["seen"] and done[-1]["place"] in here and now - done[-1]["fired"] <= D["linger"]:
            out.append([g["id"], g["name"]])
    return out


def changes(root) -> list[dict]:
    """The hero's acts that turned a ghost off its old path (for /why + /ghost): {ghost, beat, cause, what} — what =
    the beat only when the world saw it (public / witnessed), else ''."""
    return [{"ghost": b["ghost"], "beat": b["id"], "cause": b["cause"], "what": b["what"] if b["public"] or b["seen"] else ""}
            for b in sorted(beats(root), key=lambda b: b["ord"]) if b["cause"]]


def versions(root, gid: str, known_only: bool = True) -> list[dict]:
    """Original vs now (/ghost, lineage hand-back): each ORIGINAL beat the world bent, beside its current version and
    the hero's act that bent it: {beat, was, now, state, cause, reason}. known_only = only what the hero could know
    (a hidden beat reads 'a hidden path')."""
    bs = beats(root, gid)
    by, succ = {b["id"]: b for b in bs}, {b["src"]: b["id"] for b in bs if b["src"]}
    vis = lambda x: x["what"] if not known_only or x["public"] or x["seen"] else D["view_hidden"]   # noqa: E731
    out = []
    for b in sorted((b for b in bs if not b["src"]), key=lambda b: b["ord"]):
        cur, seen = b, set()
        while cur["state"] == "rewritten" and cur["id"] in succ and cur["id"] not in seen:
            seen.add(cur["id"])
            cur = by[succ[cur["id"]]]
        if cur is b and b["state"] in ("pending", "done"):
            continue
        now = vis(cur) if cur is not b else D["now_word"].get(b["state"], b["state"])
        out.append({"beat": b["id"], "was": vis(b), "now": now, "state": cur["state"],
                    "cause": b["cause"] or cur["cause"], "reason": b["reason"]})
    return out


def fate(root, gid: str) -> dict:
    """The ghost's FATE beat (id '<ghost>-fate-...', the latest) now: {beat, was, now, state}; {} when it has none."""
    pre = _gs(gid) + "-" + D["fate_prefix"]
    orig = [b for b in beats(root, gid) if not b["src"] and b["id"].startswith(pre)]
    if not orig:
        return {}
    b = max(orig, key=lambda b: (b["at"], b["ord"]))
    v = next((x for x in versions(root, gid, False) if x["beat"] == b["id"]), None)
    return {"beat": b["id"], "was": b["what"], "now": v["now"] if v else b["what"], "state": v["state"] if v else b["state"]}


def facts_lines(root) -> str:
    """CODE FACTS (clock.register at integration): each ghost, its drift, where the hero last saw it, if it is HERE,
    the next public beat (a rumour), the hero's recent deeds that turned it."""
    if not is_save(root) or not ghosts(root):
        return ""
    cal, names, here_ids = clock.calendar(root), _names(root), [g for g, _ in present(root)]
    lines, ch = [], changes(root)
    for g in ghosts(root):
        bs = beats(root, g["id"])
        lines.append(_fill(D["fact_ghost"], {"name": g["name"], "id": g["id"], "goal": g["goal"] or "-", "drift": drift_of(bs)}))
        done = sorted((b for b in bs if b["state"] == "done"), key=lambda b: (b["fired"], b["ord"]))
        if g["id"] in here_ids:
            lines.append(_fill(D["fact_here"], {"name": g["name"], "what": done[-1]["what"]}))
        known = [b for b in done if b["seen"] or b["public"]]
        lines.append(_fill(D["fact_seen"], {"name": g["name"], "place": names.get(known[-1]["place"], known[-1]["place"]),
                                            "when": _date(known[-1]["fired"], cal)}) if known else
                     _fill(D["fact_unseen"], {"name": g["name"]}))
        nxt = next((b for b in bs if b["state"] == "pending" and b["public"]), None)
        if nxt:
            lines.append(_fill(D["fact_next"], {"name": g["name"], "place": names.get(nxt["place"], nxt["place"]),
                                                "date": _date(nxt["at"], cal), "what": nxt["what"]}))
        for c in [c for c in ch if c["ghost"] == g["id"]][-D["recent_max"]:]:
            lines.append(_fill(D["fact_changed"], {"cause": c["cause"], "name": g["name"],
                                                   "what": _fill(D["fact_changed_what"], {"what": c["what"]}) if c["what"] else ""}))
    return "\n".join(lines)


def view(root) -> str:
    """/ghost: what the hero knows of each ghost (no hidden beats)."""
    gs = ghosts(root)
    if not gs:
        return D["view_none"]
    cal, names, lines, ch = clock.calendar(root), _names(root), [D["view_head"]], changes(root)
    for g in gs:
        bs = beats(root, g["id"])
        done = sorted((b for b in bs if b["state"] == "done"), key=lambda b: (b["fired"], b["ord"]))
        lines.append(_fill(D["view_ghost"], {"name": g["name"], "id": g["id"], "goal": g["goal"] or "-", "drift": drift_of(bs),
                                             "done": len(done), "pending": sum(b["state"] == "pending" for b in bs)}))
        known = [b for b in done if b["seen"] or b["public"]]
        if known:
            lines.append(_fill(D["view_where"], {"where": names.get(known[-1]["place"], known[-1]["place"])}))
        lines += [_fill(D["view_deed"], {"date": _date(b["fired"], cal), "what": b["what"], "place": names.get(b["place"], b["place"])})
                  for b in known]
        nxt = next((b for b in bs if b["state"] == "pending" and b["public"]), None)
        if nxt:
            lines.append(_fill(D["view_next"], {"date": _date(nxt["at"], cal), "what": nxt["what"],
                                                "place": names.get(nxt["place"], nxt["place"])}))
        lines += [_fill(D["view_change"], {"cause": c["cause"], "what": ": " + (c["what"] or D["view_hidden"])})
                  for c in ch if c["ghost"] == g["id"]]
        lines += [_fill(D["view_was"], {"was": x["was"], "now": x["now"],
                                        "cause": _fill(D["view_was_cause"], {"cause": x["cause"]}) if x["cause"] else ""})
                  for x in versions(root, g["id"])]
    return "\n".join(lines)


def remembered(root, gid: str) -> dict:
    """The world remembers the ghost (data only; integration feeds codex.add + LEGENDS.md): a codex lore proposal (its
    legend, a statue, the rumours), rumour lines, LEGENDS fact lines of the deeds the world saw."""
    g = ghost(root, gid)
    if not g:
        return {"codex": [], "rumours": [], "legend_facts": []}
    cal, names, bs = clock.calendar(root), _names(root), beats(root, gid)
    seen = sorted((b for b in bs if b["state"] == "done" and (b["public"] or b["seen"])), key=lambda b: (b["fired"], b["ord"]))
    pl = lambda b: names.get(b["place"], b["place"])   # noqa: E731
    rumours = [_fill(D["rumour"], {"name": g["name"], "what": b["what"], "place": pl(b), "date": _date(b["fired"], cal)})
               for b in seen][-D["rumours_max"]:]
    epitaph = _card_get(_section(_read(root, D["legends_doc"]), f"## {gid}"), ["epitaph"])
    secs = ([{"text": g["legend"], "keys": [g["name"]]}] if g["legend"] else []) + \
        ([{"text": _fill(D["statue"], {"name": g["name"], "place": pl(bs[0]), "epitaph": epitaph}), "keys": [g["name"], "statue"]}]
         if epitaph and bs else []) + [{"text": r, "keys": [g["name"]]} for r in rumours]
    return {"codex": [{"id": "codex:" + _gs(gid), "kind": "lore", "title": g["name"], "sections": secs[:D["codex_max"]]}] if secs else [],
            "rumours": rumours,
            "legend_facts": [_fill(D["legend_fact"], {"date": _date(b["fired"], cal), "name": g["name"], "what": b["what"],
                                                      "place": pl(b)}) for b in seen]}


def _plan(b: dict | None, cal, names) -> str:
    return f"{_date(b['at'], cal)} at {names.get(b['place'], b['place'])}: {b['what']}" if b else D["agenda_none"]


def agent_input(root, gid: str) -> dict:
    """The ghost's own Cast agent inputs (crew.npc_inputs shape): its LEGENDS card, what IT knows (its KNOWLEDGE rows:
    its own deeds), its relations, and an agenda = its goal + the next beat of its old path + what it has lived."""
    g = ghost(root, gid) or {"name": gid, "goal": ""}
    inp = crew.npc_inputs(root, gid)
    cal, names, bs = clock.calendar(root), _names(root), beats(root, gid)
    card = _section(_read(root, D["legends_doc"]), f"## {gid}")
    lived = [b["what"] for b in sorted((b for b in bs if b["state"] == "done"), key=lambda b: (b["fired"], b["ord"]))][-3:]
    inp.update(name=g["name"], card=crew._cap(card, D["card_cap"]) or "(no card)", agenda=_fill(D["agenda"], {
        "goal": g["goal"] or "-", "plan": _plan(next((b for b in bs if b["state"] == "pending"), None), cal, names),
        "lived": "; ".join(lived) or "-"}))
    return inp


def _ai_beat(b: dict, t0: int, dm: int) -> dict:
    """A stored beat in the form the AI writes (day / hour after t0) — also valid input to validate()."""
    off = max(0, b["at"] - t0)
    return {"id": b["id"], "day": off // dm, "hour": off % dm // 60, "where": b["place"], "who": b["who"], "what": b["what"],
            "public": b["public"], "needs": b["needs"], "effects": b["effects"]}


def _world_vars(root, gid: str) -> dict:
    rf = refs(root, gid)
    m = D["refs_max"]
    return {"places": "\n".join(f"- {i} = {n}" for i, n in rf["places"][:m]) or "-",
            "npcs": ", ".join(rf["npcs"][:m]) or "-", "quests": ", ".join(rf["quests"][:m]) or "-",
            "factions": ", ".join(rf["factions"][:m]) or "-", "tiers": ", ".join(t[1] for t in TIERS),
            "max_beats": D["max_beats"], "needs_max": D["needs_max"], "effects_max": D["effects_max"], "id": gid}


def extract_vars(root, gid: str) -> dict:
    """The extraction pass's facts (prompts/ghost/extract.md): the old story + this world's refs."""
    g = ghost(root, gid)
    return {**_world_vars(root, gid), "hero": g["name"], "goal": g["goal"] or "-",
            "start": clock.render(g["t0"], clock.calendar(root)),
            "story": _read(root, f"{D['story_dir']}/{_gs(gid)}.md").strip() or "-"}


def rewrite_vars(root, gid: str) -> dict:
    """The ghost agent's rewrite pass (prompts/ghost/rewrite.md): ONLY what the ghost knows — its card, its goal, what it
    lived, the beats that no longer fit (what it found changed), its path ahead."""
    g, cal = ghost(root, gid), clock.calendar(root)
    dm, bs = clock.day_minutes(cal), beats(root, gid)
    js = lambda b: _js(_ai_beat(b, g["t0"], dm))   # noqa: E731
    return {**_world_vars(root, gid), "hero": g["name"], "goal": g["goal"] or "-", "now": clock.render(clock.now(root), cal),
            "now_day": max(0, clock.now(root) - g["t0"]) // dm,
            "card": _section(_read(root, D["legends_doc"]), f"## {gid}") or "-",
            "lived": "\n".join(f"- {_date(b['fired'], cal)}: {b['what']}" for b in bs if b["state"] == "done") or "-",
            "diverged": "\n".join(f"- {js(b)}\n  no longer fits: {b['reason']}" for b in bs if b["state"] == "diverged") or "-",
            "ahead": "\n".join(f"- {js(b)}" for b in bs if b["state"] == "pending") or "-",
            "met": "\n".join(f"- {b['cause']}: {b['reason']}" for b in bs if b["cause"]) or D["met_none"]}


def extract_prompt(root, gid: str) -> str:
    """Needs make_promptpack.py to have sealed prompts/ghost/extract.md (integration)."""
    from ..ai import prompts
    return _fill(prompts.get("ghost/extract"), extract_vars(root, gid))


def rewrite_prompt(root, gid: str) -> str:
    """Needs make_promptpack.py to have sealed prompts/ghost/rewrite.md (integration)."""
    from ..ai import prompts
    return _fill(prompts.get("ghost/rewrite"), rewrite_vars(root, gid))


def guard(changes_: list) -> list[list]:
    """AI change requests Records must refuse: writes to GHOST.md / GHOST_STORY.md / GHOSTS/ (code keeps them)."""
    own, d = {D["doc"].lower(), D["story_doc"].lower()}, D["story_dir"].lower() + "/"
    out = []
    for c in changes_ or []:
        f = str(c.get("file") or "").replace("\\", "/").strip().lstrip("/").lower() if isinstance(c, dict) else ""
        if f and (f in own or f.startswith(d)):
            out.append([json.dumps(c, ensure_ascii=False, sort_keys=True), f"{c['file']} is kept by code (ghost)"])
    return out


# ---------------------------------------------------------------- self-check (parity vectors)

VEC = Path(__file__).parent.parent / "data" / "ghost_vectors.json"


def _scenario(v: dict) -> dict:
    """A world, a friend's pack imported as a ghost, its beats, replay, the hero breaking two beats (a death, a theft),
    the rewrite wave, the cascade, CODE FACTS, the view, what the world remembers, the .md round trip."""
    from ..core import store
    sc, got = v["scenario"], {}
    with store.tempdir() as d:
        save = store.Save.open(Path(d) / "vale")
        root = save.root
        assert world.store_world(save, v["world"]) == []
        for name, text in sc["files"].items():
            (root / name).write_text(text, encoding="utf-8")
        clock.set_now(root, sc["t0"])
        pack = Path(d) / "friend.lbworld"
        pack.write_bytes(bytes.fromhex(v["pack_hex"]))
        got["import"] = import_pack(root, pack)
        got["import_bad"] = import_pack(root, Path(d) / "nope.lbworld")
        gid = got["import"]["ghost"]
        got["refs"] = refs(root, gid)
        got["extract_vars"] = extract_vars(root, gid)
        got["load"] = load_beats(root, gid, sc["beats"])
        got["tick0"] = tick(root)
        clock.set_now(root, sc["t0"] + sc["step"])
        got["tick1"] = tick(root)
        got["present"] = present(root)
        got["agent"] = agent_input(root, gid)
        # the hero acts: kills an NPC a later beat needs, takes an item a later beat needs left in the world
        got["hero_turn"] = records.apply(root, sc["hero_changes"], {"player_input": "I settle it."})
        got["tick2"] = tick(root)
        got["facts"] = facts_lines(root)
        got["rewrite_vars"] = rewrite_vars(root, gid)
        got["rewrites"] = apply_rewrites(root, gid, sc["rewrites"])
        clock.set_now(root, sc["t0"] + sc["step"] * 3)
        got["tick3"] = tick(root)
        got["beats"] = beats(root, gid)
        got["drift"] = drift_of(got["beats"])
        got["facts2"] = facts_lines(root)
        got["view"] = view(root)
        got["changes"] = changes(root)
        got["story"] = story_doc(root)
        got["remembered"] = remembered(root, gid)
        got["legend"] = attach_legend(root, sc["legend"])
        got["legend_again"] = attach_legend(root, sc["legend"])
        got["ghosts"] = ghosts(root)
        got["guard"] = guard(sc["guard"])
        got["doc"] = save.get(D["doc"]).decode("utf-8")
        got["legends"] = (root / D["legends_doc"]).read_text(encoding="utf-8")
        got["knowledge"] = (root / "KNOWLEDGE.md").read_text(encoding="utf-8")
        got["npcs"] = (root / "NPCS.md").read_text(encoding="utf-8")
        with save.tx():
            save.con.execute("DROP TABLE ghost")
            save.con.execute("DROP TABLE ghost_beat")
        got["reimport"] = json.loads(json.dumps(beats(root, gid))) == got["beats"]
    return json.loads(json.dumps(got))


def _vision(v: dict) -> dict:
    """Core vision: the new hero bends a ghost's life. Kill the assassin (the mentor lives: 'grief' diverges and the
    ghost's death never comes), steal its sword (its triumph fails), befriend it (its duel turns; the rewrite answer
    carries gratitude), learn its secret (the blackmail breaks). Original vs now + the fate beats come back."""
    from ..core import store
    sc, got = v["vision"], {}
    with store.tempdir() as d:
        save = store.Save.open(Path(d) / "vale")
        root = save.root
        assert world.store_world(save, v["world"]) == []
        for name, text in {**v["scenario"]["files"], **sc["files"]}.items():
            (root / name).write_text(text, encoding="utf-8")
        clock.set_now(root, sc["t0"])
        gid = sc["ghost"]
        got["attach"] = attach(root, gid, "Ash", "avenge the mentor", "", "story", "pack")
        got["load"] = load_beats(root, gid, sc["beats"])
        for i, ch in enumerate(sc["acts"]):   # one hero turn per act, a tick after each
            records.apply(root, ch, {"player_input": f"act {i}"})
            got[f"tick_act{i}"] = tick(root)
        clock.set_now(root, sc["t0"] + sc["step"] * 3)
        got["tick_later"] = tick(root)
        got["rewrite_vars_met"] = rewrite_vars(root, gid)["met"]
        got["rewrites"] = apply_rewrites(root, gid, sc["rewrites"])
        clock.set_now(root, sc["t0"] + sc["step"] * 6)
        got["tick_end"] = tick(root)
        got["versions"] = versions(root, gid)
        got["versions_all"] = versions(root, gid, False)
        got["fate"] = fate(root, gid)
        got["states"] = {b["id"]: b["state"] for b in beats(root, gid)}
        got["knowledge"] = (root / "KNOWLEDGE.md").read_text(encoding="utf-8")
        got["view"] = view(root)
    return json.loads(json.dumps(got))


def _make_pack(v: dict) -> None:
    from ..pack import securepack, worldpack
    doc = {"files": v["pack_files"], "format": worldpack.FORMAT, "name": "Friend's world", "version": worldpack.VERSION}
    v["pack_hex"] = securepack.seal(json.dumps(doc, ensure_ascii=False).encode("utf-8"), worldpack.pack_key()).hex()


def check(regen: bool = False) -> None:
    v = json.loads(VEC.read_text(encoding="utf-8"))
    if regen or not v.get("pack_hex"):
        _make_pack(v)
    pure = (("broken", lambda c: broken(*c[:3])), ("validate", lambda c: list(validate(c[0], c[1], c[2], c[3], set(c[4])))),
            ("drift", lambda c: drift_of(c[0])), ("table", lambda c: _table(c[0])))
    for k, fn in pure:
        for c in v[k]:
            if regen:
                c[-1] = json.loads(json.dumps(fn(c)))
            assert json.loads(json.dumps(fn(c))) == c[-1], (k, c, fn(c))
    got = _scenario(v)
    vis = _vision(v)
    if regen:
        v["vision_want"] = vis
        v["want"] = got
        VEC.write_text(json.dumps(v, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print("ghost vectors regenerated")
        return
    for k, w in v["want"].items():
        assert got[k] == w, (k, got[k], w)
    for k, w in v["vision_want"].items():
        assert vis[k] == w, (k, vis[k], w)
    st, g = vis["states"], v["vision"]["ghost"].split(":", 1)[1]
    assert st[f"{g}-grief"] == "dropped" and st[f"{g}-fate-death"] != "done", st          # the mentor lives, so does Ash
    assert st[f"{g}-fate-triumph"] == "diverged" and st[f"{g}-blackmail"] == "diverged", st   # sword stolen, secret out
    assert vis["rewrites"]["feeling"]["feeling"] == "gratitude" and "gratitude" in vis["knowledge"], vis["rewrites"]
    assert "T000" in vis["rewrite_vars_met"] and any(x["cause"] for x in vis["versions"])
    # invariants: replay fires, the hero's acts diverge beats with their cause, rewrites cascade, nothing hidden leaks
    assert got["import"].get("ghost") and got["import_bad"].get("error") and got["load"]["errors"]
    assert got["tick1"]["fired"] and got["tick1"]["cast"] == [gid := got["import"]["ghost"]] and got["present"]
    assert {d["cause"][:5] for d in got["tick2"]["diverged"]} <= {"T0001"} and any(d["cause"] for d in got["tick2"]["diverged"])
    assert got["rewrites"]["rewritten"] and got["rewrites"]["dropped"] and got["rewrites"]["flagged"]
    assert got["tick3"]["fired"] and 0 < got["drift"] <= 100 and got["reimport"]
    assert got["legend"].get("ghost") and got["legend_again"].get("error") and len(got["guard"]) == 2
    assert all(b["what"] in got["view"] for b in got["beats"] if b["state"] == "done" and (b["seen"] or b["public"]))
    assert not any(b["what"] in got["view"] for b in got["beats"] if not (b["seen"] or b["public"]))
    print("ghost check ok", gid)


if __name__ == "__main__":
    check("--regen" in sys.argv)
