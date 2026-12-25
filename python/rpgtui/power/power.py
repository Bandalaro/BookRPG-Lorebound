"""power.py — POWER PROFILES + POOLS (docs/features/power-profiles.md; power-system.md §1-2). Twin: rust/src/power/power.rs;
both read data/power_profiles.json and are pinned by data/power_vectors.json.

A profile says, per genre lens, which bars a hero has and what they are FOR (pool roles vital / power / stamina /
strain), how high the world's power reaches (ceiling tier; skillatoms.ceiling is the source unless the lens overrides
it), which world attribute words feed the six roles, and short word lists later phases use (ladder, tests, learning,
finds). Unknown / future genres get a DERIVED profile. Old saves: no new state, numbers unchanged.

  profile_for(text)                       -> profile dict (lens id, genre text, pantheon id, or derived)
  profile_of(root)                        -> profile_for(CAMPAIGN.md genre_lens + genre) + the campaign's stored
                                             overrides (CAMPAIGN.md `power_profile`, `role_map`)
  override(profile, cell) / parse_roles(cell) -> the per-campaign override + role map read from their CAMPAIGN cells
  stamp(root)                             -> once at genesis: store power_profile + role_map in CAMPAIGN.md
  skill_success(root, check)              -> a tagged skill's roles lift a hero check's capability (skillatoms.success)
  role_of(word, words=None, profile=None) -> [roles] the world word feeds (few attributes -> one word, several roles)
  pool_role(track, profile=None)          -> 'vital' | 'power' | 'stamina' | 'strain' | ''
  pool_for_atoms(roles, profile, tier='mundane', tracks=None) -> {pool, word}  (the skill cost seam for skillfx)
  facts_lines(root)                       -> the CODE FACTS POWER line

Check: python -m rpgtui.power.power          (--regen rewrites the expected values in the vectors)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from . import skillatoms
from .skillatoms import _key as key
from ..core.store import P   # a save root may be a VPath (game.db): Path() would drop it

DATA = Path(__file__).parent.parent / "data"
D = json.loads((DATA / "power_profiles.json").read_text(encoding="utf-8"))
L, T, TIERS = D["lenses"], D["text"], D["tiers"]


def _build(lens: str, e: dict) -> dict:
    return {"lens": lens, "derived": False, "power": e.get("power") or skillatoms.ceiling(lens),
            "roles": dict(e.get("roles", {})), "pools": {**D["defaults"]["pools"], **e.get("pools", {})},
            "ladder": list(e.get("ladder", [])), "tests": list(e.get("tests", [])),
            "learning": list(e.get("learning", [])), "finds": list(e.get("finds", []))}


def profile_for(text) -> dict:
    """A lens id / pantheon id / typed genre -> its profile. Nothing known -> DERIVED: tier from skillatoms.ceiling,
    pools health / stamina / a keyword power word (or none), every list empty."""
    t = str(text or "")
    k = key(t)
    if k in L:
        return _build(k, L[k])
    if k in D["aliases"]:
        return _build(D["aliases"][k], L[D["aliases"][k]])
    from ..art.lpc_words import lens_of
    lens = lens_of(t)
    if lens in L:
        return _build(lens, L[lens])
    hit = next((D["aliases"][w] for w in k.split("-") if w in D["aliases"]), None)
    if hit:
        return _build(hit, L[hit])
    pools = dict(D["defaults"]["pools"])
    pw = next((w for kw, w in D["derive"] if kw in k), None)
    if pw:
        pools["power"] = pw
    return {"lens": "", "derived": True, "power": skillatoms.ceiling(t), "roles": {}, "pools": pools,
            "ladder": [], "tests": [], "learning": [], "finds": []}


def _campaign(root) -> dict:
    from ..core.engine_native import state_map
    return state_map(P(root), "CAMPAIGN.md") if (P(root) / "CAMPAIGN.md").is_file() else {}


def override(p: dict, cell: str) -> dict:
    """A per-campaign override (CAMPAIGN.md `power_profile`, stored once at genesis by stamp, or written by the GM at
    genesis) on a profile: `tier=mythic; power=qi; strain=heat; ladder=A, B, C` (tier = the ceiling; vital / power /
    stamina / strain = pool words, `none` drops a pool; ladder = realm names). Unknown keys / bad tiers are ignored."""
    p = dict(p, pools=dict(p["pools"]), ladder=list(p["ladder"]))
    for part in str(cell or "").split(";"):
        k, sep, v = part.partition("=")
        k, v = k.strip().lower(), " ".join(v.split())
        if not sep or not v:
            continue
        if k == "tier" and v.lower() in TIERS:
            p["power"] = v.lower()
        elif k in D["pool_roles"]:
            if v.lower() in ("none", "-") and k != "vital":
                p["pools"].pop(k, None)
            elif v.lower() not in ("none", "-"):
                p["pools"][k] = v.lower()
        elif k == "ladder":
            p["ladder"] = [x.strip() for x in v.split(",") if x.strip()]
    return p


def parse_roles(cell: str) -> dict:
    """CAMPAIGN.md `role_map` (`force=Might, finesse=Agility, ...`) -> {role: world word}, roles in role order."""
    got = {}
    for part in str(cell or "").split(","):
        k, sep, v = part.partition("=")
        if sep and k.strip().lower() in skillatoms.D["roles"] and v.strip():
            got[k.strip().lower()] = " ".join(v.split())
    return {r: got[r] for r in skillatoms.D["roles"] if r in got}


def profile_of(root) -> dict:
    """The campaign's profile: an exact genre_lens id wins, else the lens + genre text (old saves: derived); then the
    campaign's own stored override (`power_profile`) and role map (`role_map`, read by role_of) from CAMPAIGN.md."""
    c = _campaign(root)
    lens = key(c.get("genre_lens", ""))
    p = profile_for(lens if lens in L else f"{c.get('genre_lens', '')} {c.get('genre', '')}")
    if c.get("power_profile", "").strip():
        p = override(p, c["power_profile"])
    rm = parse_roles(c.get("role_map", ""))
    if rm:
        p["role_map"] = rm
    return p


