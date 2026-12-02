"""Phase 1d: `/knows <npc>` and NPC diaries for the story book (docs/features/knows-and-diaries.md). Twin: rust/src/memory/knows.rs.

Pure code, no model call except through the `ask` callback the app hands to `diaries`:
  command      `/knows <npc>` text: what that NPC knows / suspects (its own KNOWLEDGE rows, never gm-secret) and what
               the hero / everyone can see that this NPC has no record of ("never saw")
  consolidate  one NPC's full record from the tables (KNOWLEDGE own rows, JOURNAL deeds naming them, RELATIONSHIPS rows
               FROM them, their agenda), dated by turn; gm-secret and other actors' private rows are filtered HERE,
               before any model sees anything
  diaries      the major NPCs' diaries: one `ask(diary_messages(...))` call each (in parallel), `parse_diary`, and a
               plain dated diary (`fallback`) when there is no model or the reply is unusable
  book_html    the (nav <li>, <section>) pair the story export adds
Shared data: data/knows.json. Parity vectors: data/knows_vectors.json (`python -m rpgtui.memory.knows` checks them,
`--write` regenerates them after a deliberate change).
"""
from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..ai import prompts
from ..social import crew
from ..core import records
from ..core.store import is_save

DATA = Path(__file__).parent.parent / "data"
K = prompts.resolve_tree(json.loads((DATA / "knows.json").read_text(encoding="utf-8")))
HERO = crew.HERO
CLASSES = ("player-visible", "character-known", "actor-known", "gm-secret")


def toks(s: str) -> list[str]:
    """ASCII word tokens, lowercased (the Rust twin splits on the same class)."""
    return [t.lower() for t in re.findall(r"[A-Za-z0-9]+", s)]


def turn_no(s: str) -> int:
    m = re.search(r"T([0-9]+)", s)
    return int(m.group(1)[:9]) if m else 0


def _cut(s: str, stops: str) -> str:
    for i, ch in enumerate(s):
        if ch in stops:
            return s[:i].strip()
    return s.strip()


def _is_turn(c: str) -> bool:
    return len(c) > 1 and c[0] == "T" and all("0" <= ch <= "9" for ch in c[1:])


def _is_sep(s: str) -> bool:
    s = s.strip()
    return s.startswith("|") and "-" in s and all(c in "|-: " for c in s)


def _rows(text: str, need: tuple[str, ...]) -> list[dict]:
    """Every pipe row of the file with the cell count of the first table whose header has `need` (stray rows appended
    after other sections still count; header + separator lines do not)."""
    head = next((t["head"] for t in records.tables(text) if all(c in t["head"] for c in need)), None)
    if head is None:
        return []
    out = []
    for ln in text.split("\n"):
        if not ln.strip().startswith("|") or _is_sep(ln):
            continue
        cs = records._cells(ln)
        if len(cs) == len(head) and [c.lower() for c in cs] != head:
            out.append(dict(zip(head, cs)))
    return out


def _id(x: str) -> str:
    """'npc:nella-saye@loc:x' (owner with a position) -> 'npc:nella-saye'."""
    x = records.ascii_text(x).strip().lower()
    return x.split("@", 1)[0] if x.startswith("npc:") else x


def sentences(text: str) -> list[str]:
    """Split after . ! ? ; followed by a space; an initial ('S. Groer') does not end a sentence."""
    out, start = [], 0
    for i, ch in enumerate(text):
        if ch == "." and i >= 1 and text[i - 1].isascii() and text[i - 1].isalpha() \
                and (i < 2 or not (text[i - 2].isascii() and text[i - 2].isalnum())):
            continue
        if ch in ".!?;" and i + 1 < len(text) and text[i + 1] == " ":
            piece = text[start:i + 1].strip()
            out.append(piece[:-1] + "." if piece.endswith(";") else piece)
            start = i + 1
    out.append(text[start:].strip())
    return [x for x in out if x]


def _visible(cls: str) -> bool:
    """Default-deny (ftsindex._class_ok): unknown / blank -> gm-secret -> never shown."""
    return cls in CLASSES and cls != "gm-secret"


