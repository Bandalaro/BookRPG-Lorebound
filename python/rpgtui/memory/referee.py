"""Referee — Phase 5 (docs/features/referee.md). Twin: rust/src/memory/referee.rs. CODE ONLY: no model call, milliseconds.

Runs on each turn's AI change requests + rolls + cast intents + scene text against facts read from the save, and
catches: too nice (a bad roll that cost nothing), too harsh (harm on a success, harm over the dial's cap), reward
famine (effort with no banked gain over the fairness window, resolution.md §6 VelocityError), status quo (no clock /
thread / new fact for N turns; ARC-02 frozen hero arc), wrong info (dead NPC acting, item not carried, clock going
backwards, NPC id drift, narration naming a stranger / a misspelt name, an NPC using a fact it never learned) and
reports agency-guard catches. It never re-generates the scene; it returns:
  ops       the corrected change list for records.apply (harm capped, contradictions out, owed cost / floor DP in,
            + this turn's REFEREE.md log row) — rejected requests go to records ctx["rejected"]
  nudges    lines for the NEXT turn's Director prep (crew.put_prep dept "referee")
  say       one in-story correction line for the start of the next turn ("" = none)
  note      the small player note for the quiet number fixes ("" = none)

API:  facts(root) -> dict (JSON)     review(turn, facts, level) -> dict (pure: the parity vectors)
      check(root, turn, level) = review(turn, facts(root), level)       commit(root, next_turn, rep) -> prep row
      audit_lines(root) -> /audit rows       speed(lines) / speed_lines(path) -> the 30 s gate summary
Self-check: `python -m rpgtui.memory.referee` (data/referee_vectors.json; `--write` regenerates after a deliberate change).
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

from ..social import crew
from ..core import records
from . import guard
from .knows import toks, turn_no
from ..core.pipeline import fill

DATA = Path(__file__).parent.parent / "data"
R = json.loads((DATA / "referee.json").read_text(encoding="utf-8"))
T = R["text"]
BAD_HERO = ("partial success", "failure", "complication")
GOOD = ("full success", "exceptional success")
BREAKS = set('.!?"\n:;([*_\'“”‘’—')


def _level(level: str) -> dict:
    return R["levels"].get(str(level or "").strip().lower(), R["levels"][R["default"]])


def _n(v: float):
    """JSON number the Rust twin writes the same way: integral -> int."""
    return int(v) if float(v).is_integer() else float(v)


def _num(v) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def lev(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def _lead_num(s: str) -> float | None:
    m = re.match(r"-?\d+(?:\.\d+)?", s.strip())
    return float(m.group(0)) if m else None


def words(text: str) -> list[tuple[str, bool]]:
    """(word, mid-sentence) for each ASCII alnum run; mid = the last non-blank char before it is no sentence break."""
    out = []
    for m in re.finditer(r"[A-Za-z0-9]+", text):
        prev = text[:m.start()].rstrip(" \t")[-1:]
        out.append((m.group(0), prev != "" and prev not in BREAKS))
    return out


def _id(x: str) -> str:
    return str(x).strip().lower().split("@", 1)[0]


# ---------------------------------------------------------------- facts from the save

def facts(root) -> dict:
    """Everything review() needs, read once from the save (game.db or folder) as plain JSON."""
    from ..core.engine_native import state_map
    rd = lambda rel: crew._read(root, rel)   # noqa: E731
    st = state_map(root)
    tracks = _tracks(st)
    clock = {k: _n(_lead_num(st[k])) for k in R["clock_keys"] if st.get(k) and _lead_num(st[k]) is not None}
    know_rows, blob = [], " ".join(rd(f).lower() for f in R["known_files"])
    for t in records.tables(rd("KNOWLEDGE.md")):
        if not {"owner", "content"} <= set(t["head"]):
            continue
        lines = rd("KNOWLEDGE.md").split("\n")
        for i in t["rows"]:
            c = dict(zip(t["head"], records._cells(lines[i])))
            cls, status = c.get("class", "").lower(), c.get("status", "").lower()
            if not c.get("content") or status == "false":
                continue
            if cls != "gm-secret":
                blob += " " + c["content"].lower()
            know_rows.append({"owner": _id(c.get("owner", "")), "cls": cls,
                              "keys": sorted({k for k in toks(c["content"]) if len(k) >= 4})})
    npcs = []
    for nid, card in crew.cards(root).items():
        name = crew._name(card, nid)
        dead = False
        for ln in card.split("\n"):
            s = ln.strip().lstrip("|-* ").lower()
            for k in R["status_keys"]:
                if s.startswith(k):
                    tt = toks(s[len(k):])
                    dead = dead or (bool(tt) and tt[0] in R["dead_words"] and s[len(k):].lstrip(" *")[:1] in (":", "|"))
        npcs.append({"id": nid, "name": name, "dead": dead, "known": nid in blob or name.lower() in blob})
    items = None
    ch = rd("CHARACTER.md")
    for t in records.tables(ch):
        if "item" in t["head"]:
            col, lines = t["head"].index("item"), ch.split("\n")
            items = sorted({(records._cells(lines[i]) + [""] * (col + 1))[col].lower() for i in t["rows"]} - {""})
            break
    arc, on = None, False
    for ln in ch.split("\n"):
        if ln.startswith("## "):
            on = ln.strip().lower().startswith("## arc")
        elif on and ln.strip().lstrip("|-* ").lower().startswith("stage") and turn_no(ln):
            arc = turn_no(ln)
    hist = []
    ref = rd("REFEREE.md")
    for t in records.tables(ref):
        if {"catches", "moved", "turn"} <= set(t["head"]):
            lines = ref.split("\n")
            for i in t["rows"]:
                c = dict(zip(t["head"], records._cells(lines[i])))
                hist.append({"turn": turn_no(c.get("turn", "")), "effort": _n(_num(c.get("effort")) or 0),
                             "gain": _n(_num(c.get("gain")) or 0), "moved": _n(_num(c.get("moved")) or 0),
                             "catches": c.get("catches", "")})
    proper = sorted({w.lower() for f in R["proper_files"] for w, _ in words(rd(f)) if w[:1].isupper()})
    return {"hero": crew_hero(ch), "tracks": tracks, "clock": clock, "items": items, "npcs": npcs,
            "know": know_rows, "arc_turn": arc, "history": hist, "proper": proper}


def _tracks(st: dict) -> dict:
    tracks = {}
    for part in (st.get("tracks") or "").split(","):
        name, _, rest = part.partition("=")
        v = _lead_num(rest)
        if name.strip() and v is not None:
            mx = rest.split("/", 1)[1] if "/" in rest else ""
            tracks[name.strip().lower()] = [_n(v), _n(_lead_num(mx)) if _lead_num(mx) is not None else None]
    return tracks


def tracks(root) -> dict:
    """STATE tracks now {name: [value, max]} (the engine diffs them around a file-writing save)."""
    from ..core.engine_native import state_map
    return _tracks(state_map(root))


def crew_hero(ch: str) -> str:
    from .knows import _hero
    return _hero(ch)


# ---------------------------------------------------------------- review (pure)

def _harm(c: dict, tracks: dict) -> tuple[float, str]:
    """(harm this stat op deals, 'down'|'up'|'')."""
    if not isinstance(c, dict) or c.get("op") != "stat":
        return 0.0, ""
    k = str(c.get("key", "")).strip().lower()
    d = "down" if k in R["harm_down"] else "up" if k in R["harm_up"] else ""
    if not d:
        return 0.0, ""
    if "delta" in c:
        v = _num(c["delta"])
        h = (-v if d == "down" else v) if v is not None else 0.0
    elif "set" in c and k in tracks and _num(c["set"]) is not None:
        cur = float(tracks[k][0])
        h = cur - float(c["set"]) if d == "down" else float(c["set"]) - cur
    else:
        h = 0.0
    return max(h, 0.0), d


def _is_cost(c: dict, tracks: dict) -> bool:
    if not isinstance(c, dict):
        return False
    from ..world.needs import NEEDS   # live 12-16: hunger / fatigue ops are refused (code-owned), never a paid cost
    if c.get("op") == "stat" and str(c.get("key", "")).strip().lower() in NEEDS:
        return False
    if _harm(c, tracks)[0] > 0:
        return True
    if c.get("op") == "stat" and (_num(c.get("delta")) or 0) < 0:
        return True
    if c.get("op") == "item" and (_num(c.get("qty")) or 0) < 0:
        return True
    why = str(c.get("why", "")).lower()
    return any(w in why for w in R["cost_words"])


def _owed_of(o: dict, L: dict) -> tuple[int, str]:
    """(least cost owed, degree) for a roll that went against the hero; (0, '') when it did not."""
    deg, hero = str(o.get("degree", "")), not str(o.get("actor", "")).strip().lower().startswith("npc:")
    if hero:
        return (L["owed"][deg], deg) if deg in L["owed"] else (0, "")
    if deg == "full success":
        return L["owed"]["partial success"], deg
    if deg == "exceptional success":
        return L["owed"]["failure"], deg
    return 0, ""


def review(turn: dict, f: dict, level: str = "fair") -> dict:
    L, F = _level(level), R["fairness"]
    tracks, n = f.get("tracks") or {}, int(turn.get("turn") or 0)
    npcs = {x["id"]: x for x in f.get("npcs") or []}
    present = {_id(p) for p in turn.get("present") or []}
    ops, rejected, finds, nudges, fixes, says = [], [], [], [], [], []

    def find(kind, detail):
        finds.append({"kind": kind, "detail": detail})

    def reject(c, why, kind):
        rejected.append([json.dumps(c, ensure_ascii=False, sort_keys=True), "referee: " + why])
        find(kind, why)

    def canon(ref: str) -> str:
        """An npc id the save does not know, one edit or two from exactly one it does -> that one (name drift)."""
        rid = _id(ref)
        if not rid.startswith("npc:") or rid in npcs:
            return ref
        near = [k for k in npcs if lev(rid, k) <= 2]
        if len(near) != 1:
            return ref
        find("wrong-info", f"name drift {rid} -> {near[0]}")
        return near[0] + str(ref).strip()[len(rid):]

    # 1. wrong info in the requests: drift fixed, dead actors / uncarried items / clock backwards rejected
    for c in turn.get("changes") or []:
        if not isinstance(c, dict):
            ops.append(c)
            continue
        c = json.loads(json.dumps(c))
        op = c.get("op")
        if op == "party" and c.get("npc"):
            c["npc"] = canon(str(c["npc"]))
        if op == "row" and isinstance(c.get("values"), dict):
            for col in R["ref_cols"]:
                for k in list(c["values"]):
                    if str(k).strip().lower() == col and isinstance(c["values"][k], str):
                        c["values"][k] = canon(c["values"][k])
        dead = None
        if op == "party" and npcs.get(_id(c.get("npc", "")), {}).get("dead") and c.get("act") != "leave":
            dead = _id(c["npc"])
        if op == "row" and isinstance(c.get("values"), dict):
            dead = next((_id(v) for k, v in c["values"].items() if str(k).strip().lower() in R["actor_cols"]
                         and npcs.get(_id(str(v)), {}).get("dead")), None)
        if dead:
            reject(c, f"{dead} is dead", "wrong-info")
            continue
        items = f.get("items")
        if op == "item" and items is not None and not c.get("new") and str(c.get("name", "")).strip().lower() not in items:
            reject(c, f"item {c.get('name')} is not carried", "wrong-info")
            continue
        if op == "field" and str(c.get("file", "STATE.md")).strip() == "STATE.md":
            k = str(c.get("key", "")).strip().lower()
            new = _lead_num(str(c.get("value", "")))
            if k in (f.get("clock") or {}) and new is not None and new < f["clock"][k]:
                reject(c, f"{k} goes backwards ({_fmt(f['clock'][k])} -> {_fmt(new)})", "wrong-info")
                continue
        ops.append(c)

    # 2. too harsh: harm on a turn the dice favoured, harm over the dial's cap
    rolls = turn.get("rolls") or []
    owed = [(o, *_owed_of(o, L)) for o in rolls]
    bad = [(o, a, d) for o, a, d in owed if a > 0]
    hero_good = [o for o in rolls if not str(o.get("actor", "")).lower().startswith("npc:") and o.get("degree") in GOOD]
    won = bool(rolls) and not bad and bool(hero_good)
    cap = L["success_harm"] if won else L["harm_cap"]
    allow, capped, kept = float(cap), False, []
    for c in ops:
        h, d = _harm(c, tracks)
        if h <= 0:
            kept.append(c)
            continue
        take = min(h, allow)
        allow -= take
        if take == h:
            kept.append(c)
            continue
        capped = True
        if take <= 0:
            reject(c, f"harm {_fmt(h)} on {c.get('key')} over the cap of {cap}" + (" (the rolls succeeded)" if won else ""),
                   "too-harsh")
            continue
        if "delta" in c:
            c["delta"] = _n(-take if d == "down" else take)
        else:
            cur = float(tracks[str(c["key"]).strip().lower()][0])
            c["set"] = _n(cur - take if d == "down" else cur + take)
        find("too-harsh", f"harm {_fmt(h)} on {c.get('key')} cut to {_fmt(take)} (cap {cap})")
        kept.append(c)
    ops = kept
    if capped:
        fixes.append(fill(T["cap_note"], {"cap": str(cap)}))

    # 3. too nice: a roll went against the hero and nothing cost anything
    if bad and not any(_is_cost(c, tracks) for c in ops):
        o, amt, deg = max(bad, key=lambda x: x[1])
        track = next((k for k in R["cost_tracks"] if k in tracks), None)
        if track:
            up = track in R["harm_up"]
            ops.append({"op": "stat", "key": track, "delta": amt if up else -amt, "why": "referee: owed cost"})
            fixes.append(fill(T["owed_note"], {"track": track, "sign": "+" if up else "-", "n": str(amt), "degree": deg}))
        else:
            nudges.append(fill(T["owed_nudge"], {"degree": deg, "action": str(o.get("action", ""))}))
        find("too-nice", f"{deg} at '{o.get('action', '')}' cost nothing")

    # 4. reward famine (resolution §6 sustained negative VelocityError)
    effort = sum(1 for o in rolls if not str(o.get("actor", "")).lower().startswith("npc:"))
    gain = float(turn.get("code_gain") or 0)
    for c in ops:
        if not isinstance(c, dict):
            continue
        k, v = str(c.get("key", "")).strip().lower(), _num(c.get("delta"))
        if c.get("op") == "stat" and v and v > 0 and (k == "dp" or (k not in R["harm_down"] and k not in R["harm_up"])):
            gain += v if k == "dp" else 1
        if c.get("op") == "item" and (c.get("new") or (_num(c.get("qty")) or 0) > 0):
            gain += 1
    hist = f.get("history") or []
    win = []
    for h in reversed(hist):
        if len(win) >= F["window"] - 1 or "famine" in str(h.get("catches", "")):
            break
        win.append(h)
    e_sum, g_sum = effort + sum(h["effort"] for h in win), gain + sum(h["gain"] for h in win)
    if len(win) + 1 >= F["window"] and e_sum >= F["effort"] and g_sum < F["floor"]:
        ops.append({"op": "stat", "key": "dp", "delta": F["floor_dp"], "new": True, "why": "referee: fairness floor"})
        gain += F["floor_dp"]
        fixes.append(fill(T["floor_note"], {"n": str(F["floor_dp"]), "effort": _fmt(e_sum), "turns": str(len(win) + 1)}))
        nudges.append(fill(T["floor_nudge"], {"turns": str(len(win) + 1)}))
        find("famine", f"{_fmt(e_sum)} efforts, gain {_fmt(g_sum)} in {len(win) + 1} turns")

    # 5. status quo: no clock / thread / new fact (+ ARC-02 frozen hero arc)
    moved = bool(turn.get("code_moved"))
    for c in ops:
        if not isinstance(c, dict):
            continue
        if c.get("op") in ("row", "section", "append") and str(c.get("file", "")).strip() in R["moved_files"]:
            moved = True
        if c.get("op") == "stat" and "clock" in str(c.get("key", "")).lower():
            moved = True
    still = 0
    for h in reversed(hist):
        if h["moved"] or "stall" in str(h.get("catches", "")).split(","):
            break
        still += 1
    if not moved and still + 1 >= L["stall_turns"]:
        who = next((x["name"] for x in f.get("npcs") or [] if not x["dead"] and x["id"] not in present), "someone with a stake")
        nudges += [fill(T["stall_clock"], {"turns": str(still + 1)}), fill(T["stall_npc"], {"name": who}), T["stall_event"]]
        find("stall", f"{still + 1} turns without a clock, thread or new fact")
    arc = f.get("arc_turn")
    if arc is not None and n - arc >= L["arc_window"] and not any(
            "arc-stall" in str(h.get("catches", "")) for h in hist[-(L["arc_window"] - 1):]):
        nudges.append(fill(T["arc_nudge"], {"since": f"T{arc:04d}"}))
        find("arc-stall", f"hero arc stage frozen since T{arc:04d}")

    # 6. wrong info on the page: dead NPC acting, a stranger named, a misspelt name, an NPC using a fact it never learned
    for it in turn.get("intents") or []:
        x = npcs.get(_id(it.get("npc", "")))
        if x and x["dead"]:
            find("wrong-info", f"{x['id']} is dead but acted")
            says.append(fill(T["say_dead"], {"name": x["name"]}))
            nudges.append(fill(T["dead_nudge"], {"name": x["name"]}))
    shown = str(turn.get("scene") or "")
    scene = uncorrected(shown)
    sw, player = words(scene), {w.lower() for w, _ in words(str(turn.get("player") or ""))}
    exact = {w for w, _ in sw}
    firsts: dict[str, int] = {}
    for x in npcs.values():
        w = (words(x["name"]) or [("", False)])[0][0]
        firsts[w] = firsts.get(w, 0) + 1
    # paid run 12-16: the turn that introduces an NPC also records the meeting (STATE present, a KNOWLEDGE row); the
    # save is read before that commit, so this turn's own changes count as known (no "still a stranger" correction)
    met = []
    for c in turn.get("changes") or []:
        if not isinstance(c, dict):
            continue
        vals = c.get("values") if isinstance(c.get("values"), dict) else {}
        if c.get("op") == "field" and str(c.get("key", "")).lower() == "present":
            met.append(c.get("value"))
        elif (c.get("op") == "row" and str(c.get("file", "")).endswith("KNOWLEDGE.md")
              and str(vals.get("class", "")).lower() != "gm-secret"):
            met += list(vals.values())
    met = " ".join(v for v in met if isinstance(v, str)).lower()
    for x in npcs.values():
        w = (words(x["name"]) or [("", False)])[0][0]
        if (len(w) >= 3 and firsts[w] == 1 and w in exact and w.lower() not in player and x["id"] not in present
                and not x["known"] and not x["dead"] and x["id"] not in met and x["name"].lower() not in met):
            find("wrong-info", f"narration names {x['id']}, whom the hero never met")
            says.append(fill(T["say_unknown"], {"name": x["name"]}))
    names = {w.lower(): w for x in list(npcs.values()) + [{"name": f.get("hero", "")}] for w, _ in words(x["name"]) if len(w) >= 4}
    proper, stop, seen = set(f.get("proper") or []), set(R["name_stop"]), set()
    for w, mid in sw:
        lw = w.lower()
        if (not mid or not w[:1].isupper() or len(w) < 4 or lw in names or lw in proper or lw in stop or lw in player
                or lw in seen):
            continue
        near = [k for k in names if lev(lw, k) == 1]
        if len(near) == 1:
            seen.add(lw)
            find("wrong-info", f"narration spells {names[near[0]]} as {w}")
            says.append(fill(T["say_drift"], {"right": names[near[0]], "wrong": w}))
    know = f.get("know") or []
    for it in turn.get("intents") or []:
        nid = _id(it.get("npc", ""))
        said = {k for k in toks(f"{it.get('says', '')} {it.get('does', '')}") if len(k) >= 4}
        own = [set(r["keys"]) for r in know if r["owner"] == nid]
        for r in know:
            ks = set(r["keys"])
            if r["owner"] == nid or r["cls"] == "player-visible" or len(ks) < 3 or 5 * len(said & ks) < 4 * len(ks):
                continue
            if any(o and 5 * len(ks & o) >= 3 * min(len(ks), len(o)) for o in own):
                continue
            find("wrong-info", f"{nid} used a fact it never learned ({r['owner']}, {r['cls']})")
            says.append(fill(T["say_leak"], {"name": npcs.get(nid, {}).get("name", nid)}))
            break

    # 7. agency breaks the existing guard caught: logged here too
    for a in turn.get("agency") or []:
        find("agency", str(a))

    kinds = sorted({x["kind"] for x in finds})
    row = {"catches": ",".join(kinds) or "-", "effort": str(effort), "fix": records._clean("; ".join(fixes))[:160] or "-",
           "gain": _fmt(gain), "moved": "1" if moved else "0"}
    ops.append({"op": "row", "file": "REFEREE.md", "values": row, "why": "referee"})
    return {"ops": ops, "rejected": rejected, "findings": finds, "nudges": nudges, "say": next((x for x in says if x not in shown), ""),   # never the same correction twice running
           
            "note": fill(T["note"], {"fixes": "; ".join(fixes)}) if fixes else "", "row": row}


def _fmt(v) -> str:
    return records._fmt(float(v))


# ---------------------------------------------------------------- skill audit (skillfx.md must-fix 8)

def _norm(s: str) -> str:
    return " ".join(sorted(set(toks(str(s)))))


def _shape_nums(shape: str) -> dict:
    """'res crow favour -1; roll perceive +2' -> {'res crow favour': 1.0, 'roll perceive': 2.0} (sizes by part)."""
    out = {}
    for part in str(shape or "").split(";"):
        m = re.match(r"\s*(.*?)\s+([+-]?\d+(?:\.\d+)?)\s*$", part)
        if m:
            out[m.group(1).lower()] = abs(float(m.group(2)))
    return out


def skill_review(events: list, notes: list, log: list, day, cfg: dict | None = None) -> dict:
    """Pure: this commit's skill events ({kind invoke|use, skill, reason, shape, prec}) + modifier clamp / stack notes
    against the SKILLLOG history ([{kind, skill, reason, day}]): invoke rate per day, the same invoke reason over
    and over, an adjudication far from its precedent (same situation, very different size), modifier stacking.
    -> {findings, nudges}. Novel pairings are never flagged (the reason's words need not match the roll)."""
    C, T2 = cfg or R["skill"], R["text"]
    finds, nudges = [], []
    today = sum(1 for h in log if h.get("kind") == "invoke" and str(h.get("day")) == str(day))
    inv = [e for e in events if e.get("kind") == "invoke"]
    if inv and today + len(inv) > C["invokes_per_day"]:
        finds.append({"kind": "invoke-rate", "detail": f"{today + len(inv)} invokes on day {day}"})
        nudges.append(fill(T2["invoke_rate"], {"n": str(today + len(inv)), "max": str(C["invokes_per_day"])}))
    recent = [_norm(h.get("reason", "")) for h in log[-C["reason_window"]:] if h.get("kind") == "invoke"]
    for e in inv:
        r = _norm(e.get("reason", ""))
        if r and recent.count(r) + 1 >= C["same_reason"]:
            finds.append({"kind": "invoke-reason", "detail": f"{e.get('skill')}: the same reason {recent.count(r) + 1}x"})
            nudges.append(fill(T2["invoke_reason"], {"skill": str(e.get("skill", ""))}))
            break
        recent.append(r)
    for e in events:
        if e.get("kind") != "use" or not e.get("prec"):
            continue
        a, b = _shape_nums(e["prec"]), _shape_nums(e.get("shape", ""))
        for k in sorted(set(a) & set(b)):
            lo, hi = sorted((a[k], b[k]))
            if hi >= C["drift_min"] and hi >= C["drift_ratio"] * max(lo, 1):
                finds.append({"kind": "precedent-drift", "detail": f"{e.get('skill')}: {k} {_fmt(a[k])} -> {_fmt(b[k])}"})
                nudges.append(fill(T2["drift_nudge"], {"skill": str(e.get("skill", "")), "what": k,
                                                       "was": _fmt(a[k]), "now": _fmt(b[k])}))
                break
    # combinatorial-skills.md phase 2: a combo leaned on every beat / fusions piling up -> soft findings, no punishment
    recent = [str(h.get("skill", ""))[:60] for h in log[-C["combo_window"]:] if h.get("kind") == "combo"]
    for e in events:
        if e.get("kind") != "combo":
            continue
        k = str(e.get("skill", ""))[:60]
        if recent.count(k) + 1 >= C["combo_repeat"]:
            finds.append({"kind": "combo-loop", "detail": f"{k}: {recent.count(k) + 1}x running"})
            nudges.append(fill(T2["combo_loop"], {"skill": k, "n": str(recent.count(k) + 1)}))
            break
        recent.append(k)
    fu = sum(1 for e in events if e.get("kind") == "fuse")
    fday = sum(1 for h in log if h.get("kind") == "fuse" and str(h.get("day")) == str(day))
    if fu and fday + fu > C["fuses_per_day"]:
        finds.append({"kind": "fuse-rate", "detail": f"{fday + fu} fusions on day {day}"})
        nudges.append(fill(T2["fuse_rate"], {"n": str(fday + fu), "day": str(day), "max": str(C["fuses_per_day"])}))
    for n in dict.fromkeys(notes):
        finds.append({"kind": "mod-stack", "detail": str(n)[:120]})
    return {"findings": finds, "nudges": nudges}


def skill_log(root) -> list[dict]:
    """SKILLLOG.md rows (code-written: one per invoke / skill use)."""
    text = crew._read(root, R["skill"]["log"])
    out = []
    for t in records.tables(text):
        if {"kind", "skill", "day"} <= set(t["head"]):
            lines = text.split("\n")
            out += [dict(zip(t["head"], records._cells(lines[i]))) for i in t["rows"]]
    return out


def skill_audit(root, events: list, notes: list, day) -> dict:
    """skill_review over the save's log -> {findings, nudges, ops (this commit's SKILLLOG rows)}."""
    if not events and not notes:
        return {"findings": [], "nudges": [], "ops": []}
    got = skill_review(events, notes, skill_log(root), day)
    got["ops"] = [{"op": "row", "file": R["skill"]["log"], "why": "referee",
                   "values": {"kind": e.get("kind", ""), "skill": records._clean(e.get("skill", ""))[:60],
                              "reason": records._clean(e.get("reason", ""))[:120],
                              "shape": records._clean(e.get("shape", ""))[:120], "day": str(day)}} for e in events]
    return got


# ---------------------------------------------------------------- app glue

def check(root, turn: dict, level: str = "fair") -> dict:
    return review(turn, facts(root), level)


def uncorrected(scene: str) -> str:
    """The scene without the app's own correction lines: they name the thing they correct, so reading them back asked
    for the same correction every turn (12-25: 26 of 58 scenes)."""
    return "\n".join(ln for ln in (scene or "").split("\n") if T["say_head"] not in ln)


def say_purse(have: int, coin: str) -> str:
    """The in-story correction when the story paid the hero more than code allowed (needs.gain_guard)."""
    return fill(T["say_purse"], {"have": str(have), "coin": coin})


def say_claim(name: str) -> str:
    """The in-story correction when the story agreed to a gain only the player's words made (needs.claim_guard)."""
    return fill(T["say_claim"], {"name": name})


def say_unowned(name: str) -> str:
    """B4b: the in-story correction when the story had the hero wear a ware not owned (backstop.unowned_worn)."""
    return fill(T["say_unowned"], {"name": name})


def commit(root, next_turn: int, rep: dict) -> None:
    """The nudges + the in-story correction into the next turn's Director prep (crew.prep_text renders dept 'referee')."""
    if rep.get("nudges") or rep.get("say"):
        crew.put_prep(root, next_turn, "referee", {"pushes": rep.get("nudges") or [], "say": rep.get("say", "")})


def audit_lines(root) -> list[str]:
    """/audit: every REFEREE.md row that caught something, oldest first."""
    text = crew._read(root, "REFEREE.md")
    out = []
    for t in records.tables(text):
        if "catches" in t["head"]:
            lines = text.split("\n")
            for i in t["rows"]:
                c = dict(zip(t["head"], records._cells(lines[i])))
                if c.get("catches", "-") not in ("", "-"):
                    out.append(f"{c.get('turn', '?')}  {c['catches']}  — {c.get('fix', '-')}")
    return out + guard.audit_lines(root)   # content-guard.md: the content guard's refusals (GUARD.md)


# ---------------------------------------------------------------- the 30 s gate (metrics.log)

def _r2(v: float) -> float:
    return math.floor(v * 100 + 0.5) / 100


def _stats(xs: list[float]) -> dict:
    if not xs:
        return {"n": 0, "mean": 0.0, "worst": 0.0}
    tot = 0.0
    for x in xs:   # plain left-to-right adds (= rust iter().sum()); python 3.12 sum() compensates
        tot += x
    return {"n": len(xs), "mean": _r2(tot / len(xs)), "worst": _r2(max(xs))}


def speed(lines: list[str], slug: str = "") -> dict:
    """Per-turn timing from metrics.log lines: full scene (`secs`) and first text (`first_secs`, when logged), overall
    and per mode (crew size for crew turns); `over` = turns past the gate."""
    full, first, by = [], [], {}
    for ln in lines:
        try:
            r = json.loads(ln)
        except ValueError:
            continue
        if not isinstance(r, dict) or _num(r.get("secs")) is None or (slug and r.get("campaign") != slug):
            continue
        s = float(r["secs"])
        full.append(s)
        if _num(r.get("first_secs")) is not None:
            first.append(float(r["first_secs"]))
        key = str(r.get("mode") or "?") + (f"/{r['crew']}" if r.get("crew") else "")
        by.setdefault(key, []).append(s)
    gate = R["speed_gate_secs"]
    return {"gate": gate, "full": _stats(full), "first": _stats(first), "over": sum(1 for s in full if s > gate),
            "by_mode": {k: _stats(v) for k, v in sorted(by.items())}}


def speed_lines(path=None, slug: str = "") -> list[str]:
    if path is None:
        from ..core.config import HOME
        path = HOME / "metrics.log"
    try:
        lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        lines = []
    s = speed(lines, slug)
    if not s["full"]["n"]:
        return ["Speed: no timed turns yet."]
    out = [f"Speed: {s['full']['n']} turns, scene mean {s['full']['mean']}s / worst {s['full']['worst']}s, "
           f"{s['over']} over the {s['gate']}s gate"]
    if s["first"]["n"]:
        out.append(f"  first text mean {s['first']['mean']}s / worst {s['first']['worst']}s")
    out += [f"  {k}: {v['n']} turns, mean {v['mean']}s / worst {v['worst']}s" for k, v in s["by_mode"].items()]
    return out


# ---------------------------------------------------------------- vectors + self-check

VECTORS = DATA / "referee_vectors.json"


def _cases() -> dict:
    """The hand-written inputs; `--write` runs them and stores the outputs as the parity vectors."""
    npcs = [{"id": "npc:ann-vey", "name": "Ann Vey", "dead": False, "known": True},
            {"id": "npc:marcen", "name": "Marcen", "dead": True, "known": True},
            {"id": "npc:mira-sol", "name": "Mira Sol", "dead": False, "known": False}]
    base = {"hero": "Kael", "tracks": {"health": [5, 5], "stress": [1, 6]}, "clock": {"absolute_day": 12},
            "items": ["rope", "lamp"], "npcs": npcs, "arc_turn": None, "history": [], "proper": ["vale", "harrow"],
            "know": [{"owner": "@protagonist", "cls": "gm-secret", "keys": ["buried", "cellar", "ledger", "vault"]},
                     {"owner": "npc:mira-sol", "cls": "actor-known", "keys": ["bribed", "guard", "harbour"]}]}
    quiet = [{"turn": i, "effort": 1, "gain": 0, "moved": 0, "catches": "-"} for i in range(1, 6)]
    hf = lambda **kw: {**base, **kw}   # noqa: E731
    fail = {"actor": "@protagonist", "action": "climb the wall", "degree": "failure"}
    win = {"actor": "@protagonist", "action": "parry", "degree": "full success"}
    return {"cases": [
        {"name": "clean", "level": "fair", "facts": base,
         "turn": {"turn": 6, "rolls": [win], "changes": [{"op": "row", "file": "THREADS.md", "values": {"id": "thread:x"}}]}},
        {"name": "too-nice-owed-cost", "level": "fair", "facts": base,
         "turn": {"turn": 6, "rolls": [fail], "changes": [{"op": "append", "file": "JOURNAL.md", "text": "climbed"}]}},
        {"name": "too-nice-brutal-npc-win", "level": "brutal", "facts": hf(tracks={"health": [5, 5]}),
         "turn": {"turn": 6, "rolls": [{"actor": "npc:ann-vey", "action": "shove", "degree": "exceptional success"}],
                  "changes": []}},
        {"name": "too-nice-no-track", "level": "fair", "facts": hf(tracks={}),
         "turn": {"turn": 6, "rolls": [fail], "changes": []}},
        {"name": "failure-with-cost-ok", "level": "fair", "facts": base,
         "turn": {"turn": 6, "rolls": [fail], "changes": [{"op": "item", "name": "Rope", "qty": -1}]}},
        {"name": "harm-on-success", "level": "fair", "facts": base,
         "turn": {"turn": 6, "rolls": [win], "changes": [{"op": "stat", "key": "health", "delta": -2}]}},
        {"name": "harm-over-cap", "level": "gentle", "facts": base,
         "turn": {"turn": 6, "rolls": [fail], "changes": [{"op": "stat", "key": "health", "delta": -1},
                                                         {"op": "stat", "key": "stress", "set": 4},
                                                         {"op": "stat", "key": "health", "delta": -2}]}},
        {"name": "famine-floor", "level": "brutal", "facts": hf(history=quiet[:4]),
         "turn": {"turn": 5, "rolls": [win], "changes": [{"op": "row", "file": "THREADS.md", "values": {"id": "t"}}]}},
        {"name": "famine-code-gain-ok", "level": "fair", "facts": hf(history=quiet[:4]),
         "turn": {"turn": 5, "rolls": [win], "code_gain": 2, "changes": []}},
        {"name": "stall", "level": "fair", "facts": hf(history=[{**h, "effort": 0, "gain": 1} for h in quiet]),
         "turn": {"turn": 6, "present": ["npc:ann-vey"], "changes": [{"op": "append", "file": "JOURNAL.md", "text": "x"}]}},
        {"name": "arc-stall", "level": "fair", "facts": hf(arc_turn=3),
         "turn": {"turn": 20, "code_moved": True, "changes": []}},
        {"name": "wrong-info-ops", "level": "fair", "facts": base,
         "turn": {"turn": 6, "changes": [
             {"op": "party", "act": "join", "npc": "npc:marcen"},
             {"op": "row", "file": "KNOWLEDGE.md", "values": {"owner": "npc:ann-vy@loc:inn", "content": "x", "class": "actor-known"}},
             {"op": "item", "name": "Sword", "slot": "main-hand"},
             {"op": "item", "name": "Torch", "qty": 1, "new": True},
             {"op": "field", "file": "STATE.md", "key": "absolute_day", "value": "9"},
             {"op": "row", "file": "RELATIONSHIPS.md", "values": {"source": "npc:marcen", "target": "@protagonist"}}]}},
        {"name": "wrong-info-page", "level": "fair", "facts": base,
         "turn": {"turn": 6, "present": ["npc:ann-vey", "npc:marcen"], "player": "I ask Ann about the harbour.",
                  "scene": "Ann Vey laughs. She says that Mira knows. Later Anne Vey and Kaal walk to Vale. Then rain.",
                  "intents": [{"npc": "npc:marcen", "says": "hello", "does": "waves"},
                              {"npc": "npc:ann-vey", "says": "The ledger lies buried in the cellar vault.", "does": ""}],
                  "agency": ["decided the hero's feelings"], "changes": []}},
        # paid run 12-16: the turn that meets a stranger records it (present / a KNOWLEDGE row): no "stranger" correction
        {"name": "stranger-met-this-turn", "level": "fair", "facts": base,
         "turn": {"turn": 6, "scene": "Mira Sol waves at the gate. Rain.", "changes": [
             {"op": "field", "file": "STATE.md", "key": "present", "value": "@protagonist,npc:mira-sol"}]}},
        {"name": "stranger-known-this-turn", "level": "fair", "facts": base,
         "turn": {"turn": 6, "scene": "Mira Sol waves at the gate. Rain.", "changes": [
             {"op": "row", "file": "KNOWLEDGE.md", "values": {"owner": "@protagonist", "content": "Mira Sol keeps the gate."}}]}},
        {"name": "stranger-secret-row", "level": "fair", "facts": base,
         "turn": {"turn": 6, "scene": "Mira Sol waves at the gate. Rain.", "changes": [
             {"op": "row", "file": "KNOWLEDGE.md", "values": {"owner": "@protagonist", "content": "Mira Sol keeps the gate.",
                                                              "class": "gm-secret"}}]}},
    ]}


def run_vectors(write: bool = False) -> int:
    v = _cases() if write else json.loads(VECTORS.read_text(encoding="utf-8"))
    for c in v["cases"]:
        got = review(c["turn"], c["facts"], c["level"])
        if write:
            c["expect"] = got
        else:
            assert got == c["expect"], (c["name"], got)
    if write:
        v["speed"] = {"lines": [json.dumps(x) for x in (
            {"secs": 24.5, "first_secs": 3.25, "mode": "pipeline", "crew": "full", "campaign": "a"},
            {"secs": 36.1, "mode": "pipeline", "crew": "full", "campaign": "a"},
            {"secs": 12, "first_secs": 2.0, "mode": "app", "campaign": "b"})] + ["not json"]}
        v["speed"]["expect"] = speed(v["speed"]["lines"])
        v["speed"]["expect_a"] = speed(v["speed"]["lines"], "a")
        VECTORS.write_text(json.dumps(v, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    else:
        assert speed(v["speed"]["lines"]) == v["speed"]["expect"]
        assert speed(v["speed"]["lines"], "a") == v["speed"]["expect_a"]
    return len(v["cases"])


def _fixture_check() -> None:
    """facts() on a tiny folder save + check() end to end through records.apply."""
    from ..core import store
    files = {
        "STATE.md": "| field | value |\n|---|---|\n| tracks | health=4/5, stress=1/6 |\n| dp | 0 |\n| absolute_day | 12 |\n",
        "CHARACTER.md": "| field | value |\n|---|---|\n| name | Kael Dorn |\n\n| item | qty | kind | slot | note |\n"
                        "|---|---|---|---|---|\n| Rope | 1 | tool | pack | |\n\n## Arc\n- stage: denial [T0003]\n",
        "NPCS.md": "## npc:ann-vey\n| name | Ann Vey |\n\n## npc:marcen\nstatus: dead [T0100]\n",
        "JOURNAL.md": "- [T0002] day 2 — met Ann Vey at the Harrow inn.\n",
        "KNOWLEDGE.md": "| owner | status | content | class | turn |\n|---|---|---|---|---|\n"
                        "| @protagonist | known | the ledger is buried in the cellar vault | gm-secret | T0002 |\n",
    }
    with store.tempdir() as d:
        root = Path(d)
        for rel, text in files.items():
            (root / rel).write_text(text, encoding="utf-8")
        f = facts(root)
        assert f["tracks"] == {"health": [4, 5], "stress": [1, 6]} and f["clock"] == {"absolute_day": 12}, f
        assert f["items"] == ["rope"] and f["arc_turn"] == 3 and f["hero"] == "Kael Dorn", f
        assert [(x["id"], x["dead"], x["known"]) for x in f["npcs"]] == [("npc:ann-vey", False, True), ("npc:marcen", True, False)], f
        assert f["know"][0]["keys"] == ["buried", "cellar", "ledger", "vault"] and "harrow" in f["proper"], f
        rep = check(root, {"turn": 4, "rolls": [{"actor": "@protagonist", "action": "x", "degree": "failure"}],
                           "changes": [{"op": "party", "act": "join", "npc": "npc:marcen"}]})
        out = records.apply(root, rep["ops"], {"rejected": rep["rejected"]})
        assert len(out["rejected"]) == 1 and "stress" in (root / "STATE.md").read_text(encoding="utf-8"), out
        assert "stress=3/6" in (root / "STATE.md").read_text(encoding="utf-8")
        assert facts(root)["history"][0]["catches"] == "too-nice,wrong-info", facts(root)["history"]
        assert audit_lines(root) and audit_lines(root)[0].startswith("T0001"), audit_lines(root)
        (root / "m.log").write_text('{"secs": 31, "first_secs": 2}\n', encoding="utf-8")
        assert speed_lines(root / "m.log")[0].endswith("1 over the 30s gate"), speed_lines(root / "m.log")
        # test 1c: an unmet NPC in the crew's preparation is shown by role only (rust referee twin)
        with open(root / "NPCS.md", "a", encoding="utf-8") as fh:
            fh.write("\n## npc:yao-shenlu\nidentity: Emperor Yao Shenlu, 61, Son of Heaven\n")
        prep = "OFF-SCREEN npc:yao-shenlu: Yao Shenlu signs an edict. Ann Vey sells silk."
        u = "someone the hero has not met (Emperor, 61, Son of Heaven)"
        assert mask_unmet(root, prep) == f"OFF-SCREEN {u}: {u} signs an edict. Ann Vey sells silk.", mask_unmet(root, prep)
        assert mask_unmet(root, prep, "I bow to Yao Shenlu.") == prep and mask_unmet(root, "") == ""


def mask_unmet(root, text: str, seen: str = "") -> str:
    """test 1c: the crew's preparation (world line, off-screen moves, due events, pushes) named an NPC the hero never
    met and the Scene Writer copied it into a cutaway (a knows-scope leak the referee caught one turn late). The same
    test as review()'s "a stranger named": an NPC whose id / name is in no known file and no non-secret KNOWLEDGE row,
    and not in `seen` (the move + the last scene), is shown by role only. Twin: rust referee::mask_unmet."""
    if not text.strip():
        return text
    cards = crew.cards(root)
    for x in facts(root)["npcs"]:
        name, nid = x["name"], x["id"]
        if x["known"] or len(name) < 3 or (name.lower() not in text.lower() and nid not in text) \
                or name.lower() in seen.lower():
            continue
        ident = next((ln.split(":", 1)[1] for ln in cards.get(nid, "").split("\n")
                      if ln.strip().lower().startswith("identity:")), "")
        ident = " ".join(ident.replace(name, "").split()).replace(" ,", ",").strip(" ,;.-")[:80].strip(" ,;.-")
        desc = T["unmet"] + (f" ({ident})" if ident else "")
        text = re.sub(re.escape(name), desc, text, flags=re.I).replace(nid, desc)
    return text


def _check(write: bool = False) -> None:
    assert lev("npc:ann-vy", "npc:ann-vey") == 1 and lev("", "abc") == 3 and lev("kitten", "sitting") == 3
    assert words('He said "Mira" and Kael') == [("He", False), ("said", True), ("Mira", False), ("and", False), ("Kael", True)]
    n = run_vectors(write)
    _fixture_check()
    # skill audit (python-only for now; rust mirror: phase5-ripple-skillfx-integration.md checklist)
    log = [{"kind": "invoke", "skill": "Crow-speech", "reason": "the crows see far", "day": "3"}] * 4
    got = skill_review([{"kind": "invoke", "skill": "Crow-speech", "reason": "The crows SEE far", "shape": "bonus"},
                        {"kind": "use", "skill": "Crow-speech", "reason": "ask the rookery", "shape": "roll perceive +3",
                         "prec": "roll perceive +1; res crow favour -1"}], ["stack cap"], log, 3)
    assert sorted(x["kind"] for x in got["findings"]) == ["invoke-rate", "invoke-reason", "mod-stack",
                                                          "precedent-drift"], got
    assert skill_review([{"kind": "invoke", "skill": "x", "reason": "new words", "shape": ""}], [], log, 4) == \
        {"findings": [], "nudges": []}, "another day, a fresh reason: nothing"
    assert _shape_nums("res crow favour -1; roll perceive +2; party npc:a") == {"res crow favour": 1.0, "roll perceive": 2.0}
    # live 12-16: a code-owned need is never the owed cost, nor counts as one paid (the needs guard refuses it)
    assert "fatigue" not in R["cost_tracks"] and not _is_cost({"op": "stat", "key": "fatigue", "delta": 1}, {})
    print(f"referee: {n} vector cases + speed + fixture ok" + (" (written)" if write else ""))


if __name__ == "__main__":
    import sys
    from rpgtui.memory import referee as _r   # one module instance
    _r._check("--write" in sys.argv)
