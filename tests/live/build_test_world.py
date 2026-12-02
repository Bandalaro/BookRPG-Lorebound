"""Build the end-test world pack with the app's own code (docs/features/test-world-pack.md).

    cd D:\\TUI_Based\\python
    python ..\\tests\\live\\build_test_world.py          build tests/live/lorebound-test-world.lbworld, then check it
    python ..\\tests\\live\\build_test_world.py check    check the existing pack only
    python ..\\tests\\live\\build_test_world.py prepare <run dir> <pack|hero|cyber>   (run-test.cmd calls this)

Build: world-src/*.md -> a temp campaign folder -> store.open_campaign (game.db) -> world.store_world (WORLDTREE.md),
explore.add_route / discover / fill_room (EXPLORE.md), trade.add_merchant (TRADE.md) -> store.export ->
worldpack.snapshot + worldpack.pack. Check: worldpack.read + unpack (the New Game "From a pack" path) + open_campaign,
then asserts on what each feature's code reads. Read-only for the app: nothing under python/ is written.
"""
from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "python"))

from rpgtui.social import appearance, merchant, situation, trade  # noqa: E402
from rpgtui.world import catalog, explore, world  # noqa: E402
from rpgtui.core import engine_native, store  # noqa: E402
from rpgtui.power import learning, power  # noqa: E402
from rpgtui.pack import worldpack  # noqa: E402

SRC, OUT = HERE / "world-src", HERE / "lorebound-test-world.lbworld"


def _ok(what: str, errs) -> None:
    if errs:
        raise SystemExit(f"{what} refused:\n  " + "\n  ".join(map(str, errs)))


def build() -> None:
    seed = json.loads((SRC / "seed.json").read_text(encoding="utf-8"))
    with store.tempdir() as td:
        game = Path(td) / "lorebound-test-world"
        (game / "TURNS").mkdir(parents=True)
        for p in sorted(SRC.glob("*.md")):
            shutil.copy(p, game / p.name)
        root, _ = store.open_campaign(game)
        _ok("world.store_world", world.store_world(root, seed["genesis"]))
        for r in seed["routes"]:
            _ok(f"route {r['from']} -> {r['to']}", explore.add_route(root, r)["errors"])
        _ok("dungeon", explore.discover(root, seed["dungeon"])["errors"])
        for rid, data in seed["rooms"].items():
            _ok(rid, explore.fill_room(root, rid, data)["errors"])
        for m in seed["merchants"]:
            _ok(m["id"], trade.add_merchant(root, m))
        store.export(root.save)
        store.close_all()
        assert worldpack.snapshot(game), "snapshot not taken"
        shutil.copy(worldpack.pack(game), OUT)
    print(f"built {OUT} ({OUT.stat().st_size:,} bytes)")


def _card(npcs: str, nid: str) -> str:
    m = re.search(rf"^## {re.escape(nid)}\b.*?(?=^## |\Z)", npcs, re.S | re.M)
    return m.group(0) if m else ""


