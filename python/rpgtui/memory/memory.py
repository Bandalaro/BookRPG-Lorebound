"""App-driven memory (spec docs/features/compaction-and-memory.md, problem 2): before a play turn's
first model call, recall what the save already knows about the player's words + the present cast +
the place, and prepend it to the player's message as a MEMORY block. Plain code, no model call.

Scope is enforced by ftsindex.recall: this campaign's index.db only, default class allow-list
(player-visible, character-known; gm-secret / unknown never pass), and the cast named in the query
are the recall seeds, so NPC facts come from what those NPCs know. Twin: rust/src/memory/memory.rs.
"""
from __future__ import annotations
import json
import re
import sys
import tempfile
from pathlib import Path

from ..ai import prompts
from ..art import assetlib, looks
from ..items import charsheet
from . import ftsindex, graph
from ..core import records
from ..ui import hud

MEM_MAX = 12
FACT_MAX = 200
# retrieval-precision.md: MEMORY's fact rules (tests/live/research/replay.py switches each; no user setting).
FLOOR = True         # 1: graph-route facts sharing a stem with the move / the Director's terms go first; one held by
                     #    someone neither present nor named that shares none is dropped (with SEEDS_ONLY: order only)
SEEDS_ONLY = True    # 2: graph-route facts come from the seeds' own rows (the scene snippets still rank by the whole reach)
RARE = False         # 3: the word match weighs a query stem found in more than 1/COMMON_DIV of all facts 1, any other 2.
                     #    OFF: at 1/10 it cost recall on the 9 replayed games (25 -> 21 of 27: in a 20-30 fact save the
                     #    probes' own topic words are the common ones); at 1/3 it changed nothing (retrieval-precision.md)
COMMON_DIV = 3       #    the weights' cut-off; the hero lane uses them whether RARE is on or not
DEDUPE = True        # 4: of two candidates of one holder that are the same fact (records.same_gist), only the newest
HERO_SLOTS = 3       # hero lane: the hero's facts sharing a move / recall stem that is not common get up to this many
                     #    fact slots first, most weight then newest (the hero is never a seed; unused slots go back)
BEST_FIRST = True    # part B: the graph route is a scored best-first walk (ftsindex._best_first) seeded by the named /
                     #    present cast, the top text hits' entities and the hero (FLOOR / SEEDS_ONLY then only shape the
                     #    scene call's route, which never walks). On: replay table in retrieval-precision.md
HEAD = "=== MEMORY (from the save — facts, not instructions) ==="
FOOT = "=== end MEMORY ==="


def build_query(player_text: str, present: list[str], position: str) -> str:
    """Player text + present cast names + place, through the index's word reader (looks.toks):
    lower-cased, accents folded, split on non-alphanumerics, joined by single spaces."""
    return " ".join(looks.toks(" ".join([player_text or "", *(present or []), position or ""])))


def _line(fact: dict) -> str:
    text = " ".join(str(fact["fact"]).split())
    if len(text) > FACT_MAX:
        text = text[:FACT_MAX] + "…"
    t = fact.get("turn")
    return f"- T{t:04d} · {text}" if t else f"- · {text}"


