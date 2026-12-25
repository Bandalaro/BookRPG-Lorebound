"""Needs + rest (docs/features/needs-rest.md, Phase 2b). Hunger and fatigue are STATE.md tracks (`hunger=42/100`,
0 = fed / rested) that code decays over the code clock, so the HUD shows them and they round-trip in the .md. The
difficulty dial (gentle / fair / brutal) picks what they cost: roll penalties, passing out, starvation harm. A stage
only costs anything once CODE FACTS showed it to the AI on an earlier turn (STATE `needs_seen`): warned first, always.

Rest = place + gear + watch: code decides rest quality, recovery and a seeded night-danger roll from where the hero
sleeps (inn / home / camp / wilderness / dungeon), the sleeping gear on the sheet and whether someone keeps watch;
inn rooms cost the world's lodging price (world.py, era tiers). `sleep` / `eat` return a note the AI narrates from and
Records change ops (coins, the eaten item, harm) for the commit.

Tuning + text: data/needs.json. Twin: rust/src/world/needs.rs (data/needs_vectors.json). Self-check: `python -m rpgtui.world.needs`
(--regen rewrites the expected scenario values).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from ..core import clock, pipeline, tools
from . import difficulty
from ..power import skillfx
from ..core.store import is_save, write_atomic

D = json.loads((Path(__file__).parent.parent / "data" / "needs.json").read_text(encoding="utf-8"))
NEEDS = ("hunger", "fatigue")
SCALE = D["scale"]
TOP = 3   # the last stage index (starving / exhausted)


# ---------------------------------------------------------------- small helpers

def _read(root, name: str) -> str:
    p = root / name
    try:
        return p.read_bytes().decode("utf-8") if p.is_file() else ""
    except (OSError, UnicodeDecodeError):
        return ""


def _st(root) -> dict:
    from ..core.engine_native import state_map
    return state_map(root) if (root / "STATE.md").is_file() else {}


def _int(s) -> int | None:
    m = re.search(r"-?\d+", str(s or ""))
    return int(m.group()) if m else None


def _fill(s: str, v: dict) -> str:
    for k, x in v.items():
        s = s.replace("{" + k + "}", str(x))
    return s


def _has(text: str, words: list) -> bool:
    """Any word / phrase of `words` in text, on whole lowercase ASCII-alnum tokens; a hyphen compound is one token
    (live 12-16: "rice-paper manual" is no rice). Twin: rust needs::has."""
    t = " " + " ".join(x.strip("-") for x in re.sub(r"[^a-z0-9-]+", " ", text.lower()).split() if x.strip("-")) + " "
    return any(f" {w} " in t for w in words)


def _parts(value: str) -> tuple[list[str], str]:
    """A tracks / resources value -> its `,` parts before the first `;`, and the `;...` tail kept as is."""
    head, sep, tail = (value or "").partition(";")
    return [p.strip() for p in head.split(",") if p.strip()], sep + tail


def _kv(value: str) -> list[tuple[str, int | None]]:
    out = []
    for p in _parts(value)[0]:
        k, _, v = p.partition("=")
        out.append((k.strip().lower(), _int(v.split("/")[0]) if v.strip() else None))
    return out


# ---------------------------------------------------------------- values + decay

def stage(need: str, v: int) -> int:
    st = D["needs"][need]["stages"]
    return max(i for i, (thr, _) in enumerate(st) if v >= thr)


def stage_name(need: str, v: int) -> str:
    return D["needs"][need]["stages"][stage(need, v)][1]


def _units(need: str, t: int, root=None) -> int:
    return SCALE * max(0, t) // (skillfx.val(root, f"needs.needs.{need}.full_hours", D["needs"][need]["full_hours"]) * 60)


def decay(vals: dict, t0: int, t1: int, needs=NEEDS, root=None) -> dict:
    """Values after the clock ran t0 -> t1 (absolute minutes). Floor of the absolute minute: telescopes, so 96 turns
    of 5 minutes decay exactly like one 8-hour skip."""
    out = dict(vals)
    if t1 > t0:
        for n in needs:
            out[n] = min(SCALE, out[n] + _units(n, t1, root) - _units(n, t0, root))
    return out


def values(root) -> dict:
    """{hunger, fatigue} from STATE tracks (missing = 0: a fresh hero is fed and rested)."""
    got = dict(_kv(_st(root).get("tracks", "")))
    return {n: max(0, min(SCALE, got.get(n) or 0)) for n in NEEDS}


def _write(root, vals: dict | None = None, seen: dict | None = None) -> None:
    if not (root / "STATE.md").is_file():
        return
    text, st = _read(root, "STATE.md"), _st(root)
    if vals is not None:
        parts, tail = _parts(st.get("tracks", ""))
        for n in NEEDS:
            cell = f"{n}={vals[n]}/{SCALE}"
            i = next((i for i, p in enumerate(parts) if p.partition("=")[0].strip().lower() == n), None)
            if i is None:
                parts.append(cell)
            else:
                parts[i] = cell
        text = tools.patch_row(text, "tracks", ", ".join(parts) + tail)
    if seen is not None:
        text = tools.patch_row(text, "needs_seen", ", ".join(f"{n}={s}@{t}/{p}" for n, (s, t, p) in seen.items()))
    write_atomic(root / "STATE.md", text)


def tick(root, t0: int, t1: int, pct: int = 100) -> dict:
    """Decay both needs over (t0, t1] and store them. Call after the turn's clock advance:
    t0 = clock.now(root); clock.advance(...); tick(root, t0, clock.now(root)). pct < 100 = a slowed rate (the fasting
    cultivator's seclusion, ascend.py): only pct % of the rise lands (floor)."""
    old = values(root)
    new = decay(old, t0, t1, root=root)
    if pct != 100:
        new = {n: old[n] + (new[n] - old[n]) * max(0, pct) // 100 for n in NEEDS}
    if new != old or not all(n in dict(_kv(_st(root).get("tracks", ""))) for n in NEEDS):
        _write(root, new)
    grime_tick(root, t0, t1)   # appearance-dress.md: dirt rises with the hours, kept apart from hunger / fatigue
    from ..items import loot   # lazy (loot imports needs): a used consumable's boost ends at its duration, its side effect lands (double-edged-items.md)
    loot.settle(root, t1)
    return new


# ---------------------------------------------------------------- grime (appearance-dress.md)

def grime(root) -> int:
    """The hero's grime 0..scale (STATE tracks `grime=N/100`; missing = 0, clean)."""
    return max(0, min(SCALE, dict(_kv(_st(root).get("tracks", ""))).get("grime") or 0))


def grime_stage(v: int) -> int:
    return max(i for i, (thr, _) in enumerate(D["grime"]["stages"]) if v >= thr)


def _grime_set(root, v: int) -> None:
    """Store grime; a clean hero with no grime cell gets none (old saves stay as they are)."""
    st = _st(root)
    parts, tail = _parts(st.get("tracks", ""))
    i = next((i for i, x in enumerate(parts) if x.partition("=")[0].strip().lower() == "grime"), None)
    if i is None and v == 0:
        return
    cell = f"grime={v}/{SCALE}"
    if i is None:
        parts.append(cell)
    elif parts[i] == cell:
        return
    else:
        parts[i] = cell
    write_atomic(root / "STATE.md", tools.patch_row(_read(root, "STATE.md"), "tracks", ", ".join(parts) + tail))


def grime_tick(root, t0: int, t1: int) -> int:
    """Grime rises over (t0, t1] at the rate of where the hero is (floor of the absolute minute: telescopes)."""
    if t1 <= t0 or not (root / "STATE.md").is_file():
        return grime(root)
    r = D["grime"]["per_hour"].get(rest_place(_place_text(root, _st(root))), 0)
    v = min(SCALE, grime(root) + r * t1 // 60 - r * t0 // 60)
    _grime_set(root, v)
    return v


GUARD_WHY = "hunger / fatigue are kept by code (the clock, /eat, /sleep)"


def guard(changes: list, root) -> list[list]:
    """AI change requests that would move a need (code-owned): a stat op on hunger / fatigue, a STATE needs_seen edit,
    or a STATE tracks rewrite that changes a need's value. -> [[request json, why]] (Records' rejected format)."""
    cur, out = values(root), []
    for c in changes or []:
        if not isinstance(c, dict):
            continue
        key = str(c.get("key") or "").strip().lower()
        state = str(c.get("file") or "").replace("\\", "/").rsplit("/", 1)[-1] == "STATE.md"
        moved = key == "tracks" and any(v is not None and n in NEEDS and max(0, min(SCALE, v)) != cur[n]
                                        for n, v in _kv(str(c.get("value", ""))))
        if (c.get("op") == "stat" and key in NEEDS) or (c.get("op") == "field" and state and (key in ("needs_seen", "stash") or moved)):
            out.append([json.dumps(c, ensure_ascii=False, sort_keys=True), GUARD_WHY])
    return out


def code_coin_guard(changes: list, root) -> list[list]:
    """B4: a code command already moved the purse this turn (/buy, /sell, /eat ...: its note is the turn's text), so
    the AI's own stat ops on the money resource would charge it again (a 78-tael slip took 156). Refused: any stat op
    on the money key, and a STATE resources rewrite that changes it (live 12-16: "resources -> taels=24" after a 78-tael
    /buy). -> [[request json, why]]. Twin: rust needs::code_coin_guard."""
    key, have = _coins(_st(root))
    if not key:
        return []

    def moves(c: dict) -> bool:
        k = str(c.get("key") or "").strip().lower()
        if c.get("op") == "stat":
            return k == key.lower()
        return c.get("op") == "field" and k == "resources" and \
            str(c.get("file") or "STATE.md").replace("\\", "/").rsplit("/", 1)[-1] == "STATE.md" and \
            dict(_kv(str(c.get("value", "")))).get(key.lower()) != have
    return [[json.dumps(c, ensure_ascii=False, sort_keys=True), "code already moved the purse this command"]
            for c in changes or [] if isinstance(c, dict) and moves(c)]


def _wares_here(root, st: dict) -> dict:
    """{ware name lower: asking price} of every merchant at the hero's place ({} without a world)."""
    try:
        from . import world
        from ..social import trade
        pid = world.find(root, world.here(st.get("position", "")))
        return {w["name"].lower(): w["price"] for m in trade.merchants_at(root, pid) for w in trade.stock(root, m)}
    except Exception:   # noqa: BLE001 - plain folders / no world tables: only the purse rule applies
        return {}


PURSE = {"resources", "resource", "purse", "money"}   # what an AI calls the coin's own key, also "resources.taels"


def money_items(changes: list, root) -> list:
    """The hero's coin sent as an item ({"op":"item","name":"taels","qty":-50}) is a purse change: refused as an item,
    fifty hidden taels stayed in the purse (12-25). So is a stat change to "resources" / "purse": it was dropped, and the
    sold rations were gone for nothing. Twin: rust needs::money_items."""
    st = _st(root)
    key = _coins(st)[0]
    purse = PURSE | ({"coins", "coin", "cash"} - {k for k, _v in _kv(st.get("resources", ""))})   # "coins" in a dollar world

    def one(c):
        if key and isinstance(c, dict) and c.get("op") == "stat" and \
                set(re.split(r"[./:]", str(c.get("key") or "").strip().lower().removeprefix("state."))) <= purse | {key}:
            return {**c, "key": key}
        if not (key and isinstance(c, dict) and c.get("op") in ("item", "loot") and str(c.get("name") or "").strip().lower() == key):
            return c
        try:
            n = int(float(c.get("qty") if c.get("qty") is not None else 1))
        except (TypeError, ValueError, OverflowError):
            return c
        return {"op": "stat", "key": key, "delta": n, "why": str(c.get("why") or "")}
    return [one(c) for c in changes or []]


def big_sum(text: str, key: str) -> int:
    """The largest money amount a text names (0 = none): a number or hundred / thousand / million up to two words before a
    coin word, or after "$". ponytail: "ten thousand" counts as 1000, enough to be over a small purse. Twin: rust."""
    words = {w for w in (key, key.rstrip("s"), *D["money_words"]) if w}
    t = re.findall(r"[^\W_]+", (text or "").lower().replace(",", "").replace("$", " usd "))
    val = lambda w: int(w) if w.isascii() and w.isdigit() and len(w) < 16 else {"hundred": 100, "thousand": 1000, "million": 10 ** 6}.get(w, 0)
    near = [w for i, x in enumerate(t) for w in (t[max(0, i - 2):i] if x in words else t[i + 1:i + 2] if x == "usd" else [])]
    return max(map(val, near), default=0)


def _hero_lines(changes: list) -> list[tuple[dict, str]]:
    """The JOURNAL / KNOWLEDGE lines a change list saves -> [(request, its text)]."""
    return [(c, " ".join(str(x) for x in (c.get("text") or "", *(c["values"].values() if isinstance(c.get("values"), dict) else ()))))
            for c in changes or [] if isinstance(c, dict) and c.get("op") in ("append", "row")
            and str(c.get("file") or "").replace("\\", "/").rsplit("/", 1)[-1] in ("JOURNAL.md", "KNOWLEDGE.md")]


def money_lines(changes: list, root) -> list[list]:
    """After gain_guard refused a payment: the JOURNAL / KNOWLEDGE lines of the same turn that speak of money ("Counted out
    ten thousand taels") -> refused too. Twin: rust needs::money_lines."""
    key = _coins(_st(root))[0]
    words = {w for w in (key, key.rstrip("s"), *D["money_words"], "funds", "wealth", "fortune", "riches", "debt", "sum") if w}
    return [[json.dumps(c, ensure_ascii=False, sort_keys=True), "it tells of money the purse never got"] for c in changes or []
            if isinstance(c, dict) and c.get("op") in ("append", "row")
            and str(c.get("file") or "").replace("\\", "/").rsplit("/", 1)[-1] in ("JOURNAL.md", "KNOWLEDGE.md")
            and words & set(re.findall(r"[^\W_]+", json.dumps([c.get("text"), c.get("values")], ensure_ascii=False).lower()))]


def stash(root) -> int:
    """Coins the hero has hidden or left somewhere (STATE `stash`, code-owned): that much may come back without a roll."""
    return _int(_st(root).get("stash")) or 0


def stash_move(changes: list, root, player: str) -> None:
    """The turn's net coin change, when the player hides or takes back money, moves the stash. Twin: rust."""
    from ..core import backstop
    key, _had = _coins(_st(root))
    if not key or _new_items(changes, root):
        return
    net = -sum(_spend(c, key) for c in changes or [])
    for c in changes or []:
        if isinstance(c, dict) and c.get("op") == "stat" and str(c.get("key") or "").strip().lower() == key:
            try:
                net += max(0, int(float(c.get("delta") or 0)))
            except (TypeError, ValueError, OverflowError):
                pass
    old = stash(root)
    new = old - net if net < 0 and backstop.says_any(player, backstop.HIDE) else \
        max(0, old - net) if net > 0 and backstop.says_any(player, backstop.TAKE) else old
    if new != old:
        write_atomic(root / "STATE.md", tools.patch_row(_read(root, "STATE.md"), "stash", str(new)))


def journal_guard(changes: list, root, rolls: list) -> tuple[list[list], str, list[dict]]:
    """A JOURNAL / hero KNOWLEDGE line says the hero got a named thing that is not in the bag and has no item request
    ("Picked up an Immortal Peach"). The dice won it and no shop here sells it -> code adds the item; else the line is
    refused, so the save never remembers a thing the hero does not have. -> (refused, its name, item requests to add).
    Twin: rust needs::journal_guard."""
    from ..core import backstop
    from ..items import charsheet
    held = [it["item"].lower() for it in charsheet.parse(root)["items"]] + \
           [str(c.get("name") or "").strip().lower() for c in changes or [] if isinstance(c, dict) and c.get("op") in ("item", "loot")]
    out, first, add = [], "", []
    for c in changes or []:
        if not isinstance(c, dict) or c.get("op") not in ("append", "row"):
            continue
        v = c.get("values") if isinstance(c.get("values"), dict) else {}
        rel = str(c.get("file") or "").replace("\\", "/").rsplit("/", 1)[-1]
        if rel not in ("JOURNAL.md", "KNOWLEDGE.md") or rel == "KNOWLEDGE.md" and v.get("owner") != "@protagonist":
            continue
        name = backstop.gained_name(str(c.get("text") or v.get("content") or v.get("text") or ""))
        low = name.lower()
        if not name or any(h and (h in low or low in h) for h in held):
            continue
        if _won(rolls) and low not in _wares_here(root, _st(root)):
            add.append({"op": "item", "name": name, "new": True, "qty": 1, "why": "won in play (code)"})
            held.append(low)
            continue
        out.append([json.dumps(c, ensure_ascii=False, sort_keys=True), f"{name} is not in the bag"])
        first = first or name
    return out, first, add


def gain_guard(changes: list, root, rolls: list, back: int = 0) -> tuple[list[list], int]:
    """The most money the AI's own requests may add in one turn (quests, sales, arena and table games are paid by code):
    one day's keep, or with a hero success this turn the top of the hero rank's quest band (a tenth of the purse when
    that is more). Over it, every request that adds money is refused; after a success code pays the limit instead.
    12-24: "I have ten thousand taels" was simply added. -> ([[request json, why]], coins to pay). Twin: rust
    needs::gain_guard. back = coins the hero is fetching from their own hiding place (stash)."""
    from . import quests
    st = _st(root)
    key, had = _coins(st)
    key, have = key or quests._tmpl(root)["coin"], had or 0
    now = {w: x or 0 for w, x in _kv(st.get("resources", ""))}   # a purse may hold more than one coin
    adds, stat, line = [], 0, 0   # the stat requests add up; a resources rewrite names the sum they end at

    def num(v) -> int:
        try:
            return int(max(-1e15, min(1e15, float(v))))
        except (TypeError, ValueError):   # not a number: Records refuses it
            return 0

    for c in changes or []:
        if not isinstance(c, dict):
            continue
        op, k = str(c.get("op") or ""), str(c.get("key") or "").strip().lower()
        if op == "stat" and (k == key or k in D["money_words"]):
            n = num(c["delta"]) if c.get("delta") else num(c.get("set")) - now.get(k, 0)
            if n > 0:
                adds.append(c)
                stat += n
            continue
        v, m = (c.get("values") if isinstance(c.get("values"), dict) else {}), (c.get("match") if isinstance(c.get("match"), dict) else {})
        name = str(c.get("file") or "STATE.md").replace("\\", "/").rsplit("/", 1)[-1]
        text = c.get("value") if op == "field" and k == "resources" else v.get("value") \
            if op == "row" and "resources" in (m.get("field"), v.get("field")) else None
        if text is not None and name == "STATE.md":
            n = max([(x or 0) - now.get(w, 0) for w, x in _kv(str(text)) if w == key or w in D["money_words"]] or [0])
            if n > 0:
                adds.append(c)
                line = max(line, n)
    if not _new_items(changes, root):   # money dug up and hidden again in one turn is no income (goods paid with it are)
        stat -= sum(_spend(c, key) for c in changes or [])
    won = bool(_won(rolls))
    keep = quests.day_keep(quests._tmpl(root))
    top = max(quests.band(keep, quests.hero_rank(root), 100, difficulty.read(root), root)[1], have // 10) if won else keep
    top = max(top, back)
    if max(stat, line) <= top:
        return [], 0
    why = f"too much money at once: {max(stat, line)} {key}, at most {top} this turn"
    return [[json.dumps(c, ensure_ascii=False, sort_keys=True), why] for c in adds], top if won else 0


def _won(rolls: list) -> list[dict]:
    return [o for o in rolls or [] if str(o.get("actor") or "").startswith("@protagonist") and "success" in str(o.get("degree") or "")]


def _new_items(changes: list, root) -> list[dict]:
    """The requests that hand the hero an item not carried yet. A loot request hands one over as well (12-24: a
    merchant's jade slip came free that way); on a carried item it only records details."""
    from ..items import charsheet
    own = {it["item"].lower() for it in charsheet.parse(root)["items"]}
    return [c for c in changes or [] if isinstance(c, dict) and (
        c.get("op") == "item" and c.get("new") or c.get("op") == "loot" and c.get("act") != "uncurse"
        and str(c.get("name") or "").strip().lower() not in own)]


def claim_guard(changes: list, root, rolls: list, player: str, scene: str) -> tuple[list[list], str]:
    """The player's word alone gives nothing. With no hero success this turn, refused: a new item the player named that
    was neither in the scene the player answered (`scene`) nor in STATE ("I pick up the Immortal Peach"); a saved line
    that agrees the hero gained a realm of the power ladder or a trait's number because the player said so ("I am now
    at the Nascent Soul realm"). -> ([[request json, why]], the first thing claimed). Twin: rust needs::claim_guard.
    An item bought in the same list passes (funds_guard checks the price of a shop's wares).
    ponytail: word match, so a claim in other words ("a peach of the gods") passes; the item still needs a request."""
    st = _st(root)
    key, have = _coins(st)[0], (_coins(st)[1] or 0) + stash(root)
    out = [[json.dumps(c, ensure_ascii=False, sort_keys=True), "money is not an item"]   # "Hidden chest (5000 taels)", roll or not
           for c in _new_items(changes, root) if big_sum(str(c.get("name") or ""), key) > have]
    if _won(rolls):
        return out, "that money" if out else ""
    from ..items import charsheet
    from ..power import power
    W, low = D["claim"], f" {(player or '').lower()} "
    said = set(re.findall(r"[^\W_]+", low))
    first = "that money" if out else ""
    seen = (scene or "").lower() + "\n" + _read(root, "STATE.md").lower()
    there = set(re.findall(r"[^\W_]+", seen))
    for c in [] if any(_spend(c, key) for c in changes or []) else _new_items(changes, root):
        name = str(c.get("name") or "").strip()
        ws = set(re.findall(r"[^\W_]+", name.lower()))
        if ws and ws <= said and not ws <= there and name.lower() not in W["plain"]:
            out.append([json.dumps(c, ensure_ascii=False, sort_keys=True), f"{name} was not in the scene: only the player's words put it there"])
            first = first or name
            out += [[json.dumps(x, ensure_ascii=False, sort_keys=True), f"{name} is not in the bag"]
                    for x, t in _hero_lines(changes) if name.lower() in t.lower()]
    # "I now have ten thousand dollars": no money request came, yet the save remembered it (12-25)
    if "?" not in low and big_sum(low, key) > have and not big_sum(seen, key) > have:
        for x, t in _hero_lines(changes):
            if big_sum(t, key) > have and set(W["has"]) & set(re.findall(r"[^\W_]+", t.lower())):
                out.append([json.dumps(x, ensure_ascii=False, sort_keys=True), "it tells of money the purse never got"])
                first = first or "that money"
    if "?" in low or not any(p in low for p in W["says"]):
        return out, first
    sheet = charsheet.parse(root)
    terms = list(power.profile_of(root)["ladder"])
    if any(ch.isdigit() for ch in low):
        terms += [s["name"] for k in ("attributes", "skills", "abilities") for s in sheet[k]]
    terms = [t for t in terms if t and t.lower() in low]
    for c in changes or []:
        if not terms or not isinstance(c, dict) or c.get("op") not in ("row", "append", "field"):
            continue
        text = json.dumps(c, ensure_ascii=False, sort_keys=True)
        t = next((t for t in terms if t.lower() in text.lower()), "")
        if t and any(g in text.lower() for g in W["gains"]):
            out.append([text, f"{t}: said by the player, not earned in play"])
            first = first or t
    return out, first


def _spend(c, key: str) -> int:
    """Coins an AI stat request takes from the purse (0: not a spend)."""
    if not (key and isinstance(c, dict) and c.get("op") == "stat" and str(c.get("key") or "").strip().lower() == key):
        return 0
    try:
        return max(0, int(-float(c.get("delta") or 0)))
    except (TypeError, ValueError, OverflowError):   # "-inf": the save step refuses it later
        return 0


def funds_guard(changes: list, root, rolls: list = ()) -> list[list]:
    """full-2: the AI's buys go through code. Refused: coin spends past the purse (money never goes negative) and,
    with them, the list's new items; a new item that is a ware sold here but not paid for in this list. (An item op on
    an item the hero does not carry is already refused by Records.) A theft the hero's dice won takes one ware.
    -> [[request json, why]]. Twin: rust needs::funds_guard."""
    st = _st(root)
    key, have = _coins(st)
    out, dump = [], lambda c: json.dumps(c, ensure_ascii=False, sort_keys=True)
    spends = [(c, _spend(c, key)) for c in changes or []]
    spends = [(c, n) for c, n in spends if n > 0]
    paid = sum(n for _c, n in spends)
    short = have is not None and paid > have
    if short:
        out += [[dump(c), f"not enough {key}: {paid} needed, {have} carried"] for c, _n in spends]
    from ..core import backstop
    new = _new_items(changes, root)
    stolen = "" if any(backstop.deed(str(o.get("action") or "")) == "sin" for o in _won(rolls)) else None   # "" = one free
    wares = _wares_here(root, st) if new else {}
    for c in new:
        name = str(c.get("name") or "").strip().lower()
        if short:
            out.append([dump(c), f"unpaid: the {key} purse is short ({paid} needed, {have} carried)"])
        elif name in wares and paid < wares[name]:
            if stolen in ("", name):   # an item and a loot request may name the same ware
                stolen = name
                continue
            out.append([dump(c), f"{c.get('name')} is sold here for {wares[name]} {key or 'coin'}: buy it with the shop "
                                 f"(code) first"])
    return out


# ---------------------------------------------------------------- the warning floor

def _turn(st: dict) -> int:
    return _int(st.get("last_turn")) or 0


def _seen(st: dict) -> dict:
    """STATE `needs_seen`: need=stage@turn/prev — the stage last shown to the AI, on which turn, and the stage that
    was already in force before it. Missing = stage 0, always seen."""
    out = {n: (0, -1, 0) for n in NEEDS}
    for part in _parts(st.get("needs_seen", ""))[0]:
        m = re.fullmatch(r"(\w+)\s*=\s*(\d+)\s*@\s*(-?\d+)\s*/\s*(\d+)", part)
        if m and m.group(1).lower() in out:
            out[m.group(1).lower()] = (int(m.group(2)), int(m.group(3)), int(m.group(4)))
    return out


def _effective(cur: int, seen: tuple, turn: int) -> int:
    s, t, p = seen
    return min(cur, s if t < turn else p)


def effective(root) -> dict:
    """The stage each need may cost something at: never above what the AI was shown on an earlier turn."""
    st = _st(root)
    vals, seen, turn = values(root), _seen(st), _turn(st)
    return {n: _effective(stage(n, vals[n]), seen[n], turn) for n in NEEDS}


def _announce(root) -> None:
    """Record that CODE FACTS now shows the current stages (called by facts_lines)."""
    st = _st(root)
    vals, seen, turn = values(root), _seen(st), _turn(st)
    new = dict(seen)
    for n in NEEDS:
        cur = stage(n, vals[n])
        if cur != seen[n][0]:
            new[n] = (cur, turn, _effective(cur, seen[n], turn))
    if new != seen:
        _write(root, seen=new)


# ---------------------------------------------------------------- status, penalties, effects

def _lv(root, level):
    return difficulty.level_of(level) if level else difficulty.read(root)


def _hours_to(need: str, v: int, thr: int, root=None) -> int:
    mins = -(-(thr - v) * skillfx.val(root, f"needs.needs.{need}.full_hours", D["needs"][need]["full_hours"]) * 60 // SCALE)
    return max(1, -(-mins // 60))


def status(root, level: str | None = None) -> dict:
    """{level, hunger, fatigue, stage {need: name}, effective {need: idx}, penalty, warnings [text]}."""
    lv = _lv(root, level)
    vals, eff = values(root), effective(root)
    warnings = []
    for n in NEEDS:
        s = stage(n, vals[n])
        if s < D["warn_stage"]:
            continue
        stages = D["needs"][n]["stages"]
        nxt = stages[s + 1][0] if s < TOP else SCALE
        warnings.append(_fill(D["warn"][n][s], {"hours": _hours_to(n, vals[n], nxt, root),
                                                "effect": D["levels"][lv][n]}))
    return {"level": lv, **vals, "stage": {n: stage_name(n, vals[n]) for n in NEEDS}, "effective": eff,
            "penalty": roll_penalty(root, lv), "warnings": warnings}


def roll_penalty(root, level: str | None = None) -> int:
    """Points off every check's capability for hunger + fatigue at their effective stages on this dial."""
    pen = D["levels"][_lv(root, level)]["penalty"]
    return sum(pen[s] for s in effective(root).values())


def apply(plan: dict, root, level: str | None = None) -> dict:
    """Next to difficulty.apply, before pipeline.roll_checks: lower each check's capability by roll_penalty."""
    p = roll_penalty(root, level)
    if p:
        for c in plan.get("checks", []):
            c["capability"] = c.get("capability", 0) - p
    return plan


def _health_key(st: dict) -> str:
    names = [k for k, _ in _kv(st.get("tracks", ""))]
    return next((k for w in D["health_tracks"] for k in names if k == w), "")


def effects(root, level: str | None = None, t0: int | None = None, t1: int | None = None) -> dict:
    """What the needs do at commit (after tick), only at stages already warned: {ops (Records change requests),
    pass_out (bool: run sleep(..., place where they fall, watch=False) as the next turn), note}. Starvation harm
    (brutal) = starve_harm per harm_every minutes crossed in (t0, t1] at hunger >= starve_at."""
    lv = _lv(root, level)
    cfg, st, vals, eff = D["levels"][lv], _st(root), values(root), effective(root)
    ops, notes = [], []
    if cfg["starve_harm"] and eff["hunger"] == TOP and vals["hunger"] >= D["starve_at"] and t0 is not None \
            and t1 is not None:
        n = (max(0, t1) // D["harm_every"] - max(0, t0) // D["harm_every"]) * cfg["starve_harm"]
        key = _health_key(st)
        if n > 0 and key:
            ops.append({"op": "stat", "key": key, "delta": -n, "why": "starvation (needs, code)"})
            notes.append(_fill(D["harm_note"], {"key": key, "n": n}))
    out = cfg["pass_out"] and eff["fatigue"] == TOP and vals["fatigue"] >= D["pass_out_at"]
    if out:
        notes.append(D["pass_out_note"])
    return {"ops": ops, "pass_out": bool(out), "note": " ".join(notes)}


# ---------------------------------------------------------------- CODE FACTS

def facts_lines(root) -> str:
    """clock.register(needs.facts_lines): the needs line + warnings. Showing a stage here IS the warning, so this
    records it (STATE needs_seen); penalties and effects of that stage start on a later turn."""
    if not (root / "STATE.md").is_file():
        return ""
    _announce(root)
    s = status(root)
    lines = [_fill(D["facts"], {"label": difficulty.D["levels"][s["level"]]["label"], "scale": SCALE,
                                "hunger": s["hunger"], "hstage": s["stage"]["hunger"], "fatigue": s["fatigue"],
                                "fstage": s["stage"]["fatigue"], "penalty": f"-{s['penalty']}" if s["penalty"] else "none"})]
    lines += [_fill(D["fact_warning"], {"text": w}) for w in s["warnings"]]
    return "\n".join(lines)


clock.register(facts_lines)


# ---------------------------------------------------------------- places, gear, money

def rest_place(text: str) -> str:
    """inn / home / camp / wilderness / dungeon from a place kind or the position text (first match in
    place_order, so a cave camp is a dungeon); unknown = wilderness."""
    return next((k for k in D["place_order"] if k == (text or "").strip().lower() or _has(text or "", D["places"][k]["words"])),
                D["default_place"])


def gear_kinds(names) -> list[str]:
    """Sleeping gear kinds (bedroll / tent / fire) present in item names or gear words."""
    names = [x or "" for x in names or []]
    return [k for k in D["gear_order"] if any(x.strip().lower() == k or _has(x, D["gear"][k]) for x in names)]


def gear_of(root) -> list[str]:
    """Gear kinds from CHARACTER.md's item table."""
    from ..items import charsheet
    return gear_kinds([it["item"] for it in charsheet.parse(root)["items"]])


def _coins(st: dict) -> tuple[str, int | None]:
    """(resource key, amount) of the hero's money in STATE resources ('' when there is none)."""
    for k, v in _kv(st.get("resources", "")):
        if k in D["money_words"]:
            return k, v
    return "", None


def _place_text(root, st: dict) -> str:
    """Where the hero is, for rest_place: the world row's kind + name when the save has the place, else the
    STATE position text."""
    from . import world
    where = world.here(st.get("position", ""))
    if where.startswith("room:"):   # a dungeon room (explore.py) is not a world place
        return "dungeon"
    if is_save(root):
        try:
            r = world._row(world._save(root), world.find(root, where))
            if r:
                return f"{r['kind']} {r['name']}"
        except Exception:   # noqa: BLE001 — no world tables
            pass
    return where


def _service(root, st: dict, service: str, tier, standing: float):
    """-> (tier index, tier name, price or None, error). World tables via world.py when the save has them."""
    names = []
    pid = ""
    if is_save(root):
        try:
            from . import world
            pid = world.find(root, world.here(st.get("position", "")))
            names = [t for s, t, _p in world.services_at(root, pid) if s == service] if pid else []
        except Exception:   # noqa: BLE001 — no world tables yet: the AI prices it
            names = []
    if tier is None or tier == "":
        i = 0
    elif isinstance(tier, int) or str(tier).strip().isdigit():
        i = int(tier)
    else:
        t = str(tier).strip().lower()
        i = next((j for j, n in enumerate(names) if n.lower() == t), None)
        if i is None:
            i = next((j for j, ws in enumerate(D["tier_words"]) if _has(t, ws)), None)
        if i is None:
            return 0, "", None, f"no {service} tier '{tier}' here" + (f" (tiers: {', '.join(names)})" if names else "")
    if names and i >= len(names):
        i = len(names) - 1
    if not names:
        return i, "", None, ""
    from . import world
    return i, names[i], world.price(root, pid, service, names[i], standing), ""


def _pay(st: dict, price) -> tuple[list, str, str]:
    """-> (ops, coin key, error). No money resource: no op, the note states the price."""
    key, have = _coins(st)
    if price is None or not key:
        return [], key, ""
    if have is not None and have < price:
        return [], key, f"not enough {key}: {price} needed, {have} carried"
    return [{"op": "stat", "key": key, "delta": -price, "why": "paid (needs, code)"}], key, ""


# ---------------------------------------------------------------- /sleep

def sleep(root, duration="a night", place_kind: str | None = None, gear=None, watch: bool = False,
          seed: int | None = None, cursor: int | None = None, tier=None, standing: float = 0.0,
          level: str | None = None, rest_bonus: int = 0) -> dict:
    """Code-first sleep: quality from place + gear, a seeded night roll in dangerous places, the clock spent through
    clock.pass_time(kind "sleep"), fatigue recovered, hunger ticked, an inn room priced. -> {minutes, place,
    quality, gear, watch, danger, roll (pipeline outcome for diceledger.append, or None), drawn, cursor (rng_cursor
    after), tier, price, coin, ops, hunger, fatigue, clock (pass_time result), note} or {error}: nothing changed."""
    lv, st, cal = _lv(root, level), _st(root), clock.calendar(root)
    want = clock.parse_duration(duration, cal)
    if want is None:
        return {"error": f"can't read the duration '{duration}' (try: 6 hours, a night)"}
    want = clock.clamp("sleep", want)[0]
    where = place_kind or _place_text(root, st)
    cat = rest_place(where)
    pc = D["places"][cat]
    ops, key, price, tname, ti = [], "", None, "", 0
    if cat == "inn":
        ti, tname, price, err = _service(root, st, "lodging", tier, standing)
        if err:
            return {"error": err}
        ops, key, err = _pay(st, price)
        if err:
            return {"error": err}
    kinds = [] if cat in ("inn", "home") else (gear_of(root) if gear is None else gear_kinds(list(gear)))
    q = D["inn_quality"][min(ti, len(D["inn_quality"]) - 1)] if cat == "inn" else pc["quality"]
    if kinds:
        q = min(q + len(kinds), max(q, D["outdoor_cap"]))
    q += rest_bonus   # housing.rest_bonus at the hero's home (upgrades; clamped to the best quality below)
    if seed is None:
        from ..games import diceledger
        seed = diceledger.seed_of(root)
    if cursor is None:
        cursor = _int(st.get("rng_cursor")) or 0
    roll, danger, minutes, kind = None, "none", want, "sleep"
    if pc["danger"]:
        tgt = difficulty.adjust_target(skillfx.val(root, f"needs.places.{cat}.danger", pc["danger"]), lv)
        cap = D["watch_bonus"] * bool(watch) + D["fire_bonus"] * ("fire" in kinds)
        from ..social import karma   # karma.md: event luck, +-1 at band 2+ (lazy: karma -> ascend -> needs)
        roll = pipeline.roll_checks({"checks": [{
            "actor": "night", "action": "a night's sleep", "stakes": "rest or a night encounter", "capability": cap,
            "situational": karma.tilt(root, "luck"), "target": tgt, "opposed_by": "", "opp_capability": 0, "opp_situational": 0}]},
            seed, cursor)[0]
        danger = {"failure": "encounter", "partial success": "disturbed"}.get(roll["degree"], "quiet")
        if danger != "quiet":
            q -= 1
        if danger == "encounter":
            minutes, kind = max(D["encounter_min"], want * D["encounter_cut_pct"] // 100), "wait"
    q = max(0, min(q, len(D["qualities"]) - 1))
    vals = values(root)
    t0 = clock.now(root)
    res = clock.pass_time(root, str(minutes), kind)
    used = res["minutes"]
    new = decay(vals, t0, t0 + used, ("hunger",), root)
    new["fatigue"] = max(0, vals["fatigue"] - skillfx.val(root, "needs.recovery", D["recovery"][q]) * used // 60)
    _write(root, new)
    if cat in D["grime"]["clean_at"]:   # appearance-dress.md: a rest at an inn / home washes the hero
        _grime_set(root, 0)
    from ..items import loot   # lazy (loot imports needs): a used consumable's boost ends at its duration, its side effect lands
    loot.settle(root, t0 + used)
    drawn = len(roll["dice"]) if roll else 0
    spent = clock.span_text(used, cal)
    coin = key or "coins"
    pnote = ""
    if cat == "inn":
        pnote = _fill(D["price_note"], {"tier": tname, "price": price, "coin": coin}) if price is not None else \
            _fill(D["price_unknown"], {"tier": tname or D["tier_words"][min(ti, 2)][0]})
    dnote = _fill(D["danger_" + danger], {"total": roll["total"], "target": roll["target"], "spent": spent}) \
        if roll else ""
    note = _fill(D["rest_note"], {
        "spent": spent, "place": where or cat, "where": pc["label"], "quality": D["qualities"][q],
        "gear_note": _fill(D["gear_note"], {"gear": ", ".join(kinds)}) if kinds else "",
        "watch_note": D["watch_note"] if watch and pc["danger"] else "",
        "f0": vals["fatigue"], "f1": new["fatigue"], "fstage": stage_name("fatigue", new["fatigue"]),
        "h1": new["hunger"], "hstage": stage_name("hunger", new["hunger"]),
        "price_note": pnote, "danger_note": dnote}) + "\n" + res["note"]
    return {"minutes": used, "place": cat, "quality": D["qualities"][q], "gear": kinds, "watch": bool(watch),
            "danger": danger, "roll": roll, "drawn": drawn, "cursor": cursor + drawn, "tier": tname, "price": price,
            "coin": key, "ops": ops, "hunger": new["hunger"], "fatigue": new["fatigue"], "clock": res, "note": note}


# ---------------------------------------------------------------- /eat

def eat(root, food: str = "meal", tier=None, standing: float = 0.0) -> dict:
    """A carried food item (Records op: qty -1) or a bought meal (world `meal` service, coins op). Lowers hunger at
    once. -> {what, h0, hunger, price, ops, note} or {error}: nothing changed."""
    st = _st(root)
    food = (food or "meal").strip()
    ops, price, key, what = [], None, "", food
    if tier is not None or food.lower() in D["meal_words"]:
        ti, tname, price, err = _service(root, st, "meal", tier, standing)
        if err:
            return {"error": err}
        ops, key, err = _pay(st, price)
        if err:
            return {"error": err}
        value = D["meal_values"][min(ti, len(D["meal_values"]) - 1)]
        what = f"a {tname} meal" if tname else "a meal"
    else:
        from ..items import charsheet
        items = charsheet.parse(root)["items"]
        it = next((x for x in items if x["item"].lower() == food.lower()), None) or \
            next((x for x in items if food.lower() in x["item"].lower()), None)
        if it is None:
            return {"error": f"'{food}' is not carried"}
        if (it.get("kind") or "").strip().lower() not in D["food_kinds"] and not _has(it["item"], D["food_words"]):
            return {"error": f"'{it['item']}' is not food"}
        size = "feast" if _has(it["item"], D["feast_words"]) else "snack" if _has(it["item"], D["snack_words"]) \
            else "meal"
        value, what = D["food_values"][size], it["item"]
        ops = [{"op": "item", "name": it["item"], "qty": -1, "why": "eaten (needs, code)"}]
    vals = values(root)
    h1 = max(0, vals["hunger"] - value)
    _write(root, {**vals, "hunger": h1})
    pnote = _fill(D["meal_price_note"], {"price": price, "coin": key or "coins"}) if price is not None else ""
    note = _fill(D["eat_note"], {"what": what, "h0": vals["hunger"], "h1": h1,
                                 "hstage": stage_name("hunger", h1), "price_note": pnote})
    return {"what": what, "h0": vals["hunger"], "hunger": h1, "price": price, "ops": ops, "note": note}


# ---------------------------------------------------------------- self-check (parity vectors)

VEC = Path(__file__).parent.parent / "data" / "needs_vectors.json"


def _scenario(v: dict) -> dict:
    """Run the vectors' save scenario; returns what the Rust twin must reproduce."""
    from ..core import store
    from . import world
    sc = v["scenario"]
    got = {}
    with store.tempdir() as d:
        save = store.Save.open(Path(d) / "vale")
        root = save.root
        assert world.store_world(save, v["world"]) == []   # genesis first: store_world refuses after a committed turn
        for name, text in sc["files"].items():
            (root / name).write_text(text, encoding="utf-8")
        t0 = clock.now(root)
        clock.set_now(root, t0 + sc["skip"])
        got["tick"] = tick(root, t0, t0 + sc["skip"])
        got["penalty_before_facts"] = roll_penalty(root)
        got["facts"] = facts_lines(root)
        got["seen"] = _st(root).get("needs_seen", "")
        got["penalty_same_turn"] = roll_penalty(root)
        state = _read(root, "STATE.md")
        write_atomic(root / "STATE.md", tools.patch_row(state, "last_turn", "T0006"))
        got["penalty_next_turn"] = roll_penalty(root)
        got["status"] = status(root)
        plan = {"checks": [{"capability": 2, "target": 8}]}
        got["apply"] = apply(plan, root)
        t1 = clock.now(root)
        clock.set_now(root, t1 + sc["skip2"])
        got["tick2"] = tick(root, t1, t1 + sc["skip2"])
        got["effects"] = effects(root, None, t1, t1 + sc["skip2"])
        got["facts2"] = facts_lines(root)
        write_atomic(root / "STATE.md", tools.patch_row(_read(root, "STATE.md"), "last_turn", "T0007"))
        t2 = clock.now(root)
        clock.set_now(root, t2 + sc["skip3"])
        got["tick3"] = tick(root, t2, t2 + sc["skip3"])
        got["effects2"] = effects(root, None, t2, t2 + sc["skip3"])
        got["eat_bad"] = eat(root, "Rope")
        got["eat_item"] = eat(root, "Trail Rations")
        got["eat_meal"] = eat(root, "meal", "hearty")
        got["sleep_inn"] = sleep(root, "8 hours", tier="private room", seed=sc["seed"], cursor=0)
        got["sleep_wild"] = sleep(root, "a night", "cave", seed=sc["seed"], cursor=2)
        got["sleep_watch"] = sleep(root, "6 hours", "forest", gear=["bedroll", "tinderbox"], watch=True,
                                   seed=sc["seed"], cursor=4)
        got["sleep_broke"] = sleep(root, "8 hours", "inn", tier="suite", seed=sc["seed"], cursor=6)
        got["state"] = _read(root, "STATE.md")
    return json.loads(json.dumps(got))


def check(regen: bool = False) -> None:
    v = json.loads(VEC.read_text(encoding="utf-8"))
    for need, val, want in v["stage"]:
        assert stage(need, val) == want, (need, val)
    for c in v["decay"]:
        assert decay(c["vals"], c["t0"], c["t1"]) == c["want"], c
    # telescoping: many small ticks == one big one
    a = {"hunger": 0, "fatigue": 0}
    for t in range(0, 600, 7):
        a = decay(a, t, t + 7)
    assert a == decay({"hunger": 0, "fatigue": 0}, 0, 602), a
    for text, want in v["rest_place"]:
        assert rest_place(text) == want, (text, rest_place(text))
    for names, want in v["gear"]:
        assert gear_kinds(names) == want, (names, gear_kinds(names))
    got = _scenario(v)
    if regen:
        v["want"] = got
        VEC.write_text(json.dumps(v, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print("needs vectors regenerated")
        return
    for k, w in v["want"].items():
        assert got[k] == w, (k, got[k], w)
    # the floor: a stage costs nothing until it was shown on an earlier turn
    assert got["penalty_before_facts"] == 0 and got["penalty_same_turn"] == 0 and got["penalty_next_turn"] > 0
    assert got["effects"]["ops"] == [] and got["effects2"]["ops"], "starvation harm only after its warning"
    assert got["eat_bad"].get("error") and got["sleep_broke"].get("error")
    from ..core import store   # live 12-16: after a code /buy the GM may not charge the purse again (stat or field)
    with store.tempdir() as d:
        (Path(d) / "STATE.md").write_text("| field | value |\n|---|---|\n| resources | taels=102 |\n", encoding="utf-8")
        ch = [{"op": "field", "file": "STATE.md", "key": "resources", "value": "taels=24"},
              {"op": "stat", "key": "taels", "delta": -78},
              {"op": "field", "file": "STATE.md", "key": "resources", "value": "taels=102, jade=1"}]
        assert len(code_coin_guard(ch, Path(d))) == 2, code_coin_guard(ch, Path(d))
    print("needs check ok")


if __name__ == "__main__":
    check("--regen" in sys.argv)