# ---------------------------------------------------------------- the save, parsed once

class _Save:
    def __init__(self, root):
        self.root = root
        self.cards = crew.cards(root)
        self.know = []
        for r in _rows(crew._read(root, "KNOWLEDGE.md"), ("owner", "content")):
            if r["content"]:
                self.know.append({"owner": _id(r["owner"]), "status": r.get("status", "").lower() or "known",
                                  "content": r["content"], "cls": records.ascii_text(r.get("class", "")).lower(),
                                  "turn": turn_no(r.get("turn", ""))})
        # deeds split into sentences: a diary only gets the sentences that name the NPC
        self.journal = [(t, [(x, toks(x)) for x in sentences(d)]) for t, d in _journal(crew._read(root, "JOURNAL.md"))]
        rel = _rows(crew._read(root, "RELATIONSHIPS.md"), ("source", "target"))
        self.rels = [(_id(r["source"]), _id(r["target"]), r, turn_no(r.get("turn", ""))) for r in rel]
        ids = set(self.cards)
        ids |= {k["owner"] for k in self.know if k["owner"].startswith("npc:")}
        for a, b, _, _ in self.rels:
            ids |= {x for x in (a, b) if x.startswith("npc:")}
        self.ids = sorted(ids)
        self.names = {n: crew._name(self.cards.get(n, ""), n) for n in self.ids}
        self.phrases = {}
        for n in self.ids:
            ps = []
            for p in (toks(self.names[n]), toks(_identity(self.cards.get(n, ""))), toks(n.split(":", 1)[1])):
                if p and p not in ps:
                    ps.append(p)
            self.phrases[n] = ps
        count: dict[str, int] = {}
        for n in self.ids:
            for t in {t for p in self.phrases[n] for t in p if len(t) >= 3 and t not in K["name_stop"]}:
                count[t] = count.get(t, 0) + 1
        self.singles = {n: {t for p in self.phrases[n] for t in p if count.get(t) == 1} for n in self.ids}
        self.hero = _hero(crew._read(root, "CHARACTER.md"))

    def who(self, x: str) -> str:
        x = x.lower()
        return self.hero if x == HERO else self.names.get(x, x)

    def mentions(self, nid: str, tt: list[str]) -> bool:
        one = self.singles.get(nid, set())
        if any(t in one for t in tt):
            return True
        return any(len(p) >= 2 and any(tt[i:i + len(p)] == p for i in range(len(tt) - len(p) + 1))
                   for p in self.phrases.get(nid, []))


def _identity(card: str) -> str:
    """'identity: Belinda Oh, 63, …' or '| identity | Nella Saye; age 16 |' -> the name part."""
    for ln in card.split("\n"):
        s = ln.strip()
        if s.startswith("|"):
            s = s[1:].lstrip()
        if s[:8].lower() == "identity":
            r = s[8:].lstrip()
            if r[:1] in (":", "|"):
                v = _cut(r[1:], ";,|(")
                if v:
                    return v
    return ""


def _hero(text: str) -> str:
    for ln in text.split("\n"):
        if ln.strip().startswith("|"):
            cs = records._cells(ln)
            if len(cs) > 1 and cs[0].lower() == "name":
                v = _cut(cs[1], "(/;,")
                if v:
                    return v
    return "the hero"


def _journal(text: str) -> list[tuple[int, str]]:
    """(turn, deed) from table rows (`| T0003 | date | … | class | deed |`) and bullets (`- [T0001] date — deed`).
    gm-secret and actor-known rows are dropped; a row naming no class is a plain deed."""
    out = []
    for ln in text.split("\n"):
        s = ln.strip()
        if s.startswith("|"):
            if _is_sep(s):
                continue
            cs = records._cells(s)
            if not cs or not _is_turn(cs[0]):
                continue
            cls = next((c.lower() for c in cs if c.lower() in CLASSES), "")
            if cls in ("gm-secret", "actor-known"):
                continue
            deed = next((c for c in reversed(cs) if c), "")
            if deed and len(cs) > 1:
                out.append((turn_no(cs[0]), deed))
        elif s.startswith(("- ", "* ")):
            r = s[2:].lstrip()
            close = r.find("]")
            if r.startswith("[") and close > 0 and _is_turn(r[1:close]):
                body = r[close + 1:].strip()
                if " — " in body:
                    body = body.split(" — ", 1)[1].strip()
                if body:
                    out.append((turn_no(r[1:close]), body))
    return out


