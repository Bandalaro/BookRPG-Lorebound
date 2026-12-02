"""The Institution writer (docs/features/skill-smith.md): an event-only one-shot like the quest giver. A trial
(trials.py, power-system.md §5) names an institution not on record -> institution() stores a CODE TEMPLATE at once
(the trial never waits) and returns it; the idle wave's writer (engine, role `institution`) invents it once (creed,
examiners as distinct NPCs with distinct MBTI types — distinct-npcs.md, rivalry hooks), but only while no later turn
was committed (a stage already played keeps the template: no names change under the player). Single / CPU tier: the
template stays. Truth = game.db `institution`; INSTITUTIONS.md is its .md copy (player-visible: the trial is public).
Twin: rust/src/power/institution.rs (parity: data/smith_vectors.json `inst_template`). Check: python -m rpgtui.power.institution
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from ..social import crew
from ..core import pipeline, records
from ..core.engine_native import state_map
from ..ui.hud import fnv1a32
from ..core.store import is_save

I = crew.C["institution"]
DOC = "INSTITUTIONS.md"
COLS = ("id", "name", "kind", "lens", "creed", "examiners", "rivals", "state", "turn")
SQL = ("CREATE TABLE IF NOT EXISTS institution (id TEXT PRIMARY KEY, name TEXT, kind TEXT, lens TEXT, creed TEXT, "
       "examiners TEXT, rivals TEXT, state TEXT, turn INTEGER)")   # state: template | written


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(s).lower()).strip("-")


def _txt(v, n: int = 0) -> str:
    return " ".join(str(v).split()).replace("|", "/")[:n or I["text_max"]].strip() if isinstance(v, str) else ""


def template(name: str, kind: str, lens: str = "") -> dict:
    """The code institution: a plain creed, two examiners with distinct types (seeded by the name), one rival hook.
    Deterministic (both apps)."""
    k = _slug(kind)
    roles = I["roles"].get(k) or I["roles"][""]
    i0 = fnv1a32(_slug(name).encode()) % len(crew.TYPES)
    short = name.split(" of ")[-1].strip() or name
    ex = [{"id": f"npc:{_slug(r + ' ' + short)}", "name": f"{r} of {short}", "role": r,
           "type": crew.TYPES[(i0 + 7 * i) % len(crew.TYPES)], "voice": crew.CUES[crew.TYPES[(i0 + 7 * i) % len(crew.TYPES)]]}
          for i, r in enumerate(roles[:I["examiners"]])]
    return {"id": _slug(name), "name": _txt(name, 80), "kind": k or "institution", "lens": _txt(lens, 80),
            "creed": pipeline.fill(I["creed"], {"name": name}), "examiners": ex,
            "rivals": [pipeline.fill(I["rival"], {"kind": k or "institution", "name": name})], "state": "template"}


def _rows(root, sql: str, args=()) -> list:
    with root.save.tx():
        root.save.con.execute(SQL)
        return root.save.con.execute(sql, args).fetchall()


def _rec(r) -> dict:
    d = dict(zip(COLS, r))
    d["examiners"], d["rivals"] = json.loads(d["examiners"] or "[]"), json.loads(d["rivals"] or "[]")
    return d


def get(root, name: str) -> dict | None:
    if not is_save(root):
        return None
    r = _rows(root, f"SELECT {', '.join(COLS)} FROM institution WHERE id=?", (_slug(name),))
    return _rec(r[0]) if r else None


def all_records(root) -> list[dict]:
    return [_rec(r) for r in _rows(root, f"SELECT {', '.join(COLS)} FROM institution ORDER BY turn, id")] \
        if is_save(root) else []


def _store(root, rec: dict) -> None:
    with root.save.tx():
        _rows(root, f"INSERT OR REPLACE INTO institution({', '.join(COLS)}) VALUES ({','.join('?' * len(COLS))})",
              tuple(json.dumps(rec[c], ensure_ascii=False) if c in ("examiners", "rivals") else rec[c] for c in COLS))
        body = "# INSTITUTIONS\n\n| id | name | kind | creed | examiners | rivals |\n|---|---|---|---|---|---|\n" + "".join(
            "| " + " | ".join([r["id"], r["name"], r["kind"], r["creed"],
                               "; ".join(f"{e['name']} ({e['role']}, {e['type']})" for e in r["examiners"]),
                               "; ".join(r["rivals"])]) + " |\n" for r in all_records(root))
        root.save.put(DOC, body)


def _turn(root) -> int:
    return records._turn_no(state_map(root))


def institution(root, name: str, kind: str = "", lens: str = "") -> dict:
    """THE call for trials.py: the record of `name` (stored once). Not on record -> the code template, stored now
    (turn = the save's current turn); the idle wave's writer replaces it before the next turn when the tier has one."""
    have = get(root, name)
    if have:
        return have
    rec = dict(template(name, kind, lens), turn=_turn(root) if is_save(root) else 0)
    if is_save(root):
        _store(root, rec)
    return rec


def pending(root) -> list[dict]:
    """Templates the writer may still replace: stored this turn (no later turn committed yet)."""
    t = _turn(root) if is_save(root) else -1
    return [r for r in all_records(root) if r["state"] == "template" and r["turn"] == t]


def messages(root, rec: dict, genre: str = "", place: str = "") -> list[dict]:
    v = {"schema": pipeline._dumps(I["schema"]), "examiners": str(I["examiners"]), "rivals": str(I["rivals_max"]),
         "genre": genre or rec["lens"] or "-", "name": rec["name"], "kind": rec["kind"], "place": place or "-",
         "template": rec["creed"]}
    t = crew.C["templates"]["institution"]
    return [{"role": "system", "content": pipeline.fill(t["system"], v)},
            {"role": "user", "content": pipeline.fill(t["user"], v)}]


def keep(root, rec: dict, reply) -> list[str]:
    """The writer's reply -> the record (state written). Examiners: 1..examiners_max, each a distinct type (a missing /
    taken type gets the first free one, crew.TYPES order). A turn committed since the template -> dropped (the
    template stays: a played stage never sees names change). -> errors for the one retry."""
    if not isinstance(reply, dict):
        return ["no JSON object"]
    if _turn(root) != rec["turn"] or (get(root, rec["name"]) or {}).get("state") != "template":
        return []
    creed = _txt(reply.get("creed"))
    exs, used = [], set()
    for e in (reply.get("examiners") if isinstance(reply.get("examiners"), list) else [])[:I["examiners_max"]]:
        nm = _txt((e or {}).get("name"), 60) if isinstance(e, dict) else ""
        if not nm or any(x["name"].lower() == nm.lower() for x in exs):
            continue
        ty = str(e.get("type") or "").strip().upper()
        if ty not in crew.TYPES or ty in used:
            ty = next(t for t in crew.TYPES if t not in used)
        used.add(ty)
        exs.append({"id": f"npc:{_slug(nm)}", "name": nm, "role": _txt(e.get("role"), 40) or "Examiner", "type": ty,
                    "voice": _txt(e.get("voice")) or crew.CUES[ty]})
    if not creed or not exs:
        return ["need a creed and at least one examiner with a name"]
    rv = [_txt(x) for x in (reply.get("rivals") if isinstance(reply.get("rivals"), list) else []) if _txt(x)]
    _store(root, dict(rec, creed=creed, examiners=exs, rivals=rv[:I["rivals_max"]], state="written"))
    return []


def facts_line(rec: dict) -> str:
    """One CODE FACTS line for a trial at this institution (trials.py adds it while the trial runs)."""
    return pipeline.fill(I["facts"], {"name": rec["name"], "kind": rec["kind"], "creed": rec["creed"],
                                      "examiners": "; ".join(f"{e['name']} ({e['role']}, {e['type']}: {e['voice']})"
                                                             for e in rec["examiners"])})


def check() -> None:
    from ..core import store
    t = template("Azure Cloud Sect", "Sect", "xianxia")
    assert [e["role"] for e in t["examiners"]] == ["Elder", "Senior Disciple"] and t["kind"] == "sect"
    assert len({e["type"] for e in t["examiners"]}) == 2 and t == template("Azure Cloud Sect", "sect", "xianxia")
    with store.tempdir() as d:
        src = Path(d) / "src"
        src.mkdir()
        (src / "STATE.md").write_text("| field | value |\n|---|---|\n| last_turn | T0007 |\n", encoding="utf-8")
        root = store.import_folder(src, Path(d) / "db").root
        r = institution(root, "Azure Cloud Sect", "sect", "xianxia")
        assert r["state"] == "template" and r["turn"] == 7 and pending(root) == [r]
        assert institution(root, "azure cloud sect") == r, "stored once"
        ms = messages(root, r, "xianxia")
        assert "Azure Cloud Sect" in ms[1]["content"] and "Azure" not in ms[0]["content"], "a stable system prompt"
        assert keep(root, r, {"creed": "", "examiners": []})
        good = {"creed": "Heaven rewards the patient.", "rivals": ["the Red Lotus Hall courts its rejects"],
                "examiners": [{"name": "Elder Mo Qian", "role": "Elder", "type": "INTJ", "voice": "few words"},
                              {"name": "Shu Lan", "role": "Senior Disciple", "type": "intj", "voice": ""}]}
        assert keep(root, r, good) == []
        w = get(root, "Azure Cloud Sect")
        assert w["state"] == "written" and [e["type"] for e in w["examiners"]] == ["INTJ", "INTP"], w["examiners"]
        assert pending(root) == [] and "Elder Mo Qian" in facts_line(w)
        assert "Elder Mo Qian" in bytes(root.save.con.execute("SELECT body FROM doc WHERE path=?", (DOC,))
                                        .fetchone()[0]).decode()
        r2 = institution(root, "Iron Guild", "guild")
        records.apply(root, [], {}, turn_file=True)   # a later turn committed: the writer's late reply is dropped
        assert keep(root, r2, good) == [] and get(root, "Iron Guild")["state"] == "template"
    print("institution ok")


if __name__ == "__main__":
    from rpgtui.power import institution as _i
    _i.check()
