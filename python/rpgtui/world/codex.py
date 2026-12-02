"""Codex: bestiary + lore (docs/features/calendar-codex.md, Phase 3 wave 2). The AI writes codex entries (a beast or
a piece of lore) as sections, each with key phrases; code stores them and unlocks a section ONLY when a hero-visible
KNOWLEDGE.md row contains one of its keys (whole words): the codex never shows what the hero does not know. Suspected
/ rumoured rows unlock a section as a rumour. Entries grow: the same id again appends new sections.

Truth = the `codex` table in game.db (ensure_schema); CODEX.md is its .md copy (locked sections stay gm-secret).
Tuning + text: data/codex.json (+ the status words of data/knows.json). Twin: rust/src/world/codex.rs (parity:
data/codex_vectors.json). Self-check: `python -m rpgtui.world.codex` (--regen rewrites the expected values).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from ..core import clock, records
from ..memory import ftsindex
from . import world
from ..core.store import is_save

DATA = Path(__file__).parent.parent / "data"
D = json.loads((DATA / "codex.json").read_text(encoding="utf-8"))
K = json.loads((DATA / "knows.json").read_text(encoding="utf-8"))   # raw: only the status word lists are read
DOC = "CODEX.md"
COLS = ("id", "kind", "title", "sections", "since")
SQL = "CREATE TABLE IF NOT EXISTS codex (id TEXT PRIMARY KEY, ord INTEGER, kind TEXT, title TEXT, sections TEXT, since INTEGER)"


def _txt(v) -> str:
    s = " ".join(str(v).split()).replace("|", "/") if isinstance(v, (str, int)) and not isinstance(v, bool) else ""
    return s[:D["text_max"]].strip()


def toks(s: str) -> list[str]:
    """ASCII word tokens, lowercased (= knows.toks)."""
    return [t.lower() for t in re.findall(r"[A-Za-z0-9]+", s)]


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def _fill(s: str, v: dict) -> str:
    for k, x in v.items():
        s = s.replace("{" + k + "}", str(x))
    return s


def _js(v) -> str:
    return json.dumps(v, separators=(",", ":"), ensure_ascii=False)


def has_phrase(words: list[str], key: list[str]) -> bool:
    """The key's tokens appear as a contiguous run in words."""
    n = len(key)
    return n > 0 and any(words[i:i + n] == key for i in range(len(words) - n + 1))


# ---------------------------------------------------------------- era + secrets (what a section may say)

def _era(root) -> str:
    return (root.save.meta("world_era") if is_save(root) else None) or world.D["default"]


def _world_md(root) -> str:
    p = root / "WORLD.md"
    return p.read_text(encoding="utf-8", errors="replace") if p.is_file() else ""


def era_ok(text: str, era: str, world_md: str) -> bool:
    """The era check (the items' rule): no era-wrong word for a pre-industrial world, and no number that contradicts a
    WORLD.md fact (records.world_conflict_text). Twin: codex::era_ok."""
    a = D["anachronisms"]
    if era.split("+")[0] in a["eras"] and any(has_phrase(toks(text), k.split()) for k in a["words"]):
        return False
    return not records.world_conflict_text(world_md, text)


def _big(text: str) -> set[str]:
    return {t for t in toks(text) if len(t) >= 4}


def _covers(big: set[str], fact: str) -> bool:
    """60% or more of the fact's long words (4+ letters) are in big."""
    s = _big(fact)
    return bool(s) and 5 * len(big & s) >= 3 * len(s)


def _hidden(root, rows: list[dict]) -> list[str]:
    """Hidden fact texts (gm-secret, actor-known, unclassed; memory index) that the hero does not also know (rows):
    a section never carries one of these."""
    if not is_save(root):
        return []
    ftsindex.ensure_index(root)
    facts = ftsindex.denied_facts(root)
    gm = root / "GM_SECRET.md"   # the GM's own secrets (rows are not in the knowledge index)
    if gm.is_file():
        facts += [" ".join(c.strip() for c in ln.strip().strip("|").split("|"))
                  for ln in gm.read_text(encoding="utf-8", errors="replace").split("\n")
                  if ln.strip().startswith("|") and not _is_sep(ln)]
    known = [_big(r["content"]) for r in rows]
    return [f for f in facts if not any(_covers(b, f) for b in known)]


def leaks(text: str, hidden: list[str]) -> bool:
    """The section text carries a hidden fact (a secret told in the codex)."""
    b = _big(text)
    return any(_covers(b, f) for f in hidden)


