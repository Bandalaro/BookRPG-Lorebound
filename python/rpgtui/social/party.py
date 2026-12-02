"""Party companions (docs/features/party-companions.md, Phase 3 wave 1). Up to `cap` companions travel with the hero;
each is its own NPC agent in the crew (the AI decides who they are, banter, personal quests, how they react).

Code owns the `party` table in game.db (crew-only state, like agenda): membership (joined / away / left), loyalty (a
bounded meter with named bands; the AI proposes deltas from story beats, code clamps them per turn), the companion's
skills + gear lists and the id of their personal quest (a quest id string; quests.py owns quests). Code decides:
join validation (cap, must be a carded NPC), low loyalty (warned in CODE FACTS first, may leave on its own only on a
later turn), who can keep watch at rest (feeds needs.sleep(watch=...)), and the CODE FACTS lines.

Change request (Records dispatches op "party" to apply_op, inside the turn's transaction):
  {"op":"party","act":"join","npc":"npc:ann-vey","quest":"quest:lost-brother"}
  {"op":"party","act":"leave","npc":..,"by":"hero"|"self"}     self = the companion walks out (needs may_leave)
  {"op":"party","act":"away"|"back","npc":..}                  sent off on an errand / rejoins the hero
  {"op":"party","act":"loyalty","npc":..,"delta":5,"why":".."}
  {"op":"party","act":"skills"|"gear","npc":..,"add":[..],"remove":[..]}
  {"op":"party","act":"quest","npc":..,"quest":"quest:x"}      "" clears

Tuning + text: data/party.json. Twin: rust/src/social/party.rs (data/party_vectors.json). Self-check: `python -m rpgtui.social.party`
(--regen rewrites the expected values).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from . import crew
from ..power import skillfx
from ..core.store import is_save

D = json.loads((Path(__file__).parent.parent / "data" / "party.json").read_text(encoding="utf-8"))
L, T = D["loyalty"], D["text"]
COLS = ("npc", "name", "status", "loyalty", "skills", "gear", "quest", "joined_turn", "warned_turn", "moved_turn",
        "moved")
SCHEMA = ("CREATE TABLE IF NOT EXISTS party (npc TEXT PRIMARY KEY, name TEXT, status TEXT, loyalty INTEGER, "
          "skills TEXT, gear TEXT, quest TEXT, joined_turn INTEGER, warned_turn INTEGER, moved_turn INTEGER, "
          "moved INTEGER)")


DOC = "PARTY.md"   # the table's .md copy (phase3-wave1-integration.md): export / skill saves / world packs carry it


def ensure_schema(con) -> None:
    """Create the party table; a save without it (new, or just imported from .md) fills it from PARTY.md."""
    if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='party'").fetchone():
        return
    con.execute(SCHEMA)
    r = con.execute("SELECT body FROM doc WHERE path=?", (DOC,)).fetchone()
    for line in (bytes(r[0]).decode("utf-8", errors="replace") if r else "").split("\n"):
        c = [x.strip() for x in line.strip().strip("|").split("|")]
        if len(c) == len(COLS) and c[0].startswith("npc:") and all(x.lstrip("-").isdigit() for x in (c[3], *c[7:])):
            con.execute(f"INSERT OR REPLACE INTO party({', '.join(COLS)}) VALUES ({', '.join('?' * len(COLS))})",
                        (*c[:3], int(c[3]), c[4], c[5], c[6], *map(int, c[7:])))


def _save_doc(root) -> None:
    """Rewrite PARTY.md from the table (inside the caller's transaction)."""
    rows = root.save.con.execute(f"SELECT {', '.join(COLS)} FROM party ORDER BY joined_turn, npc").fetchall()
    cell = lambda x: "" if x is None else " ".join(str(x).split()).replace("|", "/")   # noqa: E731
    root.save.put(DOC, D["doc_head"] + "".join("| " + " | ".join(cell(x) for x in r) + " |\n" for r in rows))


def _fill(s: str, v: dict) -> str:
    for k, x in v.items():
        s = s.replace("{" + k + "}", str(x))
    return s


def _clean(v, n: int) -> str:
    """A string from the AI, whitespace collapsed, at most n chars (anything not a string -> "")."""
    return " ".join(v.split())[:n] if isinstance(v, str) else ""


# ---------------------------------------------------------------- the table

def _all(root) -> list[dict]:
    if not is_save(root):
        return []
    s = root.save
    with s.lock:
        ensure_schema(s.con)
        rows = s.con.execute(f"SELECT {', '.join(COLS)} FROM party ORDER BY joined_turn, npc").fetchall()
    out = []
    for r in rows:
        d = dict(zip(COLS, r))
        d["skills"], d["gear"] = json.loads(d["skills"] or "[]"), json.loads(d["gear"] or "[]")
        out.append(d)
    return out


def _put(root, d: dict) -> None:
    v = dict(d, skills=json.dumps(d["skills"], ensure_ascii=False, separators=(",", ":")),
             gear=json.dumps(d["gear"], ensure_ascii=False, separators=(",", ":")))
    with root.save.tx():
        ensure_schema(root.save.con)
        root.save.con.execute(f"INSERT OR REPLACE INTO party({', '.join(COLS)}) VALUES ({', '.join('?' * len(COLS))})",
                              [v[c] for c in COLS])
        _save_doc(root)


def members(root) -> list[dict]:
    """Companions in the party (with the hero or away), in join order."""
    return [d for d in _all(root) if d["status"] in ("joined", "away")]


def present(root) -> list[tuple[str, str]]:
    """(npc id, name) of companions with the hero: the crew's cast should always include them."""
    return [(d["npc"], d["name"]) for d in members(root) if d["status"] == "joined"]


def band(loyalty: int) -> str:
    return [name for thr, name in D["bands"] if loyalty >= thr][-1]


def can_watch(d: dict) -> bool:
    return d["status"] == "joined" and d["loyalty"] >= L["watch_min"]


def watch(root) -> bool:
    """Someone keeps watch while the hero sleeps: needs.sleep(..., watch=party.watch(root))."""
    return any(can_watch(d) for d in members(root))


def may_leave(d: dict, turn: int) -> bool:
    """Low loyalty lets a companion leave on its own, only after CODE FACTS warned on an earlier turn."""
    return d["loyalty"] < L["leave_below"] and 0 < (d["warned_turn"] or 0) < turn


# ---------------------------------------------------------------- change requests

def _items(v) -> list[str]:
    v = [v] if isinstance(v, str) else v if isinstance(v, list) else []
    return [x for x in (_clean(x, D["item_len"]) for x in v) if x]


def _delta(v) -> int:
    s = str(v).strip() if isinstance(v, (int, str)) and not isinstance(v, bool) else ""
    if not re.fullmatch(r"[+-]?[0-9]{1,6}", s):
        raise ValueError("loyalty needs a whole-number delta")
    return int(s)


def apply_op(root, c: dict, turn: int) -> str:
    """Validate + apply one party change request (raises ValueError with the reason when refused). Returns the
    committed-delta text for the turn file."""
    if not is_save(root):
        raise ValueError("party needs a game.db save")
    act, npc = _clean(c.get("act"), 20), _clean(c.get("npc"), 80).lower()
    if act not in D["acts"]:
        raise ValueError(f"unknown party act '{act}' (acts: {', '.join(D['acts'])})")
    row = next((d for d in _all(root) if d["npc"] == npc), None)
    if act == "join":
        cards = crew.cards(root)
        if npc not in cards:
            raise ValueError(f"{npc or '?'} is not a known NPC (no card)")
        if row and row["status"] != "left":
            raise ValueError(f"{npc} is already in the party")
        if len(members(root)) >= D["cap"]:
            raise ValueError(f"the party is full ({D['cap']} companions)")
        quest = _clean(c["quest"], 80) if isinstance(c.get("quest"), str) else row["quest"] if row else ""
        _put(root, {"npc": npc, "name": crew._name(cards[npc], npc), "status": "joined", "loyalty": L["start"],
                    "skills": row["skills"] if row else [], "gear": row["gear"] if row else [], "quest": quest,
                    "joined_turn": turn, "warned_turn": 0, "moved_turn": 0, "moved": 0})
        return f"{crew._name(cards[npc], npc)} joins the party (loyalty {L['start']})"
    if not row or row["status"] == "left":
        raise ValueError(f"{npc or '?'} is not in the party")
    name = row["name"]
    if act == "leave":
        if c.get("by") == "self" and not may_leave(row, turn):
            raise ValueError(f"{name} cannot leave on their own (loyalty {row['loyalty']}, needs < {L['leave_below']} "
                             f"and a warning on an earlier turn)")
        row["status"] = "left"
        what = f"{name} leaves the party"
    elif act in ("away", "back"):
        want = "joined" if act == "away" else "away"
        if row["status"] != want:
            raise ValueError(f"{name} is already {'away' if act == 'away' else 'with the hero'}")
        row["status"] = "away" if act == "away" else "joined"
        what = f"{name} {'goes away' if act == 'away' else 'is back with the hero'}"
    elif act == "loyalty":
        delta, cap = _delta(c.get("delta")), skillfx.val(root, "party.loyalty.turn_cap", L["turn_cap"])
        used = row["moved"] if row["moved_turn"] == turn else 0
        step = max(-cap, min(cap, used + delta)) - used          # per-turn clamp on the summed change
        old = row["loyalty"]
        row["loyalty"] = max(0, min(L["max"], old + step))
        row["moved_turn"], row["moved"] = turn, used + row["loyalty"] - old
        if row["loyalty"] >= L["leave_below"]:
            row["warned_turn"] = 0
        what = f"{name} loyalty {old} -> {row['loyalty']} ({band(row['loyalty'])})" + \
            (f" (asked {delta:+d}, clamped)" if row["loyalty"] - old != delta else "")
    elif act in ("skills", "gear"):
        lst = list(row[act])
        for x in _items(c.get("remove")):
            hit = next((y for y in lst if y.lower() == x.lower()), None)
            if hit is None:
                raise ValueError(f"{name} has no {act} entry '{x}'")
            lst.remove(hit)
        for x in _items(c.get("add")):
            if all(y.lower() != x.lower() for y in lst):
                lst.append(x)
        if len(lst) > D["list_max"]:
            raise ValueError(f"{name} can hold at most {D['list_max']} {act} entries")
        row[act] = lst
        what = f"{name} {act}: {', '.join(lst) or T['none']}"
    else:
        row["quest"] = _clean(c.get("quest"), 80)
        what = f"{name} personal quest: {row['quest'] or T['none']}"
    _put(root, row)
    return what


# ---------------------------------------------------------------- CODE FACTS

def facts_lines(root, turn: int) -> list[str]:
    """One line per companion + low-loyalty warnings. A first warning is stored (warned_turn), so a companion may
    only walk out on a LATER turn: warned first, always."""
    ms = members(root)
    if not ms:
        return []
    out = [_fill(T["head"], {"n": len(ms), "cap": D["cap"]})]
    for d in ms:
        v = {"name": d["name"], "npc": d["npc"], "loyalty": d["loyalty"], "max": L["max"], "band": band(d["loyalty"])}
        out.append(_fill(T["fact"], dict(v, where=T["where"][d["status"]], skills=", ".join(d["skills"]) or T["none"],
                                         gear=", ".join(d["gear"]) or T["none"], quest=d["quest"] or T["none"],
                                         watch=T["watch_yes"] if can_watch(d) else T["watch_no"])))
        if d["loyalty"] < L["leave_below"]:
            if may_leave(d, turn):
                out.append(_fill(T["may_leave"], v))
            else:
                if not d["warned_turn"]:
                    d["warned_turn"] = turn
                    _put(root, d)
                out.append(_fill(T["warn"], v))
    return out


# ---------------------------------------------------------------- self-check (parity vectors)

VEC = Path(__file__).parent.parent / "data" / "party_vectors.json"


def _scenario(v: dict) -> list:
    """Run the vectors' steps on a fresh save; returns what the Rust twin must reproduce, step by step."""
    from ..core import store
    got = []
    with store.tempdir() as d:
        root = store.Save.open(Path(d) / "vale").root
        for name, text in v["files"].items():
            (root / name).write_text(text, encoding="utf-8")
        for s in v["steps"]:
            k, t = s["call"], s.get("turn", 0)
            if k == "apply":
                try:
                    got.append({"ok": apply_op(root, s["op"], t)})
                except ValueError as e:
                    got.append({"error": str(e)})
            elif k == "facts":
                got.append(facts_lines(root, t))
            elif k == "members":
                got.append(members(root))
            elif k == "present":
                got.append([list(x) for x in present(root)])
            else:
                got.append(watch(root))
        # PARTY.md round trip: the table rebuilt from its .md copy (an import) is the same party
        before = _all(root)
        with root.save.tx():
            root.save.con.execute("DROP TABLE party")
        assert _all(root) == before, (_all(root), before)
    return json.loads(json.dumps(got))


def check(regen: bool = False) -> None:
    v = json.loads(VEC.read_text(encoding="utf-8"))
    for val, want in v["band"]:
        assert band(val) == want, (val, band(val))
    got = _scenario(v)
    if regen:
        v["want"] = got
        VEC.write_text(json.dumps(v, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print("party vectors regenerated")
        return
    assert len(got) == len(v["want"]), (len(got), len(v["want"]))
    for i, (g, w) in enumerate(zip(got, v["want"])):
        assert g == w, (i, v["steps"][i], g, w)
    # the rules the vectors must keep showing (not just whatever was generated)
    res = {s.get("tag"): g for s, g in zip(v["steps"], got) if s.get("tag")}
    assert "error" in res["join_hero"] and "error" in res["join_unknown"] and "error" in res["join_fourth"]
    assert "clamped" in res["loyalty_capped"]["ok"] and "error" in res["leave_too_early"]
    assert any(x.startswith("WARNING") for x in res["facts_warn"]) and "ok" in res["leave_after_warning"]
    print("party check ok")


if __name__ == "__main__":
    check("--regen" in sys.argv)
