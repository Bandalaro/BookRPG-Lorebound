"""The Skill-smith (docs/features/skill-smith.md): a background crew role in the idle wave, never in the player's wait.
Twin: rust/src/power/smith.rs (parity: data/smith_vectors.json).

Code plans the jobs (<= smith.max_items per call, ONE call per wave), the model only invents words:
  rename  a node the hero REACHED with no stored name got a code name (template_name): the Smith gives its real name
  tag     a hero skill with no atoms (old saves): atoms (skillatoms.validate -> SKILLFX ## Kinds) + ladder tags
  node    PRE-NAME the nearest predicted evolution-map nodes (evomap.map `next`, distance order): stored HIDDEN
  enemy   a witnessed skill (another actor's ## Kinds row) whose name is still its id
  learn   what a learning item teaches, when the AI left it unnamed (learning.smith_jobs): stored HIDDEN until studied
Names are words only: code owns every number (a name never changes a skill's size). Hidden names live in game.db
(`smith_name`, no .md copy, never in FILES / CODE FACTS / a scene prompt) until reveal() is called for the reached
node, so the narrator cannot leak what it never sees.

Tier (crew size, `single` = a local single-call profile): single = no Smith call (the reached node is named inside
the single call through the reached-node CODE FACTS line; reveal() gives the code name meanwhile); small = rename +
tag only; medium = + pre-names for the hero's most-used skill; full = + every owned skill's nodes, witnessed skills,
learning items. Check: python -m rpgtui.power.smith (--regen rewrites the vectors' expected values).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from ..social import crew
from . import evomap, ladder, practice, skillatoms
from ..core import pipeline, records
from ..core.engine_native import state_map
from ..core.store import P, is_save

S = crew.C["smith"]
SQL = ("CREATE TABLE IF NOT EXISTS smith_name (key TEXT PRIMARY KEY, owner TEXT, edge TEXT, name TEXT, about TEXT, "
       "turn INTEGER, state TEXT)")   # state: hidden (pre-named) | shown (revealed / witnessed) | template (code name)
VECTORS = Path(__file__).parent.parent / "data" / "smith_vectors.json"
FX = "SKILLFX.md"


def _clean(v, n: int) -> str:
    return " ".join(str(v).split()).replace("|", "/")[:n].strip() if isinstance(v, str) else ""


def template_name(atoms) -> str:
    """The code name of a node with no stored name: its element + form words (else verb + delivery, else its wild
    words), title case, at most template_words words. Deterministic (both apps)."""
    def ids(*axes):
        return [a.partition(":")[2] for ax in axes for a in sorted(x for x in set(atoms) if x.partition(":")[0] == ax)]
    words = ids("element", "form") or ids("verb", "delivery") or ids("wild")
    words = [w for x in words for w in re.split(r"[-_ ]+", x) if w][:S["template_words"]]
    return " ".join(w[:1].upper() + w[1:] for w in words) or S["template_none"]


# ---------------------------------------------------------------- the hidden name table

def _rows(root, sql: str, args=()) -> list:
    if not is_save(root):
        return []
    with root.save.tx():
        root.save.con.execute(SQL)
        return root.save.con.execute(sql, args).fetchall()


def names(root) -> list[dict]:
    """Every stored name WITH the hidden ones (gm-secret: code and the Smith only, never the player)."""
    cols = ("key", "owner", "edge", "name", "about", "turn", "state")
    return [dict(zip(cols, r)) for r in _rows(root, f"SELECT {', '.join(cols)} FROM smith_name ORDER BY turn, key")]


def name_for(root, key: str) -> dict | None:
    return next((r for r in names(root) if r["key"] == key), None)


def _put(root, key, owner, edge, name, about, turn, state) -> None:
    _rows(root, "INSERT OR REPLACE INTO smith_name(key, owner, edge, name, about, turn, state) VALUES (?,?,?,?,?,?,?)",
          (key, owner, edge, name, about, int(turn), state))


def reveal(root, key: str, owner: str = "", edge: str = "", turn: int = 0) -> dict:
    """The reached node `key` (its kind_key) -> {name, about, source}: the Smith's hidden name, now shown (no wait);
    none stored -> the code name (template_name of its atoms), stored as `template` so the Smith renames it next wave.
    The evolution map's reached-node moment calls this."""
    r = name_for(root, key)
    if r and r["state"] != "template":
        if r["state"] == "hidden":
            _rows(root, "UPDATE smith_name SET state='shown', turn=? WHERE key=?", (int(turn), key))
        return {"name": r["name"], "about": r["about"], "source": "smith"}
    if r:
        return {"name": r["name"], "about": "", "source": "template"}
    name = template_name([a for a in key.split("+") if a])
    _put(root, key, owner, edge, name, "", turn, "template")
    return {"name": name, "about": "", "source": "template"}