# ---------------------------------------------------------------- what the hero knows (KNOWLEDGE.md)

def _is_sep(s: str) -> bool:
    s = s.strip()
    return s.startswith("|") and "-" in s and all(c in "|-: " for c in s)


def hero_rows(text: str) -> list[dict]:
    """Hero-visible KNOWLEDGE rows: {status 'known' | 'rumour', content, words, turn}. Visible = class player-visible,
    or owner @protagonist + character-known (knows.report's rule); dropped / false rows never count."""
    head = next((t["head"] for t in records.tables(text) if "owner" in t["head"] and "content" in t["head"]), None)
    if head is None:
        return []
    out = []
    for ln in text.split("\n"):
        if not ln.strip().startswith("|") or _is_sep(ln):
            continue
        cs = records._cells(ln)
        if len(cs) != len(head) or [c.lower() for c in cs] == head:
            continue
        r = dict(zip(head, cs))
        owner, cls = r["owner"].strip().lower(), r.get("class", "").strip().lower()
        st = r.get("status", "").strip().lower() or "known"
        if not r["content"] or st in K["drop"] or st in K["belief_only"]:
            continue
        if cls != "player-visible" and not (owner == D["hero"] and cls == "character-known"):
            continue
        m = re.search(r"T([0-9]+)", r.get("turn", ""))
        out.append({"status": "rumour" if st in K["suspect"] else "known", "content": r["content"],
                    "words": toks(r["content"]), "turn": int(m.group(1)[:9]) if m else 0})
    return out