def fight_stat(root) -> tuple[str, int]:
    """(name, rating) of the attribute the hero fights with: the world's force word, else the best one. For a roll code
    adds itself (backstop.kill_check). Twin: rust power::fight_stat."""
    from ..items import charsheet
    at, roles = charsheet.parse(root)["attributes"], profile_of(root).get("roles") or {}
    a = next((x for x in at if roles.get(x["name"].lower()) == "force"), None) or max(at, key=lambda x: x["rating"], default=None)
    return (a["name"], a["rating"]) if a else ("", 1)


def _cell(p: dict) -> str:
    return "; ".join([f"tier={p['power']}"] + [f"{r}={p['pools'][r]}" for r in D["pool_roles"] if p["pools"].get(r)]
                     + ([f"ladder={', '.join(p['ladder'])}"] if p["ladder"] else []))


def stamp(root) -> list[str]:
    """GENESIS (called when the New Game's CAMPAIGN.md is locked): store the campaign's power profile and its role
    map in CAMPAIGN.md so later data changes never move an existing world. Never overwrites a stored row (the GM may
    have written its own override); the role map waits until CHARACTER.md has attributes. -> the rows written."""
    from ..items import charsheet
    from ..core import tools
    root = P(root)
    f = root / "CAMPAIGN.md"
    if not f.is_file():
        return []
    c, text, done = _campaign(root), f.read_text(encoding="utf-8"), []
    if not c.get("power_profile", "").strip():
        text = tools.patch_row(text, "power_profile", _cell(profile_of(root)))
        done.append("power_profile")
    names = [a["name"] for a in charsheet.parse(root)["attributes"]] if (root / "CHARACTER.md").is_file() else []
    if not c.get("role_map", "").strip() and names:
        pf = profile_of(root)
        m = {r: n for n in names for r in role_of(n, names, pf)}
        text = tools.patch_row(text, "role_map", ", ".join(f"{r}={m[r]}" for r in skillatoms.D["roles"] if r in m))
        done.append("role_map")
    if done:
        f.write_text(text, encoding="utf-8")
    return done


