"""The MERCHANT screen's view model (docs/features/ui-merchant-skilltree-design.md section 2.1, step 3).
Read-only aggregation of trade.stock + the haggle rows + merchant_mood + the keeper's card: the screen never invents
a price, it shows these numbers and buys / haggles / sells through the /buy /haggle /sell code paths.
Twin: rust/src/social/shop.rs (to port). Check: python -m rpgtui.social.shop
"""
from __future__ import annotations

from . import crew, merchant, trade
from ..world import needs, world

STEPS = ("cold", "cool", "plain", "warm", "devoted")   # the 5-step mood meter = merchant_react.json bands


def merchants_here(root) -> list[str]:
    pid = world.find(root, world.here(needs._st(root).get("position", "")))
    return trade.merchants_at(root, pid) if pid else []


def merchant_of(root, who: str) -> str | None:
    """A band figure (an id or a name, as in STATE present) -> the merchant here it names, else None."""
    k = str(who).strip().strip("[]\"'").lower()
    save = trade._db(root)
    for mid in merchants_here(root):
        m = trade._merchant(save, mid)
        if k in (mid.lower(), (m or {}).get("name", "").lower()):
            return mid
    return None


def view_model(root, mid: str, now: int | None = None) -> dict | None:
    """-> {id, name, place, faction, persona, mbti, tier, standing, price_pct, band, step, visits, last, coin, coins,
    wares: [{name, class, grade, qty, max_qty, base, floor, price, haggled, rounds, max_rounds, closed, restock}]}
    or None (no such merchant). price = asking; haggled = today's haggled price or None; restock = days until a
    sold-out ware is back (trade restock_qty per day), else 0."""
    save = trade._db(root)
    m = trade._merchant(save, mid) if save else None
    if not m:
        return None
    wares = trade.stock(root, mid, now)          # restocks to today first
    day = trade._day(root, now)
    v, tier = trade.standing(root, m["faction"])
    mo = merchant._mood(merchant._db(root), mid)
    card = crew.cards(root).get(mid, "")
    band = merchant.R["bands"][tier]
    from . import appearance
    band = appearance.merchant_band(band, mid, root)[0]
    hg = {n: (r, p, c) for n, d, r, p, c in trade._q(save, "SELECT ware, day, rounds, price, closed FROM haggle "
                                                          "WHERE merchant=?", (mid,)) if d == day}
    per = max(1, trade.D["restock_qty"])
    for w in wares:
        r, p, c = hg.get(w["name"], (0, None, 0))
        w.update(haggled=p, rounds=r, max_rounds=trade.D["max_rounds"], closed=bool(c),
                 restock=-(-1 // per) if w["qty"] < 1 else 0)
    key, have = needs._coins(needs._st(root))
    return {"id": mid, "name": m["name"], "place": m["place"], "faction": m["faction"],
            "persona": mo["persona"] or merchant.personality(mid, m["name"], card, m["rank"]),
            "mbti": crew.type_of(card), "tier": tier, "standing": v, "price_pct": trade.rep_price(10000, v) // 100 - 100,
            "band": band, "step": STEPS.index(band) if band in STEPS else 2, "visits": mo["n"] or 0,
            "last": " ".join(x for x in (mo["last_sit"] or "", mo["last_ware"] or "") if x).replace("_", " "),
            "coin": key or trade._coin(save), "coins": have, "wares": wares}


DUN = {"id": "npc:dun", "name": "Grizzled Dun", "place": "loc:tankard", "faction": "Fenwick Traders", "shrewdness": 2,
       "wares": [{"name": "lamellar cuirass", "class": "armor", "qty": 2}, {"name": "iron jian", "class": "weapon", "qty": 3},
                 {"name": "masterwork glaive", "class": "weapon", "grade": "masterwork", "qty": 1},
                 {"name": "leather apron", "class": "clothing", "qty": 4}, {"name": "iron helm", "class": "armor",
                                                                             "grade": "fine", "qty": 1},
                 {"name": "whetstone", "class": "tool", "qty": 9}]}
CARD = "## npc:dun\n| field | value |\n|---|---|\n| name | Grizzled Dun |\n| type | ISTJ |\n| look | bald, grey beard, apron |\n"


def fixture(d) -> str:
    """The mockups' shop (Dun's Forge) in a temp save under d: the trade vectors' world + Dun + 250 coins.
    -> the merchant id. Used by the self-check and the after-screen renders."""
    import json
    from pathlib import Path
    from ..core import store
    v = json.loads((Path(__file__).parent.parent / "data" / "trade_vectors.json").read_text(encoding="utf-8"))
    save = store.Save.open(Path(d) / "vale")
    assert world.store_world(save, v["world"]) == []
    for name, text in v["scenario"]["files"].items():
        (save.root / name).write_text(text.replace("coins=40", "coins=250"), encoding="utf-8")
    (save.root / "NPCS.md").write_text(CARD, encoding="utf-8")
    assert trade.add_merchant(save.root, DUN, v["scenario"]["now"]) == []
    return save.root


VECTORS = __import__("pathlib").Path(__file__).parent.parent / "data" / "shop_vectors.json"


def vectors() -> dict:
    """The fixture's view model at now 1000, after buying the iron helm, and after one seeded haggle (twin check)."""
    from ..core import store
    with store.tempdir() as d:
        root = fixture(d)
        out = {"now": 1000, "here": merchants_here(root), "vm": view_model(root, "npc:dun", 1000)}
        trade.buy(root, "npc:dun", "iron helm", 1, 1000)
        out["vm_bought"] = view_model(root, "npc:dun", 1000)
        trade.haggle(root, "npc:dun", "iron jian", 7, 0, 1000)
        out["vm_haggled"] = view_model(root, "npc:dun", 1000)
        out["none"] = view_model(root, "npc:nobody", 1000)
    return out


def check(regen: bool = False) -> None:
    import json
    if regen:
        VECTORS.write_text(json.dumps(vectors(), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    assert json.loads(VECTORS.read_text(encoding="utf-8")) == vectors(), "shop_vectors.json is stale: --regen"
    from ..core import store
    assert set(merchant.R["bands"].values()) == set(STEPS), "the meter has one step per band"
    assert trade.rep_price(10000, 20) // 100 - 100 == -5 and trade.rep_price(10000, 0) // 100 - 100 == 0
    with store.tempdir() as d:
        root = fixture(d)
        assert merchants_here(root) == ["npc:dun"]
        assert merchant_of(root, "Grizzled Dun") == merchant_of(root, "npc:dun") == "npc:dun" and not merchant_of(root, "Hilda")
        vm = view_model(root, "npc:dun", 1000)
        assert vm["mbti"] == "ISTJ" and vm["coins"] == 250 and len(vm["wares"]) == 6, vm
        w = vm["wares"][0]
        assert w["floor"] <= w["price"] <= w["base"] and w["haggled"] is None and w["restock"] == 0
        assert trade.buy(root, "npc:dun", "iron helm", 1, 1000).get("ops")
        sold = view_model(root, "npc:dun", 1000)["wares"][4]
        assert sold["qty"] == 0 and sold["restock"] == 1, sold
        assert view_model(root, "npc:nobody", 1000) is None
    print("shop ok")


if __name__ == "__main__":
    import sys
    check("--regen" in sys.argv)