# ---------------------------------------------------------------- /knows

def resolve(sv: _Save, query: str) -> list[str]:
    q = query.strip().lower()
    for nid in (q, "npc:" + q):
        if nid in sv.names:
            return [nid]
    qt = toks(query)
    if not qt:
        return []
    exact = [n for n in sv.ids if qt in sv.phrases[n]]
    return exact or [n for n in sv.ids if all(t in {x for p in sv.phrases[n] for x in p} for t in qt)]


def _keyset(text: str) -> set[str]:
    return {t for t in toks(text) if len(t) >= 4}


def _covered(c: set[str], own: list[set[str]]) -> bool:
    """The NPC already has a row about this (>= 60% of the smaller token set shared)."""
    return any(o and 5 * len(c & o) >= 3 * min(len(c), len(o)) for o in own)


def report(sv: _Save, nid: str) -> dict:
    own = [(i, k) for i, k in enumerate(sv.know) if k["owner"] == nid and _visible(k["cls"])
           and k["status"] not in K["drop"]]
    own.sort(key=lambda x: (-x[1]["turn"], -x[0]))
    knows = [(k["turn"], k["content"]) for _, k in own if k["status"] not in K["suspect"]]
    sus = [(k["turn"], k["content"]) for _, k in own if k["status"] in K["suspect"]]
    mine = [_keyset(k["content"]) for _, k in own]
    not_fact = K["suspect"] + K["drop"] + K["belief_only"]
    pool, seen = [], set()
    for i, k in enumerate(sv.know):
        if k["owner"] == nid or k["status"] in not_fact:
            continue
        if not (k["cls"] == "player-visible" or (k["owner"] == HERO and k["cls"] == "character-known")):
            continue
        key = " ".join(toks(k["content"]))
        c = _keyset(k["content"])
        if not c or key in seen or _covered(c, mine):
            continue
        seen.add(key)
        pool.append((0 if sv.mentions(nid, toks(k["content"])) else 1, -k["turn"], i, k["turn"], k["content"]))
    pool.sort()
    return {"knows": knows, "suspects": sus, "never": [(t, c) for *_, t, c in pool[:K["never_max"]]]}


def _list(items: list[tuple[int, str]], cap: int) -> list[str]:
    out = [f"- T{t:04d} · {c}" for t, c in items[:cap]] or ["- (nothing recorded)"]
    if len(items) > cap:
        out.append(f"- (+{len(items) - cap} more)")
    return out


def report_text(sv: _Save, nid: str) -> str:
    r, name, cap = report(sv, nid), sv.names[nid], K["list_max"]
    return "\n".join([f"What {name} knows ({nid})", f"Knows ({len(r['knows'])}):", *_list(r["knows"], cap),
                      f"Suspects ({len(r['suspects'])}):", *_list(r["suspects"], cap),
                      f"Never saw — things you know that {name} has no record of:", *_list(r["never"], cap)])


def command(root, arg: str) -> str:
    """The whole `/knows <npc>` reply (code only)."""
    if not arg.strip():
        return "Usage: /knows <npc name>"
    sv = _Save(root)
    hits = resolve(sv, arg)
    if not hits:
        return f'No one called "{arg.strip()}" in this save.'
    if len(hits) > 1:
        return "Which one? " + ", ".join(f"{sv.names[n]} ({n})" for n in hits[:8])
    return report_text(sv, hits[0])


# ---------------------------------------------------------------- diaries