def check() -> None:
    doc = worldpack.read(OUT)
    files = doc["files"]
    need = {"CAMPAIGN.md", "WORLD.md", "NPCS.md", "FACTIONS.md", "GAZETTEER.md", "GM_SECRET.md", "THREADS.md",
            "KNOWLEDGE.md", "RELATIONSHIPS.md", "STATE.md", "FORMER_HERO.md", "WORLDTREE.md", "EXPLORE.md", "TRADE.md"}
    assert need <= set(files), f"pack lacks {sorted(need - set(files))}"
    print(f"pack '{doc['name']}': {len(files)} files")
    seed = json.loads((SRC / "seed.json").read_text(encoding="utf-8"))
    with store.tempdir() as td:
        game = worldpack.unpack(OUT, Path(td))          # the New Game "From a pack" unwrap
        assert (game / "PACK.md").is_file()
        root, how = store.open_campaign(game)
        print(f"unpacked -> {game.name}, open_campaign: {how}")

        pf = power.profile_of(root)
        assert pf["lens"] == "wuxia" and len(pf["ladder"]) == 9 and pf["pools"].get("power") == "qi", pf
        assert learning.era(root)["id"] == "eastern"
        print(f"ladder: {', '.join(pf['ladder'][:3])}... ({len(pf['ladder'])} realms); learning era eastern")

        venues = {}
        for p in seed["genesis"]["places"]:
            r = world._row(world._save(root), p["id"])
            v = appearance.venue_of(f"{r['kind']} {r['name']}")
            if v:
                venues.setdefault(v, []).append(r["name"])
        for v in ("court", "slum", "black_market", "club", "sect", "temple", "academy", "battlefield"):
            assert v in venues, f"no {v} venue"
        print("venues: " + "; ".join(f"{k}={', '.join(n)}" for k, n in sorted(venues.items())))

        dg = explore.dungeon(root, "dungeon:nine-sorrows")
        rooms = dg["rooms"]
        fams = {f["family"] for r in rooms if r["state"] == "filled" for i, x in enumerate(r["contents"]["foes"])
                for f in [catalog.room_foe(x, bool(r["final"]) and i == 0)] if f}
        assert len(rooms) == 8 and sum(r["state"] == "stub" for r in rooms) == 2 and len(fams) >= 6, (len(rooms), fams)
        print(f"dungeon: {dg['name']}, {len(dg['floors'])} floors, {len(rooms)} rooms (2 stubs), foe families "
              f"{', '.join(sorted(fams))}; boss {dg['boss']}")

        danger = {n: max([0] + [x["danger"] for x in explore.routes(root, world.find(root, n))])
                  for n in ("Spirit Herb Terraces", "Whitebone Ridge", "Core-Fall Crater", "Lowstack Scrapyards")}
        assert danger == {"Spirit Herb Terraces": 0, "Whitebone Ridge": 2, "Core-Fall Crater": 3,
                          "Lowstack Scrapyards": 1}, danger
        print(f"forage spots (danger): {danger}")

        enemies = situation.enemies_of(root, "Red Lotus Knives")
        assert any("azure fang" in e.lower() for e in enemies), enemies
        print(f"rivals of Red Lotus Knives: {enemies}")

        npcs = files["NPCS.md"]
        types = re.findall(r"^type: ([EI][NS][FT][JP])\s*$", npcs, re.M)
        assert len(types) == 16 and len(set(types)) == 16, types
        personas = {}
        for m in seed["merchants"]:
            assert trade.merchants_at(root, world.find(root, m["place"])), m["id"]
            personas[m["name"]] = merchant.personality(m["id"], m["name"], _card(npcs, m["id"]), m["shrewdness"])
        assert sorted(personas.values()) == ["gruff", "jovial", "nervous", "pompous", "sly"], personas
        print(f"NPC types: 16 distinct; merchants: {personas}")

        # test 1c: the recall question has real, dated Sunken Sect lore to answer from (never the gm-secret truth)
        from rpgtui.social import crew
        ask = "What do I remember about the Sunken Sect and the history of this region?"
        facts = crew.recall_facts(root, ask)
        assert crew.recall_ask(ask) and sum("Sunken Sect" in f for f in facts) >= 3, facts
        assert any("977" in f for f in facts) and not any("Lan Shui" in f for f in facts), facts
        assert "Lan Shui" in files["GM_SECRET.md"] and "Lan Shui" not in crew.focus_text(root, ask), "secret stays out"
        print(f"recall lore: {sum('Sunken Sect' in f for f in facts)} Sunken Sect facts for the recall question")

        res = engine_native.validate(game)
        errs = res.get("errors") or []
        print(f"validate: {len(errs)} errors, {len(res.get('warnings') or [])} warnings")
        for e in errs[:10]:
            print("  error:", e)

        # the run script's `cyber` variant: chips + memory chips need the cyber era; the ladder stays (power_profile)
        cyb = worldpack.unpack(OUT, Path(td) / "cyber")
        cc = cyb / "CAMPAIGN.md"
        cc.write_text(cc.read_text(encoding="utf-8").replace("| genre_lens | wuxia |", "| genre_lens | cyberpunk |"),
                      encoding="utf-8")
        assert learning.era(cyb)["id"] == "cyber" and len(power.profile_of(cyb)["ladder"]) == 9
        print("cyber variant: learning era cyber (chips, memory chips), ladder kept")
        store.close_all()
    print("test world pack check ok")


def prepare(run: Path, mode: str) -> None:
    """A fresh run folder for run-test.cmd: <run>/games/packs/<pack> always (New Game -> From a world pack); `hero` /
    `cyber` also unpack it as a ready campaign that plays the seeded hero Shen Wuyan (PACK.md dropped, FORMER_HERO.md
    back to CHARACTER.md); `cyber` flips genre_lens to cyberpunk (learning era cyber: chips + memory chips; the ladder
    stays through CAMPAIGN power_profile). <run>/home/.rpgtui/config.json = a copy of the real config with games_dir
    pointed at this run (the Python app reads it via USERPROFILE=<run>/home; API keys are DPAPI per user, so they open)."""
    import os
    games = run / "games"
    (games / "packs").mkdir(parents=True, exist_ok=True)
    shutil.copy(OUT, games / "packs" / OUT.name)
    if mode in ("hero", "cyber"):
        g = worldpack.unpack(OUT, games)
        (g / "FORMER_HERO.md").replace(g / "CHARACTER.md")
        (g / "PACK.md").unlink()
        if mode == "cyber":
            c = g / "CAMPAIGN.md"
            c.write_text(c.read_text(encoding="utf-8").replace("| genre_lens | wuxia |", "| genre_lens | cyberpunk |"),
                         encoding="utf-8")
        print(f"campaign ready: {g.name} (Load Game)")
    src = Path(os.environ.get("USERPROFILE", str(Path.home()))) / ".rpgtui" / "config.json"
    cfg = json.loads(src.read_text(encoding="utf-8")) if src.is_file() else {}
    cfg["games_dir"] = str(games)
    home = run / "home" / ".rpgtui"
    home.mkdir(parents=True, exist_ok=True)
    (home / "config.json").write_text(json.dumps(cfg, indent=2), encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1:2] == ["prepare"] and len(sys.argv) == 4:
        prepare(Path(sys.argv[2]), sys.argv[3])
    else:
        if sys.argv[1:] != ["check"]:
            build()
        check()