def _known(root) -> list[dict]:
    p = root / "KNOWLEDGE.md"
    return hero_rows(p.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")) if p.is_file() else []


def unlock(keys: list[str], rows: list[dict]) -> tuple[str, int] | None:
    """(status, turn learned) of a section from the hero rows matching any key; known beats rumour; earliest turn."""
    hits = [r for r in rows if any(has_phrase(r["words"], k.split()) for k in keys)]
    best = [r for r in hits if r["status"] == "known"] or hits
    return (best[0]["status"], min(r["turn"] for r in best)) if best else None


# ---------------------------------------------------------------- the table + its .md copy

def _parse_doc(text: str) -> list[tuple]:
    out = []
    for line in text.split("\n"):
        c = [x.strip() for x in line.strip().strip("|").split("|")]
        if len(c) == len(COLS) and c[3].startswith("[") and c[4].isdigit():
            out.append((c[0], c[1], c[2], c[3], int(c[4])))
    return out


def ensure_schema(con) -> None:
    """Create the codex table; a save without it (new, or just imported from .md) fills it from CODEX.md."""
    if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='codex'").fetchone():
        return
    con.execute(SQL)
    r = con.execute("SELECT body FROM doc WHERE path=?", (DOC,)).fetchone()
    for i, row in enumerate(_parse_doc(bytes(r[0]).decode("utf-8", errors="replace") if r else "")):
        con.execute(f"INSERT OR REPLACE INTO codex(ord, {', '.join(COLS)}) VALUES (?,?,?,?,?,?)", (i, *row))


def all_entries(root) -> list[dict]:
    """Every stored entry WITH its locked sections (gm-secret: for code and the codex writer only, never the player)."""
    if not is_save(root):
        return []
    with root.save.tx():
        ensure_schema(root.save.con)
        rows = root.save.con.execute(f"SELECT {', '.join(COLS)} FROM codex ORDER BY ord").fetchall()
    return [{**dict(zip(COLS, r)), "sections": json.loads(r[3] or "[]")} for r in rows]


def _save_doc(root) -> None:
    rows = root.save.con.execute(f"SELECT {', '.join(COLS)} FROM codex ORDER BY ord").fetchall()
    root.save.put(DOC, D["doc_head"] + "".join("| " + " | ".join(str(x) for x in r) + " |\n" for r in rows))


# ---------------------------------------------------------------- the AI's entries

def validate(p) -> dict:
    """An AI codex entry -> {entry (or None), errors, notes}. Entry: {id?, kind beast|lore, title, sections:
    [{text, keys: [phrase, ...]}]}. Too many sections / keys are cut with a note; anything else wrong rejects it."""
    if not isinstance(p, dict):
        return {"entry": None, "errors": ["entry: needs a JSON object"], "notes": []}
    errs, notes = [], []
    kind = p.get("kind") or "lore"
    if kind not in D["kinds"]:
        errs.append(f"kind: '{kind}' is not one of {', '.join(D['kinds'])}")
    title = _txt(p.get("title"))
    if not title:
        errs.append("title: required")
    secs = p.get("sections")
    if not isinstance(secs, list) or not secs:
        errs.append("sections: a list of {text, keys}")
        secs = []
    if len(secs) > D["max_sections"]:
        notes.append(f"sections cut to {D['max_sections']}")
        secs = secs[:D["max_sections"]]
    out = []
    for i, s in enumerate(secs, 1):
        s = s if isinstance(s, dict) else {}
        text, keys = _txt(s.get("text")), s.get("keys")
        keys = [" ".join(toks(k)) for k in keys if isinstance(k, str)] if isinstance(keys, list) else []
        keys = [k for j, k in enumerate(keys) if len(k) >= 3 and k not in keys[:j]]   # "a" would match everything
        if not text or not keys:
            errs.append(f"sections[{i}]: needs text and at least one key phrase (words the hero would learn)")
            continue
        if len(keys) > D["max_keys"]:
            notes.append(f"sections[{i}]: keys cut to {D['max_keys']}")
            keys = keys[:D["max_keys"]]
        out.append([text, keys])
    if errs:
        return {"entry": None, "errors": errs, "notes": notes}
    raw = _txt(p.get("id")).rsplit(":", 1)[-1]
    return {"entry": {"id": "codex:" + (_slug(raw) or _slug(title) or "entry"), "kind": kind, "title": title,
                      "sections": out}, "errors": [], "notes": notes}


def add(root, p) -> dict:
    """Validate + store. A known id GROWS: its kind / title stay, new sections are appended (a section with the same
    text gets the new keys merged), up to max_sections. -> the validate dict (+ notes); errors = nothing stored."""
    v = validate(p)
    if v["errors"]:
        return v
    if not is_save(root):
        return {**v, "entry": None, "errors": ["the codex needs the app's game.db"]}
    e = v["entry"]
    era, wm = _era(root), _world_md(root)
    kept = [s for s in e["sections"] if era_ok(s[0], era, wm)]
    if len(kept) < len(e["sections"]):
        v["notes"].append(f"{len(e['sections']) - len(kept)} section(s) cut: not this world's era")
    e["sections"] = kept
    if not e["sections"]:
        return {**v, "entry": None, "errors": ["sections: none fits this world's era"]}
    with root.save.tx():
        con = root.save.con
        ensure_schema(con)
        old = con.execute("SELECT ord, kind, title, sections FROM codex WHERE id=?", (e["id"],)).fetchone()
        if old:
            secs, n0 = json.loads(old[3] or "[]"), 0
            for text, keys in e["sections"]:
                hit = next((s for s in secs if s[0] == text), None)
                if hit:
                    hit[1] += [k for k in keys if k not in hit[1]][:max(0, D["max_keys"] - len(hit[1]))]
                elif len(secs) < D["max_sections"]:
                    secs.append([text, keys])
                    n0 += 1
                else:
                    v["notes"].append(f"{e['id']} is full ({D['max_sections']} sections): '{text[:40]}' dropped")
            v["notes"].append(f"{e['id']} grew by {n0} section(s)")
            e.update(kind=old[1], title=old[2], sections=secs)
            o = old[0]
        else:
            o = con.execute("SELECT COALESCE(MAX(ord), -1) + 1 FROM codex").fetchone()[0]
        con.execute(f"INSERT OR REPLACE INTO codex(ord, {', '.join(COLS)}) VALUES (?,?,?,?,?,?)",
                    (o, e["id"], e["kind"], e["title"], _js(e["sections"]), clock.now(root)))
        _save_doc(root)
    return v


# ---------------------------------------------------------------- what the hero may see

def entries(root) -> list[dict]:
    """The hero's codex: only entries with at least one unlocked section, only those sections:
    {id, kind, title, sections [{text, status known|rumour, turn}], locked (how many sections are still hidden)}."""
    rows, out = _known(root), []
    era, wm = _era(root), _world_md(root)
    hidden = _hidden(root, rows)
    for e in all_entries(root):
        secs = [{"text": t, "status": u[0], "turn": u[1]} for t, keys in e["sections"]
                if (u := unlock(keys, rows)) and era_ok(t, era, wm) and not leaks(t, hidden)]
        if secs:
            out.append({"id": e["id"], "kind": e["kind"], "title": e["title"], "sections": secs,
                        "locked": len(e["sections"]) - len(secs)})
    return out


def entry(root, eid: str) -> dict | None:
    """One entry as the hero knows it; None when it is unknown or fully locked (the hero never learned it)."""
    return next((e for e in entries(root) if e["id"] == eid), None)


def unmatched(root, since_turn: int = 0) -> list[dict]:
    """Hero knowledge (turn > since_turn) that no codex section key covers yet, newest first: what the codex writer
    may turn into entries. -> [{turn, status, content}]."""
    keys = [k.split() for e in all_entries(root) for _t, ks in e["sections"] for k in ks]
    seen, out = set(), []
    for r in sorted(_known(root), key=lambda r: -r["turn"]):
        key = " ".join(r["words"])
        if r["turn"] <= since_turn or key in seen or any(has_phrase(r["words"], k) for k in keys):
            continue
        seen.add(key)
        out.append({"turn": r["turn"], "status": r["status"], "content": r["content"]})
    return out[:D["max_unmatched"]]


def facts_lines(root) -> str:
    """clock.register(codex.facts_lines): the titles the hero knows (one line), so no agent contradicts or spills."""
    es = entries(root)[:D["max_facts"]]
    if not es:
        return ""
    return D["fact_head"] + "; ".join(_fill(D["fact_entry"], {
        "title": e["title"], "kind": e["kind"], "known": sum(s["status"] == "known" for s in e["sections"]),
        "rumours": (lambda n: _fill(D["fact_rumours"], {"n": n}) if n else "")(
            sum(s["status"] == "rumour" for s in e["sections"]))}) for e in es)


def write_prompt(root, since_turn: int = 0) -> str:
    """The codex writer's instructions (prompts/codex/write.md) with the era, the hero knowledge no entry covers yet
    and the existing entries (ids + keys, to grow them). Needs make_promptpack.py to have sealed it (integration)."""
    from ..ai import prompts
    era = (root.save.meta("world_era") if is_save(root) else None) or world.D["default"]
    facts = "\n".join(f"- T{r['turn']:04d} ({r['status']}): {r['content']}" for r in unmatched(root, since_turn))
    have = "\n".join(f"- {e['id']} ({e['kind']}) {e['title']}: keys " + "; ".join(", ".join(k) for _t, k in e["sections"])
                     for e in all_entries(root))
    return _fill(prompts.get("codex/write"), {"era": era, "facts": facts or "(none)", "entries": have or "(none)",
                                              "max_sections": D["max_sections"], "max_keys": D["max_keys"]})


# ---------------------------------------------------------------- self-check (parity vectors)

VEC = DATA / "codex_vectors.json"


def _scenario(v: dict) -> dict:
    from ..core import store
    sc, got = v["scenario"], {}
    with store.tempdir() as d:
        save = store.Save.open(Path(d) / "vale")
        root = save.root
        for name, text in sc["files"].items():
            (root / name).write_text(text, encoding="utf-8")
        got["adds"] = [add(root, p) for p in sc["proposals"]]
        got["steps"] = []
        for know in sc["knowledge"]:
            (root / "KNOWLEDGE.md").write_text(know, encoding="utf-8")
            got["steps"].append({"entries": entries(root), "unmatched": unmatched(root), "facts": facts_lines(root),
                                 "locked_beast": entry(root, "codex:ash-wolf")})
        got["grow"] = [add(root, p) for p in sc["grow"]]
        got["after"] = entries(root)
        got["since"] = unmatched(root, sc["since_turn"])
        got["doc"] = save.get(DOC).decode("utf-8")
        log = all_entries(root)
        with save.tx():
            save.con.execute("DROP TABLE codex")
        got["reimport"] = all_entries(root) == log
    return json.loads(json.dumps(got))


def check(regen: bool = False) -> None:
    v = json.loads(VEC.read_text(encoding="utf-8"))
    for words, key, want in v["phrase"]:
        assert has_phrase(toks(words), toks(key)) == want, (words, key)
    got = _scenario(v)
    if regen:
        v["want"] = got
        VEC.write_text(json.dumps(v, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print("codex vectors regenerated")
        return
    for k, w in v["want"].items():
        assert got[k] == w, (k, got[k], w)
    # invariants: nothing shows before the hero learns it; gm-secret / NPC-only rows never unlock; entries grow
    first = got["steps"][0]
    assert first["entries"] == [] and first["facts"] == "" and first["locked_beast"] is None
    shown = [s["text"] for st in got["steps"] for e in st["entries"] for s in e["sections"]]
    assert not any("SECRET" in t for t in shown), shown
    assert len(got["after"]) >= len(got["steps"][-1]["entries"]) and got["reimport"]
    print("codex check ok")


if __name__ == "__main__":
    check("--regen" in sys.argv)