# ---------------------------------------------------------------- planning (code only)

def learning_jobs(root) -> list[dict]:
    """learning-items.md: the unnamed teachings of the hero's learning items (named HIDDEN until studied)."""
    from . import learning
    return learning.smith_jobs(root)


def _unnamed(w: dict) -> bool:
    return not w["name"] or w["name"] == w["skill"] or not re.search(r"[A-Z ]", w["name"])


def jobs(root, tier: str) -> list[dict]:
    """This wave's Smith jobs, best first, at most max_items: rename > tag > node > enemy > learn, each only on the
    tiers that run it (crew.json smith.tiers). [] = no call this wave."""
    kinds = S["tiers"].get(tier) or []
    if not kinds or not is_save(root):
        return []
    m = evomap.map(root)
    have = {r["key"]: r for r in names(root)}
    out = [{"kind": "rename", "key": r["key"], "owner": r["owner"], "edge": r["edge"], "old": r["name"],
            "line": skillatoms.kind_line([a for a in r["key"].split("+") if a])}
           for r in have.values() if r["state"] == "template"]
    bare = {s["skill"] for s in ladder.skills(root) if not s["tags"]}   # = the request menu's tag-skills trigger
    out += [{"kind": "tag", "key": o["skill"], "owner": m["hero"], "name": o["name"], "rank": o["rank"],
             "atoms": o["placed"], "tags": o["skill"] in bare}
            for o in m["owned"] if (o["placed"] or o["skill"] in bare) and "tag:" + o["skill"] not in have]
    owned = sorted(m["owned"], key=lambda o: (-o["used"], -o["rank"])) if "node" in kinds else []
    if owned and tier != "full":   # medium: the hero's most-used skill only (the nearest growth)
        owned = owned[:1]
    nodes = sorted(((n["distance"], i, j, o, n) for i, o in enumerate(owned) for j, n in enumerate(o["next"])),
                   key=lambda x: x[:3])
    seen = set(have)
    for _d, _i, _j, o, n in nodes:
        if n["kind_key"] not in seen:
            seen.add(n["kind_key"])
            out.append({"kind": "node", "key": n["kind_key"], "owner": o["skill"], "edge": n["edge"],
                        "parent": o["name"], "parent_line": o["kind_line"], "line": n["kind_line"].replace("??? · ", ""),
                        "unlock": n["unlock"]})
    out += [{"kind": "enemy", "key": "+".join(w["atoms"]), "owner": w["actor"], "skill": w["skill"],
             "line": w["kind_line"]}
            for w in (m["witnessed"] if "enemy" in kinds else []) if _unnamed(w) and "+".join(w["atoms"]) not in have]
    out += learning_jobs(root) if "learn" in kinds else []
    out = [j for j in out if j["kind"] in kinds][:S["max_items"]]
    for i, j in enumerate(out):
        j["id"] = f"{j['kind'][0]}{i + 1}"
    return out


def _taken(root, m: dict) -> list[str]:
    return sorted({o["name"] for o in m["owned"]} | {w["name"] for w in m["witnessed"]} |
                  {r["name"] for r in names(root) if r["state"] in ("hidden", "shown")}, key=str.lower)


def messages(root, items: list[dict]) -> list[dict]:
    """[system (stable: role + schema), user (this wave's data + jobs)] for one Smith call."""
    m = evomap.map(root)
    L = S["lines"]
    want = {(True, True): "atoms and tags", (True, False): "atoms", (False, True): "tags"}
    jl = [pipeline.fill(L[j["kind"]], {**{k: str(v) for k, v in j.items()},
                                       "want": want.get((j.get("atoms") is True, j.get("tags") is True), "")})
          for j in items]
    v = {"schema": pipeline._dumps(S["schema"]), "genre": m["genre"] or "-",
         "owned": "; ".join(f"{o['name']} ({o['kind_line']})" for o in m["owned"]) or "-",
         "taken": ", ".join(_taken(root, m)) or "-",
         "tag_list": (S["tag_list"] + "\n" + "\n".join(f"- {t}: {d['means']}" for t, d in ladder.D["tags"].items())
                      if any(j["kind"] == "tag" and j["tags"] for j in items) else ""),
         "jobs": "\n".join(jl)}
    t = crew.C["templates"]["smith"]
    return [{"role": "system", "content": pipeline.fill(t["system"], v)},
            {"role": "user", "content": pipeline.fill(t["user"], v)}]