def _consolidate(sv: _Save, nid: str) -> dict:
    ent = []
    for k in sv.know:
        if k["owner"] == nid and _visible(k["cls"]) and k["status"] not in K["drop"]:
            ent.append((k["turn"], "suspected" if k["status"] in K["suspect"] else "learned", k["content"]))
    for t, ss in sv.journal:
        d = " ".join(x for x, tt in ss if sv.mentions(nid, tt))
        if d:
            ent.append((t, "did", d))
    last: dict[str, dict] = {}
    for src, tgt, r, t in sv.rels:
        if src != nid:
            continue
        cur = dict(last.get(tgt, {}))
        ch = []
        for a, v in r.items():
            if a in ("source", "target", "turn") or not v.strip() or cur.get(a) == v.strip():
                continue
            ch.append(f"{a} {cur[a]} → {v.strip()}" if a in cur else f"{a} {v.strip()}")
            cur[a] = v.strip()
        last[tgt] = cur
        if ch:
            ent.append((t, "felt", f"toward {sv.who(tgt)}: " + ", ".join(ch)))
    if is_save(sv.root):
        with sv.root.save.lock:
            a = sv.root.save.con.execute("SELECT goal, plan, mood, updated_turn FROM agenda WHERE npc=?", (nid,)).fetchone()
        if a:
            ent.append((int(a[3] or 0), "aims", f"{a[0] or ''}; plan: {a[1] or ''}; mood: {a[2] or ''}"))
    order = K["kind_order"]
    ent = [e for _, e in sorted(enumerate(ent), key=lambda x: (x[1][0], order.index(x[1][1]), x[0]))]
    ent = ent[-K["diary_entries_max"]:]
    return {"id": nid, "name": sv.names.get(nid, nid), "hero": sv.hero,
            "entries": [{"turn": t, "kind": k, "text": x} for t, k, x in ent]}



def majors(root) -> list[dict]:
    """Consolidated records of the NPCs with the most recorded life (>= diary_min entries), max diary_npcs."""
    sv = _Save(root)
    cs = [c for c in (_consolidate(sv, n) for n in sv.ids) if len(c["entries"]) >= K["diary_min"]]
    cs.sort(key=lambda c: (-len(c["entries"]), c["id"]))
    return cs[:K["diary_npcs"]]


def record_text(cons: dict) -> str:
    return "\n".join(f"T{e['turn']:04d} {e['kind']}: {e['text']}" for e in cons["entries"])


def diary_messages(cons: dict, rules_text: str = "") -> list[dict]:
    sys = K["diary_system"].replace("{name}", cons["name"]).replace("{rules}", rules_text.strip()).strip()
    user = K["diary_user"].replace("{name}", cons["name"]).replace("{record}", record_text(cons))
    return [{"role": "system", "content": sys}, {"role": "user", "content": user}]


def parse_diary(text: str) -> str | None:
    """The model's diary, cleaned (no fences, headings or @@ lines); None when nothing usable came back."""
    lines = [ln.rstrip() for ln in (text or "").replace("\r\n", "\n").split("\n")
             if not ln.strip().startswith(("```", "#", "@@"))]
    out = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    return out if len(out) >= 40 else None


def _sentence(t: str) -> str:
    t = t.strip()
    return t if not t or t[-1] in ".!?…\"”" else t + "."


def fallback(cons: dict) -> str:
    """No model: the consolidated record as a plain dated diary, one paragraph per turn."""
    paras: list[tuple[int, list[str]]] = []
    for e in cons["entries"]:
        s = _sentence(K["fallback"][e["kind"]].replace("{t}", e["text"]))
        if paras and paras[-1][0] == e["turn"]:
            paras[-1][1].append(s)
        else:
            paras.append((e["turn"], [s]))
    return "\n\n".join(f"Turn {t}. " + " ".join(ss) for t, ss in paras)