def skill_success(root, check: dict) -> tuple[int, str]:
    """skillatoms.success on the check path: a hero check whose capability_from names a TAGGED hero skill is fought
    at least at success(its atoms, the hero's role attributes) + the skill's rank (attributes drive success, never
    size; primary + half the secondary, capped). -> (capability to use, a Scene Writer line or ''). Raises only:
    the AI's own higher number stands. ponytail: the first tagged skill named wins."""
    from . import ascend, skillfx   # lazy: ascend imports power
    from ..social import situation
    cap = int(check.get("capability", 0) or 0)
    for t in situation.skill_terms(str(check.get("capability_from", ""))):
        k = skillfx.kind_of(root, t)
        if k["sid"] and k["atoms"]:
            n = skillatoms.success(k["atoms"], ascend.attrs(root, profile_of(root))) + int(k["rank"])
            if n > cap:
                return n, T["success"].replace("{skill}", k["name"]).replace("{roles}", "+".join(
                    skillatoms.roles(k["atoms"]))).replace("{n}", str(n)).replace("{was}", str(cap))
            return cap, ""
    return cap, ""


def role_of(word: str, words=None, profile: dict | None = None) -> list[str]:
    """The roles a world attribute word feeds, given all the world's words (default: just this one). The profile's
    genre words are read as their role's canonical word, then skillatoms.role_map does the mapping and fallbacks."""
    ws = [w for w in (words if isinstance(words, list) else []) if isinstance(w, str)]
    if word not in ws:
        ws.append(word)
    rm = (profile or {}).get("role_map") or {}
    if rm:   # the campaign's stored map (genesis) decides
        return [r for r in skillatoms.D["roles"] if key(rm.get(r, "")) == key(word)]
    pr = {key(w): r for w, r in ((profile or {}).get("roles") or {}).items()}
    canon = dict(D["role_canon"])
    back, cw = {}, []
    for w in ws:
        c = canon[pr[key(w)]] if key(w) in pr else w
        back.setdefault(c, w)
        cw.append(c)
    m = skillatoms.role_map(cw)
    return [r for r, _ in D["role_canon"] if r in m and back.get(m[r], m[r]) == word]


def pool_role(track: str, profile: dict | None = None) -> str:
    """A track name -> its pool role: the profile's own pool words first (exact), then the shared pool words as
    substrings in pool_roles order (the HUD colour words); '' when nothing matches."""
    n = str(track or "").strip().lower()
    if not n:
        return ""
    for r in D["pool_roles"]:
        w = ((profile or {}).get("pools") or {}).get(r)
        if w and key(w) == key(n):
            return r
    for r in D["pool_roles"]:
        if any(w in n for w in D["pool_words"][r]):
            return r
    return ""


def _magic(atoms, profile: dict) -> bool:
    """A supernatural / mythic world (profile tier >= magic_world): a skill whose element is not a plain tool stuff
    (metal, chance, coin, lore), a healing verb (magic_verbs: heal = restore / regrow; user 2026-11-29) or a
    spirit-role element / form / body atom is a power use (a fire blade or a heal in a fantasy world burns mana).
    Other verbs do not count; mundane / heightened worlds never get here (first aid there = stamina)."""
    wi = TIERS.index(profile.get("power")) if profile.get("power") in TIERS else 0
    if wi < TIERS.index(D["magic_world"]):
        return False
    at = [a for a in (atoms or []) if isinstance(a, str)]
    return any(a.startswith("element:") and a[8:] not in D["tool_elements"] for a in at) or any(
        a.startswith("verb:") and a[5:] in D["magic_verbs"] for a in at) or any(
        a.partition(":")[0] in ("element", "form", "body") and skillatoms.roles([a]) == ["spirit"] for a in at)


