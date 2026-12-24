"""Native-Python port of the RPG-Engine save validator (Node lib/*.mjs).

Pure stdlib, read-only. The .md save files remain the source of truth. This mirrors
the Node semantics EXACTLY (first-wins STATE fields, int-vs-string drift compare,
the TURN regexes, turns numbered 1..N), so the Python play path needs no Node.

Ported faithfully from:
  skills/rpg-engine/engine/lib/md.mjs       (md parsing core)
  skills/rpg-engine/engine/lib/validate.mjs (structural validator)
  skills/rpg-engine/engine/lib/project.mjs  (parseEnvelope/latestTurn/derive/compare)
  skills/rpg-engine/engine/lib/preflight.mjs (blocking logic; advisory layers stubbed)

CODE-01: this output is a DEV/OOC surface — never relay it into player-facing prose.

Caller: app.py (/validate, /doctor commands) + this module's own __main__ self-check.
"""
from __future__ import annotations

import re
from pathlib import Path
from .store import P, is_save

# --- regexes (md.mjs) ---
TURN = re.compile(r"T(\d{3,4})\b")                 # [T0007] or bare T0007
TURN_G = re.compile(r"T(\d{3,4})\b")               # used with findall
TURN_BRANCH = re.compile(r"T\d{3,4}\s*@([a-z0-9-]+)")  # branch tag via the turn token

# column-header synonyms -> canonical role
HOLDER = ["owner", "holder", "entity", "who"]
FACT = ["content", "fact", "claim", "belief", "statement"]
KLASS = ["class", "visibility"]
FROM = ["source", "from", "subject"]
TO = ["target", "to", "object"]
KEY = ["field", "key"]
VALUE = ["value", "val"]

# CAMPAIGN.md content_rating: (value, New Game label, art level). One list, read by suggest.py / screens.py;
# mirrored in rust/src/core/validate.rs. 'standard' (every old save) = teen. No save migration.
RATINGS = (("all-ages", "All ages", "modest"), ("standard", "Standard", "teen"), ("mature-18", "Mature 18+", "mature"))


def rating_value(raw: str | None) -> str:
    """'mature-18 (standard | mature-18)' / '`standard`' -> its first word, lowercased ('' if none)."""
    return ((raw or "").replace("`", "").split() or [""])[0].lower()


def rating_art(raw: str | None) -> str:
    """The art level for a content_rating: modest / teen / mature (blank or unknown = standard = teen)."""
    return next((a for v, _, a in RATINGS if v == rating_value(raw)), "teen")


def clamp_rating(camp: dict) -> str:
    """content_rating as the campaign may run it (educational-genre.md): `genre_lens: educational` never runs
    mature-18 (or an unknown value) — it reads as standard, or all-ages in `educational_mode: kids`. Else the raw value."""
    raw = camp.get("content_rating") or ""
    if rating_value(camp.get("genre_lens")) == "educational" and rating_value(raw) not in ("all-ages", "standard"):
        return "all-ages" if rating_value(camp.get("educational_mode")) == "kids" else "standard"
    return raw


def campaign_rating(game_dir) -> str:
    """The campaign's clamped content_rating ('' when the save names none)."""
    return clamp_rating(state_map(P(game_dir), "CAMPAIGN.md"))


def read(path: Path | str) -> str | None:
    try:
        return P(path).read_text(encoding="utf-8")
    except OSError:
        return None