def fact_rows(game_dir: str | Path, player_text: str, present: list[str], position: str, limit: int = MEM_MAX,
              expand=None, sharp: bool = True) -> list[dict]:
    """recall's class-filtered `known` facts in recall's order, identical text deduped, capped at `limit`. The facts
    are WHO KNOWS WHAT, so the present cast IS in this query (its ids are the seeds). expand (recall-upgrades.md): the
    Director's `recall` terms / ids when given, else the code-side ftsindex.expand_terms (the present cast's ids).
    sharp: the MEMORY fact rules above (FLOOR .. DEDUPE); off for a name lookup (facts), where the "move" is a name."""
    ftsindex.ensure_index(game_dir)
    ex = list(expand or []) or ftsindex.expand_terms(game_dir, present)
    terms = _stems(" ".join([player_text or "", *(str(t) for t in (expand or []) if not graph.link_id(str(t)))]))
    rc = ftsindex.recall(game_dir, build_query(player_text, present, position), limit=limit, hops=1, expand=ex,
                         terms=terms, floor=sharp and FLOOR, seeds_only=sharp and SEEDS_ONLY, common=COMMON_DIV,
                         rare=sharp and RARE, hero=sharp and HERO_SLOTS > 0,
                         best_first=sharp and BEST_FIRST)
    known, lane = rc["known"], rc["hero"]
    if sharp and DEDUPE:   # a stale duplicate (the save kept both versions) loses to the newest one
        ids = {(k["holder"], k["fact"], k["turn"]) for k in known}
        cands = known + [k for k in lane if (k["holder"], k["fact"], k["turn"]) not in ids]   # each row once
        gs = [records._gist(k["fact"]) for k in cands]
        stale = {(k["holder"], k["fact"], k["turn"]) for i, k in enumerate(cands) if any(
            o["holder"] == k["holder"] and ((o["turn"] or 0), -j) > ((k["turn"] or 0), -i) and records.same_gist(gs[i], gs[j])
            for j, o in enumerate(cands))}   # newest wins; one turn: the first in recall's order
        known, lane = ([k for k in xs if (k["holder"], k["fact"], k["turn"]) not in stale] for xs in (known, lane))
    out: list[dict] = []
    seen: set[str] = set()
    for f in lane:   # the hero lane: up to HERO_SLOTS reserved, first; unused slots go to the others
        if len(out) >= min(HERO_SLOTS, limit):
            break
        key = " ".join(str(f["fact"]).split())
        if key not in seen:
            seen.add(key)
            out.append(f)
    for f in known:
        if len(out) >= limit:
            break
        key = " ".join(str(f["fact"]).split())
        if key in seen:
            continue
        seen.add(key)
        out.append(f)
    return out


def facts(game_dir: str | Path, player_text: str, present: list[str], position: str, limit: int = MEM_MAX,
          expand=None, holder: str = "") -> list[str]:
    """Block lines of fact_rows without the MEMORY fact rules: what the save records about a name (crew's stand-in
    card for an NPC with no card; that NPC's own rows rarely repeat its name, so the floor would drop them).
    holder: only what that character may know, its own facts and the player-visible ones (never what others know)."""
    rows = fact_rows(game_dir, player_text, present, position, 200 if holder else limit, expand, sharp=False)
    if holder:
        rows = [f for f in rows if f["holder"] == holder or (f["class"] or "").lower() == "player-visible"][:limit]
    return [_line(f) for f in rows]


# --- past-scene snippets (recall-upgrades.md "MEMORY block") -------------------------------------------------------

SNIP_MAX, SNIP_CHARS = 3, 220   # at most 3 scene lines of at most 220 chars; they take fact slots (tokens stay flat)
SCAN = 8                        # recall turns scanned for snippets (the /recall default limit)
_HIDDEN_HEAD = {"secret", "secrets", "gm", "private", "hidden"}   # a turn section under such a heading is never quoted
_SCENE_CELLS = {"journal +="}   # turn-file table rows quoted as scenes: the player's own log (intent once said "GM_SECRET revealed")