def pool_for_atoms(roles, profile: dict, tier: str = "mundane", tracks=None, atoms=None) -> dict:
    """THE SKILL COST SEAM (skillfx pays the envelope cost[rank] from this pool). roles = skillatoms.roles(atoms)
    (primary first), tier = skillatoms.power(atoms). power pool when the profile has one AND (the skill is above
    mundane, or its primary role is spirit, or mind / presence in a mundane / heightened world: nerve, composure);
    else stamina. tracks (the hero's track names) given -> word = the hero's track of that role, a missing power
    track falls back to stamina, no stamina track either -> word 'fatigue' (needs.py: today's fatigue cost)."""
    rs = [r for r in (roles or []) if isinstance(r, str)]
    p = rs[0] if rs else ""
    pools = profile.get("pools") or {}
    ti = TIERS.index(tier) if tier in TIERS else 0
    wi = TIERS.index(profile.get("power")) if profile.get("power") in TIERS else 0
    # healing outside a magic world is first aid: stamina, even though heal is a spirit-role verb (user 2026-11-29)
    aid = wi < TIERS.index(D["magic_world"]) and any(
        isinstance(a, str) and a.startswith("verb:") and a[5:] in D["magic_verbs"] for a in (atoms or []))
    want = "power" if pools.get("power") and not aid and (
        ti > 0 or p == "spirit" or (p in ("mind", "presence") and wi <= 1) or _magic(atoms, profile)) else "stamina"
    if tracks is None:
        return {"pool": want, "word": pools.get(want, "")}
    names = [t for t in tracks if isinstance(t, str)]
    hit = next((t for t in names if pool_role(t, profile) == want), "")
    if not hit and want == "power":
        want = "stamina"
        hit = next((t for t in names if pool_role(t, profile) == want), "")
    return {"pool": want, "word": hit or D["defaults"]["stamina_fallback"]}


def _tracks(root, maxes: dict | None = None) -> list[str]:
    from ..core.engine_native import state_map
    from ..ui.hud import parse_tracks
    st = state_map(P(root)) if (P(root) / "STATE.md").is_file() else {}
    ts = [t for t in parse_tracks(st.get("tracks", ""), _campaign(root).get("tracks", "")) if t.value is not None]
    if maxes is not None:
        maxes.update({t.name: int(t.max) for t in ts if t.max})
    return [t.name for t in ts]


def fact(profile: dict, tracks: list[str], maxes: dict | None = None) -> str:
    """The POWER line: the hero's bars with their roles (no bars yet -> the profile's words) + who pays a skill.
    maxes {track: max} (facts_lines) shows each bar's max (it grows per realm: ascend.py)."""
    mx = maxes or {}
    ps = [(t, pool_role(t, profile)) for t in tracks]
    ps = [x for x in ps if x[1]] or [(profile["pools"][r], r) for r in D["pool_roles"] if r in profile["pools"]]
    pools = ", ".join(T["pool_max" if w in mx else "pool"].replace("{word}", w).replace("{role}", r)
                      .replace("{max}", str(mx.get(w, ""))) for w, r in ps) or T["none"]
    pay = lambda r: pool_for_atoms([r], profile, "mundane", tracks or None)["word"] or T["none"]
    return (T["fact"].replace("{lens}", profile["lens"] or "derived").replace("{tier}", profile["power"])
            .replace("{pools}", pools).replace("{body}", pay("force")).replace("{spirit}", pay("spirit")))


def facts_lines(root) -> str:
    """clock.FACTS provider (registered in engine.py): one POWER line once a save has STATE.md."""
    if not (P(root) / "STATE.md").is_file():
        return ""
    mx = {}
    return fact(profile_of(root), _tracks(root, mx), mx)


# ---------------------------------------------------------------- vectors + self-check

VECTORS = DATA / "power_vectors.json"
SAVE_FIXTURE = {"CAMPAIGN.md": "# CAMPAIGN\n| field | value |\n|---|---|\n| genre | wuxia |\n| genre_lens | wuxia |\n",
                "STATE.md": "# STATE\n| field | value |\n|---|---|\n| character_id | lin |\n| tracks | health=10/10, qi=8/8 |\n"}