def _cells(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


_SEP_CELL = re.compile(r"^:?-{1,}:?$")


def _is_sep(line: str) -> bool:
    s = line.strip()
    if not s.startswith("|"):
        return False
    cs = _cells(s)
    return len(cs) > 0 and all(_SEP_CELL.match(c) for c in cs)


def parse_tables(text: str | None) -> list[dict]:
    """Every markdown table row as a dict keyed by lowercased header; raw under _row."""
    rows: list[dict] = []
    lines = (text or "").split("\n")
    # normalize CRLF like the JS /\r?\n/ split
    lines = [ln[:-1] if ln.endswith("\r") else ln for ln in lines]
    i = 0
    n = len(lines)
    while i < n:
        if not lines[i].strip().startswith("|"):
            i += 1
            continue
        block = []
        while i < n and lines[i].strip().startswith("|"):
            block.append(lines[i])
            i += 1
        sep = next((k for k, l in enumerate(block) if _is_sep(l)), -1)
        if sep == -1:
            header = _cells(block[0])
            data = block[1:]
        else:
            header = _cells(block[sep - 1 if sep >= 1 else 0])
            data = block[sep + 1:]
        hdr = [h.lower() for h in header]
        for l in data:
            if _is_sep(l):
                continue
            c = _cells(l)
            d: dict = {}
            for k, val in enumerate(c):
                d[hdr[k] if k < len(hdr) else f"col{k}"] = val
            d["_row"] = l.strip()
            rows.append(d)
    return rows


def pick(d: dict, names: list[str]):
    for nm in names:
        if d.get(nm):
            return d[nm]
    return None


_COLON = re.compile(r"^([A-Za-z][A-Za-z0-9_]*)\s*:\s*(.+?)\s*$")


def colon_fields(text: str | None) -> list[tuple[str, str]]:
    """`key: value` lines outside tables/code fences."""
    out: list[tuple[str, str]] = []
    fenced = False
    for raw in (text or "").split("\n"):
        line = raw.strip()
        if line.startswith("```"):
            fenced = not fenced
            continue
        if fenced or line[:1] in ("|", "#", "-", ">"):
            continue
        m = _COLON.match(line)
        if m:
            out.append((m.group(1).lower(), m.group(2)))
    return out


def state_fields(game_dir: Path, name: str = "STATE.md") -> list[tuple[str, str]]:
    """STATE (or any save file's) fields from BOTH shapes: colon lines (real saves) and a field/value table."""
    return fields_text(read(game_dir / name) or "")


def fields_text(text: str) -> list[tuple[str, str]]:
    out = colon_fields(text)
    for d in parse_tables(text):
        k = pick(d, KEY)
        v = pick(d, VALUE)
        if k and v is not None:
            out.append((k.lower(), v))
    return out


def state_map(game_dir: Path, name: str = "STATE.md") -> dict[str, str]:
    m: dict[str, str] = {}
    for k, v in state_fields(game_dir, name):
        if k not in m:  # first wins (top of file)
            m[k] = v
    return m


_CANON_NAME = re.compile(r"^T?(\d{4})\.md$", re.IGNORECASE)
_MD_NAME = re.compile(r"\.md$", re.IGNORECASE)
_SUMMARY = re.compile(r"_SUMMARY", re.IGNORECASE)
_HAS3_4 = re.compile(r"\d{3,4}")
_DIGITS34 = re.compile(r"(\d{3,4})")
_BOOK = re.compile(r"book-", re.IGNORECASE)


def list_turn_files(game_dir: Path) -> list[dict]:
    """All turn files under TURNS/ (incl. book-*/). num=-1 for misfiled/misnamed."""
    base = game_dir / "TURNS"
    out: list[dict] = []

    def walk(d: Path, in_book: bool) -> None:
        try:
            ents = sorted(d.iterdir())
        except OSError:
            return
        for e in ents:
            if e.is_dir():
                walk(e, in_book or bool(_BOOK.search(e.name)))
                continue
            canon = _CANON_NAME.match(e.name)
            if canon:
                out.append({"num": int(canon.group(1)), "path": e, "inBook": in_book, "misnamed": False})
            elif _MD_NAME.search(e.name) and _HAS3_4.search(e.name) and not _SUMMARY.search(e.name):
                m = _DIGITS34.search(e.name)
                out.append({"num": int(m.group(1)) if m else -1, "path": e, "inBook": in_book, "misnamed": True})

    walk(base, False)
    return out



def turn_nums(text: str | None) -> list[int]:
    return [int(m) for m in TURN_G.findall(text or "")]


def newest_tag(text: str | None):
    n = turn_nums(text)
    return max(n) if n else None


_INT = re.compile(r"\d+")


def as_int(s) -> int | None:
    m = _INT.search("" if s is None else str(s))
    return int(m.group(0)) if m else None


# ============================ validate.mjs ============================

HARD_SINGLE = {
    "world_date", "scene", "position", "save_revision", "absolute_day",
    "life_state", "engine_version", "active_branch", "last_turn", "open_decision", "equipped",
}
FRESHNESS_GAP = 10
ENGINE_VERSION = "0.11"   # migration-0-11.md: 0.10 saves migrate on Load (migrate.py)
PROVENANCE_FILES = [
    "KNOWLEDGE.md", "JOURNAL.md", "WORLD.md", "RELATIONSHIPS.md", "NPCS.md", "FACTIONS.md", "GAZETTEER.md",
]
KNOWN_CLASS = ["player-visible", "character-known", "actor-known", "gm-secret"]
_KNOWN_CLASS_SET = set(KNOWN_CLASS)

_NUMERIC = re.compile(r"^\d+$")
_DICE_ROW = re.compile(r"^\s*-\s*\[?T(\d{3,4})\]?")
_DICE_BOILER_ROW = re.compile(r"^\s*-\s*\[?T\d", re.IGNORECASE | re.MULTILINE)
_NO_ROLLS = re.compile(r"no rolls committed yet", re.IGNORECASE)
_RESOLVED = re.compile(r"resolved|retired|closed")


def _all_numbered_files(game_dir: Path) -> list[Path]:
    out: list[Path] = []
    pat = re.compile(r"^T?\d{4}\.md$", re.IGNORECASE)

    def walk(d: Path) -> None:
        try:
            ents = sorted(d.iterdir())
        except OSError:
            return
        for e in ents:
            if e.is_dir():
                walk(e)
            elif pat.match(e.name):
                out.append(e)

    walk(game_dir)
    return out


def _canonical_turn_path(game_dir: Path, p: Path) -> bool:
    rel = p.relative_to(game_dir).parts
    # allowed: TURNS/NNNN.md or TURNS/book-NN/NNNN.md
    if rel[0] != "TURNS":
        return False
    if len(rel) == 2:
        return True
    if len(rel) == 3 and _BOOK.match(rel[1]):
        return True
    return False


def _dice_books(game_dir: Path) -> list[dict]:
    out: list[dict] = []
    books_root = game_dir / "TURNS"
    try:
        ents = sorted(books_root.iterdir())
    except OSError:
        return out
    for e in ents:
        if e.is_dir() and _BOOK.search(e.name):
            out.append({"abs": e / "DICE.md", "rel": f"TURNS/{e.name}/DICE.md"})
    return out


def _rel(game_dir: Path, p: Path) -> str:
    return str(p.relative_to(game_dir)).replace("\\", "/")


ITEM_KINDS = {"weapon", "armor", "outfit", "shield", "tool", "consumable", "trinket", "key", "misc"}
ITEM_SLOTS = {"main-hand", "off-hand", "both-hands", "body", "armor", "head", "accessory", "pack"}
TREE_STATUS = {"owned", "available", "locked"}
_NODE_ID = re.compile(r"^(attr|sk|ab|sp):[a-z0-9][a-z0-9-]*(@\d+)?$")
DESC_MAX = 120


def _character_checks(text: str | None, equipped: str | None, W) -> None:
    """Light v-next checks (inventory-and-skill-tree.md): warnings only, absent columns are fine."""
    if text is None:
        return

    def warn(what: str, bad: list[str], hint: str) -> None:
        if bad:
            W(f"CHARACTER.md: {len(bad)} {what} (e.g. {', '.join(bad[:3])}) — {hint}")

    rows = parse_tables(text)
    items = [d for d in rows if "item" in d and "slot" in d]
    warn("item(s) with an unknown kind/slot",
         [d["item"] for d in items if (d.get("kind") and d["kind"].lower() not in ITEM_KINDS)
          or (d["slot"] and d["slot"].lower() not in ITEM_SLOTS)],
         "kind: " + "|".join(sorted(ITEM_KINDS)) + "; slot: " + "|".join(sorted(ITEM_SLOTS)))
    warn("skill-tree node(s) with a bad id/status",
         [d["node"] for d in rows if "node" in d and "status" in d
          and (not _NODE_ID.match(d["node"]) or d["status"].lower() not in TREE_STATUS)],
         "id attr:/sk:/ab:/sp:<slug>[@N], status owned|available|locked")
    warn(f"desc(s) over {DESC_MAX} chars",
         [pick(d, ["skill", "ability", "node", "item"]) or "?" for d in rows if len(d.get("desc", "")) > DESC_MAX],
         "keep desc to one short line")
    if equipped and items:
        names = {d["item"].lower() for d in items}
        bad = [v.strip() for part in equipped.split(";") if "=" in part
               for v in [part.split("=", 1)[1]] if v.strip() and v.strip().lower() not in names]
        if bad:
            W(f"STATE.equipped names item(s) not in CHARACTER.md Equipment (e.g. {', '.join(bad[:3])})")


def validate(game_dir: str | Path) -> dict:
    game_dir = P(game_dir)
    errors: list[str] = []
    warnings: list[str] = []
    E = errors.append
    W = warnings.append

    # --- STATE fields ---
    pairs = state_fields(game_dir)
    counts: dict[str, int] = {}
    for k, _v in pairs:
        counts[k] = counts.get(k, 0) + 1
    for k, cnt in counts.items():
        if cnt > 1 and k in HARD_SINGLE:
            E(f"STATE.md: hard-single field '{k}' appears {cnt}x (one row per key)")

    def field(name: str):
        for k, v in pairs:
            if k == name:
                return v
        return None

    # --- turn files ---
    turns = list_turn_files(game_dir)
    nums = sorted(t["num"] for t in turns if t["num"] > 0 and not t["misnamed"])
    hi = nums[-1] if nums else 0

    for t in turns:
        if t["misnamed"]:
            W(f"TURNS: misnamed turn-like file '{_rel(game_dir, t['path'])}' (expected NNNN.md)")

    for p in _all_numbered_files(game_dir):
        if not _canonical_turn_path(game_dir, p):
            E(f"misfiled turn file outside TURNS/: {_rel(game_dir, p)}")

    seen = set(nums)
    missing = [n for n in range(1, hi + 1) if n not in seen]
    if missing:
        show = ", ".join(f"T{n:04d}" for n in missing[:12])
        E(f"turn numbering gaps ({len(missing)}): {show}{' …' if len(missing) > 12 else ''}")

    dup_num = [n for i, n in enumerate(nums) if i > 0 and nums[i - 1] == n]
    if dup_num:
        E("duplicate turn numbers: " + ", ".join(f"T{n:04d}" for n in dict.fromkeys(dup_num)))

    # --- save_revision / last_turn ---
    sv_raw = field("save_revision")
    sv_numeric = sv_raw is not None and bool(_NUMERIC.match(str(sv_raw).strip()))
    if sv_raw is None:
        E("STATE.md: save_revision missing")
    elif not sv_numeric:
        E(f"STATE.md: save_revision is non-numeric ('{sv_raw}') — must equal the turn count")
    lt = as_int(field("last_turn"))
    if lt is not None and hi and lt < hi:
        E(f"STATE.last_turn T{lt:04d} lags highest turn file T{hi:04d} (STATE stopped saving each turn)")
    sr = as_int(sv_raw) if sv_numeric else None
    if sr is not None and lt is not None and sr != lt:
        W(f"save_revision {sr} != last_turn {lt} (A13: should match)")
    if lt is not None and hi and nums and len(nums) != hi:
        W(f"turn file count {len(nums)} != highest turn {hi} (gaps/misfiles present)")

    # --- engine_version gate ---
    ev = field("engine_version")
    if ev is not None and str(ev).strip() == "":
        E("STATE.md: engine_version present but blank (must be a version string)")
    elif ev is not None and str(ev).strip() != ENGINE_VERSION:
        E(f"engine_version '{ev}' != {ENGINE_VERSION} (RESUME-01: route to rpg-migrate, do not play)")

    # --- B6a: active_branch resolution ---
    ab = field("active_branch")
    if ab is not None and str(ab).strip() and str(ab).strip() != "main":
        active = str(ab).strip()
        seen_br = {"main"}
        for t in turns:
            text = read(t["path"])
            if text is None:
                continue
            m = TURN_BRANCH.search(text)
            if m:
                seen_br.add(m.group(1))
        if active not in seen_br:
            E(f"STATE.md: active_branch '{active}' points to no committed branch (known: {', '.join(seen_br)})")

    # --- B6b: cross-branch delta contamination ---
    for t in turns:
        if t["num"] <= 0 or t["misnamed"]:
            continue
        text = read(t["path"])
        if text is None:
            continue
        header_text = re.split(r"^##\s", text, maxsplit=1, flags=re.MULTILINE)[0]
        hm = TURN_BRANCH.search(header_text)
        turn_branch = hm.group(1) if hm else "main"
        for d in parse_tables(text):
            bm = TURN_BRANCH.search(d["_row"])
            if bm and bm.group(1) != turn_branch:
                E(f"{_rel(game_dir, t['path'])}: delta tagged branch '{bm.group(1)}' under turn on branch "
                  f"'{turn_branch}' (cross-branch contamination): {d['_row'][:60]}")

    # --- provenance ---
    for name in PROVENANCE_FILES:
        text = read(game_dir / name)
        if text is None:
            continue
        for d in parse_tables(text):
            if not TURN.search(d["_row"]):
                E(f"{name}: row without [Tnnnn] provenance: {d['_row'][:70]}")

    # --- default-deny KNOWLEDGE class ---
    text = read(game_dir / "KNOWLEDGE.md")
    if text is not None:
        for d in parse_tables(text):
            holder = pick(d, HOLDER)
            fact = pick(d, FACT)
            if not holder or not fact:
                continue
            from .records import ascii_text   # GM typography in a class cell ('actor‑known') -> ASCII; lazy import
            cls = ascii_text(pick(d, KLASS) or "").lower()
            if cls not in _KNOWN_CLASS_SET:
                E(f"KNOWLEDGE.md: row class '{cls or '(blank)'}' not one of "
                  f"{'/'.join(KNOWN_CLASS)} (default-deny → gm-secret): {d['_row'][:60]}")

    # --- freshness ---
    if lt is not None:
        for name in ("JOURNAL.md", "THREADS.md"):
            text = read(game_dir / name)
            if text is None:
                continue
            nt = newest_tag(text)
            if nt is not None and lt - nt > FRESHNESS_GAP:
                W(f"{name}: newest tag T{nt:04d} lags last_turn T{lt:04d} by >{FRESHNESS_GAP} "
                  f"(tracking went dark)")

    # --- THREADS open cap ---
    text = read(game_dir / "THREADS.md")
    if text is not None:
        open_n = 0
        for d in parse_tables(text):
            s = (pick(d, ["status"]) or "").lower()
            if s and not _RESOLVED.search(s):
                open_n += 1
        if open_n > 20:
            W(f"THREADS.md: {open_n} open threads (>20 cap — merge/retire the stalest, see rpg-patchwork)")

    # --- DICE consistency ---
    rows = 0
    ids: list[int] = []
    sources = [{"abs": game_dir / "DICE.md", "rel": "DICE.md"}, *_dice_books(game_dir)]
    for s in sources:
        text = read(s["abs"])
        if text is None:
            continue
        if _NO_ROLLS.search(text) and _DICE_BOILER_ROW.search(text):
            W(f"{s['rel']}: says \"No rolls committed yet\" but has roll rows (stale boilerplate)")
        for line in text.split("\n"):
            m = _DICE_ROW.match(line)
            if m:
                rows += 1
                ids.append(int(m.group(1)))
    out_of_order = any(i > 0 and n < ids[i - 1] for i, n in enumerate(ids))
    if out_of_order:
        W("DICE: roll rows are not in turn order (append-only ledger should be monotonic)")
    cursor = as_int(field("rng_cursor"))
    if cursor is not None and rows and cursor != rows:
        E(f"rng_cursor {cursor} != DICE row count {rows} (determinism drift; recount = row count)")

    # --- HUD: numeric CAMPAIGN tracks but prose STATE tracks (game-ui-v2 §1.8) ---
    from ..ui import hud
    st_tracks = field("tracks")
    camp_tracks = state_map(game_dir, "CAMPAIGN.md").get("tracks", "")
    if st_tracks and hud.has_numeric_max(camp_tracks) and all(t.value is None for t in hud.parse_tracks(st_tracks, "")):
        W(f"STATE.tracks is prose ('{st_tracks[:40]}…') — write name=value (e.g. health=4) so the HUD can show it")

    # --- content rating: one of the three values (ratings lane) ---
    rv = rating_value(state_map(game_dir, "CAMPAIGN.md").get("content_rating"))
    if rv and rv not in [r[0] for r in RATINGS]:
        W(f"CAMPAIGN.content_rating '{rv}' is not all-ages | standard | mature-18 (read as standard)")
    if rv and rv != rating_value(campaign_rating(game_dir)):
        W(f"CAMPAIGN.content_rating '{rv}' is above the educational lens's ceiling (read as {campaign_rating(game_dir)})")

    # --- inventory + skill tree (v-next CHARACTER/STATE columns; old saves without them pass) ---
    _character_checks(read(game_dir / "CHARACTER.md"), field("equipped"), W)

    # --- looks (world-looks): the apps draw from kind/look; a missing one is only a warning ---
    from ..art import looks

    def lw(name: str, what: str, ids: list[str], hint: str) -> None:
        if ids:
            W(f"{name}: {len(ids)} {what} (e.g. {', '.join(ids[:3])}) — {hint}")

    text = read(game_dir / "GAZETTEER.md")
    if text is not None:
        lw("GAZETTEER.md", "place(s) without kind/look",
           [e["id"] for e in looks.entries(text) if not e["id"].startswith("npc:")
            and not (e["fields"].get("kind") and e["fields"].get("look"))],
           "add kind + look so the apps can draw them")
    text = read(game_dir / "FACTIONS.md")
    if text is not None:
        lw("FACTIONS.md", "faction(s) without look",
           [e["id"] for e in looks.entries(text) if not e["id"].startswith("npc:")
            and not e["fields"].get("look")], "add look (livery words)")
    for rel_name in looks.npc_files(game_dir):
        text = read(game_dir / rel_name)
        if text is not None:
            lw(rel_name, "NPC card(s) without look", looks.card_ids_without_look(text),
               "add look (3-8 visual words)")

    # --- strays (misfiled-turns): turn files outside every campaign folder — a TURNS/ at the project
    # root (parent of games/), or a games/ sibling with TURNS/ but no CAMPAIGN.md (a misspelt slug) ---
    g = P(game_dir)
    games = g.parent if is_save(g) else g.resolve().parent   # a game.db root's parent is the games folder
    if games.name.lower() == "games":
        root = games.parent
        dirs = [root / "TURNS"]
        try:
            dirs += [e / "TURNS" for e in games.iterdir()
                     if e.is_dir() and not e.name.startswith(".") and not (e / "CAMPAIGN.md").exists()]
        except OSError:
            pass
        stray = sorted(_rel(root, p) for d in dirs for p in _all_numbered_files(d))
        if stray:
            W(f"misfiled turns: {len(stray)} turn file(s) outside any campaign folder (e.g. {', '.join(stray[:3])})"
              " — written to the project root or a misspelt slug; they belong in games/<slug>/TURNS/")

    return {"errors": errors, "warnings": warnings}


# ============================ project.mjs ============================

_SECTION_H = re.compile(r"^##\s+(.+?)\s*$")


def parse_envelope(text: str | None, num: int) -> dict:
    sections: dict[str, list[str]] = {}
    cur: str | None = None
    for line in (text or "").replace("\r\n", "\n").split("\n"):
        h = _SECTION_H.match(line)
        if h:
            cur = h.group(1).lower()
            sections[cur] = []
            continue
        if cur is not None:
            sections[cur].append(line)

    def text_of(name: str) -> str:
        return "\n".join(sections.get(name, []))

    def fields_of(name: str) -> dict:
        return dict(colon_fields(text_of(name)))

    deltas = []
    for d in parse_tables(text_of("committed deltas")):
        tm = TURN.search(d["_row"])
        row = {
            "op": pick(d, ["op"]) or "",
            "target": pick(d, ["target"]) or "",
            "value": pick(d, ["value"]) or "",
            "turn": tm.group(0) if tm else None,
        }
        if row["op"] or row["target"]:
            deltas.append(row)
    return {"num": num, "env": fields_of("envelope"), "close": fields_of("close"),
            "resolution": fields_of("resolution"), "deltas": deltas}


def latest_turn(game_dir: Path):
    turns = [t for t in list_turn_files(game_dir) if t["num"] > 0 and not t["misnamed"]]
    if not turns:
        return None
    top = max(turns, key=lambda t: t["num"])
    text = read(top["path"])
    return None if text is None else parse_envelope(text, top["num"])


def derive(game_dir: Path) -> dict:
    turns = [t for t in list_turn_files(game_dir) if t["num"] > 0 and not t["misnamed"]]
    last = latest_turn(game_dir)
    d: dict = {
        "last_turn": max((t["num"] for t in turns), default=None) if turns else None,
        "turn_file_count": len(turns),
    }
    if last:
        sr = as_int(last["close"].get("save_revision"))
        d["save_revision"] = sr if sr is not None else last["num"]
        d["world_date"] = last["env"].get("world_time_after") or None
        d["position"] = last["env"].get("position") or None
    return d


def compare(game_dir: str | Path) -> dict:
    game_dir = P(game_dir)
    d = derive(game_dir)
    state = state_map(game_dir)
    drift: list[dict] = []

    def cmp(fld: str, derived, *, is_int: bool = False) -> None:
        if derived is None:
            return
        actual = state.get(fld)
        if is_int:
            a = as_int(actual)
            e = as_int(derived)
        else:
            a = None if actual is None else str(actual).strip()
            e = str(derived).strip()
        if a != e:
            drift.append({"field": fld, "state": actual if actual is not None else "(missing)", "derived": derived})

    cmp("last_turn", d.get("last_turn"), is_int=True)
    cmp("save_revision", d.get("save_revision"), is_int=True)
    cmp("world_date", d.get("world_date"))
    cmp("position", d.get("position"))
    return {"drift": drift, "derived": d}


# ============================ preflight.mjs ============================

# The famine/experience advisory layers are NOT ported (per spec). A fixed set of
# manual-review reminder strings stands in for what preflight normally emits.
_REQUIRED_REVIEW = [
    {"kind": "genre-fidelity",
     "action": "Compare requested experience to enacted scenes and upcoming encounters; "
               "verify tags against behavior, not labels."},
    {"kind": "scene",
     "action": "Check actual NPC initiative, distinct emotion, visible advancement, and the "
               "next unchosen HERO action."},
    {"kind": "payoff",
     "action": "For an earned reward, show usable benefit now and cite every restriction; a "
               "keyword hit does not prove adequacy."},
    {"kind": "liveness",
     "action": "Famine/experience liveness review is MANUAL (advisory layer not ported to the "
               "native engine): inspect recent scenes and source rows by hand."},
]


def preflight(game_dir: str | Path) -> dict:
    game_dir = P(game_dir)
    structural = validate(game_dir)
    projection = compare(game_dir)
    blocked = len(structural["errors"]) > 0 or len(projection["drift"]) > 0
    return {
        "status": "blocked" if blocked else "review-required",
        "structuralReady": not blocked,
        "structural": structural,
        "projection": projection,
        "requiredReview": [dict(r) for r in _REQUIRED_REVIEW],
    }


# ============================ CLI text formatting (cli.mjs) ============================

def format_validate(result: dict) -> str:
    errors, warnings = result["errors"], result["warnings"]
    lines = [f"WARN  {w}" for w in warnings]
    lines += [f"FAIL  {e}" for e in errors]
    if errors:
        lines.append(f"\n{len(errors)} error(s), {len(warnings)} warning(s)")
    else:
        lines.append(f"OK  ({len(warnings)} warning(s))")
    return "\n".join(lines)


def format_preflight(result: dict) -> str:
    lines = [f"PREFLIGHT {result['status']}"]
    for e in result["structural"]["errors"]:
        lines.append(f"FAIL {e}")
    for d in result["projection"]["drift"]:
        lines.append(f"DRIFT {d['field']}")
    for item in result["requiredReview"]:
        label = item.get("signal") or item.get("reason") or item["kind"]
        lines.append(f"REVIEW {label}: {item['action']}")
    return "\n".join(lines)


# ============================ self-check (based on selftest.mjs) ============================

def demo() -> None:
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)

        # --- md core ---
        tbl = "| field | value |\n|---|---|\n| save_revision | 12 |\n| last_turn | 0012 |\n"
        t = parse_tables(tbl)
        assert len(t) == 2, "parseTables rows"
        assert pick(t[0], KEY) == "save_revision"
        colon = colon_fields("world_date: Year 1, Day 2\nsave_revision: 9\n# heading: nope\n")
        assert ("save_revision", "9") in colon, "colon parse"
        assert len(colon_fields("# heading: nope")) == 0, "headings skipped"
        assert as_int("patchwork-sync-7") == 7, "asInt extracts digits"
        assert newest_tag("a [T0003] b T0009 c") == 9, "newestTag"
        # M-5 regression: a `| - |` data row is NOT a separator
        assert len(parse_tables("| id | status |\n|---|---|\n| - | active |\n| x | open |\n")) == 2, \
            "bare-dash data row not a separator"

        # --- clean save passes ---
        clean = root / "clean"
        (clean / "TURNS").mkdir(parents=True)
        for n in (1, 2, 3):
            (clean / "TURNS" / f"T000{n}.md").write_text(f"# T000{n}\n")
        (clean / "STATE.md").write_text("save_revision: 3\nlast_turn: 0003\nengine_version: 0.11\n")
        (clean / "KNOWLEDGE.md").write_text(
            "| owner | content | class | turn |\n|---|---|---|---|\n"
            "| npc:a | saw the gate | actor-known | T0002 |\n")
        (clean / "JOURNAL.md").write_text("| event | turn |\n|---|---|\n| arrived | T0003 |\n")
        (clean / "THREADS.md").write_text(
            "| id | status | hook | turn |\n|---|---|---|---|\n| x | open | hook | T0003 |\n")
        r = validate(clean)
        assert r["errors"] == [], "clean save has no errors: " + str(r["errors"])

        # --- misfiled turns: project-root TURNS/ + misspelt-slug sibling are warned about, once ---
        proj = root / "strayproj"
        for rel_path in ("games/real-slug/TURNS/T0001.md", "games/real-slug/CAMPAIGN.md",
                         "TURNS/T0007.md", "TURNS/T0009.md", "games/reel-slug/TURNS/0003.md",
                         "games/other/CAMPAIGN.md", "games/other/TURNS/T0001.md",
                         "games/.backups/real-slug/TURNS/T0001.md"):
            (proj / rel_path).parent.mkdir(parents=True, exist_ok=True)
            (proj / rel_path).write_text("# x")
        mis = [w for w in validate(proj / "games" / "real-slug")["warnings"] if w.startswith("misfiled turns")]
        assert mis == ["misfiled turns: 3 turn file(s) outside any campaign folder (e.g. TURNS/T0007.md, "
                       "TURNS/T0009.md, games/reel-slug/TURNS/0003.md) — written to the project root or a "
                       "misspelt slug; they belong in games/<slug>/TURNS/"], mis
        assert not any("misfiled turns" in w for w in r["warnings"]), "clean save: no stray warning"

        # --- seeded bugs caught ---
        bad = root / "bad"
        (bad / "TURNS").mkdir(parents=True)
        (bad / "nested" / "TURNS").mkdir(parents=True)
        for n in (1, 2, 4):  # gap at 3
            (bad / "TURNS" / f"T000{n}.md").write_text(f"# T000{n}\n")
        (bad / "nested" / "TURNS" / "T0005.md").write_text("# misfiled\n")
        (bad / "STATE.md").write_text(
            "save_revision: patchwork-sync-2\nlast_turn: 0002\nengine_version: 0.09\n"
            "world_date: D1\nworld_date: D2\n")
        (bad / "KNOWLEDGE.md").write_text(
            "| owner | content | class | turn |\n|---|---|---|---|\n"
            "| npc:a | secret | mystery | T0002 |\n")
        (bad / "JOURNAL.md").write_text("| event | turn |\n|---|---|\n| orphan row |\n")
        r = validate(bad)
        joined = " | ".join(r["errors"])
        assert re.search(r"numbering gaps", joined), "detects gap: " + joined
        assert re.search(r"misfiled turn file", joined), "detects misfiled: " + joined
        assert re.search(r"hard-single field 'world_date'", joined), "detects dup key: " + joined
        assert re.search(r"engine_version", joined), "detects version gate: " + joined
        assert re.search(r"default-deny|not one of", joined), "detects bad class: " + joined
        assert re.search(r"provenance", joined), "detects orphan row: " + joined
        assert re.search(r"save_revision is non-numeric", joined), "detects non-numeric save_revision: " + joined
        assert len(r["errors"]) >= 6, "multiple errors: " + str(len(r["errors"]))

        # --- missing save_revision ---
        msr = root / "msr"
        (msr / "TURNS").mkdir(parents=True)
        (msr / "TURNS" / "T0001.md").write_text("# T0001\n")
        (msr / "STATE.md").write_text("last_turn: 0001\nengine_version: 0.11\n")
        assert any("save_revision missing" in e for e in validate(msr)["errors"]), "missing save_revision"

        # --- last_turn lag ---
        lag = root / "lag"
        (lag / "TURNS").mkdir(parents=True)
        for n in (1, 2, 3):
            (lag / "TURNS" / f"T000{n}.md").write_text(f"# T000{n}\n")
        (lag / "STATE.md").write_text("save_revision: 1\nlast_turn: 0001\nengine_version: 0.11\n")
        assert any("lags highest turn" in e for e in validate(lag)["errors"]), "last_turn lag"

        # --- duplicate turn number ---
        dup = root / "dup"
        (dup / "TURNS" / "book-01").mkdir(parents=True)
        (dup / "TURNS" / "T0001.md").write_text("# T0001\n")
        (dup / "TURNS" / "book-01" / "T0001.md").write_text("# T0001 dup\n")
        (dup / "STATE.md").write_text("save_revision: 1\nlast_turn: 0001\nengine_version: 0.11\n")
        assert any("duplicate turn numbers" in e for e in validate(dup)["errors"]), "duplicate turn"

        # --- JOURNAL/THREADS staleness (>10 behind last_turn) ---
        stale = root / "stale"
        (stale / "TURNS").mkdir(parents=True)
        for n in range(1, 16):
            (stale / "TURNS" / f"T{n:04d}.md").write_text(f"# T{n:04d}\n")
        (stale / "STATE.md").write_text("save_revision: 15\nlast_turn: 0015\nengine_version: 0.11\n")
        (stale / "JOURNAL.md").write_text("| event | turn |\n|---|---|\n| old | T0002 |\n")
        assert any("tracking went dark" in w for w in validate(stale)["warnings"]), "staleness warning"

        # --- THREADS > 20 open ---
        many = root / "many-threads"
        (many / "TURNS").mkdir(parents=True)
        (many / "TURNS" / "T0001.md").write_text("# T0001\n")
        (many / "STATE.md").write_text("save_revision: 1\nlast_turn: 0001\nengine_version: 0.11\n")
        rows = "".join(f"| t{i} | open | hook | T0001 |\n" for i in range(21))
        (many / "THREADS.md").write_text("| id | status | hook | turn |\n|---|---|---|---|\n" + rows)
        assert any(">20 cap" in w for w in validate(many)["warnings"]), "threads over cap"

        # --- rng_cursor drift ---
        rng = root / "rng-drift"
        (rng / "TURNS").mkdir(parents=True)
        (rng / "TURNS" / "T0001.md").write_text("# T0001\n")
        (rng / "STATE.md").write_text(
            "save_revision: 1\nlast_turn: 0001\nengine_version: 0.11\nrng_cursor: 5\n")
        (rng / "DICE.md").write_text("# Dice\n- [T0001] 2d6 -> 7\n- [T0001] 1d20 -> 14\n")
        assert any("rng_cursor" in e for e in validate(rng)["errors"]), "rng_cursor drift"

        # --- inventory + skill tree: new format clean, old format clean, bad values warned ---
        inv = root / "inv"
        (inv / "TURNS").mkdir(parents=True)
        (inv / "TURNS" / "T0001.md").write_text("# T0001\n")
        st = "save_revision: 1\nlast_turn: 0001\nengine_version: 0.11\n"
        (inv / "STATE.md").write_text(st + "equipped: main-hand=calipers; off-hand=; body=\n")
        good = ("## Skills\n| skill | rating | desc |\n|---|---|---|\n| lore | 5 | reads old scripts |\n\n"
                "## Equipment / resources\n| item | kind | slot | qty | note |\n|---|---|---|---|---|\n"
                "| calipers | tool | main-hand | 1 | x |\n| watch | trinket | pack | 1 | y |\n\n"
                "## Skill tree\n| node | name | branch | kind | tier | requires | cost_dp | status | desc | since |\n"
                "|---|---|---|---|---|---|---|---|---|---|\n"
                "| ab:resonance-sense@2 | Resonance II | Clockwork | ability | 2 | ab:resonance-sense | 8 | available | z | T0001 |\n")
        (inv / "CHARACTER.md").write_text(good)
        ir = validate(inv)
        assert ir["errors"] == [] and not any("CHARACTER.md" in w or "equipped" in w for w in ir["warnings"]), ir
        (inv / "CHARACTER.md").write_text("## Equipment / resources\n| item | note |\n|---|---|\n| letter | quest |\n")
        (inv / "STATE.md").write_text(st)
        assert not any("CHARACTER.md" in w for w in validate(inv)["warnings"]), "old format accepted"
        (inv / "CHARACTER.md").write_text(good.replace("| tool | main-hand", "| gadget | left-hand")
                                          .replace("| available |", "| bought |")
                                          .replace("reads old scripts", "x" * 121))
        (inv / "STATE.md").write_text(st + "equipped: main-hand=sword\nequipped: body=\n")
        ir = validate(inv)
        ws = " | ".join(ir["warnings"])
        assert "unknown kind/slot (e.g. calipers)" in ws and "bad id/status" in ws and "over 120" in ws, ws
        assert "not in CHARACTER.md Equipment (e.g. sword)" in ws, ws
        assert any("'equipped' appears 2x" in e for e in ir["errors"]), ir["errors"]

        # --- content rating: the three values pass, anything else warns ---
        for v, want in (("standard", False), ("`all-ages`", False), ("mature-18 (standard | mature-18)", False),
                       ("mature", True), ("teen", True)):
            (inv / "CAMPAIGN.md").write_text(f"| field | value |\n|---|---|\n| content_rating | {v} |\n")
            got = any("content_rating" in w for w in validate(inv)["warnings"])
            assert got == want, (v, got)
        (inv / "CAMPAIGN.md").unlink()
        assert [rating_art(x) for x in ("all-ages", "", "Standard", "mature-18", "nonsense")] == \
            ["modest", "teen", "teen", "mature", "teen"]
        # educational-genre.md: the educational lens never runs mature-18 (kids mode -> all-ages)
        edu = lambda r, m="": clamp_rating({"genre_lens": "`educational`", "content_rating": r, "educational_mode": m})  # noqa: E731
        assert [edu("mature-18"), edu("mature-18", "kids"), edu("all-ages"), edu("standard", "kids"), edu("")] == \
            ["standard", "all-ages", "all-ages", "standard", "standard"]
        assert clamp_rating({"genre_lens": "horror", "content_rating": "mature-18"}) == "mature-18"
        (inv / "CAMPAIGN.md").write_text("| field | value |\n|---|---|\n| genre_lens | educational |\n"
                                         "| content_rating | mature-18 |\n")
        assert campaign_rating(inv) == "standard" and any("ceiling" in w for w in validate(inv)["warnings"])
        (inv / "CAMPAIGN.md").unlink()

        # --- B6a / B6b branch checks ---
        abbad = root / "ab-bad"
        (abbad / "TURNS").mkdir(parents=True)
        (abbad / "TURNS" / "T0001.md").write_text("# T0001\n")
        (abbad / "STATE.md").write_text("save_revision: 1\nlast_turn: 0001\nactive_branch: ghost-fork\n")
        assert any("points to no committed branch" in e for e in validate(abbad)["errors"]), "B6a dangling"
        (abbad / "TURNS" / "T0002.md").write_text("# T0002 @ghost-fork\n")
        (abbad / "STATE.md").write_text("save_revision: 2\nlast_turn: 0002\nactive_branch: ghost-fork\n")
        assert not any("points to no committed branch" in e for e in validate(abbad)["errors"]), "B6a ok"

        cc = root / "cross-branch"
        (cc / "TURNS").mkdir(parents=True)
        (cc / "TURNS" / "T0001.md").write_text(
            "# T0001 @fork-1\n\n## Committed deltas\n| op | target | value |\n|---|---|---|\n"
            "| set | world | a fact [T0001 @fork-2] |\n")
        (cc / "STATE.md").write_text("save_revision: 1\nlast_turn: 0001\n")
        assert any("cross-branch contamination" in e for e in validate(cc)["errors"]), "B6b contamination"

        # --- B7: empty save passes clean ---
        empty = root / "empty"
        (empty / "TURNS").mkdir(parents=True)
        (empty / "STATE.md").write_text("save_revision: 0\nlast_turn: 0\n")
        er = validate(empty)
        assert er["errors"] == [] and er["warnings"] == [], "empty save clean"

        # --- parse_envelope ---
        env = ("# T0002\n\n## Envelope\nmode: DIALOGUE\nworld_time_after: Year 812, Day 7\n"
               "position: Keep, entrance hall\n\n## Committed deltas\n| op | target | value |\n"
               "|---|---|---|\n| add | world | a fact [T0002] |\n\n## Close\nsave_revision: 2\n")
        pe = parse_envelope(env, 2)
        assert pe["env"]["world_time_after"] == "Year 812, Day 7", "envelope world_time_after"
        assert pe["close"]["save_revision"] == "2", "close save_revision"
        assert len(pe["deltas"]) == 1, "one delta parsed"
        assert pe["deltas"][0]["turn"] == "T0002", "delta carries turn id"

        # --- compare: STATE-vs-log drift ---
        proot = root / "proj"
        (proot / "TURNS").mkdir(parents=True)
        (proot / "TURNS" / "T0001.md").write_text(
            "# T0001\n\n## Envelope\nworld_time_after: Year 812, Day 1\nposition: nursery\n\n"
            "## Close\nsave_revision: 1\n")
        (proot / "TURNS" / "T0002.md").write_text(env)
        (proot / "STATE.md").write_text(
            "last_turn: 0002\nsave_revision: sync-9\nworld_date: Year 812, Day 1\nposition: nursery\n")
        c = compare(proot)
        fields = [x["field"] for x in c["drift"]]
        assert "world_date" in fields, "detects stale world_date: " + str(c["drift"])
        assert "position" in fields, "detects stale position"
        assert "save_revision" in fields, "detects save_revision drift"
        assert c["derived"]["world_date"] == "Year 812, Day 7", "derives latest world_date"
        # matching STATE -> no drift
        (proot / "STATE.md").write_text(
            "last_turn: 0002\nsave_revision: 2\nworld_date: Year 812, Day 7\n"
            "position: Keep, entrance hall\n")
        assert compare(proot)["drift"] == [], "clean STATE has no drift"

        # --- preflight ---
        before = (clean / "STATE.md").read_text()
        pf = preflight(clean)
        assert pf["status"] == "review-required", "clean structure still requires review"
        assert pf["structuralReady"], "clean is structurally ready"
        assert any(x["kind"] == "payoff" for x in pf["requiredReview"]), "payoff reminder present"
        assert (clean / "STATE.md").read_text() == before, "preflight does not mutate state"
        assert preflight(bad)["status"] == "blocked", "errors block"
        assert preflight(proot)["status"] == "review-required", "clean STATE+log is ready"
        # drift alone blocks
        (proot / "STATE.md").write_text(
            "last_turn: 0002\nsave_revision: sync-9\nworld_date: Year 812, Day 1\nposition: nursery\n")
        assert preflight(proot)["status"] == "blocked", "projection drift blocks"
        assert preflight(clean) == pf, "preflight deterministic"

    print("engine_native self-check OK — md + validate + compare + preflight")


if __name__ == "__main__":
    demo()