def _kinds_op(root, hero: str, sid: str, atoms: list[str], rank: int) -> list[dict]:
    """A SKILLFX ## Kinds row for an untagged skill (skillfx's own row shape: atoms, kind, line)."""
    c = skillatoms.compose(atoms, max(1, rank), 0)
    if not c["kind_key"]:
        return []
    vals = {"atoms": c["kind_key"], "kind": c["id"], "line": c["line"]}
    p = P(root) / FX
    text = p.read_text(encoding="utf-8").replace("\r\n", "\n") if p.is_file() else ""
    lines = text.split("\n")
    has = any(dict(zip(t["head"], records._cells(lines[i]))).get("actor") == hero
              and dict(zip(t["head"], records._cells(lines[i]))).get("skill") == sid
              for t in records.tables(text) if "atoms" in t["head"] for i in t["rows"])
    if has:
        return [{"op": "row", "file": FX, "match": {"actor": hero, "skill": sid}, "values": vals, "why": "smith"}]
    from . import skillfx
    return [{"op": "row", "file": FX, "values": {"actor": hero, "skill": sid, **vals},
             "create": skillfx.D["kinds_head"], "why": "smith"}]


def keep(root, items: list[dict], reply, turn: int) -> dict:
    """The Smith's reply -> stored names / tag ops. -> {stored, errors (one retry: the items left), ops (Records ops
    for the tags, applied by the caller), renamed [[old, new, about]], dup}. A name already in the save (or twice in
    this reply) is refused (dup) and asked again once."""
    got = {str(x.get("id")): x for x in ((reply or {}).get("items") or []) if isinstance(x, dict)}
    m = evomap.map(root)
    taken = {n.lower() for n in _taken(root, m)}
    out = {"stored": 0, "errors": [], "ops": [], "renamed": [], "dup": 0}
    for j in items:
        a = got.get(j["id"])
        if a is None:
            out["errors"].append(f"{j['id']}: no answer")
            continue
        if j["kind"] == "tag":
            at = skillatoms.validate(a.get("atoms") if isinstance(a.get("atoms"), list) else [])["atoms"] if j["atoms"] else []
            ops = _kinds_op(root, j["owner"], j["key"], at, j["rank"]) if at else []
            if j["tags"] and isinstance(a.get("tags"), list) and a["tags"]:
                r = ladder.tag_skill(root, j["name"], [str(x) for x in a["tags"]])
                ops += r.get("ops") or []
            _put(root, "tag:" + j["key"], j["owner"], "tag", "", "", turn, "tagged")   # answered: never asked again
            if not ops:
                continue
            out["ops"] += ops
            out["stored"] += 1
            continue
        name, about = _clean(a.get("name"), S["name_max"]), _clean(a.get("about"), S["about_max"])
        if not name:
            out["errors"].append(f"{j['id']}: no name")
            continue
        if name.lower() in taken:
            out["dup"] += 1
            out["errors"].append(f"{j['id']}: \"{name}\" is taken, give another name")
            continue
        taken.add(name.lower())
        state = {"node": "hidden", "rename": "shown", "enemy": "shown"}.get(j["kind"], "hidden")
        _put(root, j["key"], j["owner"], j.get("edge", "witnessed"), name, about, turn, state)
        if j["kind"] == "rename":
            out["renamed"].append([j["old"], name, about])
        out["stored"] += 1
    return out


def renamed_lines(renamed: list) -> list[str]:
    """The Director's prep lines for this wave's renames (a story-safe rename note)."""
    return [pipeline.fill(S["renamed"], {"old": o, "new": n, "about": a}) for o, n, a in renamed]


# ---------------------------------------------------------------- vectors + self-check

def call(fn: str, a: dict):
    if fn == "template_name":
        return template_name(a["atoms"])
    if fn == "inst_template":
        from . import institution
        return institution.template(a["name"], a["kind"], a.get("lens", ""))
    raise KeyError(fn)


