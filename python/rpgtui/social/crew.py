"""The agent crew's building blocks (docs/features/agent-crew.md Part 2). Twin: rust/src/social/crew.rs.

Pure code — no model calls here (engine._crew runs the turn plan with these):
  cast        who is in the scene (STATE present -> npc ids that have a card)
  npc_inputs  ONE NPC's own slice of the save: its card, its KNOWLEDGE rows, its RELATIONSHIPS rows, its agenda
              (who-knows-what enforced by what the agent is given: no other NPC's knowledge, no GM_SECRET)
  messages    the cast prompts (one per NPC = full crew, one for all = medium) and the Scene Writer prompt
  parse_*     the agents' JSON replies (lenient: the first JSON object; missing keys = "")
  tables      the save's own table headers + last row, so the Scene Writer's change rows fit each save's columns
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from ..ai import prompts
from ..core import pipeline, records
from ..core.store import is_save
from ..core.tools import _key as tools_key

C = prompts.resolve_tree(json.loads((Path(__file__).parent.parent / "data" / "crew.json").read_text(encoding="utf-8")))
NPC_KEYS = C["npc_schema"]["required"]
CAST_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["npcs"],
               "properties": {"npcs": {"type": "array", "items": C["npc_schema"]}}}
TABLE_FILES = ("KNOWLEDGE.md", "RELATIONSHIPS.md", "THREADS.md", "JOURNAL.md")


def scene_length(cfg) -> str:
    v = str(getattr(cfg, "scene_length", "") or "").strip().lower()
    return v if v in C["scene_length"] else "standard"


def length_note(cfg) -> str:
    """The Scene Writer's length line for the player's setting ("" = the rules decide)."""
    return C["scene_length"][scene_length(cfg)]


def size(cfg) -> str:
    v = str(getattr(cfg, "crew", "") or "").strip().lower()
    return v if v in C["sizes"] else C["default_size"]


def _read(root, rel: str) -> str:
    p = root / rel
    try:
        return p.read_text(encoding="utf-8", errors="replace") if p.is_file() else ""
    except OSError:
        return ""


def _cap(text: str, n: int) -> str:
    text = text.strip()
    return text if len(text) <= n else text[:n].rstrip() + " …"


# ---------------------------------------------------------------- the cast

def cards(root) -> dict[str, str]:
    """npc id -> card text: `## npc:<id>` sections of NPCS.md, then NPCS/<file>.md cards (one per file)."""
    out: dict[str, str] = {}
    text = _read(root, "NPCS.md")
    cur, buf = None, []
    for ln in text.split("\n"):
        if ln.startswith("## "):
            if cur:
                out.setdefault(cur, "\n".join(buf))
            m = re.match(r"##\s+(npc:[a-z0-9][a-z0-9-]*)", ln.strip().lower())
            cur, buf = (m.group(1) if m else None), [ln]
        elif cur:
            buf.append(ln)
    if cur:
        out.setdefault(cur, "\n".join(buf))
    d = root / "NPCS"
    if d.is_dir():
        for p in sorted(d.iterdir()):
            if p.is_file() and p.name.lower().endswith(".md"):
                slug = p.stem.lower().removeprefix("npc-").removeprefix("npc_")
                out.setdefault("npc:" + slug, _read(root, f"NPCS/{p.name}"))
    return out


def _name(card: str, nid: str) -> str:
    m = re.search(r"^\|\s*name\s*\|\s*([^|]+)\|", card, re.M | re.I) or re.search(r"^name:\s*(.+)$", card, re.M | re.I)
    return m.group(1).strip() if m else " ".join(w.capitalize() for w in nid.split(":", 1)[1].split("-"))


def cast(root, h: dict, mentioned: str = "", move: str = "") -> list[tuple[str, str]]:
    """(npc id, display name) for each NPC present that has a card, in STATE order, then each carded NPC named in
    `mentioned` (the player's move + the last scene: STATE `present` often lists only the hero), max npc_max. Uses the
    stage's resolver (looks rows, aliases) so the crew and the theatre band agree on who is there. Companions with the
    hero (party.present) come first: each always gets its own agent; then a ghost hero here (ghost.present)."""
    from . import ghost, party
    out = party.present(root)[:C["npc_max"]]
    out += [(g, n) for g, n in (ghost.present(root) if ghost.ghosts(root) else [])
            if all(g != x for x, _ in out)][:C["npc_max"] - len(out)]
    away = _away(root, h, move)
    out += [x for x in _present_cast(root, h) if all(x[0] != n for n, _ in out) and not away(x[0])][:C["npc_max"] - len(out)]
    low = " " + re.sub(r"[^a-z0-9]+", " ", mentioned.lower()) + " "
    for nid, card in cards(root).items():
        if len(out) >= C["npc_max"]:
            break
        name = _name(card, nid)
        keys = {nid.split(":", 1)[1].replace("-", " "), name.lower()}
        if all(n != nid for n, _ in out) and not away(nid) and any(f" {re.sub(r'[^a-z0-9]+', ' ', k).strip()} " in low for k in keys if k):
            out.append((nid, name))
    return out


def home_of(identity: str, places: list[tuple[str, str, str]]) -> str:
    """full-4: the settlement an NPC card's identity names ('Village Head of Reedmoor' -> village:reedmoor), from
    (settlement id, place name, its settlement) rows: a settlement's first name word, or a place's full name. Twin:
    rust crew::home_of."""
    low = " " + re.sub(r"[^a-z0-9]+", " ", (identity or "").lower()) + " "
    for _pid, name, sett in places:
        k = re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()
        if sett and k and f" {k} " in low:
            return sett
    for pid, name, sett in places:
        w = [x for x in re.sub(r"[^a-z0-9]+", " ", name.lower()).split() if x not in ("the", "of")]
        if pid == sett and w and len(w[0]) > 3 and f" {w[0]} " in low:
            return sett
    return ""


def _away(root, h: dict, move: str):
    """full-4: id -> True when the NPC's card places them in another settlement than the hero's and the player's move
    does not name them (the move can bring them). No world / no recorded home = never away."""
    from ..core.store import is_save
    from ..world import world
    if not is_save(root):
        return lambda nid: False
    save = root.save
    here = world._settlement(save, world.find(save, world.here(h.get("position_raw") or "")))
    if not here:
        return lambda nid: False
    with save.lock:
        rows = save.con.execute("SELECT id, name, level FROM place ORDER BY ord, id").fetchall()
    places = [(pid, name, pid if lvl == "settlement" else world._settlement(save, pid)) for pid, name, lvl in rows]
    cs, low = cards(root), " " + re.sub(r"[^a-z0-9]+", " ", (move or "").lower()) + " "

    def away(nid: str) -> bool:
        card = cs.get(nid, "")
        ident = next((ln.split(":", 1)[1] for ln in card.splitlines() if ln.startswith("identity:")), "")
        home = home_of(ident, places)
        named = re.sub(r"[^a-z0-9]+", " ", _name(card, nid).lower()).strip() if card else ""
        return bool(home) and home != here and not (named and f" {named} " in low)
    return away


def _proper_name(seg: str) -> str:
    """'Jian Lian with sword' -> 'Jian Lian'; '' for groups ('training staff', 'royal clerks') and ids."""
    s = re.split(r"\s+(?:with|and|at|in|on|near|by)\s+|[(;\[,.]", seg.strip(), maxsplit=1)[0].strip()
    ws = s.split()
    return s if 1 <= len(ws) <= 4 and all(w[:1].isupper() for w in ws) and ":" not in s and "@" not in s else ""


def _present_cast(root, h: dict) -> list[tuple[str, str]]:
    from ..memory import ftsindex, graph
    from ..ui import stage
    known = cards(root)
    names = graph.load_aliases(root)["names"] if known else {}
    raw = list(h.get("present_raw") or [])
    for m in re.finditer(r"npc:[a-z0-9][a-z0-9-]*", " ".join(h.get("present_raw") or []).lower()):
        raw.append(m.group(0))
    out, seen = [], set()
    for seg in raw:
        s = seg.strip().lower()
        nid = s if s in known else (stage.npc_id(seg.strip(), lambda e: ftsindex.look_for(root, e), names) if known else "")
        if nid in known and nid not in seen:
            seen.add(nid)
            out.append((nid, _name(known[nid], nid)))
        elif nid not in known:
            # a named character present without a card (common in long, older saves): still a cast member;
            # npc_inputs builds a stand-in card from what the story records about them
            name = _proper_name(seg)
            sid = "npc:" + re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") if name else ""
            if sid and sid not in seen and sid not in known:
                seen.add(sid)
                out.append((sid, name))
        if len(out) >= C["npc_max"]:
            break
    return out


# ---------------------------------------------------------------- one NPC's slice of the save

def _rows_with(root, rel: str, nid: str, cols: tuple[str, ...]) -> list[str]:
    text = _read(root, rel)
    lines = text.split("\n")
    out = []
    for t in records.tables(text):
        idx = [t["head"].index(c) for c in cols if c in t["head"]]
        if not idx:
            continue
        head = "| " + " | ".join(t["head"]) + " |"
        hits = [lines[i] for i in t["rows"]
                if any(k < len(records._cells(lines[i])) and records._cells(lines[i])[k].lower() == nid for k in idx)]
        if hits:
            out += [head] + hits[-C["rows_cap"]:]
    return out


def npc_inputs(root, nid: str, name: str = "") -> dict:
    card = cards(root).get(nid, "")
    if not card and name:
        # no card: what the story records about them (class-filtered recall: never gm-secret)
        from ..memory import memory
        lines = memory.facts(root, name, [name], "", holder=nid)
        card = (f"# {name}\n(no card in the save; what the story records about {name}:)\n" + "\n".join(lines)) if lines \
            else f"# {name}\n(no card in the save yet)"
    knows = _rows_with(root, "KNOWLEDGE.md", nid, ("owner", "holder", "who"))
    rels = _rows_with(root, "RELATIONSHIPS.md", nid, ("source", "target", "a", "b", "from", "to"))
    agenda = ""
    if is_save(root):
        with root.save.lock:
            r = root.save.con.execute("SELECT goal, plan, mood, updated_turn FROM agenda WHERE npc=?", (nid,)).fetchone()
        if r:
            agenda = f"goal: {r[0]}\nplan: {r[1]}\nmood: {r[2]}\n(as of T{int(r[3] or 0):04d})"
        from . import party   # a companion knows it travels with the hero: its own PARTY row only
        from ..core.engine_native import state_map
        mine = [ln for ln in party.facts_lines(root, records._turn_no(state_map(root)) + 1) if f"({nid})" in ln]
        agenda = "\n".join(x for x in (agenda, *mine) if x)
    t, capped = type_of(card), _cap(card, C["card_cap"])
    if t:   # distinct-npcs.md: the type + its voice cue lead the card
        capped = pipeline.fill(C["type_line"], {"type": t, "cue": CUES[t]}) + "\n" + capped
    return {"id": nid, "name": _name(card, nid), "card": capped or "(no card)",
            "knows": "\n".join(knows) or "(nothing recorded)", "rels": "\n".join(rels) or "(none recorded)",
            "agenda": agenda or "(none yet)"}


# ---------------------------------------------------------------- distinct NPCs (docs/features/distinct-npcs.md)

TYPES = [t for t, _ in C["types"]]   # the 16 types in canonical order
CUES = dict(C["types"])
MBTI = re.compile(r"\b([EI][SN][TF][JP])\b")


def _type_line(card: str) -> tuple[int, str] | None:
    """(line index, raw value) of the card's first `type` row / `type:` line (bullets, bold, any case), else None."""
    for i, ln in enumerate(card.split("\n")):
        k = (tools_key(ln) or "").strip(" -*").lower()
        if k == "type":
            v = records._cells(ln)[1] if ln.lstrip().startswith("|") and len(records._cells(ln)) > 1 \
                else ln.split(":", 1)[1] if ":" in ln else ""
            return i, v.replace("*", "").strip()
    return None


def type_of(card: str) -> str:
    """The card's personality type (one of the 16, upper case) or ''."""
    hit = _type_line(card)
    m = MBTI.search(hit[1].upper()) if hit else None
    return m.group(1) if m else ""


def type_cue(card: str) -> str:
    """'ISTJ (plain, exact, ...)' for the card's type, '' when it has none."""
    t = type_of(card)
    return f"{t} ({CUES[t]})" if t else ""


def assign_types(entries: list[tuple[str, str]]) -> list[list[str]]:
    """Cast diversity: [(npc id, card)] in card order -> [[id, new type, reason]] for each card that needs one.
    Pass 1 keeps every card's own type while it is among the least used (the AI leads: no two share a type until
    all 16 are used); pass 2 gives each card left (no type / not a type / a taken type) the least-used type first
    in its own seeded order (FNV-1a32 of "<id>:<type>"), so the pick is stable per NPC. Twin: rust crew::assign_types."""
    from ..ui.hud import fnv1a32
    count, need, out = dict.fromkeys(TYPES, 0), [], []
    for nid, card in entries:
        t = type_of(card)
        if t and count[t] == min(count.values()):
            count[t] += 1
        else:
            hit = _type_line(card)
            need.append((nid, f"{t} taken" if t else f"was {hit[1]}" if hit and hit[1] else "missing"))
    for nid, why in need:
        low = min(count.values())
        pick = min((t for t in TYPES if count[t] == low), key=lambda t: (fnv1a32(f"{nid}:{t}".encode()), t))
        count[pick] += 1
        out.append([nid, pick, why])
    return out


def set_type(card: str, value: str) -> str:
    """The card with its type row set to `value` (replaced in place; else added after its last non-blank line, as a
    table row when that line is one, else a `type:` line). Nothing else in the card changes."""
    lines, hit = card.split("\n"), _type_line(card)
    if hit:
        i = hit[0]
        lines[i] = f"| type | {value} |" if lines[i].lstrip().startswith("|") else f"type: {value}"
        return "\n".join(lines)
    last = max((i for i, ln in enumerate(lines) if ln.strip()), default=0)
    lines.insert(last + 1, f"| type | {value} |" if lines[last].lstrip().startswith("|") else f"type: {value}")
    return "\n".join(lines)


def type_fixes(root, turn: str) -> list[tuple[str, str, str]]:
    """records.apply's last step: every NPC card with no valid type or a taken one gets a free one, written with a
    provenance note ("ISFP (code T0012; ENFP taken)"). -> [(file, new text, delta)]; [] when the cast is fine.
    Lazy for old saves: their cards get types on the next commit, other fields untouched."""
    cs = cards(root)
    fixes = assign_types(list(cs.items()))
    files: dict[str, str] = {}
    out = []
    d = root / "NPCS"
    names = sorted(p.name for p in d.iterdir() if p.is_file() and p.name.lower().endswith(".md")) if d.is_dir() else []
    for nid, t, why in fixes:
        card = cs[nid]
        new = set_type(card, f"{t} (code {turn}; {why})")
        rel = "NPCS.md"
        text = files.get(rel, _read(root, rel))
        if not (card.startswith("## ") and card in text):
            slug = nid.split(":", 1)[1]
            rel = "NPCS/" + next((f for f in names if f[:-3].lower().removeprefix("npc-").removeprefix("npc_") == slug), "")
            text = files.get(rel, _read(root, rel))
            if rel == "NPCS/" or card not in text:
                continue
        files[rel] = text.replace(card, new, 1)
        out.append((rel, nid, f"{rel[:-3]} {nid}.type | {t}"))
    return [(rel, files[rel], what) for rel, _nid, what in out]


PRONOUNS = ("she/her", "he/him", "they/them")
HAS_GENDER = re.compile(r"^[\s|*-]*(?:pronouns|gender)\b[\s*]*[:|]", re.M | re.I)


def pronoun_changes(root, intents: list[dict], changes: list) -> list[dict]:
    """Backfill: an NPC whose card has no pronouns:/gender: line gets the one its own agent gave, in this turn's
    transaction. Never overwrites a line; skips stand-in cards (no card in the save) and cards this turn's changes
    already rewrite. The hero is never touched (the player decides)."""
    out, cs, touched = [], cards(root), set()
    for c in changes:
        if isinstance(c, dict) and c.get("op") in ("section", "append"):
            touched.add(str(c.get("file", "")).replace("\\", "/").strip("/").lower())
            m = re.match(r"##\s+(npc:[a-z0-9][a-z0-9-]*)", str(c.get("heading", "")).strip().lower())
            touched |= {m.group(1)} if m else set()
    for it in intents:
        nid, pro = it.get("npc", ""), str(it.get("pronouns", "")).strip().lower()
        card = cs.get(nid)
        if pro not in PRONOUNS or not card or HAS_GENDER.search(card) or nid in touched:
            continue
        lines = card.split("\n")
        last = max((i for i, ln in enumerate(lines) if ln.strip()), default=0)
        add = f"| pronouns | {pro} |" if lines[last].lstrip().startswith("|") else f"pronouns: {pro}"
        if lines[0].startswith("## ") and lines[0] in _read(root, "NPCS.md").split("\n"):   # a section of NPCS.md
            body = lines[1:last + 1] + [add] + lines[last + 1:]
            out.append({"op": "section", "file": "NPCS.md", "heading": lines[0].strip(), "text": "\n".join(body) + "\n",
                        "why": "pronouns from the NPC's own agent"})
            continue
        slug = nid.split(":", 1)[1]
        d = root / "NPCS"
        f = next((p.name for p in sorted(d.iterdir()) if p.is_file() and p.name.lower().endswith(".md") and
                  p.stem.lower().removeprefix("npc-").removeprefix("npc_") == slug), None) if d.is_dir() else None
        if f and f"npcs/{f}".lower() not in touched:
            out.append({"op": "append", "file": f"NPCS/{f}", "text": add, "why": "pronouns from the NPC's own agent"})
    return out


def save_agendas(root, intents: list[dict], turn: int) -> None:
    """The cast's goals/plans/moods carry to the next turn (crew table in game.db, not an .md file)."""
    if not is_save(root):
        return
    with root.save.tx():
        for it in intents:
            root.save.con.execute(
                "INSERT INTO agenda(npc, goal, plan, mood, updated_turn) VALUES (?,?,?,?,?) ON CONFLICT(npc) DO UPDATE "
                "SET goal=excluded.goal, plan=excluded.plan, mood=excluded.mood, updated_turn=excluded.updated_turn",
                (it["npc"], it.get("wants", ""), it.get("does", ""), it.get("feels", ""), turn))


# ---------------------------------------------------------------- prompts

def _last(scene: str, key: str = "last_scene_cap") -> str:
    """The last scene block, its tail capped (token-cuts.md cut 10: NPC / cast last_scene_cap, idle wave
    idle_last_scene_cap; key "" = the whole scene, an NPC agent on a dramatic beat)."""
    s = (scene or "").strip()
    s = s[-C[key]:] if key else s
    return pipeline.fill(pipeline.P["last_scene"], {"scene": s}) if s else ""


def npc_facts(facts: str, who: list[tuple[str, str]]) -> str:
    """token-cuts.md cut 3: the CODE FACTS an NPC agent gets: the head + time lines (the first two), then only the
    lines that name one of `who` [(id, name)] (its id, or its name as a whole word). Every provider's line still
    reaches the Director and the Scene Writer whole; this filter is the NPC side only."""
    lines = facts.split("\n") if facts else []
    keys = [k.lower() for nid, name in who for k in (nid, name) if k]
    pat = re.compile("|".join(r"(?<![a-z0-9])" + re.escape(k) + r"(?![a-z0-9])" for k in keys)) if keys else None
    return "\n".join(lines[:2] + [ln for ln in lines[2:] if pat and pat.search(ln.lower())])


def npc_messages(rules: str, player: str, last_scene: str, inp: dict, facts: str = "", whole: bool = False) -> list[dict]:
    """token-cuts.md cut 1: the system is the role's rules + instructions only (the same bytes for every NPC agent,
    turn after turn: a caching provider reuses it); who the agent is, its CODE FACTS and its slice go in the user."""
    t = C["templates"]["npc"]
    v = {"rules": rules, "schema": pipeline._dumps(C["npc_schema"]), "player": player, "last_scene": _last(last_scene, "" if whole else "last_scene_cap"),
         "facts": facts, **inp}
    return [{"role": "system", "content": pipeline.fill(t["system"], v)},
            {"role": "user", "content": pipeline.fill(t["user"], v)}]


def cast_messages(rules: str, player: str, last_scene: str, inps: list[dict], facts: str = "",
                  whole: bool = False) -> list[dict]:
    t = C["templates"]["cast"]
    blocks = "\n\n".join(f"=== NPC {i['name']} ({i['id']}) ===\nCARD:\n{i['card']}\nKNOWS:\n{i['knows']}\n"
                         f"RELATIONSHIPS:\n{i['rels']}\nAGENDA:\n{i['agenda']}" for i in inps)
    v = {"rules": rules, "schema": pipeline._dumps(C["npc_schema"]), "player": player, "last_scene": _last(last_scene, "" if whole else "last_scene_cap"),
         "cast": blocks, "facts": facts}
    return [{"role": "system", "content": pipeline.fill(t["system"], v)},
            {"role": "user", "content": pipeline.fill(t["user"], v)}]


def tables(root) -> str:
    """Each table file's header row(s) + its last row (or JOURNAL's last line), and an NPCS card heading example."""
    out = []
    for rel in TABLE_FILES:
        text = _read(root, rel)
        if not text:
            continue
        lines = text.split("\n")
        ts = records.tables(text)
        if rel == "THREADS.md" and ts:   # the open rows, so the bookkeeping updates a thread this turn moves (not just the last row)
            out.append("THREADS.md open threads (a thread this turn moves: write its row again with the new status / last_touched):\n"
                       + threads_text(root))
        elif ts:
            for t in ts[:3]:
                out.append(f"{rel}{(' ' + t['section']) if t['section'] else ''}: " + lines[t["start"]].strip()
                           + (("\n  last row: " + lines[t["rows"][-1]].strip()[:300]) if t["rows"] else ""))
        else:
            last = next((ln for ln in reversed(lines) if ln.strip()), "")
            out.append(f"{rel} (append a line in the same shape as its last line): {last.strip()[:300]}")
    heads = [ln for ln in _read(root, "NPCS.md").split("\n") if ln.startswith("## npc:")]
    if heads:
        out.append(f"NPCS.md card heading example: {heads[-1].strip()}")
    return "\n".join(out) or "(no tables yet)"


def intents_text(intents: list[dict]) -> str:
    """The Scene Writer's NPC INTENTIONS. Never an NPC's `hides`: the paid run 12-16 narrated one ("He keeps his other
    cards close: the horned beast-child caged in the Bone Kennels"); the scene cannot tell what it never reads."""
    if not intents:
        return C["no_intents"]
    return "\n".join(f"- {i['npc']}: wants {i.get('wants', '')}; does {i.get('does', '')}"
                     + (f'; says "{i["says"]}"' if i.get("says") else "") + f"; feels {i.get('feels', '')}; "
                     f"toward the hero: {i.get('toward_hero', '')}" for i in intents)


def scene_messages(rules: str, player: str, plan: dict, intents: list[dict], outcomes: list[dict], memory: str,
                   tables_text: str, length: str = "", focus: str = "") -> list[dict]:
    """focus: test 1b's "answer this from these facts" block for a recall question (focus_text), "" otherwise."""
    t = C["templates"]["scene"]
    v = {"rules": rules, "formatting": pipeline.P["formatting"], "ops": C["ops"], "tables": tables_text,
         "player": player, "plan": pipeline._dumps(plan), "intents": intents_text(intents),
         "outcomes": pipeline.outcomes_text(outcomes), "memory": memory, "focus": focus}
    system = pipeline.fill(t["system"], v)
    return [{"role": "system", "content": system + ("\n\n" + length if length else "")},
            {"role": "user", "content": pipeline.fill(t["user"], v)}]


# ---------------------------------------------------------------- scene checks (test 1b: app-side, any model size)

def _toks(s: str) -> list[str]:
    return "".join(c.lower() if c.isalnum() else " " for c in s).split()


def _skip_line(ln: str) -> bool:
    """A line the prose checks ignore: a roll line, a heading / rule, a block marker, a referee note."""
    return ln.startswith(("[", "#", "---", "@@")) or ln.lstrip("*_ ").lower().startswith("referee")


def _sentences(text: str) -> int:
    """Sentence ends in text: each run of . ! ? … counts once."""
    n, prev = 0, False
    for ch in text:
        end = ch in ".!?…"
        n += end and not prev
        prev = end
    return n


def short_lines(prose: str) -> int:
    """Story lines under scene_check.short_words words (roll lines, headings and referee notes skipped)."""
    k = C["scene_check"]["short_words"]
    return sum(1 for ln in (x.strip() for x in prose.split("\n")) if ln and not _skip_line(ln) and len(ln.split()) < k)


def _unquoted(text: str) -> str:
    """text with every quoted span (straight or curly quotes, never across a line) blanked out."""
    out, q = [], False
    for ch in text:
        if ch in '"“”':
            q = (not q) if ch == '"' else ch == "“"
            out.append(" ")
            continue
        if ch == "\n":
            q = False
        out.append(" " if q else ch)
    return "".join(out)


def _hero_subject(prose: str, hero: str) -> bool:
    """The hero's name opening a sentence outside dialogue, then a lowercase word or 's ("Lin Yue doesn't answer.")."""
    t, i = _unquoted(prose), 0
    while True:
        i = t.find(hero, i)
        if i < 0:
            return False
        j, k = i, i + len(hero)
        while j > 0 and t[j - 1] in " \t*_—–-":
            j -= 1
        rest = t[k:k + 3]
        if (j == 0 or t[j - 1] in ".!?…\n") and (rest[:2] in ("'s", "’s") or (rest[:1] == " " and rest[1:2].islower())):
            return True
        i = k


def _list_item(ln: str) -> bool:
    """A bulleted ("- ", "* ", "• ", "+ ") or numbered ("1.", "2)", "**3.**") list line."""
    s = ln.strip()
    if s[:2] in ("- ", "* ", "• ", "+ "):
        return True
    s = s.lstrip("*_")
    k = len(s) - len(s.lstrip("0123456789"))
    return 0 < k <= 2 and s[k:k + 1] in (".", ")")


def drop_copied(scene: str, last: str) -> str:
    """paid run 12-16 (T2 /buy copied a T1 paragraph word for word): a paragraph whose 8-word windows are at least half
    copies of the last scene's (leakguard.shingles) goes. Short paragraphs (under 8 words) always stay. A scene that
    is mostly a copy is kept whole (dropping would leave the player almost nothing; the turn's other guards apply).
    Twin: rust crew::drop_copied."""
    from ..memory import leakguard
    if not last.strip():
        return scene
    seen, out = leakguard.shingles([last]), []
    for p in scene.split("\n\n"):
        own = leakguard.shingles([p])
        if not own or 2 * len(own & seen) < len(own):
            out.append(p)
    tidy = "\n\n".join(out)
    return tidy if 2 * len(tidy) >= len(scene) else scene


def menu_tail(prose: str) -> bool:
    """test 1c: the scene ends on a menu: 2+ list lines at the end of the story (roll / referee lines skipped), at most
    one short line (menu_tail_words) after them ("Or something else?")."""
    lines = [ln.strip() for ln in prose.split("\n") if ln.strip() and not _skip_line(ln.strip())]
    if len(lines) >= 2 and not _list_item(lines[-1]) and _list_item(lines[-2]) \
            and (len(lines[-1].split()) <= C["scene_check"]["menu_tail_words"] or lines[-1].endswith("?")):
        lines.pop()   # full: a closing question paragraph ("What will you do?") still makes it a menu
    n = 0
    while n < len(lines) and _list_item(lines[-1 - n]):
        n += 1
    return n >= 2


def scene_faults(prose: str, move: str, hero: str = "", names=()) -> list[str]:
    """test 1b: what a Scene Writer draft got wrong, in code (small models ignore the rule text): "fragments" (more
    than short_max lines under short_words words, or fewer than paragraphs_min paragraphs of 2+ sentences), "move"
    (a named person of the move or most of its key words missing), "person" (the hero's name as a sentence subject:
    third person), "menu" (test 1c: it ends on a numbered / bulleted option list, menu_tail). [] = fine or nothing
    written. Twin: rust crew::scene_faults."""
    K, out = C["scene_check"], []
    lines = [ln.strip() for ln in prose.split("\n")]
    if not any(ln and not _skip_line(ln) for ln in lines):
        return []
    paras, cur = [], []
    for ln in lines + [""]:
        if not ln:
            if cur:
                paras.append(" ".join(cur))
            cur = []
        elif not _skip_line(ln):
            cur.append(ln)
    if short_lines(prose) > K["short_max"] or sum(_sentences(p) >= 2 for p in paras) < K["paragraphs_min"]:
        out.append("fragments")
    m = " ".join(move.split())
    if m and not m.startswith("/"):
        pt, ml = set(_toks(prose)), " " + " ".join(_toks(m)) + " "
        # a name's words of 3+ letters must show (a short name like "Bo": its own words)
        miss = any(nt and f" {' '.join(nt)} " in ml and not any(w in pt for w in ([w for w in nt if len(w) >= 3] or nt))
                   for nt in (_toks(n) for n in names))
        skip = set(K["stop"]) | set(_toks(hero)) | {w for n in names for w in _toks(n)}
        want = list(dict.fromkeys(w for w in _toks(m) if len(w) >= 4 and w not in skip))
        hit = sum(1 for w in want if any(t.startswith(w[:5]) for t in pt))
        if miss or hit < min(K["move_words_min"], len(want)):
            out.append("move")
    h = " ".join(hero.split())
    if h and h.lower() not in ("hero", "you") and _hero_subject(prose, h):
        out.append("person")
    if menu_tail(prose):   # test 1c: a trailing option menu steers the player
        out.append("menu")
    low = prose.lower()
    if any(p in low for p in K["meta"]):   # notes about the instructions / the user shown as the scene (a repair leak)
        out.append("meta")
    return out


def fix_prompt(faults: list[str], move: str) -> str:
    """The ONE repair ask for a bad draft (sent after the draft itself)."""
    return pipeline.fill(C["scene_fix"], {"faults": "\n".join(C["fix_lines"][f] for f in faults), "player": move})


def recall_ask(move: str) -> bool:
    """A memory / history question ("what do I remember", "history of", "who was" ...: crew.json recall_ask)."""
    ml = " " + " ".join(_toks(move)) + " "
    return any(f" {p} " in ml for p in C["recall_ask"])


def recall_facts(root, move: str) -> list[str]:
    """What the hero can answer from: the hero's own KNOWLEDGE rows (newest first, never status false) then WORLD
    player-visible facts; class player-visible / character-known only (never gm-secret); ranked by the move's key
    words (5-letter stems), recall_max of them."""
    K = C["scene_check"]
    want = [w[:5] for w in dict.fromkeys(_toks(move)) if len(w) >= 4 and w not in K["stop"]]
    cands: list[str] = []
    for rel, hero_only in (("KNOWLEDGE.md", True), ("WORLD.md", False)):
        text = _read(root, rel)
        lines = text.split("\n")
        for t in records.tables(text):
            h = t["head"]
            fc = next((h.index(c) for c in ("content", "fact") if c in h), None)
            oc = next((h.index(c) for c in ("owner", "holder", "who") if c in h), None)
            if fc is None or "class" not in h or (hero_only and oc is None):
                continue
            cc, sc = h.index("class"), h.index("status") if "status" in h else None
            rows = [records._cells(lines[i]) for i in t["rows"]]
            for cs in (reversed(rows) if hero_only else rows):
                cell = lambda k: cs[k].strip() if k is not None and k < len(cs) else ""  # noqa: E731
                if cell(cc).lower() not in ("player-visible", "character-known") or not cell(fc) \
                        or (hero_only and cell(oc).lower() != "@protagonist") or cell(sc).lower() == "false":
                    continue
                cands.append(" ".join(cell(fc).split()))
    cands = list(dict.fromkeys(cands))
    score = lambda f: sum(1 for s in want if any(t.startswith(s) for t in _toks(f)))  # noqa: E731
    return sorted(cands, key=lambda f: -score(f))[:C["recall_max"]]


def focus_text(root, move: str) -> str:
    """The Scene Writer's "answer this from these facts" block for a recall question ("" for any other move)."""
    if not recall_ask(move):
        return ""
    facts = recall_facts(root, move)
    return "\n" + pipeline.fill(C["recall_answer"], {"facts": "\n".join("- " + f for f in facts)}) + "\n" if facts else ""


# ---------------------------------------------------------------- replies

def _objects(text: str) -> list:
    """Every top-level JSON value that starts with { in the text (a fence or prose around it is ignored)."""
    out, dec, i = [], json.JSONDecoder(), 0
    while True:
        i = text.find("{", i)
        if i < 0:
            return out
        try:
            v, j = dec.raw_decode(text, i)
            out.append(v)
            i = j
        except json.JSONDecodeError:
            i += 1


def scope_secrets(root, it: dict | None) -> dict | None:
    """full-3: an NPC's words and deeds never carry a GM_SECRET hidden fact play has not revealed (records.secret_leak):
    that line is dropped, the rest of the intention stays. Twin: rust crew::scope_secrets."""
    if it:
        facts = records.hidden_facts(root)
        for k in ("says", "does"):
            if it.get(k) and (records.secret_leak(root, it[k]) or records.secret_hint(facts, it[k])):
                it[k] = ""
    return it


def no_secret_file(text: str) -> str:
    """A FILES text without its GM_SECRET.md part (the pipeline mode's narrator). Twin: rust crew::no_secret_file."""
    out, skip = [], False
    for ln in text.split("\n"):
        if ln.startswith("----- "):
            skip = "GM_SECRET.md" in ln
        if not skip:
            out.append(ln)
    return "\n".join(out)


def scope_text(root, text: str) -> str:
    """Prepared notes as the storyteller reads them (before referee.mask_unmet): a line that gives away or hints at a
    hidden fact goes, here one of its names + one hidden word is enough; so does every off-screen move of a person a
    hidden fact is about (12-25: "OFF-SCREEN npc:leo-finch: ... (now at boathouse)" showed the missing clerk in seven
    scenes). Learned in play, the fact has no hidden words left and the lines come back. Twin: rust crew::scope_text."""
    facts = records.hidden_facts(root)

    def secret(ln: str) -> bool:
        ln = re.sub(r"\bnpc:([\w-]+)", lambda m: m[1].replace("-", " ").title(), ln)
        who = records._flat(ln[len("OFF-SCREEN "):].split(":", 1)[0]) if ln.startswith("OFF-SCREEN ") else ""
        return bool(who.strip() and any(f[3] and records._flat(f[0]).startswith(who) for f in facts)
                    or records.secret_leak(root, ln) or records.secret_hint(facts, ln, 1))
    return "\n".join(ln for ln in text.split("\n") if not secret(ln))


def scope_intents(root, intents: list) -> list:
    """The NPC intentions as the Scene Writer reads them: scope_plan, and one of a person who is not in the scene (STATE
    `present`) is read as an OFF-SCREEN note (scope_text): the missing clerk's own agent wrote "freezes in the boathouse
    loft" (12-25). Twin: rust crew::scope_intents."""
    from ..core.engine_native import state_map
    here = state_map(root).get("present", "").lower()
    note = lambda it: f"OFF-SCREEN {it.get('npc', '')}: " + " ".join(str(it.get(k) or "") for k in NPC_KEYS if k != "npc")
    ok = lambda it: str(it.get("npc", "")).lower() in here or scope_text(root, note(it).replace("\n", " "))
    return scope_plan(root, [it for it in intents if ok(it)])


def scope_plan(root, v, facts: list | None = None):
    """full-3 (engine-fixes-2026-12-15.md): the Director's plan as the Scene Writer / narrator reads it. The Director
    reads GM_SECRET, the call the player sees never does: a plan text that gives a hidden fact away (records.secret_leak)
    or hints at it (records.secret_hint) is blanked, a list item dropped; the rest of the plan stays. Twin: rust
    crew::scope_plan."""
    facts = records.hidden_facts(root) if facts is None else facts
    if isinstance(v, dict):
        return {k: scope_plan(root, x, facts) for k, x in v.items()}
    if isinstance(v, list):
        return [x for x in (scope_plan(root, y, facts) for y in v) if x != ""]
    return "" if isinstance(v, str) and (records.secret_leak(root, v) or records.secret_hint(facts, v)) else v


def _intent(v, nid: str | None = None) -> dict | None:
    if not isinstance(v, dict):
        return None
    it = {k: " ".join(str(v.get(k, "") or "").split()) for k in NPC_KEYS}
    if nid:
        it["npc"] = nid
    return it if it["npc"] and (it["does"] or it["wants"] or it["says"]) else None


def parse_npc(text: str, nid: str) -> dict | None:
    for v in _objects(text or ""):
        it = _intent(v, nid)
        if it:
            return it
    return None


def parse_cast(text: str, ids: list[str]) -> list[dict]:
    """medium crew: {"npcs":[...]} -> intents for the NPCs asked about (others dropped), in cast order."""
    got: dict[str, dict] = {}
    for v in _objects(text or ""):
        for x in (v.get("npcs") if isinstance(v, dict) and isinstance(v.get("npcs"), list) else [v]):
            it = _intent(x)
            if it and it["npc"].lower() in ids and it["npc"].lower() not in got:
                it["npc"] = it["npc"].lower()
                got[it["npc"]] = it
    return [got[i] for i in ids if i in got]


def rolls_for_records(outcomes: list[dict]) -> list[dict]:
    out = []
    for o in outcomes:
        dice = "[" + ",".join(str(d) for d in o["dice"]) + "]" + (
            " vs [" + ",".join(str(d) for d in o["opp_dice"]) + "]" if o.get("opp_dice") else "")
        out.append({"check": f"{o.get('actor', '')}: {o.get('action') or o.get('expr', '')}", "dice": dice, "total": o["total"],
                    "target": o["opp_total"] if o.get("opposed_by") else o["target"], "degree": o["degree"]})
    return out


def saved_note(rep: dict) -> str:
    rej = len(rep.get("rejected") or [])
    return pipeline.fill(C["saved"], {"turn": f"T{rep['turn']:04d}", "n": str(len(rep.get("applied") or [])),
                                       "rejected": pipeline.fill(C["rejected"], {"n": str(rej)}) if rej else ""})


# ---------------------------------------------------------------- idle wave (while the player reads)

HERO = "@protagonist"
IDLE = C["idle"]


def _turn_of(heading: str) -> int:
    m = re.search(r"\[T(\d+)\]", heading)
    return int(m.group(1)) if m else 0


def offscreen(root, present: list[str]) -> list[dict]:
    """NPCs with a card who are NOT in the scene, most recently touched first (card [Tnnnn]), max offscreen_max."""
    cs = cards(root)
    ids = sorted((n for n in cs if n not in present), key=lambda n: -_turn_of(cs[n].split("\n", 1)[0]))
    return [npc_inputs(root, n) for n in ids[:IDLE["offscreen_max"]]]


CLOSED = re.compile(r"resolv|closed|done|retired|complete", re.I)   # a THREADS status that ends the thread
TOUCH = C["touch"]


def threads_text(root) -> str:
    text = _read(root, "THREADS.md")
    lines = text.split("\n")
    out = []
    for t in records.tables(text):
        if "id" not in t["head"]:
            continue
        si = t["head"].index("status") if "status" in t["head"] else None
        rows = [lines[i] for i in t["rows"] if si is None or not CLOSED.search(
            (records._cells(lines[i]) + [""] * (si + 1))[si])]
        if rows:
            out += ["| " + " | ".join(t["head"]) + " |"] + rows[-C["rows_cap"]:]
    return "\n".join(out) or "(no open threads)"


def _plain(text: str) -> str:
    """Lowercase a-z / 0-9 words joined by one space; anything else separates ("Tie‑gang" == "Tie Gang")."""
    return " ".join(re.findall(r"[a-z0-9]+", (text or "").lower()))


def _name_runs(text: str) -> list[str]:
    """The Capitalised name runs of a thread's text, plain (_plain). A joiner (of / the / and) may sit inside a run
    ("Tower of Nine Sorrows") but never starts or ends one ("The ..." loses it); a possessive 's is dropped;
    punctuation, a lowercase word and an ALL-CAPS tag ("KARMA CHOICE") end a run. Twin: rust crew::name_runs."""
    J, out, cur = TOUCH["joiners"], [], []
    for tok in re.findall(r"[\w'’‐‑-]+|[^\w\s]", text or "") + ["."]:   # the "." closes the last run
        w = re.sub(r"['’]s$", "", tok)
        if (w[:1].isupper() and any(ch.islower() for ch in w)) or (cur and w.lower() in J):
            cur.append(w)
            continue
        while cur and cur[-1].lower() in J:
            cur.pop()
        while cur and cur[0].lower() in J:
            cur.pop(0)
        if cur:
            out.append(_plain(" ".join(cur)))
        cur = []
    return out


def _named(scene: str, runs: list[str]) -> bool:
    """scene (" " + _plain + " ") names the thread: a 2+ word run, or 2 consecutive words of one with no joiner in the
    pair, or two different single-word runs of single_min+ letters (one alone is too common a word)."""
    J, singles = TOUCH["joiners"], set()
    for r in runs:
        w = r.split()
        if len(w) == 1:
            if len(w[0]) >= TOUCH["single_min"] and f" {w[0]} " in scene:
                singles.add(w[0])
        elif f" {r} " in scene or any(f" {a} {b} " in scene for a, b in zip(w, w[1:]) if a not in J and b not in J):
            return True
    return len(singles) >= 2


def touch_threads(root, scene: str, changes: list) -> list[dict]:
    """Code bookkeeping (paid GUI round 1, engine-fixes-2026-12-15.md: THREADS.md never moved in a 10-turn game): each
    open thread (latest row per id; status not CLOSED) the shown scene names (_named, from its row's text) gets its row
    written again unchanged; records fills last_touched with this commit's turn. A thread the GM's own requests already
    write this turn is the GM's. -> row requests for this commit. Twin: rust crew::touch_threads."""
    s = f" {_plain(scene)} "
    if not s.strip():
        return []
    gm = set()
    for c in map(records.alias, changes or []):
        if isinstance(c, dict) and c.get("op") == "row" and \
                str(c.get("file") or "").replace("\\", "/").strip("/").lower() == "threads.md":
            gm |= {str(c[k]["id"]).strip().lower() for k in ("match", "values") if isinstance(c.get(k), dict) and c[k].get("id")}
    text = _read(root, "THREADS.md")
    lines, out = text.split("\n"), []
    for t in records.tables(text):
        h = t["head"]
        if "id" not in h or "status" not in h or not records._turn_col(h):
            continue
        latest = {}
        for i in t["rows"]:
            row = records._cells(lines[i]) + [""] * len(h)
            latest[row[h.index("id")]] = row
        for tid, row in latest.items():
            if tid and tid.lower() not in gm and not CLOSED.search(row[h.index("status")]) and \
                    _named(s, _name_runs(" | ".join(v for k, v in zip(h, row) if k not in ("id", "status")))):
                out.append({"op": "row", "file": "THREADS.md", "match": {"id": tid}, "values": {"id": tid},
                            "why": TOUCH["why"], **({"table": t["section"]} if t["section"] else {})})
    return out


def _q(root, sql: str, args=()) -> list:
    if not is_save(root):
        return []
    with root.save.lock:
        return root.save.con.execute(sql, args).fetchall()


def events_text(root, turn: int) -> str:
    rows = _q(root, "SELECT id, at, place, who, what FROM event WHERE state='pending' ORDER BY at, id")
    return "\n".join(f"- {i} (turn {a}{', in ' + str(a - turn) + ' turns' if a > turn else ', DUE'}): {w} @ {p} ({who})"
                     for i, a, p, who, w in rows) or "(none scheduled)"


def schedule(root, events: list, turn: int) -> None:
    if not is_save(root):
        return
    with root.save.tx():
        for e in events or []:
            try:
                n = max(1, min(int(e.get("in_turns", 1)), IDLE["event_horizon"]))
            except (TypeError, ValueError):
                continue
            eid = re.sub(r"[^a-z0-9-]+", "-", str(e.get("id", "")).lower()).strip("-") or f"ev-{turn}-{n}"
            root.save.con.execute("INSERT OR REPLACE INTO event(id, at, place, who, what, state) VALUES (?,?,?,?,?,?)",
                                  (eid, turn + n, str(e.get("place", "")), str(e.get("who", "")),
                                   str(e.get("what", "")), "pending"))


def due_events(root, turn: int, mark: bool = True) -> list[tuple]:
    """Events whose turn has come: handed to this turn's Director, then marked fired (mark=False: the turn's commit
    fires them, fire_events; phase6-robustness.md)."""
    rows = _q(root, "SELECT id, place, who, what FROM event WHERE state='pending' AND at <= ? ORDER BY at, id", (turn,))
    if mark:
        fire_events(root, [r[0] for r in rows])
    return rows


def fire_events(root, ids: list) -> None:
    if ids and is_save(root):
        with root.save.tx():
            root.save.con.executemany("UPDATE event SET state='fired' WHERE id=?", [(i,) for i in ids])


def put_prep(root, for_turn: int, dept: str, payload) -> None:
    if is_save(root):
        with root.save.tx():
            root.save.con.execute("INSERT OR REPLACE INTO prep(for_turn, dept, payload) VALUES (?,?,?)",
                                  (for_turn, dept, json.dumps(payload, ensure_ascii=False, sort_keys=True)))


def take_prep(root, turn: int, consume: bool = True) -> dict:
    """This turn's prep rows (dept -> payload); every row for this turn or older is consumed (stale = dropped).
    consume=False: a play turn only reads them; its commit drops them (drop_prep; phase6-robustness.md)."""
    rows = _q(root, "SELECT dept, payload FROM prep WHERE for_turn = ?", (turn,))
    if consume:
        drop_prep(root, turn)
    return {d: json.loads(p) for d, p in rows}


def drop_prep(root, turn: int) -> None:
    if is_save(root):
        with root.save.tx():
            root.save.con.execute("DELETE FROM prep WHERE for_turn <= ?", (turn,))


def heart_pairs(root, present: list[str], turn: int, mode: str) -> tuple[str, str] | None:
    """Count turns spent together for every pair in the scene (hero included); every heart_every-th shared turn a
    pair is ready for a beat. mode hero: only the hero's pairs; all: NPC<->NPC too; score: count only.
    Returns the pair with the most shared turns that is ready now, else None."""
    if not is_save(root):
        return None
    people = sorted(set([HERO] + present))
    pairs = [(a, b) for i, a in enumerate(people) for b in people[i + 1:]]
    with root.save.tx():
        for a, b in pairs:
            root.save.con.execute(
                "INSERT INTO together(a, b, turns, last_turn) VALUES (?,?,1,?) ON CONFLICT(a, b) DO UPDATE SET "
                "turns = turns + (CASE WHEN last_turn < excluded.last_turn THEN 1 ELSE 0 END), last_turn = excluded.last_turn",
                (a, b, turn))
    if mode == "score":
        return None
    ready = [(n, a, b) for (a, b) in pairs
             for (n,) in _q(root, "SELECT turns FROM together WHERE a=? AND b=?", (a, b))
             if n % IDLE["heart_every"] == 0 and (mode == "all" or HERO in (a, b))]
    return (max(ready)[1], max(ready)[2]) if ready else None


def between(root, a: str, b: str) -> str:
    rows = [r for r in _rows_with(root, "RELATIONSHIPS.md", a, ("source", "target"))
            if b in r.lower() or r.startswith("| source")]
    return "\n".join(rows) or "(nothing recorded between them yet)"


def heart_changes(root, a: str, b: str, shift: dict, turn: str) -> list[dict]:
    """The beat's small shifts as RELATIONSHIPS change requests, one per direction that has a row with those columns
    (an NPC's side only: the hero's own feelings are the player's, so a row FROM the hero never moves)."""
    text = _read(root, "RELATIONSHIPS.md")
    lines, out = text.split("\n"), []
    for src, dst in ((a, b), (b, a)):
        if src == HERO:
            continue
        for t in records.tables(text):
            h = t["head"]
            cols = [c for c in ("trust", "affection", "tension") if c in h and isinstance(shift.get(c), (int, float))]
            if not ({"source", "target"} <= set(h)) or not cols:
                continue
            hit = [i for i in t["rows"] if (records._cells(lines[i]) + [""] * len(h))[h.index("source")].lower() == src
                   and (records._cells(lines[i]) + [""] * len(h))[h.index("target")].lower() == dst]
            if not hit:
                continue
            cells = dict(zip(h, records._cells(lines[hit[-1]])))
            vals = {}
            for c in cols:
                old = records._num(cells.get(c)) or 0.0
                d = max(-0.2, min(0.2, float(shift[c])))
                vals[c] = f"{max(0.0, min(1.0, old + d)):.2f}"
            out.append({"op": "row", "file": "RELATIONSHIPS.md", "match": {"source": src, "target": dst},
                        "values": vals, "why": "heart"})
            break
    return out


def prep_text(prep: dict, due: list[tuple]) -> str:
    """The Director's view of what the idle wave prepared for this turn."""
    out = []
    w = prep.get("world") or {}
    if w.get("world"):
        out.append("WORLD: " + w["world"])
    for o in w.get("offscreen") or []:
        out.append(f"OFF-SCREEN {o.get('npc', '')}: {o.get('does', '')} (now at {o.get('where', '')})")
    for i, p, who, what in due:
        out.append(f"EVENT DUE NOW {i}: {what} @ {p} ({who})")
    hb = prep.get("heart") or {}
    if hb.get("beat") and hb.get("kind") != "none":
        out.append(f"HEART ({hb.get('kind')}) between {' and '.join(hb.get('pair', []))}: {hb['beat']}")
    for s in (prep.get("director") or {}).get("pushes") or []:
        out.append("PREPARED PUSH: " + s)
    rf = prep.get("referee") or {}   # referee.md: code's nudges + the correction the app already showed
    out += ["REFEREE: " + s for s in rf.get("pushes") or []]
    if rf.get("say"):
        out.append("REFEREE SAID (the app showed it as this scene's first line; continue from it): " + rf["say"])
    out += [str(x) for x in (prep.get("smith") or {}).get("lines") or []]   # skill-smith.md: a reached form renamed
    return pipeline.fill(C["prep_block"], {"text": "\n".join(out)}) if out else ""


def check() -> None:
    from ..core import store
    assert size(type("c", (), {"crew": " Medium "})) == "medium" and size(object()) == "full"
    # paid run 12-16: a paragraph copied from the last scene goes; a fresh one and a short echo stay (rust twin test)
    old = "The morning market breathes around you, steam baskets hissing and a smith's hammer ringing far off."
    new = ("You pay.\n\nFat Bao winks at you, pockets the silver with a flourish and slides the warm jade slip across "
           "the plank, already calling to the next customer about plum silk.")
    assert drop_copied(f"{new}\n\n{old}", f"A.\n\n{old}") == new, "copied paragraph"
    assert drop_copied(f"You pay.\n\n{old}", f"A.\n\n{old}") == f"You pay.\n\n{old}", "a mostly copied scene stays whole"
    assert drop_copied("Rain.\n\nRain.", "Rain.") == "Rain.\n\nRain." and drop_copied(old, "") == old
    assert "hides" not in intents_text([{"npc": "npc:a", "wants": "x", "hides": "the cage"}]) and \
        "the cage" not in intents_text([{"npc": "npc:a", "wants": "x", "hides": "the cage"}])
    assert parse_npc('noise {"npc":"x","wants":"gold","does":"draws","says":"","feels":"","toward_hero":"","hides":""}',
                     "npc:bo")["npc"] == "npc:bo"
    assert parse_npc('{"npc":"npc:bo"}', "npc:bo") is None, "an empty intention is no intention"
    assert [i["npc"] for i in parse_cast('```json\n{"npcs":[{"npc":"npc:b","does":"x"},{"npc":"npc:z","does":"y"},'
                                         '{"npc":"NPC:A","wants":"w"}]}\n```', ["npc:a", "npc:b"])] == ["npc:a", "npc:b"]
    with store.tempdir() as d:
        src = Path(d) / "src"
        (src / "NPCS").mkdir(parents=True)
        (src / "STATE.md").write_text("| field | value |\n|---|---|\n| present | Bo Renn, npc:ann, a guard |\n"
                                      "| position | location=loc:mill |\n| last_turn | T0003 |\n", encoding="utf-8")
        (src / "NPCS.md").write_text("# NPCS\n## npc:bo-renn [T0001]\n| name | Bo Renn |\n| voice | dry |\n", encoding="utf-8")
        (src / "NPCS" / "ann.md").write_text("# Ann\nname: Ann Vey\nlook: red coat\n", encoding="utf-8")
        (src / "KNOWLEDGE.md").write_text("| owner | content | class | turn |\n|---|---|---|---|\n"
                                          "| npc:bo-renn | the mill floods | character-known | T0001 |\n"
                                          "| npc:ann | Bo stole flour | character-known | T0002 |\n", encoding="utf-8")
        (src / "RELATIONSHIPS.md").write_text("## Edges\n| source | target | trust | turn |\n|---|---|---|---|\n"
                                              "| npc:ann | npc:bo-renn | 0.1 | T0002 |\n", encoding="utf-8")
        (src / "JOURNAL.md").write_text("| T0003 | day 1 | player-visible | Bo smiled. |\n", encoding="utf-8")
        root = store.import_folder(src, Path(d) / "db").root
        from ..ui import hud
        c = cast(root, hud.read(root))
        assert c == [("npc:bo-renn", "Bo Renn"), ("npc:ann", "Ann Vey")], c
        # STATE present often lists only the hero: NPCs named in the move / last scene join the cast
        assert cast(root, {"present_raw": ["@protagonist@mill"]}, "I wave at Ann across the yard.") == [("npc:ann", "Ann Vey")]
        assert cast(root, {"present_raw": []}, "The bo-renn ledger.") == [("npc:bo-renn", "Bo Renn")]
        assert cast(root, {"present_raw": []}, "A banner hangs.") == []
        # a named character present without a card still gets an agent (stand-in card from the story)
        assert cast(root, {"present_raw": ["Jian Lian with sword", "training staff at perimeter"]}) == \
            [("npc:jian-lian", "Jian Lian")]
        jl = npc_inputs(root, "npc:jian-lian", "Jian Lian")
        assert jl["name"] == "Jian Lian" and jl["card"].startswith("# Jian Lian\n(no card in the save"), jl["card"]
        # gender backfill from the NPC's own agent: table or line form, never a stand-in card, never twice
        ask = [{"npc": "npc:bo-renn", "pronouns": "He/Him"}, {"npc": "npc:ann", "pronouns": "she/her"},
               {"npc": "npc:jian-lian", "pronouns": "he/him"}, {"npc": "npc:ann", "pronouns": "it"}]
        assert pronoun_changes(root, ask, []) == [
            {"op": "section", "file": "NPCS.md", "heading": "## npc:bo-renn [T0001]",
             "text": "| name | Bo Renn |\n| voice | dry |\n| pronouns | he/him |\n\n", "why": "pronouns from the NPC's own agent"},
            {"op": "append", "file": "NPCS/ann.md", "text": "pronouns: she/her", "why": "pronouns from the NPC's own agent"}]
        assert pronoun_changes(root, ask, [{"op": "section", "file": "NPCS.md", "heading": "## npc:bo-renn [T0004]"},
                                           {"op": "append", "file": "npcs/Ann.md", "text": "x"}]) == [], "rewritten now"
        assert not HAS_GENDER.search(cards(root)["npc:ann"]) and HAS_GENDER.search("x\n- **Pronouns:** she/her") \
            and HAS_GENDER.search("| gender | f |") and not HAS_GENDER.search("genderless robes: grey")
        bo = npc_inputs(root, "npc:bo-renn")
        assert "the mill floods" in bo["knows"] and "Bo stole flour" not in bo["knows"], "an NPC sees only its own rows"
        assert "npc:ann | npc:bo-renn" in bo["rels"]
        save_agendas(root, [{"npc": "npc:bo-renn", "wants": "hide", "does": "runs", "feels": "afraid"}], 4)
        assert "goal: hide" in npc_inputs(root, "npc:bo-renn")["agenda"]
        tb = tables(root)
        assert "KNOWLEDGE.md: | owner | content | class | turn |" in tb and "JOURNAL.md (append" in tb, tb
        m = scene_messages("RULES", "I wave", {"beat": "rain"}, [bo | {"npc": "npc:bo-renn", "does": "runs"}], [], "", tb)
        assert "@@CHANGES" in m[0]["content"] and "npc:bo-renn: wants" in m[1]["content"]
        assert "KNOWLEDGE.md: | owner" in m[1]["content"] and "KNOWLEDGE.md: | owner" not in m[0]["content"], "tables: user side"
        n1, n2 = (npc_messages("RULES", "go", "", dict(i, facts="")) for i in (bo, jl))
        assert n1[0] == n2[0] and "Bo Renn" not in n1[0]["content"] and "YOU ARE: Bo Renn" in n1[1]["content"], \
            "token-cuts.md cut 1: one system for every NPC agent"
    f = "CODE FACTS\n- time: dusk\n- npc:bo-renn owes 3 coins\n- Bo Renn's shop is shut\n- hero skill: blade\n- Bobby sings"
    assert npc_facts(f, [("npc:bo-renn", "Bo Renn")]) == "CODE FACTS\n- time: dusk\n- npc:bo-renn owes 3 coins\n- Bo Renn's shop is shut"
    assert npc_facts(f, []) == "CODE FACTS\n- time: dusk" and npc_facts("", []) == ""
    # a repair that narrates the instructions is a fault ("meta"), never the scene
    leak = "The user is requesting a rewrite of the previous scene. It must follow PROSE, NOT FRAGMENTS and keep the rolls."
    assert "meta" in scene_faults(leak, "") and "meta" not in scene_faults("You wave. Bo waves back at you.", "")
    # paid GUI round 1: THREADS.md rows (from that run) the shown scene names are touched by code, nothing else is
    assert _name_runs("KARMA CHOICE: a horned beast-child is caged in the Bone Kennels of the tower; Tie Gang will pay "
                      "well for her. Free her (merit) or sell her (sin).") == ["bone kennels", "tie gang", "free"]
    assert _name_runs("The Tower of Nine Sorrows waits near Emberfall: three floors, a bronze key, Wen the Ninth Sorrow "
                      "and his inheritance.") == ["tower of nine sorrows", "emberfall", "wen the ninth sorrow"]
    with store.tempdir() as d:
        p = Path(d)
        (p / "THREADS.md").write_text(
            "# THREADS   (open narrative loops; always loaded; latest row per id wins)\n"
            "| id | status | opened | owed / payoff (what still has to happen) | last_touched |\n|---|---|---|---|---|\n"
            "| thread:cloudpeak-trial | open | T0000 | The Cloudpeak entrance trial opens in nine days at the Cloudpeak Martial"
            " Hall: five stages; outer / inner / core places. | T0000 |\n"
            "| thread:nine-sorrows | open | T0000 | The Tower of Nine Sorrows waits near Emberfall: three floors, a bronze "
            "key, Wen the Ninth Sorrow and his inheritance. | T0000 |\n"
            "| thread:reedmoor-debt | open | T0000 | KARMA CHOICE: Reedmoor owes Qu Bai 300 taels by the harvest festival. "
            "Pay or fight for the village (merit), or take Qu Bai's coin to collect it (sin). | T0000 |\n"
            "| thread:caged-beast-child | open | T0000 | KARMA CHOICE: a horned beast-child is caged in the Bone Kennels of "
            "the tower; Tie Gang will pay well for her. Free her (merit) or sell her (sin). | T0000 |\n"
            "| thread:gang-war | open | T0000 | The Red Lotus Knives and the Azure Fang fight over Lowstack; each wants "
            "the hero inked or on their payroll. | T0000 |\n"
            "| thread:moonwell-lotus | open | T0000 | Physician Lan Yue needs a Moonwell Lotus from Moonwell Marsh: the only"
            " cure for deep corruption (quest cure). | T0000 |\n"
            "| thread:missing-prince | open | T0000 | The Ninth Prince vanished last year; the Emperor offers a marquisate. "
            "| T0000 |\n| thread:oath | open | T0000 | Bram swore an oath to Hask. | T0000 |\n"
            "| thread:oath | resolved | T0000 | Bram swore an oath to Hask. | T0002 |\n\n"
            "## Resolved  (retired threads — one line each, kept for continuity)\n| id | opened | resolved | outcome |\n"
            "|---|---|---|---|\n", encoding="utf-8")
        s29 = ("“Move sharp! Marquis Tie‑gang wants the gate clear before sundown.” ... a distant tower that rises against "
               "the skyline—the Tower of Nine Sorrows.\n\nYou remember what’s whispered in the taverns: the Tower holds a "
               "sword‑saint’s inheritance, and Marquis Tie‑gang—the Mayor of Emberfall—has been gathering sellswords.")
        s37 = ("“Seen ’em before,” Dun rumbles, his voice like stone grinding stone. “They hire out of the Red Lotus for "
               "picking off runners. Cheap knives, cheaper morals.”")
        ids = lambda scene, ch=(): [o["match"]["id"] for o in touch_threads(p, scene, list(ch))]   # noqa: E731
        assert ids(s29) == ["thread:nine-sorrows", "thread:caged-beast-child"], ids(s29)
        assert ids(s37) == ["thread:gang-war"], ids(s37)
        assert ids("The road runs on toward Emberfall.") == [] and ids("") == []
        assert ids("Hask waits; Bram does not come.") == [], "a resolved thread (latest row) is never touched"
        assert ids(s37, [{"op": "thread", "values": {"id": "thread:gang-war", "status": "advancing"}}]) == [], "the GM's"
        assert ids("Lowstack burns while Ninth Prince rumours spread; Cloudpeak waits.") == ["thread:missing-prince"]
        assert touch_threads(p, s37, [])[0] == {"op": "row", "file": "THREADS.md", "match": {"id": "thread:gang-war"},
                                                "values": {"id": "thread:gang-war"}, "why": TOUCH["why"]}
        (p / "STATE.md").write_text("| field | value |\n|---|---|\n| last_turn | T0011 |\n", encoding="utf-8")
        rep = records.apply(p, touch_threads(p, s29, []), {"player_input": "I look up."})
        assert not rep["rejected"], rep["rejected"]
        t = (p / "THREADS.md").read_text(encoding="utf-8")
        assert "a bronze key, Wen the Ninth Sorrow and his inheritance. | T0012 |" in t and t.count("| T0012 |") == 2, t
    print("crew ok")


if __name__ == "__main__":
    from rpgtui.social import crew as _c
    _c.check()