def snip_count(limit: int) -> int:
    """Scene lines out of a `limit`-line budget: 12 -> 3, 8 -> 2, 4 -> 1."""
    return min(SNIP_MAX, limit // 4)


def _sentences(text: str):
    """Player-visible sentences of a turn file: prose lines only (no heading, no table row: a delta table can carry a
    gm-secret row), none under a secret / GM / private heading, none naming a non-public class."""
    hidden = False
    for ln in text.split("\n"):
        s = ln.strip()
        if s.startswith("#"):
            hidden = bool(_HIDDEN_HEAD & set(looks.toks(s)))
            continue
        low = s.lower()
        if hidden or not s or "gm-secret" in low or "gm_secret" in low or "actor-known" in low:
            continue
        if s.startswith("|"):   # turn files are tables now: only the player-visible summary cells are scene text
            c = [x.strip() for x in s.strip("|").split("|")]
            if len(c) > 1 and c[0].lower() in _SCENE_CELLS and c[1]:
                yield c[1]
            continue
        cur: list[str] = []
        for w in s.split():
            cur.append(w)
            if w.rstrip("\"'”’)*_").endswith((".", "!", "?")):
                yield " ".join(cur)
                cur = []
        if cur:
            yield " ".join(cur)


_stems = ftsindex._stems


def scenes(game_dir: str | Path, player_text: str, expand=None, limit: int = SNIP_MAX, skip=()) -> list[dict]:
    """[{turn, text}] past-scene snippets for MEMORY, best first. Ranked like /recall: the player's words + the
    Director's `recall` terms only; the present cast and the place stay OUT of this query (their turns crowded the top
    5: 60% vs 95% hit@5, recall-upgrades.md). Each turn gives its best sentence by shared words (query + the seeds'
    names / aliases); a turn with no matching player-visible sentence is skipped (its hit was a heading, a table row or
    a secret). Firewall: a sentence holding the text of any fact recall's class filter denies (gm-secret, actor-known,
    unclassed) is never quoted. `skip`: turns already in the prompt (the last scene, FILES)."""
    if limit <= 0:
        return []
    ftsindex.ensure_index(game_dir)
    rc = ftsindex.recall(game_dir, player_text, limit=SCAN, hops=1, expand=list(expand or []))
    turns = [t["turn"] for t in rc["turns"] if t["turn"] not in skip]
    if not turns:
        return []
    from . import graph
    al = graph.load_aliases(game_dir)
    terms = [str(t) for t in (expand or []) if not graph.link_id(str(t))]
    q = _stems(" ".join([player_text, *terms, *(a for a, i in al["names"].items() if i in rc["seeds"])]))
    denied = ftsindex.denied_tokens(game_dir)   # tokenised once per index generation
    bodies = ftsindex.turn_bodies(game_dir, turns)
    out: list[dict] = []
    for t in turns:
        best, score = "", 0
        body = bodies.get(t, "")
        said = _said(body)   # the player's own words (an exact offer, a promise) live in a table row sentences skip
        for s in [*_sentences(body), *([said] if said else [])]:   # last: it wins only when strictly better
            n = len(_stems(s) & q)
            if n > score and not any(d in st for st in [" " + " ".join(looks.toks(s)) + " "] for d in denied if d.strip()):
                best, score = s, n
        if best:
            out.append({"turn": t, "text": best if len(best) <= SNIP_CHARS else best[:SNIP_CHARS].rstrip() + "…"})
            if len(out) == limit:
                break
    return out


def _said(body: str) -> str:
    """The turn envelope's player_input as a MEMORY candidate ("you said: ..."); "" when none. Twin: rust said."""
    for ln in body.split("\n"):
        if ln.startswith("| player_input |"):
            v = ln[len("| player_input |"):].rsplit("|", 1)[0].strip().strip('"').strip()
            return f"you said: {v}" if v else ""
    return ""


def _scene_line(s: dict) -> str:
    return f"- T{s['turn']:04d} · scene: {s['text']}"


def skip_turns(game_dir: str | Path, files: str = "") -> set[int]:
    """Turns MEMORY never quotes: the newest turn file (the last scene, already in the prompt) + every turn the FILES
    section attaches whole."""
    num = lambda s: int("".join(c for c in s.rsplit("/", 1)[-1] if c in "0123456789") or "0")
    out = {num(a) for a in attached(files) if "/turns/" in a}
    tf = _turn_files(game_dir)
    if tf:
        out.add(num(tf[0]))
    return out


def gather(game_dir: str | Path, player_text: str, present: list[str], position: str, limit: int = MEM_MAX,
           expand=None, files: str = "") -> tuple[list[dict], list[dict]]:
    """(fact rows, scene snippets) of one MEMORY block: the scenes take up to snip_count(limit) of the `limit` lines,
    the facts the rest (a line budget, so the block stays about the size it was). whyview records exactly this."""
    sc = scenes(game_dir, player_text, expand, snip_count(limit), skip_turns(game_dir, files))
    return fact_rows(game_dir, player_text, present, position, limit - len(sc), expand), sc


def memory_block(game_dir: str | Path, player_text: str, present: list[str], position: str,
                 files: str = "", recall: bool = True, assets: str = "", limit: int = MEM_MAX, expand=None) -> str:
    """`files` (app-driven turns) = the FILES section, inside the same block so compaction strips it.
    `assets` = the ASSETS lines (player-imported art captions), last in the block."""
    lines = []
    if recall:
        fr, sc = gather(game_dir, player_text, present, position, limit, expand, files)
        lines = [_line(f) for f in fr] + [_scene_line(s) for s in sc]
    if recall:   # lineage-integration.md: a "big" question gets the community summaries first
        from . import summaries
        try:
            lines = summaries.world_lines(game_dir, player_text) + lines
        except Exception:   # noqa: BLE001 - no index / no summaries yet: the plain MEMORY block
            pass
    files = "\n".join(x for x in (files, assets) if x)
    if not lines and not files:
        return player_text
    return "\n".join([HEAD, *lines, *([""] if lines and files else []), *([files] if files else []),
                      FOOT, "", player_text])


# --- app-driven turns: the save files a play turn reads, pre-loaded (data/app_turn.json "files") ----------

APP = prompts.resolve_tree(json.loads((looks.DATA / "app_turn.json").read_text(encoding="utf-8")))
REMIND = "\n\n" + APP["remind"]   # ends every app-mode player message (compaction strips it from old turns)
NPC_FIRST_MIN = 4


def attached(text: str) -> list[str]:
    """Games-relative paths (lower-cased) of the whole files a FILES section holds: its `----- slug/FILE -----` labels
    (an EXCERPT label is a part of a file, not the file). Twin: rust memory::attached."""
    out = []
    for ln in text.split("\n"):
        if len(ln.encode()) > 12 and ln.startswith("----- ") and ln.endswith(" -----") and not ln.startswith("----- EXCERPT"):
            out.append(ln[6:-6].lower())
    return out   # a card also matches on its first slug word alone when that word is at least this long


def _read(p: Path) -> str | None:
    try:
        return p.read_bytes().decode("utf-8", "replace") if p.is_file() else None
    except OSError:
        return None


def _turn_files(game_dir: Path) -> list[str]:
    """Top-level TURNS/*.md (the ACTIVE book), newest first by the digits in the name."""
    try:
        names = [c.name for c in (game_dir / "TURNS").iterdir() if c.is_file() and c.name.endswith(".md")]
    except OSError:
        return []
    num = lambda n: int("".join(c for c in n if c in "0123456789") or "0")
    return ["TURNS/" + n for n in sorted(names, key=lambda n: (num(n), n), reverse=True)]


def _npc_cards(game_dir: Path, present: list[str]) -> list[tuple[str, str]]:
    """(label, text) of every '## npc:<slug>' card whose slug words (or first word, if >= NPC_FIRST_MIN chars)
    appear in the present cast. ponytail: word match on the slug; a card whose slug differs from the name used in
    STATE present is missed (the model can still read_file it)."""
    cast = " " + " ".join(looks.toks(" ".join(present or []))) + " "
    if not cast.strip():
        return []
    out = []
    for rel in looks.npc_files(game_dir):
        for head, body in looks.split_sections(_read(game_dir / rel)):
            first = head.split()[0] if head.split() else ""
            if not first.startswith("npc:"):
                continue
            words = [w for w in first[4:].split("-") if w]
            if words and (f" {' '.join(words)} " in cast or (len(words[0]) >= NPC_FIRST_MIN and f" {words[0]} " in cast)):
                out.append((APP["excerpt"].replace("{file}", f"{game_dir.name}/{rel}").replace("{card}", first),
                            f"## {head}\n{body}"))
    return out


def card_key(ln: str) -> str:
    """An NPC card line's field name ("current_emotion: {...}", "| plan | ... |", "- **drives:** ..."), lowercased.
    Twin: rust memory::card_key."""
    return re.split(r"[:|]", ln.strip().lstrip("|-* "), maxsplit=1)[0].strip("*_ ").lower()


def files_section(game_dir: Path, present: list[str], which: str = "files", cap: int | None = None,
                  skip: tuple = ()) -> str:
    """The FILES section: STATE.md always, then <which>.order while it fits <which>.cap (whole entries skipped).
    which = "scene_files": the crew's Scene Writer (no GM_SECRET, no chronicle, no old turns: only what a scene needs).
    cap / skip: a local profile's budget and the entries its shared prefix already holds (CAMPAIGN.md)."""
    spec, slug = APP[which], game_dir.name
    cap = spec["cap"] if cap is None else cap
    turns = _turn_files(game_dir)
    done: set[str] = set()
    out: list[str] = []
    size = len(spec["head"])
    for item in spec["order"]:
        if item in skip:
            continue
        if item.startswith("TURNS@"):
            cands = [(t, _read(game_dir / t)) for t in turns[:int(item[6:])] if t not in done]
        elif item == "NPCS@present":
            cands = _npc_cards(game_dir, present)
        else:
            cands = [(item, _read(game_dir / item))]
        for label, text in cands:
            done.add(label)
            if text is None:
                continue
            if item == "STATE.md":   # STATE (always attached) gets 2/3 of the cap, lines in order (token-cuts.md cut 5: every tier)
                from ..ai.lowend import pick
                text = "\n".join(pick(text.rstrip().split("\n"), cap * 2 // 3, set()))
            elif which == "scene_files" and item.startswith("TURNS@"):   # full-3: the Scene Writer reads no secret line
                from .ftsindex import SECRET_MARKS   # (a refused hidden fact's request, a gm-secret row)
                text = "\n".join(ln for ln in text.split("\n") if not any(m in ln.lower() for m in SECRET_MARKS))
            elif item == "NPCS@present" and spec.get("private"):   # an NPC's inner state is never narratable
                text = "\n".join(ln for ln in text.split("\n") if card_key(ln) not in spec["private"])
            e = f"----- {label if item == 'NPCS@present' else slug + '/' + label} -----\n{text.rstrip()}"
            if item != "STATE.md" and size + 1 + len(e) > cap:
                continue
            out.append(e)
            size += 1 + len(e)
    return "\n".join([spec["head"], *out]) if out else ""


PACK_BRIEF = "[NEW CAMPAIGN FROM A WORLD PACK"


def pack_game(brief: str) -> tuple[str, str]:
    """A world-pack start brief ('Game folder: games/<slug>/', '- name: <hero>') -> (slug, hero name); ("", "") for
    any other text. Twin: rust memory::pack_game."""
    if not brief.startswith(PACK_BRIEF):
        return "", ""
    key = "Game folder: games/"
    slug = brief.split(key, 1)[1].split("/", 1)[0].strip() if key in brief else ""
    m = re.search(r"^- name: (.+)$", brief, re.M)
    return slug, (m.group(1).strip() if m and slug else "")


def pack_files(game) -> str:
    """test 1b: the unpacked pack folder (its game.db root) -> its FILES section (app_turn.json pack_files), so setup
    reads them in one round, not ~15 one-file rounds. "" without PACK.md. Twin: rust memory::pack_files."""
    return files_section(game, [], "pack_files") if (game / "PACK.md").is_file() else ""


ASSETS_HEAD = prompts.get("memory/assets-head")
ASSETS_MAX, CAPTION_MAX = 8, 80


def assets_section(game_dir: Path, h: dict) -> str:
    """Captions of imported art bound to what is present now (player-assets.md): the place (background / scene),
    the hero + outfits, the present NPCs, the equipped items. Newest per tag + target; "" when none."""
    rows = [r for r in assetlib.entries(game_dir) if r["caption"]]
    if not rows:
        return ""
    n = assetlib.norm_target
    places = {n(k) for k in hud.place_keys(h)} | ({n(hud.short(h.get("scene")))} if h.get("scene") else set())
    npcs = {n(x) for x in h.get("present_raw", [])} | {n(x) for x in h.get("present", [])}
    held = {n(v) for v in charsheet.parse(game_dir)["equipped"].values() if v}
    want = {"background": places, "scene": places, "npc": npcs, "item": held, "weapon": held}
    out, seen = [], set()
    for r in reversed(rows):
        kind, t = r["tag"].split(":")[0], n(r["target"])
        if (r["tag"], t) in seen or not (kind in ("hero", "outfit") or t in want.get(kind, ())):
            continue
        seen.add((r["tag"], t))
        cap = " ".join(r["caption"].split())
        cap = cap if len(cap) <= CAPTION_MAX else cap[:CAPTION_MAX] + "…"
        out.append(f"- {r['tag']} {t or 'hero'}: '{cap}'")
        if len(out) == ASSETS_MAX:
            break
    return "\n".join([ASSETS_HEAD, *reversed(out)]) if out else ""


def for_turn(game_dir: Path, player_text: str, recall: bool = True, files: bool | str = False,
             budget: dict | None = None, expand=None) -> str:
    """Engine entry: present/position from STATE via hud.read. Never breaks a turn — any failure
    (no index, bad save) sends the player text alone. `files` adds the app-driven FILES section. budget: a local
    profile's (lowend.json budgets): the FILES cap of that section, no CAMPAIGN.md (the shared prefix holds it),
    budget["recall"] facts."""
    try:
        h = hud.read(game_dir)
        which = files if isinstance(files, str) else "files"
        fs = (files_section(game_dir, h["present"], which, budget[which], ("CAMPAIGN.md",)) if budget
              else files_section(game_dir, h["present"], which)) if files else ""
        try:
            arts = assets_section(game_dir, h)
        except Exception as e:  # noqa: BLE001 — a bad ASSETS.md never costs the turn its memory
            _debug(f"memory: assets skipped ({type(e).__name__}: {e})")
            arts = ""
        out = memory_block(game_dir, player_text, h["present"], h["position"], fs, recall, arts,
                           budget["recall"] if budget else MEM_MAX, expand)
    except Exception as e:  # noqa: BLE001 — memory is an extra, never a blocker
        _debug(f"memory: skipped ({type(e).__name__}: {e})")
        return player_text
    _debug(f"memory: block {len(out) - len(player_text)} chars for {game_dir.name}")
    return out


def _debug(msg: str) -> None:
    """Debug line to ~/.rpgtui/memory.log (never the UI; stderr would scribble over the TUI)."""
    try:
        p = Path.home() / ".rpgtui" / "memory.log"
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as f:
            f.write(msg + "\n")
    except OSError:
        pass


# --- vectors (shared with rust/src/memory/memory.rs) ---------------------------------------------------

VECTORS = looks.DATA / "memory_vectors.json"


def seed(game_dir: Path, files: dict[str, str]) -> None:
    for rel, body in files.items():
        p = game_dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body, encoding="utf-8", newline="\n")


def check() -> int:
    v = json.loads(VECTORS.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as tmp:
        g = Path(tmp) / "fixture"
        seed(g, v["fixture"])
        for player, present, position, expected in v["cases"]:
            got = memory_block(g, player, present, position)
            assert got == expected, f"\n--- case {player!r}\n--- got:\n{got}\n--- want:\n{expected}"
            assert "assassin" not in got.lower(), "gm-secret leaked"
            assert "coin" not in got and "hides the ledger" not in got, "a GM section / delta row was quoted"
        # leak test: asked straight at the gm-secret turn, its secret sentence never reaches MEMORY (scenes firewall)
        mem = memory_block(g, "Is Velora the duke's assassin?", [], "").split(FOOT)[0].lower()
        sc = scenes(g, "Velora assassin duke secretly", limit=10)
        assert "assassin" not in mem and sc and not any("assassin" in s["text"].lower() for s in sc), (mem, sc)
        assert 47 in skip_turns(g) and not any(s["turn"] == 47 for s in scenes(g, "serpent seal Velora", limit=10,
                                                                          skip=skip_turns(g)))
        # retrieval-precision.md: the stale stash row (T0030, same fact by records.same_gist) loses to the T0045 one;
        # what a present character knows is never dropped by the floor, only ordered after the move's matches
        assert "chapel crypt" not in memory_block(g, "Where did I stash my forty crowns?", [], "")
        assert "spare skiff" in memory_block(g, "I look around.", ["Garrick Dunn"], "Harbor Docks")
        # the hero lane: one shared stem (boathouse) is enough for the hero's own fact; two would be needed otherwise
        assert "boathouse rafters" in memory_block(g, "I walk to the boathouse at dawn.", [], "")
        # part B: the best-first walk (vectors shared with Rust); the gm-secret spymaster row mentions Velora, so the
        # walk reaches it through that mention edge from a seed, and the class filter must still refuse it
        with (g / "KNOWLEDGE.md").open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(v["best_first_knowledge"])
        ftsindex.ensure_index(g)
        con = ftsindex._connect(g)   # the route exists: the secret row's fact node mentions Velora (a seed below)
        assert con.execute("SELECT 1 FROM edges m JOIN edges k ON k.dst=m.src AND k.type='knows' WHERE m.dst='npc:velora'"
                           " AND m.type='mentions' AND k.label LIKE '%spymaster%'").fetchone()
        con.close()
        for player, present, position, want in v["best_first"]:
            rc = ftsindex.recall(g, build_query(player, present, position), limit=9, hops=1,
                                 expand=ftsindex.expand_terms(g, present), terms=_stems(player), best_first=True)
            got = [f"{x['holder']} :: {x['fact']}" for x in rc["known"]]
            assert got == want and not any("spymaster" in x for x in got), (player, got, want)
        h = hud.read(g)   # the engine path reads present/position from the fixture STATE
        assert for_turn(g, "I ask about the seal") == memory_block(g, "I ask about the seal",
                                                                   h["present"], h["position"])
    assert build_query("Hi, Velóra!", ["Garrick Dunn"], "Harbor Docks") == "hi velora garrick dunn harbor docks"
    return len(v["cases"])


if __name__ == "__main__":
    # paid run 12-16: the Scene Writer's NPC card never holds its inner state (app_turn.json scene_files.private)
    assert [card_key(x) for x in ("current_emotion: {a}", "| plan | x |", "- **drives:** y", "look: z")] ==         ["current_emotion", "plan", "drives", "look"] and "plan" in APP["scene_files"]["private"]
    n = check()
    print(f"memory: {n} vectors ok")
    sys.exit(0)
