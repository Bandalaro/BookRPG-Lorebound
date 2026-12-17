"""props.py vs Rust: every prop (variants, sizes, seeds, facings, interact frames, states), every trait at each level
(seen, tell and revealed), scene time / weather, and buildings (kinds, extras, traits, every frame)."""
import sys
from functools import lru_cache

from common import flat, run
import props as P

ALL = list(P.PROPS)


@lru_cache(maxsize=None)
def _render(kind, tags, revealed, scene):
    sc = dict(scene)
    if kind == "building":
        return P.building(list(tags), revealed, sc)
    return P._prop(list(tags), revealed, sc)


def py(j):
    sc = tuple(sorted((k, j[k]) for k in ("time", "weather") if k in j))
    out = _render(j.get("kind", "prop"), tuple(j["tags"]), j.get("revealed", False), sc)
    ims = out["images"]
    im = ims[min(j.get("frame", 0), len(ims) - 1)]
    return len(im[0]), len(im), flat(im)


def frames(kind, tags, revealed=False, **sc):
    out = _render(kind, tuple(tags), revealed, tuple(sorted(sc.items())))
    return [dict(mod="props", kind=kind, tags=list(tags), frame=f, revealed=revealed, **sc) for f in range(len(out["images"]))]


def prop_jobs():
    jobs = []
    for n in ALL:                                                   # every prop, default + 2 seeds, all frames of the first
        jobs += frames("prop", [n])
        for sd in (7, 123):
            jobs.append(dict(mod="props", kind="prop", tags=[n, f"seed:{sd}"]))
        for v in P.PROPS[n][4]:
            jobs.append(dict(mod="props", kind="prop", tags=[n, f"variant:{v}", "seed:3"]))
    for n in ALL[::3]:
        for s in ("tiny", "large", "huge"):
            jobs.append(dict(mod="props", kind="prop", tags=[n, s]))
        jobs.append(dict(mod="props", kind="prop", tags=[n, "gold"]))
    for n in ("chair", "bed", "bookshelf", "throne", "cart", "wagon", "cannon", "rowboat", "sailboat"):
        for f in P.FACES:
            jobs.append(dict(mod="props", kind="prop", tags=[n, f"facing:{f}"]))
    for n in P.INTERACTIVE:
        jobs += frames("prop", [n, "interact"])
    for st in ("broken", "mossy", "snowy"):
        for n in ("barrel", "chest", "statue", "tree", "well", "throne"):
            jobs.append(dict(mod="props", kind="prop", tags=[n, f"state:{st}"]))
    hosts = ("chest", "barrel", "statue", "bookshelf", "door", "anvil", "tree", "throne", "gravestone", "cage")
    for k, tr in enumerate(t for t in P.TRAITS if P.TRAITS[t]["where"] != "building"):
        for L in (1, 2, 3):
            host = hosts[(k + L) % len(hosts)]
            for rev in (False, True):
                if rev and P.TRAITS[tr]["vis"] == "obvious":
                    continue
                fr = frames("prop", [host, f"trait:{tr}:{L}"], revealed=rev)
                jobs += fr[:3] if len(fr) > 3 else fr
    for tags in (["chest", "trait:enchanted:fire:3"], ["barrel", "trait:runed:red:2"], ["door", "trait:sealed:green:3"],
                 ["crate", "trait:infested:spiders:3"], ["crate", "trait:infested:maggots:2"], ["anvil", "trait:rusted:3"],
                 ["chest", "trait:sacred", "trait:cursed"], ["statue", "trait:radiant:2", "trait:voidtouched:2"],
                 ["barrel", "trait:frozen", "trait:burning"], ["tree", "trait:overgrown", "trait:ancient"],
                 ["chest", "trait:rotting:3", "trait:frozen:1"], ["bookshelf", "trait:overgrown:2", "trait:burning:1"]):
        jobs += frames("prop", tags, revealed=True)[:4]
    for sc in (dict(time="night"), dict(time="dusk"), dict(weather="rain"), dict(weather="snow"), dict(time="night", weather="rain")):
        for n in ("torch", "chest", "tree", "tent"):
            jobs += frames("prop", [n], **sc)[:2]
    return jobs


def building_jobs():
    jobs = []
    for k in P.KINDS:
        jobs += frames("building", [k])
        jobs.append(dict(mod="props", kind="building", tags=[k, "seed:9"]))
    for tags in (["tavern", "floors:3", "windows:4"], ["cottage", "walls:brick", "roof:slate"], ["shop", "sign:green"],
                 ["smithy", "door:iron"], ["cottage", "door:double", "width:6"], ["tower", "walls:sandstone"]):
        jobs += frames("building", tags)[:2]
    for k, tr in enumerate(P.TRAITS):
        if P.TRAITS[tr]["where"] == "prop":
            continue
        for L in (1, 3):
            kind = list(P.KINDS)[(k + L) % len(P.KINDS)]
            jobs += frames("building", [kind, f"trait:{tr}:{L}"], revealed=True)[:3]
    for st in P.B_STATES:
        jobs += frames("building", ["cottage", st])[:2]
    for sc in (dict(time="night"), dict(weather="rain"), dict(weather="snow")):
        jobs += frames("building", ["tavern"], **sc)[:2]
    return jobs


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    ok = True
    if which in ("all", "prop"):
        ok &= run("props", prop_jobs(), py)
    if which in ("all", "building"):
        ok &= run("buildings", building_jobs(), py)
    sys.exit(0 if ok else 1)