def diaries(root, ask=None, rules_text: str = "") -> list[dict]:
    """[{id, name, text, ai}] for the major NPCs. ask(messages) -> reply text (or None / raises) = one model call per
    NPC, run in parallel; any failure falls back to the plain diary for that NPC."""
    cs = majors(root)

    def one(c):
        if ask is not None:
            try:
                t = parse_diary(ask(diary_messages(c, rules_text)))
            except Exception:  # noqa: BLE001 — offline / provider error: the plain diary still goes in the book
                t = None
            if t:
                return {"id": c["id"], "name": c["name"], "text": t, "ai": True}
        return {"id": c["id"], "name": c["name"], "text": fallback(c), "ai": False}

    if ask is None or len(cs) < 2:
        return [one(c) for c in cs]
    with ThreadPoolExecutor(max_workers=len(cs)) as ex:
        return list(ex.map(one, cs))


def book_html(items: list[dict]) -> tuple[str, str]:
    """(TOC <li>, <section>) for the story book; ('', '') with no diaries."""
    if not items:
        return "", ""
    from ..pack.export import esc
    nav = f'<li><a href="#diaries">Diaries</a> <span>{len(items)} voice{"" if len(items) == 1 else "s"}</span></li>'
    body = ['<section class="book" id="diaries">\n<h2>Diaries</h2>\n']
    for d in items:
        body.append(f'<article id="diary-{esc(d["id"].split(":", 1)[-1])}">\n<h3>{esc(d["name"])}</h3>\n')
        for p in d["text"].split("\n\n"):
            if p.strip():
                body.append("<p>" + "<br>".join(esc(x.strip()) for x in p.strip().split("\n")) + "</p>\n")
        body.append("</article>\n")
    body.append("</section>\n")
    return nav, "".join(body)


# ---------------------------------------------------------------- parity vectors

def _run_vectors(v: dict, d: Path) -> dict:
    for rel, body in v["files"].items():
        p = d / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body, encoding="utf-8")
    sv = _Save(d)
    return {"knows": {a: command(d, a) for a in v["knows_args"]},
            "consolidate": {n: _consolidate(sv, n) for n in v["consolidate_ids"]},
            "majors": [c["id"] for c in majors(d)],
            "fallback": {n: fallback(_consolidate(sv, n)) for n in v["consolidate_ids"]},
            "messages": diary_messages(_consolidate(sv, v["consolidate_ids"][0]), "RATING: teen"),
            "parse": [parse_diary(t) for t in v["parse_in"]],
            "sentences": [sentences(t) for t in v["sentences_in"]],
            "toks": [toks(t) for t in v["sentences_in"]],
            "book": list(book_html([{"id": "npc:bo-renn", "name": "Bo <Renn>", "text": "Turn 1. A & B.\nline 2\n\nTurn 2.",
                                     "ai": False}]))}


def check(write: bool = False) -> None:
    import tempfile
    path = DATA / "knows_vectors.json"
    v = json.loads(path.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as d:
        got = _run_vectors(v, Path(d))
        got = json.loads(json.dumps(got, ensure_ascii=False))     # tuples -> lists, as stored
        if write:
            v["expect"] = got
            path.write_text(json.dumps(v, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            print("knows vectors written")
            return
        for k, want in v["expect"].items():
            assert got[k] == want, f"knows vector {k}:\n got {got[k]!r}\nwant {want!r}"
        # the firewall: nothing gm-secret, and no other NPC's private row, ever reaches a diary or /knows
        blob = json.dumps(got, ensure_ascii=False)
        for secret in v["never_in_output"]:
            assert secret not in blob, secret
        for nid, private in v["private_of_other"].items():
            mine = json.dumps([got["consolidate"][nid], got["fallback"][nid]], ensure_ascii=False)
            assert not any(x in mine for x in private), (nid, private)
        # offline path: a model that fails falls back; a good reply is used; a reply too short falls back
        assert all(not x["ai"] for x in diaries(Path(d), ask=lambda m: 1 / 0))
        good = diaries(Path(d), ask=lambda m: "```\n# Diary\nTurn 1. The mill floods and I am afraid of the water.\n```")
        assert good and all(x["ai"] and x["text"].startswith("Turn 1. The mill") for x in good), good
        assert all(not x["ai"] for x in diaries(Path(d), ask=lambda m: "ok"))
    print("knows ok")


if __name__ == "__main__":
    import sys
    from rpgtui.memory import knows as _k
    _k.check("--write" in sys.argv)
