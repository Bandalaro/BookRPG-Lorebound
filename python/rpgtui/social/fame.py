"""Regional fame + infamy (docs/features/reputation-fame.md): REP-04 grown into a map. Faction standing (trade.py) stays
what a FACTION thinks; this is who has HEARD of the hero, place by place.

Deeds code already records are news: every REWARDS.md deed (quests done, dungeons cleared, deed ops, breakthroughs,
trial placements, foes slain) is fame; a failed trial (TRIALS.md) is infamy; the AI's {op: renown, what, sign, tier?}
adds a public story deed code can't see (a crime, a public shame, a song). Code stamps each deed with the hero's place +
the clock when it first sees it; the deed's weight then spreads down the place tree at ripple's news speed (keep% per
step, wider with a title), and fades slowly with age (never below its tier's floor). Recognition: an NPC at a place
where the hero's fame / infamy is high knows them (seeded per NPC) -> a reaction hint, a bounded presence shift for
situation, a price hint; a rival / challenger notice at high fame. Fame never blocks anything: it is notice.

Truth = fame_deed / fame_rival in game.db; FAME.md is their .md copy (+ a regions snapshot). Tuning + text:
data/fame.json. Twin: rust/src/social/fame.rs (data/fame_vectors.json). Self-check: `python -m rpgtui.social.fame` (--regen).

  sync(root)                        pick up new deeds (REWARDS.md / TRIALS.md) + roll the rival hook; idempotent
  scores(root, place) -> (fame, infamy)
  recognition(root, place, npc)     {place, fame, infamy, kind, tier, score, recognised, hint, presence, fear, price_pct}
  presence(root, place, npc, term)  the bounded shift for one check term (-1 easier .. +1 harder)
  situation_mod(root, check)        a situation.assess-style mod {key, shift, why, play} or None (integration hook)
  renown(root, p)                   the AI's renown op -> {note} | {error}
  facts_lines(root) / view_lines(root)
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from ..power import ascend
from ..core import clock, records
from ..games import diceledger
from . import ghost
from ..items import loot
from ..world import ripple, world
from ..core.store import is_save

D = json.loads((Path(__file__).parent.parent / "data" / "fame.json").read_text(encoding="utf-8"))
T = D["text"]
VEC = Path(__file__).parent.parent / "data" / "fame_vectors.json"
TIERS = [n for _, n in D["tiers"]]
DCOLS = ("deed", "what", "tier", "sign", "place", "at", "src")
RCOLS = ("period", "place", "at", "kind")
SQL = ("CREATE TABLE IF NOT EXISTS fame_deed (deed TEXT PRIMARY KEY, what TEXT, tier TEXT, sign INTEGER, place TEXT, "
       "at INTEGER, src TEXT)",
       "CREATE TABLE IF NOT EXISTS fame_rival (period INTEGER PRIMARY KEY, place TEXT, at INTEGER, kind TEXT)")
MIRROR = (("fame_deed", "doc_deeds", DCOLS, (3, 5), "at, deed"), ("fame_rival", "doc_rivals", RCOLS, (0, 2), "period"))


def _fill(s: str, v: dict) -> str:
    for k, x in v.items():
        s = s.replace("{" + k + "}", str(x))
    return s


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:40] or "deed"


# ---------------------------------------------------------------- pure (the parity vectors)

def fnv(s: str) -> int:
    """FNV-1a 32 over the UTF-8 bytes: the per-NPC / per-period seed (twin: rust fame::fnv)."""
    h = 0x811C9DC5
    for b in s.encode("utf-8"):
        h = ((h ^ b) * 0x01000193) & 0xFFFFFFFF
    return h


def tier_of(n: int) -> str:
    return [t for at, t in D["tiers"] if n >= at][-1]


def weight(tier: str, steps: int, age: int, travel: int, day: int, keep: int) -> int:
    """One deed's weight at a place `steps` away, `age` minutes after it: 0 until the news arrives (steps x travel),
    then pts x keep% per step, x the slow fade (decay_pct per whole month, never below the tier's floor_pct)."""
    if tier not in D["pts"] or age < 0 or age < steps * travel:
        return 0
    v = D["pts"][tier]
    for _ in range(steps):
        v = v * keep // 100
    months = age // (D["month_days"] * max(1, day))
    return v * max(D["floor_pct"][tier], 100 - D["decay_pct"] * months) // 100


def recognises(npc: str, place: str, tier: str) -> bool:
    return fnv(f"{npc.lower()}|{place}") % 100 < D["chance"][tier]


def _ti(t: str) -> int:
    return TIERS.index(t) if t in TIERS else 0


def shift_for(kind: str, tier: str, recognised: bool, term: str) -> int:
    """Pure: a check term -> the presence shift (+ = harder). Social: fame -1 / infamy +1; intimidation: infamy -1."""
    if not recognised or _ti(tier) < _ti(D["presence_min"]):
        return 0
    words = set(re.findall(r"[a-z]+", term.lower()))
    c = D["presence_cap"]
    if words & set(D["fear_words"]):
        return -c if kind == "infamy" else 0
    if words & set(D["presence_words"]):
        return -c if kind == "fame" else c
    return 0


# ---------------------------------------------------------------- the tables + FAME.md

def ensure_schema(con) -> None:
    """The fame tables; from FAME.md when the save was imported, else (an old save) the deeds already in REWARDS.md /
    TRIALS.md are baselined at sign 0: old saves start with no fame."""
    if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='fame_deed'").fetchone():
        return
    for s in SQL:
        con.execute(s)
    r = con.execute("SELECT body FROM doc WHERE path=?", (D["doc"],)).fetchone()
    if r:
        table = None
        for line in bytes(r[0]).decode("utf-8", errors="replace").split("\n"):
            if line.startswith("## "):
                table = next((m for m in MIRROR if line.strip() == D[m[1]].strip().split("\n")[0]), None)
            c = [x.strip() for x in line.strip().strip("|").split("|")]
            if not (table and line.startswith("|") and len(c) == len(table[2])) or c[0] == table[2][0] or \
                    set("".join(c)) <= set("-: "):
                continue
            if all(c[i].lstrip("-").isdigit() for i in table[3]):
                con.execute(f"INSERT OR REPLACE INTO {table[0]}({', '.join(table[2])}) VALUES ({', '.join('?' * len(c))})",
                            [int(x) if i in table[3] else x for i, x in enumerate(c)])
        return
    for rel, key in ((D["rewards_file"], "deed"), (D["trials_file"], "trial")):
        for row in ascend.table_rows(_doc_text(con, rel), {key, "state"}):
            con.execute("INSERT OR IGNORE INTO fame_deed VALUES (?,?,'',0,'',0,'old')",
                        (row[key] + (":failed" if key == "trial" else ""), row.get("what", "")))


def _doc_text(con, rel: str) -> str:
    r = con.execute("SELECT body FROM doc WHERE path=?", (rel,)).fetchone()
    return bytes(r[0]).decode("utf-8", errors="replace").replace("\r\n", "\n") if r else ""


def _q(root, sql: str, args=()) -> list:
    if not is_save(root):
        return []
    with root.save.tx():
        ensure_schema(root.save.con)
        return root.save.con.execute(sql, args).fetchall()


def _x(root, stmts: list) -> None:
    """Run [(sql, args)] in one transaction, then rewrite FAME.md (the tables + the regions snapshot, read between)."""
    with root.save.tx():
        ensure_schema(root.save.con)
        for q, a in stmts:
            root.save.con.execute(q, a)
    snap = regions(root)
    date = clock.render(clock.now(root), clock.calendar(root))
    cell = lambda x: "" if x is None else " ".join(str(x).split()).replace("|", "/")   # noqa: E731
    with root.save.tx():
        out = D["doc_head"]
        for t, head, cols, _, order in MIRROR:
            out += D[head] + "".join("| " + " | ".join(cell(x) for x in r) + " |\n"
                                     for r in root.save.con.execute(f"SELECT {', '.join(cols)} FROM {t} ORDER BY {order}"))
        out += _fill(D["doc_regions"], {"date": date}) + "".join(
            f"| {cell(r['name'])} | {r['fame']} | {r['fame_tier']} | {r['infamy']} | {r['infamy_tier']} |\n" for r in snap)
        root.save.put(D["doc"], out)


# ---------------------------------------------------------------- scores

def _here(root) -> str:
    """The hero's settlement (or the nearest known place)."""
    ch = ghost.here_chain(root)
    return ch[-1] if ch else ""


def _ctx(root) -> dict:
    save = root.save
    cal = clock.calendar(root)
    return {"now": clock.now(root), "day": clock.day_minutes(cal), "cal": cal,
            "travel": ripple.D["news_speed"].get(save.meta("world_era") or "", ripple.D["news_default"]),
            "keep": D["title_keep"] if loot.titles_of(root) else D["step_keep"]}


def _deeds(root) -> list[tuple]:
    return [tuple(r) for r in _q(root, "SELECT deed, what, tier, sign, place, at, src FROM fame_deed WHERE sign != 0 "
                                       "ORDER BY at, deed")]


def scores(root, place: str, ctx: dict | None = None, deeds: list | None = None) -> tuple[int, int]:
    """(fame, infamy) at a place now, each capped."""
    if not is_save(root):
        return 0, 0
    c = ctx or _ctx(root)
    got = [0, 0]
    for _, _, tier, sign, src_place, at, _ in (deeds if deeds is not None else _deeds(root)):
        steps = ripple.distance(root.save, src_place, place)
        got[sign < 0] += weight(tier, steps, c["now"] - at, c["travel"], c["day"], D["step_keep"] if sign < 0 else c["keep"])
    return min(D["cap"], got[0]), min(D["cap"], got[1])


def regions(root) -> list[dict]:
    """Settlements / domains / realms where the hero is heard of, loudest first (view_max)."""
    deeds = _deeds(root)
    if not deeds:
        return []
    c, out = _ctx(root), []
    for pid, name in _q(root, "SELECT id, name FROM place WHERE level IN ('settlement', 'domain', 'realm') ORDER BY id"):
        f, i = scores(root, pid, c, deeds)
        if f or i:
            out.append({"id": pid, "name": name or pid, "fame": f, "infamy": i, "fame_tier": tier_of(f),
                        "infamy_tier": tier_of(i)})
    return sorted(out, key=lambda r: (-max(r["fame"], r["infamy"]), r["id"]))[:D["view_max"]]


# ---------------------------------------------------------------- sync (deeds code already recorded) + rival hook

def sync(root) -> int:
    """New REWARDS.md deeds (fame) + failed trials (infamy) -> fame_deed rows stamped here + now; then the rival roll.
    -> rows added. Idempotent."""
    if not is_save(root):
        return 0
    seen = {r[0] for r in _q(root, "SELECT deed FROM fame_deed")}
    here, now, stmts = _here(root), clock.now(root), []
    for r in ascend.table_rows(ascend._read(root, D["rewards_file"]), {"deed", "tier", "state"}):
        if r["deed"] not in seen and r["tier"] in D["pts"]:
            seen.add(r["deed"])
            stmts.append((r["deed"], r.get("what", ""), r["tier"], 1, "deed"))
    for r in ascend.table_rows(ascend._read(root, D["trials_file"]), {"trial", "state"}):
        k = r["trial"] + ":failed"
        if r["state"] == "failed" and k not in seen:
            seen.add(k)
            stmts.append((k, _fill(T["failed_trial"], {"institution": r.get("institution", "")}), "minor", -1, "trial"))
    ins = "INSERT OR IGNORE INTO fame_deed(deed, what, tier, sign, place, at, src) VALUES (?,?,?,?,?,?,?)"
    todo = [(ins, (k, records._clean(w)[:D["what_max"]], t, s, here, now, src)) for k, w, t, s, src in stmts]
    rv = _rival_row(root, here, now)
    if rv:
        todo.append(("INSERT OR IGNORE INTO fame_rival(period, place, at, kind) VALUES (?,?,?,?)", rv))
    if todo:
        _x(root, todo)
    return len(stmts)


def _rival_row(root, here: str, now: int) -> tuple | None:
    if not here:
        return None
    day = clock.day_minutes(clock.calendar(root))
    period = now // (D["rival_days"] * day)
    if _q(root, "SELECT 1 FROM fame_rival WHERE period=?", (period,)):
        return None
    f, i = scores(root, here)
    kind, n = ("fame", f) if f >= i else ("infamy", i)
    t = tier_of(n)
    if _ti(t) < _ti(D["rival_min"]) or fnv(f"{diceledger.seed_of(root)}|{period}") % 100 >= D["rival_chance"].get(t, 0):
        return None
    return period, here, now, kind


def rival(root) -> dict | None:
    """The rival notice still showing (rival_show_days after it was drawn), else None."""
    if not is_save(root):
        return None
    day = clock.day_minutes(clock.calendar(root))
    r = _q(root, "SELECT place, at, kind FROM fame_rival WHERE at > ? ORDER BY period DESC LIMIT 1",
           (clock.now(root) - D["rival_show_days"] * day,))
    return {"place": r[0][0], "at": r[0][1], "kind": r[0][2]} if r else None


# ---------------------------------------------------------------- recognition + presence

def _name(root, pid: str) -> str:
    r = world._row(root.save, pid) if pid and is_save(root) else None
    return (r or {}).get("name") or pid or "-"


def recognition(root, place: str = "", npc: str = "") -> dict:
    """At `place` (default the hero's settlement): which score dominates, its tier, whether `npc` recognises the hero
    (no npc = the crowd: chance >= 50), the reaction hint, the presence / fear shift and the price hint (percent)."""
    place = (world.find(root.save, place) or place) if place and is_save(root) else _here(root)
    f, i = scores(root, place)
    kind, n = ("fame", f) if f >= i else ("infamy", i)
    t = tier_of(n)
    rec = recognises(npc, place, t) if npc else D["chance"][t] >= 50
    pm = _ti(t) >= _ti(D["price_min"]) and rec
    return {"place": place, "fame": f, "infamy": i, "kind": kind, "tier": t, "score": n, "recognised": rec,
            "hint": T["hint"][kind][t], "presence": shift_for(kind, t, rec, "persuade"),
            "fear": shift_for(kind, t, rec, "intimidate"),
            "price_pct": (-D["price_pct"] if kind == "fame" else D["price_pct"]) if pm else 0}


def presence(root, place: str, npc: str, term: str) -> int:
    r = recognition(root, place, npc)
    return shift_for(r["kind"], r["tier"], r["recognised"], term)


def situation_mod(root, check: dict) -> dict | None:
    """INTEGRATION HOOK for situation.assess (not wired here): a hero check opposed by / aimed at an NPC who recognises
    the hero -> {key: 'fame', shift, why, play} inside situation's cap family; None = nothing."""
    from . import situation
    npc = str(check.get("opposed_by") or check.get("npc") or "").strip()
    if not is_save(root) or not npc:
        return None
    r = recognition(root, "", situation._key(npc))
    terms = " ".join(situation.skill_terms(str(check.get("capability_from", ""))))
    s = shift_for(r["kind"], r["tier"], r["recognised"], terms)
    if not s:
        return None
    v = {"name": situation.name_of(situation._key(npc)), "tier": r["tier"], "n": f"{s:+d}"}
    return {"key": "fame", "shift": s, "why": _fill(T["why_" + r["kind"]], v), "play": _fill(T["play_" + r["kind"]], v)}


# ---------------------------------------------------------------- the renown op

def renown(root, p) -> dict:
    """The AI's {op: renown, what, sign 1|-1, tier?: minor|major|epic, region?}: a public story deed code can't see."""
    if not is_save(root):
        return {"error": T["err_db"]}
    p = p if isinstance(p, dict) else {}
    what = records._clean(str(p.get("what") or ""))[:D["what_max"]]
    if not what:
        return {"error": T["err_what"]}
    sign = p.get("sign", 1)
    if isinstance(sign, bool) or sign not in (1, -1):
        return {"error": T["err_sign"]}
    tier = str(p.get("tier") or "minor").strip().lower()
    if tier not in D["renown_tiers"]:
        return {"error": _fill(T["err_tier"], {"tiers": ", ".join(D["renown_tiers"])})}
    key = f"renown:{_slug(what)}"
    if _q(root, "SELECT 1 FROM fame_deed WHERE deed=?", (key,)):
        return {"error": _fill(T["err_dup"], {"what": what})}
    now = clock.now(root)
    day = clock.day_minutes(clock.calendar(root))
    if len(_q(root, "SELECT 1 FROM fame_deed WHERE src='renown' AND at >= ?", (now - now % day,))) >= D["renown_day_max"]:
        return {"error": _fill(T["err_day"], {"n": D["renown_day_max"]})}
    reg = str(p.get("region") or "").strip()
    place = (world.find(root.save, reg) if reg else "") or _here(root)
    _x(root, [("INSERT INTO fame_deed(deed, what, tier, sign, place, at, src) VALUES (?,?,?,?,?,?,?)",
               (key, what, tier, sign, place, now, "renown"))])
    return {"note": _fill(T["renown_note"], {"what": what, "sign": T["fame_word"] if sign > 0 else T["infamy_word"],
                                             "tier": tier, "place": _name(root, place)})}


# ---------------------------------------------------------------- what the GM + the hero see

def facts_lines(root) -> str:
    """CODE FACTS: fame / infamy where the hero stands + who recognises them, a rival notice, the renown op hint."""
    if not is_save(root):
        return ""
    sync(root)
    out = []
    here = _here(root)
    if here:
        r = recognition(root, here)
        if r["fame"] or r["infamy"]:
            inf = _fill(T["fact_infamy"], {"tier": tier_of(r["infamy"]), "n": r["infamy"]}) if tier_of(r["infamy"]) != TIERS[0] else ""
            out.append(_fill(T["fact_here"], {"place": _name(root, here), "fame": tier_of(r["fame"]), "n": r["fame"],
                                              "infamy": inf, "who": r["hint"]})
                       + (T["fact_title"] if r["kind"] == "fame" and loot.titles_of(root) else ""))
    rv = rival(root)
    if rv:
        out.append(_fill(T["rival"], {"kind": T[rv["kind"] + "_word"], "place": _name(root, rv["place"])}))
    return "\n".join(out + [T["fact_op"]])


def view_lines(root) -> list[list[str]]:
    """The /standing tab block (views journal rows [style, text]): fame / infamy by region, the deeds, a rival."""
    if not is_save(root):
        return []
    sync(root)
    out = [["h", T["view_head"]]]
    rs = regions(root)
    out += [["t", "   " + _fill(T["view_row"], {"place": r["name"], "fame": r["fame_tier"], "fn": r["fame"],
                                                 "infamy": r["infamy_tier"], "inn": r["infamy"]})] for r in rs] \
        or [["m", T["view_none"]]]
    ds = _deeds(root)
    if ds:
        cal = clock.calendar(root)
        out += [["", ""], ["h", _fill(T["view_deeds"], {"n": len(ds)})]]
        out += [["t", "   " + _fill(T["view_deed"], {"sign": "+" if s > 0 else "-", "what": w, "tier": t,
                                                     "place": _name(root, p), "when": clock.render(at, cal)})]
                for _, w, t, s, p, at, _ in ds[-D["view_max"]:]]
    rv = rival(root)
    if rv:
        out.append(["n", "◆ " + _fill(T["view_rival"], {"kind": T[rv["kind"] + "_word"], "place": _name(root, rv["place"])})])
    return out


# ---------------------------------------------------------------- self-check (parity vectors)

def _scenario(v: dict) -> dict:
    """The ripple test world: an old REWARDS row (baselined 0); a legendary deed at Fenwick spreads to Greyhold once the
    news arrives; a failed trial = infamy; renown ops (crime / refusals / the day cap); a title widens; time fades it;
    recognition + presence + the rival notice; FAME.md re-import."""
    from ..core import store
    sc, got = v["scenario"], {}
    with store.tempdir() as d:
        save = store.Save.open(Path(d) / "vale")
        root = save.root
        assert world.store_world(save, v["world"]) == []
        save.set_meta("world_era", "medieval")
        for name, text in sc["files"].items():
            (root / name).write_text(text, encoding="utf-8")
        clock.set_now(root, sc["t0"])
        got["baseline"] = sync(root)
        (root / "REWARDS.md").write_text(sc["rewards"], encoding="utf-8")
        got["sync"] = sync(root)
        got["sync_again"] = sync(root)
        got["here"] = scores(root, "village:fenwick")
        got["greyhold_now"] = scores(root, "city:greyhold")
        clock.set_now(root, sc["t0"] + sc["step"])
        got["greyhold_later"] = scores(root, "city:greyhold")
        (root / "TRIALS.md").write_text(sc["trials"], encoding="utf-8")
        got["trial_sync"] = sync(root)
        got["renown"] = [renown(root, p) for p in sc["renown"]]
        got["recognition"] = [recognition(root, pl, n) for pl, n in sc["recognise"]]
        got["presence"] = [presence(root, pl, n, t) for pl, n, t in sc["presence"]]
        got["mod"] = situation_mod(root, sc["check"])
        (root / "TITLES.md").write_text(sc["titles"].replace("{hero}", loot.hero(root)), encoding="utf-8")
        got["titled"] = scores(root, "country:valdmark")
        got["facts"] = facts_lines(root)
        got["rival"] = rival(root)
        got["view"] = view_lines(root)
        got["rivals"] = []
        for k in range(sc["weeks"]):   # one roll per rival_days period while famous here
            clock.set_now(root, sc["t0"] + sc["step"] + k * D["rival_days"] * 1440)
            sync(root)
            got["rivals"].append(rival(root))
        clock.set_now(root, sc["t0"] + sc["late"])
        got["faded"] = scores(root, "village:fenwick")
        got["doc"] = save.get(D["doc"]).decode("utf-8")
        rows = _q(root, "SELECT * FROM fame_deed ORDER BY deed")
        with save.tx():
            save.con.execute("DROP TABLE fame_deed")
            save.con.execute("DROP TABLE fame_rival")
        got["reimport"] = _q(root, "SELECT * FROM fame_deed ORDER BY deed") == rows
    return json.loads(json.dumps(got))


def check(regen: bool = False) -> None:
    assert fnv("") == 0x811C9DC5 and fnv("a") == 0xE40C292C
    assert tier_of(0) == "unknown" and tier_of(35) == "famous" and tier_of(100) == "legendary"
    assert weight("legendary", 0, 0, 1440, 1440, 55) == 60 and weight("legendary", 2, 1439, 720, 1440, 55) == 0
    assert weight("minor", 0, 30 * 1440 * 40, 1, 1440, 55) == 0 and weight("legendary", 0, 30 * 1440 * 40, 1, 1440, 55) == 36
    assert shift_for("fame", "famous", True, "persuasion") == -1 and shift_for("infamy", "known", True, "haggling") == 1
    assert shift_for("infamy", "famous", True, "intimidation") == -1 and shift_for("fame", "famous", False, "persuade") == 0
    assert shift_for("fame", "whispered", True, "persuade") == 0 and shift_for("fame", "legendary", True, "stealth") == 0
    v = json.loads(VEC.read_text(encoding="utf-8"))
    pure = (("weight", lambda c: weight(*c[:6])), ("tier_of", lambda c: tier_of(c[0])), ("fnv", lambda c: fnv(c[0])),
            ("recognises", lambda c: recognises(c[0], c[1], c[2])), ("shift_for", lambda c: shift_for(*c[:4])))
    for k, fn in pure:
        for c in v[k]:
            if regen:
                c[-1] = fn(c)
            assert fn(c) == c[-1], (k, c, fn(c))
    got = _scenario(v)
    if regen:
        v["want"] = got
        VEC.write_text(json.dumps(v, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print("fame vectors regenerated")
        return
    for k, w in v["want"].items():
        assert got[k] == w, (k, got[k], w)
    # invariants: old deeds count 0, news takes time, infamy is separate, renown is capped, fame fades but legends stay
    assert got["baseline"] == 0 and got["sync"] >= 1 and got["sync_again"] == 0
    assert got["here"][0] > 0 and got["greyhold_now"] == [0, 0] and got["greyhold_later"][0] > 0
    assert got["trial_sync"] == 1 and any("error" in r for r in got["renown"]) and any("note" in r for r in got["renown"])
    assert 0 < got["faded"][0] < got["here"][0] and got["reimport"]
    assert all(-D["presence_cap"] <= x <= D["presence_cap"] for x in got["presence"])
    print(f"fame check ok ({sum(len(v[k]) for k, _ in pure)} pure cases + scenario)")


if __name__ == "__main__":
    from rpgtui.social import fame as _f   # one module instance (store.VPath identity)
    _f.check("--regen" in sys.argv)