def call(fn: str, a: dict):
    if fn == "profile":
        return profile_for(a["text"])
    if fn == "role_of":
        return role_of(a["word"], a.get("words"), profile_for(a["lens"]) if "lens" in a else None)
    if fn == "pool_role":
        return pool_role(a["track"], profile_for(a["lens"]) if "lens" in a else None)
    if fn == "pool_for_atoms":
        return pool_for_atoms(a["roles"], profile_for(a["lens"]), a.get("tier", "mundane"), a.get("tracks"), a.get("atoms"))
    if fn == "fact":
        return fact(profile_for(a["lens"]), a["tracks"], a.get("maxes"))
    if fn == "override":
        return override(profile_for(a["lens"]), a["cell"])
    if fn == "role_map":   # the stored genesis map decides role_of
        rm = parse_roles(a["cell"])
        return {"map": rm, "roles": role_of(a["word"], a.get("words"), dict(profile_for(a["lens"]), role_map=rm))}
    raise ValueError(fn)


def _check_data() -> None:
    lenses = {p.stem for p in (Path(__file__).parent.parent / "skill" / "rpg-engine" / "references" / "genre-lenses").glob("*.md")}
    assert set(L) == lenses - {"README"}, (sorted(lenses - {"README"} - set(L)), sorted(set(L) - lenses))
    assert TIERS == skillatoms.D["powers"] and set(D["pool_roles"]) == set(D["pool_words"])
    assert [r for r, _ in D["role_canon"]] == skillatoms.D["roles"]
    assert all(w in skillatoms.D["role_words"][r] for r, w in D["role_canon"])
    assert all(v in L for v in D["aliases"].values())
    for k, e in L.items():
        assert e.get("power", "mundane") in TIERS and set(e.get("pools", {})) <= set(D["pool_roles"]), k
        assert all(r in skillatoms.D["roles"] for r in e.get("roles", {}).values()), k
        assert e.get("power") != skillatoms.ceiling(k), f"{k}: power override equals skillatoms.ceiling, drop it"
        for r, w in _build(k, e)["pools"].items():
            assert pool_role(w) == r, (k, r, w)   # every profile word is a shared word too (HUD colours it)


GENESIS_FIXTURE = {
    "CAMPAIGN.md": "# CAMPAIGN\n| field | value |\n|---|---|\n| genre | wuxia |\n| genre_lens | wuxia |\n| locked | true |\n",
    "CHARACTER.md": "# CHARACTER - Lin\n\n## Attributes\n| attribute | rating | desc |\n|---|---|---|\n"
                    "| Martial might | 3 | |\n| Qi | 2 | |\n| Face | 1 | |\n\n## Skills\n| skill | rating | desc |\n"
                    "|---|---|---|\n| Iron Palm | 2 | |\n",
    "STATE.md": "# STATE\n| field | value |\n|---|---|\n| character_id | lin |\n",
    "SKILLFX.md": "# SKILLFX\n\n## Kinds\n| actor | skill | atoms | kind | line | floor | turn |\n|---|---|---|---|---|---|---|\n"
                  "| lin | iron-palm | verb:harm+delivery:touch+element:spirit | x | y |  |  |\n"}


def _genesis_check() -> None:
    """stamp (genesis) + the stored override / role map + skill_success on a plain folder (rust: power_genesis)."""
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        for f, t in GENESIS_FIXTURE.items():
            (root / f).write_text(t, encoding="utf-8")
        assert stamp(root) == ["power_profile", "role_map"] and stamp(root) == [], "once, never overwritten"
        c = _campaign(root)
        assert c["power_profile"].startswith("tier=supernatural; vital=health; power=qi; stamina=stamina; ladder="), c
        assert c["role_map"] == "force=Martial might, finesse=Martial might, mind=Qi, spirit=Qi, vigor=Martial might, " \
                                "presence=Face", c["role_map"]
        (root / "CAMPAIGN.md").write_text(GENESIS_FIXTURE["CAMPAIGN.md"] + "| power_profile | tier=mythic; power=none; "
                                          "strain=heat |\n| role_map | force=Qi, presence=Face |\n", encoding="utf-8")
        p = profile_of(root)
        assert p["power"] == "mythic" and "power" not in p["pools"] and p["pools"]["strain"] == "heat" and p["ladder"]
        assert role_of("Qi", None, p) == ["force"] and role_of("Martial might", None, p) == []
        # success on checks: Iron Palm roles force+spirit; the stored map gives force=Qi 2, spirit unmapped 0 -> 2, + rank 2
        n, why = skill_success(root, {"capability": 1, "capability_from": "Qi + Iron Palm"})
        assert (n, why) == (4, "Iron Palm succeeds on force+spirit: capability 1 -> 4 (code)"), (n, why)
        assert skill_success(root, {"capability": 7, "capability_from": "Iron Palm"}) == (7, "")
        assert skill_success(root, {"capability": 2, "capability_from": "Face"}) == (2, "")


