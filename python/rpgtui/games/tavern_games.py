"""Tavern / casino games (docs/features/tavern-games.md, Phase 3 wave 3.3): tavern dice (Pig), a tavern card game
(In-Between), Blackjack, Baccarat.

The AI voices the opponent / dealer and may rename a game for the era; code owns everything with a right answer:
  - real seeded dice + cards: Mulberry32 (pipeline) from the campaign seed at rng_cursor, one draw per die or card;
    a card is drawn from a fresh shoe each hand (the floor(u*left/2^32)-th card still in it), so every draw is
    reproducible and logged (`rolls`, ledger-ready outcomes for diceledger.append),
  - legal actions, the fixed rules + payouts (house edge fixed by the rules), bet limits (the table limit of the
    settlement x the coins held for the worst case), the coins moved as a Records op when the game ends, one
    `gambling` practice entry per game played.
Pure state machine (UI renders a table view from it): new_game, legal, apply (+ value helpers). Save-bound: limits,
start, act, current, facts_lines; the open game lives in its own table (ensure_schema) so quitting mid-hand never
replays the cards. Tuning + text: data/tavern_games.json. Twin: rust/src/games/tavern_games.rs
(data/tavern_games_vectors.json). Self-check: `python -m rpgtui.games.tavern_games` (--regen rewrites `want`).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from ..power import ladder, practice, skillfx
from ..world import needs, world
from ..core import pipeline
from ..social import situation, trade
from ..core.store import is_save

D = json.loads((Path(__file__).parent.parent / "data" / "tavern_games.json").read_text(encoding="utf-8"))
NERVE = dict(D["nerve"])
SCHEMA = "CREATE TABLE IF NOT EXISTS tavern_game (id INTEGER PRIMARY KEY, state TEXT)"


def ensure_schema(con) -> None:
    # ponytail: game.db only, no .md mirror: an open hand is lost on export (its bet never moved), add one if needed
    con.execute(SCHEMA)


def _fill(s: str, v: dict) -> str:
    for k, x in v.items():
        s = s.replace("{" + k + "}", str(x))
    return s


# ---------------------------------------------------------------- cards + values

def card_text(c: int) -> str:
    return D["ranks"][c % 13] + D["suits"][c // 13]


def bj_value(cards: list) -> int:
    """Blackjack total: A = 1 or 11, faces 10."""
    s = sum(min(10, c % 13 + 1) for c in cards)
    return s + 10 if any(c % 13 == 0 for c in cards) and s + 10 <= 21 else s


def bacc_value(cards: list) -> int:
    """Baccarat total: A = 1, 2-9 face, 10/J/Q/K = 0, mod 10."""
    return sum(c % 13 + 1 if c % 13 < 9 else 0 for c in cards) % 10


def _high(c: int) -> int:
    """In-Between rank value, ace high (2..14)."""
    return 14 if c % 13 == 0 else c % 13 + 1


class _Draw:
    """The step's draws from the seeded stream (every u32 -> its die projection, so diceledger.verify replays it)."""

    def __init__(self, seed: int, cursor: int):
        self.rng, self.proj = pipeline.Mulberry32(seed, cursor), []

    def _u(self) -> int:
        u = self.rng.next()
        self.proj.append(((u * 6) >> 32) + 1)
        return u

    def die(self) -> int:
        self._u()
        return self.proj[-1]

    def card(self, st: dict) -> int:
        decks = D["decks"][st["game"]]
        r = (self._u() * (decks * 52 - len(st["dealt"]))) >> 32
        for c in range(52):
            left = decks - st["dealt"].count(c)
            if r < left:
                st["dealt"].append(c)
                return c
            r -= left
        raise AssertionError("empty shoe")


def _done(st: dict, result: str, net: int) -> None:
    st.update(phase="done", result=result, net=net)


# ---------------------------------------------------------------- the games' steps

def _pig_opp(st: dict, dr: _Draw) -> None:
    """The opponent's turn: roll until a 1, the goal, or the nerve (hold)."""
    pts, st["opp_rolls"] = 0, []
    while True:
        d = dr.die()
        st["opp_rolls"].append(d)
        if d == 1:
            return
        pts += d
        if st["opp_score"] + pts >= D["pig_goal"]:
            st["opp_score"] += pts
            return _done(st, "lose", -st["stake"])
        if pts >= NERVE[st["nerve"]]:
            st["opp_score"] += pts
            return


