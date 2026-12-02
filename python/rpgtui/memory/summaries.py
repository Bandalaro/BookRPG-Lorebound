"""Community summaries (docs/features/world-lineage.md §7): GraphRAG-style, one short summary per region / faction /
arc, so recall can answer "big" questions without reading every turn.

Code clusters the index graph (ftsindex index.db: nodes, social + mention edges, looks) deterministically: seeds =
the place tree (a place's ancestor `place_depth` steps below the top), faction membership (looks.faction and
faction-like nodes), arcs (thread nodes); every other entity takes its neighbours' strongest label (label
propagation, sorted order, ties -> the smallest label). A cluster's `sig` hashes its members + the turns that name
them: when it changes the cluster is dirty and the idle wave asks for a new summary (prompts/summaries/cluster.md).
Inputs are knows-scoped (player-visible facts + what the hero knows + the hero's own moves), so a summary never holds
a secret. Truth = the `summary` table in game.db; SUMMARIES.md is its .md copy. Tuning: data/summaries.json.
Twin: rust/src/memory/summaries.rs (parity: data/summaries_vectors.json). Self-check: `python -m rpgtui.memory.summaries`.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

from ..social import ghost
from . import graph
from ..world import lineage
from ..core.store import is_save

D = json.loads((Path(__file__).parent.parent / "data" / "summaries.json").read_text(encoding="utf-8"))
COLS = ("id", "kind", "label", "members", "sig", "last_turn", "turns", "text", "state", "asked")
INTS = ("last_turn", "turns")
INPUT = re.compile(r'\|\s*player_input\s*\|\s*"?(.*?)"?\s*\|')


# ---------------------------------------------------------------- clustering (pure)

def _region(look: dict, pid: str) -> str:
    chain, p = [pid], (look.get(pid) or {}).get("parent") or ""
    while p and p not in chain:
        chain.append(p)
        p = (look.get(p) or {}).get("parent") or ""
    k = D["place_depth"]
    return chain[-1 - k] if len(chain) > k else chain[0]


def cluster(nodes: list, edges: list, looks: list) -> list[dict]:
    """Pure: nodes [[id, kind, label]], edges [[src, dst, type, turn]], looks [[id, kind, faction, parent, label]] ->
    clusters [{id, kind, seed, label, members, turns, last_turn, sig}] sorted by id ('<kind>|<seed>')."""
    ids = {n[0] for n in nodes}
    ent = sorted(i for i in ids if graph.node_kind(i) in D["entity_kinds"] and i != D["hero"])
    look = {r[0]: {"kind": r[1], "faction": r[2] or "", "parent": r[3] or "", "label": r[4] or ""} for r in looks}
    name = {n[0]: n[2] or n[0] for n in nodes}
    seeds, labels = {}, {}
    for i in ent:
        k, lk = graph.node_kind(i), look.get(i, {})
        if k == "place":
            r = _region(look, i)
            seeds[i], labels["place|" + r] = "place|" + r, (look.get(r) or {}).get("label") or name.get(r, r)
        elif k in D["faction_kinds"]:
            seeds[i], labels["faction|" + i] = "faction|" + i, lk.get("label") or name.get(i, i)
        elif k == "thread":
            seeds[i], labels["arc|" + i] = "arc|" + i, name.get(i, i)
        elif lk.get("faction"):
            f = lk["faction"] if lk["faction"] in ids else "faction:" + ghost._slug(lk["faction"])
            seeds[i] = "faction|" + f
            labels.setdefault("faction|" + f, (look.get(f) or {}).get("label") or (name[f] if f in name else lk["faction"]))
    adj: dict[str, dict[str, int]] = {i: {} for i in ent}

    def add(a: str, b: str, w: int) -> None:
        if a in adj and b in adj and a != b:
            adj[a][b] = adj[a].get(b, 0) + w
            adj[b][a] = adj[b].get(a, 0) + w
    doc: dict[str, list[str]] = {}
    for src, dst, typ, _ in edges:
        if typ == "social":
            add(src, dst, D["w_social"])
        elif typ == "mentions" and dst in adj:
            doc.setdefault(src, []).append(dst)
    for src in sorted(doc):
        ds = sorted(set(doc[src]))
        if len(ds) <= D["co_cap"]:
            for x in range(len(ds)):
                for y in range(x + 1, len(ds)):
                    add(ds[x], ds[y], D["w_mention"])
    lab = dict(seeds)
    for _ in range(D["rounds"]):
        changed = False
        for i in ent:
            if i in seeds:
                continue
            tally: dict[str, int] = {}
            for nb, w in adj[i].items():
                if nb in lab:
                    tally[lab[nb]] = tally.get(lab[nb], 0) + w
            if tally:
                best = min(tally.items(), key=lambda kv: (-kv[1], kv[0]))[0]
                if lab.get(i) != best:
                    lab[i], changed = best, True
        if not changed:
            break
    groups: dict[str, list[str]] = {}
    for i in ent:
        if i in lab:
            groups.setdefault(lab[i], []).append(i)
    out = []
    for cid in sorted(groups):
        ms = groups[cid]
        if len(ms) < D["min_members"]:
            continue
        mset = set(ms)
        turns = sorted({t for s, d, typ, t in edges if typ == "mentions" and d in mset and isinstance(t, int)})
        kind, seed = cid.split("|", 1)
        sig = hashlib.sha256(json.dumps([ms, turns], separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()[:16]
        out.append({"id": cid, "kind": kind, "seed": seed, "label": labels.get(cid, seed), "members": ms, "turns": turns,
                    "last_turn": turns[-1] if turns else 0, "sig": sig})
    return out


def big(query: str) -> bool:
    """Pure: a 'big' question (history, politics, the whole realm...) that wants community summaries in recall."""
    q = " " + " ".join(re.findall(r"[a-z0-9']+", (query or "").lower())) + " "
    return any(" " + w + " " in q for w in D["big_words"])


def facts_for(c: dict, knows: list, names: dict) -> list[str]:
    """Pure, knows-scoped: facts [[holder, fact, class]] the hero may know (player-visible, or held by the hero in an
    allowed class) that name a member of the cluster (its id or its label)."""
    keys = [k.lower() for m in c["members"] for k in (m, names.get(m, "")) if len(k) >= 3]
    out = []
    for holder, fact, cls in knows:
        ok = cls == "player-visible" or (holder == D["hero"] and cls in D["allowed"])
        if ok and fact and any(k in fact.lower() for k in keys) and fact not in out:
            out.append(fact)
    return out[-D["facts_max"]:]


# ---------------------------------------------------------------- the index (read-only) + the summary table

def load(root) -> dict:
    """The index graph rows the pure functions read: {nodes, edges [[src, dst, type, turn]], looks, knows [[holder,
    fact, class]], moves {turn: the player's words}}."""
    from . import ftsindex
    ftsindex.ensure_index(root)
    con = ftsindex._connect(root)
    try:
        nodes = [list(r) for r in con.execute("SELECT id, kind, label FROM nodes ORDER BY id")]
        edges = [list(r) for r in con.execute(
            "SELECT src, dst, type, turn FROM edges WHERE type IN ('social', 'mentions') ORDER BY id")]
        looks = [list(r) for r in con.execute("SELECT id, kind, faction, parent, label FROM looks ORDER BY id")]
        knows = [list(r) for r in con.execute("SELECT src, label, cls FROM edges WHERE type='knows' ORDER BY turn, id")]
        moves = {}
        for t, body in con.execute("SELECT turn, body FROM docs WHERE turn IS NOT NULL ORDER BY turn"):
            m = INPUT.search(body or "")
            if m and m.group(1).strip():
                moves[str(t)] = ghost._txt(m.group(1))
    finally:
        con.close()
    return {"nodes": nodes, "edges": edges, "looks": looks, "knows": knows, "moves": moves}


def ensure_schema(con) -> None:
    if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='summary'").fetchone():
        return
    con.execute("CREATE TABLE IF NOT EXISTS summary (" + ", ".join(f"{c} {'INTEGER' if c in INTS else 'TEXT'}" for c in COLS)
                + ", PRIMARY KEY (id))")
    r = con.execute("SELECT body FROM doc WHERE path=?", (D["doc"],)).fetchone()
    con.executemany(f"INSERT OR REPLACE INTO summary({', '.join(COLS)}) VALUES ({', '.join('?' * len(COLS))})",
                    [[x[c] for c in COLS] for x in parse_doc(bytes(r[0]).decode("utf-8", errors="replace") if r else "")])


def render_doc(rows: list[dict]) -> str:
    out = D["doc_head"] + f"\n| {' | '.join(COLS)} |\n|{'---|' * len(COLS)}\n"
    return out + "".join("| " + " | ".join(lineage._cell(r[c]) for c in COLS) + " |\n" for r in sorted(rows, key=lambda r: r["id"]))


def parse_doc(text: str) -> list[dict]:
    out = []
    for line in (text or "").split("\n"):
        s = line.strip()
        c = [x.strip() for x in s[1:-1].split("|")] if s.startswith("|") and s.endswith("|") and len(s) > 1 else []
        if len(c) == len(COLS) and c != list(COLS) and not set("".join(c)) <= set("-: "):
            out.append({k: lineage._uncell(x, k in INTS) for k, x in zip(COLS, c)})
    return out


def rows(root) -> list[dict]:
    if not is_save(root):
        return []
    with root.save.tx():
        ensure_schema(root.save.con)
        return [dict(zip(COLS, r)) for r in root.save.con.execute(f"SELECT {', '.join(COLS)} FROM summary ORDER BY id")]


def _put(root, rs: list[dict]) -> None:
    with root.save.tx():
        con = root.save.con
        ensure_schema(con)
        con.execute("DELETE FROM summary")
        con.executemany(f"INSERT INTO summary({', '.join(COLS)}) VALUES ({', '.join('?' * len(COLS))})",
                        [[r[c] for c in COLS] for r in rs])
        root.save.put(D["doc"], render_doc(rs))


# ---------------------------------------------------------------- refresh, the idle wave's jobs, answers

def refresh(root, g: dict | None = None) -> dict:
    """Re-cluster the index; a new cluster or one whose sig changed is dirty, a vanished one is dropped.
    -> {clusters, dirty [ids], gone [ids]}."""
    if not is_save(root):
        return {"clusters": 0, "dirty": [], "gone": []}
    g = g or load(root)
    cs, old = cluster(g["nodes"], g["edges"], g["looks"]), {r["id"]: r for r in rows(root)}
    out = []
    for c in cs:
        o = old.get(c["id"])
        same = o is not None and o["sig"] == c["sig"]
        out.append({"id": c["id"], "kind": c["kind"], "label": c["label"], "members": ghost._js(c["members"]), "sig": c["sig"],
                    "last_turn": c["last_turn"], "turns": len(c["turns"]), "text": o["text"] if o else "",
                    "state": o["state"] if same else "dirty", "asked": o["asked"] if o else ""})
    _put(root, out)
    ids = {c["id"] for c in cs}
    return {"clusters": len(cs), "dirty": [r["id"] for r in out if r["state"] == "dirty"], "gone": sorted(set(old) - ids)}


def jobs(root, budget: int, g: dict | None = None) -> list[dict]:
    """The idle wave: the freshest dirty clusters (at most `budget`), marked asked. Each job = one model call
    (prompt(job) -> JSON {summary} -> apply). vars hold only what the hero could know."""
    if not is_save(root) or budget <= 0:
        return []
    g = g or load(root)
    refresh(root, g)
    rs = rows(root)
    pick = sorted((r for r in rs if r["state"] == "dirty"), key=lambda r: (-r["last_turn"], -r["turns"], r["id"]))[:budget]
    if not pick:
        return []
    names = {n[0]: n[2] or n[0] for n in g["nodes"]}
    cs = {c["id"]: c for c in cluster(g["nodes"], g["edges"], g["looks"])}
    out = []
    for r in pick:
        c = cs[r["id"]]
        facts = facts_for(c, g["knows"], names)
        moves = [g["moves"][str(t)] for t in c["turns"] if str(t) in g["moves"]][-D["moves_max"]:]
        r.update(state="asked", asked=r["sig"])
        out.append({"id": r["id"], "sig": r["sig"], "prompt": D["prompt"], "vars": {
            "kind": D["kind_words"].get(c["kind"], c["kind"]), "label": c["label"],
            "members": ", ".join(names.get(m, m) for m in c["members"][:D["members_max"]]),
            "facts": "\n".join(f"- {x}" for x in facts) or D["facts_none"],
            "moves": "\n".join(f"- {x}" for x in moves) or D["moves_none"],
            "old": r["text"] or D["old_none"], "words": D["words"]}})
    _put(root, rs)
    return out


def prompt(job: dict) -> str:
    """Needs make_promptpack.py to have sealed prompts/summaries/cluster.md (integration)."""
    from ..ai import prompts
    return ghost._fill(prompts.get(job["prompt"]), job["vars"])


def apply(root, job: dict, ai) -> dict:
    """The answer {summary: text} -> stored (fresh, or still dirty when the cluster changed while it was asked).
    Bad / no answer -> dirty again. -> {id, stored, state}."""
    rs = rows(root)
    r = next((x for x in rs if x["id"] == (job or {}).get("id")), None)
    if r is None:
        return {"id": (job or {}).get("id"), "stored": False, "state": "gone"}
    text = ghost._txt(ai.get("summary"), D["text_max"]) if isinstance(ai, dict) else ""
    if text:
        r["text"] = text
    r["state"] = "fresh" if text and r["sig"] == job.get("sig") else "dirty"
    _put(root, rs)
    return {"id": r["id"], "stored": bool(text), "state": r["state"]}


# ---------------------------------------------------------------- the recall hook

def match(rs: list[dict], query: str, seeds: list[str], limit: int) -> list[dict]:
    """Pure: summaries for a question — clusters sharing the most seeds with it, then label / member words named in
    the query, then the freshest; only clusters with a summary. -> [{id, kind, label, text}]."""
    q = set(re.findall(r"[a-z0-9]+", (query or "").lower())) - set(D["stop"])
    scored = []
    for r in rs:
        if not r["text"]:
            continue
        ms = json.loads(r["members"] or "[]")
        hit = len(set(seeds or []) & set(ms))
        words = len(q & set(re.findall(r"[a-z0-9]+", (r["label"] + " " + " ".join(ms)).lower())))
        if hit or words:
            scored.append(((-hit, -words, -r["last_turn"], r["id"]), r))
    return [{"id": r["id"], "kind": r["kind"], "label": r["label"], "text": r["text"]} for _, r in sorted(scored)[:limit]]


def summaries_for(root, query: str = "", seeds: list[str] | None = None, limit: int | None = None) -> list[dict]:
    """Recall hook (integration: for big(query) questions, add these above the turn snippets): seeds = the entities
    the query names (graph.extract_entities) unless given."""
    if seeds is None:
        seeds = graph.extract_entities(query, graph.load_aliases(root))
    return match(rows(root), query, seeds, D["limit"] if limit is None else limit)


def world_lines(root, query: str, seeds: list[str] | None = None) -> list[str]:
    """The "World so far" block recall puts above its turn snippets / the MEMORY facts: only for big(query) and only
    clusters that have a summary. -> [] or [head, line...]."""
    if not big(query):
        return []
    rs = summaries_for(root, query, seeds)
    return [D["world_head"]] + [ghost._fill(D["world_line"], r) for r in rs] if rs else []


# ---------------------------------------------------------------- self-check (parity vectors)

VEC = Path(__file__).parent.parent / "data" / "summaries_vectors.json"


def _scenario(v: dict) -> dict:
    from ..core import store
    sc, got = v["scenario"], {}
    with store.tempdir() as d:
        save = store.Save.open(Path(d) / "vale")
        root = save.root
        g = sc["graph"]
        got["refresh"] = refresh(root, g)
        got["jobs"] = jobs(root, 2, g)
        got["jobs_again"] = jobs(root, 2, g)
        got["apply"] = apply(root, got["jobs"][0], {"summary": "The Iron Hand  holds | the pass."})
        got["apply_bad"] = apply(root, got["jobs"][1], "not json")
        g2 = json.loads(json.dumps(g))
        g2["edges"].append(["turn:9", g["edges"][0][1], "mentions", 9])
        got["refresh2"] = refresh(root, g2)
        got["for_query"] = summaries_for(root, "how goes the war", [])
        got["for_seeds"] = summaries_for(root, "", ["npc:dorn"])
        got["doc"] = save.get(D["doc"]).decode("utf-8")
        rs = rows(root)
        with save.tx():
            save.con.execute("DROP TABLE summary")
        got["reimport"] = rows(root) == rs
    return json.loads(json.dumps(got))


def check(regen: bool = False) -> None:
    v = json.loads(VEC.read_text(encoding="utf-8"))
    pure = (("cluster", lambda c: cluster(c[0], c[1], c[2])), ("big", lambda c: big(c[0])),
            ("facts_for", lambda c: facts_for(c[0], c[1], c[2])), ("match", lambda c: match(c[0], c[1], c[2], c[3])))
    for k, fn in pure:
        for c in v[k]:
            got = json.loads(json.dumps(fn(c)))
            if regen:
                c[-1] = got
            assert got == c[-1], (k, c, got)
    got = _scenario(v)
    if regen:
        v["want"] = got
        VEC.write_text(json.dumps(v, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print("summaries vectors regenerated")
        return
    for k, w in v["want"].items():
        assert got[k] == w, (k, got[k], w)
    assert got["refresh"]["dirty"] and len(got["jobs"]) == 2, got
    assert not {j["id"] for j in got["jobs"]} & {j["id"] for j in got["jobs_again"]}, got   # asked once, never twice
    assert got["apply"]["state"] == "fresh" and got["apply_bad"]["state"] == "dirty" and got["reimport"]
    assert got["refresh2"]["dirty"] and got["for_query"] and got["for_seeds"], got
    assert "secret" not in json.dumps(got["jobs"]), "a gm-secret fact leaked into a summary job"
    print("summaries check ok")


if __name__ == "__main__":
    from rpgtui.memory import summaries as _m
    _m.check("--regen" in sys.argv)