def demo(regen: bool = False) -> None:
    _check_data()
    w = profile_for("wuxia")
    assert w["pools"] == {"vital": "health", "stamina": "stamina", "power": "qi"} and len(w["ladder"]) == 9
    assert profile_for("norse")["lens"] == "mythic" and profile_for("a norse saga")["lens"] == "mythic"
    assert profile_for("Legal Drama")["lens"] == "legal-drama" and profile_for("josei")["power"] == "mundane"
    d = profile_for("ninja village drama")
    assert d["derived"] and d["pools"]["power"] == "chakra" and d["power"] == skillatoms.ceiling("ninja village drama")
    assert profile_for("")["derived"] and "power" not in profile_for("")["pools"]
    # roles: profile genre words, then skillatoms words; few attributes -> one word feeds several roles
    assert role_of("Martial might", ["Martial might", "Qi", "Face"], w) == ["force", "finesse", "vigor"]
    assert role_of("Qi", ["Martial might", "Qi", "Face"], w) == ["mind", "spirit"]
    assert role_of("STR", ["STR", "DEX", "CON", "INT", "WIS", "CHA"]) == ["force"]
    # pools: profile words exact, then the HUD words
    noir = profile_for("noir")
    assert [pool_role(x, noir) for x in ("Health", "Nerve", "Stamina", "Heat", "Cash")] == \
        ["vital", "power", "stamina", "strain", ""]
    # cost seam
    assert pool_for_atoms(["spirit"], w) == {"pool": "power", "word": "qi"}
    assert pool_for_atoms(["force", "spirit"], w) == {"pool": "stamina", "word": "stamina"}
    assert pool_for_atoms(["force"], w, "supernatural") == {"pool": "power", "word": "qi"}
    assert pool_for_atoms(["presence"], noir)["pool"] == "power"
    assert pool_for_atoms(["presence"], profile_for("fantasy"))["pool"] == "stamina", "a bluff never costs mana"
    assert pool_for_atoms(["spirit"], w, "mundane", ["health", "fatigue"]) == {"pool": "stamina", "word": "fatigue"}
    assert pool_for_atoms(["spirit"], w, "mundane", ["health"]) == {"pool": "stamina", "word": "fatigue"}
    assert fact(w, ["health", "qi"]).endswith("skills pay body -> fatigue, spirit -> qi")
    assert "health=vital, qi=power max 16;" in fact(w, ["health", "qi"], {"qi": 16}), "realm growth shows the max"
    vec = json.loads(VECTORS.read_text(encoding="utf-8")) if VECTORS.is_file() else {"cases": []}
    for case in vec["cases"]:
        got = json.loads(json.dumps(call(case["fn"], case["args"]), ensure_ascii=False))
        if regen:
            case["want"] = got
        assert got == case["want"], (case["name"], got)
    if regen:
        VECTORS.write_text(json.dumps(vec, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    # a db-backed save root (a VPath): profile_of / facts_lines read its CAMPAIGN / STATE (rust: power_save_root)
    from ..core import store
    with store.tempdir() as td:
        src = Path(td) / "src"
        src.mkdir()
        for f, t in SAVE_FIXTURE.items():
            (src / f).write_text(t, encoding="utf-8")
        save = store.import_folder(src, Path(td) / "db")
        assert profile_of(save.root)["lens"] == "wuxia" and not profile_of(save.root)["derived"]
        assert "qi=power max 8" in facts_lines(save.root), facts_lines(save.root)
    _genesis_check()
    print(f"power: {len(L)} lens profiles, {len(D['aliases'])} aliases, {len(vec['cases'])} vector cases ok")


if __name__ == "__main__":
    demo("--regen" in sys.argv)