def run_vectors(regen: bool = False) -> int:
    v = json.loads(VECTORS.read_text(encoding="utf-8"))
    for c in v["cases"]:
        got = call(c["fn"], c["args"])
        if regen:
            c["expect"] = got
        else:
            assert got == c["expect"], (c, got)
    if regen:
        VECTORS.write_text(json.dumps(v, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return len(v["cases"])


def check(regen: bool = False) -> None:
    from ..core import store
    n = run_vectors(regen)
    assert template_name([]) == S["template_none"]
    with store.tempdir() as d:
        src = Path(d) / "src"
        src.mkdir()
        (src / "STATE.md").write_text("| field | value |\n|---|---|\n| character_id | hero |\n| last_turn | T0004 |\n",
                                      encoding="utf-8")
        (src / "CAMPAIGN.md").write_text("| field | value |\n|---|---|\n| genre | fantasy |\n", encoding="utf-8")
        (src / "CHARACTER.md").write_text("# Hero\n## Skills\n| skill | rank |\n|---|---|\n| Ember Lance | 2 |\n",
                                          encoding="utf-8")
        (src / FX).write_text("# SKILLFX\n\n## Kinds\n| actor | skill | atoms | kind | line | floor | turn |\n"
                              "|---|---|---|---|---|---|---|\n"
                              "| npc:vex | shadow-step | move+shadow+self | x | x |  | T0002 |\n", encoding="utf-8")
        root = store.import_folder(src, Path(d) / "db").root
        for tier, want in (("single", set()), ("small", {"tag"}), ("medium", {"tag", "node"}),
                           ("full", {"tag", "node", "enemy"})):
            js = jobs(root, tier)
            assert {j["kind"] for j in js} <= want and len(js) <= S["max_items"], (tier, js)
        js = jobs(root, "full")
        assert [j["kind"] for j in js][:1] == ["tag"] and js[0]["id"] == "t1", js
        nodes = [j for j in jobs(root, "medium") if j["kind"] == "node"]
        assert nodes and all(j["owner"] == nodes[0]["owner"] for j in nodes)
        ms = messages(root, js)
        assert "TAG LIST" in ms[1]["content"] and "Ember Lance" in ms[1]["content"]
        assert ms[0]["content"] == messages(root, nodes)[0]["content"], "a stable system prompt"
        # the reply: atoms tag the skill, a node is pre-named HIDDEN, a dup name is refused
        reply = {"items": [{"id": "t1", "atoms": ["strike", "fire", "spear"], "tags": []},
                           {"id": js[1]["id"], "name": "Cinder Wake", "about": "a trail of embers"},
                           {"id": js[2]["id"], "name": "Ember Lance", "about": "dup"}]}
        r = keep(root, js, reply, 4)
        assert r["stored"] == 2 and r["dup"] == 1 and r["ops"] and r["ops"][0]["file"] == FX, r
        records.apply(root, r["ops"], {"mode": "SMITH"}, turn_file=False)
        assert "fire" in (P(root) / FX).read_text(encoding="utf-8")
        hid = name_for(root, js[1]["key"])
        assert hid["state"] == "hidden" and hid["name"] == "Cinder Wake"
        docs = [bytes(b).decode("utf-8", "replace") for (b,) in root.save.con.execute("SELECT body FROM doc")]
        assert not any("Cinder Wake" in x for x in docs), "a hidden name never reaches a save doc (FILES)"
        assert reveal(root, js[1]["key"], turn=5) == {"name": "Cinder Wake", "about": "a trail of embers", "source": "smith"}
        assert name_for(root, js[1]["key"])["state"] == "shown"
        # reached with no name: the code name now, the Smith renames it next wave (any tier but single)
        k = "element:frost+form:lance+verb:harm"
        assert reveal(root, k, "ember-lance", "shift", 5)["name"] == "Frost Lance"
        assert jobs(root, "single") == [] and jobs(root, "small")[0]["kind"] == "rename"
        rn = keep(root, [j for j in jobs(root, "small") if j["kind"] == "rename"],
                  {"items": [{"id": "r1", "name": "Rime Fang", "about": "a spear of winter"}]}, 6)
        assert rn["renamed"] == [["Frost Lance", "Rime Fang", "a spear of winter"]] and renamed_lines(rn["renamed"])
        assert name_for(root, k)["state"] == "shown"
    print(f"smith ok ({n} vectors)")


if __name__ == "__main__":
    from rpgtui.power import smith as _s
    _s.check("--regen" in sys.argv)