def _bj_dealer(st: dict, dr: _Draw) -> None:
    while bj_value(st["dealer"]) < 17:         # stands on all 17s (soft too)
        st["dealer"].append(dr.card(st))
    h, d = bj_value(st["hero"]), bj_value(st["dealer"])
    if d > 21 or h > d:
        _done(st, "win", st["stake"])
    else:
        _done(st, "push" if h == d else "lose", 0 if h == d else -st["stake"])


def _baccarat(st: dict, dr: _Draw) -> None:
    p, b = st["player"], st["banker"]
    for hand in (p, b, p, b):
        hand.append(dr.card(st))
    pv, bv = bacc_value(p), bacc_value(b)
    if pv < 8 and bv < 8:                       # no natural: the fixed third-card rules
        p3 = None
        if pv <= 5:
            p.append(dr.card(st))
            p3 = bacc_value(p[2:])
        if (bv <= 5 if p3 is None else bv <= 2 or (bv == 3 and p3 != 8) or (bv == 4 and 2 <= p3 <= 7)
                or (bv == 5 and 4 <= p3 <= 7) or (bv == 6 and 6 <= p3 <= 7)):
            b.append(dr.card(st))
    pv, bv = bacc_value(p), bacc_value(b)
    win = "player" if pv > bv else "banker" if bv > pv else "tie"
    bet, side = st["bet"], st["side"]
    if win == "tie":
        _done(st, "win", bet * D["tie_pays"]) if side == "tie" else _done(st, "push", 0)
    elif side == win:
        _done(st, "win", bet if win == "player" else bet * D["banker_pct"] // 100)
    else:
        _done(st, "lose", -bet)


# ---------------------------------------------------------------- pure state machine

def _outcome(st: dict, step: str, dr: _Draw, before: dict) -> list:
    """The step's ledger entry (diceledger.append shape + 'expr'): its dice = the draws' die projections."""
    if not dr.proj:
        return []
    if st["game"] == "dice":
        what, total = ",".join(map(str, dr.proj)), sum(dr.proj)
    else:
        new = st["dealt"][len(before["dealt"]):]
        what, total = " ".join(map(card_text, new)), len(new)
    return [{"expr": f"{st['game']} {step}: {what}", "dice": list(dr.proj), "opp_dice": [], "capability": 0,
             "situational": 0, "opposed_by": "", "target": 0, "total": total, "degree": st["result"] or "play"}]


def new_game(game: str, bet: int, seed: int, cursor: int, title: str = "", opponent: str = "",
             nerve: str = "") -> dict:
    """A fresh game (bet already checked by the caller). Deals / rolls what the game deals up front."""
    st = {"game": game, "title": title or D["names"][game], "opponent": opponent, "bet": bet, "stake": bet,
          "cursor": cursor, "phase": "play", "result": "", "net": 0, "dealt": [], "rolls": []}
    dr, before = _Draw(seed, cursor), json.loads(json.dumps(st))
    if game == "dice":
        st.update(nerve=nerve if nerve in NERVE else D["default_nerve"], hero_score=0, opp_score=0,
                  turn_pts=0, hero_rolls=[], opp_rolls=[])
        st["first"] = "hero" if dr.die() <= 3 else "opp"
        if st["first"] == "opp":
            _pig_opp(st, dr)
    elif game == "cards":
        st["posts"], st["third"] = [dr.card(st), dr.card(st)], []
        if abs(_high(st["posts"][0]) - _high(st["posts"][1])) <= 1:
            _done(st, "push", 0)
    elif game == "blackjack":
        st["hero"], st["dealer"] = [], []
        for hand in ("hero", "dealer", "hero", "dealer"):
            st[hand].append(dr.card(st))
        hn, dn = bj_value(st["hero"]) == 21, bj_value(st["dealer"]) == 21
        if hn or dn:
            _done(st, "push" if hn and dn else "natural" if hn else "lose",
                  0 if hn and dn else bet * D["bj_pays"][0] // D["bj_pays"][1] if hn else -bet)
    else:
        st.update(phase="bet", side="", player=[], banker=[])
    st["cursor"] = cursor + len(dr.proj)
    st["rolls"] = _outcome(st, "deal", dr, before)
    return st


def legal(st: dict, have: int) -> list[str]:
    """The actions open now; `have` = coins held (raise / double need the worst case covered)."""
    if st["phase"] == "done":
        return []
    g, bet = st["game"], st["bet"]
    if g == "dice":
        return ["roll"] + (["hold"] if st["turn_pts"] > 0 else [])
    if g == "cards":
        return ["play", "fold"] + (["raise"] if have >= 4 * bet else [])
    if g == "blackjack":
        return ["hit", "stand"] + (["double"] if len(st["hero"]) == 2 and have >= 2 * bet else [])
    return ["player", "banker", "tie"]


def apply(st: dict, action: str, seed: int, have: int) -> dict:
    """One action -> the new state (draws from st['cursor']; `rolls` = this step's ledger entries) or {error}."""
    ok = legal(st, have)
    if action not in ok:
        return {"error": _fill(D["err_action"], {"action": action, "legal": ", ".join(ok) or "none"})}
    st, before = json.loads(json.dumps(st)), st
    dr, g = _Draw(seed, st["cursor"]), st["game"]
    if g == "dice":
        if action == "hold":
            st["hero_score"] += st["turn_pts"]
            st["turn_pts"] = 0
            _pig_opp(st, dr)
        else:
            if st["turn_pts"] == 0:
                st["hero_rolls"] = []
            d = dr.die()
            st["hero_rolls"].append(d)
            st["turn_pts"] = 0 if d == 1 else st["turn_pts"] + d
            if st["hero_score"] + st["turn_pts"] >= D["pig_goal"]:
                st["hero_score"] += st["turn_pts"]
                st["turn_pts"] = 0
                _done(st, "win", st["stake"])
            elif d == 1:
                _pig_opp(st, dr)
    elif g == "cards":
        if action == "fold":
            _done(st, "fold", -((st["bet"] + 1) // 2))
        else:
            st["stake"] = st["bet"] * (2 if action == "raise" else 1)
            c = dr.card(st)
            st["third"] = [c]
            lo, hi = sorted(map(_high, st["posts"]))
            v = _high(c)
            _done(st, *(("win", st["stake"]) if lo < v < hi else ("lose", -2 * st["stake"]) if v in (lo, hi)
                        else ("lose", -st["stake"])))
    elif g == "blackjack":
        if action == "double":
            st["stake"] = 2 * st["bet"]
        if action in ("hit", "double"):
            st["hero"].append(dr.card(st))
        h = bj_value(st["hero"])
        if h > 21:
            _done(st, "lose", -st["stake"])
        elif action != "hit" or h == 21:
            _bj_dealer(st, dr)
    else:
        st.update(side=action, phase="play")
        _baccarat(st, dr)
    st["cursor"] += len(dr.proj)
    st["rolls"] = _outcome(st, action, dr, before)
    return st


def view(st: dict) -> str:
    """One-line table view (the dealer's hole card stays hidden until the hand is done)."""
    g, cs = st["game"], lambda x: " ".join(map(card_text, x))
    if g == "dice":
        return (f"you {st['hero_score']} (this turn {st['turn_pts']}: {','.join(map(str, st['hero_rolls']))}), "
                f"them {st['opp_score']} (last turn {','.join(map(str, st['opp_rolls']))}), goal {D['pig_goal']}")
    if g == "cards":
        return f"posts {cs(st['posts'])}" + (f", third {cs(st['third'])}" if st["third"] else "")
    if g == "blackjack":
        dealer = st["dealer"] if st["phase"] == "done" else st["dealer"][:1]
        return (f"you {cs(st['hero'])} ({bj_value(st['hero'])}), dealer {cs(dealer)}"
                + ("" if st["phase"] == "done" else " + hidden") + f" ({bj_value(dealer)})")
    if st["phase"] == "bet":
        return "bets open: player, banker or tie"
    return (f"bet {st['side']}; player {cs(st['player'])} ({bacc_value(st['player'])}), "
            f"banker {cs(st['banker'])} ({bacc_value(st['banker'])})")


# ---------------------------------------------------------------- save-bound

def _db(root):
    if not is_save(root):
        return None
    save = world._save(root)
    with save.lock:
        ensure_schema(save.con)
    return save


def limits(root) -> dict:
    """{limit (the table's, by settlement size), have, key (coins resource or ''), coin (name), era} or {error}."""
    save = _db(root)
    if save is None:
        return {"error": D["err_no_world"]}
    st, t = needs._st(root), trade._template(save)
    key, have = needs._coins(st)
    unit = (t["services"].get("meal") or {"tiers": [["", 1]]})["tiers"][0][1]
    pid = world.find(root, world.here(st.get("position", "")))
    size = (world._row(save, trade._settlement(save, pid)) or {}).get("size", "")
    pct = next((s[1] for s in t["sizes"] if s[0] == size), 100)
    lim = max(1, (unit * D["limit_meals"] * pct + 50) // 100)
    high = ladder.allowed(root, SK["access"]["high_stakes"])["ok"]   # skill-ladder.md access: the high-stakes table
    return {"limit": lim * (SK["high_stakes_mult"] if high else 1), "have": have or 0, "key": key,
            "coin": key or t["coin"], "era": t["label"], "high": high}


def current(root) -> dict | None:
    """The open game's state, else None."""
    save = _db(root)
    if save is None:
        return None
    with save.lock:
        r = save.con.execute("SELECT state FROM tavern_game WHERE id=1").fetchone()
    return json.loads(r[0]) if r else None


def _cursor(root, cursor) -> int:
    return needs._int(needs._st(root).get("rng_cursor")) or 0 if cursor is None else cursor


def _seed(root, seed) -> int:
    if seed is None:
        from . import diceledger
        return diceledger.seed_of(root)
    return seed


def _result(root, save, st: dict, lim: dict) -> dict:
    """Store or close the game; a finished game -> the coins op (Records), the practice entry, the note."""
    done = st["phase"] == "done"
    ops, prac, note = [], [], ""
    if done and st["net"] > 0:   # skillfx modifiers on the payout tunables (blackjack natural, banker, tie)
        b, s = st["bet"], st.get("side", "")
        if st["result"] == "natural":
            st["net"] = b * skillfx.val(root, "tavern_games.bj_pays", D["bj_pays"][0]) // D["bj_pays"][1]
        elif s in ("tie", "banker"):
            st["net"] = (b * skillfx.val(root, "tavern_games.tie_pays", D["tie_pays"]) if s == "tie" else
                         b * skillfx.val(root, "tavern_games.banker_pct", D["banker_pct"]) // 100)
    if done:
        if st["net"] and lim["key"]:
            ops.append({"op": "stat", "key": lim["key"], "delta": st["net"], "why": f"{st['title']} (tavern game, code)"})
        prac = [{"actor": practice.hero_id(root), "skill": ladder.level(root, SK["info"])["skill"] or SK["practice"],
                 "minutes": D["practice_minutes"], "kind": "use"}]
        note = _fill(D["note"], {"title": st["title"], "game": D["names"][st["game"]],
                                 "opponent": st["opponent"] or D["note_vs_house"], "result": D["results"][st["result"]],
                                 "net": f"{st['net']:+d}", "coin": lim["coin"]})
    with save.tx():
        save.con.execute("DELETE FROM tavern_game WHERE id=1")
        if not done:
            save.con.execute("INSERT INTO tavern_game(id, state) VALUES (1, ?)", (json.dumps(st),))
    return {"state": st, "legal": legal(st, lim["have"]), "view": view(st), "rolls": st["rolls"],
            "drawn": sum(len(o["dice"]) + len(o.get("opp_dice") or []) for o in st["rolls"]), "cursor": st["cursor"],
            "done": done, "ops": ops,
            "practice": prac, "note": note}


def start(root, game: str, bet, title: str = "", opponent: str = "", nerve: str = "", seed: int | None = None,
          cursor: int | None = None) -> dict:
    """Sit down at a game. -> {state, legal, view, rolls, drawn, cursor, done, ops, practice, note} or {error}
    (nothing changed, no draws). `title` / `opponent` / `nerve` come from the AI (era name, npc id, Pig daring)."""
    lim = limits(root)
    if "error" in lim:
        return lim
    if game not in D["games"]:
        return {"error": _fill(D["err_game"], {"game": game, "list": ", ".join(D["games"])})}
    open_ = current(root)
    if open_:
        return {"error": _fill(D["err_open"], {"title": open_["title"]})}
    if not lim["key"]:
        return {"error": D["err_no_coins"]}
    title = " ".join(str(title or "").split())[:D["title_max"]].strip()
    w = D["worst_loss"][game]
    mx = min(lim["limit"], lim["have"] // w)
    if not isinstance(bet, int) or isinstance(bet, bool) or not 1 <= bet <= mx:
        return {"error": _fill(D["err_bet"], {"max": max(0, mx), "coin": lim["coin"], "limit": lim["limit"],
                                              "have": lim["have"], "title": title or D["names"][game], "worst": w})}
    st = new_game(game, bet, _seed(root, seed), _cursor(root, cursor), title, str(opponent or "").strip(), nerve)
    return _result(root, world._save(root), st, lim)


def act(root, action: str, seed: int | None = None, cursor: int | None = None) -> dict:
    """One action on the open game (same result shape as start) or {error}. Draws from max(the game's cursor,
    `cursor` / STATE rng_cursor), so a cursor that was not saved back never replays a card."""
    lim = limits(root)
    if "error" in lim:
        return lim
    st = current(root)
    if not st:
        return {"error": D["err_none"]}
    st["cursor"] = max(st["cursor"], _cursor(root, cursor))
    if action in ("read", "cheat"):
        return _skill_act(root, st, action, _seed(root, seed), lim)
    nxt = apply(st, action, _seed(root, seed), lim["have"])
    return nxt if "error" in nxt else _result(root, world._save(root), nxt, lim)


# ---------------------------------------------------------------- the skill ladder at the table (skill-ladder.md)

SK = D["skills"]


def hints(root, st: dict) -> list[str]:
    """What the hero's gamble rank lets them see (info tiers): odds (1), the best move (2), hidden info (3)."""
    tier, g, H = ladder.info_tier(root, SK["info"]), st["game"], D["hints"]
    if tier < 1 or st["phase"] == "done":
        return []
    out = []
    if g == "dice":
        out.append(_fill(H["dice_odds"], {"need": D["pig_goal"] - st["hero_score"] - st["turn_pts"]}))
        if tier >= 2:
            out.append(H["dice_hold" if st["turn_pts"] >= 20 or st["hero_score"] + st["turn_pts"] >= D["pig_goal"]
                         else "dice_roll"])
        if tier >= 3:
            out.append(_fill(H["dice_nerve"], {"nerve": st.get("nerve", "")}))
    elif g == "cards":
        lo, hi = sorted(map(_high, st["posts"]))
        win = max(0, hi - lo - 1)
        out.append(_fill(H["cards_odds"], {"pct": win * 100 // 13}))
        if tier >= 2:
            out.append(H["cards_play" if win >= 7 else "cards_fold"])
    elif g == "blackjack":
        h, up = bj_value(st["hero"]), bj_value(st["dealer"][:1])
        out.append(_fill(H["bj_odds"], {"pct": max(0, min(100, (h - 8) * 100 // 13)) if h > 11 else 0}))
        if tier >= 2:
            out.append(H["bj_stand" if h >= 17 or (h >= 13 and 2 <= up <= 6) or (h == 12 and 4 <= up <= 6)
                         else "bj_double" if h in (10, 11) and len(st["hero"]) == 2 else "bj_hit"])
        if tier >= 3 and len(st["dealer"]) > 1:
            out.append(H["bj_hole_high" if bj_value(st["dealer"][1:2]) >= 10 else "bj_hole_low"])
    elif st["phase"] == "bet":
        out.append(H["bacc_odds"])
        if tier >= 2:
            out.append(H["bacc_best"])
    return out


def _skill_act(root, st: dict, action: str, seed: int, lim: dict) -> dict:
    """`read` (once a game: read_people vs the opponent -> a tell) or `cheat` (sleight, needs the access rank; an
    opposed risky roll: clean = the hand is won, noticed = trust lost, caught = thrown out, the stake lost, maybe a
    fight). The roll joins the ledger like any draw; the consequences are Records ops (data: skills.caught)."""
    save, opp, rank, H = world._save(root), st["opponent"] or D["note_vs_house"], SK["house_rank"], D["hints"]
    if action == "read":
        if st.get("read"):
            return {"error": H["read_done"]}
        r = ladder.read(root, SK["read"], rank, seed, st["cursor"], npc=st["opponent"])
    else:
        ok = ladder.allowed(root, SK["access"]["cheat"])
        if not ok["ok"]:
            return {"error": ok["reason"]}
        r = ladder.risky(root, SK["cheat"], rank, seed, st["cursor"], opp=st["opponent"])
    if "error" in r:
        return r
    st = dict(st, cursor=r["cursor"], rolls=r["rolls"])
    ops = []
    if action == "read":
        st["read"] = r["reveal"]
        note = _fill(H["read_" + r["reveal"]], {"opponent": opp, "nerve": st.get("nerve", "")})
    else:
        out, cons = r["outcome"], SK["caught"].get(r["outcome"], {})
        note = _fill(H["cheat_" + out], {"opponent": opp})
        if out == "clean":
            _done(st, "win", st["stake"])
        elif out == "caught" and cons.get("thrown_out"):
            _done(st, "lose", -st["stake"])
        if cons.get("standing") and st["opponent"]:
            _d, ax = situation.disposition(situation.facts(root, 0), st["opponent"])
            trust = max(-1.0, (ax or {}).get("trust", 0.0) + cons["standing"] / 100)
            ops.append({"op": "row", "file": "RELATIONSHIPS.md", "values": {
                "source": st["opponent"], "target": trade.D["hero_target"], "trust": f"{trust:.2f}"},
                "why": "caught cheating (tavern game, code)"})
        if cons.get("fight_chance"):
            note += " " + H["cheat_fight"]
    res = _result(root, save, st, lim)
    res["ops"] = ops + res["ops"]
    res["note"] = note + ("\n" + res["note"] if res["note"] else "")
    return res


def apply_system(root, op: dict, seed: int | None = None, cursor: int | None = None) -> dict:
    """skillfx.md must-fix 5: a skill use's game op on the open table (sizes already clamped to the skill's envelope):
    act peek (the next n draws, nothing drawn), swap (the hero's last card / the last post redrawn), extra_die (Pig:
    one more die onto the turn, a 1 adds nothing). -> start/act result shape | {ops, note} (peek) | {story} (any other
    act: story only) | {error}."""
    act = str(op.get("act") or "").strip().lower()
    st, lim = current(root), limits(root)
    if "error" in lim or not st:
        return lim if "error" in lim else {"error": D["err_none"]}
    seed, n = _seed(root, seed), max(1, skillfx.sys_n(op, "n", "qty", "amount"))
    st["cursor"] = max(st["cursor"], _cursor(root, cursor))
    if act == "peek":
        tmp, dr = json.loads(json.dumps(st)), _Draw(seed, st["cursor"])
        got = [str(dr.die()) if st["game"] == "dice" else card_text(dr.card(tmp)) for _ in range(n)]
        return {"ops": [], "note": skillfx.sys_text("sys_peek", {"title": st["title"], "list": ", ".join(got)})}
    if st["phase"] == "done":
        return {"error": D["err_none"]}
    before, dr = json.loads(json.dumps(st)), _Draw(seed, st["cursor"])
    if act == "swap" and st["game"] in ("blackjack", "cards"):
        hand = st["hero"] if st["game"] == "blackjack" else st["posts"]
        hand[-1] = dr.card(st)
        if st["game"] == "blackjack" and bj_value(hand) > 21:
            _done(st, "lose", -st["stake"])
    elif act == "extra_die" and st["game"] == "dice":
        d = dr.die()
        st["turn_pts"] += 0 if d == 1 else d
    else:
        return {"story": True}
    st["cursor"] += len(dr.proj)
    st["rolls"] = _outcome(st, act, dr, before)
    return _result(root, world._save(root), st, lim)


def facts_lines(root) -> str:
    """CODE FACTS: the era's games + table limit, and the open game (view + legal actions)."""
    lim = limits(root)
    if "error" in lim:
        return ""
    games = "; ".join(_fill(D["facts_game"], {"game": g, "name": D["names"][g]}) for g in D["games"])
    lines = [_fill(D["facts_head"], {"era": lim["era"], "max": lim["limit"], "coin": lim["coin"], "have": lim["have"],
                                     "list": games})]
    st = current(root)
    if st:
        lines.append(_fill(D["facts_open"], {"title": st["title"], "game": D["names"][st["game"]],
                                             "opponent": st["opponent"] or D["note_vs_house"], "bet": st["bet"],
                                             "stake": st["stake"], "view": view(st),
                                             "legal": ", ".join(legal(st, lim["have"]))}))
    return "\n".join(lines)


def rules(game: str) -> str:
    """The game's fixed rules, for the table view / the AI's banter ask."""
    return _fill(D["rules"][game], {"goal": D["pig_goal"], "nerve": "/".join(str(n) for _, n in D["nerve"]),
                                    "decks": D["decks"].get(game, 1), "bj": f"{D['bj_pays'][0]}:{D['bj_pays'][1]}",
                                    "banker": D["banker_pct"], "tie": D["tie_pays"]})


# ---------------------------------------------------------------- self-check (parity vectors)

VEC = Path(__file__).parent.parent / "data" / "tavern_games_vectors.json"


def _play(case: dict) -> list:
    """A scripted game: new_game, then the actions in order (stops when done or on an error)."""
    st = new_game(case["game"], case["bet"], case["seed"], case["cursor"], case.get("title", ""),
                  case.get("opponent", ""), case.get("nerve", ""))
    out = [st]
    for a in case["actions"]:
        if st["phase"] == "done":
            break
        st = apply(st, a, case["seed"], case["have"])
        out.append(st)
        if "error" in st:
            break
    return out


def _scenario(v: dict) -> dict:
    from ..core import store
    sc, got = v["scenario"], {}
    with store.tempdir() as d:
        save = store.Save.open(Path(d) / "vale")
        root = save.root
        assert world.store_world(save, v["world"]) == []
        for name, text in sc["files"].items():
            (root / name).write_text(text, encoding="utf-8")
        s, c = sc["seed"], sc["cursor"]
        got["limits"] = limits(root)
        got["bad_game"] = start(root, "poker", 5, seed=s, cursor=c)
        got["bad_bet"] = start(root, "cards", 25, seed=s, cursor=c)
        got["start"] = start(root, "blackjack", 10, "Twenty-One", "npc:grub", seed=s, cursor=c)
        got["start_again"] = start(root, "dice", 5, seed=s, cursor=c)
        got["facts_open"] = facts_lines(root)
        got["bad_action"] = act(root, "roll", s, c)
        got["acts"] = []
        for a in sc["actions"]:
            r = act(root, a, s, c)      # a stale cursor: the game's own cursor wins
            got["acts"].append(r)
            if r.get("done") or "error" in r:
                break
        got["after"] = current(root)
        got["facts"] = facts_lines(root)
        save.close()
    return json.loads(json.dumps(got))


def check(regen: bool = False) -> None:
    v = json.loads(VEC.read_text(encoding="utf-8"))
    for c, t in v["card_text"]:
        assert card_text(c) == t, (c, card_text(c))
    for cards, want in v["bj_value"]:
        assert bj_value(cards) == want, (cards, bj_value(cards))
    for cards, want in v["bacc_value"]:
        assert bacc_value(cards) == want, (cards, bacc_value(cards))
    got = {"games": [_play(c) for c in v["games"]], "views": [], "rules": {g: rules(g) for g in D["games"]}}
    got["views"] = [[view(s) for s in g if "error" not in s] for g in got["games"]]
    got.update(_scenario(v))
    got = json.loads(json.dumps(got))
    if regen:
        v["want"] = got
        VEC.write_text(json.dumps(v, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print("tavern_games vectors regenerated")
        return
    for k, w in v["want"].items():
        assert got[k] == w, (k, got[k], w)
    for g in got["games"]:                       # every draw logged, cursor = draws so far, money conserved
        for a, b in zip(g, g[1:]):
            if "error" not in b:
                assert b["cursor"] == a["cursor"] + sum(len(o["dice"]) for o in b["rolls"])
    print("tavern_games check ok")


if __name__ == "__main__":
    check("--regen" in sys.argv)
